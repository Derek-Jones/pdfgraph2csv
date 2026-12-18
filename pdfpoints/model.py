"""The records that pass between the steps, and the keys each may carry.

Subpaths and paths are classes of slots (Subpath, Path), read and
written as attributes (p.fill, sp.segs) and copied with a change by
p.replace(...): every field is always set, they are made by the hundred
thousand and seldom copied, and a dict per record took twice the memory.
Texts, unread words (Blob), symbols, axes and graphs are plain dicts (fast
to make, and cheap to copy with a change: {**s, "size": ...}, or s.copy(),
which keep the record's type for a checker where dict(s, ...) would not;
symbols, copied and given keys all the time, were tried as objects too
and were slower).
The TypedDicts below say which keys each dict record may hold and what
they mean, for readers and for static checkers; they change nothing at run
time.  Keys are optional (total=False): steps add keys as they learn more.
The few marked Required are the core of each kind, present from the moment
a record is made (found present at every step boundary over the whole test
corpus); the annotations are kept as strings (from __future__ import
annotations), so Python 3.9 and 3.10 need not import Required at run time.

The functions that make, take or return records say so in their
annotations (paths: list[Path], -> Symbol | None, ...), with the tuple
shapes below (Point, Box, RGB, Matrix); a record made as a literal is
annotated where it is made (sym: Symbol = {...}).  Each module
has "from __future__ import annotations", so none of this is evaluated at
run time.  mypy (a developer tool: mypy.ini, requirements-dev.txt) checks
the keys wherever a variable is known to hold one of these records, and a
record built as one must carry its Required keys.  A key that may hold
None says so (clip: tuple | None).

With the environment variable PDFPOINTS_CHECK_MODEL set, the pipeline
checks the records after every step (check_step: each normaliser, axis
detector, graph step, symbol rule, chart step and naming step, and the
stages between them) and stops, naming the step, on a Required key that
is missing or a key that is not declared here (KeyError), or on a value
that is not of its key's declared type (TypeError; check_records reads
the annotations below: "RGB | None", "list[Point]", ...; long lists are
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

import collections.abc as _abc
import os
import re
from array import array as _array
from collections.abc import Iterable, Iterator, Mapping, Sequence
from typing import (
    TYPE_CHECKING,
    Any,
    Callable,
    ClassVar,
    Final,
    Generic,
    Literal,
    NamedTuple,
    Optional,
    TypedDict,
    TypeVar,
    Union,
    cast,
    overload,
)

if TYPE_CHECKING:                       # (typing has them from Python 3.11 and 3.10)
    from pdfminer.pdftypes import PDFStream
    from typing_extensions import Required, TypeIs

    from .producers.profiles import Profile
else:
    # (the names the annotations use, for readers of them at run time -
    # typeguard)
    try:
        from typing import Required
    except ImportError:
        try:
            from typing_extensions import Required
        except ImportError:
            pass
    try:
        from typing import TypeIs
    except ImportError:
        try:
            from typing_extensions import TypeIs
        except ImportError:
            pass
    from pdfminer.pdftypes import PDFStream
    # (a producer's profile is a class of a layer above: at run time any
    # value passes for it - typeguard checks the graph records' other keys)
    Profile = Any


# Shapes of the tuples the records and the steps pass around (page points)
Point = tuple[float, float]                         # (x, y)
Box = tuple[float, float, float, float]             # (x0, y0, x1, y1)
PartKey = tuple[int, int]                           # a contour: (its path's drawing step, subpath number)
RGB = tuple[float, float, float]                    # (r, g, b), each 0..1
# how a path is drawn (line width in page units, line cap, line join,
# decimals of the stream's numbers, form name, ExtGState name)
DrawStyle = tuple[Optional[float], object, object, Optional[int], str, str]   # (Optional: runs on Python 3.9)
Matrix = tuple[float, float, float, float, float, float]    # a PDF transformation (a, b, c, d, e, f)


class Line(NamedTuple):
    """An axis-parallel segment or line (axes, frames, ticks, grid
    lines): its extent lo..hi along its direction, at pos across."""
    lo: float
    hi: float
    pos: float


# A segment of a subpath: a line to a point, or a cubic Bezier through two
# control points to a point.
LineSeg = tuple[Literal["l"], Point]
CurveSeg = tuple[Literal["c"], Point, Point, Point]
Seg = Union[LineSeg, CurveSeg]                     # (Union: runs on Python 3.9)


_L, _C = ord("l"), ord("c")
_ONE_LINE = bytes([_L])                   # the kinds of a single straight segment


class Segs(_abc.Sequence[Seg]):
    """A subpath's segments, stored compactly: a byte per segment ("l" or
    "c") and its coordinates in one array of floats (2 for a line, 6 for a
    curve).  Read as a sequence of Seg tuples, made as they are read; it
    cannot be changed.  The tuples it replaced held 300 bytes a segment:
    460-201's 1 060 000 segments took 325 MB."""

    __slots__ = ("coords", "kinds")

    def __init__(self, segs: Iterable[Seg] = ()) -> None:
        kinds = bytearray()
        coords = _array("d")
        for s in segs:
            if s[0] == "l":
                kinds.append(_L)
                coords.extend(s[1])
            else:
                kinds.append(_C)
                coords.extend((*s[1], *s[2], *s[3]))
        self.kinds = bytes(kinds)
        self.coords = coords

    @classmethod
    def raw(cls, kinds: bytes | bytearray, coords: _array) -> Segs:
        """Segments from their kind bytes and coordinates as they are kept
        (interpreter.build_subpaths writes them so, making no tuples)."""
        s = cls.__new__(cls)
        s.kinds = bytes(kinds)
        s.coords = coords
        return s

    def __len__(self) -> int:
        return len(self.kinds)

    def __bool__(self) -> bool:
        return bool(self.kinds)

    def __iter__(self) -> Iterator[Seg]:
        c = self.coords
        j = 0
        for t in self.kinds:
            if t == _L:
                yield ("l", (c[j], c[j + 1]))
                j += 2
            else:
                yield ("c", (c[j], c[j + 1]), (c[j + 2], c[j + 3]), (c[j + 4], c[j + 5]))
                j += 6

    def ends(self) -> list[Point]:
        """The end point of each segment, made without the segments."""
        c = self.coords
        out: list[Point] = []
        j = 0
        for t in self.kinds:
            j += 2 if t == _L else 6
            out.append((c[j - 2], c[j - 1]))
        return out

    def points(self) -> list[Point]:
        """Every point of the segments, curves' control points included, in
        order."""
        c = self.coords
        return [(c[j], c[j + 1]) for j in range(0, len(c), 2)]

    def box_from(self, start: Point) -> tuple[float, float, float, float]:
        """(x0, y0, x1, y1) of `start` and every point of the segments,
        control points included, read from the coordinates without making
        point tuples (geometry.subpath_bbox: 25 million calls over the
        slowest test files)."""
        x, y = start
        c = self.coords
        if not c:
            return x, y, x, y
        xs = c[0::2]
        ys = c[1::2]
        return min(x, min(xs)), min(y, min(ys)), max(x, max(xs)), max(y, max(ys))

    def single_line_end(self) -> Point | None:
        """The end point when the segments are one straight line, else
        None (read from the coordinates without making a segment tuple:
        sp.segs[0][0] == "l" made one for every stroke of every page)."""
        if self.kinds == _ONE_LINE:
            c = self.coords
            return (c[0], c[1])
        return None

    def has_curves(self) -> bool:
        """Whether any segment is a curve."""
        return _C in self.kinds

    def straight(self) -> bool:
        """Whether every segment is a line (and there is one or more)."""
        return bool(self.kinds) and _C not in self.kinds

    def _seg_at(self, j: int, t: int) -> Seg:
        c = self.coords
        if t == _L:
            return ("l", (c[j], c[j + 1]))
        return ("c", (c[j], c[j + 1]), (c[j + 2], c[j + 3]), (c[j + 4], c[j + 5]))

    @overload
    def __getitem__(self, i: int) -> Seg: ...

    @overload
    def __getitem__(self, i: slice) -> list[Seg]: ...

    def __getitem__(self, i: int | slice) -> Seg | list[Seg]:
        if isinstance(i, slice):
            return list(self)[i]
        n = len(self.kinds)
        if i < 0:
            i += n
        if not 0 <= i < n:
            raise IndexError("segment index out of range")
        k = self.kinds
        if i == n - 1:                        # (the last: from the end)
            return self._seg_at(len(self.coords) - (2 if k[i] == _L else 6), k[i])
        if _C not in k:                       # (lines only: every segment 2 floats)
            return self._seg_at(2 * i, k[i])
        j = sum(2 if t == _L else 6 for t in k[:i])
        return self._seg_at(j, k[i])

    def __eq__(self, other: object) -> bool:
        if isinstance(other, Segs):
            return self.kinds == other.kinds and self.coords == other.coords
        if isinstance(other, (list, tuple)):
            return list(self) == list(other)
        return NotImplemented

    __hash__ = None  # type: ignore[assignment]

    def __repr__(self) -> str:
        return f"Segs({list(self)!r})"


