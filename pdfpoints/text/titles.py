"""GraphGeometry titles and figure captions, for the -meta file.

A title is the text centred above a plot (with continuation lines), or for
want of one a sub-caption below it such as "(a) ..." or "Fig. 3 ...".  A
caption is the paragraph starting "Fig. N" / "Figure N" below the figure.
Titles also tell which way a graph is turned (graphs.graph_rotation).  Much
of the code here keeps other text from passing for a title: running
headers, axis titles of the graph above, legend headings, subscripts and
the later lines of another graph's caption.
"""

from __future__ import annotations

import bisect
import re
from typing import TYPE_CHECKING, Literal, TypedDict, overload

from ..geometry import encloses, frame_rect, frame_symbols, frame_texts
from ..model import Box, GraphText, Point, Symbol, Text, text_of
from ..parts import parts_of
from .items import is_number

if TYPE_CHECKING:
    from ..page import Page


@overload
def find_title(rect: Box, texts: list[Text], symbols: list[Symbol], with_size: Literal[False] = False, *,
               page: Page) -> str: ...
@overload
def find_title(rect: Box, texts: list[Text], symbols: list[Symbol], with_size: Literal[True], *,
               page: Page) -> tuple[str, float]: ...


def find_title(rect: Box, texts: list[Text], symbols: list[Symbol], with_size: bool = False, *,
               page: Page) -> str | tuple[str, float]:
    title, size = _find_title(rect, texts, symbols, page=page)
    return (title, size) if with_size else title


def title_texts(g: GraphText, texts: list[Text], symbols: list[Symbol], *, page: Page) -> list[Text]:
    """The texts graph g's title was made of (its title found again in the
    frame it was read in: devtools/roles.py records them).  Turned graphs' texts are
    copies in the turned frame, with the same drawing steps."""
    used: list[Text] = []
    rot = g.get("rot") or 0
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
    s = t["size"] or 1.0
    line = t
    for _ in range(depth):
        up = None
        for o in texts:
            if o is line or o["rotated"] or abs(o["size"] - s) > _LINE_SIZE_FRAC * s or not text_of(o).strip():
                continue
            gap = o["bbox"][1] - line["bbox"][3]
            if -_LINE_BACK_EMS * s <= gap <= _LINE_GAP_EMS * s and o["bbox"][0] < line["bbox"][2] and \
                    line["bbox"][0] < o["bbox"][2] and \
                    (up is None or gap < up[0]):
                up = (gap, o)
        if up is None:
            return False
        line = up[1]
        if _CAPTION_RE.match(text_of(line).strip()) and \
                re.match(r"(?i)fig(ure|\.)", text_of(line).strip()):
            return True
    return False


_LEVEL_EMS = 0.5     # texts of one line: baselines within half a font size
_SIZE_SAME = 0.15    # pieces of a line: sizes within 15%
_WORD_GAP_EMS = 0.5  # words of a line: within half a font size


def _line_centre(t: Text, texts: list[Text], lo_x: float, hi_x: float) -> float:
    """The middle of the line text t is a word of (_line_span)."""
    lo, hi = _line_span(t, texts, lo_x, hi_x)
    return (lo + hi) / 2


def _line_span(t: Text, texts: list[Text], lo_x: float, hi_x: float) -> tuple[float, float]:
    """The left and right ends of the line text t is a word of: the words on its
    baseline (within half its size) chained to it by gaps under half its
    size, either way, lying within lo_x ... hi_x (the graph's width and a
    tenth either side: the words over the next panel belong to its title -
    histogram's "(s: 107.1 p: 0.00)" ends just before "f4")."""
    s = t["size"] or 1.0
    # (the baseline first, the cheapest test: cbook1_2's pages of text)
    same = [o for o in texts if abs(o["p0"][1] - t["p0"][1]) < _LEVEL_EMS * s and not o["rotated"] and
            abs(o["size"] - s) <= _SIZE_SAME * s and o["bbox"][0] >= lo_x and o["bbox"][2] <= hi_x and
            text_of(o).strip()]
    lo, hi = t["bbox"][0], t["bbox"][2]
    grown = True
    while grown:
        grown = False
        for o in same:
            if o["bbox"][2] < lo and lo - o["bbox"][2] < _WORD_GAP_EMS * s:
                lo, grown = o["bbox"][0], True
            elif o["bbox"][0] > hi and o["bbox"][0] - hi < _WORD_GAP_EMS * s:
                hi, grown = o["bbox"][2], True
    return lo, hi


_HEADER_MIN = 3           # running headers judged with 3 texts or more
_HEADER_LEVEL_EMS = 0.3   # a header line: level within 0.3 of a font size
_HEADER_EDGE_FRAC = 0.05  # it reaches both edges of the text block within 5% of its width
_HEADER_GAP_FRAC = 0.25   # a gap in it of a quarter of the width
_HEADER_GAP_EMS = 3       # or 3 font sizes


def _running_headers(texts: list[Text]) -> set[int]:
    """Ids of the texts of a running header (footer): the topmost
    (bottommost) line of the page's text, spanning the text block from its
    left margin to its right one ("Copy-and-Patch ... for R" at the left,
    "VMIL '25, October ..., Singapore" at the right), its parts set apart
    by a quarter of the block's width or three text sizes (3832783.3834484-
    004: "ASE '26, ..., Germany" and the authors' names, 56 pt apart;
    2021-GPCE_Gabriela-010's title and "GPCE '21, ...", 3.5 sizes apart)."""
    flat = [t for t in texts if not t["rotated"] and text_of(t).strip()]
    if len(flat) < _HEADER_MIN:
        return set()
    tx0 = min(t["bbox"][0] for t in flat)
    tx1 = max(t["bbox"][2] for t in flat)
    width = tx1 - tx0
    if width <= 0:
        return set()
    out = set()
    for edge in (max(flat, key=lambda t: t["bbox"][3]), min(flat, key=lambda t: t["bbox"][1])):
        s = max(edge["size"], 1e-6)
        line = [t for t in flat if abs(t["p0"][1] - edge["p0"][1]) < _HEADER_LEVEL_EMS * s]
        if min(t["bbox"][0] for t in line) <= tx0 + _HEADER_EDGE_FRAC * width and \
                max(t["bbox"][2] for t in line) >= tx1 - _HEADER_EDGE_FRAC * width and \
                max(o["bbox"][0] - t["bbox"][2] for t in line for o in line) > min(_HEADER_GAP_FRAC * width, _HEADER_GAP_EMS * s):
            out.update(id(t) for t in line)
    return out


