"""Summaries of threshold margins (pdfpoints/devtools/margins.py), and the search
for the factors at which a file's output changes.

    python3 -m pdfpoints.devtools.margins_report [--pairs N] [--tsv DIR] MARGINS.csv ...
    python3 -m pdfpoints.devtools.margins_report --verify PDF MARGINS.csv OUT.verify.csv [-n N] [--cap F]
                                        [-k KEY ...] [--scaled SPEC]
    python3 -m pdfpoints.devtools.margins_report --verify-form SPEC OUT.csv BASE.pdf COPY.pdf ... [-f F,F,...]
                                        [--pages LIST]

The margins files are named after their PDFs; a name may hold the PDF's
directories joined by "@" (tests/margins.sh does so).  Files whose last
part (the PDF's own name) is the same are copies of one source drawn by
different routes (test-pdfs: the original, pdftocairo, pdftocairo with
outlined text): their pages are matched, which shows how a threshold's
measured values move when only the route - coordinate resolution, drawing
scale - changes, and they count as one source in correlations over files.

The summary (markdown; with --tsv the full tables as tab-separated files):

1. Thresholds: unit (the kind of docs/THRESHOLDS.md), value, files, pages,
   the decision range (the largest 'below' and smallest 'above' over the
   pages, the file setting each), the output range when --verify was run
   (the factors at which the output was still unchanged, over the files
   verified), and the median over pages of the measured values next to
   the threshold: q_below (90th percentile of the factors under 1, down to
   1/16) and q_above (10th percentile of those over 1, up to 16) - robust
   counterparts of the nearest flips.
2. Scaling: per threshold and page property (res, scale, width, text,
   marker, tick), the slope of log(q_above x value) on log(property) over
   sources, its correlation, and the log width of the range a single
   factor k can take when the threshold is written k x value x
   (property / median)^s: over all pages ("all": no decision on any page
   flips) and leaving out up to 5% ("95"), for the best s, against s = 0.
3. Pairs: thresholds used in the same function, or compared with the same
   measured value (an ordering candidate): pages in common, the share of
   pages on which they flip at the same absolute value (one feature of the
   page bounds both), and the correlation of their q_above over sources.
4. Routes (copies of one source): per threshold, over matched pages of
   one source - each copy against the copy in a directory "base" when
   there is one, otherwise every pair - the slope (exponent) of the change
   of log(q_above x value) with the change of log(property), for res,
   scale, width (line), text, marker, tick and plot (the plot area's
   geometric mean side), its correlation and the spread around it.  The
   sizes are taken as recorded (the margins files' feature rows) and, for
   the scales suite, as drawn: sizes.tsv beside the margins files
   (tests/margins.sh writes it from each PDF's .meta: font_pt, marker_pt,
   line_pt, tick_pt, plot_width_pt, plot_height_pt).  'alone' fits use
   the pairs in which only that property changed (by 5% or more; the
   others less than 5%); the joint fit regresses on all properties at
   once over every pair (properties that always change together with an
   earlier one are left out of it).
5. Verify: per threshold, decision and output ranges over the files run.

--verify-form tries a threshold's per-page form (PDFPOINTS_SCALED,
pdfpoints/devtools/scaled.py) on copies of one chart drawn at other sizes: at
several factors of the constant, fixed and with the form, is each page's
output that of the baseline copy (verify_form)?
6. Pages: each page's properties.
"""

from __future__ import annotations

import csv
import math
import os
import statistics
import subprocess
import sys
import tempfile
from collections.abc import Iterable
from typing import Any

from ..geometry import exact_sum

_MIN_SOURCES = 8                 # correlations and fits over eight sources or more
_MIN_DISTINCT = 8                # fits shown: eight distinct points or more (a few repeated points
                                 # are one chart drawn many times, not a scale: test-pdfs' kinds pages)
_PROPS = ("res", "scale", "width", "text", "marker", "tick")
_SLOPES = (-1.0, -0.5, 0.0, 0.25, 0.5, 0.75, 1.0)
_BINS = 8                        # histogram bins per doubling (margins._BINS)
_Q_REACH = 32                    # q_below / q_above look 2^4 = 16 times either way (32 bins)
_SAME_FEATURE = 1e-6             # flips at the same absolute value: within a millionth
_DROP = 0.025                    # "95": up to 2.5% of pages left out at either end
_VERIFY_NEAR = 1.25              # --verify: thresholds with a decision flip within 25%
_VERIFY_N = 6                    # ... the six nearest per file
_VERIFY_CAP = 2.0                # ... searched up to 2x and down to 1/2
_VERIFY_STEPS = 4                # ... in four halvings past the decision flip
_VERIFY_TIMEOUT = 600            # ... each run at most 10 minutes
_ROUTE_PROPS = ("text", "marker", "width", "tick", "plot", "scale", "res")   # (joint fit: in this order)
_SIZE_KEYS = {"width": "line_pt", "text": "font_pt", "marker": "marker_pt", "tick": "tick_pt"}
_ALONE = 0.05                    # routes: a property changed between two copies from 5% (log), unchanged under it
_ROUTE_MIN = 5                   # ... fits over five pairs or more
_JOINT_KEEP = 0.05               # ... joint fit: a property kept when 5% of its change is not that of earlier ones


# -- reading ------------------------------------------------------------------

_NONE: frozenset[str] = frozenset()


class Rec:
    """One threshold on one page (its sites combined), or on a whole file."""
    __slots__ = ("_q", "above", "below", "evaluations", "free", "functions", "hist", "measures", "near", "value")

    def __init__(self) -> None:
        self.value: float | None = None
        self.evaluations = 0
        self.below = -math.inf
        self.above = math.inf
        self.near = 0
        self.free = 0
        self.hist: dict[int, int] = {}
        self.functions: frozenset[str] = _NONE     # (shared until set: millions of records)
        self.measures: frozenset[str] = _NONE
        self._q: tuple[float | None, float | None] | None = None     # (q_below, q_above), once read

    def add(self, o: Rec) -> None:
        self._q = None
        if self.value is None:
            self.value = o.value
        self.evaluations += o.evaluations
        self.below = max(self.below, o.below)
        self.above = min(self.above, o.above)
        self.near += o.near
        self.free += o.free
        for k, n in o.hist.items():
            self.hist[k] = self.hist.get(k, 0) + n
        if o.functions and not o.functions <= self.functions:
            self.functions = self.functions | o.functions
        if o.measures and not o.measures <= self.measures:
            self.measures = self.measures | o.measures

    def _quantiles(self) -> tuple[float | None, float | None]:
        if self._q is None:
            self._q = (_quantile([(k, n) for k, n in self.hist.items() if -_Q_REACH <= k < 0], 0.9),
                       _quantile([(k, n) for k, n in self.hist.items() if 0 < k <= _Q_REACH], 0.1))
        return self._q

    def q_below(self) -> float | None:
        """90th percentile of the measured factors under 1 (from 1/16)."""
        return self._quantiles()[0]

    def q_above(self) -> float | None:
        """10th percentile of the measured factors over 1 (to 16)."""
        return self._quantiles()[1]


