"""The extraction pipeline: for every page, draw it, read its text, find
axes and graphs, find the markers (or bars / line vertices), name their
series from the legends and map each point through its graph's axes.
"""

import collections
import math
import re
import sys
import time

from .read import memory
from .axes import drop_duplicate_axes, drop_scattered_tick_axes, find_axes
from .charts.assemble import add_bars_and_lines
from .charts.valuecol import value_column
from .naming.datalabels import add_data_labels
from .naming.endnames import series_end_names
from .read.document import Document, has_vector_graphics
from .charts.errbars import find_error_bars, lone_capped_bars
from .marks.fragments import rebuild_fragmented_circles
from .geometry import fmt_rect, median
from .naming.barlist import bar_list_labels, category_value
from .charts.colourbar import add_heat_tiles, heatmap_values
from .graphs import (
    build_page_graphs,
    forget_graphs,
    graph_for_symbol,
    graph_rotation,
    set_graph_backgrounds)
from .graphs.lookup import clip_graph
from .marks.image_marks import image_symbols
from .read.interpreter import Interpreter
from .text.labels import apply_axis_multipliers, resolve_shared_labels
from .naming.legend import SeriesNamer, find_page_legend, patch_swatches
from .output.meta import graph_meta
from .model import CHECKING, check_records
from .graphs.nongraphs import axis_labels, text_boxes
from .page import Page
from .parts import parts_of, untiled
from .text.normalise import normalise_page
from .output.rows import legend_looks, make_rows, marker_sized, name_box_slots, reportable
from .rules import Context, Rule, Tracer, run_rules
from .read.styles import guess_tool
from .marks.filters import (
    add_dash_markers,
    drop_arrowheads,
    drop_box_dashes,
    drop_corner_ticks,
    drop_diagram_icons,
    drop_covered_bits,
    drop_foreign_crowds,
    drop_hidden_dots,
    drop_highlight_boxes,
    drop_lone_turned,
    drop_marker_faces,
    drop_outline_rings,
    drop_pattern_dashes,
    drop_plot_backgrounds,
    drop_rule_joints,
    drop_specks,
    drop_symbols_in_prose,
    fill_circles_under_dots,
    forget_dashes,
    mark_legend_frames,
    merge_crossed_squares)
from .marks.symbols import find_symbols
from .text.items import join_subscripts, split_numbers
from .text.titles import find_figure_caption, text_lines
from .read.tools import PathsByX, graph_tool
from .graphs.twin_axes import axis_title, twin_axes, warn_twin_unsure


class Options:
    """What to report (from the command line)."""

    def __init__(self, inside_only=False, max_frac=0.1, debug=False, exclude_legend=False,
                 errbars=False, heatmap=False):
        self.inside_only = inside_only        # drop symbols outside the axes box
        self.max_frac = max_frac              # largest marker, as part of the plot
        self.debug = debug                    # axis details on stderr
        self.exclude_legend = exclude_legend  # drop legend-key markers
        self.errbars = errbars                # low/high ends of error bars
        self.heatmap = heatmap                # markers valued by a colour bar


def extract(pdf_path, pages=None, inside_only=False, max_frac=0.1, debug=False,
            exclude_legend=False, password=b"", info=None, errbars=False, heatmap=False,
            progress=None):
    """Return the data point rows of a PDF file (one rows.Row per point, read like a dict).
    `pages` limits the work to a set of page numbers.  If `info` is a dict
    it receives 'graphs' (number of graphs found), 'warnings' and
    'out_of_memory' (the pages skipped because memory ran out: each is
    reported on stderr at once, and the next page is tried - memory.py).
    `progress`, if given, is called with each page number before the page
    is processed and the seconds since this call began (--progress)."""
    start = time.monotonic()
    with open(pdf_path, "rb") as f:
        pdf = Document(f.read(), password)
    opts = Options(inside_only, max_frac, debug, exclude_legend, errbars, heatmap)
    if info is None:
        info = {}
    info["graphs"] = 0
    info["warnings"] = pdf.warnings
    info["out_of_memory"] = []
    rows = []
    memory.reserve()
    for pno, page in enumerate(pdf.pages(), 1):
        if not pages or pno in pages:
            if progress:
                progress(pno, time.monotonic() - start)
            out_of_memory = False
            try:
                # (a page painting no path holds no graph: not drawn at all)
                if not has_vector_graphics(page):
                    if opts.debug:
                        print("[debug] page %d: no vector graphics, skipped" % pno, file=sys.stderr)
                    continue
                rows += extract_page(pdf, pno, page, opts, info)
            except MemoryError:
                # (the page's data goes with the traceback when this block
                # ends; the reserve lets the report be made meanwhile)
                memory.release()
                out_of_memory = True
            except Exception as e:     # a bug must not lose the other pages
                if opts.debug:
                    raise
                pdf.warn("page %d could not be analysed (%s: %s)" % (pno, type(e).__name__, e))
            finally:
                # graph lookups cached for the page hold on to its graphs (and
                # results cached on its subpaths): let them go
                forget_graphs()
                forget_dashes()
                pdf.forget_page()
            if out_of_memory:
                # reported at once, not with the other warnings at the end:
                # the next page may run out too
                memory.release()
                info["out_of_memory"].append(pno)
                print("warning: page %d ran out of memory and was skipped" % pno, file=sys.stderr, flush=True)
                memory.reserve()
    return rows


