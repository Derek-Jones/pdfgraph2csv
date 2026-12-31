"""The values of an output row worked out from its point and graph: exponent-
form axes, ranges written min,max, marker offsets, uncertainties and extras,
category values estimated between numeric labels, pairs, error bar ends, and
the sort key along x.
"""

from __future__ import annotations

import bisect
import math
import re
from collections.abc import Sequence
from typing import TYPE_CHECKING, NamedTuple

from ..charts import BOX_SHAPES
from ..charts.finance import PRICE_SHAPES
from ..colours import color_name
from ..marks.symbols import LINE_SHAPES
from ..model import (
    Axis,
    AxisMap,
    GraphOut,
    NominalMap,
    Point,
    Symbol,
    is_nominal,
    text_of,
)
from ..parse import category_ranges, parse_range, range_text, range_unit
from ..scales import (
    map_number,
    nominal_rank,
    value_at,
)
from ..scope import once_a_page
from ..typing_compat import assert_never
from .row_record import PointExtras, RowExtras

if TYPE_CHECKING:
    from ..charts.errbars import BarEnds, ErrorBars
    from ..page import Page

_EXP_TEXT = re.compile(r"(?:^[+-]?|[x\u00d7*])10\^|\d[eE][+-]?\d")
_EXP_SHARE = 0.5   # an axis in exponent form: half its labels or more written so


def exponent_labels(a: Axis) -> bool:
    """Whether an axis's labels are written in exponent form ("10^154",
    "2x10^3", "1e-5"): half of them or more (a log axis may write "1" and
    "10" plainly).  Its values are then written in exponent form too
    (dm-book-433, at the user's request).  Memoised on the axis."""
    got = a.get("exp_labels")
    if got is None:
        texts = [text_of(t).replace(" ", "").replace("\u2212", "-") for _, t in a["labels"]]
        got = bool(texts) and sum(1 for x in texts if _EXP_TEXT.search(x)) >= _EXP_SHARE * len(texts)
        a["exp_labels"] = got
    return got


@once_a_page
def _name_ranges(m: NominalMap) -> tuple[dict[str, tuple[float, float]] | None, str | None]:
    """The ranges a category axis's names give (None: they are none), and
    the one unit they are written in."""
    names = [str(n) for _, n in m["ticks"]]
    units = {u for u in (range_unit(n) for n in names) if u}
    return category_ranges(names), units.pop() if len(units) == 1 else None


def range_category(m: AxisMap, cat: str) -> str:
    """A category of a nominal axis whose labels all name ranges of values
    (parse.category_ranges) written "min,max"; any other category as
    it is.  A category that is no label (a group between labels named by
    text.grouplabels.unlabelled_groups) is read with the labels' unit."""
    if m["kind"] != "nominal" or not cat:
        return cat
    ranges, unit = _name_ranges(m)
    if ranges is None:
        return cat
    r = ranges.get(cat) or parse_range(cat, unit)
    return range_text(r) if r is not None else cat


_MARKER_SHAPES = ("circle", "square", "triangle", "diamond", "plus", "cross", "star", "asterisk", "pentagon",
                  "hexagon", "polygon", "ring", "rectangle")


def marker_offset(s: Symbol, g: GraphOut, page: Page) -> tuple[float, float] | None:
    """The page-point offset of a marker's centre, as read, from its point,
    for the producer of its graph and its symbol (producers.profiles:
    measured by pdf-habits.sh as a share of the marker's size, the larger
    of its width and height); None when none was measured, for other
    kinds of symbol, and on a page read turned or a graph turned (the
    offsets are in the page's own directions)."""
    prof = g.get("producer")
    if prof is None or s.shape not in _MARKER_SHAPES or page.turn or g["rot"]:
        return None
    o = prof.marker_offset(s.shape)
    if o is None:
        return None
    size = max(s.w or 0.0, s.h or 0.0) or s.size
    return (o[0] * size, o[1] * size) if size > 0 else None


_UNC_DIGITS = 2      # an uncertainty written to 2 significant digits


