"""The role of each drawn item: a shared record of what the steps decided
each path, subpath, text and picture is (a grid line, a tick label, a
legend key, a data point ...), with how sure each step was.

A developer tool for now (like PDFPOINTS_MARGINS): with PDFPOINTS_ROLES=FILE
set, the package imports this module, which gives each page a `Roles`
watching it as an observer (RoleObserver, observe.py): the steps tell
what they found and which symbols they added and dropped, and the
observer makes the claims.  No step reads the record, nor knows of it:
the output is the same with it as without it.  Without the variable the
page has no observers and every step's telling is one test.

Items are keyed by drawing step (the `idx` that paths, texts, glyph
markers and pictures share, interpreter.py).  A path whose subpaths are
given different roles (a LineCollection holding grid lines and ticks, a
path of many markers) gets a record per subpath as well.  A symbol's role
is that of the item that drew it: for a path of several subpaths, the
subpath under the symbol's point.

Each record is three bytes: the role (ROLES), the level (LEVELS: unknown,
guess, likely, firm, certain - named ordinal levels, not probabilities)
and the step that set it (a small table of step names).  A claim at a
higher level replaces the record; at the same or a lower level the first
claim stays.  "text" (an outline piece read as text) and a role of text
(tick label, title ...) agree: the role of text replaces it, whatever the
order.  A claim of another role (not "excluded": a step dropping an
item says what it is not, not what it is) is logged as a conflict either
way.  Claims are made in bulk (claim, claim_parts, claim_texts,
claim_symbols).

FILE gets, per page (CSV):

  kind=item       a run of consecutive items with one role, level and step:
                  items ("120" or "120-5000"), sub (subpaths, for a path
                  whose parts differ), item_kind (path, text, glyph,
                  picture), role, level, by, and the run's bounding box
  kind=conflict   an item claimed for two roles: the record kept (role,
                  level, by), the other claim (other_role, other_level,
                  other_by), and whether the later claim replaced it
  kind=data_on_furniture
                  a point written to the output whose item is claimed as
                  furniture (not data, not excluded) at level firm or
                  certain: the furniture claim, and the point (note)

`python3 -m pdfpoints.devtools.roles_report FILE ...` summarises: per role the
items and levels, the conflicts by pair of roles, the points on furniture,
and the items nothing claims (paths, texts, inside a graph or not).
tests/roles.sh runs PDFs so.
"""

from __future__ import annotations

import atexit
import bisect
import csv
import os
from collections.abc import Iterable, Sequence
from typing import Any

from ..geometry import subpath_bbox, vertices
from ..model import Box, GraphOut, Path, Symbol, Text, text_of
from ..observe import STARTERS, Observer
from ..spatial import BoxGrid

ENV = "PDFPOINTS_ROLES"
ENABLED = bool(os.environ.get(ENV))

ROLES = ("unknown", "data", "excluded", "frame", "axis line", "tick", "grid line", "tick label", "axis title",
         "multiplier", "legend frame", "legend key", "legend label", "colour bar", "colour bar label", "title",
         "caption", "panel letter", "series label", "data label", "annotation", "background", "table or prose",
         "text")
LEVELS = ("unknown", "guess", "likely", "firm", "certain")
GUESS, LIKELY, FIRM, CERTAIN = 1, 2, 3, 4
CODE = {r: i for i, r in enumerate(ROLES)}
UNKNOWN, DATA, EXCLUDED = 0, 1, 2
_NEUTRAL = (UNKNOWN, EXCLUDED)
TEXT = CODE["text"]
# the roles of text: "text" (an outline read as text, a word) is any of them
_TEXT_ROLES = frozenset(CODE[r] for r in ("tick label", "axis title", "multiplier", "legend label", "colour bar label",
                                          "title", "caption", "panel letter", "series label", "data label",
                                          "annotation", "table or prose"))
ITEM_KINDS = ("", "path", "text", "glyph", "picture")
_MAX_CONFLICTS = 100000    # conflicts logged per page; more are counted only
_MAX_STEPS = 255           # step names kept; more share the last

# matching strokes to the axes found (claim_graph_furniture)
_TOL_PT = 1.0              # on a line, at a tick, on the plot's side: within 1 pt
_LEVEL_PT = 0.05           # a level or upright stroke: ends within 0.05 pt across
_THIN_PT = 1.5             # a filled rectangle at most 1.5 pt thick is a stroke drawn as an outline
_SPAN_FRAC = 0.8           # a frame side or grid line spans 80% of the plot or more
_AXIS_SPAN_FRAC = 0.5      # an axis line covers half its axis or more
_TICK_LONG = 2.0           # a tick at most twice the axis's tick length (minor ticks: 1.2 times)
_MINOR_LONG = 1.2
_TICK_DEFAULT_PT = 6.0     # (an axis with no tick length)
_NEAR_PT = 20.0            # strokes looked at: within 20 pt of a plot
_LABEL_REACH_EMS = 8.0     # a legend label within 8 font sizes of its key
_DATA_LABEL_EMS = 3.0      # a data label within 3 font sizes of its point
_UNDER_PT = 0.5            # a symbol's point within 0.5 pt of the item it names: drawn by it
_GRID_CELL_PT = 10.0       # (subpaths filed in 10 pt cells to find the one under a point)
_MANY_PARTS = 32           # (a path of more subpaths gets its own grid of them: 472 000 circles in one)


