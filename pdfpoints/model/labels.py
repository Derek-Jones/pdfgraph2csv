"""The records of words: a read text (Text) and an unread outlined word
(Blob), either one a label (Label); the labels of ticks (NumberLabel,
NameLabel) and the ticks themselves (ScaleTicks, NameTicks); the helpers
that read a field one kind lacks (text_of, label_box, ...).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import (
    TYPE_CHECKING,
    Any,
    ClassVar,
    Generic,
    TypedDict,
    TypeVar,
    Union,
    overload,
)

from ..typing_compat import Required, Self, TypeIs, Unpack
from .basic import (
    RGB,
    Box,
    Clip,
    DrawStep,
    Extent,
    Point,
    Shape,
    Side,
    Size,
)


def text_of(t: Label) -> str:
    """A label's words: "" for an unread word (a Blob, which has none)."""
    return t.text or ""


class LabelRecord:
    """What Text and Blob share: objects of slots, not dicts (organisation
    item 4, 2026-12-20: reading a field is an attribute, mypy reports a
    misspelt one, and a copy with changes is `replace`).  A field not
    given is unset (absent, as a dict's key was): reading one raises
    AttributeError, and `get`, `in` and `record` treat it as missing, as
    they do a field holding None.  Equal labels are labels of equal fields,
    as equal dicts were (`o in words` compares so); like dicts, they are
    not hashable (id() keys them).  (Read as a dict too - t["bbox"],
    t.get("value"), "text" in t, {**t} - for code that holds a label
    without knowing it, as a Path is: slower, and not visible to mypy,
    which reports every such use so that it is written as an attribute.)"""

    __slots__ = ()
    _FIELDS: ClassVar[tuple[str, ...]] = ()

    def record(self) -> dict[str, Any]:
        """Its fields as the dict it used to be: unset ones and those
        holding None left out (the record checks)."""
        out = {}
        for k in self._FIELDS:
            v = getattr(self, k, None)
            if v is not None:
                out[k] = v
        return out

    def _changed(self, changes: Mapping[str, Any]) -> Self:
        """A copy with some fields changed."""
        out = type(self).__new__(type(self))
        for k in self._FIELDS:
            if k in changes:
                setattr(out, k, changes[k])
            elif hasattr(self, k):
                setattr(out, k, getattr(self, k))
        return out

    def __eq__(self, other: object) -> bool:
        if type(other) is not type(self):
            return NotImplemented
        if self is other:
            return True
        # (field by field, to the first that differs: `t in row` built both
        # records whole, half a million times on ArianeWuerbach-Phd-219)
        return all(getattr(self, k, None) == getattr(other, k, None) for k in self._FIELDS)

    __hash__ = None  # type: ignore[assignment]   # (as a dict: not hashable)

    def __repr__(self) -> str:
        return f"{type(self).__name__}({self.record()!r})"

    if not TYPE_CHECKING:
        # (dict-style reading, for holders that do not know they hold a
        # label; mypy does not see these, so typed code uses attributes)
        def __getitem__(self, k):
            try:
                return getattr(self, k)
            except AttributeError:
                raise KeyError(k) from None

        def get(self, k, default=None):
            v = getattr(self, k, None) if k in self._FIELDS else None
            return default if v is None else v

        def __setitem__(self, k, v):
            setattr(self, k, v)

        def __contains__(self, k):
            return k in self._FIELDS and getattr(self, k, None) is not None

        def keys(self):
            return list(self.record())


class TextChanges(TypedDict, total=False):
    """What Text.replace and text_copy may be given: a text's fields, each
    with its type, so that mypy reads the changes too (tests/check_rules.py
    holds the two lists alike)."""
    text: str
    idx: DrawStep
    p0: Point
    p1: Point
    size: Size
    value: float | None
    bbox: Box
    center: Point
    rotated: bool
    angle: float
    up: Point | None
    font: str | None
    rgb: RGB | None
    clip: Clip | None
    form_box: Box | None
    glyphs: list[tuple[str, Point, Point]] | None
    date: bool | None
    pair: float | None
    outlined: bool | None
    apart: bool | None
    month: int | None
    parts: list[Text] | None
    pieces: list[Text] | None
    group_name: tuple[str, str] | None
    close: tuple[str, ...] | None
    first_read: str | None
    _sub: bool | None
    _minus_x0: float | None