def _quantile(bins: list[tuple[int, int]], q: float) -> float | None:
    total = sum(n for _, n in bins)  # whole numbers
    if not total:
        return None
    acc = 0
    for k, n in sorted(bins):
        acc += n
        if acc >= q * total:
            return float(2.0 ** (k / _BINS))
    return float(2.0 ** (max(bins)[0] / _BINS))


class FileData:
    """One margins file: per page its properties and thresholds; and the
    --verify results beside it, when there are any."""

    def __init__(self, name: str) -> None:
        self.name = name
        self.source = name.rsplit("@", 1)[-1]
        self.route = name.rsplit("@", 1)[0] if "@" in name else ""
        self.features: dict[int, dict[str, Any]] = {}
        self.pages: dict[int, dict[str, Rec]] = {}
        self.verify: dict[str, dict[str, tuple[float, float | None, float | None]]] = {}
        self.sizes: dict[int, dict[str, float]] = {}    # per page, as drawn (sizes.tsv)

    @property
    def folder(self) -> str:
        """The PDF's own directory (the scales suite: the tool)."""
        return self.route.rsplit("@", 1)[-1]

    def whole(self) -> dict[str, Rec]:
        out: dict[str, Rec] = {}
        for thr in self.pages.values():
            for k, r in thr.items():
                out.setdefault(k, Rec()).add(r)
        return out


def _num(x: str) -> float | None:
    try:
        v = float(x)
    except ValueError:
        return None
    return v if math.isfinite(v) else None


def read(path: str) -> FileData:
    """One margins file (and NAME.verify.csv beside it)."""
    base = os.path.basename(path)
    fd = FileData(base[:-len(".margins.csv")] if base.endswith(".margins.csv") else base.rsplit(".", 1)[0])
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            page = int(r.get("page") or 0)
            if r["kind"] == "feature":
                v = r["value"]
                fd.features.setdefault(page, {})[r["threshold"]] = v if r["threshold"] == "tool" else _num(v)
                continue
            rec = Rec()
            rec.value = _num(r["value"])
            rec.evaluations = int(r["evaluations"] or 0)
            rec.near = int(r["near"] or 0)
            rec.free = int(r["free"] or 0)
            if r["below"]:
                rec.below = float(r["below"])
            if r["above"]:
                rec.above = float(r["above"])
            for kv in (r.get("hist") or "").split(";"):
                if kv:
                    k, n = kv.split(":")
                    rec.hist[int(k)] = rec.hist.get(int(k), 0) + int(n)
            if r.get("function"):
                rec.functions = frozenset((r["function"],))
            if r.get("measure"):
                rec.measures = frozenset((r["measure"],))
            fd.pages.setdefault(page, {}).setdefault(r["threshold"], Rec()).add(rec)
    vpath = path[:-len(".margins.csv")] + ".verify.csv" if path.endswith(".margins.csv") else ""
    if vpath and os.path.exists(vpath):
        with open(vpath, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                dec = _num(r["decision"])
                if dec is None:
                    continue
                fd.verify.setdefault(r["threshold"], {})[r["side"]] = (dec, _num(r["output"]), _num(r["changed"]))
    return fd


def read_sizes(path: str) -> dict[str, dict[int, dict[str, float]]]:
    """sizes.tsv (tests/margins.sh): {name: {page: {size: points}}}, the
    sizes as drawn, from the PDFs' .meta files."""
    out: dict[str, dict[int, dict[str, float]]] = {}
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            try:
                page = int(r.get("page") or "")
            except ValueError:
                continue
            vals = {k: v for k, x in r.items() if k not in ("name", "page") and x
                    and (v := _num(x)) is not None and v > 0}
            out.setdefault(r.get("name") or "", {})[page] = vals
    return out


# -- statistics -----------------------------------------------------------------

def _ranks(xs: list[float]) -> list[float]:
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    r = [0.0] * len(xs)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]:
            j += 1
        for k in range(i, j + 1):
            r[order[k]] = (i + j) / 2.0
        i = j + 1
    return r


def spearman(a: list[float], b: list[float]) -> float | None:
    """Spearman's rank correlation; None when either side does not vary."""
    if len(a) < 3:
        return None
    return pearson(_ranks(a), _ranks(b))


def pearson(a: list[float], b: list[float]) -> float | None:
    if len(a) < 3:
        return None
    ma, mb = statistics.fmean(a), statistics.fmean(b)
    num = exact_sum((x - ma) * (y - mb) for x, y in zip(a, b))
    den = math.sqrt(exact_sum((x - ma) ** 2 for x in a) * exact_sum((y - mb) ** 2 for y in b))
    return num / den if den else None


def fit(xs: list[float], ys: list[float]) -> tuple[float, float, float] | None:
    """Least squares y = a + s x: (slope s, correlation, residual standard deviation)."""
    if len(xs) < 3:
        return None
    mx, my = statistics.fmean(xs), statistics.fmean(ys)
    sxx = exact_sum((x - mx) ** 2 for x in xs)
    if not sxx:
        return None
    s = exact_sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx
    res = [y - my - s * (x - mx) for x, y in zip(xs, ys)]
    r = pearson(xs, ys)
    return s, (r if r is not None else 0.0), math.sqrt(exact_sum(e * e for e in res) / max(1, len(res) - 2))


def fit0(xs: list[float], ys: list[float]) -> tuple[float, float, float] | None:
    """Least squares through the origin y = s x (changes between copies):
    (slope s, correlation, residual standard deviation)."""
    if len(xs) < 3:
        return None
    sxx = exact_sum(x * x for x in xs)
    if not sxx:
        return None
    s = exact_sum(x * y for x, y in zip(xs, ys)) / sxx
    res = [y - s * x for x, y in zip(xs, ys)]
    syy = exact_sum(y * y for y in ys)
    r = s * math.sqrt(sxx / syy) if syy else 0.0       # (uncentred: changes are measured from zero)
    return s, r, math.sqrt(exact_sum(e * e for e in res) / max(1, len(res) - 1))


