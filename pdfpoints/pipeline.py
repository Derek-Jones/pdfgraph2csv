"""The extraction pipeline: for every page, draw it, read its text, find
axes and graphs, find the markers (or bars / line vertices), name their
series from the legends and map each point through its graph's axes.
"""

from __future__ import annotations

import os
import sys
import traceback
import time

from .read import memory
from .scales import forget_nominal
from .charts.assemble import add_bars_and_lines
from .read.document import Document, has_vector_graphics
from .charts.errbars import lone_capped_bars
from .charts.colourbar import add_heat_tiles
from .graphs import (
    graph_for_symbol)
from .graphs.facets import titled_facet_rows, unnamed_facet_grids
from .graphs.lookup import order_graphs
from .graphs.radial import Chart, chart_graph, drop_covered_graphs, find_radial, radial_rows, take_symbols
from .read.interpreter import Interpreter
from .output.meta import RunInfo, graph_meta
from .output.jsonout import graph_records
from .model import CHECKING, Blob, Box, Graph, Symbol, Text, check_step
from .graphs.nongraphs import text_boxes
from .page import Page
from .parts import parts_of, untiled
from .output.rows import Row, forget_ranges, make_rows, name_box_slots, reportable
from .rules import GraphContext, Tracer, run_rules
from . import roles
from .roles import claim_colour_bars, claim_naming_step, claim_titles
from .read.styles import guess_tool
from .read.tools import PathsByX, graph_tool
from .graphs.twin_axes import warn_twin_unsure
from typing import Any, Callable

from .options import Options as Options
from .stages.setup import page_turn, scanned_page, turn_matrix  # noqa: F401
from .stages.text import read_page_text  # noqa: F401
from .stages.graphs import find_page_graphs  # noqa: F401
from .stages.symbols import FIND_RULES, GRAPH_RULES, find_page_symbols  # noqa: F401
from .stages.titles import describe_graphs, share_pair_titles  # noqa: F401
from .stages.naming import NAMING_STEPS, NamingStep, _Naming  # noqa: F401
from .stages.report import axis_names, renumber_graphs, warn_pictures, why_lines  # noqa: F401


def extract(pdf_path: str, pages: set[int] | None = None, inside_only: bool = False, max_frac: float = 0.1, debug: bool = False,
            exclude_legend: bool = False, password: bytes = b"", info: RunInfo | None = None, errbars: bool = False, heatmap: bool = False,
            progress: Callable[[int, float], object] | None = None) -> list[Row]:
    """Return the data point rows of a PDF file (one rows.Row per point, read like a dict).
    `pages` limits the work to a set of page numbers.  If `info` is given
    (a meta.RunInfo) it receives the number of graphs found, the warnings,
    the pages skipped because memory ran out (each is reported on stderr
    at once, and the next page is tried - memory.py) and the --meta,
    --namecol and PDFPOINTS_WHY records.
    `progress`, if given, is called with each page number before the page
    is processed and the seconds since this call began (--progress)."""
    start = time.monotonic()
    with open(pdf_path, "rb") as f:
        pdf = Document(f.read(), password)
    opts = Options(inside_only, max_frac, debug, exclude_legend, errbars, heatmap)
    if info is None:
        info = RunInfo()
    info.warnings = pdf.warnings
    rows = []
    memory.reserve()
    for pno, page in enumerate(pdf.pages(), 1):
        if not pages or pno in pages:
            if progress:
                progress(pno, time.monotonic() - start)
            out_of_memory = False
            info.pages_read.append(pno)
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
                if memory.ran_out(e):
                    memory.release()
                    out_of_memory = True
                else:
                    if opts.debug:
                        raise
                    pdf.warn("page %d could not be analysed (%s: %s)" % (pno, type(e).__name__, e))
                    if os.environ.get("PDFPOINTS_TRACEBACK"):
                        # (a developer option: where it failed, for a report;
                        # ESEUR-013's typeguard error named no function)
                        print("page %d:" % pno, file=sys.stderr)
                        traceback.print_exc(file=sys.stderr)
            finally:
                # (the graph lookups and the dash index live in the page's
                # index, and go with it)
                pdf.forget_page()
                forget_nominal()
                forget_ranges()
            if out_of_memory:
                # reported at once, not with the other warnings at the end:
                # the next page may run out too
                memory.release()
                info.out_of_memory.append(pno)
                print("warning: page %d ran out of memory and was skipped" % pno, file=sys.stderr, flush=True)
                memory.reserve()
    return rows


_COLUMN_FRAC = 0.1  # a graph's paths: those within its width plus 10%


def extract_page(pdf: Document, pno: int, pdf_page: Any, opts: Options, info: RunInfo) -> list[Row]:
    """The pipeline for one page: draw it, read its text, find the axes and
    graphs, find the markers (or bars / line vertices), name the series from
    the legends and map every point through its graph's axes.  The facts
    found about the page are kept in its page model (page.Page), passed to
    the steps that read or add them.  With PDFPOINTS_ROLES set, the role
    each step gives each drawn item is recorded (roles.py) and written as
    the page ends."""
    page = Page(pno)
    try:
        return _page_rows(pdf, pno, pdf_page, opts, info, page)
    finally:
        if page.roles is not None:
            roles.finish(page)


