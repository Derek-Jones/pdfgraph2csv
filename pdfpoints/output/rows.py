"""Output rows: each reported symbol mapped through its graph's axes (or,
for a graph with two scales, through the one its series uses), with the
significant digits its coordinates justify and, with --errbars, the ends of
its error bars."""

from __future__ import annotations

import bisect
import math
import re
from collections.abc import Iterable, Mapping
from collections.abc import Set as AbstractSet
from typing import TYPE_CHECKING, Any, Literal

from ..charts import BOX_SHAPES
from ..charts.finance import PRICE_SHAPES
from ..colours import color_name
from ..context import SETTINGS
from ..geometry import overlap_area, rect_area
from ..graphs import clip_graph, graph_locator
from ..graphs.twin_axes import both_x_scales, twin_key, twin_view
from ..marks.symbols import LINE_SHAPES
from ..model import Axis, AxisMap, Drawn, GraphOut, Legend, LinearMap, Symbol, text_of
from ..producers import resolution
from ..producers.recorded import tool_accuracy
from ..scales import (
    axis_reading,
    category_slot_number,
    map_number,
    map_value,
    nominal_rank,
    value_digits,
)
from ..scope import PageCache
from ..text.items import category_ranges, parse_range, range_text, range_unit

if TYPE_CHECKING:
    from ..charts.errbars import ErrorBars
    from ..naming.legend.namer import SeriesNamer
    from ..options import Options
    from ..page import Page


_EXP_TEXT = re.compile(r"(?:^[+-]?|[x\u00d7*])10\^|\d[eE][+-]?\d")
_EXP_SHARE = 0.5   # an axis in exponent form: half its labels or more written so


def exponent_labels(a: Axis) -> bool:
    """Whether an axis's labels are written in exponent form ("10^154",
    "2x10^3", "1e-5"): half of them or more (a log axis may write "1" and
    "10" plainly).  Its values are then written in exponent form too
    (dm-book-433, at the user's request).  Memoised on the axis."""
    got = a.get("exp_labels")
    if got is None:
        texts = [text_of(t).replace(" ", "").replace("\u2212", "-") for _, t in a.get("labels") or ()]
        got = bool(texts) and sum(1 for x in texts if _EXP_TEXT.search(x)) >= _EXP_SHARE * len(texts)
        a["exp_labels"] = got
    return got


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
            s.get("cell"):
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


def symbol_size(s: Symbol) -> float:
    """--sizesymbol: the size of a point's marker in PDF points (1/72 inch):
    the diameter of a circle, the average edge length of a box (the mean of
    its bounding box's width and height, which other shapes use too).
    Shapes recorded without their box (crossing strokes, glyph markers,
    bars, line vertices) give their 'size': the larger side, a bar's
    width, 0."""
    w, h = s.get("w"), s.get("h")
    if w is None or h is None:
        return s["size"]
    return (w + h) / 2


_RANGE_CACHE: PageCache[int, tuple[AxisMap, dict[str, tuple[float, float]] | None, str | None]] = PageCache()


def range_category(m: AxisMap, cat: str) -> str:
    """A category of a nominal axis whose labels all name ranges of values
    (text.items.category_ranges) written "min,max"; any other category as
    it is.  A category that is no label (a group between labels named by
    text.grouplabels.unlabelled_groups) is read with the labels' unit."""
    if m["kind"] != "nominal" or not cat:
        return cat
    hit = _RANGE_CACHE.get(id(m))
    if hit is None or hit[0] is not m:
        names = [str(n) for _, n in m["ticks"]]
        units = {u for u in (range_unit(n) for n in names) if u}
        hit = (m, category_ranges(names), units.pop() if len(units) == 1 else None)
        _RANGE_CACHE[id(m)] = hit
    ranges, unit = hit[1], hit[2]
    if ranges is None:
        return cat
    r = ranges.get(cat) or parse_range(cat, unit)
    return range_text(r) if r is not None else cat


