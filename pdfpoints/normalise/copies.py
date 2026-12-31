"""Paths drawn again and again exactly alike, kept once with their count.

A scatter plot of many points at few places draws each place's marker as
often as it has points: ThomasBockPhD-073 draws 306 743 strokes, of which
2 865 differ, 49 032 plus markers on one spot.  Every later step looked at
every copy (73 s for the page, 203 s before the line reader stopped trying
every pair).  The copies of a path - the same subpaths to the last bit,
the same paint, style, clip, dash and drawing state - are one path here,
the first drawn, the drawing steps of all its copies kept by its own
(page.copies).  The paths are read once; the markers found in them are
copied again, each copy with its own drawing step, in the place that step
gives it among the symbols (expand_symbols, the symbol stage's second
step), so every step after sees them as before and the rows still number
the data points, in the order they had.

Copies are taken group by group (_groups): a marker drawn in several
paths is a copy only when all of them are - a fill copied whose outline
is not would leave the outline alone, read as another thing.  Only groups
of a marker's size, and no stroke or upright box alone: lines, frames,
ticks, bars and tiles are read as drawn, each step judging their copies as
before.  And only exact copies: markers a hair apart may be two points of
a dense scatter.
"""

from __future__ import annotations

import heapq
from collections import Counter
from collections.abc import Hashable

from ..geometry import path_bbox
from ..model import Box, Path, Symbol

_COPIES_MIN = 2      # a path drawn twice or more, alike, is kept once
_GROUP_MAX_PT = 20.0  # the paths of one marker within 20 pt each way (a frame or a line is a path alone)


def _part(v: object) -> Hashable:
    """A part of a path's key: itself when hashable, else its repr."""
    try:
        hash(v)
    except TypeError:
        return repr(v)
    return v


def _key(p: Path) -> tuple[Hashable, ...]:
    """What makes two paths copies: every subpath (start, closed, kinds
    and coordinates as stored), the paint, the style, the clip, the dash,
    the normaliser's notes and the drawing state."""
    shape = tuple((sp.start, sp.closed, sp.segs.kinds, sp.segs.coords.tobytes()) for sp in p.subpaths)
    return (shape, p.fill, p.stroke, p.fill_rgb, p.stroke_rgb, _part(p.draw), _part(p.style), p.opaque,
            p.clip, p.dash, p.rebuilt, p.painted, p.hatched)


def _form(p: Path) -> tuple[Hashable, ...]:
    """A path's shape wherever it stands - its points less its first, to
    0.01 pt, as coordinates are written rounded - and its paint and stroke:
    the same marker drawn elsewhere has the same form."""
    x0, y0 = p.subpaths[0].start if p.subpaths else (0.0, 0.0)
    shape = tuple((sp.closed, sp.segs.kinds, round(sp.start[0] - x0, 2), round(sp.start[1] - y0, 2),
                   tuple([round(v - x0, 2) for v in sp.segs.coords[0::2]]), tuple([round(v - y0, 2) for v in sp.segs.coords[1::2]]))
                  for sp in p.subpaths)
    return (shape, p.fill, p.stroke, p.fill_rgb, p.stroke_rgb, _part(p.style), p.dash)


def _may_match(p: Path, q: Path) -> bool:
    """May two paths have one form, by what is quickly compared?"""
    return p.fill == q.fill and p.stroke == q.stroke and p.fill_rgb == q.fill_rgb and p.stroke_rgb == q.stroke_rgb and \
        len(p.subpaths) == len(q.subpaths) and all(a.segs.kinds == b.segs.kinds for a, b in zip(p.subpaths, q.subpaths))


