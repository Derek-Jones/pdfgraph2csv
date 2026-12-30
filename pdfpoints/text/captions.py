"""The page's lines of text, and the figure captions among them."""

from __future__ import annotations

import bisect
import re
from typing import NamedTuple, TypedDict

from ..geometry import (
    exact_sum,
)
from ..model import Box, Pt, Text, text_of

_PARA_LINES = 2         # a paragraph's line: two lines above it
_LINE_NUMBER = re.compile(r"\d+\s")
_LINE_NUMBER_EMS = 3.0  # up to three font sizes before the line (1.8)
_PARA_GAP_EMS = 1.0     # each within a font size of the next
_PARA_SIZE_FRAC = 0.1   # in its size within 10%
_PARA_EDGE_EMS = 0.5    # starting where it starts, and of one width, within half a font size


def in_paragraph(t: Text, span: tuple[float, float], lines: list[PageLine]) -> bool:
    """Whether text t (on a line from span[0] to span[1]) ends a justified
    paragraph: two lines just above it (each within a font size of the
    next), in its size, starting where it starts and of one width with
    each other (Bach-PhD-132's body text over Figure 5.9, "analysis such
    as the discovery ... 14 TB as of 2016.", was taken for its title)."""
    s = t.size
    top, left = t.bbox[3], span[0]
    found: list[PageLine] = []
    for _ in range(_PARA_LINES):
        above = [ln for ln in lines if abs(ln["size"] - s) <= _PARA_SIZE_FRAC * s and
                 0 <= ln["bbox"][1] - top <= _PARA_GAP_EMS * s and
                 # (or a line number before it, set in the margin: Maj-Petr_PhD-154's "379 JavaScript be more")
                 (abs(ln["bbox"][0] - left) <= _PARA_EDGE_EMS * s or
                  bool(_LINE_NUMBER.match(ln["text"])) and 0 < left - ln["bbox"][0] <= _LINE_NUMBER_EMS * s)]
        if not above:
            return False
        ln = min(above, key=lambda u: u["bbox"][1] - top)
        found.append(ln)
        top = ln["bbox"][3]
    return all(abs(u["bbox"][2] - found[0]["bbox"][2]) <= _PARA_EDGE_EMS * s for u in found)


_SUPPLEMENT = r"(?:(?:Supplement(?:ary|al)|Suppl?\.|Extended Data)\s+)?"   # 1707.08356v2-018: "Supplementary Figure S6:"
FIGURE_RE = re.compile(rf"^\s*{_SUPPLEMENT}(?:Fig(?:ure)?|FIG(?:URE)?|fig(?:ure)?)\.?\s*((?:[A-Z]{{1,2}}\.?)?\d+(?:[.\-–]\d+)*[a-z]?)"
                        r"\s*(?:[.:|–—-]\s*)?(.*)$", re.DOTALL)


# a caption with a stop or colon after its number, and a line of prose
# that begins with a reference ("Figure 11 shows ...")
_POINTED_RE = re.compile(rf"^\s*{_SUPPLEMENT}(?:Fig(?:ure)?|FIG(?:URE)?)\.?\s*(?:S\.?)?\d+(?:[.\-–]\d+)*[a-z]?\s*[.:](?:\s|$)")
_REFERS_RE = re.compile(r"^\s*(?:Fig(?:ure)?|FIG(?:URE)?)\.?\s*\d+(?:[.\-–]\d+)*\s+[a-z]{2}")

_LINES_LEVEL_EMS = 0.3  # text lines: baselines within 0.3 of a font size
_SPACE_EMS = 0.15       # a gap over 0.15 of a font size is a space
_LINE_SIZE = 0.15       # ESEUR-161: items across a space join only within 15% in size
_LINE_OFF_EMS = 0.1      # or in another font and off its baseline by a tenth of a font size (ESEUR-227: 0.17)
_LINE_MARK_CHARS = 4    # (unless one has at most 4 characters: a script, a footnote mark)
_LINE_GUTTER_EMS = 0.5  # (and over half a font size apart, wider than a word space: ESEUR-161, 0.86)
_BRIDGE_EMS = 3.0       # ESEUR-161: a gap up to 3 font sizes filled by a stacked script
_BRIDGE_HOLE_EMS = 0.6   # (no hole over 0.6 of a font size: ESEUR-161, 4.2 pt = 0.53 between "to" and π)