def _page_rows(pdf: Document, pno: int, pdf_page: Any, opts: Options, info: RunInfo, page: Page) -> list[Row]:
    """extract_page's work, for its page model `page`."""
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
    roles.start(page, it)
    tracer = Tracer(pno, opts.debug)
    texts, text_parts, blobs = read_page_text(it, page=page, tracer=tracer)
    if page.roles is not None:
        # outline pieces read as text (digits, minus signs) and those of
        # words left unread; boxes painted over text
        page.roles.claim_parts(set(text_parts) - set(page.text_facts.blob_parts), "text", roles.FIRM, "outlined_text")
        page.roles.claim_parts(page.text_facts.blob_parts, "text", roles.LIKELY, "outlined_text (unread)")
        page.roles.claim(page.text_facts.minus_paths, "text", roles.FIRM, "outlined_text (minus signs)")
        page.roles.claim(page.text_facts.hiding_paths, "background", roles.LIKELY, "occlusion")
    # boxes that may hold notes: they excuse their text from the word limit
    # of a graph and their dashed borders from being points
    boxes = text_boxes(it.paths)
    graphs = find_page_graphs(it, texts, boxes, pno, opts.debug, page=page)
    # polar, radar and ternary charts: no x and y axes (graphs/radial.py);
    # graphs of axes read in them are misreadings
    charts = find_radial(it.paths, texts, page.graph_facts.axes, graphs)
    if charts:
        graphs = drop_covered_graphs(graphs, charts)
        if opts.debug:
            for c in charts:
                print("[debug] page %d %s chart at %s" % (pno, c.kind, tuple(round(v, 2) for v in c.box)),
                      file=sys.stderr)
    if page.roles is not None:
        roles.claim_graph_furniture(page.roles, graphs, it.paths)
        roles.claim_axes_without_graph(page.roles, page.graph_facts.axes, graphs)
        for c in charts:
            page.roles.claim_texts([t for t in texts if id(t) in c.labels], "tick label", roles.FIRM,
                                   "find_radial")
    if CHECKING:
        check_step("page text and paths", texts=texts, paths=it.paths)
    if not graphs and not charts:
        return []
    info.graphs += len(graphs) + len(charts)
    info.graph_pages.append(pno)   # (named when no page gives points: cli)
    # graphs are numbered through the document: info carries the count
    first_no = info.graph_no + 1
    info.graph_no += len(graphs)

    # markers, less the shapes that only look like markers once the
    # graphs are known (filters/placed.py)
    symbols = find_page_symbols(pdf, it, text_parts, page=page, tracer=tracer)
    if charts:
        kept = take_symbols(charts, symbols)
        if page.roles is not None:
            left = {id(s) for s in kept}
            page.roles.claim_symbols([s for s in symbols if id(s) not in left], "data", roles.LIKELY, "find_radial")
        symbols = kept
    rows = _graph_rows(pdf, pno, it, page, opts, tracer, graphs, symbols, texts, blobs, boxes, first_no) \
        if graphs else []
    if charts:
        rows, graphs = _chart_rows(pno, it, page, opts, info, charts, graphs, symbols, texts, rows)
    renumber_graphs(graphs, rows, info)
    # (data points drawn as a picture in a plot: not read, but told of)
    warn_pictures(pno, graphs, it.pictures, opts.heatmap, pdf.warn)
    axis_names(pno, graphs, texts, info, page=page)
    why = why_lines(pno, graphs)
    info.why.extend(why)
    warn_twin_unsure(graphs, rows, pdf.warnings)
    info.meta.extend(graph_meta(pno, graphs, rows))
    if info.json:
        info.page_why[pno] = why
        info.json_graphs.extend(graph_records(pno, graphs, rows, texts, info, page=page))
    return rows


def _chart_rows(pno: int, it: Interpreter, page: Page, opts: Options, info: RunInfo, charts: list[Chart], graphs: list[Graph],
                symbols: list[Symbol], texts: list[Text], rows: list[Row]) -> tuple[list[Row], list[Graph]]:
    """The rows of a page's polar, radar and ternary charts added to the
    other graphs' rows, and the charts' graph records put among the graphs
    in reading order (the graphs' own order kept)."""
    cgraphs = [chart_graph(c) for c in charts]
    first = info.graph_no + 1
    info.graph_no += len(cgraphs)
    # (a chart's own labels are no title: the "90°" over a polar plot)
    own = set().union(*(c.labels for c in charts))
    describe_graphs(cgraphs, [t for t in texts if id(t) not in own], symbols, first, opts.debug, page=page)
    for g in cgraphs:
        g["rot"] = 0                       # (the charts are read as drawn)
        g["tool"] = it.paths[0].draw.tool if it.paths and it.paths[0].draw.tool else ""
    out = list(rows) + [Row(r) for r in radial_rows(pno, charts, cgraphs, it.paths, texts)]
    ordered = order_graphs(graphs + cgraphs)
    merged = list(graphs)
    for g in cgraphs:
        k = next(i for i, h in enumerate(ordered) if h is g)
        before = [h for h in ordered[:k] if any(h is m for m in merged)]
        at = max((i for i, m in enumerate(merged) if before and m is before[-1]), default=-1) + 1
        merged.insert(at, g)
    rank = {id(g): i for i, g in enumerate(merged)}
    by_no = {g["no"]: rank[id(g)] for g in merged}
    out.sort(key=lambda r: by_no.get(r["graph"], 0))      # (stable: each graph's rows in order)
    return out, merged