class Roles:
    """The role record of one page."""

    def __init__(self, page_no: int, n: int, paths: Sequence[Path], texts: Sequence[Text],
                 others: Iterable[tuple[int, int]] = ()) -> None:
        self.page_no = page_no
        self.role = bytearray(n)
        self.level = bytearray(n)
        self.by = bytearray(n)
        self.kind = bytearray(n)
        # idx -> (role, level, by) bytearrays, one byte per subpath
        self.sub: dict[int, tuple[bytearray, bytearray, bytearray]] = {}
        self.steps: list[str] = [""]
        self._step_no: dict[str, int] = {"": 0}
        self.conflicts: list[tuple[int, int, int, int, int, int, int, int, bool]] = []
        self._logged: set[tuple[int, int, int, int, int, int]] = set()
        self.more_conflicts = 0
        self.path_of: dict[int, Path] = {}
        self._boxes: dict[int, list[Box]] = {}
        self._pieces: dict[tuple[int, int], list[int]] = {}
        self._grid: BoxGrid[tuple[int, int]] | None = None
        self._part_grids: dict[int, BoxGrid[int]] = {}
        self._centres: dict[int, dict[tuple[int, int], list[int]]] = {}
        self.texts_of: dict[int, Text] = {}
        self.emitted: list[tuple[int, int, str, float, float]] = []
        self.graph_rects: list[Box] = []
        for p in paths:
            self._grow(p.idx)
            self.kind[p.idx] = 1
            self.path_of[p.idx] = p
        for t in texts:
            self._grow(t["idx"])
            self.kind[t["idx"]] = 2
            self.texts_of.setdefault(t["idx"], t)
        for idx, k in others:
            self._grow(idx)
            self.kind[idx] = k

    # -- the record ----------------------------------------------------------

    def _grow(self, idx: int) -> None:
        if idx >= len(self.role):
            extra = idx + 1 - len(self.role)
            for a in (self.role, self.level, self.by, self.kind):
                a.extend(bytes(extra))

    def _step(self, by: str) -> int:
        k = self._step_no.get(by)
        if k is None:
            if len(self.steps) > _MAX_STEPS:
                return _MAX_STEPS
            k = self._step_no[by] = len(self.steps)
            self.steps.append(by)
        return k

    def _set(self, roles: bytearray, levels: bytearray, bys: bytearray, i: int, idx: int, part: int,
             role: int, level: int, step: int) -> None:
        cur, cl = roles[i], levels[i]
        if cl == 0:
            roles[i], levels[i], bys[i] = role, level, step
            return
        if cur == role:
            if level > cl:
                levels[i], bys[i] = level, step
            return
        # ("text" and a role of text agree: the role of text says more)
        if cur == TEXT and role in _TEXT_ROLES:
            roles[i], levels[i], bys[i] = role, max(level, cl), step
            return
        if role == TEXT and cur in _TEXT_ROLES:
            if level > cl:
                levels[i] = level
            return
        if role not in _NEUTRAL and cur not in _NEUTRAL:
            seen = (idx, part, cur, bys[i], role, step)        # (one line per item, pair of roles and steps)
            if seen not in self._logged:
                self._logged.add(seen)
                if len(self.conflicts) < _MAX_CONFLICTS:
                    self.conflicts.append((idx, part, cur, cl, bys[i], role, level, step, level > cl))
                else:
                    self.more_conflicts += 1
        if level > cl:
            roles[i], levels[i], bys[i] = role, level, step

    def claim(self, items: Iterable[int], role: str, level: int, by: str) -> None:
        """Whole items (all their subpaths)."""
        r, st = CODE[role], self._step(by)
        for idx in items:
            if idx < 0:
                continue
            self._grow(idx)
            parts = self.sub.get(idx)
            if parts is None:
                self._set(self.role, self.level, self.by, idx, idx, -1, r, level, st)
            else:
                for k in range(len(parts[0])):
                    self._set(parts[0], parts[1], parts[2], k, idx, k, r, level, st)

    def _parts(self, idx: int) -> tuple[bytearray, bytearray, bytearray] | None:
        parts = self.sub.get(idx)
        if parts is None:
            p = self.path_of.get(idx)
            if p is None or len(p.subpaths) < 2:
                return None
            n = len(p.subpaths)
            # (the parts start from the item's own record)
            parts = self.sub[idx] = (bytearray([self.role[idx]] * n), bytearray([self.level[idx]] * n),
                                     bytearray([self.by[idx]] * n))
        return parts

    def claim_parts(self, pairs: Iterable[tuple[int, int]], role: str, level: int, by: str) -> None:
        """Subpaths (idx, subpath number); a path of one subpath is the item."""
        r, st = CODE[role], self._step(by)
        for idx, k in pairs:
            if idx < 0:
                continue
            self._grow(idx)
            parts = self._parts(idx)
            if parts is None or k < 0 or k >= len(parts[0]):
                self._set(self.role, self.level, self.by, idx, idx, -1, r, level, st)
            else:
                self._set(parts[0], parts[1], parts[2], k, idx, k, r, level, st)

    def claim_texts(self, texts: Iterable[Text], role: str, level: int, by: str) -> None:
        self.claim((t["idx"] for t in texts if t.get("idx") is not None), role, level, by)

    def key_of(self, s: Symbol) -> tuple[int, int]:
        """The item (and subpath, or -1) a symbol was drawn by.  A line
        vertex (drawn by the pieces idx..last of its series): the piece
        under it."""
        idx = s.get("idx")
        if idx is None:
            return (-1, -1)
        last = s.get("last")
        if last is not None and last != idx:
            return self._piece_at(idx, last, s["cx"], s["cy"])
        key = (idx, self._part_at(idx, s["cx"], s["cy"]))
        if idx in self.path_of and self._off(key, s["cx"], s["cy"]):
            # (a point not on the item it names - a line series' vertices
            # carry the drawing step of its first piece: the piece under it)
            return self._under(s, key)
        return key

    def _off(self, key: tuple[int, int], x: float, y: float) -> bool:
        idx, part = key
        boxes = self._boxes.get(idx)
        if boxes is None:
            boxes = self._boxes[idx] = [subpath_bbox(sp) for sp in self.path_of[idx].subpaths]
        bs = boxes if part < 0 else boxes[part:part + 1]
        return not any(b[0] - _UNDER_PT <= x <= b[2] + _UNDER_PT and b[1] - _UNDER_PT <= y <= b[3] + _UNDER_PT
                       for b in bs)

    def _under(self, s: Symbol, key: tuple[int, int]) -> tuple[int, int]:
        """The subpath under symbol s's point, of its colour when one is
        (else any); `key` when none is."""
        if self._grid is None:
            self._grid = BoxGrid(_GRID_CELL_PT)
            for p in self.path_of.values():
                for k, sp in enumerate(p.subpaths):
                    self._grid.add((p.idx, k), subpath_bbox(sp))
        x, y = s["cx"], s["cy"]
        rgb = s.get("rgb")
        best: tuple[int, int] | None = None
        best_rank = (2, 0.0)
        for idx, k in self._grid.near((x, y, x, y), _UNDER_PT):
            p = self.path_of[idx]
            b = subpath_bbox(p.subpaths[k])
            if not (b[0] - _UNDER_PT <= x <= b[2] + _UNDER_PT and b[1] - _UNDER_PT <= y <= b[3] + _UNDER_PT):
                continue
            colour = 0 if rgb is not None and rgb in (p.stroke_rgb, p.fill_rgb) else 1
            rank = (colour, (b[2] - b[0]) * (b[3] - b[1]))
            if rank < best_rank:
                best, best_rank = (idx, k if len(p.subpaths) > 1 else -1), rank
        return best if best is not None else key

    def _piece_at(self, first: int, last: int, x: float, y: float) -> tuple[int, int]:
        cands = self._pieces.get((first, last))
        if cands is None:
            lo, hi = min(first, last), max(first, last)
            cands = self._pieces[(first, last)] = [i for i in range(lo, hi + 1) if i in self.path_of]
        best, best_d = (first, -1), 1.0
        for i in cands:
            boxes = self._boxes.get(i)
            if boxes is None:
                boxes = self._boxes[i] = [subpath_bbox(sp) for sp in self.path_of[i].subpaths]
            for k, (x0, y0, x1, y1) in enumerate(boxes):
                d = max(x0 - x, x - x1, y0 - y, y - y1, 0.0)
                if d < best_d:
                    best, best_d = (i, k if len(boxes) > 1 else -1), d
                    if d == 0.0:
                        return best
        return best

    def _part_at(self, idx: int, x: float, y: float) -> int:
        p = self.path_of.get(idx)
        if p is None or len(p.subpaths) < 2:
            return -1
        boxes = self._boxes.get(idx)
        if boxes is None:
            boxes = self._boxes[idx] = [subpath_bbox(sp) for sp in p.subpaths]
        best, best_d = -1, 2.0
        ks: Iterable[int] = range(len(boxes))
        if len(boxes) > _MANY_PARTS:
            # (a marker's subpath has the marker's middle: found by it, to
            # half a point; else the subpaths near the point)
            same = self._centres_of(idx, boxes).get((round(2 * x), round(2 * y)))
            if same:
                return same[0]
            grid = self._part_grids.get(idx)
            if grid is None:
                grid = self._part_grids[idx] = BoxGrid(_GRID_CELL_PT)
                for k, b in enumerate(boxes):
                    grid.add(k, b)
            ks = grid.near((x, y, x, y), best_d)
        for k in ks:
            x0, y0, x1, y1 = boxes[k]
            if x0 - 0.5 <= x <= x1 + 0.5 and y0 - 0.5 <= y <= y1 + 0.5:
                d = -1.0 / (1.0 + (x1 - x0) * (y1 - y0))      # (the smallest box holding it)
            else:
                d = abs((x0 + x1) / 2 - x) + abs((y0 + y1) / 2 - y)
            if d < best_d:
                best, best_d = k, d
        return best

    def _centres_of(self, idx: int, boxes: list[Box]) -> dict[tuple[int, int], list[int]]:
        m = self._centres.get(idx)
        if m is None:
            m = self._centres[idx] = {}
            for k, b in enumerate(boxes):
                m.setdefault((round(b[0] + b[2]), round(b[1] + b[3])), []).append(k)
        return m

    def _twins(self, key: tuple[int, int]) -> list[tuple[int, int]]:
        """A subpath and the copies drawn at its place in the same path (one
        per overplotted point: they share its role)."""
        idx, k = key
        m = self._centres.get(idx)
        if m is None or k < 0:
            return [key]
        b = self._boxes[idx][k]
        return [(idx, j) for j in m.get((round(b[0] + b[2]), round(b[1] + b[3])), [k])]

    def claim_symbols(self, symbols: Iterable[Symbol], role: str, level: int, by: str) -> None:
        keys = dict.fromkeys(self.key_of(s) for s in symbols)       # (each item once, in order)
        self.claim_parts((t for key in keys for t in self._twins(key)), role, level, by)

    def symbols_changed(self, before: Sequence[Symbol], after: Sequence[Symbol], by: str,
                        level: int = LIKELY) -> None:
        """A step's effect on a list of symbols: those it added are data
        (a bar-legend swatch a legend key) at `level`, those it removed
        excluded - unless one it added stands for the same item (a symbol
        replaced by a changed copy)."""
        was = {id(s) for s in before}
        now = {id(s) for s in after}
        added = [s for s in after if id(s) not in was]
        removed = [s for s in before if id(s) not in now]
        if added:
            self.claim_symbols([s for s in added if not s.get("patch")], "data", level, by)
            self.claim_symbols([s for s in added if s.get("patch")], "legend key", level, by)
        if removed:
            keep = {self.key_of(s) for s in added}
            gone = dict.fromkeys(k for k in (self.key_of(s) for s in removed) if k not in keep)
            self.claim_parts([t for k in gone for t in self._twins(k)], "excluded", LIKELY, by)

    def emit(self, s: Symbol, legend_key: bool) -> None:
        """A point written to the output (rows.make_rows)."""
        key = self.key_of(s)
        if legend_key:
            self.claim_parts([key], "legend key", FIRM, "make_rows")
        else:
            self.claim_parts([key], "data", FIRM, "make_rows")
            self.emitted.append((key[0], key[1], s["shape"], s["cx"], s["cy"]))

    def get(self, idx: int, part: int = -1) -> tuple[int, int, int]:
        if idx < 0 or idx >= len(self.role):
            return (0, 0, 0)
        parts = self.sub.get(idx)
        if parts is not None and 0 <= part < len(parts[0]):
            return (parts[0][part], parts[1][part], parts[2][part])
        return (self.role[idx], self.level[idx], self.by[idx])


