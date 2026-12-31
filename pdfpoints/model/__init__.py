"""The records that pass between the steps, and the keys each may carry.

The records are declared in one module per kind, every name re-exported
here (read them from pdfpoints.model): basic.py (the tuple shapes: Point,
Box, RGB, Matrix, a segment), drawing.py (Path, Subpath), labels.py
(Text, Blob, the labels of ticks and the ticks), marks.py (Symbol),
axes.py, graphs.py (the graph record of each stage, Legend), and
checks.py (the record checks below).  Each module may import from those
before it in that list (split from one model.py of 1700 lines,
2026-12-20).

Subpaths and paths are classes of slots (Subpath, Path), read and
written as attributes (p.fill, sp.segs) and copied with a change by
p.replace(...): every field is always set, they are made by the hundred
thousand and seldom copied, and a dict per record took twice the memory.
Texts and unread words are classes of slots too (Text, Blob: a field
misspelt is an error, not a key read as missing; t.replace(...), or
text_copy for a label of either kind), and so are the marks (Symbol, with
a variant for each kind that has fields of its own: Bar, Tile, AreaPoint,
ErrorBar, PrintedValue).  Axes and graphs are plain dicts (cheap to copy
with a change: {**a, "pos": ...}, or a.copy(), which keep the record's
type for a checker where dict(a, ...) would not).
Their TypedDicts say which keys each dict record may hold and what
they mean, for readers and for static checkers; they change nothing at run
time.  Keys are optional (total=False): steps add keys as they learn more.
The few marked Required are the core of each kind, present from the moment
a record is made (found present at every step boundary over the whole test
corpus); the annotations are kept as strings (from __future__ import
annotations), so Python 3.9 and 3.10 need not import Required at run time.

The functions that make, take or return records say so in their
annotations (paths: list[Path], -> Symbol | None, ...), with the tuple
shapes below (Point, Box, RGB, Matrix); a record made as a literal is
annotated where it is made (out: list[Symbol] = []).  Each module
has "from __future__ import annotations", so none of this is evaluated at
run time.  mypy (a developer tool: mypy.ini, requirements-dev.txt) checks
the keys wherever a variable is known to hold one of these records, and a
record built as one must carry its Required keys.  A key that may hold
None says so (clip: tuple | None).

With the environment variable PDFPOINTS_CHECK_MODEL set, the pipeline
checks the records after every step (check_step: each normaliser, axis
detector, graph step, symbol rule, chart step and naming step, and the
stages between them) and stops, naming the step, on a Required key that
is missing or a key that is not declared in this package (KeyError), or on a value
that is not of its key's declared type (TypeError; check_records reads
the declarations of the modules above: "RGB | None", "list[Point]", ...; long lists are
sampled).  A misspelt key ("cy" for "cx" is no typo, but "centre" for
"center" is) would otherwise be read as missing and give a wrong answer
without an error.  The regression suite is run once this way whenever a
key is added; it is slower then, and the suite's time limits are off.

With PDFPOINTS_TYPEGUARD set (a developer tool: typeguard, in
requirements-dev.txt), every annotated function of the package checks its
arguments and its result as it runs (pdfpoints/__init__.py installs
typeguard's import hook).
"""

from __future__ import annotations