def _graph_rows(pdf: Document, pno: int, it: Interpreter, page: Page, opts: Options, tracer: Tracer, graphs: list[Graph],
                symbols: list[Symbol], texts: list[Text], blobs: list[Blob], boxes: list[Box], first_no: int) -> list[Row]:
    """The rows of a page's graphs of x and y axes: the steps from the
    graph rules to the rows (see extract_page)."""
    # (heat map tiles make no dash markers: gopinath2014mutations-004's
    # tile edges gave 13 364)
    ctx = GraphContext(page, it, untiled(it.paths, page), graphs, texts, boxes)
    symbols = run_rules(GRAPH_RULES, symbols, ctx, tracer)

    # titles and turned graphs before anything that reads text around a
    # graph (legends, twin scales)
    describe_graphs(graphs, texts, symbols, first_no, opts.debug, page=page)
    share_pair_titles(graphs, texts, symbols, page=page)
    # (facet panels without strips or titles: one graph, once titles are known)
    unnamed_facet_grids(graphs, page=page)
    titled_facet_rows(graphs, page=page)
    if page.roles is not None:
        claim_titles(page.roles, graphs, texts, symbols, page=page)
    by_x = page.index.get("paths by x", it.paths, lambda: PathsByX(it.paths))
    for g in graphs:
        x0, _, x1, _ = g["rect"]
        mine = by_x.between(x0 - _COLUMN_FRAC * (x1 - x0), x1 + _COLUMN_FRAC * (x1 - x0))
        g["tool"] = graph_tool(g, mine, it.glyph_symbols) or pdf.tool
        g["tool_guess"] = guess_tool(g["rect"], mine, it.texts, it.glyph_symbols)
    if CHECKING:
        check_step("graph titles and tools", graphs=graphs, symbols=symbols)
    line_names = add_bars_and_lines(graphs, symbols, it.paths, texts,
                                    lambda s, g, d: reportable(graphs, s, g, d, opts, page=page), page=page)
    if CHECKING:
        check_step("bars and lines", symbols=symbols, graphs=graphs)
    # heat maps: a point per tile, valued by the colour bar beside it
    pre_tiles = list(symbols) if page.roles is not None else []
    add_heat_tiles(graphs, symbols, it.paths, it.colour_strips, texts, it.pictures, opts.heatmap,
                   parts_of(page))
    if page.roles is not None:
        page.roles.symbols_changed(pre_tiles, symbols, "heat_tiles")
        claim_colour_bars(page.roles, it.colour_strips, texts)
    # capped error bars with no marker: a group's mean (an "H" on its side)
    if CHECKING:
        check_step("heat tiles", symbols=symbols)
    capped = lone_capped_bars(graphs, symbols, it.paths, lambda s: graph_for_symbol(graphs, s, page=page)[1], page=page)
    if page.roles is not None:
        page.roles.claim_symbols(capped, "data", roles.LIKELY, "lone_capped_bars")
    symbols += capped
    # the resolution of each symbol's coordinates (from the path drawing
    # it) decides how many digits its values are written with
    # (only the paths that drew a symbol, their shared Drawn: a table of
    # every path took 230 MB on 61676858-107's 1.5 million strokes.  Kept
    # beside the symbols, not as two more keys of each - which made
    # discrate-041-43's 720 000 bars dicts of twelve keys, 190 bytes more
    # than ten - for the drawing steps of the symbols there now)
    wanted = {s["idx"] for s in symbols}
    drawn = {p.idx: p.draw for p in it.paths if p.idx in wanted}
    n = _Naming(graphs, symbols, texts, blobs, boxes, it, line_names, opts, page)
    for step in NAMING_STEPS:
        before = len(symbols)
        was = list(symbols) if page.roles is not None else []
        step.run(n)
        if page.roles is not None:
            page.roles.symbols_changed(was, symbols, "naming " + step.name)
            claim_naming_step(page.roles, step.name, n)
        if opts.debug:
            print("[debug] page %d naming %s: symbols %d -> %d" % (pno, step.name, before, len(symbols)),
                  file=sys.stderr)
        if CHECKING:
            check_step("naming step " + step.name, symbols=symbols, graphs=graphs)
    assert n.namer is not None              # (the series_namer step always runs)
    rows = make_rows(pno, graphs, symbols, n.legend, n.namer, opts, n.errbars, drawn, page=page)
    name_box_slots(rows)
    return rows
