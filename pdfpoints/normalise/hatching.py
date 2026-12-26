"""Bars filled with a hatching drawn piece by piece: each bar a white
rectangle and its outline, the slanted lines over them cut into slivers at
the bars' sides, each a small filled polygon and its outline (Teaching-
disciplined-softdev-012's four histograms, STATISTICA through Distiller:
2300 slivers, read as lines and markers in place of the bars).  The
slivers go, and the white under them: what is left is an outlined bar.
"""

from __future__ import annotations

from bisect import bisect_right

from ..geometry import path_bbox, rect_of
from ..model import Box, Path

_BARS_MIN = 5          # five such bars or more on one foot (11)
_FOOT_PT = 0.05        # their feet level within 0.05 pt (0.0)
_WHITE = 0.99          # white: every channel over 0.99
_SAME_PT = 0.05        # the outline is the rectangle's within 0.05 pt (0.0)
_IN_PT = 0.1           # a sliver lies in its bar within 0.1 pt (0.01)
_SLIVERS = 4           # four a bar or more on the whole (50)
_SLIVER_SEGS = 2       # of two drawn sides or more (a corner's: three sides, one of them not drawn)


def _ground(p: Path) -> Box | None:
    """The box of a white rectangle with no outline, else None."""
    if not p.fill or p.stroke or p.fill_rgb is None or min(p.fill_rgb) <= _WHITE or len(p.subpaths) != 1:
        return None
    return rect_of(p.subpaths[0])


def hatched_bars(paths: list[Path]) -> list[Path]:
    """The paths less the slivers of hatching in outlined bars, and the
    white under those bars; a last bar whose outline was not drawn
    (Teaching-disciplined-softdev-012's "PSP Level 3") takes the others'."""
    feet: dict[int, list[tuple[Box, int]]] = {}
    for i, (p, q) in enumerate(zip(paths, paths[1:])):
        b = _ground(p)
        if b is None or not q.stroke or q.fill or q.stroke_rgb is None or min(q.stroke_rgb) > _WHITE:
            continue
        if all(abs(u - v) <= _SAME_PT for u, v in zip(b, path_bbox(q))):
            feet.setdefault(round(b[1] / _FOOT_PT), []).append((b, i))
    # (a chart after a chart: two may stand on one foot, side by side)
    bars = [r for row in feet.values() if len(row) >= _BARS_MIN for r in row]
    if not bars:
        return paths
    bars.sort()
    lefts = [b[0] for b, _i in bars]
    widest = max(b[2] - b[0] for b, _i in bars)
    first = min(i for _b, i in bars)
    gone: set[int] = set()
    outlines = {i + 1 for _b, i in bars}
    for k in range(first, len(paths)):
        p = paths[k]
        if k in outlines or all(len(sp.segs) < _SLIVER_SEGS for sp in p.subpaths) or any(sp.segs.has_curves() for sp in p.subpaths):
            continue
        x0, y0, x1, y1 = path_bbox(p)
        j = bisect_right(lefts, x0 + _IN_PT) - 1
        while j >= 0 and lefts[j] >= x0 - widest - _IN_PT:
            b, at = bars[j]
            if at < k and x1 <= b[2] + _IN_PT and y0 >= b[1] - _IN_PT and y1 <= b[3] + _IN_PT:
                gone.add(k)
                break
            j -= 1
    if len(gone) < _SLIVERS * len(bars):
        return paths
    gone.update(i for _b, i in bars)
    # (a white rectangle more in the row, right after its last outline)
    lone: dict[int, Path] = {}
    for b, i in bars:
        if i + 2 < len(paths) and i + 2 not in gone and (g := _ground(paths[i + 2])) is not None and \
                abs(g[1] - b[1]) <= _FOOT_PT and abs(g[0] - b[2]) <= _SAME_PT:
            q = paths[i + 1]
            lone[i + 2] = paths[i + 2].replace(fill=False, stroke=True, stroke_rgb=q.stroke_rgb, style=q.style)
    return [lone.get(k, p) for k, p in enumerate(paths) if k not in gone]
