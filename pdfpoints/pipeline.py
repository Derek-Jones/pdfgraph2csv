"""The extraction pipeline: for every page, draw it, read its text, find
axes and graphs, find the markers (or bars / line vertices), name their
series from the legends and map each point through its graph's axes.
"""

from __future__ import annotations

import os
import sys
import time
from collections.abc import Iterator
from typing import Any, Callable, NamedTuple

from pdfminer.pdfpage import PDFPage

from . import observe
from .axes.added import warn_not_added
from .axes.logs import warn_not_log
from .charts.frame import turned_paths
from .context import PRODUCER, SETTINGS
from .geometry import path_bbox, transform_box
from .graphs.facets import (
    strip_named_panels,
    under_named_rows,
)
from .graphs.lattice import find_lattices
from .graphs.lookup import order_graphs
from .graphs.nongraphs import text_boxes
from .graphs.radial import drop_covered_graphs, find_radial, take_symbols
from .graphs.radial_rows import chart_graph, radial_rows
from .graphs.twin_axes import warn_twin_unsure
from .graphs.unread import misread_scales
from .model import CHECKING, Bar, Box, GraphOut, Point, Turn, check_step, label_box
from .normalise.outlined_text import outlined_text
from .normalise.outlined_text.letters import quarter_words
from .options import Options
from .output.legend_check import legend_differs
from .output.meta import RunInfo, graph_meta
from .output.row_record import Row
from .output.rows import make_rows
from .page import Page
from .parallel import Stopped, run_tasks
from .producers import (
    coverage_notes,
    graph_profile,
    graph_source,
    merge_invisible_copies,
    page_producers,
    producer_notes,
    warn_point_loss,
    warn_version,
)
from .producers.fingerprint import graph_features, guess, page_features
from .producers.profiles import current as producers_current
from .producers.profiles import install as install_producers
from .producers.recorded import PathsByX, graph_tool
from .producers.styles import score_tool
from .producers.tick_figures import MovedScales, feet_shift, tick_figures
from .read import memory
from .read.document import Document, has_vector_graphics
from .read.interpreter import Interpreter
from .rules import run_rules, run_steps
from .scope import let_go
from .stages import stage_cache
from .stages.charts import CHART_RULES
from .stages.graphs import find_page_graphs
from .stages.naming import NAMING_STEPS, NamingStep
from .stages.report import (
    axis_names,
    drop_flattened,
    drop_raster_legends,
    renumber_graphs,
    unpaired_lines,
    warn_pictures,
    why_lines,
)
from .stages.run import PageRun
from .stages.setup import page_turn, scanned_page, turn_matrix
from .stages.symbols import FIND_RULES, GRAPH_RULES, find_page_symbols  # noqa: F401
from .stages.text import read_page_text
from .stages.titles import (
    describe_graphs,
    drop_title_marks,
    for_output,
    share_pair_titles,
    share_row_labels,
)
from .stages.turned_parts import (
    TurnedFigures,
    TurnedPart,
    keep_part,
    turned_figures,
    turned_parts,
)
from .stages.validate import check_mapped_graphs, hidden_points
from .text.captions import find_figure_caption, text_lines
from .thresholds import apply_overrides
from .timing import timed
from .untrusted import forget_tolerated, tolerated


def extract(pdf_path: str, pages: set[int] | None = None, inside_only: bool = False, max_frac: float = 0.1, debug: bool = False,
            exclude_legend: bool = False, password: bytes = b"", info: RunInfo | None = None, errbars: bool = False,
            progress: Callable[[int, float], object] | None = None) -> list[Row]:
    """Return the data point rows of a PDF file (one rows.Row per point, read like a dict).
    `pages` limits the work to a set of page numbers.  If `info` is given
    (a meta.RunInfo) it receives the number of graphs found, the warnings,
    the pages skipped because memory ran out (each is reported on stderr
    at once, and the next page is tried - memory.py) and the --meta,
    --namecol and PDFPOINTS_WHY records.
    `progress`, if given, is called with each page number before the page
    is processed and the seconds since this call began (--progress).
    (The command line takes the rows page by page: extract_pages.)"""
    rows: list[Row] = []
    for page_rows, _ in extract_pages(pdf_path, pages, inside_only, max_frac, debug, exclude_legend, password, info,
                                      errbars, progress):
        rows += page_rows
    return rows