def make_rows(pno: int, graphs: list[GraphOut], symbols: list[Symbol], legend: Legend, namer: SeriesNamer, opts: Options, bars: dict[int, ErrorBars] | None = None, drawn: dict[int, Drawn] | None = None, *, page: Page) -> list[Row]:
    """One output row per reported symbol (with the ends of its error bars,
    `bars` from find_error_bars, when --errbars is given), graph by graph
    and, within a graph, in increasing order of x.  `drawn`: the Drawn of
    the path of each drawing step, for a symbol's resolution and scale when
    it has none of its own."""
    rows: list[Row] = []
    orders: list[tuple[int, Any]] = []     # each row's sort key along x
    keys_seen = set()
    accuracies: dict[tuple[int, float | None, float, str], float | None] = {}   # (id of graph, res, scale, kind) -> producers.resolution
    keyed = legend_looks(legend)
    unturn = page.unturn if page.turn else None     # (a page read turned: back to PDF points)
    locate = graph_locator(graphs, page=page)
    # id(graph) -> [a point stands between categories, [(row, number, digits)]]
    between: dict[int, list[Any]] = {}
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
        est = numeric_category_value(g["x"]["map"], xc) \
            if x_cat is not None and not is_key and s["shape"] not in _AT_CATEGORY_SHAPES and \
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
        if x_cat is not None and g["x"]["map"]["kind"] == "nominal":
            x_cat = range_category(g["x"]["map"], x_cat)
        if y_cat is not None and g["y"]["map"]["kind"] == "nominal":
            y_cat = range_category(g["y"]["map"], y_cat)
        if g.get("facet"):
            # a cell of a facet grid: its category joined to the names of
            # its column and row ("win,all,cooperative"; graphs/facets.py)
            if g["x"]["map"]["kind"] == "nominal" and x_cat is not None:
                # (with the bar's series between: "ACT,Core,A. Semantic
                # Similarity (§7.1.1)" - titled_facet_rows)
                mid = [series] if g["facet"].get("series") and series and s["shape"] == "bar" else []
                x_cat = ",".join([x_cat] + mid + g["facet"]["names"])
            elif g["y"]["map"]["kind"] == "nominal" and y_cat is not None:
                y_cat = ",".join([y_cat] + g["facet"]["names"])
            elif g["facet"]["names"]:
                # (no category to carry them: the panel's names go with the
                # series - 460-066's lattice of scatter plots, "Mokotow")
                series = ",".join(([series] if series else []) + g["facet"]["names"])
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
        if (grp := s.get("x_group", "")) != "":
            extra["x_group"] = grp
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
        if est is not None and x_cat is not None and s.get("x_category") is None and s.get("x_value") is None \
                and not g.get("facet"):
            between.setdefault(id(g), [False, []])
            between[id(g)][0] |= est[2] > _BETWEEN_FRAC
            between[id(g)][1].append((row, est[0], value_digits(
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
        for col, cv in label_tick_ranges(g, xc, yc).items():
            if cv != "":
                row[col] = cv
        if unsure == "y" and y_num is not None:
            yp = map_value(g["y2"]["map"], yc)
            row["y_pair"] = yp
            row["y_pair_digits"] = value_digits(g["y2"]["map"], yp if isinstance(yp, float) else None, d_res, d_least, guard=d_guard)
        if (both or unsure == "x") and x_num is not None:
            # (both scales' readings, bottom first: "38.5,2.31")
            xp2 = map_value(g["x2"]["map"], xc)
            row["x_pair"] = xp2
            row["x_pair_digits"] = value_digits(g["x2"]["map"], xp2 if isinstance(xp2, float) else None, d_res, d_least, guard=d_guard)
        elif x_num is not None and (xp := pair_value(g["x"], xc)) is not None:
            # written with x: "50,71" (cli.x_cell), with the digits the
            # positions resolve on its own scale
            row["x_pair"] = xp[0]
            row["x_pair_digits"] = value_digits(LinearMap(kind="linear", a=xp[1], b=0.0, n=0, resid=0.0, range=0.0), xp[0], d_res, d_least, guard=d_guard)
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
    for far, ests in between.values():
        if far:
            for row, v, dg in ests:
                row.x_num, row.x_cat, row.x_digits = v, None, dg
    keys = iter(orders)
    rows.sort(key=lambda r: (r.graph, next(keys)))
    return rows


# columns a row leaves out when empty (the CSV writes "" for a missing
# one): most rows have none of them
OPTIONAL_COLUMNS = frozenset((
    "z_coord", "y_pair", "label", "confidence", "x_group", "value", "axis", "y_base",
    "x_coord_low", "x_coord_high", "y_coord_low", "y_coord_high",
    "x_low", "x_high", "y_low", "y_high"))


class Row:
    """One output row, read and written like a dict.  The columns every row
    has are slots, the others (empty optional columns left out) in a small
    dict made only when needed: a dict of 27 keys took 800 bytes a row, a
    row of slots 170 (Eljabri-PhD-155: 78 000 vertices of R curves, 62 MB
    of rows).  x_base is a slot too, though optional: every bar of a chart
    of horizontal bars has one, and a dict for it alone took 200 bytes a
    row (discrate-041-43: 720 000 bars).

    x and y are each kept as two typed fields, a number (`x_num`) or a
    category's name (`x_cat`), one of them set; row["x_coord"] reads and
    writes whichever it is, as the CSV writer and the chart steps do."""

    FIELDS = ("page", "graph", "symbol", "x_num", "x_cat", "y_num", "y_cat", "x_digits", "y_digits",
              "color", "color_hex", "series", "rotation", "symbol_size", "legend_key",
              "pdf_x", "pdf_y", "x_base")
    __slots__ = FIELDS + ("_extra",)
    _SLOT = frozenset(FIELDS)
    # the dict keys and their places among the keys (keys(): x_coord where x_num is)
    _KEYS = ("page", "graph", "symbol", "x_coord", "y_coord", "x_digits", "y_digits",
             "color", "color_hex", "series", "rotation", "symbol_size", "legend_key",
             "pdf_x", "pdf_y", "x_base")

    page: int
    graph: int
    symbol: str
    x_num: float | None        # x as a number (NaN: no reading), or None for a category
    x_cat: str | None          # x as a category's name, or None for a number
    y_num: float | None
    y_cat: str | None
    x_digits: int
    y_digits: int
    color: str
    color_hex: str
    series: str
    rotation: float
    symbol_size: float
    legend_key: int
    pdf_x: float
    pdf_y: float
    x_base: float | str

    def __init__(self, values: Mapping[str, Any] | Row | Iterable[tuple[str, Any]] = ()) -> None:
        self._extra: dict[str, Any] | None = None
        self.update(values)

    @classmethod
    def new(cls, page: int, graph: int, symbol: str,
            x_num: float | None, x_cat: str | None, y_num: float | None, y_cat: str | None,
            x_digits: int, y_digits: int, color: str, color_hex: str, series: str,
            rotation: float, symbol_size: float, legend_key: int, pdf_x: float, pdf_y: float,
            extra: dict[str, Any] | None) -> Row:
        """A row made straight from its typed fields (make_rows: a dict per
        row read back through update() took a fifth of the time of S1383762124002030's
        472 000 rows).  x and y each come as a number or a category's name,
        never merged.  `extra`: the optional columns that are not empty, in
        the order they are written."""
        r = cls.__new__(cls)
        r._extra = extra or None
        r.page, r.graph, r.symbol = page, graph, symbol
        r.x_num, r.x_cat, r.y_num, r.y_cat = x_num, x_cat, y_num, y_cat
        r.x_digits, r.y_digits = x_digits, y_digits
        r.color, r.color_hex, r.series = color, color_hex, series
        r.rotation, r.symbol_size, r.legend_key = rotation, symbol_size, legend_key
        r.pdf_x, r.pdf_y = pdf_x, pdf_y
        return r

    def pack(self) -> tuple[Any, ...]:
        """The row as a tuple of plain values, for the page spill
        (output/spill.py): its fields, whether x_base is set and its value,
        and the optional columns.  Row.unpack makes the same row again."""
        try:
            core = (self.page, self.graph, self.symbol, self.x_num, self.x_cat, self.y_num, self.y_cat,
                    self.x_digits, self.y_digits, self.color, self.color_hex, self.series, self.rotation,
                    self.symbol_size, self.legend_key, self.pdf_x, self.pdf_y)
        except AttributeError:
            # (a row made field by field, some fields never set: radial rows)
            return (None, {f: getattr(self, f) for f in Row.FIELDS if hasattr(self, f)}, self._extra)
        try:
            return (core, True, self.x_base, self._extra)
        except AttributeError:
            return (core, False, None, self._extra)

    @classmethod
    def unpack(cls, t: tuple[Any, ...]) -> Row:
        """The row Row.pack gave `t` for."""
        r = cls.__new__(cls)
        core = t[0]
        if core is None:
            for k, v in t[1].items():
                setattr(r, k, v)
            r._extra = t[2]
            return r
        (r.page, r.graph, r.symbol, r.x_num, r.x_cat, r.y_num, r.y_cat, r.x_digits, r.y_digits, r.color,
         r.color_hex, r.series, r.rotation, r.symbol_size, r.legend_key, r.pdf_x, r.pdf_y) = core
        if t[1]:
            r.x_base = t[2]
        r._extra = t[3]
        return r

    def x_value(self) -> float | None:
        """x as a number, or None when it is a category."""
        return getattr(self, "x_num", None)

    def x_category(self) -> str | None:
        """x as a category's name, or None when it is a number."""
        return getattr(self, "x_cat", None)

    def _coord(self, axis: str) -> float | str:
        """row["x_coord"] / row["y_coord"]: the number or the name."""
        cat = getattr(self, axis + "_cat", None)
        if cat is not None:
            c: str = cat
            return c
        num: float | None = getattr(self, axis + "_num", None)
        if num is None:
            raise KeyError(axis + "_coord")
        return num

    def _set_coord(self, axis: str, v: float | str) -> None:
        if isinstance(v, str):
            setattr(self, axis + "_cat", v)
            setattr(self, axis + "_num", None)
        else:
            setattr(self, axis + "_num", v)
            setattr(self, axis + "_cat", None)

    def __getitem__(self, k: str) -> Any:
        if k in Row._SLOT:
            try:
                return getattr(self, k)
            except AttributeError:
                raise KeyError(k) from None
        if k == "x_coord" or k == "y_coord":
            try:
                return self._coord(k[0])
            except (KeyError, AttributeError):
                raise KeyError(k) from None
        if self._extra is None or k not in self._extra:
            raise KeyError(k)
        return self._extra[k]

    def __setitem__(self, k: str, v: Any) -> None:
        if k in Row._SLOT:
            setattr(self, k, v)
        elif k == "x_coord" or k == "y_coord":
            self._set_coord(k[0], v)
        elif k in OPTIONAL_COLUMNS and isinstance(v, str) and v == "":
            if self._extra:
                self._extra.pop(k, None)
        else:
            if self._extra is None:
                self._extra = {}
            self._extra[k] = v

    def __contains__(self, k: str) -> bool:
        try:
            self[k]
        except KeyError:
            return False
        return True

    def get(self, k: str, default: Any = None) -> Any:
        # (slots first, without the exception of a missing key: millions of
        # cells read - RAPL_in_Action_Experiences-023's 164 000 rows)
        if k in Row._SLOT:
            return getattr(self, k, default)
        if k == "x_coord" or k == "y_coord":
            cat = getattr(self, k[0] + "_cat", None)
            if cat is not None:
                return cat
            num = getattr(self, k[0] + "_num", None)
            return default if num is None else num
        ex = self._extra
        return ex.get(k, default) if ex else default

    def update(self, values: Mapping[str, Any] | Row | Iterable[tuple[str, Any]]) -> None:
        slot = Row._SLOT
        pairs: Iterable[tuple[str, Any]] = values.items() if isinstance(values, (Mapping, Row)) else values
        for k, v in pairs:
            if k in slot:
                setattr(self, k, v)
            elif k == "x_coord":          # (as _set_coord, inline: every row has them)
                if isinstance(v, str):
                    self.x_cat, self.x_num = v, None
                else:
                    self.x_num, self.x_cat = v, None
            elif k == "y_coord":
                if isinstance(v, str):
                    self.y_cat, self.y_num = v, None
                else:
                    self.y_num, self.y_cat = v, None
            else:
                self[k] = v

    def keys(self) -> list[str]:
        return [k for k in Row._KEYS if k in self] + list(self._extra or ())

    def items(self) -> list[tuple[str, Any]]:
        return [(k, self[k]) for k in self.keys()]

    def __repr__(self) -> str:
        return f"Row({dict(self.items())!r})"


_MARKER_SHAPES = ("circle", "square", "triangle", "diamond", "plus", "cross", "star", "asterisk", "pentagon",
                  "hexagon", "polygon", "ring", "rectangle")


def marker_offset(s: Symbol, g: GraphOut, page: Page) -> tuple[float, float] | None:
    """The page-point offset of a marker's centre, as read, from its point,
    for the producer of its graph and its symbol (producers.profiles:
    measured by pdf-habits.sh as a share of the marker's size, the larger
    of its width and height); None when none was measured, for other
    kinds of symbol, and on a page read turned or a graph turned (the
    offsets are in the page's own directions)."""
    prof = g.get("producer")
    if prof is None or s["shape"] not in _MARKER_SHAPES or page.turn or g["rot"]:
        return None
    o = prof.marker_offset(s["shape"])
    if o is None:
        return None
    size = max(s.get("w") or 0.0, s.get("h") or 0.0) or (s.get("size") or 0.0)
    return (o[0] * size, o[1] * size) if size > 0 else None


_UNC_DIGITS = 2      # an uncertainty written to 2 significant digits
# the profile accuracy a symbol's digits follow: line vertices and bar ends
# (and their kin) apart from markers (producers.resolution)
_ACCURACY_KIND = {"line": "line", "bar": "bar", "stem": "bar", "area": "line",
                  "band-upper": "line", "band-lower": "line"}


def value_uncertainty(a: Axis, c: float, res: float | None) -> float | None:
    """The +- of a value read at page position `c` on axis `a`, in data
    units: the spread of the axis's tick positions and the resolution of
    the point's coordinates (page points, added in quadrature) times the
    scale's slope there, plus the scale fit's largest residual (linear: a
    share of the labels' range; log: of their log range).  None on a
    category axis or where the scale gives no number."""
    m = a.get("map")
    if not m or m["kind"] in ("nominal", "piecewise"):
        return None
    try:
        lo, hi, v = map_number(m, c - 0.5), map_number(m, c + 0.5), map_number(m, c)
    except (ValueError, OverflowError, ZeroDivisionError):
        return None
    if not all(math.isfinite(t) for t in (lo, hi, v)):
        return None
    u_page = math.hypot(a.get("tick_unc") or 0.0, res or 0.0)
    u = abs(hi - lo) * u_page
    if m["kind"] == "linear":
        u += m["resid"] * m["range"]
    elif m["kind"] == "log":
        u += abs(v) * math.log(10) * m["resid"] * m["range"]
    if u <= 0:
        return 0.0
    return float(f"{u:.{_UNC_DIGITS}g}")


def point_extras(s: Symbol, g: GraphOut, xc: float, yc: float, res: float | None, d: float,
                 key: bool, step: float | None = None) -> dict[str, Any]:
    """--json: a point's fields that only the JSON output writes (see
    docs/json-output.txt): filled or open, its uncertainties, a bar's or
    tile's size in data units, its two colours, hatched, a picture, a
    printed value's text, its distance outside the plot, whether its
    marker is cut by the plot's edge, its drawing step and rank.  `step`:
    the page step the position is good to by its producer's measured
    accuracy (producers.resolution), when known: the uncertainties are
    then of that step where it is coarser than the coordinates'."""
    out: dict[str, Any] = {"d": d, "res": res, "idx": s.get("idx")}
    if s["shape"] not in ("bar", "line", "stem", "tick", "tile", "errorbar", "area", "band-upper", "band-lower") \
            and s["shape"] not in BOX_SHAPES and s["shape"] not in PRICE_SHAPES and s["shape"] not in LINE_SHAPES:
        out["filled"] = bool(s.get("filled"))
    if not key:
        pos = max(res or 0.0, step or 0.0) or None
        out["x_unc"] = value_uncertainty(g["x"], xc, pos)
        out["y_unc"] = value_uncertainty(g["y"], yc, pos)
    w, h = s.get("w"), s.get("h")
    if w and h and s["shape"] in ("bar", "tile"):
        ww, hh = (h, w) if g["rot"] else (w, h)
        for name, a, c, size in (("width", g["x"], xc, ww), ("height", g["y"], yc, hh)):
            m = a.get("map")
            if m and m["kind"] not in ("nominal", "piecewise"):
                out[name] = abs(map_number(m, c + size / 2) - map_number(m, c - size / 2))
    if s.get("paint_rgb") is not None:
        out["fill_hex"] = color_name(s["paint_rgb"])[1]
    if s.get("outline_rgb") is not None:
        out["outline_hex"] = color_name(s["outline_rgb"])[1]
    if s.get("hatched"):
        out["hatched"] = 1
    if s.get("image") or s.get("picture"):
        out["picture"] = 1
    if s.get("x_text"):
        out["x_text"] = s["x_text"]
    if s.get("x_rank") is not None:
        out["rank"] = s["x_rank"]
    # a marker cut by the plot's edge: its middle inside, its extent across
    x0, y0, x1, y1 = g["rect"]
    r = (s.get("size") or 0.0) / 2
    if r > 0 and d <= 1e-6 and (s["cx"] - r < x0 or s["cx"] + r > x1 or s["cy"] - r < y0 or s["cy"] + r > y1):
        out["clipped"] = 1
    return out


def _x_num(r: Row) -> float:
    """A row's x as the number it is (name_box_slots: rows of a numeric x)."""
    v = r.x_value()
    assert v is not None, "a box's x is a number"
    return v


def label_tick_ranges(g: GraphOut, xc: float, yc: float) -> dict[str, Any]:
    """x_coord_low ... y_coord_high: where a value read against an axis
    whose ticks are its label centres (no tick marks) may really lie - the
    page position give or take the axis's uncertainty, mapped through it;
    "" for an axis with tick marks."""
    out: dict[str, Any] = {}
    axis: Literal["x", "y"]
    for axis, c in (("x", xc), ("y", yc)):
        a = g[axis]
        unc = a.get("tick_unc")
        lo: float | None = None
        hi: float | None = None
        if unc is not None:
            ends = [v for v in (map_value(a["map"], c - unc), map_value(a["map"], c + unc)) if isinstance(v, float)]
            if len(ends) == 2:
                lo, hi = min(ends), max(ends)
        # ("" for an axis with tick marks: an empty cell)
        out[axis + "_coord_low"] = "" if lo is None else lo
        out[axis + "_coord_high"] = "" if hi is None else hi
    return out


_RIDGE_DECIMALS = 4  # a ridge's height written to 1e-4 of the baselines' spacing


def ridge_height(h: float) -> str:
    """A ridge's height (in units of the baselines' spacing) as written:
    to 1e-4 of the spacing (a fraction of a point at most: a relative
    height, its tails as near 0 as the coordinates' rounding), trailing
    zeros dropped."""
    t = (f"{h:.{_RIDGE_DECIMALS}f}").rstrip("0").rstrip(".")
    return "0" if t in ("", "-0") else t


def unsure_pair(g: GraphOut, series: str) -> str:
    """"y" (or "x") when a graph has a second y (x) scale, both numeric,
    and the series' scale is not known (graphs.twin_axes: no legend label
    or axis title tells): its points are read on both scales and written
    "left,right" ("bottom,top"), as both_x_scales writes x - the user asked
    so for 2605.01575v1-024's thirteen IPC (left) and percent (right)
    plots.  "" otherwise."""
    if "twin" not in g or g.get("rot") or series not in g.get("twin_unsure", ()):
        return ""
    if "y2" in g:
        first, second, k = g["y"], g["y2"], "y"
    elif "x2" in g:
        first, second, k = g["x"], g["x2"], "x"
    else:
        return ""
    if first["map"]["kind"] == "nominal" or second["map"]["kind"] == "nominal":
        return ""
    return k


# shapes that stand at their category, not between categories: never given
# an estimated number on a category axis of numbers
_AT_CATEGORY_SHAPES = ("bar", "tile", "area", "band-upper", "band-lower", "errorbar", "tick")

_PLAIN_NUMBER = re.compile(r"[-\u2212]?\d+(?:\.\d+)?")
_NUMERIC_CATEGORIES_MIN = 3   # labels needed (numbers, in order) before x is estimated between them
_BETWEEN_FRAC = 0.25          # a point this share of the label spacing from every label stands between categories

# id(mapping) -> (mapping, [(position, number)] or None): every point of the
# axis is looked up
_NUMERIC_NOMINAL: PageCache[int, tuple[Any, list[tuple[float, float]] | None]] = PageCache()


def numeric_category_value(m: AxisMap, c: float) -> tuple[float, float, float] | None:
    """On a category axis whose labels are all plain numbers, strictly
    increasing or decreasing along it, at least _NUMERIC_CATEGORIES_MIN
    distinct ones: the number at page position c, interpolated linearly
    between the centres of the two nearest labels taken as ticks (on from
    the outer two beyond them), and how fast it changes there (per page
    unit), and its distance from the nearest label centre as a share of
    the spacing there.  None on any other axis."""
    if m["kind"] != "nominal":
        return None
    entry = _NUMERIC_NOMINAL.get(id(m))
    if entry is None or entry[0] is not m:
        first: dict[float, float] = {}
        pts: list[tuple[float, float]] | None = []
        for p, label in m["ticks"]:
            t = label.strip()
            if not _PLAIN_NUMBER.fullmatch(t):
                pts = None
                break
            first.setdefault(p, float(t.replace("\u2212", "-")))
        if pts is not None:
            pts = sorted(first.items())
            vs = [v for _, v in pts]
            steps = [b - a for a, b in zip(vs, vs[1:])]
            if len(pts) < _NUMERIC_CATEGORIES_MIN or not (all(d > 0 for d in steps) or all(d < 0 for d in steps)):
                pts = None
        entry = _NUMERIC_NOMINAL[id(m)] = (m, pts)
    pts = entry[1]
    if pts is None:
        return None
    k = bisect.bisect_left([p for p, _ in pts], c)
    k = min(max(k, 1), len(pts) - 1)
    (p0, v0), (p1, v1) = pts[k - 1], pts[k]
    slope = (v1 - v0) / (p1 - p0)
    return v0 + slope * (c - p0), slope, min(abs(c - p0), abs(c - p1)) / (p1 - p0)


def pair_value(a: Axis, c: float) -> tuple[float, float] | None:
    """The second number of an axis whose labels each pair their value with
    one in brackets ("50% (71)": the share and the total amount of
    2604.19400v1-015's x labels), at page position c: the bracketed
    numbers interpolated linearly between the two nearest labels (on from
    the outer two beyond them) - a point between labelled ticks gets an
    estimate, as no label gives its number) and how fast it changes there
    (per page unit).  None unless every label of the axis (two or more)
    has one."""
    labels = a.get("labels") or []
    # (a Text's pair: a Blob has none; the test stops at the first label
    # without one, as it runs for every row)
    if len(labels) < 2 or not all(isinstance(tx.get("pair"), (int, float)) for _, tx in labels):
        return None
    pts = sorted((p, float(v)) for (p, _), tx in labels if isinstance(v := tx.get("pair"), (int, float)))
    k = bisect.bisect_left([p for p, _ in pts], c)
    k = min(max(k, 1), len(pts) - 1)
    (p0, v0), (p1, v1) = pts[k - 1], pts[k]
    if p1 == p0:
        return v0, 0.0
    slope = (v1 - v0) / (p1 - p0)
    return v0 + slope * (c - p0), slope


_SYMBOL_NAMES: dict[tuple[bool, str], str] = {}


def _symbol_name(filled: bool, shape: str) -> str:
    """"filled-circle", "open-square", ...: one string per name, shared by
    the rows (a string made for each row took 25 MB for the 472 000 rows of
    S1383762124002030's page 9)."""
    name = _SYMBOL_NAMES.get((filled, shape))
    if name is None:
        name = _SYMBOL_NAMES[(filled, shape)] = ("filled-" if filled else "open-") + shape
    return name


_RANK_ORDERS: dict[int, tuple[int, int]] = {}


def x_order(m: AxisMap, c: float, x_num: float | None, x_cat: str | None) -> tuple[int, Any]:
    """Sort key of a row's x value (a number or a category): numbers in
    increasing order (not-a-number last), the categories of a category
    axis in their order along it (one key per category, shared by its
    rows: 26 MB of keys for the 472 000 rows of S1383762124002030's page
    9), any other category by its name."""
    if m["kind"] == "nominal":
        rank = nominal_rank(m, c)
        key = _RANK_ORDERS.get(rank)
        if key is None:
            key = _RANK_ORDERS[rank] = (1, rank)
        return key
    if x_cat is not None:
        return (0, x_cat)
    if x_num is None or math.isnan(x_num):
        return (2, 0.0)
    return (0, x_num)


def error_bar_values(g: GraphOut, x: float | None, y: float | None, bar: ErrorBars | None) -> dict[str, Any]:
    """x_low, x_high, y_low, y_high of a point from its error bars (page
    coordinates) mapped through its graph's axes; "" where it has no bar
    in that direction.  A side without a bar is the point's own value
    (`x`, `y`: None for a category - no range then).  In a turned graph a
    vertical bar on the page gives the data x range."""
    out: dict[str, Any] = {"x_low": "", "x_high": "", "y_low": "", "y_high": ""}
    if not bar:
        return out
    # page direction of each data axis: "v" (along page y) or "h"
    dirs: tuple[tuple[Literal["x", "y"], str], ...] = \
        (("x", "v"), ("y", "h")) if g["rot"] else (("x", "h"), ("y", "v"))
    for axis, k in dirs:
        ends = bar.get(k)
        m = g[axis]["map"]
        if ends is None or m["kind"] == "nominal":
            continue
        own = x if axis == "x" else y
        vals = [map_number(m, e) if e is not None else own for e in ends]
        nums = [v for v in vals if v is not None]
        if len(nums) == len(vals):
            out[axis + "_low"], out[axis + "_high"] = min(nums), max(nums)
    return out


_SLOTS_MIN = 4       # box slots named with 4 boxes or more
_SLOT_TOL = 0.03     # slots match within 0.03
_SLOTS_FILLED = 3    # a blank slot among 3 or more
_SLOT_CENTRE = 0.02  # centres on a slot within 0.02


def name_box_slots(rows: list[Row]) -> None:
    """Box plots dodged by series (ggplot: one box per series side by side
    at each category, always in the same order) give each series a slot,
    the same offset from the category's position.  Seongmin-PhD-044's ORBS
    boxes of no height are drawn without their fill, only the dark outline,
    and name no series by colour: a box with no name takes the one name of
    the named boxes in its slot (offsets within 0.03 of the category
    spacing's unit); when one slot of three or more (two boxes or more in
    each) has no named box and one series name of the page's box plots is
    used by no other slot, the slot is that series.  Then an unnamed point standing on a
    box's centre line (within 0.02; an outlier) takes the box's name, when
    one box only is there."""
    page_names = {}
    for r in rows:
        if r["symbol"] in BOX_SHAPES and r["series"] and not r["legend_key"]:
            page_names.setdefault(r["page"], set()).add(r["series"])
    by_graph = {}
    for r in rows:
        if r["legend_key"] or r.x_value() is None:
            continue
        by_graph.setdefault((r["page"], r["graph"]), []).append(r)
    for rs in by_graph.values():
        boxes = [r for r in rs if r["symbol"] == "box-median"]
        if len(boxes) < _SLOTS_MIN:
            continue
        # slots: offsets from the nearest whole category position
        # (each slot's offset, and its rows, side by side)
        offsets: list[float] = []
        members_of: list[list[Row]] = []
        for r in boxes:
            o = _x_num(r) - round(_x_num(r))
            for n, so in enumerate(offsets):
                if abs(so - o) <= _SLOT_TOL:
                    members_of[n].append(r)
                    break
            else:
                offsets.append(o)
                members_of.append([r])
        rename: dict[float, str] = {}
        slot_name: list[str | None] = []
        for members in members_of:
            names = {r["series"] for r in members if r["series"]}
            slot_name.append(names.pop() if len(names) == 1 else None)
        # one slot with no name, one of the page's box names unused here:
        # the slot is that series (Seongmin-PhD-044's ORBS slot, all its
        # boxes flat in the deleted-lines panels)
        blank = [k for k, nm in enumerate(slot_name) if nm is None]
        if len(blank) == 1 and len(members_of) >= _SLOTS_FILLED and \
                all(len(ms) >= 2 for ms in members_of):
            left = page_names.get(rs[0]["page"], set()) - set(slot_name)
            if len(left) == 1 and not any(r["series"] for r in members_of[blank[0]]):
                slot_name[blank[0]] = left.pop()
        for members, nm in zip(members_of, slot_name):
            if nm:
                for r in members:
                    if not r["series"]:
                        rename[round(_x_num(r), 9)] = nm
        if rename:
            for r in rs:
                if r["symbol"] in BOX_SHAPES and not r["series"]:
                    r["series"] = rename.get(round(_x_num(r), 9), "")
        centres = [(_x_num(r), r["series"]) for r in boxes
                   if r["series"] or round(_x_num(r), 9) in rename]
        centres = [(x, s or rename[round(x, 9)]) for x, s in centres]
        for r in rs:
            if r["symbol"] in BOX_SHAPES or r["series"]:
                continue
            on = {s for x, s in centres if abs(x - _x_num(r)) <= _SLOT_CENTRE}
            if len(on) == 1:
                r["series"] = on.pop()