def joint_fit(rows: list[list[float]], ys: list[float], min_keep: float = _JOINT_KEEP
              ) -> tuple[list[float | None], float] | None:
    """Least squares through the origin on several columns at once (modified
    Gram-Schmidt).  A column is left out (None) when less than `min_keep` of
    its length is not explained by the columns before it - it always
    changed together with them.  (coefficients, residual standard deviation)."""
    n = len(rows)
    if not n:
        return None
    m = len(rows[0])
    cols = [[r[j] for r in rows] for j in range(m)]
    q: list[list[float]] = []            # orthonormal columns kept
    r_mat: list[list[float]] = []        # their coefficients on the original columns kept
    kept: list[int] = []
    for j in range(m):
        v = cols[j][:]
        norm0 = math.sqrt(exact_sum(x * x for x in v))
        if norm0 == 0:
            continue
        coef = []
        for qi in q:
            c = exact_sum(a * b for a, b in zip(qi, v))
            coef.append(c)
            v = [a - c * b for a, b in zip(v, qi)]
        norm = math.sqrt(exact_sum(x * x for x in v))
        if norm < min_keep * norm0:
            continue
        q.append([x / norm for x in v])
        r_mat.append(coef + [norm])
        kept.append(j)
    if not kept or n <= len(kept):
        return None
    k = len(kept)
    qty = [exact_sum(a * b for a, b in zip(qi, ys)) for qi in q]
    beta = [0.0] * k                     # back substitution: R beta = Q'y
    for i in range(k - 1, -1, -1):
        s = qty[i] - exact_sum(r_mat[l][i] * beta[l] for l in range(i + 1, k))
        beta[i] = s / r_mat[i][i]
    out: list[float | None] = [None] * m
    for i, j in enumerate(kept):
        out[j] = beta[i]
    pred = [exact_sum(beta[i] * rows[t][j] for i, j in enumerate(kept)) for t in range(n)]
    sd = math.sqrt(exact_sum((y - p) ** 2 for y, p in zip(ys, pred)) / max(1, n - k))
    return out, sd


def _q(xs: list[float], q: float) -> float:
    xs = sorted(xs)
    return xs[min(len(xs) - 1, max(0, round(q * (len(xs) - 1))))]


def widths(intervals: list[tuple[float, float]]) -> tuple[float, float]:
    """Log widths of the range of factors inside every interval [lo, hi]
    (log factors; -inf / inf for an open end) and inside all but up to 2.5%
    at either end; negative when there is none (-inf: unbounded both ways
    is given as inf)."""
    if not intervals:
        return math.nan, math.nan
    los = [lo for lo, _ in intervals]
    his = [hi for _, hi in intervals]
    w_all = min(his) - max(los)
    w95 = _q(his, _DROP) - _q(los, 1 - _DROP)
    return w_all, w95


# -- the summary ------------------------------------------------------------------

def _f(x: float | None, digits: str = "%.3g") -> str:
    if x is None or math.isnan(x):
        return ""
    if x == math.inf:
        return "inf"
    if x == -math.inf:
        return "-inf"
    return digits % x


def _short(k: str) -> str:
    return k.removeprefix("pdfpoints.")


def _units() -> dict[str, tuple[str, bool]]:
    """{module.NAME: (kind, fixed)} from the catalogue."""
    try:
        from .. import thresholds
        return {"{}.{}".format(c["module"], c["name"]): (c["kind"], c["fixed"]) for c in thresholds.catalogue()}
    except Exception:  # noqa: BLE001 - a developer tool: no catalogue, no kinds
        return {}


class _Page:
    __slots__ = ("features", "file", "page", "thr")

    def __init__(self, file: FileData, page: int, features: dict[str, Any], thr: dict[str, Rec]) -> None:
        self.file, self.page, self.features, self.thr = file, page, features, thr

    @property
    def key(self) -> tuple[str, int]:
        return (self.file.source, self.page)


def _abs(r: Rec, f: float | None) -> float | None:
    if f is None or r.value is None or not math.isfinite(f) or f <= 0 or r.value == 0:
        return None
    return f * abs(r.value)


def _by_source(points: Iterable[tuple[tuple[str, int], float, float]]) -> tuple[list[float], list[float]]:
    """(x, y) points averaged per source page (routes of one source count once)."""
    acc: dict[tuple[str, int], list[tuple[float, float]]] = {}
    for key, x, y in points:
        acc.setdefault(key, []).append((x, y))
    xs = [statistics.fmean(p[0] for p in v) for v in acc.values()]
    ys = [statistics.fmean(p[1] for p in v) for v in acc.values()]
    return xs, ys


def _threshold_rows(names: list[str], by_thr: dict[str, list[_Page]], files: list[FileData],
                    units: dict[str, tuple[str, bool]]) -> tuple[list[list[str]], dict[str, dict[str, Any]]]:
    """The table of thresholds, and each one's value and unit."""
    rows = [["threshold", "unit", "value", "files", "pages", "decision_lo", "decision_lo_file", "decision_hi",
             "decision_hi_file", "near_pages", "q_below", "q_above", "output_lo", "output_hi", "verified_files",
             "fixed"]]
    info: dict[str, dict[str, Any]] = {}
    for k in names:
        pp = by_thr[k]
        lo_pg = max(pp, key=lambda p: p.thr[k].below)
        hi_pg = min(pp, key=lambda p: p.thr[k].above)
        qb = [x for x in (p.thr[k].q_below() for p in pp) if x is not None]
        qa = [x for x in (p.thr[k].q_above() for p in pp) if x is not None]
        out_lo, out_hi, nv = -math.inf, math.inf, 0
        for fd in files:
            ver = fd.verify.get(k)
            if not ver:
                continue
            nv += 1
            down, up = ver.get("down"), ver.get("up")
            if down and down[1] is not None:
                out_lo = max(out_lo, down[1])
            if up and up[1] is not None:
                out_hi = min(out_hi, up[1])
        value = next((p.thr[k].value for p in pp if p.thr[k].value is not None), None)
        unit, fixed = units.get(k, ("", False))
        info[k] = {"value": value, "unit": unit}
        rows.append([_short(k), unit, _f(value, "%g"), str(len({p.file.name for p in pp})), str(len(pp)),
                     _f(lo_pg.thr[k].below if lo_pg.thr[k].below > -math.inf else None),
                     lo_pg.file.name if lo_pg.thr[k].below > -math.inf else "",
                     _f(hi_pg.thr[k].above if hi_pg.thr[k].above < math.inf else None),
                     hi_pg.file.name if hi_pg.thr[k].above < math.inf else "",
                     str(sum(1 for p in pp if p.thr[k].near)),
                     _f(statistics.median(qb) if qb else None), _f(statistics.median(qa) if qa else None),
                     _f(out_lo if nv and out_lo > -math.inf else None), _f(out_hi if nv and out_hi < math.inf else None),
                     str(nv), "yes" if fixed else ""])
    return rows, info