def extract_pages(pdf_path: str, pages: set[int] | None = None, inside_only: bool = False, max_frac: float = 0.1,
                  debug: bool = False, exclude_legend: bool = False, password: bytes = b"", info: RunInfo | None = None,
                  errbars: bool = False,
                  progress: Callable[[int, float], object] | None = None, *, jobs: int = 1,
                  max_memory: int | None = None) -> Iterator[tuple[list[Row], bool]]:
    """extract's rows one page at a time, as each page ends: (the page's
    rows, whether it is the last page to be read), for pages that give
    rows.  The caller may let the rows of a page go before the next is
    read (cli: output/spill.py).
    With `jobs` over 1 the pages are read in that many processes
    (read_pages_apart), and their rows come in the order the pages end;
    `info` receives the same as from one process, in page order.
    `max_memory` is --max-memory, for those processes (None: each takes
    its share of the memory free)."""
    start = time.monotonic()
    with open(pdf_path, "rb") as f:
        pdf = Document(f.read(), password)
    opts = Options(inside_only, max_frac, debug, exclude_legend, errbars)
    if info is None:
        info = RunInfo()
    info.warnings = pdf.warnings
    memory.reserve()
    page_list = pdf.pages()
    wanted = [pno for pno in range(1, len(page_list) + 1) if not pages or pno in pages]
    if jobs > 1 and len(wanted) > 1 and not _one_process(opts):
        info.pages_read += wanted
        del pdf, page_list             # (the processes open the file themselves)
        yield from read_pages_apart(_Setup(pdf_path, password, opts, info, jobs, max_memory), wanted, info,
                                    progress, start)
        return
    final = wanted[-1] if wanted else 0
    for pno in wanted:
        if progress:
            progress(pno, time.monotonic() - start)
        info.pages_read.append(pno)
        part = info.page_part()
        try:
            page_rows, out_of_memory = read_page(pdf, pno, page_list[pno - 1], opts, part)
        finally:
            info.merge(part)
        if out_of_memory:
            info.out_of_memory.append(pno)
        if page_rows:
            # (outside the try: what the caller does with them is not
            # the page's failure)
            yield page_rows, pno == final


def read_page(pdf: Document, pno: int, page: PDFPage, opts: Options, info: RunInfo) -> tuple[list[Row], bool]:
    """extract_page for page `pno`, its failures caught: (its rows, whether
    it ran out of memory).  A page that runs out is reported at once on
    stderr; one that fails otherwise is a warning (with --debug the error
    is raised)."""
    out_of_memory = False
    page_rows: list[Row] = []
    try:
        # (a page painting no path holds no graph: not drawn at all)
        if not has_vector_graphics(page):
            if opts.debug:
                print(f"[debug] page {pno}: no vector graphics, skipped", file=sys.stderr)
            return [], False
        page_rows = extract_page(pdf, pno, page, opts, info)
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
            pdf.warn(f"page {pno} could not be analysed ({type(e).__name__}: {e})")
            if os.environ.get("PDFPOINTS_TRACEBACK"):
                # (a developer option: where it failed, for a report;
                # ESEUR-013's typeguard error named no function)
                print(f"page {pno}:", file=sys.stderr)
                import traceback
                traceback.print_exc(file=sys.stderr)
    finally:
        # (malformed data read past on the page: untrusted.py)
        if opts.debug:
            for what, kind, n in tolerated():
                print(f"[debug] page {pno}: malformed data tolerated in {what}: {kind} x{n}", file=sys.stderr)
        forget_tolerated()
        # (the graph lookups and the dash index live in the page's
        # index, and go with it)
        # (and every page cache: scope.py)
        pdf.forget_page()
    if out_of_memory:
        # reported at once, not with the other warnings at the end:
        # the next page may run out too
        memory.release()
        print(f"warning: page {pno} ran out of memory and was skipped", file=sys.stderr, flush=True)
        memory.reserve()
    return page_rows, out_of_memory


# developer instruments that write one record of the run (or trace it on
# stderr): with any of them set, or with --debug, the pages are read in
# one process whatever --jobs says
_INSTRUMENTS = ("PDFPOINTS_ROLES", "PDFPOINTS_MARGINS", "PDFPOINTS_SCALED", "PDFPOINTS_SCALED_LOG",
                "PDFPOINTS_RULE_STATS", "PDFPOINTS_TRACE", "PDFPOINTS_PROVENANCE")


def _one_process(opts: Options) -> bool:
    """Whether the pages must be read in this process (see _INSTRUMENTS)."""
    return opts.debug or any(os.environ.get(v) for v in _INSTRUMENTS)