from .axes import (
    AnyAxis,
    Axis,
    AxisMap,
    AxisMoves,
    BareAxis,
    CategoryAxis,
    FittedMap,
    FuncMap,
    LinearMap,
    LogMap,
    MapKind,
    NominalMap,
    PiecewiseMap,
    ScaleAxis,
    ScaleMap,
    as_category,
    as_scale,
    axis_copy,
    axis_of_names,
    axis_of_numbers,
    is_nominal,
    new_axis,
)
from .basic import (
    CHECKING,
    QUARTERS,
    RGB,
    SHAPES,
    TURN_BACK,
    Along,
    AxisKey,
    Box,
    Clip,
    Count,
    CurveSeg,
    DrawStep,
    DrawStyle,
    Extent,
    LetterShape,
    Line,
    LineSeg,
    LineWay,
    MarkerShape,
    Matrix,
    Orient,
    PartKey,
    Point,
    Pt,
    Ratio,
    Seg,
    Shape,
    Share,
    Side,
    Size,
    Turn,
    above_0,
    resolve_named_tuple,
)
from .checks import check_records, check_step, value_checks
from .drawing import Drawn, Path, Poly, Segs, Subpath
from .graphs import (
    GRAPH_RECORDS,
    AnyGraph,
    AnyLine,
    ColourBar,
    ColourStrip,
    DashLine,
    FacetInfo,
    GraphGeometry,
    GraphOut,
    GraphText,
    ImageMark,
    Legend,
    LegendParts,
    LinePiece,
    LineSeries,
    Picture,
    ProducerNote,
    RectPart,
    RowValues,
    StrokePiece,
    TimelineEvent,
    TwinInfo,
    axes_of,
)
from .labels import (
    BAND_SHAPES,
    Blob,
    Label,
    Labelled,
    LabelPairs,
    LabelRecord,
    NameLabel,
    NameTicks,
    NumberLabel,
    ScaleTicks,
    Text,
    TickGroup,
    Ticks,
    TickValue,
    centres_of,
    glyphs_of,
    has_box,
    has_centre,
    is_text,
    label_box,
    label_centre,
    label_rgb,
    number_of,
    pieces_of,
    split_labels,
    text_copy,
    text_of,
    up_of,
)
from .marks import VARIANTS, AreaPoint, Bar, ErrorBar, PrintedValue, Symbol, Tile

__all__ = [
    "BAND_SHAPES",
    "CHECKING",
    "GRAPH_RECORDS",
    "QUARTERS",
    "RGB",
    "SHAPES",
    "TURN_BACK",
    "VARIANTS",
    "Along",
    "AnyAxis",
    "AnyGraph",
    "AnyLine",
    "AreaPoint",
    "Axis",
    "AxisKey",
    "AxisMap",
    "AxisMoves",
    "Bar",
    "BareAxis",
    "Blob",
    "Box",
    "CategoryAxis",
    "Clip",
    "ColourBar",
    "ColourStrip",
    "Count",
    "CurveSeg",
    "DashLine",
    "DrawStep",
    "DrawStyle",
    "Drawn",
    "ErrorBar",
    "Extent",
    "FacetInfo",
    "FittedMap",
    "FuncMap",
    "GraphGeometry",
    "GraphOut",
    "GraphText",
    "ImageMark",
    "Label",
    "LabelPairs",
    "LabelRecord",
    "Labelled",
    "Legend",
    "LegendParts",
    "LetterShape",
    "Line",
    "LinePiece",
    "LineSeg",
    "LineSeries",
    "LineWay",
    "LinearMap",
    "LogMap",
    "MapKind",
    "MarkerShape",
    "Matrix",
    "NameLabel",
    "NameTicks",
    "NominalMap",
    "NumberLabel",
    "Orient",
    "PartKey",
    "Path",
    "Picture",
    "PiecewiseMap",
    "Point",
    "Poly",
    "PrintedValue",
    "ProducerNote",
    "Pt",
    "Ratio",
    "RectPart",
    "RowValues",
    "ScaleAxis",
    "ScaleMap",
    "ScaleTicks",
    "Seg",
    "Segs",
    "Shape",
    "Share",
    "Side",
    "Size",
    "StrokePiece",
    "Subpath",
    "Symbol",
    "Text",
    "TickGroup",
    "TickValue",
    "Ticks",
    "Tile",
    "TimelineEvent",
    "Turn",
    "TwinInfo",
    "above_0",
    "as_category",
    "as_scale",
    "axes_of",
    "axis_copy",
    "axis_of_names",
    "axis_of_numbers",
    "centres_of",
    "check_records",
    "check_step",
    "glyphs_of",
    "has_box",
    "has_centre",
    "is_nominal",
    "is_text",
    "label_box",
    "label_centre",
    "label_rgb",
    "new_axis",
    "number_of",
    "pieces_of",
    "resolve_named_tuple",
    "split_labels",
    "text_copy",
    "text_of",
    "up_of",
    "value_checks",
]