def value_uncertainty(a: Axis, c: float, res: float | None) -> float | None:
    """The +- of a value read at page position `c` on axis `a`, in data
    units: the spread of the axis's tick positions (or what its producer's tick
    marks are known to be off by) and the resolution of
    the point's coordinates (page points, added in quadrature) times the
    scale's slope there, plus the scale fit's largest residual (linear: a
    share of the labels' range; log: of their log range).  None on a
    category axis or where the scale gives no number."""
    m = a["map"]
    if m["kind"] == "nominal" or m["kind"] == "piecewise":
        return None
    try:
        lo, hi, v = map_number(m, c - 0.5), map_number(m, c + 0.5), map_number(m, c)
    except (ValueError, OverflowError, ZeroDivisionError):
        return None
    if not all(math.isfinite(t) for t in (lo, hi, v)):
        return None
    u_page = math.hypot(a.get("tick_unc") or a.get("scale_unc") or 0.0, res or 0.0)
    u = abs(hi - lo) * u_page
    if m["kind"] == "linear":
        u += m["resid"] * m["range"]
    elif m["kind"] == "log":
        u += abs(v) * math.log(10) * m["resid"] * m["range"]
    elif m["kind"] != "func":
        assert_never(m)
    if u <= 0:
        return 0.0
    return float(f"{u:.{_UNC_DIGITS}g}")


def point_extras(s: Symbol, g: GraphOut, xc: float, yc: float, res: float | None, d: float,
                 key: bool, step: float | None = None) -> PointExtras:
    """--json: a point's fields that only the JSON output writes (see
    docs/json-output.txt): filled or open, its uncertainties, a bar's or
    tile's size in data units, its two colours, hatched, a picture, a
    printed value's text, its distance outside the plot, whether its
    marker is cut by the plot's edge, its drawing step and rank.  `step`:
    the page step the position is good to by its producer's measured
    accuracy (producers.resolution), when known: the uncertainties are
    then of that step where it is coarser than the coordinates'."""
    out: PointExtras = {"d": d, "res": res, "idx": s.idx}
    if s.made_by:
        out["made_by"] = s.made_by   # (PDFPOINTS_PROVENANCE: devtools/provenance.py)
    if s.shape not in ("bar", "line", "stem", "tick", "tile", "errorbar", "area", "band-upper", "band-lower") \
            and s.shape not in BOX_SHAPES and s.shape not in PRICE_SHAPES and s.shape not in LINE_SHAPES:
        out["filled"] = bool(s.filled)
    if not key:
        pos = max(res or 0.0, step or 0.0) or None
        out["x_unc"] = value_uncertainty(g["x"], xc, pos)
        out["y_unc"] = value_uncertainty(g["y"], yc, pos)
    w, h = s.w, s.h
    if w and h and s.shape in ("bar", "tile"):
        ww, hh = (h, w) if g["rot"] else (w, h)
        mx, my = g["x"]["map"], g["y"]["map"]
        if mx["kind"] not in ("nominal", "piecewise"):
            out["width"] = abs(map_number(mx, xc + ww / 2) - map_number(mx, xc - ww / 2))
        if my["kind"] not in ("nominal", "piecewise"):
            out["height"] = abs(map_number(my, yc + hh / 2) - map_number(my, yc - hh / 2))
    if s.paint_rgb is not None:
        out["fill_hex"] = color_name(s.paint_rgb)[1]
    if s.outline_rgb is not None:
        out["outline_hex"] = color_name(s.outline_rgb)[1]
    if s.direction:
        out["direction"] = s.direction
    if s.hatched:
        out["hatched"] = 1
    if s.image or s.picture:
        out["picture"] = 1
    if s.x_text:
        out["x_text"] = s.x_text
    if (slot := s.slot) is not None:
        out["rank"] = slot[1]
    # a marker cut by the plot's edge: its middle inside, its extent across
    x0, y0, x1, y1 = g["rect"]
    r = s.size / 2
    if r > 0 and d <= 1e-6 and (s.cx - r < x0 or s.cx + r > x1 or s.cy - r < y0 or s.cy + r > y1):
        out["clipped"] = 1
    return out


