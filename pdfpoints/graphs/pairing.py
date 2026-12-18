"""Pairing x and y axes into graphs: lined axes preferred, axes meeting at
corners (an axis borrowed along a row or column when it shares the
scale), axes crossing inside the plot, plot boxes.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Callable

from ..geometry import same_box, tolerance
from ..model import Axis, GraphGeometry, Point
from .common import BARE_MIN_TICKS, END_TOL_FRAC, TICK_TOL_FRAC, TICK_TOL_PT

if TYPE_CHECKING:
    from ..page import Page
    from . import GraphSearch


_BORROW_TOL_FRAC = 0.08  # a borrowed axis lines up within 8% of the longer span


def borrows_axis(shared: Axis, other: Axis, *, page: Page) -> bool:
    """May a graph whose axis `other` lies away from the labelled axis
    `shared` (stacked graphs with the x labels under the bottom one only,
    or side-by-side graphs with the y labels left of the first only) use
    `shared`'s scale?  Only if it has an axis line of its own at one end of
    `other`, spanning the same stretch as `shared`, with its ticks (if it
    has any) at the same places as `shared`'s."""
    if not shared["has_line"]:
        return False
    k = shared["orient"]
    span = shared["hi"] - shared["lo"]
    # as far from the end of `other` as a corner may be (some programs
    # leave a gap between the axes)
    tol = _BORROW_TOL_FRAC * max(span, other["hi"] - other["lo"])
    lines = page.axis_facts.dark_lines[0 if k == "x" else 1]
    want = sorted(shared.get("tick_pos") or [])
    # its own axis line is at the end facing the labelled axis (a left axis
    # serves the plots to its right through their left sides)
    if shared["pos"] < other["lo"]:
        edges: tuple[float, ...] = (other["lo"],)
    elif shared["pos"] > other["hi"]:
        edges = (other["hi"],)
    else:
        edges = (other["lo"], other["hi"])
    # its own ticks decide (rows of two are the frame's side lines)
    bare = [b for b in page.axis_facts.bare_axes if b["orient"] == k and len(b["tick_pos"]) >= BARE_MIN_TICKS
            and any(abs(b["pos"] - e) <= tol for e in edges)
            and b["lo"] < shared["hi"] and shared["lo"] < b["hi"]]
    if bare:
        ttol = tolerance(TICK_TOL_PT, TICK_TOL_FRAC, span)
        return any(len(b["tick_pos"]) == len(want) and all(
            abs(u - v) <= ttol for u, v in zip(sorted(b["tick_pos"]), want)) for b in bare)
    # no ticks: a plain axis line spanning the same stretch (dark; or, when
    # the labelled axis has no ticks either - ggplot2 facets without ticks,
    # grey panel borders - a line of any shade)
    etol = max(1.0, END_TOL_FRAC * span)
    if not shared.get("tick_len") or shared.get("label_ticks"):
        lines = list(lines) + list(page.axis_facts.all_lines[0 if k == "x" else 1])
    return any(abs(pp - e) <= tol and lo <= shared["lo"] + etol and hi >= shared["hi"] - etol
               for lo, hi, pp in lines for e in edges)


_LINED_PT = 3.0          # an axis on a drawn line: within 3 pt
_CORNER_LINE_PT = 1.0    # a lineless y axis at a lined x axis's start: within 1 pt
_CORNER_FOOT_FRAC = 0.02  # the x line along its foot: within 2% of its length
_PAIR_GAP_FRAC = 0.08    # a pair of axes meets within 8% of the longer
_PAIR_SLACK_FRAC = 0.02  # axes overlap by 2% of their span
_PAIR_ALONG = 0.5        # a far axis within half its span
_PAIR_ASPECT_LO = 0.3    # a graph's sides 0.3 to 3 times each other
_PAIR_ASPECT_HI = 3      # (the most elongated)
_INSET_LO = 0.05         # an inset lies from 5%
_INSET_HI = 0.95         # to 95% of its host
_BOX_FIT_PT = 4.0        # a pair's plot fits a plot box: sides within 4 pt (as graphs.plotboxes matches)