class Poly(_abc.Sequence[Point]):
    """A polygon's points (a subpath flattened: geometry.flatten_subpath),
    stored compactly as x, y pairs in one array of floats and read as a
    sequence of Point tuples, made as they are read; it cannot be changed.
    A tuple of point tuples took 2 800 bytes for a flattened circle, the
    array 460: 460-201's 150 000 outlined circles, two contours each, raised
    the page's peak from 270 MB to 990 MB while their outlines were read as
    possible glyphs."""

    __slots__ = ("coords",)

    def __init__(self, pts: Iterable[Point] = ()) -> None:
        coords = _array("d")
        for x, y in pts:
            coords.append(x)
            coords.append(y)
        self.coords = coords

    def __len__(self) -> int:
        return len(self.coords) // 2

    def __bool__(self) -> bool:
        return bool(self.coords)

    def __iter__(self) -> Iterator[Point]:
        it = iter(self.coords)
        return zip(it, it)

    @overload
    def __getitem__(self, i: int) -> Point: ...

    @overload
    def __getitem__(self, i: slice) -> tuple[Point, ...]: ...

    def __getitem__(self, i: int | slice) -> Point | tuple[Point, ...]:
        if isinstance(i, slice):
            return tuple(self)[i]
        n = len(self.coords) // 2
        if i < 0:
            i += n
        if not 0 <= i < n:
            raise IndexError("polygon index out of range")
        c = self.coords
        return (c[2 * i], c[2 * i + 1])

    def box(self) -> tuple[float, float, float, float]:
        """(x0, y0, x1, y1) of the points (geometry.bbox_of, read from the
        array)."""
        c = self.coords
        xs = c[0::2]
        ys = c[1::2]
        return min(xs), min(ys), max(xs), max(ys)

    def __eq__(self, other: object) -> bool:
        if isinstance(other, Poly):
            return self.coords == other.coords
        if isinstance(other, (list, tuple)):
            return tuple(self) == tuple(other)
        return NotImplemented

    __hash__ = None  # type: ignore[assignment]

    def __repr__(self) -> str:
        return f"Poly({list(self)!r})"


class Subpath:
    """One subpath of a painted path, in page coordinates: an object of
    slots, not a dict - a dict of three keys and its memos took 184 to 272
    bytes, the slots 80 (460-201's 600 000 subpaths).  The memos are set
    only once worked out (geometry.memoized: getattr with a default)."""

    __slots__ = ("_box", "_cls", "_flat", "_thin", "closed", "segs", "start")

    start: Final[Point]      # (x, y) of its first point
    segs: Final[Segs]       # [("l", (x, y)) | ("c", (x1, y1), (x2, y2), (x3, y3)), ...], compactly
    closed: Final[bool]     # closed with h (or by being filled)
    _box: tuple[float, float, float, float]  # memo: its box (geometry.subpath_bbox)
    _cls: tuple[Any, ...] | None  # memo: classify_subpath's result, packed (shapes._classify_packed)
    _flat: Poly             # memo: the subpath's vertices with curves flattened
    _thin: tuple[Point, Point] | None  # memo: thin_rect_line's result (a stroke drawn as an outline)

    def __init__(self, start: Point, segs: Segs, closed: bool) -> None:
        self.start = start
        self.segs = segs
        self.closed = closed

    def record(self) -> dict[str, Any]:
        """Its fields as a dict, the memos made so far included (for the
        record checks: check_records)."""
        return {k: getattr(self, k) for k in Subpath.__slots__ if hasattr(self, k)}

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Subpath):
            return NotImplemented
        return self.start == other.start and self.segs == other.segs and self.closed == other.closed

    __hash__ = None  # type: ignore[assignment]

    def __repr__(self) -> str:
        return f"Subpath({self.start!r}, {self.segs!r}, {self.closed!r})"


class Drawn(NamedTuple):
    """How a path was drawn: one tuple shared by every path drawn in the
    same state (interpreter.py), which keeps a path's dict to the smaller
    size Python gives up to ten keys - 61676858-107's 1.5 million strokes
    took 2 GB, 290 MB of it in dicts of fifteen keys."""
    res: float | None       # coordinate resolution in page points (digits written)
    scale: float | None     # page points per unit of the drawing's own space
    tool: str | None        # the program recorded for the form or document that drew it
    form_box: Box | None    # /BBox of the form drawing it, in page coordinates
    form_key: str | None    # hash of the form's content (a form drawn through several windows)
    source: tuple[str, str] | None = None  # (Creator, Producer) of the embedded graphic (None: the document's)
    sheet: Box | None = None  # the innermost form's own /BBox, in page coordinates (form_box: cut to the windows round it)