class Text(LabelRecord):
    """A text item: a run of glyphs set together (interpreter.py), merged
    into words and labels (normalise.words.merge_texts), or read from
    outlines (normalise/outlined_text).  A word drawn as outlines that could not be read
    is a Blob, not a Text."""

    __slots__ = ("_minus_x0", "_sub", "angle", "apart", "bbox", "center", "clip", "close", "date", "first_read", "font", "form_box",
                 "glyphs", "group_name", "idx", "month", "outlined", "p0", "p1", "pair", "parts", "pieces",
                 "rgb", "rotated", "size", "text", "up", "value")
    _FIELDS: ClassVar[tuple[str, ...]] = __slots__

    text: str               # its characters
    idx: DrawStep           # drawing step
    p0: Point               # baseline start and end, page coordinates
    p1: Point
    size: Size              # font size in page points, always above 0 (text of no height is not read: no "or 1.0")
    value: float | None     # its number (parse.parse_number), or None
    bbox: Box               # (x0, y0, x1, y1), from merge_texts on (unset before)
    center: Point           # middle of bbox (likewise)
    rotated: bool           # not upright
    angle: float            # baseline angle, degrees
    up: Point | None        # the text's up direction, one font size long
    font: str | None        # base font name
    rgb: RGB | None
    clip: Clip | None
    form_box: Box | None
    glyphs: list[tuple[str, Point, Point]] | None  # [(char, start, end)] along the baseline (occlusion.py)
    date: bool | None       # the value was read as a date (decimal year)
    pair: float | None      # the number in brackets after the value: "50% (71)" (parse.parse_pair)
    outlined: bool | None   # read from glyph outlines
    apart: bool | None      # a number set apart from the one before it in its TJ (interpreter.py): not merged
    month: int | None       # a month name's number, 1 to 12, on the copy read as a number (axes)
    parts: list[Text] | None    # the words of a name set over several lines (axes.brackets)
    pieces: list[Text] | None   # a tick label read from a word or fragments of texts: those texts (axes.tick_reading)
    group_name: tuple[str, str] | None  # a label of two rows: (its group's name, its own) (axes.categories)
    close: tuple[str, ...] | None  # the number as read from outlines, then others its shapes are as good as (outlined_text.close)
    first_read: str | None  # what it was read as before the labels beside it told its number (scales.expected_readings)
    _sub: bool | None       # while joining subscripts: a word ending with one (normalise.words.join_subscripts)
    _minus_x0: float | None  # while joining minus signs: where the sign began (normalise.drawn_numbers)
    # (a Blob's own fields, read through a Label: none on a text)
    centres: ClassVar[None] = None
    glyph: ClassVar[None] = None
    unread: ClassVar[None] = None

    def __init__(self, *, text: str, idx: int, p0: Point, p1: Point, size: Size, value: float | None = None,
                 bbox: Box | None = None, center: Point | None = None, rotated: bool = False,
                 angle: float = 0.0, up: Point | None = None, font: str | None = None,
                 rgb: RGB | None = None, clip: Clip | None = None, form_box: Box | None = None,
                 glyphs: list[tuple[str, Point, Point]] | None = None, date: bool | None = None,
                 pair: float | None = None, outlined: bool | None = None, apart: bool | None = None,
                 month: int | None = None, parts: list[Text] | None = None, pieces: list[Text] | None = None,
                 group_name: tuple[str, str] | None = None,
                 close: tuple[str, ...] | None = None, first_read: str | None = None, _sub: bool | None = None,
                 _minus_x0: float | None = None) -> None:
        self.text, self.idx, self.p0, self.p1, self.size, self.value = text, idx, p0, p1, size, value
        # (fields set later in a text's life, or always given: left unset
        # when not given, as a dict left out their keys)
        if bbox is not None:
            self.bbox = bbox
        if center is not None:
            self.center = center
        self.up, self.glyphs = up, glyphs
        self.rotated, self.angle = rotated, angle
        self.font, self.rgb, self.clip, self.form_box = font, rgb, clip, form_box
        self.date, self.pair, self.outlined, self.apart = date, pair, outlined, apart
        self.month, self.parts, self.pieces, self.group_name = month, parts, pieces, group_name
        self.close, self.first_read = close, first_read
        self._sub, self._minus_x0 = _sub, _minus_x0

    def replace(self, **changes: Unpack[TextChanges]) -> Text:
        """A copy with some fields changed (the text itself left as it is)."""
        return self._changed(changes)

    def copy(self) -> Text:
        return self.replace()