_LEVEL_DEG = 10       # text within 10 degrees of a direction reads that way
_TURN_MIN_CHARS = 60  # a page is turned with 60 characters or more read one way
_TURN_SHARE = 0.6     # 60% of them
_TURN_OVER = 3        # three times as many as any other way


_SCAN_COVER = 0.9  # a scan: one picture over 90% of the page or more


def scanned_page(it, pdf_page):
    """Is the page a scan with recognised text: one picture over 90% of
    the page or more, and text only in invisible mode (Tr 3, laid over the
    picture by OCR)?  Its vector strokes, if any, are lines traced from the
    scan by the OCR program (Adobe Acrobat's Paper Capture: 1953-02_#03-096,
    four scanned graphs, 177 strokes along pieces of their grid lines),
    which made a graph of a few grid pieces and the OCR's garbled words;
    the graphs themselves are in the picture.  A page with any visible text
    is read as usual (a slide's background picture under its charts)."""
    visible, hidden = it.text_shown
    if visible or not hidden or not it.images:
        return False
    try:
        x0, y0, x1, y1 = (float(v) for v in pdf_page.mediabox)
    except (TypeError, ValueError):
        return False
    area = abs((x1 - x0) * (y1 - y0))
    return area > 0 and any((b[2] - b[0]) * (b[3] - b[1]) >= _SCAN_COVER * area for b, _ in it.images)


def page_turn(texts):
    """The angle (90, -90 or 180) by which a page's content is drawn turned,
    or 0.  Seongmin-PhD-044 (cairo, a thesis page set sideways) turns four
    ggplot figures 90 degrees anticlockwise: caption, titles, legends and
    axis titles read up the page, while each panel's value labels, turned
    in the figure's own frame as R draws them, read across it (or upside
    down) and spoil the turned-graph test of each graph (graph_rotation:
    both axes' labels turned alike).  When 60% or more of the page's
    characters (60 or more) read one turned way, three times as many as
    read any other way (Seongmin-PhD-044: 597 up the page, 110 across, 108
    upside down), the page is read in that frame."""
    count = collections.Counter()
    for t in texts:
        n = len(t["text"].strip())
        ux, uy = t["up"]
        if not n or not (ux or uy):
            continue
        a = math.degrees(math.atan2(-ux, uy))
        r = min((0, 90, -90, 180), key=lambda r: abs((a - r + 180) % 360 - 180))
        if abs((a - r + 180) % 360 - 180) <= _LEVEL_DEG:
            count[r] += n
    total = sum(count.values())
    if total < _TURN_MIN_CHARS:
        return 0
    (r, n), rest = count.most_common(1)[0], count.most_common()[1:]
    return r if r and n >= _TURN_SHARE * total and all(n >= _TURN_OVER * m for _, m in rest) else 0


def turn_matrix(page, rot):
    """(ctm drawing the page turned upright, the map from that frame back to
    PDF page points), for content turned by `rot` (geometry.to_frame)."""
    x0, y0, x1, y1 = page.mediabox
    if rot == 90:            # (x, y) -> (y, x0 + x1 - x)
        w = x0 + x1
        return (0, -1, 1, 0, 0, w), lambda p: (w - p[1], p[0])
    if rot == -90:           # (x, y) -> (y0 + y1 - y, x)
        h = y0 + y1
        return (0, 1, -1, 0, h, 0), lambda p: (p[1], h - p[0])
    w, h = x0 + x1, y0 + y1  # (x, y) -> (w - x, h - y)
    return (-1, 0, 0, -1, w, h), lambda p: (w - p[0], h - p[1])


_PAIR_GAP_FRAC = 0.1  # a pair of graphs side by side within a tenth of their width


def share_pair_titles(graphs, texts, symbols, *, page):
    """Two panels side by side under one title, centred over the pair
    (Seongmin-PhD-044: "commons-cli criterion5" over its deleted-lines and
    time panels): graphs left without a title look for one over the union
    of their box and a neighbour's of the same height (to 2 pt) a little
    way off (a gap under a tenth of their width); both take it."""
    from .text.titles import find_title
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
            if title:
                g["title"] = o["title"] = title
                break


_COLUMN_FRAC = 0.1  # a graph's paths: those within its width plus 10%


