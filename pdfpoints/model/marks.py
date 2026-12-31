"""The records of what is drawn at a data point: Symbol, a marker or line
vertex, and its variants - Bar, Tile, AreaPoint, ErrorBar, PrintedValue -
each with the fields only it has.
"""

from __future__ import annotations

import operator
from typing import TYPE_CHECKING, Any, Callable, ClassVar, TypedDict

from ..typing_compat import Required, Self, Unpack
from .basic import RGB, Box, Clip, DrawStep, Extent, Point, Shape, Share


class _MarkOptions(TypedDict, total=False):
    """The fields of every mark that its constructor may be given."""
    size: Extent
    filled: bool
    rgb: RGB | None
    idx: DrawStep
    w: Extent | None
    h: Extent | None
    clip: Clip | None
    paint_rgb: RGB | None
    outline_rgb: RGB | None
    last: DrawStep | None
    res: Extent | None
    scale: Extent | None
    tool: str | None
    image: bool
    marker: bool
    patch: bool
    face_of: bool
    ring: bool
    down: bool
    turned: bool
    rebuilt: bool
    confidence: Share | None
    label: str
    value: float | None
    series_name: str


class MarkArgs(_MarkOptions):
    """What the constructor of a variant takes for the fields every mark
    has."""
    shape: Required[Shape]
    cx: Required[float]
    cy: Required[float]


class MarkChanges(_MarkOptions, total=False):
    """What Symbol.replace may be given: a mark's fields, each with its
    type (tests/check_rules.py holds the two lists alike)."""
    shape: Shape
    cx: float
    cy: float
    made_by: str
    hatched: bool
    frame: Box | None
    bean: bool
    x_group: str
    key_of: int | None
    slot: tuple[str, int] | None
    direction: str
    label_at: tuple[float, float] | None
    line_style: str


_READERS: dict[type[Symbol], tuple[tuple[str, ...], Callable[[Symbol], tuple[Any, ...]]]] = {}


def _reader(kind: type[Symbol]) -> tuple[tuple[str, ...], Callable[[Symbol], tuple[Any, ...]]]:
    """The fields of a kind of mark, and what reads them all at once (half
    a million marks copied on the slowest pages)."""
    got = _READERS.get(kind)
    if got is None:
        names = kind.fields()
        got = _READERS[kind] = names, operator.attrgetter(*names)
    return got