_ZONE_SLACK_PT = 0.1            # text below a graph's x labels: by 0.1 pt
_ZONE_EMS = 0.1                 # within 0.1 of a font size of the zone
_AXIS_TITLE_EMS = 0.15          # a title over the plot: 0.15 of a font size above its top
_TITLE_LABEL_SIZE = 0.85        # a title is set at 0.85 of the tick labels' size or more
_LEAD_EMS = 0.3                 # a lead word before the title within 0.3 of a font size
_LEAD_LEVEL_EMS = 0.6           # level within 0.6 of a font size
_TITLE_WIDTH_FRAC = 0.1         # a title within the graph's width plus 10%
_TITLE_INSIDE_EMS = 1.2         # a title inside the plot's top: within 1.2 font sizes
_TITLE_ABOVE_EMS = 0.15         # a title just above the plot: from 0.15 of a font size below
_TITLE_CENTRED_FRAC = 0.05      # a title centred on the graph within 5% of its width
_TITLE_MARKER_SIZES = 0.5       # no marker under it (within half its size)
_TITLE_REACH_FRAC = 0.35        # a title within 0.35 of the graph's height above it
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
_SIDE_TITLE_EMS = 6             # a side title starts within 6 font sizes left of the plot


_SECTION_LEVEL_EMS = 0.3   # section titles: baselines within 0.3 of a font size
_SECTION_SIZE = 0.05       # sizes within 5%
_SECTION_SPAN_FRAC = 0.95  # a section divider spans 95% of the plot's height


def _section_titles(rect: Box, texts: list[Text], t: Text, *, page: Page, used: list[Text] | None = None) -> str | None:
    """A plot divided into sections by lines running from its foot to its
    top, each section with its own title inside the top, set like the
    title found (`t`: same size and baseline): the section titles, left to
    right, joined by " | " (ArianeWuerbach-Phd-083: one plot of 19
    estimates in three sections, "mod(100)", "mod(500)", "mod(1000)",
    divided by grey lines); else None."""
    x0, y0, x1, y1 = rect
    if t["bbox"][3] > y1 + 1.0:
        return None                   # the title stands above the plot
    s = t["size"] or 1.0
    row = sorted((o for o in texts if not o["rotated"] and (o.get("text") or "").strip() and
                  o.get("value") is None and abs(o["size"] - s) <= _SECTION_SIZE * s and
                  abs(o["p0"][1] - t["p0"][1]) <= _SECTION_LEVEL_EMS * s and
                  x0 <= o["bbox"][0] and o["bbox"][2] <= x1),
                 key=lambda o: o["bbox"][0])
    if len(row) < 2:
        return None
    cuts = sorted(pos for lo, hi, pos in page.axis_facts.all_lines[1]
                  if x0 + 1.0 < pos < x1 - 1.0 and min(hi, y1) - max(lo, y0) >= _SECTION_SPAN_FRAC * (y1 - y0))
    edges = [x0, *cuts, x1]
    if len(edges) - 1 != len(row):
        return None
    # one title in each section
    for o, (a, b) in zip(row, zip(edges, edges[1:])):
        if not (a <= o["bbox"][0] and o["bbox"][2] <= b):
            return None
    if used is not None:
        used[:] = row
    return " | ".join(text_of(o).strip() for o in row)


_BAR_FOOT_FRAC = 0.05  # a bar rising past the plot: its foot in the plot's lowest 5%


def _bar_tops(rect: Box, page: Page) -> list[float]:
    """The tops of filled rectangles standing in the plot's foot (within 5%
    of its height) that rise past its top: bars taller than the scale's
    last label (boxer 16)."""
    if page.drawn is None:
        return []
    x0, y0, x1, y1 = rect
    foot = y0 + _BAR_FOOT_FRAC * (y1 - y0)
    return [r["box"][3] for r in parts_of(page).rects if r["filled"] and x0 <= r["cx"] <= x1 and
            y0 - 1 <= r["box"][1] <= foot and r["box"][3] > y1 and r["w"] < x1 - x0]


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
    s = t["size"] or 1.0
    bx0, bx1 = span
    my = (t["bbox"][1] + t["bbox"][3]) / 2
    x0, y0, x1, y1 = rect

    def beside(q: Point) -> bool:
        return abs(q[1] - my) <= _CALLOUT_LEVEL_EMS * s and \
            (0 <= bx0 - q[0] <= _CALLOUT_GAP_EMS * s or 0 <= q[0] - bx1 <= _CALLOUT_GAP_EMS * s)

    def inside(q: Point) -> bool:
        return x0 - _CALLOUT_IN_PT <= q[0] <= x1 + _CALLOUT_IN_PT and y0 - _CALLOUT_IN_PT <= q[1] <= y1 + _CALLOUT_IN_PT
    return any((beside(a) and inside(b)) or (beside(b) and inside(a)) for a, b in page.graph_facts.leaders)


_PARA_LINES = 2         # a paragraph's line: two lines above it
_PARA_GAP_EMS = 1.0     # each within a font size of the next
_PARA_SIZE_FRAC = 0.1   # in its size within 10%
_PARA_EDGE_EMS = 0.5    # starting where it starts, and of one width, within half a font size


def _in_paragraph(t: Text, span: tuple[float, float], lines: list[PageLine]) -> bool:
    """Whether text t (on a line from span[0] to span[1]) ends a justified
    paragraph: two lines just above it (each within a font size of the
    next), in its size, starting where it starts and of one width with
    each other (Bach-PhD-132's body text over Figure 5.9, "analysis such
    as the discovery ... 14 TB as of 2016.", was taken for its title)."""
    s = t["size"] or 1.0
    top, left = t["bbox"][3], span[0]
    found: list[PageLine] = []
    for _ in range(_PARA_LINES):
        above = [ln for ln in lines if abs(ln["size"] - s) <= _PARA_SIZE_FRAC * s and
                 0 <= ln["bbox"][1] - top <= _PARA_GAP_EMS * s and abs(ln["bbox"][0] - left) <= _PARA_EDGE_EMS * s]
        if not above:
            return False
        ln = min(above, key=lambda u: u["bbox"][1] - top)
        found.append(ln)
        top = ln["bbox"][3]
    return all(abs(u["bbox"][2] - found[0]["bbox"][2]) <= _PARA_EDGE_EMS * s for u in found)


