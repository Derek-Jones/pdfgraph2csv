"""Bars whose legend repeats its colours: each layer of a stack, or each
bar of a group, named by its place, in the legend's reading order.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence

from ..geometry import in_a_plot, inside_rect
from ..model import RGB, GraphOut, Symbol, is_nominal

_KEYS_MIN = 4            # a legend of four keys or more (madsk-mysql-on-itanium-020: 9)
_STACKS_MIN = 3          # full stacks: three or more in one order (14 of 22)
_FULL_FRAC = 0.5         # half of the stacks hold every layer or more
_COLOUR_NEAR = 0.12      # a layer's colour near its key's: channels within 0.12 (0.10, its lines' ink mixed in)
_COLUMN_PT = 1.0         # one stack: middles within 1 pt
_ROW_SIZES = 0.5         # keys of one row: middles within half a key's size


def _near(a: RGB, b: RGB) -> bool:
    return max(abs(u - v) for u, v in zip(a, b)) <= _COLOUR_NEAR


def _reading_order(keys: Iterable[tuple[Symbol, str]]) -> list[tuple[Symbol, str]]:
    """Legend keys row by row from the top, each from the left."""
    rows: list[list[tuple[Symbol, str]]] = []
    for k in sorted(keys, key=lambda e: -e[0].cy):
        if rows and abs(rows[-1][0][0].cy - k[0].cy) <= _ROW_SIZES * k[0].size:
            rows[-1].append(k)
        else:
            rows.append([k])
    return [k for r in rows for k in sorted(r, key=lambda e: e[0].cx)]


def _places(col: Sequence[Symbol], order: Sequence[RGB]) -> list[int] | None:
    """The places of a stack's layers among a full stack's colours, in
    order, when they fit in one way only."""
    # (ways[j]: how many ways the layers so far end at place j)
    n, m = len(col), len(order)
    if n > m:
        return None
    first: list[int] = []
    j = 0
    for b in col:                       # (as low as each can stand)
        while j < m and b.rgb != order[j]:
            j += 1
        if j == m:
            return None
        first.append(j)
        j += 1
    j = m - 1
    last: list[int] = []
    for b in reversed(col):             # (as high as each can)
        while j >= 0 and b.rgb != order[j]:
            j -= 1
        if j < 0:
            return None
        last.append(j)
        j -= 1
    last.reverse()
    return first if first == last else None


def stack_order_names(graphs: Sequence[GraphOut], symbols: Sequence[Symbol],
                      legend: Iterable[tuple[Symbol, str]]) -> dict[int, str]:
    """Names for the layers of stacked bars by their order: the legend's
    keys, two or more of one colour, as many as the fullest stacks have
    layers, colour by colour near theirs in reading order
    (madsk-mysql-on-itanium-020: nine keys in five greys, told apart in
    print by their hatching; "RSE stalls" 16 of the plan search's 100, as
    its text says).  A stack that lacks a layer is named where its colours
    fit the full stacks' in one way.  {id(bar): name}."""
    keys = [(s, lab) for s, lab in legend if lab and s.rgb is not None and s.shape in ("square", "rectangle") and
            not in_a_plot(graphs, s.cx, s.cy)]
    if len(keys) < _KEYS_MIN or len({s.rgb for s, _ in keys}) == len(keys) or len({lab for _, lab in keys}) < len(keys):
        return {}
    keys = _reading_order(keys)
    out: dict[int, str] = {}
    cols: list[list[Symbol]] = []
    for g in graphs:
        x0, y0, x1, y1 = g["rect"]
        bars = sorted((s for s in symbols if s.shape == "bar" and s.rgb is not None and not s.horizontal and
                       x0 - 1 <= s.cx <= x1 + 1 and y0 - 1 <= s.cy <= y1 + 1), key=lambda s: (s.cx, s.cy))
        mine: list[list[Symbol]] = []
        for b in bars:
            if mine and abs(mine[-1][0].cx - b.cx) <= _COLUMN_PT:
                mine[-1].append(b)
            else:
                mine.append([b])
        cols += [sorted(c, key=lambda s: s.cy) for c in mine]
    full = [c for c in cols if len(c) == len(keys)]
    if any(len(c) > len(keys) for c in cols) or len(full) < _STACKS_MIN or len(full) < _FULL_FRAC * len(cols):
        return {}
    order: list[RGB] = [rgb for b in full[0] if (rgb := b.rgb) is not None]
    if any([b.rgb for b in c] != order for c in full) or \
            not all(_near(rgb, k) for rgb, (s, _) in zip(order, keys) if (k := s.rgb) is not None):
        return {}
    for c in cols:
        at = _places(c, order)
        for b, j in zip(c, at or ()):
            out[id(b)] = keys[j][1]
    return out


_GROUPS_MIN = 3          # n9qCEP9fd2QoJRYZr-010: three groups or more (7)
_GROUP_NAMED_MIN = 1     # one bar of each named by its look, in its place in the legend, or more (2 of 5)


def group_order_names(graphs: Sequence[GraphOut], symbols: Sequence[Symbol], legend: Iterable[tuple[Symbol, str]],
                      named: Mapping[int, str]) -> dict[int, str]:
    """Names for bars side by side that their looks do not tell apart (five
    kernels in black, white and three hatchings on white:
    n9qCEP9fd2QoJRYZr-010): the legend's keys, in reading order, as many as
    every group has bars, each group's bars from the left; the bars named
    already (`named`: {id: name}) in every group in their places.
    {id(bar): name}."""
    out: dict[int, str] = {}
    inside: dict[int, list[tuple[Symbol, str]]] = {}
    for s, lab in legend:
        k = next((k for k, g in enumerate(graphs) if inside_rect(g["rect"], s.cx, s.cy)), None)
        if lab and k is not None and s.shape in ("square", "rectangle"):
            inside.setdefault(k, []).append((s, lab))
    for k, keys in inside.items():
        g = graphs[k]
        order = [lab for _s, lab in _reading_order(keys)]
        if len(order) < 2 or len(set(order)) < len(order) or not is_nominal(g["x"]):
            continue
        at = sorted(c for c, _ in g["x"]["map"]["ticks"])
        groups: dict[int, list[Symbol]] = {}
        for s in symbols:
            if s.shape == "bar" and not s.horizontal and inside_rect(g["rect"], s.cx, s.cy, _COLUMN_PT):
                groups.setdefault(min(range(len(at)), key=lambda i: abs(at[i] - s.cx)), []).append(s)
        rows = [sorted(bars, key=lambda s: s.cx) for bars in groups.values()]
        if len(rows) < _GROUPS_MIN or any(len(r) != len(order) for r in rows) or \
                any(b.cx - a.cx <= _COLUMN_PT for r in rows for a, b in zip(r, r[1:])):
            continue
        known = [[named.get(id(s)) for s in r] for r in rows]
        if any(sum(1 for n in r if n) < _GROUP_NAMED_MIN or any(n and n != lab for n, lab in zip(r, order)) for r in known) or \
                all(all(r) for r in known):
            continue
        out.update((id(s), lab) for r, was in zip(rows, known) for s, lab, n in zip(r, order, was) if not n)
    return out