class Symbol:
    """A mark that may be a data point: a marker, bar, line vertex, tile
    of a heat map, box-plot part ... (symbols.py, charts.py and others).
    An object of slots, as a Text is.  The fields of the variants read as
    empty here, so that code going through a page's marks of every kind can
    ask each of them; only a variant's own can be set."""

    __slots__ = (
        "bean", "clip", "confidence", "cx", "cy", "direction", "down", "face_of", "filled", "frame", "h", "hatched", "idx", "image",
        "key_of", "label", "label_at", "last", "line_style", "made_by", "marker", "outline_rgb", "paint_rgb", "patch", "rebuilt", "res",
        "rgb", "ring", "scale", "series_name", "shape", "size", "slot", "tool", "turned", "value", "w", "x_group",
    )

    shape: Shape            # what it is (Shape: basic.py)
    cx: float               # the point, page coordinates
    cy: float
    size: Extent            # diameter / mean side (rows: --sizesymbol)
    filled: bool
    rgb: RGB | None         # the colour reported
    idx: DrawStep           # drawing step of its path (-1: not known)
    w: Extent | None        # width and height of a bar, tile or face (None: its size: wide, tall)
    h: Extent | None
    clip: Clip | None        # clipping box: which graph it belongs to
    paint_rgb: RGB | None   # fill colour of a filled-and-stroked marker
    outline_rgb: RGB | None  # its outline colour
    last: DrawStep | None   # drawing step of its last piece (line series)
    res: Extent | None      # coordinate resolution (Path.res; None: a picture)
    scale: Extent | None    # Path.scale
    tool: str | None        # Path.tool
    made_by: str            # PDFPOINTS_PROVENANCE: the first rule or step that added it (devtools/provenance.py)
    image: bool             # a small picture used as a marker
    marker: bool            # a dash marker (thin rectangle) rather than a bar
    patch: bool             # a bar-legend swatch
    hatched: bool           # an outlined bar holding a hatch pattern: a bar even alone (charts.bars); a swatch so
    frame: Box | None       # the legend frame round it (filters.placed.mark_legend_frames)
    face_of: bool           # the face of a two-part marker (symbols.py)
    ring: bool              # an open circle drawn as a ring
    down: bool              # a triangle standing on its tip
    direction: str          # which way a triangle or an arrow points: "up", "down", "left", "right" ("": not known)
    turned: bool            # a shape turned 45 degrees (a diamond's square)
    rebuilt: bool           # put together from fragments (fragments.py)
    confidence: Share | None  # how sure the rebuilt circle is (rows: confidence column)
    bean: bool              # a bean plot's point (charts.beans): no legend key
    label: str              # its data label (datalabels.py)
    label_at: tuple[float, float] | None  # and the middle of that text on the page
    line_style: str         # a line's point: its line's style where its path does not tell ("": it does; marks.line_styles)
    value: float | None     # its colour-bar value (colourbar.py); a key's range is key_value
    x_group: str            # the group label of a bar (grouplabels.py)
    key_of: int | None      # a legend key's graph (naming.legend.homes)
    slot: tuple[str, int] | None  # its category in a group of categories ("" unnamed) and its place in that group (text.grouplabels)
    series_name: str        # its value column's series (--value-name or its heading); a joined line's name (stages.naming)

    # the variants' own fields, in the order a record lists them
    _OWN: ClassVar[tuple[str, ...]] = ()

    def __init__(self, *, shape: Shape, cx: float, cy: float, size: float = 0.0, filled: bool = False,
                 rgb: RGB | None = None, idx: int = -1, w: float | None = None, h: float | None = None,
                 clip: Clip | None = None, paint_rgb: RGB | None = None, outline_rgb: RGB | None = None,
                 last: int | None = None, res: float | None = None, scale: float | None = None,
                 tool: str | None = None, image: bool = False, marker: bool = False, patch: bool = False,
                 face_of: bool = False, ring: bool = False, down: bool = False, turned: bool = False, rebuilt: bool = False,
                 confidence: float | None = None, label: str = "", value: float | None = None,
                 series_name: str = "") -> None:
        self.shape = shape
        self.cx = cx
        self.cy = cy
        self.size = size
        self.filled = filled
        self.rgb = rgb
        self.idx = idx
        self.w = w
        self.h = h
        self.clip = clip
        self.paint_rgb = paint_rgb
        self.outline_rgb = outline_rgb
        self.last = last
        self.res = res
        self.scale = scale
        self.tool = tool
        self.image = image
        self.marker = marker
        self.patch = patch
        self.face_of = face_of
        self.ring = ring
        self.down = down
        self.turned = turned
        self.rebuilt = rebuilt
        self.confidence = confidence
        self.label = label
        self.value = value
        self.series_name = series_name
        self.made_by = ""
        self.hatched = False
        self.frame = None
        self.bean = False
        self.x_group = ""
        self.key_of = None
        self.slot = None
        self.direction = ""
        self.label_at = None
        self.line_style = ""

    def pointing(self, direction: str) -> Self:
        """This mark, its direction set."""
        self.direction = direction
        return self

    # --- what every kind answers

    @property
    def wide(self) -> float:
        """Its width: its own, or its size."""
        return self.size if self.w is None else self.w

    @property
    def tall(self) -> float:
        """Its height: its own, or its size."""
        return self.size if self.h is None else self.h

    @property
    def last_step(self) -> int:
        """The drawing step of its last piece."""
        return self.idx if self.last is None else self.last

    def foot(self, other: float | None = None) -> float:
        """The end opposite a bar's value (Bar.base), or `other` when it
        has none on record."""
        got = self.base if self.base is not None else other
        if got is None:
            raise ValueError(f"no base on record: {self!r}")
        return got

    # --- the fields of the variants, empty here (no slots: only a variant's can be set)

    base: float | None = None
    horizontal: bool = False
    outline: bool = False
    base_x: float | None = None
    floor_y: float | None = None
    span_x: Point | None = None
    span_y: Point | None = None
    x_printed: tuple[str, str] | None = None
    picture: bool = False
    cell: bool = False
    key_value: str | None = None
    base_y: float | None = None
    ridge: tuple[str, float] | None = None
    ridge_x: bool = False
    vbar: Point | None = None
    x_value: float | None = None
    x_text: str = ""
    value_column: bool = False

    # --- as a record

    @classmethod
    def fields(cls) -> tuple[str, ...]:
        """The names of its fields."""
        return Symbol.__slots__ + cls._OWN

    def copy(self) -> Self:
        """Another mark of the same kind and fields."""
        out = type(self).__new__(type(self))
        names, read = _reader(type(self))
        for k, v in zip(names, read(self)):
            setattr(out, k, v)
        return out

    def replace(self, **changes: Unpack[MarkChanges]) -> Self:
        """A copy with some fields changed."""
        out = self.copy()
        for k, v in changes.items():
            setattr(out, k, v)
        return out

    def record(self) -> dict[str, Any]:
        """Its fields as a dict, those left empty out (the record checks)."""
        return {k: v for k in self.fields() if (v := getattr(self, k)) is not None and v is not False and v != ""}

    def __eq__(self, other: object) -> bool:
        if self is other:
            return True
        if type(other) is not type(self):
            return NotImplemented
        _names, read = _reader(type(self))
        return bool(read(self) == read(other))

    __hash__ = None  # type: ignore[assignment]

    def __repr__(self) -> str:
        return f"{type(self).__name__}({self.record()!r})"

    if not TYPE_CHECKING:
        # (dict-style reading, for holders that do not know they hold a
        # mark; mypy does not see these, so typed code uses attributes)
        def __getitem__(self, k):
            try:
                return getattr(self, k)
            except AttributeError:
                raise KeyError(k) from None

        def get(self, k, default=None):
            v = getattr(self, k, None)
            return default if v is None else v


