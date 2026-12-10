"""Series names: each symbol named from the legend - its key, its colour,
its outline - and from the names given at a series' end.
"""

from __future__ import annotations

from typing import TypeVar

from ...colours import color_name
from ...context import PRODUCER
from ...geometry import rect_distance
from ...marks.symbols import symbol_signature
from ...model import BAND_SHAPES, RGB, GraphOut, Legend, Symbol
from ...text.items import parse_number

_K = TypeVar("_K")
GNo = int                                # a graph number (model.GraphOut's "no")
Signature = tuple[str, bool, str]        # marker signature (shape, filled, colour: symbol_signature)


def _claim(table: dict[_K, str | None], key: _K, label: str) -> None:
    """Record that `key` is named `label`; a key claimed by two different
    labels is ambiguous (None) and names nothing."""
    table[key] = label if table.get(key, label) == label else None


def _nearest_graph(graphs: list[GraphOut], s: Symbol) -> GraphOut:
    if not s.get("frame") and not any(rect_distance(g["rect"], s["cx"], s["cy"]) == 0 for g in graphs):
        on = [g for g in graphs if (pp := g.get("paper")) and
              pp[0] <= s["cx"] <= pp[2] and pp[1] <= s["cy"] <= pp[3]]
        if len(on) == 1:
            return on[0]          # (on one chart's paper: graphs.set_graph_backgrounds)
    if s.get("frame") and not any(rect_distance(g["rect"], s["cx"], s["cy"]) == 0 for g in graphs):
        from ...graphs import nearest_to_frame
        return nearest_to_frame(graphs, s["frame"])
    return min(graphs, key=lambda g: rect_distance(g["rect"], s["cx"], s["cy"]))


_OUTSIDE_SIZES = 0.5     # a key outside every graph by half its size
_KEY_SIZE_SAME = 0.1     # keys of one size within 10%
_WHITE = 0.97            # channels over 0.97: white
_BARS_NAMED_MIN = 3      # bar colours named: 3 bars or more
_BARS_NAMED_FRAC = 0.75  # with names for 75% of them
_SWATCH_COLOUR = 0.03    # a colour matching a swatch within 0.03


