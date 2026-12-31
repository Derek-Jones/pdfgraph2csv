"""The labels beside an axis line that has no ticks: which texts are its
category names (axes.categories)."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, NamedTuple, cast

from ..geometry import (
    height,
    median,
    mid_point,
    mid_x,
    mid_y,
    path_bbox,
    shorter_side,
    union_box,
)
from ..model import (
    Axis,
    Box,
    Label,
    Line,
    Orient,
    Path,
    Point,
    Pt,
    centres_of,
    is_nominal,
    text_copy,
    text_of,
)
from ..model.basic import resolve_named_tuple
from ..parse import parse_number
from ..parts import parts_of
from ..spatial import BoxGrid, SortedIndex
from ..text.axis_ends import in_text_column
from ..text.labels import label_anchor, label_middle
from ..text.titles import PART_LETTER_RE
from .group_tools import (
    KEY_BOX_MAX_PT,
    LABEL_LEVEL_EMS,
    LINE_TOL_FRAC,
    hung_over,
    is_slanted,
    labels_in_use,
    small_filled_boxes,
)

if TYPE_CHECKING:
    from ..page import Page


# a label beside an axis line: (centre along the line, gap from it, size, the label)
NearLabel = tuple[float, float, float, Label]


CAT_GAP_X_EMS = 4     # category labels within 4 font sizes of an x axis
_PARAGRAPH_WORDS = 6   # Bach-PhD-162: lines of a paragraph, six words or more each (8)
_ROW_BEYOND_EMS = 2.5   # 2512.09742v1-059: with 3 names or more in the nearest row, words over 2.5 of its sizes beyond it are another text's (its caption: 3.2; IT_Measurement_Compendium-112's 2.6; 2411.16433v1-066's second row of names 1.7)
_CAT_GAP_Y_EMS = 25    # or 25 of a y axis (names may be long)
CATS_MIN = 3          # a category axis has 3 labels or more
ROW_SAME_EMS = 0.6    # labels of one row: off the line alike within 0.6 of a font size
_CAPTION_SIZES = 1.3   # a caption under the labels: in a font 1.3 times theirs or larger
_WORD_LEVEL_EMS = 0.4  # words of one label: level within 0.4 of a font size
_WORD_GAP_EMS = 0.6    # and 0.6 of a font size apart
_CAT_SAME_EMS = 0.3    # labels at one place within 0.3 of a font size


_FRAMED_FRAC = 0.9  # a frame under 0.9 of the line's length holds no category labels of it


_LABEL_LINE_FRAC = 0.5  # lines of one label overlap by half the narrower's width or more
_BLOCK_FAR_EMS = 2.0    # (a word between a label and its line counts beyond 2 font sizes off,
_LONE_TICK_PT = 1.0      # a lone name's tick: at the line's middle within 1 pt, its end on the line (fuzzing-effectiveness-004: 0)
_LONE_GRID_PT = 30       # a grid line stands 30 pt tall or more (4f02ee484f56: 203)
_LONE_TICK_LEN_PT = 8.0  # and 8 pt long or less (fuzzing-effectiveness-004: 2.7)
_LONE_CENTRE_EMS = 0.5  # a lone category's name centred on the axis line within half its size (icsme22-007)
_BLOCK_SIZE_FRAC = 0.25  # its size another than the label's by over 25%)
_KEY_GAP_EMS = 1.0  # a legend key: a small filled box ending within a font size before a name,
_KEY_CELL_PT = 8.0  # small filled boxes filed in cells of 8 pt (s41467-018-04494-0-02: speed only)
_KEY_SIZES = 2.5    # at its height, at most 2.5 font sizes tall


_TWO_LINE_GAP_EMS = 1.0   # Bach-PhD-162: a name's two lines within a font size of each other (7 pt at 10 pt: 0.7)
_TWO_LINE_OVERLAP = 0.5   # overlapping across by half the shorter at least (1.0)


def _two_line_name(near: list[NearLabel]) -> NearLabel | None:
    """Two names beside a y line, one over the other as the lines of one
    label (in one size, close, overlapping across): that label, its place
    their middle; or None."""
    (_c0, g0, s0, a), (_c1, g1, s1, b) = sorted(near, key=lambda r: -r[3].bbox[3])
    # (words read as text only: outlined glyphs are no lines to join -
    # BEHROOZI_PhD-107, a Text built on a Blob under PDFPOINTS_TYPEGUARD)
    if a.glyph is not None or b.glyph is not None or a.text is None or b.text is None:
        return None
    ab, bb = a.bbox, b.bbox
    s = max(s0, s1)
    across = min(ab[2], bb[2]) - max(ab[0], bb[0])
    if abs(s0 - s1) > _BLOCK_SIZE_FRAC * s or not 0 <= ab[1] - bb[3] <= _TWO_LINE_GAP_EMS * s or \
            across < _TWO_LINE_OVERLAP * min(ab[2] - ab[0], bb[2] - bb[0]):
        return None
    box = (min(ab[0], bb[0]), bb[1], max(ab[2], bb[2]), ab[3])
    joined = cast("Label", text_copy(a, text=f"{a.text.strip()} {text_of(b).strip()}", bbox=box, center=mid_point(box)))
    return (0.5 * (box[1] + box[3]), min(g0, g1), s, joined)


class CatSearch:
    """What the search for category labels beside an axis line keeps: the
    line and its side, the axes found so far and the labels they use, the
    plot boxes of numeric axis pairs (labels inside are no axis labels),
    the page, and how many names make an axis."""

    __slots__ = ("_boxes", "_taken", "axes", "hi", "k", "least", "lo", "middles", "numbers", "orient", "page", "pos", "tol")

    def __init__(self, orient: Orient, line: Line, axes: list[Axis], page: Page, least: int, numbers: bool,
                 middles: bool = False) -> None:
        self.orient, self.axes, self.page, self.least, self.numbers = orient, axes, page, least, numbers
        self.middles = middles          # (slanted names placed by their middles, not their ends)
        self.lo, self.hi, self.pos = line
        self.tol = max(1.0, LINE_TOL_FRAC * (self.hi - self.lo))
        # (both worked out when asked for: BehavioralNetworkScience-319's
        # 2070 axes)
        self._taken: set[int] | None = None
        self._boxes: list[Box] | None = None
        self.k = 0 if orient == "x" else 1

    @property
    def taken(self) -> set[int]:
        """The labels the axes found so far use."""
        if self._taken is None:
            self._taken = labels_in_use(self.axes)
        return self._taken

    @property
    def boxes(self) -> list[Box]:
        """The plot boxes of the numeric axis pairs."""
        # labels inside a plot (the box of a numeric x axis and a numeric y
        # axis) are no axis labels: wp_21_1036-019's legend names, in the plot's
        # top right corner, beside its right side.  (For a y axis the x axis
        # may be nominal: Memory_systems_cacheDRAMdisk-051's notes "32-Byte
        # Burst" ... inside the GCC plot by its right side, over bandwidths
        # that fit no scale, made a second y axis once a misread log axis
        # among its slanted labels was gone - Energy-Efficient_GPU_AllocFreqMan-002)
        if self._boxes is None:
            ys = [ya for ya in self.axes if ya["orient"] == "y" and not is_nominal(ya)]
            self._boxes = [(xa["lo"], ya["lo"], xa["hi"], ya["hi"])
                      for xa in self.axes if xa["orient"] == "x" and (not is_nominal(xa) or self.orient == "y")
                      for ya in ys]
        return self._boxes


_NAMED_ROW_NUMBERS_MIN = 2   # WRL-98-9-098: a row of two numbers or more (8) behind a "CPI=7.0"
_NAMED_NUMBER = re.compile(r"\s*[A-Za-z][\w.]*\s*=\s*[-\u2212+]?\d+(?:\.\d+)?\s*")


def numbers_between(cs: CatSearch, numbers: list[Label], cats: list[NearLabel]) -> float:
    """How far past the line a row of numbers set between it and the names
    reaches (its far edge), or 0: WRL-98-9-098's CPI row 1.5 1.9 ... between
    the x axis and the workload names, which stand 2.3 of their sizes off
    the line, 0.2 past the numbers."""
    if len(numbers) < _NAMED_ROW_NUMBERS_MIN or cs.orient != "x":
        return 0.0
    pos = cs.pos
    below = cats[0][3].bbox[3] <= pos
    near_edge = min(r[1] for r in cats)
    lo, hi = cs.lo, cs.hi
    reach = [pos - t.bbox[1] if below else t.bbox[3] - pos for t in numbers
             if (t.bbox[3] <= pos) == below and lo <= mid_x(t.bbox) <= hi]
    reach = [d for d in reach if 0 < d < near_edge]
    # (one number per name, give or take the row's named first: not
    # WRL-98-9-012's four line sizes under each workload, a grouped axis)
    if len(reach) < _NAMED_ROW_NUMBERS_MIN or abs(len(reach) - len(cats)) > 1:
        return 0.0
    return max(reach)


def box_keyed_labels(page: Page) -> set[int]:
    """The ids of a page's legend entries (_box_keyed), found once."""
    return page.index.get("labels keyed by a box", page.text_facts.nominal_labels, lambda: _box_keyed(page))