class _Setup:
    """What a process reading pages needs (read_pages_apart): the file,
    the options, the command line's settings and producer profiles, and
    its share of the memory."""
    __slots__ = ("habits", "jobs", "json", "json_internal", "max_memory", "opts", "password", "path", "producers",
                 "settings")

    def __init__(self, path: str, password: bytes, opts: Options, info: RunInfo, jobs: int,
                 max_memory: int | None) -> None:
        self.path, self.password, self.opts, self.jobs, self.max_memory = path, password, opts, jobs, max_memory
        self.json, self.json_internal, self.habits = info.json, info.json_internal, info.habits
        self.settings = {k: getattr(SETTINGS, k) for k in dir(SETTINGS) if not k.startswith("_")}
        self.producers = producers_current()


class _Worker:
    """A page-reading process's own state (set by _start_worker)."""
    pdf: Document
    page_list: list[PDFPage]
    opts: Options
    info: RunInfo


_WORKER = _Worker()


def _start_worker(setup: _Setup) -> None:
    """Set up a process that reads pages: the main process's settings,
    profiles and thresholds (PDFPOINTS_SET, checked there), its share of
    the memory, and the file opened."""
    SETTINGS.thaw()
    for k, v in setup.settings.items():
        setattr(SETTINGS, k, v)
    SETTINGS.freeze()
    install_producers(setup.producers)
    apply_overrides()
    memory.set_memory_limit(setup.max_memory, 1.0 / setup.jobs)
    memory.reserve()
    memory.collect_seldom()
    with open(setup.path, "rb") as f:
        _WORKER.pdf = Document(f.read(), setup.password)
    _WORKER.page_list = _WORKER.pdf.pages()
    _WORKER.opts = setup.opts
    _WORKER.info = info = RunInfo()
    info.json, info.json_internal, info.habits = setup.json, setup.json_internal, setup.habits


def _work_page(pno: int) -> tuple[list[tuple[Any, ...]], RunInfo, list[str], bool]:
    """Read page `pno` in a page-reading process: its rows (Row.pack), its
    part of the run's record, the warnings it added and whether it ran out
    of memory."""
    pdf = _WORKER.pdf
    before = len(pdf.warnings)
    part = _WORKER.info.page_part()
    rows, out_of_memory = read_page(pdf, pno, _WORKER.page_list[pno - 1], _WORKER.opts, part)
    return [r.pack() for r in rows], part, pdf.warnings[before:], out_of_memory


def read_pages_apart(setup: _Setup, wanted: list[int], info: RunInfo,
                     progress: Callable[[int, float], object] | None,
                     start: float) -> Iterator[tuple[list[Row], bool]]:
    """extract_pages with the pages read in `setup.jobs` processes
    (parallel.py): the rows of each page in page order, each as soon as
    it and the pages before it have ended, its part of the record, its
    warnings and whether it ran out of memory gone to `info` first, as in
    one process (so each page's CSV files can be written then: cli.main);
    a page whose process stopped (the system killed it, or it crashed) is
    a warning, and skipped."""
    parts: dict[int, tuple[RunInfo, list[str], bool, list[Row]]] = {}
    nxt = 0                                # (the first page not yet merged)
    left = len(wanted)

    def began(pno: int) -> None:
        if progress:
            progress(pno, time.monotonic() - start)

    for pno, result in run_tasks(_start_worker, (setup,), _work_page, wanted, setup.jobs, began):
        left -= 1
        if isinstance(result, Stopped):
            stopped = (f"page {pno} was skipped: the process reading it stopped "
                       "(killed by the system - out of memory? - or crashed)")
            parts[pno] = (info.page_part(), [stopped], False, [])
        else:
            packed, part, warnings, out_of_memory = result
            parts[pno] = (part, warnings, out_of_memory, [Row(*t) for t in packed])
        while nxt < len(wanted) and wanted[nxt] in parts:
            part, warnings, out_of_memory, rows = parts.pop(wanted[nxt])
            info.merge(part)
            for w in warnings:
                if w not in info.warnings:
                    info.warnings.append(w)
            if out_of_memory:
                info.out_of_memory.append(wanted[nxt])
            nxt += 1
            if rows:
                yield rows, left == 0 and nxt == len(wanted)


_COLUMN_FRAC = 0.1  # a graph's paths: those within its width plus 10%