def extract_page(pdf, pno, pdf_page, opts, info):
    """The pipeline for one page: draw it, read its text, find the axes and
    graphs, find the markers (or bars / line vertices), name the series from
    the legends and map every point through its graph's axes.  The facts
    found about the page are kept in its page model (page.Page), passed to
    the steps that read or add them."""
    page = Page(pno)
    page.debug = opts.debug
    it = Interpreter(pdf, pno)
    it.run_page(pdf_page)
    if scanned_page(it, pdf_page):
        if opts.debug:
            print("[debug] page %d: a scanned page (one picture over the page, its text invisible "
                  "OCR): its strokes trace the scan, no graph" % pno, file=sys.stderr)
        return []
    if opts.debug and it.op_errors:
        for (op, kind), (n, msg) in sorted(it.op_errors.items()):
            print("[debug] page %d: operator %s raised %s %d time(s) (ignored): %s"
                  % (pno, op, kind, n, msg), file=sys.stderr)
    turn = page_turn(it.texts)
    if turn:
        # a page whose content is drawn turned is read turned upright
        ctm, page.unturn = turn_matrix(pdf_page, turn)
        page.turn = turn
        it = Interpreter(pdf, pno)
        it.run_page(pdf_page, ctm)
    page.drawn = it
    tracer = Tracer(pno, opts.debug)
    texts, text_parts, blobs = read_page_text(it, page=page, tracer=tracer)
    # boxes that may hold notes: they excuse their text from the word limit
    # of a graph and their dashed borders from being points
    boxes = text_boxes(it.paths)
    graphs = find_page_graphs(it, texts, boxes, pno, opts.debug, page=page)
    if CHECKING:
        check_records("text", texts, "page text")
        check_records("path", it.paths, "page paths")
        check_records("subpath", (sp for p in it.paths for sp in p["subpaths"]), "page paths")
    if not graphs:
        return []
    info["graphs"] += len(graphs)
    # graphs are numbered through the document: info carries the count
    first_no = info.setdefault("graph_no", 0) + 1
    info["graph_no"] += len(graphs)

    # markers, less the shapes that only look like markers once the
    # graphs are known (filters/placed.py)
    symbols = find_page_symbols(pdf, it, text_parts, page=page, tracer=tracer)
    # (heat map tiles make no dash markers: gopinath2014mutations-004's
    # tile edges gave 13 364)
    ctx = Context(page=page, it=it, paths=untiled(it.paths, page), graphs=graphs, texts=texts, boxes=boxes)
    symbols = run_rules(GRAPH_RULES, symbols, ctx, tracer)

    # titles and turned graphs before anything that reads text around a
    # graph (legends, twin scales)
    describe_graphs(graphs, texts, symbols, first_no, opts.debug, page=page)
    share_pair_titles(graphs, texts, symbols, page=page)
    by_x = page.index.get("paths by x", it.paths, lambda: PathsByX(it.paths))
    for g in graphs:
        x0, _, x1, _ = g["rect"]
        mine = by_x.between(x0 - _COLUMN_FRAC * (x1 - x0), x1 + _COLUMN_FRAC * (x1 - x0))
        g["tool"] = graph_tool(g, mine, it.glyph_symbols) or pdf.tool
        g["tool_guess"] = guess_tool(g["rect"], mine, it.texts, it.glyph_symbols)
    line_names = add_bars_and_lines(graphs, symbols, it.paths, texts,
                                    lambda s, g, d: reportable(graphs, s, g, d, opts), page=page)
    # heat maps: a point per tile, valued by the colour bar beside it
    add_heat_tiles(graphs, symbols, it.paths, it.colour_strips, texts, it.pictures, opts.heatmap,
                   parts_of(page))
    # capped error bars with no marker: a group's mean (an "H" on its side)
    symbols += lone_capped_bars(graphs, symbols, it.paths,
                                lambda s: graph_for_symbol(graphs, s)[1], page=page)
    # the resolution of each symbol's coordinates (from the path drawing
    # it) decides how many digits its values are written with
    res_of = {p["idx"]: (p.get("res"), p.get("scale")) for p in it.paths}
    for s in symbols:
        r, sc = res_of.get(s["idx"], (None, None))
        if s.get("res") is None:
            s["res"] = r
        if s.get("scale") is None and not s.get("image"):
            s["scale"] = sc
    n = _Naming(graphs, symbols, texts, blobs, boxes, it, line_names, opts, page)
    for step in NAMING_STEPS:
        before = len(symbols)
        step.run(n)
        if opts.debug:
            print("[debug] page %d naming %s: symbols %d -> %d" % (pno, step.name, before, len(symbols)),
                  file=sys.stderr)
    if CHECKING:
        check_records("graph", graphs, "graphs")
        check_records("axis", (g[k] for g in graphs for k in ("x", "y", "x2", "y2") if k in g), "axes")
        check_records("symbol", symbols, "symbols")
    rows = make_rows(pno, graphs, symbols, n.legend, n.namer, opts, n.errbars, page=page)
    name_box_slots(rows)
    renumber_graphs(graphs, rows, info)
    axis_names(pno, graphs, texts, info)
    info.setdefault("why", []).extend(why_lines(pno, graphs))
    warn_twin_unsure(graphs, rows, pdf.warnings)
    info.setdefault("meta", []).extend(graph_meta(pno, graphs, rows))
    return rows


class NamingStep:
    """One step of naming and labelling: `run(naming)` changes the page's
    symbols or what names them; `why` says what it does."""

    __slots__ = ("name", "run", "why")

    def __init__(self, name, run, why):
        self.name = name
        self.run = run
        self.why = why

    def __repr__(self):
        return "NamingStep(%r)" % self.name


class _Naming:
    """What the naming steps share for one page: the graphs, the symbols
    (changed in place), the texts and unread words, the note boxes, the
    drawing, the names of line series, and what the steps find - the
    legend, the names at series' ends, the series namer, the error bars."""

    def __init__(self, graphs, symbols, texts, blobs, boxes, it, line_names, opts, page):
        self.graphs, self.symbols, self.texts, self.blobs, self.boxes = graphs, symbols, texts, blobs, boxes
        self.it, self.line_names, self.opts, self.page = it, line_names, opts, page
        self.legend, self.end_names, self.namer, self.errbars = {}, {}, None, {}

    def graph_of(self, s):
        return graph_for_symbol(self.graphs, s)[1]