def _scaling_rows(names: list[str], by_thr: dict[str, list[_Page]],
                  info: dict[str, dict[str, Any]]) -> list[list[str]]:
    """The table of how the thresholds' margins go with the pages' properties."""
    rows = [["threshold", "unit", "property", "sources", "slope_above", "r_above", "sd_above", "slope_below",
             "r_below", "pages", "width_all_fixed", "width95_fixed", "best_s", "width_all_best", "width95_best",
             "distinct"]]
    for k in names:
        pp = by_thr[k]
        for prop in _PROPS:
            pts = [(p, p.features.get(prop)) for p in pp]
            pts2 = [(p, v) for p, v in pts if isinstance(v, float) and v > 0]
            if len({p.key for p, _ in pts2}) < _MIN_SOURCES:
                continue
            above = [(p.key, math.log(v), math.log(qa1)) for p, v in pts2
                     if (qa1 := _abs(p.thr[k], p.thr[k].q_above())) is not None]
            below = [(p.key, math.log(v), math.log(qb1)) for p, v in pts2
                     if (qb1 := _abs(p.thr[k], p.thr[k].q_below())) is not None]
            xa, ya = _by_source(above)
            fa = fit(xa, ya) if len(xa) >= _MIN_SOURCES else None
            distinct = len({(f"{x:.2g}", f"{y:.2g}") for x, y in zip(xa, ya)})
            fb = fit(*_by_source(below)) if len({x[0] for x in below}) >= _MIN_SOURCES else None
            med = statistics.median(math.log(v) for _, v in pts2)
            best = None
            fixed_w: tuple[float, float] = (math.nan, math.nan)
            for s in _SLOPES:
                iv = []
                for p, v in pts2:
                    r = p.thr[k]
                    shift = s * (math.log(v) - med)
                    lo = math.log(r.below) if r.below > 0 else -math.inf
                    hi = math.log(r.above) if r.above < math.inf else math.inf
                    if lo == -math.inf and hi == math.inf:
                        continue
                    iv.append((lo - shift, hi - shift))
                w = widths(iv)
                if s == 0:
                    fixed_w = w
                if best is None or (not math.isnan(w[1]) and (math.isnan(best[1][1]) or w[1] > best[1][1])):
                    best = (s, w)
            if fa is None and fb is None:
                continue
            assert best is not None
            rows.append([_short(k), info[k]["unit"], prop, str(len({p.key for p, _ in pts2})),
                         _f(fa[0] if fa else None), _f(fa[1] if fa else None, "%.2f"), _f(fa[2] if fa else None),
                         _f(fb[0] if fb else None), _f(fb[1] if fb else None, "%.2f"), str(len(pts2)),
                         _f(fixed_w[0], "%.2f"), _f(fixed_w[1], "%.2f"), _f(best[0], "%g"),
                         _f(best[1][0], "%.2f"), _f(best[1][1], "%.2f"),
                         str(distinct)])
    return rows


def _pair_rows(names: list[str], by_thr: dict[str, list[_Page]], info: dict[str, dict[str, Any]]) -> list[list[str]]:
    """The table of the thresholds that share a function or a measured value."""
    funcs: dict[str, set[str]] = {}
    meas: dict[str, set[str]] = {}
    for k in names:
        funcs[k], meas[k] = set(), set()
        for p in by_thr[k]:
            funcs[k] |= p.thr[k].functions
            meas[k] |= p.thr[k].measures
    by_func: dict[str, set[str]] = {}
    by_meas: dict[str, set[str]] = {}
    for k in names:
        for fn in funcs[k]:
            by_func.setdefault(fn, set()).add(k)
        for m in meas[k]:
            by_meas.setdefault(m, set()).add(k)
    plausible: dict[tuple[str, str], set[str]] = {}
    for group, why in ((by_func, "function"), (by_meas, "measure")):
        for ks in group.values():
            ks2 = sorted(ks)
            if len(ks2) > 40 and why == "function":  # (a function using very many: pairs among them only by measure)
                continue
            for i, a in enumerate(ks2):
                for b in ks2[i + 1:]:
                    plausible.setdefault((a, b), set()).add(why)
    rows = [["a", "b", "why", "value_a", "value_b", "pages", "same_feature_share", "rho_q_above", "sources",
             "rho_above"]]
    for (a, b), whys in sorted(plausible.items()):
        common = [p for p in by_thr[a] if b in p.thr]
        if not common:
            continue
        both: list[tuple[_Page, float, float]] = []
        for p in common:
            fx, fy = _abs(p.thr[a], p.thr[a].above), _abs(p.thr[b], p.thr[b].above)
            if fx is not None and fy is not None:
                both.append((p, fx, fy))
        same_n = len([1 for _, x, y in both if abs(math.log(x / y)) < _SAME_FEATURE])
        qpairs = [(p.key, math.log(qx), math.log(qy)) for p in common
                  if (qx := _abs(p.thr[a], p.thr[a].q_above())) is not None
                  and (qy := _abs(p.thr[b], p.thr[b].q_above())) is not None]
        xs, ys = _by_source(qpairs)
        rho = spearman(xs, ys) if len(xs) >= _MIN_SOURCES else None
        xs2, ys2 = _by_source((p.key, math.log(x), math.log(y)) for p, x, y in both)
        rho2 = spearman(xs2, ys2) if len(xs2) >= _MIN_SOURCES else None
        rows.append([_short(a), _short(b), "+".join(sorted(whys)), _f(info[a]["value"], "%g"),
                     _f(info[b]["value"], "%g"), str(len(common)),
                     _f(same_n / len(both) if both else None, "%.2f"), _f(rho, "%.2f"), str(len(xs)),
                     _f(rho2, "%.2f")])
    return rows