def start(page: Any, it: Any) -> RoleObserver:
    """The page's role record, watching it (observe.STARTERS, once drawn)."""
    others = [(g["idx"], 3) for g in it.glyph_symbols if g.get("idx") is not None]
    others += [(p["idx"], 4) for p in list(it.pictures) + list(it.colour_strips) + list(it.images)
               if isinstance(p, dict) and p.get("idx") is not None]
    return RoleObserver(Roles(page.number, it.order, it.paths, it.texts, others), page)


class RoleObserver(Observer):
    """The role record as an observer of the page (observe.py): the
    claims the steps' findings make (`found`), the symbols each step adds
    and drops, the points written; the record written as the page ends."""

    __slots__ = ("page", "r")

    def __init__(self, r: Roles, page: Any) -> None:
        self.r, self.page = r, page

    def symbols_changed(self, before: Sequence[Symbol], after: Sequence[Symbol], step: str, level: int = LIKELY) -> None:
        self.r.symbols_changed(before, after, step, level)

    def emitted(self, s: Symbol, legend_key: bool) -> None:
        self.r.emit(s, legend_key)

    def page_end(self) -> None:
        finish(self.r)

    def found(self, what: str, **f: Any) -> None:
        r, page = self.r, self.page
        if what == "text read":
            # outline pieces read as text (digits, minus signs) and those of
            # words left unread; boxes painted over text
            tf = page.text_facts
            r.claim_parts(set(f["text_parts"]) - set(tf.blob_parts), "text", FIRM, "outlined_text")
            r.claim_parts(tf.blob_parts, "text", LIKELY, "outlined_text (unread)")
            r.claim(tf.minus_paths, "text", FIRM, "outlined_text (minus signs)")
            r.claim(tf.hiding_paths, "background", LIKELY, "occlusion")
        elif what == "graphs found":
            claim_graph_furniture(r, f["graphs"], f["paths"])
            claim_axes_without_graph(r, page.graph_facts.axes, f["graphs"])
            for c in f["charts"]:
                r.claim_texts([t for t in f["texts"] if id(t) in c.labels], "tick label", FIRM, "find_radial")
        elif what == "radial points":
            left = {id(s) for s in f["kept"]}
            r.claim_symbols([s for s in f["symbols"] if id(s) not in left], "data", LIKELY, "find_radial")
        elif what == "titles":
            claim_titles(r, f["graphs"], f["texts"], f["symbols"], page=page)
        elif what == "colour bars":
            claim_colour_bars(r, f["strips"], f["texts"])
        elif what == "line series":
            claim_line_series(r, f["series"], f["names"], f["texts"], f["rect"])
        elif what == "naming step":
            claim_naming_step(r, f["step"], f["run"])
        elif what == "axis title":
            r.claim_texts(f["words"], "axis title", FIRM, "axis_names")