def _swatches(n):
    """Bar-legend patches, too oblong to be markers, are swatches."""
    n.symbols += patch_swatches(n.it.paths, n.texts, n.graphs, [s for s in n.symbols if s["shape"] == "bar"],
                                parts_of(n.page))


def _past_caption(n):
    """Symbols past a graph's caption are none of its points."""
    n.symbols[:] = _not_past_caption(n.graphs, n.symbols)


def _page_legend(n):
    """The page's legends: each key's label (legend.page)."""
    n.legend = find_page_legend(n.symbols, n.texts, n.blobs, n.graphs, n.it.paths, page=n.page)
    if n.opts.debug and n.legend:
        print("[debug] legend keys: %s" % sorted(set(n.legend.values())), file=sys.stderr)


def _end_names(n):
    """Marker series named by a description at one end, in graphs with no
    keys (naming.endnames)."""
    n.end_names, _end_texts = series_end_names(n.graphs, n.symbols, n.texts, n.legend)


def _data_labels(n):
    """The short texts beside points ("55%"): the label column (no legend
    or series name is a data label)."""
    names = set(n.legend.values()) | set(n.line_names.values()) | set(n.end_names.values())
    add_data_labels(n.graphs, n.symbols, n.texts, n.legend, names, n.boxes,
                    _labellable(n.graphs, n.symbols, n.legend, n.opts), page=n.page)


def _value_column(n):
    """A column of numbers beside a chart's categories: one more value each."""
    n.symbols += value_column(n.graphs, n.texts, page=n.page, debug=n.opts.debug)


def _series_namer(n):
    """Each symbol's series name, from the legend, the line legends and the
    names at series' ends (legend.namer)."""
    n.namer = SeriesNamer(n.symbols, n.legend, n.graphs, n.line_names, n.end_names)


def _twin_axes(n):
    """With a scale on both sides, each series is mapped by its own."""
    twin_axes(n.graphs, n.symbols, n.namer, n.texts, n.opts.debug)


def _error_bars(n):
    """The ends of each point's error bars (--errbars only)."""
    if n.opts.errbars:
        n.errbars = find_error_bars(n.symbols, n.it.paths, n.graph_of, page=n.page)


def _heatmap_values(n):
    """Markers coloured along a colour bar: the value each colour stands
    for (--heatmap only)."""
    if n.opts.heatmap:
        heatmap_values(n.graphs, n.symbols, n.it.colour_strips, n.texts, n.graph_of)


def _bar_lists(n):
    """Bars named by a framed list beside them ("1968 Apollo (8.5K)" ...):
    their labels (naming.barlist)."""
    bar_list_labels(n.graphs, n.symbols, n.texts, category_value, page=n.page)


NAMING_STEPS = [NamingStep(name, fn, fn.__doc__) for name, fn in (
    ("swatches", _swatches), ("past_caption", _past_caption), ("page_legend", _page_legend),
    ("end_names", _end_names), ("data_labels", _data_labels), ("value_column", _value_column),
    ("series_namer", _series_namer), ("twin_axes", _twin_axes), ("error_bars", _error_bars),
    ("heatmap_values", _heatmap_values), ("bar_lists", _bar_lists))]


def why_lines(pno, graphs):
    """The record of why each graph of a page exists, one line a graph:
    the graph steps that made it (graphs.GRAPH_STEPS) and, for each of its
    axes, the detectors that made it (axes.DETECTORS), its kind of scale
    and its labels - "page 1 graph 3: corner_pairs; x: tickless, nominal,
    5 labels; y: ticks, linear, 4 labels".  Graphs without points (no
    number) are listed as "graph -".  PDFPOINTS_WHY=FILE writes these
    lines; the regression tests keep them next to each expected output, so
    that a change in a graph names the step behind it."""
    out = []
    for g in graphs:
        parts = ["page %d graph %s: %s" % (pno, g["no"] if g["no"] != "" else "-", g.get("made_by", "?"))]
        for k in ("x", "y", "x2", "y2"):
            a = g.get(k)
            if not a:
                continue
            m = a["map"]
            parts.append("%s: %s, %s, %d labels%s" % (
                k, a.get("made_by", "?"), m.get("kind", "?"), len(a.get("labels") or ()),
                ", shared" if a.get("shared") else ""))
        out.append("; ".join(parts))
    return out


_NAME_CENTRE_FRAC = 0.25  # an axis title centred on its axis within 25% of its length
_NAME_WIDTH_FRAC = 1.5    # and at most 1.5 times as long
_NAME_WORDS_MAX = 12      # an axis title has at most 12 words
_NAME_CAPTION = re.compile(r"(?i)\s*(fig(ure|\.)?|table)\s*\d")


def _gap_to(r, t):
    """Distance from text t's centre to box r (0 inside)."""
    b = t["bbox"]
    cx, cy = 0.5 * (b[0] + b[2]), 0.5 * (b[1] + b[3])
    return math.hypot(max(r[0] - cx, 0.0, cx - r[2]), max(r[1] - cy, 0.0, cy - r[3]))


