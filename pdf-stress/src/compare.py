"""compare.py: compare pdfgraph2csv's output (its --json document) with a
case's truth (SPEC.md section 7): graphs matched by minimum-cost
assignment, rows matched within groups of (symbol family, category), and
the differences classed as in section 7.4.
"""
from __future__ import annotations

import math
import re
import statistics
import unicodedata
from collections import Counter
from collections.abc import Sequence
from typing import Any

import lattice_rules
from lattice_rules import OUTLINING_ROUTES

Row = dict[str, Any]
Diff = dict[str, Any]

MATCH_MAX = 25.0          # tolerance units: farther apart is no match (missing + extra)
SEVERITY = {
    "CRASH": "error", "TIMEOUT": "error", "MEMORY": "error", "GRAPH_MISSING": "error",
    "GRAPH_EXTRA": "error", "AXIS_KIND": "error", "AXIS_SCALE": "error", "CATEGORY_NAME": "error",
    "CATEGORY_NAME_MINOR": "warning", "SERIES_NAME": "warning",
    "TITLE": "warning", "AXIS_TITLE": "warning", "PANEL_NAME": "warning", "SYMBOL": "error",
    "ROW_MISSING": "error", "ROW_EXTRA": "error", "VALUE_OFF": "error",
    "WARNING_MISSING": "warning", "WARNING_UNEXPECTED": "warning", "EXPECTED_LIMIT": "info",
    "KIND_MISREAD": "error", "LEGEND_KEY": "warning",
    "CSV_FILE": "error", "COLUMN_NAME": "error", "COLUMN_MISPLACED": "error", "CSV_VALUE": "error",
    "META": "warning", "GRAPH_NUMBERING": "error", "LATTICE_APART": "error", "LATTICE_JOINED": "error", "PP_CHANGED": "error", "JOBS_CHANGED": "error",
    "SLOW": "warning", "MEMORY_HIGH": "warning", "STALE_READING": "info", "MODEL_CHECK": "error", "SELF_CHECK_MISSED": "info", "SELF_CHECK_FALSE": "info",
    "RENDER_FAILED": "info", "UNSUPPORTED": "info", "RENDER_TIMEOUT": "info", "TRUTH_SUSPECT": "info",
}
MARKER_SHAPES = ("circle", "square", "triangle", "diamond", "thin-diamond", "polygon", "star",
                 "pentagon", "hexagon", "plus", "cross", "asterisk", "dot", "dash", "bar-marker",
                 "ring", "image", "glyph", "x")
SHAPE_SAME = {"star": {"star", "polygon", "asterisk"}, "diamond": {"diamond", "thin-diamond"},
              "cross": {"cross", "x"}, "plus": {"plus"}, "circle": {"circle", "ring"}}
# columns whose value in a row may be a list: never the row count (with
# --internal, draw_order lists a point's drawing steps; a one-row graph
# written as scalars, its draw_order [25, 26, 27], is one row, not three -
# seed 5 bundle, acf414901f4b)
RANGE_COLS = ("x_range", "y_range", "x_bounds", "y_bounds", "x_err", "y_err", "x_span", "draw_order")


# ------------------------------------------------------------ assignment
def hungarian(cost: list[list[float]]) -> list[tuple[int, int]]:
    """Minimum-cost assignment of rows to columns (rectangular)."""
    n_r = len(cost)
    if n_r == 0:
        return []
    n_c = len(cost[0])
    if n_c == 0:
        return []
    transposed = n_r > n_c
    if transposed:
        cost = [list(c) for c in zip(*cost)]
        n_r, n_c = n_c, n_r
    inf = float("inf")
    u = [0.0] * (n_r + 1)
    v = [0.0] * (n_c + 1)
    p = [0] * (n_c + 1)
    way = [0] * (n_c + 1)
    for i in range(1, n_r + 1):
        p[0] = i
        j0 = 0
        minv = [inf] * (n_c + 1)
        used = [False] * (n_c + 1)
        while True:
            used[j0] = True
            i0, delta, j1 = p[j0], inf, 0
            for j in range(1, n_c + 1):
                if not used[j]:
                    cur = cost[i0 - 1][j - 1] - u[i0] - v[j]
                    if cur < minv[j]:
                        minv[j], way[j] = cur, j0
                    if minv[j] < delta:
                        delta, j1 = minv[j], j
            for j in range(n_c + 1):
                if used[j]:
                    u[p[j]] += delta
                    v[j] -= delta
                else:
                    minv[j] -= delta
            j0 = j1
            if p[j0] == 0:
                break
        while True:
            j1 = way[j0]
            p[j0] = p[j1]
            j0 = j1
            if j0 == 0:
                break
    out = [(p[j] - 1, j - 1) for j in range(1, n_c + 1) if p[j] != 0]
    if transposed:
        out = [(b, a) for a, b in out]
    return out


def _rechain(cands: list[tuple[float, int, int]], now: dict[int, tuple[int, float]], ti: set, oj: set) -> None:
    """A truth row the nearest-first pairs left over, though output rows
    lie within tolerance (1) of it, gets one by moving the pairs along a
    chain, each still within tolerance: crowded points take each other's
    (seed 20's be3861254e39, 5000 points: 15 paired up to 2.4 off)."""
    near: dict[int, list[tuple[int, float]]] = {}
    for d, i, j in cands:
        if d <= 1:
            near.setdefault(i, []).append((j, d))
    owner = {j: i for i, (j, _d) in now.items()}
    for i0 in [i for i in near if i not in ti or now.get(i, (0, 0.0))[1] > 1]:
        old = now.get(i0)
        came: dict[int, tuple[int, float]] = {}        # output row -> the truth row that wants it
        queue, end = [i0], None
        while queue and end is None:
            i = queue.pop(0)
            for j, d in near.get(i, ()):
                if j in came or (j in oj and j not in owner):
                    continue
                came[j] = (i, d)
                if j not in owner or owner[j] == i0:
                    end = j
                    break
                queue.append(owner[j])
        if end is None:
            continue
        if old is not None:
            oj.discard(old[0])
            owner.pop(old[0], None)
        j = end
        while True:
            i, d = came[j]
            back = now.get(i)
            now[i], owner[j] = (j, d), i
            oj.add(j)
            if i == i0 or back is None:
                break
            j = back[0]
        ti.add(i0)


def assign(n_t: int, n_o: int, dist: Any, limit: float,
           pts: tuple[list[tuple[float, float] | None], list[tuple[float, float] | None]] | None = None
           ) -> list[tuple[int, int, float]]:
    """Pairs (t, o, d) with d <= limit: exact for small groups, greedy
    nearest-first for large ones (candidates from a grid of cells LIMIT
    wide when the rows' points, in tolerance units, are given)."""
    if n_t == 0 or n_o == 0:
        return []
    if pts is not None and n_t * n_o > 6400:
        # rows with no numeric point (NA values) match nothing here
        # two passes: close pairs in cells 2 units wide, then what is left
        # in cells LIMIT wide (few rows by then)
        out: list[tuple[int, int, float]] = []
        ti: set = set()
        oj: set = set()
        for width in (min(2.0, limit), limit):
            if width > 2.0 and (n_t - len(ti)) * (n_o - len(oj)) > 250000:
                break       # many rows far off: left as missing and extra
            cell: dict[tuple[int, int], list[int]] = {}
            for j, p in enumerate(pts[1]):
                if j in oj or p is None:
                    continue
                cell.setdefault((math.floor(p[0] / width), math.floor(p[1] / width)), []).append(j)
            cands = []
            for i, p in enumerate(pts[0]):
                if i in ti or p is None:
                    continue
                cx, cy = math.floor(p[0] / width), math.floor(p[1] / width)
                for dx in (-1, 0, 1):
                    for dy in (-1, 0, 1):
                        for j in cell.get((cx + dx, cy + dy), ()):
                            d = dist(i, j)
                            if d <= width:
                                cands.append((d, i, j))
            cands.sort()
            now: dict[int, tuple[int, float]] = {}
            for d, i, j in cands:
                if i in ti or j in oj:
                    continue
                ti.add(i)
                oj.add(j)
                now[i] = (j, d)
            _rechain(cands, now, ti, oj)
            out += [(i, j, d) for i, (j, d) in now.items()]
        return out
    if n_t <= 80 and n_o <= 80:
        big = limit * 10 + 1e6
        cost = [[min(dist(i, j), big) for j in range(n_o)] for i in range(n_t)]
        out = []
        for i, j in hungarian(cost):
            if cost[i][j] <= limit:
                out.append((i, j, cost[i][j]))
        return out
    cands = []
    for i in range(n_t):
        for j in range(n_o):
            d = dist(i, j)
            if d <= limit:
                cands.append((d, i, j))
    cands.sort()
    ti, oj = set(), set()
    out = []
    for d, i, j in cands:
        if i in ti or j in oj:
            continue
        ti.add(i)
        oj.add(j)
        out.append((i, j, d))
    return out


