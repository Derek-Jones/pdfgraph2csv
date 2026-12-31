"""The records of the drawing: a path (Path) and its subpaths (Subpath),
their segments (Segs) and outlines (Poly), and how a path was drawn
(Drawn).  Classes of slots, read and written as attributes.
"""

from __future__ import annotations

import collections.abc as _abc
from array import array as _array
from collections.abc import Iterable, Iterator, Mapping
from typing import (
    TYPE_CHECKING,
    Any,
    ClassVar,
    Final,
    NamedTuple,
    TypedDict,
    overload,
)

from ..typing_compat import Unpack
from .basic import (
    RGB,
    Box,
    Clip,
    DrawStep,
    DrawStyle,
    Extent,
    Point,
    Seg,
    resolve_named_tuple,
)

_L, _C = ord("l"), ord("c")
_RUNS_FROM = 64                            # whole numbers: segments of a path read by runs of one kind
_ONE_LINE = bytes([_L])                   # the kinds of a single straight segment


# the kinds of short subpaths, one string for all alike: 230 000 markers of
# Estimating_ANS_Acuity page 9 had 45 MB of them (interned by value)
_KINDS: dict[bytes, bytes] = {}
_KINDS_SHARED = 12      # of up to 12 segments (a marker's outline)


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
        k = bytes(kinds)
        s.kinds = _KINDS.setdefault(k, k) if len(k) <= _KINDS_SHARED else k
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
        if _C not in self.kinds:
            return list(zip(c[0::2], c[1::2]))
        out: list[Point] = []
        kinds, i, j = self.kinds, 0, 0
        if len(kinds) < _RUNS_FROM:
            for t in kinds:
                j += 2 if t == _L else 6
                out.append((c[j - 2], c[j - 1]))
            return out
        # (a long path: a run of lines, or of curves, at a time)
        while i < len(kinds):
            wide, other = (2, _C) if kinds[i] == _L else (6, _L)
            end = kinds.find(other, i)
            end = len(kinds) if end < 0 else end
            stop = j + wide * (end - i)
            out += zip(c[j + wide - 2:stop:wide], c[j + wide - 1:stop:wide])
            i, j = end, stop
        return out

    def points(self) -> list[Point]:
        """Every point of the segments, curves' control points included, in
        order."""
        c = self.coords
        return list(zip(c[0::2], c[1::2]))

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

    def curves(self) -> int:
        """How many of the segments are curves."""
        return self.kinds.count(_C)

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
    _thin: tuple[Point, Point] | None  # memo: thin_stroke's result (a stroke drawn as an outline)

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
    res: Extent | None      # coordinate resolution in page points (digits written)
    scale: Extent | None    # page points per unit of the drawing's own space
    tool: str | None        # the program recorded for the form or document that drew it
    form_box: Box | None    # /BBox of the form drawing it, in page coordinates
    form_key: str | None    # hash of the form's content (a form drawn through several windows)
    source: tuple[str, str] | None = None  # (Creator, Producer) of the embedded graphic (None: the document's)
    sheet: Box | None = None  # the innermost form's own /BBox, in page coordinates (form_box: cut to the windows round it)


resolve_named_tuple(Drawn)


class PathChanges(TypedDict, total=False):
    """What Path.replace may be given: a path's fields, each with its type
    (tests/check_rules.py holds the two lists alike)."""
    idx: DrawStep
    subpaths: list[Subpath]
    fill: bool
    stroke: bool
    fill_rgb: RGB | None
    stroke_rgb: RGB | None
    draw: Drawn
    style: DrawStyle | None
    opaque: bool
    clip: Clip | None
    dash: tuple[float, ...] | None
    rebuilt: str | None
    painted: str | None
    hatched: bool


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

    idx: Final[DrawStep]                # drawing step (shared numbering with texts and images)
    subpaths: Final[list[Subpath]]
    fill: Final[bool]
    stroke: Final[bool]
    fill_rgb: Final[RGB | None]    # (r, g, b), 0..1
    stroke_rgb: Final[RGB | None]
    draw: Final[Drawn]             # resolution, scale, tool and form (shared)
    style: Final[DrawStyle | None]  # line width, cap, join ... of a stroke
    opaque: Final[bool]            # fill alpha >= 0.99 (can hide what is under it)
    clip: Final[Clip | None]        # (x0, y0, x1, y1) of the clipping path's box, or None
    dash: Final[tuple[float, ...] | None]  # a stroke's dash pattern, in page points (None: solid)
    rebuilt: Final[str | None]     # made by the normalisation stage ("strip disc": a fan of triangles)
    painted: Final[str | None]     # "fill and stroke": two paths of one outline joined (normalise/fill_stroke.py)
    hatched: bool           # a rectangle holding a hatch pattern (stages.symbols._drop_hatch_dots)

    def __init__(self, idx: int, subpaths: list[Subpath], fill: bool, stroke: bool, fill_rgb: RGB | None,
                 stroke_rgb: RGB | None, draw: Drawn, style: DrawStyle | None = None, opaque: bool = True,
                 clip: Clip | None = None, dash: tuple[float, ...] | None = None, rebuilt: str | None = None,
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

    @property
    def line_width(self) -> float | None:
        """The stroke's width in page points, or None when not known."""
        return self.style.width if self.style is not None else None

    def replace(self, **changes: Unpack[PathChanges]) -> Path:
        """A copy with some fields changed (the path itself is left as it is)."""
        out = Path.__new__(Path)
        given: Mapping[str, Any] = changes
        for k in Path.__slots__:
            setattr(out, k, given[k] if k in given else getattr(self, k))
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
