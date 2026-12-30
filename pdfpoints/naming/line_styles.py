"""Series told apart by their lines alone: markers alike in shape and
colour, on a solid line and a dashed one, each named by its line's sample
in the legend (NameRecall22ICPC-006: "Informative" and "Inf-reorder", both
blue dots, solid and dashed, in five plots).
"""

from __future__ import annotations

import math
from typing import Optional

from ..geometry import path_bbox, vertices
from ..marks.symbols import symbol_signature
from ..model import RGB, GraphOut, Legend, Path, Symbol
from ..spatial import SortedIndex

_SAMPLE_LEVEL_PT = 0.1     # a key's sample: a level stroke through its middle within 0.1 pt (0.0)
_SAMPLE_MID_FRAC = 0.2     # its middle within a fifth of its length of the key's (0.0)
_SAMPLE_MAX_SIZES = 20.0   # as long as twenty keys at most (8)
_ON_VERTEX_PT = 0.1        # a marker on a corner of its line within 0.1 pt (0.0)
_ON_LINE_MIN = 2           # a series' line meets two markers or more (12)

_Look = tuple[Optional[RGB], object]      # a line's colour and dashes


def _looks_of_keys(keys: list[tuple[Symbol, str]], strokes: SortedIndex[tuple[Path, float, float, float]]) -> dict[_Look, str] | None:
    """Each key's line, by colour and dashes, and its name; None when a key
    has no line of its own or two names share one."""
    out: dict[_Look, str] = {}
    for s, name in keys:
        look = next(((p.stroke_rgb, p.dash) for p, x0, x1, _y in strokes.between(s.cy - _SAMPLE_LEVEL_PT, s.cy + _SAMPLE_LEVEL_PT)
                     if s.size < x1 - x0 <= _SAMPLE_MAX_SIZES * s.size and
                     abs((x0 + x1) / 2 - s.cx) <= _SAMPLE_MID_FRAC * (x1 - x0)), None)
        if look is None or out.get(look, name) != name:
            return None
        out[look] = name
    return out


def name_by_line_style(symbols: list[Symbol], legend: Legend, graphs: list[GraphOut], paths: list[Path]) -> None:
    """Where two keys or more of a plot's legend are alike but for their
    lines, each marker of that look takes the name of the line it was drawn
    after, among the plot's lines with a corner at it (series_name, which
    the output takes over the namer's)."""
    keyed: dict[tuple[int, object], list[tuple[Symbol, str]]] = {}
    for s, name in legend.items():
        g = next((k for k, g in enumerate(graphs) if g["rect"][0] < s.cx < g["rect"][2] and g["rect"][1] < s.cy < g["rect"][3]), None)
        if g is not None and s.shape != "line" and name:
            keyed.setdefault((g, symbol_signature(s)), []).append((s, name))
    keyed = {k: v for k, v in keyed.items() if len({name for _, name in v}) > 1}
    if not keyed:
        return
    lines = [p for p in paths if p.stroke and not p.fill and len(p.subpaths) == 1]
    level = [(p, b[0], b[2], b[1]) for p in lines if len(p.subpaths[0].segs) == 1 and
             (b := path_bbox(p))[3] - b[1] <= _SAMPLE_LEVEL_PT]
    strokes = SortedIndex(level, key=lambda e: e[3])
    are_keys = {id(s) for s in legend.symbols()}
    for (g, look), keys in keyed.items():
        names = _looks_of_keys(keys, strokes)
        if names is None:
            continue
        x0, y0, x1, y1 = graphs[g]["rect"]
        mine = [s for s in symbols if id(s) not in are_keys and symbol_signature(s) == look and
                x0 - s.size <= s.cx <= x1 + s.size and y0 - s.size <= s.cy <= y1 + s.size]
        found: dict[int, tuple[int, str]] = {}           # (marker: its line's place in the drawing, and name)
        for p in lines:
            line_name = names.get((p.stroke_rgb, p.dash))
            if line_name is None or len(p.subpaths[0].segs) < _ON_LINE_MIN:
                continue
            corners = SortedIndex(vertices(p.subpaths[0]), key=lambda q: q[0])
            on = [s for s in mine if s.idx > p.idx and any(
                math.dist(q, (s.cx, s.cy)) <= _ON_VERTEX_PT for q in corners.between(s.cx - _ON_VERTEX_PT, s.cx + _ON_VERTEX_PT))]
            if len(on) >= _ON_LINE_MIN:
                for s in on:
                    if found.get(id(s), (-1, ""))[0] < p.idx:
                        found[id(s)] = (p.idx, line_name)
        for s in mine:
            if id(s) in found:
                s.series_name = found[id(s)][1]