def label_tick_ranges(g: GraphOut, xc: float, yc: float) -> RowExtras:
    """x_coord_low ... y_coord_high: where a value read against an axis
    whose ticks are its label centres (no tick marks) may really lie - the
    page position give or take the axis's uncertainty, mapped through it;
    none for an axis with tick marks."""
    def reach(a: Axis, c: float) -> Point | None:
        unc = a.get("tick_unc")
        if unc is None or (v := value_at(a["map"], c - unc)) is None or (w := value_at(a["map"], c + unc)) is None:
            return None
        return min(v, w), max(v, w)
    out: RowExtras = {}
    if (xs := reach(g["x"], xc)) is not None:
        out["x_coord_low"], out["x_coord_high"] = xs
    if (ys := reach(g["y"], yc)) is not None:
        out["y_coord_low"], out["y_coord_high"] = ys
    return out


_RIDGE_DECIMALS = 4  # a ridge's height written to 1e-4 of the baselines' spacing


def ridge_height(h: float) -> str:
    """A ridge's height (in units of the baselines' spacing) as written:
    to 1e-4 of the spacing (a fraction of a point at most: a relative
    height, its tails as near 0 as the coordinates' rounding), trailing
    zeros dropped."""
    t = (f"{h:.{_RIDGE_DECIMALS}f}").rstrip("0").rstrip(".")
    return "0" if t in ("", "-0") else t


def unsure_pair(g: GraphOut, series: str) -> str:
    """"y" (or "x") when a graph has a second y (x) scale, both numeric,
    and the series' scale is not known (graphs.twin_axes: no legend label
    or axis title tells): its points are read on both scales and written
    "left,right" ("bottom,top"), as both_x_scales writes x - the user asked
    so for 2605.01575v1-024's thirteen IPC (left) and percent (right)
    plots.  "" otherwise."""
    if "twin" not in g or g.get("rot") or series not in g.get("twin_unsure", ()):
        return ""
    if "y2" in g:
        first, second, k = g["y"], g["y2"], "y"
    elif "x2" in g:
        first, second, k = g["x"], g["x2"], "x"
    else:
        return ""
    if is_nominal(first) or is_nominal(second):
        return ""
    return k


_PLAIN_NUMBER = re.compile(r"[-\u2212]?\d+(?:\.\d+)?")
_NUMERIC_CATEGORIES_MIN = 3   # labels needed (numbers, in order) before x is estimated between them


@once_a_page
def _numbers_as_names(m: NominalMap) -> list[tuple[float, float]]:
    """The labels of a category axis as (position, number), in order of
    position, when all are plain numbers that rise or fall along it and
    there are enough of them; else []."""
    first: dict[float, float] = {}
    for p, label in m["ticks"]:
        t = label.strip()
        if not _PLAIN_NUMBER.fullmatch(t):
            return []
        first.setdefault(p, float(t.replace("\u2212", "-")))
    pts = sorted(first.items())
    steps = [b[1] - a[1] for a, b in zip(pts, pts[1:])]
    even = all(d > 0 for d in steps) or all(d < 0 for d in steps)
    return pts if len(pts) >= _NUMERIC_CATEGORIES_MIN and even else []


def numeric_category_value(m: AxisMap, c: float) -> tuple[float, float, float] | None:
    """On a category axis whose labels are all plain numbers, strictly
    increasing or decreasing along it, at least _NUMERIC_CATEGORIES_MIN
    distinct ones: the number at page position c, interpolated linearly
    between the centres of the two nearest labels taken as ticks (on from
    the outer two beyond them), and how fast it changes there (per page
    unit), and its distance from the nearest label centre as a share of
    the spacing there.  None on any other axis."""
    if m["kind"] != "nominal":
        return None
    pts = _numbers_as_names(m)
    if not pts:
        return None
    v, slope, p0, p1 = _between(pts, c)
    return v, slope, min(abs(c - p0), abs(c - p1)) / (p1 - p0)


