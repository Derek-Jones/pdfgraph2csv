"""Graph titles, for the -meta file (the lines of text and the figure
captions they are told from: captions.py).

A title is the text centred above a plot (with continuation lines), or for
want of one a sub-caption below it such as "(a) ..." or "Fig. 3 ...".  A
caption is the paragraph starting "Fig. N" / "Figure N" below the figure.
Titles also tell which way a graph is turned (graphs.graph_rotation).  Much
of the code here keeps other text from passing for a title: running
headers, axis titles of the graph above, legend headings, subscripts and
the later lines of another graph's caption.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Sequence
from typing import TYPE_CHECKING, NamedTuple

from ..geometry import (
    encloses,
    frame_rect,
    frame_symbols,
    frame_texts,
    inside_rect,
    mid_x,
    mid_y,
    overlap_area,
)
from ..model import (
    Box,
    GraphText,
    Point,
    Pt,
    Symbol,
    Text,
    resolve_named_tuple,
    text_of,
)
from ..parts import parts_of
from ..scope import once_a_page
from ..spatial import SortedIndex
from .axis_ends import line_end_texts
from .captions import (
    FIGURE_RE,
    SUBFIG_LABEL,
    SUBFIG_RE,
    PageLine,
    in_paragraph,
    text_lines,
)
from .items import is_number

if TYPE_CHECKING:
    from ..page import Page


def find_title(rect: Box, texts: list[Text], symbols: list[Symbol], *, page: Page) -> str:
    """The title over a plot, or "" (_find_title)."""
    return _find_title(rect, texts, symbols, page=page)[0]


def find_sized_title(rect: Box, texts: list[Text], symbols: list[Symbol], *, page: Page) -> tuple[str, float]:
    """The title over a plot and its font size, or ("", 0)."""
    return _find_title(rect, texts, symbols, page=page)


def title_texts(g: GraphText, texts: list[Text], symbols: list[Symbol], *, page: Page) -> list[Text]:
    """The texts graph g's title was made of (its title found again in the
    frame it was read in: devtools/roles.py records them).  Turned graphs' texts are
    copies in the turned frame, with the same drawing steps."""
    used: list[Text] = []
    rot = g["rot"]
    if rot:
        _find_title(frame_rect(g["rect"], rot), frame_texts(texts, rot), frame_symbols(symbols, rot), page=page,
                    used=used)
    else:
        _find_title(g["rect"], texts, symbols, page=page, used=used)
    return used


_CAPTION_DEPTH = 12    # caption lines followed down at most 12 lines
_LINE_SIZE_FRAC = 0.1  # lines of one paragraph: sizes within 10%
_LINE_BACK_EMS = 0.1   # a next line starts from 0.1 of a font size above the last
_LINE_GAP_EMS = 0.8    # within 0.8 of a font size below it


def _continues_caption(t: Text, texts: list[Text], depth: int = _CAPTION_DEPTH) -> bool:
    """Is `t` a continuation line of a paragraph that starts with a figure
    caption ("Figure 3: ...") on the lines just above it?"""
    s = t.size
    line = t
    for _ in range(depth):
        up = None
        for o in texts:
            if o is line or o.rotated or abs(o.size - s) > _LINE_SIZE_FRAC * s or not o.text.strip():
                continue
            gap = o.bbox[1] - line.bbox[3]
            if -_LINE_BACK_EMS * s <= gap <= _LINE_GAP_EMS * s and o.bbox[0] < line.bbox[2] and \
                    line.bbox[0] < o.bbox[2] and \
                    (up is None or gap < up[0]):
                up = (gap, o)
        if up is None:
            return False
        line = up[1]
        if _CAPTION_RE.match(line.text.strip()) and \
                re.match(r"(?i)fig(ure|\.)", line.text.strip()):
            return True
    return False


_LEVEL_EMS = 0.5     # texts of one line: baselines within half a font size
_SIZE_SAME = 0.15    # pieces of a line: sizes within 15%
_WIDE_LINE_FRAC = 1.25  # dm-book-596: a title's line past its bounds at most 1.25 times their width (the plot's and a tenth either side; 1.0)
_WORD_GAP_EMS = 0.5  # words of a line: within half a font size


def _over_others(o: Text, others: Sequence[Box], s: float) -> bool:
    """Does word o stand over one of the `others` graphs (its middle over
    the plot, within 4 font sizes s above it)?"""
    cx = 0.5 * (o.bbox[0] + o.bbox[2])
    return any(r[0] <= cx <= r[2] and 0 <= o.bbox[1] - r[3] <= _OTHER_ABOVE_EMS * s for r in others)


def _baselines(texts: list[Text]) -> SortedIndex[tuple[int, Text]]:
    """The texts by the height of their baseline, each with its place in
    `texts` (for _line_span: every word of a candidate title looked at
    every text of the page - ICSE24_Extrapolation-007's 6 400 lines
    measured, 1.2 s)."""
    return SortedIndex(enumerate(texts), key=lambda nt: nt[1].p0[1])


def _line_centre(t: Text, texts: SortedIndex[tuple[int, Text]], lo_x: float, hi_x: float,
                 others: Sequence[Box] = ()) -> float:
    """The middle of the line text t is a word of (_line_span)."""
    lo, hi = _line_span(t, texts, lo_x, hi_x, others)
    return (lo + hi) / 2


def _line_span(t: Text, texts: SortedIndex[tuple[int, Text]], lo_x: float, hi_x: float,
               others: Sequence[Box] = ()) -> tuple[float, float]:
    """The left and right ends of the line text t is a word of: the words on its
    baseline (within half its size) chained to it by gaps under half its
    size, either way, lying within lo_x ... hi_x (the graph's width and a
    tenth either side: the words over the next panel belong to its title -
    histogram's "(s: 107.1 p: 0.00)" ends just before "f4") - or beyond,
    standing over none of the `others` graphs (a title wider than its
    narrow panel: dm-book-596's "µ = [0, 0], Σ = [1 0; 0 1]", its µ left
    of the panel's y labels' column, centred on the panel)."""
    s = t.size
    # (the texts near its baseline, from the index, then the tests in the
    # texts' own order: which of two words overlapping before the line
    # joins it can depend on the order they are looked at)
    y = t.p0[1]
    near = sorted(texts.between(y - _LEVEL_EMS * s, y + _LEVEL_EMS * s), key=lambda nt: nt[0])
    same = [o for _n, o in near if abs(o.p0[1] - y) < _LEVEL_EMS * s and not o.rotated and
            abs(o.size - s) <= _SIZE_SAME * s and o.text.strip() and
            (o.bbox[0] >= lo_x and o.bbox[2] <= hi_x or others and not _over_others(o, others, s))]
    other = _of_another_show(t, [o for _n, o in near])
    same = [o for o in same if not other(o)]
    lo, hi = t.bbox[0], t.bbox[2]
    grown = True
    while grown:
        grown = False
        for o in same:
            if o.bbox[2] < lo and lo - o.bbox[2] < _WORD_GAP_EMS * s:
                lo, grown = o.bbox[0], True
            elif o.bbox[0] > hi and o.bbox[0] - hi < _WORD_GAP_EMS * s:
                hi, grown = o.bbox[2], True
    # (past the bounds only as a title wider than its plot, not as a line of
    # a caption running across the page: ISSRE21-006's "... bold represent
    # the p-value is less than a give significance level α = 0.05.")
    if others and (lo < lo_x or hi > hi_x) and hi - lo > _WIDE_LINE_FRAC * (hi_x - lo_x):
        return _line_span(t, texts, lo_x, hi_x)
    return lo, hi


_HEADER_MIN = 3           # running headers judged with 3 texts or more
_HEADER_LEVEL_EMS = 0.3   # a header line: level within 0.3 of a font size
_HEADER_EDGE_FRAC = 0.05  # it reaches both edges of the text block within 5% of its width
_HEADER_GAP_FRAC = 0.25   # a gap in it of a quarter of the width
_HEADER_GAP_EMS = 3       # or 3 font sizes


_HEADER_OVER_EMS = 1.5   # a line within 1.5 of its sizes over a plot is its title, no header (2304.10304v3-007: 0.9)


def _flat_top(flat: list[Text]) -> Text:
    """The topmost of the texts."""
    return max(flat, key=lambda t: t.bbox[3])


def _running_headers(texts: list[Text], rects: Sequence[Box] = ()) -> set[int]:
    """Ids of the texts of a running header (footer): the topmost
    (bottommost) line of the page's text, spanning the text block from its
    left margin to its right one ("Copy-and-Patch ... for R" at the left,
    "VMIL '25, October ..., Singapore" at the right), its parts set apart
    by a quarter of the block's width or three text sizes (3832783.3834484-
    004: "ASE '26, ..., Germany" and the authors' names, 56 pt apart;
    2021-GPCE_Gabriela-010's title and "GPCE '21, ...", 3.5 sizes apart)."""
    flat = [t for t in texts if not t.rotated and t.text.strip()]
    if len(flat) < _HEADER_MIN:
        return set()
    tx0 = min(t.bbox[0] for t in flat)
    tx1 = max(t.bbox[2] for t in flat)
    width = tx1 - tx0
    if width <= 0:
        return set()
    out: set[int] = set()
    for edge in (max(flat, key=lambda t: t.bbox[3]), min(flat, key=lambda t: t.bbox[1])):
        s = max(edge.size, 1e-6)
        line = [t for t in flat if abs(t.p0[1] - edge.p0[1]) < _HEADER_LEVEL_EMS * s]
        # (not a row of titles, each just over a plot: 2304.10304v3-007's
        # "(A) Model = Null, ..." to "(C) ...", the page's top line)
        if edge is _flat_top(flat) and rects and all(any(
                r[0] - s <= mid_x(t.bbox) <= r[2] + s and 0 <= t.bbox[1] - r[3] <= _HEADER_OVER_EMS * s for r in rects)
                for t in line):
            continue
        if min(t.bbox[0] for t in line) <= tx0 + _HEADER_EDGE_FRAC * width and \
                max(t.bbox[2] for t in line) >= tx1 - _HEADER_EDGE_FRAC * width and \
                max(o.bbox[0] - t.bbox[2] for t in line for o in line) > min(_HEADER_GAP_FRAC * width, _HEADER_GAP_EMS * s):
            out.update(id(t) for t in line)
    return out


_OWN_TITLE_ON_EMS = 0.45   # 2512.09742v1-059: a title within 0.45 of its size over its plot (0.37; rsif.2022.0570-006's note 0.56)
_OWN_TITLE_UNDER_EMS = 1.8  # 2512.09742v1-059: and 1.8 of its size or more under the labels above (2.05; 2021-GPCE_Gabriela-010's Commits 1.2)
_ZONE_SLACK_PT = 0.1            # text below a graph's x labels: by 0.1 pt
_ZONE_EMS = 0.1                 # within 0.1 of a font size of the zone
_AXIS_TITLE_EMS = 0.15          # a title over the plot: 0.15 of a font size above its top
_STRIP_LABEL_SIZE = 0.79         # (or 0.79 for one of a row of names, each over the middle of its plot: pdf-stress seed 21's 640e97ed4bb0, 0.84; seed 13's 5b2ca938d15d, 0.7998)
_STRIP_CENTRED_FRAC = 0.1        # (the middle within 10% of the plot's width: 0.05)
_TITLE_LABEL_SIZE = 0.85        # a title is set at 0.85 of the tick labels' size or more
_LEAD_EMS = 0.3                 # a lead word before the title within 0.3 of a font size
_LEAD_LEVEL_EMS = 0.6           # level within 0.6 of a font size
_TITLE_WIDTH_FRAC = 0.1         # a title within the graph's width plus 10%
_TITLE_INSIDE_EMS = 1.2         # a title inside the plot's top: within 1.2 font sizes
_FLUSH_TITLE_ON_EMS = 1.0      # ab-testing-p-hacking-029: such a title within a font size over its plot (0.52)
_TITLE_ALONE_EMS = 1.0         # ab-testing-p-hacking-029: words past such a title's line by over a font size are another's ("0.83": 0.53)
_FLUSH_LEFT_PT = 1.0           # ab-testing-p-hacking-029: a title flush with the plot's left side within 1 pt (ggplot2: 0.0)
_TITLE_ABOVE_EMS = 0.15         # a title just above the plot: from 0.15 of a font size below
_TITLE_CENTRED_FRAC = 0.05      # a title centred on the graph within 5% of its width
_TITLE_MARKER_SIZES = 0.5       # no marker under it (within half its size)
_TITLE_REACH_FRAC = 0.35        # a title within 0.35 of the graph's height above it
_TITLE_REACH_LEAST_EMS = 3.5    # or 3.5 font sizes (technology-and-development-exploration-data-034, a plot 35 pt high: 3.1)
_LOW_PLOT_PT = 40.0            # in a plot up to 40 pt high (2609.37725v1-026's of 56 pt have their columns' names there)
_NARROW_TITLE_FRAC = 0.6       # a centred line up to 0.6 of the plot's width is no paragraph's (technology-...-034: 0.42)
_LITTLE_PLOT_PT = 60.0         # in a plot up to 60 pt high (35 to 57)
_TITLE_REACH_EMS = 4            # and 4 font sizes
_TITLE_OFF_CENTRE_FRAC = 0.15   # a title off centre by over 15% of the width is no title
_NEXT_GRAPH_FRAC = 0.5          # a graph below within half its height
_NEXT_GRAPH_GAPS = 4            # four times the gap
_OTHER_CENTRE_FRAC = 0.15       # text centred over another graph within 15% of its width
_OTHER_ABOVE_EMS = 4            # within 4 font sizes above it
_CROWD_SIZE = 0.85              # words crowding a title are 0.85 of its size or more
_CROWD_LEVEL_EMS = 0.5          # level within half a font size
_CROWD_GAP_EMS = 0.5            # half a font size to 3 font sizes away
_CROWD_REACH_EMS = 3            # (the farthest crowding word)
_DRAWN_STEPS = 100              # symbols drawn within 100 steps of the text
_SUB_SIZE = 0.85                # a subscript of a title is under 0.85 of its size
_SUB_BACK_EMS = 0.05            # it starts from 0.05 of a font size before the title's end
_SUB_GAP_EMS = 0.3              # to 0.3 after
_SUB_LEVEL_EMS = 0.6            # level within 0.6 of a font size
_TITLE_SIZE_SAME = 0.05         # lines of one title: sizes within 5%
_TITLE_LINE_GAP_EMS = 0.8       # lines of a title within 0.8 of a font size
_TITLE_LINE_CENTRE_FRAC = 0.15  # centred on the graph within 15% of its width
_TITLE_LINE_ALIGN_FRAC = 0.25   # or on each other within 25% of it
_AMONG_CENTRE_EMS = 0.5         # a number's line centred under the words over it, within half a size (technology-...-034: 0.0)
_TITLE_LINES_ABOVE = 9          # at most nine more lines (technology-and-development-exploration-data-034: 7)
_SIDE_TITLE_EMS = 6             # a side title starts within 6 font sizes left of the plot


_SECTION_LEVEL_EMS = 0.3   # section titles: baselines within 0.3 of a font size
_SECTION_SIZE = 0.05       # sizes within 5%
_SECTION_SPAN_FRAC = 0.95  # a section divider spans 95% of the plot's height


def _section_titles(rect: Box, texts: list[Text], t: Text, *, page: Page, used: list[Text]) -> str | None:
    """A plot divided into sections by lines running from its foot to its
    top, each section with its own title inside the top, set like the
    title found (`t`: same size and baseline): the section titles, left to
    right, joined by " | " (ArianeWuerbach-Phd-083: one plot of 19
    estimates in three sections, "mod(100)", "mod(500)", "mod(1000)",
    divided by grey lines); else None."""
    x0, y0, x1, y1 = rect
    if t.bbox[3] > y1 + 1.0:
        return None                   # the title stands above the plot
    s = t.size
    row = sorted((o for o in texts if not o.rotated and o.text.strip() and
                  o.value is None and abs(o.size - s) <= _SECTION_SIZE * s and
                  abs(o.p0[1] - t.p0[1]) <= _SECTION_LEVEL_EMS * s and
                  x0 <= o.bbox[0] and o.bbox[2] <= x1),
                 key=lambda o: o.bbox[0])
    if len(row) < 2:
        return None
    cuts = sorted(pos for lo, hi, pos in page.axis_facts.all_lines[1]
                  if x0 + 1.0 < pos < x1 - 1.0 and min(hi, y1) - max(lo, y0) >= _SECTION_SPAN_FRAC * (y1 - y0))
    edges = [x0, *cuts, x1]
    if len(edges) - 1 != len(row):
        return None
    # one title in each section
    for o, (a, b) in zip(row, zip(edges, edges[1:])):
        if not (a <= o.bbox[0] and o.bbox[2] <= b):
            return None
    used[:] = row
    return " | ".join(text_of(o).strip() for o in row)


_BAR_FOOT_FRAC = 0.05  # a bar rising past the plot: its foot in the plot's lowest 5%


def _bar_tops(rect: Box, page: Page) -> list[float]:
    """The tops of filled rectangles standing in the plot's foot (within 5%
    of its height) that rise past its top: bars taller than the scale's
    last label (boxer 16)."""
    x0, y0, x1, y1 = rect
    foot = y0 + _BAR_FOOT_FRAC * (y1 - y0)
    return [r.box[3] for r in parts_of(page).rects if r.filled and x0 <= r.cx <= x1 and
            y0 - 1 <= r.box[1] <= foot and r.box[3] > y1 and r.w < x1 - x0]


_CALLOUT_GAP_EMS = 1.0    # a leader's end beside a text: within a font size of its side
_CALLOUT_LEVEL_EMS = 0.5  # and half a font size of its middle
_CALLOUT_IN_PT = 1.0      # its other end in the plot (within 1 pt)


def _callout(t: Text, span: tuple[float, float], rect: Box, page: Page) -> bool:
    """Whether text t is the label of a callout pointing into the plot
    `rect`: an elbowed leader line (page.graph_facts.leaders) with one
    end beside its line (`span`, its left and right ends: within a font
    size of either, half a size of its middle) and the other in the plot (Bach-PhD-132's "90 %
    coverage SG" over its plot, its line down to the curve, was taken
    for the title)."""
    s = t.size
    bx0, bx1 = span
    my = (t.bbox[1] + t.bbox[3]) / 2
    x0, y0, x1, y1 = rect

    def beside(q: Point) -> bool:
        return abs(q[1] - my) <= _CALLOUT_LEVEL_EMS * s and \
            (0 <= bx0 - q[0] <= _CALLOUT_GAP_EMS * s or 0 <= q[0] - bx1 <= _CALLOUT_GAP_EMS * s)

    def inside(q: Point) -> bool:
        return x0 - _CALLOUT_IN_PT <= q[0] <= x1 + _CALLOUT_IN_PT and y0 - _CALLOUT_IN_PT <= q[1] <= y1 + _CALLOUT_IN_PT
    return any((beside(a) and inside(b)) or (beside(b) and inside(a)) for a, b in page.graph_facts.leaders)


class _TitleSearch:
    """What the search for a graph's title keeps: the plot, the page's
    texts and what is worked out from them once (running headers, texts by
    baseline, the box drawn round the chart, the other graphs), and two
    lists made only when a candidate needs them."""

    __slots__ = ("bars", "by_base", "by_foot", "by_middle", "frame", "h", "headers", "lead", "levels", "others", "page", "page_lines", "rect", "symbols",
                 "texts", "tops", "w", "x0", "x1", "y0", "y1")

    def __init__(self, rect: Box, texts: list[Text], symbols: list[Symbol], page: Page) -> None:
        self.rect, self.texts, self.symbols, self.page = rect, texts, symbols, page
        self.x0, self.y0, self.x1, self.y1 = rect
        self.w, self.h = self.x1 - self.x0, self.y1 - self.y0
        self.headers = _running_headers(texts, page.graph_facts.graph_rects)
        # (made once for the page's texts, not for each of its graphs)
        self.by_base = page.index.get("titles' baselines", texts, lambda: _baselines(texts))      # (for _line_span)
        self.by_middle = page.index.get("titles' middles", texts, lambda: SortedIndex(texts, key=lambda t: t.center[1]))
        self.by_foot = page.index.get("titles' feet", texts, lambda: SortedIndex(texts, key=lambda t: t.bbox[1]))
        self.bars = page.index.get("titles' bars", symbols, lambda: [s for s in symbols if s.shape == "bar"])
        self.lead = page.index.get("titles' largest lead", texts, lambda: _LEAD_LEVEL_EMS * max((t.size for t in texts), default=0.0))
        lines = page.axis_facts.all_lines[0]
        self.levels = page.index.get("titles' level lines", lines, lambda: SortedIndex(lines, key=lambda ln: ln.pos))
        self.frame = page.graph_facts.chart_frames.get(tuple(rect))
        self.others = [r for r in page.graph_facts.graph_rects if r != rect]
        self.tops: list[float] | None = None              # (_bar_tops, when a candidate needs them)
        self.page_lines: list[PageLine] | None = None     # (text_lines, likewise)


class _Candidate(NamedTuple):
    """A candidate title: its key (the least wins), text, size and item, the
    words before it on its line, and their items."""
    key: tuple[float, float]
    text: str
    size: float
    item: Text
    lead: str
    words: list[Text]


resolve_named_tuple(_Candidate, globals())


def _find_title(rect: Box, texts: list[Text], symbols: list[Symbol], *, page: Page,
                used: list[Text] | None = None) -> tuple[str, float]:
    """Text centred above a plot, alone on its line (so legend headings such
    as "Post-TOF  [key] FALSE [key] TRUE" are not mistaken for titles), and
    not a running header of the page.  `used`, if given, gets the texts the
    title is made of (devtools/roles.py).  The best candidate above
    (_title_candidate: biggest font first, then closest), completed by
    _complete_title; else a sub-caption below (_caption_below).  (Split
    from one function of 311 lines, 2026-12-20.)"""
    if used is None:
        used = []
    ts = _TitleSearch(rect, texts, symbols, page)
    best: _Candidate | None = None
    cands: list[_Candidate] = []
    for t in texts:
        cand = _title_candidate(ts, t)
        if cand is not None:
            cands.append(cand)
            if best is None or cand.key < best.key:
                best = cand
    # (a smaller line nearer the plot, one of a row of panel titles - its
    # baseline shared by a line of its size over another plot - is the
    # panel's title, the larger line above it the row's heading: interaction-
    # structure-constrains-emergence-conventions-004's "Accuracy" over
    # "Experiment 2", the middle of three panels titled Experiment 1 to 3)
    if best is not None and _row_heading(ts, best.item):
        # (or on the heading's own line, set over it: pdf-stress seed 20's
        # a62db89230d2, "Group 2" across "Experiment 2")
        level = _HEADING_LEVEL_EMS * best.item.size
        nearer = [c for c in cands if c.key[1] < best.key[1] + level and c.size < best.size and _row_of_titles(ts, c.item)]
        if nearer:
            best = min(nearer, key=lambda c: c.key[1])
    if best:
        return _complete_title(ts, best, used)
    return _caption_below(ts, used)


_HEADING_LEVEL_EMS = 0.1     # a panel's title under its row's heading or on its line, up to 0.1 of its size over it (pdf-stress seed 20, a62db89230d2: 0.04)
_ROW_TITLE_LEVEL_EMS = 0.3   # a row's panel titles: baselines within 0.3 of their size (interaction-structure-...-004: 0.0)
_ROW_TITLE_SIZE_FRAC = 0.05  # of one size within 5%
_ROW_TITLE_LEFT_EMS = 3.0    # starting up to 3 of its sizes left of the plot (2304.10304v3-007: 2.8)
_ROW_TITLE_WIDTH_FRAC = 0.5  # a full title, half the plot wide or more, not a panel letter (1.1)
_ROW_TOP_PT = 2.0            # a row of plots: tops level within 2 pt (interaction-structure-...-004: 0.0)
_ROW_PLOTS_MIN = 3           # three plots or more
_ROW_CENTRED_FRAC = 0.05     # a row's heading centred over it within 5% of its width (0.002)


def _row_heading(ts: _TitleSearch, t: Text) -> bool:
    """Is t centred over a row of three plots or more, the plot among
    them: the row's heading (interaction-structure-...-004's "Accuracy"
    over Experiment 1 to 3)?"""
    top = ts.rect[3]
    row = [r for r in ts.page.graph_facts.graph_rects if abs(r[3] - top) <= _ROW_TOP_PT]
    if len(row) < _ROW_PLOTS_MIN:
        return False
    lo, hi = min(r[0] for r in row), max(r[2] for r in row)
    return abs(mid_x(t.bbox) - (lo + hi) / 2) <= _ROW_CENTRED_FRAC * (hi - lo)


def _row_of_titles(ts: _TitleSearch, t: Text) -> bool:
    """Does a line of t's size stand on t's baseline, centred over another
    plot (a row of panel titles)?"""
    s = t.size
    for o in ts.texts:
        if o is t or abs(o.p0[1] - t.p0[1]) > _ROW_TITLE_LEVEL_EMS * s or \
                abs(o.size - s) > _ROW_TITLE_SIZE_FRAC * s or not o.text.strip():
            continue
        c = mid_x(o.bbox)
        if any(r[0] <= c <= r[2] and r != tuple(ts.rect) for r in ts.page.graph_facts.graph_rects):
            return True
    return False


_AXIS_ABOVE_EMS = 8.0     # the plot over it, its foot within 8 of the words' size (turned labels between: pdf-stress seed 13, 6ee5deb8ffbd: 0.7)
_AXIS_CENTRED_FRAC = 0.02  # the words on the middle of both plots within 2% of their width (0.001)


def _names_axis_above(ts: _TitleSearch, t: Text, txt: str) -> bool:
    """Is text t, over the plot, the x description of the plot above: on
    the middle of both, and the same words, as big, on the middle under
    this plot too (matplotlib's shared scales with "Time (s)" under every
    panel: pdf-stress seed 13's 6ee5deb8ffbd)?"""
    s, mid = t.size, mid_x(t.bbox)
    near = _AXIS_CENTRED_FRAC * ts.w
    if t.rotated or abs(mid - (ts.x0 + ts.x1) / 2) > near or not any(
            0 <= r[1] - t.bbox[3] <= _AXIS_ABOVE_EMS * s and abs((r[0] + r[2]) / 2 - mid) <= near for r in ts.others):
        return False
    # (the same words over the top plot of the column too: titles come round
    # again - EAST_2017_paper_4-006's rows, "The 1st month" over each first)
    top = max(r[3] for r in ts.others if abs((r[0] + r[2]) / 2 - mid) <= near)
    if any(u.text.strip() == txt and u.bbox[1] >= top - 1.0 and abs(mid_x(u.bbox) - mid) <= near for u in ts.texts):
        return False
    return any(u is not t and u.text.strip() == txt and not u.rotated and abs(u.size - s) <= _SIZE_SAME * s and
               0 < ts.y0 - u.bbox[3] <= _AXIS_ABOVE_EMS * s and abs(mid_x(u.bbox) - mid) <= near for u in ts.texts)


def _title_candidate(ts: _TitleSearch, t: Text) -> _Candidate | None:
    """Text t as a candidate title of the plot, or None."""
    # (further inside the plot, or under its top, than any title stands:
    # _title_gap's last test, first for the many words below)
    if t.bbox[1] - ts.y1 < -max(_TITLE_INSIDE_EMS, _TITLE_ABOVE_EMS) * t.size:
        return None
    txt = t.text.strip()
    if _no_title_word(ts, t, txt):
        return None
    gap = _title_gap(ts, t, txt)
    if gap is None:
        return None
    if _names_axis_above(ts, t, txt):
        return None
    if _continues_caption(t, ts.texts):
        return None             # a later line of the caption of a graph above
    s = t.size
    if _crowded_title(ts, t, s):
        return None
    span = _line_span(t, ts.by_base, ts.x0 - _TITLE_WIDTH_FRAC * ts.w, ts.x1 + _TITLE_WIDTH_FRAC * ts.w, ts.others)
    if _callout(t, span, ts.rect, ts.page):
        return None
    if ts.page_lines is None:
        ts.page_lines = text_lines(ts.texts)
    # (lines of a centred title differ little in width: "tractors in", "use
    # per ha", "arable land" within their little plot -
    # technology-and-development-exploration-data-034)
    if not (ts.h <= _LITTLE_PLOT_PT and span[1] - span[0] <= _NARROW_TITLE_FRAC * ts.w and abs((span[0] + span[1]) / 2 - (ts.x0 + ts.x1) / 2) <= _TITLE_CENTRED_FRAC * ts.w) and \
            in_paragraph(t, span, ts.page_lines):
        return None
    words = _words_before(ts, t, s)
    # (the end of a sentence begun over another plot: ISSRE21-006's note
    # under a table, "... significance level", "α = 0.05.")
    if _sentence_end(ts, t, words, s):
        return None
    lead = " ".join(o.text.strip() for o in reversed(words))
    if lead and _CAPTION_RE.match(lead + " " + txt):
        return None
    return _Candidate((-round(s, 1), gap), txt, s, t, lead, words)      # (biggest font first, then closest)


PART_LETTER_RE = re.compile(r"\(?[A-Za-z][.)]$")   # "A.", "b)"


_FRAME_OUT_EMS = 0.3       # 2507.19457v2-030: a title out of its chart's ground by up to 0.3 of its size (0.14)
_FRAME_OVER_EMS = 1.6      # I4R-DP107-120: a line over a chart's frame, its foot within 1.6 of its size over it (0.79)
_FRAME_CENTRED_FRAC = 0.05  # centred on the frame within 5% of its width (0.002)


def _over_frame_row(ts: _TitleSearch, t: Text) -> bool:
    """Is t one of a row of names set over charts' frames: centred just
    over this chart's, and over every other chart's in the row, two or
    more, a line of its size on its baseline, all different (I4R-DP107-120:
    "Robustness Checks", "Replications" ... set by the document over four
    Stata charts, each a picture with a white border)?"""
    if ts.frame is None:
        return False
    s = t.size
    frames = {f for f in ts.page.graph_facts.chart_frames.values() if abs(f[3] - ts.frame[3]) <= _ROW_TOP_PT}
    row: list[str] = []
    for f in frames:
        if not 0 <= t.bbox[1] - f[3] <= _FRAME_OVER_EMS * s:
            return False
        over = [o.text.strip() for _n, o in ts.by_base.between(t.p0[1] - _ROW_TITLE_LEVEL_EMS * s, t.p0[1] + _ROW_TITLE_LEVEL_EMS * s)
                if o.text.strip() and not o.rotated and abs(o.size - s) <= _ROW_TITLE_SIZE_FRAC * s and
                abs(mid_x(o.bbox) - mid_x(f)) <= _FRAME_CENTRED_FRAC * (f[2] - f[0])]
        if len(over) != 1:
            return False
        row += over
    return len(row) > 1 and len(set(row)) == len(row) and t.text.strip() in row and \
        abs(mid_x(t.bbox) - mid_x(ts.frame)) <= _FRAME_CENTRED_FRAC * (ts.frame[2] - ts.frame[0])


_OVER_MIDDLE_EMS = 1.0    # ab-testing-p-hacking-057: within a size over its plot (0.5)


def _over_middle(ts: _TitleSearch, t: Text) -> bool:
    """Does t stand just over the plot, on its middle?"""
    return 0 <= t.bbox[1] - ts.y1 <= _OVER_MIDDLE_EMS * t.size and \
        abs(mid_x(t.bbox) - (ts.x0 + ts.x1) / 2) <= _TITLE_CENTRED_FRAC * ts.w


def _no_title_word(ts: _TitleSearch, t: Text, txt: str) -> bool:
    """Is t no title of this plot whatever its place: no words, a number,
    turned, a running header, outside the chart's frame, in another graph,
    the axis title of the graph above, small print or a subscript?"""
    rect, page = ts.rect, ts.page
    # (a number with its unit in a strip over the plot names the panel:
    # cheyette2024limited-008's "50ms", "150ms", "450ms")
    # (or one of a row of titles: ab-testing-p-hacking-057's "2h" beside
    # "h/2" and "h", no two hours)
    named = any(ch.isalpha() for ch in txt) and (any(encloses(b, t.bbox, 1) for b in page.graph_facts.strips) or
                                                 is_number(t) and not t.rotated and _row_of_titles(ts, t) and _over_middle(ts, t))
    if not txt or is_number(t) and not named or t.rotated or id(t) in ts.headers or (t.text, t.bbox) in page.text_facts.legend_words:
        return True
    # (one of several letters along the plot's top, each marking a part of
    # it: 2309.04414v1-003's "A." to "D." over plot E's braces)
    if PART_LETTER_RE.match(txt) and any(
            o is not t and PART_LETTER_RE.match(o.text.strip()) and abs(o.center[1] - t.center[1]) <= t.size and
            rect[0] <= o.center[0] <= rect[2] and rect[0] <= t.center[0] <= rect[2] for o in ts.texts):
        return True
    if not any(ch.isalnum() for ch in txt):
        return True                   # (stars of significance over bars: boxer 3's "***")
    if ts.frame and not encloses(ts.frame, t.bbox, max(1.0, _FRAME_OUT_EMS * t.size)) and not _over_frame_row(ts, t):
        return True                   # outside the box drawn round the chart
    # (in another graph's plot: that graph's words - w11093-031's
    # stacked bands, each band's name inside it, over the band below;
    # but an inset's title lies in the plot holding the inset)
    if any(r != tuple(rect) and encloses(r, t.bbox, 0) and not encloses(r, rect)
           for r in page.graph_facts.graph_rects):
        return True
    if _axis_title_above(ts, t) or _under_axis_line(ts, t):
        return True                   # the axis title of the graph above ("Hours")
    if t.size < _TITLE_LABEL_SIZE * page.graph_facts.label_size and not (
            t.size >= _STRIP_LABEL_SIZE * page.graph_facts.label_size and
            abs(mid_x(t.bbox) - (rect[0] + rect[2]) / 2) <= _STRIP_CENTRED_FRAC * (rect[2] - rect[0]) and _row_of_titles(ts, t)):
        return True             # sub/superscripts and small print are no titles
    return any(o.size > 1.15 * t.size and not o.rotated and
               0 <= t.bbox[0] - o.bbox[2] < _LEAD_EMS * o.size and
               abs(o.center[1] - t.center[1]) < _LEAD_LEVEL_EMS * o.size
               for o in ts.by_middle.between(t.center[1] - ts.lead, t.center[1] + ts.lead))
    # (the last: a subscript, e.g. the "DS" of "V_DS")


_UNDER_LINE_EMS = 1.0    # an axis line within a font size over its title (song2025rigorous-004's "Time": 0.35)
_UNDER_LINE_WIDTHS = 3.0  # three times as long as the words or more (6.6)
_UNDER_LINE_CENTRED = 0.1  # the words on its middle within 10% of its length (0.00)


def _under_axis_line(ts: _TitleSearch, t: Text) -> bool:
    """Do the words stand just under a level line, centred on it, three
    times nearer it than this plot below: the x title of a drawn chart with
    no scale, no graph here (song2025rigorous-004's "Time" under panel d,
    over the log-log plot of panel f)?"""
    x0, _y0, x1, y1 = t.bbox
    mid, em, gap = (x0 + x1) / 2, t.size, t.bbox[1] - ts.rect[3]
    return gap > 0 and any(
        _ABOVE_NEAR_RATIO * (p - y1) <= gap and
        hi - lo >= _UNDER_LINE_WIDTHS * (x1 - x0) and abs((lo + hi) / 2 - mid) <= _UNDER_LINE_CENTRED * (hi - lo)
        for lo, hi, p in ts.levels.between(y1, y1 + _UNDER_LINE_EMS * em))


_TOP_COLUMN_MIN = 3        # three plots or more one over another (2511.00915v2-004: 3)
_TOP_ROW_MIN = 2         # titles over two plots of the top row or more (6)
_TOP_ROW_GAP_PT = 1.0    # as far over them as t over its plot, within 1 pt (0.3)


_ROW_FOOT_PT = 1.0       # plots of one row: feet level within 1 pt (cellBiologyByTheNumbersJuly2015-255: 0.55)
_ROW_HEIGHT_FRAC = 0.1   # and heights within 10% (7%: 39.7 and 42.4 pt)
_ROW_MIN = 3             # three or more


def _row_top(ts: _TitleSearch) -> float:
    """The top of the plot's row: of three plots or more on one foot and
    about as high, the highest (a box that ends at its top tick, "90",
    beside others drawn up to their frames: cellBiologyByTheNumbers-
    July2015-255's "green leaves")."""
    row = [r for r in ts.page.graph_facts.graph_rects if abs(r[1] - ts.rect[1]) <= _ROW_FOOT_PT and
           abs((r[3] - r[1]) - ts.h) <= _ROW_HEIGHT_FRAC * ts.h]
    return max([ts.rect[3]] + [r[3] for r in row]) if len(row) >= _ROW_MIN else ts.rect[3]


_NAME_NUMBER_RE = re.compile(r"\s*\d+$")   # the number ending a name ("Project P1")


def _scripted(t: Text, texts: list[Text]) -> str:
    """A text with the subscript right after it (ArianeWuerbach-Phd-219's
    titles: a rho each, a small 1 to 19 after it)."""
    return t.text.strip() + "".join(
        o.text.strip() for o in texts if o.size < _SUB_SIZE * t.size and -_SUB_BACK_EMS * t.size <= o.bbox[0] - t.bbox[2] < _SUB_GAP_EMS * t.size and
        abs(o.center[1] - t.center[1]) < _SUB_LEVEL_EMS * t.size)


def _titled_as_top_row(ts: _TitleSearch, t: Text) -> bool:
    """Does t stand over its plot as the titles of the plots with none
    above them stand over theirs: centred, as large, as far?  Then it is a
    title too, however near the x labels of the plot above it (cellBiology-
    ByTheNumbersJuly2015-255's lower row, "cyanobacteria" 11.4 pt over its
    plot and 8 under the labels above, "prokaryotes" 11.6 over its own)."""
    rects = ts.page.graph_facts.graph_rects
    size = t.size

    # (numbered as they are, it may stand further off centre and at another
    # height, each plot ending at its own top grid line: 1-s2.0-
    # S1877050923012188-main-002's "Project P1" 1.9 pt over its plot,
    # "Project P3" 5.0 over its, "Project P5" 8% of the width off centre)
    words = _NAME_NUMBER_RE.sub("", t.text.strip())
    numbered = words not in ("", t.text.strip()) and any(
        o is not t and o.text.strip() != t.text.strip() and _NAME_NUMBER_RE.sub("", o.text.strip()) == words for o in ts.texts)
    off = _TITLE_WIDTH_FRAC if numbered else _TITLE_CENTRED_FRAC

    def gap_over(o: Text, r: Sequence[float]) -> float | None:
        mid = (o.bbox[0] + o.bbox[2]) / 2
        if o.rotated or o.value is not None or abs(mid - (r[0] + r[2]) / 2) > off * (r[2] - r[0]):
            return None
        return o.bbox[1] - r[3]
    own = gap_over(t, (*ts.rect[:3], _row_top(ts)))
    if own is None or not 0 <= own <= _TITLE_REACH_EMS * size:
        return False

    def alike(r: Sequence[float]) -> bool:
        return any(abs(o.size - size) <= 0.05 * size and o is not t and
                   (gap := gap_over(o, r)) is not None and _scripted(o, ts.texts) != _scripted(t, ts.texts) and (
                       abs(gap - own) <= _TOP_ROW_GAP_PT if not numbered else
                       _NAME_NUMBER_RE.sub("", o.text.strip()) == words and 0 <= gap <= _TITLE_REACH_EMS * size) for o in ts.texts)
    # (or as the title of the highest of three plots or more in its own
    # column stands over that: 2511.00915v2-004's Fig. 3)
    column = [r for r in rects if abs(r[0] - ts.rect[0]) <= _TOP_ROW_GAP_PT and abs(r[2] - ts.rect[2]) <= _TOP_ROW_GAP_PT and
              abs((r[3] - r[1]) - ts.h) <= _TOP_ROW_GAP_PT]
    if len(column) >= _TOP_COLUMN_MIN and (first := max(column, key=lambda r: r[3])) != ts.rect and alike(first):
        return True
    top = [r for r in rects if r != ts.rect and r[1] > ts.rect[3] and
           not any(q[1] >= r[3] and min(q[2], r[2]) > max(q[0], r[0]) for q in rects)]
    return sum(1 for r in top if alike(r)) >= _TOP_ROW_MIN


def _axis_title_above(ts: _TitleSearch, t: Text) -> bool:
    """Is t the axis title of the graph above, in the zone under its x
    labels?  (Zones are told apart by their graph, not by their width: the
    "x" under the upper of two same-width panels of ESEUR-intro page 16 was
    the lower panel's title.)"""
    rect, page, texts = ts.rect, ts.page, ts.texts
    cx = (t.bbox[0] + t.bbox[2]) / 2

    def under(o: Text, zb: float) -> bool:
        # a line between the labels above and t (that graph's own axis
        # title: "# of duplicate files" over "Python",
        # Maj-Petr_PhD-077)
        return o is not t and bool(o.text.strip()) and not o.rotated and \
            o.bbox[0] < t.bbox[2] and t.bbox[0] < o.bbox[2] and \
            t.bbox[3] <= o.bbox[1] + _ZONE_SLACK_PT and o.bbox[3] <= zb + _ZONE_EMS * t.size
    # (text inside this graph's box is not the axis title of the
    # graph above: 2020.01.30.927558.full-030's "E5" ... "E8")
    # (nor is the name in a facet strip on this graph's top, cut off
    # its box: 2510.06844v1-028's lower grid, "PostgreSQL" ... "Wine"
    # just under the upper grid's x labels)
    return t.bbox[1] >= rect[3] - _AXIS_TITLE_EMS * t.size and not any(
           abs(b[1] - rect[3]) <= 1.0 and b[0] <= cx <= b[2] and b[1] <= t.center[1] <= b[3]
           for b in page.graph_facts.strips) and not _titled_as_top_row(ts, t) and any(zx0 <= cx <= zx1 and zx1 - zx0 > 0 and
           -0.2 * t.size <= zb - t.bbox[3] <= 2.5 * t.size and
           zr != tuple(rect) and not any(under(o, zb) for o in texts) and
           # (close on this plot's top and well under the labels above:
           # 2512.09742v1-059's "P(speaker is Clinton)", 0.37 of its size
           # over its plot and 2.05 under the upper panel's names, is
           # this graph's title - not 2401.16279-023's "Year", 0.67
           # under its labels, nor EAST_2017_paper_4-006's, 1.3)
           not ((0 <= t.bbox[1] - rect[3] <= _OWN_TITLE_ON_EMS * t.size or
                 # (or flush with its plot's left side, within a font
                 # size over it: ggplot2's left-aligned titles -
                 # ab-testing-p-hacking-029's "h=0.01", 0.52 over)
                 abs(t.bbox[0] - rect[0]) <= _FLUSH_LEFT_PT and
                 0 <= t.bbox[1] - rect[3] <= _FLUSH_TITLE_ON_EMS * t.size) and
                zb - t.bbox[3] >= _OWN_TITLE_UNDER_EMS * t.size) and
           # (nor when the graph above has its x description at its axis's
           # end: 2001.10488v4-210's "n" - the lower panels' titles are
           # their own)
           # (other than this text: ESEUR-intro page 16's "x", under the
           # upper panel's right end, is that panel's axis title)
           # (unless t is three times nearer those labels than this
           # plot: the user's ReliabilityCompSystems-Networks-447, "t" at
           # each x axis's end and "Operating time, h" 4.5 pt under the
           # labels, 16 over the next panel; 2001.10488v4-210's titles
           # stand 4.5 and 9.9 pt off)
           (not any(o is not t for o in line_end_texts(level=True, pos=zr[1], hi=zr[2], texts=texts)) or
            _ABOVE_NEAR_RATIO * (zb - t.bbox[3]) <= t.bbox[1] - rect[3])
           for zx0, zx1, zb, zr in page.graph_facts.xlabel_zones)


_ABOVE_NEAR_RATIO = 3.0   # (an axis title three times nearer the labels above than the plot below)




_SUB_CAPTION_RE = re.compile(SUBFIG_LABEL + r"\s*\S")
_SUB_UNDER_EMS = 6.0   # under the plot, past its x labels and title, within 6 sizes (s10664-023-10339-2-027: 2.7)


def _title_reach(h: float, size: float, many: bool) -> float:
    """How far over a plot h high its title may stand: 0.35 of its height,
    3.5 of the title's sizes in a little plot under a title of `many`
    lines, 4 at most."""
    least = _TITLE_REACH_LEAST_EMS * size if many and h <= _LOW_PLOT_PT else 0.0
    return min(max(_TITLE_REACH_FRAC * h, least), _TITLE_REACH_EMS * size)


_ALIKE_GAP_PT = 0.2       # Stated Preference Methods Using R-189: as far over each low plot within 0.2 pt (0.0)
_ALIKE_PLOTS_MIN = 2      # over two other plots or more (6)


def _over_plots_alike(ts: _TitleSearch, t: Text) -> bool:
    """Does t stand centred over this low plot as other words of its size
    stand over two other plots or more, as far above each, no two the same
    (Stated Preference Methods Using R-189: "Apple", "Orange" ... "Pear",
    10.7 pt over seven bar plots 12 pt high)?  Not one description
    repeated under the plots of the row above."""
    if ts.h > _LOW_PLOT_PT:
        return False
    s, gap = t.size, t.bbox[1] - ts.y1
    # (nor past a plot between: 3650212.3652114-010's second row)
    if abs(mid_x(t.bbox) - (ts.x0 + ts.x1) / 2) > _TITLE_CENTRED_FRAC * ts.w or any(
            r[0] <= mid_x(t.bbox) <= r[2] and ts.y1 <= mid_y(r) <= t.bbox[1] for r in ts.others):
        return False
    names = [t.text.strip()]
    for r in ts.others:
        names += [o.text.strip() for o in ts.by_foot.between(r[3] + gap - _ALIKE_GAP_PT, r[3] + gap + _ALIKE_GAP_PT)
                  if not o.rotated and o.text.strip() and abs(o.size - s) <= _TITLE_SIZE_SAME * s and
                  abs(mid_x(o.bbox) - (r[0] + r[2]) / 2) <= _TITLE_CENTRED_FRAC * (r[2] - r[0])]
    return len(names) > _ALIKE_PLOTS_MIN and len(set(names)) == len(names)


def _below_gap(o: Text, page: Page) -> float:
    """How far a text stands over the nearest plot under it."""
    return min((o.bbox[1] - r[3] for r in page.graph_facts.graph_rects
                if r[3] <= o.bbox[1] and r[0] <= (o.bbox[0] + o.bbox[2]) / 2 <= r[2]), default=math.inf)


def _above_gap(o: Text, page: Page) -> float:
    """How far a text stands under the nearest plot over it."""
    return min((r[1] - o.bbox[3] for r in page.graph_facts.graph_rects
                if o.bbox[3] <= r[1] and r[0] <= (o.bbox[0] + o.bbox[2]) / 2 <= r[2]), default=math.inf)


_HEADED_MIN = 4        # AER-2022-0522_app-094: four lettered lines or more, each over a plot (6)


@once_a_page
def _lettered_lines(texts: list[Text]) -> list[Text]:
    """The page's lines that begin with a letter in brackets."""
    return [t for t in texts if not t.rotated and _SUB_CAPTION_RE.match(t.text.strip())]


def _headed_by_captions(texts: list[Text], page: Page) -> bool:
    """Do the page's lettered lines ("(a) Software per Unit of Labor") each
    stand over a plot, the first row of them with no plot above, and none
    under the lowest plots?  They are titles, set over their plots."""
    rects = page.graph_facts.graph_rects
    first = 0
    lines = _lettered_lines(texts)
    if len(lines) < _HEADED_MIN or len(lines) != len(rects):
        return False
    for t in lines:
        column = [r for r in rects if r[0] <= mid_x(t.bbox) <= r[2]]
        if not any(r[3] <= t.bbox[1] for r in column):
            return False
        first += not any(r[1] >= t.bbox[3] for r in column)
    return first > 0


def _own_title_gap(ts: _TitleSearch, t: Text, txt: str, gap: Pt, row: bool) -> float | None:
    """The title's gap, unless the words are a sub-caption of the graph above."""
    texts, rect, x0, y0, x1, y1 = ts.texts, ts.rect, ts.x0, ts.y0, ts.x1, ts.y1
    bx0, by0, bx1, by1 = t.bbox
    letter = bool(_LETTER_ONLY_RE.match(txt))
    if _SUB_CAPTION_RE.match(txt) and _headed_by_captions(texts, ts.page):
        return gap

    def above(r: Box) -> float:
        under = [o.bbox[1] for o in texts if letter and o is not t and o.text.strip() and by1 <= o.bbox[1] and
                 o.bbox[3] <= r[1] and o.bbox[0] < bx1 and o.bbox[2] > bx0]
        return min([r[1]] + under) - by1
    if _CAPTION_RE.match(txt) and not row and any(
            r != rect and r[1] >= by1 and r[1] - by1 < _NEXT_GRAPH_FRAC * (r[3] - r[1]) and
            not (0 <= gap <= t.size and _NEXT_GRAPH_GAPS * gap <= above(r)) and
            min(r[2], x1) - max(r[0], x0) > 0 for r in ts.page.graph_facts.graph_rects):
        return None             # sub-captions go below: this is the graph above's
    # (nor a panel letter over the plot when another stands under it, the
    # plot's own: the user's jrsssc_66_5_893 page 20, "(a)" under the 3-D
    # surface over panel (c), "(c)" under it, past its x labels)
    if _LETTER_ONLY_RE.match(txt) and any(
            o is not t and _LETTER_ONLY_RE.match(o.text.strip()) and o.bbox[3] <= y0 and
            y0 - o.bbox[3] <= _LETTER_UNDER_EMS * o.size and o.bbox[0] < x1 and o.bbox[2] > x0
            for o in texts):
        return None
    # (nor a lettered sub-caption with words when the plot has its own under
    # it, and another plot stands over this one: s10664-023-10339-2-027's
    # "(a) Characteristic-1" under its panel, over "(d)"'s)
    if _SUB_CAPTION_RE.match(txt) and any(
            r != rect and r[1] >= by1 and r[0] <= (bx0 + bx1) / 2 <= r[2] for r in ts.page.graph_facts.graph_rects) and any(
            o is not t and _SUB_CAPTION_RE.match(o.text.strip()) and o.bbox[3] <= y0 and
            y0 - o.bbox[3] <= _SUB_UNDER_EMS * o.size and x0 <= (o.bbox[0] + o.bbox[2]) / 2 <= x1 and
            y0 - o.bbox[3] < _below_gap(o, ts.page) for o in texts):
        return None
    # (nor words over a sub-caption that stands between them and the plot:
    # the user's ReliabilityCompSystems-Networks-447, "Operating time, h"
    # over "(c)", both the panel above's; a letter alone - not 2609.37725v1-
    # 026's "CLM" over "(a) BrowseComp-Plus Performance ...")
    if gap > 0 and not _CAPTION_RE.match(txt) and any(
            o is not t and _LETTER_ONLY_RE.match(o.text.strip()) and o.bbox[3] <= by0 and o.bbox[3] >= y1 and
            o.bbox[0] < bx1 and o.bbox[2] > bx0 for o in texts):
        return None
    return gap


@once_a_page
def _by_words(texts: list[Text]) -> dict[str, list[Text]]:
    """The page's texts by their words."""
    out: dict[str, list[Text]] = {}
    for t in texts:
        out.setdefault(t.text.strip(), []).append(t)
    return out


def _title_gap(ts: _TitleSearch, t: Text, txt: str) -> float | None:
    """t's gap over the plot (or over the tallest bar past its top), when it
    stands as a title does - over the plot, centred or flush left, or just
    inside its top - and is no sub-caption of the graph above; else None."""
    x0, y0, x1, y1, w, h = ts.x0, ts.y0, ts.x1, ts.y1, ts.w, ts.h
    texts, rect = ts.texts, ts.rect
    bx0, by0, bx1, by1 = t.bbox
    gap = by0 - y1
    # (nor words inside another graph's plot: a legend there - 3650212.
    # 3652114-010's "Doop" in the panel over the one it would title)
    # (an inset's title stands inside the plot holding the inset: that
    # plot is no other graph's here - log-inset)
    if any(r != rect and r[0] <= bx0 and bx1 <= r[2] and r[1] <= by0 and by1 <= r[3] and
           not (r[0] <= x0 and x1 <= r[2] and r[1] <= y0 and y1 <= r[3])
           for r in ts.page.graph_facts.graph_rects):
        return None
    # (nor the words that stand under the plot too, its x axis's title:
    # the title of the panel above - pdf-stress seed 20, 7a3930907874's
    # matplotlib 3 x 3 grid, "Time (s)" under each panel, nearer the one
    # above than the one below, which it titled)
    # (those words under this plot nearer it than any plot under them:
    # else they are that plot's title, a row of panels titled alike -
    # interaction-structure-constrains-emergence-conventions-004's
    # "Experiment 1" ...)
    # (and itself nearer the plot above it than this one: under that plot
    # as its x title is - 2609.01527v1-004's "IPC" over two charts, an
    # axis title above each, stays the title)
    over_gap = min((r[1] - by1 for r in ts.page.graph_facts.graph_rects
                    if r != rect and r[1] >= by1 and r[0] <= (bx0 + bx1) / 2 <= r[2]), default=math.inf)
    if over_gap < gap and any(o is not t and o.bbox[3] <= y0 and
           y0 - o.bbox[3] <= _OWN_AXIS_TITLE_EMS * o.size and
           x0 <= (o.bbox[0] + o.bbox[2]) / 2 <= x1 and y0 - o.bbox[3] < _below_gap(o, ts.page) for o in _by_words(texts).get(txt, ())):
        return None
    # (bars rising past the plot's top tick: from the tallest, below
    # the title - boxer 16, R's barplot of months up to 60 on a scale
    # labelled to 50)
    if gap > _TITLE_REACH_EMS * t.size and ts.tops is None:
        ts.tops = _bar_tops(rect, ts.page)
    reach = _title_reach(h, t.size, _line_among_words(t, ts.by_foot, t.size) or _over_plots_alike(ts, t))
    if gap > reach:
        gap = by0 - min(_row_top(ts), max(by0, y1))
    over = [v for v in ts.tops or () if v <= by0]
    if over and gap > _TITLE_REACH_EMS * t.size:
        gap = by0 - max(over)
    # (centred as the whole line it is a word of, words a word space
    # apart: 2020.01.30.927558.full-012's "C1: naive" and
    # "participants, high effort", "Step" and "width", set as separate
    # pieces, each off centre alone)
    mid = _line_centre(t, ts.by_base, x0 - _TITLE_WIDTH_FRAC * w, x1 + _TITLE_WIDTH_FRAC * w, ts.others)
    # centred over the plot, or starting at its left edge (within a
    # tenth of its width: VaskeBeaman2006-Lessonslearned-003's
    # left-aligned "Figure 1e. ..." titles), and not past its right edge
    # (a figure label only: "(GB/s = ...)" set at the left of
    # Memory_systems_cacheDRAMdisk-051's PERL chart is a note)
    # (or a panel letter: 2411.16433v1-050's "B." of "B. Lexical
    # Overlap (§7.1.2)" set flush left over its panel)
    left = abs(bx0 - x0) <= _TITLE_WIDTH_FRAC * w and bx1 <= x1 + _TITLE_WIDTH_FRAC * w and \
        bool(FIGURE_RE.match(txt) or _PANEL_LETTER_RE.match(txt))
    # (or any line starting flush with the plot's left side and ending
    # within it: ggplot2's titles, left-aligned by default - ab-testing-
    # p-hacking-029's "h=0.005", "p -value: 0.83")
    # (alone on its line across the plot: a legend's heading has its
    # entries beside it - 3368089.3417046-009's "Response")
    if not left and abs(bx0 - x0) <= _FLUSH_LEFT_PT:
        lo_l, hi_l = _line_span(t, ts.by_base, x0 - _TITLE_WIDTH_FRAC * w, x1 + _TITLE_WIDTH_FRAC * w)
        # (and nothing between it and the plot: 3368089.3417046-009's
        # "Response" heads a row of legend entries over the plot)
        left = abs(lo_l - x0) <= _FLUSH_LEFT_PT and hi_l <= x1 and not any(
            o is not t and o.text.strip() and (
                abs(o.p0[1] - t.p0[1]) < _LEVEL_EMS * t.size and
                hi_l + _TITLE_ALONE_EMS * t.size < o.bbox[0] <= x1 + _TITLE_WIDTH_FRAC * w and
                # (not the next plot's title, flush with its own side: tiny
                # panels 2 pt apart - pdf-stress seed 20's 2526b176bddc)
                not (o.bbox[0] > x1 and any(abs(o.bbox[0] - r[0]) <= _FLUSH_LEFT_PT and abs(r[3] - y1) <= _ROW_TOP_PT
                                            for r in ts.page.graph_facts.graph_rects)) or
                y1 <= o.bbox[1] and o.bbox[3] <= by0 and o.bbox[0] < x1 and o.bbox[2] > x0)
            for o in texts)
    # (a title's box may dip into the plot by its descent: the line
    # ends of 2020.01.30.927558.full-023's y axes reach 1.2 pt into
    # "IIAB")
    # (or by up to 1.2 text sizes when nothing plotted under it reaches
    # up to it: 2020.01.30.927558.full-030's "E1" ... "E8" inside the
    # top of their panels, over the bars)
    # (centred within 5% of the width: ThomasBockPhD-073's note
    # "Goodness of fit: ..." in the plot's top, 6% off, is no title)
    inside_top = -_TITLE_INSIDE_EMS * t.size <= gap < -_TITLE_ABOVE_EMS * t.size and \
        abs(mid - (x0 + x1) / 2) <= _TITLE_CENTRED_FRAC * w and not any(
        bx0 - _TITLE_MARKER_SIZES * sy.size <= sy.cx <= bx1 + _TITLE_MARKER_SIZES * sy.size and
        y0 <= sy.cy <= y1 and sy.cy >= by0 for sy in ts.symbols)
    # (or one of a row of panel titles set flush left with the y labels,
    # a little left of the plot, within a size of its top: 2304.10304v3-
    # 007's "(D) Model = S, Distance = 0.0201" ... under the top row)
    row = 0 <= gap <= t.size and x0 - _ROW_TITLE_LEFT_EMS * t.size <= bx0 <= x0 and \
        bx1 - bx0 >= _ROW_TITLE_WIDTH_FRAC * w and _row_of_titles(ts, t)
    if not (-_TITLE_ABOVE_EMS * t.size <= gap <= reach or inside_top) or \
            (abs(mid - (x0 + x1) / 2) > _TITLE_OFF_CENTRE_FRAC * w and not left and not row and not _on_chart_middle(ts, mid, gap, t.size)):
        return None
    # (unless it stands within a font size of this graph and at least
    # four times as far from the one above: VaskeBeaman2006-Lessons-
    # learned-003's "Figure 1c. Number of Anglers ..." titles, 2 pt over
    # their graphs and 25 pt under those above)
    # (as far from the graph above as from its lowest words over t: the
    # user's ReliabilityCompSystems-Networks-447's "(b)", 3.5 pt over the
    # panel below it and 6.5 pt under "Operating time, h", the x axis
    # title of the panel it names, 24 pt under that panel's plot; "(c)"
    # dips 4 pt into the top of the panel below: no gap, no title)
    # (for a panel letter alone: VaskeBeaman2006-Lessonslearned-003's
    # "Figure 1e. ..." titles stand under the x labels of the graphs above)
    return _own_title_gap(ts, t, txt, gap, row)


_CHART_CENTRED_FRAC = 0.02   # a title on the middle of its chart, the plot and its labels, within 2% of its width (2017-sqj-024: 0.005)


def _on_chart_middle(ts: _TitleSearch, mid: float, gap: float, size: float) -> bool:
    """Is a line over the plot on the middle of the plot and its labels
    together, as Excel sets a chart's title (the user's 2017-sqj-024, long
    names left of its bars)?"""
    b = ts.page.graph_facts.labelled.get(tuple(ts.rect))
    # (its own labels, not those a panel shares with the ones beside it:
    # pdf-stress seed 24's b444bd2fd4ae, "Experiment 2" over the third)
    return b is not None and gap >= -_TITLE_ABOVE_EMS * size and all(overlap_area(b, r) <= 0 for r in ts.others) and abs(mid - mid_x(b)) <= _CHART_CENTRED_FRAC * (b[2] - b[0])


def _crowded_title(ts: _TitleSearch, t: Text, s: float) -> bool:
    """Does t share its line with legend keys or key labels (legend
    headings do; titles stand alone)?"""
    rect, x0, x1, by_base = ts.rect, ts.x0, ts.x1, ts.by_base
    bx0, bx1 = t.bbox[0], t.bbox[2]

    def over_other_graph(o: Text) -> bool:
        # (centred over it, or over it and not over this graph at all:
        # the last word of chart A's title, "-0.07)", 17 pt before
        # chart B's "B." in 2411.16433v1-066)
        ob = o.bbox
        # (centred as the line it is a word of: dm-book-596's "= [1 0;
        # 0 1]", the last words of the left panel's title)
        lo, hi = _line_span(o, by_base, -math.inf, math.inf)
        cx = 0.5 * (lo + hi)
        return any(r != rect and (abs(o.center[0] - (r[0] + r[2]) / 2) < _OTHER_CENTRE_FRAC * (r[2] - r[0]) or
                                  abs(cx - (r[0] + r[2]) / 2) < _OTHER_CENTRE_FRAC * (r[2] - r[0]) or
                                  (r[0] <= ob[0] and ob[2] <= r[2] and (ob[2] <= x0 or ob[0] >= x1)))
                   and 0 <= ob[1] - r[3] <= _OTHER_ABOVE_EMS * o.size for r in ts.page.graph_facts.graph_rects)
    # (a neighbour less than half a size off is the next word of the
    # title: Word sets "Individual" and "results" apart,
    # 2020.01.30.927558.full-048)
    # (a turned word beside it is an axis title, no key label: -012's
    # turned "p" left of "C3: naive")
    # (a panel letter before it, a single letter in a bigger font, is
    # no neighbour: boxer 28's "h" before "Genomic distance")
    return any(
        o is not t and not o.rotated and o.size >= _CROWD_SIZE * s and abs(o.p0[1] - t.p0[1]) < _CROWD_LEVEL_EMS * s and
        _CROWD_GAP_EMS * s <= max(o.bbox[0] - bx1, bx0 - o.bbox[2]) < _CROWD_REACH_EMS * s and not over_other_graph(o)
        and not (o.bbox[2] <= bx0 and o.size > s and re.fullmatch(r"\(?[A-Za-z][.)]?", o.text.strip()))
        for o in ts.texts) or any(
        abs(sy.cy - t.center[1]) < s and abs(sy.idx - t.idx) <= _DRAWN_STEPS and
        0 <= max(sy.cx - bx1, bx0 - sy.cx) < _CROWD_REACH_EMS * s and sy.shape != "bar" and
        # (one that is seen: 21584_ProofOptimizer_Training_-007's point of
        # the next plot, clipped away, stood at the end of this one's title)
        ((c := sy.clip) is None or inside_rect(c, sy.cx, sy.cy)) and
        # (nor a point in the plot under its title: 2605.22535v1-018's
        # points near the top of three of its panels)
        not (t.bbox[1] >= rect[3] and inside_rect(rect, sy.cx, sy.cy))
        for sy in ts.symbols)       # (a bar's top beside a title inside the plot is no key: -030's E5)


_SHOW_GAP_EMS = 0.15  # and less than a word space apart (2507.19457v2-030: running into it; griffiths11a-030: 0.35)
_SHOW_WORDS = 3   # 2507.19457v2-030: a title of three words or more drawn in one go (11), its neighbours' titles running into it


def _of_another_show(t: Text, texts: Sequence[Text]) -> Callable[[Text], bool]:
    """A test for words drawn in another go than line t, where t's go holds
    three words of the line or more: two titles too wide for their plots,
    the end of one running on into the start of the next (2507.19457v2-030:
    three of 82 letters over plots 128 pt wide).  (Words a space or
    more apart may be one line in two pieces: griffiths11a-030.)"""
    mine = [o.bbox for o in texts if o.idx == t.idx and abs(o.p0[1] - t.p0[1]) < _LEVEL_EMS * t.size and not o.rotated and
            abs(o.size - t.size) <= _TITLE_SIZE_SAME * t.size]
    # (or whole in one piece)
    if len(mine) < _SHOW_WORDS and len(t.text.split()) < _SHOW_WORDS:
        return lambda _o: False
    x0, x1 = min([t.bbox[0], *(b[0] for b in mine)]), max([t.bbox[2], *(b[2] for b in mine)])
    return lambda o: o.idx != t.idx and max(o.bbox[0] - x1, x0 - o.bbox[2]) <= _SHOW_GAP_EMS * t.size


def _words_before(ts: _TitleSearch, t: Text, s: float) -> list[Text]:
    """The words before t on its line, each a word space before the next,
    nearest first.  (Words over the next panel are not on its line:
    histogram's "(s: 107.1 p: 0.00)" ends just before "f4"; but a word that
    follows others, a word space apart, on a line opening a sub-caption is
    part of that caption: broken-axes's "a) LLVM", ThomasBockPhD-073's
    "(a) QEMU (message-based, ...)", under the graphs above.)"""
    words, head = [t], t
    other = _of_another_show(t, ts.texts)
    while True:
        prev = [o for o in ts.texts if abs(o.p0[1] - t.p0[1]) < _LEVEL_EMS * s and
                0 <= head.bbox[0] - o.bbox[2] < _WORD_GAP_EMS * s and o not in words and not other(o) and
                (o.bbox[0] >= ts.x0 - _TITLE_WIDTH_FRAC * ts.w or not _over_others(o, ts.others, s))]
        if not prev:
            break
        head = max(prev, key=lambda o: o.bbox[2])
        words.append(head)
    return words[1:]


def _sentence_end(ts: _TitleSearch, t: Text, words: list[Text], s: float) -> bool:
    """Does t's line, words following t included, end with a full stop
    and go on from words not its own (over another plot), a word space
    before it?"""
    last: Text | None = t
    while last is not None and not last.text.rstrip().endswith("."):
        end = last.bbox[2]
        last = next((o for o in ts.texts if abs(o.p0[1] - t.p0[1]) < _LEVEL_EMS * s and
                     0 <= o.bbox[0] - end < _WORD_GAP_EMS * s and o.bbox[2] > end), None)
    if last is None:
        return False
    first = (words[-1] if words else t).bbox[0]
    return any(o is not t and abs(o.p0[1] - t.p0[1]) < _LEVEL_EMS * s and
               0 <= first - o.bbox[2] < _WORD_GAP_EMS * s and o not in words for o in ts.texts)


def _line_among_words(t: Text, by_foot: SortedIndex[Text], s: float) -> bool:
    """Has t a line of words of its size just over it, centred on it (a
    line of a title of several)?"""
    return any(o is not t and not o.rotated and not is_number(o) and o.text.strip() and abs(o.size - s) <= _TITLE_SIZE_SAME * s and
               abs(o.center[0] - t.center[0]) <= _AMONG_CENTRE_EMS * s
               for o in by_foot.between(t.bbox[3], t.bbox[3] + _TITLE_LINE_GAP_EMS * s))


def _complete_title(ts: _TitleSearch, best: _Candidate, used: list[Text]) -> tuple[str, float]:
    """The best candidate's whole title: the words before it, subscripts
    after it, the rest of its line, lines just above and below it, or the
    plot's section titles."""
    texts, x0, x1, w = ts.texts, ts.x0, ts.x1, ts.w
    # a title may continue on further lines just below the first one
    title, s = best.text, best.size
    line = best.item
    # (the words before it on its line, a word space apart, open the
    # title: ThomasBockPhD-073's "QEMU" before "(message-based, ...)")
    lead = best.lead
    used.extend([line, *best.words])
    # subscripts / superscripts directly after the text (e.g. "f" + "4";
    # one starting exactly at the text's end may lie a rounding error
    # before it: ArianeWuerbach-Phd-219's "rho" + "11" in a turned frame)
    for o in sorted(texts, key=lambda o: o.bbox[0]):
        if o is not line and o.size < _SUB_SIZE * s and \
                -_SUB_BACK_EMS * s <= o.bbox[0] - line.bbox[2] < _SUB_GAP_EMS * s and \
                abs(o.center[1] - line.center[1]) < _SUB_LEVEL_EMS * s:
            title += o.text.strip()
            used.append(o)
    title += _rest_of_line(line, texts, s, used)
    if lead:
        title = lead + " " + title
    # ... or start on a line just above it ("Vth" over "(s: 6.9 p: 0.03)")
    top = best.item
    for _ in range(_TITLE_LINES_ABOVE if ts.h <= _LITTLE_PLOT_PT else 3):
        prv = None
        for t in texts:
            # (nor a number, unless it is a line among words: "Capacity,",
            # "1000", "kilowatts per" - technology-and-development-
            # exploration-data-034)
            if t is top or t.rotated or abs(t.size - s) > _TITLE_SIZE_SAME * s or \
                    not t.text.strip() or is_number(t) and not _line_among_words(t, ts.by_foot, s):
                continue
            gap = t.bbox[1] - top.bbox[3]
            if 0 <= gap <= _TITLE_LINE_GAP_EMS * s and \
                    (abs(t.center[0] - (x0 + x1) / 2) <= _TITLE_LINE_CENTRE_FRAC * w or _on_chart_middle(ts, t.center[0], gap, s)) and \
                    (not _CAPTION_RE.match(t.text.strip()) or
                     # (a title's own letter, no plot near over it: 2017-sqj-024's "(b) Do the ecosystem adopt")
                     SUBFIG_RE.match(t.text) and _above_gap(t, ts.page) >= _NEXT_GRAPH_GAPS * (t.bbox[1] - ts.y1)) and \
                    (prv is None or gap < prv[0]):
                prv = (gap, t)
        if prv is None:
            break
        top = prv[1]
        title = top.text.strip() + " " + title
        used.append(top)
    while True:
        nxt = None
        for t in texts:
            if t is line or t.rotated or abs(t.size - s) > _TITLE_SIZE_SAME * s:
                continue
            gap = line.bbox[1] - t.bbox[3]
            if 0 <= gap <= _TITLE_LINE_GAP_EMS * s and abs(t.center[0] - line.center[0]) <= _TITLE_LINE_ALIGN_FRAC * w \
                    and t.text.strip() and t.value is None and \
                    (nxt is None or gap < nxt[0]):
                nxt = (gap, t)
        if nxt is None:
            break
        line = nxt[1]
        title += " " + line.text.strip()
        used.append(line)
    sections = _section_titles(ts.rect, texts, best.item, page=ts.page, used=used)
    if sections:
        title = sections
    return title, s


def _caption_below(ts: _TitleSearch, used: list[Text]) -> tuple[str, float]:
    """No title above: a sub-caption below the plot such as "(a).
    log(Effort) against log(Size)" or "Fig. 3 ...", else ("", 0)."""
    texts, rect, x0, y0, x1, w, h = ts.texts, ts.rect, ts.x0, ts.y0, ts.x1, ts.w, ts.h
    below: tuple[float, str, float, Text] | None = None     # (gap, text, size, item)
    for t in texts:
        txt = t.text.strip()
        if t.rotated or not _CAPTION_RE.match(txt) or _SUB_CAPTION_RE.match(txt) and _headed_by_captions(texts, ts.page):
            continue
        gap = y0 - t.bbox[3]
        # (a sub-caption starts its line: "(B) Model comparison ..." in the
        # middle of a line of 2020.01.30.927558.full-026's figure caption,
        # text just before it, is part of that caption)
        sz = t.size
        # (unless what stands just before it is a sub-caption itself: the
        # sub-captions of panels side by side - ISSRE21-006's "(d) Default
        # w/ MS (#4)" ending 6.7 pt before "(e) Fixed w/ MS (#4)")
        if not re.match(r"(?i)fig(ure|\.)", txt) and (any(
                o is not t and o.text.strip() and not o.rotated and
                abs(o.center[1] - t.center[1]) < _LEVEL_EMS * sz and
                0 <= t.bbox[0] - o.bbox[2] <= sz and not SUBFIG_RE.match(o.text.strip())
                for o in texts) or _continues_caption(t, texts)):
            continue                # (figure captions may stand side by side: 3485513-020)
        # (or centred as a line within the graph's width: "(a)" set apart
        # from the rest of its line, "RQ1: Modification Scope" -
        # 2310.07991-003's sub-captions)
        end = _line_end(t, texts, sz)
        centred = abs(t.center[0] - (x0 + x1) / 2) <= _TITLE_LINE_ALIGN_FRAC * w or (
            x0 - _TITLE_LINE_ALIGN_FRAC * w <= t.bbox[0] and end <= x1 + _TITLE_LINE_ALIGN_FRAC * w and
            abs(0.5 * (t.bbox[0] + end) - (x0 + x1) / 2) <= _TITLE_LINE_ALIGN_FRAC * w)
        if 0 <= gap <= _TITLE_LINE_GAP_EMS * h and centred:
            if any(o is not t and not o.rotated and re.match(r"(?i)fig(ure|\.)(\s*\d|$)", o.text.strip()) and
                   t.bbox[3] <= o.bbox[1] and o.bbox[3] <= y0 and o.bbox[0] < x1 and
                   _line_end(o, texts, o.size) > x0
                   for o in texts):
                continue        # (past a figure's caption, its line across the graph: the
                                # next figure's sub-caption - UCL_PhD_LusineTarkhanyan_2015-
                                # 162's "b) street junction cases" under Figure 8's caption,
                                # under the box plot; not a caption in the other column,
                                # Energy-Efficient_GPU_AllocFreqMan-008's Fig. 7)
            if any(r != tuple(rect) and 0 <= t.bbox[1] - r[3] < min(gap, 2 * t.size) and
                   r[0] - _SIDE_TITLE_EMS * t.size <= t.bbox[0] and t.bbox[2] <= r[0] + 2 * t.size
                   for r in map(tuple, ts.page.graph_facts.graph_rects)):
                continue        # the panel label at the top left corner of the graph below
            if below is None or gap < below[0]:
                below = (gap, txt, t.size, t)
    if not below:
        return "", 0.0
    used.append(below[3])
    return below[1] + _rest_of_line(below[3], texts, below[2] or 1.0, used), below[2]


def _line_end(t: Text, texts: list[Text], size: float) -> float:
    """The right end of the line that text t starts: t and the texts after
    it on its baseline, each within a font size of the one before."""
    end = t.bbox[2]
    cy = t.center[1]
    more = sorted((o for o in texts if o is not t and not o.rotated and o.text.strip() and
                   abs(o.center[1] - cy) < _LEVEL_EMS * size and o.bbox[0] >= t.bbox[0]),
                  key=lambda o: o.bbox[0])
    for o in more:
        if o.bbox[0] - end > size:
            break
        end = max(end, o.bbox[2])
    return end


_REST_SIZE = 0.15      # the rest of a line: sizes within 15% (2411.16433v1-066: "(s-PE: 1.32)" set 13% smaller than "w-PE(DO)")
_REST_LEVEL_EMS = 0.2  # level within 0.2 of a font size
_REST_GAP_EMS = 0.6    # within 0.6 of a font size after


def _rest_of_line(line: Text, texts: list[Text], s: float, used: list[Text]) -> str:
    """The words drawn as separate texts further along the line of `line`
    (" LLVM" after "a)"), each starting within 0.6 em of the one before;
    "" if none."""
    out = ""
    end = line.bbox[2]
    other = _of_another_show(line, texts)
    for o in sorted(texts, key=lambda o: o.bbox[0]):
        if o is not line and not other(o) and not o.rotated and abs(o.size - s) <= _REST_SIZE * s and \
                abs(o.p0[1] - line.p0[1]) < _REST_LEVEL_EMS * s and \
                0 <= o.bbox[0] - end < _REST_GAP_EMS * s and o.text.strip():
            out += " " + o.text.strip()
            end = o.bbox[2]
            used.append(o)
    return out


# (an appendix figure's letter too: "Figure B.3", PsychologyToPhylogeny-
# AnalysisCultEvo-170)
_OWN_AXIS_TITLE_EMS = 6.0  # its own x title under the plot within 6 sizes, past its x labels (7a3930907874: 1.1)
_LETTER_UNDER_EMS = 6.0   # a panel letter under the plot within 6 sizes, past its x labels: the plot's own
_LETTER_ONLY_RE = re.compile(r"^\(?[a-zA-Z]\)$")   # a panel letter alone: "(b)", "b)"
_CAPTION_RE = re.compile(r"^(\(?[a-zA-Z]\)|\[[ivx]+\]|Fig(ure|\.)?\s*(?:[A-Z]\.?)?\d)")


# -- figure captions ----------------------------------------------------------

# "Fig. 5.", "Figure 3:", "FIGURE 12 -", "Fig 2", "Figure S3", "Figure 4.2",
# "Figure 3-6" (chapter and figure), "Figure B.3" (an appendix's),
# "Figure 1.1.2" (horowitz2014-004: three levels)
# (small-caps fonts may map the label to lower case: "figure 2.")
_PANEL_LETTER_RE = re.compile(r"^(?:\([A-Za-z]\)|[A-Za-z][.)])(?:\s|$)")


