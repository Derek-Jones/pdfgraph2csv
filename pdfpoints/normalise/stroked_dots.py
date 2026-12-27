"""Decimal points drawn as strokes among outlined digits: a stroke under
1 pt long between two filled glyphs, at their foot, is the dot of the
number they make (BranchingProcesses-255: "0.5" ... "3.0" each two filled
digits and a 0.7 pt stroke between them, read as "0" and "5" apart).  It
becomes a small filled square, the shape outlined text reads as a full
stop (not marked rebuilt: glyphs are looked for among drawn paths only).
"""

from __future__ import annotations

from ..geometry import subpath_bbox
from ..model import Path, Seg, Segs, Subpath

_DOT_MAX_PT = 1.0     # a dot stroke under 1 pt long (0.7)
_GLYPH_MIN_PT = 3.0   # beside glyphs 3 pt tall or more (5.6)
_GLYPH_MAX_PT = 20.0  # and 20 pt at most
_GLYPH_PIECES = 6     # a straight glyph of 6 pieces or more ("1": 7)
_BESIDE_EMS = 0.6     # each within 0.6 of their height of it (0.27, 0.34)
_FOOT_FRAC = 0.25     # within a quarter of their height of their foot (0.02)


def _dot_box(p: Path) -> tuple[float, float, float, float] | None:
    """The box of a stroke under 1 pt long, widened by its line width."""
    if not p.stroke or p.fill or len(p.subpaths) != 1 or p.subpaths[0].segs.has_curves():
        return None
    x0, y0, x1, y1 = subpath_bbox(p.subpaths[0])
    if max(x1 - x0, y1 - y0) >= _DOT_MAX_PT:
        return None
    # (a square as big across as the stroke's ink on average: a full stop's
    # shape - its ink, a round-capped dash 0.65 by 1.36 pt, read as no dot)
    w = p.line_width or 0.5
    side = w + max(x1 - x0, y1 - y0) / 2
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    return (cx - side / 2, cy - side / 2, cx + side / 2, cy + side / 2)


def _square(b: tuple[float, float, float, float]) -> Subpath:
    x0, y0, x1, y1 = b
    segs: list[Seg] = [("l", (x1, y0)), ("l", (x1, y1)), ("l", (x0, y1)), ("l", (x0, y0))]
    return Subpath((x0, y0), Segs(segs), True)


def _beside(b: tuple[float, float, float, float], g: tuple[float, float, float, float], left: bool) -> bool:
    """Whether glyph box g stands just left (right) of dot box b, on its foot."""
    h = g[3] - g[1]
    cx = (b[0] + b[2]) / 2
    gap = cx - g[2] if left else g[0] - cx
    return 0 <= gap <= _BESIDE_EMS * h and abs(b[1] - g[1]) <= _FOOT_FRAC * h


def stroked_dots(paths: list[Path]) -> list[Path]:
    """Each such stroke made a filled square of its box, in its colour."""
    # (glyph-like: curved, or of 6 pieces or more - no box of a box plot,
    # Energy-Efficient_GPU_AllocFreqMan-002's, its whisker ends beside it)
    glyphs = [subpath_bbox(sp) for p in paths if p.fill and not p.stroke for sp in p.subpaths
              if (sp.segs.has_curves() or len(sp.segs) >= _GLYPH_PIECES) and
              _GLYPH_MIN_PT <= subpath_bbox(sp)[3] - subpath_bbox(sp)[1] <= _GLYPH_MAX_PT]
    if not glyphs:
        return paths
    out: list[Path] = []
    for p in paths:
        b = _dot_box(p)
        if b is None:
            out.append(p)
            continue
        if any(_beside(b, g, left=True) for g in glyphs) and any(_beside(b, g, left=False) for g in glyphs):
            out.append(p.replace(subpaths=[_square(b)], fill=True, stroke=False, fill_rgb=p.stroke_rgb))
        else:
            out.append(p)
    return out
