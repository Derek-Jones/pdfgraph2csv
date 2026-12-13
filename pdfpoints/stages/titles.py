"""Graph titles and descriptions: titles over pairs of panels, captions
shared along a row, and each graph described (title, figure, caption,
turn) once the page's symbols are known.
"""

from __future__ import annotations

import re
import sys
from collections.abc import Sequence
from typing import cast

from ..geometry import height, overlap_area, rect_area
from ..graphs import graph_rotation
from ..model import Box, GraphGeometry, GraphOut, GraphText, Symbol, Text, text_of
from ..page import Page
from ..parts import parts_of
from ..text.titles import CaptionPlace, find_figure_caption, text_lines

_PAIR_GAP_FRAC = 0.1  # a pair of graphs side by side within a tenth of their width


_LEFT_PAIR_GAP_FRAC = 0.5  # a pair under a flush-left title: a gap under half their width


def share_pair_titles(graphs: list[GraphText], texts: list[Text], symbols: list[Symbol], *, page: Page) -> None:
    """Two panels side by side under one title, centred over the pair
    (Seongmin-PhD-044: "commons-cli criterion5" over its deleted-lines and
    time panels): graphs left without a title look for one over the union
    of their box and a neighbour's of the same height (to 2 pt) a little
    way off (a gap under a tenth of their width); both take it."""
    from ..text.titles import find_title
    for g in graphs:
        if g["title"] or g["rot"]:
            continue
        x0, y0, x1, y1 = g["rect"]
        for o in graphs:
            if o is g or o["rot"] or o["title"]:
                continue
            ox0, oy0, ox1, oy1 = o["rect"]
            gap = max(ox0 - x1, x0 - ox1)
            if abs(oy0 - y0) > 2 or abs(oy1 - y1) > 2 or not 0 <= gap < _PAIR_GAP_FRAC * min(x1 - x0, ox1 - ox0):
                continue
            title = find_title((min(x0, ox0), min(y0, oy0), max(x1, ox1), max(y1, oy1)),
                               texts, symbols, page=page)
            # (the figure's caption is no title, as in describe_graphs:
            # 2401.16228v1-004's "Figure 2: Causes of parsing errors ...")
            fig = g.get("figure") or o.get("figure")
            if title and fig and re.match(rf"(?i)\s*fig(ure|\.)?\s*{re.escape(fig)}\b", title):
                continue
            if title:
                g["title"] = o["title"] = title
                break
    # (a title flush left over a pair, found by the left panel alone, is
    # the right one's too when the pair's union finds it: 2411.16433v1-
    # 066's "A. Core" over its PO and DO charts)
    for g in graphs:
        if not g["title"] or g["rot"]:
            continue
        x0, y0, x1, y1 = g["rect"]
        for o in graphs:
            ox0, oy0, ox1, oy1 = o["rect"]
            if o is g or o["rot"] or o["title"] or abs(oy0 - y0) > 2 or abs(oy1 - y1) > 2 or \
                    not 0 <= ox0 - x1 < _LEFT_PAIR_GAP_FRAC * min(x1 - x0, ox1 - ox0):
                continue
            if find_title((x0, min(y0, oy0), ox1, max(y1, oy1)), texts, symbols, page=page) == g["title"]:
                o["title"] = g["title"]



_ROW_LEVEL_FRAC = 0.8  # graphs in a row: overlapping up the page by 80% of the smaller


def _share_row_captions(graphs: list[GraphText]) -> None:
    """A graph with no caption beside graphs of a figure in a row with it
    (overlapping up the page by 80% of the smaller height, the figure the
    only one of the row) takes their figure and caption: the caption
    starts under the left panels (s41586-025-09215-4-005's Fig. 4, its
    panel c over the caption's second column)."""
    for g in graphs:
        if g.get("figure"):
            continue
        y0, y1 = g["rect"][1], g["rect"][3]
        row = [h for h in graphs if h is not g and h.get("figure") and
               min(y1, h["rect"][3]) - max(y0, h["rect"][1]) >=
               _ROW_LEVEL_FRAC * min(y1 - y0, height(h["rect"]))]
        if row and len({(h["figure"], h["caption"]) for h in row}) == 1:
            g["figure"], g["caption"] = row[0]["figure"], row[0]["caption"]