def _between(pts: Sequence[Point], c: float) -> tuple[float, float, float, float]:
    """What the two of `pts` (position, number) nearest c on either side
    make of it (the outer two beyond them): the number there, how fast it
    changes, and their positions."""
    k = min(max(bisect.bisect_left([p for p, _ in pts], c), 1), len(pts) - 1)
    (p0, v0), (p1, v1) = pts[k - 1], pts[k]
    slope = (v1 - v0) / (p1 - p0) if p1 != p0 else 0.0
    return v0 + slope * (c - p0), slope, p0, p1


def category_pair(a: Axis, c: float) -> float | None:
    """The number in brackets set with the name of the category at page
    position c (the nearest label), on a category axis whose labels all
    have one (text.labels: "(17.1)" over "="); else None."""
    labels = a["labels"]
    if len(labels) < 2 or not is_nominal(a) or any(tx.pair is None for _, tx in labels):
        return None
    _pv, tx = min(labels, key=lambda pl: abs(pl[0][0] - c))
    return tx.pair


def pair_value(a: Axis, c: float) -> tuple[float, float] | None:
    """The second number of an axis whose labels each pair their value with
    one in brackets ("50% (71)": the share and the total amount of
    2604.19400v1-015's x labels), at page position c: the bracketed
    numbers interpolated linearly between the two nearest labels (on from
    the outer two beyond them) - a point between labelled ticks gets an
    estimate, as no label gives its number) and how fast it changes there
    (per page unit).  None unless every label of the axis (two or more)
    has one."""
    labels = a["labels"]
    # (a Text's pair: a Blob has none; the test stops at the first label
    # without one, as it runs for every row)
    if len(labels) < 2 or any(tx.pair is None for _, tx in labels):
        return None
    pts = sorted((p, v) for (p, _), tx in labels if (v := tx.pair) is not None)
    return _between(pts, c)[:2]


class XOrder(NamedTuple):
    """A row's sort key along x: a number (group 0; or a category by its
    name), a category's rank along its axis (1), or no number (2)."""
    group: int
    number: float = 0.0
    name: str = ""


_RANK_ORDERS: dict[int, XOrder] = {}


def x_order(m: AxisMap, c: float, x_num: float | None, x_cat: str | None) -> XOrder:
    """Sort key of a row's x value (a number or a category): numbers in
    increasing order (not-a-number last), the categories of a category
    axis in their order along it (one key per category, shared by its
    rows: 26 MB of keys for the 472 000 rows of S1383762124002030's page
    9), any other category by its name."""
    if m["kind"] == "nominal":
        rank = nominal_rank(m, c)
        key = _RANK_ORDERS.get(rank)
        if key is None:
            key = _RANK_ORDERS[rank] = XOrder(1, rank)
        return key
    if x_cat is not None:
        return XOrder(0, name=x_cat)
    if x_num is None or math.isnan(x_num):
        return XOrder(2)
    return XOrder(0, x_num)


def error_bar_values(g: GraphOut, x: float | None, y: float | None, bar: ErrorBars) -> RowExtras:
    """x_low, x_high, y_low, y_high of a point from its error bars (page
    coordinates) mapped through its graph's axes, in the directions it has
    a bar.  A side without a bar is the point's own value
    (`x`, `y`: None for a category - no range then).  In a turned graph a
    vertical bar on the page gives the data x range."""
    def ends_of(m: AxisMap, own: float | None, bar: BarEnds | None) -> Point | None:
        if bar is None or m["kind"] == "nominal":
            return None
        low, high = (own if e is None else map_number(m, e) for e in bar)
        return None if low is None or high is None else (min(low, high), max(low, high))
    along_x, along_y = (bar.v, bar.h) if g["rot"] else (bar.h, bar.v)
    out: RowExtras = {}
    if (xs := ends_of(g["x"]["map"], x, along_x)) is not None:
        out["x_low"], out["x_high"] = xs
    if (ys := ends_of(g["y"]["map"], y, along_y)) is not None:
        out["y_low"], out["y_high"] = ys
    return out
