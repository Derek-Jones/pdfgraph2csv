"""Series names: each symbol named from the legend - its key, its colour,
its outline - and from the names given at a series' end.
"""

from __future__ import annotations

from collections import Counter
from typing import Generic, TypeVar

from ...charts.boxes import BOX_SHAPES
from ...colours import color_name
from ...context import PRODUCER
from ...geometry import height, in_a_plot, rect_distance, width
from ...marks.symbols import symbol_signature
from ...model import BAND_SHAPES, RGB, Box, GraphOut, Legend, Symbol, label_box
from ...parse import parse_number

_K = TypeVar("_K")
GNo = int                                # a graph number (model.GraphOut's "no")
Signature = tuple[str, bool, str]        # marker signature (shape, filled, colour: symbol_signature)


class _Names(Generic[_K]):
    """Names claimed by keys (a marker's look, a colour ...) for what looks
    alike: `named` the keys one name claims, `several` those that two
    different names do, which name nothing."""

    __slots__ = ("named", "several")

    def __init__(self) -> None:
        self.named: dict[_K, str] = {}
        self.several: set[_K] = set()

    def claim(self, key: _K, name: str) -> None:
        if self.named.get(key, name) != name:
            self.several.add(key)
            del self.named[key]
        elif key not in self.several:
            self.named[key] = name

    def offer(self, key: _K, name: str) -> None:
        """Name `key`, unless it is claimed."""
        if key not in self.named and key not in self.several:
            self.named[key] = name

    def get(self, key: _K) -> str:
        """The name of `key`, "" when it has none or more than one."""
        return self.named.get(key, "")

    def claimed(self) -> set[_K]:
        return self.named.keys() | self.several


def _seen_colour(s: Symbol) -> str:
    """The colour a symbol shows, by name: a bar drawn as an outline only
    shows the white within it (BayesianModelsCog_ReverseEngMind-445's
    "Model" bars, named by an open square key: a claim of white below)."""
    if s.shape == "bar" and s.outline and not s.hatched:
        return color_name((1.0, 1.0, 1.0))[1]
    return color_name(s.rgb)[1]


def _nearest_graph(graphs: list[GraphOut], s: Symbol) -> GraphOut:
    if not s.frame and not in_a_plot(graphs, s.cx, s.cy):
        on = [g for g in graphs if (pp := g.get("paper")) and
              pp[0] <= s.cx <= pp[2] and pp[1] <= s.cy <= pp[3]]
        if len(on) == 1:
            return on[0]          # (on one chart's paper: graphs.set_graph_backgrounds)
    if s.frame and not in_a_plot(graphs, s.cx, s.cy):
        from ...graphs import nearest_to_frame
        return nearest_to_frame(graphs, s.frame)
    # (outside every graph: the nearest graph with its tick labels - a
    # legend under a chart's slanted labels is that chart's, though the
    # plot below stands nearer: electronics-11-03827-016's Excel legends)
    if not in_a_plot(graphs, s.cx, s.cy):
        return min(graphs, key=lambda g: rect_distance(_with_labels(g), s.cx, s.cy))
    # (inside two plots: the smaller's, an inset's - evolution-debian-linux-
    # software-net-005's Bo, Etch and Stretch keys in Figure 5's inset named
    # the main plot's circles "Etch")
    return min(graphs, key=lambda g: (rect_distance(g["rect"], s.cx, s.cy), width(g["rect"]) * height(g["rect"])))


_COLUMN_X_PT = 1.0     # keys of one legend column: middles in line within 1 pt
_COLUMN_STEP_SIZES = 3  # each within 3 key sizes of the next


