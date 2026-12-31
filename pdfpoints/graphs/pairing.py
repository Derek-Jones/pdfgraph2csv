"""Pairing x and y axes into graphs: lined axes preferred, axes meeting at
corners (an axis borrowed along a row or column when it shares the
scale), axes crossing inside the plot, plot boxes.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import TYPE_CHECKING, Callable

from ..geometry import (
    exact_sum,
    line_strokes,
    mid_x,
    same_box,
    steps_between,
    tolerance,
    width,
)
from ..model import Axis, BareAxis, Box, GraphGeometry, Point, is_nominal
from ..parts import filled_boxes, parts_of
from ..spatial import SortedIndex
from .common import BARE_MIN_TICKS, END_TOL_FRAC, TICK_TOL_FRAC, TICK_TOL_PT, own_number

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
    want = sorted(shared["tick_pos"])
    # its own axis line is at the end facing the labelled axis (a left axis
    # serves the plots to its right through their left sides)
    if shared["pos"] < other["lo"]:
        edges: tuple[float, ...] = (other["lo"],)
    elif shared["pos"] > other["hi"]:
        edges = (other["hi"],)
    else:
        edges = (other["lo"], other["hi"])
    # (a number of its own under its foot: another scale's, its other
    # labels cut away with the page - pdf-stress seed 18's da05971e2e5b, the
    # upper row's last panel cut off right of its "0", read on the lower
    # row's 1990 ... 1990.5)
    if k == "x" and shared["pos"] < other["lo"] and own_number(shared, other["lo"], page):
        return False
    # its own ticks decide (rows of two are the frame's side lines)
    bare = [b for b in page.axis_facts.bare_axes if b["orient"] == k and len(b["tick_pos"]) >= BARE_MIN_TICKS
            and any(abs(b["pos"] - e) <= tol for e in edges)
            and b["lo"] < shared["hi"] and shared["lo"] < b["hi"]]
    etol = max(1.0, END_TOL_FRAC * span)
    if bare:
        ttol = tolerance(TICK_TOL_PT, TICK_TOL_FRAC, span)
        # (or the ticks of the labelled axis's own line, where its label or
        # labels stand at some of them only: one category's, between the
        # frame's corners - pdf-stress seed 21's 9bf9a4d1506e)
        own = [sorted(b["tick_pos"]) for b in page.axis_facts.bare_axes if b["orient"] == k and
               abs(b["pos"] - shared["pos"]) <= _LINED_PT and all(any(abs(u - t) <= ttol for t in b["tick_pos"]) for u in want)] \
            if len(want) == 1 else []
        def ticked(b: BareAxis) -> list[float]:
            """Its ticks, less the panel's sides taken for some."""
            at = sorted(b["tick_pos"])
            sides = len(at) == len(want) + _SIDE_TICKS and \
                abs(at[0] - shared["lo"]) <= _OWN_LINE_PT and abs(shared["hi"] - at[-1]) <= _OWN_LINE_PT
            return at[1:-1] if sides else at
        if any(len(at) == len(row) and all(abs(u - v) <= ttol for u, v in zip(at, row))
               for b in bare for at in (ticked(b),) for row in [want, *own]):
            return True
        # (a side drawn as a line has its ticks on it: error bars' caps over
        # 0 beside it are none, LogicProbPragSyllogistic_Reasoning-018, 2.7 pt in)
        if any(abs(b["pos"] - e) <= _OWN_LINE_PT for b in bare for e in edges) or not any(
                abs(pp - e) <= _OWN_LINE_PT and lo <= shared["lo"] + etol and hi >= shared["hi"] - etol for lo, hi, pp in lines for e in edges):
            return False
    # no ticks: a plain axis line spanning the same stretch (dark; or, when
    # the labelled axis has no ticks either - ggplot2 facets without ticks,
    # grey panel borders - a line of any shade)
    if not shared["tick_len"] or shared.get("label_ticks"):
        lines = list(lines) + list(page.axis_facts.all_lines[0 if k == "x" else 1])
    elif not any(abs(pp - shared["pos"]) <= _OWN_LINE_PT and lo <= shared["lo"] + etol and hi >= shared["hi"] - etol for lo, hi, pp in lines):
        # (its own line none of the dark strokes: a program that fills thin
        # rectangles for lines - pdf-stress seed 13's b7ddd5d147bb)
        lines = page.axis_facts.all_lines[0 if k == "x" else 1]
    return any(abs(pp - e) <= tol and lo <= shared["lo"] + etol and hi >= shared["hi"] - etol
               for lo, hi, pp in lines for e in edges)


