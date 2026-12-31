"""Small questions about tick groups, axis lines and labels that the axis
detectors ask in common: which side is inside, which labels are in use,
even steps, a grid fitted to labels, ticks made up for labels."""

from __future__ import annotations

import bisect
from collections.abc import Sequence
from typing import TYPE_CHECKING

from ..geometry import (
    exact_sum,
    median,
    mid_x,
    mid_y,
    steps_between,
    vertices,
    width,
)
from ..model import (
    Axis,
    Box,
    Label,
    Line,
    Orient,
    Path,
    Pt,
    ScaleTicks,
    Side,
    Text,
    TickGroup,
    is_nominal,
    pieces_of,
    text_of,
)
from ..parts import parts_of
from ..scope import once_a_page
from ..spatial import SortedIndex

if TYPE_CHECKING:
    from ..page import Page


def by_place(name: str, lines: Sequence[Line], page: Page) -> SortedIndex[Line]:
    """Lines of one direction by their position across it, sorted once per
    list (`name`: what the page keeps it by; ESEUR page 308's 9000 rows of
    ticks against every line took 58 s)."""
    return page.index.get("by place " + name, lines, lambda: SortedIndex(lines, key=lambda ln: ln.pos))


TICK_SAME_PT = 0.05         # ticks this close (pt) are one tick (filled and outlined)
RUN_MIN_TICKS = 3    # an even run has 3 ticks or more
_INTERIOR_MIN_PT = 5  # a line runs into the plot by more than 5 pt
_END_TICK_FRAC = 0.05   # and by more than the axis's own ticks, where these are under 5% of its length (pdf-stress seed 25, 9603f87615dd, a page at twice its size: ticks of 8.5 pt at both ends, 712 pt apart)


def interior_side(a: Axis, perp_lines: list[Line]) -> Side:
    """+1 / -1: the side of an axis line on which its plot box lies, from
    the perpendicular frame lines that meet the axis' ends (0 = unknown)."""
    if not a["has_line"]:
        return 0
    side = 0
    least = max(_INTERIOR_MIN_PT, a["tick_len"] + TICK_SAME_PT) if a["tick_len"] < _END_TICK_FRAC * (a["hi"] - a["lo"]) else _INTERIOR_MIN_PT
    for end in (a["lo"], a["hi"]):
        for lo, hi, pos in perp_lines:
            if abs(pos - end) > 1.0:
                continue
            if abs(lo - a["pos"]) < 1.0 and hi - a["pos"] > least:
                side += 1
            elif abs(hi - a["pos"]) < 1.0 and a["pos"] - lo > least:
                side -= 1
    return 1 if side > 0 else -1 if side < 0 else 0


@once_a_page
def _label_ids(labels: Sequence[tuple[object, Label]]) -> frozenset[int]:
    """The ids of an axis's labels and of the texts they were read from
    (each axis's once: BehavioralNetworkScience-319's 2070 axes, asked 277
    times, took half a minute)."""
    return frozenset(id(t) for _, tx in labels for t in (tx, *pieces_of(tx)))


def labels_in_use(axes: list[Axis], strong: bool = False) -> set[int]:
    """Ids of the text items that already label one of `axes` (with
    strong=True: of an axis fitted to three labels or more, or a category
    axis); a label read from words or fragments of texts (tick_reading)
    counts those texts too."""
    out: set[int] = set()
    for a in axes:
        labels = a["labels"]
        if not labels or strong and not is_nominal(a) and a["map"].get("n", 0) <= 2:
            continue
        out |= _label_ids(labels)
    return out


def zero_lines(axes: list[Axis]) -> list[tuple[Axis, float]]:
    """Each y axis on a linear scale, with the page place of its value 0
    (where bars stand): (axis, y)."""
    out = []
    for ya in axes:
        m = ya["map"]
        if ya["orient"] == "y" and m["kind"] == "linear" and m.get("a"):
            out.append((ya, -m["b"] / m["a"]))
    return out


def axes_on(axes: list[Axis], orient: Orient, line: Line, tol: Pt) -> list[Axis]:
    """The axes of `axes` lying along `line` (lo, hi, pos), within `tol`."""
    lo, hi, pos = line
    return [b for b in axes if b["orient"] == orient and abs(b["pos"] - pos) <= tol and
            b["lo"] < hi and lo < b["hi"]]


_EVEN_GAPS_FRAC = 0.05  # evenly spaced: every gap within 5% of the median