def _find_title(rect: Box, texts: list[Text], symbols: list[Symbol], *, page: Page,
                used: list[Text] | None = None) -> tuple[str, float]:
    """Text centred above a plot, alone on its line (so legend headings such
    as "Post-TOF  [key] FALSE [key] TRUE" are not mistaken for titles), and
    not a running header of the page.  `used`, if given, gets the texts the
    title is made of (devtools/roles.py)."""
    if used is None:
        used = []
    x0, y0, x1, y1 = rect
    w, h = x1 - x0, y1 - y0
    # (the best so far: its key, text, size, item, the words before it on
    # its line and their items)
    best: tuple[tuple[float, float], str, float, Text, str, list[Text]] | None = None
    headers = _running_headers(texts)
    frame = page.graph_facts.chart_frames.get(tuple(rect))
    tops: list[float] | None = None
    page_lines: list[PageLine] | None = None      # (made when a candidate needs them)
    for t in texts:
        txt = text_of(t).strip()
        if not txt or is_number(t) or t["rotated"] or id(t) in headers:
            continue
        if not any(ch.isalnum() for ch in txt):
            continue                  # (stars of significance over bars: boxer 3's "***")
        if frame and not encloses(frame, t["bbox"], 1):
            continue                  # outside the box drawn round the chart
        # (in another graph's plot: that graph's words - w11093-031's
        # stacked bands, each band's name inside it, over the band below;
        # but an inset's title lies in the plot holding the inset)
        if any(r != tuple(rect) and encloses(r, t["bbox"], 0) and not encloses(r, rect)
               for r in page.graph_facts.graph_rects):
            continue
        cx = (t["bbox"][0] + t["bbox"][2]) / 2
        def under(o: Text, zb: float, t: Text = t) -> bool | str:
            # a line between the labels above and t (that graph's own axis
            # title: "# of duplicate files" over "Python",
            # Maj-Petr_PhD-077)
            return o is not t and text_of(o).strip() and not o["rotated"] and \
                o["bbox"][0] < t["bbox"][2] and t["bbox"][0] < o["bbox"][2] and \
                t["bbox"][3] <= o["bbox"][1] + _ZONE_SLACK_PT and o["bbox"][3] <= zb + _ZONE_EMS * t["size"]
        # (text inside this graph's box is not the axis title of the
        # graph above: 2020.01.30.927558.full-030's "E5" ... "E8")
        # (nor is the name in a facet strip on this graph's top, cut off
        # its box: 2510.06844v1-028's lower grid, "PostgreSQL" ... "Wine"
        # just under the upper grid's x labels)
        if t["bbox"][1] >= rect[3] - _AXIS_TITLE_EMS * t["size"] and not any(
               abs(b[1] - rect[3]) <= 1.0 and b[0] <= cx <= b[2] and b[1] <= t["center"][1] <= b[3]
               for b in page.graph_facts.strips) and any(zx0 <= cx <= zx1 and zx1 - zx0 > 0 and
               -0.2 * t["size"] <= zb - t["bbox"][3] <= 2.5 * t["size"] and
               zr != tuple(rect) and not any(under(o, zb) for o in texts)
               for zx0, zx1, zb, zr in page.graph_facts.xlabel_zones):
            continue                  # the axis title of the graph above ("Hours")
            # (zones are told apart by their graph, not by their width: the
            # "x" under the upper of two same-width panels of ESEUR-intro
            # page 16 was the lower panel's title)
        if t["size"] < _TITLE_LABEL_SIZE * page.graph_facts.label_size:
            continue            # sub/superscripts and small print are no titles
        if any(o["size"] > 1.15 * t["size"] and not o["rotated"] and
               0 <= t["bbox"][0] - o["bbox"][2] < _LEAD_EMS * o["size"] and
               abs(o["center"][1] - t["center"][1]) < _LEAD_LEVEL_EMS * o["size"] for o in texts):
            continue            # a subscript, e.g. the "DS" of "V_DS"
        bx0, by0, bx1, by1 = t["bbox"]
        gap = by0 - y1
        # (bars rising past the plot's top tick: from the tallest, below
        # the title - boxer 16, R's barplot of months up to 60 on a scale
        # labelled to 50)
        if gap > _TITLE_REACH_EMS * t["size"] and tops is None:
            tops = _bar_tops(rect, page)
        over = [v for v in tops or () if v <= by0]
        if over and gap > _TITLE_REACH_EMS * t["size"]:
            gap = by0 - max(over)
        # (centred as the whole line it is a word of, words a word space
        # apart: 2020.01.30.927558.full-012's "C1: naive" and
        # "participants, high effort", "Step" and "width", set as separate
        # pieces, each off centre alone)
        mid = _line_centre(t, texts, x0 - _TITLE_WIDTH_FRAC * w, x1 + _TITLE_WIDTH_FRAC * w)
        # centred over the plot, or starting at its left edge (within a
        # tenth of its width: VaskeBeaman2006-Lessonslearned-003's
        # left-aligned "Figure 1e. ..." titles), and not past its right edge
        # (a figure label only: "(GB/s = ...)" set at the left of
        # Memory_systems_cacheDRAMdisk-051's PERL chart is a note)
        # (or a panel letter: 2411.16433v1-050's "B." of "B. Lexical
        # Overlap (§7.1.2)" set flush left over its panel)
        left = abs(bx0 - x0) <= _TITLE_WIDTH_FRAC * w and bx1 <= x1 + _TITLE_WIDTH_FRAC * w and \
            bool(_FIGURE_RE.match(txt) or _PANEL_LETTER_RE.match(txt))
        # (a title's box may dip into the plot by its descent: the line
        # ends of 2020.01.30.927558.full-023's y axes reach 1.2 pt into
        # "IIAB")
        # (or by up to 1.2 text sizes when nothing plotted under it reaches
        # up to it: 2020.01.30.927558.full-030's "E1" ... "E8" inside the
        # top of their panels, over the bars)
        # (centred within 5% of the width: ThomasBockPhD-073's note
        # "Goodness of fit: ..." in the plot's top, 6% off, is no title)
        inside_top = -_TITLE_INSIDE_EMS * t["size"] <= gap < -_TITLE_ABOVE_EMS * t["size"] and \
            abs(mid - (x0 + x1) / 2) <= _TITLE_CENTRED_FRAC * w and not any(
            bx0 - _TITLE_MARKER_SIZES * sy["size"] <= sy["cx"] <= bx1 + _TITLE_MARKER_SIZES * sy["size"] and
            y0 <= sy["cy"] <= y1 and sy["cy"] >= by0 for sy in symbols)
        if not (-_TITLE_ABOVE_EMS * t["size"] <= gap <= min(_TITLE_REACH_FRAC * h, _TITLE_REACH_EMS * t["size"]) or inside_top) or \
                (abs(mid - (x0 + x1) / 2) > _TITLE_OFF_CENTRE_FRAC * w and not left):
            continue
        # (unless it stands within a font size of this graph and at least
        # four times as far from the one above: VaskeBeaman2006-Lessons-
        # learned-003's "Figure 1c. Number of Anglers ..." titles, 2 pt over
        # their graphs and 25 pt under those above)
        if _CAPTION_RE.match(txt) and any(
                r != rect and r[1] >= by1 and r[1] - by1 < _NEXT_GRAPH_FRAC * (r[3] - r[1]) and
                not (gap <= t["size"] and _NEXT_GRAPH_GAPS * gap <= r[1] - by1) and
                min(r[2], x1) - max(r[0], x0) > 0 for r in page.graph_facts.graph_rects):
            continue            # sub-captions go below: this is the graph above's
        if _continues_caption(t, texts):
            continue            # a later line of the caption of a graph above
        s = t["size"] or 1.0
        def over_other_graph(o: Text) -> bool:
            # (centred over it, or over it and not over this graph at all:
            # the last word of chart A's title, "-0.07)", 17 pt before
            # chart B's "B." in 2411.16433v1-066)
            ob = o["bbox"]
            return any(r != rect and (abs(o["center"][0] - (r[0] + r[2]) / 2) < _OTHER_CENTRE_FRAC * (r[2] - r[0]) or
                                      (r[0] <= ob[0] and ob[2] <= r[2] and (ob[2] <= x0 or ob[0] >= x1)))
                       and 0 <= ob[1] - r[3] <= _OTHER_ABOVE_EMS * o["size"] for r in page.graph_facts.graph_rects)
        # legend headings share their line with legend keys (drawn right
        # next to the text) and key labels; titles stand alone
        # (a neighbour less than half a size off is the next word of the
        # title: Word sets "Individual" and "results" apart,
        # 2020.01.30.927558.full-048)
        # (a turned word beside it is an axis title, no key label: -012's
        # turned "p" left of "C3: naive")
        # (a panel letter before it, a single letter in a bigger font, is
        # no neighbour: boxer 28's "h" before "Genomic distance")
        crowded = any(
            o is not t and not o["rotated"] and o["size"] >= _CROWD_SIZE * s and abs(o["p0"][1] - t["p0"][1]) < _CROWD_LEVEL_EMS * s and
            _CROWD_GAP_EMS * s <= max(o["bbox"][0] - bx1, bx0 - o["bbox"][2]) < _CROWD_REACH_EMS * s and not over_other_graph(o)
            and not (o["bbox"][2] <= bx0 and o["size"] > s and re.fullmatch(r"\(?[A-Za-z][.)]?", text_of(o).strip()))
            for o in texts) or any(
            abs(sy["cy"] - t["center"][1]) < s and abs(sy["idx"] - t["idx"]) <= _DRAWN_STEPS and
            0 <= max(sy["cx"] - bx1, bx0 - sy["cx"]) < _CROWD_REACH_EMS * s and sy["shape"] != "bar"
            for sy in symbols)       # (a bar's top beside a title inside the plot is no key: -030's E5)
        if crowded:
            continue
        span = _line_span(t, texts, x0 - _TITLE_WIDTH_FRAC * w, x1 + _TITLE_WIDTH_FRAC * w)
        if _callout(t, span, rect, page):
            continue
        if page_lines is None:
            page_lines = text_lines(texts)
        if _in_paragraph(t, span, page_lines):
            continue
        # (words over the next panel are not on its line: histogram's
        # "(s: 107.1 p: 0.00)" ends just before "f4")
        # (but a word that follows others, a word space apart, on a line
        # opening a sub-caption is part of that caption: broken-axes's
        # "a) LLVM", ThomasBockPhD-073's "(a) QEMU (message-based, ...)",
        # under the graphs above)
        words, head = [t], t
        while True:
            prev = [o for o in texts if o not in words and abs(o["p0"][1] - t["p0"][1]) < _LEVEL_EMS * s and
                    0 <= head["bbox"][0] - o["bbox"][2] < _WORD_GAP_EMS * s and o["bbox"][0] >= x0 - _TITLE_WIDTH_FRAC * w]
            if not prev:
                break
            head = max(prev, key=lambda o: o["bbox"][2])
            words.append(head)
        lead = " ".join(text_of(o).strip() for o in reversed(words[1:]))
        if lead and _CAPTION_RE.match(lead + " " + txt):
            continue
        key = (-round(s, 1), gap)          # biggest font first, then closest
        if best is None or key < best[0]:
            best = (key, txt, s, t, lead, words[1:])
    if best:
        # a title may continue on further lines just below the first one
        title, s = best[1], best[2]
        line = best[3]
        # (the words before it on its line, a word space apart, open the
        # title: ThomasBockPhD-073's "QEMU" before "(message-based, ...)")
        lead = best[4]
        used.extend([line, *best[5]])
        # subscripts / superscripts directly after the text (e.g. "f" + "4";
        # one starting exactly at the text's end may lie a rounding error
        # before it: ArianeWuerbach-Phd-219's "rho" + "11" in a turned frame)
        for o in sorted(texts, key=lambda o: o["bbox"][0]):
            if o is not line and o["size"] < _SUB_SIZE * s and \
                    -_SUB_BACK_EMS * s <= o["bbox"][0] - line["bbox"][2] < _SUB_GAP_EMS * s and \
                    abs(o["center"][1] - line["center"][1]) < _SUB_LEVEL_EMS * s:
                title += text_of(o).strip()
                used.append(o)
        title += _rest_of_line(line, texts, s, used)
        if lead:
            title = lead + " " + title
        # ... or start on a line just above it ("Vth" over "(s: 6.9 p: 0.03)")
        top = best[3]
        for _ in range(3):
            prv = None
            for t in texts:
                if t is top or t["rotated"] or abs(t["size"] - s) > _TITLE_SIZE_SAME * s or \
                        not text_of(t).strip() or is_number(t):
                    continue
                gap = t["bbox"][1] - top["bbox"][3]
                if 0 <= gap <= _TITLE_LINE_GAP_EMS * s and abs(t["center"][0] - (x0 + x1) / 2) <= _TITLE_LINE_CENTRE_FRAC * w and \
                        not _CAPTION_RE.match(text_of(t).strip()) and \
                        (prv is None or gap < prv[0]):
                    prv = (gap, t)
            if prv is None:
                break
            top = prv[1]
            title = text_of(top).strip() + " " + title
            used.append(top)
        while True:
            nxt = None
            for t in texts:
                if t is line or t["rotated"] or abs(t["size"] - s) > _TITLE_SIZE_SAME * s:
                    continue
                gap = line["bbox"][1] - t["bbox"][3]
                if 0 <= gap <= _TITLE_LINE_GAP_EMS * s and abs(t["center"][0] - line["center"][0]) <= _TITLE_LINE_ALIGN_FRAC * w \
                        and text_of(t).strip() and t["value"] is None and \
                        (nxt is None or gap < nxt[0]):
                    nxt = (gap, t)
            if nxt is None:
                break
            line = nxt[1]
            title += " " + text_of(line).strip()
            used.append(line)
        sections = _section_titles(rect, texts, best[3], page=page, used=used)
        if sections:
            title = sections
        return title, s
    # no title above: use a sub-caption below the plot such as
    # "(a). log(Effort) against log(Size)" or "Fig. 3 ..."
    below: tuple[float, str, float, Text] | None = None     # (gap, text, size, item)
    for t in texts:
        txt = text_of(t).strip()
        if t["rotated"] or not _CAPTION_RE.match(txt):
            continue
        gap = y0 - t["bbox"][3]
        # (a sub-caption starts its line: "(B) Model comparison ..." in the
        # middle of a line of 2020.01.30.927558.full-026's figure caption,
        # text just before it, is part of that caption)
        sz = t["size"] or 1.0
        if not re.match(r"(?i)fig(ure|\.)", txt) and (any(
                o is not t and text_of(o).strip() and not o["rotated"] and
                abs(o["center"][1] - t["center"][1]) < _LEVEL_EMS * sz and
                0 <= t["bbox"][0] - o["bbox"][2] <= sz for o in texts) or _continues_caption(t, texts)):
            continue                # (figure captions may stand side by side: 3485513-020)
        # (or centred as a line within the graph's width: "(a)" set apart
        # from the rest of its line, "RQ1: Modification Scope" -
        # 2310.07991-003's sub-captions)
        end = _line_end(t, texts, sz)
        centred = abs(t["center"][0] - (x0 + x1) / 2) <= _TITLE_LINE_ALIGN_FRAC * w or (
            x0 - _TITLE_LINE_ALIGN_FRAC * w <= t["bbox"][0] and end <= x1 + _TITLE_LINE_ALIGN_FRAC * w and
            abs(0.5 * (t["bbox"][0] + end) - (x0 + x1) / 2) <= _TITLE_LINE_ALIGN_FRAC * w)
        if 0 <= gap <= _TITLE_LINE_GAP_EMS * h and centred:
            if any(o is not t and not o["rotated"] and re.match(r"(?i)fig(ure|\.)(\s*\d|$)", text_of(o).strip()) and
                   t["bbox"][3] <= o["bbox"][1] and o["bbox"][3] <= y0 and o["bbox"][0] < x1 and
                   _line_end(o, texts, o["size"] or 1.0) > x0
                   for o in texts):
                continue        # (past a figure's caption, its line across the graph: the
                                # next figure's sub-caption - UCL_PhD_LusineTarkhanyan_2015-
                                # 162's "b) street junction cases" under Figure 8's caption,
                                # under the box plot; not a caption in the other column,
                                # Energy-Efficient_GPU_AllocFreqMan-008's Fig. 7)
            if any(r != tuple(rect) and 0 <= t["bbox"][1] - r[3] < min(gap, 2 * t["size"]) and
                   r[0] - _SIDE_TITLE_EMS * t["size"] <= t["bbox"][0] and t["bbox"][2] <= r[0] + 2 * t["size"]
                   for r in map(tuple, page.graph_facts.graph_rects)):
                continue        # the panel label at the top left corner of the graph below
            if below is None or gap < below[0]:
                below = (gap, txt, t["size"], t)
    if not below:
        return "", 0.0
    used.append(below[3])
    return below[1] + _rest_of_line(below[3], texts, below[2] or 1.0, used), below[2]


