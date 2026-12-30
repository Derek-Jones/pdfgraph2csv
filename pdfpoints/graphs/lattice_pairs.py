"""How two neighbouring panels of a lattice agree (graphs.lattice): their
labels, scales, descriptions and strips, graded along x and y."""

from __future__ import annotations

from typing import Callable, Literal

from ..geometry import height, mid_x, mid_y, subpath_bbox, width
from ..model import Along, Axis, GraphText, Orient, Path, Text, text_of
from ..panel_grid import Arrangement, arrange
from .twin_axes import axis_title

_LEVEL_FRAC = 0.04       # a panel's row: tops level within 4% of the smallest panel's shorter side (2607.13438v1-007: 0.020; zheng-phd-097: 0.037)
LEVEL_PT = 1.5          # panels of a row: tops and feet level within 1.5 pt; of a column, sides (2510.06844v1-047: 0.3)


_SCALE_SAME = 0.015      # one scale: the values at the panel's edges within 1.5% of its span (EAST_2017_paper_4-006, a tick 0.8 pt off: 0.0102)


INSIDE_PT = 1.0         # a mark of a panel: its box inside the plot within 1 pt (ICSE24_Extrapolation-007)
OWN_AXIS_FRAC = 0.2     # an axis set off from its plot by under a fifth of the plot is its own (J3-009: 0.09)


OUTER_PT = 1.0          # an axis read from another panel: more than 1 pt beyond the panel's side (2401.16228v1-004; madsk-mysql-on-itanium-020's own 3 pt inside)
_DESCRIBED_CENTRE = 0.25  # a description centred on its panel within a quarter of its width (dpqv-049)


def _values(a: Axis, lo: float, hi: float) -> tuple[float, float] | None:
    """The values at a numeric axis's positions lo and hi (None for a
    category axis or a scale with no linear map)."""
    m = a["map"]
    if m["kind"] not in ("linear", "log") or not m.get("a"):
        return None
    return m["a"] * lo + m["b"], m["a"] * hi + m["b"]


def axis_names(a: Axis) -> list[str]:
    """The names along a category axis, in order ([] for a numeric one)."""
    m = a["map"]
    return [str(n) for _, n in m["ticks"]] if m["kind"] == "nominal" else []


def _one_scale(g: GraphText, h: GraphText, k: Orient) -> bool:
    """Do panels g and h read their k values on one scale: the same axis,
    the same category names in order, or the same values at the same
    places along their plots (repeated tick values, or a scale labelled
    on the outer panel only)?"""
    a, b = g[k], h[k]
    if a is b:
        return True
    if a["map"]["kind"] == "nominal" or b["map"]["kind"] == "nominal":
        na, nb = axis_names(a), axis_names(b)
        return bool(na) and na == nb
    if a["map"]["kind"] != b["map"]["kind"]:
        return False
    j = 0 if k == "x" else 1
    va = _values(a, g["rect"][j], g["rect"][j + 2])
    vb = _values(b, h["rect"][j], h["rect"][j + 2])
    if va is None or vb is None:
        return False
    span = abs(va[1] - va[0]) or 1.0
    return abs(va[0] - vb[0]) <= _SCALE_SAME * span and abs(va[1] - vb[1]) <= _SCALE_SAME * span


def outer_scale(g: GraphText, k: Orient) -> bool:
    """Does panel g read its k values from a scale labelled elsewhere -
    an axis beyond its sides (left or right of it, below or above it), an
    axis marked shared, or one with no labels of its own?  (An axis a little inside
    the plot is its own: madsk-mysql-on-itanium-020's y axes 3 pt in.)"""
    a = g[k]
    lo, hi = (g["rect"][0], g["rect"][2]) if k == "y" else (g["rect"][1], g["rect"][3])
    span = width(g["rect"]) if k == "y" else height(g["rect"])
    # (an axis set off from its own plot is its own: J3-009's y axes 8 pt
    # left of their plots, a twelfth of a panel)
    reach = max(OUTER_PT, OWN_AXIS_FRAC * span)
    # (beyond either side: an R lattice alternates its axes, every other
    # row labelled right of its last panel - lattice-panels)
    return bool(a.get("shared")) or not a["labels"] or a["pos"] < lo - reach or a["pos"] > hi + reach


