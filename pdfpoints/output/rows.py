"""Output rows: each reported symbol mapped through its graph's axes (or,
for a graph with two scales, through the one its series uses), with the
significant digits its coordinates justify and, with --errbars, the ends of
its error bars."""

from __future__ import annotations

import collections
import math
import re
from decimal import Decimal
from typing import TYPE_CHECKING, Callable, Literal, NamedTuple

from ..charts import BOX_SHAPES
from ..charts.eligible import legend_looks, reportable
from ..charts.finance import PRICE_SHAPES
from ..colours import color_name
from ..context import SETTINGS
from ..graphs import graph_locator
from ..graphs.twin_axes import both_x_scales, placed_key, twin_view
from ..marks.line_styles import SOLID, styles_of
from ..marks.symbols import LINE_SHAPES
from ..model import (
    RGB,
    Axis,
    Drawn,
    GraphOut,
    Legend,
    LinearMap,
    Orient,
    Shape,
    Symbol,
    is_nominal,
    resolve_named_tuple,
)
from ..producers import resolution
from ..producers.recorded import tool_accuracy
from ..scales import (
    axis_reading,
    category_slot_number,
    value_at,
    value_digits,
)
from .box_slots import name_box_slots
from .row_record import Row, RowExtras, panel_key, symbol_size
from .row_values import (
    XOrder,
    category_pair,
    error_bar_values,
    exponent_labels,
    label_tick_ranges,
    marker_offset,
    numeric_category_value,
    pair_value,
    point_extras,
    range_category,
    ridge_height,
    unsure_pair,
    x_order,
)

if TYPE_CHECKING:
    from ..charts.errbars import ErrorBars
    from ..naming.legend.namer import SeriesNamer
    from ..options import Options
    from ..page import Page


class _RowsState:
    """What make_rows keeps across one page's symbols (its steps' memory):
    the rows and their sort keys, the legend keys written, the producer
    accuracies worked out, the numeric-category estimates, and the moves
    of touching boxes made once the rows are sorted."""

    __slots__ = ("accuracies", "dense", "estimates", "keyed", "keys_seen", "locate", "moves", "orders",
                 "rows", "stands_between", "styles", "tile_span", "touching", "unturn")

    def __init__(self, graphs: list[GraphOut], symbols: list[Symbol], legend: Legend, page: Page) -> None:
        self.rows: list[Row] = []
        self.orders: list[XOrder] = []              # each row's sort key along x
        self.keys_seen: set[tuple[str, bool, RGB | None, float, float]] = set()
        # (id of graph, res, scale, kind) -> producers.resolution
        self.accuracies: dict[tuple[int, float | None, float, str], float | None] = {}
        self.keyed = legend_looks(legend)
        self.tile_span: float | None = None         # (the span of the tiles' values: _printed_value)
        self.unturn = page.unturn if page.turn else None     # (a page read turned: back to PDF points)
        self.locate = graph_locator(graphs, page=page)
        # (numeric categories, by id(graph): whether a point stands between
        # categories, and each point's x estimated between labels with its
        # digits)
        self.stands_between: dict[int, bool] = {}
        self.estimates: dict[int, list[tuple[Row, float, int]]] = {}
        self.dense: dict[int, bool] = {}            # graph -> bars in many places (_dense_bars)
        # boxes dodged side by side, touching: the place each stands for, as
        # (page axis, coordinate), by id of its points (_touching_boxes)
        self.touching = _touching_boxes(symbols, legend, self.locate)
        self.styles = styles_of(page.drawn.paths, {s.idx for s in symbols if s.shape == "line"})
        self.moves: list[tuple[Row, Literal["x_num", "y_num"], float]] = []  # (row, its column, the value it is written with)


class _Reading(NamedTuple):
    """A symbol's place read on its graph's axes: page positions along the
    data axes, each value a number or a category (held apart until
    written), and the estimate of a number between numeric categories."""
    xc: float
    yc: float
    x_num: float | None
    x_cat: str | None
    y_num: float | None
    y_cat: str | None
    est: tuple[float, float, float] | None