_SIDE_TICKS = 2          # a panel's two sides among its grid lines (pdf-stress seed 13, b7ddd5d147bb)
_OWN_LINE_PT = 1.0       # an axis's own line within 1 pt of it
_LINED_PT = 3.0          # an axis on a drawn line: within 3 pt
_CORNER_LINE_PT = 1.5    # a lineless y axis at a lined x axis's start: within 1.5 pt (technology-and-development-exploration-data-035: 1.12, its ticks' length)
_CORNER_FOOT_FRAC = 0.05 # and its foot within 5% of its length of the labels' lowest (technology-and-development-exploration-data-035: 0.039; Energy-Efficient_GPU_AllocFreqMan-008: 0.0)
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
    xl, yl = xa["tick_len"], ya["tick_len"]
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
    labs = a["labels"]
    if not labs:
        return False
    k = 0 if a["orient"] == "y" else 1
    mid = exact_sum((tx.bbox[k] + tx.bbox[k + 2]) / 2 for _, tx in labs) / len(labs)
    gap = _PAIR_SLACK_FRAC * (b["hi"] - b["lo"])
    if a["pos"] > b["hi"] + gap:
        return b["hi"] < mid < a["pos"]
    if a["pos"] < b["lo"] - gap:
        return a["pos"] < mid < b["lo"]
    return False


_SAME_GAP_PT = 0.05    # two gaps are one within 0.05 pt (stress-wk-titled-one-bar: 1e-5)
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
    # (gaps along the axis alike to the drawing's rounding are one gap: of
    # stress-wk-titled-one-bar's panels in a row, their x axes 1e-5 pt apart
    # in height, a y axis took the neighbour's x axis on a page 2% smaller)
    best = min(cands)
    nearer = [c for c in cands if c[0][0] - best[0][0] <= _SAME_GAP_PT and best[0][1] - c[0][1] > _BOX_CLOSE_PT]
    if nearer:
        best = min(nearer, key=lambda c: (c[0][1], c[0][0], c[1]))
    if fits_box is not None and len(cands) > 1 and not fits_box(a, others[best[1]]):
        close = sorted(c for c in cands if c is not best and abs(c[0][0] - best[0][0]) <= _BOX_CLOSE_PT
                       and abs(c[0][1] - best[0][1]) <= _BOX_CLOSE_PT)
        boxed = [c for c in close if fits_box(a, others[c[1]])]
        if boxed:
            return boxed[0][1]
    return best[1]


_STRIP_THICK_FRAC = 0.25  # a facet strip between axis and plot: at most a quarter of the plot's side thick (gg-tests: 17 pt of 186)
_STRIP_TOL_PT = 1.0       # its sides on the plot's, and its far side on the axis, within 1 pt (plus the tick's length)