_INNER_TOP_EMS = 2.0     # a title inside a plot: its top within 2 font sizes of the plot's top (0609184v2-003)
_INNER_KEY_EMS = 3.0     # no mark within 3 font sizes before it
_INNER_RIGHT_EMS = 2.0   # its end within 2 font sizes of the plot's right side
_INNER_LEVEL_EMS = 0.6   # level with its middle (within 0.6 of a font size): a legend key
_INNER_LINE_EMS = 1.5    # nor a line of words under it within 1.5 font sizes


def _inner_title(g: GraphGeometry, texts: list[Text], symbols: list[Symbol], *, page: Page) -> str:
    """A graph's title set inside its plot at the top (0609184v2-003's six
    worm panels, "LoveLetter" ... "W32/Ska" in their top right corners):
    the one line of words in the plot whose top lies within 2 font sizes
    of the plot's top and whose end lies within 2 of its right side, on
    the plot (in no filled box under half its height), not a number, with no mark (a legend key) within
    3 font sizes before it, level with its middle, and no other line of words under it within 1.5
    font sizes (a legend's entries come in lines with keys).  "" when
    there is none, or more than one."""
    x0, y0, x1, y1 = g["rect"]
    cand = [t for t in texts if text_of(t).strip() and not t.get("rotated") and t.get("value") is None and
            x0 < t["bbox"][0] and t["bbox"][2] < x1 and y0 < t["bbox"][1] and t["bbox"][3] <= y1 and
            y1 - t["bbox"][3] <= _INNER_TOP_EMS * (t.get("size") or 1.0)]
    if len(cand) != 1:
        return ""
    # (in the top right corner, its end within 2 font sizes of the plot's
    # right side: a panel letter stands top left, a note anywhere)
    if x1 - cand[0]["bbox"][2] > _INNER_RIGHT_EMS * (cand[0].get("size") or 1.0):
        return ""
    # (and on the plot, not in a filled box: a facet strip inside the box
    # of a grid's top right panel - Liyanage_PhD-051's "zlib")
    if page.drawn is not None and any(
            r["fill"] is not None and r["box"][0] <= cand[0]["center"][0] <= r["box"][2] and
            r["box"][1] <= cand[0]["center"][1] <= r["box"][3] and height(r["box"]) < 0.5 * (y1 - y0)
            for r in parts_of(page).rects):
        return ""
    t = cand[0]
    size = t.get("size") or 1.0
    b = t["bbox"]
    mid = (b[1] + b[3]) / 2
    if any(b[0] - _INNER_KEY_EMS * size <= q["cx"] < b[0] and abs(q["cy"] - mid) <= _INNER_LEVEL_EMS * size
           for q in symbols):
        return ""
    if any(u is not t and text_of(u).strip() and b[1] - _INNER_LINE_EMS * size <= u["bbox"][3] < b[1] and
           u["bbox"][0] < b[2] and b[0] < u["bbox"][2] for u in texts):
        return ""
    return text_of(t).strip()


_SPAN_GAP_EMS = 1.5    # names over a plot's columns: within 1.5 font sizes above its top (3030207.3030221-007)
_SPAN_LEVEL_EMS = 0.3  # on one level, within 0.3 of a size (3030207.3030221-007)
_SPAN_COLS_MIN = 2     # each over two columns or more, centres two column steps apart (3030207.3030221-007)
_SPAN_NAMES_MIN = 2    # two names or more (3030207.3030221-007)
_SPAN_APART_EMS = 1.0  # a font size or more apart (3030207.3030221-007: 2 or more; 2411.16433v1-066's heading, a space)
_SPAN_TILED = 0.5      # a plot half covered by a heat map's tiles: names over the tiles (3030207.3030221-007)