def make_rows(pno: int, graphs: list[GraphOut], symbols: list[Symbol], legend: Legend, namer: SeriesNamer, opts: Options, bars: dict[int, ErrorBars] | None = None, drawn: dict[int, Drawn] | None = None, *, page: Page) -> list[Row]:
    """One output row per reported symbol (with the ends of its error bars,
    `bars` from find_error_bars, when --errbars is given), graph by graph
    and, within a graph, in increasing order of x.  `drawn`: the Drawn of
    the path of each drawing step, for a symbol's resolution and scale when
    it has none of its own.

    The steps, for each symbol: _reported (is it written?), _symbol_names
    (colour and symbol), the series and the scale it is read on, _read_axes
    (its values), _strips (facet and panel names), _digits_step (the
    producer's accuracy), _optional_columns, the row, then _span_columns,
    _printed_columns, _twin_columns and _strip_columns; then the rows sorted
    (_sorted_rows)."""
    st = _RowsState(graphs, symbols, legend, page)
    panels: dict[tuple[float, ...], tuple[float, ...]] = {}
    for si, s in enumerate(symbols):
        is_key = s in legend
        found = _reported(st, graphs, s, is_key, opts, page)
        if found is None:
            continue
        d, g = found
        name, hexs, sym_name = _symbol_names(s)
        # (a printed value column's series, or a line's named by the word
        # beside its end point: stages.naming._drop_joined_keys)
        series = s.series_name if s.x_value is not None or s.series_name \
            else namer.name(s, g)
        both = both_x_scales(g)
        # (a series whose scale is not known, in a graph with a scale on
        # each side: read on both, written "left,right" - 2605.01575v1-024)
        unsure = "" if both else unsure_pair(g, placed_key(g, series, s))
        # (a graph with a scale on each side: the view with the series' own)
        g, side = twin_view(g, placed_key(g, series, s), s) if "twin" in g and not both and not unsure else (g, "")
        # (the producer's measured offset of this kind of marker from its
        # point, taken off: a copy, the symbol itself left as found)
        seen = s
        if (off := marker_offset(s, g, page)) is not None:
            s = s.copy()
            s.cx, s.cy = s.cx - off[0], s.cy - off[1]
        rd = _read_axes(st, s, g, symbols, is_key)
        xc, yc, x_num, x_cat, y_num, y_cat, est = rd
        strip_x, strip_y, top_group = _strips(g)
        # (a category of two rows of labels: the outer one its group's
        # name - axes.categories.grouped_category_ticks_axis)
        group = s.x_group
        if x_cat is not None and (mx0 := g["x"]["map"])["kind"] == "nominal" and \
                (grp2 := mx0.get("groups", {}).get(x_cat)) is not None:
            group, x_cat = grp2
        if s.shape == "bar" and g["x"].get("legend_names") and not g["rot"] and x_cat is not None:
            # (bars named by the legend under their own chart: the name of
            # their category is their series, whatever key of their colour
            # the legend search found nearer - 2408.10327v1-008's charts
            # side by side share their colours)
            series = x_cat
        if x_cat is None and x_num is None:
            x_num = math.nan                      # (no reading: not a number)
        if y_cat is None and y_num is None:
            y_num = math.nan
        res, step = _digits_step(st, s, g, drawn)
        d_res, d_least, d_guard = (step, 1, 0) if step else (res, 6, 1)
        for ob in page.observers:
            ob.emitted(seen, is_key)
        mx, my = g["x"]["map"], g["y"]["map"]
        px, py = st.unturn((s.cx, s.cy)) if st.unturn else (s.cx, s.cy)
        row = Row(
            pno, g["no"], sym_name, x_num if x_cat is None else None, x_cat,
            y_num if y_cat is None else None, y_cat,
            # significant digits the PDF's coordinates justify (at least 6)
            value_digits(mx, x_num, _scale_step(g["x"], d_res, step), d_least, guard=d_guard) if x_cat is None else d_least,
            value_digits(my, y_num, _scale_step(g["y"], d_res, step), d_least, guard=d_guard) if y_cat is None else d_least,
            name, hexs, series,
            (g["rot"] + page.turn + 180) % 360 - 180 if page.turn else g["rot"],
            symbol_size(s), 1 if is_key else 0, px, py, extra=_optional_columns(s, side, group, is_key))
        how = st.styles.get(s.idx, SOLID)
        if s.shape == "line":
            row.more["line_style"] = s.line_style or how.name
        if s.direction:
            row.more["direction"] = s.direction
        if (parts := g.get("legend_parts")) is not None and (own := parts.of.get(s.series_name or series)) is not None:
            row.more["part_1"], row.more["part_2"] = own
        if (tb := st.touching.get(id(seen))) is not None:
            # (the data axis along that page axis: swapped in a turned graph)
            data_x = (tb[0] == "x") != bool(g["rot"])
            if data_x and x_num is not None and (at := value_at(mx, tb[1])) is not None:
                st.moves.append((row, "x_num", at))
            elif not data_x and y_num is not None and (at := value_at(my, tb[1])) is not None:
                st.moves.append((row, "y_num", at))
        if est is not None and x_cat is not None and s.slot is None and s.x_value is None \
                and not g.get("facet"):
            st.stands_between[id(g)] = st.stands_between.get(id(g), False) or est[2] > _BETWEEN_FRAC
            st.estimates.setdefault(id(g), []).append((row, est[0], value_digits(
                LinearMap(kind="linear", a=est[1], b=0.0, n=0, resid=0.0, range=0.0), est[0], d_res, d_least, guard=d_guard)))
        st.rows.append(row)
        st.orders.append(_order_key(s, g, xc, x_num, x_cat))
        # (an axis labelled in exponent form, "10^154" or "2e5": its values
        # written so too - the user asked for this; cli.cell)
        if exponent_labels(g["x"]):
            row.more["x_exp"] = True
        if exponent_labels(g["y"]):
            row.more["y_exp"] = True
        _span_columns(row, s, g, x_num, y_num)
        _printed_columns(st, row, s, g, symbols, xc, yc, is_key)
        _twin_columns(row, g, xc, yc, x_num, y_num, both, unsure, (d_res, d_least, d_guard))
        _strip_columns(row, s, g, strip_x, strip_y, top_group)
        if opts.errbars and (ends := (bars or {}).get(si)) is not None:
            row.more.update(error_bar_values(g, x_num if x_cat is None else None, y_num if y_cat is None else None, ends))
        if SETTINGS.json:
            # (--json: the fields only the JSON output writes, kept apart
            # from the CSV's columns: output/jsonout.py)
            row.json = point_extras(s, g, xc, yc, res, d, is_key, step)
            if s.shape == "line" and how.width > 0:
                row.json["line_width"] = how.width
                if how.dash:
                    row.json["dash"] = " ".join(f"{d:.4g}" for d in how.dash)
            if s.label_at is not None:
                row.json["label_x"], row.json["label_y"] = st.unturn(s.label_at) if st.unturn else s.label_at
            key = panel_key(g["rect"])
            row.json["panel"] = panels.setdefault(key, key)     # (one tuple for all its rows)
    _feet_at_zero(st.rows)
    _drop_solid_styles(st.rows)
    return _sorted_rows(st, graphs)


_FEET_ZERO_FRAC = 0.01   # stacks' common foot within 1% of the longest reach from 0 (2311.12139-014: 0.002 and 0.009)
_FEET_ZERO_MIN = 5       # five stacks or more on it (18 and 16)