def panel_description(g: GraphText, texts: list[Text], k: Orient) -> str:
    """The words set beside graph g's x (k "x") or y axis beyond its labels,
    centred on the panel (within a quarter of its side): its description;
    "" if none."""
    a = g[k]
    r = g["rect"]
    words = [t for t in axis_title(a, texts, -1 if (a["pos"] <= mid_y(r) if k == "x" else a["pos"] <= mid_x(r)) else 1)
             if t.text.strip()]
    if not words:
        return ""
    j = 0 if k == "x" else 1
    lo = min(t.bbox[j] for t in words)
    hi = max(t.bbox[j + 2] for t in words)
    span = (r[2] - r[0]) if k == "x" else (r[3] - r[1])
    if abs(0.5 * (lo + hi) - 0.5 * (r[j] + r[j + 2])) > _DESCRIBED_CENTRE * span or hi - lo > 1.5 * span:
        return ""
    said = " ".join(text_of(t).strip() for t in words)
    # (a turned description's number, a text of its own: "Weight" and "1" up
    # the side of Derex_etal_NatHumBeh_2019-004's quarters)
    last = words[-1]
    if k == "y" and last.rotated:
        said += "".join(" " + t.text.strip() for t in texts if t.value is not None and t.rotated and t.size == last.size and
                        abs(t.bbox[2] - last.bbox[2]) <= _NUMBER_AFTER_EMS * t.size and 0 <= t.bbox[1] - hi <= _NUMBER_AFTER_EMS * t.size)
    return said


_NUMBER_AFTER_EMS = 0.6  # Derex_etal_NatHumBeh_2019-004: a number on the baseline of a turned description, 0.6 of its size after it or less (0.28)
_MARGINAL_BARS = 2      # a marginal histogram: 2 bars or more (2020.01.30.927558.full-029: 3)
_MARGINAL_FOOT_PT = 0.5  # standing on one line within 0.5 pt (0.0)


def marginal_text(a: GraphText, far: float, paths_between: Callable[[float, float], list[Path]], *, over: bool) -> tuple[float, float] | None:
    """The stretch between panel a and the next one along taken by the bars
    of a marginal histogram of a's points: two or more filled upright
    rectangles within the panel's span, standing on one line across, right
    of it before `far` - or, `over`, above it below `far` - (from, to), or
    None (2020.01.30.927558.full-029: each scatter plot with a histogram on
    its top and another at its right side)."""
    x0, y0, x1, y1 = a["rect"]
    boxes = []
    for p in paths_between(x0 - INSIDE_PT if over else x1, x1 + INSIDE_PT if over else far):
        if not p.fill:
            continue
        for sp in p.subpaths:
            b = subpath_bbox(sp)
            inside = (y1 <= b[1] and b[3] <= far and x0 - INSIDE_PT <= b[0] and b[2] <= x1 + INSIDE_PT) if over else \
                (x1 <= b[0] and b[2] <= far and y0 - INSIDE_PT <= b[1] and b[3] <= y1 + INSIDE_PT)
            if inside and len(sp.segs) in (3, 4) and not sp.segs.has_curves():
                boxes.append(b)
    k = 1 if over else 0
    if len(boxes) < _MARGINAL_BARS:
        return None
    foot = min(b[k] for b in boxes)
    bars = [b for b in boxes if b[k] - foot <= _MARGINAL_FOOT_PT]
    return (foot, max(b[k + 2] for b in bars)) if len(bars) >= _MARGINAL_BARS else None


def both_numbered(g: GraphText) -> bool:
    """Are both of a panel's axes number scales (not categories)?"""
    return g["x"]["map"]["kind"] != "nominal" and g["y"]["map"]["kind"] != "nominal"


def strip_pair(g: GraphText) -> tuple[str, str] | None:
    """The names of a panel's strips (column, row), from a light-strip
    grid of the graph search or the strips found later; None if none."""
    f = g.get("facet")
    if f is not None and ("x_names" in f or "y_names" in f):
        return ",".join(f.get("x_names", [])), ",".join(f.get("y_names", []))
    sn = g.get("strip_names")
    if sn and (sn.get("x") or sn.get("y")):
        return sn.get("x") or "", sn.get("y") or ""
    return None


def searched_grid(g: GraphText) -> str | None:
    """The light-strip grid the graph search put a panel in (None if none)."""
    f = g.get("facet")
    return f["grid"] if f is not None and "x_names" in f else None


Pair = tuple[Along, GraphText, GraphText]
Grade = Literal["shared", "repeated", "same set", "free"]


