"""The extraction pipeline: for every page, draw it, read its text, find
axes and graphs, find the markers (or bars / line vertices), name their
series from the legends and map each point through its graph's axes.
"""

from __future__ import annotations

import sys
import time

from .read import memory
from .charts.assemble import add_bars_and_lines
from .read.document import Document, has_vector_graphics
from .charts.errbars import lone_capped_bars
from .charts.colourbar import add_heat_tiles
from .graphs import (
    forget_graphs,
    graph_for_symbol)
from .graphs.facets import titled_facet_rows, unnamed_facet_grids
from .read.interpreter import Interpreter
from .output.meta import graph_meta
from .model import CHECKING, check_step
from .graphs.nongraphs import text_boxes
from .page import Page
from .parts import parts_of, untiled
from .output.rows import make_rows, name_box_slots, reportable
from .rules import Context, Tracer, run_rules
from .read.styles import guess_tool
from .marks.filters import (
    forget_dashes)
from .read.tools import PathsByX, graph_tool
from .graphs.twin_axes import warn_twin_unsure
from typing import Any, TYPE_CHECKING

if TYPE_CHECKING:
    from .output.rows import Row


from .options import Options
from .stages.setup import page_turn, scanned_page, turn_matrix  # noqa: F401
from .stages.text import read_page_text  # noqa: F401
from .stages.graphs import find_page_graphs  # noqa: F401
from .stages.symbols import FIND_RULES, GRAPH_RULES, find_page_symbols  # noqa: F401
from .stages.titles import describe_graphs, share_pair_titles  # noqa: F401
from .stages.naming import NAMING_STEPS, NamingStep, _Naming  # noqa: F401
from .stages.report import axis_names, renumber_graphs, why_lines  # noqa: F401


def extract(pdf_path: str, pages: set[int] | None = None, inside_only: bool = False, max_frac: float = 0.1, debug: bool = False,
            exclude_legend: bool = False, password: bytes = b"", info: dict | None = None, errbars: bool = False, heatmap: bool = False,
            progress: Any = None) -> list[Row]:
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


_COLUMN_FRAC = 0.1  # a graph's paths: those within its width plus 10%


def extract_page(pdf: Document, pno: int, pdf_page: Any, opts: Options, info: dict) -> list[Row]:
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
    if opts.debug and it.skipped_forms:
        print("[debug] page %d: %d embedded diagram(s) by a program that draws no charts left unread (%s)"
              % (pno, len(it.skipped_forms), ", ".join(sorted(set(it.skipped_forms)))), file=sys.stderr)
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
        check_step("page text and paths", texts=texts, paths=it.paths)
    if not graphs:
        return []
    info["graphs"] += len(graphs)
    info.setdefault("graph_pages", []).append(pno)   # (named when no page gives points: cli)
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
    # (facet panels without strips or titles: one graph, once titles are known)
    unnamed_facet_grids(graphs, page=page)
    titled_facet_rows(graphs, page=page)
    by_x = page.index.get("paths by x", it.paths, lambda: PathsByX(it.paths))
    for g in graphs:
        x0, _, x1, _ = g["rect"]
        mine = by_x.between(x0 - _COLUMN_FRAC * (x1 - x0), x1 + _COLUMN_FRAC * (x1 - x0))
        g["tool"] = graph_tool(g, mine, it.glyph_symbols) or pdf.tool
        g["tool_guess"] = guess_tool(g["rect"], mine, it.texts, it.glyph_symbols)
    if CHECKING:
        check_step("graph titles and tools", graphs=graphs, symbols=symbols)
    line_names = add_bars_and_lines(graphs, symbols, it.paths, texts,
                                    lambda s, g, d: reportable(graphs, s, g, d, opts), page=page)
    if CHECKING:
        check_step("bars and lines", symbols=symbols, graphs=graphs)
    # heat maps: a point per tile, valued by the colour bar beside it
    add_heat_tiles(graphs, symbols, it.paths, it.colour_strips, texts, it.pictures, opts.heatmap,
                   parts_of(page))
    # capped error bars with no marker: a group's mean (an "H" on its side)
    if CHECKING:
        check_step("heat tiles", symbols=symbols)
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
            check_step("naming step " + step.name, symbols=symbols, graphs=graphs)
    assert n.namer is not None              # (the series_namer step always runs)
    rows = make_rows(pno, graphs, symbols, n.legend, n.namer, opts, n.errbars, page=page)
    name_box_slots(rows)
    renumber_graphs(graphs, rows, info)
    axis_names(pno, graphs, texts, info)
    info.setdefault("why", []).extend(why_lines(pno, graphs))
    warn_twin_unsure(graphs, rows, pdf.warnings)
    info.setdefault("meta", []).extend(graph_meta(pno, graphs, rows))
    return rows