def _feet_at_zero(rows: list[Row]) -> None:
    """Floating stacks of level bars that all start at one place next to 0
    start at 0: 2311.12139-014, its labels -80 ... 0 set 0.25 pt off the
    bars' line, 18 stacks ending at 0.15 (0 drawn 0.2 off beside it)."""
    by_graph: dict[int, list[Row]] = {}
    for r in rows:
        if r.x_base is not None and r.x_num is not None:
            by_graph.setdefault(r.graph, []).append(r)
    for rs in by_graph.values():
        ends = collections.Counter(v for r in rs for v in (r.x_base, r.x_num) if v is not None)
        reach = max(abs(v) for v in ends)
        near = [v for v, n in ends.items() if n >= _FEET_ZERO_MIN and 0 < abs(v) <= _FEET_ZERO_FRAC * reach]
        if len(near) != 1 or not (all(v <= near[0] for v in ends) or all(v >= near[0] for v in ends)):
            continue
        for r in rs:
            if r.x_base == near[0]:
                r.x_base = 0.0
            if r.x_num == near[0]:
                r.x_num = 0.0


def _reported(st: _RowsState, graphs: list[GraphOut], s: Symbol, is_key: bool, opts: Options,
              page: Page) -> tuple[float, GraphOut] | None:
    """(its distance from its graph, the graph) of a symbol written as a
    row, else None.  Each test drops a shape that is no data point of a
    graph found.  Legend keys are kept (flagged legend_key=1) unless
    --exclude-legend: the user asked for them to be reported; a key drawn
    twice is written once."""
    if s.shape == "rectangle" and not is_key and not s.marker:
        return None                       # oblong boxes count only as legend keys (or as a set
                                          # of markers: filters.dashes.add_dash_markers)
    if is_key and s.shape in BOX_SHAPES:
        return None                       # a box-plot legend key read as a little box plot
                                          # (Seongmin-PhD-044): its rectangle is the key
    d, g = st.locate(s)
    if is_key and s.key_of is not None:
        # (its figure's graph, not the next figure's: naming.legend.homes)
        g = next((q for q in graphs if q["no"] == s.key_of), g)
    if not reportable(graphs, s, g, d, opts, is_key, st.keyed, page=page):
        return None
    if (opts.inside_only and d > 1e-6) or (opts.exclude_legend and is_key):
        return None
    if is_key:
        # one key drawn by several layers (ggplot2 draws each point
        # layer's glyph in the key box) is one key
        k = (s.shape, s.filled, s.rgb, round(s.cx, 1), round(s.cy, 1))
        if k in st.keys_seen:
            return None
        st.keys_seen.add(k)
    return d, g


def _symbol_names(s: Symbol) -> tuple[str, str, str]:
    """(colour name, its hex, the symbol's name) of a symbol."""
    # (a ring drawn as a filled band, not stroked, has no stroke colour:
    # the colour it is painted in - the grey "Atomic" legend key of
    # 1-s2.0-S2001037021003627-main)
    name, hexs = color_name(s.rgb if s.rgb is not None or not s.paint_rgb else s.paint_rgb)
    if s.shape in LINE_SHAPES or s.shape in ("bar", "line", "stem", "tick", "tile", "errorbar", "area",
                                                  "band-upper", "band-lower") or \
            s.shape in BOX_SHAPES or s.shape in PRICE_SHAPES:
        sym_name: str = s.shape
    else:
        sym_name = _symbol_name(s.filled, s.shape)
    return name, hexs, sym_name


def _read_axes(st: _RowsState, s: Symbol, g: GraphOut, symbols: list[Symbol], is_key: bool) -> _Reading:
    """The symbol's values on its graph's axes (with what its kind of mark
    makes of them: a ridge's height, a slot of bars, a printed value, a
    bar's category, a range category)."""
    # page positions along the data axes (swapped in a turned graph)
    xc, yc = (s.cy, s.cx) if g["rot"] else (s.cx, s.cy)
    # each value a number or a category, held apart until written
    x_num, x_cat = axis_reading(g["x"]["map"], xc)
    y_num, y_cat = axis_reading(g["y"]["map"], yc)
    if (rd := s.ridge) is not None:
        # a ridge's corner: its category and its height over the
        # baseline, in units of the baselines' spacing (charts.ridges)
        if s.ridge_x:
            x_num, x_cat = None, f"{rd[0]},{ridge_height(rd[1])}"   # (a ridgeline turned on its side)
        else:
            y_num, y_cat = None, f"{rd[0]},{ridge_height(rd[1])}"
    # (categories that are numbers in order, a marker or line point on
    # them: an estimate of its number, used when some point of the
    # graph stands between categories - after the loop)
    # (bars too where they far outnumber the categories, a histogram
    # labelled every tenth bar: 1217935.1217942-011's counts per n,
    # labels 0, 10 ... 60 - each bar its own n, not the nearest label)
    est = numeric_category_value(g["x"]["map"], xc) \
        if x_cat is not None and not is_key and (s.shape not in _AT_CATEGORY_SHAPES or
                                                 (s.shape == "bar" and _dense_bars(g, symbols, st.dense))) and \
        s.shape not in BOX_SHAPES and s.shape not in PRICE_SHAPES else None
    if (slot := s.slot) is not None and not g["rot"]:
        x_num, x_cat = None, slot[0]     # a whole group of bars in one category
    if (xv := s.x_value) is not None:
        x_num, x_cat = xv, None                  # a printed value (charts.valuecol)
    if s.shape == "bar":
        # a bar on an axis whose ticks part categories, labels between
        # them: the category it stands in (clustered bars stand off its
        # middle: 418878main_FSWC_Final_Report-031's 1968 Apollo at
        # 1968.29 and 1969 Mariner-6 at 1968.76)
        if x_num is not None:
            x_num = category_slot_number(g["x"]["map"], x_num)
        if y_num is not None:
            y_num = category_slot_number(g["y"]["map"], y_num)
    # a category that names a range of values ("30-39", "(2,4]",
    # "0-75 um"): written "min,max" (the user asked for this: boxer 29,
    # 32 and 45)
    if x_cat is not None and is_nominal(g["x"]):
        x_cat = range_category(g["x"]["map"], x_cat)
    if y_cat is not None and is_nominal(g["y"]):
        y_cat = range_category(g["y"]["map"], y_cat)
    return _Reading(xc, yc, x_num, x_cat, y_num, y_cat, est)