class PageLine(TypedDict):
    """A line of the page's horizontal text (text_lines)."""
    text: str
    bbox: Box
    y: float                     # the baseline
    size: float                  # the size of most of its text


class CaptionHead(NamedTuple):
    """A caption's first line (_caption_head)."""
    line: PageLine               # the whole of it
    parts: list[PageLine]        # the lines joined into it


class CaptionPlace(TypedDict, total=False):
    """Where find_figure_caption found a caption: its first line's box and
    the boxes of all its lines."""
    box: Box
    boxes: list[Box]


def _other_size(a: Text, b: Text, gap: Pt) -> bool:
    """Are a and b, over _LINE_GUTTER_EMS apart (more than a word space),
    set in sizes over _LINE_SIZE apart, both longer than a script or
    mark?  Then they belong to two columns: ESEUR-161's 8 pt margin
    caption line "struction on ... val-" and the 10 pt body line "battery
    power). ..." 6.9 pt (0.86 em) right of it, 1.3 pt off its baseline.  A
    word in another font a space away stays (ESEUR-slowpages'
    "smoothScatter", cbook1_2-1507's "#include") - on its line: not the
    code beside the user's ESEUR-227's margin caption, 1.3 pt off it."""
    sa, sb = max(a.size, 1e-6), max(b.size, 1e-6)
    return gap > _LINE_GUTTER_EMS * min(sa, sb) and \
        (abs(sa - sb) > _LINE_SIZE * min(sa, sb) or a.font != b.font and abs(a.p0[1] - b.p0[1]) > _LINE_OFF_EMS * min(sa, sb)) and \
        len(text_of(a).strip()) > _LINE_MARK_CHARS and len(text_of(b).strip()) > _LINE_MARK_CHARS


def _stacked_bridge(box: Box, t: Text, row: list[Text], by_x: list[Text], xs: list[float]) -> list[Text]:
    """The items of other rows filling the gap between a line (box) and
    the next item t of its row, when the gap is up to _BRIDGE_EMS font
    sizes: small items over the line's height leaving no hole wider than
    _BRIDGE_HOLE_EMS - a stacked fraction such as ESEUR-161's caption "values close
    to π/2. Data ...", whose π and 2 sit above and below the baseline in
    rows of their own.  [] if they do not fill it."""
    s = max(t.size, 1e-6)
    x1, x0 = box[2], t.bbox[0]
    if x0 - x1 > _BRIDGE_EMS * s:
        return []
    lo = bisect.bisect_left(xs, x1 - _SPACE_EMS * s)
    hi = bisect.bisect_right(xs, x0)
    fill = [u for u in by_x[lo:hi]
            if not u.rotated and u.size < s and
            u.bbox[2] <= x0 + _SPACE_EMS * s and
            u.bbox[1] < box[3] and u.bbox[3] > box[1] and
            len(u.text.strip()) <= _LINE_MARK_CHARS and u not in row]
    if not any(u.p0[1] < t.p0[1] - _SPACE_EMS * s for u in fill):
        return []      # (no script below the baseline: a reference mark, "release.¹⁸⁶² Github-Local")
    reach = x1
    for u in sorted(fill, key=lambda u: u.bbox[0]):
        if u.bbox[0] - reach > _BRIDGE_HOLE_EMS * s:
            return []
        reach = max(reach, u.bbox[2])
    return fill if x0 - reach <= _BRIDGE_HOLE_EMS * s else []


def _stacked_text(items: list[Text]) -> str:
    """The text of a bridge: items one above another over the same x are
    a fraction (upper/lower), others follow left to right."""
    out: list[str] = []
    rest = sorted(items, key=lambda u: u.bbox[0])
    while rest:
        u = rest.pop(0)
        under = [v for v in rest if v.bbox[0] < u.bbox[2] and u.bbox[0] < v.bbox[2]]
        col = sorted([u] + under, key=lambda v: -v.p0[1])
        for v in under:
            rest.remove(v)
        out.append("/".join(v.text.strip() for v in col))
    return "".join(out)