def extract_page(pdf: Document, pno: int, pdf_page: PDFPage, opts: Options, info: RunInfo) -> list[Row]:
    """The pipeline for one page: draw it, read its text, find the axes and
    graphs, find the markers (or bars / line vertices), name the series from
    the legends and map every point through its graph's axes.  The facts
    found about the page are kept in its page model (page.Page), the
    stages' results in its run (stages.run.PageRun).  Developer
    instruments (the role record, PDFPOINTS_ROLES) watch it as observers
    (observe.py), told as the page ends."""
    more: list[TurnedPart] | None = None
    parts: list[TurnedPart] = []
    rows: list[Row] = []
    run: PageRun | None = None
    while run is None:
        try:
            drawn = _draw_page(pdf, pno, pdf_page, opts)
        except BaseException:
            PRODUCER.end()
            raise
        if drawn is None:
            PRODUCER.end()
            return []
        # (a figure set sideways on an upright page is read apart, turned
        # upright: stages.turned_parts - told once the page's graphs are
        # known, the page then drawn again)
        parts = more or []
        for part in parts:
            keep_part(drawn.it, part.box, inside=False)
        try:
            rows, run = _part_rows(pdf, pno, pdf_page, opts, info, drawn, 0, whole=more is None, part=repr(parts) if parts else "")
        except TurnedFigures as found:
            more = found.parts
    lines = text_lines(run.texts) if parts else []
    before = max((r.graph for r in rows), default=0)
    for part in parts:
        ctm, unturn = turn_matrix(pdf_page, part.turn)
        it = Interpreter(pdf, pno)
        with timed("page: interpret again (a turned figure)"):
            it.run_page(pdf_page, ctm)
        keep_part(it, transform_box(ctm, part.box), inside=True)
        added, _ = _part_rows(pdf, pno, pdf_page, opts, info, _Drawing(it, part.turn, unturn), before,
                              find_figure_caption(part.box, lines, [part.box]), part=repr(part))
        rows += added
        before = max((r.graph for r in added), default=before)
    return rows


def _part_rows(pdf: Document, pno: int, pdf_page: PDFPage, opts: Options, info: RunInfo, drawn: _Drawing, before: int,
               caption: tuple[str, str] = ("", ""), whole: bool = False, part: str = "") -> tuple[list[Row], PageRun]:
    """The rows of a drawn page, or of its part drawn turned: graphs
    numbered on from `before`, `caption` that of the figure round it.
    `whole`: figures set sideways may be among its graphs still
    (TurnedFigures raised then)."""
    page = Page(pno, drawn.it, debug=opts.debug, turn=drawn.turn, unturn=drawn.unturn)
    page.outer_caption = caption
    run = PageRun(pdf, pno, opts, info, page)
    run.before, run.whole, run.part = before, whole, part
    try:
        return _page_rows(run, pdf_page), run
    finally:
        PRODUCER.end()
        observe.end(page)


_PROVENANCE_ENV = "PDFPOINTS_PROVENANCE"   # (devtools/provenance.py's switch: the why record tells what axes came to)


_TEXTS_FEW = 5      # fewer texts than this on a page: its text may be outlines (9ec64a6328da: none)


_TURN_PARTS_MAX = 4000   # a page's turn told by its outlined numbers on up to 4000 shapes (e093090c3552: 700)


class _Drawing(NamedTuple):
    """A page drawn, upright: its interpreter, and the turn read off it
    (degrees, and the map back to PDF page points; 0 and None unturned)."""

    it: Interpreter
    turn: Turn
    unturn: Callable[[Point], Point] | None