class Path:
    """A painted path (interpreter.py), in drawing order: an object of
    slots, not a dict - a path dict of ten keys took 272 bytes, the slots
    136 (460-201's 300 000 paths).  Read its fields as attributes.  Its
    fields are Final, as are a subpath's geometry (Subpath): set when it is
    made and never changed (mypy rejects an assignment), so that what a
    step measured of a path - its memos, an index of the page's paths -
    still holds for the steps after; a change is a new path (replace).
    Only `hatched`, a note the symbols stage makes, is set later.  (Read
    as a dict too - p["fill"], p.get("clip") - for code that holds a path
    without knowing it: slower, and not visible to mypy, which reports
    every such use so that it is written as an attribute.)"""

    __slots__ = (
        "clip",
        "dash",
        "draw",
        "fill",
        "fill_rgb",
        "hatched",
        "idx",
        "opaque",
        "painted",
        "rebuilt",
        "stroke",
        "stroke_rgb",
        "style",
        "subpaths",
    )

    idx: Final[int]                # drawing step (shared numbering with texts and images)
    subpaths: Final[list[Subpath]]
    fill: Final[bool]
    stroke: Final[bool]
    fill_rgb: Final[RGB | None]    # (r, g, b), 0..1
    stroke_rgb: Final[RGB | None]
    draw: Final[Drawn]             # resolution, scale, tool and form (shared)
    style: Final[DrawStyle | None]  # (line width, cap, join, decimals, form, ExtGState) of a stroke
    opaque: Final[bool]            # fill alpha >= 0.99 (can hide what is under it)
    clip: Final[Box | None]        # (x0, y0, x1, y1) of the clipping path's box, or None
    dash: Final[tuple[float, ...] | None]  # a stroke's dash pattern, in page points (None: solid)
    rebuilt: Final[str | None]     # made by the normalisation stage ("strip disc": a fan of triangles)
    painted: Final[str | None]     # "fill and stroke": two paths of one outline joined (normalise.py)
    hatched: bool           # a rectangle holding a hatch pattern (stages.symbols._drop_hatch_dots)

    def __init__(self, idx: int, subpaths: list[Subpath], fill: bool, stroke: bool, fill_rgb: RGB | None,
                 stroke_rgb: RGB | None, draw: Drawn, style: DrawStyle | None = None, opaque: bool = True,
                 clip: Box | None = None, dash: tuple[float, ...] | None = None, rebuilt: str | None = None,
                 painted: str | None = None, hatched: bool = False) -> None:
        self.idx = idx
        self.subpaths = subpaths
        self.fill = fill
        self.stroke = stroke
        self.fill_rgb = fill_rgb
        self.stroke_rgb = stroke_rgb
        self.draw = draw
        self.style = style
        self.opaque = opaque
        self.clip = clip
        self.dash = dash
        self.rebuilt = rebuilt
        self.painted = painted
        self.hatched = hatched

    def replace(self, **changes: Any) -> Path:
        """A copy with some fields changed (the path itself is left as it is)."""
        out = Path.__new__(Path)
        for k in Path.__slots__:
            setattr(out, k, changes[k] if k in changes else getattr(self, k))
        return out

    # fields left out of record() at these values: what a path dict left out
    _DEFAULTS: ClassVar[dict[str, bool]] = {"opaque": True, "hatched": False}

    def record(self) -> dict[str, Any]:
        """Its fields as the dict a path used to be: those at their defaults
        (None, opaque True, hatched False) left out (the record checks)."""
        out = {}
        for k in Path.__slots__:
            v = getattr(self, k)
            if v is None and k not in ("fill_rgb", "stroke_rgb", "style"):
                continue
            if k in Path._DEFAULTS and v == Path._DEFAULTS[k]:
                continue
            out[k] = v
        return out

    if not TYPE_CHECKING:
        # (dict-style reading, for holders that do not know they hold a
        # path; mypy does not see these, so typed code uses attributes)
        def __getitem__(self, k):
            try:
                return getattr(self, k)
            except AttributeError:
                raise KeyError(k) from None

        def get(self, k, default=None):
            v = getattr(self, k, None)
            return default if v is None else v

        def __setitem__(self, k, v):
            setattr(self, k, v)

        def __contains__(self, k):
            return getattr(self, k, None) is not None

    def __repr__(self) -> str:
        return f"Path({self.record()!r})"


def text_of(t: Mapping[str, Any]) -> str:
    """A label's words: "" for an unread word (a Blob, which has none)."""
    return t.get("text") or ""


class Text(TypedDict, total=False):
    """A text item: a run of glyphs set together (interpreter.py), merged
    into words and labels (text.merge_texts), or read from outlines
    (outlined_text.py).  A word drawn as outlines that could not be read
    is a Blob, not a Text."""
    parts: list[Text]       # the words of a name set over several lines (axes.brackets)
    pieces: list[Text]      # a tick label read from a word or fragments of texts: those texts (axes.tick_reading)
    group_name: tuple[str, str]  # a label of two rows: (its group's name, its own) (axes.categories)
    text: Required[str]     # its characters
    value: float | None     # its number (parse.parse_number), or None
    idx: Required[int]      # drawing step
    p0: Required[Point]     # baseline start and end, page coordinates
    p1: Required[Point]
    up: Point               # the text's up direction, one font size long
    size: Required[float]   # font size in page points
    bbox: Box               # (x0, y0, x1, y1), from merge_texts on
    center: Point           # middle of bbox
    rotated: bool           # not upright
    angle: float            # baseline angle, degrees
    font: str               # base font name
    rgb: RGB | None
    clip: Box | None
    form_box: Box | None
    glyphs: list[tuple[str, Point, Point]]  # [(char, start, end)] along the baseline (occlusion.py)
    date: bool              # the value was read as a date (decimal year)
    pair: float             # the number in brackets after the value: "50% (71)" (parse.parse_pair)
    outlined: bool          # read from glyph outlines
    apart: bool             # a number set apart from the one before it in its TJ (interpreter.py): not merged
    month: int              # a month name's number, 1 to 12, on the copy read as a number (axes)
    _sub: bool              # while joining subscripts: a word ending with one (normalise.words.join_subscripts)
    _minus_x0: float        # while joining minus signs: where the sign began (normalise.drawn_numbers)



class Blob(TypedDict, total=False):
    """A word drawn as filled outlines that could not be read
    (outlined_text.blobs), or the marks under a tick that stand for an
    unread category name (axes.build): its place and size, no text.  Used
    as a label where any label will do: category axes number them
    ("#1", "#2", ...), legends name series by them."""
    idx: Required[int]      # drawing step (-1: marks under a tick)
    p0: Required[Point]     # its foot, left and right, page coordinates
    p1: Required[Point]
    size: Required[float]   # its height as a font size
    bbox: Required[Box]
    center: Required[Point]
    rotated: Required[bool] # (always: an unread word has no reading direction)
    angle: Required[float]
    value: Required[None]   # (no number: read as a Text's value)
    centres: list[Point]    # its glyphs' middles
    glyph: bool             # one glyph of a slanted or merged word
    unread: bool            # marks under a tick (axes.build)


# a text or an unread word: whatever may serve as a category or legend label
Label = Union[Text, Blob]   # (Union: the program runs on Python 3.9 too)
# a labelled tick: ((tick position, its value), its label) on a scale,
# ((tick position, its category name), its label) on a category axis
NumberLabel = tuple[tuple[float, float], Label]
NameLabel = tuple[tuple[float, str], Label]
# either, while the kind of axis is not yet known (a run-time alias)
Labelled = Union[NumberLabel, NameLabel]


def split_labels(labelled: Sequence[Labelled]) -> tuple[list[NumberLabel], list[NameLabel]]:
    """Labelled ticks parted into those with numbers and those with names
    (an axis has one kind or the other: LabelPairs.of)."""
    nums: list[NumberLabel] = []
    names: list[NameLabel] = []
    for (t, v), tx in labelled:
        if isinstance(v, str):
            names.append(((t, v), tx))
        else:
            nums.append(((t, v), tx))
    return nums, names


