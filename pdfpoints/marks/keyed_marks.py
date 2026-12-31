"""Marks that only a legend shows to be markers: beside a column of marker
keys and their names stands one more name, and before it a mark that no
other rule knows (2401.16279-023's "FPM", a level stroke among squares,
discs and crosses).  The marks drawn just so in the plots are its points.
"""

from __future__ import annotations

import collections
from collections.abc import Sequence

from ..geometry import (
    inside_rect,
    longer_side,
    mid_point,
    mid_y,
    path_bbox,
    steps_between,
)
from ..model import Box, GraphGeometry, Path, Shape, Symbol, Text
from ..spatial import PointGrid

_KEYS_MIN = 3           # a column of three keys or more (2401.16279-023: 4)
_COLUMN_PT = 0.5        # their middles within 0.5 pt across (0.0)
_NAME_PT = 0.5          # their names starting as far from them, within 0.5 pt (0.0)
_NAME_EMS = 5.0         # and within five of their size (3.4)
_KEY_EMS = 0.15         # a key at least 0.15 of the names' size (horowitz2014-004: 0.29; stress-gg-heat-names-under, ticks: 0.02)
_LEVEL_EMS = 0.5        # key and name level within half its size
_LINE_GAPS = 1.5        # the name without a key within 1.5 of the keys' spacing of one of them
_MARK_MAX = 1.6         # its mark at most 1.6 times as large as the largest key (1.4; stress-tiny-panels-unread-keys, a cross's bar: 2.2)
_MARK_OFF_FRAC = 0.35   # its middle within 0.35 of the key's size of where a key would be (a three-armed one: 0.1)
_POINTS_MIN = 3         # three marks alike or more in the plots (54)
_SIDE_PT = 0.5          # not on a plot's side: a tick
_FORM_PT = 0.02         # drawn alike: every corner within 0.02 pt or so (their widths may differ: 0.7 for the key, 1.1 pt)
_UNKNOWN: tuple[Shape, ...] = ("unknown", "unknown-2", "unknown-3")

Form = tuple[tuple[tuple[float, float], ...], ...]


def _form(p: Path, b: Box) -> Form:
    """A path's corners from its box's lower left corner, coarsely."""
    return tuple(tuple((round((x - b[0]) / _FORM_PT / 2), round((y - b[1]) / _FORM_PT / 2))
                       for x, y in [sp.start, *(s[-1] for s in sp.segs)]) for sp in p.subpaths)


def _alike(a: Form, b: Form) -> bool:
    return len(a) == len(b) and all(len(s) == len(t) and all(abs(u[0] - v[0]) <= 1 and abs(u[1] - v[1]) <= 1 for u, v in zip(s, t))
                                    for s, t in zip(a, b))


def _on_side(b: Box, rect: Box) -> bool:
    """Whether a mark ends or is centred on a plot's side: a tick."""
    return any(abs(v - rect[k]) <= _SIDE_PT and b[1 - k % 2] <= rect[3 - k % 2] + _SIDE_PT and b[3 - k % 2] >= rect[1 - k % 2] - _SIDE_PT
               for k in range(4) for v in (b[k % 2], b[k % 2 + 2], mid_point(b)[k % 2]))


