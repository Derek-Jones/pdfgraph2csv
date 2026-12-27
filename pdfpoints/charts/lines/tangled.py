"""Translucent lines flattened into opaque pieces, several of one colour:
the lines that touch no other of their colour, told apart by what each
piece's colour is a blend of (tangled_lines).
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Sequence

from ...colours import is_coloured
from ...geometry import exact_sum
from ...model import RGB, GraphOut, LineSeries, Path, Pt
from .ribbons import BLEND_OFF, Piece, blend_share, ribbon_pieces
from .shared import simplify

_BASES_MAX = 10           # the lines' own colours: matplotlib's cycle of ten (Fine_grainedDataSetAndAnalysi-033: ten)
_BASES_AMONG = 40         # among the 40 most inked
_LAYERS_MAX = 4           # blends of up to four lines on each other (the same PDF: 98% of the left panel's fill, 99.5% of the middle's)
_NEAR = 0.006             # a piece's colour is that blend's within 0.006 a channel (0.004)
_CELL = 0.02              # (colours looked up in cells of 0.02)
_READINGS_MAX = 3         # the three nearest blends, where several are as near
_KNOWN_SHARE = 0.9        # nine tenths of the fill is blends of the bases, or nothing is read (0.98)
_SPAN_FRAC = 0.2          # a line spans a fifth of the plot's width
_LOOKS = 800              # looked at in 800 places across the plot (0.1 pt apart)
_STUB_WIDTHS = 3          # a stub on a line, under 3 widths long, is a piece whose colour more than one blend gives
_THICK_WIDTHS = 2.5       # a place where it is over 2.5 widths high
_THICK_MAX = 0.35         # at 35% of them at most (steep steps: 0.1 to 0.25; runs of several lines on each other more)


def _by_ink(values: list[tuple[float, float]]) -> float:
    """The middle one of values each weighed by an area: [(value, area)]."""
    values = sorted(values)
    half = exact_sum(w for _v, w in values) / 2
    for v, w in values:
        half -= w
        if half <= 0:
            return v
    return values[-1][0]


def _bases(pieces: dict[RGB, list[Piece]], inked: dict[RGB, float], alpha: float) -> list[RGB]:
    """The lines' own colours as seen on white: the most inked colours that
    are no blend of two more inked ones."""
    out: list[RGB] = []
    for c in sorted(pieces, key=lambda c: -inked[c])[:_BASES_AMONG]:
        ink = [(v - (1 - alpha)) / alpha for v in c]
        if min(ink) < -BLEND_OFF or max(ink) > 1 + BLEND_OFF or min(ink) > 1 - BLEND_OFF:
            continue
        if not any(blend_share(c, a, b) is not None for a in out for b in out):
            out.append(c)
        if len(out) == _BASES_MAX:
            break
    return out


def _layers(pieces: dict[RGB, list[Piece]], bases: list[RGB], alpha: float) -> dict[RGB, list[frozenset[int]]]:
    """For each colour, the bases that laid on each other give it: the
    nearest readings, of the fewest layers that give any."""
    def cell(c: Sequence[float]) -> tuple[int, ...]:
        return tuple(round(v / _CELL) for v in c)
    found: dict[RGB, list[frozenset[int]]] = {}
    level: list[tuple[frozenset[int], Sequence[float]]] = [(frozenset((k,)), b) for k, b in enumerate(bases)]
    for depth in range(_LAYERS_MAX):
        table: dict[tuple[int, ...], list[tuple[frozenset[int], Sequence[float]]]] = {}
        for ks, c in level:
            table.setdefault(cell(c), []).append((ks, c))
        for seen in pieces:
            if seen in found:
                continue
            at = cell(seen)
            hits: dict[frozenset[int], float] = {}
            for off in itertools.product((-1, 0, 1), repeat=3):
                for ks, c in table.get(tuple(i + j for i, j in zip(at, off)), ()):
                    d = max(abs(x - y) for x, y in zip(c, seen))
                    if d <= _NEAR and d < hits.get(ks, math.inf):
                        hits[ks] = d
            if hits:
                found[seen] = sorted(hits, key=lambda ks: hits[ks])[:_READINGS_MAX]
        if depth < _LAYERS_MAX - 1:
            level = [(ks | {k}, [bv - (1 - alpha) * (1 - u) for bv, u in zip(b, c)]) for ks, c in level for k, b in enumerate(bases)]
    return found


def _strands(ps: list[Piece], x: float, gap: Pt) -> list[tuple[float, float]]:
    """The stretches of an upright line at x that the pieces cover, those
    nearer than `gap` as one."""
    spans = []
    for p in ps:
        if not p.box[0] <= x <= p.box[2]:
            continue
        q = p.polygon
        ys = sorted(a[1] + (b[1] - a[1]) * (x - a[0]) / (b[0] - a[0]) for a, b in zip(q, [*q[1:], q[0]]) if (a[0] <= x) != (b[0] <= x))
        spans += list(zip(ys[::2], ys[1::2]))
    out: list[tuple[float, float]] = []
    for lo, hi in sorted(spans):
        if out and lo - out[-1][1] <= gap:
            out[-1] = (out[-1][0], max(out[-1][1], hi))
        else:
            out.append((lo, hi))
    return out


class _Run:
    """A strand followed from place to place while it is one."""

    def __init__(self) -> None:
        self.at: list[int] = []
        self.spans: list[tuple[float, float]] = []
        self.before: list[_Run] = []
        self.after: list[_Run] = []


def _runs(ps: list[Piece], xs: list[float], gap: Pt) -> list[_Run]:
    """The strands of one colour followed from left to right, each until
    it ends, parts in two or meets another."""
    runs: list[_Run] = []
    last: list[_Run] = []
    order = sorted(ps, key=lambda p: p.box[0])
    here: list[Piece] = []
    n = 0
    for i, x in enumerate(xs):
        while n < len(order) and order[n].box[0] <= x:
            here.append(order[n])
            n += 1
        here = [p for p in here if p.box[2] >= x]
        spans = _strands(here, x, gap)
        links = [[r for r in last if r.spans[-1][0] - gap <= hi and lo - gap <= r.spans[-1][1]] for lo, hi in spans]
        now: list[_Run] = []
        for span, prev in zip(spans, links):
            if len(prev) == 1 and sum(prev[0] in q for q in links) == 1:
                run = prev[0]
            else:
                run = _Run()
                runs.append(run)
                run.before = prev
                for r in prev:
                    r.after.append(run)
            run.at.append(i)
            run.spans.append(span)
            now.append(run)
        last = now
    return runs


def _pruned(runs: list[_Run], least: int) -> list[_Run]:
    """The runs with stubs - runs under `least` places long that end in
    the open at one side - taken off, and the runs they parted joined."""
    runs = list(runs)
    while True:
        stub = next((r for r in runs if len(r.at) < least and bool(r.before) != bool(r.after)), None)
        if stub is None:
            break
        runs.remove(stub)
        for r in stub.before:
            r.after.remove(stub)
        for r in stub.after:
            r.before.remove(stub)
        for r in list(runs):
            while len(r.after) == 1 and len(r.after[0].before) == 1:
                q = r.after[0]
                r.at += q.at
                r.spans += q.spans
                r.after = q.after
                for t in q.after:
                    t.before = [r if u is q else u for u in t.before]
                runs.remove(q)
            if r not in runs:
                continue
    return runs


def tangled_lines(graph: GraphOut, paths: list[Path]) -> list[LineSeries]:
    """The lines of a tangle (cut_lines, two or more of a colour) that can
    be told apart: each strand of
    the pieces whose colours have one base colour in them, followed while
    it is one strand, over a fifth of the plot wide (Fine_grained-
    DataSetAndAnalysi-033's left and middle panels, a hundred lines and
    twenty-six in ten colours).  A line is cut where it meets another of
    its colour, and its shorter stretches are left out."""
    pieces, _thin, _long = ribbon_pieces(graph, paths, greys=True)
    inked = {c: exact_sum(p.area for p in ps) for c, ps in pieces.items()}
    most = sorted((c for c in pieces if is_coloured(c)), key=lambda c: -inked[c])[:_BASES_MAX]
    shares = [(s, inked[c]) for c in pieces for a, b in itertools.permutations(most, 2)
              if c not in (a, b) and inked[c] < min(inked[a], inked[b]) and (s := blend_share(c, a, b)) is not None]
    if not shares:
        return []
    alpha = round(1 - _by_ink(shares), 2)
    bases = _bases(pieces, inked, alpha)
    layers = _layers(pieces, bases, alpha)
    if sum(inked[c] for c in layers) < _KNOWN_SHARE * sum(inked.values()):  # whole numbers
        return []
    width = _by_ink([(p.width, p.area) for c in bases for p in pieces[c]])
    x0, _y0, x1, _y1 = graph["rect"]
    step = (x1 - x0) / _LOOKS
    xs = [x0 + step * (i + 0.5) for i in range(_LOOKS)]
    out: list[LineSeries] = []
    for k, base in enumerate(bases):
        own = [p for p in pieces[base]]
        mine = [p for c, sets in layers.items() if any(k in ks for ks in sets) for p in pieces[c]]
        for run in _pruned(_runs(mine, xs, width / 4), math.ceil(_STUB_WIDTHS * width / step)):
            lo, hi = xs[run.at[0]], xs[run.at[-1]]
            if hi - lo < _SPAN_FRAC * (x1 - x0) or sum(b - a > _THICK_WIDTHS * width for a, b in run.spans) > _THICK_MAX * len(run.at):
                continue
            pts = simplify([(xs[i], (a + b) / 2) for i, (a, b) in zip(run.at, run.spans)], width / 4)
            near = [p.idx for p in own if p.box[0] <= hi and p.box[2] >= lo]
            out.append({"pts": pts, "points": pts, "rgb": base, "dashed": False, "width": round(width, 2),
                        "idx": min(near or [p.idx for p in own]), "pieces": len(near)})
    return out