def axis_names(pno, graphs, texts, info):
    """The description (title) of each numbered graph's x and y axes, for
    --namecol: info["axis_names"][(page, graph)] = (x name, y name), ""
    where there is none.  The words beside the axis beyond its tick labels
    (twin.axis_title), centred on the axis (within 25% of its length) and
    at most 1.5 times as long: not the tag of the panel below
    (2610.30307v1-003's "LAGGING", set flush left) nor a line of notes
    under the figure ("Sources: ...").  A facet grid's axes span the whole
    grid, their labels those of every cell (graphs/facets.py): not the next
    grid's strip names (Strategies of Deception UnderLies-016).  Words
    nearer another graph than this one are that graph's (the next grid's
    title and strips); a figure caption ("Fig. 5. ...", 2308.08991-009)
    or a line of more than 12 words ("Source: ...") is no title."""
    names = info.setdefault("axis_names", {})
    grids = {}
    for g in graphs:
        if g["no"] != "" and g.get("facet"):
            grids.setdefault(g["facet"]["grid"], []).append(g)
    done = set()
    for g in graphs:
        if g["no"] == "" or (pno, g["no"]) in done:
            continue
        done.add((pno, g["no"]))
        cells = grids.get((g.get("facet") or {}).get("grid"), [g])
        x0 = min(c["rect"][0] for c in cells)
        y0 = min(c["rect"][1] for c in cells)
        x1 = max(c["rect"][2] for c in cells)
        y1 = max(c["rect"][3] for c in cells)
        own = {id(c) for c in cells}
        others = [h["rect"] for h in graphs if id(h) not in own]
        box = (x0, y0, x1, y1)
        got = []
        for k in ("x", "y"):
            axes = [c[k] for c in cells]
            a = dict(min(axes, key=lambda a: a["pos"]),
                     labels=[lab for a in axes for lab in a.get("labels") or ()])
            if a["orient"] == "x":
                a["lo"], a["hi"], mid = x0, x1, 0.5 * (y0 + y1)
            else:
                a["lo"], a["hi"], mid = y0, y1, 0.5 * (x0 + x1)
            words = [t for t in axis_title(a, texts, -1 if a["pos"] <= mid else 1) if t["text"].strip() and
                     not any(_gap_to(r, t) < _gap_to(box, t) for r in others)]
            j = 0 if a["orient"] == "x" else 1          # along the axis
            span = a["hi"] - a["lo"]
            if words:
                lo = min(t["bbox"][j] for t in words)
                hi = max(t["bbox"][j + 2] for t in words)
                if abs(0.5 * (lo + hi) - 0.5 * (a["lo"] + a["hi"])) > _NAME_CENTRE_FRAC * span or \
                        hi - lo > _NAME_WIDTH_FRAC * span:
                    words = []
            name = " ".join(t["text"].strip() for t in words)
            if _NAME_CAPTION.match(name) or len(name.split()) > _NAME_WORDS_MAX:
                name = ""
            got.append(name)
        names[(pno, g["no"])] = tuple(got)


def renumber_graphs(graphs, rows, info):
    """Number the graphs that have rows 1, 2, 3 ... through the document,
    in the order found; a graph without points gets no number (its meta
    record shows none).  The numbers given while reading the page (and
    shown in debug output) count every graph found: in
    Statistical_Test_Coverage_for_Linux the graphs of pages 6, 8 and 11
    give no points, and the CSV's graphs were numbered 2 and 4."""
    used = {r["graph"] for r in rows}
    new = {}
    grid_no = {}
    for g in graphs:
        if g["no"] in used:
            # (the cells of one facet grid are one graph: graphs/facets.py)
            grid = (g.get("facet") or {}).get("grid")
            if grid is not None and grid in grid_no:
                new[g["no"]] = grid_no[grid]
            else:
                info["out_no"] = info.get("out_no", 0) + 1
                new[g["no"]] = info["out_no"]
                if grid is not None:
                    grid_no[grid] = info["out_no"]
            g["no"] = new[g["no"]]
        else:
            g["no"] = ""
    for r in rows:
        r["graph"] = new[r["graph"]]
    if grid_no:
        rows.sort(key=lambda r: r["graph"])       # (stable: each cell's rows in order)


def _labellable(graphs, symbols, legend, opts):
    """Whether a symbol can carry a data label: a bar, or a marker of a
    size rows.make_rows accepts.  (Line corners are no drawn marks.)"""
    keyed = legend_looks(symbols, legend)

    keys = {id(symbols[i]) for i in legend}

    def test(s):
        if s["shape"] == "tile":
            return True                   # a heat map's cell (its printed value)
        return s["shape"] != "line" and marker_sized(
            s, graph_for_symbol(graphs, s)[1], opts, keyed if id(s) not in keys else ())
    return test



_NOMINAL_MAX_CHARS = 40  # category label candidates are at most 40 characters


def read_page_text(it, *, page, tracer=None):
    """All text of the page, as the analysis needs it: the normalisation
    stage (normalise.py) run on the drawing - text as it is seen, discs
    of strips, break marks, outlined text read by shape, words, minus signs
    - and the page's category-label candidates.  Returns (texts, outline
    parts that are text, unreadable outlined words).  The outline parts are
    returned so that the letters 'o' and full stops of outlined text are
    not taken for markers; the unreadable words still serve as category and
    legend labels (numbered #1, #2, ...)."""
    d = normalise_page(it, page, tracer)
    texts = d.words
    # short texts and unreadable words: the candidates for category labels
    # (several numbers set as one string, "12.8 25.6", one label each)
    # (subscripts joined to their words: "N2", "DT3")
    labels, page.subscripts = join_subscripts(texts)
    page.nominal_labels = [u for t in labels if t["text"].strip()
                           and len(t["text"].strip()) <= _NOMINAL_MAX_CHARS for u in split_numbers(t)] + d.blobs
    return texts, d.text_parts, d.blobs