def _line_end(t: Text, texts: list[Text], size: float) -> float:
    """The right end of the line that text t starts: t and the texts after
    it on its baseline, each within a font size of the one before."""
    end = t["bbox"][2]
    cy = t["center"][1]
    more = sorted((o for o in texts if o is not t and not o["rotated"] and text_of(o).strip() and
                   abs(o["center"][1] - cy) < _LEVEL_EMS * size and o["bbox"][0] >= t["bbox"][0]),
                  key=lambda o: o["bbox"][0])
    for o in more:
        if o["bbox"][0] - end > size:
            break
        end = max(end, o["bbox"][2])
    return end


_REST_SIZE = 0.15      # the rest of a line: sizes within 15% (2411.16433v1-066: "(s-PE: 1.32)" set 13% smaller than "w-PE(DO)")
_REST_LEVEL_EMS = 0.2  # level within 0.2 of a font size
_REST_GAP_EMS = 0.6    # within 0.6 of a font size after


def _rest_of_line(line: Text, texts: list[Text], s: float, used: list[Text] | None = None) -> str:
    """The words drawn as separate texts further along the line of `line`
    (" LLVM" after "a)"), each starting within 0.6 em of the one before;
    "" if none."""
    out = ""
    end = line["bbox"][2]
    for o in sorted(texts, key=lambda o: o["bbox"][0]):
        if o is not line and not o["rotated"] and abs(o["size"] - s) <= _REST_SIZE * s and \
                abs(o["p0"][1] - line["p0"][1]) < _REST_LEVEL_EMS * s and \
                0 <= o["bbox"][0] - end < _REST_GAP_EMS * s and text_of(o).strip():
            out += " " + text_of(o).strip()
            end = o["bbox"][2]
            if used is not None:
                used.append(o)
    return out


