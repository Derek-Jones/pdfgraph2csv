"""The shapes of the tuples the records and the steps pass around (page
points): Point, Box, RGB, Matrix, a line, a segment; and
resolve_named_tuple, for readers of annotations at run time.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Mapping
from typing import (
    TYPE_CHECKING,
    Annotated,
    Any,
    Literal,
    NamedTuple,
    Union,
    cast,
    get_args,
)

# PDFPOINTS_CHECK_MODEL set: the record checks run (checks.py, and the
# axis kinds in axes.new_axis)
CHECKING = bool(os.environ.get("PDFPOINTS_CHECK_MODEL"))

# Facts that a type can hold, so that mypy refuses a caller that breaks one
# and reports a test it makes needless (the user's annotation-suggest.txt,
# 2026-12-25).  With PDFPOINTS_CHECK_MODEL the values are checked as well
# (checks.py: _NAMED_FACTS).

# the direction of an axis; the kind of a graph's axes, second ones too
# a float whose unit is said (tests/check_units.py reads the names): a
# length on the page, and a plain number that multiplies one
Pt = Annotated[float, "page points"]
Ratio = Annotated[float, "a plain number"]

Along = Literal["row", "column"]           # neighbouring panels: side by side, or one over the other
Orient = Literal["x", "y"]
LineWay = Literal["h", "v"]            # a straight line: level or upright
AxisKey = Literal["x", "y", "x2", "y2"]
AnyAxisKey = Literal["x", "y", "x2", "y2", "y3"]     # (with a third y scale)
# a side of a line: before it (left, below), after it, 0 for neither known
Side = Literal[-1, 0, 1]
# how far a graph is turned on the page, degrees
Turn = Literal[0, 90, -90, 180]
QUARTERS: tuple[Turn, ...] = (0, 90, -90, 180)
# the turn that undoes a turn
TURN_BACK: dict[Turn, Turn] = {0: 0, 90: -90, -90: 90, 180: 180}

# what a mark is (Symbol.shape): a marker's shape ...
MarkerShape = Literal[
    "circle", "square", "rectangle", "triangle", "diamond", "thin-diamond", "polygon", "arrow",
    "cross", "plus", "asterisk", "tripod-up", "tripod-down", "tripod-left", "tripod-right", "vline", "hline",
    "unknown", "unknown-2", "unknown-3", "square-plus", "bowtie", "hourglass", "image"]
# ... the ends of a letter-value plot's boxes, from the eighths on (charts.letters) ...
LetterShape = Literal[
    "lv-8-lower", "lv-8-upper", "lv-16-lower", "lv-16-upper", "lv-32-lower", "lv-32-upper",
    "lv-64-lower", "lv-64-upper", "lv-128-lower", "lv-128-upper", "lv-256-lower", "lv-256-upper",
    "lv-512-lower", "lv-512-upper", "lv-1024-lower", "lv-1024-upper", "lv-2048-lower", "lv-2048-upper",
    "lv-4096-lower", "lv-4096-upper", "lv-8192-lower", "lv-8192-upper", "lv-16384-lower", "lv-16384-upper",
    "lv-32768-lower", "lv-32768-upper", "lv-65536-lower", "lv-65536-upper"]
# ... or a part of a chart (box-*: charts.boxes;
# candle-*, ohlc-*: charts.finance)
Shape = Literal[
    MarkerShape,
    "bar", "line", "stem", "tick", "tile", "area", "errorbar", "band-upper", "band-lower",
    "box-min", "box-q1", "box-median", "box-q3", "box-max", "bean-line",
    "candle-high", "candle-body", "candle-low", "ohlc-open", "ohlc-high", "ohlc-low", "ohlc-close",
    LetterShape]
SHAPES: frozenset[str] = frozenset(get_args(Shape))

if TYPE_CHECKING:
    class Size(float):
        """A size above 0.  To mypy it is never false, so `if t.size` and
        `t.size or 1.0` are reported; at run time it is a plain float.
        Made by above_0, which is where the fact is tested."""
        def __bool__(self) -> Literal[True]: ...
else:
    Size = float


# Facts mypy cannot follow, ranges of numbers: to it these are float and int;
# the record checks hold a value to its note.
Extent = Annotated[float, "0 or more"]      # a length, width or distance
Share = Annotated[float, "0 to 1"]
Count = Annotated[int, "0 or more"]
# a drawing step (shared by paths, texts and images), -1 for none
DrawStep = Annotated[int, "-1 or more"]


def above_0(size: float) -> Size:
    """`size` as a Size, by a caller that knows it to be above 0.  With
    PDFPOINTS_CHECK_MODEL a ValueError when it is not (or is no number):
    here, where it is made, not as a division by 0 far off."""
    if CHECKING and not size > 0:
        raise ValueError(f"a size must be above 0, not {size!r}")
    return cast("Size", size)


# Shapes of the tuples the records and the steps pass around (page points)
Point = tuple[float, float]                         # (x, y)
Box = tuple[float, float, float, float]             # (x0, y0, x1, y1)
Clip = tuple[float, float, float, float]            # a clipping box: a Box, or its sides crossed when nothing shows
PartKey = tuple[int, int]                           # a contour: (its path's drawing step, subpath number)
RGB = tuple[float, float, float]                    # (r, g, b), each 0..1
Matrix = tuple[float, float, float, float, float, float]    # a PDF transformation (a, b, c, d, e, f)


class Line(NamedTuple):
    """An axis-parallel segment or line (axes, frames, ticks, grid
    lines): its extent lo..hi along its direction, at pos across."""
    lo: float
    hi: float
    pos: float


class DrawStyle(NamedTuple):
    """How a path is drawn: its line width in page units, line cap and
    join (None: not set, or not a number), the decimals of the stream's
    numbers, the names of its Form XObject and ExtGState ("": none), and
    its fill's opacity."""
    width: float | None = None
    cap: int | None = None
    join: int | None = None
    decimals: int | None = None
    form: str = ""
    state: str = ""
    alpha: float = 1.0


# A segment of a subpath: a line to a point, or a cubic Bezier through two
# control points to a point.
LineSeg = tuple[Literal["l"], Point]
CurveSeg = tuple[Literal["c"], Point, Point, Point]
Seg = Union[LineSeg, CurveSeg]                     # (Union: runs on Python 3.9)


def resolve_named_tuple(cls: type, namespace: Mapping[str, Any] | None = None) -> None:
    """Replace a NamedTuple's annotations (strings: this package writes
    `from __future__ import annotations`) by the types they name, read in
    the names of the model package (or `namespace`): readers of annotations at run
    time - typeguard - read a string in the module of the function they
    check, where "Box" or "Point" may not be imported ("Cannot resolve
    forward reference 'Box | None'": Drawn's form_box, the user's
    typeguard run on 0108_LibraryOfCongress_2026_Trantham_Seagate)."""
    # ("Box | None" cannot be read before Python 3.10: left as written -
    # nothing but typeguard reads it)
    if sys.version_info < (3, 10):
        return
    # (the package's names, and those of the module that declares the
    # class, which may be loading the package still)
    ns = {**vars(sys.modules[__name__.rpartition(".")[0]]), **vars(sys.modules[cls.__module__]), **(namespace or {})}
    def resolved(v: Any) -> Any:
        text = v if isinstance(v, str) else getattr(v, "__forward_arg__", None)
        return v if text is None else eval(text, ns)
    cls.__annotations__ = {k: resolved(v) for k, v in cls.__annotations__.items()}


resolve_named_tuple(Line)
resolve_named_tuple(DrawStyle)