# a tick's value: a number on a scale, a name on a category axis
TickValue = TypeVar("TickValue", float, str)


class LabelPairs(list[tuple[float, TickValue]], Generic[TickValue]):
    """List of (tick position, label value) that also remembers the reading
    direction (degrees) and the text items of the labels used: the reading
    direction tells whether a graph is turned, and the items are needed to
    find month/year rows and to give each label to one axis only.
    An axis's ticks are one of its two kinds, by the kind of axis: numbers
    (ScaleTicks) or category names (NameTicks) - never mixed (found so on
    every regression file; claude/refactor-2026-12-08b.md).  isinstance
    tells them apart, and mypy narrows on it."""
    def __init__(self, pairs: Iterable[tuple[float, TickValue]], angles: list[float], items: Sequence[Label] = ()) -> None:
        list.__init__(self, pairs)
        self.angles = angles
        self.items: list[Label] = list(items)
        self.between: float = 0.0         # labels set between the ticks: the value step (tick_labels._between_ticks)

    @overload
    @staticmethod
    def of(labelled: Sequence[NumberLabel]) -> ScaleTicks: ...
    @overload
    @staticmethod
    def of(labelled: Sequence[NameLabel]) -> NameTicks: ...
    @overload
    @staticmethod
    def of(labelled: Sequence[Labelled]) -> Ticks: ...

    @staticmethod
    def of(labelled: Sequence[Labelled]) -> Ticks:
        """From [((tick, value), text item)]: ScaleTicks when every value
        is a number (and when there are none), else NameTicks (names
        only: a number among names is an error)."""
        angles = [tx.get("angle", 0.0) for _, tx in labelled]
        items = [tx for _, tx in labelled]
        nums: list[tuple[float, float]] = []
        names: list[tuple[float, str]] = []
        for (t, v), _ in labelled:
            if isinstance(v, str):
                names.append((t, v))
            else:
                nums.append((t, v))
        if not names:
            return ScaleTicks(nums, angles, items)
        assert not nums, "tick labels both numbers and names"
        return NameTicks(names, angles, items)


class ScaleTicks(LabelPairs[float]):
    """The ticks of a scale: (position, number)."""


class NameTicks(LabelPairs[str]):
    """The ticks of a category axis: (position, category name)."""


# an axis's ticks, of either kind
Ticks = Union[ScaleTicks, NameTicks]


def label_rgb(t: Label) -> RGB | None:
    """A label's colour: a Text's, None for a Blob (which has none)."""
    c = t.get("rgb")
    return c if isinstance(c, tuple) else None


def pieces_of(t: Label) -> list[Text]:
    """The texts a tick label was read from when it is a word or fragments
    of them (axes.tick_reading), [] for any other label."""
    p = t.get("pieces")
    return p if isinstance(p, list) else []


def centres_of(t: Label) -> list[Point]:
    """The glyph middles of an unread word (a Blob), [] for a Text."""
    c = t.get("centres")
    return c if isinstance(c, list) else []

class TickGroup(TypedDict, total=False):
    """A group of tick marks (or grid lines, or labels standing in for
    ticks) from which an axis is made (axes.ticks.tick_groups,
    axes.build.label_tick_group): the strokes' extent across the axis
    line and their places along it."""
    lo: Required[float]     # the strokes' extent across the line
    hi: Required[float]
    pos: Required[list[float]]  # their places along the line, increasing
    len: Required[float]    # hi - lo (notional for label ticks)
    span: float             # pos[-1] - pos[0]
    grid: bool              # long strokes: grid lines standing in for ticks
    implicit: bool          # no axis line: the grid's own end is the line
    extended: bool          # the line need not reach past the end ticks
    frame_ends: bool        # the frame's ends count as ticks
    label_ticks: bool       # label centres stand in for the ticks
    label_pairs: list[tuple[float, Label]]  # the labels already known, by place
    label_side: int         # names on this side of the line only (-1, +1)
    two_known: bool         # two known labels make a category axis
    small_multiple: bool    # a facet cell's axis: may be short
    flush_left: tuple[float, float]  # labels set flush left in a column: (their left edge, the column's gap) (axes.categories)


# a confidence band's points (charts.areas): no legend keys, data labels
# or end names of their own
BAND_SHAPES = ("band-upper", "band-lower")


class Symbol(TypedDict, total=False):
    """A mark that may be a data point: a marker, bar, line vertex, tile
    of a heat map, box-plot part ... (symbols.py, charts.py and others)."""
    shape: Required[str]    # circle, square, triangle ..., bar, stem, tick, line, tile, area, errorbar, box-*
    cx: Required[float]     # the point, page coordinates
    cy: Required[float]
    size: float             # diameter / mean side (rows: --sizesymbol)
    w: float                # width and height of a bar, tile or face
    h: float
    filled: bool
    rgb: RGB | None         # the colour reported
    outline: bool           # an unfilled stroked rectangle taken for a bar (charts.py)
    hatched: bool           # an outlined bar holding a hatch pattern: a bar even alone (charts.bars)
    paint_rgb: RGB | None   # fill colour of a filled-and-stroked marker
    outline_rgb: RGB | None  # its outline colour
    idx: int                # drawing step of its path
    made_by: str            # PDFPOINTS_PROVENANCE: the first rule or step that added it (devtools/provenance.py)
    last: int               # drawing step of its last piece (line series)
    clip: Box | None        # clipping box: which graph it belongs to
    res: float | None       # coordinate resolution (Path.res; None: a picture)
    scale: float | None     # Path.scale
    tool: str | None        # Path.tool
    image: bool             # a small picture used as a marker
    picture: bool           # a heat-map cell read from a picture (charts.heat_tiles)
    cell: bool              # a framed heat-map cell with no colour bar, written as a filled square (charts.heat_tiles)
    key_value: str          # a heat-map cell's value read off a key of labelled ranges (charts.colour_key)
    marker: bool            # a dash marker (thin rectangle) rather than a bar
    patch: bool             # a bar-legend swatch
    frame: Box              # the legend frame round it (filters.placed.mark_legend_frames)
    face_of: bool           # the face of a two-part marker (symbols.py)
    ring: bool              # an open circle drawn as a ring
    turned: bool            # a shape turned 45 degrees (a diamond's square)
    rebuilt: bool           # put together from fragments (fragments.py)
    confidence: float       # how sure the rebuilt circle is (rows: confidence column)
    horizontal: bool        # a horizontal bar
    base: float             # a bar's foot (the end opposite its value)
    base_y: float           # the foot of a stacked area band
    base_x: float           # the near end of a floating horizontal stack segment
    floor_y: float          # the bottom of an upright bar standing on nothing (charts.bar_ranges.floating_columns)
    ridge: tuple[str, float] # a ridgeline plot's corner: its category and height over its baseline (charts.ridges)
    ridge_x: bool           # ... of a ridgeline turned on its side: the category and height along x (charts.ridges)
    bean: bool              # a bean plot's point (charts.beans): no legend key
    span_x: Point           # a bar whose width carries a value: its left and right edges (charts.bar_ranges.span_bars)
    span_y: Point           # a horizontal bin's bottom and top edges (charts.bars._numeric_hbars)
    vbar: Point             # (low, high) of a lone capped error bar
    label: str              # its data label (datalabels.py)
    value: float | None     # its colour-bar value (colourbar.py); a key's range is key_value
    x_group: str            # the group label of a bar (grouplabels.py)
    slot: tuple[str, int]   # its category in a group of categories ("" unnamed) and its place in that group (text.grouplabels)
    x_value: float | None   # a printed value, its x as written (charts.valuecol)
    x_text: str             # that value's text
    x_printed: tuple[str, str]  # a value printed at a bar's end and a bracketed one after it, or "" (naming.barpairs)
    series_name: str        # that value column's series (--value-name or its heading); a joined line's name (stages.naming)
    value_column: bool      # a point of a printed value column