SHARED: Grade = "shared"      # the same values, one panel reading them from a scale labelled elsewhere (sharex, sharey, an R lattice's outer axes)
REPEATED: Grade = "repeated"  # the same values, each panel labelled (or the same category names in order)
SAME_SET: Grade = "same set"  # the same category names in another order (2020.01.30.927558.full-030's E1 ... E8)
FREE: Grade = "free"          # anything else
_COHERENT = (SHARED, REPEATED)


def shared_direction(d: Along) -> Orient:
    """The axis a pair of neighbours shares in a facet grid: a row's y,
    a column's x."""
    return "y" if d == "row" else "x"


def _same_labels(a: GraphText, b: GraphText, k: Orient) -> bool:
    """Do neighbours a and b read their k scales off the same words?"""
    ia, ib = {id(t) for _, t in a[k]["labels"]}, {id(t) for _, t in b[k]["labels"]}
    return bool(ia) and ia == ib


def grade(d: Along, a: GraphText, b: GraphText, k: Orient) -> Grade:
    """How far neighbours a and b (a row's left and right, a column's
    upper and lower) agree on their k scale: SHARED where the values agree
    along the axis the pair shares in a facet grid (a row's y, a column's
    x) and one of them reads them from elsewhere (no labels of its own, or
    an axis beyond its side), REPEATED where they agree otherwise,
    SAME_SET for the same category names in another order, FREE else."""
    if _one_scale(a, b, k):
        # (either panel may be the one reading the other's scale: an R
        # lattice alternates its axes, the last column labelled on its
        # right - lattice-panels' 216 panels)
        along = (d, k) in (("row", "y"), ("column", "x"))
        # (or the one set of labels between them serving both: a first
        # column labelled on its right - pdf-stress seed 20's b03e1141313f)
        return SHARED if along and (outer_scale(a, k) or outer_scale(b, k) or _same_labels(a, b, k)) else REPEATED
    na, nb = axis_names(a[k]), axis_names(b[k])
    return SAME_SET if na and nb and sorted(na) == sorted(nb) else FREE


def all_agree(pairs: list[Pair], k: Orient | None = None) -> bool:
    """Is every pair coherent (shared or repeated) on axis k, or on both?"""
    axes: tuple[Orient, ...] = (k,) if k else ("x", "y")
    return all(grade(d, a, b, kk) in _COHERENT for d, a, b in pairs for kk in axes)


def is_facet(pairs: list[Pair]) -> bool:
    """Do the panels share their scales as a facet grid's do: along each
    row the y scale, along each column the x scale?  (The other axis of a
    panel may differ: free x scales by column, FSE21-010; category axes of
    their own names, phd-thesis-055.)"""
    return all(grade(d, a, b, shared_direction(d)) in _COHERENT for d, a, b in pairs)


BY_COLOUR = "group headings, panels by colour"


def panel_places(block: list[GraphText]) -> Arrangement:
    """The panels' columns and rows (panels a little out of line are of one:
    within 4% of the smallest's shorter side - 2607.13438v1-007, 2 of 85 pt)."""
    rects = [g["rect"] for g in block]
    return arrange(rects, max(LEVEL_PT, _LEVEL_FRAC * min(min(r[2] - r[0], r[3] - r[1]) for r in rects)))


_CUT_NAME_FRAC = 0.6   # pdf-stress seed 13, 5b2ca938d15d: a slanted name cut off at the figure's edge, 0.6 of it left or more (0.86)


def _same_or_cut(name: str, full: str) -> bool:
    """Is a name the full one, or its end, the rest cut off by the edge of
    the figure (the first of the slanted names under the first panel)?"""
    return name == full or (full.endswith(name) and len(name) >= _CUT_NAME_FRAC * len(full))


def one_name_set(block: list[GraphText]) -> bool:
    """Is every panel one category axis of the same names, its other a
    number scale, whatever its range?  (The user's pdf-stress seed 18,
    d9a8a10f8570: ggplot2's facet_wrap of free scales, four bar charts of
    Ant, Bee and Cat, each on a y scale of its own - "free scales still
    share a category axis of one set of names".)"""
    for flip in (False, True):
        names = [axis_names(g["y"] if flip else g["x"]) for g in block]
        full = max(names, key=lambda n: sum(map(len, n)))  # whole numbers
        if names[0] and all(len(n) == len(full) and all(map(_same_or_cut, n, full)) for n in names) and \
                all((g["x"] if flip else g["y"])["map"]["kind"] != "nominal" for g in block):
            return True
    return False