# -- matching strokes to the axes found ------------------------------------

def _stroke(p: Path, sp: Any) -> tuple[str, float, float, float] | None:
    """A level ("h") or upright ("v") straight stroke: (direction, position
    across, lo, hi along); a thin filled rectangle counts as its middle line."""
    if sp.segs.has_curves():
        return None
    q = vertices(sp)
    if len(q) == 2 and p.stroke:
        (ax, ay), (bx, by) = q
        if abs(ay - by) <= _LEVEL_PT and abs(ax - bx) > _LEVEL_PT:
            return ("h", (ay + by) / 2, min(ax, bx), max(ax, bx))
        if abs(ax - bx) <= _LEVEL_PT and abs(ay - by) > _LEVEL_PT:
            return ("v", (ax + bx) / 2, min(ay, by), max(ay, by))
        return None
    if 4 <= len(q) <= 5 and p.fill:
        xs = sorted({round(v[0], 3) for v in q})
        ys = sorted({round(v[1], 3) for v in q})
        if len(xs) == 2 and len(ys) == 2:
            w, h = xs[1] - xs[0], ys[1] - ys[0]
            if h <= _THIN_PT and w > 3 * h:
                return ("h", (ys[0] + ys[1]) / 2, xs[0], xs[1])
            if w <= _THIN_PT and h > 3 * w:
                return ("v", (xs[0] + xs[1]) / 2, ys[0], ys[1])
    return None