def strip_sides(s: GraphSearch) -> None:
    """An axis set off from its plot by a facet strip: ggplot2's facet_grid
    (switch = "x", "y" or "both") and facet_wrap(strip.position = "bottom")
    put the strip between the panel and its ticks, which hang from the
    strip's far side, 17 pt from the panel - too far for a corner, no
    graph read (gg-tests, ggplot2 3.4.4's "switched facet strips").  An
    axis whose ticks lie along a plot background's side, a light strip as
    long as that side between them (its near side on the plot's, its far
    side on the axis within the tick's length), is the plot's: it moves to
    the plot's side and spans it, as an axis line there."""
    boxes = [pb["box"] for pb in s.plot_boxes if "background" in pb["evidence"]]
    strips = [b for bs in parts_of(s.page).light_rects.values() for b in bs]
    if not boxes or not strips:
        return
    for a in s.xs + s.ys:
        ticks = a["tick_pos"] or [c for c, _ in a.get("ticks") or ()]
        if not ticks:
            continue
        # (along the axis: index 0 for an x axis; across it: index 1)
        al, ac = (0, 1) if a["orient"] == "x" else (1, 0)
        reach = a["tick_len"] + _STRIP_TOL_PT
        # (one on its own plot's side, that plot's strips elsewhere, stays:
        # the x axis of the facet above - pdf-stress seed 13's d3249ff90088)
        if any(min(abs(b[ac] - a["pos"]), abs(b[ac + 2] - a["pos"])) <= _STRIP_TOL_PT and
               b[al] - _STRIP_TOL_PT <= min(ticks) and max(ticks) <= b[al + 2] + _STRIP_TOL_PT for b in boxes):
            continue
        for b in boxes:
            if not (b[al] - _STRIP_TOL_PT <= min(ticks) and max(ticks) <= b[al + 2] + _STRIP_TOL_PT):
                continue
            side = None
            for st in strips:
                if abs(st[al] - b[al]) > _STRIP_TOL_PT or abs(st[al + 2] - b[al + 2]) > _STRIP_TOL_PT or \
                        st[ac + 2] - st[ac] > _STRIP_THICK_FRAC * (b[ac + 2] - b[ac]):
                    continue
                if abs(st[ac + 2] - b[ac]) <= _STRIP_TOL_PT and abs(st[ac] - a["pos"]) <= reach:
                    side = b[ac]            # below (left of) the plot
                elif abs(st[ac] - b[ac + 2]) <= _STRIP_TOL_PT and abs(st[ac + 2] - a["pos"]) <= reach:
                    side = b[ac + 2]        # above (right of) it
                if side is not None:
                    break
            if side is not None:
                a["pos"], a["lo"], a["hi"], a["has_line"] = side, b[al], b[al + 2], True
                break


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
        # (the y axis run on below the x axis by the x axis's own tick at
        # the corner, no further: the plot starts at the x axis - 2309.
        # 04414v1-003's panel A, its first x tick, 4.2 pt down at the y
        # axis, joined to that axis's line; its bars then stood 4.2 pt
        # above the plot's foot and were not read)
        y0 = ya["lo"]
        tick = xa["tick_len"]
        # (on a log scale only, where bars reach down to the box with no
        # 0 to stand on: on linear scales the box is left as found, the
        # rows of a lattice alike - 2612.13254v1-029's lower row, its y
        # axes run 3.4 pt past their x axes, the upper row's not)
        if ya["map"]["kind"] == "log" and 0 < xa["pos"] - ya["lo"] <= tick + _CORNER_TICK_PT and \
                ya["lo"] < xa["pos"] < ya["hi"]:
            y0 = xa["pos"]
        y1 = ya["hi"]
        ticks = sorted(ya["tick_pos"])
        if xa.get("bars_foot") and not ya["has_line"] and len(ticks) > 1 and \
                0 <= ya["lo"] - xa["pos"] <= (step := (ticks[-1] - ticks[0]) / (len(ticks) - 1)):
            # (no line on either axis: from the bars' feet to the highest
            # bar's top, within a tick's step of the outer ticks -
            # pdf-stress seed 18's 664a60598a97)
            y0 = xa["pos"]
            y1 = max([y1, *(r[3] for r in filled_boxes(s.page) if abs(r[1] - y0) <= _GRID_FOOT_PT and
                            x0 <= r[0] and r[2] <= xa["hi"] and r[3] <= y1 + step)])
        if (side := _side_opposite(xa, ya, x0, s.page)) is not None:
            y0, y1 = side
        rect = _on_ground(on_grid_lines((x0, y0, xa["hi"], y1), xa, ya, s.page), xa, ya, s.page)
        g: GraphGeometry = {"x": xa, "y": ya, "rect": rect,
                    "made_by": s.pair_by.get((i, j), "pair_graphs")}
        s.graphs.append(g)


_GRID_AS_TICKS = 0.9     # both axes ticked by grid lines, nine tenths of the plot long or more (pdf-stress seed 20, 79ada833faa6: 1.2 to 2.6)
_GRID_PAST_MIN = 0.25    # running on past the outer grid lines by a quarter of it or more (0.33 to 1.7; 3759548.3763370-007: 0.11)
_GRID_FOOT_PT = 0.1      # a bar standing on the first grid line, within 0.1 pt (0)
_GRID_END_PT = 1.0       # (an axis at one end of its grid lines, within 1 pt)


_OPPOSITE_PT = 1.0      # a line on the plot's other side, rising from the x axis, within 1 pt (pdf-stress seed 41's e2ec74b2966d: 0.0)
_OPPOSITE_MOST = 2.0    # and at most twice the y axis's length (1.55)