def _strips(g: GraphOut) -> tuple[str, str, str]:
    """(strip on top, strip at the side, the group over the top strip): a
    facet strip's name (or a titled or numbered panel's), in a column of its
    own - one on top with the top axis's values, one at the side, or a row's
    name, with the right axis's (the user asked for each value in its own
    column: BayesianModelsCog_ReverseEngMind-505's 25 numbered panels,
    460-066's lattice "Mokotow", Strategies of Deception UnderLies-016's
    "win" under "all" beside "cooperative")."""
    strip_x = strip_y = top_group = ""
    if g.get("facet"):
        f = g["facet"]
        # (the group named over the strip: s10664-022-10192-9-032's DM,
        # MU, TI, XD over three strips each; or over titled panels in its
        # colour: 2612.14811v1-010's "Expired")
        top_group = f.get("x_group", "")
        if "x_names" in f or "y_names" in f:
            strip_x = ",".join(f.get("x_names", []))
            strip_y = ",".join(f.get("y_names", []))
        else:
            strip_x = ",".join(f["names"])
    elif sn := g.get("strip_names"):
        # (a panel of its own named by its grid's strips - facets.strip_named_panels, lattice.find_lattices)
        strip_x = sn.get("x") or ""
        strip_y = sn.get("y") or ""
    return strip_x, strip_y, top_group


def _digits_step(st: _RowsState, s: Symbol, g: GraphOut, drawn: dict[int, Drawn] | None) -> tuple[float | None, float | None]:
    """(the PDF's resolution of the symbol's numbers, the step its
    drawing program's accuracy resolves, None when not known): the digits
    written are those of the step when it is known, else those of the
    PDF's numbers and a guard digit."""
    dr = drawn.get(s.idx) if drawn else None
    res = s.res
    if res is None and dr is not None:
        res = dr.res
    sc = s.scale
    if sc is None and dr is not None and not s.image:
        sc = dr.scale
    step: float | None = None
    if sc:
        # (once per graph, resolution and scale, not per symbol: a
        # pattern match of the graph's program for each of 472 000 rows)
        kind = _ACCURACY_KIND.get(s.shape, "marker")
        akey = (id(g), res, sc, kind)
        if akey in st.accuracies:
            step = st.accuracies[akey]
        else:
            # the recorded program's rounding and the accuracy its
            # producer showed under pdf-habits.sh (producers.profiles)
            unit = res / sc if res else None
            step = st.accuracies[akey] = resolution(tool_accuracy(g, unit), g.get("producer"), res, sc, kind)
    return res, step


def _scale_step(a: Axis, res: float | None, step: float | None) -> float | None:
    """The step the values read on axis `a` are good to: the coordinates'
    (`res`), or the axis's own where the tick marks its scale was read from
    are worse (producers.tick_figures; twice their largest error, as the
    markers' step is)."""
    unc = a.get("scale_unc")
    return res if unc is None or not step or res is None else max(res, 2 * unc)


def _optional_columns(s: Symbol, side: str, group: str, is_key: bool) -> RowExtras:
    """The optional columns that are not empty, in the order written."""
    extra: RowExtras = {}
    if side:
        extra["axis"] = side
    if (lab := s.label) != "":
        extra["label"] = lab
    if (conf := s.confidence) is not None:
        extra["confidence"] = conf
    if group != "":
        extra["x_group"] = group
    # (a legend key's colour names its series, not a value)
    if (val := s.value) is not None and \
            not (is_key and s.shape != "tile"):
        extra["value"] = val
    elif (kv := s.key_value) is not None:
        extra["value_words"] = kv       # (a key's range, "a,b")
    return extra


def _order_key(s: Symbol, g: GraphOut, xc: float, x_num: float | None, x_cat: str | None) -> XOrder:
    """The row's sort key along x within its graph."""
    if s.ridge_x and s.ridge is not None:
        # (a turned ridge's corners by category, up the y axis within
        # one: they were made so - its x cell "category,height" is no
        # number to sort among the graph's others)
        # (by the category's place along x, so that they sort among
        # other rows on the same categories: a bean plot's lines,
        # charts.beans)
        names = [nm for _, nm in sorted(m["ticks"])] if (m := g["x"]["map"])["kind"] == "nominal" else []
        return XOrder(1, names.index(s.ridge[0]) if s.ridge[0] in names else 0)
    slot = s.slot
    return XOrder(1, slot[1]) if slot is not None and not g["rot"] else x_order(g["x"]["map"], xc, x_num, x_cat)


