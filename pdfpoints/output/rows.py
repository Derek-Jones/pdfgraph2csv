"""Output rows: each reported symbol mapped through its graph's axes (or,
for a graph with two scales, through the one its series uses), with the
significant digits its coordinates justify and, with --errbars, the ends of
its error bars."""

from __future__ import annotations

import math
import re
from collections.abc import Set as AbstractSet
from typing import TYPE_CHECKING, Any, Callable

from ..charts import BOX_SHAPES
from ..charts.finance import PRICE_SHAPES
from ..colours import color_name
from ..context import SETTINGS
from ..geometry import overlap_area, rect_area
from ..graphs import clip_graph, graph_locator
from ..graphs.twin_axes import both_x_scales, twin_key, twin_view
from ..marks.symbols import LINE_SHAPES
from ..model import RGB, Drawn, GraphOut, Legend, LinearMap, Symbol, is_nominal
from ..producers import resolution
from ..producers.recorded import tool_accuracy
from ..scales import (
    axis_reading,
    category_slot_number,
    map_value,
    value_digits,
)
from .box_slots import name_box_slots
from .row_record import Row, symbol_size
from .row_values import (
    XOrder,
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


def legend_looks(legend: Legend) -> set[tuple[str, str]]:
    """(shape, colour) of the legend keys: markers that look like a key."""
    return {(k["shape"], color_name(k["rgb"])[1]) for k in legend.symbols()}


_MARKER_MAX_PT = 3.5    # markers up to 3.5 pt are reported in any plot
_MARKER_MAX_SIDE = 0.4  # (or 0.4 of a small plot's side)
_KEY_MAX_SIDE = 0.25    # a bigger legend-like marker up to a quarter of the side


def marker_sized(s: Symbol, g: GraphOut, opts: Options, keyed: AbstractSet[tuple[str, str]] = frozenset()) -> bool:
    """Whether a symbol is small enough to be a marker of graph g.  Markers
    are small: at most --max-symbol-frac (0.1) of the plot's shorter side,
    but in tiny panels (small multiples) a few points of marker are still
    a large share of the panel, so 3.5 pt (at most 0.4 of the side) always
    passes.  A shape with the shape and colour of a legend key is a marker
    up to a quarter of the side (charts that print an id inside each big
    marker); the keys themselves are not (ggplot draws a big white square
    behind each key).  Bars, line corners, lone error bars and heat-map
    tiles have no marker size (2602.04824v1-010: a 5 x 5 map's tiles, 36
    pt wide)."""
    if s["shape"] in ("bar", "line", "stem", "tick", "errorbar", "tile") or s["shape"] in BOX_SHAPES or s["shape"] in PRICE_SHAPES or \
            s.get("cell") or s.get("marker"):
        return True
    x0, y0, x1, y1 = g["rect"]
    side = min(x1 - x0, y1 - y0)
    if s["size"] <= max(opts.max_frac * side, min(_MARKER_MAX_PT, _MARKER_MAX_SIDE * side)):
        return True
    return s["size"] <= _KEY_MAX_SIDE * side and (s["shape"], color_name(s["rgb"])[1]) in keyed


_OUTSIDE_SIDES = 0.5  # a point outside its graph by half its size is not reported
_CLIP_SHARE = 0.1     # a clip sharing under 10% with its graph belongs elsewhere
_EDGE_SIZES = 0.25    # (unless it holds the graph, the marker's middle within a quarter of its size)


def reportable(graphs: list[GraphOut], s: Symbol, g: GraphOut, d: float, opts: Options, key: bool = False, keyed: AbstractSet[tuple[str, str]] = frozenset(), *, page: Page) -> bool:
    """Whether a symbol at distance d from its graph g may be one of its
    data points: not far from every graph (more than half the graph's
    larger side) nor drawn in a plot box that is not a graph found, unless
    drawn in g or a legend key; and of marker size."""
    x0, y0, x1, y1 = g["rect"]
    w, h = x1 - x0, y1 - y0
    if not key and clip_graph(graphs, s, page=page) is not g:
        if d > _OUTSIDE_SIDES * max(w, h):
            return False                  # far from every graph (and not drawn in one)
        c = s.get("clip")
        # (a clip holding the whole graph - the page's - is no other plot's
        # box for a marker on the box's edge, its middle within a quarter
        # of its size: SensitizationDegenChanges-010's triangles at 0, their
        # middles 0.04 pt under the x axis, the page their clip; drawings
        # further off stay out: song2025rigorous-002's stippled hare)
        if d > 0 and c and overlap_area(g["rect"], c) < _CLIP_SHARE * max(rect_area(c), 1e-9) and \
                not (d <= _EDGE_SIZES * s["size"] and c[0] <= x0 and c[1] <= y0 and c[2] >= x1 and c[3] >= y1):
            return False                  # drawn in a plot box that is not a graph found
    return marker_sized(s, g, opts, keyed if not key else frozenset())


def make_rows(pno: int, graphs: list[GraphOut], symbols: list[Symbol], legend: Legend, namer: SeriesNamer, opts: Options, bars: dict[int, ErrorBars] | None = None, drawn: dict[int, Drawn] | None = None, *, page: Page) -> list[Row]:
    """One output row per reported symbol (with the ends of its error bars,
    `bars` from find_error_bars, when --errbars is given), graph by graph
    and, within a graph, in increasing order of x.  `drawn`: the Drawn of
    the path of each drawing step, for a symbol's resolution and scale when
    it has none of its own."""
    rows: list[Row] = []
    orders: list[XOrder] = []              # each row's sort key along x
    keys_seen = set()
    accuracies: dict[tuple[int, float | None, float, str], float | None] = {}   # (id of graph, res, scale, kind) -> producers.resolution
    keyed = legend_looks(legend)
    tile_span: float | None = None                 # (the span of the tiles' values: _printed_value)
    unturn = page.unturn if page.turn else None     # (a page read turned: back to PDF points)
    locate = graph_locator(graphs, page=page)
    # (numeric categories, by id(graph): whether a point stands between
    # categories, and each point's x estimated between labels with its
    # digits)
    stands_between: dict[int, bool] = {}
    estimates: dict[int, list[tuple[Row, float, int]]] = {}
    dense: dict[int, bool] = {}                    # graph -> bars in many places (_dense_bars)
    # boxes dodged side by side, touching: the place each stands for, as
    # (page axis, coordinate), by id of its points (_touching_boxes)
    touching = _touching_boxes(symbols, legend, locate)
    moves: list[tuple[Row, str, float | str]] = []  # (row, its column, the value it is written with)
    for si, s in enumerate(symbols):
        is_key = s in legend
        # Each test below drops a shape that is no data point of a graph
        # found.  Legend keys are kept (flagged legend_key=1) unless
        # --exclude-legend: the user asked for them to be reported.
        if s["shape"] == "rectangle" and not is_key and not s.get("marker"):
            continue                      # oblong boxes count only as legend keys (or as a set
                                          # of markers: filters.placed.add_dash_markers)
        if is_key and s["shape"] in BOX_SHAPES:
            continue                      # a box-plot legend key read as a little box plot
                                          # (Seongmin-PhD-044): its rectangle is the key
        d, g = locate(s)
        if not reportable(graphs, s, g, d, opts, is_key, keyed, page=page):
            continue
        if (opts.inside_only and d > 1e-6) or (opts.exclude_legend and is_key):
            continue
        if is_key:
            # one key drawn by several layers (ggplot2 draws each point
            # layer's glyph in the key box) is one key
            k = (s["shape"], s["filled"], s["rgb"], round(s["cx"], 1), round(s["cy"], 1))
            if k in keys_seen:
                continue
            keys_seen.add(k)
        # (a ring drawn as a filled band, not stroked, has no stroke colour:
        # the colour it is painted in - the grey "Atomic" legend key of
        # 1-s2.0-S2001037021003627-main)
        name, hexs = color_name(s["rgb"] if s["rgb"] is not None or not s.get("paint_rgb") else s["paint_rgb"])
        if s["shape"] in LINE_SHAPES or s["shape"] in ("bar", "line", "stem", "tick", "tile", "errorbar", "area",
                                                      "band-upper", "band-lower") or \
                s["shape"] in BOX_SHAPES or s["shape"] in PRICE_SHAPES:
            sym_name = s["shape"]
        else:
            sym_name = _symbol_name(s["filled"], s["shape"])
        # (a printed value column's series, or a line's named by the word
        # beside its end point: stages.naming._drop_joined_keys)
        series = s.get("series_name", "") if s.get("x_value") is not None or s.get("series_name") \
            else namer.name(s, g)
        both = both_x_scales(g)
        # (a series whose scale is not known, in a graph with a scale on
        # each side: read on both, written "left,right" - 2605.01575v1-024)
        unsure = "" if both else unsure_pair(g, twin_key(series, s))
        # (a graph with a scale on each side: the view with the series' own)
        g, side = twin_view(g, twin_key(series, s), s) if "twin" in g and not both and not unsure else (g, "")
        # (the producer's measured offset of this kind of marker from its
        # point, taken off: a copy, the symbol itself left as found)
        seen = s
        if (off := marker_offset(s, g, page)) is not None:
            s = s.copy()
            s["cx"], s["cy"] = s["cx"] - off[0], s["cy"] - off[1]
        # page positions along the data axes (swapped in a turned graph)
        xc, yc = (s["cy"], s["cx"]) if g["rot"] else (s["cx"], s["cy"])
        # each value a number or a category, held apart until written
        x_num, x_cat = axis_reading(g["x"]["map"], xc)
        y_num, y_cat = axis_reading(g["y"]["map"], yc)
        if (rd := s.get("ridge")) is not None:
            # a ridge's corner: its category and its height over the
            # baseline, in units of the baselines' spacing (charts.ridges)
            y_num, y_cat = None, f"{rd[0]},{ridge_height(rd[1])}"
        # (categories that are numbers in order, a marker or line point on
        # them: an estimate of its number, used when some point of the
        # graph stands between categories - after the loop)
        # (bars too where they far outnumber the categories, a histogram
        # labelled every tenth bar: 1217935.1217942-011's counts per n,
        # labels 0, 10 ... 60 - each bar its own n, not the nearest label)
        est = numeric_category_value(g["x"]["map"], xc) \
            if x_cat is not None and not is_key and (s["shape"] not in _AT_CATEGORY_SHAPES or
                                                     (s["shape"] == "bar" and _dense_bars(g, symbols, dense))) and \
            s["shape"] not in BOX_SHAPES and s["shape"] not in PRICE_SHAPES else None
        if s.get("x_category") is not None and not g["rot"]:
            x_num, x_cat = None, s["x_category"]     # a whole group of bars in one category
        if (xv := s.get("x_value")) is not None:
            x_num, x_cat = xv, None                  # a printed value (charts.valuecol)
        if s["shape"] == "bar":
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
        # a facet strip's name (or a titled or numbered panel's), in a
        # column of its own: one on top with the top axis's values, one at
        # the side with the right axis's (the user asked for each value in
        # its own column: BayesianModelsCog_ReverseEngMind-505's 25
        # numbered panels, 460-066's lattice "Mokotow", Strategies of
        # Deception UnderLies-016's "win" under "all" beside "cooperative")
        strip_x = strip_y = top_group = ""
        if g.get("facet"):
            f = g["facet"]
            if "x_names" in f or "y_names" in f:
                strip_x = ",".join(f.get("x_names", []))
                strip_y = ",".join(f.get("y_names", []))
                # (and the group named over the strip: s10664-022-10192-9-
                # 032's DM, MU, TI, XD over three strips each)
                top_group = f.get("x_group", "")
            elif f["names"] and ((is_nominal(g["x"]) and x_cat is not None) or
                                 (is_nominal(g["y"]) and y_cat is not None)):
                strip_x = ",".join(f["names"])
            elif f["names"]:
                # (no strip and no category: the panels numbered or titled
                # go with the series)
                series = ",".join(([series] if series else []) + f["names"])
        elif sn := g.get("strip_names"):
            # (a panel of its own named by its grid's strips - facets.strip_named_panels)
            strip_x = sn.get("x") or ""
            strip_y = sn.get("y") or ""
        # (a category of two rows of labels: the outer one its group's
        # name - axes.categories.grouped_category_ticks_axis)
        group = s.get("x_group", "")
        if x_cat is not None and (mx0 := g["x"]["map"])["kind"] == "nominal" and \
                (grp2 := mx0.get("groups", {}).get(x_cat)) is not None:
            group, x_cat = grp2
        if s["shape"] == "bar" and g["x"].get("legend_names") and not g["rot"] and x_cat is not None:
            # (bars named by the legend under their own chart: the name of
            # their category is their series, whatever key of their colour
            # the legend search found nearer - 2408.10327v1-008's charts
            # side by side share their colours)
            series = x_cat
        if x_cat is None and x_num is None:
            x_num = math.nan                      # (no reading: not a number)
        if y_cat is None and y_num is None:
            y_num = math.nan
        # (merged only where a step takes either: the sort key, error bars)
        # digits: those the drawing program's accuracy resolves when it is
        # known, else those of the PDF's numbers and a guard digit
        # (`dr`, not `d`: d is the symbol's distance from its graph)
        dr = drawn.get(s["idx"]) if drawn else None
        res = s.get("res")
        if res is None and dr is not None:
            res = dr.res
        sc = s.get("scale")
        if sc is None and dr is not None and not s.get("image"):
            sc = dr.scale
        step: float | None = None
        if sc:
            # (once per graph, resolution and scale, not per symbol: a
            # pattern match of the graph's program for each of 472 000 rows)
            kind = _ACCURACY_KIND.get(s["shape"], "marker")
            akey = (id(g), res, sc, kind)
            if akey in accuracies:
                step = accuracies[akey]
            else:
                # the recorded program's rounding and the accuracy its
                # producer showed under pdf-habits.sh (producers.profiles)
                unit = res / sc if res else None
                step = accuracies[akey] = resolution(tool_accuracy(g, unit), g.get("producer"), res, sc, kind)
        d_res, d_least, d_guard = (step, 1, 0) if step else (res, 6, 1)
        for ob in page.observers:
            ob.emitted(seen, is_key)
        # the optional columns that are not empty, in the order written
        extra: dict[str, Any] = {}
        if side:
            extra["axis"] = side
        if (lab := s.get("label", "")) != "":
            extra["label"] = lab
        if (conf := s.get("confidence", "")) != "":
            extra["confidence"] = conf
        if group != "":
            extra["x_group"] = group
        # (a legend key's colour names its series, not a value)
        if (val := s.get("value")) is not None and \
                not (is_key and s["shape"] != "tile"):
            extra["value"] = val
        mx, my = g["x"]["map"], g["y"]["map"]
        if unturn:
            px, py = unturn((s["cx"], s["cy"]))
        else:
            px, py = s["cx"], s["cy"]
        row = Row.new(
            pno, g["no"], sym_name, x_num if x_cat is None else None, x_cat,
            y_num if y_cat is None else None, y_cat,
            # significant digits the PDF's coordinates justify (at least 6)
            value_digits(mx, x_num, d_res, d_least, guard=d_guard) if x_cat is None else d_least,
            value_digits(my, y_num, d_res, d_least, guard=d_guard) if y_cat is None else d_least,
            name, hexs, series,
            (g["rot"] + page.turn + 180) % 360 - 180 if page.turn else g["rot"],
            symbol_size(s), 1 if is_key else 0, px, py, extra)
        if (tb := touching.get(id(seen))) is not None:
            # (the data axis along that page axis: swapped in a turned graph)
            data_x = (tb[0] == "x") != bool(g["rot"])
            if data_x and x_num is not None:
                moves.append((row, "x_coord", map_value(g["x"]["map"], tb[1])))
            elif not data_x and y_num is not None:
                moves.append((row, "y_coord", map_value(g["y"]["map"], tb[1])))
        if est is not None and x_cat is not None and s.get("x_category") is None and s.get("x_value") is None \
                and not g.get("facet"):
            stands_between[id(g)] = stands_between.get(id(g), False) or est[2] > _BETWEEN_FRAC
            estimates.setdefault(id(g), []).append((row, est[0], value_digits(
                LinearMap(kind="linear", a=est[1], b=0.0, n=0, resid=0.0, range=0.0), est[0], d_res, d_least, guard=d_guard)))
        rows.append(row)
        orders.append((1, s["x_rank"]) if s.get("x_category") is not None and not g["rot"] else x_order(mx, xc, x_num, x_cat))
        # (an axis labelled in exponent form, "10^154" or "2e5": its values
        # written so too - the user asked for this; cli.cell)
        if exponent_labels(g["x"]):
            row["x_exp"] = True
        if exponent_labels(g["y"]):
            row["y_exp"] = True
        if s.get("base_y") is not None and not g["rot"]:
            # a band of a stacked area chart: the value at its bottom
            row["y_base"] = map_value(g["y"]["map"], s["base_y"])
        if s.get("floor_y") is not None and not g["rot"]:
            # an upright bar standing on nothing: its bottom (y "min,max": cli.y_cell)
            row["y_floor"] = map_value(g["y"]["map"], s["floor_y"])
        if (span := s.get("span_x")) is not None and not g["rot"] and x_num is not None:
            # a bar whose width carries a value: x its span "min,max"
            # (cli.x_cell), y its foot as well (a Marimekko segment)
            row["x_coord"] = map_value(g["x"]["map"], span[1])
            row["x_base"] = map_value(g["x"]["map"], span[0])
            if s.get("base") is not None:
                row["y_base"] = map_value(g["y"]["map"], s["base"])
        if (span := s.get("span_y")) is not None and not g["rot"] and y_num is not None:
            # a horizontal bin: y its top with its bottom in y_base, x its
            # foot and far end "min,max" (cli.x_cell)
            row["y_coord"] = map_value(g["y"]["map"], span[1])
            row["y_base"] = map_value(g["y"]["map"], span[0])
            if s.get("base") is not None:
                row["x_base"] = map_value(g["x"]["map"], s["base"])
        if s.get("base_x") is not None and not g["rot"]:
            # a segment of a floating stack of horizontal bars: its near end
            row["x_base"] = map_value(g["x"]["map"], s["base_x"])
        if (pr := s.get("x_printed")) is not None and isinstance(row.get("x_coord"), float) and not g["rot"]:
            # a value printed at the bar's end, "5032 (166)": the printed
            # number where the measured one agrees with it, else the
            # measured one and the printed in x_printed; the bracketed one
            # in x_coord_2 (the user asked for this: phd-thesis-048;
            # naming.barpairs)
            _printed_x(row, pr, g)
        for col, cv in label_tick_ranges(g, xc, yc).items():
            if cv != "":
                row[col] = cv
        if pr is None and (s["shape"] in ("bar", "tile") or s.get("cell")) and s.get("label") and not is_key:
            if s["shape"] == "tile" and tile_span is None:
                tv = [v for t in symbols if t["shape"] == "tile" and isinstance(v := t.get("value"), float)]
                tile_span = max(tv) - min(tv) if tv else 0.0
            _printed_value(row, s, g, tile_span or 0.0)
        # the reading on the other scale of a graph with two, each in a
        # column of its own (the right or top axis's: cli.twin_columns)
        if unsure == "y" and y_num is not None:
            # (a series whose scale is not known: both readings)
            yp = map_value(g["y2"]["map"], yc)
            row["y_right"] = yp
            row["y_right_digits"] = value_digits(g["y2"]["map"], yp if isinstance(yp, float) else None, d_res, d_least, guard=d_guard)
        if (both or unsure == "x") and x_num is not None:
            xp2 = map_value(g["x2"]["map"], xc)
            row["x_top"] = xp2
            row["x_top_digits"] = value_digits(g["x2"]["map"], xp2 if isinstance(xp2, float) else None, d_res, d_least, guard=d_guard)
        elif x_num is not None and (xp := pair_value(g["x"], xc)) is not None:
            # an axis labelled "50% (71)": the bracketed number in x_coord_2,
            # with the digits the positions resolve on its own scale
            row["x_coord_2"] = xp[0]
            row["x_coord_2_digits"] = value_digits(LinearMap(kind="linear", a=xp[1], b=0.0, n=0, resid=0.0, range=0.0), xp[0], d_res, d_least, guard=d_guard)
        if strip_x:
            row["x_top"] = strip_x if row.get("x_top", "") == "" else f"{row['x_top']},{strip_x}"
        elif (spans := g.get("x_top_spans")) and row.get("x_top", "") == "":
            # (names over groups of columns: the one over this point's)
            row["x_top"] = next((n for a, b, n in spans if a <= s["cx"] <= b), "")
        if top_group:
            row["x_top_group"] = top_group
        if strip_y:
            row["y_right"] = strip_y if row.get("y_right", "") == "" else f"{row['y_right']},{strip_y}"
        if s.get("x_value") is not None and row.get("x_coord_low") is not None:
            row["x_coord_low"] = row["x_coord_high"] = ""     # (printed: exact)
        if opts.errbars:
            row.update(error_bar_values(g, x_num if x_cat is None else None, y_num if y_cat is None else None,
                                        (bars or {}).get(si)))
        if SETTINGS.json:
            # (--json: the fields only the JSON output writes, kept apart
            # from the CSV's columns: output/jsonout.py)
            row["_j"] = point_extras(s, g, xc, yc, res, d, is_key, step)
    # graph by graph, in increasing x (a stable sort: rows with the same x
    # keep their drawing order)
    # (the sort keys kept beside the rows, not in them: a key per row stayed
    # with the rows to the end of the file - 40 MB on S1383762124002030)
    # (list.sort works out every key once, in list order, before it sorts:
    # the keys are read off in step - no index list, no second row list)
    # (x estimated between numeric categories only in a graph where some
    # point stands between them: points on the categories elsewhere keep
    # the label - 2014_JPL-State_of_SW_Jun-29-031's markers 0.01 year off)
    for gid, ests in estimates.items():
        if stands_between[gid]:
            for row, v, dg in ests:
                row.x_num, row.x_cat, row.x_digits = v, None, dg
    if any(g["x"].get("unread") or g["y"].get("unread") for g in graphs):
        rows, orders = _unread_scatters(graphs, rows, orders)
    keys = iter(orders)
    rows.sort(key=lambda r: (r.graph, next(keys)))
    # (boxes dodged by series are named by their slots first, which their
    # offsets tell; then touching boxes are written at their shared side)
    name_box_slots(rows)
    for row, col, moved in moves:
        if isinstance(moved, float):
            row[col] = moved    # (a number: its digits stay those of the row)
    return rows


_TOUCH_PT = 0.25       # boxes touch: their sides within 0.25 pt (ICSE24_Extrapolation-009)
_TOUCH_FRAC = 0.15     # or 15% of the box's width (ggplot2's dodge padding, 10%: a hairline between outlines)
_DODGE_REPEAT = 2      # dodged runs: one order of colours at 2 places or more (Energy-Efficient_GPU_AllocFreqMan-002)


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
        if s["shape"] in BOX_SHAPES and s not in legend:
            _d, g = locate(s)
            by_box.setdefault((id(g), s["idx"], s["rgb"]), []).append(s)
    # (graph, page axis) -> boxes as (centre, width, colour, points)
    lines: dict[tuple[int, str], list[tuple[float, float, RGB | None, list[Symbol]]]] = {}
    for (gid, _i, rgb), pts in by_box.items():
        if len(pts) < 2:
            continue
        xs, ys = [p["cx"] for p in pts], [p["cy"] for p in pts]
        if max(xs) - min(xs) <= 1e-6:
            lines.setdefault((gid, "x"), []).append((xs[0], pts[0]["size"], rgb, pts))
        elif max(ys) - min(ys) <= 1e-6:
            lines.setdefault((gid, "y"), []).append((ys[0], pts[0]["size"], rgb, pts))
    out: dict[int, tuple[str, float]] = {}
    for (_gid, axis), boxes in lines.items():
        boxes.sort(key=lambda b: b[0])
        def touch(a: tuple[float, float, Any, list[Symbol]], b: tuple[float, float, Any, list[Symbol]]) -> bool:
            return abs((b[0] - b[1] / 2) - (a[0] + a[1] / 2)) <= max(_TOUCH_PT, _TOUCH_FRAC * max(a[1], b[1]))
        runs: list[list[tuple[float, float, Any, list[Symbol]]]] = []
        joined: set[int] = set()     # (runs touching the run after them)
        for b in boxes:
            last = runs[-1][-1] if runs else None
            if last is not None and touch(last, b):
                if b[2] not in [q[2] for q in runs[-1]]:
                    runs[-1].append(b)
                    continue
                joined.add(len(runs) - 1)
            runs.append([b])
        # (dodging repeats one order of series at every place: a run whose
        # colours, in order, no other run has is a row of boxes that
        # simply touch, one per category - Energy-Efficient_GPU_
        # AllocFreqMan-002's 61 wide boxes, side by side)
        seen: dict[tuple[Any, ...], int] = {}
        for run in runs:
            key = tuple(b[2] for b in run)
            seen[key] = seen.get(key, 0) + 1
        # (and stands apart: space before and after each run - not a row
        # of touching boxes in alternating colours, Energy-Efficient_GPU_
        # AllocFreqMan-008's)
        for i, run in enumerate(runs):
            if len(run) < 2 or seen[tuple(b[2] for b in run)] < _DODGE_REPEAT or i in joined or i - 1 in joined:
                continue
            mid = ((run[0][0] - run[0][1] / 2) + (run[-1][0] + run[-1][1] / 2)) / 2
            for b in run:
                for p in b[3]:
                    out[id(p)] = (axis, mid)
    return out


_UNREAD_POINTS_MIN = 5   # a graph with an unread axis: a scatter plot of more than four points (the user's rule)
_POINT_SHAPES_NOT = ("bar", "line", "stem", "tick", "tile", "area", "errorbar", "band-upper", "band-lower")


def _unread_scatters(graphs: list[GraphOut], rows: list[Row], orders: list[XOrder]) -> tuple[list[Row], list[XOrder]]:
    """The rows of graphs with an axis that could not be read (graphs.
    unread) kept only for a scatter plot of more than four points: every
    row a marker, five of them or more, legend keys aside (the user asked
    for NA so; a panel of three points, or of bars, gives none)."""
    unread = {g["no"] for g in graphs if g["x"].get("unread") or g["y"].get("unread")}
    count: dict[int, int] = {}
    other: set[int] = set()
    for r in rows:
        if r.graph in unread and not r["legend_key"]:
            if r["symbol"] in _POINT_SHAPES_NOT or r["symbol"].startswith("box-"):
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
    v = float(text)
    last = 10.0 ** -len(text.partition(".")[2])
    tol = max(_PRINTED_FRAC * abs(v), last / 2, _PRINTED_AXIS_FRAC * span)
    if abs(measured - v) > tol:
        return None
    digits = text.lstrip("-").replace(".", "").lstrip("0")
    return v, max(len(digits), 1)


def _axis_span(g: GraphOut, orient: str) -> float:
    """The span of graph g's axis `orient` across its plot, in its units
    (0 when it has none)."""
    m = g["x"]["map"] if orient == "x" else g["y"]["map"]
    k = 0 if orient == "x" else 1
    lo, hi = map_value(m, g["rect"][k]), map_value(m, g["rect"][k + 2])
    return abs(hi - lo) if isinstance(lo, float) and isinstance(hi, float) else 0.0


def _printed_x(row: Row, printed: tuple[str, str], g: GraphOut) -> None:
    """Write a bar's printed value (and the bracketed one after it) as its
    x: the printed number alone where the measured x agrees with it
    (_agreed), else the measured x and then the printed number."""
    text, after = printed
    got = _agreed(row["x_coord"], text, _axis_span(g, "x"))
    if got is not None:
        row["x_coord"], row.x_digits = got
    else:
        row["x_printed"] = text
    if after:
        row["x_coord_2"] = _BRACKETED.sub(r"\1", after)


_BRACKETED = re.compile(r"^\((.*)\)$")   # "(166)": the number in brackets


_NO_VALUE = ("-", "\u2013", "\u2014")   # a cell printed with a dash holds no value
_PLAIN_NUMBER = re.compile(r"-?(?:\d+(?:\.\d*)?|\.\d+)")


def _printed_value(row: Row, s: Symbol, g: GraphOut, tile_span: float = 0.0) -> None:
    """A number printed on a bar or in a heat map's cell (its data label)
    is its value where the measured one agrees with it (_agreed): a bar's
    height (an upright bar's y, a lying one's x), a cell's colour-bar value;
    a number far from the measured value (a stacked segment's own size, a
    share) leaves it (the user asked for this: 2310.07991-003's license
    counts over the bars, 2604.07769v1-006's correlations in the cells).
    Bars written as ranges keep their ends."""
    text = str(s.get("label", "")).strip().replace("\u2212", "-")
    if s["shape"] == "tile" and text in _NO_VALUE:
        row["value"] = ""               # (a cell marked empty: 2610.03095v1-019's "-")
        return
    if s.get("cell") and row.get("value", "") == "":
        # (a framed cell with no colour bar: its number is its value -
        # 2510.06844v1-039's upper matrix, each cell's coefficient; its
        # lower one's four, "top,right,bottom,left": add_number_cells)
        if _PLAIN_NUMBER.fullmatch(text):
            row["value"] = float(text)
        elif all(_PLAIN_NUMBER.fullmatch(q) for q in text.split(",")):
            row["value"] = text
        return
    if not _PLAIN_NUMBER.fullmatch(text):
        return
    if s["shape"] == "tile":
        measured = row.get("value")
        if measured in (None, "") and _PLAIN_NUMBER.fullmatch(text):
            # (no colour bar to read the colour on: the number printed in
            # the cell is its value - 3030207.3030221-007's speedups over
            # 2x, rounded and printed, the key giving only ranges)
            row["value"] = float(text)
            return
        # (a colour read off a bar: within 5% of the values the tiles span
        # - near-white cells read coarsely, 2610.03095v1-019's .029 for .02)
        if isinstance(measured, float) and \
                (got := _agreed(measured, text, tile_span * _PRINTED_TILE_FRAC / _PRINTED_AXIS_FRAC)) is not None:
            row["value"] = got[0]
        return
    if g["rot"]:
        return
    col, ends = ("x_coord", ("x_base",)) if s.get("horizontal") else ("y_coord", ("y_floor", "y_base"))
    if not isinstance(row.get(col), float) or any(row.get(e, "") != "" for e in ends):
        return
    got = _agreed(row[col], text, _axis_span(g, col[0]))
    if got is None:
        return
    if col == "x_coord":
        row["x_coord"], row.x_digits = got
    else:
        row["y_coord"], row.y_digits = got
    if row.get(col + "_low", "") != "":
        row[col + "_low"] = row[col + "_high"] = ""       # (printed: exact)


# the profile accuracy a symbol's digits follow: line vertices and bar ends
# (and their kin) apart from markers (producers.resolution)
_ACCURACY_KIND = {"line": "line", "bar": "bar", "stem": "bar", "area": "line",
                  "band-upper": "line", "band-lower": "line"}


# shapes that stand at their category, not between categories: never given
# an estimated number on a category axis of numbers
_AT_CATEGORY_SHAPES = ("bar", "tile", "area", "band-upper", "band-lower", "errorbar", "tick")
_DENSE_BARS = 2  # bars in more places than twice the categories: each between them by its own number


def _dense_bars(g: GraphOut, symbols: list[Symbol], known: dict[int, bool]) -> bool:
    """Do graph g's upright bars of one colour stand in more places than
    twice its x categories?  (Bars dodged by series are no histogram:
    3030207.3030221-007's four series at five sizes, 20 places, each colour
    at five.)  (Cached in `known` by graph.)"""
    if id(g) not in known:
        x0, y0, x1, y1 = g["rect"]
        places: dict[object, set[float]] = {}
        for s in symbols:
            if s["shape"] == "bar" and not s.get("horizontal") and x0 <= s["cx"] <= x1 and y0 <= s["cy"] <= y1:
                rgb = s.get("rgb")
                places.setdefault(tuple(rgb) if rgb is not None else None, set()).add(round(s["cx"], 1))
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