def _side_opposite(xa: Axis, ya: Axis, x0: float, page: Page) -> tuple[float, float] | None:
    """The foot and top of a plot whose y axis stands at its right, its line
    drawn from the first tick to the last only, off the x axis, by the line
    drawn at its left from the x axis up (base R's axis(4) with bty = "l":
    the points beyond the outer ticks were lost)."""
    if xa["orient"] != "x" or ya["orient"] != "y" or abs(ya["pos"] - xa["hi"]) > _OPPOSITE_PT or ya["lo"] - xa["pos"] <= _OPPOSITE_PT:
        return None
    length = ya["hi"] - ya["lo"]
    for lo, hi, pos in page.axis_facts.all_lines[1]:
        if abs(pos - x0) <= _OPPOSITE_PT and abs(lo - xa["pos"]) <= _OPPOSITE_PT and hi >= ya["hi"] and hi - lo <= _OPPOSITE_MOST * length:
            return lo, hi
    return None


def _lines_across(k: int, ax: Axis, lo: float, hi: float, page: Page) -> tuple[float, float] | None:
    """The ends the grid lines at an axis's ticks have in common where they
    cross a plot from lo to hi (k = 0: level lines), or None."""
    ticks = ax["tick_pos"]
    ends = {(round(a, 1), round(b, 1)) for a, b, p in page.axis_facts.all_lines[k]
            if a <= lo + _GRID_END_PT and b >= hi - _GRID_END_PT and any(abs(p - t) <= _GRID_FOOT_PT for t in ticks)}
    return next(iter(ends)) if len(ends) == 1 else None


_BAR_PAST_PT = 1.0      # aacbac3cec70 (pdf-stress seed 1): bars run past the lowest or highest labelled grid line by over 1 pt (20)
_BAR_OF_STEP = 0.95     # each narrower than its category's stretch (0.8; a heat map's tiles fill theirs)
_NAMES_ON_LINES = 3     # names on grid lines of their own: three or more (586f51c7e52d: 3)
_BARS_PAST_MIN = 2      # two bars or more


def _bars_past(rect: Box, xa: Axis, boxes: Iterable[Box]) -> bool:
    """Do bars of the categories, each on its tick, run past the plot box
    between the first and last labelled grid lines - or the boxes of the
    first and last categories past its sides (19f490cc2e7c)?"""
    x0, y0, x1, y1 = rect
    ticks = xa["tick_pos"]
    step = min(steps_between(ticks), default=0.0)
    bars = [b for b in boxes if width(b) <= _BAR_OF_STEP * step and b[1] < y1 and b[3] > y0 and
            any(abs(mid_x(b) - t) <= _GRID_END_PT for t in ticks)]
    return sum(1 for b in bars if b[1] < y0 - _BAR_PAST_PT or b[3] > y1 + _BAR_PAST_PT) >= _BARS_PAST_MIN or \
        (any(b[0] < x0 - _BAR_PAST_PT for b in bars) and any(b[2] > x1 + _BAR_PAST_PT for b in bars))