def _box_keyed(page: Page) -> set[int]:
    """The ids of the labels with a small filled box just before them, at
    their height - legend entries, not categories (2003.04755v1-024's Java
    ... Ruby, keyed by swatches beside the plot's right side, read as a
    category y axis there) - unless the box is a glyph drawn inside
    another turned label (2505.12925v1-009's dashes of "0.45-0.50" ...,
    slanted, each just before the next).  Found once a page: each frame
    side's every name looked through the boxes before it again took the
    user's jrsssc_66_5_893 page 20 (turned a quarter, every label turned,
    a 3-D surface of thousands of small facets) over 10 minutes."""
    paths = page.drawn.paths
    labels = page.text_facts.nominal_labels
    # (as large as the largest text's key: mpl-marimekko's, 20 pt wide by
    # names of 10 pt, on a page a quarter larger)
    most = max([KEY_BOX_MAX_PT, *(_KEY_SIZES * t.size for t in labels)])

    # (filed in a grid of cells by place both ways: indexed by their right
    # sides alone, every frame side's every name looked through a whole
    # column of s41467-018-04494-0-02's 48 000 marker boxes - over 300 s
    # on its page of 19 panels)
    def by_place(paths: list[Path] = paths) -> BoxGrid[Box]:
        grid: BoxGrid[Box] = BoxGrid(_KEY_CELL_PT)
        for box in small_filled_boxes(paths, most):
            grid.add(box, box)
        return grid
    keys = page.index.get("small filled boxes by place", paths, by_place)
    turned_labels = [u for u in labels if u.rotated]
    turned: BoxGrid[int] = BoxGrid(_KEY_CELL_PT)
    for i, u in enumerate(turned_labels):
        turned.add(i, u.bbox)
    held: dict[Box, list[int]] = {}
    out: set[int] = set()
    for t in labels:
        b, size = t.bbox, t.size
        my0 = mid_y(b)
        k0, k1 = b[0] - _KEY_GAP_EMS * size, b[0] + 0.5
        for q in keys.near((k0, my0, k1, my0)):
            if not (k0 <= q[2] <= k1 and q[1] <= my0 <= q[3] and height(q) <= _KEY_SIZES * size):
                continue
            hs = held.get(q)
            if hs is None:
                hs = held[q] = [i for i in turned.near(q) if (u := turned_labels[i]).bbox[0] <= q[0] and
                                q[2] <= u.bbox[2] and u.bbox[1] <= q[1] and q[3] <= u.bbox[3]]
            if not any(turned_labels[i] is not t for i in hs):
                out.add(id(t))
                break
    return out


_LABEL_CELL_PT = 20.0   # labels filed in cells of 20 pt (legends-octave-gnuplot-5e6b71349beb: speed only)


def _within_reach(cs: CatSearch, gap_ems: float) -> list[Label]:
    """The labels that may name the categories of a y line, in the page's
    order: those within its span, a size or two past its ends, and within
    `gap_ems` of their size beside it (the largest label's size taken for
    every one's: the caller tests each).  pg2c's legends-octave-gnuplot-
    5e6b71349beb: 6574 lines, the sides of bars, against 12 836 labels, over
    four minutes; 30 a line are left."""
    labels = cs.page.text_facts.nominal_labels

    def build() -> tuple[BoxGrid[int], float]:
        grid: BoxGrid[int] = BoxGrid(_LABEL_CELL_PT)
        for i, t in enumerate(labels):
            grid.add(i, t.bbox)
        return grid, max((t.size for t in labels), default=0.0)

    grid, largest = cs.page.index.get("labels by place", labels, build)
    reach, past = gap_ems * largest, cs.tol + 2 * largest
    return [labels[i] for i in sorted(grid.near((cs.pos - reach, cs.lo - past, cs.pos + reach, cs.hi + past)))]