def analyse(files: list[FileData], pairs_shown: int = 30) -> tuple[str, dict[str, list[list[str]]]]:
    """The markdown summary and the full tables."""
    units = _units()
    pages = [_Page(fd, p, fd.features.get(p, {}), thr) for fd in files for p, thr in sorted(fd.pages.items())
             if p > 0]
    names = sorted({k for pg in pages for k in pg.thr})
    by_thr: dict[str, list[_Page]] = {k: [] for k in names}
    for pg in pages:
        for k in pg.thr:
            by_thr[k].append(pg)
    sources = {pg.key for pg in pages}
    routed: dict[tuple[str, int], set[str]] = {}
    for pg in pages:
        routed.setdefault(pg.key, set()).add(pg.file.route)
    matched = len([1 for rs in routed.values() if len(rs) > 1])
    tables: dict[str, list[list[str]]] = {}
    md = ["# Threshold margins", "",
          f"{len(files)} files, {len(pages)} pages ({len(sources)} source pages, {matched} of them drawn by more than one route); {len(names)} thresholds seen.", "",
          ("Factors are of each threshold's value: 'below' the largest that flips a decision under 1, 'above' "
           "the smallest over 1.  q_below / q_above: the 90th / 10th percentile of the measured values next to "
           "the threshold (factors under / over 1, within 16 times), median over pages.  See "
           "pdfpoints/devtools/margins_report.py for the columns."), ""]

    # 1. thresholds
    rows, info = _threshold_rows(names, by_thr, files, units)
    tables["thresholds"] = rows
    md += ["## 1. Thresholds", "", (f"{len(names)} thresholds (the full table: thresholds.tsv).  Decision range within 2% "
            f'on some page: {sum(1 for r in rows[1:] if _near_one(r[5], r[7], 0.02))}; within 10%: {sum(1 for r in rows[1:] if _near_one(r[5], r[7], 0.10))}.  Verified with --verify: {sum(1 for r in rows[1:] if r[14] != "0")}.'), ""]
    md += _md_table(rows[0][:4] + rows[0][5:12] + rows[0][12:15],
                    [r[:4] + r[5:12] + r[12:15] for r in sorted(rows[1:], key=lambda r: -int(r[4]))[:60]])

    # 2. scaling
    rows = _scaling_rows(names, by_thr, info)
    tables["scaling"] = rows
    strong = [r for r in rows[1:] if r[5] and abs(float(r[5])) >= 0.6 and int(r[3]) >= 20
              and int(r[15]) >= _MIN_DISTINCT]
    gain = [r for r in rows[1:] if r[11] not in ("", "inf") and r[14] not in ("", "inf") and r[12] != "0"
            and float(r[14]) - float(r[11]) >= 0.2 and int(r[15]) >= _MIN_DISTINCT]
    md += ["", "## 2. Scaling with page properties", "",
           ("Slope of log(q_above x value) on log(property) over source pages (scaling.tsv: every threshold and "
            f"property with {_MIN_SOURCES} sources or more; 'distinct': the fit's distinct points, to 2 digits).  Shown "
            f"only for {_MIN_DISTINCT} distinct points or more: fewer are one chart drawn many times, not a scale.  |r| >= 0.6 over 20 sources or more: {len(strong)}.  A scaled form widening the range leaving out up "
            f"to 5% of pages by 0.2 (log) or more: {len(gain)}."), ""]
    md += _md_table(rows[0], sorted(strong, key=lambda r: -abs(float(r[5])))[:40])
    if gain:
        md += ["", "Scaled forms that widen the range (width95: log width leaving out up to 5% of pages):", ""]
        md += _md_table(rows[0], sorted(gain, key=lambda r: float(r[11]) - float(r[14]))[:30])

    # 3. pairs
    rows = _pair_rows(names, by_thr, info)
    tables["pairs"] = rows
    same_rows = [r for r in rows[1:] if r[6] and float(r[6]) >= 0.9 and int(r[5]) >= _MIN_SOURCES]
    corr = [r for r in rows[1:] if r[7] and abs(float(r[7])) >= 0.7 and (not r[6] or float(r[6]) < 0.9)]
    order = [r for r in rows[1:] if "measure" in r[2]]
    md += ["", "## 3. Pairs used together", "",
           (f"{len(rows) - 1} pairs share a function or a measured value (pairs.tsv).  Bounded by one feature (the same "
            f"absolute flip on 90% of their pages or more, {_MIN_SOURCES} pages or more): {len(same_rows)}.  Otherwise correlated "
            f"(|rho| of q_above >= 0.7 over {_MIN_SOURCES} sources or more): {len(corr)}.  Compared with the same value (ordering "
            f"candidates): {len(order)}."),
           "", "### Correlated pairs", ""]
    md += _md_table(rows[0], sorted(corr, key=lambda r: -abs(float(r[7])))[:pairs_shown])
    md += ["", "### One feature bounds both", ""]
    md += _md_table(rows[0], sorted(same_rows, key=lambda r: -int(r[5]))[:pairs_shown])
    md += ["", "### Compared with the same value (ordering candidates)", ""]
    md += _md_table(rows[0], sorted(order, key=lambda r: -int(r[5]))[:pairs_shown])

    # 4. routes
    md += _routes(pages, names, info, tables)

    # 5. verify
    rows = [["file", "threshold", "value", "side", "decision", "output", "changed"]]
    for fd in files:
        for k, vv in sorted(fd.verify.items()):
            for side, (dec, out, ch) in sorted(vv.items()):
                rows.append([fd.name, _short(k), _f(info.get(k, {}).get("value"), "%g"), side, _f(dec),
                             _f(out), _f(ch)])
    tables["verify"] = rows
    if len(rows) > 1:
        wider = sum(1 for r in rows[1:] if r[5] and r[4] and abs(math.log(float(r[5]))) > abs(math.log(float(r[4])))
                    * 1.5 + 0.01)
        md += ["", "## 5. Verify", "",
               (f"{len(rows) - 1} threshold sides searched on {len({r[0] for r in rows[1:]})} files: the output was still unchanged at 'output' (searched to "
                "2x or 1/2), against the decision flip at 'decision'; 'changed', the nearest factor tested at "
                f"which it changed.  Output range clearly wider than the decision range: {wider}."), ""]
        md += _md_table(rows[0], rows[1:200])

    # 6. pages
    rows = [["file", "page", "route", "source", "tool", *_PROPS, "thresholds"]]
    for pg in pages:
        rows.append([pg.file.name, str(pg.page), pg.file.route, pg.file.source, str(pg.features.get("tool") or ""),
                     *(_f(pg.features.get(x)) if isinstance(pg.features.get(x), float) else "" for x in _PROPS),
                     str(len(pg.thr))])
    tables["pages"] = rows
    md += ["", "## 6. Pages", "", f"pages.tsv: each page's tool and properties ({len(pages)} pages)."]
    return "\n".join(md) + "\n", tables


def _size(p: _Page, prop: str, drawn: bool) -> float | None:
    """A page's size `prop` in points: as drawn (sizes.tsv) when asked and
    known (res and scale only as recorded), otherwise as recorded."""
    s = p.file.sizes.get(p.page) if drawn else None
    if s is not None and prop not in ("res", "scale"):
        if prop == "plot":
            w, h = s.get("plot_width_pt"), s.get("plot_height_pt")
            return math.sqrt(w * h) if w and h else None
        return s.get(_SIZE_KEYS[prop])
    v = p.features.get(prop)
    return v if isinstance(v, float) and v > 0 else None


class _Pair:
    """Two copies of one source page: the log changes of their sizes, as
    drawn and as recorded, and the properties that changed."""
    __slots__ = ("a", "b", "changed", "drawn", "folder", "has_drawn", "recorded")

    def __init__(self, a: _Page, b: _Page) -> None:
        self.a, self.b = a, b
        self.drawn: dict[str, float] = {}
        self.recorded: dict[str, float] = {}
        for prop in _ROUTE_PROPS:
            for drawn, d in ((True, self.drawn), (False, self.recorded)):
                xa, xb = _size(a, prop, drawn), _size(b, prop, drawn)
                if xa and xb:
                    d[prop] = math.log(xb / xa)
        self.has_drawn = bool(a.file.sizes.get(a.page)) and bool(b.file.sizes.get(b.page))
        ref = self.drawn if self.has_drawn else self.recorded
        self.changed = frozenset(p for p, v in ref.items() if abs(v) >= _ALONE)
        self.folder = a.file.folder if a.file.folder == b.file.folder else ""


def _d(pr: _Pair, src: str) -> dict[str, float]:
    return pr.drawn if src == "drawn" else pr.recorded


