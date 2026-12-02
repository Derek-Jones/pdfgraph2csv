"""Output rows: each reported symbol mapped through its graph's axes (or,
for a graph with two scales, through the one its series uses), with the
significant digits its coordinates justify and, with --errbars, the ends of
its error bars."""

import math

from ..colours import color_name
from ..geometry import overlap_area, rect_area
from ..graphs import clip_graph, graph_for_symbol
from ..scales import category_slot_value, map_value, nominal_rank
from ..charts import BOX_SHAPES
from ..marks.symbols import LINE_SHAPES
from ..graphs.twin_axes import twin_key, twin_view
from ..read.tools import tool_accuracy


def value_digits(m, v, res, least=6, most=15, guard=1):
    """Significant digits to write a value with: the digits the PDF's
    coordinates resolve (one unit of their last decimal, carried through the
    axis mapping) and `guard` more (one: rounding the output adds at most a
    tenth of that resolution); never fewer than `least`.  With the
    accuracy of the program that drew the graph (tools.tool_accuracy) the
    digits are just those it resolves, at least one."""
    if res is None or not isinstance(v, float) or not math.isfinite(v) or v == 0:
        return least
    kind = m["kind"]
    if kind == "log":
        rv = abs(v) * math.log(10) * abs(m["a"]) * res
    elif kind in ("linear", "piecewise"):
        rv = max(abs(m["a"]), abs(m.get("a2", 0.0))) * res
    else:
        return least
    if not rv > 0:
        return least
    sig = math.floor(math.log10(abs(v))) - math.floor(math.log10(rv)) + 1 + guard
    return max(least, min(most, sig))


def legend_looks(symbols, legend):
    """(shape, colour) of the legend keys: markers that look like a key."""
    return {(symbols[i]["shape"], color_name(symbols[i]["rgb"])[1]) for i in legend}


_MARKER_MAX_PT = 3.5    # markers up to 3.5 pt are reported in any plot
_MARKER_MAX_SIDE = 0.4  # (or 0.4 of a small plot's side)
_KEY_MAX_SIDE = 0.25    # a bigger legend-like marker up to a quarter of the side


def marker_sized(s, g, opts, keyed=frozenset()):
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
    if s["shape"] in ("bar", "line", "stem", "tick", "errorbar", "tile") or s["shape"] in BOX_SHAPES or \
            s.get("cell"):
        return True
    x0, y0, x1, y1 = g["rect"]
    side = min(x1 - x0, y1 - y0)
    if s["size"] <= max(opts.max_frac * side, min(_MARKER_MAX_PT, _MARKER_MAX_SIDE * side)):
        return True
    return s["size"] <= _KEY_MAX_SIDE * side and (s["shape"], color_name(s["rgb"])[1]) in keyed


_OUTSIDE_SIDES = 0.5  # a point outside its graph by half its size is not reported
_CLIP_SHARE = 0.1     # a clip sharing under 10% with its graph belongs elsewhere


def reportable(graphs, s, g, d, opts, key=False, keyed=frozenset()):
    """Whether a symbol at distance d from its graph g may be one of its
    data points: not far from every graph (more than half the graph's
    larger side) nor drawn in a plot box that is not a graph found, unless
    drawn in g or a legend key; and of marker size."""
    x0, y0, x1, y1 = g["rect"]
    w, h = x1 - x0, y1 - y0
    if not key and clip_graph(graphs, s) is not g:
        if d > _OUTSIDE_SIDES * max(w, h):
            return False                  # far from every graph (and not drawn in one)
        c = s.get("clip")
        if d > 0 and c and overlap_area(g["rect"], c) < _CLIP_SHARE * max(rect_area(c), 1e-9):
            return False                  # drawn in a plot box that is not a graph found
    return marker_sized(s, g, opts, keyed if not key else ())


def symbol_size(s):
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