# (an appendix figure's letter too: "Figure B.3", PsychologyToPhylogeny-
# AnalysisCultEvo-170)
_CAPTION_RE = re.compile(r"^(\(?[a-zA-Z]\)|Fig(ure|\.)?\s*(?:[A-Z]\.?)?\d)")


# -- figure captions ----------------------------------------------------------

# "Fig. 5.", "Figure 3:", "FIGURE 12 -", "Fig 2", "Figure S3", "Figure 4.2",
# "Figure 3-6" (chapter and figure), "Figure B.3" (an appendix's),
# "Figure 1.1.2" (horowitz2014-004: three levels)
# (small-caps fonts may map the label to lower case: "figure 2.")
_PANEL_LETTER_RE = re.compile(r"^(?:\([A-Za-z]\)|[A-Za-z][.)])(?:\s|$)")
_FIGURE_RE = re.compile(r"^\s*(?:Fig(?:ure)?|FIG(?:URE)?|fig(?:ure)?)\.?\s*((?:[A-Z]\.?)?\d+(?:[.\-–]\d+)*[a-z]?)"
                        r"\s*(?:[.:|–—-]\s*)?(.*)$", re.DOTALL)


_LINES_LEVEL_EMS = 0.3  # text lines: baselines within 0.3 of a font size
_SPACE_EMS = 0.15       # a gap over 0.15 of a font size is a space
_LINE_SIZE = 0.15       # ESEUR-161: items across a space join only within 15% in size
_LINE_MARK_CHARS = 4    # (unless one has at most 4 characters: a script, a footnote mark)
_LINE_GUTTER_EMS = 0.5  # (and over half a font size apart, wider than a word space: ESEUR-161, 0.86)
_BRIDGE_EMS = 3.0       # ESEUR-161: a gap up to 3 font sizes filled by a stacked script
_BRIDGE_HOLE_EMS = 0.6   # (no hole over 0.6 of a font size: ESEUR-161, 4.2 pt = 0.53 between "to" and π)


class PageLine(TypedDict, total=False):
    """A line of the page's horizontal text (text_lines)."""
    text: str
    bbox: Box
    y: float                     # the baseline
    size: float                  # the size of most of its text
    parts: list[PageLine]        # a caption's head: the lines joined into it (_caption_head)


class CaptionPlace(TypedDict, total=False):
    """Where find_figure_caption found a caption: its first line's box and
    the boxes of all its lines."""
    box: Box
    boxes: list[Box]