def _groups(paths: list[Path]) -> list[tuple[int, int]]:
    """The drawing cut into groups [start, end): runs of paths each touching
    the run's box, within 20 pt each way (a marker's fill and outline, a
    plus's two strokes, the strips of a disc), a run ending where a path of
    its first one's form begins the next (the next marker, here or
    elsewhere)."""
    out: list[tuple[int, int]] = []
    start = 0
    box: Box | None = None
    head: Path | None = None
    head_form: tuple[Hashable, ...] | None = None      # (worked out once, when first wanted)
    for i, p in enumerate(paths):
        b = path_bbox(p)
        again = False
        if box is not None and head is not None and b[0] <= box[2] and box[0] <= b[2] and b[1] <= box[3] and box[1] <= b[3]:
            grown = (min(box[0], b[0]), min(box[1], b[1]), max(box[2], b[2]), max(box[3], b[3]))
            if grown[2] - grown[0] <= _GROUP_MAX_PT and grown[3] - grown[1] <= _GROUP_MAX_PT:
                again = _may_match(p, head)
                if again:
                    head_form = head_form or _form(head)
                    again = _form(p) == head_form
                if not again:
                    box = grown
                    continue
        if box is not None:
            out.append((start, i))
        # (the next marker's first path has the form of the one before, when that ended it)
        start, box, head, head_form = i, b, p, head_form if again else None
    if box is not None:
        out.append((start, len(paths)))
    return out


def _lone_stroke(p: Path) -> bool:
    """One open stroke alone: a piece of a line, a tick, a stem - the same
    piece may belong to two lines (cbook1_2-1507's four lines in short
    pieces, two of them sharing one)."""
    return not p.fill and len(p.subpaths) == 1 and not p.subpaths[0].closed


def _boxy(p: Path) -> bool:
    """An upright box, perhaps of no width: a bar, a tile, a cell - each
    drawing a value of its own (discrate-023's thousands of cells of no
    width, one per model, packed on one spot)."""
    for sp in p.subpaths:
        if sp.segs.has_curves():
            return False
        xs = {round(sp.start[0], 3)} | {round(v, 3) for v in sp.segs.coords[0::2]}
        ys = {round(sp.start[1], 3)} | {round(v, 3) for v in sp.segs.coords[1::2]}
        if len(xs) > 2 or len(ys) > 2:
            return False
    return bool(p.subpaths)


_REDRAWN_MIN = 20       # cheyette2024limited-010-12: each marker of one form drawn 20 times or more (163)
_REDRAWN_EVEN = 2.0     # none of them over twice as often as another (200 to 163)
_REDRAWN_PLACES = 5     # at five places or more (15)
_REDRAWN_PATHS = 1000   # looked for in a drawing of 1000 paths or more (62 268)


def drawn_once(paths: list[Path]) -> list[Path]:
    """The paths without those drawn over and over at one place because a
    summary was drawn once for every row of the data behind it: every
    marker of one form drawn 20 times or more at each of five places or
    more, about as often at each (a legend's key, drawn once, apart), is
    one point a place, and so is all else drawn as often - its error bars
    (cheyette2024limited-010-12's 45 means, 163 to 200 times each: 8 839
    rows).  Points that share places in the data stand in piles of all
    heights and are kept, each a row (ThomasBockPhD-073).  The last copy
    stays, the one seen."""
    if len(paths) < _REDRAWN_PATHS:
        return paths
    keys = [_key(p) for p in paths]
    count = Counter(keys)
    if max(count.values()) < _REDRAWN_MIN:
        return paths
    piles: dict[tuple[Hashable, ...], list[int]] = {}
    seen: set[tuple[Hashable, ...]] = set()
    for p, k in zip(paths, keys):
        if k in seen or not p.fill or not any(sp.segs.has_curves() for sp in p.subpaths):
            continue
        seen.add(k)
        b = path_bbox(p)
        if max(b[2] - b[0], b[3] - b[1]) <= _GROUP_MAX_PT and count[k] > 1:
            piles.setdefault(_form(p), []).append(count[k])
    if not any(len(v) >= _REDRAWN_PLACES and min(v) >= _REDRAWN_MIN and max(v) <= _REDRAWN_EVEN * min(v) for v in piles.values()):
        return paths
    # (to 0.01 pt from here on: the dots on that page's model lines were
    # worked out afresh each time, their places a hair apart)
    near = [(_form(p), *(round(v, 2) for v in p.subpaths[0].start)) if p.subpaths else (i,) for i, p in enumerate(paths)]
    times = Counter(near)
    last = {k: i for i, k in enumerate(near)}
    return [p for i, (p, k) in enumerate(zip(paths, near)) if times[k] < _REDRAWN_MIN or last[k] == i]