class SeriesNamer:
    """Gives each symbol its series name, from (in order of preference):
    the legend of its line (line charts), a legend key with the same marker
    in its graph, a colour swatch of its colour in its graph, or a figure
    legend outside every graph (small multiples) matched by marker or by
    colour.  Legend keys are named by their own label."""

    def __init__(self, symbols: list[Symbol], legend: Legend, graphs: list[GraphOut], line_names: dict[int, str], end_names: dict[tuple[GNo, Signature], str] | None = None) -> None:
        self.legend = legend
        self.line_names = line_names
        self.by_marker: dict[tuple[GNo, Signature], str | None] = {}  # (graph no, marker signature) -> label / None
        self.by_colour: dict[tuple[GNo, str], str | None] = {}       # (graph no, colour) -> label / None (swatches)
        self.key_colour: dict[tuple[GNo, str], str | None] = {}      # (graph no, colour) -> label / None (any filled key)
        self.by_shape: dict[tuple[GNo, str, str], str | None] = {}   # (graph no, shape, colour) -> label / None (image markers)
        # graph no -> {(shape, filled): label} when the keys' shapes differ
        self.form_keys: dict[GNo, dict[tuple[str, bool], str]] = {}
        self.figure: list[tuple[RGB, Signature, str]] = []  # (rgb, signature, label) of keys outside all graphs
        self.by_outline: dict[tuple[GNo, str, str], str | None] = {}  # (graph no, shape, outline colour) -> label (white keys)
        self.swatches: dict[GNo, list[tuple[RGB, str]]] = {}  # graph no -> [(rgb, label)] of its colour swatches
        self.page_colour: dict[str, str | None] = {}  # colour -> label / None, of every graph's swatches
        self.keyed: set[GNo] = set()  # numbers of the graphs with legend keys of their own
        self._figure_cache: dict[tuple[RGB, Signature, str], str] = {}
        self._near_cache: dict[tuple[GNo, tuple[float, ...]], str] = {}
        form_labels: dict[GNo, dict[tuple[str, bool], list[str]]] = {}  # (form_keys, before the check)
        self._shared: dict[object, bool] = {}         # graph no -> shares two page swatch colours
        self.symbols = symbols
        for s, label in legend.items():
            g = _nearest_graph(graphs, s)
            # (the same marker with different labels is ambiguous)
            _claim(self.by_marker, (g["no"], symbol_signature(s)), label)
            # (a marker drawn as an image is filled, while its key may have
            # been exported as an outline: shape and colour must do)
            _claim(self.by_shape, (g["no"], s["shape"], color_name(s["rgb"])[1]), label)
            if label:
                form_labels.setdefault(g["no"], {}).setdefault(
                    (s["shape"], bool(s.get("filled"))), []).append(label)
            self.keyed.add(g["no"])
            if s["filled"] and s["rgb"]:
                # (a stacked area takes the name of a filled key of its
                # colour, whatever its shape: economies-open-intelligence-
                # 005's legend circles)
                _claim(self.key_colour, (g["no"], color_name(s["rgb"])[1]), label)
            if s["shape"] in ("rectangle", "square") and s["filled"]:
                _claim(self.by_colour, (g["no"], color_name(s["rgb"])[1]), label)
                if label:
                    _claim(self.page_colour, color_name(s["rgb"])[1], label)
                if label and s["rgb"]:
                    self.swatches.setdefault(g["no"], []).append((s["rgb"], label))
            # (wholly outside: the top key of Memory_systems_cacheDRAMdisk-051's
            # legend, inside a plot, reaches 0.01 pt past its top edge)
            if s["rgb"] and all(rect_distance(g["rect"], s["cx"], s["cy"]) > _OUTSIDE_SIZES * s["size"]
                                for g in graphs):
                self.figure.append((s["rgb"], symbol_signature(s), label))
        # a swatch drawn as an outline only, among filled swatches of its
        # size, is white (the legend box's colour shows through):
        # Memory_systems_cacheDRAMdisk-051's "System Overhead + DRAM"
        filled_labels = {lb for k, lb in legend.items()
                         if k["shape"] in ("rectangle", "square") and k["filled"]}
        for s, label in legend.items():
            if not label or s["filled"] or s["shape"] not in ("rectangle", "square") or \
                    label in filled_labels:
                continue
            g = _nearest_graph(graphs, s)
            sizes = [k["size"] for k, lb in legend.items()
                     if lb in filled_labels and k["filled"] and
                     _nearest_graph(graphs, k) is g]
            if not sizes or not any(abs(z - s["size"]) <= _KEY_SIZE_SAME * s["size"] for z in sizes):
                continue
            white = (1.0, 1.0, 1.0)
            _claim(self.by_colour, (g["no"], color_name(white)[1]), label)
            _claim(self.page_colour, color_name(white)[1], label)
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
            out = swatch.get("outline_rgb")
            if not (swatch["filled"] and out and swatch["rgb"] and min(swatch["rgb"]) > _WHITE and
                    min(out) <= _WHITE):
                continue
            g = _nearest_graph(graphs, swatch)
            for filled in (False, True):
                seen_as: Symbol = {**swatch, "filled": filled, "rgb": out}
                self.by_marker.setdefault((g["no"], symbol_signature(seen_as)), label)
            _claim(self.by_outline, (g["no"], swatch["shape"], color_name(out)[1]), label)

        # (marker series named by a description at one end: endnames.py)
        for key, label in (end_names or {}).items():
            self.by_marker.setdefault(key, label)

    def name(self, s: Symbol, g: GraphOut) -> str:
        """Series name of symbol `s` in graph `g`."""
        named = self.line_names.get(id(s)) or self.by_marker.get((g["no"], symbol_signature(s)))
        if named:
            return named
        if s.get("image"):
            named = self.by_shape.get((g["no"], s["shape"], color_name(s["rgb"])[1]))
            if named:
                return named
        if s.get("outline_rgb") and s not in self.legend:
            named = self.by_outline.get((g["no"], s["shape"], color_name(s["outline_rgb"])[1]))
            if named:
                return named
        if s in self.legend:
            return self.legend[s]
        if s["shape"] == "area":
            named = self.key_colour.get((g["no"], color_name(s["rgb"])[1]))
            if named:
                return named
        if s["shape"] == "bar" and self._bar_per_category(g):
            # (each category its own bar and colour: the colour stands for
            # the category, which names the bar - no other graph's key:
            # 1356058.1356080-007's Figure 6, four bars in four greys, two
            # of them the greys of Figure 5's legend and of a triangle key)
            return self.by_colour.get((g["no"], color_name(s["rgb"])[1])) or \
                self._by_form(g, s) or self._by_near_swatch(g, s)
        if s.get("label") and g["no"] not in self.keyed and parse_number(s["label"]) is None and \
                s["shape"] not in ("bar", "tile", "line", "area", "stem", "tick", "errorbar", *BAND_SHAPES):
            # (a marker named by its own data label - a word, not a value -
            # in a graph with no keys
            # of its own, takes no name from other graphs' keys by colour:
            # s41586-025-09215-4-005's panel a, nine dots each labelled,
            # its grey "Human" no "Control" of panel b's legend)
            return self.by_colour.get((g["no"], color_name(s["rgb"])[1])) or ""
        return (self.by_colour.get((g["no"], color_name(s["rgb"])[1])) or self._figure_series(s)
                or self._by_form(g, s) or self._by_near_swatch(g, s) or self._page_swatch(g, s))

    def _bar_per_category(self, g: GraphOut) -> bool:
        """Is graph g a bar chart with a category axis, one bar at each of
        its categories (three or more), no two in the same colour, no legend
        keys of its own, and not three quarters of its bars or more named,
        each by its own key, outside the graph?"""
        key = ("per_category", g["no"])
        if key in self._shared:
            return self._shared[key]
        ans = False
        if g["no"] not in self.keyed:
            for orient in ("x", "y"):
                a = g[orient] if orient in g else None  # noqa: SIM401 - keeps the TypedDict value type
                m = a.get("map", {}) if a else {}
                if m.get("kind") != "nominal":
                    continue
                x0, y0, x1, y1 = g["rect"]
                bars = [o for o in self.symbols if o["shape"] == "bar" and
                        x0 - 1 <= o["cx"] <= x1 + 1 and y0 - 1 <= o["cy"] <= y1 + 1]
                at = [round(o["cx"] if orient == "x" else o["cy"], 0) for o in bars]
                cols = [color_name(o["rgb"])[1] for o in bars if o.get("rgb")]
                if len(bars) >= _BARS_NAMED_MIN and len(set(at)) == len(bars) and len(set(cols)) == len(bars):
                    # (unless keys outside the graph name three quarters of
                    # the bars or more, each its own: 3485513-020's chart of
                    # benchmarks, its legend naming 6 of its 7 bars)
                    names = [nm for nm in (self._figure_series(o) for o in bars) if nm]
                    ans = not (len(names) >= _BARS_NAMED_FRAC * len(bars) and len(set(names)) == len(names))
        self._shared[key] = ans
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
        if g["no"] in self.keyed or not s.get("rgb"):
            return ""
        name = self.page_colour.get(color_name(s["rgb"])[1])
        if not name:
            return ""
        if g["no"] not in self._shared:
            near = set()
            x0, y0, x1, y1 = g["rect"]
            for o in self.symbols:
                if o.get("rgb") and x0 <= o["cx"] <= x1 and y0 <= o["cy"] <= y1:
                    near.add(color_name(o["rgb"])[1])
            self._shared[g["no"]] = sum(1 for c in near if self.page_colour.get(c)) >= 2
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
        rgb = s.get("rgb")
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
        return keys.get((s["shape"], bool(s.get("filled")))) or ""

    def _figure_series(self, s: Symbol) -> str:
        """(cached: the answer depends only on the colour and the marker)"""
        rgb = s["rgb"]
        if not rgb or not self.figure:
            return ""
        key = (rgb, symbol_signature(s), s["shape"])
        if key not in self._figure_cache:
            self._figure_cache[key] = self._figure_series_uncached(s)
        return self._figure_cache[key]

    def _figure_series_uncached(self, s: Symbol) -> str:
        """A data line is not named by a marker key outside all graphs that
        merely shares its colour: song2025rigorous-002's black phase-plot
        path (no legend of its own) is not the black dot of panel e's key
        ("Correct model but there are ...")."""
        if s["shape"] == "line":
            return ""
        rgb = s["rgb"]
        same = {label for _, sig, label in self.figure if sig == symbol_signature(s)}
        if len(same) == 1:                 # the same marker as one key
            return same.pop()
        near = [(max(abs(a - b) for a, b in zip(rgb or (), k)), label) for k, _, label in self.figure]
        d, label = min(near)
        if d > max(_SWATCH_COLOUR, PRODUCER.colour_tolerance):
            return ""
        # keys of that colour with other markers: only one may match
        if len({lb for dd, lb in near if dd <= max(_SWATCH_COLOUR, PRODUCER.colour_tolerance)}) > 1 and s["shape"] not in ("line", "bar", "stem", "tick") and not s["shape"].startswith("box-"):
            return ""
        return label