class _ScaleFit(TypedDict, total=False):
    """What every axis map holds: value = a * position + b (log: log10 of
    the value), fitted to n labels with the largest residual `resid`; the
    labels' value range."""
    a: Required[float]
    b: Required[float]
    n: Required[int]
    resid: Required[float]
    range: Required[float]
    prefix_steps: bool      # labels stepped by a prefix (scales)
    between_step: float     # ticks part categories, labels between them (axes.build)
    between_at: float


class LinearMap(_ScaleFit, total=False):
    kind: Required[Literal["linear"]]
    days: tuple[float, float]   # a date axis drawn in days: day number = a * position + b (axes.checks.date_days)
    months: list[tuple[float, float]]  # month names alone, no year: (position, month) at each tick, read between them (axes.build._month_pieces)


class LogMap(_ScaleFit, total=False):
    kind: Required[Literal["log"]]
    one_label: bool         # one label and minor ticks (axes.logs)


class NominalMap(_ScaleFit, total=False):
    """A category axis: each tick named; a and b are 0."""
    kind: Required[Literal["nominal"]]
    ticks: Required[list[tuple[float, str]]]   # [(position, name)]
    groups: dict[str, tuple[str, str]]          # a name of two rows -> (group, own name): written apart


class PiecewiseMap(_ScaleFit, total=False):
    """An axis broken into stretches: (a, b) up to the first cut, then for
    each cut (in order along the axis) the scale (a, b) beyond it - one
    piece for an axis broken once, two for one broken twice (scales.pieces)."""
    kind: Required[Literal["piecewise"]]
    pieces: Required[list[tuple[float, float, float]]]   # [(cut, a, b)], cuts ascending


class FuncMap(_ScaleFit, total=False):
    """A scale other than linear or log (funcscales.func_fit): t = a *
    position + b is p = v / `mult` (100 for labels in percent, times an
    axis multiplier) transformed by the kind `fn` (funcscales's table)
    with its `params`: () for a kind without, (w,) for asinh's width, (lam,)
    for the Box-Cox family's, (lt, k) for symlog's (log of |p| beyond lt,
    linear within, t = k at lt)."""
    kind: Required[Literal["func"]]
    fn: Required[str]
    mult: Required[float]
    params: Required[tuple[float, ...]]


ScaleMap = LinearMap | LogMap | PiecewiseMap | FuncMap    # (a number at every position)
AxisMap = LinearMap | LogMap | NominalMap | PiecewiseMap | FuncMap


class RowValues(TypedDict, total=False):
    """The columns of an output row as a step that cannot build
    output.Row (a lower layer: graphs.radial_rows) gives them; Row(values)
    reads them.  x is a number or a category's name."""
    page: Required[int]
    graph: Required[int]
    symbol: Required[str]
    series: str
    color: str
    color_hex: str
    rotation: float
    symbol_size: float
    legend_key: int
    pdf_x: float
    pdf_y: float
    x_coord: float | str
    y_coord: float
    z_coord: float
    x_digits: int
    y_digits: int
    z_digits: int


class LinePiece(TypedDict, total=False):
    """A data line, or a piece of one, as charts.lines finds it: its
    corners in drawing order, colour and style."""
    pts: Required[list[Point]]
    rgb: Required[RGB | None]
    style: Required[tuple[str] | tuple[str, float]]  # ("solid", width) or ("dashed",)
    idx: Required[int]      # drawing step of its first piece
    clip: Box | None        # the clip box when it runs out of it
    seen: bool              # two corners or more inside the plot
    flat: bool              # every segment axis-parallel (a frame or step)
    pieces: int             # pieces (or dashes) joined into it
    last: int               # drawing step of its last piece
    dash_lens: list[float]  # its dashes' lengths (a dashed line)
    steps: list[int]        # the drawing steps of its dashes (a dashed line)
    holes: list[tuple[float, float]]  # x ranges of gaps far wider than its dash gaps (a dashed line)


class LineSeries(LinePiece, total=False):
    """A data line as find_line_series returns it: `points`, its corners
    to report (after arrowheads and regridding)."""
    points: Required[list[Point]]


class TwinInfo(TypedDict, total=False):
    """A graph with a scale on both sides (graphs.twin_axes): which data
    axis has two, the sides' names and the two scales' titles."""
    axis: Required[Literal["x", "y"]]
    sides: Required[tuple[str, str]]       # ("left", "right") or ("bottom", "top")
    titles: Required[tuple[str, str]]
    categories: dict[float, str]           # category position -> its scale's side


class FacetInfo(TypedDict, total=False):
    """A panel of a lattice read as one graph (graphs.facets, graphs.lattice): its grid, the names it adds
    to its categories (column, row; or the panel's number or title) and
    the grid's title."""
    grid: Required[str]
    names: Required[list[str]]
    title: Required[str]
    series: bool            # a bar's series is written between (titled panels: lattice.find_lattices)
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


class ImageMark(Picture, total=False):
    """A small image that may be a marker (marks/image_marks.py)."""
    clip: Box | None        # the clip box it was drawn in
    tool: str | None        # the program that drew it
    idx: int                # its drawing step


class ColourStrip(TypedDict, total=False):
    """A one-pixel-wide image drawn on the page (interpreter.py): a colour
    bar's colours, w x h pixels (one of them 1) placed by ctm."""
    w: Required[int]
    h: Required[int]
    rgb: Required[list[RGB]]
    ctm: Matrix
    idx: int                # drawing step
    places: list[float]     # each pixel's centre along the bar, when the steps are uneven (charts.colourbar.rect_strips)


class ColourBar(TypedDict, total=False):
    """A colour bar (charts.colourbar): its box, direction ("y" upright,
    "x" level), its colour stops along it, the scale of its labels."""
    box: Required[Box]
    orient: Required[str]
    stops: Required[list[tuple[float, RGB]]]
    map: Required[LinearMap | LogMap]
    title: str
    labels: set[int]        # ids of its label texts
    label_values: list[float]


class RectPart(TypedDict):
    """An upright rectangle among the page's drawing (parts.Parts.rects):
    a subpath that is one, with its path."""
    box: Box
    sp: Subpath             # the subpath (its drawn corners: not kept, 500 bytes each for
                            # Estimating_ANS_Acuity's 230 000 framed boxes on page 9)
    w: float
    h: float
    cx: float
    cy: float
    path: Path
    filled: bool            # filled with a colour (not a pattern)
    fill: RGB | None        # that colour (None when not filled so)
    stroked: bool


class BareAxis(TypedDict):
    """Ticks without labels that may lend a scale (page.axis_facts.bare_axes): a
    run of an axis past a panel border, or an axis sharing another's
    labels."""
    orient: str
    pos: float
    lo: float
    hi: float
    tick_pos: list[float]
    tick_len: float | None