def _places_without_key(symbols: Sequence[Symbol], texts: Sequence[Text]) -> list[tuple[float, float, float]]:
    """(x, y, size): where a legend's name has no key beside it."""
    names = [t for t in texts if t.text.strip() and not t.rotated]
    by_level: dict[int, list[Text]] = collections.defaultdict(list)
    for t in names:
        by_level[round(mid_y(t.bbox))].append(t)
    keys: list[tuple[Symbol, float, Text]] = []
    for s in symbols:
        for t in (t for k in (-1, 0, 1) for t in by_level.get(round(s.cy) + k, ())):
            gap = t.bbox[0] - s.cx
            if s.size >= _KEY_EMS * t.size and s.size / 2 < gap <= _NAME_EMS * t.size and abs(mid_y(t.bbox) - s.cy) <= _LEVEL_EMS * t.size:
                keys.append((s, gap, t))
    columns: list[list[tuple[Symbol, float, Text]]] = []
    for key in sorted(keys, key=lambda k: k[0].cx):
        for col in columns[-3:]:
            if abs(col[0][0].cx - key[0].cx) <= _COLUMN_PT and abs(col[0][1] - key[1]) <= _NAME_PT:
                col.append(key)
                break
        else:
            columns.append([key])
    out: list[tuple[float, float, float]] = []
    for col in columns:
        levels = sorted({round(s.cy, 1) for s, _g, _t in col})
        if len(levels) < _KEYS_MIN:
            continue
        x, gap = col[0][0].cx, col[0][1]
        step = min(steps_between(levels))
        held = {id(t) for _s, _g, t in col}
        size = max(s.size for s, _g, _t in col)
        for t in names:
            y = mid_y(t.bbox)
            if id(t) not in held and any(c.isalpha() for c in t.text) and abs(t.bbox[0] - gap - x) <= _NAME_PT and min(abs(y - v) for v in levels) <= _LINE_GAPS * step:
                out.append((x, y, size))
    return out


def add_keyed_marks(symbols: list[Symbol], paths: list[Path], graphs: list[GraphGeometry], texts: list[Text]) -> list[Symbol]:
    """The marks a legend shows to be markers and no other rule knows, with
    their key: a level or upright stroke by itself is a "hline" or "vline"
    (matplotlib's "_" and "|"), any other an "unknown"."""
    if not graphs or not (places := _places_without_key(symbols, texts)):
        return symbols
    have = {k for s in symbols for k in (s.idx, s.last_step)}
    small: PointGrid[tuple[Path, Box]] = PointGrid(max(size for *_xy, size in places))
    for p in paths:
        if (p.stroke or p.fill) and p.idx not in have:
            b = path_bbox(p)
            if 0 < longer_side(b) <= _MARK_MAX * max(size for *_xy, size in places):
                small.add((p, b), *mid_point(b))
    out = list(symbols)
    unknown = iter(_UNKNOWN)
    done: list[Form] = []
    for x, y, size in places:
        near = [(p, b) for p, b in small.near(x, y) if max(abs(mid_point(b)[0] - x), abs(mid_point(b)[1] - y)) <= _MARK_OFF_FRAC * size]
        if any(max(abs(s.cx - x), abs(s.cy - y)) <= _MARK_OFF_FRAC * size for s in symbols):
            continue        # (a key known after all: horowitz2014-004's "Intel", its outline)
        if len(near) != 1 or any(_on_side(near[0][1], g["rect"]) for g in graphs):
            continue
        key, box = near[0]
        form = _form(key, box)
        if any(_alike(form, f) for f in done):
            continue
        alike = [(p, b) for cell in small.cells.values() for p, b in cell if p.stroke == key.stroke and p.fill == key.fill and
                 _alike(_form(p, b), form)]
        points = [(p, b) for p, b in alike if p is key or any(
            inside_rect(g["rect"], *mid_point(b)) and not _on_side(b, g["rect"]) for g in graphs)]
        if len(points) - 1 < _POINTS_MIN:
            continue
        done.append(form)
        lone = len(key.subpaths) == 1 and not key.subpaths[0].closed and key.subpaths[0].segs.single_line_end() is not None
        flat = min(box[2] - box[0], box[3] - box[1]) <= _FORM_PT
        shape: Shape | None = ("hline" if box[2] - box[0] > box[3] - box[1] else "vline") if lone and flat else next(unknown, None)
        if shape is None:
            break
        for p, b in points:
            cx, cy = mid_point(b)
            out.append(Symbol(shape=shape, cx=cx, cy=cy, size=longer_side(b), filled=False,
                              rgb=p.stroke_rgb if p.stroke else p.fill_rgb, idx=p.idx, clip=p.clip, res=p.draw.res, tool=p.draw.tool))
    return sorted(out, key=lambda s: s.idx) if len(out) > len(symbols) else symbols
