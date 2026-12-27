"""A legend with grey keys names shapes, not colours: the plots' points come
in colours that say something else.
"""

from __future__ import annotations

from typing import Callable

from ...charts.samples import Sample, legend_samples
from ...colours import is_coloured, is_grey
from ...geometry import height, in_a_plot, mid_y
from ...model import BAND_SHAPES, GraphOut, Legend, Path, Shape, Symbol, Text
from ...parse import parse_number

_LEVEL_PT = 3.0        # samples and markers of one legend row: level within 3 pt (2609.37725v1-026: 0.0)
_SAME = 0.01           # a point of its colour: each channel within 0.01
_NAME_EMS = 2.0        # its name within 2 font sizes right of it
_LEAST = 2             # two colours and two shapes or more
_WHITE = 0.97          # a key filled white: every channel over 0.97 (2612.14811v1-010: 1.0)
_MARKERS: tuple[Shape, ...] = ("circle", "square", "triangle", "diamond", "plus", "cross", "asterisk")

Form = tuple[Shape, bool]     # a shape, and whether it is filled with a colour (or grey), not white or open


def _form(s: Symbol) -> Form:
    return s.shape, bool(s.filled) and s.rgb is not None and min(s.rgb) <= _WHITE


def _wears(s: Symbol, key: Symbol) -> bool:
    """Has mark s the coloured outline of the key, if the key has one?"""
    ring = key.outline_rgb
    if ring is None or not is_coloured(ring):
        return True
    return s.outline_rgb is not None and all(abs(p - q) <= _SAME for p, q in zip(ring, s.outline_rgb))


class GreyKeys:
    """The rows of grey keys on a page and what they name."""

    def __init__(self, symbols: list[Symbol], legend: Legend, graphs: list[GraphOut], texts: list[Text], paths: list[Path],
                 graph_of: Callable[[Symbol], GraphOut]) -> None:
        self.symbols, self.legend, self.graphs, self.texts, self.paths, self.graph_of = symbols, legend, graphs, texts, paths, graph_of
        keys = [(s, lab) for s, lab in legend.items() if s.shape in _MARKERS and s.rgb is not None and is_grey(s.rgb) and
                lab and parse_number(lab) is None]
        self.rows: list[list[tuple[Symbol, str]]] = []
        for key in keys:
            row = [k for k in keys if abs(k[0].cy - key[0].cy) <= _LEVEL_PT]
            if row[0] is key and len({_form(s) for s, _lab in row}) == len(row) >= _LEAST:
                self.rows.append(row)

    def _samples(self, y: float) -> list[tuple[Sample, str]]:
        """The plain line samples level with y, no marker on them, each
        with the name right of it."""
        out: list[tuple[Sample, str]] = []
        for sm in legend_samples(self.paths):
            b = sm.outline
            if abs(mid_y(b) - y) > _LEVEL_PT or any(b[0] <= s.cx <= b[2] and abs(s.cy - y) <= _LEVEL_PT for s in self.symbols):
                continue
            beside = [t for t in self.texts if t.text.strip() and t.value is None and not t.rotated and
                      abs(mid_y(t.bbox) - y) <= _LEVEL_PT and 0 <= t.bbox[0] - b[2] <= _NAME_EMS * t.size]
            if beside:
                out.append((sm, min(beside, key=lambda t: t.bbox[0]).text.strip()))
        return out

    def two_factors(self) -> None:
        """A legend row over plots that names colours by plain line samples
        and shapes by grey markers: a point takes both names, "CLM, W/ FLOPs
        Reward" (2609.37725v1-026's Figure 21: blue and pink samples, a
        grey circle and a grey square; its points had no name)."""
        for row in self.rows:
            y = row[0][0].cy
            colours = {sm.rgb: name for sm, name in self._samples(y) if sm.rgb is not None and is_coloured(sm.rgb)}
            if len(set(colours.values())) < _LEAST:
                continue
            shapes = {_form(s): lab for s, lab in row}
            under = [g for g in self.graphs if 0 <= y - g["rect"][3] <= height(g["rect"])]
            for s in self.symbols:
                rgb = s.rgb
                if s in self.legend or s.series_name or rgb is None or not any(self.graph_of(s) is g for g in under):
                    continue
                shape = shapes.get(_form(s))
                colour = next((nm for c, nm in colours.items() if all(abs(p - q) <= _SAME for p, q in zip(c, rgb))), None)
                if shape and colour:
                    s.series_name = f"{colour}, {shape}"

    def shapes_alone(self) -> None:
        """A row of grey keys alone, one of them a coloured marker's shape
        in every plot of its figure: a point takes its shape's name whatever
        its colour (of a key with a coloured outline, the points with that
        outline: 2609.37725v1-026's Figure 20, "final Pareto frontier"
        ringed in gold), and the one line of a plot, with its band, the name of
        the one grey line sample (2612.14811v1-010: "Included model",
        "Excluded model", "Reproduction" and "Anchored trend (95% band)"
        in the four colours of the figure's headings)."""
        for row in self.rows:
            y = row[0][0].cy
            samples = self._samples(y)
            if any(sm.rgb is None or not is_grey(sm.rgb) for sm, _name in samples) or \
                    any(in_a_plot(self.graphs, s.cx, s.cy) for s, _lab in row):
                continue
            home = self.graph_of(row[0][0])
            figure = [g for g in self.graphs if g is home or home.get("figure") and g.get("figure") == home["figure"]]
            shapes = {_form(s): (s, lab) for s, lab in row}
            of = {id(g): [s for s in self.symbols if s not in self.legend and self.graph_of(s) is g] for g in figure}
            coloured = {_form(s) for own in of.values() for s in own if s.shape in _MARKERS and s.rgb is not None and is_coloured(s.rgb)}
            if not coloured or not coloured <= set(shapes):
                continue
            for own in of.values():
                lines = {s.idx for s in own if s.shape == "line"}
                for s in own:
                    if s.series_name:
                        continue
                    if s.shape in _MARKERS and (key := shapes.get(_form(s))):
                        s.series_name = key[1] if _wears(s, key[0]) else ""
                    elif len(samples) == 1 and len(lines) == 1 and (s.shape == "line" or s.shape in BAND_SHAPES):
                        s.series_name = samples[0][1]