_STRIP_AXIS_PT = 1.5  # an axis along a colour bar: within 1.5 pt
_STRIP_COVER = 0.8    # over 80% of its length
_STRIP_BAR_THIN = 0.25  # a colour bar drawn at most a quarter as wide as it is long


def _off_colour_bars(axes, strips):
    """Axes less those running along the long side of a colour bar (a
    colour strip image drawn at most a quarter as wide as it is long;
    within 1.5 pt, over most of its length): the bar's
    own scale, which is no graph's axis (2020.01.30.927558.full-048: the
    ticks 0 ... 40 beside its bar were the y axis of the bar chart left of
    it)."""
    boxes = []
    for st in strips or ():
        a, b, c, d, e, f = st["ctm"]
        if not ((abs(b) < 1e-6 and abs(c) < 1e-6) or (abs(a) < 1e-6 and abs(d) < 1e-6)):
            # (an image turned at a slant is no colour bar: 2308.16729-015's
            # category names, pictures of text set at 45 degrees under each
            # tick, square boxes along its x axes)
            continue
        cs = [(a * u + c * v + e, b * u + d * v + f) for u, v in ((0, 0), (1, 0), (0, 1), (1, 1))]
        box = (min(p[0] for p in cs), min(p[1] for p in cs), max(p[0] for p in cs), max(p[1] for p in cs))
        w, h = box[2] - box[0], box[3] - box[1]
        if min(w, h) > _STRIP_BAR_THIN * max(w, h):
            # (a strip stretched over a plot is its shaded background, no
            # colour bar: 418878main_FSWC_Final_Report-031's 1 x 2600 image
            # under its 293 x 156 pt plot took its x axis with it)
            continue
        boxes.append(box)

    def along(ax):
        for x0, y0, x1, y1 in boxes:
            if ax["orient"] == "y" and y1 - y0 > x1 - x0:
                if min(abs(ax["pos"] - x0), abs(ax["pos"] - x1)) <= _STRIP_AXIS_PT and \
                        min(ax["hi"], y1) - max(ax["lo"], y0) >= _STRIP_COVER * (y1 - y0):
                    return True
            if ax["orient"] == "x" and x1 - x0 > y1 - y0:
                if min(abs(ax["pos"] - y0), abs(ax["pos"] - y1)) <= _STRIP_AXIS_PT and \
                        min(ax["hi"], x1) - max(ax["lo"], x0) >= _STRIP_COVER * (x1 - x0):
                    return True
        return False
    return [ax for ax in axes if not along(ax)]


def find_page_graphs(it, texts, boxes, pno, debug, *, page):
    """Axes (ticks + labels + value mapping) paired into graphs, less the
    candidates that are tables or text (nongraphs.py)."""
    axes = drop_duplicate_axes(_off_colour_bars(resolve_shared_labels(drop_scattered_tick_axes(
        find_axes(it.paths, texts, debug, page=page))), it.colour_strips))
    apply_axis_multipliers(axes, texts)
    graphs = build_page_graphs(axes, it.paths, texts, boxes, debug, page=page)
    if debug:
        for g in graphs:
            print("[debug] page %d graph rect %s  x:%s  y:%s" % (
                pno, fmt_rect(g["rect"]), g["x"]["map"], g["y"]["map"]), file=sys.stderr)
    if graphs:
        page.graph_rects = [g["rect"] for g in graphs]
        # where each graph's x tick labels end: text just below them is its
        # axis title, not the title of a graph further down
        page.xlabel_zones = [(g["rect"][0], g["rect"][2],
                              min(tx["bbox"][1] for _, tx in g["x"]["labels"]), tuple(g["rect"]))
                             for g in graphs if g["x"].get("labels") and g["x"]["orient"] == "x"]
        # the page's typical tick-label size: a graph's title is set no
        # smaller than its labels (titles.py)
        page.label_size = median((t["size"] for g in graphs for t in axis_labels(g)), 0.0)
        set_graph_backgrounds(graphs, it.paths, page=page)
    return graphs


_TEXT_GREY = 0.1            # grey or black like text: channels within 0.1
_LETTER_MIN_SIZES = 0.67    # letter boxes 0.67 to 2 times the mark's size tall
_LETTER_MAX_SIZES = 2.0     # (the tallest letter box beside a mark)
_LETTER_GAP_HEIGHTS = 0.35  # within 0.35 of their height of it


