"""The records of axes: the maps from page position to value (LinearMap,
LogMap, NominalMap, PiecewiseMap, FuncMap), an axis of numbers or of
categories (ScaleAxis, CategoryAxis; AnyAxis at run time), and the
functions that make, copy and tell apart axes.
"""

from __future__ import annotations

from typing import (
    TYPE_CHECKING,
    Any,
    Literal,
    NoReturn,
    TypedDict,
    Union,
    cast,
    overload,
)

from ..typing_compat import Required, TypeIs, Unpack
from .basic import (
    CHECKING,
    RGB,
    Count,
    Extent,
    Orient,
    Side,
    Turn,
)
from .labels import (
    NameLabel,
    NameTicks,
    NumberLabel,
    ScaleTicks,
    Text,
    Ticks,
)


class _ScaleFit(TypedDict, total=False):
    """What every axis map holds: value = a * position + b (log: log10 of
    the value), fitted to n labels with the largest residual `resid`; the
    labels' value range."""
    a: Required[float]
    b: Required[float]
    n: Required[Count]
    resid: Required[Extent]
    range: Required[Extent]
    prefix_steps: bool      # labels stepped by a prefix (scales)
    between: tuple[float, float]  # ticks part categories, labels between them: (the values' step, the first's value) (axes.build)


class LinearMap(_ScaleFit, total=False):
    kind: Required[Literal["linear"]]
    days: tuple[float, float]   # a date axis drawn in days: day number = a * position + b (axes.checks.date_days)
    months: list[tuple[float, float]]  # month names alone, no year: (position, month) at each tick, read between them (axes.date_scales.month_pieces)


class LogMap(_ScaleFit, total=False):
    kind: Required[Literal["log"]]
    one_label: bool         # one label and minor ticks (axes.logs)
    zero_at: float          # where a label 0 stands, before the decades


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
    evened: bool            # numbers that fit no scale, evened out between the ticks (scales.between_ticks)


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


# (Union, not "|": evaluated as the module loads, which Python 3.9 cannot do
# for records)
MapKind = Literal["linear", "log", "nominal", "piecewise", "func"]     # AxisMap's kinds
ScaleMap = Union[LinearMap, LogMap, PiecewiseMap, FuncMap]    # (a number at every position)
FittedMap = Union[LinearMap, LogMap, FuncMap]                 # (one formula: scales.fit_axis)
AxisMap = Union[LinearMap, LogMap, NominalMap, PiecewiseMap, FuncMap]


class _BareExtras(TypedDict, total=False):
    """The keys a row of ticks may have."""
    read_as: str            # its numbers all read alike, one character over and over: that character (axes.build)


class BareAxis(_BareExtras):
    """Ticks without labels that may lend a scale (page.axis_facts.bare_axes): a
    run of an axis past a panel border, or an axis sharing another's
    labels."""
    orient: Orient
    pos: float
    lo: float
    hi: float
    tick_pos: list[float]
    tick_len: Extent


class _AxisExtras(TypedDict, total=False):
    """The keys an axis of either kind may have."""
    brackets: bool          # a category axis made of brackets (axes.brackets)
    legend_names: bool      # a category x axis named by a legend (axes.legend_categories)
    zero_bars: list[tuple[float, RGB]]  # places of its bars of no height, not drawn, and their colours (axes.legend_categories)
    inside_names: bool      # a category x axis named inside its frame (axes.inside_names)
    tick_unc: Extent        # uncertainty of the tick positions
    scale_unc: Extent       # how far off (page points) its producer's tick marks leave a value read (producers.tick_figures)
    label_shift: float      # its labels' distance from their numbers' places, taken off its scale (producers.tick_figures)
    inside: Side            # the ticks point into the plot: the side it lies on
    label_ticks: bool       # ticks found from the labels alone
    low_labels: bool        # labels set below the plot for an axis on a zero line
    bars_foot: bool         # no line: it stands at the feet of the bars named under it (axes.ticks._bars_line)
    between: Text           # its description, written between its first and last labels (axes.end_dates)
    label_angle: Turn | None  # the labels' angle, degrees
    from_labels: bool       # placed by its labels
    multiplier: float       # a "x 10^3" written by the axis
    offset: float           # an offset written by the axis, added to its values (matplotlib's "+1e6")
    exp_labels: bool        # its labels are in exponent form: values written so (output.rows.exponent_labels)
    number_categories: bool # categories named by numbers
    shared: bool            # the scale of a labelled axis beside it in a row of panels (graphs.sharing)
    made_by: str            # the axis detectors that made and reworked it, in order ("ticks > panels")
    unread: bool            # its labels could not be read: every value unknown, written NA (graphs.unread)