def _routes(pages: list[_Page], names: list[str], info: dict[str, dict[str, Any]],
            tables: dict[str, list[list[str]]]) -> list[str]:
    """Section 4: how each threshold's measured values move between copies
    of one source page, per size property (routes.tsv)."""
    groups: dict[tuple[str, int], list[_Page]] = {}
    for pg in pages:
        groups.setdefault(pg.key, []).append(pg)
    groups = {g: v for g, v in groups.items() if len({p.file.route for p in v}) > 1}
    pairs: list[_Pair] = []
    against_base = 0
    for grp in groups.values():
        base = [p for p in grp if p.file.route.split("@", 1)[0] == "base"]
        if base:
            pairs += [_Pair(base[0], q) for q in grp if q is not base[0]]
            against_base += len(grp) - 1
        else:
            pairs += [_Pair(grp[i], grp[j]) for i in range(len(grp)) for j in range(i + 1, len(grp))]
    folders = sorted({p.folder for p in pairs if p.folder})
    by_k: dict[str, list[_Pair]] = {}
    for pr in pairs:
        for k in pr.a.thr.keys() & pr.b.thr.keys():
            by_k.setdefault(k, []).append(pr)

    def changes(k: str) -> list[tuple[_Pair, float, float | None]]:
        """(pair, change of log(q_above x value), of log(q_below x value))."""
        out = []
        for pr in by_k.get(k, []):
            ra, rb = pr.a.thr[k], pr.b.thr[k]
            ya, yb = _abs(ra, ra.q_above()), _abs(rb, rb.q_above())
            if ya is None or yb is None:
                continue
            yba, ybb = _abs(ra, ra.q_below()), _abs(rb, rb.q_below())
            out.append((pr, math.log(yb / ya),
                        math.log(ybb / yba) if yba is not None and ybb is not None else None))
        return out

    head = ["threshold", "unit", "from", "property", "folder", "alone_pairs", "sources", "slope", "r", "sd",
            "unchanged_share", "slope_below", "joint", "joint_sd", "joint_pairs"]
    rows = [head]
    for k in names:
        got = changes(k)
        for src in ("drawn", "recorded"):
            for folder in ["all"] + (folders if len(folders) > 1 else []):
                sel = [(pr, dy, dyb) for pr, dy, dyb in got
                       if (src == "recorded" or pr.has_drawn) and (folder == "all" or pr.folder == folder)]
                if len(sel) < _ROUTE_MIN:
                    continue
                cols = [p for p in _ROUTE_PROPS if all(p in _d(pr, src) for pr, _, _ in sel)
                        and any(abs(_d(pr, src)[p]) >= _ALONE for pr, _, _ in sel)]
                jf = joint_fit([[_d(pr, src)[p] for p in cols] for pr, _, _ in sel], [dy for _, dy, _ in sel]) \
                    if cols else None
                for i, prop in enumerate(_ROUTE_PROPS):
                    alone = [(_d(pr, src)[prop], dy, dyb, pr.a.key) for pr, dy, dyb in sel
                             if pr.changed == {prop} and prop in _d(pr, src)]
                    f = fit0([x for x, _, _, _ in alone], [y for _, y, _, _ in alone]) \
                        if len(alone) >= _ROUTE_MIN else None
                    below = [(x, yb) for x, _, yb, _ in alone if yb is not None]
                    fb = fit0([x for x, _ in below], [y for _, y in below]) if len(below) >= _ROUTE_MIN else None
                    coef = jf[0][cols.index(prop)] if jf and prop in cols else None
                    if f is None and coef is None:
                        continue
                    same = sum(1 for _, y, _, _ in alone if abs(y) < 1e-9)
                    rows.append([_short(k), info[k]["unit"], src, prop, folder, str(len(alone)),
                                 str(len({a[3] for a in alone})), _f(f[0] if f else None),
                                 _f(f[1] if f else None, "%.2f"), _f(f[2] if f else None, "%.2f"),
                                 _f(same / len(alone) if alone else None, "%.2f"), _f(fb[0] if fb else None),
                                 _f(coef), _f(jf[1] if jf and coef is not None else None, "%.2f"),
                                 str(len(sel)) if coef is not None else ""])
    tables["routes"] = rows
    drawn_rows = [r for r in rows[1:] if r[2] == "drawn"]
    src = "drawn" if drawn_rows else "recorded"
    main_rows = [r for r in rows[1:] if r[2] == src and r[4] == "all" and r[7]]
    md = ["", "## 4. Routes of one source", "",
          (f"{len(groups)} source pages drawn by more than one route: {len(pairs)} pairs of copies compared ({against_base} against a copy in a "
           f"directory 'base'), sizes as drawn known for {sum(1 for p in pairs if p.has_drawn)}.  Per threshold and property, the slope of the "
           "change of log(q_above x value) with the change of log(property): the exponent with which the "
           f"measured values follow the property ('alone': pairs in which only that property changed by 5% or "
           "more; 'joint': regressed on all properties over every pair - a property that always changed "
           "together with earlier ones is left out, so a joint coefficient with no alone pairs stands for all "
           "of them: figure and page copies change every size at once).  routes.tsv: every threshold, "
           "property, size source (drawn, recorded) and folder."), ""]
    if not main_rows:
        return md + ["(none)"]
    md += [(f"Sizes {src}.  Per property: thresholds fitted alone over {_ROUTE_MIN} pairs or more; of them following the "
            "property (slope >= 0.25, r >= 0.5), unmoved (|slope| < 0.1 and sd < 0.1), and in between."), ""]
    summary = []
    for prop in _ROUTE_PROPS:
        rs = [r for r in main_rows if r[3] == prop]
        if not rs:
            continue
        follow = [r for r in rs if float(r[7]) >= 0.25 and r[8] and float(r[8]) >= 0.5]
        still = [r for r in rs if abs(float(r[7])) < 0.1 and r[9] and float(r[9]) < 0.1]
        summary.append([prop, str(len(rs)), str(len(follow)), str(len(still)),
                        str(len(rs) - len(follow) - len(still)),
                        _f(statistics.median(float(r[7]) for r in follow) if follow else None)])
    md += _md_table(["property", "thresholds", "following", "unmoved", "between", "median_slope_following"],
                    summary)
    shown = [r for r in main_rows if float(r[7]) >= 0.25 and r[8] and float(r[8]) >= 0.5]
    keep = [0, 1, 3, 5, 6, 7, 8, 9, 10, 12, 13]
    md += ["", "Following a property (alone; most pairs first):", ""]
    md += _md_table([head[i] for i in keep], [[r[i] for i in keep] for r in
                                               sorted(shown, key=lambda r: -int(r[5]))[:60]])
    return md


def _near_one(lo: str, hi: str, d: float) -> bool:
    return bool((lo and float(lo) >= 1 - d) or (hi and hi != "inf" and float(hi) <= 1 + d))


def _md_table(head: list[str], rows: list[list[str]]) -> list[str]:
    if not rows:
        return ["(none)"]
    return ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)] + \
        ["| " + " | ".join(c.replace("|", "\\|") for c in r) + " |" for r in rows]