def lined_axes(s: GraphSearch) -> None:
    """Axes with an axis line are preferred to those without, when both
    directions have lined axes: an x axis of ticks only that no lined x
    axis covers stays (the heat map of 2020.01.30.927558.full-048, its
    ticks hanging from the frame, beside lined axes elsewhere on the page),
    and so does a y axis of labels only that no lined y axis covers, at the
    very corner of a lined x axis - its line starting where the labels'
    column stands and running along their foot (the heat map of
    Energy-Efficient_GPU_AllocFreqMan-008, its GPU index beside the tiles,
    beside lined bar charts)."""
    xs, ys = s.xs, s.ys
    if any(a["has_line"] for a in xs) and any(a["has_line"] for a in ys):
        lined = [a for a in xs if a["has_line"]]
        s.xs = lined + [a for a in xs if not a["has_line"] and not any(
            abs(b["pos"] - a["pos"]) <= _LINED_PT and b["lo"] < a["hi"] and a["lo"] < b["hi"] for b in lined)]
        lined_y = [a for a in ys if a["has_line"]]
        s.ys = lined_y + [a for a in ys if not a["has_line"] and not any(
            abs(b["pos"] - a["pos"]) <= _LINED_PT and b["lo"] < a["hi"] and a["lo"] < b["hi"] for b in lined_y)
            and any(abs(x["lo"] - a["pos"]) <= _CORNER_LINE_PT and
                    abs(x["pos"] - a["lo"]) <= _CORNER_FOOT_FRAC * (a["hi"] - a["lo"]) for x in lined)]


def _corner(xa: Axis, ya: Axis) -> Point:
    """How far the two axis lines are from meeting at a corner: (dx, dy) =
    gap along x between the y axis and the ends of the x axis, and gap
    along y between the x axis and the ends of the y axis.  An x axis
    without a line (ticks only) only has to span the y axis."""
    dy = min(abs(xa["pos"] - ya["lo"]), abs(xa["pos"] - ya["hi"]))
    dx = min(abs(ya["pos"] - xa["lo"]), abs(ya["pos"] - xa["hi"]))
    if not xa["has_line"] and xa["lo"] - 1 <= ya["pos"] <= xa["hi"] + 1:
        dx = 0.0
    if _foot_of(xa, ya) or _grid_panel(xa, ya):
        dx = dy = 0.0
    return dx, dy


_GRID_SPAN_FRAC = 0.8  # grid lines across the other axis's span: 80% of it or more (C61-008: 1.3)


def _grid_panel(xa: Axis, ya: Axis) -> bool:
    """Axes whose ticks are the grid lines of one panel, with no axis line
    (ggplot2's theme_minimal: C61-008's nine plots): each axis's ticks run
    inward across the other's span (80% of it or more), and each axis lies
    within the other's grid lines (within 1 pt) - the panel's corner, where
    neither axis line is drawn."""
    xl, yl = xa.get("tick_len") or 0.0, ya.get("tick_len") or 0.0
    if xa.get("inside") != 1 or ya.get("inside") != 1 or \
            xl < _GRID_SPAN_FRAC * (ya["hi"] - ya["lo"]) or yl < _GRID_SPAN_FRAC * (xa["hi"] - xa["lo"]):
        return False
    return ya["pos"] - 1 <= xa["lo"] and xa["hi"] <= ya["pos"] + yl + 1 and \
        xa["pos"] - 1 <= ya["lo"] and ya["hi"] <= xa["pos"] + xl + 1


def _pair_tol(xa: Axis, ya: Axis) -> float:
    return _PAIR_GAP_FRAC * max(xa["hi"] - xa["lo"], ya["hi"] - ya["lo"])


def _wrong_side(a: Axis, b: Axis) -> bool:
    """Is axis `a` beyond an end of axis `b` with its labels in the gap
    between them?  Such an axis is the left (lower) axis of a plot on the
    far side, not the right (upper) axis of b's plot."""
    labs = a.get("labels") or ()
    if not labs:
        return False
    k = 0 if a["orient"] == "y" else 1
    mid = sum((tx["bbox"][k] + tx["bbox"][k + 2]) / 2 for _, tx in labs) / len(labs)
    gap = _PAIR_SLACK_FRAC * (b["hi"] - b["lo"])
    if a["pos"] > b["hi"] + gap:
        return b["hi"] < mid < a["pos"]
    if a["pos"] < b["lo"] - gap:
        return a["pos"] < mid < b["lo"]
    return False


_BOX_CLOSE_PT = 1.0   # rivals for a corner within 1 pt of the nearest each way: a plot box decides (no corpus PDF has such rivals yet)


def _partner(a: Axis, others: list[Axis], gaps: Callable[[Axis, Axis], tuple[float, float]], *,
             page: Page, fits_box: Callable[[Axis, Axis], bool] | None = None) -> int | None:
    """The index of the axis among `others` closest to forming a corner
    with `a`, or None.  gaps(a, b) = (gap along a, gap along b).  Of
    rivals as close as the nearest (within 1 pt each way), one whose plot
    fits a plot box (graphs.plotboxes: a frame, a background, a clip box -
    found from the drawing before any pairing) is taken over one whose
    plot fits none: the PDF's own evidence of where its plots are decides
    a corner the distances cannot."""
    cands = []
    for k, b in enumerate(others):
        along_a, along_b = gaps(a, b)
        if along_b <= _pair_tol(a, b) and not _wrong_side(b, a) and (
                along_a <= _PAIR_ALONG * (a["hi"] - a["lo"]) or borrows_axis(b, a, page=page)):
            cands.append(((along_a, along_b), k))
    if not cands:
        return None
    best = min(cands)
    if fits_box is not None and len(cands) > 1 and not fits_box(a, others[best[1]]):
        close = sorted(c for c in cands if c is not best and abs(c[0][0] - best[0][0]) <= _BOX_CLOSE_PT
                       and abs(c[0][1] - best[0][1]) <= _BOX_CLOSE_PT)
        boxed = [c for c in close if fits_box(a, others[c[1]])]
        if boxed:
            return boxed[0][1]
    return best[1]