def evenly_spaced(cs: list[float], frac: float = _EVEN_GAPS_FRAC) -> bool:
    """Whether the sorted positions cs step evenly (within `frac`; one position
    does, with no step)."""
    gaps = steps_between(cs)
    if not gaps:
        return True
    med = median(gaps)
    return med > 0 and all(abs(d - med) <= frac * med for d in gaps)


KEY_BOX_MAX_PT = 20  # a legend key box is 1 to 20 pt each way


def small_filled_boxes(paths: list[Path], most: float = KEY_BOX_MAX_PT) -> list[Box]:
    """Small filled boxes (bboxes of single four-sided subpaths no larger
    than `most`, 20 pt): a stroke spanning one exactly, inside it, is the median
    line of a box plot's legend key (ticks._key_medians); one just before a
    name, at its height, is the name's legend key (categories)."""
    out = []
    for p in paths:
        if not p.fill:
            continue
        for sp in p.subpaths:
            if len(sp.segs) not in (3, 4):
                continue
            vs = vertices(sp)
            xs, ys = [q[0] for q in vs], [q[1] for q in vs]
            w, h = max(xs) - min(xs), max(ys) - min(ys)
            if 1.0 <= w <= most and 1.0 <= h <= most:
                out.append((min(xs), min(ys), max(xs), max(ys)))
    return out


_LABEL_TICK_EMS = 0.25  # ticks made up for labels: a quarter of the font size long


def label_tick_group(line: Line, cs: list[float], size: float, *,
                     extended: bool = False, frame_ends: bool = False) -> TickGroup:
    """A tick group for an axis without tick marks whose label centres `cs`
    stand in for the ticks: notional ticks a quarter of the labels' size
    long across the line (they decide how far away labels are looked for)."""
    pos = line[2]
    L = _LABEL_TICK_EMS * size
    g: TickGroup = {"lo": pos - L, "hi": pos + L, "len": L, "grid": False, "label_ticks": True,
                    "pos": cs, "span": cs[-1] - cs[0]}
    if extended:
        g["extended"] = True
    if frame_ends:
        g["frame_ends"] = True
    return g


GROUP_TOL_PT = 0.05        # a tick group's line: within 0.05 pt
GROUP_TOL_TICKS = 0.3      # or 0.3 tick lengths
GRID_TOL_PT = 0.5           # line tolerances: at least 0.5 pt
LINE_TOL_FRAC = 0.01       # positions on a line: within 1% of its length
PANEL_BORDER_TICKS = 0.15  # a panel border is 0.15 tick spacings from any tick
BORDER_LONGEST_FRAC = 0.4  # panel borders are 40% of the longest crossing line or more
FRAME_MIN_PT = 30          # a frame side is 30 pt long or more (phd-thesis-048)


# Helvetica / Arial digit metrics (1/1000 em): advance, ink left, ink right.
# Labels are centred by their advance width; a label drawn as outlines has
# only its ink box, which "1" (ink well right of its middle) and others pull
# off centre by up to 0.04 em.
_DIGIT_INK = {"0": (556, 37, 519), "1": (556, 101, 359), "2": (556, 26, 507),
              "3": (556, 34, 522), "4": (556, 25, 523), "5": (556, 32, 514),
              "6": (556, 38, 518), "7": (556, 37, 523), "8": (556, 38, 517),
              "9": (556, 42, 514), ".": (278, 87, 191), ",": (278, 87, 191),
              "-": (333, 44, 289), "\u2212": (584, 39, 545)}


def advance_centre(t: Text) -> float:
    """Middle of a horizontal label along x: of its advance box when known
    (real text), estimated from the ink box with standard digit metrics for
    a label drawn as outlines."""
    b = t.bbox
    s = t.text.strip()
    if not t.outlined or not s or any(ch not in _DIGIT_INK for ch in s):
        return mid_x(b)
    adv = sum(_DIGIT_INK[ch][0] for ch in s)  # whole numbers
    ink_l = _DIGIT_INK[s[0]][1]
    ink_r = adv - _DIGIT_INK[s[-1]][0] + _DIGIT_INK[s[-1]][2]
    if ink_r <= ink_l:
        return mid_x(b)
    scale = (width(b)) / (ink_r - ink_l)
    return b[0] + (0.5 * adv - ink_l) * scale


LABEL_LEVEL_EMS = 0.3  # labels in a row: level within 0.3 of a font size
_SLANT_MIN_DEG = 5    # slanted labels: 5 to 175 degrees
_SLANT_MAX_DEG = 175  # (not upright)
_SLANT_OFF_DEG = 15   # and over 15 degrees from vertical