class BlobChanges(TypedDict, total=False):
    """What Blob.replace may be given: an unread word's own fields."""
    idx: DrawStep
    p0: Point
    p1: Point
    size: Size
    bbox: Box
    center: Point
    rotated: bool
    angle: float
    value: None
    centres: list[Point] | None
    glyph: bool | None
    unread: bool | None


class Blob(LabelRecord):
    """A word drawn as filled outlines that could not be read
    (outlined_text.blobs), or the marks under a tick that stand for an
    unread category name (axes.build): its place and size, no text.  Used
    as a label where any label will do: category axes number them
    ("#1", "#2", ...), legends name series by them."""

    __slots__ = ("angle", "bbox", "center", "centres", "glyph", "idx", "p0", "p1", "rotated", "size", "unread",
                 "value")
    _FIELDS: ClassVar[tuple[str, ...]] = __slots__

    idx: DrawStep           # drawing step (-1: marks under a tick)
    p0: Point               # its foot, left and right, page coordinates
    p1: Point
    size: Size              # its height as a font size, always above 0 (blob_items: no "or 1.0")
    bbox: Box
    center: Point
    rotated: bool           # (always: an unread word has no reading direction)
    angle: float
    value: None             # (no number: read as a Text's value)
    centres: list[Point] | None  # its glyphs' middles
    glyph: bool | None      # one glyph of a slanted or merged word
    unread: bool | None     # marks under a tick (axes.build)
    # (a Text's own fields, read through a Label: none on an unread word)
    text: ClassVar[None] = None
    up: ClassVar[None] = None
    font: ClassVar[None] = None
    rgb: ClassVar[None] = None
    clip: ClassVar[None] = None
    form_box: ClassVar[None] = None
    glyphs: ClassVar[None] = None
    date: ClassVar[None] = None
    pair: ClassVar[None] = None
    outlined: ClassVar[None] = None
    apart: ClassVar[None] = None
    month: ClassVar[None] = None
    parts: ClassVar[None] = None
    pieces: ClassVar[None] = None
    group_name: ClassVar[None] = None

    def __init__(self, *, idx: int, p0: Point, p1: Point, size: Size, bbox: Box, center: Point,
                 rotated: bool, angle: float, value: None = None, centres: list[Point] | None = None,
                 glyph: bool | None = None, unread: bool | None = None) -> None:
        self.idx, self.p0, self.p1, self.size, self.bbox, self.center = idx, p0, p1, size, bbox, center
        self.rotated, self.angle, self.value = rotated, angle, value
        self.centres, self.glyph, self.unread = centres, glyph, unread

    def replace(self, **changes: Unpack[BlobChanges]) -> Blob:
        """A copy with some fields changed (the blob itself left as it is):
        only a blob's own (given words, an unread word becomes a text:
        text_copy)."""
        if not set(changes) <= set(Blob.__slots__):
            raise TypeError(f"no field of an unread word: {sorted(set(changes) - set(Blob.__slots__))}")
        return self._changed(changes)

    def copy(self) -> Blob:
        return self.replace()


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


_Pairs = TypeVar("_Pairs", bound="LabelPairs[Any]")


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

    def moved(self: _Pairs, dx: float) -> _Pairs:  # noqa: PYI019  (typing.Self needs Python 3.11; no typing_extensions at run time)
        """The same ticks `dx` along, of the same kind, with the same
        angles, label items and step between (an axis moved to a twin
        frame: graphs.sharing.frame_twins, whose plain list of moved ticks
        typeguard refused on BayesianModelsCog_ReverseEngMind page 114)."""
        out = type(self)([(u + dx, v) for u, v in self], self.angles, self.items)
        out.between = self.between
        return out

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
        angles = [tx.angle for _, tx in labelled]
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
    return t.rgb