def make_rows(pno, graphs, symbols, legend, namer, opts, bars=None, *, page):
    """One output row per reported symbol (with the ends of its error bars,
    `bars` from find_error_bars, when --errbars is given), graph by graph
    and, within a graph, in increasing order of x."""
    rows = []
    keys_seen = set()
    keyed = legend_looks(symbols, legend)
    for si, s in enumerate(symbols):
        # Each test below drops a shape that is no data point of a graph
        # found.  Legend keys are kept (flagged legend_key=1) unless
        # --exclude-legend: the user asked for them to be reported.
        if s["shape"] == "rectangle" and si not in legend and not s.get("marker"):
            continue                      # oblong boxes count only as legend keys (or as a set
                                          # of markers: filters.placed.add_dash_markers)
        if si in legend and s["shape"] in BOX_SHAPES:
            continue                      # a box-plot legend key read as a little box plot
                                          # (Seongmin-PhD-044): its rectangle is the key
        d, g = graph_for_symbol(graphs, s)
        if not reportable(graphs, s, g, d, opts, si in legend, keyed):
            continue
        if (opts.inside_only and d > 1e-6) or (opts.exclude_legend and si in legend):
            continue
        if si in legend:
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
        if s["shape"] in LINE_SHAPES or s["shape"] in ("bar", "line", "stem", "tick", "tile", "errorbar", "area") or \
                s["shape"] in BOX_SHAPES:
            sym_name = s["shape"]
        else:
            sym_name = ("filled-" if s["filled"] else "open-") + s["shape"]
        series = namer.name(si, s, g) if s.get("x_value") is None else s.get("series_name", "")
        # (a graph with a scale on each side: the view with the series' own)
        g, side = twin_view(g, twin_key(series, s), s) if "twin" in g else (g, "")
        # page positions along the data axes (swapped in a turned graph)
        xc, yc = (s["cy"], s["cx"]) if g["rot"] else (s["cx"], s["cy"])
        x = map_value(g["x"]["map"], xc)
        if s.get("x_category") is not None and not g["rot"]:
            x = s["x_category"]           # a whole group of bars in one category
        y = map_value(g["y"]["map"], yc)
        if s.get("x_value") is not None:
            x = s["x_value"]                 # a printed value (charts.valuecol)
        if s["shape"] == "bar":
            # a bar on an axis whose ticks part categories, labels between
            # them: the category it stands in (clustered bars stand off its
            # middle: 418878main_FSWC_Final_Report-031's 1968 Apollo at
            # 1968.29 and 1969 Mariner-6 at 1968.76)
            x = category_slot_value(g["x"]["map"], x)
            y = category_slot_value(g["y"]["map"], y)
        if g.get("facet"):
            # a cell of a facet grid: its category joined to the names of
            # its column and row ("win,all,cooperative"; graphs/facets.py)
            if g["x"]["map"]["kind"] == "nominal" and isinstance(x, str):
                x = ",".join([x] + g["facet"]["names"])
            elif g["y"]["map"]["kind"] == "nominal" and isinstance(y, str):
                y = ",".join([y] + g["facet"]["names"])
        if s["shape"] == "bar" and g["x"].get("legend_names") and not g["rot"] and isinstance(x, str):
            # (bars named by the legend under their own chart: the name of
            # their category is their series, whatever key of their colour
            # the legend search found nearer - 2408.10327v1-008's charts
            # side by side share their colours)
            series = x
        # digits: those the drawing program's accuracy resolves when it is
        # known, else those of the PDF's numbers and a guard digit
        dig = dict(res=s.get("res"))
        sc = s.get("scale")
        acc = tool_accuracy(g, s["res"] / sc if s.get("res") else None) if sc else None
        if acc:
            dig = dict(res=acc * sc, least=1, guard=0)
        rows.append({
            "page": pno, "graph": g["no"],
            "symbol": sym_name,
            "x_coord": x, "y_coord": y,
            # significant digits the PDF's coordinates justify (at least 6)
            "x_digits": value_digits(g["x"]["map"], x, **dig),
            "y_digits": value_digits(g["y"]["map"], y, **dig),
            "color": name, "color_hex": hexs,
            "series": series, "axis": side, "label": s.get("label", ""),
            "confidence": s.get("confidence", ""),
            "x_group": s.get("x_group", ""),
            # (a legend key's colour names its series, not a value)
            # (--heatmap only: tiles are points without it, their printed
            # labels kept)
            "value": "" if not opts.heatmap or s.get("value") is None or
            (si in legend and s["shape"] != "tile") else s["value"],
            "rotation": (g["rot"] + page.turn + 180) % 360 - 180 if page.turn else g["rot"],
            "symbol_size": symbol_size(s),
            "legend_key": 1 if si in legend else 0,
            "pdf_x": page.unturn((s["cx"], s["cy"]))[0] if page.turn else s["cx"],
            "pdf_y": page.unturn((s["cx"], s["cy"]))[1] if page.turn else s["cy"],
            "x_order": (1, s["x_rank"]) if s.get("x_category") is not None and not g["rot"]
            else x_order(g["x"]["map"], xc, x)})
        if s.get("base_y") is not None and not g["rot"]:
            # a band of a stacked area chart: the value at its bottom
            rows[-1]["y_base"] = map_value(g["y"]["map"], s["base_y"])
        if s.get("base_x") is not None and not g["rot"]:
            # a segment of a floating stack of horizontal bars: its near end
            rows[-1]["x_base"] = map_value(g["x"]["map"], s["base_x"])
        rows[-1].update(label_tick_ranges(g, xc, yc))
        if s.get("x_value") is not None and rows[-1].get("x_coord_low") is not None:
            rows[-1]["x_coord_low"] = rows[-1]["x_coord_high"] = ""     # (printed: exact)
        if opts.errbars:
            rows[-1].update(error_bar_values(g, x, y, (bars or {}).get(si)))
        rows[-1] = Row(rows[-1])
    # graph by graph, in increasing x (a stable sort: rows with the same x
    # keep their drawing order)
    rows.sort(key=lambda r: (r["graph"], r["x_order"]))
    return rows