_KEY_BOX_PT = 1.5        # a key's box: its ground 1.5 pt out from the patch or less on each side (Maj-Petr_PhD-154: 0.48)


def keys_drawn_once(paths: list[Path]) -> list[Path]:
    """The paths without a legend patch's further coats: ggplot2 paints a
    key once for each layer of the plot, one on another in the key's own
    box, its ground (the user's Maj-Petr_PhD-154: three histograms, each
    colour's patch three times over at half opacity)."""
    out: list[Path] = []
    ground: Box | None = None
    for p in paths:
        last = out[-1] if out else None
        if last is not None and ground is not None and p.fill and not p.stroke and p.fill_rgb == last.fill_rgb and _key(p) == _key(last):
            continue
        ground = None
        if last is not None and p.fill and last.fill and not last.stroke and p.fill_rgb != last.fill_rgb and _boxy(p) and _boxy(last):
            a, b = path_bbox(last), path_bbox(p)
            if all(0 < d <= _KEY_BOX_PT for d in (b[0] - a[0], b[1] - a[1], a[2] - b[2], a[3] - b[3])):
                ground = a
        out.append(p)
    return out if len(out) < len(paths) else paths


def collapse_copies(paths: list[Path]) -> tuple[list[Path], dict[int, list[int]]]:
    """The paths with each set of exact copies kept once (the first drawn,
    in its place), and {drawing step of a path kept: the drawing steps of
    all its copies, it first} for those drawn twice or more (the output
    writes each copy's row in the place its own step gives it).  The list
    itself when there are none (groups as the module says)."""
    keys = [_key(p) for p in paths]
    first: dict[tuple[Hashable, ...], int] = {}
    steps: dict[int, list[int]] = {}
    kept: list[Path] = []
    for lo, hi in _groups(paths):
        b = path_bbox(paths[lo])
        for p in paths[lo + 1:hi]:
            q = path_bbox(p)
            b = (min(b[0], q[0]), min(b[1], q[1]), max(b[2], q[2]), max(b[3], q[3]))
        if b[2] - b[0] > _GROUP_MAX_PT or b[3] - b[1] > _GROUP_MAX_PT or \
                (hi - lo == 1 and (_lone_stroke(paths[lo]) or _boxy(paths[lo]))):
            kept.extend(paths[lo:hi])       # (a line, a frame, a bar: each drawing read as before)
            continue
        gk = tuple(keys[lo:hi])
        f = first.get(gk)
        if f is None:
            first[gk] = lo
            kept.extend(paths[lo:hi])
            continue
        for j in range(hi - lo):
            steps.setdefault(paths[f + j].idx, [paths[f + j].idx]).append(paths[lo + j].idx)
    if len(kept) == len(paths):
        return paths, {}
    return kept, {i: v for i, v in steps.items() if len(v) >= _COPIES_MIN}


def expand_symbols(symbols: list[Symbol], copies: dict[int, list[int]]) -> list[Symbol]:
    """The symbols with a copy of each one found in a path kept for its
    copies (collapse_copies), carrying the copy's drawing step: after it,
    before the first later symbol drawn after that step - where the copy's
    own symbol stood when each copy was read apart."""
    if not copies:
        return symbols
    out: list[Symbol] = []
    waiting: list[tuple[int, int]] = []      # (drawing step, number of the copy in made)
    made: list[Symbol] = []
    for s in symbols:
        step = s.idx
        while waiting and waiting[0][0] < step:
            out.append(made[heapq.heappop(waiting)[1]])
        out.append(s)
        if (cs := copies.get(step)):
            for c in cs[1:]:
                heapq.heappush(waiting, (c, len(made)))
                made.append(s.replace(idx=c))
    while waiting:
        out.append(made[heapq.heappop(waiting)[1]])
    return out
