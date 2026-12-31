"""Series names: each symbol named from the legend - its key, its colour,
its outline - and from the names given at a series' end.
"""

from __future__ import annotations

from typing import Generic, TypeVar

from ...charts.boxes import BOX_SHAPES
from ...charts.legend_blocks import Block
from ...colours import color_name
from ...context import PRODUCER
from ...geometry import rect_distance
from ...marks.symbols import symbol_signature
from ...model import BAND_SHAPES, RGB, Box, GraphOut, Legend, Symbol
from ...parse import parse_number
from .homes import LegendHomes, by_colour, like_panels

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


_OUTSIDE_SIZES = 0.5     # a key outside every graph by half its size
_KEY_SIZE_SAME = 0.1     # keys of one size within 10%
_WHITE = 0.97            # channels over 0.97: white
_BARS_NAMED_MIN = 3      # bar colours named: 3 bars or more
_BARS_NAMED_FRAC = 0.75  # with names for 75% of them
_FORM_COLOURS_MIN = 3    # marks of one shape along a colour scale: three colours or more (horowitz2014-004: 3 squares, 4 triangles)
_SAME_COLOUR = 0.001     # keys this near each other are of one colour
_SWATCH_COLOUR = 0.03    # a colour matching a swatch within 0.03


class SeriesNamer:
    """Gives each symbol its series name, from (in order of preference):
    the legend of its line (line charts), a legend key with the same marker
    in its graph, a colour swatch of its colour in its graph, or a figure
    legend outside every graph (small multiples) matched by marker or by
    colour.  Legend keys are named by their own label."""

    def __init__(self, symbols: list[Symbol], legend: Legend, graphs: list[GraphOut], line_names: dict[int, str], end_names: dict[tuple[GNo, Signature], str] | None = None,
                 blocks: list[Block] | None = None, caps: list[Box] | None = None) -> None:
        self.legend = legend
        self.line_names = line_names
        self.by_marker: _Names[tuple[GNo, Signature]] = _Names()  # (graph no, marker signature) -> label
        self.by_colour: _Names[tuple[GNo, str]] = _Names()       # (graph no, colour) -> label (swatches)
        self.key_colour: _Names[tuple[GNo, str]] = _Names()      # (graph no, colour) -> label (any filled key)
        self.by_shape: _Names[tuple[GNo, str, str]] = _Names()   # (graph no, shape, colour) -> label (image markers)
        # graph no -> {(shape, filled): label} when the keys' shapes differ
        self.form_keys: dict[GNo, dict[tuple[str, bool], str]] = {}
        self._form_colours: dict[tuple[GNo, tuple[str, bool]], int] = {}      # the colours of a graph's marks of a form
        self.figure: list[tuple[RGB, Signature, str, Symbol]] = []  # (rgb, signature, label, key) of keys outside all graphs
        self.by_outline: _Names[tuple[GNo, str, str]] = _Names()  # (graph no, shape, outline colour) -> label (white keys)
        self.keyed: set[GNo] = set()  # numbers of the graphs with legend keys of their own
        self._figure_cache: dict[tuple[RGB, Signature, str, GNo], str] = {}
        form_labels: dict[GNo, dict[tuple[str, bool], list[str]]] = {}  # (form_keys, before the check)
        self.graphs = graphs
        self._per_category: dict[GNo, bool] = {}      # graph no -> a bar, in a colour of its own, to each category
        self.symbols = symbols
        self.by_line: _Names[tuple[GNo, int]] = _Names()   # (graph no, line's drawing step) -> label
        # graph no -> its figure number ("" when none: no figure legend shared)
        self.figure_of: dict[GNo, str] = {g["no"]: g["figure"] for g in graphs}
        self.graph_at: dict[GNo, GraphOut] = {g["no"]: g for g in graphs}
        self.keyed_in: dict[str, set[GNo]] = {}      # figure -> its panels with keys
        # (figure, marker signature) -> label: the keys inside one
        # panel of a figure, for its panels with no keys of their own
        self.in_figure: _Names[tuple[str, Signature]] = _Names()
        # (a little box plot in a key is one key: its points take its
        # median's label - ICSE24_Extrapolation-009's red key's lowest
        # point, at the edge between two keys, was given the next one's)
        box_label = {(s.idx, s.rgb): lab for s, lab in legend.items() if s.shape == "box-median"}
        caps = caps or []
        homes = self.homes = LegendHomes(graphs, [s for s, _lab in legend.items()], blocks or [], caps, symbols)
        for s, label in legend.items():
            g = homes.of(s)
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
                self.by_colour.claim((g["no"], color_name(s.rgb)[1]), label)
            # (wholly outside: the top key of Memory_systems_cacheDRAMdisk-051's
            # legend, inside a plot, reaches 0.01 pt past its top edge)
            if s.rgb and all(rect_distance(g["rect"], s.cx, s.cy) > _OUTSIDE_SIZES * s.size
                                for g in graphs):
                self.figure.append((s.rgb, symbol_signature(s), label, s))
        # a swatch drawn as an outline only, among filled swatches of its
        # size, is white (the legend box's colour shows through):
        # Memory_systems_cacheDRAMdisk-051's "System Overhead + DRAM"
        filled_labels = {lb for k, lb in legend.items()
                         if k.shape in ("rectangle", "square") and k.filled}
        for s, label in legend.items():
            if not label or s.filled or s.shape not in ("rectangle", "square") or \
                    label in filled_labels:
                continue
            g = homes.of(s)
            sizes = [k.size for k, lb in legend.items()
                     if lb in filled_labels and k.filled and
                     homes.of(k) is g]
            if not sizes or not any(abs(z - s.size) <= _KEY_SIZE_SAME * s.size for z in sizes):
                continue
            white = (1.0, 1.0, 1.0)
            self.by_colour.claim((g["no"], color_name(white)[1]), label)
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
            g = homes.of(swatch)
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
            return self.by_colour.get((g["no"], _seen_colour(s))) or self._by_form(g, s)
        if s.label and g["no"] not in self.keyed and parse_number(s.label) is None and \
                s.shape not in ("bar", "tile", "line", "area", "stem", "tick", "errorbar", *BAND_SHAPES):
            # (a marker named by its own data label - a word, not a value -
            # in a graph with no keys
            # of its own, takes no name from other graphs' keys by colour:
            # s41586-025-09215-4-005's panel a, nine dots each labelled,
            # its grey "Human" no "Control" of panel b's legend)
            return self.by_colour.get((g["no"], color_name(s.rgb)[1]))
        return (self.by_colour.get((g["no"], _seen_colour(s))) or self._figure_series(s, g)
                or self._by_form(g, s))

    def _like_keyed(self, g: GraphOut, fig: str) -> bool:
        """Is graph g a panel of the size of every panel of figure `fig`
        that has keys (within 10% each way)?  Small multiples share one
        legend; an inset or a panel of another kind does not (log-inset's
        insets, 2610.30307v1-011's bar chart beside its scatter)."""
        keyed = self.keyed_in.get(fig)
        if not keyed:
            return False
        return all(like_panels(g, self.graph_at[k]) for k in keyed)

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

    def _by_form(self, g: GraphOut, s: Symbol) -> str:
        """A chart that colours its points along a scale (by year, say)
        keeps the legend's shapes but not its colours: when every legend key
        of the graph has a different shape, and the marks of this one's shape
        are in three colours or more, a point takes the name of the key with
        its shape (horowitz2014-004)."""
        form = (s.shape, bool(s.filled))
        named = self.form_keys.get(g["no"], {}).get(form, "")
        if named and (g["no"], form) not in self._form_colours:
            x0, y0, x1, y1 = g["rect"]
            self._form_colours[g["no"], form] = len({o.rgb for o in self.symbols if (o.shape, bool(o.filled)) == form and
                                                     x0 <= o.cx <= x1 and y0 <= o.cy <= y1})
        return named if named and self._form_colours[g["no"], form] >= _FORM_COLOURS_MIN else ""

    def _figure_series(self, s: Symbol, g: GraphOut) -> str:
        """(cached: the answer depends only on the colour, the marker and
        the graph)"""
        rgb = s.rgb
        if not rgb or not self.figure:
            return ""
        key = (rgb, symbol_signature(s), s.shape, g["no"])
        if key not in self._figure_cache:
            self._figure_cache[key] = self._figure_series_uncached(s, g)
        return self._figure_cache[key]

    def _figure_series_uncached(self, s: Symbol, g: GraphOut) -> str:
        """A data line is not named by a marker key outside all graphs that
        merely shares its colour: song2025rigorous-002's black phase-plot
        path (no legend of its own) is not the black dot of panel e's key
        ("Correct model but there are ...").  Where the legends of two figures
        give one colour two names, that of the graph's own figure
        counts (ipdps25-1-010's Figures 10 and 11: "Autophase feature",
        "Autophase")."""
        # (nor by the legend of another numbered figure: the user's
        # 2017-sqj-024, Figure 15's grey bars over Figure 16's legend)
        fig = self.figure_of.get(g["no"]) or ""
        figure = [(rgb, sig, label, self.figure_of.get(h["no"]) or "", k) for rgb, sig, label, k in self.figure
                  if not self.homes.parted(k.cx, k.cy, h := self.homes.of(k), g)]
        if s.shape == "line" or not figure:
            return ""
        rgb = s.rgb
        same = {label for _, sig, label, *_ in figure if sig == symbol_signature(s)}
        if len(same) == 1:                 # the same marker as one key
            return same.pop()
        keys = [(max(abs(a - b) for a, b in zip(rgb or (), k)), label, of) for k, _, label, of, _key in figure]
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
        # (its colour alone last: a marker's only from a key that stands for its colour)
        key = next(k for *_, lb, _of, k in figure if lb == label)
        if s.shape not in ("bar", "stem", "tick", "area") and not s.shape.startswith(("box-", "band-")) and \
                not by_colour(key, [k for *_, k in self.figure if self.homes.of(k) is self.homes.of(key)]):
            return ""
        return label