def labels_beside(cs: CatSearch) -> tuple[list[NearLabel], list[Label]]:
    """(The words beside the line that may name its categories, each with
    its place along the line, its gap from it and its size; the numbers
    beside an x line, which are no names unless alone)."""
    orient, lo, hi, pos, k, tol, page = cs.orient, cs.lo, cs.hi, cs.pos, cs.k, cs.tol, cs.page
    # names inside a framed box shorter than the line (a legend standing on
    # the axis line) are no category labels: heuristics-improve-precision-
    # erroneous-010's seven legend names, in a box 0.2 pt above the axis,
    # outnumbered the six outlined names under it
    frames = parts_of(page).frames

    def file_frames() -> BoxGrid[Box]:
        grid: BoxGrid[Box] = BoxGrid(_LABEL_CELL_PT)
        for r in frames:
            grid.add(r.box, r.box)
        return grid
    framed = page.index.get("frames by place", frames, file_frames)
    # nor, for a row of fewer than three names along x, are names beside
    # another plot's numeric y axis, within its span and the line's length
    # of it: zheng-phd-129's panel titles "Global PV" and "Union PV", in
    # the top right corners of the stacked panels under the line, named two
    # categories of the panel above
    walled = [(ya["pos"], ya["lo"], ya["pos"] + (hi - lo), ya["hi"]) for ya in cs.axes
              if ya["orient"] == "y" and not is_nominal(ya) and not ya["lo"] - tol <= pos <= ya["hi"] + tol] \
        if orient == "x" and cs.least < CATS_MIN else []
    near: list[NearLabel] = []
    lone_numbers: list[Label] = []        # (numbers beside an x line: no names, unless alone)
    keyed: set[int] | None = None        # (the labels with a legend key before them: box_keyed_labels)
    gap_ems = CAT_GAP_X_EMS if orient == "x" else _CAT_GAP_Y_EMS
    for t in _within_reach(cs, gap_ems) if orient == "y" and not cs.middles else page.text_facts.nominal_labels:
        # (beside the line first: the cheapest test, failed by nearly every
        # word of a page of text - cbook1_2's 1600 pages, each line against
        # every word)
        b, size = t.bbox, t.size
        g0 = max((b[1] if orient == "x" else b[0]) - pos, pos - (b[3] if orient == "x" else b[2]))
        over = cs.middles and is_slanted(t, orient) and hung_over(t, pos)
        if not (over or 0 <= g0 <= gap_ems * size):
            continue
        # (a name that reads as a quantity with a unit, "2mm", is a word
        # among words: 3485513-020's benchmark names)
        if id(t) in cs.taken:
            continue
        # (a word of a line of prose beside a y line is no name: Bach-PhD-
        # 162's caption right of its box plots, "unit tests (as ratios of
        # system test ex-", read as three categories)
        if orient == "y" and in_text_column(t, page.text_facts.nominal_labels, _PARAGRAPH_WORDS):
            continue
        if t.value is not None and not cs.numbers and not re.search(r"[A-Za-z]", t.text):
            # (slanted ones too: pdf-stress seed 13's 4e055493f191, "2005")
            if orient == "x" and (not t.rotated or is_slanted(t, orient)):
                lone_numbers.append(t)    # (a lone category's name, below)
            continue
        # a name with a small filled box just before it, at its height, is
        # a legend entry, not a category: 2003.04755v1-024's Java ... Ruby,
        # keyed by swatches beside the plot's right side, read as a
        # category y axis there
        if keyed is None:
            keyed = box_keyed_labels(page)
        if id(t) in keyed:
            continue
        lo2, hi2 = (b[1], b[3]) if orient == "x" else (b[0], b[2])
        mx, my = mid_point(b)
        gap = 0.0 if over else max(lo2 - pos, pos - hi2)
        # a slanted label points at its category with its end nearest the
        # line (3485513-020: names slanted 60 degrees under a line chart)
        c = 0.5 * (b[k] + b[k + 2]) if not is_slanted(t, orient) else label_middle(t) if cs.middles else \
            label_anchor(t, orient, pos)
        # (a slanted label's end may stand a little past the line's end:
        # 3485513-020's last name, 2.9 pt beyond it)
        tl = max(tol, size) if is_slanted(t, orient) else tol
        # (y labels set flush left stand further off: kept below if their
        # column holds one near the line)
        # (the frames last, for the names near the line only:
        # rationality-handbook-579's ternary plot, thousands of frames, made
        # 900 million comparisons first, 47 s; the plot boxes likewise: pg2c's
        # bars-gnuplot-svg-acc4ea5e5b5e, 2934 labels against 3864, 115 s of 137)
        if lo - tl <= c <= hi + tl and 0 <= gap <= (CAT_GAP_X_EMS if orient == "x" else _CAT_GAP_Y_EMS) * size \
                and not any(f[k + 2] - f[k] < _FRAMED_FRAC * (hi - lo) and f[0] <= b[0] and b[2] <= f[2] and f[1] <= b[1] and b[3] <= f[3]
                            for f in framed.near(b)) \
                and not any(w[0] < mx < w[2] and w[1] < my < w[3] for w in walled) \
                and not any(x0 < mx < x1 and y0 < my < y1 for x0, y0, x1, y1 in cs.boxes):
            near.append((c, gap, size, t))
    # (a word "NAME=number" level with a row of lone numbers is that row's
    # first number with its name: WRL-98-9-098's "CPI=7.0" 1.5 1.9 ... over
    # the workload names, which stay the categories)
    if len(lone_numbers) >= _NAMED_ROW_NUMBERS_MIN:
        heads = {id(r[3]) for r in near if _NAMED_NUMBER.fullmatch(r[3].text or "") and any(
            abs(u.bbox[1] - r[3].bbox[1]) <= LABEL_LEVEL_EMS * r[2] for u in lone_numbers)}
        near = [r for r in near if id(r[3]) not in heads]
    return near, lone_numbers


