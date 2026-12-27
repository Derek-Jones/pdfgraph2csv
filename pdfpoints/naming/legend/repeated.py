"""Legends drawn twice: a graph and its inset (or two panels), each with a
legend of the same names.  Where one lies over the other, or over the
other graph's points, a key's nearest label may be another legend's; but
both are laid out by one rule, so that each name's key stands at one
offset from it, in the look it has in the other legend.  And gnuplot's
legends, names set flush right with their keys after them, where a point
of the graph stands just before a name.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

from ...geometry import inside_rect
from ...model import BAND_SHAPES, Box, GraphOut, Shape, Symbol, Text
from ...spatial import SortedIndex
from ...text.items import is_number

_NAME_MAX_CHARS = 60    # a name of 60 characters at most (keys._LABEL_MAX_CHARS)
_COPIES_MAX = 12        # names standing on the page 2 to 12 times (a grid of panels)
_EDGE_PT = 0.2          # a column's names end (or start) level within 0.2 pt (pdf-stress seed 20, 1639d245fb57: 0)
_OFFSET_PT = 0.3        # and their keys stand off them alike within 0.3 pt (1639d245fb57: 0.1)
_KEY_REACH_EMS = 8.0    # a key within 8 font sizes of its name's end (351eb6c9767e: 4)
_KEY_LEVEL_EMS = 0.7    # and level with it within 0.7
_RGB_SAME = 0.02        # one colour: each channel within 0.02

_NO_KEYS: frozenset[Shape] = frozenset({"bar", "stem", "tick", "tile", "errorbar", "area", "line"})

_Look = tuple[str, bool, tuple[float, ...]]


def _look(s: Symbol) -> _Look:
    return s.shape, bool(s.filled), tuple(s.rgb or (0.0, 0.0, 0.0))


def _alike(a: _Look, b: _Look) -> bool:
    return a[:2] == b[:2] and all(abs(u - v) <= _RGB_SAME for u, v in zip(a[2], b[2]))


def _marks_by_level(symbols: list[Symbol]) -> SortedIndex[int]:
    """The marks that may be keys, by their level: no bar, tile, line ..."""
    return SortedIndex([i for i, s in enumerate(symbols) if s.shape not in _NO_KEYS and s.shape not in BAND_SHAPES],
                       key=lambda i: symbols[i].cy)


def _column_keys(column: list[tuple[float, Text]], symbols: list[Symbol], by_y: SortedIndex[int]) -> list[dict[str, list[int]]]:
    """The ways a column of names (each with the end it is lined up by) has
    a key for every name at one offset: [{name: its key's indices}]."""
    size = column[0][1].size

    def at(t: Text, x: float, y: float, shape: str) -> list[int]:
        return [i for i in by_y.between(y - _OFFSET_PT, y + _OFFSET_PT)
                if abs(symbols[i].cx - x) <= _OFFSET_PT and symbols[i].shape == shape]
    out = []
    tried: set[tuple[int, int, str]] = set()
    end, first = column[0]
    y0 = first.center[1]
    for i in by_y.between(y0 - _KEY_LEVEL_EMS * size, y0 + _KEY_LEVEL_EMS * size):
        s = symbols[i]
        dx, dy = s.cx - end, s.cy - y0
        key = (round(dx / _OFFSET_PT), round(dy / _OFFSET_PT), s.shape)
        if abs(dx) > _KEY_REACH_EMS * size or key in tried:
            continue
        tried.add(key)
        keys = {t.text.strip(): at(t, x + dx, t.center[1] + dy, s.shape) for x, t in column}
        if all(keys.values()):
            out.append(keys)
    return out


def _columns(texts: list[Text], k: int) -> list[list[tuple[float, Text]]]:
    """The columns of two names or more, no two the same, whose left (k =
    0) or right (k = 2) ends are level."""
    out: list[list[tuple[float, Text]]] = []
    run: list[tuple[float, Text]] = []
    for e in [*sorted(((t.bbox[k], t) for t in texts), key=lambda e: e[0]), None]:
        if e is not None and (not run or e[0] - run[0][0] <= _EDGE_PT):
            run.append(e)
            continue
        if len(run) >= 2 and len({t.text.strip() for _, t in run}) == len(run):
            out.append(run)
        run = [e] if e is not None else []
    return out


def _is_name(t: Text) -> bool:
    name = t.text.strip()
    return bool(name) and not t.rotated and len(name) <= _NAME_MAX_CHARS and not is_number(t) and any(ch.isalpha() for ch in name)


_FLUSH_NAMES_MIN = 3    # names flush right before their keys: three or more (fe707538a4ce: 5)
_FRAME_ROWS = 3.0       # a legend's frame: three sizes high a name at most (52a2d44c64c8: 2.2)
_TABLE_SIZES = 3.0      # squares of a table: within three of their sizes of each other (1.0)
_FLUSH_RAGGED_EMS = 0.5  # their left ends apart by half a size or more (not a column of equal words)


def flush_right_legend(symbols: list[Symbol], texts: list[Text], frames: Sequence[Box] = ()) -> tuple[dict[int, str], list[Text]]:
    """({symbol index: name}, the names' texts) of the keys of a column of three names or more
    set flush right, a key after each at one offset, no two keys of one
    look (gnuplot's: pdf-stress seed 20's fe707538a4ce, a point 4 pt left
    of "gamma" taken for its key) - or, all of one look, within one of the
    `frames` with their names (seed 21's 52a2d44c64c8: three series of
    black dots; seed 23's 1d5ea143f371: "5" to "1", the names numbers)."""
    by_y = _marks_by_level(symbols)
    out: dict[int, str] = {}
    used: list[Text] = []
    numbers = [run for run in _columns([t for t in texts if not t.rotated and t.text.strip().isdigit()], 2)
               if any(all(f[0] <= t.center[0] <= f[2] and f[1] <= t.center[1] <= f[3] for _, t in run) for f in frames)]
    for run in _columns([t for t in texts if _is_name(t)], 2) + numbers:
        lefts = [t.bbox[0] for _, t in run]
        if len(run) < _FLUSH_NAMES_MIN or run not in numbers and max(lefts) - min(lefts) < _FLUSH_RAGGED_EMS * run[0][1].size:
            continue
        # (not where each has a key before it as well: the names of one
        # column, the keys of the next - grid-line-axes)
        if any(symbols[idx[0]].cx < t.bbox[0] for keys in _column_keys([(t.bbox[0], t) for _, t in run], symbols, by_y)
               for (_, t), idx in zip(run, keys.values())):
            continue
        for keys in _column_keys(run, symbols, by_y):
            first = [symbols[idx[0]] for idx in keys.values()]
            apart = not any(_alike(_look(a), _look(b)) for n, a in enumerate(first) for b in first[n + 1:])
            # (a frame too narrow for its longest name: c7e49f55c428's "gamma")
            framed = any(f[0] <= min(t.center[0] for _, t in run) and first[0].cx <= f[2] and f[3] - f[1] <= _FRAME_ROWS * len(run) * run[0][1].size and
                         all(f[1] <= t.center[1] <= f[3] for _, t in run) for f in frames)
            # (no table of squares after row names: another beside every
            # one - 2016syllogisms-indvl-diffs-003)
            framed = framed and not all(any(
                i != idx[0] and symbols[i].shape == k.shape and abs(symbols[i].cx - k.cx) <= _TABLE_SIZES * k.size
                for i in by_y.between(k.cy - _OFFSET_PT, k.cy + _OFFSET_PT)) for k, idx in zip(first, keys.values()))
            if run in numbers and not (framed and apart):
                continue
            if first[0].cx > run[0][0] and all(len(idx) == 1 for idx in keys.values()) and (apart or framed):
                out.update((idx[0], name) for name, idx in keys.items())
                used += [t for _, t in run]
    return out, used


_FRAME_NAMES_MIN = 2      # a framed legend: two names or more, one a row (e6ef99de28b6: 3)
_FRAME_KEY_LEVEL = 0.35   # each with a mark level with it within 0.35 of its size (0.1)
_FRAME_KEY_X_PT = 0.3     # the marks one under another within 0.3 pt (0.0)
_FRAME_KEY_SAME = 0.1     # and of one size within 10% (0)
_FRAME_KEY_GAP_EMS = 6.0  # no further from the longest name than 6 of its size (bae33bb7e953: 0.7; a line sample's half with it)


def framed_legends(symbols: list[Symbol], texts: list[Text], frames: Sequence[Box]) -> tuple[dict[int, str], list[Text]]:
    """({symbol index: name}, the names' texts) of the legends in a frame
    of their own, one name a row and a column of marks of one size before
    the names (gnuplot's: after them), one level with each, whatever points of the data lie behind
    the frame, and whatever the marks' colours (pdf-stress seed 23's
    e6ef99de28b6, three black dots, and bae33bb7e953, points of the data
    beside the names)."""
    by_y = _marks_by_level(symbols)
    out: dict[int, str] = {}
    used: list[Text] = []
    names = [t for t in texts if _is_name(t)]
    for f in frames:
        rows = sorted((t for t in names if f[0] <= t.center[0] <= f[2] and f[1] <= t.center[1] <= f[3]), key=lambda t: t.center[1])
        if len(rows) < _FRAME_NAMES_MIN or f[3] - f[1] > _FRAME_ROWS * len(rows) * rows[0].size or \
                any(b.center[1] - a.center[1] < a.size / 2 for a, b in zip(rows, rows[1:])):
            continue
        start, end, size = min(t.bbox[0] for t in rows), max(t.bbox[2] for t in rows), rows[0].size
        level = [[i for i in by_y.between(t.center[1] - _FRAME_KEY_LEVEL * size, t.center[1] + _FRAME_KEY_LEVEL * size)
                  if (f[0] <= symbols[i].cx < t.bbox[0] and start - symbols[i].cx <= _FRAME_KEY_GAP_EMS * size or
                      t.bbox[2] < symbols[i].cx <= f[2] and symbols[i].cx - end <= _FRAME_KEY_GAP_EMS * size) and
                  symbols[i].shape not in _NO_KEYS] for t in rows]
        # (the marks the data has first: base R's legend() draws an empty
        # box beside each - stress-r-legend-empty-boxes)
        data = {(s.shape, s.rgb, round(s.size)) for s in symbols if not (f[0] <= s.cx <= f[2] and f[1] <= s.cy <= f[3])}
        for i in sorted(level[0], key=lambda i: ((symbols[i].shape, symbols[i].rgb, round(symbols[i].size)) not in data, symbols[i].cx)):
            a = symbols[i]
            keys = [[j for j in ids if abs(symbols[j].cx - a.cx) <= _FRAME_KEY_X_PT and
                     abs(symbols[j].size - a.size) <= _FRAME_KEY_SAME * a.size] for ids in level]
            if all(keys):
                out.update((j, t.text.strip()) for t, ids in zip(rows, keys) for j in ids)
                used += rows
                break
    return out, used


_AFTER_PITCH_EMS = 2.5     # stress-lattice-key-right: the rows of a legend within 2.5 font sizes of each other (1.2)
_CORNER_KEY_EMS = (1.5, 2.6)  # a key after its name in the plot's top right corner: 2 font sizes right of its end (gnuplot's, stress-gnuplot-one-key: 2.0)
_CORNER_KEY_AT = 2.05     # (706b11f47c7c)
_CORNER_KEY_LEVEL = 0.35  # level with it within 0.35 (0.03)
_CORNER_KEY_TOP = 0.2     # in the top fifth of the plot (0.08)
_CORNER_KEY_LIKE = 2      # two marks or more of the key's look in its plot


def names_first(symbols: list[Symbol], texts: list[Text], graphs: Sequence[GraphOut]) -> tuple[dict[int, str], list[Text]]:
    """({symbol index: name}, the names' texts) of legends whose names come
    before their keys: a column of two names or more set flush left beside
    the plots, the keys one under the other after the longest (lattice's
    auto.key: stress-lattice-key-right), no two of one look; and
    the keys in the plot's top right corner, one or two names set flush
    right with a key after each (stress-gnuplot-one-key: a point more otherwise;
    three names or more are flush_right_legend's)."""
    by_y = _marks_by_level(symbols)
    names = [t for t in texts if _is_name(t)]
    out: dict[int, str] = {}
    used: list[Text] = []

    def in_plot(x: float, y: float) -> GraphOut | None:
        return next((g for g in graphs if g["rect"][0] <= x <= g["rect"][2] and g["rect"][1] <= y <= g["rect"][3]), None)
    for run in _columns([t for t in names if in_plot(*t.center) is None], 0):
        rows = sorted((t for _, t in run), key=lambda t: t.center[1])
        if any(b.center[1] - a.center[1] > _AFTER_PITCH_EMS * a.size for a, b in zip(rows, rows[1:])):
            continue
        ways = _column_keys(run, symbols, by_y)
        if any(symbols[idx[0]].cx < run[0][0] for keys in ways for idx in keys.values()):
            continue                        # (keys before the names: find_legend's)
        for keys in ways:
            first = [symbols[idx[0]] for idx in keys.values()]
            if all(len(idx) == 1 for idx in keys.values()) and min(s.cx - s.size / 2 for s in first) >= max(t.bbox[2] for t in rows) and \
                    all(in_plot(s.cx, s.cy) is None for s in first) and \
                    not any(_alike(_look(a), _look(b)) for n, a in enumerate(first) for b in first[n + 1:]):
                out.update((idx[0], name) for name, idx in keys.items())
                used += rows
                break
    more, texts_used = corner_keys(symbols, names, graphs)
    out.update(more)
    return out, used + texts_used


def _like_it(symbols: list[Symbol], i: int, plot: Box) -> int:
    """How many other marks in the plot look as symbol i does."""
    look = _look(symbols[i])
    return sum(1 for k, s in enumerate(symbols) if k != i and inside_rect(plot, s.cx, s.cy) and _alike(_look(s), look))


def corner_keys(symbols: list[Symbol], texts: list[Text], graphs: Sequence[GraphOut]) -> tuple[dict[int, str], list[Text]]:
    """({symbol index: name}, the names' texts) of the keys after their
    names in the plots' top right corners (names_first; gnuplot's way),
    each key of the look of two marks or more of its plot."""
    by_y = _marks_by_level(symbols)
    names = [t for t in texts if _is_name(t)]
    out: dict[int, str] = {}
    used: list[Text] = []
    for g in graphs:
        x0, y0, x1, y1 = g["rect"]
        mine = [t for t in names if x0 <= t.bbox[0] and t.bbox[2] <= x1 and y1 - _CORNER_KEY_TOP * (y1 - y0) <= t.center[1] <= y1]
        found: dict[int, tuple[int, Text]] = {}
        for t in mine:
            size = t.size
            beside_ = [i for i in by_y.between(t.center[1] - _CORNER_KEY_LEVEL * size, t.center[1] + _CORNER_KEY_LEVEL * size)
                       if _CORNER_KEY_EMS[0] * size <= symbols[i].cx - t.bbox[2] <= _CORNER_KEY_EMS[1] * size]
            if beside_:
                # (a point of the data beside it: the one a key's distance off)
                at = t.bbox[2] + _CORNER_KEY_AT * size, t.center[1]
                found[id(t)] = min(beside_, key=lambda i: math.dist((symbols[i].cx, symbols[i].cy), at)), t
        # (names flush right, one under another, their keys likewise)
        keyed = list(found.values())
        if 0 < len(keyed) == len(mine) < _FLUSH_NAMES_MIN and all(
                abs(t.bbox[2] - keyed[0][1].bbox[2]) <= _EDGE_PT and abs(symbols[i].cx - symbols[keyed[0][0]].cx) <= _OFFSET_PT and
                _like_it(symbols, i, g["rect"]) >= _CORNER_KEY_LIKE for i, t in keyed):
            out.update((i, t.text.strip()) for i, t in keyed)
            used += [t for _, t in keyed]
    return out, used


def beside(s: Symbol, used: list[Text]) -> bool:
    """Is mark s level with one of the names `used` and in a key's reach of it?"""
    return any(abs(s.cy - t.center[1]) <= _KEY_LEVEL_EMS * t.size and
               t.bbox[0] - _KEY_REACH_EMS * t.size <= s.cx <= t.bbox[2] + _KEY_REACH_EMS * t.size for t in used)


def repeated_legend(symbols: list[Symbol], texts: list[Text]) -> tuple[dict[int, str], list[Text]]:
    """({symbol index: name}, the names' texts) of the keys of legends drawn more than once:
    columns of two names or more, every name's key at one offset from it,
    the names two such columns share having the same looks in both, two
    looks at least."""
    by_name: dict[str, list[Text]] = {}
    for t in texts:
        if _is_name(t):
            by_name.setdefault(t.text.strip(), []).append(t)
    names = [ts for ts in by_name.values() if 2 <= len(ts) <= _COPIES_MAX]
    if len(names) < 2 or not symbols:
        return {}, []
    by_y = _marks_by_level(symbols)
    found: list[tuple[list[Text], dict[str, list[int]]]] = []      # (its texts, its keys)
    for k in (0, 2):
        for run in _columns([t for ts in names for t in ts], k):
            found.extend(([t for _, t in run], keys) for keys in _column_keys(run, symbols, by_y))
    out: dict[int, str] = {}
    used: list[Text] = []
    for n, (texts_a, a) in enumerate(found):
        for texts_b, b in found[n + 1:]:
            both = [name for name in a if name in b]
            if len(both) < 2 or {id(t) for t in texts_a} & {id(t) for t in texts_b}:
                continue
            looks = [_look(symbols[a[name][0]]) for name in both]
            if all(_alike(p, _look(symbols[b[name][0]])) for p, name in zip(looks, both)) and \
                    any(not _alike(looks[0], p) for p in looks[1:]):
                used += texts_a + texts_b
                for keys in (a, b):
                    for name, idx in keys.items():
                        out.update((i, name) for i in idx if _alike(_look(symbols[i]), _look(symbols[idx[0]])))
    return out, used
