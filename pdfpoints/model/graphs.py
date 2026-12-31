"""The records of graphs and what a graph holds besides its axes: its
lines, twin and facet facts, pictures, colour strips and bars, the
parts of the page found as rectangles, a timeline's events, producer
notes, the graph record at each stage, and the legend of a page.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from typing import (
    TYPE_CHECKING,
    Any,
    NamedTuple,
    Optional,
    TypedDict,
    Union,
)

from ..typing_compat import Required

if TYPE_CHECKING:
    from pdfminer.pdftypes import PDFStream

    from ..producers.profiles import Profile
else:
    from pdfminer.pdftypes import PDFStream
    # (a producer's profile is a class of a layer above: at run time any
    # value passes for it - typeguard checks the graph records' other keys)
    Profile = Any
from .axes import Axis, LinearMap, LogMap
from .basic import (
    RGB,
    AnyAxisKey,
    Box,
    Clip,
    Count,
    DrawStep,
    Extent,
    Matrix,
    Orient,
    Point,
    Turn,
    resolve_named_tuple,
)
from .drawing import Path, Subpath
from .marks import Symbol


class RowValues(TypedDict, total=False):
    """The columns of an output row as a step that cannot build
    output.Row (a lower layer: graphs.radial_rows) gives them; Row(values)
    reads them."""
    page: Required[int]
    graph: Required[int]
    symbol: Required[str]
    series: Required[str]
    color: Required[str]
    color_hex: Required[str]
    rotation: Required[float]
    symbol_size: Required[float]
    legend_key: Required[int]
    pdf_x: Required[float]
    pdf_y: Required[float]
    x_num: float        # x as a number, or
    x_cat: str          # as a category's name (one of the two)
    y_num: float
    z_coord: float
    x_digits: int
    y_digits: int
    z_digits: int


class LinePiece(TypedDict, total=False):
    """A data line, or a piece of one, as charts.lines finds it: its
    corners in drawing order, colour and style."""
    pts: Required[list[Point]]
    rgb: Required[RGB | None]
    dashed: Required[bool]          # drawn in dashes or dots
    width: Required[Extent | None]   # its stroke width (None: gathered from dashes, or not known)
    idx: Required[DrawStep]  # drawing step of its first piece
    clip: Clip | None        # the clip box when it runs out of it
    seen: bool              # two corners or more inside the plot
    flat: bool              # every segment axis-parallel (a frame or step)
    pieces: int             # pieces (or dashes) joined into it
    last: int               # drawing step of its last piece
    dash_lens: list[float]  # its dashes' lengths (a dashed line)
    steps: list[int]        # the drawing steps of its dashes (a dashed line)
    holes: list[tuple[float, float]]  # x ranges of gaps far wider than its dash gaps (a dashed line)


class StrokePiece(LinePiece):
    """A stroked line, or a piece of one (charts.lines.stroked)."""
    clip: Required[Clip | None]  # type: ignore[misc]
    seen: Required[bool]  # type: ignore[misc]
    flat: Required[bool]  # type: ignore[misc]
    pieces: Required[int]  # type: ignore[misc]
    last: Required[int]  # type: ignore[misc]


class DashLine(LinePiece):
    """A line gathered from dashes drawn as shapes (charts.lines.dashed)."""
    dash_lens: Required[list[float]]  # type: ignore[misc]
    steps: Required[list[int]]  # type: ignore[misc]
    holes: Required[list[tuple[float, float]]]  # type: ignore[misc]


AnyLine = Union[LinePiece, StrokePiece, DashLine]


class LineSeries(LinePiece, total=False):
    """A data line as find_line_series returns it: `points`, its corners
    to report (after arrowheads and regridding)."""
    points: Required[list[Point]]


class TwinInfo(TypedDict, total=False):
    """A graph with a scale on both sides (graphs.twin_axes): which data
    axis has two, the sides' names and the two scales' titles."""
    axis: Required[Orient]
    sides: Required[tuple[str, str]]       # ("left", "right") or ("bottom", "top")
    titles: Required[tuple[str, str]]
    outer: str                             # a third y scale's title (graphs.twins.third_scales)
    categories: dict[float, str]           # category position -> its scale's side


class FacetInfo(TypedDict, total=False):
    """A panel of a lattice read as one graph (graphs.facets, graphs.lattice): its grid, the names it adds
    to its categories (column, row; or the panel's number or title) and
    the grid's title."""
    grid: Required[str]
    names: Required[list[str]]
    title: Required[str]
    series: bool            # a bar's series is written between (titled panels: lattice.find_lattices)
    matrix: bool            # a panel of a scatter plot matrix: one graph whatever its scales (graphs.scatter_matrix)
    x_names: list[str]      # the name in its strip on top, a strip grid's: a second x value (output.rows)
    x_group: str            # the group named over that strip (output.rows' x_top_group)
    y_names: list[str]      # the name in its strip at its side: a second y value
    axis_titles: tuple[str, str]  # the x and y descriptions of the whole grid (a lattice of described panels)


class Picture(TypedDict):
    """An image drawn on the page (interpreter.py): where it lies, its
    pdfminer image XObject, and the matrix placing it."""
    box: Box
    xobj: PDFStream
    ctm: Matrix


class ImageMark(Picture):
    """A small image that may be a marker (marks/image_marks.py)."""
    clip: Clip | None        # the clip box it was drawn in
    tool: str | None        # the program that drew it
    idx: int                # its drawing step


class ColourStrip(TypedDict, total=False):
    """A one-pixel-wide image drawn on the page (interpreter.py): a colour
    bar's colours, w x h pixels (one of them 1) placed by ctm."""
    w: Required[Count]
    h: Required[Count]
    rgb: Required[list[RGB]]
    ctm: Required[Matrix]
    idx: int                # drawing step
    places: list[float]     # each pixel's centre along the bar, when the steps are uneven (charts.colourbar.rect_strips)


class ColourBar(TypedDict, total=False):
    """A colour bar (charts.colourbar): its box, direction ("y" upright,
    "x" level), its colour stops along it, the scale of its labels."""
    box: Required[Box]
    orient: Required[Orient]
    stops: Required[list[tuple[float, RGB]]]
    map: Required[LinearMap | LogMap]
    title: Required[str]
    labels: Required[set[int]]  # ids of its label texts
    label_values: Required[list[float]]


class RectPart:
    """An upright rectangle among the page's drawing (parts.Parts.rects):
    a subpath that is one, with its path.  (Its size and middle are made as
    they are asked for: kept, they and a dict for each took 400 bytes a box,
    of Estimating_ANS_Acuity page 9's 230 000.)"""

    __slots__ = ("box", "fill", "filled", "path", "sp", "stroked")

    box: Box
    sp: Subpath             # the subpath (its drawn corners: not kept)
    path: Path
    filled: bool            # filled with a colour (not a pattern)
    fill: RGB | None        # that colour (None when not filled so)
    stroked: bool

    def __init__(self, box: Box, sp: Subpath, path: Path, filled: bool, fill: RGB | None, stroked: bool) -> None:
        self.box, self.sp, self.path = box, sp, path
        self.filled, self.fill, self.stroked = filled, fill, stroked

    @property
    def w(self) -> Extent:
        return self.box[2] - self.box[0]

    @property
    def h(self) -> Extent:
        return self.box[3] - self.box[1]

    @property
    def cx(self) -> float:
        return (self.box[0] + self.box[2]) / 2

    @property
    def cy(self) -> float:
        return (self.box[1] + self.box[3]) / 2


# an event timeline's tick: (x, y on the page, its date as a decimal year,
# the event's name, the tick's drawing step, its colour) - graphs.timeline
TimelineEvent = tuple[float, float, float, str, int, Optional[RGB]]


class ProducerNote(TypedDict, total=False):
    """What a habit of a graph's producer means for its points
    (producers.producer_notes, coverage_notes; the JSON output's
    producer_notes): the habit, what it means, and what was found."""
    habit: Required[str]
    note: Required[str]
    closer_than_pt: float | None       # coincident_drawn_once: the separation measured
    corners_without_points: list[str]  # corner_points_dropped: the corners with no point
    points_outside: int                # draws_outside_limits: points reported outside the plot


class _GraphGeometry(TypedDict, total=False):
    """A graph as the graphs package finds it: a pair of axes and the box
    they span, fixed once the graphs are found (stages.graphs).  Steps
    before the titles stage - the graph rules, the radial charts - see
    only this, so mypy refuses them a title or a number that is not yet
    set (claude/refactor-2026-12-07.md sections 3.5 and 4).  The records
    of the later stages, GraphText and GraphOut, are the same dict given
    more keys: free at run time, and checked as each stage ends
    (check_step: graphs= for this, described= for GraphOut).

    These three are what mypy sees.  At run time the three names are one
    record that declares every graph key (AnyGraph): typeguard refuses a
    TypedDict any key it does not declare, so a numbered graph handed to a
    function that needs only its box would fail there (dyn9,
    2611.30250v1), though mypy rightly allows it.  The stage checks above
    use these strict types (_DECLARED, _REQUIRED)."""
    rect: Required[Box]     # the plot box (x0, y0, x1, y1)
    x: Required[Axis]
    y: Required[Axis]
    x2: Axis                # a second scale on the other side
    y2: Axis
    y3: Axis                # a third y scale, further right (graphs.twins.third_scales)
    paper: Box | None       # the background box it is drawn on (graphs.set_graph_backgrounds)
    bg: int                 # drawing step of its plot background (-1: none)
    facet: FacetInfo        # a panel of a lattice read as one graph (facets: light-strip grids; lattice.find_lattices: all)
    strip_names: dict[str, str]  # a panel of its own named by strips: "x" over its column, "y" beside its row (facets.strip_named_panels)
    strip_own: bool         # the strip naming it stands on it (not over the top of its column: facets.strip_named_panels)
    made_by: str            # the graph steps that made and remade it, in order ("corner_pairs > twin_graphs")
    radial: str             # a polar, radar or ternary chart (graphs.radial): its kind
    timeline: list[TimelineEvent]  # an event timeline's ticks (graphs.timeline)
    third: Axis             # a ternary chart's left side (its z scale)
    checks: list[str]       # what a well-read graph shows and this one does not (graphs.invariants, stages.validate)
    plot_box: list[str]     # the evidence of the plot box its rect fits: frame, background, clip (graphs.plotboxes)
    plot_reach: Box         # the rect stretched over plot boxes standing on its sides (graphs.plotboxes)
    stretches: list[tuple[float, float, float, float]]  # a y axis broken between plots: each plot's foot, top, and scale (a, b) (graphs.broken)


class _GraphText(_GraphGeometry, total=False):
    """A graph described: numbered, its rotation, title, figure and caption
    (stages.titles.describe_graphs) and the program that drew it (the
    titles and tools stage, pipeline._graph_rows).  Only that stage turns a
    GraphGeometry into one (stages.titles.describe_graphs)."""
    no: Required[int]       # graph number, from 1 (renumbered: 0 when it gives no rows, written "")
    rot: Required[Turn]      # 0, 90, -90 or 180: the graph is turned
    title: Required[str]
    figure: Required[str]
    caption: Required[str]
    caption_box: Box        # the box of the caption's first line (stages.naming._not_past_caption)
    x_top_spans: list[tuple[float, float, str]]  # names over groups of columns: (from, to, name) (stages.titles._top_spans)
    tool: Required[str]     # the program recorded as drawing it
    tool_guess: str         # styles.score_tool (not for radial charts)
    tool_scores: dict[str, float]  # --habits: each program's score (styles.score_tool)
    tool_evidence: list[str]       # --habits: the evidence that scored
    producer: Profile | None       # the producer's profile (producers.graph_profile; imported for
                                   # annotations only: producers is a layer above)
    producer_notes: list[ProducerNote]     # what the producer's habits mean for its points (producers.producer_notes)
    producer_guess: dict[str, Any]         # --json, --habits, no profile: the likeliest routes (producers.fingerprint)


class LegendParts(NamedTuple):
    """The two parts of a legend that names shapes and colours apart: their
    headings, and the names from each of every series ("" for a key of the
    other part)."""
    heads: tuple[str, str]
    of: dict[str, tuple[str, str]]


resolve_named_tuple(LegendParts, globals())


class _GraphOut(_GraphText, total=False):
    """A graph as the chart and naming steps and the writers see it: what
    they add for the output (twin scales, the colour-bar column's name)."""
    twin: TwinInfo          # a scale on both sides (graphs.twin_axes)
    chart_by: str           # the chart steps that changed its points, and the one that finished it
    tangled: int            # lines read of a tangle of translucent ones, several of a colour (charts.lines.tangled)
    flattened: int          # pieces of translucent lines cut by a flattener, not told apart: no points (charts.lines.cut)
    twin_map: dict[str, str] # series name -> the scale it is read against
    twin_unsure: set[str]   # the series whose scale is not known (warned about)
    value_name: str         # the colour-bar column's name
    legend_parts: LegendParts  # its legend's two parts, a column each (naming.legend.two_parts)


class AnyGraph(TypedDict, total=False):
    """A graph record of any stage, at run time (see _GraphGeometry): every
    key of _GraphOut, only the plot box and the axes required."""
    rect: Required[Box]
    x: Required[Axis]
    y: Required[Axis]
    x2: Axis
    y2: Axis
    y3: Axis                # a third y scale, further right (graphs.twins.third_scales)
    paper: Box | None
    bg: int
    facet: FacetInfo
    strip_names: dict[str, str]
    strip_own: bool
    x_top_spans: list[tuple[float, float, str]]
    made_by: str
    radial: str
    timeline: list[TimelineEvent]
    third: Axis
    checks: list[str]
    plot_box: list[str]
    plot_reach: Box
    stretches: list[tuple[float, float, float, float]]
    no: int
    rot: Turn
    title: str
    figure: str
    caption: str
    caption_box: Box
    tool: str
    tool_guess: str
    tool_scores: dict[str, float]
    tool_evidence: list[str]
    producer: Profile | None
    producer_notes: list[ProducerNote]
    producer_guess: dict[str, Any]
    chart_by: str
    tangled: int
    flattened: int
    twin: TwinInfo
    twin_map: dict[str, str]
    twin_unsure: set[str]
    value_name: str
    legend_parts: LegendParts


assert set(AnyGraph.__annotations__) == set(_GraphOut.__annotations__), "AnyGraph must declare every graph key"

# the graph record's declarations as the record checks read them
# (checks.py): as found, and as described for the output
GRAPH_RECORDS: dict[str, type] = {"graph": _GraphGeometry, "graph out": _GraphOut}

if TYPE_CHECKING:
    GraphGeometry = _GraphGeometry
    GraphText = _GraphText
    GraphOut = _GraphOut
else:
    GraphGeometry = GraphText = GraphOut = AnyGraph


def axes_of(g: GraphGeometry) -> list[tuple[AnyAxisKey, Axis]]:
    """All the axes a graph has, each with its key."""
    out: list[tuple[AnyAxisKey, Axis]] = [("x", g["x"]), ("y", g["y"])]
    if "x2" in g:
        out.append(("x2", g["x2"]))
    if "y2" in g:
        out.append(("y2", g["y2"]))
    if "y3" in g:
        out.append(("y3", g["y3"]))
    return out


class Legend:
    """The legend keys of a page and their labels, keyed by the key symbol
    itself (its identity), in the order they were found.  A key stays a
    key whatever happens to the list of symbols later - unlike the
    {position in the list: label} dict it replaces, which was right only
    while no step reordered or shortened the list
    (claude/refactor-2026-12-07.md section 3.4).  Steps that work with
    positions ask for them in the list they hold (`positions`)."""

    __slots__ = ("_keys",)

    def __init__(self) -> None:
        self._keys: dict[int, tuple[Symbol, str]] = {}    # id(symbol) -> (symbol, label)

    @classmethod
    def of(cls, labels: Mapping[int, str], symbols: Sequence[Symbol]) -> Legend:
        """From {position in `symbols`: label}, in its order."""
        out = cls()
        for i, label in labels.items():
            if 0 <= i < len(symbols):
                out._keys[id(symbols[i])] = (symbols[i], label)
        return out

    def __contains__(self, s: object) -> bool:
        return id(s) in self._keys

    def __getitem__(self, s: Symbol) -> str:
        return self._keys[id(s)][1]

    def __len__(self) -> int:
        return len(self._keys)

    def __bool__(self) -> bool:
        return bool(self._keys)

    def items(self) -> Iterator[tuple[Symbol, str]]:
        """(key symbol, label), in the order found."""
        return iter(self._keys.values())

    def symbols(self) -> list[Symbol]:
        """The key symbols, in the order found."""
        return [s for s, _ in self._keys.values()]

    def labels(self) -> list[str]:
        """The labels, in the order of their keys."""
        return [label for _, label in self._keys.values()]

    def positions(self, symbols: Sequence[Symbol]) -> dict[int, str]:
        """{position in `symbols`: label} of the keys in that list, in
        list order."""
        keys = self._keys
        return {i: keys[id(s)][1] for i, s in enumerate(symbols) if id(s) in keys}