def _other_size(a: Text, b: Text, gap: float) -> bool:
    """Are a and b, over _LINE_GUTTER_EMS apart (more than a word space),
    set in sizes over _LINE_SIZE apart, both longer than a script or
    mark?  Then they belong to two columns: ESEUR-161's 8 pt margin
    caption line "struction on ... val-" and the 10 pt body line "battery
    power). ..." 6.9 pt (0.86 em) right of it, 1.3 pt off its baseline.  A
    word in another font a space away stays (ESEUR-slowpages'
    "smoothScatter", cbook1_2-1507's "#include")."""
    sa, sb = max(a["size"], 1e-6), max(b["size"], 1e-6)
    return gap > _LINE_GUTTER_EMS * min(sa, sb) and abs(sa - sb) > _LINE_SIZE * min(sa, sb) and \
        len(text_of(a).strip()) > _LINE_MARK_CHARS and len(text_of(b).strip()) > _LINE_MARK_CHARS


def _stacked_bridge(box: Box, t: Text, row: list[Text], by_x: list[Text], xs: list[float]) -> list[Text]:
    """The items of other rows filling the gap between a line (box) and
    the next item t of its row, when the gap is up to _BRIDGE_EMS font
    sizes: small items over the line's height leaving no hole wider than
    _BRIDGE_HOLE_EMS - a stacked fraction such as ESEUR-161's caption "values close
    to π/2. Data ...", whose π and 2 sit above and below the baseline in
    rows of their own.  [] if they do not fill it."""
    s = max(t["size"], 1e-6)
    x1, x0 = box[2], t["bbox"][0]
    if x0 - x1 > _BRIDGE_EMS * s:
        return []
    lo = bisect.bisect_left(xs, x1 - _SPACE_EMS * s)
    hi = bisect.bisect_right(xs, x0)
    fill = [u for u in by_x[lo:hi]
            if u not in row and not u["rotated"] and u["size"] < s and
            u["bbox"][2] <= x0 + _SPACE_EMS * s and
            u["bbox"][1] < box[3] and u["bbox"][3] > box[1] and
            len(text_of(u).strip()) <= _LINE_MARK_CHARS]
    if not any(u["p0"][1] < t["p0"][1] - _SPACE_EMS * s for u in fill):
        return []      # (no script below the baseline: a reference mark, "release.¹⁸⁶² Github-Local")
    reach = x1
    for u in sorted(fill, key=lambda u: u["bbox"][0]):
        if u["bbox"][0] - reach > _BRIDGE_HOLE_EMS * s:
            return []
        reach = max(reach, u["bbox"][2])
    return fill if x0 - reach <= _BRIDGE_HOLE_EMS * s else []


def _stacked_text(items: list[Text]) -> str:
    """The text of a bridge: items one above another over the same x are
    a fraction (upper/lower), others follow left to right."""
    out: list[str] = []
    rest = sorted(items, key=lambda u: u["bbox"][0])
    while rest:
        u = rest.pop(0)
        under = [v for v in rest if v["bbox"][0] < u["bbox"][2] and u["bbox"][0] < v["bbox"][2]]
        col = sorted([u] + under, key=lambda v: -v["p0"][1])
        for v in under:
            rest.remove(v)
        out.append("/".join(text_of(v).strip() for v in col))
    return "".join(out)


def text_lines(texts: list[Text]) -> list[PageLine]:
    """The page's horizontal text as lines: items sharing a baseline are
    joined left to right, but not across a gap of more than one em (the
    gap between two columns of a page).  Each line: {text, bbox, size, y},
    where size is that of most of its text and y its baseline."""
    items = sorted((t for t in texts if not t["rotated"] and text_of(t).strip()),
                   key=lambda t: -t["p0"][1])
    rows: list[list[Text]] = []
    cur: list[Text] = []
    for t in items:
        if cur and abs(cur[0]["p0"][1] - t["p0"][1]) > _LINES_LEVEL_EMS * max(cur[0]["size"], 1e-6):
            rows.append(cur)
            cur = []
        cur.append(t)
    if cur:
        rows.append(cur)
    lines: list[PageLine] = []
    sizes: list[list[tuple[int, float]]] = []   # each line's (characters, size) of its items
    by_x = sorted(items, key=lambda t: t["bbox"][0])
    xs = [t["bbox"][0] for t in by_x]
    for row in rows:
        row.sort(key=lambda t: t["bbox"][0])
        line: PageLine | None = None
        last: Text | None = None     # the line's last item
        big = 0.0        # the line's largest size (kept as it grows: a max over
        #                  all its items made a line of many items quadratic)
        for t in row:
            s = max(t["size"], 1e-6)
            bridge: list[Text] = []
            if line is not None and last is not None and \
                    t["bbox"][0] - line["bbox"][2] > 1.0 * max(s, big):
                bridge = _stacked_bridge(line["bbox"], t, row, by_x, xs)
            if line is not None and last is not None and \
                    (t["bbox"][0] - line["bbox"][2] <= 1.0 * max(s, big) or bridge) and \
                    not _other_size(last, t, t["bbox"][0] - line["bbox"][2]):
                gap = t["bbox"][0] - line["bbox"][2]
                if bridge:
                    line["text"] += " " + _stacked_text(bridge)
                    gap = t["bbox"][0] - max(u["bbox"][2] for u in bridge)
                line["text"] += (" " if gap > _SPACE_EMS * s and not line["text"].endswith(" ")
                                 else "") + text_of(t).strip()
                last = t
                b = line["bbox"]
                line["bbox"] = (b[0], min(b[1], t["bbox"][1]), max(b[2], t["bbox"][2]),
                                max(b[3], t["bbox"][3]))
                sizes[-1].append((len(text_of(t).strip()), t["size"]))
                big = max(big, t["size"])
                continue
            x0, y0, x1, y1 = t["bbox"]
            line = {"text": text_of(t).strip(), "bbox": (x0, y0, x1, y1), "y": t["p0"][1]}
            last = t
            lines.append(line)
            sizes.append([(len(text_of(t).strip()), t["size"])])
            big = t["size"]
    for line, its in zip(lines, sizes):
        # the size of most of the line's text (a word in another font, such
        # as a monospaced name, may be set larger)
        weight: dict[float, int] = {}
        for n, sz in its:
            weight[round(sz, 1)] = weight.get(round(sz, 1), 0) + n
        line["size"] = max(weight, key=lambda sz: (weight[sz], -sz))
    return lines


_HEAD_LEVEL_EMS = 0.3  # a caption's head on its line within 0.3 of a font size
_HEAD_GAP_EMS = 4      # within 4 font sizes after it