def nearest_row_side(cs: CatSearch, near: list[NearLabel]) -> list[NearLabel]:
    """The labels of the row nearest the line, on the side most of them
    are on."""
    pos, k = cs.pos, cs.k
    # labels stand on one side of the line: the side most of them are on
    # (Peruma_PhD-096: the rounded tops of its lowest bars, read as
    # outlined words just above the axis line, broke the row of names
    # below it)
    # (the row nearest the line: with three names or more in it, words
    # more than 2.5 of its sizes beyond it are another text's - 2512.
    # 09742v1-059's caption "US PRESIDENTS." 28 pt under the lower left
    # panel's names, 4 pt under its line, broke their even row)
    if near:
        g_min = min(r[1] for r in near)
        # (in the nearest row's size: IT_Measurement_Compendium-112's
        # caption, 2.3 of its own larger size under the names, 2.6 of theirs)
        row_size = median(r[2] for r in near if r[1] <= g_min + ROW_SAME_EMS * r[2])
        if sum(1 for r in near if r[1] <= g_min + _ROW_BEYOND_EMS * row_size) >= CATS_MIN:
            row = [r for r in near if r[1] <= g_min + _ROW_BEYOND_EMS * row_size]
            # (a y axis's names set flush left with those of the row stay,
            # for _flush_left_column: 2311.12139-014's 23 knowledge areas,
            # left edges within 1.4 pt, the longest reaching the axis)
            lefts = [r[3].bbox[0] for r in row] if cs.orient == "y" else []
            near = [r for r in near if r in row or any(abs(r[3].bbox[0] - x) <= FLUSH_ALIGN_PT for x in lefts)]
    above = [r for r in near if 0.5 * (r[3].bbox[1 - k] + r[3].bbox[3 - k]) > pos]
    below = [r for r in near if 0.5 * (r[3].bbox[1 - k] + r[3].bbox[3 - k]) <= pos]
    # (names before numbers: a bar's values printed in it over its foot,
    # its one name under it - pdf-stress seed 21's 8d045799b4a0)
    named = [r for r in near if parse_number(text_of(r[3])) is None]
    if named and len(named) < len(near):
        return above if sum(1 for r in above if r in named) > sum(1 for r in below if r in named) else below
    return above if len(above) > len(below) else below


def unblocked(cs: CatSearch, near: list[NearLabel]) -> list[NearLabel]:
    """A label stands next to its axis: a word of another size (a heading,
    not another row of labels: 2411.16433v1-066's two rows of names)
    between it and the line (not another line of the same label, under
    half of the narrower's width beside it) leaves it out -
    2406.11717v3-011's table cells above the plot, beyond its title
    "Bypass score", read as categories along its top grid line."""
    if not near:
        return near
    pos, k, orient = cs.pos, cs.k, cs.orient
    mine = {id(r[3]) for r in near}

    def same_label(u: Label, b: Box) -> bool:
        over = min(u.bbox[k + 2], b[k + 2]) - max(u.bbox[k], b[k])
        return id(u) in mine and over >= _LABEL_LINE_FRAC * min(u.bbox[k + 2] - u.bbox[k], b[k + 2] - b[k])
    kept = []
    for r in near:
        b = r[3].bbox
        lo3, hi3 = (b[1], b[3]) if orient == "x" else (b[0], b[2])
        up = lo3 >= pos
        # (only for labels set well off the line: subscripts and the
        # lines of stacked names close to it are no such words -
        # 2411.16433v1-066's N2, Peruma_PhD-096's outlined names)
        # (nor unread outlined names, nor numbers for headings:
        # heuristics-improve-precision-erroneous-010's ".5")
        if r[1] <= _BLOCK_FAR_EMS * r[2] or not text_of(r[3]).strip():
            kept.append(r)
            continue
        ls = r[2]
        # (the place first, the cheapest test: cbook1_2's pages of
        # text, every word against every word)
        if any(u.bbox[k] < b[k + 2] and b[k] < u.bbox[k + 2] and
               ((up and u.bbox[1 - k] >= pos - 0.5 and u.bbox[3 - k] <= lo3 + 0.5) or
                (not up and u.bbox[3 - k] <= pos + 0.5 and u.bbox[1 - k] >= hi3 - 0.5)) and
               u is not r[3] and u.value is None and
               abs(u.size - ls) > _BLOCK_SIZE_FRAC * max(u.size, ls) and
               text_of(u).strip() and not same_label(u, b)
               for u in cs.page.text_facts.nominal_labels):
            continue
        kept.append(r)
    return kept


_PART_GAP_EMS = 1.0     # a caption's words within a font size after its part letter (10.1515_lingvan-2022-0035-004: 0.42)
_PART_LEVEL_EMS = 0.6   # level with it within 0.6 (0.35)


def without_caption(cs: CatSearch, near: list[NearLabel]) -> list[NearLabel]:
    """A subfigure caption under the axis ("(a) Code Comprehension", in a
    larger font, further off than every label) is no category label:
    2602.04824v1-008, 19 pt below the axis, its names 4 pt."""
    k = cs.k
    # (a part's letter with the words after it, all there is under the
    # axis: 10.1515_lingvan-2022-0035-004's "(b) neighbor context")
    if cs.orient == "x" and len(near) == 2:
        first, then = sorted(near, key=lambda r: r[3].bbox[0])
        if PART_LETTER_RE.match(text_of(first[3]).strip()) and \
                0 <= then[3].bbox[0] - first[3].bbox[2] <= _PART_GAP_EMS * then[2] and \
                abs(first[3].center[1] - then[3].center[1]) <= _PART_LEVEL_EMS * then[2]:
            return []
    if len(near) > CATS_MIN:
        for r in sorted(near, key=lambda r: -r[1])[:1]:
            rest = [q for q in near if q is not r]
            if r[2] >= _CAPTION_SIZES * median(q[2] for q in rest) and \
                    r[1] > max(q[1] for q in rest) + median(q[2] for q in rest) or (row := [q for q in rest if not any(
                    o is not q and o[1] < q[1] and o[3].bbox[k] <= q[0] <= o[3].bbox[k + 2] for o in rest)]) and \
                    max(q[1] for q in row) - min(q[1] for q in row) <= _TITLE_LEVEL_EMS * median(q[2] for q in row) and \
                    r[1] > max(q[1] for q in row) + median(q[2] for q in row) and \
                    not any(q[3].bbox[k] <= r[0] <= q[3].bbox[k + 2] for q in rest):
                near = rest
    return near