def _draw_page(pdf: Document, pno: int, pdf_page: PDFPage, opts: Options) -> _Drawing | None:
    """Draw page `pno`, again turned upright where its content is drawn
    turned; None for a scanned page (no graph)."""
    it = Interpreter(pdf, pno)
    with timed("page: interpret"):
        it.run_page(pdf_page)
    _drop_off_page(it, pdf_page)
    if scanned_page(it, pdf_page):
        if opts.debug:
            print(f"[debug] page {pno}: a scanned page (one picture over the page, its text invisible "
                  "OCR): its strokes trace the scan, no graph", file=sys.stderr)
        return None
    if opts.debug and it.skipped_forms:
        print(f'[debug] page {pno}: {len(it.skipped_forms)} embedded diagram(s) by a program that draws no charts left unread ({", ".join(sorted(set(it.skipped_forms)))})', file=sys.stderr)
    if opts.debug and it.op_errors:
        for (op, kind), (n, msg) in sorted(it.op_errors.items()):
            print(f"[debug] page {int(pno)}: operator {op} raised {kind} {int(n)} time(s) (ignored): {msg}", file=sys.stderr)
    turn = page_turn(it.texts)
    if not turn and sum(1 for t in it.texts if t.text.strip(" \ufffd")) < _TEXTS_FEW:
        # (letters of no known character aside: pdf-stress seed 13's
        # 652bd2b4af38, eight of them, all else outlines)
        # (its text drawn as outlines: pdf-stress seed 21's 9ec64a6328da,
        # a ggplot2 page turned by pdftocairo)
        turn = page_turn(quarter_words(it.paths))
        if not turn and sum(len(p.subpaths) for p in it.paths) <= _TURN_PARTS_MAX:
            # (or its numbers alone, letters of no font known: pdf-stress
            # seed 20's e093090c3552)
            turn = page_turn(outlined_text(it.paths, page=Page(pno, it))[0] + [t for t in it.texts if not t.text.strip(" \ufffd")])
    unturn: Callable[[Point], Point] | None = None
    if turn:
        # a page whose content is drawn turned is read turned upright
        ctm, unturn = turn_matrix(pdf_page, turn)
        it = Interpreter(pdf, pno)
        with timed("page: interpret again (turned)"):
            it.run_page(pdf_page, ctm)
    # (wkhtmltopdf's fully transparent copy of every marker: joined with the
    # face drawn in it where the producer's profile says it draws them)
    visible = merge_invisible_copies(it.paths, it.invisible, pdf.source)
    if visible is not it.paths:
        if opts.debug:
            print(f"[debug] page {pno}: invisible marker copies joined with their faces, {len(it.paths)} paths to {len(visible)} "
                  "(producer profile: invisible_copies)", file=sys.stderr)
        it.paths = visible
    return _Drawing(it, turn, unturn)