def corner_pairs(s: GraphSearch) -> None:
    """Every x axis takes the y axis that comes closest to forming a corner
    with it, and every y axis the closest x axis; each choice is a graph
    (an axis shared by side-by-side panels takes part in several).  The gap
    along the axis may be loose (a y axis set off from the end of the x
    axis), but one more than half the axis long is another graph's axis,
    used only if it shares this graph's scale (borrows_axis).  Of rivals
    as close, the one whose plot fits a plot box wins (_partner)."""
    boxes = [pb["box"] for pb in s.plot_boxes]

    def fits(xa: Axis, ya: Axis) -> bool:
        x0 = ya["pos"] if _foot_of(xa, ya) else xa["lo"]
        r = (x0, ya["lo"], xa["hi"], ya["hi"])
        return any(same_box(b, r, _BOX_FIT_PT) for b in boxes)

    for i, xa in enumerate(s.xs):
        j = _partner(xa, s.ys, _corner, page=s.page, fits_box=fits if boxes else None)
        if j is not None:
            s.pairs.add((i, j))
    for j, ya in enumerate(s.ys):
        pi = _partner(ya, s.xs, lambda a, b: _corner(b, a)[::-1], page=s.page,
                      fits_box=(lambda a, b: fits(b, a)) if boxes else None)
        if pi is not None:
            s.pairs.add((pi, j))


def crossing_pairs(s: GraphSearch) -> None:
    """Axes that cross inside the plot (Excel's log axes crossing at 1, axes
    through the origin): each line runs across the other one, well inside
    its ends, with the crossing point inside both; only for axes that found
    no corner."""
    xs, ys, pairs = s.xs, s.ys, s.pairs
    used_x = {i for i, _ in pairs}
    used_y = {j for _, j in pairs}
    for i, xa in enumerate(xs):
        if i in used_x or not xa["has_line"]:
            continue
        best = None
        for j, ya in enumerate(ys):
            if j in used_y or not ya["has_line"]:
                continue
            wx, wy = xa["hi"] - xa["lo"], ya["hi"] - ya["lo"]
            if not (_PAIR_ASPECT_LO * wx <= wy <= _PAIR_ASPECT_HI * wx):
                continue
            ix = (ya["pos"] - xa["lo"]) / wx
            iy = (xa["pos"] - ya["lo"]) / wy
            if _INSET_LO < ix < _INSET_HI and _INSET_LO < iy < _INSET_HI:
                d = abs(ix - 0.5) + abs(iy - 0.5)
                if best is None or d < best[0]:
                    best = (d, j)
        if best:
            pairs.add((i, best[1]))
            used_y.add(best[1])


def pair_graphs(s: GraphSearch) -> None:
    """Each pair of axes is a graph, its plot box from the y axis (or the
    x axis's start) to the x axis's end, the y axis's foot to its top."""
    for i, j in s.pairs:
        xa, ya = s.xs[i], s.ys[j]
        x0 = ya["pos"] if _foot_of(xa, ya) else xa["lo"]
        g: GraphGeometry = {"x": xa, "y": ya, "rect": (x0, ya["lo"], xa["hi"], ya["hi"]),
                    "made_by": s.pair_by.get((i, j), "pair_graphs")}
        s.graphs.append(g)


_FOOT_FRAC = 0.5  # a y axis standing at the foot within half the x axis's length


def _foot_of(xa: Axis, ya: Axis) -> bool:
    """An x axis of ticks only (no line) at the foot of a y axis (within
    2 pt), the y axis left of its first tick by at most half its length:
    ticks hanging from a frame whose bottom edge the axis builder did not
    take (2020.01.30.927558.full-048's heat map, ticked only at the
    experiments' borders, 100 ... 408).  The y axis has its line (the
    frame's edge): 978-3-031-36060-2_2-006's lineless right-hand y axes
    stand left of the next chart's x axis."""
    return not xa["has_line"] and ya["has_line"] and abs(xa["pos"] - ya["lo"]) <= 2.0 and \
        ya["pos"] < xa["lo"] and xa["lo"] - ya["pos"] <= _FOOT_FRAC * (xa["hi"] - xa["lo"])
