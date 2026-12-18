"""Arrow charts: each category's change drawn as a horizontal arrow, a
stroked line from the old value to the new with a filled triangle heading
it (technology-and-development-exploration-data-031's Herfindahl-Hirschman
indices, each from a technology's first year to its last)."""

from __future__ import annotations

import math

from ..model import GraphOut, Path, Symbol, is_nominal

_ARROWS_MIN = 2         # an arrow chart: two arrows or more
_ARROW_LEVEL_PT = 0.5   # the head centred on its line within 0.5 pt (technology-and-development-exploration-data-031: 0)
_ARROW_TIP_PT = 0.5     # the line ending at the head's tip within 0.5 pt (technology-and-development-exploration-data-031: 0)
_MITRE_LIMIT = 10.0     # PDF's default mitre limit: a mitre reaches 10 half widths at most
_ARROW_APEX_PT = 0.2    # the head's base: two corners on one x within 0.2 pt (technology-and-development-exploration-data-031: 0)


def _open_head(p: Path) -> tuple[float, float, float, float] | None:
    """An open head: a stroked unfilled path of two straight segments, its
    middle corner the apex, its ends on one upright line either side of it
    (base R's arrows(): a "V" on its side - pdf-stress bundle of
    2026-12-15, seed 2, a7540437e368).  (apex x, base x, middle y, height)
    or None."""
    if p.fill or not p.stroke or p.stroke_rgb is None or len(p.subpaths) != 1:
        return None
    sp = p.subpaths[0]
    if len(sp.segs) != 2 or any(s[0] != "l" for s in sp.segs):
        return None
    b1, apex, b2 = sp.start, sp.segs[0][-1], sp.segs[1][-1]
    if abs(b1[0] - b2[0]) <= _ARROW_APEX_PT and abs(apex[0] - b1[0]) > _ARROW_APEX_PT and \
            abs((b1[1] + b2[1]) / 2 - apex[1]) <= _ARROW_LEVEL_PT and abs(b1[1] - b2[1]) > _ARROW_APEX_PT:
        return apex[0], (b1[0] + b2[0]) / 2, apex[1], abs(b1[1] - b2[1])
    return None


def _head(p: Path) -> tuple[float, float, float, float] | None:
    """A filled triangle with an upright base and its apex left or right:
    (apex x, base x, middle y, height), else None; or an open head
    (_open_head)."""
    if not p.fill and p.stroke:
        return _open_head(p)
    if not p.fill or p.fill_rgb is None or len(p.subpaths) != 1:
        return None
    sp = p.subpaths[0]
    pts = [sp.start] + [s[-1] for s in sp.segs if s[0] == "l"]
    if len(pts) != len(sp.segs) + 1 or len(pts) not in (3, 4):
        return None
    if len(pts) == 4:
        if abs(pts[3][0] - pts[0][0]) > _ARROW_APEX_PT or abs(pts[3][1] - pts[0][1]) > _ARROW_APEX_PT:
            return None
        pts = pts[:3]
    for k in range(3):
        apex, b1, b2 = pts[k], pts[(k + 1) % 3], pts[(k + 2) % 3]
        if abs(b1[0] - b2[0]) <= _ARROW_APEX_PT and abs(apex[0] - b1[0]) > _ARROW_APEX_PT and \
                abs((b1[1] + b2[1]) / 2 - apex[1]) <= _ARROW_LEVEL_PT:
            return apex[0], (b1[0] + b2[0]) / 2, apex[1], abs(b1[1] - b2[1])
    return None


def _stroked_tip(p: Path, length: float, h: float) -> float:
    """How far a head's point lies beyond its apex (signed as `length`,
    apex less base), for a head on a shaft drawn as a straight curve
    (matplotlib's FancyArrowPatch).  matplotlib sets a head, stroked as
    well as filled, back from its point by the reach of a mitre at its
    apex (half the line width over the sine of the half angle), so that
    the stroke's tip comes to the point, and joins its corners round
    (annotate() heads stroked 1.5 pt wide - annotate-arrows-f1697a90122f,
    pdf-stress: 1.68 pt back); a head joined with mitres is set at its
    point, its apex (technology-and-development-exploration-data-031's
    ggplot2 arrows)."""
    if not p.stroke or p.style is None or p.style[2] != 1 or not length or not h:
        return 0.0
    half = (p.style[0] or 0.0) / 2
    sin = (h / 2) / math.hypot(h / 2, length)     # of the half angle at the apex
    return math.copysign(min(half / sin, _MITRE_LIMIT * half), length)


def _shaft(p: Path) -> tuple[float, float, float] | None:
    """A stroked horizontal line of one segment: (x0, x1, y), else None."""
    if not p.stroke or p.fill or p.stroke_rgb is None or p.dash or len(p.subpaths) != 1:
        return None
    sp = p.subpaths[0]
    if len(sp.segs) != 1 or sp.segs[0][0] not in ("l", "c"):
        return None
    # (or a straight curve, its control points on the line: matplotlib's
    # annotate() arrows - annotate-arrows-f1697a90122f, pdf-stress)
    (ax, ay), (bx, by) = sp.start, sp.segs[0][-1]
    if any(abs(q[1] - ay) > _ARROW_APEX_PT for q in sp.segs[0][1:]):
        return None
    return min(ax, bx), max(ax, bx), (ay + by) / 2


def find_arrows(g: GraphOut, paths: list[Path]) -> list[Symbol]:
    """The arrows of a graph whose y axis names categories: each a filled
    triangle (its base upright, its apex pointing left or right) on the end
    of a stroked line of its colour, drawn next to it.  Each is a point of
    symbol `arrow` at its tip with its tail in base_x (x_coord "tail,head":
    cli.x_cell), so that the direction stays.  [] if fewer than two."""
    if not is_nominal(g["y"]) or is_nominal(g["x"]):
        return []
    x0, y0, x1, y1 = g["rect"]
    shafts = {p.idx: (p, sh) for p in paths if (sh := _shaft(p)) is not None}
    out: list[Symbol] = []
    for p in paths:
        hd = _head(p)
        if hd is None:
            continue
        apex, base, cy, h = hd
        if not (x0 - h <= apex <= x1 + h and y0 - h <= cy <= y1 + h):
            continue
        for k in (p.idx - 1, p.idx + 1):
            q, sh = shafts.get(k, (None, None))
            rgb = p.fill_rgb if p.fill else p.stroke_rgb
            if q is None or sh is None or q.stroke_rgb != rgb or abs(sh[2] - cy) > _ARROW_LEVEL_PT:
                continue
            ends = sorted(sh[:2], key=lambda e: abs(e - apex))
            if abs(ends[0] - apex) > _ARROW_TIP_PT:
                continue
            # (the set-back is matplotlib's FancyArrowPatch's, whose shaft
            # is a straight curve: ggplot2's round-joined heads through
            # cairo, on straight lines, end at their points - pdf-stress
            # case 1802f5b403f9)
            curved = q.subpaths[0].segs[0][0] == "c"
            out.append({"shape": "arrow", "cx": apex + (_stroked_tip(p, apex - base, h) if curved else 0.0), "cy": cy, "size": h, "filled": bool(p.fill),
                        "rgb": rgb, "idx": p.idx, "base_x": ends[1]})
            break
    return out if len(out) >= _ARROWS_MIN else []