# ------------------------------------------------------------------ rows
def output_rows(g: dict[str, Any]) -> list[Row]:
    """The rows of one graph of pdfgraph2csv's JSON (columnar "data")."""
    data = g.get("data") or {}
    plain = [len(v) for c, v in data.items() if isinstance(v, list) and c not in RANGE_COLS]
    if plain:
        n = max(plain)
    else:
        rl = [len(v) for c, v in data.items() if isinstance(v, list) and v and isinstance(v[0], list)]
        n = max(rl) if rl else (1 if data else 0)
    rows = []
    for i in range(n):
        r: Row = {}
        for c, v in data.items():
            if c in RANGE_COLS:
                per = isinstance(v, list) and len(v) == n and (v and (isinstance(v[0], list) or v[0] is None))
                r[c] = v[i] if per else v
            else:
                r[c] = v[i] if isinstance(v, list) else v
        rows.append(r)
    out = []
    for r in rows:
        sym = str(r.get("symbol") or "")
        f = r.get("filled")
        if isinstance(f, bool) and sym in MARKER_SHAPES and sym not in ("plus", "cross", "asterisk", "x"):
            sym = ("filled-" if f else "open-") + sym
        # a range ("min,max" in the CSV) stands for the value where there is one
        x = r.get("x_range")
        if x is None:
            x = r.get("x_coord")
        if x is None:
            x = r.get("x_cat")
        y = r.get("y_range")
        if y is None:
            y = r.get("y_coord")
        if y is None:
            y = r.get("y_cat")
        if y is None and r.get("y_right") is not None:
            y = r.get("y_right")
        val = r.get("z_coord")
        if val is None:
            val = r.get("value")
        out.append({"symbol": sym, "series": r.get("series") or "", "legend": bool(r.get("legend_key")),
                    "x": x, "y": y, "y_right": r.get("y_right"), "value": val,
                    "y_err": r.get("y_err"), "x_err": r.get("x_err"), "y_base": r.get("y_base"),
                    "group": r.get("group"), "axis": r.get("axis"), "x_top": r.get("x_top"),
                    "made_by": r.get("made_by"), "x_bounds": r.get("x_bounds"), "y_bounds": r.get("y_bounds")})
    return out


STATED_MAX = 3.0   # tolerance units: a reading within its own stated bounds, up to 3 (seed 18's da05971e2e5b redrawn: 2.1)


def within_stated(t: Row, o: Row, d: float) -> bool:
    """Does the reading state how far it may be off - a scale placed by its
    labels alone, no ticks - and lie so near the truth?  Labels a few
    points high are set to whole pixels (seed 18's da05971e2e5b redrawn:
    matplotlib's 5.5 pt numbers 0.4 pt off their middles)."""
    if d > STATED_MAX:
        return False
    for ax in ("x", "y"):
        b, v = o.get(ax + "_bounds"), as_num(t[ax])
        if not isinstance(b, list) or len(b) != 2 or v is None or None in b or not min(b) <= v <= max(b):
            return False
    return True


def family(sym: str) -> str:
    if sym == "marker":
        return "marker"
    if sym == "filled-arrow" or sym.endswith("arrow"):
        return "arrow"
    base = sym.split("-", 1)[1] if sym.startswith(("filled-", "open-")) else sym
    if base in MARKER_SHAPES:
        return "marker"
    return sym


def fold(s: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", str(s)).split()).strip().lower()


def minor_fold(s: str) -> str:
    t = unicodedata.normalize("NFKD", fold(s))
    return re.sub(r"[^a-z0-9]", "", "".join(ch for ch in t if not unicodedata.combining(ch)))


def as_num(v: Any) -> float | None:
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v) if math.isfinite(float(v)) else None
    if isinstance(v, str):
        try:
            return float(v.replace("−", "-"))
        except ValueError:
            return None
    return None


# ------------------------------------------------------------ categories
LONG_NAME = 24     # a name long enough to run off the page's edge ("Configuration Ant with a rather long name")


def map_categories(truth_names: Sequence[str], out_names: Sequence[str], outlined: bool,
                   diffs: list[Diff], gi: int, axis: str) -> dict[str, str]:
    """Output name -> truth name; differences recorded."""
    mapping: dict[str, str] = {}
    t_left = list(truth_names)
    o_left = list(dict.fromkeys(out_names))
    for test in (fold, minor_fold):
        for t in list(t_left):
            for o in list(o_left):
                on, tn = as_num(o), as_num(t)
                if test(o) == test(t) or (on is not None and tn is not None and abs(on - tn) < 1e-9):
                    mapping[o] = t
                    t_left.remove(t)
                    o_left.remove(o)
                    if test is minor_fold and fold(o) != fold(t):
                        diffs.append(diff("CATEGORY_NAME_MINOR", gi, axis, t, o))
                    break
    wrong: list[tuple[str, str | None]] = []
    limit: list[tuple[str, str]] = []
    if t_left and o_left and len(t_left) == len(o_left):
        for t, o in zip(t_left, o_left):
            mapping[o] = t
            # (a long name cut off at the page's edge: numbered when what is
            # left of the names is alike, else its end or start - seed 20's
            # 4ec4678ec975 "ather long name", 8c8a9c843440)
            # (or one the drawing tool left out for want of room, numbered by
            # its place among names that were read: seed 25's 4a33854c69bf)
            if o == f"#{list(truth_names).index(t) + 1}" and len(mapping) > len(truth_names) / 2 or \
                    (outlined or len(t) >= LONG_NAME) and re.fullmatch(r"#\d+", str(o)) or \
                    len(t) >= LONG_NAME and len(fold(o)) >= 3 and (fold(t).endswith(fold(o)) or fold(t).startswith(fold(o))):
                limit.append((t, o))
            else:
                wrong.append((t, o))
        t_left, o_left = [], []
    wrong += [(t, None) for t in t_left]
    if limit:
        diffs.append(diff("EXPECTED_LIMIT", gi, axis, [t for t, _o in limit[:5]], [o for _t, o in limit[:5]],
                          note="outlined names unread, names cut off at the page's edge, or left out", count=len(limit)))
        diffs[-1]["limit"] = "names_numbered"
    if wrong:       # one difference per axis, its count the names wrong
        missing = sum(1 for _t, o in wrong if o is None)
        diffs.append(diff("CATEGORY_NAME", gi, axis, [t for t, _o in wrong[:5]], [o for _t, o in wrong[:5]],
                          note="%d of %d names wrong%s" % (len(wrong), len(truth_names),
                                                           ", %d not found" % missing if missing else ""),
                          count=len(wrong)))
    return mapping


def diff(cls: str, graph: int | None, group: Any, expected: Any, got: Any,
         excess: float | None = None, note: str = "", count: int = 1) -> Diff:
    d: Diff = {"class": cls, "severity": SEVERITY.get(cls, "error"), "graph": graph,
               "group": group, "expected": expected, "got": got, "count": count}
    if excess is not None:
        d["excess"] = round(excess, 3)
    if note:
        d["note"] = note
    return d


# ---------------------------------------------------------------- values
def symlog(v: float) -> float:
    """A value's place on matplotlib's symlog scale (linear to 1, then a
    power of ten a unit)."""
    return v if abs(v) <= 1 else math.copysign(1 + math.log10(abs(v)), v)


class Scale:
    def __init__(self, tol: dict[str, float], axes: dict[str, str]) -> None:
        self.tol = tol
        self.axes = axes

    def d1(self, ax: str, t: Any, o: Any) -> float:
        """Distance in tolerance units (0 equal; inf incomparable)."""
        if isinstance(t, list) or isinstance(o, list):
            if not (isinstance(t, list) and isinstance(o, list)) or len(t) != len(o):
                if isinstance(t, list) and isinstance(o, str) and "," in o:
                    o = [as_num(p) for p in o.split(",")]
                    if None in o:
                        return math.inf
                else:
                    return math.inf
            return max(self.d1(ax, a, b) for a, b in zip(t, o)) if t else 0.0
        tn, on = as_num(t), as_num(o)
        if isinstance(t, str) and not (tn is not None and on is not None):
            return 0.0 if o is not None and fold(o) == fold(t) else math.inf
        if tn is None or on is None:
            return math.inf
        tol = self.tol.get(ax) or 1e-9
        if self.axes.get(ax) == "symlog":
            return abs(symlog(on) - symlog(tn)) / tol
        if self.axes.get(ax) == "log" or self.tol.get(ax + "_log"):
            if tn <= 0 or on <= 0:
                return math.inf
            return abs(math.log10(on) - math.log10(tn)) / tol
        return abs(on - tn) / tol

    def bar_end(self, ax: str, t: Any, o: Any, base: Any) -> Any:
        """A bar written as its range "foot,top" is the bar of its top when
        its foot is the truth's foot (0, or the segment below)."""
        if isinstance(o, list) and len(o) == 2 and not isinstance(t, list) and as_num(t) is not None:
            foot = as_num(base) if base is not None else 0.0
            for end, other in ((o[1], o[0]), (o[0], o[1])):
                if as_num(other) is not None and self.d1(ax, foot, other) <= 1:
                    return end
        return o

    def point(self, r: Row, right: bool = False) -> tuple[float, float] | None:
        """The row's numeric coordinates in tolerance units (0 for a
        category), or None."""
        out = []
        for ax in ("x", "y"):
            v = r[ax]
            if ax == "y" and right and r.get("y_right") is not None:
                v = r["y_right"]
            if isinstance(v, str) and as_num(v) is None:
                out.append(0.0)
                continue
            n = as_num(v)
            if n is None:
                return None
            tol = self.tol.get("y_right" if (ax == "y" and right and "y_right" in self.tol) else ax) or 1e-9
            if self.axes.get(ax) == "log":
                if n <= 0:
                    return None
                n = math.log10(n)
            elif self.axes.get(ax) == "symlog":
                n = symlog(n)
            out.append(n / tol)
        return (out[0], out[1])

    def dist(self, t: Row, o: Row) -> float:
        if family(t["symbol"]) == "bar":
            o = dict(o, x=self.bar_end("x", t["x"], o["x"], t.get("x_base")),
                     y=self.bar_end("y", t["y"], o["y"], t.get("y_base")))
        dx = self.d1("x", t["x"], o["x"])
        ty = t["y"]
        oy = o["y"]
        if t.get("axis") == "right" and o.get("y_right") is not None:
            oy = o["y_right"]
        ax_y = "y_right" if t.get("axis") == "right" and "y_right" in self.tol else "y"
        dy = self.d1(ax_y, ty, oy)
        d = max(dx, dy)
        if "value" in t and "value" in self.tol:
            dv = self.d1("value", t["value"], o.get("value")) if o.get("value") is not None else 0.0
            d = max(d, dv)
        return d