def _page_rows(run: PageRun, pdf_page: PDFPage) -> list[Row]:
    """extract_page's work, for its run `run` on a drawn page."""
    pdf, pno, opts, info, page = run.pdf, run.pno, run.opts, run.info, run.page
    it = page.drawn
    # what the producer profiles say of this page's drawing: the tolerances
    # of positions and colours (producers.page_producers)
    page.producers = pp = page_producers(it.paths, pdf.source)
    # (the producers and the tool guess read the whole drawing: the text
    # stage keeps copies of a path once - normalise.copies)
    page.all_paths = it.paths
    PRODUCER.start(run.pno, pp.tolerance_pt, pp.colour_tolerance)
    if opts.debug and pp.known:
        print(f'[debug] page {pno}: producer known ({", ".join(sorted({n for pr in pp.profiles for n in pr.names}))}): '
              f'tolerance {pp.tolerance_pt:g} pt', file=sys.stderr)
    page.media = _mediabox(pdf_page) if not page.turn else None
    observe.start(page, it)
    # (the text and graph stages read back while their code and the page are
    # the same: stages/stage_cache.py, PDFPOINTS_STAGE_CACHE)
    cached = stage_cache.wanted(run)
    if cached and not stage_cache.checking() and stage_cache.load(run, it):
        graphs, charts = run.geometry, run.charts
    else:
        capture = stage_cache.Capture(run) if cached else None
        try:
            with timed("page: text"):
                run.texts, run.text_parts, run.blobs = read_page_text(it, page=page, tracer=run.tracer)
            observe.found(page, "text read", text_parts=run.text_parts)
            # boxes that may hold notes: they excuse their text from the word limit
            # of a graph and their dashed borders from being points
            run.boxes = text_boxes(it.paths)
            with timed("page: graphs"):
                graphs = find_page_graphs(it, run.texts, run.boxes, pno, opts.debug, page=page)
            # polar, radar and ternary charts: no x and y axes (graphs/radial.py);
            # graphs of axes read in them are misreadings
            charts = find_radial(it.paths, run.texts, page.graph_facts.axes, graphs)
            if charts:
                graphs = drop_covered_graphs(graphs, charts)
                if opts.debug:
                    for c in charts:
                        print(f"[debug] page {pno} {c.kind} chart at {tuple(round(v, 2) for v in c.box)}",
                              file=sys.stderr)
            run.geometry, run.charts = graphs, charts
        finally:
            printed, warned = capture.done() if capture is not None else ("", [])
        if cached:
            if stage_cache.checking():
                was = stage_cache.kept_summary(run, it)
                if was is not None and was != stage_cache.summary(run):
                    raise AssertionError(f"stage cache: page {pno} kept {was} but read {stage_cache.summary(run)}")
            stage_cache.save(run, it, printed, warned)
    if run.whole and not page.turn and (sideways := turned_figures(graphs, run.texts, page=page) + turned_parts(it, graphs)):
        raise TurnedFigures(sideways)
    observe.found(page, "graphs found", graphs=graphs, paths=it.paths, charts=charts, texts=run.texts)
    if CHECKING:
        check_step("page text and paths", texts=run.texts, paths=it.paths)
    if os.environ.get(_PROVENANCE_ENV):
        # (what the page's axes came to - stages.report.unpaired_lines)
        lines = unpaired_lines(pno, page.graph_facts.axes, graphs if graphs or not charts else [])
        info.why.extend(lines)
        if info.json:
            info.page_why[pno] = info.page_why.get(pno, []) + lines
    alike = misread_scales(page.graph_facts.axes, graphs, page.axis_facts.bare_axes)
    if alike:
        pdf.warn(f"page {pno}: numeric axis values read as all " + ("zeroes" if alike == "0" else f'"{alike}"'))
        info.misread_pages.append(pno)
    if not graphs and not charts:
        return []
    # (made for the axes: a million pieces of axis lines, and each rectangle
    # four times over, on a page of 230 000 square markers)
    for name in ("segments", "filled boxes by left side", "coloured strokes and shapes", "filled tops", "filled right ends"):
        page.index.drop(name)
    info.graphs += len(graphs) + len(charts)
    if pno not in info.graph_pages:
        info.graph_pages.append(pno)   # (named when no page gives points: cli)
    # graphs are numbered on each page from 1 (the user asked for this)
    run.first_no = 1

    # markers, less the shapes that only look like markers once the
    # graphs are known (filters/placed.py)
    with timed("page: symbols"):
        symbols = find_page_symbols(pdf, it, run.text_parts, page=page, tracer=run.tracer)
    if charts:
        kept = take_symbols(charts, symbols)
        observe.found(page, "radial points", symbols=symbols, kept=kept)
        symbols = kept
    run.symbols = symbols
    with timed("page: charts, naming, rows"):
        rows = _graph_rows(run) if graphs else []
    if charts:
        rows, run.graphs = _chart_rows(run, rows)
    described = run.graphs
    # (a graph whose data are a picture, with only its legend read, writes
    # nothing: stages.report.drop_raster_legends)
    rows = drop_raster_legends(described, rows, it.pictures,
                               [(s.cx, s.cy) for s in run.symbols if s.picture])
    # (nor does one whose plot is a drawing flattened into slivers)
    rows = drop_flattened(pno, described, rows, it.paths, it.pictures, pdf.warn)
    run.rows = rows
    renumber_graphs(described, rows, run.before)
    # (what the producers' habits mean for each graph's points)
    by_graph: dict[int, list[Row]] = {}
    for r in rows:
        by_graph.setdefault(r.graph, []).append(r)
    feat: dict[str, Any] | None = None
    for g in described:
        if g.get("producer") is not None and g.get("no"):
            notes = producer_notes(g, by_graph.get(g["no"], []), bool(page.turn))
            if notes:
                g["producer_notes"] = notes
        elif g.get("no") and (info.json or info.habits) and producers_current().fingerprints:
            # (no profile: a guess at the route from the fingerprints, a hint
            # in the JSON only - producers.fingerprint)
            box = _mediabox(pdf_page)
            if feat is None:
                feat = page_features(page.all_paths, len(it.glyph_symbols), pdf.fonts, pdf.operator_pairs(pno), box)
            hint = guess(graph_features(feat, g["rect"], box), producers_current().fingerprints)
            if hint is not None:
                g["producer_guess"] = hint
    # (data points drawn as a picture in a plot: not read, but told of)
    warn_pictures(pno, described, it.pictures, pdf.warn,
                  [(s.cx, s.cy) for s in run.symbols if s.picture])
    axis_names(pno, described, run.texts, info, page=page)
    # (how well each graph was read, from its mapped points and its labels:
    # written in the record of why it exists - stages.validate)
    for w in check_mapped_graphs(pno, described, rows, run.texts, bool(page.turn), hidden_points(run.symbols)):
        pdf.warn(w)
    why = why_lines(pno, described)
    info.why.extend(why)
    if info.json:
        # (what its axes came to, and the why of the page's other parts)
        why = info.page_why.get(pno, []) + why
    warn_twin_unsure(pno, described, rows, pdf.warnings)
    warn_not_log(pno, described, pdf.warnings)
    warn_not_added(pno, described, pdf.warnings)
    info.meta.extend(graph_meta(pno, described, rows))
    if info.json:                      # (as with --habits)
        from .output.jsonout import graph_records  # (10 ms to load)
        if info.habits:
            info.page_rules[pno] = list(run.tracer.fired)
            info.habit_graphs.extend(graph_records(pno, described, info, page=page, habit=True))
        info.page_why[pno] = why
        info.json_graphs.extend(graph_records(pno, described, info, page=page))
    return rows