def _box(sp: Any) -> Box | None:
    """An upright rectangle subpath's box."""
    if sp.segs.has_curves():
        return None
    q = vertices(sp)
    if not 4 <= len(q) <= 5:
        return None
    xs = sorted({round(v[0], 3) for v in q})
    ys = sorted({round(v[1], 3) for v in q})
    if len(xs) != 2 or len(ys) != 2:
        return None
    return (xs[0], ys[0], xs[1], ys[1])


def _overlap(lo: float, hi: float, a: float, b: float) -> float:
    return max(0.0, min(hi, b) - max(lo, a))


def _axis_parts(g: GraphOut) -> list[tuple[Any, list[float], float, int]]:
    """(axis, its tick positions sorted, tick length, level) of a graph's axes."""
    out = []
    for key in ("x", "y", "x2", "y2", "third"):
        ax: Any = g.get(key)
        if not ax or "orient" not in ax:
            continue
        ticks = sorted({float(p) for p, _ in ax.get("ticks") or []} | {float(p) for p in ax.get("tick_pos") or []})
        length = ax.get("tick_len") or _TICK_DEFAULT_PT
        out.append((ax, ticks, float(length), CERTAIN if ax.get("map") is not None else FIRM))
    return out


def _at_tick(ticks: list[float], v: float) -> bool:
    k = bisect.bisect_left(ticks, v - _TOL_PT)
    return k < len(ticks) and ticks[k] <= v + _TOL_PT


def _furniture(seg: tuple[str, float, float, float], g: GraphOut,
               axes: list[tuple[Any, list[float], float, int]]) -> tuple[str, int] | None:
    """The role of a straight stroke in graph g, from its axes: an axis line,
    a tick, a grid line or a side of the frame (None: none of them)."""
    d, pos, lo, hi = seg
    x0, y0, x1, y1 = g["rect"]
    # (a level stroke runs along an x axis; across a y axis)
    along_lo, along_hi, side_lo, side_hi = (x0, x1, y0, y1) if d == "h" else (y0, y1, x0, x1)
    best: tuple[str, int] | None = None
    for ax, ticks, length, lv in axes:
        runs_along = (ax["orient"] == "x") == (d == "h")
        apos = float(ax["pos"])
        if runs_along:
            if abs(pos - apos) <= _TOL_PT and \
                    _overlap(lo, hi, float(ax["lo"]), float(ax["hi"])) >= _AXIS_SPAN_FRAC * (float(ax["hi"]) - float(ax["lo"])):
                return ("axis line", lv)
            continue
        # across the axis: a grid line (spanning the plot at a tick: also when
        # the axes stage used the grid for want of tick marks, whose "tick
        # length" is then the grid's: 2305.15675v1-015) or a tick (short,
        # touching the axis line)
        if _overlap(lo, hi, side_lo, side_hi) >= _SPAN_FRAC * (side_hi - side_lo) and _at_tick(ticks, pos):
            best = ("grid line", FIRM)
            continue
        if hi - lo <= _TICK_LONG * length and (lo - _TOL_PT <= apos <= hi + _TOL_PT):
            if _at_tick(ticks, pos):
                return ("tick", lv)
            if hi - lo <= _MINOR_LONG * length and float(ax["lo"]) - _TOL_PT <= pos <= float(ax["hi"]) + _TOL_PT:
                best = ("tick", LIKELY)
    if best:
        return best
    if (abs(pos - side_lo) <= _TOL_PT or abs(pos - side_hi) <= _TOL_PT) and \
            _overlap(lo, hi, along_lo, along_hi) >= _SPAN_FRAC * (along_hi - along_lo):
        return ("frame", FIRM)
    return None