def _span_columns(row: Row, s: Symbol, g: GraphOut, x_num: float | None, y_num: float | None) -> None:
    """The columns of a bar's or band's other ends: a stacked band's
    bottom, a floating bar's foot, a bar whose width or height carries a
    value."""
    if g["rot"]:
        return
    mx, my = g["x"]["map"], g["y"]["map"]

    def foot(c: float) -> None:
        if (v := value_at(my, c)) is not None:
            row.more["y_base"] = v

    def near_end(c: float) -> None:
        if (v := value_at(mx, c)) is not None:
            row.x_base = v
    if (c := s.base_y) is not None:
        # a band of a stacked area chart: the value at its bottom
        foot(c)
    if (c := s.floor_y) is not None and (v := value_at(my, c)) is not None:
        # an upright bar standing on nothing: its bottom (y "min,max": cli.y_cell)
        row.more["y_floor"] = v
    base = s.base
    if (span := s.span_x) is not None and x_num is not None:
        # a bar whose width carries a value: x its span "min,max"
        # (cli.x_cell), y its foot as well (a Marimekko segment)
        if (v := value_at(mx, span[1])) is not None:
            row.x_num, row.x_cat = v, None
        near_end(span[0])
        if base is not None:
            foot(base)
    if (span := s.span_y) is not None and y_num is not None:
        # a horizontal bin: y its top with its bottom in y_base, x its
        # foot and far end "min,max" (cli.x_cell)
        if (v := value_at(my, span[1])) is not None:
            row.y_num, row.y_cat = v, None
        foot(span[0])
        if base is not None:
            near_end(base)
    if (c := s.base_x) is not None:
        # a segment of a floating stack of horizontal bars: its near end
        near_end(c)


def _printed_columns(st: _RowsState, row: Row, s: Symbol, g: GraphOut, symbols: list[Symbol],
                     xc: float, yc: float, is_key: bool) -> None:
    """Values printed beside the marks, and the tick ranges of labels."""
    if (pr := s.x_printed) is not None and row.x_num is not None and not g["rot"]:
        # a value printed at the bar's end, "5032 (166)": the printed
        # number where the measured one agrees with it, else the
        # measured one and the printed in x_printed; the bracketed one
        # in x_coord_2 (the user asked for this: phd-thesis-048;
        # naming.barpairs)
        _printed_x(row, pr, g)
    if (ranges := label_tick_ranges(g, xc, yc)):
        row.more.update(ranges)
    if pr is None and (s.shape in ("bar", "tile") or s.cell) and s.label and not is_key:
        if s.shape == "tile" and st.tile_span is None:
            tv = [v for t in symbols if t.shape == "tile" and isinstance(v := t.value, float)]
            st.tile_span = max(tv) - min(tv) if tv else 0.0
        _printed_value(row, s, g, st.tile_span or 0.0)


def _twin_columns(row: Row, g: GraphOut, xc: float, yc: float, x_num: float | None, y_num: float | None,
                  both: bool, unsure: str, digits: tuple[float | None, int, int]) -> None:
    """The reading on the other scale of a graph with two, each in a column
    of its own (the right or top axis's: column_heads names them); an axis
    labelled "50% (71)": the bracketed number in x_coord_2."""
    d_res, d_least, d_guard = digits
    if unsure == "y" and y_num is not None:
        # (a series whose scale is not known: both readings)
        y_n, y_c = axis_reading(g["y2"]["map"], yc)
        if y_c is not None:
            row.more["y_right_words"] = y_c
        elif y_n is not None:
            row.more["y_right"] = y_n
        row.more["y_right_digits"] = value_digits(g["y2"]["map"], y_n, _scale_step(g["y2"], d_res, d_res if not d_guard else None), d_least, guard=d_guard)
    if (both or unsure == "x") and x_num is not None:
        x_n, x_c = axis_reading(g["x2"]["map"], xc)
        if x_c is not None:
            row.more["x_top_words"] = x_c
        elif x_n is not None:
            row.more["x_top"] = x_n
        row.more["x_top_digits"] = value_digits(g["x2"]["map"], x_n, _scale_step(g["x2"], d_res, d_res if not d_guard else None), d_least, guard=d_guard)
    elif x_num is None and (cp := category_pair(g["x"], xc)) is not None:
        # (a category named under a number in brackets: the number -
        # 2401.16228v1-005's "(17.1)" over "=")
        row.more["x_coord_2"] = cp
        row.more["x_coord_2_digits"] = max(len(repr(cp).rstrip("0").rstrip(".").replace(".", "").lstrip("-0")), 1)
    elif x_num is not None and (xp := pair_value(g["x"], xc)) is not None:
        # (with the digits the positions resolve on its own scale)
        row.more["x_coord_2"] = xp[0]
        row.more["x_coord_2_digits"] = value_digits(LinearMap(kind="linear", a=xp[1], b=0.0, n=0, resid=0.0, range=0.0), xp[0], d_res, d_least, guard=d_guard)


def _strip_columns(row: Row, s: Symbol, g: GraphOut, strip_x: str, strip_y: str, top_group: str) -> None:
    """The facet strips' names (_strips), names over groups of columns, and
    no low/high readings for a printed value or a turned ridge's x."""
    if strip_x:
        row.more["x_top_words"] = strip_x if not row.has("x_top") else f"{row['x_top']},{strip_x}"
    elif not row.has("x_top") and (over := next((n for a, b, n in g.get("x_top_spans", []) if a <= s.cx <= b), "")):
        # (names over groups of columns: the one over this point's)
        row.more["x_top_words"] = over
    if top_group:
        row.more["x_top_group"] = top_group
    if strip_y:
        row.more["y_right_words"] = strip_y if not row.has("y_right") else f"{row['y_right']},{strip_y}"
    if (s.x_value is not None or s.ridge_x) and row.has("x_coord_low"):
        del row.more["x_coord_low"], row.more["x_coord_high"]     # (printed: exact; a turned ridge's x a category)


def _drop_solid_styles(rows: list[Row]) -> None:
    """Leave the column out of a graph all of whose lines are solid."""
    told = {(r.page, r.graph) for r in rows if (r.optional or {}).get("line_style", "solid") != "solid"}
    for r in rows:
        if (r.page, r.graph) not in told and r.optional and "line_style" in r.optional:
            del r.more["line_style"]