def _legend_homes(graphs: list[GraphOut], keys: list[Symbol]) -> dict[int, GraphOut]:
    """Each legend key's graph (_nearest_graph), the keys of one column of
    a legend (middles in line, of one size, each within 3 sizes of the
    next) all going to the graph that most of them stand in: a legend
    reaching over the edge of its panel into the next is that panel's
    (3650212.3652114-010's OPAL and WALA in one panel, Doop just over its
    foot in the one below)."""
    home = {id(s): _nearest_graph(_same_side(graphs, s), s) for s in keys}
    col_keys = sorted((s for s in keys if s.shape != "line" and s.size), key=lambda s: (round(s.cx), -s.cy))
    runs: list[list[Symbol]] = []
    for s in col_keys:
        r = next((r for r in runs if abs(r[-1].cx - s.cx) <= _COLUMN_X_PT and
                  abs(r[-1].size - s.size) <= _KEY_SIZE_SAME * s.size and
                  0 < r[-1].cy - s.cy <= _COLUMN_STEP_SIZES * s.size), None)
        if r is None:
            runs.append([s])
        else:
            r.append(s)
    for r in runs:
        gs = [home[id(s)] for s in r]
        if len(r) < 2 or all(g is gs[0] for g in gs):
            continue
        most = max(gs, key=lambda g: sum(1 for h in gs if h is g))
        for s in r:
            home[id(s)] = most
    for s in keys:
        # (or its plot is not the one nearest: Excel's legends under slanted
        # labels, a few points over the plot below - electronics-11-03827-017)
        if len(_same_side(graphs, s)) < len(graphs) or (s.patch or s.shape == "square") and \
                home[id(s)] is not min(graphs, key=lambda g: rect_distance(g["rect"], s.cx, s.cy)) and \
                not in_a_plot(graphs, s.cx, s.cy):
            s.key_of = home[id(s)]["no"]
    return home


def _same_side(graphs: list[GraphOut], s: Symbol) -> list[GraphOut]:
    """The graphs a key outside every plot may belong to: those with no
    figure's caption between them and it, or all when none is left
    (1-s2.0-S0166497225000653-main-010: the lower rows of Figure 5's
    legend, over its caption, stand nearer Figure 6's plot)."""
    caps = [g["caption_box"] for g in graphs if g.get("caption_box")]
    if not caps or in_a_plot(graphs, s.cx, s.cy):
        return graphs

    def parted(g: GraphOut) -> bool:
        lo, hi = (g["rect"][3], s.cy) if g["rect"][3] < s.cy else (s.cy, g["rect"][1])
        return any(lo < c[1] and c[3] < hi and c[0] < g["rect"][2] and g["rect"][0] < c[2] for c in caps)
    return [g for g in graphs if not parted(g)] or graphs


def _with_labels(g: GraphOut) -> Box:
    """A graph's plot box grown by the boxes of its axes' labels."""
    x0, y0, x1, y1 = g["rect"]
    for k in ("x", "y"):
        for _, t in g[k]["labels"]:
            b = label_box(t)
            if b:
                x0, y0, x1, y1 = min(x0, b[0]), min(y0, b[1]), max(x1, b[2]), max(y1, b[3])
    return (x0, y0, x1, y1)


_ROW_LOOK_MIN = 3        # each of three marks or more (1209.1411v2-013: 29 to 38; two of an overlapped look)
_ROW_SERIES_MIN = 2      # two series or more drawn in both panels of a row (2101.10789-010: the bars, the curve)
_OUTSIDE_SIZES = 0.5     # a key outside every graph by half its size
_KEY_SIZE_SAME = 0.1     # keys of one size within 10%
_INSET_KEYS_MIN = 3      # an inset's keys name the graph round it too: three or more (tsai2013-002: four)
_WHITE = 0.97            # channels over 0.97: white
_BARS_NAMED_MIN = 3      # bar colours named: 3 bars or more
_BARS_NAMED_FRAC = 0.75  # with names for 75% of them
_SAME_COLOUR = 0.001     # keys this near each other are of one colour
_SWATCH_COLOUR = 0.03    # a colour matching a swatch within 0.03
_PANEL_SAME = 0.1        # panels sharing a figure's legend: sizes within 10% (2604.07769v1-006)