def text_lines(texts: list[Text]) -> list[PageLine]:
    """The page's horizontal text as lines: items sharing a baseline are
    joined left to right, but not across a gap of more than one em (the
    gap between two columns of a page).  Each line: {text, bbox, size, y},
    where size is that of most of its text and y its baseline."""
    items = sorted((t for t in texts if not t.rotated and t.text.strip()),
                   key=lambda t: -t.p0[1])
    rows: list[list[Text]] = []
    cur: list[Text] = []
    for t in items:
        if cur and abs(cur[0].p0[1] - t.p0[1]) > _LINES_LEVEL_EMS * max(cur[0].size, 1e-6):
            rows.append(cur)
            cur = []
        cur.append(t)
    if cur:
        rows.append(cur)
    lines: list[PageLine] = []
    sizes: list[list[tuple[int, float]]] = []   # each line's (characters, size) of its items
    by_x = sorted(items, key=lambda t: t.bbox[0])
    xs = [t.bbox[0] for t in by_x]
    for row in rows:
        row.sort(key=lambda t: t.bbox[0])
        line: PageLine | None = None
        last: Text | None = None     # the line's last item
        big = 0.0        # the line's largest size (kept as it grows: a max over
        #                  all its items made a line of many items quadratic)
        for t in row:
            s = max(t.size, 1e-6)
            bridge: list[Text] = []
            if line is not None and last is not None and \
                    t.bbox[0] - line["bbox"][2] > 1.0 * max(s, big):
                bridge = _stacked_bridge(line["bbox"], t, row, by_x, xs)
            if line is not None and last is not None and \
                    (t.bbox[0] - line["bbox"][2] <= 1.0 * max(s, big) or bridge) and \
                    not _other_size(last, t, t.bbox[0] - line["bbox"][2]):
                gap = t.bbox[0] - line["bbox"][2]
                if bridge:
                    line["text"] += " " + _stacked_text(bridge)
                    gap = t.bbox[0] - max(u.bbox[2] for u in bridge)
                line["text"] += (" " if gap > _SPACE_EMS * s and not line["text"].endswith(" ")
                                 else "") + t.text.strip()
                last = t
                b = line["bbox"]
                line["bbox"] = (b[0], min(b[1], t.bbox[1]), max(b[2], t.bbox[2]),
                                max(b[3], t.bbox[3]))
                sizes[-1].append((len(t.text.strip()), t.size))
                big = max(big, t.size)
                continue
            x0, y0, x1, y1 = t.bbox
            line = {"text": t.text.strip(), "bbox": (x0, y0, x1, y1), "y": t.p0[1], "size": t.size}
            last = t
            lines.append(line)
            sizes.append([(len(t.text.strip()), t.size)])
            big = t.size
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


def _caption_head(ln: PageLine, m: re.Match[str], lines: list[PageLine]) -> CaptionHead:
    """The first line of a caption.  A label set apart from its text ("Figure
    1." in bold, a wide space, then the caption) forms a line of its own;
    when nothing follows the number, the text further along the same
    baseline is joined to it."""
    head = ln.copy()
    if m.group(2).strip():
        return CaptionHead(head, [ln])
    s = max(ln["size"], 1e-6)
    # (the text after the label is one line already: only it is joined,
    # never a caption beyond it - 640000.640010-007's "Figure 5:" took the
    # rest of its line and then "Figure 6: ..." of the next column)
    for o in sorted(lines, key=lambda o: o["bbox"][0]):
        if o is not ln and abs(o["y"] - ln["y"]) < _HEAD_LEVEL_EMS * s and \
                0 <= o["bbox"][0] - head["bbox"][2] <= _HEAD_GAP_EMS * s:
            if FIGURE_RE.match(o["text"]):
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
            return CaptionHead(head, [ln, o])
    return CaptionHead(head, [ln])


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
_CAPTION_TOP_ALONE_EMS = 3   # within 3 where the label has a line of its own (2023-78840-001-010: 2.1)
_CAPTION_LETTERED_EMS = 3   # over a plot's lettered title within 3 of its size (AER-2022-0522_app-094: 2.1)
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


SUBFIG_LABEL = r"\s*(?:\(?[a-z]\)|\[(?:[a-z]|[ivx]+)\])"   # a sub-figure's label: "a)", "(b)", "[iv]" (King_PhD-248)
SUBFIG_RE = re.compile(SUBFIG_LABEL)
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
        if SUBFIG_RE.match(last["text"].strip()):
            return True                 # (set right under it, at its left edge)
    return any(SUBFIG_RE.match(q["text"].strip()) and 0 <= last["bbox"][1] - q["bbox"][3] <= _SUBFIG_GAP_EMS * s
               for q in lines)