def claim_graph_furniture(r: Roles, graphs: Sequence[GraphOut], paths: Sequence[Path], by: str = "axes") -> None:
    """The strokes of each graph's axes and frame: axis lines, ticks (at the
    tick positions, or short and touching the line: minor ticks), grid lines
    (at the tick positions, spanning the plot) and frame sides, matched to
    the axes the axes stage found; the plot's own box, stroked a frame and
    filled a background.  Tick labels from the axes' label texts."""
    if not graphs:
        return
    r.graph_rects = [tuple(g["rect"]) for g in graphs]     # type: ignore[misc]
    parts = [(g, _axis_parts(g)) for g in graphs]
    found: dict[tuple[str, int], list[tuple[int, int]]] = {}
    for p in paths:
        for k, sp in enumerate(p.subpaths):
            seg = _stroke(p, sp)
            box = None if seg else _box(sp)
            if seg is None and box is None:
                continue
            for g, axes in parts:
                x0, y0, x1, y1 = g["rect"]
                if seg is not None:
                    d, pos, lo, hi = seg
                    bx = (lo, pos, hi, pos) if d == "h" else (pos, lo, pos, hi)
                else:
                    assert box is not None
                    bx = box
                if bx[2] < x0 - _NEAR_PT or bx[0] > x1 + _NEAR_PT or bx[3] < y0 - _NEAR_PT or bx[1] > y1 + _NEAR_PT:
                    continue
                role: tuple[str, int] | None
                if seg is not None:
                    role = _furniture(seg, g, axes)
                else:
                    assert box is not None
                    same = all(abs(a - b) <= _TOL_PT for a, b in zip(box, g["rect"]))
                    role = (("frame", FIRM) if p.stroke else ("background", LIKELY)) if same else None
                if role:
                    found.setdefault(role, []).append((p.idx, k))
                    break
    for (role_name, level), pairs in found.items():
        r.claim_parts(pairs, role_name, level, by)
    for g, axes in parts:
        for ax, _ticks, _length, lv in axes:
            r.claim_texts(ax["ticks"].items if hasattr(ax.get("ticks"), "items") else [], "tick label", lv, by)
            r.claim_texts([t for _, t in ax.get("labels") or []], "tick label", lv, by)
        if g.get("bg", -1) >= 0:
            r.claim([g["bg"]], "background", FIRM, "set_graph_backgrounds")


def claim_axes_without_graph(r: Roles, axes: Sequence[Any], graphs: Sequence[GraphOut]) -> None:
    """Axes the axes stage found that no graph took (tables, prose, lone
    scales): their label texts are tick labels at the lowest level."""
    used = {id(g.get(k)) for g in graphs for k in ("x", "y", "x2", "y2", "third") if g.get(k)}
    for ax in axes:
        if id(ax) not in used:
            r.claim_texts([t for _, t in ax.get("labels") or []], "tick label", GUESS, "find_axes (no graph)")


def claim_frames(r: Roles, boxes: Iterable[Box], role: str, level: int, by: str) -> None:
    """Rectangle subpaths matching the boxes (legend frames)."""
    want = [tuple(b) for b in boxes]
    if not want:
        return
    pairs = []
    for p in r.path_of.values():
        for k, sp in enumerate(p.subpaths):
            b = _box(sp)
            if b is not None and any(all(abs(u - v) <= _TOL_PT for u, v in zip(b, w)) for w in want):
                pairs.append((p.idx, k))
    r.claim_parts(pairs, role, level, by)


def _tbox(t: Text) -> Box:
    b = t.get("bbox")
    if b:
        return b
    (ax, ay), (bx, by) = t["p0"], t["p1"]
    s = t["size"] or 1.0
    return (min(ax, bx), min(ay, by), max(ax, bx), max(ay, by) + s)


def claim_named(r: Roles, texts: Sequence[Text], at: tuple[float, float], name: str, reach_ems: float,
                role: str, level: int, by: str) -> None:
    """The texts that make up `name` next to a point (a legend key's label,
    a data label): on the point's level, within reach_ems font sizes, each
    one's words part of the name."""
    name = name.strip()
    if not name:
        return
    x, y = at
    hits = []
    for t in texts:
        w = text_of(t).strip()
        if not w or w not in name:
            continue
        s = t["size"] or 1.0
        b = _tbox(t)
        if b[1] - 0.7 * s <= y <= b[3] + 0.7 * s and min(abs(b[0] - x), abs(b[2] - x)) <= reach_ems * s:
            hits.append(t)
    r.claim_texts(hits, role, level, by)


def claim_inside(r: Roles, texts: Sequence[Text], boxes: Iterable[Box], role: str, level: int, by: str) -> None:
    """Texts whose middles lie inside the boxes (caption lines)."""
    bs = [tuple(b) for b in boxes]
    if bs:
        r.claim_texts([t for t in texts if any(b[0] - 0.5 <= (_tbox(t)[0] + _tbox(t)[2]) / 2 <= b[2] + 0.5 and
                                               b[1] - 0.5 <= (_tbox(t)[1] + _tbox(t)[3]) / 2 <= b[3] + 0.5
                                               for b in bs)], role, level, by)