_OFF_PAGE_PT = 1.0  # wholly outside the page's box by more than 1 pt (electronics-11-03827-016)


def _drop_off_page(it: Interpreter, pdf_page: PDFPage) -> None:
    """Drawing wholly outside the page's crop box (or media box) is never
    seen: electronics-11-03827-016's page holds a whole figure of six
    charts drawn below it (y down to -260), whose date labels made x axes
    of the charts above.  Its paths and text go."""
    box = None
    try:
        box = tuple(float(v) for v in pdf_page.cropbox)
    except (AttributeError, TypeError, ValueError):
        box = _mediabox(pdf_page)
    if box is None or len(box) != 4:
        return
    x0, y0, x1, y1 = min(box[0], box[2]), min(box[1], box[3]), max(box[0], box[2]), max(box[1], box[3])
    m = _OFF_PAGE_PT

    def off(b: Box) -> bool:
        return b[2] < x0 - m or b[0] > x1 + m or b[3] < y0 - m or b[1] > y1 + m
    it.paths[:] = [p for p in it.paths if not off(path_bbox(p))]
    it.texts[:] = [t for t in it.texts if not label_box(t) or not off(t.bbox)]


def _mediabox(pdf_page: PDFPage) -> Box | None:
    """A page's MediaBox (pdfminer's page), or None."""
    try:
        x0, y0, x1, y1 = (float(v) for v in pdf_page.mediabox)
    except (AttributeError, TypeError, ValueError):
        return None
    return (x0, y0, x1, y1)


def _chart_rows(run: PageRun, rows: list[Row]) -> tuple[list[Row], list[GraphOut]]:
    """The rows of a page's polar, radar and ternary charts added to the
    other graphs' rows, and the charts' graph records put among the graphs
    in reading order (the graphs' own order kept)."""
    charts, graphs, texts, it = run.charts, run.graphs, run.texts, run.it
    cgraphs = [chart_graph(c) for c in charts]
    first = len(run.geometry) + 1          # (after the page's other graphs)
    # (a chart's own labels are no title: the "90°" over a polar plot)
    own = set().union(*(c.labels for c in charts))
    told = describe_graphs(cgraphs, [t for t in texts if id(t) not in own], run.symbols, first, run.opts.debug,
                           page=run.page)
    for d in told:
        d["rot"] = 0                       # (the charts are read as drawn)
        d["tool"] = it.paths[0].draw.tool if it.paths and it.paths[0].draw.tool else ""
    cgraphs_out = for_output(told)
    if CHECKING:
        check_step("radial chart titles", described=cgraphs_out)
    out = list(rows) + [Row.of(r) for r in radial_rows(run.pno, charts, cgraphs_out, it.paths, texts)]
    ordered = order_graphs(graphs + cgraphs_out)
    merged = list(graphs)
    for g in cgraphs_out:
        k = next(i for i, h in enumerate(ordered) if h is g)
        before = [h for h in ordered[:k] if any(h is m for m in merged)]
        at = max((i for i, m in enumerate(merged) if before and m is before[-1]), default=-1) + 1
        merged.insert(at, g)
    rank = {id(g): i for i, g in enumerate(merged)}
    by_no = {g["no"]: rank[id(g)] for g in merged}
    out.sort(key=lambda r: by_no.get(r.graph, 0))      # (stable: each graph's rows in order)
    return out, merged