# columns a row leaves out when empty (the CSV writes "" for a missing
# one): most rows have none of them
OPTIONAL_COLUMNS = frozenset((
    "label", "confidence", "x_group", "value", "axis", "y_base", "x_base",
    "x_coord_low", "x_coord_high", "y_coord_low", "y_coord_high",
    "x_low", "x_high", "y_low", "y_high"))


class Row:
    """One output row, read and written like a dict.  The columns every row
    has are slots, the others (empty optional columns left out) in a small
    dict made only when needed: a dict of 27 keys took 800 bytes a row, a
    row of slots 170 (Eljabri-PhD-155: 78 000 vertices of R curves, 62 MB
    of rows)."""

    FIELDS = ("page", "graph", "symbol", "x_coord", "y_coord", "x_digits", "y_digits",
              "color", "color_hex", "series", "rotation", "symbol_size", "legend_key",
              "pdf_x", "pdf_y", "x_order")
    __slots__ = FIELDS + ("_extra",)
    _SLOT = frozenset(FIELDS)

    def __init__(self, values=()):
        self._extra = None
        self.update(values)

    def __getitem__(self, k):
        if k in Row._SLOT:
            try:
                return getattr(self, k)
            except AttributeError:
                raise KeyError(k) from None
        if self._extra is None or k not in self._extra:
            raise KeyError(k)
        return self._extra[k]

    def __setitem__(self, k, v):
        if k in Row._SLOT:
            setattr(self, k, v)
        elif k in OPTIONAL_COLUMNS and isinstance(v, str) and v == "":
            if self._extra:
                self._extra.pop(k, None)
        else:
            if self._extra is None:
                self._extra = {}
            self._extra[k] = v

    def __contains__(self, k):
        try:
            self[k]
        except KeyError:
            return False
        return True

    def get(self, k, default=None):
        # (slots first, without the exception of a missing key: millions of
        # cells read - RAPL_in_Action_Experiences-023's 164 000 rows)
        if k in Row._SLOT:
            return getattr(self, k, default)
        ex = self._extra
        return ex.get(k, default) if ex else default

    def update(self, values):
        slot = Row._SLOT
        for k, v in (values.items() if hasattr(values, "items") else values):
            if k in slot:
                setattr(self, k, v)
            else:
                self[k] = v

    def keys(self):
        return [k for k in Row.FIELDS if hasattr(self, k)] + list(self._extra or ())

    def items(self):
        return [(k, self[k]) for k in self.keys()]

    def __repr__(self):
        return "Row(%r)" % dict(self.items())


