"""A legend in two parts under a heading each, one naming the markers'
shapes and one their colours: every point has a name from both, each
written in a column of its own (the user's 2411.16433v1-211: "Model", eight
grey shapes, and "Token", five coloured circles).
"""

from __future__ import annotations

from typing import Callable

from ...colours import is_coloured, is_grey
from ...geometry import path_bbox, vertices
from ...marks.symbols import symbol_signature
from ...model import BAND_SHAPES, GraphOut, Legend, LegendParts, Path, Symbol, Text
from ...parse import parse_number

_LEAST = 2             # two shapes and two colours or more (2411.16433v1-211: 8 and 5)
_COLUMN_PT = 0.5       # the keys one under another within 0.5 pt (0.0)
_SAME = 0.01           # a point of its colour: each channel within 0.01 (0.0)
_OUTLINE_SAME = 0.05   # a corner at its place in the shape within a twentieth of its size (0.0)
_HEAD_STEPS = 1.6      # a heading over its first key by 1.6 steps between keys or less (1.05)
_HEAD_LEFT_EMS = 3.0   # and it starts by the keys or their names: within 3 of its size of the keys (2.0)
_POINTS_SHARE = 0.8    # four points in five of a graph have a shape and a colour of the legend's, or more (1.0)
_NO_MARKS = frozenset(BAND_SHAPES) | {"line", "bar", "area", "tile", "stem", "tick", "errorbar"}

class _Shapes:
    """What a marker's outline looks like, whatever its size and colour."""

    def __init__(self, paths: list[Path]) -> None:
        self.paths = {p.idx: p for p in paths}

    def corners(self, s: Symbol) -> list[tuple[float, float]]:
        """A polygon's corners, in its box from 0 to 1 each way (seaborn's
        filled plus, filled cross and pentagon are all polygons)."""
        p = self.paths.get(s.idx)
        if p is None or s.shape != "polygon":
            return []
        x0, y0, x1, y1 = path_bbox(p)
        w, h = x1 - x0 or 1.0, y1 - y0 or 1.0
        return [((x - x0) / w, (y - y0) / h) for sp in p.subpaths for x, y in vertices(sp)]

    def alike(self, a: Symbol, b: Symbol) -> bool:
        """Are the two markers of one shape, both filled or both open?"""
        if symbol_signature(a)[:2] != symbol_signature(b)[:2]:
            return False
        p, q = self.corners(a), self.corners(b)
        return all(any(abs(x - u) <= _OUTLINE_SAME and abs(y - v) <= _OUTLINE_SAME for u, v in there)
                   for here, there in ((p, q), (q, p)) for x, y in here)


def _heading(group: list[tuple[Symbol, str]], step: float, texts: list[Text]) -> str:
    """The words just over a group's first key, level with no key of it."""
    top = group[0][0]
    over = [t for t in texts if t.text.strip() and not t.rotated and parse_number(t.text) is None and
            0.5 * step < t.center[1] - top.cy <= _HEAD_STEPS * step and abs(t.bbox[0] - top.cx) <= _HEAD_LEFT_EMS * t.size]
    return min(over, key=lambda t: t.center[1]).text.strip() if over else ""


def _colour_name(s: Symbol, colours: list[tuple[Symbol, str]]) -> str:
    return next((name for k, name in colours if s.rgb is not None and k.rgb is not None and
                 all(abs(p - q) <= _SAME for p, q in zip(k.rgb, s.rgb))), "")


def two_part_legend(symbols: list[Symbol], legend: Legend, graphs: list[GraphOut], texts: list[Text], paths: list[Path],
                    graph_of: Callable[[Symbol], GraphOut]) -> list[Symbol]:
    """Name the points of the graphs a legend of two parts describes by
    both, "colour, shape", the names and their headings on the graph
    (legend_parts).  Returns the marks beside the headings, no keys."""
    marks = [(s, name) for s, name in legend.items() if name and s.shape not in _NO_MARKS and s.rgb is not None]
    greys = [k for k in marks if k[0].rgb is not None and is_grey(k[0].rgb)]
    column = sorted((k for k in marks if greys and abs(k[0].cx - greys[0][0].cx) <= _COLUMN_PT), key=lambda k: -k[0].cy)
    colours = [k for k in column if k[0].rgb is not None and is_coloured(k[0].rgb)]
    if len(colours) < _LEAST:
        return []
    shades = [k for k in column if k not in colours]
    shade = max((k[0].rgb for k in shades), key=lambda c: sum(k[0].rgb == c for k in shades), default=None)
    forms = [k for k in shades if k[0].rgb == shade]
    look = _Shapes(paths)
    if len(forms) < _LEAST or any(not look.alike(k[0], colours[0][0]) for k in colours) or \
            any(look.alike(a[0], b[0]) for n, a in enumerate(forms) for b in forms[n + 1:]) or \
            len({name for _s, name in forms + colours}) < len(forms) + len(colours):
        return []
    step = min(a[0].cy - b[0].cy for a, b in zip(column, column[1:]))
    heads = _heading(forms, step, texts), _heading(colours, step, texts)
    if not all(heads) or heads[0] == heads[1] or {*heads} & {name for _s, name in forms + colours}:
        return []
    named = False
    for g in graphs:
        points = [s for s in symbols if s not in legend and s.shape not in _NO_MARKS and graph_of(s) is g]
        both = [(s, _colour_name(s, colours), next((name for k, name in forms if look.alike(s, k)), "")) for s in points]
        if not both or sum(bool(c and f) for _s, c, f in both) < _POINTS_SHARE * len(both):
            continue
        of = {name: (name, "") for _k, name in forms} | {name: ("", name) for _k, name in colours}
        for s, colour, form in both:
            if colour and form:
                s.series_name = f"{colour}, {form}"
                of[s.series_name] = (form, colour)
        g["legend_parts"] = LegendParts(heads, of)
        if not named:
            for k, _name in forms + colours:
                k.key_of = g["no"]
        named = True
    return [s for s, name in column if name in heads] if named else []
