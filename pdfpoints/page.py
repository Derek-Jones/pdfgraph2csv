"""The page model: everything known about the page being analysed.

One `Page` is made for each page by pipeline.extract_page and passed, as
the keyword argument `page`, to every step that reads or adds a fact about
the page as a whole.  (These facts were once module-level state, reset per
page, that steps read without saying so: which step depended on which was
invisible - outlined_text's reading of specks as text decided, through
`blob_parts`, which shapes symbols.find_symbols kept.)

Each field says which step sets it and which steps read it.  The drawn
content (the interpreter's paths, texts, ...) is reached through
`page.drawn`; `page.index` holds the spatial indexes of that content,
built once on first use (spatial.PageIndex).
"""

from __future__ import annotations

from collections.abc import Set as AbstractSet
from typing import TYPE_CHECKING, Any, Callable

from .model import Axis, BareAxis, Box, Label, Line, PartKey, Point, Text
from .spatial import PageIndex

if TYPE_CHECKING:
    from .observe import Observer
    from .read.interpreter import Interpreter


class TextFacts:
    """The page facts set while reading the page's text (stages.text.read_page_text)."""
    __slots__ = (
        "blob_parts",
        "break_marks",
        "clock_times",
        "hiding_paths",
        "joined_labels",
        "minus_paths",
        "nominal_labels",
        "subscripts",
    )

    def __init__(self) -> None:
        # bboxes of small curved strokes, axis-break wiggles
        # (scales.find_break_marks); read by scales.piecewise_axis
        self.break_marks: list[Box] = []
        # drawing steps of boxes painted over text (occlusion.drop_hidden_glyphs,
        # outlined_text._glyph_parts); read by stages.symbols.find_page_symbols
        self.hiding_paths: set[int] = set()
        # drawing steps of dashes that are the minus signs of labels
        # (outlined_text); read by axes.segments._page_segments (no tick marks)
        self.minus_paths: set[int] = set()
        # outline parts of unread outlined "words" (outlined_text); read by
        # symbols.find_symbols (a filled stroke may still be a marker's arm)
        self.blob_parts: AbstractSet[PartKey] = frozenset()
        # non-numeric label candidates: short texts and unread words; read
        # by axes (category axes, titles), labels.nominal_axis
        self.nominal_labels: list[Label] = []
        # level texts too long to be a label, of two words or more: perhaps
        # labels set close together and read as one (labels._words_on_places
        # splits them when each word lies on a tick - zheng-phd-143)
        self.joined_labels: list[Text] = []
        # ids of the small numbers joined as subscripts to the words before
        # them in nominal_labels ("N" + "2": text.join_subscripts); read by
        # axes.find_axes (no tick numbers)
        self.subscripts: set[int] = set()
        # whether any nominal label holds a clock time ("00:00"), worked out
        # on first use; read by axes.build (date-time category labels)
        self.clock_times: bool | None = None


class AxisFacts:
    """The page facts set by axes.find_axes."""
    __slots__ = ("all_lines", "bare_axes", "dark_lines", "tick_colours")

    def __init__(self) -> None:
        # axis lines with ticks but no labels: {orient, pos, lo, hi, tick_pos};
        # read by axes and graphs (shared and borrowed axes, open panels)
        self.bare_axes: list[BareAxis] = []
        # merged dark, and any-shade, horizontal and vertical lines
        # ([(lo, hi, pos)], [(lo, hi, pos)]); read by graphs
        self.dark_lines: tuple[list[Line], list[Line]] = ([], [])
        self.all_lines: tuple[list[Line], list[Line]] = ([], [])
        # the colours of the open strokes at each rounded position, by
        # orientation ("h", "v"), from the last segment scan
        # (axes.segments); read by axes.ticks (legend line samples)
        self.tick_colours: dict[str, dict[float, set[tuple[float, ...] | None]]] = {"h": {}, "v": {}}


class GraphFacts:
    """The page facts set by stages.graphs.find_page_graphs."""
    __slots__ = ("axes", "chart_frames", "graph_rects", "label_size", "leaders", "strips", "xlabel_zones")

    def __init__(self) -> None:
        # rectangles of all graphs found on the page; read by legend, titles,
        # pipeline (captions, rebuilt circles)
        self.graph_rects: list[Box] = []
        # the axes found (stages.graphs), for the charts of upright axes
        # side by side that no graph pairs (graphs.radial: parallel
        # coordinates)
        self.axes: list[Axis] = []
        # (x0, x1, bottom of the x tick labels, graph rect) of each graph;
        # read by titles._find_title
        self.xlabel_zones: list[tuple[float, float, float, tuple[float, ...]]] = []
        # the typical tick-label font size; read by titles._find_title
        self.label_size = 0.0
        # graph rect -> the box drawn round the whole chart
        # (graphs.set_graph_backgrounds); read by titles._find_title
        self.chart_frames: dict[tuple[float, ...], Box] = {}
        # facet strips cut off the panels of a lattice
        # (producers.habits.r.trim_strips); read by titles._find_title
        self.strips: list[Box] = []
        # the two ends of each short open stroke of one to three upright or
        # level segments: the leader lines of callouts (stages.graphs);
        # read by titles._find_title
        self.leaders: list[tuple[Point, Point]] = []


class SymbolFacts:
    """The page facts set by stages.symbols.find_page_symbols."""
    __slots__ = ("arrows",)

    def __init__(self) -> None:
        # arrows pointing from labels at points (filters.drawn.drop_arrowheads):
        # (tip, unit direction, free end, head size); read by datalabels
        self.arrows: list[tuple[Point, Point, Point, float]] = []


class Page:
    """Facts about one page, set and read by the steps of the pipeline: the
    facts each stage finds kept together (text_facts, axis_facts,
    graph_facts, symbol_facts), each typed and slotted."""

    __slots__ = (
        "axis_facts",
        "debug",
        "drawn",
        "graph_facts",
        "index",
        "number",
        "observers",
        "producers",
        "symbol_facts",
        "text_facts",
        "turn",
        "unturn",
    )

    def __init__(self, number: int) -> None:
        # page number in the document, from 1 (progress and debug messages)
        self.number = number
        # --debug: steps that report what they found (parts.parts_of)
        self.debug = False

        # -- set by pipeline.extract_page ------------------------------------
        # the interpreter that drew the page (paths, texts, glyph_symbols,
        # colour_strips, pictures, images, image_marks), once drawn
        self.drawn: Interpreter | None = None
        # degrees the page's content was turned to be read upright
        # (stages.setup.page_turn), and the map from that frame back to PDF page
        # points; read by rows.make_rows
        self.turn = 0
        self.unturn: Callable[[Point], Point] | None = None

        # -- set while reading the page's text (stages.text.read_page_text)
        self.text_facts = TextFacts()
        # -- set by axes.find_axes
        self.axis_facts = AxisFacts()
        # -- set by stages.graphs.find_page_graphs
        self.graph_facts = GraphFacts()
        # -- set by stages.symbols.find_page_symbols
        self.symbol_facts = SymbolFacts()

        # spatial indexes of the drawn content, built on first use
        self.index = PageIndex(self)
        # developer instruments watching the page (observe.py: the role
        # record, devtools/roles.py): none in a normal run; told, never asked
        self.observers: tuple[Observer, ...] = ()
        # what the producer profiles say of the page's drawing
        # (producers.page_producers: the rules to skip, ...); None until drawn
        self.producers: Any = None