def label_tick_ranges(g, xc, yc):
    """x_coord_low ... y_coord_high: where a value read against an axis
    whose ticks are its label centres (no tick marks) may really lie - the
    page position give or take the axis's uncertainty, mapped through it;
    "" for an axis with tick marks."""
    out = {}
    for axis, c in (("x", xc), ("y", yc)):
        a = g[axis]
        unc = a.get("tick_unc")
        lo = hi = ""
        if unc is not None:
            ends = [map_value(a["map"], c - unc), map_value(a["map"], c + unc)]
            if all(isinstance(v, float) for v in ends):
                lo, hi = min(ends), max(ends)
        out[axis + "_coord_low"], out[axis + "_coord_high"] = lo, hi
    return out


def x_order(m, c, x):
    """Sort key of a row's x value: numbers in increasing order (not-a-number
    last), the categories of a category axis in their order along it."""
    if m["kind"] == "nominal":
        return (1, nominal_rank(m, c))
    if isinstance(x, float) and math.isnan(x):
        return (2, 0.0)
    return (0, x)


def error_bar_values(g, x, y, bar):
    """x_low, x_high, y_low, y_high of a point from its error bars (page
    coordinates) mapped through its graph's axes; "" where it has no bar
    in that direction.  A side without a bar is the point's own value.  In
    a turned graph a vertical bar on the page gives the data x range."""
    out = {"x_low": "", "x_high": "", "y_low": "", "y_high": ""}
    if not bar:
        return out
    # page direction of each data axis: "v" (along page y) or "h"
    dirs = (("x", "v"), ("y", "h")) if g["rot"] else (("x", "h"), ("y", "v"))
    for axis, k in dirs:
        ends = bar.get(k)
        m = g[axis]["map"]
        if ends is None or m["kind"] == "nominal":
            continue
        own = x if axis == "x" else y
        vals = [map_value(m, e) if e is not None else own for e in ends]
        if all(isinstance(v, float) for v in vals):
            out[axis + "_low"], out[axis + "_high"] = min(vals), max(vals)
    return out


_SLOTS_MIN = 4       # box slots named with 4 boxes or more
_SLOT_TOL = 0.03     # slots match within 0.03
_SLOTS_FILLED = 3    # a blank slot among 3 or more
_SLOT_CENTRE = 0.02  # centres on a slot within 0.02


def name_box_slots(rows):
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
        if r["legend_key"] or not isinstance(r["x_coord"], (int, float)):
            continue
        by_graph.setdefault((r["page"], r["graph"]), []).append(r)
    for rs in by_graph.values():
        boxes = [r for r in rs if r["symbol"] == "box-median"]
        if len(boxes) < _SLOTS_MIN:
            continue
        # slots: offsets from the nearest whole category position
        slots = []
        for r in boxes:
            o = r["x_coord"] - round(r["x_coord"])
            for sl in slots:
                if abs(sl[0] - o) <= _SLOT_TOL:
                    sl[1].append(r)
                    break
            else:
                slots.append([o, [r]])
        rename = {}
        slot_name = []
        for _, members in slots:
            names = {r["series"] for r in members if r["series"]}
            slot_name.append(names.pop() if len(names) == 1 else None)
        # one slot with no name, one of the page's box names unused here:
        # the slot is that series (Seongmin-PhD-044's ORBS slot, all its
        # boxes flat in the deleted-lines panels)
        blank = [k for k, nm in enumerate(slot_name) if nm is None]
        if len(blank) == 1 and len(slots) >= _SLOTS_FILLED and \
                all(len(sl[1]) >= 2 for sl in slots):
            left = page_names.get(rs[0]["page"], set()) - set(slot_name)
            if len(left) == 1 and not any(r["series"] for r in slots[blank[0]][1]):
                slot_name[blank[0]] = left.pop()
        for (_, members), nm in zip(slots, slot_name):
            if nm:
                for r in members:
                    if not r["series"]:
                        rename[round(r["x_coord"], 9)] = nm
        if rename:
            for r in rs:
                if r["symbol"] in BOX_SHAPES and not r["series"]:
                    r["series"] = rename.get(round(r["x_coord"], 9), "")
        centres = [(r["x_coord"], r["series"]) for r in boxes
                   if r["series"] or round(r["x_coord"], 9) in rename]
        centres = [(x, s or rename[round(x, 9)]) for x, s in centres]
        for r in rs:
            if r["symbol"] in BOX_SHAPES or r["series"]:
                continue
            on = {s for x, s in centres if abs(x - r["x_coord"]) <= _SLOT_CENTRE}
            if len(on) == 1:
                r["series"] = on.pop()