class _AxisBase(TypedDict, total=False):
    """The keys every axis has, whatever its kind (Axis)."""
    orient: Required[str]   # "x" (ticks along x) or "y"
    pos: Required[float]    # position of the axis line across
    brackets: bool          # a category axis made of brackets (axes.brackets)
    legend_names: bool      # a category x axis named by a legend (axes.legend_categories)
    inside_names: bool      # a category x axis named inside its frame (axes.inside_names)
    lo: Required[float]     # extent along
    hi: Required[float]
    tick_pos: list[float]   # tick positions of the labelled ticks
    tick_len: float
    tick_unc: float         # uncertainty of the tick positions
    has_line: bool          # an axis line runs along the ticks
    inside: int             # the ticks point into the plot
    label_ticks: bool       # ticks found from the labels alone
    low_labels: bool        # labels set below the plot for an axis on a zero line
    label_angle: int | None # the labels' angle, degrees
    from_labels: bool       # placed by its labels
    multiplier: float       # a "x 10^3" written by the axis
    offset: float           # an offset written by the axis, added to its values (matplotlib's "+1e6")
    exp_labels: bool        # its labels are in exponent form: values written so (output.rows.exponent_labels)
    number_categories: bool # categories named by numbers
    shared: bool            # the scale of a labelled axis beside it in a row of panels (graphs.sharing.share_row_scales)
    made_by: str            # the axis detectors that made and reworked it, in order ("ticks > panels")
    unread: bool            # its labels could not be read: every value unknown, written NA (graphs.unread)


class AnyAxis(_AxisBase, total=False):
    """An axis: tick marks, their labels and the map from page position to
    value (the axes package).  The record as it is at run time, declaring
    every key (the record checks, typeguard); mypy sees an axis as one of
    its two kinds (Axis below)."""
    ticks: Required[Ticks]  # tick positions along, with their numbers or names
    map: AxisMap            # page position -> value
    labels: list[NumberLabel] | list[NameLabel]  # [((tick position, its value or name), its label)]


if TYPE_CHECKING:
    class ScaleAxis(_AxisBase, total=False):
        """An axis of numbers: a scale (linear, log, piecewise or another
        function) and ticks with numbers."""
        ticks: Required[ScaleTicks]
        map: ScaleMap
        labels: list[NumberLabel]

    class CategoryAxis(_AxisBase, total=False):
        """An axis of categories: a nominal map and ticks with names."""
        ticks: Required[NameTicks]
        map: NominalMap
        labels: list[NameLabel]

    # an axis is one kind or the other: its map and its ticks agree
    Axis = Union[ScaleAxis, CategoryAxis]
else:
    ScaleAxis = CategoryAxis = Axis = AnyAxis

@overload
def axis_copy(a: ScaleAxis, **changes: object) -> ScaleAxis: ...
@overload
def axis_copy(a: CategoryAxis, **changes: object) -> CategoryAxis: ...
@overload
def axis_copy(a: Axis, **changes: object) -> Axis: ...


def axis_copy(a: Axis, **changes: object) -> Axis:
    """A copy of axis `a` with some keys changed (moved, its labels left
    out, marked shared ...): an axis of the same kind.  The keys are
    checked as records are (check_records), not by mypy."""
    return cast("Axis", {**a, **changes})


def new_axis(record: AnyAxis) -> Axis:
    """An axis record as built from a map and ticks of either kind: its
    kind follows its map (a nominal map and names, or a scale and numbers,
    in its ticks and its labels; checked with PDFPOINTS_CHECK_MODEL only)."""
    if CHECKING:
        m = record.get("map")
        if m is not None and (m["kind"] == "nominal") != isinstance(record["ticks"], NameTicks) and record["ticks"]:
            raise TypeError(f"axis of a {m['kind']} map with {type(record['ticks']).__name__}")
        if m is not None and any(isinstance(v, str) != (m["kind"] == "nominal")
                                 for (_t, v), _tx in record.get("labels") or ()):
            raise TypeError(f"axis of a {m['kind']} map with labels of the other kind")
    return cast("Axis", record)


def as_scale(a: Axis) -> ScaleAxis | None:
    """Axis `a` if it is an axis of numbers (ticks with numbers, a map that
    is not nominal), else None."""
    # (the map first: a category axis without labels has empty ScaleTicks)
    m = a.get("map")
    if m is not None and m["kind"] == "nominal":
        return None
    return a if isinstance(a["ticks"], ScaleTicks) else None


def is_nominal(a: Axis) -> TypeIs[CategoryAxis]:
    """Whether axis `a` maps positions to categories (its map is nominal):
    mypy then sees it as a CategoryAxis, and when not as a ScaleAxis."""
    return a["map"]["kind"] == "nominal"


def as_category(a: Axis) -> CategoryAxis | None:
    """Axis `a` if it is an axis of categories (ticks with names, or a
    nominal map), else None."""
    return None if as_scale(a) is not None else cast("CategoryAxis", a)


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
    paper: Box | None       # the background box it is drawn on (graphs.set_graph_backgrounds)
    bg: int                 # drawing step of its plot background (-1: none)
    facet: FacetInfo        # a panel of a lattice read as one graph (facets: light-strip grids; lattice.find_lattices: all)
    strip_names: dict[str, str]  # a panel of its own named by strips: "x" over its column, "y" beside its row (facets.strip_named_panels)
    made_by: str            # the graph steps that made and remade it, in order ("corner_pairs > twin_graphs")
    radial: str             # a polar, radar or ternary chart (graphs.radial): its kind
    timeline: list[TimelineEvent]  # an event timeline's ticks (graphs.timeline)
    third: Axis             # a ternary chart's left side (its z scale)
    checks: list[str]       # what a well-read graph shows and this one does not (graphs.invariants, stages.validate)
    plot_box: list[str]     # the evidence of the plot box its rect fits: frame, background, clip (graphs.plotboxes)
    plot_reach: Box         # the rect stretched over plot boxes standing on its sides (graphs.plotboxes)


class _GraphText(_GraphGeometry, total=False):
    """A graph described: numbered, its rotation, title, figure and caption
    (stages.titles.describe_graphs) and the program that drew it (the
    titles and tools stage, pipeline._graph_rows).  Only that stage turns a
    GraphGeometry into one (stages.titles.describe_graphs)."""
    no: Required[int]       # graph number, from 1 (renumbered: 0 when it gives no rows, written "")
    rot: Required[int]      # 0, 90, -90 or 180: the graph is turned
    title: Required[str]
    figure: Required[str]
    caption: Required[str]
    caption_box: Box        # the box of the caption's first line (stages.naming._not_past_caption)
    x_top_spans: list[tuple[float, float, str]]  # names over groups of columns: (from, to, name) (stages.titles._top_spans)
    tool: Required[str]     # the program recorded as drawing it
    tool_guess: str         # styles.guess_tool (not for radial charts)
    tool_scores: dict[str, float]  # --habits: each program's score (styles.score_tool)
    tool_evidence: list[str]       # --habits: the evidence that scored
    producer: Profile | None       # the producer's profile (producers.graph_profile; imported for
                                   # annotations only: producers is a layer above)
    producer_notes: list[ProducerNote]     # what the producer's habits mean for its points (producers.producer_notes)
    producer_guess: dict[str, Any]         # --json, --habits, no profile: the likeliest routes (producers.fingerprint)


