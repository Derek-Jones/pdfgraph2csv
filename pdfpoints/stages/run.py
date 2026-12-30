"""One page's run: what each stage of the pipeline produces, in one typed
record (claude/refactor-2026-12-07.md section 3.1).

The page model (page.Page) holds the facts the steps find about the page
- the axis lines, the graph boxes, the arrows; this holds the stages'
results - the drawing, the texts, the graphs, the live list of symbols,
the legend, the namer, the rows.  Each field is set by the stage named
beside it and read by those after it, so a step's inputs show in one
type instead of travelling down long argument lists, and the rule chains'
contexts and the naming steps read them here.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

# (imported at run time, not only for type checking: NamingRun's
# annotations must resolve for typeguard, which checks each naming step's
# argument against it)
from ..charts.errbars import ErrorBars
from ..graphs import graph_for_symbol
from ..model import (
    Blob,
    Box,
    Drawn,
    GraphGeometry,
    GraphOut,
    Legend,
    PartKey,
    Symbol,
    Text,
)
from ..naming.legend import SeriesNamer
from ..options import Options
from ..page import Page
from ..parts import untiled
from ..read.interpreter import Interpreter
from ..rules import ChartContext, GraphContext, Tracer

if TYPE_CHECKING:
    from ..graphs.radial_common import Chart
    from ..output.meta import RunInfo
    from ..output.row_record import Row
    from ..read.document import Document


class PageRun:
    """The stage results of one page (see the module's docstring)."""

    __slots__ = (
        "before",
        "blobs",
        "boxes",
        "charts",
        "drawn",
        "end_names",
        "end_texts",
        "errbars",
        "first_no",
        "geometry",
        "graphs",
        "info",
        "it",
        "legend",
        "line_names",
        "namer",
        "opts",
        "page",
        "part",
        "pdf",
        "pno",
        "rows",
        "serving",
        "symbols",
        "text_parts",
        "texts",
        "tracer",
        "whole",
    )

    def __init__(self, pdf: Document, pno: int, opts: Options, info: RunInfo, page: Page) -> None:
        self.pdf, self.pno, self.opts, self.info, self.page = pdf, pno, opts, info, page
        self.tracer = Tracer(pno, opts.debug, info.habits)
        # -- setup: the page drawn (turned upright if its content is turned)
        self.it: Interpreter = page.drawn
        # -- text (stages.text)
        self.texts: list[Text] = []
        self.text_parts: set[PartKey] = set()
        self.blobs: list[Blob] = []           # words drawn as outlines, not read
        # -- graphs (stages.graphs, graphs.radial)
        self.boxes: list[Box] = []            # boxes that may hold notes
        self.geometry: list[GraphGeometry] = []  # the graphs as found
        # -- titles and tools (stages.titles): the same graphs described
        self.graphs: list[GraphOut] = []
        self.charts: list[Chart] = []         # polar, radar and ternary charts
        self.before = 0                       # the page's graphs numbered already (figures set sideways: stages.turned_parts)
        self.part = ""                        # which part of the page this is, where figures set sideways are read apart (the stage cache's key)
        self.whole = False                    # may its graphs show figures set sideways (stages.turned_parts)
        self.first_no = 0                     # the number of the page's first graph
        # -- symbols (stages.symbols, stages.charts): the live list
        self.symbols: list[Symbol] = []
        self.line_names: dict[int, str] = {}  # id(line vertex symbol) -> series name (CHART_RULES)
        self.drawn: dict[int, Drawn] = {}     # drawing step -> how it was drawn, of the symbols' paths
        # -- naming (stages.naming)
        self.legend = Legend()
        self.end_names: dict[tuple[int, tuple[str, bool, str]], str] = {}
        self.serving: dict[int, list[str]] = {}  # graph number -> the names of the legend that serves it (naming.legend.blocks)
        self.end_texts: set[int] = set()      # ids of the texts naming series at their ends
        self.errbars: dict[int, ErrorBars] = {}
        self.namer: SeriesNamer | None = None  # (made by the series_namer step)
        # -- output
        self.rows: list[Row] = []

    def graph_of(self, s: Symbol) -> GraphOut:
        """The graph symbol `s` belongs to."""
        return graph_for_symbol(self.graphs, s, page=self.page)[1]

    def graph_context(self) -> GraphContext:
        """The graph rules' view of the run (heat map tiles make no dash
        markers: gopinath2014mutations-004's tile edges gave 13 364)."""
        return GraphContext(self.page, self.it, untiled(self.it.paths, self.page), self.geometry, self.texts,
                            self.boxes)

    def chart_context(self) -> ChartContext:
        """The chart rules' view of the run."""
        return ChartContext(self.page, self.it, self.graphs, self.texts, self.opts)


class NamingRun(Protocol):
    """What a naming step (stages.naming.NAMING_STEPS) may use of the page's
    run: PageRun has it all, but a step annotated with this one can read
    only these - mypy rejects a naming step that reaches for the document,
    the run record, the tracer, the graphs as found or the rows - and can
    set only the fields that are not properties: the symbols, the legend,
    the names and texts it finds, the error bars and the namer."""

    symbols: list[Symbol]
    legend: Legend
    line_names: dict[int, str]
    end_names: dict[tuple[int, tuple[str, bool, str]], str]
    serving: dict[int, list[str]]
    end_texts: set[int]
    errbars: dict[int, ErrorBars]
    namer: SeriesNamer | None

    @property
    def page(self) -> Page: ...

    @property
    def it(self) -> Interpreter: ...

    @property
    def opts(self) -> Options: ...

    @property
    def texts(self) -> list[Text]: ...

    @property
    def blobs(self) -> list[Blob]: ...

    @property
    def boxes(self) -> list[Box]: ...

    @property
    def graphs(self) -> list[GraphOut]: ...

    def graph_of(self, s: Symbol) -> GraphOut: ...