def _level_strokes(page: Page) -> list[tuple[Point, Point]]:
    """The two ends of every stroke of one segment that is upright or
    level (within 0.1 pt), in drawing order; then of every stroke turned
    into a fill, a thin rectangle, by its middle (pdf-stress seed 18's
    83e89bb37257)."""
    paths = page.drawn.paths

    def ends() -> list[tuple[Point, Point]]:
        out = [(a, b) for q in paths if q.stroke for sp in q.subpaths if len(sp.segs) == 1
               for a, b in ((sp.start, sp.segs[0][-1]),) if abs(a[0] - b[0]) <= 0.1 or abs(a[1] - b[1]) <= 0.1]
        for r in parts_of(page).rects:
            b = r.box
            if not r.stroked and shorter_side(b) <= _LONE_TICK_PT:
                x, y = mid_point(b)
                out.append(((x, b[1]), (x, b[3])) if b[2] - b[0] <= b[3] - b[1] else ((b[0], y), (b[2], y)))
        return out
    return page.index.get("upright and level strokes", paths, ends)


class _End(NamedTuple):
    """One end of an upright stroke (a level one's, x and y exchanged)."""
    y: float
    n: int           # the stroke's number in _level_strokes
    a: Point
    b: Point


resolve_named_tuple(_End, globals())


def _stroke_ends(page: Page) -> tuple[SortedIndex[_End], SortedIndex[_End]]:
    """The strokes of _level_strokes by the y of each of their ends: the
    upright ones, and the level ones turned."""
    def ends() -> tuple[SortedIndex[_End], SortedIndex[_End]]:
        found: tuple[list[_End], list[_End]] = ([], [])
        for n, (a, b) in enumerate(_level_strokes(page)):
            for k, p, q in ((0, a, b), (1, (a[1], a[0]), (b[1], b[0]))):
                if abs(p[0] - q[0]) <= 0.1:
                    found[k].extend((_End(p[1], n, p, q), _End(q[1], n, p, q)))
        return SortedIndex(found[0], key=lambda e: e.y), SortedIndex(found[1], key=lambda e: e.y)
    return page.index.get("ends of upright and level strokes", page.drawn.paths, ends)


def _tall_rects(page: Page) -> SortedIndex[Box]:
    """The page's rectangles as high as a grid line, by their right side."""
    return page.index.get("tall rectangles", page.drawn.paths, lambda: SortedIndex(
        [r.box for r in parts_of(page).rects if r.box[3] - r.box[1] >= _LONE_GRID_PT], key=lambda b: b[2]))


def _mid_tick(cs: CatSearch, at: float | None = None) -> bool:
    """Is there a tick on the line at `at` (else its middle), and no other
    tick inside it?  (One name alone names its one category only under a
    tick at the line's middle: ggplot2's, fuzzing-effectiveness-004 - not
    the axis title under a scale, Bach-PhD-132's "Time Frame from ...", nor
    a facet strip's name under the panel above, s10664-022-10192-9-033's
    "ME"; a y line's tick likewise, level: base R's horizontal bar of one
    category - pdf-stress bundle of 2026-12-15, seed 2, 303edd45e93f.)"""
    page, orient, lo, hi, pos = cs.page, cs.orient, cs.lo, cs.hi, cs.pos
    # (the line run on past the corner by the crossing axis's own tick:
    # its middle is the plot's - pdf-stress seed 20's e1175643466f, 3.5 pt)
    for a in cs.axes:
        if a["orient"] != orient and 0 < (over := a["pos"] - lo) <= _LONE_TICK_LEN_PT and \
                abs(over - a["tick_len"]) <= 0.1:
            lo = a["pos"]
        elif orient == "x" and a["orient"] == "y" and 0 < (over := hi - a["pos"]) <= _LONE_TICK_LEN_PT and \
                abs(over - a["tick_len"]) <= 0.1:
            hi = a["pos"]            # (the scale at the right: stress-mpl-one-bar-right)
    # (or by unlabelled ticks, no axis: the side of the plot's frame or
    # ground, the same case's second panel)
    if orient == "x":
        lo = next((b[0] for b in _tall_rects(page).between(hi - _LONE_TICK_PT, hi + _LONE_TICK_PT) if
                   0 < b[0] - lo <= _LONE_TICK_LEN_PT and abs(b[1] - pos) <= _LONE_TICK_PT), lo)
    m = (lo + hi) / 2 if at is None else at
    mid = False
    grid: list[float] = []      # lines longer than ticks, standing on it
    ends = [False, False]       # ticks at the line's two ends
    # (a tick at a crossing axis is at an end: the line may run on past
    # the corner by that axis's own tick - reportlab, 1fc75b2d70f7)
    cross = [a["pos"] for a in cs.axes if a["orient"] != orient]
    # (each piece of a path on its own: gnuplot draws a tick and its
    # mirror at the frame's far side as one path of two pieces - pdf-
    # stress bundle of 2026-12-15, seed 3, 1b5bc16f8c65)
    here = {e.n: e for e in _stroke_ends(page)[orient == "y"].between(pos - _LONE_TICK_PT, pos + _LONE_TICK_PT)}
    for _n, e in sorted(here.items()):
        (ax, ay), (bx, by) = e.a, e.b
        if abs(ax - bx) <= 0.1 and abs(ay - by) > _LONE_GRID_PT and min(abs(ay - pos), abs(by - pos)) <= _LONE_TICK_PT and \
                lo + _LONE_TICK_PT < ax < hi - _LONE_TICK_PT:
            grid.append(ax)
        if abs(ax - bx) <= 0.1 and 0 < abs(ay - by) <= _LONE_TICK_LEN_PT and \
                min(abs(ay - pos), abs(by - pos)) <= _LONE_TICK_PT:
            at_cross = any(abs(ax - c) <= _LONE_TICK_PT for c in cross)
            if at_cross or not lo + _LONE_TICK_PT < ax < hi - _LONE_TICK_PT:
                if abs(ax - lo) <= _LONE_TICK_PT or (at_cross and ax < m):
                    ends[0] = True
                elif abs(ax - hi) <= _LONE_TICK_PT or (at_cross and ax > m):
                    ends[1] = True
                continue
            # (at the name's place, or at the line's middle under a
            # name centred there: Bach-PhD-162's "SQLite", its box
            # raised 1.03 pt by the tail of its Q over its tick)
            if abs(ax - m) > _LONE_TICK_PT and abs(ax - (lo + hi) / 2) > _LONE_TICK_PT:
                # (another tick inside the line: a ticked axis whose
                # ticks are unlabelled, its title under the middle -
                # 3626717-019's "Datasets")
                return False
            mid = True
    # (or, for the line's middle, no tick inside and one at each end:
    # the bounds of its one category - reportlab's bar chart of one
    # bar, "Ant" between ticks at the ends - pdf-stress seed 6,
    # 1fc75b2d70f7, 5 of 5 such cases unread)
    # (or its grid line alone, from the plot's foot up, no tick anywhere:
    # seaborn's grey panel of one category - pdf-stress seed 21's
    # 4f02ee484f56)
    alone = bool(grid) and not any(ends) and all(abs(x - (lo + hi) / 2) <= _LONE_TICK_PT for x in grid)
    return mid or (at is None and all(ends)) or alone