def _graph_rows(run: PageRun) -> list[Row]:
    """The rows of a page's graphs of x and y axes: the graph rules, the
    titles and tools, the chart rules, the naming steps and the rows (see
    extract_page)."""
    page, it, opts, texts = run.page, run.it, run.opts, run.texts
    run.symbols = run_rules(GRAPH_RULES, run.symbols, run.graph_context(), run.tracer)

    # titles and turned graphs before anything that reads text around a
    # graph (legends, twin scales): the graphs as found become the graphs
    # described (the same dicts: stages.titles.describe_graphs)
    graphs = describe_graphs(run.geometry, texts, run.symbols, run.first_no, opts.debug, page=page)
    share_pair_titles(graphs, texts, run.symbols, page=page)
    # (panels named under their x names, or by strips outlined darker)
    under_named_rows(graphs, texts)
    strip_named_panels(graphs, texts, page=page)
    # (lattices of panels, once titles are known: one graph each)
    by_x = page.index.get("paths by x", it.paths, lambda: PathsByX(it.paths))
    find_lattices(graphs, texts, by_x.between, page=page)
    share_row_labels(graphs)
    run.symbols = drop_title_marks(run.symbols, graphs, texts)
    observe.found(page, "titles", graphs=graphs, texts=texts, symbols=run.symbols)
    # (the program is judged by the whole drawing, copies and all:
    # normalise.copies keeps each copy once for the reading)
    if page.all_paths is not it.paths:
        by_x = page.index.get("all paths by x", page.all_paths, lambda: PathsByX(page.all_paths))
    moved_scales: MovedScales = {}
    for g in graphs:
        x0, _, x1, _ = g["rect"]
        mine = by_x.between(x0 - _COLUMN_FRAC * (x1 - x0), x1 + _COLUMN_FRAC * (x1 - x0))
        g["tool"] = graph_tool(g, mine, it.glyph_symbols) or run.pdf.tool
        guessed, scores, evidence = score_tool(g["rect"], mine, it.texts, it.glyph_symbols)
        g["tool_guess"] = guessed
        # what pdf-habits.sh measured of the program that wrote the PDF
        # (producers.profiles): its accuracy decides the digits written
        g["producer"] = prof = graph_profile(g["rect"], mine, run.pdf.source)
        warn_point_loss(prof, run.pdf.warn)
        warn_version(prof, run.pdf.warn)
        tick_figures(g, prof, guessed, mine, moved_scales, run.pdf.warn)
        if prof is None and (run.info.json or run.info.habits):
            notes = coverage_notes(graph_source(g["rect"], mine) or run.pdf.source)
            if notes:
                g["producer_notes"] = notes
        if run.info.habits:
            g["tool_scores"], g["tool_evidence"] = scores, evidence
    if CHECKING:
        check_step("graph titles and tools", described=for_output(graphs), symbols=run.symbols)
    graphs_out = run.graphs = for_output(graphs)
    # bars, line vertices, heat tiles, lone capped error bars
    ctx = run.chart_context()
    run.symbols = run_rules(CHART_RULES, run.symbols, ctx, run.tracer)
    let_go(turned_paths)                  # (a second copy of every path of straight pieces)
    run.line_names = ctx.line_names
    for g_out in graphs_out:
        if g_out["y"].get("label_ticks"):
            feet_shift(g_out, [s for s in run.symbols if isinstance(s, Bar) and run.graph_of(s) is g_out])
    # the resolution of each symbol's coordinates (from the path drawing
    # it) decides how many digits its values are written with
    # (only the paths that drew a symbol, their shared Drawn: a table of
    # every path took 230 MB on 61676858-107's 1.5 million strokes.  Kept
    # beside the symbols, not as two more keys of each - which made
    # discrate-041-43's 720 000 bars dicts of twelve keys, 190 bytes more
    # than ten - for the drawing steps of the symbols there now)
    wanted = {s.idx for s in run.symbols}
    run.drawn = {p.idx: p.draw for p in page.all_paths if p.idx in wanted}   # (copies too: normalise.copies)
    def call(step: NamingStep) -> None:
        with observe.changes(page, run.symbols, "naming " + step.name):
            step.run(run)

    def noted(step: NamingStep, before: int, _r: None) -> bool:
        observe.found(page, "naming step", step=step.name, run=run)
        if opts.debug:
            print(f"[debug] page {run.pno} naming {step.name}: symbols {before} -> {len(run.symbols)}",
                  file=sys.stderr)
        return False
    run_steps(NAMING_STEPS, call, where="naming step", before=lambda _st: len(run.symbols), after=noted,
              check=lambda where, _n: check_step(where, symbols=run.symbols, described=graphs_out))
    assert run.namer is not None              # (the series_namer step always runs)
    rows = make_rows(run.pno, graphs_out, run.symbols, run.legend, run.namer, opts, run.errbars, run.drawn, page=page)
    if opts.debug:
        for line in legend_differs(rows, run.serving):
            print(f"[debug] page {run.pno} legend check: {line}", file=sys.stderr)
    # (a graph with an unread axis and no rows - not a scatter plot of more
    # than four points - is no graph at all: graphs.unread)
    kept = {r.graph for r in rows}
    graphs_out[:] = [g for g in graphs_out if not ((g["x"].get("unread") or g["y"].get("unread"))
                                                   and g["no"] not in kept)]
    return rows
