"""A row of bars drawn as one outline - up each bar's side, across its
top, down to the foot and along it to the next - split into a rectangle
per bar (WRL-98-9-012's stacked bars: each layer one path of 64 pieces
round all 16 bars, from the x axis up to the layer's top).
"""

from __future__ import annotations

from ..geometry import rect_of, straight_segments, vertices
from ..model import Box, Path, Seg, Segs, Subpath

SKYLINE_FEET = 6       # six or more upright sides standing on the outline's lowest level (32)
_SKYLINE_ON_PT = 0.2    # their feet on it within 0.2 pt (0.0)
_SKYLINE_GAP_PT = 0.05  # a stretch under 0.05 pt wide between corners is no bar


def skyline_feet(sp: Subpath) -> int:
    """How many upright sides of an outline of straight, level or upright
    pieces stand on its lowest level (0 for any other outline)."""
    if sp.segs.has_curves() or len(sp.segs) < 2 * SKYLINE_FEET:
        return 0
    pieces = list(straight_segments([sp]))
    if len(pieces) < len(sp.segs) or any(abs(a[0] - b[0]) > _SKYLINE_ON_PT and abs(a[1] - b[1]) > _SKYLINE_ON_PT
                                          for a, b in pieces):
        return 0
    foot = min(min(a[1], b[1]) for a, b in pieces)
    return sum(1 for a, b in pieces if abs(a[0] - b[0]) <= _SKYLINE_ON_PT and
               abs(min(a[1], b[1]) - foot) <= _SKYLINE_ON_PT and abs(a[1] - b[1]) > _SKYLINE_ON_PT)


def _rect(x0: float, y0: float, x1: float, y1: float) -> Subpath:
    segs: list[Seg] = [("l", (x1, y0)), ("l", (x1, y1)), ("l", (x0, y1)), ("l", (x0, y0))]
    return Subpath((x0, y0), Segs(segs), True)


def _bars(sp: Subpath) -> list[Subpath]:
    """The bars of a skyline outline: between each two neighbouring corner
    x's the outline's top over the middle (the highest level piece across
    it), stretches of one top joined; none where the top is the foot."""
    pts = vertices(sp)
    foot = min(q[1] for q in pts)
    xs = sorted({round(q[0], 4) for q in pts})
    levels = [(min(a[0], b[0]), max(a[0], b[0]), a[1]) for a, b in straight_segments([sp])
              if abs(a[1] - b[1]) <= _SKYLINE_ON_PT and abs(a[0] - b[0]) > _SKYLINE_ON_PT]
    out: list[Subpath] = []
    run: tuple[float, float, float] | None = None       # (x0, x1, top)
    for x0, x1 in zip(xs, xs[1:]):
        if x1 - x0 < _SKYLINE_GAP_PT:
            continue
        m = (x0 + x1) / 2
        tops = [y for lo, hi, y in levels if lo < m < hi]
        top = max(tops) if tops else foot
        if top - foot <= _SKYLINE_ON_PT:
            if run:
                out.append(_rect(run[0], foot, run[1], run[2]))
            run = None
        elif run and abs(run[2] - top) <= _SKYLINE_ON_PT and abs(run[1] - x0) <= _SKYLINE_ON_PT:
            run = (run[0], x1, run[2])
        else:
            if run:
                out.append(_rect(run[0], foot, run[1], run[2]))
            run = (x0, x1, top)
    if run:
        out.append(_rect(run[0], foot, run[1], run[2]))
    return out


_TILE_PT = 0.05       # pdf-stress seed 20, 44032be71fad: outlines and fill meet within 0.05 pt (0.001)
_TILE_SEGS_MAX = 12    # a fill of up to 12 pieces: a corner more a bar than a rectangle's 4 (5)


def _run_together(paths: list[Path]) -> dict[int, list[Subpath]]:
    """The filled rectangles with corners midway along the foot, whose
    parts between those are each outlined as a rectangle of its own: bars
    of one height side by side, their fills run together by the program
    that wrote the PDF: {id(path): a rectangle per bar} (Octave's hist()
    through Qt: pdf-stress seed 20's 44032be71fad, two bins of 11 in one
    fill, two outlines)."""
    wide: list[tuple[Path, Box, list[float]]] = []
    for p in paths:
        if not p.fill or p.stroke or len(p.subpaths) != 1 or not 4 < len(p.subpaths[0].segs) <= _TILE_SEGS_MAX:
            continue
        box = rect_of(p.subpaths[0])
        if box is None:
            continue
        cuts = sorted({round(x, 3) for x, y in vertices(p.subpaths[0])
                       if abs(y - box[1]) <= _TILE_PT and box[0] + _TILE_PT < x < box[2] - _TILE_PT})
        if cuts:
            wide.append((p, box, [box[0], *cuts, box[2]]))
    if not wide:
        return {}
    outlines = {tuple(round(v / _TILE_PT) for v in b) for p in paths if p.stroke and not p.fill
                for sp in p.subpaths if len(sp.segs) in (3, 4) and (b := rect_of(sp)) is not None}

    def outlined(b: tuple[float, ...]) -> bool:
        k = [round(v / _TILE_PT) for v in b]
        return any((k[0] + a, k[1] + c, k[2] + d, k[3] + e) in outlines
                   for a in (-1, 0, 1) for c in (-1, 0, 1) for d in (-1, 0, 1) for e in (-1, 0, 1))
    return {id(p): [_rect(a, box[1], b, box[3]) for a, b in zip(xs, xs[1:])] for p, box, xs in wide
            if all(outlined((a, box[1], b, box[3])) for a, b in zip(xs, xs[1:]))}


def split_skylines(paths: list[Path]) -> list[Path]:
    """Each filled path that is an outline of six or more upright bars on
    one foot becomes a path of their rectangles (stroked too, if it was);
    so does a fill of fewer whose bars are outlined apart (_run_together)."""
    out: list[Path] = []
    tiled = _run_together(paths)
    for p in paths:
        if id(p) in tiled:
            out.append(p.replace(subpaths=tiled[id(p)]))
            continue
        if not p.fill or len(p.subpaths) != 1 or skyline_feet(p.subpaths[0]) < SKYLINE_FEET:
            out.append(p)
            continue
        bars = _bars(p.subpaths[0])
        out.append(p.replace(subpaths=bars) if bars else p)
    return out