def _sorted_rows(st: _RowsState, graphs: list[GraphOut]) -> list[Row]:
    """The page's rows graph by graph, in increasing x (a stable sort: rows
    with the same x keep their drawing order), numeric categories read
    between their labels where some point stands between them, and the
    moves of touching boxes made."""
    rows, orders = st.rows, st.orders
    # (the sort keys kept beside the rows, not in them: a key per row stayed
    # with the rows to the end of the file - 40 MB on S1383762124002030)
    # (list.sort works out every key once, in list order, before it sorts:
    # the keys are read off in step - no index list, no second row list)
    # (x estimated between numeric categories only in a graph where some
    # point stands between them: points on the categories elsewhere keep
    # the label - 2014_JPL-State_of_SW_Jun-29-031's markers 0.01 year off)
    for gid, ests in st.estimates.items():
        if st.stands_between[gid]:
            for row, v, dg in ests:
                row.x_num, row.x_cat, row.x_digits = v, None, dg
    if any(g["x"].get("unread") or g["y"].get("unread") for g in graphs):
        rows, orders = _unread_scatters(graphs, rows, orders)
    keys = iter(orders)
    rows.sort(key=lambda r: (r.graph, next(keys)))
    # (boxes dodged by series are named by their slots first, which their
    # offsets tell; then touching boxes are written at their shared side)
    name_box_slots(rows)
    for row, col, moved in st.moves:
        setattr(row, col, moved)    # (its digits stay those of the row)
    return rows


_TOUCH_PT = 0.25       # boxes touch: their sides within 0.25 pt (ICSE24_Extrapolation-009)
_TOUCH_FRAC = 0.15     # or 15% of the box's width (ggplot2's dodge padding, 10%: a hairline between outlines)
_DODGE_REPEAT = 2      # dodged runs: one order of colours at 2 places or more (Energy-Efficient_GPU_AllocFreqMan-002)


class _BoxLine(NamedTuple):
    """A box of a row of boxes."""
    centre: float
    width: float
    rgb: RGB | None
    points: list[Symbol]


resolve_named_tuple(_BoxLine, globals())


def _touching_boxes(symbols: list[Symbol], legend: Legend,
                    locate: Callable[[Symbol], tuple[float, GraphOut]]) -> dict[int, tuple[str, float]]:
    """Boxes dodged side by side with no space between them (ggplot2's
    position_dodge: ICSE24_Extrapolation-009's red and teal boxes either
    side of each t0 tick) stand for one place: two related boxes cannot
    share one x, so the place is where their sides touch (the user's
    rule; for horizontal boxes their y).  Boxes of one graph, each five
    points at one x (upright) or one y (lying), in runs whose neighbours'
    sides meet (within 0.25 pt or 15% of a box's width) and whose colours
    differ (ggplot2 leaves 10% of a box's width between them, a hairline
    between their outlines: within 15% counts); each box of a run of two
    or more stands at the run's middle - for two, the sides that touch
    (the middle of the hairline), where the run's colours come in that
    order at two places or more (dodging repeats them) and that has space
    before and after it.  A box with space beside it keeps its own place.
    By id of each point: (page axis "x" or "y", coordinate)."""
    by_box: dict[tuple[int, int, RGB | None], list[Symbol]] = {}
    for s in symbols:
        if s.shape in BOX_SHAPES and s not in legend:
            _d, g = locate(s)
            by_box.setdefault((id(g), s.idx, s.rgb), []).append(s)
    # (graph, page axis) -> its boxes
    lines: dict[tuple[int, str], list[_BoxLine]] = {}
    for (gid, _i, rgb), pts in by_box.items():
        if len(pts) < 2:
            continue
        xs, ys = [p.cx for p in pts], [p.cy for p in pts]
        if max(xs) - min(xs) <= 1e-6:
            lines.setdefault((gid, "x"), []).append(_BoxLine(xs[0], pts[0].size, rgb, pts))
        elif max(ys) - min(ys) <= 1e-6:
            lines.setdefault((gid, "y"), []).append(_BoxLine(ys[0], pts[0].size, rgb, pts))
    out: dict[int, tuple[str, float]] = {}
    for (_gid, axis), boxes in lines.items():
        boxes.sort(key=lambda b: b.centre)
        def touch(a: _BoxLine, b: _BoxLine) -> bool:
            return abs((b.centre - b.width / 2) - (a.centre + a.width / 2)) <= max(_TOUCH_PT, _TOUCH_FRAC * max(a.width, b.width))
        runs: list[list[_BoxLine]] = []
        joined: set[int] = set()     # (runs touching the run after them)
        for b in boxes:
            last = runs[-1][-1] if runs else None
            if last is not None and touch(last, b):
                if b.rgb not in [q.rgb for q in runs[-1]]:
                    runs[-1].append(b)
                    continue
                joined.add(len(runs) - 1)
            runs.append([b])
        # (dodging repeats one order of series at every place: a run whose
        # colours, in order, no other run has is a row of boxes that
        # simply touch, one per category - Energy-Efficient_GPU_
        # AllocFreqMan-002's 61 wide boxes, side by side)
        seen: dict[tuple[RGB | None, ...], int] = {}
        for run in runs:
            key = tuple(b.rgb for b in run)
            seen[key] = seen.get(key, 0) + 1
        # (and stands apart: space before and after each run - not a row
        # of touching boxes in alternating colours, Energy-Efficient_GPU_
        # AllocFreqMan-008's)
        for i, run in enumerate(runs):
            if len(run) < 2 or seen[tuple(b.rgb for b in run)] < _DODGE_REPEAT or i in joined or i - 1 in joined:
                continue
            mid = ((run[0].centre - run[0].width / 2) + (run[-1].centre + run[-1].width / 2)) / 2
            for b in run:
                for p in b.points:
                    out[id(p)] = (axis, mid)
    return out


_UNREAD_POINTS_MIN = 5   # a graph with an unread axis: a scatter plot of more than four points (the user's rule)
_POINT_SHAPES_NOT: tuple[Shape, ...] = ("bar", "line", "stem", "tick", "tile", "area", "errorbar", "band-upper", "band-lower")