def _flanked_by_letters(s, boxes):
    """Is marker s a letter of an unread word: grey or black like text,
    two of the word's letter boxes (`boxes`) of about its size (0.5 to 1.5
    times their height... their height 0.67 to 2 times its size) within
    0.35 of their height of it, on opposite sides of it?  (Not a yellow
    note pointer among a note's letters: ITRS_2011ExecSum-031.)"""
    if s["shape"] in ("line", "bar", "stem", "tick", "tile") or s["size"] <= 0:
        return False
    rgb = s.get("rgb") or (0.0, 0.0, 0.0)
    if max(rgb) - min(rgb) > _TEXT_GREY:
        return False
    near = []
    for b in boxes:
        h = b[3] - b[1]
        if not _LETTER_MIN_SIZES * s["size"] <= h <= _LETTER_MAX_SIZES * s["size"]:
            continue
        gx = max(b[0] - s["cx"], s["cx"] - b[2], 0.0) - 0.5 * s["size"]
        gy = max(b[1] - s["cy"], s["cy"] - b[3], 0.0) - 0.5 * s["size"]
        if max(gx, gy) <= _LETTER_GAP_HEIGHTS * h:
            near.append(((b[0] + b[2]) / 2 - s["cx"], (b[1] + b[3]) / 2 - s["cy"]))
    return any(u[0] * v[0] + u[1] * v[1] < 0 for i, u in enumerate(near) for v in near[i + 1:])


def find_page_symbols(pdf, it, text_parts, *, page, tracer=None):
    """The marker symbols of the page.  Markers outside the axis ranges are
    kept, even when the plot clips them out of view (the user asked for
    them); each symbol notes the clipping box it was drawn with ('clip'),
    which tells which graph it belongs to.  The steps are the rules of
    FIND_RULES, in order."""
    page.arrows = []
    ctx = Context(page=page, it=it, paths=it.paths, text_parts=text_parts, pdf=pdf)
    symbols = run_rules(FIND_RULES, [], ctx, tracer)
    clip_of = {p["idx"]: p.get("clip") for p in it.paths}
    for s in symbols:
        # (glyph markers carry their own clipping box)
        s["clip"] = clip_of[s["idx"]] if s["idx"] in clip_of else s.get("clip")
    return symbols


_TOUCHES_SIZES = 0.5  # a symbol touches a box when its centre is within half its size of it


def _drop_rebuilt_outside(symbols, ctx):
    """Circles rebuilt from curved pieces outside every plot box are the
    round letters of axis labels and titles drawn as outlines, not
    markers: PhysRevResearch.3.033169-009's blue and red tick labels -
    coloured, so the circle rebuilder may use their pieces - and its
    unread epsilon gave circles of the markers' size beside the axes."""
    rects = ctx.page.graph_rects
    return [s for s in symbols if not s.get("rebuilt") or any(
        r[0] - _TOUCHES_SIZES * s["size"] <= s["cx"] <= r[2] + _TOUCHES_SIZES * s["size"] and
        r[1] - _TOUCHES_SIZES * s["size"] <= s["cy"] <= r[3] + _TOUCHES_SIZES * s["size"] for r in rects)]


def _drop_painted_over(symbols, ctx):
    """Shapes painted over by a later opaque box that hides text (the
    page's hiding paths, occlusion.py) are no points."""
    hidden = ctx.page.hiding_paths
    return [s for s in symbols if s["idx"] not in hidden]


def _drop_unread_name_letters(symbols, ctx):
    """Round letters of unread outlined names ("o", "e") outside every
    plot: flanked by letters of those names on both sides, close
    (2355585.2355594-006's slanted benchmark names; a legend key has its
    name on one side only, and markers inside a plot may crowd into unread
    "words" of marker shapes)."""
    blob_boxes = [t["bbox"] for t in ctx.page.nominal_labels if t.get("text") is None]
    if not blob_boxes:
        return symbols
    graphs = ctx.graphs
    return [s for s in symbols if any(
        g["rect"][0] - _TOUCHES_SIZES * s["size"] <= s["cx"] <= g["rect"][2] + _TOUCHES_SIZES * s["size"] and
        g["rect"][1] - _TOUCHES_SIZES * s["size"] <= s["cy"] <= g["rect"][3] + _TOUCHES_SIZES * s["size"]
        for g in graphs) or not _flanked_by_letters(s, blob_boxes)]


# The marker symbols of a page (find_page_symbols), before the graphs are
# described: the shapes that may be markers; markers broken into pieces
# put back together (before the filters below, which would take the
# pieces for specks); then shapes that are painted over, highlight boxes
# and rings round a marker, specks, stray bits and arrowheads, none of
# them a point of its own; and markers drawn as small pictures.
FIND_RULES = [
    Rule("find_symbols", lambda s, c: find_symbols(untiled(c.paths, c.page), c.it.glyph_symbols, c.text_parts,
                                                   c.page.blob_parts),
         "the shapes that may be markers (not heat map tiles): vector shapes, crossing strokes, Dingbats glyphs"),
    Rule("drop_lone_turned", lambda s, c: drop_lone_turned(s), drop_lone_turned.__doc__),
    Rule("rebuild_fragmented_circles",
         lambda s, c: rebuild_fragmented_circles(c.paths, s, c.text_parts, c.pdf.warnings),
         rebuild_fragmented_circles.__doc__),
    Rule("drop_rebuilt_outside", _drop_rebuilt_outside),
    Rule("drop_painted_over", _drop_painted_over),
    Rule("drop_highlight_boxes", lambda s, c: drop_highlight_boxes(s), drop_highlight_boxes.__doc__),
    Rule("drop_marker_faces", lambda s, c: drop_marker_faces(s, c.paths), drop_marker_faces.__doc__),
    Rule("drop_outline_rings", lambda s, c: drop_outline_rings(s), drop_outline_rings.__doc__),
    Rule("drop_hidden_dots", lambda s, c: drop_hidden_dots(s, c.paths), drop_hidden_dots.__doc__),
    Rule("drop_covered_bits", lambda s, c: drop_covered_bits(s, c.paths), drop_covered_bits.__doc__),
    Rule("drop_specks", lambda s, c: drop_specks(s), drop_specks.__doc__),
    Rule("drop_arrowheads", lambda s, c: drop_arrowheads(s, c.paths, c.page.arrows), drop_arrowheads.__doc__),
    Rule("add_image_symbols", lambda s, c: s + image_symbols(c.it.image_marks, c.paths),
         "markers drawn as small pictures (shadows dropped)"),
]