def _caption_head(ln: PageLine, m: re.Match[str], lines: list[PageLine]) -> PageLine:
    """The first line of a caption.  A label set apart from its text ("Figure
    1." in bold, a wide space, then the caption) forms a line of its own;
    when nothing follows the number, the text further along the same
    baseline is joined to it."""
    head: PageLine = {**ln, "parts": [ln]}
    if m.group(2).strip():
        return head
    s = max(ln["size"], 1e-6)
    # (the text after the label is one line already: only it is joined,
    # never a caption beyond it - 640000.640010-007's "Figure 5:" took the
    # rest of its line and then "Figure 6: ..." of the next column)
    for o in sorted(lines, key=lambda o: o["bbox"][0]):
        if o is not ln and abs(o["y"] - ln["y"]) < _HEAD_LEVEL_EMS * s and \
                0 <= o["bbox"][0] - head["bbox"][2] <= _HEAD_GAP_EMS * s:
            if _FIGURE_RE.match(o["text"]):
                break
            # (the joined line takes the size of most of its text: a label
            # set smaller, Employee_Retention_and_Turnover-239's 7.5 pt
            # "FIGURE 8.5" before 9.5 pt text, a line of its own since
            # ESEUR-161, must not stop the next line of the text)
            if len(o["text"]) > len(head["text"]):
                head["size"] = o["size"]
            head["text"] += " " + o["text"]
            b = head["bbox"]
            head["bbox"] = (b[0], min(b[1], o["bbox"][1]), max(b[2], o["bbox"][2]),
                            max(b[3], o["bbox"][3]))
            head["parts"].append(o)
            break
    return head


_CAPTION_OTHER_GAPS = 4        # a caption nearer another graph by 4 times
_CAPTION_OVERLAP = 0.5         # graphs over one another by half their width
_CAPTION_ABOVE_EMS = 0.5       # a caption from half a font size above the graph's bottom
_CAPTION_MIN_REACH_PT = 150.0  # within 150 pt below it (or twice its height)
_CAPTION_BETWEEN = 1.5         # plus 1.5 times the gap between graphs
_CAPTION_LINES = 40            # a caption has at most 40 lines
_CAPTION_SHORT_EMS = 3         # a short line (3 font sizes short) ends a paragraph
_CAPTION_SIZE = 0.15           # caption lines: sizes within 15%
_SPACING_LO = 0.8              # lines spaced 0.8 to 1.2 times the first spacing
_SPACING_HI = 1.2              # (the widest spacing)
_SPACING_MIN_EMS = 0.5         # or half a font size
_SPACING_MAX_EMS = 2.6         # to 2.6 font sizes apart


_CAPTION_TOP_EMS = 2    # a caption over its graph: its last line within 2 font sizes above the top (UCL_PhD_LusineTarkhanyan_2015-162: 1.2)
_CAPTION_TOP_LINES = 6  # its first line at most 6 font sizes higher (UCL_PhD_LusineTarkhanyan_2015-162: two lines)
_CAPTION_SIDE_EMS = 3   # a caption beside a graph starts within 3 font sizes right of it


def _tighter_below(ln: PageLine, dy: float, lines: list[PageLine]) -> bool:
    """Does a line of ln's size start where ln starts, below it by less
    than _SPACING_LO of dy (the step that led to ln)?"""
    s = max(ln["size"], 1e-6)
    return any(o is not ln and abs(o["size"] - ln["size"]) <= _CAPTION_SIZE * s and
               abs(o["bbox"][0] - ln["bbox"][0]) <= _SPACING_MIN_EMS * s and
               _SPACING_MIN_EMS * s < ln["y"] - o["y"] < _SPACING_LO * dy for o in lines)


_TAG_WORDS = 2   # ESEUR-161: a caption's last line of at most 2 words may be a link tag


def _link_tag(last: str, before: str) -> bool:
    """Is a caption's short last line a tag set under it rather than its
    text: at most _TAG_WORDS words with no end punctuation, after a line
    ending a sentence?  ESEUR's "Github–Local" (links to the data) under
    "... Data kindly provided by Duplichan."."""
    return len(last.split()) <= _TAG_WORDS and last[-1:] not in ".!?)]:;," and \
        before.rstrip().endswith((".", "!", "?"))


_SUBFIG_RE = re.compile(r"^\(?[a-z]\)")   # a sub-figure's label: "a)", "(b)"
_SUBFIG_LINES = 4      # a caption's paragraph followed down at most 4 lines
_SUBFIG_GAP_EMS = 3.0  # sub-figure labels within 3 font sizes under its last line


def _heads_subfigures(first: PageLine, lines: list[PageLine]) -> bool:
    """Does the caption starting with line `first` head sub-figures: a
    sub-figure's label ("a)", "(b)") within 3 font sizes under its last
    line (the lines of its size beginning at its left edge, each within 2
    font sizes of the one before)?  Then it is a caption set over its
    figure (UCL_PhD_LusineTarkhanyan_2015-162's Figure 8 over its three
    maps a), b), c)), not under the graph above it."""
    s = max(first["size"], 1e-6)
    bx0 = first["bbox"][0]
    last = first
    for _ in range(_SUBFIG_LINES):
        nxt = [q for q in lines if q is not last and abs(q["size"] - first["size"]) <= _CAPTION_SIZE * s and
               abs(q["bbox"][0] - bx0) <= 2 * s and 0 < last["bbox"][1] - q["bbox"][3] <= 2 * s]
        if not nxt:
            break
        last = max(nxt, key=lambda q: q["bbox"][3])
        if _SUBFIG_RE.match(last["text"].strip()):
            return True                 # (set right under it, at its left edge)
    return any(_SUBFIG_RE.match(q["text"].strip()) and 0 <= last["bbox"][1] - q["bbox"][3] <= _SUBFIG_GAP_EMS * s
               for q in lines)


def _caption_over(rect: Box, lines: list[PageLine], graph_rects: list[Box]) -> tuple[float, PageLine, re.Match[str]] | None:
    """(gap, first line, its match) of a caption set over the graph: a
    "Figure N" line across the graph's width, at most 6 font sizes above
    its top, whose paragraph's last line (lines of its size, beginning
    at its left edge, between it and the graph) ends within 2 font sizes
    above the top, and under no other graph within a caption's reach (the
    caption under a figure over this one is that figure's); else None.  The gap is from the last line to the top."""
    x0, _y0, x1, y1 = rect
    best = None
    for ln in lines:
        m = _FIGURE_RE.match(ln["text"])
        if not m or m.group(2)[:1] in (")", "]", ",", ";"):
            continue
        ln = _caption_head(ln, m, lines)
        bx0, by0, bx1, by1 = ln["bbox"]
        s = max(ln["size"], 1e-6)
        if bx1 <= x0 or bx0 >= x1 or by0 < y1 or by0 - y1 > _CAPTION_TOP_LINES * s:
            continue
        low = min([q["bbox"][1] for q in lines
                   if q is not ln and abs(q["size"] - ln["size"]) <= _CAPTION_SIZE * s and
                   abs(q["bbox"][0] - bx0) <= 2 * s and y1 <= q["bbox"][1] and q["bbox"][3] <= by0 + 1e-6] + [by0])
        gap = low - y1
        if gap > _CAPTION_TOP_EMS * s:
            continue
        if any(r != rect and r[2] > bx0 and r[0] < bx1 and by1 <= r[1] <= by1 + max(2.0 * (r[3] - r[1]), _CAPTION_MIN_REACH_PT)
               for r in graph_rects):
            continue        # (within reach under another graph: its caption)
        if best is None or gap < best[0]:
            best = (gap, ln, m)
    return best