def summarise(paths: list[str], pairs: int = 30, tsv: str | None = None) -> str:
    """The summary of margins files, as markdown; with `tsv` a directory,
    its tables written there too."""
    files = []
    sizes: dict[str, dict[str, dict[int, dict[str, float]]]] = {}
    for p in paths:
        try:
            fd = read(p)
        except (OSError, KeyError, ValueError):
            continue
        folder = os.path.dirname(os.path.abspath(p))
        if folder not in sizes:
            sp = os.path.join(folder, "sizes.tsv")
            try:
                sizes[folder] = read_sizes(sp) if os.path.exists(sp) else {}
            except (OSError, ValueError):
                sizes[folder] = {}
        fd.sizes = sizes[folder].get(fd.name, {})
        files.append(fd)
    md, tables = analyse(files, pairs)
    if tsv:
        os.makedirs(tsv, exist_ok=True)
        for name, rows in tables.items():
            with open(os.path.join(tsv, name + ".tsv"), "w", newline="", encoding="utf-8") as f:
                csv.writer(f, delimiter="\t", lineterminator="\n").writerows(rows)
    return md


# -- --verify: where the output changes ------------------------------------------------

def _program() -> str:
    # (pdfgraph2csv.py stands beside the package: up from devtools/ and pdfpoints/)
    return os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "pdfgraph2csv.py")


_CLEAN_ENV = ("PDFPOINTS_MARGINS", "PDFPOINTS_PAGE_CACHE", "PDFPOINTS_SET", "PDFPOINTS_TYPEGUARD", "PDFPOINTS_SCALED",
              "PDFPOINTS_SCALED_LOG", "PDFPOINTS_ROLES")


def _run(pdf: str, setting: str, tmp: str, scaled: str | None = None) -> bytes | None:
    """The output (CSV and meta file) of a run with PDFPOINTS_SET=setting
    (and PDFPOINTS_SCALED=scaled); None when the run fails."""
    env = dict(os.environ)
    for v in _CLEAN_ENV:
        env.pop(v, None)
    if setting:
        env["PDFPOINTS_SET"] = setting
    if scaled:
        env["PDFPOINTS_SCALED"] = scaled
    out, meta = os.path.join(tmp, "v.csv"), os.path.join(tmp, "v.meta")
    for p in (out, meta):
        if os.path.exists(p):
            os.remove(p)
    try:
        r = subprocess.run([sys.executable, "-I", _program(), pdf, "-o", out, "-meta", meta], env=env,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=_VERIFY_TIMEOUT, check=False)
    except subprocess.TimeoutExpired:
        return None
    if r.returncode != 0:
        return None
    data = b""
    for p in (out, meta):
        if os.path.exists(p):
            with open(p, "rb") as f:
                data += f.read() + b"\0"
    return data


def verify(pdf: str, margins: str, out: str, n: int = _VERIFY_N, cap: float = _VERIFY_CAP,
           keys: list[str] | None = None, scaled: str | None = None) -> int:
    """For the n thresholds of the file with a decision flip nearest 1 (within
    25%), search each side for the factor at which the output (CSV and meta
    file) changes: first at cap (or 1/cap), then halving the distance (in
    log) from the decision flip.  Counts move in whole steps.  Writes
    out: threshold, value, side, decision, output (the largest factor
    tested with the output unchanged), changed (the smallest tested with
    it changed), runs.  With `keys` (module.NAME, with or without the
    "pdfpoints." prefix), those thresholds instead, as far as the file
    evaluates them; with `scaled`, every run (the reference included) has
    PDFPOINTS_SCALED=scaled, so a threshold's form is searched with the
    others it follows (scaled.py).  The decision flips are those recorded
    in `margins` (with the constants): starting points for the search."""
    units = _units()
    fd = read(margins)
    whole = fd.whole()
    want = {k if k.startswith("pdfpoints.") else "pdfpoints." + k for k in keys} if keys else None
    cands = []
    for k, r in whole.items():
        if r.value is None or r.value == 0 or units.get(k, ("", True))[1]:
            continue
        d = min(-math.log(r.below) if r.below > 0 else math.inf, math.log(r.above) if r.above < math.inf
                else math.inf)
        if (want is not None and k in want) or (want is None and d <= math.log(_VERIFY_NEAR)):
            cands.append((d, k, r))
    cands.sort(key=lambda x: x[0])
    if want is not None:
        n = len(cands)
    rows = [["threshold", "value", "side", "decision", "output", "changed", "runs"]]
    with tempfile.TemporaryDirectory() as tmp:
        base = _run(pdf, "", tmp, scaled)
        if base is None:
            print(f"verify: {pdf} fails at the default values", file=sys.stderr)
            return 1
        for _d, k, r in cands[:n]:
            value = r.value
            assert value is not None
            count = float(value).is_integer() and abs(value) >= 1 and _count_like(k, units)
            for side, dec in (("down", r.below), ("up", r.above)):
                if (side == "down" and dec <= 0) or (side == "up" and dec == math.inf):
                    continue
                runs = 0

                def same(factor: float, value: float = value, count: bool = count, k: str = k) -> bool:
                    nonlocal runs
                    runs += 1
                    v = round(value * factor) if count else value * factor
                    got = _run(pdf, f"{_short(k)}={v!r}", tmp, scaled)
                    return got == base
                end = cap if side == "up" else 1 / cap
                if (side == "up" and dec >= end) or (side == "down" and dec <= end):
                    # (no decision flips before the end: the output cannot change there)
                    rows.append([k, f"{value:g}", side, f"{dec:.6g}", f"{dec:.6g}", "", "0"])
                    continue
                if count:
                    # whole steps: from the decision flip to the end, by halves
                    step = 1 if side == "up" else -1
                    lo_n = round(value * dec)              # (the first count flipping a decision)
                    hi_n = max(0, round(value * end))
                    if (hi_n - lo_n) * step < 0:
                        hi_n = lo_n
                    ok, bad = lo_n - step, None            # (counts before it: no decision changes)
                    if same(hi_n / value):
                        ok = hi_n
                    else:
                        bad = hi_n
                        while abs(bad - ok) > 1:
                            mid = (ok + bad) // 2
                            if same(mid / value):
                                ok = mid
                            else:
                                bad = mid
                    rows.append([k, f"{value:g}", side, f"{dec:.6g}", "%.6g" % (ok / value),
                                 "" if bad is None else "%.6g" % (bad / value), str(runs)])
                    continue
                if same(end):
                    rows.append([k, f"{value:g}", side, f"{dec:.6g}", f"{end:.6g}", "", str(runs)])
                    continue
                lo_l, hi_l = math.log(dec), math.log(end)    # (lo_l: unchanged - decisions only past it)
                lo_l += (hi_l - lo_l) * 1e-3
                for _ in range(_VERIFY_STEPS):
                    mid_l = (lo_l + hi_l) / 2
                    if same(math.exp(mid_l)):
                        lo_l = mid_l
                    else:
                        hi_l = mid_l
                rows.append([k, f"{value:g}", side, f"{dec:.6g}", f"{math.exp(lo_l):.6g}", f"{math.exp(hi_l):.6g}",
                             str(runs)])
    with open(out, "w", newline="", encoding="utf-8") as f:
        csv.writer(f, lineterminator="\n").writerows(rows)
    return 0


_FORM_FACTORS: tuple[float, ...] = (0.5, 0.71, 1.0, 1.41, 2.0)   # --verify-form: the factors of the threshold tried, both ways