_UNNAMED_TICKS_MIN = 2   # pdf-stress seed 20, ef877074216a: ticks inside a line, two or more (5), have no one name


def _ticked_inside(cs: CatSearch) -> bool:
    """Does the line carry two ticks or more inside its ends?  A name
    alone under it is then its title (an upper panel of matplotlib's
    sharex, its ticks unlabelled, "Time (s)" under it and the next
    panel's title below: pdf-stress seed 20's ef877074216a)."""
    k = 0 if cs.orient == "x" else 1
    at: list[float] = []
    for a, b in _level_strokes(cs.page):
        if abs(a[k] - b[k]) <= 0.1 and 0 < abs(a[1 - k] - b[1 - k]) <= _LONE_TICK_LEN_PT and \
                min(abs(a[1 - k] - cs.pos), abs(b[1 - k] - cs.pos)) <= _LONE_TICK_PT and \
                cs.lo + _LONE_TICK_PT < a[k] < cs.hi - _LONE_TICK_PT and all(abs(a[k] - v) > _LONE_TICK_PT for v in at):
            at.append(a[k])
            if len(at) >= _UNNAMED_TICKS_MIN:
                return True
    return False


def _lone_at(cs: CatSearch, r: NearLabel) -> NearLabel:
    """A lone name with its place: a slanted name's end or its middle,
    whichever is nearer the line's middle.  Turned about its middle
    (matplotlib's and seaborn's ha="center"), its end stands off its
    tick by half its length: pdf-stress bundle of 2026-12-16, seed 10,
    10f7eb63e8df's one seaborn boxen named "Ant" at 25 degrees, no x
    axis (297 cases: one category, names at 25 or 45 degrees)."""
    if not is_slanted(r[3], cs.orient):
        return r
    b = r[3].bbox
    m = (cs.lo + cs.hi) / 2
    c = min((r[0], 0.5 * (b[cs.k] + b[cs.k + 2])), key=lambda v: abs(v - m))
    return (c, r[1], r[2], r[3])


_TITLE_LEVEL_EMS = 0.2   # the same words elsewhere, set level alike in size within 20%
_TITLE_ROW_EMS = 3.5     # e1175643466f: a row of tick labels within 3.5 sizes over them (1.3 to 3)
_TITLE_FOOT_PT = 0.5      # the y label of a plot's foot is level with it or over it, within 0.5 pt
_TITLE_UNDER_EMS = 1.0   # an axis title under a category's name: within a font size (stress-seaborn-one-boxen: 0.4)


_COLUMN_PT = 0.5         # the frames of a column: sides within 0.5 pt (seed 24's 975de04d652a: 0.0)


def _column_foot(cs: CatSearch, t: Label) -> Label | None:
    """The one name under the lowest frame of a column of panels, where t,
    under the line of an upper one, stands nearer the top of the frame
    beneath it: that panel's title ("Panel G" over the second row of
    seaborn's letter-value plots with a shared x axis, the names "Ant"
    under the last row alone: pdf-stress seed 24's 975de04d652a)."""
    size, mid = t.size, (cs.lo + cs.hi) / 2
    sides = [ln.pos for ln in cs.page.axis_facts.all_lines[0] if ln.pos < cs.pos and
             abs(ln.lo - cs.lo) <= _COLUMN_PT and abs(ln.hi - cs.hi) <= _COLUMN_PT]
    # (a number, or a slanted name, is no title: stress-half-hidden-numbers)
    if len(sides) < 2 or t.rotated or t.value is not None or not 0 <= t.bbox[1] - max(sides) < cs.pos - t.bbox[3]:
        return None
    foot = min(sides)
    under = [u for u in cs.page.text_facts.nominal_texts if u is not t and not u.rotated and u.text.strip() and
             0 <= foot - u.bbox[3] <= CAT_GAP_X_EMS * size and abs(mid_x(u.bbox) - mid) <= _LONE_CENTRE_EMS * size]
    return max(under, key=lambda u: u.bbox[3], default=None)


def _titles_elsewhere(t: Label, page: Page) -> bool:
    """Do the same words stand elsewhere on the page under a row of tick
    labels, centred on it?  They are the panels' x axis title, no
    category's name ("Time (s)" under an upper panel whose ticks are
    unlabelled, matplotlib's sharex: pdf-stress seed 20's e1175643466f and
    3b0c8407a8ab)."""
    words = text_of(t).strip()
    size = t.size
    for u in page.text_facts.nominal_texts:
        # (in another row of panels: beside it they are what it is)
        if u is t or u.rotated or t.rotated or u.text.strip() != words or abs(u.bbox[1] - t.bbox[1]) <= size or \
                abs(u.size - size) > _TITLE_LEVEL_EMS * size:
            continue
        b, mid = u.bbox, mid_x(u.bbox)
        over = [v for v in page.text_facts.nominal_texts if v is not u and
                0 <= v.bbox[1] - b[3] <= _TITLE_ROW_EMS * size and v.text.strip() != words]
        # (a category's name has the axis title under it, and the numbers
        # over it on both sides are two panels' y labels: stress-seaborn-
        # one-boxen's "Ant" over "Time (s)")
        if any(v is not u and 0 <= b[1] - v.bbox[3] <= _TITLE_UNDER_EMS * size and v.text.strip() != words and not v.rotated and
               abs(mid_x(v.bbox) - mid) <= size / 2 for v in page.text_facts.nominal_texts):
            continue
        # (but a word just over it, on its middle, is that panel's category,
        # and the words its axis title: pdf-stress seed 18's 0bea66188c4d,
        # "Ant" over "Time (s)" under the bottom row of three)
        if any(v.value is None and not v.rotated and 0 <= v.bbox[1] - b[3] <= _TITLE_UNDER_EMS * size and
               abs(mid_x(v.bbox) - mid) <= size / 2 for v in over):
            return True
        # (nor numbers beyond the foot of the plot over it: the y labels
        # at two panels' corners - pdf-stress seed 21's e4f15d91ae45)
        # (nor a value printed in a bar: its 8d045799b4a0)
        if over:
            foot = min((y for p in page.drawn.paths for pb in (path_bbox(p),) if pb[2] - pb[0] >= _LONE_GRID_PT and
                        pb[0] <= mid <= pb[2] for y in (pb[1], pb[3]) if y > b[3]), default=math.inf)
            over = [v for v in over if mid_y(v.bbox) < foot - _TITLE_FOOT_PT]
        nums = [v for v in over if v.value is not None]
        # (labels over it: one on its middle, or one on each side of it)
        if any(v.bbox[0] <= mid <= v.bbox[2] and abs(mid_x(v.bbox) - mid) <= size * 2 for v in over if v.rotated or v.value is not None) or \
                (sum(1 for v in nums if v.bbox[2] < mid) >= 1 and sum(1 for v in nums if v.bbox[0] > mid) >= 1):
            return True
    return False