def _unread_scatters(graphs: list[GraphOut], rows: list[Row], orders: list[XOrder]) -> tuple[list[Row], list[XOrder]]:
    """The rows of graphs with an axis that could not be read (graphs.
    unread) kept only for a scatter plot of more than four points: every
    row a marker, five of them or more, legend keys aside (the user asked
    for NA so; a panel of three points, or of bars, gives none)."""
    unread = {g["no"] for g in graphs if g["x"].get("unread") or g["y"].get("unread")}
    count: dict[int, int] = {}
    other: set[int] = set()
    for r in rows:
        if r.graph in unread and not r.legend_key:
            if r.symbol in _POINT_SHAPES_NOT or r.symbol.startswith("box-"):
                other.add(r.graph)
            else:
                count[r.graph] = count.get(r.graph, 0) + 1
    drop = {n for n in unread if n in other or count.get(n, 0) < _UNREAD_POINTS_MIN}
    if not drop:
        return rows, orders
    kept = [(r, o) for r, o in zip(rows, orders) if r.graph not in drop]
    return [r for r, _ in kept], [o for _, o in kept]


_PRINTED_FRAC = 0.03       # a printed value agrees with the measured one within 3% (phd-thesis-048)
_PRINTED_AXIS_FRAC = 0.005  # or within 0.5% of the axis's span (a zero-length bar's 0) (phd-thesis-048)
_PRINTED_TILE_FRAC = 0.05   # a cell's printed value: within 5% of the tiles' values' span (2610.03095v1-019)


def _agreed(measured: float, text: str, span: float) -> tuple[float, int] | None:
    """(the printed number, its significant digits) where the measured
    value agrees with the number printed as `text` within a few percent
    (or half a unit of its last digit, or a sliver of the axis's `span`),
    else None."""
    mult = 1.0
    if (m := _SUFFIXED.fullmatch(text)) is not None:
        # ("57.3K", "4.6M": the number times its suffix's thousands -
        # 3650212.3652114-010's call-graph sizes printed at the bars)
        text, mult = m.group(1), _SUFFIX_MULT[m.group(2)]
    v = float(text) * mult
    last = 10.0 ** -len(text.partition(".")[2]) * mult
    tol = max(_PRINTED_FRAC * abs(v), last / 2, _PRINTED_AXIS_FRAC * span)
    if abs(measured - v) > tol:
        return None
    digits = text.lstrip("-").replace(".", "").lstrip("0")
    return v, max(len(digits), 1)


_SUFFIXED = re.compile(r"(-?(?:\d+(?:\.\d*)?|\.\d+))([kKMG])")   # a number with a suffix of thousands
_SUFFIX_MULT = {"k": 1e3, "K": 1e3, "M": 1e6, "G": 1e9}


def printed_cell_misfits(rows: list[Row]) -> list[tuple[Row, str]]:
    """The heat-map cells among `rows` (one graph's) whose printed number
    is not close to the value their colour stands for on the colour bar
    (_printed_value kept the colour's value): each row and its printed
    text.  The user asked to be warned of these (2607.04614v1-022's
    Fig. 7: a cell's printed value against its colour)."""
    cells = [(r, v, t) for r in rows if r.symbol == "tile" and not r.legend_key and
             (v := r.optional.get("value")) is not None and
             _PLAIN_NUMBER.fullmatch(t := _plain_printed(r.optional.get("label", "").strip().replace("\u2212", "-")))]
    if not cells:
        return []
    vals = [v for _r, v, _t in cells]
    span = max(vals) - min(vals)
    return [(r, t) for r, v, t in cells if float(t) != v and
            _agreed(v, t, span * _PRINTED_TILE_FRAC / _PRINTED_AXIS_FRAC) is None]


def _axis_span(g: GraphOut, orient: Orient) -> float:
    """The span of graph g's axis `orient` across its plot, in its units
    (0 when it has none)."""
    m = g["x"]["map"] if orient == "x" else g["y"]["map"]
    k = 0 if orient == "x" else 1
    lo, hi = value_at(m, g["rect"][k]), value_at(m, g["rect"][k + 2])
    return abs(hi - lo) if lo is not None and hi is not None else 0.0


def _printed_x(row: Row, printed: tuple[str, str], g: GraphOut) -> None:
    """Write a bar's printed value (and the bracketed one after it) as its
    x: the printed number alone where the measured x agrees with it
    (_agreed), else the measured x and then the printed number."""
    text, after = printed
    got = _agreed(row.x_num, text, _axis_span(g, "x")) if row.x_num is not None else None
    if got is not None:
        row.x_num, row.x_digits = got
    else:
        row.more["x_printed"] = text
    if after:
        row.more["x_coord_2_words"] = _BRACKETED.sub(r"\1", after)


_BRACKETED = re.compile(r"^\((.*)\)$")   # "(166)": the number in brackets


_NO_VALUE = ("-", "\u2013", "\u2014")   # a cell printed with a dash holds no value
_PLAIN_NUMBER = re.compile(r"-?(?:\d+(?:\.\d*)?|\.\d+)")
# a number printed in powers of ten, "7·10^-2" (pgfplots' nodes near coords
# of small values: apiace-jwe-2024-033)
_POWER_NUMBER = re.compile(r"(-?(?:\d+(?:\.\d*)?|\.\d+))[x\u00d7\u00b7\u22c5*]10\^([+-]?\d+)")