class _GraphOut(_GraphText, total=False):
    """A graph as the chart and naming steps and the writers see it: what
    they add for the output (twin scales, the colour-bar column's name)."""
    twin: TwinInfo          # a scale on both sides (graphs.twin_axes)
    chart_by: str           # the chart steps that changed its points, and the one that finished it
    twin_map: dict[str, str] # series name -> the scale it is read against
    twin_unsure: set[str]   # the series whose scale is not known (warned about)
    value_name: str         # the colour-bar column's name


class AnyGraph(TypedDict, total=False):
    """A graph record of any stage, at run time (see _GraphGeometry): every
    key of _GraphOut, only the plot box and the axes required."""
    rect: Required[Box]
    x: Required[Axis]
    y: Required[Axis]
    x2: Axis
    y2: Axis
    paper: Box | None
    bg: int
    facet: FacetInfo
    strip_names: dict[str, str]
    x_top_spans: list[tuple[float, float, str]]
    made_by: str
    radial: str
    timeline: list[TimelineEvent]
    third: Axis
    checks: list[str]
    plot_box: list[str]
    plot_reach: Box
    no: int
    rot: int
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
    twin: TwinInfo
    twin_map: dict[str, str]
    twin_unsure: set[str]
    value_name: str


assert set(AnyGraph.__annotations__) == set(_GraphOut.__annotations__), "AnyGraph must declare every graph key"

if TYPE_CHECKING:
    GraphGeometry = _GraphGeometry
    GraphText = _GraphText
    GraphOut = _GraphOut
else:
    GraphGeometry = GraphText = GraphOut = AnyGraph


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


_DECLARED: dict[str, set[str]] = {"path": set(Path.__slots__), "subpath": set(Subpath.__slots__),
             "text": set(Text.__annotations__), "symbol": set(Symbol.__annotations__),
             "axis": set(AnyAxis.__annotations__), "graph": set(_GraphGeometry.__annotations__),
             "graph out": set(_GraphOut.__annotations__)}



def _required(record_type: type) -> set[str]:
    """The keys of a record type marked "Required[...]" (the annotations are
    strings, kept unevaluated, so this reads their text)."""
    return {k for k, a in record_type.__annotations__.items() if "Required[" in str(a)}


_REQUIRED: dict[str, set[str]] = {"path": {"idx", "subpaths", "fill", "stroke", "fill_rgb", "stroke_rgb", "draw"}, "subpath": {"start", "segs", "closed"}, "text": _required(Text),
             "symbol": _required(Symbol), "axis": _required(AnyAxis), "graph": _required(_GraphGeometry),
             "graph out": _required(_GraphOut)}

CHECKING = bool(os.environ.get("PDFPOINTS_CHECK_MODEL"))

_KINDS = {"path": Path, "subpath": Subpath, "text": Text, "symbol": Symbol, "axis": AnyAxis, "graph": _GraphGeometry, "graph out": _GraphOut}
_SAMPLE = 32            # a long list: 32 of its items checked, spread through it


def _tokens(text: str) -> list[str]:
    return re.findall(r"[A-Za-z_][\w.]*|\.\.\.|[\[\],|]", text)


def _value_check(text: str) -> Callable[[Any], bool]:
    """A test of a value against a declared type, from its annotation text
    ("Required[Box]", "RGB | None", "list[Point]", "dict[str, Any]", ...).
    Numbers: an int is a float (as for type checkers); a bool an int."""
    toks = _tokens(text)
    pos = 0

    def take(t: str | None = None) -> str:
        nonlocal pos
        tok = toks[pos]
        if t is not None and tok != t:
            raise ValueError(f"model.py: cannot read the type {text!r}")
        pos += 1
        return tok

    def union() -> Callable[[Any], bool]:
        alts = [single()]
        while pos < len(toks) and toks[pos] == "|":
            take("|")
            alts.append(single())
        return alts[0] if len(alts) == 1 else (lambda v: any(a(v) for a in alts))

    def single() -> Callable[[Any], bool]:
        name = take()
        args: list[Callable[[Any], bool] | None] = []
        if pos < len(toks) and toks[pos] == "[":
            take("[")
            while True:
                if toks[pos] == "...":
                    take("...")
                    args.append(None)          # (tuple[X, ...]: any length)
                else:
                    args.append(union())
                if toks[pos] == ",":
                    take(",")
                    continue
                take("]")
                break
        return _named_check(name, args, text)

    check = union()
    if pos != len(toks):
        raise ValueError(f"model.py: cannot read the type {text!r}")
    return check


