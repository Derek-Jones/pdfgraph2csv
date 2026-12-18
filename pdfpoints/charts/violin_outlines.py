"""Violins drawn as outlines alone: no inner box, no bar (ggplot2's
geom_violin, filled white, over a category x axis: Krueger_PhD-066's seven
violins, a dot each for its median)."""

from __future__ import annotations

from ..geometry import subpath_bbox, vertices
from ..model import Box, GraphOut, Path, Subpath, Symbol, is_nominal
from .boxes import BoxPoints

_OUTLINE_SEGS = 20       # a violin's outline: 20 edges or more (Krueger_PhD-066: 490 to 795)
_OUTLINE_CENTRE_PT = 0.5  # centred on its category within 0.5 pt (Krueger_PhD-066: 0.05)
_OUTLINE_MIRROR_PT = 0.5  # its sides mirror each other within 0.5 pt (Krueger_PhD-066: 0.01)
_OUTLINE_MIN = 2         # two violins or more
_OUTLINE_REACHES = 5     # its width varying: five reaches or more (Krueger_PhD-066: over 100)
_OUTLINE_WIDE_FRAC = 1.0  # each narrower than the spacing of the categories (Krueger_PhD-066: 0.9)


def _mirrored(pts: list[tuple[float, float]], cx: float) -> bool:
    """Whether the outline's corners mirror about x = cx: the widest reach
    either side alike (within 0.5 pt), its width varying along it (five
    reaches or more, to 0.1 pt: no box squashed flat, S1383762124002030's
    graph 1)."""
    left = max((cx - x for x, _ in pts if x < cx), default=0.0)
    right = max((x - cx for x, _ in pts if x > cx), default=0.0)
    reaches = {round(abs(x - cx), 1) for x, _ in pts}
    return left > 0 and right > 0 and abs(left - right) <= _OUTLINE_MIRROR_PT and len(reaches) >= _OUTLINE_REACHES


_BOX_CORNER_PT = 0.1     # a box's corners on its bounding box's within 0.1 pt


def _box_like(sp: Subpath) -> Box | None:
    """The box of a subpath of 3 to 5 straight edges whose corners all lie
    on its bounding box's corners (within 0.1 pt), else None."""
    if not 3 <= len(sp.segs) <= 5 or any(s[0] != "l" for s in sp.segs):
        return None
    b = subpath_bbox(sp)
    if b[2] - b[0] <= _BOX_CORNER_PT or b[3] - b[1] <= _BOX_CORNER_PT:
        return None
    corners = [(b[0], b[1]), (b[2], b[1]), (b[2], b[3]), (b[0], b[3])]
    if all(min(abs(x - cx) + abs(y - cy) for cx, cy in corners) <= _BOX_CORNER_PT for x, y in vertices(sp)):
        return b
    return None


def find_outline_violins(g: GraphOut, paths: list[Path]) -> list[BoxPoints]:
    """Upright violins over a category x axis drawn as closed outlines of
    20 edges or more (filled or not), each centred on a category (within
    0.5 pt), its two sides reaching as far (within 0.5 pt), narrower than
    the categories' spacing: box-min at its foot and box-max at its top
    (ggplot2 trims a violin to its data's range).  [] for fewer than two,
    unless the axis has one category."""
    xa = g["x"]
    if not is_nominal(xa):
        return []
    places = sorted(c for c, _ in xa["map"].get("ticks") or ())
    x0, y0, x1, y1 = g["rect"]
    # (or one, on the one category's place, narrower than the plot: a
    # violin of one group - pdf-stress case c085315c2adf, matplotlib)
    lone = len(places) == 1
    if len(places) < _OUTLINE_MIN and not lone:
        return []
    spacing = min(b - a for a, b in zip(places, places[1:])) if not lone else x1 - x0
    out: list[BoxPoints] = []
    taken = set()
    for p in paths:
        if not p.stroke or len(p.subpaths) != 1 or len(p.subpaths[0].segs) < _OUTLINE_SEGS:
            continue
        sp = p.subpaths[0]
        b = subpath_bbox(sp)
        if not (x0 <= b[0] and b[2] <= x1 and y0 <= b[1] and b[3] <= y1) or b[2] - b[0] >= _OUTLINE_WIDE_FRAC * spacing:
            continue
        cx = (b[0] + b[2]) / 2
        k = min(range(len(places)), key=lambda i: abs(places[i] - cx))
        # (mirrored about its own middle: a place taken from a name's middle
        # may be off the drawn tick by a third of a point - c085315c2adf)
        if abs(places[k] - cx) > _OUTLINE_CENTRE_PT or k in taken or not _mirrored(vertices(sp), cx):
            continue
        # (one holding a box - a rectangle inside it - is a box plot in a
        # violin, left to the box plots: fuzzing-effectiveness-004,
        # icsme22-007; ggplot2's three, pdf-stress bundle of 2026-12-15,
        # seed 2, ac85e26876a5)
        if any(q is not p and (r := _box_like(qs)) is not None and
                        b[0] <= r[0] and r[2] <= b[2] and b[1] <= r[1] and r[3] <= b[3]
                        for q in paths for qs in q.subpaths):
            continue
        taken.add(k)
        pts: list[Symbol] = [{"shape": name, "cx": places[k], "cy": y, "size": b[2] - b[0], "filled": True,
                              "rgb": p.stroke_rgb, "idx": p.idx, "clip": p.clip}
                             for name, y in (("box-min", b[1]), ("box-max", b[3]))]
        out.append((b, pts))
    return out if len(out) >= _OUTLINE_MIN or (lone and out) else []