def _top_spans(g: GraphGeometry, texts: list[Text], tile_boxes: Sequence[Box] = ()) -> tuple[list[tuple[float, float, str]], set[int]]:
    """Names set over groups of a plot's category columns (3030207.3030221-
    007: "populate", "iterate" ... "copy" over five size columns each of
    the Excel tables): with category x names below, two or more words on
    one level (within 0.3 of a font size) just above the plot's top (within
    1.5 sizes; over a heat map's tiles, for a plot half covered by them),
    a font size or more apart, not numbers, their middles within the plot's width and two
    column steps apart or more, no word between them on that level.  Each
    name spans its columns: from halfway to the name before to halfway to
    the next (the plot's sides at the ends).  Returns ([(from, to, name)],
    the words' ids), or ([], set())."""
    xm = g["x"]["map"]
    if xm["kind"] != "nominal" or g["x"]["pos"] > (g["rect"][1] + g["rect"][3]) / 2:   # (the names below)
        return [], set()
    cols = sorted(c for c, _ in xm["ticks"])
    if len(cols) < 2 * _SPAN_COLS_MIN:
        return [], set()
    step = min(b - a for a, b in zip(cols, cols[1:]))
    x0, _y0, x1, y1 = g["rect"]
    # (a heat map's names stand over its tiles, within the frame its y line
    # may draw round them and their heading row)
    for b in tile_boxes:
        if overlap_area(b, g["rect"]) >= _SPAN_TILED * rect_area(g["rect"]):
            x0, x1, y1 = max(x0, b[0]), min(x1, b[2]), min(y1, b[3])   # (not the rows' heading beside them)
    over = [t for t in texts if text_of(t).strip() and not t.get("rotated") and t.get("value") is None and
            0 <= t["bbox"][1] - y1 <= _SPAN_GAP_EMS * (t.get("size") or 1.0) and x0 <= t["center"][0] <= x1]
    if len(over) < _SPAN_NAMES_MIN:
        return [], set()
    base = min(t["bbox"][1] for t in over)
    row = sorted((t for t in over if abs(t["bbox"][1] - base) <= _SPAN_LEVEL_EMS * (t.get("size") or 1.0)),
                 key=lambda t: t["center"][0])
    # (names set apart, a font size or more between them: not the words of
    # a heading - 2411.16433v1-066's "B. w-PE(DO) (s-PE: 1.32)")
    if len(row) < _SPAN_NAMES_MIN or len(row) != len(over) or \
            any(b["center"][0] - a["center"][0] < _SPAN_COLS_MIN * step or
                b["bbox"][0] - a["bbox"][2] < _SPAN_APART_EMS * (a.get("size") or 1.0) for a, b in zip(row, row[1:])):
        return [], set()
    cuts = [x0] + [(a["center"][0] + b["center"][0]) / 2 for a, b in zip(row, row[1:])] + [x1]
    return ([(cuts[i], cuts[i + 1], text_of(t).strip()) for i, t in enumerate(row)], {id(t) for t in row})


def _figure_order(no: str) -> tuple[int, ...]:
    """A figure number's parts as numbers, for order: "3.12" -> (3, 12)."""
    return tuple(int(p) for p in re.findall(r"\d+", no))


_BAND_CENTRE_FRAC = 0.1  # a band's name centred in it within 10% of its width
_BAND_LINE_EMS = 1.5     # its lines within 1.5 font sizes of each other


def _band_title(g: GraphGeometry, texts: list[Text]) -> str:
    """The name of a band of a frame divided into stacked bands
    (graphs.bands): the one block of lines of words (each within 1.5 font
    sizes of the one above) inside its plot whose lines are each centred in
    it, within 10% of its width (w11093-031's "Total reallocation (right
    scale)", "(Entry+Exit)/2 (left scale)", "Target value (right scale)";
    not the arrows' notes "Electrification" and "IT", off centre).  "" when
    there is none, or more than one."""
    x0, y0, x1, y1 = g["rect"]
    mid = (x0 + x1) / 2
    words = [t for t in texts if text_of(t).strip() and not t.get("rotated") and t.get("value") is None and
             x0 < t["bbox"][0] and t["bbox"][2] < x1 and y0 < t["bbox"][1] and t["bbox"][3] < y1]
    lines: list[list[Text]] = []
    for t in sorted(words, key=lambda t: -t["center"][1]):
        for ln in lines:
            if abs(ln[0]["center"][1] - t["center"][1]) <= 0.5 * (t.get("size") or 1.0):
                ln.append(t)
                break
        else:
            lines.append([t])
    centred = [ln for ln in lines
               if abs((min(t["bbox"][0] for t in ln) + max(t["bbox"][2] for t in ln)) / 2 - mid) <= _BAND_CENTRE_FRAC * (x1 - x0)]
    blocks: list[list[list[Text]]] = []
    for ln in centred:                  # (top down)
        size = ln[0].get("size") or 1.0
        if blocks and min(t["bbox"][1] for t in blocks[-1][-1]) - max(t["bbox"][3] for t in ln) <= _BAND_LINE_EMS * size:
            blocks[-1].append(ln)
        else:
            blocks.append([ln])
    if len(blocks) != 1:
        return ""
    return " ".join(text_of(t).strip() for ln in blocks[0] for t in sorted(ln, key=lambda t: t["bbox"][0]))