def claim_line_series(r: Roles, series: Sequence[Any], names: dict[int, str] | None = None,
                      texts: Sequence[Text] = (), rect: Box | None = None) -> None:
    """The strokes of each data line (charts.lines): those of the line's
    colour (stroked, or filled: dashes drawn as outlines) drawn from its
    first piece to its last.  Line legend labels (legend_for_lines's names):
    the texts making up a name, outside the plot but within its size of it."""
    if names and rect is not None:
        x0, y0, x1, y1 = rect
        w, h = x1 - x0, y1 - y0
        for name in dict.fromkeys(names.values()):     # (each name once, in order: a set gave a different order per run)
            hits = []
            for t in texts:
                word = text_of(t).strip()
                b = _tbox(t)
                cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
                inside = x0 <= cx <= x1 and y0 <= cy <= y1
                if word and word in name and x0 - w <= cx <= x1 + w and y0 - h <= cy <= y1 + h and \
                        (not inside or word == name.strip()):
                    hits.append(t)
            r.claim_texts(hits, "legend label", LIKELY, "legend_for_lines (label matched)")
    for line in series:
        first, last = line["idx"], line.get("last", line["idx"])
        rgb = line.get("rgb")
        r.claim([i for i in range(min(first, last), max(first, last) + 1)
                 if (p := r.path_of.get(i)) is not None and
                 ((p.stroke and p.stroke_rgb == rgb) or (p.fill and p.fill_rgb == rgb))],
                "data", LIKELY, "line series")


def claim_titles(r: Roles, graphs: Sequence[GraphOut], texts: list[Text], symbols: list[Symbol], *, page: Any) -> None:
    """GraphOut titles and figure captions (stages.titles.describe_graphs's
    choices, found again with the texts they are made of)."""
    from ..text.titles import CaptionPlace, find_figure_caption, text_lines, title_texts
    lines = None
    for g in graphs:
        if g.get("title") and not g.get("facet"):
            r.claim_texts(title_texts(g, texts, symbols, page=page), "title", FIRM, "find_title")
        if g.get("caption"):
            if lines is None:
                lines = text_lines(texts)
            where: CaptionPlace = {}
            find_figure_caption(g["rect"], lines, page.graph_facts.graph_rects, where)
            claim_inside(r, texts, where.get("boxes") or [], "caption", FIRM, "find_figure_caption")


def claim_colour_bars(r: Roles, strips: Sequence[Any], texts: Sequence[Text]) -> None:
    """The page's colour bars (charts.colourbar.colour_bars, found again):
    the one-pixel images drawn inside each bar's box, and its label texts."""
    if not strips:
        return
    from ..charts.colourbar import colour_bars
    by_id = {id(t): t for t in texts}
    for bar in colour_bars(list(strips), list(texts)):
        x0, y0, x1, y1 = bar["box"]
        inside = []
        for st in strips:
            m = st.get("ctm")
            if m is None or st.get("idx") is None:
                continue
            a, b, c, d, e, f = m
            xs = [e, e + a, e + c, e + a + c]
            ys = [f, f + b, f + d, f + b + d]
            cx, cy = sum(xs) / 4, sum(ys) / 4
            if x0 - _TOL_PT <= cx <= x1 + _TOL_PT and y0 - _TOL_PT <= cy <= y1 + _TOL_PT:
                inside.append(st["idx"])
        r.claim(inside, "colour bar", FIRM, "colour_bars")
        r.claim_texts([by_id[i] for i in bar.get("labels") or () if i in by_id], "colour bar label", FIRM,
                      "colour_bars")


def claim_naming_step(r: Roles, step: str, n: Any) -> None:
    """What a naming step (stages.naming) found besides symbols: legend keys,
    their labels and frames; the texts naming series at their ends; data
    labels."""
    if step == "page_legend":
        keys = list(n.legend.items())
        r.claim_symbols([s for s, _ in keys], "legend key", FIRM, "page_legend")
        for s, name in keys:
            size = s.get("size") or 0.0
            claim_named(r, n.texts, (s["cx"] + size / 2, s["cy"]), name or "", _LABEL_REACH_EMS, "legend label",
                        LIKELY, "page_legend (label matched)")
        claim_frames(r, {tuple(s["frame"]) for s in n.symbols if s.get("frame")}, "legend frame", FIRM,
                     "mark_legend_frames")
    elif step == "end_names":
        r.claim_texts([t for t in n.texts if id(t) in n.end_texts], "series label", FIRM, "end_names")
    elif step == "data_labels":
        for s in n.symbols:
            if s.get("label"):
                claim_named(r, n.texts, (s["cx"], s["cy"]), str(s["label"]), _DATA_LABEL_EMS, "data label", LIKELY,
                            "data_labels (label matched)")


# -- writing the record ---------------------------------------------------------

COLUMNS = ["kind", "page", "items", "sub", "item_kind", "role", "level", "by", "x0", "y0", "x1", "y1",
           "other_role", "other_level", "other_by", "note"]