def _along_x(trows: list[Row]) -> dict[tuple[Any, Any], tuple[list[int], dict[int, int]]]:
    """The rows of each series (and symbol) with numbers for x and y, in the
    order of their x, and each row's place there: made once for all of a
    graph's rows (seed 21's 752f73689521, 5000 points a series, sorted
    again for each missing one: over the time limit)."""
    out: dict[tuple[Any, Any], tuple[list[int], dict[int, int]]] = {}
    for j, r in enumerate(trows):
        if as_num(r["x"]) is not None and as_num(r["y"]) is not None:
            out.setdefault((r.get("series"), r["symbol"]), ([], {}))[0].append(j)
    for same, place in out.values():
        same.sort(key=lambda j: as_num(trows[j]["x"]) or 0.0)
        place.update((j, k) for k, j in enumerate(same))
    return out


def _between(trows: list[Row], i: int, sc: Scale, along: dict[tuple[Any, Any], tuple[list[int], dict[int, int]]]) -> bool:
    """Is truth row i, a vertex of a line, on the straight line between the
    vertices before and after it in its series (within a tenth of the
    tolerance), or level with one of them (a step's)?"""
    same, place = along.get((trows[i].get("series"), trows[i]["symbol"]), ([], {}))
    if i not in place:
        return False
    k = place[i]
    if not 0 < k < len(same) - 1:
        return False
    pts = []
    for j in (same[k - 1], i, same[k + 1]):
        p = []
        for ax in ("x", "y"):
            v = as_num(trows[j][ax]) or 0.0
            log = sc.axes.get(ax) == "log"
            if log and v <= 0:
                return False
            p.append(math.log10(v) if log else v)
        pts.append(p)
    (x0, y0), (x1, y1), (x2, y2) = pts
    if y1 in (y0, y2) and y0 != y2:
        return True
    if x2 == x0:
        return False
    at = y0 + (y2 - y0) * (x1 - x0) / (x2 - x0)
    return abs(at - y1) <= 1e-6 * max(abs(y2 - y0), abs(y1 - y0), 1e-12) or (
        sc.axes.get("y") != "log" and abs(at - y1) <= 0.1 * (sc.tol.get("y") or 0.0))


def month_axis(truth: dict[str, Any], og: dict[str, Any], ax: str) -> int | None:
    """A date axis read without its year: labels of months alone ("Jan
    Feb Mar", ggplot2's and pgfplots' labels of a span within a year),
    which pdfgraph2csv reads as months counted from January (0) of the
    first year shown, each month between its own ticks.  The comparer
    cannot compare a year the page does not show (the user's answer of
    2026-12-18): it compares months.  The truth's decimal years are
    month-based (year + (month + day fraction) / 12): months = (x - first)
    x 12.  The first year, else None."""
    if truth["axes"].get(ax) != "date":
        return None
    labels = ((og.get("axes") or {}).get(ax) or {}).get("labels") or {}
    if labels.get("kind") != "month":
        return None
    xs = [as_num(r.get(ax)) for r in truth["rows"]]
    xs = [v for v in xs if v is not None]
    return math.floor(min(xs)) if xs else None


# ------------------------------------------------------------- one graph
NAME_NEAR = 0.01          # a number naming a category: within this share of the names' smallest gap
MOVED_NEAR = 3.0          # tolerance units: a moved point still agrees on an axis within this
MOVED_SHARE = 0.6         # the share of the missing points agreeing so on one axis
MOVED_SAMPLE = 200        # missing points looked at (and twice this of the extra ones)