def pieces_of(t: Label) -> list[Text]:
    """The texts a tick label was read from when it is a word or fragments
    of them (axes.tick_reading), [] for any other label."""
    return t.pieces or []


def centres_of(t: Label) -> list[Point]:
    """The glyph middles of an unread word (a Blob), [] for a Text."""
    return t.centres or []


def up_of(t: Text) -> Point:
    """Text t's up direction, for the steps that need it (every text read
    from the drawing has one): a KeyError without, as reading a missing
    key was."""
    if t.up is None:
        raise KeyError("up")
    return t.up


def glyphs_of(t: Text) -> list[tuple[str, Point, Point]]:
    """Text t's glyphs, for the steps that need them (every text read from
    the drawing has them): a KeyError without, as reading a missing key
    was."""
    if t.glyphs is None:
        raise KeyError("glyphs")
    return t.glyphs


def has_box(t: Label) -> bool:
    """Has label `t` its box yet (a text has from merge_texts on)?"""
    return hasattr(t, "bbox")


def label_box(t: Label) -> Box | None:
    """Label `t`'s box, None before it has one."""
    return t.bbox if hasattr(t, "bbox") else None


def has_centre(t: Label) -> bool:
    """Has label `t` its middle yet (set with its box)?"""
    return hasattr(t, "center")


def label_centre(t: Label) -> Point | None:
    """Label `t`'s middle, None before it has one."""
    return t.center if hasattr(t, "center") else None


def number_of(t: Text) -> float:
    """The number of a text known to hold one (its value read).  Checked:
    a text without one fails here, by its words, not later as a None used
    as a number (where a cast to float stood, 2026-12-20)."""
    v = t.value
    if v is None:
        raise ValueError(f"no number read from {t.text!r}")
    return v


def is_text(t: Label) -> TypeIs[Text]:
    """Is label `t` read text (a Text), not an unread word (a Blob)?"""
    return isinstance(t, Text)


def text_copy(t: Label, **changes: Unpack[TextChanges]) -> Text:
    """A copy of label `t` with some fields changed (its value read, its
    words or box changed, ...): a text.  An unread word (a Blob) becomes
    one only by being given words, its place and size kept; without them
    it is no text, and fails here.  (Where a cast of a merged dict to Text
    stood, 2026-12-20: seven of eleven copied a Label.)"""
    if isinstance(t, Text):
        return t.replace(**changes)
    words = changes.get("text")
    if not isinstance(words, str):
        raise TypeError("an unread word copied as a text without words")
    made = Text(text=words, idx=t.idx, p0=t.p0, p1=t.p1, size=t.size, bbox=t.bbox, center=t.center,
                rotated=t.rotated, angle=t.angle)
    return made.replace(**changes)

class TickGroup(TypedDict, total=False):
    """A group of tick marks (or grid lines, or labels standing in for
    ticks) from which an axis is made (axes.ticks.tick_groups,
    axes.group_tools.label_tick_group): the strokes' extent across the axis
    line and their places along it."""
    lo: Required[float]     # the strokes' extent across the line
    hi: Required[float]
    pos: Required[list[float]]  # their places along the line, increasing
    len: Required[Extent]   # hi - lo (notional for label ticks)
    span: Extent            # pos[-1] - pos[0]
    grid: Required[bool]    # long strokes: grid lines standing in for ticks
    implicit: bool          # no axis line: the grid's own end is the line
    extended: bool          # the line need not reach past the end ticks
    frame_ends: bool        # the frame's ends count as ticks
    label_ticks: bool       # label centres stand in for the ticks
    label_pairs: list[tuple[float, Label]]  # the labels already known, by place
    label_side: Side        # names on this side of the line only (-1, +1)
    two_known: bool         # two known labels make a category axis
    small_multiple: bool    # a facet cell's axis: may be short
    flush_left: tuple[float, float]  # labels set flush left in a column: (their left edge, the column's gap) (axes.categories)





# a confidence band's points (charts.areas): no legend keys, data labels
# or end names of their own
BAND_SHAPES: tuple[Shape, ...] = ("band-upper", "band-lower")