class BarChanges(MarkChanges, total=False):
    """What Bar.replace may be given: a bar's own fields too."""
    base: float | None
    horizontal: bool
    outline: bool
    base_x: float | None
    floor_y: float | None
    span_x: Point | None
    span_y: Point | None
    x_printed: tuple[str, str] | None


class Bar(Symbol):
    """A bar, or a rectangle standing as one: its value at (cx, cy), the
    middle of its far end."""

    __slots__ = ("base", "base_x", "floor_y", "horizontal", "outline", "span_x", "span_y", "x_printed")
    _OWN: ClassVar[tuple[str, ...]] = __slots__

    base: float | None      # its foot (the end opposite its value)
    horizontal: bool        # it lies along x
    outline: bool           # an unfilled stroked rectangle taken for a bar (charts.bars)
    base_x: float | None    # the near end of a floating horizontal stack segment
    floor_y: float | None   # the bottom of an upright bar standing on nothing (charts.bar_ranges.floating_columns)
    span_x: Point | None    # its left and right edges, when its width carries a value (charts.bar_ranges.span_bars)
    span_y: Point | None    # a horizontal bin's bottom and top edges (charts.bars)
    x_printed: tuple[str, str] | None  # a value printed at its end and a bracketed one after it, or "" (naming.barpairs)

    def __init__(self, *, base: float | None = None, horizontal: bool = False, outline: bool = False,
                 base_x: float | None = None, floor_y: float | None = None, span_x: Point | None = None, **common: Unpack[MarkArgs]) -> None:
        super().__init__(**common)
        self.base = base
        self.horizontal = horizontal
        self.outline = outline
        self.floor_y = floor_y
        self.span_x = span_x
        self.base_x = base_x
        self.span_y = None
        self.x_printed = None

    if TYPE_CHECKING:
        # (as Symbol's, given a bar's own fields too)
        def replace(self, **changes: Unpack[BarChanges]) -> Self: ...


class Tile(Symbol):
    """A cell of a heat map."""

    __slots__ = ("cell", "key_value", "picture")
    _OWN: ClassVar[tuple[str, ...]] = __slots__

    picture: bool           # read from a picture (charts.heat_tiles)
    cell: bool              # framed, with no colour bar: written as a filled square (charts.heat_tiles)
    key_value: str | None   # its value read off a key of labelled ranges (charts.colour_key)

    def __init__(self, *, picture: bool = False, cell: bool = False, key_value: str | None = None, **common: Unpack[MarkArgs]) -> None:
        super().__init__(**common)
        self.picture, self.cell, self.key_value = picture, cell, key_value


class AreaPoint(Symbol):
    """A corner of a stacked area or of a ridgeline."""

    __slots__ = ("base_y", "ridge", "ridge_x")
    _OWN: ClassVar[tuple[str, ...]] = __slots__

    base_y: float | None    # the foot of a stacked area band
    ridge: tuple[str, float] | None  # a ridgeline plot's corner: its category and height over its baseline (charts.ridges)
    ridge_x: bool           # ... of a ridgeline turned on its side: the category and height along x (charts.ridges)

    def __init__(self, *, base_y: float | None = None, ridge: tuple[str, float] | None = None, ridge_x: bool = False,
                 **common: Unpack[MarkArgs]) -> None:
        super().__init__(**common)
        self.base_y, self.ridge, self.ridge_x = base_y, ridge, ridge_x


class ErrorBar(Symbol):
    """A lone capped error bar."""

    __slots__ = ("vbar",)
    _OWN: ClassVar[tuple[str, ...]] = __slots__

    vbar: Point | None      # its low and high ends

    def __init__(self, *, vbar: Point | None = None, **common: Unpack[MarkArgs]) -> None:
        super().__init__(**common)
        self.vbar = vbar


class PrintedValue(Symbol):
    """A value printed in a column (charts.valuecol)."""

    __slots__ = ("value_column", "x_text", "x_value")
    _OWN: ClassVar[tuple[str, ...]] = __slots__

    x_value: float | None   # its x as written
    x_text: str             # that value's text
    value_column: bool      # a point of a printed value column

    def __init__(self, *, x_value: float | None = None, x_text: str = "", value_column: bool = False, **common: Unpack[MarkArgs]) -> None:
        super().__init__(**common)
        self.x_value, self.x_text, self.value_column = x_value, x_text, value_column


VARIANTS: tuple[type[Symbol], ...] = (Symbol, Bar, Tile, AreaPoint, ErrorBar, PrintedValue)