def moved_axis(sc: Scale, ts: list[Row], os_: list[Row]) -> str:
    """The axis on which points both missing (`ts`) and extra (`os_`) are
    off: "x" when most missing points have an extra one level with them in
    y (the x axis misread), "y" the other way round, else "x and y" (seed 6
    bundle: the "rows moved" of a misread axis)."""
    ts = ts[:: max(1, len(ts) // MOVED_SAMPLE)]
    os_ = os_[:: max(1, len(os_) // (2 * MOVED_SAMPLE))]

    def value(o: Row, t: Row, ax: str) -> Any:
        return o["y_right"] if ax == "y" and t.get("axis") == "right" and o.get("y_right") is not None else o[ax]

    def share(ax: str) -> float:
        return sum(1 for t in ts if any(sc.d1(ax, t[ax], value(o, t, ax)) <= MOVED_NEAR for o in os_)) / max(1, len(ts))
    x_ok, y_ok = share("x"), share("y")
    if x_ok >= MOVED_SHARE and x_ok >= y_ok:
        return "y"
    if y_ok >= MOVED_SHARE:
        return "x"
    return "x and y"


def cat_axes(truth: dict[str, Any]) -> list[str]:
    return [ax for ax in ("x", "y") if truth["axes"].get(ax) == "category"]


NAMELESS = 0.05        # a graph without the panel's name costs this more, less than one row in twenty misread


def graph_cost(truth: dict[str, Any], og: dict[str, Any], orows: list[Row]) -> float:
    rows = [r for r in truth["rows"] if not r.get("optional")]
    if not rows:
        return 0.5
    if not orows:
        return 1.0
    sc = Scale(truth["tolerance"], truth["axes"])
    step = max(1, len(rows) // 40)
    sample = rows[::step]
    osample = orows[:: max(1, len(orows) // 2000)]
    cats = cat_axes(truth)
    hit = 0
    for t in sample:
        for o in osample:
            ok = True
            for ax in ("x", "y"):
                if ax in cats:
                    continue
                if sc.d1(ax, t[ax], o[ax] if not (ax == "y" and t.get("axis") == "right" and
                                                  o.get("y_right") is not None) else o["y_right"]) > 3:
                    ok = False
                    break
            if ok:
                hit += 1
                break
    cost = 1.0 - hit / len(sample)
    oax = og.get("axes") or {}
    for ax in ("x", "y"):
        tk = truth["axes"].get(ax)
        ok_ = (oax.get(ax) or {}).get("scale")
        if tk == "category" and ok_ not in ("category", "nominal", None) and not cats:
            cost += 0.3
    if len(orows) and abs(len(orows) - len(rows)) > max(len(rows), 1):
        cost += 0.2
    return cost


# routes through an SVG converter, Poppler, cairo and ReportLab, which leave out a filled rectangle of no height (seed 25: b2a0cd7a248e, 107eae5f2203)
FLAT_LEFT_OUT = ("svg", "pdftocairo", "cairo", "outlined", "reportlab")
HIDDEN_BAR = 0.5   # a bar whose longer arm is within half the marker's size is hidden under it
# (and its outline: an arm ending within 0.5 pt past the marker's edge shows
# too little to be told from it - pdf-stress bundle of 2026-12-16, seed 12,
# b16153d704cb's pgfplots arm of 2.1 pt and 3da042a339d8's of 2.2 pt from
# the middle of open dots 4 pt across)
HIDDEN_EDGE_PT = 0.5


def _arm_pt(t: Row, end: str, oax: dict[str, Any]) -> float | None:
    """The length on the page, in points, of the arm of truth row t's
    error bar that ends at t[end], by the output's y fit (value = a * page
    + b; log10 of it on a log scale); None without a fit."""
    y = oax.get("y") or {}
    a = (y.get("fit") or {}).get("a")
    if not a:
        return None
    if y.get("scale") == "linear":
        return abs(t[end] - t["y"]) / abs(a)
    if y.get("scale") == "log" and t[end] > 0 and t["y"] > 0:
        # (pdf-stress bundle of 2026-12-16, seed 12, cad2f0a2ba70: pgfplots'
        # bars of 8% on a log axis, 1 pt under dots of 4 pt)
        return abs(math.log10(t[end]) - math.log10(t["y"])) / abs(a)
    return None


def hidden_bar(t: Row, truth: dict[str, Any], oax: dict[str, Any]) -> bool:
    """Is truth row t's error bar hidden under its marker: its longer arm,
    in points on the page (the output's y fit), no longer than HIDDEN_BAR
    of the marker's size?  (pdf-stress bundle of 2026-12-16, seed 10:
    3c92eb385de2's Octave bar of 0.3 pt under its dot; 5f52fb3c5df7's
    matplotlib bars of 0.5 pt in panels at half size.)  Only for a truth
    that gives the marker's size (from 2026-12-16)."""
    size = truth.get("marker_pt")
    lo, hi = _arm_pt(t, "y_low", oax), _arm_pt(t, "y_high", oax)
    return bool(size) and lo is not None and hi is not None and max(lo, hi) <= HIDDEN_BAR * size + HIDDEN_EDGE_PT


def hidden_arm(t: Row, truth: dict[str, Any], oax: dict[str, Any], end: str) -> bool:
    """Is one arm of truth row t's error bar (end "y_low" or "y_high")
    hidden under its marker, as hidden_bar judges a whole bar?  Its end
    may then be read at the marker's centre (pdf-stress bundle of
    2026-12-16, seed 12, 10b5b795ddf5: pgfplots' lower arm of 1.7 pt under
    a dot of 4 pt, the upper arm read)."""
    size = truth.get("marker_pt")
    arm = _arm_pt(t, end, oax)
    return bool(size) and arm is not None and arm <= HIDDEN_BAR * size + HIDDEN_EDGE_PT


LEGEND_PAD = 0.75      # a legend's box reaches 0.75 of its keys' spacing beyond their middles (ggplot2: 0.82)
LEGEND_TEXT = 4.0      # and its names 4 spacings right of them


LEGEND_CHAR = 0.25     # or, long ones, a quarter of a spacing a letter (seed 13's 9955e8d45ed6: 33 letters, 8.2 spacings)


def _under_legend(trows: list[Row], orows: list[Row], sc: Scale) -> list[int]:
    """The truth's markers that lie under the legend drawn inside the plot,
    judged by its keys as read (two or more in a column on numeric axes):
    a legend's opaque box hides them (seed 20's e55731a57c5d and
    de7686dd7475: ggplot2's legend.position inside, two points of 21)."""
    keys = [(as_num(r["x"]), as_num(r["y"])) for r in orows if r["legend"]]
    ks = [(x, y) for x, y in keys if x is not None and y is not None]
    if len(ks) < 2 or max(sc.d1("x", ks[0][0], x) for x, _ in ks) > 1:
        return []
    kx, ys = ks[0][0], sorted(y for _, y in ks)
    gap = min(sc.d1("y", a, b) for a, b in zip(ys, ys[1:]))
    text = max(LEGEND_TEXT, LEGEND_CHAR * max((len(str(r["series"] or "")) for r in orows if r["legend"]), default=0))
    out = []
    for i, r in enumerate(trows):
        x, y = as_num(r["x"]), as_num(r["y"])
        if x is None or y is None or family(r["symbol"]) != "marker" or isinstance(r["x"], str):
            continue
        dx = sc.d1("x", kx, x)
        dy = 0.0 if ys[0] <= y <= ys[-1] else min(sc.d1("y", ys[0], y), sc.d1("y", ys[-1], y))
        if dy <= LEGEND_PAD * gap and dx <= (text if x > kx else LEGEND_PAD) * gap:
            out.append(i)
    return out


def _under_inset(trows: list[Row], og: dict[str, Any], insets: list[list[float]]) -> list[int]:
    """The truth's markers of a graph that lie under an inset drawn over
    it (its box `insets`, on the page), by the graph's x and y fits: the
    inset's white box hides them (seed 20's 0f43d1ef8de0 and afbc04a59d80,
    one point of seven each).  Linear and log axes only."""
    fits = []
    for ax in ("x", "y"):
        a = (og.get("axes") or {}).get(ax) or {}
        fit = a.get("fit") or {}
        if a.get("scale") not in ("linear", "log", "log10") or not fit.get("a") or fit.get("b") is None:
            return []
        fits.append((fit["a"], fit["b"], a["scale"] != "linear"))
    out = []
    for i, r in enumerate(trows):
        at = []
        for v, (a, b, log) in zip((as_num(r["x"]), as_num(r["y"])), fits):
            if v is None or (log and v <= 0):
                break
            at.append(((math.log10(v) if log else v) - b) / a)
        if len(at) == 2 and family(r["symbol"]) == "marker" and any(
                q[0] < at[0] < q[2] and q[1] < at[1] < q[3] for q in insets):
            out.append(i)
    return out


def compare_graph(gi: int, truth: dict[str, Any], og: dict[str, Any], orows: list[Row],
                  outlined: bool, diffs: list[Diff], drawn_once: bool = False) -> None:
    """The differences of output graph og (rows `orows`) from truth graph
    number gi.  `drawn_once`: pdfgraph2csv says the producer draws points
    at one place once (its warning), so a duplicate point may be one row."""
    first = len(diffs)
    wrong: list[Any] = []       # the made_by of the output rows that are wrong (extra or another symbol)
    moved: dict[str, str] = {}  # family -> the axis its points missing and extra are off on
    _compare_graph(gi, truth, og, orows, outlined, diffs, wrong, moved, drawn_once)
    for d in diffs[first:]:
        add_cause(d, og, wrong)
    # (rows of one family both missing and extra: points found but placed
    # wrong - a value or scale misread, not markers made up or lost; both
    # named so, apart from extra rows alone - seed 6 bundle, where they made
    # "ROW_EXTRA | rows find_symbols" and "ROW_MISSING | chart marker_chart"
    # of the same cases)
    for d in diffs[first:]:
        if d["class"] in ("ROW_MISSING", "ROW_EXTRA") and d["severity"] == "error" and any(
                e["class"] == ("ROW_EXTRA" if d["class"] == "ROW_MISSING" else "ROW_MISSING")
                and e["group"] == d["group"] for e in diffs[first:]):
            d["step"] = "rows moved in " + moved.get(str(d["group"]), "x and y")
    fin = finished_by(og.get("chart_by"))
    exp = KIND_FINISH.get(truth.get("kind", ""))
    if fin and exp and fin not in exp and any(d["severity"] == "error" for d in diffs[first:]):
        diffs.append(diff("KIND_MISREAD", gi, truth["kind"], list(exp), fin, note="chart_by: " + og["chart_by"]))
        diffs[-1]["step"] = "chart " + fin


def _compare_graph(gi: int, truth: dict[str, Any], og: dict[str, Any], orows: list[Row],
                   outlined: bool, diffs: list[Diff], wrong: list[Any], moved: dict[str, str],
                   drawn_once: bool = False) -> None:
    sc = Scale(truth["tolerance"], truth["axes"])
    oax = og.get("axes") or {}
    # axis kinds
    for ax in ("x", "y"):
        tk = truth["axes"].get(ax)
        oa = oax.get(ax) or {}
        scale = oa.get("scale")
        if tk is None or scale is None:
            continue
        numeric_names = tk == "category" and all(as_num(c) is not None for c in truth.get("categories", []))
        if tk == "category" and scale not in ("category", "nominal") and not numeric_names and \
                not (ax == "y" and truth.get("y_categories") is None and truth["kind"] not in
                     ("hbar", "arrow", "dumbbell", "heat", "heatp")):
            diffs.append(diff("AXIS_KIND", gi, ax, "category", scale))
        elif tk in ("numeric", "date", "symlog") and scale in ("category", "nominal"):
            diffs.append(diff("AXIS_KIND", gi, ax, tk, scale))
        elif tk == "log" and scale == "linear" and (oa.get("ticks") or {}).get("count") == 2 and (oa.get("labels") or {}).get("texts"):
            # (two labels and no other tick: linear, nothing on the page
            # says otherwise - the user's rule; seed 25's 6494ee466bec)
            diffs.append(diff("EXPECTED_LIMIT", gi, ax, "log", scale, note="a log axis of two ticks, read as linear"))
            diffs[-1]["limit"] = "two_ticks"
            return
        elif tk == "log" and scale not in ("log", "log10") and scale not in ("category",):
            diffs.append(diff("AXIS_KIND", gi, ax, "log", scale))
    # categories
    trows = [dict(r) for r in truth["rows"]]
    # (a date axis read as months without a year: the truth in those months)
    for ax in ("x", "y"):
        first = month_axis(truth, og, ax)
        if first is None:
            continue
        for r in trows:
            v = as_num(r.get(ax))
            if v is not None and not isinstance(r.get(ax), str):
                r[ax] = (v - first) * 12.0
        sc = Scale(dict(sc.tol, **{ax: (sc.tol.get(ax) or 1e-9) * 12.0}), sc.axes)
    # (the truth's rows name a category as drawn, a multi-line name with its
    # line breaks, the category list with spaces: compared as the list;
    # bundle 2026-12-15, ROW_MISSING and ROW_EXTRA of names=multi)
    for r in trows:
        for ax in ("x", "y"):
            if isinstance(r.get(ax), str):
                r[ax] = r[ax].replace("\n", " ")
    for ax in cat_axes(truth):
        names = truth["y_categories"] if (ax == "y" and truth.get("y_categories")) else truth["categories"]
        if not names:
            continue
        onames = [str(o[ax]) for o in orows if isinstance(o[ax], str)]
        # (numbers naming the categories may come back as numbers, on a
        # numeric axis: they name them all the same - bundle of 2026-12-15,
        # seed 2, 427cc88e51f8's years under violins)
        # (within 1% of the names' smallest gap: read off a numeric axis
        # they carry its error, 2013.00001 for "2013" - seed 6 bundle,
        # 081766f7a375, names=numeric passing 16%)
        numbers = [as_num(c) for c in names]
        gaps = [b - a for a, b in zip(sorted(n for n in numbers if n is not None),
                                      sorted(n for n in numbers if n is not None)[1:]) if b > a]
        near = NAME_NEAR * (min(gaps) if gaps else 1.0)

        def named(v: Any, names: Sequence[str] = names, numbers: list[float | None] = numbers,
                  near: float = near) -> str | None:
            if not isinstance(v, (int, float)) or isinstance(v, bool):
                return None
            best = min(((abs(float(v) - n), c) for c, n in zip(names, numbers) if n is not None), default=None)
            return best[1] if best is not None and best[0] <= near else None
        if all(n is not None for n in numbers):
            onames += [nm for nm in (named(o[ax]) for o in orows) if nm is not None]
        cats = (oax.get(ax) or {}).get("categories")
        if isinstance(cats, list):
            onames = [str(c) for c in cats if c is not None] + onames
        m = map_categories(names, onames, outlined, diffs, gi, ax)
        for o in orows:
            if isinstance(o[ax], str) and o[ax] in m:
                o[ax] = m[o[ax]]
            elif named(o[ax]) is not None:
                o[ax] = named(o[ax])
    # axis scale: a systematic offset or factor
    for ax in ("x", "y"):
        if ax in cat_axes(truth) or truth["axes"].get(ax) == "symlog":
            continue
        tv = sorted(v for v in (as_num(r[ax]) for r in trows if not r.get("optional")
                                and r.get("axis") != "right") if v is not None)
        ov = sorted(v for v in (as_num(r[ax]) for r in orows if r.get("axis") != "right") if v is not None)
        if len(tv) >= 3 and len(tv) == len(ov):
            logax = truth["axes"].get(ax) == "log"
            if logax and (min(tv) <= 0 or min(ov) <= 0):
                continue
            ft = [math.log10(v) for v in tv] if logax else tv
            fo = [math.log10(v) for v in ov] if logax else ov
            mt, mo = statistics.fmean(ft), statistics.fmean(fo)
            var = sum((a - mt) ** 2 for a in ft)
            if var <= 0:
                continue
            slope = sum((a - mt) * (b - mo) for a, b in zip(ft, fo)) / var
            icpt = mo - slope * mt
            tol = sc.tol.get(ax, 1e-9)
            resid = max(abs(b - (slope * a + icpt)) for a, b in zip(ft, fo))
            off = max(abs(b - a) for a, b in zip(ft, fo))
            if resid <= 2 * tol and off > 5 * tol and 0.01 < abs(slope) < 100:
                diffs.append(diff("AXIS_SCALE", gi, ax, "identity",
                                  "{} = {:.6g} * truth + {:.6g}".format("log10(out)" if logax else "out",
                                                                slope, icpt),
                                  excess=off / tol))
                for r in orows:     # judge the rest as if the scale were right
                    v = as_num(r[ax])
                    if v is None or r.get("axis") == "right":
                        continue
                    if logax and v > 0:
                        r[ax] = 10 ** ((math.log10(v) - icpt) / slope)
                    elif not logax:
                        r[ax] = (v - icpt) / slope
    # rows by (family, category)
    cats = cat_axes(truth)

    clipped = any(r.get("optional") == "beyond_plot" for r in truth["rows"])
    # (the plot's edges, where the clipped bars' ends are given)
    beyond = [r for r in truth["rows"] if r.get("optional") == "beyond_plot"]
    edge_hi = max((r["y_high"] for r in beyond if "y_high" in r), default=None)
    edge_lo = min((r["y_low"] for r in beyond if "y_low" in r), default=None)

    def key(r: Row) -> tuple[Any, ...]:
        return (family(r["symbol"]),) + tuple(str(r[ax]) for ax in cats)

    def pts_for(tis: list[int], ojs: list[int]) -> Any:
        """Grid points for assign(), each on the scale its row belongs to."""
        return ([sc.point(trows[i], trows[i].get("axis") == "right") for i in tis],
                [sc.point(orows[j], orows[j].get("y_right") is not None) for j in ojs])

    tg: dict[tuple[Any, ...], list[int]] = {}
    og_: dict[tuple[Any, ...], list[int]] = {}
    for i, r in enumerate(trows):
        tg.setdefault(key(r), []).append(i)
    for j, r in enumerate(orows):
        og_.setdefault(key(r), []).append(j)
    t_done, o_done = set(), set()
    offs: dict[str, list[float]] = {}
    sym_bad: dict[str, list[str]] = {}
    err_bad: dict[str, list[float]] = {}
    hidden = 0                    # error bars hidden under their markers (hidden_bar)
    series_pairs, series_bad = 0, 0
    exp_series = truth.get("series")
    for k, tis in tg.items():
        ojs = og_.get(k, [])
        pairs = assign(len(tis), len(ojs), lambda a, b, tis=tis, ojs=ojs: sc.dist(trows[tis[a]], orows[ojs[b]]),
                       MATCH_MAX,
                       pts_for(tis, ojs))
        for a, b, d in pairs:
            ti, oj = tis[a], ojs[b]
            # (a line's vertex past the plot's edge beside the place where
            # the line is cut there: not the same vertex - seed 20's
            # 2526b176bddc)
            if d > 1 and trows[ti].get("optional") == "beyond_plot" and family(trows[ti]["symbol"]) == "line":
                o_done.add(oj)
                continue
            t_done.add(ti)
            o_done.add(oj)
            t, o = trows[ti], orows[oj]
            fam = family(t["symbol"])
            if d > 1 and not within_stated(t, o, d):
                offs.setdefault(fam, []).append(d)
            if fam == "marker" and t["symbol"] != "marker" and o["symbol"] != t["symbol"]:
                tf, _, ts = t["symbol"].partition("-") if t["symbol"].startswith(("filled-", "open-")) \
                    else ("", "", t["symbol"])
                of, _, os_ = o["symbol"].partition("-") if o["symbol"].startswith(("filled-", "open-")) \
                    else ("", "", o["symbol"])
                line_shape = os_ in ("plus", "cross", "asterisk", "x") or ts in ("plus", "cross")
                if (tf != of and not line_shape) or os_ not in SHAPE_SAME.get(ts, {ts}):
                    sym_bad.setdefault("{} -> {}".format(t["symbol"], o["symbol"]), []).append(str(t["x"]))
                    wrong.append(o.get("made_by"))
            # (an optional row's bar - a point beyond a clipped plot - is
            # optional with it: seed 10, 5f52fb3c5df7)
            if "y_low" in t and not t.get("optional"):
                e = o.get("y_err")
                if not isinstance(e, list) or len(e) != 2:
                    if hidden_bar(t, truth, oax):
                        hidden += 1
                    else:
                        err_bad.setdefault("missing", []).append(0.0)
                else:
                    # (an arm hidden under the marker may read at its centre)
                    dl = sc.d1("y", t["y_low"], e[0])
                    if dl > 1 and hidden_arm(t, truth, oax, "y_low"):
                        dl = min(dl, sc.d1("y", t["y"], e[0]))
                    dh = sc.d1("y", t["y_high"], e[1])
                    if dh > 1 and hidden_arm(t, truth, oax, "y_high"):
                        dh = min(dh, sc.d1("y", t["y"], e[1]))
                    # (an end stopped by the plot's edge may read where the
                    # whole bar ends: drawn whole and clipped - the other
                    # end's mirror image in cases made before it was kept, or
                    # anywhere past the edge for uneven bars: seed 21's 640e97ed4bb0)
                    uneven = clipped and "y_high_whole" not in t and "y_low_whole" not in t
                    if dl > 1 and uneven and t["y_low"] == edge_lo and e[0] < edge_lo:
                        dl = 0.0
                    if dh > 1 and uneven and t["y_high"] == edge_hi and e[1] > edge_hi:
                        dh = 0.0
                    if dl > 1 and clipped:
                        dl = min(dl, sc.d1("y", t.get("y_low_whole", 2 * t["y"] - t["y_high"]), e[0]))
                    if dh > 1 and clipped:
                        dh = min(dh, sc.d1("y", t.get("y_high_whole", 2 * t["y"] - t["y_low"]), e[1]))
                    de = max(dl, dh)
                    if de > 1:
                        err_bad.setdefault("off", []).append(de)
            if exp_series and t.get("series"):
                series_pairs += 1
                if fold(o["series"]) != fold(t["series"]):
                    series_bad += 1
        # (a duplicate truth point is one row per drawing of it: matched
        # one to one like any other - but a producer that draws points at
        # one place once gives one row for them all, drawn_once below)
    # (duplicates drawn once by their producer: a twin of a matched truth
    # point, at its place, is excused - EXPECTED_LIMIT drawn_once)
    # (and a line's vertex repeated: a polyline through one place twice
    # draws nothing more there - EXPECTED_LIMIT line_vertices)
    for lim, lines in (("drawn_once", False), ("line_vertices", True)):
        if lim == "drawn_once" and not drawn_once:
            continue
        once = [i for i, r in enumerate(trows) if i not in t_done and r.get("dup") and
                (family(r["symbol"]) == "line") == lines and any(
            j in t_done and trows[j].get("dup") and sc.dist(trows[i], trows[j]) <= 1 for j in range(len(trows)))]
        if once:
            t_done.update(once)
            diffs.append(diff("EXPECTED_LIMIT", gi, "points", len(once), 0, count=len(once),
                              note="a point drawn twice at one place reported once"))
            diffs[-1]["limit"] = lim
    # a line's vertex on the straight line between its neighbours (or, on
    # a level step, beside one of its value) may be merged away by the
    # program that wrote the PDF: cairo, Ghostscript and Qt draw a run of
    # collinear pieces as one (seed 20's 526d80c7794f, values 13, 28, 43;
    # d9cd8c198171's step; seed 18's 1ab4529bf7c4)
    along = _along_x(trows)
    merged = [i for i in range(len(trows)) if i not in t_done and family(trows[i]["symbol"]) == "line" and
              _between(trows, i, sc, along)]
    if merged:
        t_done.update(merged)
        diffs.append(diff("EXPECTED_LIMIT", gi, "points", len(merged), 0, count=len(merged),
                          note="a line's vertex on the line between its neighbours, merged by the PDF's writer"))
        diffs[-1]["limit"] = "line_vertices"
    # a bar whose value is where the value axis starts has no height, and is
    # not drawn (seed 20's e858567d0084: gnuplot's axis from 20, a bar of 20)
    flat = [i for i in range(len(trows)) if i not in t_done and family(trows[i]["symbol"]) == "bar" and any(
        ax not in cats and (vals := [v for v in ((oax.get(ax) or {}).get("labels") or {}).get("values") or () if v is not None]) and
        as_num(trows[i][ax]) == min(vals) and min(vals) != 0 for ax in (("x",) if truth["kind"] == "hbar" else ("y",)))]
    if flat:
        t_done.update(flat)
        diffs.append(diff("EXPECTED_LIMIT", gi, "points", len(flat), 0, count=len(flat),
                          note="a bar of no height, its value where the axis starts, is not drawn"))
        diffs[-1]["limit"] = "drawn_once"
    # nor is one of value 0, which SVG converters (WebKit, librsvg) and
    # Poppler leave out of what they write (stress scenario symlog-one-sided-bars)
    if any(w in str(truth.get("drawn_by", "")) for w in FLAT_LEFT_OUT):
        none = [i for i in range(len(trows)) if i not in t_done and family(trows[i]["symbol"]) == "bar" and
                any(ax not in cats and as_num(trows[i][ax]) == (as_num(trows[i].get(ax + "_base")) or 0.0) for ax in ("x", "y"))]
        if none:
            t_done.update(none)
            diffs.append(diff("EXPECTED_LIMIT", gi, "points", len(none), 0, count=len(none), note="a bar of value 0 left out by the PDF's writer"))
            diffs[-1]["limit"] = "drawn_once"
    # a marker wholly under an opaque legend box is not seen
    under = [i for i in {*_under_legend(trows, output_rows(og), sc), *_under_inset(trows, og, og.get("_insets") or [])}
             if i not in t_done]
    if under:
        t_done.update(under)
        # (a hidden marker's error bar, seen past the box, is a lone one:
        # seed 21's 86d30b826467)
        o_done.update(j for j, r in enumerate(orows) if r["symbol"] == "errorbar" and j not in o_done and any(
            sc.d1("x", trows[i]["x"], r["x"]) <= 1 and isinstance(r.get("y_err"), list) and
            r["y_err"][0] <= trows[i]["y"] <= r["y_err"][1] for i in under))
        diffs.append(diff("EXPECTED_LIMIT", gi, "points", len(under), 0, count=len(under),
                          note="markers under the legend's or an inset's box, drawn over them"))
        diffs[-1]["limit"] = "under_legend"
    # rows left: matched across families are symbol differences
    t_left = [i for i, r in enumerate(trows) if i not in t_done and not r.get("optional")]
    o_left = [j for j in range(len(orows)) if j not in o_done]
    if t_left and o_left:
        pairs = assign(len(t_left), len(o_left),
                       lambda a, b: (sc.dist(trows[t_left[a]], orows[o_left[b]])
                                     if all(str(trows[t_left[a]][ax]) == str(orows[o_left[b]][ax]) for ax in cats)
                                     else math.inf), 1.0, pts_for(t_left, o_left))
        for a, b, _d in pairs:
            t, o = trows[t_left[a]], orows[o_left[b]]
            # (another reading the truth allows: a spike read as a stem or
            # a bar - cases, kind spike)
            if family(o["symbol"]) in t.get("also", ()):
                continue
            sym_bad.setdefault("{} -> {}".format(family(t["symbol"]), o["symbol"]), []).append(str(t["x"]))
            wrong.append(o.get("made_by"))
        used_t = {t_left[a] for a, _b, _d in pairs}
        used_o = {o_left[b] for _a, b, _d in pairs}
        t_left = [i for i in t_left if i not in used_t]
        o_left = [j for j in o_left if j not in used_o]
    # optional truth rows (clipped points, outliers) may match leftovers
    opt_all = [i for i, r in enumerate(trows) if r.get("optional")]
    opt_matched: set[int] = set()
    if o_left:
        opt = [i for i in opt_all if i not in t_done]
        pairs = assign(len(opt), len(o_left), lambda a, b: sc.dist(trows[opt[a]], orows[o_left[b]]), 1.0,
                       pts_for(opt, o_left))
        used_o = {o_left[b] for _a, b, _d in pairs}
        o_left = [j for j in o_left if j not in used_o]
        opt_matched = {opt[a] for a, _b, _d in pairs}
    # (how many optional points of each reason came back - values beyond
    # the plot, lone line vertices, letter-value outliers: a change of rule
    # shows as a change in these counts; the truth's "optional" names the
    # reason, True in cases made before 2026-12-16)
    reasons: dict[str, list[int]] = {}
    for i in opt_all:
        why = trows[i]["optional"]
        reasons.setdefault(why if isinstance(why, str) else "optional", []).append(i)
    found_set = set(t_done) | opt_matched
    for why, ids in sorted(reasons.items()):
        got = sum(1 for i in ids if i in found_set)
        diffs.append(diff("EXPECTED_LIMIT", gi, "optional rows", len(ids), got, count=len(ids),
                          note="%d of %d reported" % (got, len(ids))))
        diffs[-1]["limit"] = why
    n_exp = max(1, sum(1 for r in trows if not r.get("optional")))
    for fam, ds in sorted(offs.items()):
        diffs.append(diff("VALUE_OFF", gi, fam, "within tolerance", "%d rows off" % len(ds),
                          excess=statistics.median(ds), note=f"max excess {max(ds):.3g}", count=len(ds)))
    for what, xs in sorted(sym_bad.items()):
        diffs.append(diff("SYMBOL", gi, what.split(" -> ")[0], what.split(" -> ")[0], what.split(" -> ")[1],
                          count=len(xs), note="at " + ", ".join(xs[:3])))
    if hidden:
        diffs.append(diff("EXPECTED_LIMIT", gi, "error bars", hidden, 0, count=hidden,
                          note="error bars hidden under their markers"))
        diffs[-1]["limit"] = "hidden_bar"
    for what, ds in sorted(err_bad.items()):
        diffs.append(diff("VALUE_OFF", gi, "error bars", "error bar ends", what, count=len(ds),
                          excess=statistics.median(ds) if what == "off" else None))
    if exp_series:
        snames = {fold(r["series"]) for r in orows if r["series"]}
        for leg in og.get("legend", {}).get("entries", []) or []:
            if leg.get("label"):
                snames.add(fold(leg["label"]))
        missing = [nm for nm in exp_series if fold(nm) not in snames]
        if missing:
            diffs.append(diff("SERIES_NAME", gi, "legend", exp_series, sorted(snames)[:10],
                              note="not found: " + ", ".join(missing[:5]), count=len(missing)))
        elif series_pairs and series_bad > 0.2 * series_pairs:
            diffs.append(diff("SERIES_NAME", gi, "rows", "named series", "%d of %d rows in another series"
                              % (series_bad, series_pairs), count=series_bad))
    by_fam_t: dict[str, int] = {}
    for i in t_left:
        f = family(trows[i]["symbol"])
        by_fam_t[f] = by_fam_t.get(f, 0) + 1
    by_fam_o: dict[str, int] = {}
    wrong += [orows[j].get("made_by") for j in o_left]
    for j in o_left:
        f = family(orows[j]["symbol"])
        by_fam_o[f] = by_fam_o.get(f, 0) + 1
    for fam in set(by_fam_t) & set(by_fam_o):
        moved[fam] = moved_axis(sc, [trows[i] for i in t_left if family(trows[i]["symbol"]) == fam],
                                [orows[j] for j in o_left if family(orows[j]["symbol"]) == fam])
    # severity from the graph's total (section 7.4: over 5% or more than 2 rows)
    for cls, fams in (("ROW_MISSING", by_fam_t), ("ROW_EXTRA", by_fam_o)):
        total = sum(fams.values())
        minor = total <= 2 and total <= 0.05 * n_exp
        for f, c in sorted(fams.items()):
            dd = diff(cls, gi, f, n_exp, n_exp - c if cls == "ROW_MISSING" else n_exp + c, count=c)
            if minor:
                dd["severity"] = "warning"
            diffs.append(dd)


# ----------------------------------------------------------------- cause
# (each difference names the pdfgraph2csv step behind it, so that the
# report groups failures by cause rather than by symptom: from --internal
# (each graph's made_by and chart_by), PDFPOINTS_PROVENANCE (each row's
# made_by) and PDFPOINTS_WHY (each axis's made_by, the graph's checks)
AXIS_CLASSES = ("AXIS_KIND", "AXIS_SCALE", "CATEGORY_NAME", "CATEGORY_NAME_MINOR", "EXPECTED_LIMIT")
ROW_CLASSES = ("ROW_EXTRA", "SYMBOL")
WHY_LINE = re.compile(r"page (\d+) graph (\d+|-): (.*)")
# (what a page's axes came to, with PDFPOINTS_PROVENANCE: "page 1 none:
# only y axes; y: ticks, ..." or "page 1 unpaired: x: ...")
WHY_PAGE = re.compile(r"page (\d+) (none|unpaired): (.*)")


def parse_why(text: str) -> dict[str, dict[str, Any]]:
    """PDFPOINTS_WHY's lines by "page/graph": the graph's made_by, each
    axis's made_by, its checks and figure notes; under "-", the number of
    graphs found without points."""
    out: dict[str, dict[str, Any]] = {}
    for line in text.splitlines():
        pm = WHY_PAGE.match(line.strip())
        if pm:
            # (a page's axes: the reason no graph was made, or the axes no
            # graph took - under "none" and "unpaired")
            if pm.group(2) == "none":
                out.setdefault("none", {"reason": pm.group(3).split("; ")[0], "axes": pm.group(3)})
            else:
                out.setdefault("unpaired", {"axes": pm.group(3)})
            continue
        m = WHY_LINE.match(line.strip())
        if not m:
            continue
        if m.group(2) == "-":       # a graph found without points: counted
            out.setdefault("-", {"count": 0})["count"] += 1
            continue
        parts = m.group(3).split("; ")
        rec: dict[str, Any] = {"made_by": parts[0], "axes": {}, "checks": [], "figure": ""}
        for p in parts[1:]:
            k, _, v = p.partition(": ")
            if k in ("x", "y", "x2", "y2"):
                rec["axes"][k] = v.split(", ")[0]
            elif k == "checks":
                rec["checks"] = [c.strip() for c in v.split(", ") if c.strip()]
            elif k == "figure":
                rec["figure"] = v
        out[f"{m.group(1)}/{m.group(2)}"] = rec
    return out


# The chart steps that finish a graph of each kind when it is read right
# (seed 5 bundle, 151 cases re-read: sc, lm and eb by marker_chart, bars
# by bar_chart, ...).  A graph with errors finished by another step was
# read as another kind: KIND_MISREAD.  Kinds left out (heat maps, whose
# tiles no chart step makes; kinds not seen yet) are never judged.
KIND_FINISH = {
    "sc": ("marker_chart",), "lm": ("marker_chart",), "eb": ("marker_chart",), "dumbbell": ("marker_chart",),
    "ln": ("line_chart",), "step": ("line_chart",), "band": ("line_chart", "confidence_bands"),
    "area": ("stacked_areas", "baseline_areas"),
    "bar": ("bar_chart", "short_bars"), "hbar": ("bar_chart", "short_bars"), "gbar": ("bar_chart", "short_bars"),
    "sbar": ("bar_chart", "short_bars"), "fbar": ("bar_chart", "short_bars"), "hist": ("bar_chart", "short_bars"),
    "box": ("box_plots",), "nbox": ("box_plots",), "boxen": ("letter_values",),
    "vio": ("violins", "box_plots"), "viob": ("violins",), "vioo": ("violins",), "arrow": ("arrows",),
}


def finished_by(chart_by: str | None) -> str:
    """The chart step that finished a graph, from its chart_by trail
    ("short_bars -3; finished by bar_chart"); "" when none did."""
    m = re.search(r"finished by (\w+)", chart_by or "")
    return m.group(1) if m else ""


def _short(made_by: str) -> str:
    """A row's made_by without the kind of step: "rule find_squares" ->
    "find_squares"."""
    return re.sub(r"^(rule|chart step|naming) ", "", made_by)


def add_cause(d: Diff, og: dict[str, Any], wrong: list[Any]) -> None:
    """d["step"]: the step of pdfgraph2csv behind difference d of output
    graph og - an axis's detector for axis and name differences, the step
    that made most of the wrong rows for extra rows and symbols, else the
    chart step that finished the graph.  Also its checks (what
    pdfgraph2csv saw was wrong).  Nothing when pdfgraph2csv did not say
    (no --internal, an old version)."""
    why = og.get("_why") or {}
    fin = finished_by(og.get("chart_by"))
    step = ""
    if d["class"] in AXIS_CLASSES and d.get("group") in ("x", "y"):
        ab = (why.get("axes") or {}).get(d["group"])
        if ab:
            step = "axis " + ab
    elif d["class"] in ROW_CLASSES:     # (both missing and extra: "rows moved", compare_graph)
        made = Counter(_short(w) for w in wrong if w)
        if made:
            step = "rows " + made.most_common(1)[0][0]
    if not step:
        if fin:
            step = "chart " + fin
        elif og.get("chart_by"):
            step = "chart -"           # markers: no chart step changed the graph
        elif og.get("made_by") or why.get("made_by"):
            step = "graph " + str(og.get("made_by") or why.get("made_by"))
    if step:
        d["step"] = step
    if why.get("checks"):
        d["checks"] = why["checks"]


# ------------------------------------------------------------ legend keys
# pdfgraph2csv's warning when a producer draws points at one place once
DRAWN_ONCE = "points at the same position drawn once"
# (its wording where the producer's profile measured how near: "points
# closer than 4e-06 pt drawn once" - LibreOffice, pdf-stress bundle of
# 2026-12-18, seed 17, c5c124b6b1d1)
DRAWN_ONCE_NEAR = re.compile(r"points closer than \S+ pt drawn once")


def lattices(truths: list[dict[str, Any]], ographs: list[tuple[dict[str, Any], list[dict[str, Any]]]],
             pairs: list[tuple[int, int]], diffs: list[Diff]) -> None:
    """The panels of a lattice read as one graph where they share their
    scales and are named apart, else each as a graph of its own (truth
    "lattice": lattice_rules.py): LATTICE_APART when panels
    expected joined are read as several graphs, LATTICE_JOINED when
    panels expected apart are read as one (a joined graph's panels are
    told apart by their strip names, x_top)."""
    sets: dict[int, list[str]] = {}
    joined: dict[int, bool] = {}
    found: dict[int, tuple[list[dict[str, Any]], list[dict[str, Any]]]] = {}
    for a, b in pairs:
        lat = truths[a].get("lattice")
        if not lat:
            continue
        g = ographs[b][0]
        readings, panels = found.setdefault(lat["set"], ([], []))
        readings.append(g)
        panels.append(truths[a])
        base = "{}/{}".format(g.get("page"), str(g.get("graph")).split("/")[0])
        sets.setdefault(lat["set"], []).append(base)
        joined[lat["set"]] = lat["joined"]
    for k, bases in sets.items():
        if len(bases) < 2:
            continue
        n = len(set(bases))
        if joined[k] and n > 1:
            diffs.append(diff("LATTICE_APART", None, "panels", "1 graph", "%d graphs" % n,
                              note="%d panels of a lattice on shared scales read as %d graphs" % (len(bases), n)))
        elif not joined[k] and n < len(bases) and not lattice_rules.came_out_alike(*found[k]):
            diffs.append(diff("LATTICE_JOINED", None, "panels", "%d graphs" % len(bases), "%d graphs" % n,
                              note="panels on scales of their own read as one graph"))


def _words_of(g: dict[str, Any], rows: list[Row]) -> set[str]:
    """The names an output graph carries for its panel: its title, its
    panel label and the top names (strips, titles) of its rows."""
    out = {fold(str(g.get(k) or "")) for k in ("title", "panel_label")}
    out |= {fold(str(r["x_top"])) for r in rows if r.get("x_top") is not None}
    # (a lattice split by its strips: the panel's name in the graph id)
    gid = str(g.get("graph", ""))
    if "/" in gid:
        out.add(fold(gid.split("/", 1)[1]))
    return out - {""}


def names(truths: list[dict[str, Any]], ographs: list[tuple[dict[str, Any], list[Row]]],
          pairs: list[tuple[int, int]], diffs: list[Diff]) -> None:
    """The words of each matched graph against the truth's (pdf-stress
    suggestions of 2026-12-20, section 3 item 1: many misreadings have the
    right values and the wrong names): TITLE, a panel's title drawn in it
    ("Panel A"), found as the graph's title or a panel name; PANEL_NAME,
    a facet strip's name where strips are drawn, found likewise;
    AXIS_TITLE, the axis titles of a single graph, both among its axes'
    titles (in either order: a graph read turned swaps them).  Not for
    outlined text (its words are unread)."""
    called = lattice_rules.names_of(truths)
    for a, b in pairs:
        t = truths[a]
        g, rows = ographs[b]
        have = _words_of(g, rows)
        if t.get("title") and not {fold(n) for n in called[a]} & have:
            diffs.append(diff("TITLE", a + 1, "title", t["title"], g.get("title") or None))
        if t.get("strip") and t.get("strip_drawn") and fold(t["strip"]) not in have:
            diffs.append(diff("PANEL_NAME", a + 1, "strip", t["strip"], sorted(have)[:5] or None))
        want = t.get("axis_titles")
        if want:
            got = {fold(str((ax or {}).get("title") or "")) for ax in (g.get("axes") or {}).values()} - {""}
            miss = [w for w in want if fold(w) not in got]
            if miss:
                diffs.append(diff("AXIS_TITLE", a + 1, "axes", want, sorted(got) or None,
                                  note="not read: " + ", ".join(miss), count=len(miss)))


def legend_keys(truths: list[dict[str, Any]], doc: dict[str, Any], diffs: list[Diff]) -> None:
    """LEGEND_KEY: the legend's keys against the truth's (`legend_keys`: one
    per series where a legend with keys is drawn, none where no legend
    is).  Keys are counted, not named (their names are SERIES_NAME's), in
    every graph of the output (a legend shared by panels is written under
    one of them): fewer keys than series are missing ones, more than a set
    per graph extra ones."""
    want = [t["legend_keys"] for t in truths if "legend_keys" in t]
    if not want:
        return
    names = {fold(n) for w in want for n in w}
    keys = [fold(r["series"]) for g in doc.get("graphs", []) for r in output_rows(g) if r["legend"]]
    if len(keys) < len(names):
        diffs.append(diff("LEGEND_KEY", None, "missing", len(names), len(keys), count=len(names) - len(keys),
                          note="%d keys for %d series" % (len(keys), len(names))))
        # (the step: no legend found at all, or some of its keys)
        diffs[-1]["step"] = "legend not found" if not keys else "legend keys short"
    # (more keys than a set per graph: keys drawn twice - a ggplot2 key's
    # background square and its sample - or marks taken for keys; names
    # may be unread, outlined, so keys are not judged by them)
    most = len(names) * max(1, len(truths))
    if len(keys) > most:
        diffs.append(diff("LEGEND_KEY", None, "extra", most, len(keys), count=len(keys) - most,
                          note="%d keys for %d series in %d graphs" % (len(keys), len(names), len(truths))))
        diffs[-1]["step"] = "legend keys extra"


# ----------------------------------------------------------------- whole
def compare(case: dict[str, Any], doc: dict[str, Any] | None, stderr: str, rc: int | None,
            timed_out: bool, memory_out: bool = False, why: str | None = None) -> list[Diff]:
    """The differences between pdfgraph2csv's output `doc` and the case's
    truth; `why`, its PDFPOINTS_WHY lines (each difference then names the
    step behind it: add_cause)."""
    exp = case["expect"]
    diffs: list[Diff] = []
    if timed_out:
        return [diff("TIMEOUT", None, None, "finish", "timed out")]
    if memory_out:
        return [diff("MEMORY", None, None, "within limit", "over limit")]
    if doc is None and rc == 0:
        doc = {"graphs": [], "pages": [], "warnings": []}    # no points: no JSON written
    if rc not in (0, None) or doc is None:
        tail = stderr.strip().splitlines()[-1:] if stderr.strip() else []
        return [diff("CRASH", None, None, "exit 0", f"exit {rc}", note=" ".join(tail)[:300])]
    for p in doc.get("pages", []):
        if str(p.get("status", "")).startswith(("error", "failed", "skipped")):
            diffs.append(diff("CRASH", None, "page {}".format(p.get("page")), "read", p.get("status")))
    messages = stderr + "\n" + "\n".join(str(w.get("message", "")) for w in doc.get("warnings", []))
    for w in exp.get("warnings", []):
        if w not in messages:
            diffs.append(diff("WARNING_MISSING", None, None, w, None))
    for w in exp.get("forbidden_warnings", []):
        if w in messages:
            diffs.append(diff("WARNING_UNEXPECTED", None, None, None, w))
    # (R's svg device, cairo's, writes every glyph as a path: its text is
    # outlined whatever tx says)
    outlined = case["factors"].get("tx") in ("outlined", "notounicode") or case["route"] in OUTLINING_ROUTES
    ographs = []
    whys = parse_why(why or "")
    seen: set[tuple[Any, Any]] = set()
    for g in doc.get("graphs", []):
        # (the cells of a lattice read as one graph: one record a cell in
        # the JSON, each with all the graph's rows - taken once)
        if g.get("facet") and (g.get("page"), g.get("graph")) in seen:
            continue
        seen.add((g.get("page"), g.get("graph")))
        w = whys.get("{}/{}".format(g.get("page"), g.get("graph")))
        if w:
            g = dict(g, _why=w)
        if g.get("insets"):
            g = dict(g, _insets=[o["plot_box"] for o in doc["graphs"] if o.get("page") == g.get("page") and
                                 o.get("graph") in g["insets"] and o.get("plot_box")])
        rows = [r for r in output_rows(g) if not r["legend"]]
        # (a curve fitted over a histogram's bars is given as a line -
        # pdfpoints' _line_over_bars, diss_finalfinal-101 - and is not in
        # the truth: seed 21's a38b76b349d1)
        if case["factors"].get("overlay") == "fit" and case["factors"].get("kind") == "hist":
            rows = [r for r in rows if r["symbol"] != "line"]
        if rows:
            ographs.append((g, rows))
    if exp.get("no_rows"):
        n = sum(len(rows) for _g, rows in ographs)
        if n:
            diffs.append(diff("ROW_EXTRA", None, "all", 0, n, count=n, note="no rows expected"))
        return diffs
    truths = [dict(t, drawn_by=" ".join((case["route"], case["factors"].get("pp", "none"), case["factors"].get("tx", "text")))) for t in exp["graphs"]]
    strips = {t.get("strip") for t in truths if t.get("strip")}
    if strips:
        # (or by their numbers, panels of one category axis side by side
        # with no strips: pdfpoints' lattice step numbers them)
        # (all the page's, a figure drawn twice on it reading as one grid:
        # seed 20's 6162f0be3d34)
        strips |= {str(i + 1) for i in range(len(truths))}
    # (titled panels read as one lattice: pdfpoints names each panel's rows
    # by its title, in the series column, where no legend names them -
    # its lattice step's _titled_panels, the user's rule of 2026-12-19)
    # (a title several panels share is numbered)
    titles = set().union(*lattice_rules.names_of(truths))
    # (untitled panels joined: pdfpoints numbers them 1 ... n in the series
    # column - matplotlib's shared scales, seed 20's 7a3930907874)
    if not strips and len(titles) <= 1 and len(truths) > 1 and \
            all((t.get("lattice") or {}).get("joined") for t in truths):
        titles = {str(i + 1) for i in range(len(truths))}
    if strips or len(titles) > 1:      # a facet grid read as one graph: its panels by the strip names (x_top)
        split = []
        for g, rows in ographs:
            tops = {str(r["x_top"]) for r in rows if r.get("x_top") is not None}
            named = {str(r.get("series")) for r in rows}
            if len(tops) > 1 and (tops <= strips or tops <= titles):
                for top in sorted(tops):
                    split.append((dict(g, graph="{}/{}".format(g.get("graph"), top)),
                                  [r for r in rows if str(r.get("x_top")) == top]))
            elif not tops and len(named) > 1 and (named <= titles or named <= strips) and \
                    not (len(ographs) >= len(truths) and any(named <= {str(q) for q in t.get("series") or ()} for t in truths)):
                # (not the legend's own names, each panel a graph of its own:
                # seed 13's cbfaa62c9902, series "5" ... "1" in 24 panels)
                for top in sorted(named):
                    split.append((dict(g, graph="{}/{}".format(g.get("graph"), top)),
                                  [dict(r, series=None) for r in rows if str(r.get("series")) == top]))
            elif not tops and len(named) > 1 and (ends := {n.rpartition(",")[2] for n in named if "," in n}) and \
                    len(ends) > 1 and all("," in n or n in ends for n in named) and (ends <= titles or ends <= strips):
                # (each row's series, then its panel: "alpha,1" - seed 20's
                # cfa8f9739a17, two named series in nine numbered panels; the
                # panel alone where the series' name could not be read: seed
                # 13's d4088e9efbd4, its legend cut off by the page's edge)
                for top in sorted(ends):
                    split.append((dict(g, graph="{}/{}".format(g.get("graph"), top)),
                                  [dict(r, series=str(r["series"]).rpartition(",")[0] or None) for r in rows
                                   if str(r.get("series")).rpartition(",")[2] == top]))
            else:
                split.append((g, rows))
        ographs = split
    # (graphs as like each other in their places - heat maps of one set of
    # names - told apart by their panels' names: seed 24's b444bd2fd4ae)
    called = [{fold(n) for n in own} for own in lattice_rules.names_of(truths)]
    cost = [[graph_cost(t, g, rows) + (NAMELESS if own and not own & _words_of(g, rows) else 0.0) for g, rows in ographs]
            for t, own in zip(truths, called)]
    pairs = hungarian(cost) if ographs else []
    matched_t = {a for a, _b in pairs}
    matched_o = {b for _a, b in pairs}
    drawn_once = DRAWN_ONCE in messages or DRAWN_ONCE_NEAR.search(messages) is not None
    for a, b in sorted(pairs):
        compare_graph(a + 1, truths[a], ographs[b][0], ographs[b][1], outlined, diffs, drawn_once)
    legend_keys(truths, doc, diffs)
    lattices(truths, ographs, pairs, diffs)
    if not outlined:
        names(truths, ographs, pairs, diffs)
    # (a graph all of whose rows are optional, lines of one point, shows nothing)
    lost = [a + 1 for a in range(len(truths)) if a not in matched_t and
            not (truths[a]["rows"] and all(r.get("optional") == "isolated_vertex" for r in truths[a]["rows"]))]
    if lost:
        diffs.append(diff("GRAPH_MISSING", lost[0], None, "%d graphs" % len(truths), "%d found" % (len(truths) - len(lost)),
                          note="graphs {} not found".format(", ".join(str(x) for x in lost[:9])), count=len(lost)))
        # (the cause: no graph found at all, graphs found without points,
        # or fewer graphs - panels joined or missed; with PDFPOINTS_WHY only)
        if why is not None:
            # (and why, where pdfgraph2csv says: "graph none found: only y
            # axes", "graph fewer found: axes unpaired" - seed 14's 311
            # cases of one step, 23 kinds)
            none = (whys.get("none") or {}).get("reason")
            diffs[-1]["step"] = ("graph without points" if whys.get("-") else
                                 ("graph fewer found" + (": axes unpaired" if whys.get("unpaired") else ""))
                                 if ographs else "graph none found" + (f": {none}" if none else ""))
            if whys.get("none") or whys.get("unpaired"):
                diffs[-1]["axes_left"] = (whys.get("none") or whys.get("unpaired") or {}).get("axes", "")
    for b in range(len(ographs)):
        if b not in matched_o:
            g = ographs[b][0]
            diffs.append(diff("GRAPH_EXTRA", None, "page {} graph {}".format(g.get("page"), g.get("graph")),
                              None, "%d rows" % len(ographs[b][1])))
            gb = g.get("made_by") or (g.get("_why") or {}).get("made_by")
            if gb:
                diffs[-1]["step"] = "graph " + gb
    return diffs


def passed(diffs: list[Diff]) -> bool:
    return not any(d["severity"] == "error" for d in diffs)
