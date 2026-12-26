"""Series named inside their legend's keys: a pile of filled boxes, each in
a series' colour with its name written on it.
"""

from __future__ import annotations

from collections.abc import Sequence

from ..geometry import encloses, height, mid_x, mid_y, width
from ..model import RGB, Box, GraphOut, RectPart, Symbol, Text

_BOXES_MIN = 2          # two boxes or more (JSS2023_microservice_evolution-011: 3)
_PILE_PT = 0.5          # of one size and one column (or row), each on the one before, within 0.5 pt (0.0)
_NAMED_SHAPES = ("area", "bar")


def _named_boxes(texts: list[Text], rects: Sequence[RectPart], graphs: list[GraphOut]) -> list[tuple[Box, RGB, str]]:
    """Filled boxes outside the plots that hold one text each: (box, its
    colour, the text)."""
    out: dict[tuple[float, ...], tuple[Box, RGB, str]] = {}
    for r in rects:
        b, fill = r["box"], r["fill"]
        if fill is None or any(encloses(g["rect"], b) for g in graphs):
            continue
        held = [t for t in texts if t.text.strip() and b[0] < mid_x(t.bbox) < b[2] and b[1] < mid_y(t.bbox) < b[3]]
        if len(held) == 1 and b[0] <= held[0].bbox[0] and held[0].bbox[2] <= b[2] and b[3] - b[1] <= 2 * held[0].size:
            out[tuple(round(v, 1) for v in b)] = (b, fill, held[0].text.strip())
    return sorted(out.values(), key=lambda e: (e[0][1], e[0][0]))


def name_by_boxes(symbols: list[Symbol], texts: list[Text], rects: Sequence[RectPart], graphs: list[GraphOut]) -> None:
    """The points of areas and bars without a name take the one written in
    the box of their colour, where such boxes stand in a pile, all of one
    size, each of another colour with another name, and every area or bar
    has its colour among them (JSS2023_microservice_evolution-011:
    "miscellaneous", "service" and "technical" on green, yellow and blue,
    for eleven plots of stacked areas)."""
    marks = [s for s in symbols if s.shape in _NAMED_SHAPES and not s.patch]
    colours = {s.rgb for s in marks}
    if len(colours) < _BOXES_MIN or any(s.label or s.series_name for s in marks):
        return
    pile: list[tuple[Box, RGB, str]] = []
    for b, rgb, name in _named_boxes(texts, rects, graphs):
        if rgb not in colours:
            continue
        if pile:
            a = pile[-1][0]
            alike = abs(width(a) - width(b)) <= _PILE_PT and abs(height(a) - height(b)) <= _PILE_PT
            on = abs(a[0] - b[0]) <= _PILE_PT and abs(b[1] - a[3]) <= _PILE_PT or abs(a[1] - b[1]) <= _PILE_PT and abs(b[0] - a[2]) <= _PILE_PT
            if not (alike and on):
                return
        pile.append((b, rgb, name))
    names = {rgb: name for _b, rgb, name in pile}
    if len(pile) < _BOXES_MIN or set(names) != colours or len(names) < len(pile) or len(set(names.values())) < len(pile):
        return
    for s in marks:
        if s.rgb is not None:
            s.series_name = names[s.rgb]