def _items(seq: Any) -> Any:
    """The items of a list or set to check (a sample of a long one)."""
    if isinstance(seq, (set, frozenset)):
        seq = list(seq)
    n = len(seq)
    return seq if n <= _SAMPLE else [seq[k * (n - 1) // (_SAMPLE - 1)] for k in range(_SAMPLE)]


def _named_check(name: str, args: list[Callable[[Any], bool] | None], text: str) -> Callable[[Any], bool]:
    def num(v: Any) -> bool:
        return isinstance(v, (int, float))
    if name in ("Required", "Final"):
        a = args[0]
        assert a is not None
        return a
    if name in ("Point", "Box", "RGB", "Matrix"):
        n = {"Point": 2, "Box": 4, "RGB": 3, "Matrix": 6}[name]
        return lambda v: isinstance(v, tuple) and len(v) == n and all(num(x) for x in v)
    simple: dict[str, Callable[[Any], bool]] = {
        "Any": lambda v: True, "None": lambda v: v is None, "float": num,
        "int": lambda v: isinstance(v, int), "bool": lambda v: isinstance(v, bool),
        "str": lambda v: isinstance(v, str), "bytes": lambda v: isinstance(v, bytes)}
    if name in simple and not args:
        return simple[name]
    if name == "tuple":
        if not args:
            return lambda v: isinstance(v, tuple)
        if len(args) == 2 and args[1] is None:
            first = args[0]
            assert first is not None
            item: Callable[[Any], bool] = first
            return lambda v: isinstance(v, tuple) and all(item(x) for x in v)
        parts: list[Callable[[Any], bool]] = [a for a in args if a is not None]
        return lambda v: isinstance(v, tuple) and len(v) == len(parts) and all(a(x) for a, x in zip(parts, v))
    if name in ("list", "set", "frozenset"):
        kinds: tuple[type, ...] = (list,) if name == "list" else (set, frozenset)
        if not args:
            return lambda v: isinstance(v, kinds)
        elem = args[0]
        assert elem is not None
        member: Callable[[Any], bool] = elem
        return lambda v: isinstance(v, kinds) and all(member(x) for x in _items(v))
    if name == "dict":
        if not args:
            return lambda v: isinstance(v, dict)
        kc, vc = args[0], args[1]
        assert kc is not None and vc is not None
        return lambda v: isinstance(v, dict) and all(kc(k) and vc(x) for k, x in _items(list(v.items())))
    if name == "DrawStyle":
        return lambda v: isinstance(v, tuple) and len(v) == 6
    if name == "Labelled":
        return lambda v: isinstance(v, tuple) and len(v) == 2 and isinstance(v[0], tuple) and len(v[0]) == 2 \
            and isinstance(v[1], dict)
    if name == "NumberLabel":
        return lambda v: isinstance(v, tuple) and len(v) == 2 and isinstance(v[0], tuple) and len(v[0]) == 2 \
            and num(v[0][1]) and isinstance(v[1], dict)
    if name == "NameLabel":
        return lambda v: isinstance(v, tuple) and len(v) == 2 and isinstance(v[0], tuple) and len(v[0]) == 2 \
            and isinstance(v[0][1], str) and isinstance(v[1], dict)
    if name == "TimelineEvent":
        return lambda v: isinstance(v, tuple) and len(v) == 6 and all(num(x) for x in v[:3]) and \
            isinstance(v[3], str) and isinstance(v[4], int)
    if name == "Ticks":
        return lambda v: (isinstance(v, ScaleTicks) and all(num(x) for _, x in _items(v))) or \
            (isinstance(v, NameTicks) and all(isinstance(x, str) for _, x in _items(v)))
    if name in ("Seg", "LineSeg", "CurveSeg"):
        pt = _named_check("Point", [], text)
        line = name != "CurveSeg"
        curve = name != "LineSeg"
        return lambda v: isinstance(v, tuple) and (
            (line and len(v) == 2 and v[0] == "l" and pt(v[1])) or
            (curve and len(v) == 4 and v[0] == "c" and all(pt(q) for q in v[1:])))
    if name in ("AxisMap", "ScaleMap", "LinearMap", "LogMap", "NominalMap", "PiecewiseMap", "FuncMap"):
        map_kinds = {"AxisMap": ("linear", "log", "nominal", "piecewise", "func"),
                     "ScaleMap": ("linear", "log", "piecewise", "func"), "LinearMap": ("linear",),
                     "LogMap": ("log",), "NominalMap": ("nominal",), "PiecewiseMap": ("piecewise",),
                     "FuncMap": ("func",)}[name]
        return lambda v: isinstance(v, dict) and v.get("kind") in map_kinds and num(v.get("a")) and num(v.get("b"))
    if name == "Segs":
        return lambda v: isinstance(v, Segs)
    if name == "Poly":
        return lambda v: isinstance(v, Poly)
    if name == "Drawn":
        return lambda v: isinstance(v, Drawn)
    if name in ("Profile", "PDFStream"):
        # (classes of layers above, or of pdfminer: told by class name)
        return lambda v: type(v).__name__ == name
    if name == "Subpath":
        return lambda v: isinstance(v, Subpath)
    if name == "Path":
        return lambda v: isinstance(v, Path)
    if name in ("Text", "Blob", "Label", "Symbol", "Axis", "AnyAxis", "ScaleAxis", "CategoryAxis", "GraphGeometry", "GraphText", "GraphOut", "TickGroup", "TwinInfo", "FacetInfo",
                "LinePiece", "LineSeries", "ColourStrip", "ColourBar", "RectPart", "BareAxis", "ProducerNote"):
        return lambda v: isinstance(v, dict)   # (checked as records of their own)
    raise ValueError(f"model.py: cannot check the type {name!r} in {text!r}")


_VALUE_CHECKS: dict[str, dict[str, tuple[Callable[[Any], bool], str]]] = {}


def value_checks(kind: str) -> dict[str, tuple[Callable[[Any], bool], str]]:
    """key -> (test, declared type) for a kind of record, made once."""
    got = _VALUE_CHECKS.get(kind)
    if got is None:
        got = {}
        for key, ann in _KINDS[kind].__annotations__.items():
            text = ann if isinstance(ann, str) else getattr(ann, "__forward_arg__", str(ann))
            if text.startswith(("ClassVar[", "typing.ClassVar[")):
                continue                # (a class's own constant, not a field of the record)
            got[key] = (_value_check(text), text)
        _VALUE_CHECKS[kind] = got
    return got


def _short(v: Any) -> str:
    r = repr(v)
    return "{} {}".format(type(v).__name__, r if len(r) <= 60 else r[:57] + "...")


def check_records(kind: str, records: Iterable[Mapping[str, Any]], where: str) -> None:
    """With PDFPOINTS_CHECK_MODEL set: raise on a key of a `kind` record
    ("path", "text", "symbol", ...) that is not declared above, on a
    Required one that is missing (KeyError), or on a value that is not of
    the type declared for its key (TypeError)."""
    if not CHECKING:
        return
    known, core = _DECLARED[kind], _REQUIRED[kind]
    checks = value_checks(kind)
    for r in records:
        extra = set(r) - known
        if extra:
            raise KeyError(f"{where}: {kind} record with undeclared keys {sorted(extra)}")
        missing = core - set(r)
        if missing:
            raise KeyError(f"{where}: {kind} record without its keys {sorted(missing)}")
        for key, v in r.items():
            test, declared = checks[key]
            if not test(v):
                raise TypeError(f"{where}: {kind} record key {key!r} holds {_short(v)}; declared {declared}")


def check_step(where: str, *, paths: Iterable[Path] | None = None, texts: Iterable[Text] | None = None,
               symbols: Iterable[Symbol] | None = None, axes: Iterable[Axis] | None = None,
               graphs: Iterable[GraphGeometry] | None = None, described: Iterable[GraphOut] | None = None) -> None:
    """With PDFPOINTS_CHECK_MODEL set: check the records a step leaves
    (check_records), naming the step in the message: "chart step
    bar_chart: symbol record ...".  The subpaths of the paths and the axes
    of the graphs are checked with them."""
    if not CHECKING:
        return
    if paths is not None:
        paths = list(paths)
        check_records("path", [p.record() for p in paths], where)
        check_records("subpath", (sp.record() for p in paths for sp in p.subpaths), where)
    if texts is not None:
        check_records("text", texts, where)
    if symbols is not None:
        check_records("symbol", symbols, where)
    if axes is not None:
        check_records("axis", axes, where)
    if graphs is not None:
        graphs = list(graphs)
        check_records("graph", graphs, where)
        check_records("axis", (g[k] for g in graphs for k in ("x", "y", "x2", "y2") if k in g), where)
    if described is not None:
        out = list(described)
        check_records("graph out", out, where)
        check_records("axis", (g[k] for g in out for k in ("x", "y", "x2", "y2") if k in g), where)


def resolve_named_tuple(cls: type, namespace: Mapping[str, Any] | None = None) -> None:
    """Replace a NamedTuple's annotations (strings: this package writes
    `from __future__ import annotations`) by the types they name, read in
    this module's names (or `namespace`): readers of annotations at run
    time - typeguard - read a string in the module of the function they
    check, where "Box" or "Point" may not be imported ("Cannot resolve
    forward reference 'Box | None'": Drawn's form_box, the user's
    typeguard run on 0108_LibraryOfCongress_2026_Trantham_Seagate)."""
    ns = dict(globals()) if namespace is None else {**globals(), **namespace}
    def resolved(v: Any) -> Any:
        text = v if isinstance(v, str) else getattr(v, "__forward_arg__", None)
        return v if text is None else eval(text, ns)
    cls.__annotations__ = {k: resolved(v) for k, v in cls.__annotations__.items()}


for _nt in (Line, Drawn):
    resolve_named_tuple(_nt)