def _share_grid_captions(graphs: list[GraphText]) -> None:
    """The cells of a facet grid with no caption take the one figure and
    caption its other cells found: the grid is one graph (ICSE24_
    Extrapolation-009's figure 7a: its bottom left panel, over the
    sub-caption "(a) ...", found none, and so no share of the legend
    its figure's top panel holds)."""
    grids: dict[str, list[GraphText]] = {}
    for g in graphs:
        if (f := g.get("facet")) is not None:
            grids.setdefault(f["grid"], []).append(g)
    for cells in grids.values():
        found = {(g["figure"], g["caption"]) for g in cells if g.get("figure")}
        if len(found) == 1:
            fig, cap = next(iter(found))
            for g in cells:
                if not g.get("figure"):
                    g["figure"], g["caption"] = fig, cap


def for_output(graphs: list[GraphText]) -> list[GraphOut]:
    """The described graphs as the chart and naming steps see them: the
    same dicts (GraphOut adds only optional keys)."""
    return cast("list[GraphOut]", graphs)


def describe_graphs(geometry: list[GraphGeometry], texts: list[Text], symbols: list[Symbol], first_no: int, debug: bool, *,
                    page: Page) -> list[GraphText]:
    """Number, title, figure number and caption, and orientation of each
    graph (for the -meta file; the orientation also decides which axis
    gives x and which y): the graphs as GraphText records - the same
    list of the same dicts, given the keys GraphText requires but the
    tool, which the caller sets before the titles and tools stage ends
    (pipeline._graph_rows, _chart_rows: checked there with
    PDFPOINTS_CHECK_MODEL).  Only this stage turns a GraphGeometry into a
    GraphText."""
    lines = None
    # (the same list, so that the page index's answers for it - which graph
    # each symbol is in - still hold: graphs.lookup)
    graphs = cast("list[GraphText]", geometry)
    for no, g in enumerate(graphs, first_no):
        g["no"] = no
        spans, used = _top_spans(g, texts, parts_of(page).tile_boxes if page.drawn is not None else ())
        if spans:
            g["x_top_spans"] = spans
        g["rot"], g["title"] = graph_rotation(g, [t for t in texts if id(t) not in used] if used else texts,
                                              symbols, page=page)
        if not g["title"] and not g["rot"]:
            g["title"] = _inner_title(g, texts, symbols, page=page)
        if not g["title"] and "stacked_band_graphs" in g.get("made_by", ""):
            g["title"] = _band_title(g, texts)
        if lines is None:
            lines = text_lines(texts)
        where: CaptionPlace = {}
        g["figure"], g["caption"] = find_figure_caption(g["rect"], lines, page.graph_facts.graph_rects, where)
        if "box" in where:
            g["caption_box"] = where["box"]
        if g["figure"] and g["title"] and re.match(
                r"(?i)\s*fig(ure|\.)?\s*{}\b".format(re.escape(g["figure"])), g["title"]):
            g["title"] = ""     # the caption below, taken for want of a title: not one
        elif g["title"] and (m := re.match(r"(?i)\s*fig(?:ure|\.)?\s*(\d[\d.]*)", g["title"])) and \
                g["figure"] and _figure_order(m.group(1)) < _figure_order(g["figure"]):
            # (the caption of an earlier figure, the one above, over it:
            # Fuchs_PhD-062's "Figure 3.12: ..." over Figure 3.13; a later
            # one's or a sub-figure's may stand as a title - 3485513-020,
            # VaskeBeaman2006-Lessonslearned-003)
            g["title"] = ""
        if g.get("facet"):
            # (a facet grid's cell: the grid's title, not its strip's name)
            g["title"] = g["facet"]["title"]
        if g["rot"]:
            # turned graph: the axis running across the page carries the
            # data y values, the one running up/down the page the x values
            g["x"], g["y"] = g["y"], g["x"]
            if "x2" in g or "y2" in g:            # a second scale follows its axis
                x2, y2 = g.pop("x2", None), g.pop("y2", None)
                if y2 is not None:
                    g["x2"] = y2
                if x2 is not None:
                    g["y2"] = x2
        if debug:
            print(f'[debug] graph {no} title: {g["title"]!r} rotation: {g["rot"]}',
                  file=sys.stderr)
            if g["figure"]:
                print(f'[debug] graph {no} figure {g["figure"]}: {g["caption"]!r}',
                      file=sys.stderr)
    _share_row_captions(graphs)
    _share_grid_captions(graphs)
    return graphs