class _AxisBase(_AxisExtras):
    """The keys every axis has, whatever its kind (Axis)."""
    orient: Required[Orient]   # "x" (ticks along x) or "y"
    pos: Required[float]    # position of the axis line across
    lo: Required[float]     # extent along
    hi: Required[float]
    has_line: Required[bool]  # an axis line runs along the ticks
    tick_pos: Required[list[float]]  # its tick marks' places along it ([]: none drawn, placed by its labels)
    tick_len: Required[Extent]  # their length (0: none drawn)


class AnyAxis(_AxisBase, total=False):
    """An axis: tick marks, their labels and the map from page position to
    value (the axes package).  The record as it is at run time, declaring
    every key (the record checks, typeguard); mypy sees an axis as one of
    its two kinds (Axis below)."""
    ticks: Required[Ticks]  # tick positions along, with their numbers or names
    map: Required[AxisMap]  # page position -> value
    labels: Required[list[NumberLabel] | list[NameLabel]]  # [((tick position, its value or name), its label)]


if TYPE_CHECKING:
    class ScaleAxis(_AxisBase, total=False):
        """An axis of numbers: a scale (linear, log, piecewise or another
        function) and ticks with numbers."""
        ticks: Required[ScaleTicks]
        map: Required[ScaleMap]
        labels: Required[list[NumberLabel]]

    class CategoryAxis(_AxisBase, total=False):
        """An axis of categories: a nominal map and ticks with names."""
        ticks: Required[NameTicks]
        map: Required[NominalMap]
        labels: Required[list[NameLabel]]

    # an axis is one kind or the other: its map and its ticks agree
    Axis = Union[ScaleAxis, CategoryAxis]
else:
    ScaleAxis = CategoryAxis = Axis = AnyAxis

class AxisMoves(_AxisExtras, total=False):
    """What a copy of an axis of either kind may be given (axis_copy)."""
    orient: Orient
    pos: float
    lo: float
    hi: float
    has_line: bool
    tick_pos: list[float]
    tick_len: Extent


class ScaleChanges(AxisMoves, total=False):
    """What a copy of an axis of numbers may be given."""
    ticks: ScaleTicks
    map: ScaleMap
    labels: list[NumberLabel]


class CategoryChanges(AxisMoves, total=False):
    """What a copy of an axis of categories may be given."""
    ticks: NameTicks
    map: NominalMap
    labels: list[NameLabel]


class AxisChanges(AxisMoves, total=False):
    """What a copy of an axis of a kind not known may be given: its labels
    left out, not other ones (those are of its kind)."""
    labels: list[NoReturn]


@overload
def axis_copy(a: ScaleAxis, **changes: Unpack[ScaleChanges]) -> ScaleAxis: ...
@overload
def axis_copy(a: CategoryAxis, **changes: Unpack[CategoryChanges]) -> CategoryAxis: ...
@overload
def axis_copy(a: Axis, **changes: Unpack[AxisChanges]) -> Axis: ...


def axis_copy(a: Axis, **changes: Any) -> Axis:
    """A copy of axis `a` with some keys changed (moved, its labels left
    out, marked shared ...): an axis of the same kind (of the other:
    axis_of_numbers, axis_of_names)."""
    return cast("Axis", {**a, **changes})


def axis_of_numbers(a: Axis, ticks: ScaleTicks, fit: ScaleMap, labels: list[NumberLabel],
                    **moved: Unpack[AxisMoves]) -> ScaleAxis:
    """A copy of axis `a`, of either kind, as an axis of numbers."""
    return cast("ScaleAxis", {**a, "ticks": ticks, "map": fit, "labels": labels, **moved})


def axis_of_names(a: Axis, ticks: NameTicks, names: NominalMap, labels: list[NameLabel],
                  **moved: Unpack[AxisMoves]) -> CategoryAxis:
    """A copy of axis `a`, of either kind, as an axis of categories."""
    return cast("CategoryAxis", {**a, "ticks": ticks, "map": names, "labels": labels, **moved})


def new_axis(record: AnyAxis) -> Axis:
    """An axis record as built from a map and ticks of either kind: its
    kind follows its map (a nominal map and names, or a scale and numbers,
    in its ticks and its labels; checked with PDFPOINTS_CHECK_MODEL only)."""
    if CHECKING:
        m = record.get("map")
        if (m["kind"] == "nominal") != isinstance(record["ticks"], NameTicks) and record["ticks"]:
            raise TypeError(f"axis of a {m['kind']} map with {type(record['ticks']).__name__}")
        if any(isinstance(v, str) != (m["kind"] == "nominal")
                                 for (_t, v), _tx in record.get("labels") or ()):
            raise TypeError(f"axis of a {m['kind']} map with labels of the other kind")
    return cast("Axis", record)


def as_scale(a: Axis) -> ScaleAxis | None:
    """Axis `a` if it is an axis of numbers (ticks with numbers, a map that
    is not nominal), else None."""
    # (the map first: a category axis without labels has empty ScaleTicks)
    m = a.get("map")
    if m["kind"] == "nominal":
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