class SeriesNamer:
    """Gives each symbol its series name, from (in order of preference):
    the legend of its line (line charts), a legend key with the same marker
    in its graph, a colour swatch of its colour in its graph, or a figure
    legend outside every graph (small multiples) matched by marker or by
    colour.  Legend keys are named by their own label."""

    def __init__(self, symbols: list[Symbol], legend: Legend, graphs: list[GraphOut], line_names: dict[int, str], end_names: dict[tuple[GNo, Signature], str] | None = None) -> None:
        self.legend = legend
        self.line_names = line_names
        self.by_marker: _Names[tuple[GNo, Signature]] = _Names()  # (graph no, marker signature) -> label
        self.by_colour: _Names[tuple[GNo, str]] = _Names()       # (graph no, colour) -> label (swatches)
        self.key_colour: _Names[tuple[GNo, str]] = _Names()      # (graph no, colour) -> label (any filled key)
        self.by_shape: _Names[tuple[GNo, str, str]] = _Names()   # (graph no, shape, colour) -> label (image markers)
        # graph no -> {(shape, filled): label} when the keys' shapes differ
        self.form_keys: dict[GNo, dict[tuple[str, bool], str]] = {}
        self.figure: list[tuple[RGB, Signature, str, str]] = []  # (rgb, signature, label, figure) of keys outside all graphs
        self.by_outline: _Names[tuple[GNo, str, str]] = _Names()  # (graph no, shape, outline colour) -> label (white keys)
        self.by_fill: _Names[tuple[GNo, bool]] = _Names()         # (graph no, hatched) -> label (swatches)
        self.swatches: dict[GNo, list[tuple[RGB, str]]] = {}  # graph no -> [(rgb, label)] of its colour swatches
        self.page_colour: _Names[str] = _Names()  # colour -> label, of every graph's swatches
        self.keyed: set[GNo] = set()  # numbers of the graphs with legend keys of their own
        self._figure_cache: dict[tuple[RGB, Signature, str, str], str] = {}
        self._near_cache: dict[tuple[GNo, tuple[float, ...]], str] = {}
        form_labels: dict[GNo, dict[tuple[str, bool], list[str]]] = {}  # (form_keys, before the check)
        self._insets: dict[GNo, GNo | None] = {}      # graph no -> the graph in it whose keys are its too
        self._rows: dict[GNo, dict[tuple[str, RGB | None], str]] = {}     # graph no -> the names of its row's keyed panel (_row_names)
        self.graphs = graphs
        self._shared: dict[GNo, bool] = {}            # graph no -> shares two page swatch colours
        self._per_category: dict[GNo, bool] = {}      # graph no -> a bar, in a colour of its own, to each category
        self.symbols = symbols
        self.by_line: _Names[tuple[GNo, int]] = _Names()   # (graph no, line's drawing step) -> label
        # graph no -> its figure number ("" when none: no figure legend shared)
        self.figure_of: dict[GNo, str] = {g["no"]: g["figure"] for g in graphs}
        self.rect_of: dict[GNo, Box] = {g["no"]: g["rect"] for g in graphs}
        self.keyed_in: dict[str, set[GNo]] = {}      # figure -> its panels with keys
        # (figure, marker signature) -> label: the keys inside one
        # panel of a figure, for its panels with no keys of their own
        self.in_figure: _Names[tuple[str, Signature]] = _Names()
        # (a little box plot in a key is one key: its points take its
        # median's label - ICSE24_Extrapolation-009's red key's lowest
        # point, at the edge between two keys, was given the next one's)
        box_label = {(s.idx, s.rgb): lab for s, lab in legend.items() if s.shape == "box-median"}
        homes = _legend_homes(graphs, [s for s, _lab in legend.items()])
        for s, label in legend.items():
            g = homes[id(s)]
            if s.shape in BOX_SHAPES:
                label = box_label.get((s.idx, s.rgb), label)
                # (and its colour names the boxes of that colour)
                if label and s.rgb:
                    self.by_colour.claim((g["no"], color_name(s.rgb)[1]), label)
            if s.shape == "line":
                # (a line's corner keys that line only, not every line of its
                # look: cbook1_2-1507's 53 black pieces of four lines, one of
                # whose corners stands by "<header>")
                self.by_line.claim((g["no"], s.idx), label)
                self.keyed.add(g["no"])
                continue
            # (the same marker with different labels is ambiguous)
            self.by_marker.claim((g["no"], symbol_signature(s)), label)
            if self.figure_of.get(g["no"]):
                self.in_figure.claim((self.figure_of[g["no"]], symbol_signature(s)), label)
                self.keyed_in.setdefault(self.figure_of[g["no"]], set()).add(g["no"])
            # (a marker drawn as an image is filled, while its key may have
            # been exported as an outline: shape and colour must do)
            self.by_shape.claim((g["no"], s.shape, color_name(s.rgb)[1]), label)
            if label:
                form_labels.setdefault(g["no"], {}).setdefault(
                    (s.shape, bool(s.filled)), []).append(label)
            self.keyed.add(g["no"])
            if s.filled and s.rgb:
                # (a stacked area takes the name of a filled key of its
                # colour, whatever its shape: economies-open-intelligence-
                # 005's legend circles)
                self.key_colour.claim((g["no"], color_name(s.rgb)[1]), label)
            if s.shape in ("rectangle", "square") and s.filled:
                # (a swatch's fill style: hatched or plain - _by_fill)
                self.by_fill.claim((g["no"], bool(s.hatched)), label)
                self.by_colour.claim((g["no"], color_name(s.rgb)[1]), label)
                if label:
                    self.page_colour.claim(color_name(s.rgb)[1], label)
                if label and s.rgb:
                    self.swatches.setdefault(g["no"], []).append((s.rgb, label))
            # (wholly outside: the top key of Memory_systems_cacheDRAMdisk-051's
            # legend, inside a plot, reaches 0.01 pt past its top edge)
            if s.rgb and all(rect_distance(g["rect"], s.cx, s.cy) > _OUTSIDE_SIZES * s.size
                                for g in graphs):
                self.figure.append((s.rgb, symbol_signature(s), label, self.figure_of.get(g["no"]) or ""))
        # a swatch drawn as an outline only, among filled swatches of its
        # size, is white (the legend box's colour shows through):
        # Memory_systems_cacheDRAMdisk-051's "System Overhead + DRAM"
        filled_labels = {lb for k, lb in legend.items()
                         if k.shape in ("rectangle", "square") and k.filled}
        for s, label in legend.items():
            if not label or s.filled or s.shape not in ("rectangle", "square") or \
                    label in filled_labels:
                continue
            g = _nearest_graph(graphs, s)
            sizes = [k.size for k, lb in legend.items()
                     if lb in filled_labels and k.filled and
                     _nearest_graph(graphs, k) is g]
            if not sizes or not any(abs(z - s.size) <= _KEY_SIZE_SAME * s.size for z in sizes):
                continue
            white = (1.0, 1.0, 1.0)
            self.by_colour.claim((g["no"], color_name(white)[1]), label)
            self.page_colour.claim(color_name(white)[1], label)
            self.swatches.setdefault(g["no"], []).append((white, label))
        # (near colours name nothing in a graph whose swatches are themselves
        # near each other: symbols-on-axes' swatches #ff0500, #ff0e00 ...
        # sample a continuous colour scale its markers are drawn along)
        for gno, keys in list(self.swatches.items()):
            if any(la != lb and max(abs(a - b) for a, b in zip(ka, kb)) <= 2 * self.NEAR_SWATCH
                   for ka, la in keys for kb, lb in keys):
                del self.swatches[gno]
        # (a shape names a series only if every key of the graph has its own
        # shape, each naming one series)
        for gno, labels in form_labels.items():
            if len(labels) >= 2 and all(len(v) == 1 for v in labels.values()):
                self.form_keys[gno] = {k: v[0] for k, v in labels.items()}
        # a key filled white with a coloured outline (on a white legend box)
        # looks like an open marker of the outline's colour: it also names
        # the markers of its shape in that colour, open or filled, and those
        # outlined in it - unless a key of their own does
        for swatch, label in legend.items():
            out = swatch.outline_rgb
            if not (swatch.filled and out and swatch.rgb and min(swatch.rgb) > _WHITE and
                    min(out) <= _WHITE):
                continue
            g = _nearest_graph(graphs, swatch)
            for filled in (False, True):
                seen_as: Symbol = swatch.replace(filled=filled, rgb=out)
                self.by_marker.offer((g["no"], symbol_signature(seen_as)), label)
            self.by_outline.claim((g["no"], swatch.shape, color_name(out)[1]), label)

        # (marker series named by a description at one end: endnames.py)
        for key, label in (end_names or {}).items():
            self.by_marker.offer(key, label)

    def name(self, s: Symbol, g: GraphOut) -> str:
        """Series name of symbol `s` in graph `g`.  A heat map's tile has
        none: its colour is its value (3030207.3030221-007's cells, shaded
        on Excel's colour scale, took the names of a bar chart's white key
        and of the colour key's pure red by colour alone)."""
        if s.shape == "tile":
            return ""
        # (a box plot's points are named by the box's colour, not matched
        # as markers: ICSE24_Extrapolation-009's red and teal boxes took
        # either key's name by shape alone)
        named = self.line_names.get(id(s)) or (self.by_line.get((g["no"], s.idx)) if s.shape == "line" else
                                                "" if s.shape in BOX_SHAPES else
                                                self.by_marker.get((g["no"], symbol_signature(s))))
        # (a panel with no keys of its own takes the keys one panel of its
        # figure holds for the whole figure, by marker: 2604.07769v1-006's
        # eight panels, the legend in the first)
        if not named and s.shape != "line" and g["no"] not in self.keyed and s not in self.legend and \
                (fig := self.figure_of.get(g["no"])) and self._like_keyed(g, fig):
            named = self.in_figure.get((fig, symbol_signature(s)))
        if not named and s.shape != "line" and g["no"] not in self.keyed and s not in self.legend and \
                (col := self._column_keyed(g)) is not None:
            # (or, read top down, the keys of the one panel of its figure
            # in its column that has keys: 0609184v2-002's legends in
            # panels (a) and (b), each over its column of three)
            named = self.by_marker.get((col, symbol_signature(s)))
        if not named and g["no"] not in self.keyed and (inset := self._inset_keyed(g["no"])) is not None:
            named = self.by_marker.get((inset, symbol_signature(s)))
        if named:
            return named
        if s.image:
            named = self.by_shape.get((g["no"], s.shape, color_name(s.rgb)[1]))
            if named:
                return named
        if s.outline_rgb and s not in self.legend:
            named = self.by_outline.get((g["no"], s.shape, color_name(s.outline_rgb)[1]))
            if named:
                return named
        if s in self.legend:
            return self.legend[s]
        if s.shape in BOX_SHAPES and s.rgb:
            # (white violins in outlines of their series' colours, keyed by
            # white squares outlined alike: gg-violin-dodged-outlines)
            cn = color_name(s.rgb)[1]
            named = next((v for k in ("square", "rectangle") if (v := self.by_outline.get((g["no"], k, cn)))), "")
            if named and not self.by_colour.get((g["no"], cn)):
                return named
        if s.shape == "area":
            named = self.key_colour.get((g["no"], color_name(s.rgb)[1]))
            if named:
                return named
        if s.shape == "bar" and self._bar_per_category(g):
            # (each category its own bar and colour: the colour stands for
            # the category, which names the bar - no other graph's key:
            # 1356058.1356080-007's Figure 6, four bars in four greys, two
            # of them the greys of Figure 5's legend and of a triangle key)
            return self.by_colour.get((g["no"], _seen_colour(s))) or \
                self._by_form(g, s) or self._by_near_swatch(g, s)
        if s.label and g["no"] not in self.keyed and parse_number(s.label) is None and \
                s.shape not in ("bar", "tile", "line", "area", "stem", "tick", "errorbar", *BAND_SHAPES):
            # (a marker named by its own data label - a word, not a value -
            # in a graph with no keys
            # of its own, takes no name from other graphs' keys by colour:
            # s41586-025-09215-4-005's panel a, nine dots each labelled,
            # its grey "Human" no "Control" of panel b's legend)
            return self.by_colour.get((g["no"], color_name(s.rgb)[1]))
        return (self.by_colour.get((g["no"], _seen_colour(s))) or self._figure_series(s, g)
                or self._by_form(g, s) or self._by_near_swatch(g, s) or self._page_swatch(g, s)
                or self._by_fill(g, s) or self._row_names(g).get((s.shape, s.rgb), ""))

    def _row_names(self, g: GraphOut) -> dict[tuple[str, RGB | None], str]:
        """{(shape, colour): name} of the series of the one panel with keys
        in graph g's row of its figure (or in the figure), of its size, when g has no keys and
        all g draws is among them: the data drawn again (2101.10789-010's
        histogram and curve on a linear scale, the legend in the log plot
        at their right)."""
        no = g["no"]
        if no not in self._rows:
            self._rows[no] = {}
            r = self.rect_of[no]
            fig = self.figure_of.get(no)
            tol = _PANEL_SAME * height(r)
            row = [k for k in self.keyed_in.get(fig, ()) if abs(self.rect_of[k][1] - r[1]) <= tol and
                   abs(self.rect_of[k][3] - r[3]) <= tol] if fig and no not in self.keyed else []
            if fig and no not in self.keyed and not row:
                row = list(self.keyed_in.get(fig, ()))        # (or the figure's one: 1209.1411v2-013's (d) and (e))
            if fig and len(row) == 1 and self._like_keyed(g, fig):
                def drawn(b: Box) -> list[Symbol]:
                    return [o for o in self.symbols if o not in self.legend and b[0] <= o.cx <= b[2] and b[1] <= o.cy <= b[3]]
                keyed = next(o for o in self.graphs if o["no"] == row[0])
                named: dict[tuple[str, RGB | None], set[str]] = {}
                for o in drawn(keyed["rect"]):
                    named.setdefault((o.shape, o.rgb), set()).add(self.name(o, keyed))
                # (one look, two names: told by its line's style, on the keys
                # at least - grid-line-axes)
                for k, label in self.legend.items():
                    if (k.shape, k.rgb) in named and self.figure_of.get(_nearest_graph(self.graphs, k)["no"]) == fig:
                        named[(k.shape, k.rgb)].add(label)
                names = {look: next(iter(said)) if len(said) == 1 else "" for look, said in named.items()}
                # (a mark or two of another look, overlapped, aside)
                own = {look for look, n in Counter((o.shape, o.rgb) for o in drawn(r)).items() if n >= _ROW_LOOK_MIN}
                if len(own) >= _ROW_SERIES_MIN and own <= names.keys():
                    self._rows[no] = names
        return self._rows[no]

    def _by_fill(self, g: GraphOut, s: Symbol) -> str:
        """A bar of a colour no swatch has, where the legend tells its
        series apart by fill style only - one hatched swatch, one plain -
        takes the name of the swatch of its style (2512.09742v1-059: solid
        bars Test, hatched Control, in each panel's own colour)."""
        if s.shape != "bar":
            return ""
        # (its own graph's legend, or that of the one panel of its figure
        # holding one: the legend in 2512.09742v1-059's lower right panel
        # names all four)
        fig = self.figure_of.get(g["no"])
        for gno in [g["no"]] + sorted(self.keyed_in.get(fig, ()) if fig else ()):
            hatched, plain = self.by_fill.get((gno, True)), self.by_fill.get((gno, False))
            if hatched and plain:
                return hatched if s.hatched else plain
        return ""

    def _column_keyed(self, g: GraphOut) -> GNo | None:
        """The one panel of graph g's figure with keys of its own that
        stands in g's column (its sides within 10% of g's width of g's),
        or None (none, or two)."""
        fig = self.figure_of.get(g["no"])
        if not fig:
            return None
        x0, _y0, x1, _y1 = g["rect"]
        tol = _PANEL_SAME * (x1 - x0)
        col = [k for k in self.keyed_in.get(fig, ())
               if abs(self.rect_of[k][0] - x0) <= tol and abs(self.rect_of[k][2] - x1) <= tol]
        # (a panel of the keyed one's size: 2610.30307v1-011's category
        # chart under the scatter plot with the legend is none of its kind)
        return col[0] if len(col) == 1 and self._like_keyed(g, fig) else None

    def _like_keyed(self, g: GraphOut, fig: str) -> bool:
        """Is graph g a panel of the size of every panel of figure `fig`
        that has keys (within 10% each way)?  Small multiples share one
        legend; an inset or a panel of another kind does not (log-inset's
        insets, 2610.30307v1-011's bar chart beside its scatter)."""
        keyed = self.keyed_in.get(fig)
        if not keyed:
            return False
        w, h = width(g["rect"]), height(g["rect"])
        return all(abs(width(self.rect_of[k]) - w) <= _PANEL_SAME * w and
                   abs(height(self.rect_of[k]) - h) <= _PANEL_SAME * h for k in keyed)

    def _inset_keyed(self, no: GNo) -> GNo | None:
        """The graph drawn inside this one whose keys name this one's
        markers too: the only one with keys, all this one's markers
        among them, three kinds or more (tsai2013-002: the legend's
        samples begin over the corner of the inset)."""
        if no not in self._insets:
            x0, y0, x1, y1 = self.rect_of[no]
            inner = [k for k, r in self.rect_of.items() if k != no and k in self.keyed and
                     x0 <= r[0] and y0 <= r[1] and r[2] <= x1 and r[3] <= y1]
            found = None
            if len(inner) == 1:
                r = self.rect_of[inner[0]]
                keys = {sig for k, sig in self.by_marker.claimed() if k == inner[0]}
                own = {symbol_signature(s) for s in self.symbols if x0 <= s.cx <= x1 and y0 <= s.cy <= y1 and
                       not (r[0] <= s.cx <= r[2] and r[1] <= s.cy <= r[3]) and s.shape not in ("line", "rectangle")}
                if len(own) >= _INSET_KEYS_MIN and own <= keys:
                    found = inner[0]
            self._insets[no] = found
        return self._insets[no]

    def _bar_per_category(self, g: GraphOut) -> bool:
        """Is graph g a bar chart with a category axis, one bar at each of
        its categories (three or more), no two in the same colour, no legend
        keys of its own, and not three quarters of its bars or more named,
        each by its own key, outside the graph?"""
        if g["no"] in self._per_category:
            return self._per_category[g["no"]]
        ans = False
        if g["no"] not in self.keyed:
            for orient in ("x", "y"):
                a = g[orient] if orient in g else None  # noqa: SIM401 - keeps the TypedDict value type
                m = a["map"] if a else None
                if m is None or m["kind"] != "nominal":
                    continue
                x0, y0, x1, y1 = g["rect"]
                bars = [o for o in self.symbols if o.shape == "bar" and
                        x0 - 1 <= o.cx <= x1 + 1 and y0 - 1 <= o.cy <= y1 + 1]
                at = [round(o.cx if orient == "x" else o.cy, 0) for o in bars]
                cols = [color_name(o.rgb)[1] for o in bars if o.rgb]
                # (as many categories as bars: three bars of three colours
                # about one category are a group of series - 3650212.
                # 3652114-010's panels, each one program's OPAL, WALA, Doop)
                if len(bars) >= _BARS_NAMED_MIN and len(set(at)) == len(bars) and len(set(cols)) == len(bars) and \
                        len(m["ticks"]) >= len(bars):
                    # (unless keys outside the graph name three quarters of
                    # the bars or more, each its own: 3485513-020's chart of
                    # benchmarks, its legend naming 6 of its 7 bars)
                    names = [nm for nm in (self._figure_series(o, g) for o in bars) if nm]
                    ans = not (len(names) >= _BARS_NAMED_FRAC * len(bars) and len(set(names)) == len(names))
        self._per_category[g["no"]] = ans
        return ans

    def _page_swatch(self, g: GraphOut, s: Symbol) -> str:
        """A graph with no legend of its own takes a series name from the
        colour swatches of the page's other graphs, when that colour names
        one series on the whole page: Seongmin-PhD-044's time panels have no
        legend, their boxes coloured as in the legend of the panel beside
        each.  The graph must share two or more of those colours: one bar
        colour alone is no shared legend (Memory_systems_cacheDRAMdisk-051's
        PERL bars are the light grey of the charts' "CPU Execution", but
        stand for the whole time)."""
        if g["no"] in self.keyed or not s.rgb:
            return ""
        name = self.page_colour.get(_seen_colour(s))
        if not name:
            return ""
        if g["no"] not in self._shared:
            near = set()
            x0, y0, x1, y1 = g["rect"]
            for o in self.symbols:
                if o.rgb and x0 <= o.cx <= x1 and y0 <= o.cy <= y1:
                    near.add(_seen_colour(o))
            # (and half the colours of one legend: ESEUR-382's top chart, red
            # and cyan of CPU and memory, shares two of the six in the
            # legend of the chart below it, where cyan is the GPU)
            legends: dict[GNo, list[str]] = {}
            for (gno, c), lab in self.by_colour.named.items():
                if lab:
                    legends.setdefault(gno, []).append(c)
            self._shared[g["no"]] = sum(1 for c in near if self.page_colour.get(c)) >= 2 and any(
                2 * sum(1 for c in cols if c in near) >= len(cols) for cols in legends.values())
        return name if self._shared[g["no"]] else ""

    # largest difference in any channel (0..1) between a marker's colour
    # and the swatch that names it, and how much nearer that swatch must be
    # than any other
    NEAR_SWATCH = 0.15
    NEAR_SWATCH_RATIO = 2.0

    def _by_near_swatch(self, g: GraphOut, s: Symbol) -> str:
        """A marker whose colour is near, but not exactly, that of one
        colour swatch of its graph's legend takes the swatch's name.  The
        1949 network of 2204.07073-010 draws its nodes in #c90204 and
        #1740dc while the legend's swatches are #c01025 (Physical) and
        #143dfa (Cognitive), about 0.13 apart in one channel.  The swatch
        must be within NEAR_SWATCH in every channel and NEAR_SWATCH_RATIO
        times nearer than any swatch with another name, so a colour between
        two keys, or far from all of them, stays unnamed."""
        rgb = s.rgb
        keys = self.swatches.get(g["no"])
        if not rgb or not keys:
            return ""
        ck = (g["no"], tuple(rgb))
        if ck not in self._near_cache:
            near = sorted((max(abs(a - b) for a, b in zip(rgb, k)), label) for k, label in keys)
            d, label = near[0]
            other = [dd for dd, lb in near if lb != label]
            ok = d <= self.NEAR_SWATCH and all(dd > self.NEAR_SWATCH_RATIO * d for dd in other)
            self._near_cache[ck] = label if ok else ""
        return self._near_cache[ck]

    def _by_form(self, g: GraphOut, s: Symbol) -> str:
        """A chart that colours its points along a colour bar (by year,
        say) keeps the legend's shapes but not its colours: when every
        legend key of the graph has a different shape, a point takes the
        name of the key with its shape."""
        keys = self.form_keys.get(g["no"])
        if not keys:
            return ""
        return keys.get((s.shape, bool(s.filled))) or ""

    def _figure_series(self, s: Symbol, g: GraphOut) -> str:
        """(cached: the answer depends only on the colour, the marker and
        the figure)"""
        rgb = s.rgb
        if not rgb or not self.figure:
            return ""
        fig = self.figure_of.get(g["no"]) or ""
        key = (rgb, symbol_signature(s), s.shape, fig)
        if key not in self._figure_cache:
            self._figure_cache[key] = self._figure_series_uncached(s, fig)
        return self._figure_cache[key]

    def _figure_series_uncached(self, s: Symbol, fig: str) -> str:
        """A data line is not named by a marker key outside all graphs that
        merely shares its colour: song2025rigorous-002's black phase-plot
        path (no legend of its own) is not the black dot of panel e's key
        ("Correct model but there are ...").  Where the legends of two figures
        give one colour two names, that of the graph's own figure `fig`
        counts (ipdps25-1-010's Figures 10 and 11: "Autophase feature",
        "Autophase")."""
        if s.shape == "line":
            return ""
        rgb = s.rgb
        same = {label for _, sig, label, _ in self.figure if sig == symbol_signature(s)}
        if len(same) == 1:                 # the same marker as one key
            return same.pop()
        keys = [(max(abs(a - b) for a, b in zip(rgb or (), k)), label, of) for k, _, label, of in self.figure]
        near = [(d, label) for d, label, _ in keys]
        d, label = min(near)
        if d > max(_SWATCH_COLOUR, PRODUCER.colour_tolerance):
            return ""
        # (two keys of one colour, told apart by their hatching: neither -
        # madsk-mysql-on-itanium-020's three greys b2b2b2)
        if len({lb for dd, lb in near if dd <= d + _SAME_COLOUR}) > 1:
            near = [(dd, lb) for dd, lb, of in keys if of == fig and fig]
            own = {lb for dd, lb in near if dd <= d + _SAME_COLOUR}
            if len(own) != 1:
                return ""
            label = own.pop()
        # keys of that colour with other markers: only one may match
        if len({lb for dd, lb in near if dd <= max(_SWATCH_COLOUR, PRODUCER.colour_tolerance)}) > 1 and s.shape not in ("line", "bar", "stem", "tick") and not s.shape.startswith("box-"):
            return ""
        return label