def is_slanted(t: Label, orient: Orient) -> bool:
    """A label turned at a slant to an x axis (not upright, not level)."""
    if orient != "x" or not t.rotated:
        return False
    ang = abs(t.angle) % 180
    return _SLANT_MIN_DEG < ang < _SLANT_MAX_DEG and abs(ang - 90) > _SLANT_OFF_DEG


_FITTED_FRAC = 0.15  # labels on a fitted grid: within 15% of a step


def fitted_grid(cs: list[float]) -> list[float] | None:
    """Evenly spaced positions fitted (least squares on their order) to
    the sorted positions cs, or None when one is more than 15% of a step
    off its place; None for fewer than two (LLMisBoxChocolatesNon-
    determinis-05: one slanted name divided by zero)."""
    n = len(cs)
    if n < 2:
        return None
    mi = (n - 1) / 2.0
    mc = exact_sum(cs) / n
    den = exact_sum((i - mi) ** 2 for i in range(n))
    step = exact_sum((i - mi) * (c - mc) for i, c in enumerate(cs)) / den
    if step <= 0:
        return None
    grid = [mc + (i - mi) * step for i in range(n)]
    if any(abs(c - q) > _FITTED_FRAC * step for c, q in zip(cs, grid)):
        return None
    return grid


_MIDDLES_TIMES = 3.0     # mpl-middle-turned-numbers: the middles three times straighter than the ends (0.00 against 1.8 pt; through LibreOffice 0.50 against 1.94), names marked by their ends the other way about (3485513-020: 0.10 to 0.16 of a size against 0.45 to 1.4)
_ENDS_OFF_EMS = 0.1      # and the ends over 0.1 of a size off (mpl-middle-turned-numbers: 0.18; Seongmin-PhD-036's true ends: 0.04)


_HUNG_OVER_EMS = 0.3     # a slanted label over its line: its middle 0.3 of a size or more beyond it (ggplot-hung-names: 0.73)


def hung_over(t: Label, pos: float) -> bool:
    """A slanted label under (over) an x axis line whose turned end reaches
    across it: ggplot2 hangs a turned label by the middle of its upper
    edge, just under the axis, so that half its length rises over it."""
    b = t.bbox
    return b[1] < pos < b[3] and abs(mid_y(b) - pos) >= _HUNG_OVER_EMS * t.size


def _off_grid(cs: list[float]) -> float:
    """How far the furthest of the sorted positions cs is from evenly
    spaced ones fitted to them (least squares on their order)."""
    n = len(cs)
    mi, mc = (n - 1) / 2.0, exact_sum(cs) / n
    step = exact_sum((i - mi) * (c - mc) for i, c in enumerate(cs)) / exact_sum((i - mi) ** 2 for i in range(n))
    return max(abs(c - mc - (i - mi) * step) for i, c in enumerate(cs))


def middles_straighter(ends: list[float], middles: list[float], size: float) -> bool:
    """Do slanted labels in a row mark their places by their middles
    (matplotlib's own, ha = "center"), not by their ends?  Labels at even
    steps, of different lengths, have the one or the other at even steps:
    the middles when they lie three times nearer a fitted grid.  Labels
    all of one length tell nothing, and keep their ends.  (`ends`,
    `middles`: sorted; a row the ends make too short for an axis is empty.)"""
    if len(middles) < RUN_MIN_TICKS or fitted_grid(middles) is None:
        return False
    mid_off = _off_grid(middles)
    if len(middles) > len(ends) and mid_off <= _ENDS_OFF_EMS * size:
        # (more labels, as even: ggplot2's short names clear of the line,
        # every other one, and the long ones between them hung over it;
        # not three names of phd-thesis-055's facets, 0.17 of a size off)
        return True
    if len(ends) < RUN_MIN_TICKS:
        return False
    off = _off_grid(ends)
    return off > _ENDS_OFF_EMS * size and _MIDDLES_TIMES * mid_off <= off


def far_from_all(x: float, sorted_vals: list[float], d: float) -> bool:
    """Is x more than d away from every value of the sorted list?"""
    k = bisect.bisect_left(sorted_vals, x)
    return all(abs(x - sorted_vals[j]) > d for j in (k - 1, k) if 0 <= j < len(sorted_vals))


FIT_MIN_TICKS = 3        # a fitted scale needs 3 ticks


LABEL_REACH_EMS = 6      # labels within 6 font sizes across the axis
FEW_LABELS_TICKS = 6     # a two-label scale with 6 ticks or more