def _page_rows(path: str) -> dict[int, list[tuple[tuple[str, str], ...]]]:
    """A CSV output's rows by page: (column, value) pairs, the page column
    and empty cells left out, numbers to 4 significant digits (copies of a
    chart drawn at other sizes round their values differently).  Legend
    keys (legend_key 1) are left out: where a legend sits depends on the
    sizes, not the data."""
    out: dict[int, list[tuple[tuple[str, str], ...]]] = {}
    with open(path, newline="", encoding="utf-8") as f:
        rd = csv.reader(f)
        head = next(rd, [])
        key_col = head.index("legend_key") if "legend_key" in head else None
        for r in rd:
            if not r or not r[0].isdigit():
                continue
            if key_col is not None and key_col < len(r) and r[key_col] == "1":
                continue
            cells = []
            for h, c in zip(head[1:], r[1:]):
                if c == "":
                    continue
                parts = []
                for x in c.split(","):
                    v = _num(x)
                    parts.append(x if v is None else f"{v:.4g}")
                cells.append((h, ",".join(parts)))
            out.setdefault(int(r[0]), []).append(tuple(cells))
    return {p: sorted(v) for p, v in out.items()}


def _run_rows(pdf: str, setting: str, scaled: str | None, pages: str | None, tmp: str
              ) -> dict[int, list[tuple[tuple[str, str], ...]]] | None:
    """The rows of a run, by page (_page_rows); None when it fails."""
    env = dict(os.environ)
    for v in _CLEAN_ENV:
        env.pop(v, None)
    if setting:
        env["PDFPOINTS_SET"] = setting
    if scaled:
        env["PDFPOINTS_SCALED"] = scaled
    out = os.path.join(tmp, "f.csv")
    if os.path.exists(out):
        os.remove(out)
    cmd = [sys.executable, "-I", _program(), pdf, "-o", out] + (["--pages", pages] if pages else [])
    try:
        r = subprocess.run(cmd, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           timeout=_VERIFY_TIMEOUT, check=False)
    except subprocess.TimeoutExpired:
        return None
    if r.returncode != 0:
        return None
    return _page_rows(out) if os.path.exists(out) else {}


def verify_form(form: str, base_pdf: str, copies: list[str], out: str,
                factors: tuple[float, ...] = _FORM_FACTORS, pages: str | None = None) -> int:
    """Does a threshold's form (a PDFPOINTS_SCALED spec; its first item
    names the threshold) keep copies of a chart drawn at other sizes on the
    output of the baseline copy?  Each copy is run with the threshold at
    each factor of its constant (PDFPOINTS_SET), as a constant ("fixed")
    and with the form ("scaled", whose `base` is then that factor times the
    constant), and each page is compared with the same page of `base_pdf`
    run with the constants (the copies hold the same data, so its output is
    what every copy should give).  Writes out: copy, page, mode, factor,
    same (1 or 0), rows (the copy's), rows_base."""
    from .. import thresholds
    from . import scaled
    key = (scaled.split_items(form) or [""])[0].partition("=")[0].strip()
    c = thresholds.resolve(key, thresholds.catalogue())
    if c is None:
        print(f"verify-form: no threshold {key}", file=sys.stderr)
        return 2
    t0 = c["value"]
    rows = [["copy", "page", "mode", "factor", "same", "rows", "rows_base"]]
    with tempfile.TemporaryDirectory() as tmp:
        ref = _run_rows(base_pdf, "", None, pages, tmp)
        if ref is None:
            print(f"verify-form: {base_pdf} fails at the constants", file=sys.stderr)
            return 1
        for copy in copies:
            for mode in ("fixed", "scaled"):
                for f in factors:
                    v = t0 * f
                    if isinstance(t0, int):
                        v = round(v)
                    setting = "" if f == 1 else f"{key}={v!r}"
                    got = _run_rows(copy, setting, form if mode == "scaled" else None, pages, tmp)
                    if got is None:
                        continue
                    for page in sorted(set(ref) | set(got)):
                        rows.append([copy, str(page), mode, f"{f:g}", "1" if ref.get(page) == got.get(page) else "0",
                                     str(len(got.get(page, []))), str(len(ref.get(page, [])))])
    with open(out, "w", newline="", encoding="utf-8") as fo:
        csv.writer(fo, lineterminator="\n").writerows(rows)
    return 0


def _count_like(k: str, units: dict[str, tuple[str, bool]]) -> bool:
    """A threshold that is a count (moved in whole steps: margins.is_count)."""
    from .. import thresholds
    from .margins import is_count
    for c in thresholds.catalogue():
        if "{}.{}".format(c["module"], c["name"]) == k:
            return is_count(c["kind"], c["value"])
    return False


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args[:1] == ["--verify-form"]:
        rest = args[1:]
        factors, pages, pos = _FORM_FACTORS, None, []
        i = 0
        while i < len(rest):
            if rest[i] == "-f":
                factors = tuple(float(x) for x in rest[i + 1].split(","))
                i += 2
            elif rest[i] == "--pages":
                pages = rest[i + 1]
                i += 2
            else:
                pos.append(rest[i])
                i += 1
        if len(pos) < 4:
            print("usage: python3 -m pdfpoints.devtools.margins_report --verify-form SPEC OUT.csv BASE.pdf COPY.pdf ... "
                  "[-f 0.5,0.71,1,1.41,2] [--pages LIST]", file=sys.stderr)
            return 2
        return verify_form(pos[0], pos[2], pos[3:], pos[1], factors, pages)
    if args[:1] == ["--verify"]:
        rest = args[1:]
        n, cap = _VERIFY_N, _VERIFY_CAP
        keys: list[str] = []
        scaled = None
        pos = []
        i = 0
        while i < len(rest):
            if rest[i] == "-n":
                n = int(rest[i + 1])
                i += 2
            elif rest[i] == "--cap":
                cap = float(rest[i + 1])
                i += 2
            elif rest[i] == "-k":
                keys.append(rest[i + 1])
                i += 2
            elif rest[i] == "--scaled":
                scaled = rest[i + 1]
                i += 2
            else:
                pos.append(rest[i])
                i += 1
        if len(pos) != 3:
            print("usage: python3 -m pdfpoints.devtools.margins_report --verify PDF MARGINS.csv OUT.verify.csv "
                  "[-n N] [--cap F] [-k KEY ...] [--scaled SPEC]", file=sys.stderr)
            return 2
        return verify(pos[0], pos[1], pos[2], n, cap, keys or None, scaled)
    pairs, tsv = 30, None
    while args[:1] in (["--pairs"], ["--tsv"]):
        if args[0] == "--pairs":
            pairs = int(args[1])
        else:
            tsv = args[1]
        args = args[2:]
    if not args:
        print("usage: python3 -m pdfpoints.devtools.margins_report [--pairs N] [--tsv DIR] MARGINS.csv ...", file=sys.stderr)
        return 2
    sys.stdout.write(summarise(args, pairs, tsv))
    return 0


if __name__ == "__main__":
    sys.exit(main())