def _caption_over(rect: Box, lines: list[PageLine], graph_rects: list[Box]) -> tuple[float, CaptionHead, re.Match[str]] | None:
    """(gap, first line, its match) of a caption set over the graph: a
    "Figure N" line across the graph's width, at most 6 font sizes above
    its top, whose paragraph's last line (lines of its size, beginning
    at its left edge, between it and the graph) ends within 2 font sizes
    above the top, and under no other graph within a caption's reach (the
    caption under a figure over this one is that figure's); else None.  The gap is from the last line to the top."""
    x0, _y0, x1, y1 = rect
    best = None
    for line in lines:
        m = FIGURE_RE.match(line["text"])
        if not m or m.group(2)[:1] in (")", "]", ",", ";"):
            continue
        ln, joined = _caption_head(line, m, lines)
        bx0, by0, bx1, by1 = ln["bbox"]
        s = max(ln["size"], 1e-6)
        # (a label on a line of its own is as wide as the line under it: the
        # APA style's "Figure 3" over its title, 2023-78840-001-010)
        alone = not m.group(2).strip() and len(joined) == 1
        if alone:
            bx1 = max([q["bbox"][2] for q in lines if q is not ln and abs(q["size"] - ln["size"]) <= _CAPTION_SIZE * s and
                       abs(q["bbox"][0] - bx0) <= s and 0 <= by0 - q["bbox"][3] <= s] + [bx1])
        if bx1 <= x0 or bx0 >= x1 or by0 < y1 or by0 - y1 > _CAPTION_TOP_LINES * s:
            continue
        low = min([q["bbox"][1] for q in lines
                   if q is not ln and abs(q["size"] - ln["size"]) <= _CAPTION_SIZE * s and
                   abs(q["bbox"][0] - bx0) <= 2 * s and y1 <= q["bbox"][1] and q["bbox"][3] <= by0 + 1e-6] + [by0])
        gap = low - y1
        # (from the top of the plot's own title, set smaller, when one stands
        # between: cheyette2024limited-010-12's "Human estimation data" under
        # Figure 8's caption)
        roof = max([q["bbox"][3] for q in lines if q["size"] < (1 - _CAPTION_SIZE) * ln["size"] and 0 <= q["bbox"][1] - y1 <= q["size"] and
                    q["bbox"][0] < x1 and q["bbox"][2] > x0 and q["bbox"][3] <= low], default=y1)
        # (or in its size and lettered: AER-2022-0522_app-094's "(a) Software
        # per Unit of Labor" under "Figure OA.11: ...")
        roof = max([q["bbox"][3] for q in lines if SUBFIG_RE.match(q["text"]) and 0 <= q["bbox"][1] - y1 <= _CAPTION_LETTERED_EMS * q["size"] and
                    q["bbox"][0] < x1 and q["bbox"][2] > x0 and q["bbox"][3] <= low], default=roof)
        if low - roof > (_CAPTION_TOP_ALONE_EMS if alone else _CAPTION_TOP_EMS) * s:
            continue
        if any(r != rect and r[2] > bx0 and r[0] < bx1 and by1 <= r[1] <= by1 + max(2.0 * (r[3] - r[1]), _CAPTION_MIN_REACH_PT)
               for r in graph_rects):
            continue        # (within reach under another graph: its caption)
        if best is None or gap < best[0]:
            best = (gap, CaptionHead(ln, joined), m)
    return best