def all_coded(pairs: ScaleTicks) -> bool:
    """Whether the labels of `pairs` are codes: whole numbers written with
    one number of digits (two or more), all different (BayesianModelsCog_
    ReverseEngMind-445's figure codes 424, 224, 324, 514)."""
    words = [text_of(tx).strip() for tx in pairs.items]
    return len(words) == len(pairs) and all(w.isdigit() for w in words) and \
        len({len(w) for w in words}) == 1 and len(words[0]) >= 2 and len(set(words)) == len(words)


GAP_EVEN_FRAC = 0.02      # evenly spaced, the gaps twice as wide, within 2% (0.0)


SIDE_MIN = 2          # two labels or more on each side


SPREAD_LEVEL_EMS = 0.03  # labels level with their lines: offsets within 0.03 of their size (5b2ca938d15d: 0.00)


def nearest_index(pos: Sequence[float], c: float) -> int:
    """The index of the value of `pos` (rising) nearest c, the first on a
    tie, by bisection (BehavioralNetworkScience-319: 31 million distances
    to every tick)."""
    i = bisect.bisect_left(pos, c)
    if i == 0:
        return 0
    if i == len(pos):
        return len(pos) - 1
    return i - 1 if abs(pos[i - 1] - c) <= abs(pos[i] - c) else i


_ON_BAR_EMS = 1.0  # a value on a bar: its foot within a font size above the bar's top


def on_bars(items: Sequence[Label], *, page: Page) -> bool:
    """Does every text stand on a filled rectangle's top - over it (its
    middle within the rectangle's width), its foot at most _ON_BAR_EMS
    above the top and not below it?  Values printed over bars (a heat
    map's numbers lie inside their tiles)."""
    rects = parts_of(page).rects
    tops = page.index.get("filled tops", rects, lambda: SortedIndex([r.box for r in rects if r.filled], key=lambda b: b[3]))
    for tx in items:
        cx, foot, size = tx.center[0], tx.bbox[1], tx.size
        if not any(b[0] <= cx <= b[2] for b in tops.between(foot - _ON_BAR_EMS * size, foot)):
            return False
    return bool(items)


_BAR_END_EMS = 0.3     # a value written at a lying bar's end: within 0.3 of its size after it (3650212.3652114-012: 0.09)
_BAR_END_SAME_PT = 0.1  # as far from each bar's end within 0.1 pt (0.69, 0.68, 0.69)


def at_bar_ends(items: Sequence[Label], *, page: Page) -> bool:
    """Does every text, two or more, begin just after the right end of a
    filled rectangle level with it, as far from each: values written at the
    ends of lying bars (3650212.3652114-012: 99.4, 99.1, 100.0 read as the
    labels of the grid lines the bars stand on)?"""
    rects = parts_of(page).rects
    ends = page.index.get("filled right ends", rects, lambda: SortedIndex([r.box for r in rects if r.filled], key=lambda b: b[2]))
    gaps: list[float] = []
    for tx in items:
        x0, cy, size = tx.bbox[0], tx.center[1], tx.size
        mine = [x0 - b[2] for b in ends.between(x0 - _BAR_END_EMS * size, x0) if b[1] <= cy <= b[3] and b[2] > b[0]]
        if not mine:
            return False
        gaps.append(min(mine))
    return len(gaps) > 1 and max(gaps) - min(gaps) <= _BAR_END_SAME_PT


_CROSSED_MIN = 3         # a legend's samples with a plus on each: 3 or more (3)
_CROSS_MID_PT = 0.15  # a plus on a legend's sample: its middle within 0.15 pt (errbars-ggplot2-svglite-da76fbc3c114: 0.0)


def crossed_samples(pos: Sequence[float], lo: float, hi: float, along: SortedIndex[Line]) -> list[float]:
    """Which of the 'ticks' at `pos`, from `lo` to `hi`, are the line
    samples of a legend, three or more, each with a plus marker on it: a
    stroke no longer than the sample across its middle, as long at each
    (pdf-stress's errbars-ggplot2-svglite-da76fbc3c114: samples for "3",
    "2" and "1" read as the ticks of a second scale)."""
    if len(pos) < _CROSSED_MIN:
        return []
    mid = (lo + hi) / 2
    by_size: dict[float, list[float]] = {}
    for a, b, _x in along.between(mid - _CROSS_MID_PT, mid + _CROSS_MID_PT):
        if b - a <= hi - lo + _CROSS_MID_PT:
            by_size.setdefault(round(b - a, 1), []).append((a + b) / 2)
    most = max(by_size.values(), key=len, default=[])
    if len(most) < _CROSSED_MIN:
        return []
    crossed = [t for t in pos if any(abs(m - t) <= _CROSS_MID_PT for m in most)]
    return crossed if len(crossed) >= _CROSSED_MIN else []
