"""Dotted lines drawn as one path of filled squares: a grid line of
Octave's Qt printer, 41 squares of 0.4 to 0.6 pt (pdf-stress's marks-octave-qt-
9be5cbac3085: 192 such lines, 62 of the 7000 squares read as markers in
each panel and two minutes spent looking for letters among them).  Each
becomes the dotted stroke it stands for.
"""

from __future__ import annotations

from ..geometry import median, subpath_bbox, vertices
from ..model import Path, Segs, Subpath
from ..model.basic import DrawStyle

_DOTS_MIN = 20        # a line of 20 squares or more (33)
_DOT_MAX_PT = 0.8     # each 0.8 pt or less either way (0.6)
_LEVEL_PT = 0.05      # their middles on one line within 0.05 pt (0.0)
_EVEN_PT = 0.25       # as far apart within 0.25 pt (corners rounded to 0.2)
_APART = 2.0          # their pitch twice their size or more (1.8 pt to 0.6)
_CORNERS = 4          # a rectangle's four sides, or five points


def _dotted(p: Path) -> Path | None:
    """The dotted stroke a path of squares in a row stands for, or None."""
    if not p.fill or p.stroke or len(p.subpaths) < _DOTS_MIN:
        return None
    boxes = []
    for sp in p.subpaths:
        if sp.segs.has_curves() or len(sp.segs) > _CORNERS:
            return None
        x0, y0, x1, y1 = b = subpath_bbox(sp)
        if max(x1 - x0, y1 - y0) > _DOT_MAX_PT or any(x not in (x0, x1) or y not in (y0, y1) for x, y in vertices(sp)):
            return None
        boxes.append(b)
    mids = [((x0 + x1) / 2, (y0 + y1) / 2) for x0, y0, x1, y1 in boxes]
    size = max(max(x1 - x0, y1 - y0) for x0, y0, x1, y1 in boxes)
    for k in (0, 1):
        across = [m[1 - k] for m in mids]
        if max(across) - min(across) > _LEVEL_PT:
            continue
        mids.sort(key=lambda m, k=k: m[k])      # type: ignore[misc]
        gaps = [b[k] - a[k] for a, b in zip(mids, mids[1:])]
        pitch = median(gaps)
        if pitch >= _APART * size and max(abs(g - pitch) for g in gaps) <= _EVEN_PT:
            return p.replace(subpaths=[Subpath(mids[0], Segs([("l", mids[-1])]), False)], fill=False, stroke=True,
                             stroke_rgb=p.fill_rgb, style=DrawStyle(size, 0, 0), dash=(size, pitch - size))
    return None


def dotted_rules(paths: list[Path]) -> list[Path]:
    """Each such path as a dotted stroke."""
    return [_dotted(p) or p for p in paths]