def _plain_printed(text: str) -> str:
    """`text` with a number printed in powers of ten ("7·10^-2") written out
    as a plain decimal ("0.07"), so its significant digits stay its own,
    and a number marked by stars ("*** 0.873") as the number; any other
    text as it is."""
    # (a number marked significant by stars, "*** 0.873": the number -
    # ICSE24_Extrapolation-007's heat-map cells)
    t = text.replace(" ", "").strip("*")
    if t != text.replace(" ", "") and _PLAIN_NUMBER.fullmatch(t):
        return t
    # (a gain written with its sign: "+8.7", 2612.26678v1-018's cells)
    if t.startswith("+") and _PLAIN_NUMBER.fullmatch(t[1:]):
        return t[1:]
    m = _POWER_NUMBER.fullmatch(t)
    if m is None:
        return text
    return format(Decimal(m.group(1) + "e" + m.group(2)), "f")


def _printed_value(row: Row, s: Symbol, g: GraphOut, tile_span: float = 0.0) -> None:
    """A number printed on a bar or in a heat map's cell (its data label)
    is its value where the measured one agrees with it (_agreed): a bar's
    height (an upright bar's y, a lying one's x), a cell's colour-bar value;
    a number far from the measured value (a stacked segment's own size, a
    share) leaves it (the user asked for this: 2310.07991-003's license
    counts over the bars, 2604.07769v1-006's correlations in the cells).
    Bars written as ranges keep their ends."""
    text = _plain_printed(str(s.label).strip().replace("\u2212", "-"))
    if s.shape == "tile" and text in _NO_VALUE:
        row.more.pop("value", None)
        row.more.pop("value_words", None)    # (a cell marked empty: 2610.03095v1-019's "-")
        return
    if s.shape == "tile" and text.endswith("%") and _PLAIN_NUMBER.fullmatch(text[:-1]):
        text = text[:-1]                # (a share: its number - 2401.16228v1-005's "94%")
    if s.cell and not row.has("value"):
        # (a framed cell with no colour bar: its number is its value -
        # 2510.06844v1-039's upper matrix, each cell's coefficient; its
        # lower one's four, "top,right,bottom,left": add_number_cells)
        if _PLAIN_NUMBER.fullmatch(text):
            row.more["value"] = float(text)
        elif all(_PLAIN_NUMBER.fullmatch(q) for q in text.split(",")):
            row.more["value_words"] = text
        return
    if not _PLAIN_NUMBER.fullmatch(text) and not (s.shape == "bar" and _SUFFIXED.fullmatch(text)):
        return
    if s.shape == "tile":
        measured = row.optional.get("value")
        if not row.has("value") and _PLAIN_NUMBER.fullmatch(text):
            # (no colour bar to read the colour on: the number printed in
            # the cell is its value - 3030207.3030221-007's speedups over
            # 2x, rounded and printed, the key giving only ranges)
            row.more["value"] = float(text)
            return
        # (a colour read off a bar: within 5% of the values the tiles span
        # - near-white cells read coarsely, 2610.03095v1-019's .029 for .02)
        if measured is not None and \
                (got := _agreed(measured, text, tile_span * _PRINTED_TILE_FRAC / _PRINTED_AXIS_FRAC)) is not None:
            row.more["value"] = got[0]
        return
    if g["rot"]:
        return
    if s.horizontal:
        if row.x_num is not None and row.x_base is None and (got := _agreed(row.x_num, text, _axis_span(g, "x"))) is not None:
            row.x_num, row.x_digits = got
            if row.has("x_coord_low"):
                del row.more["x_coord_low"], row.more["x_coord_high"]       # (printed: exact)
    elif row.y_num is not None and not row.has("y_floor") and not row.has("y_base") and \
            (got := _agreed(row.y_num, text, _axis_span(g, "y"))) is not None:
        row.y_num, row.y_digits = got
        if row.has("y_coord_low"):
            del row.more["y_coord_low"], row.more["y_coord_high"]


# the profile accuracy a symbol's digits follow: line vertices and bar ends
# (and their kin) apart from markers (producers.resolution)
_ACCURACY_KIND = {"line": "line", "bar": "bar", "stem": "bar", "area": "line",
                  "band-upper": "line", "band-lower": "line"}


# shapes that stand at their category, not between categories: never given
# an estimated number on a category axis of numbers
_AT_CATEGORY_SHAPES: tuple[Shape, ...] = ("bar", "tile", "area", "band-upper", "band-lower", "errorbar", "tick")
_DENSE_BARS = 2  # bars in more places than twice the categories: each between them by its own number


def _dense_bars(g: GraphOut, symbols: list[Symbol], known: dict[int, bool]) -> bool:
    """Do graph g's upright bars of one colour stand in more places than
    twice its x categories?  (Bars dodged by series are no histogram:
    3030207.3030221-007's four series at five sizes, 20 places, each colour
    at five.)  (Cached in `known` by graph.)"""
    if id(g) not in known:
        x0, y0, x1, y1 = g["rect"]
        places: dict[RGB | None, set[float]] = {}
        for s in symbols:
            if s.shape == "bar" and not s.horizontal and x0 <= s.cx <= x1 and y0 <= s.cy <= y1:
                rgb = s.rgb
                places.setdefault(rgb, set()).add(round(s.cx, 1))
        m = g["x"]["map"]
        most = max((len(v) for v in places.values()), default=0)
        known[id(g)] = not g["rot"] and m["kind"] == "nominal" and most > _DENSE_BARS * len(m["ticks"])
    return known[id(g)]

_BETWEEN_FRAC = 0.25          # a point this share of the label spacing from every label stands between categories


_SYMBOL_NAMES: dict[tuple[bool, str], str] = {}


def _symbol_name(filled: bool, shape: str) -> str:
    """"filled-circle", "open-square", ...: one string per name, shared by
    the rows (a string made for each row took 25 MB for the 472 000 rows of
    S1383762124002030's page 9)."""
    name = _SYMBOL_NAMES.get((filled, shape))
    if name is None:
        name = _SYMBOL_NAMES[(filled, shape)] = ("filled-" if filled else "open-") + shape
    return name