_OUT: list[Any] = []       # [file, csv writer] once opened


def _writer() -> Any:
    if not _OUT:
        f = open(os.environ[ENV], "w", newline="", encoding="utf-8")  # noqa: SIM115 - kept for the run, closed at exit
        w = csv.writer(f, lineterminator="\n")
        w.writerow(COLUMNS)
        _OUT.extend([f, w])
        atexit.register(f.close)
    return _OUT[1]


def _item_box(r: Roles, idx: int, part: int = -1) -> Box | None:
    p = r.path_of.get(idx)
    if p is not None:
        sps = p.subpaths if part < 0 else p.subpaths[part:part + 1]
        bs = [subpath_bbox(sp) for sp in sps]
        if not bs:
            return None
        return (min(b[0] for b in bs), min(b[1] for b in bs), max(b[2] for b in bs), max(b[3] for b in bs))
    t = r.texts_of.get(idx)
    return _tbox(t) if t is not None else None


def _fmt(b: Box | None) -> list[str]:
    return [f"{v:.2f}" for v in b] if b else ["", "", "", ""]


def finish(r: Roles) -> None:
    """Write the page's record (RoleObserver, as the page ends)."""
    w = _writer()
    pno = r.page_no
    # item runs: consecutive items of one kind, role, level and step
    run: list[Any] = []

    def where(box: Box | None) -> str:
        if box is None:
            return ""
        cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
        return "in a graph" if any(g[0] <= cx <= g[2] and g[1] <= cy <= g[3] for g in r.graph_rects) \
            else "outside the graphs"

    def flush() -> None:
        if run:
            a, b, kind, role, level, by, box = run
            w.writerow(["item", pno, str(a) if a == b else f"{int(a)}-{int(b)}", "", ITEM_KINDS[kind], ROLES[role],
                        LEVELS[level], r.steps[by], *_fmt(box), "", "", "", where(box) if role == UNKNOWN else ""])
            run.clear()
    for idx in range(len(r.role)):
        kind = r.kind[idx]
        if kind == 0:
            continue
        parts = r.sub.get(idx)
        if parts is not None:
            flush()
            k = 0
            n = len(parts[0])
            while k < n:
                j = k
                while j + 1 < n and parts[0][j + 1] == parts[0][k] and parts[1][j + 1] == parts[1][k] and \
                        parts[2][j + 1] == parts[2][k]:
                    j += 1
                bs = [_item_box(r, idx, q) for q in range(k, j + 1)]
                bx = [b for b in bs if b]
                box = (min(b[0] for b in bx), min(b[1] for b in bx), max(b[2] for b in bx),
                       max(b[3] for b in bx)) if bx else None
                w.writerow(["item", pno, str(idx), str(k) if k == j else f"{k}-{j}", ITEM_KINDS[kind],
                            ROLES[parts[0][k]], LEVELS[parts[1][k]], r.steps[parts[2][k]], *_fmt(box),
                            "", "", "", where(box) if parts[0][k] == UNKNOWN else ""])
                k = j + 1
            continue
        key = (kind, r.role[idx], r.level[idx], r.by[idx])
        box = _item_box(r, idx)
        # (a run of unclaimed items stays on one side of the graphs' edges)
        if run and run[1] == idx - 1 and tuple(run[2:6]) == key and \
                (key[1] != UNKNOWN or where(box) == where(run[6])):
            run[1] = idx
            if box:
                ob = run[6]
                run[6] = (min(ob[0], box[0]), min(ob[1], box[1]), max(ob[2], box[2]), max(ob[3], box[3])) if ob else box
            continue
        flush()
        run.extend([idx, idx, *key, box])
    flush()
    for idx, part, cur, cl, cby, role, level, by, replaced in r.conflicts:
        kept = (role, level, by) if replaced else (cur, cl, cby)
        other = (cur, cl, cby) if replaced else (role, level, by)
        w.writerow(["conflict", pno, idx, "" if part < 0 else part, ITEM_KINDS[r.kind[idx]] if idx < len(r.kind) else "",
                    ROLES[kept[0]], LEVELS[kept[1]], r.steps[kept[2]], *_fmt(_item_box(r, idx, part)),
                    ROLES[other[0]], LEVELS[other[1]], r.steps[other[2]],
                    "later claim replaced it" if replaced else "first claim kept"])
    if r.more_conflicts:
        w.writerow(["conflict", pno, "", "", "", "", "", "", "", "", "", "", "", "", "",
                    f"{r.more_conflicts} more conflicts not listed"])
    for idx, part, shape, cx, cy in r.emitted:
        role, level, by = r.get(idx, part)
        if role not in (UNKNOWN, DATA, EXCLUDED) and level >= FIRM:
            w.writerow(["data_on_furniture", pno, idx, "" if part < 0 else part, ITEM_KINDS[r.kind[idx]],
                        ROLES[role], LEVELS[level], r.steps[by], *_fmt(_item_box(r, idx, part)),
                        "data", "firm", "make_rows", f"{shape} at {cx:.2f},{cy:.2f}"])
    _OUT[0].flush()


if ENABLED:
    STARTERS.append(start)