def find_figure_caption(rect: Box, lines: list[PageLine], graph_rects: list[Box], where: CaptionPlace | None = None) -> tuple[str, str]:
    """(figure number, caption text) of the figure a graph belongs to: the
    nearest caption paragraph starting "Fig. N" / "Figure N" below the
    graph and across its width.  Other graphs of the same figure may lie in
    between (the caption goes below the whole figure), so the distance
    allowed grows by the height of each graph across the way.  ("", "")
    if none.  `where` (a dict), if given, gets "box": the box of the
    caption's first line."""
    x0, y0, x1, y1 = rect
    h = y1 - y0
    best = None
    side: tuple[float, PageLine, re.Match[str]] | None = None
    for ln in lines:
        m = _FIGURE_RE.match(ln["text"])
        if not m or m.group(2)[:1] in (")", "]", ",", ";"):
            continue                           # none, or a reference: "(see Fig. 2)."
        ln = _caption_head(ln, m, lines)
        bx0, by0_, bx1, by1 = ln["bbox"]
        gap = y0 - by1
        if bx1 <= x0 or bx0 >= x1:
            # (beside the graph, in the margin: a caption starting just
            # right of it, its first line level with its top or lower -
            # Bach-PhD-132's "Figure 5.9: Growth of data size ..." by its
            # graph's top right corner)
            d = bx0 - x1
            if 0 <= d <= _CAPTION_SIDE_EMS * ln["size"] and y0 <= by1 <= y1 + ln["size"] and \
                    not any(r != rect and r[0] >= x1 and r[2] <= bx0 and r[1] < by1 and by0_ < r[3] for r in graph_rects) and \
                    (side is None or d < side[0]):
                side = (d, ln, m)
            continue                           # not across the graph's width
        if any(r != rect and 0 <= by0_ - r[3] <= ln["size"] and _CAPTION_OTHER_GAPS * (by0_ - r[3]) <= gap and
               min(r[2], bx1) - max(r[0], bx0) >= _CAPTION_OVERLAP * min(r[2] - r[0], bx1 - bx0)
               for r in graph_rects):
            continue                           # the title of a graph below it
            # (VaskeBeaman2006-Lessonslearned-003: "Figure 1c. ..." over
            # Figure 1c, no caption of 1a above it)
        between = sum(r[3] - r[1] for r in graph_rects
                      if r != rect and r[3] <= y0 + 1 and r[1] >= by1 - 1 and
                      r[2] > bx0 and r[0] < bx1)
        if not (-_CAPTION_ABOVE_EMS * ln["size"] <= gap <= max(2.0 * h, _CAPTION_MIN_REACH_PT) + _CAPTION_BETWEEN * between):
            continue
        if best is None or gap < best[0]:
            best = (gap, ln, m)
    # (a caption over the graph, under no other graph within a caption's
    # reach, when there is none under it - Ernkvist_PhD-090's "FIGURE 22:
    # ..." - or the one under it is nearer and heads sub-figures of its
    # own: a thesis setting captions above its figures, UCL_PhD_
    # LusineTarkhanyan_2015-162's "Figure 7: Boxplot ..." over its box
    # plot, Figure 8's caption under it over three maps a), b), c); not
    # the caption of the figure above, ESEUR-intro's 1.19 over 1.20)
    over = _caption_over(rect, lines, graph_rects)
    if over is not None and (best is None or (over[0] < best[0] and _heads_subfigures(best[1], lines))):
        best = over
    if best is None:
        best = side
    if best is None:
        return "", ""
    _, first, m = best
    if where is not None:
        where["box"] = first["bbox"]
        where["boxes"] = [ln["bbox"] for ln in first.get("parts", [first])]
    s = max(first["size"], 1e-6)
    fm = _FIGURE_RE.match(first["text"])
    assert fm is not None                # (first was chosen because it matches)
    parts = [fm.group(2).strip()]
    prev = first
    spacing = None
    # the following lines of the paragraph: same size, same column, one
    # line spacing further down (the first step sets the spacing: single
    # or double spaced); a line ending well short of the column's right
    # edge ends the paragraph
    for _ in range(_CAPTION_LINES):
        if prev["bbox"][2] < first["bbox"][2] - _CAPTION_SHORT_EMS * s and prev is not first:
            break
        nxt = None
        for ln in lines:
            if ln is prev or ln in first["parts"] or abs(ln["size"] - first["size"]) > _CAPTION_SIZE * s:
                continue
            dy = prev["y"] - ln["y"]
            ok = _SPACING_LO * spacing < dy < _SPACING_HI * spacing if spacing else _SPACING_MIN_EMS * s < dy < _SPACING_MAX_EMS * s
            # the next line starts where the caption starts, ends where it
            # ends (justified, also with a hanging indent under the text
            # after "Figure 3.3:"), or is centred under it (a centred
            # caption): not a line of the right-hand column below a short
            # centred caption
            starts = abs(ln["bbox"][0] - first["bbox"][0]) <= 2 * s or \
                (abs(ln["bbox"][0] - prev["bbox"][0]) <= 2 * s and prev is not first) or \
                abs(ln["bbox"][2] - first["bbox"][2]) <= 2 * s
            centred = abs((ln["bbox"][0] + ln["bbox"][2]) / 2 -
                          (first["bbox"][0] + first["bbox"][2]) / 2) <= 2 * s
            if ok and ln["bbox"][0] < first["bbox"][2] and \
                    ln["bbox"][2] > first["bbox"][0] and \
                    ln["bbox"][0] >= first["bbox"][0] - 2 * s and (starts or centred) and \
                    (nxt is None or dy < nxt[0]):
                nxt = (dy, ln)
        if nxt is None or _FIGURE_RE.match(nxt[1]["text"]):
            break
        if spacing is None and _tighter_below(nxt[1], nxt[0], lines):
            # (the first line after the caption's first is set more
            # tightly below it: it starts a paragraph of the text, not the
            # caption's second line - 2310.07991-003's full-width "Figure
            # 1: ..." over two columns, the left one's first line 15.4 pt
            # below it and its next 11.0 pt further)
            break
        prev = nxt[1]
        spacing = spacing or nxt[0]
        parts.append(prev["text"].strip())
        if where is not None:
            where["boxes"].append(prev["bbox"])
    if len(parts) > 2 and _link_tag(parts[-1], parts[-2]) and \
            prev["bbox"][2] < first["bbox"][2] - _CAPTION_SHORT_EMS * s:
        parts.pop()
        if where is not None:
            where["boxes"].pop()
    caption = ""
    for p in parts:
        if caption.endswith("-") and p[:1].islower():
            caption = caption[:-1] + p         # a word hyphenated at the line end
        else:
            caption += (" " if caption else "") + p
    return m.group(1), caption