def on_grid_lines(rect: Box, xa: Axis, ya: Axis, page: Page) -> Box:
    """The plot box of a pair of axes with no lines or ticks but grid lines:
    as far as the grid lines run, not from the first line to the last
    (pdf-stress seed 20's 79ada833faa6: two level lines, at 40 and 60,
    halfway up the plot, the points above and below them left out)."""
    x0, y0, x1, y1 = rect
    lx, ly = xa["tick_len"], ya["tick_len"]
    # (category axes end where their categories do: 2401.16228v1-005's heat
    # maps, their tiles' sides for grid lines)
    # (names placed by themselves on grid lines, ggplot2's, no ticks:
    # pdf-stress seed 25's 6e2e0a90dec6, and lying, 586f51c7e52d, a point
    # past the last upright line lost)
    def own(k: int, ax: Axis, lo: float, hi: float) -> tuple[float, float] | None:
        """The ends of the lines drawn across the plot at every name (strokes,
        not the sides of a heat map's tiles)."""
        if not is_nominal(ax) or len(ax["tick_pos"]) < _NAMES_ON_LINES or (ends := _lines_across(k, ax, lo, hi, page)) is None:
            return None
        drawn = page.index.get(f"straight strokes {k}", page.drawn.paths, lambda: SortedIndex(
            [(a[1 - k], *sorted((a[k], b[k]))) for _p, (a, b) in line_strokes(page.drawn.paths) if a[1 - k] == b[1 - k]], key=lambda q: q[0]))
        return ends if all(any(abs(u - ends[0]) <= _GRID_END_PT and abs(v - ends[1]) <= _GRID_END_PT
                               for _at, u, v in drawn.between(t - _GRID_FOOT_PT, t + _GRID_FOOT_PT)) for t in ax["tick_pos"]) else None
    own_x, own_y = own(1, xa, y0, y1), own(0, ya, x0, x1)
    if own_x is None and lx < _GRID_AS_TICKS * (y1 - y0) or own_y is None and (ly < _GRID_AS_TICKS * (x1 - x0) or is_nominal(ya)):
        return rect

    bars = filled_boxes(page)
    # (names read, not the squares of BehavioralNetworkScience-319)
    if own_x is None and is_nominal(xa) and (any(str(n).startswith("#") for _c, n in xa["map"]["ticks"]) or not _bars_past(rect, xa, bars)):
        return rect

    def reach(pos: float, length: float, lo: float, hi: float, k: int) -> tuple[float, float] | None:
        a, b = (pos, pos + length) if pos <= lo + _GRID_END_PT else (pos - length, pos)
        if (a > lo + _GRID_END_PT or b < hi - _GRID_END_PT) and (own := _lines_across(k, ya if k == 0 else xa, lo, hi, page)):
            # (an axis shared with the panel beside: this panel's own grid
            # lines - pdf-stress seed 21's f19a2b41ca5d)
            a, b = own
        return None if a > lo + _GRID_END_PT or b < hi - _GRID_END_PT else (a, b)

    def run(ends: tuple[float, float] | None, lo: float, hi: float, k: int) -> tuple[float, float]:
        if ends is None:
            return lo, hi
        a, b = ends
        # (the near end stays at the first grid line where bars stand on it:
        # 3759548.3763370-007, run on by 0.11; otherwise the plot is as big
        # as its grid, points and cut error bars between the last grid line
        # and its edge - pdf-stress seed 21's 640e97ed4bb0)
        small = (b - a) - (hi - lo) < _GRID_PAST_MIN * (hi - lo)
        if small and any(
                abs(r[k] - lo) <= _GRID_FOOT_PT and rect[0] - _GRID_END_PT <= r[0] and r[2] <= rect[2] + _GRID_END_PT and
                rect[1] - _GRID_END_PT <= r[1] and r[3] <= rect[3] + _GRID_END_PT for r in bars):
            a = lo
        return min(a, lo), max(b, hi)
    y0, y1 = run(own_x or reach(xa["pos"], lx, y0, y1, 1), y0, y1, 1)
    x0, x1 = run(own_y or reach(ya["pos"], ly, x0, x1, 0), x0, x1, 0)
    return x0, y0, x1, y1


_GROUND_PT = 0.5         # a plot's ground: its ticks end on its sides within half a point (Maj-Petr_PhD-154: 0.02)
_GROUND_BAR = 0.25       # a bar: up to a quarter of it wide (0.03)


def _on_ground(rect: Box, xa: Axis, ya: Axis, page: Page) -> Box:
    """The plot box of number axes with no lines, as wide as the ground
    their ticks stand at, where bars stand on it past the first or last
    tick (the user's Maj-Petr_PhD-154: ggplot2's histogram of dates, its
    last bin half a year after the last tick, 2021)."""
    if xa["has_line"] or ya["has_line"] or is_nominal(xa) or is_nominal(ya):
        return rect
    x0, y0, x1, y1 = rect
    boxes = filled_boxes(page)
    left, foot = ya["pos"] + ya["tick_len"], xa["pos"] + xa["tick_len"]
    ground = next((b for b in boxes if abs(b[0] - left) <= _GROUND_PT and abs(b[1] - foot) <= _GROUND_PT and
                   b[0] <= x0 + _GROUND_PT and b[2] >= x1 - _GROUND_PT and b[3] >= y1 - _GROUND_PT), None)
    if ground is None or not any(
            abs(b[1] - y0) <= _GRID_FOOT_PT and 0 < width(b) <= _GROUND_BAR * width(ground) and y0 < b[3] <= ground[3] and
            (ground[0] <= mid_x(b) < x0 or x1 < mid_x(b) <= ground[2]) for b in boxes):
        return rect
    return ground[0], y0, ground[2], y1


_FOOT_FRAC = 0.5  # a y axis standing at the foot within half the x axis's length
_CORNER_TICK_PT = 0.5  # 2309.04414v1-003: a y axis run past the x axis by its corner tick, within 0.5 pt (0.0)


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