def _own_numbers(cs: CatSearch, near: list[NearLabel], numbers: list[Label]) -> list[Label]:
    """The numbers alone beside a line: all where there is one; else the one
    centred under this line, with no name as near (pdf-stress seed 13's
    4e055493f191: a row of panels, "2005", "2013" and "1990" slanted under
    the middle of each, the "2" of the next row's heading "Group 2" below)."""
    if len(numbers) < 2:
        return numbers if not near else []

    def gap(t: Label) -> float:
        return max(t.bbox[1] - cs.pos, cs.pos - t.bbox[3])
    mid = (cs.lo + cs.hi) / 2
    own = [t for t in numbers if cs.lo <= mid_x(t.bbox) <= cs.hi]
    first = min((t for t in own if abs(mid_x(t.bbox) - mid) <= _LONE_CENTRE_EMS * t.size), key=gap, default=None)
    if first is None:
        return []
    size = first.size
    # (one of another size beside it is a heading's, its words over it)
    row = [(gap(t), t.size) for t in own if t is not first] + [(r[1], r[2]) for r in near]
    if any(g <= gap(first) + ROW_SAME_EMS * size and abs(z - size) <= _BLOCK_SIZE_FRAC * max(z, size) for g, z in row):
        return []
    return [first]


def lone_name(cs: CatSearch, near: list[NearLabel],
               lone_numbers: list[Label]) -> tuple[list[NearLabel], bool] | None:
    """(The labels, whether they are one name alone naming one category),
    or None when two names, neither centred, can be no axis.  (Two names
    at a plot's corner stand on one row, in one size: icsme22-007's axis
    title "Partially Correct Rules" and, 9 pt under it, the subfigure
    caption "(a) Edit distance distribution" twice its size, were two
    categories.)  The nearer is kept: alone, it names one category when
    centred on the line's middle (ggplot2 puts a lone category there: the
    violin's, its tick unlabelled, the axis title under it)."""
    orient, lo, hi, pos, least, page = cs.orient, cs.lo, cs.hi, cs.pos, cs.least, cs.page
    lone = False
    if not near and least < CATS_MIN and orient == "x" and _mid_tick(cs):
        # (a lone name may be longer than a category label is taken to be:
        # fuzzing-effectiveness-004's "#[Reachable and not covered] /
        # #Reachable", 41 characters, centred under its violin)
        for t in page.text_facts.joined_labels:
            b, size = t.bbox, t.size
            gap = max(b[1] - pos, pos - b[3])
            if 0 <= gap <= CAT_GAP_X_EMS * size and abs(mid_x(b) - (lo + hi) / 2) <= _LONE_CENTRE_EMS * size and \
                    id(t) not in cs.taken:
                near = [(mid_x(b), gap, size, t)]
                break
    lone_numbers = _own_numbers(cs, near, lone_numbers) if least < CATS_MIN else []
    if lone_numbers and orient == "x" and _mid_tick(cs):
        near = []
    if not near and least < CATS_MIN and orient == "x" and len(lone_numbers) == 1:
        # (or a number alone, centred under the one tick at the line's
        # middle: matplotlib's box plot of one data set, its box at 1
        # with only "1" under it, no scale to fit - mpl-tests,
        # test_boxplot_masked)
        num = lone_numbers[0]
        b, size = num.bbox, num.size
        gap = max(b[1] - pos, pos - b[3])
        if 0 <= gap <= CAT_GAP_X_EMS * size and abs(mid_x(b) - (lo + hi) / 2) <= _LONE_CENTRE_EMS * size and \
                not any(x0 < mid_x(b) < x1 and y0 < mid_y(b) < y1 for x0, y0, x1, y1 in cs.boxes) and _mid_tick(cs):
            near = [(mid_x(b), gap, size, num)]
    if len(near) == 2 and orient == "y" and (two := _two_line_name(near)) is not None and \
            abs(two[0] - (lo + hi) / 2) <= _LONE_CENTRE_EMS * two[2] and _mid_tick(cs):
        # (a name of two lines beside a y line, centred on it under its one
        # tick: Bach-PhD-162's "SAP HANA" over "with setup")
        near, lone = [two], True
    elif len(near) == 2 and least < CATS_MIN and (
            abs(near[0][2] - near[1][2]) > _BLOCK_SIZE_FRAC * max(near[0][2], near[1][2]) or
            abs(near[0][1] - near[1][1]) > ROW_SAME_EMS * min(near[0][2], near[1][2]) or
            # (or one over the other, its title set close: pdf-stress seed
            # 21's 40b6b10ee6af)
            orient == "x" and abs(near[0][0] - near[1][0]) <= _LONE_CENTRE_EMS * min(near[0][2], near[1][2])):
        r = _lone_at(cs, min(near, key=lambda r: r[1]))
        if abs(r[0] - (lo + hi) / 2) > _LONE_CENTRE_EMS * r[2] or _ticked_inside(cs):
            return None
        near, lone = [r], True
    elif len(near) == 1 and least < CATS_MIN and abs(_lone_at(cs, near[0])[0] - (lo + hi) / 2) <= _LONE_CENTRE_EMS * near[0][2] and \
            _mid_tick(cs):
        # (or one name alone, centred on the line: fuzzing-effectiveness-
        # 004's ggplot2 violins, each named only by the title under it)
        near, lone = [_lone_at(cs, near[0])], True
    elif near and (least < CATS_MIN or orient == "y"):
        # (or one name nearest the line, alone on its row - the axis title's
        # words on a farther row - centred on it under its one tick: an
        # upright axis of one category, or the title in two words -
        # pdf-stress bundle of 2026-12-15, seed 2, 303edd45e93f's base R
        # bar, 752f198a6fff's "Time" "(s)")
        g0 = min(r[1] for r in near)
        row0 = [_lone_at(cs, r) for r in near if r[1] <= g0 + ROW_SAME_EMS * r[2]]
        # (or, by an upright line, between the ticks at its two ends:
        # reportlab's horizontal chart of one bar)
        if len(row0) == 1 and abs(row0[0][0] - (lo + hi) / 2) <= _LONE_CENTRE_EMS * row0[0][2] and \
                (_mid_tick(cs, row0[0][0]) or orient == "y" and _mid_tick(cs)):
            near, lone = row0, True
    if lone and orient == "x" and (below := _column_foot(cs, near[0][3])) is not None:
        # (the title of the panel beneath: this one's category is named
        # under the column)
        near = [(near[0][0], near[0][1], below.size, below)]
    if lone and orient == "x" and _titles_elsewhere(near[0][3], page):
        return None
    if lone:
        # (a number centred under the lone tick, nearer the line than the
        # name taken, is the category's name, the word under it the axis
        # title: seaborn's one group "2013" - pdf-stress bundle of
        # 2026-12-15, seed 2, 578cabdf8a20)
        r = near[0]
        for word in page.text_facts.nominal_labels:
            if word.value is None or id(word) in cs.taken or word.rotated:
                continue
            b, size = word.bbox, word.size
            gap = max(b[1] - pos, pos - b[3]) if orient == "x" else max(b[0] - pos, pos - b[2])
            at = mid_x(b) if orient == "x" else mid_y(b)
            # (on the name's side of the line: not a bar's value printed in
            # the plot - pdf-stress seed 21's 8d045799b4a0, "2.24e-05")
            k = 1 if orient == "x" else 0
            if (b[k] >= pos) != (r[3].bbox[k] >= pos):
                continue
            if 0 <= gap < r[1] and abs(at - r[0]) <= _LONE_CENTRE_EMS * size:
                near = [(at, gap, size, word)]
                break
        # (a lone y category stands where its tick is, at the line's
        # middle, not at its name's middle: Bach-PhD-162's "SQLite", 1 pt
        # above its tick and its box, the box then unread)
        # (nor a slanted x name, whose middle is off its tick by its slant:
        # pdf-stress seed 21's 45eaf6b2dd64, "Ant" at 25 degrees, 3.5 pt)
        if (orient == "y" or is_slanted(near[0][3], orient)) and _mid_tick(cs):
            near = [((lo + hi) / 2, *near[0][1:])]
    return near, lone