# The shapes that only look like markers once the graphs are known
# (filters/placed.py), run on the page's symbols after FIND_RULES.
GRAPH_RULES = [
    Rule("drop_plot_backgrounds", lambda s, c: drop_plot_backgrounds(s, c.graphs), drop_plot_backgrounds.__doc__),
    Rule("drop_unread_name_letters", _drop_unread_name_letters),
    Rule("drop_corner_ticks", lambda s, c: drop_corner_ticks(s, c.graphs), drop_corner_ticks.__doc__),
    Rule("drop_symbols_in_prose", lambda s, c: drop_symbols_in_prose(s, c.texts, c.graphs),
         drop_symbols_in_prose.__doc__),
    Rule("drop_box_dashes", lambda s, c: drop_box_dashes(s, c.texts, c.boxes, c.graphs), drop_box_dashes.__doc__),
    Rule("drop_rule_joints", lambda s, c: drop_rule_joints(s, c.paths), drop_rule_joints.__doc__),
    Rule("drop_pattern_dashes", lambda s, c: drop_pattern_dashes(s, c.paths), drop_pattern_dashes.__doc__),
    Rule("add_dash_markers", lambda s, c: add_dash_markers(s, c.paths, c.graphs), add_dash_markers.__doc__),
    Rule("drop_foreign_crowds", lambda s, c: drop_foreign_crowds(s, c.graphs), drop_foreign_crowds.__doc__),
    Rule("mark_legend_frames", lambda s, c: mark_legend_frames(s, c.paths, c.graphs), mark_legend_frames.__doc__),
    Rule("fill_circles_under_dots", lambda s, c: fill_circles_under_dots(s, c.it.texts),
         fill_circles_under_dots.__doc__),
    Rule("merge_crossed_squares", lambda s, c: merge_crossed_squares(s), merge_crossed_squares.__doc__),
    Rule("drop_diagram_icons", lambda s, c: drop_diagram_icons(s, c.paths, c.texts, c.graphs), drop_diagram_icons.__doc__),
]


def _not_past_caption(graphs, symbols):
    """The symbols less those beyond their graph's figure caption: outside
    the plot, below the first line of a caption that stands below the
    plot, within the caption's width, not clipped to the plot - the next
    figure's drawing (2518106-005: the icons of Fig. 2, under Fig. 1's
    caption, read as points of its bar chart at -4.26).  (A line or marker
    clipped to its plot is its own, however far it runs: ESEUR-intro.)"""
    below = [g["caption_box"][1] for g in graphs
             if g.get("caption_box") and g["caption_box"][3] <= g["rect"][1]]
    if not below:
        return symbols
    lowest = max(below)                    # (only shapes under some caption are looked at)
    out = []
    for s in symbols:
        if s["cy"] >= lowest:
            out.append(s)
            continue
        _, g = graph_for_symbol(graphs, s)
        cb = g.get("caption_box") if g is not None else None
        if cb is not None and cb[3] <= g["rect"][1] and s["cy"] < cb[1] and cb[0] <= s["cx"] <= cb[2] \
                and clip_graph(graphs, s) is not g:
            continue
        out.append(s)
    return out


_ROW_LEVEL_FRAC = 0.8  # graphs in a row: overlapping up the page by 80% of the smaller


def _share_row_captions(graphs):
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
               _ROW_LEVEL_FRAC * min(y1 - y0, h["rect"][3] - h["rect"][1])]
        if row and len({(h["figure"], h["caption"]) for h in row}) == 1:
            g["figure"], g["caption"] = row[0]["figure"], row[0]["caption"]


def describe_graphs(graphs, texts, symbols, first_no, debug, *, page):
    """Number, title, figure number and caption, and orientation of each
    graph (for the -meta file; the orientation also decides which axis
    gives x and which y)."""
    lines = None
    for no, g in enumerate(graphs, first_no):
        g["no"] = no
        g["rot"], g["title"] = graph_rotation(g, texts, symbols, page=page)
        if lines is None:
            lines = text_lines(texts)
        where = {}
        g["figure"], g["caption"] = find_figure_caption(g["rect"], lines, page.graph_rects, where)
        if "box" in where:
            g["caption_box"] = where["box"]
        if g["figure"] and g["title"] and re.match(
                r"(?i)\s*fig(ure|\.)?\s*%s\b" % re.escape(g["figure"]), g["title"]):
            g["title"] = ""     # the caption below, taken for want of a title: not one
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
            print("[debug] graph %d title: %r rotation: %d" % (no, g["title"], g["rot"]),
                  file=sys.stderr)
            if g["figure"]:
                print("[debug] graph %d figure %s: %r" % (no, g["figure"], g["caption"]),
                      file=sys.stderr)
    _share_row_captions(graphs)