def find_figure_caption(rect: Box, lines: list[PageLine], graph_rects: list[Box], where: CaptionPlace | None = None) -> tuple[str, str]:
    """(figure number, caption text) of the figure a graph belongs to: the
    nearest caption paragraph starting "Fig. N" / "Figure N" below the
    graph and across its width.  Other graphs of the same figure may lie in
    between (the caption goes below the whole figure), so the distance
    allowed grows by the height of each graph across the way.  ("", "")
    if none.  `where` (a dict), if given, gets "box": the box of the
    caption's first line.  On a page with captions that have a stop after
    their number, "Figure 11 shows ..." begins a line of prose
    (electronics-11-03827-017)."""
    x0, y0, x1, y1 = rect
    h = y1 - y0
    pointed = any(_POINTED_RE.match(ln["text"]) for ln in lines)
    best = None
    side: tuple[float, CaptionHead, re.Match[str]] | None = None
    for line in lines:
        m = FIGURE_RE.match(line["text"])
        if not m or m.group(2)[:1] in (")", "]", ",", ";") or (pointed and _REFERS_RE.match(line["text"])):
            continue                           # none, or a reference: "(see Fig. 2)."
        ln, joined = _caption_head(line, m, lines)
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
                side = (d, CaptionHead(ln, joined), m)
            continue                           # not across the graph's width
        if any(r != rect and 0 <= by0_ - r[3] <= ln["size"] and _CAPTION_OTHER_GAPS * (by0_ - r[3]) <= gap and
               min(r[2], bx1) - max(r[0], bx0) >= _CAPTION_OVERLAP * min(r[2] - r[0], bx1 - bx0)
               for r in graph_rects):
            continue                           # the title of a graph below it
            # (VaskeBeaman2006-Lessonslearned-003: "Figure 1c. ..." over
            # Figure 1c, no caption of 1a above it)
        between = exact_sum(r[3] - r[1] for r in graph_rects
                      if r != rect and r[3] <= y0 + 1 and r[1] >= by1 - 1 and
                      r[2] > bx0 and r[0] < bx1)
        if not (-_CAPTION_ABOVE_EMS * ln["size"] <= gap <= max(2.0 * h, _CAPTION_MIN_REACH_PT) + _CAPTION_BETWEEN * between):
            continue
        if best is None or gap < best[0]:
            best = (gap, CaptionHead(ln, joined), m)
    # (a caption over the graph, under no other graph within a caption's
    # reach, when there is none under it - Ernkvist_PhD-090's "FIGURE 22:
    # ..." - or the one under it is nearer and heads sub-figures of its
    # own: a thesis setting captions above its figures, UCL_PhD_
    # LusineTarkhanyan_2015-162's "Figure 7: Boxplot ..." over its box
    # plot, Figure 8's caption under it over three maps a), b), c); not
    # the caption of the figure above, ESEUR-intro's 1.19 over 1.20)
    over = _caption_over(rect, lines, graph_rects)
    if over is not None and (best is None or (over[0] < best[0] and _heads_subfigures(best[1].line, lines))):
        best = over
    if best is None:
        best = side
    if best is None:
        return "", ""
    _, (first, joined), m = best
    if where is not None:
        where["box"] = first["bbox"]
        where["boxes"] = [ln["bbox"] for ln in joined]
    s = max(first["size"], 1e-6)
    fm = FIGURE_RE.match(first["text"])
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
        for row in lines:
            if row is prev or row in joined or abs(row["size"] - first["size"]) > _CAPTION_SIZE * s:
                continue
            dy = prev["y"] - row["y"]
            ok = _SPACING_LO * spacing < dy < _SPACING_HI * spacing if spacing else _SPACING_MIN_EMS * s < dy < _SPACING_MAX_EMS * s
            # the next line starts where the caption starts, ends where it
            # ends (justified, also with a hanging indent under the text
            # after "Figure 3.3:"), or is centred under it (a centred
            # caption): not a line of the right-hand column below a short
            # centred caption
            starts = abs(row["bbox"][0] - first["bbox"][0]) <= 2 * s or \
                (abs(row["bbox"][0] - prev["bbox"][0]) <= 2 * s and prev is not first) or \
                abs(row["bbox"][2] - first["bbox"][2]) <= 2 * s
            centred = abs((row["bbox"][0] + row["bbox"][2]) / 2 -
                          (first["bbox"][0] + first["bbox"][2]) / 2) <= 2 * s
            if ok and row["bbox"][0] < first["bbox"][2] and \
                    row["bbox"][2] > first["bbox"][0] and \
                    row["bbox"][0] >= first["bbox"][0] - 2 * s and (starts or centred) and \
                    (nxt is None or dy < nxt[0]):
                nxt = (dy, row)
        # (nor a plot's lettered title: AER-2022-0522_app-094)
        if nxt is None or FIGURE_RE.match(nxt[1]["text"]) or best is over and SUBFIG_RE.match(nxt[1]["text"]):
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