@dataclass
class _JoinedWord:
    """A category's word being joined from its pieces: their box, the
    nearest one's gap from the line, the first one's size and place."""
    bbox: Box
    gap: Pt
    size: float
    items: list[Label]
    c: float


def joined_words(cs: CatSearch, near: list[NearLabel], slanted: bool, flush: bool, lone: bool) -> list[NearLabel]:
    """Pieces of one word (an outlined word read glyph by glyph) joined:
    beside each other on one line, less than 0.6 of a font size apart."""
    orient, k = cs.orient, cs.k
    near.sort(key=lambda r: r[3].bbox[k])
    words: list[_JoinedWord] = []
    for c, gap, size, t in near:
        b = t.bbox
        # (slanted labels' boxes overlap; a flush-left column's names are
        # one per line, its lines no two-line labels)
        for w in (() if slanted or flush else words):
            wb = w.bbox
            if _whole_word(t) and all(_whole_word(u) for u in w.items):
                continue
            # (words turned upright, their lines across the axis, join along
            # their own line: Peruma_PhD-096's outlined names, turned 90
            # degrees, joined to the next name beside them shifted its place)
            across = _turned_upright(t) or any(_turned_upright(u) for u in w.items)
            if (orient == "x") != across:
                same = abs(b[1] - wb[1]) <= _WORD_LEVEL_EMS * size and b[0] - wb[2] <= _WORD_GAP_EMS * size and wb[0] - b[2] <= _WORD_GAP_EMS * size
            else:
                same = abs(b[0] - wb[0]) <= _WORD_LEVEL_EMS * size and b[1] - wb[3] <= _WORD_GAP_EMS * size and wb[1] - b[3] <= _WORD_GAP_EMS * size
            if same:
                w.bbox = union_box((wb, b))
                w.gap = min(w.gap, gap)
                w.items.append(t)
                break
        else:
            words.append(_JoinedWord(b, gap, size, [t], c))
    # (a lone name keeps the place found for it: its tick's - Bach-PhD-162)
    return [(w.c if slanted or lone else 0.5 * (w.bbox[k] + w.bbox[k + 2]), w.gap, w.size, w.items[0]) for w in words]


def one_per_place(near: list[NearLabel]) -> list[NearLabel]:
    """One category per position (the lines of a two-line label share it:
    the nearer the line kept)."""
    near.sort(key=lambda r: r[0])
    cats: list[NearLabel] = []
    for c, gap, size, t in near:
        if cats and abs(c - cats[-1][0]) <= _CAT_SAME_EMS * size:
            if gap < cats[-1][1]:
                cats[-1] = (c, gap, size, t)
            continue
        cats.append((c, gap, size, t))
    return cats


def _turned_upright(t: Label) -> bool:
    """A word turned a quarter turn, its line running up or down the page:
    text at 90 degrees, or an outlined word whose glyphs stand one above
    another."""
    if text_of(t):
        return abs(abs(t.angle) - 90.0) < 1.0
    cs = centres_of(t)
    if len(cs) < 2 or t.glyph:
        return False
    xs, ys = [c[0] for c in cs], [c[1] for c in cs]
    return max(ys) - min(ys) > max(xs) - min(xs)


def _whole_word(t: Label) -> bool:
    """A label read as text of two characters or more: a word in its own
    right, never a piece of another (2411.16433v1-066's category labels
    "N2", "P1", "DT3", "N3", set under 0.1 of a font size apart)."""
    return len(text_of(t).strip()) >= 2


FLUSH_ALIGN_PT = 1.0  # its left edges within 1 pt of one another (2020.01.30.927558.full-026)
