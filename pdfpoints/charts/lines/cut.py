"""Translucent lines flattened into opaque pieces: each line a chain of
filled ribbons of its colour, and of the blends where it crosses or runs
with another (cut_lines).
"""

from __future__ import annotations

import itertools

from ...geometry import exact_sum, median
from ...model import RGB, GraphOut, LineSeries, Path, Point
from .outlined import trace_centre
from .ribbons import LINE_WIDTH_PT, Piece, blend_share, ribbon_pieces
from .shared import SAME_POINT_PT, simplify

_THIN_SHARE = 0.9         # nine tenths of the coloured fill in the plot is so thin
_LONG_SHARE = 0.5         # half of the fill is ribbons (the same PDF's panels: 0.85 to 0.98)
_BLEND_SHARE = 0.2        # lines not told apart: a colour to every five pieces or more (its middle panel: 0.5; the left 0.37)
_CUT_SHARE = 0.5          # half of the lines or more in two pieces or more (four of five)
_LINES_MIN = 3            # three lines or more, cut wherever two cross
_COLOURS_MAX = 12         # the lines' own colours are among the dozen most inked (matplotlib's cycle: ten)
_BLENDS_MIN = 1           # and a blend of two of their colours
_SPAN_FRAC = 0.2          # a line spans a fifth of the plot's width
_LAP_FRAC = 0.1           # its pieces overlap along x by a tenth of its span at most: one line of a colour


def _middle(piece: Piece, width: float) -> list[Point]:
    """The centre line of a piece, left to right: traced, or from the
    middle of its left end to that of its right end."""
    q = piece.polygon
    line = trace_centre(list(zip(q, [*q[1:], q[0]])), piece.box, max(piece.width, LINE_WIDTH_PT[0])) or []
    ends = []
    for side, k in ((piece.box[0], 0), (piece.box[2], 2)):
        near = [v for v in q if abs(v[0] - side) <= width / 2]
        ends.append((exact_sum(v[0] for v in near) / len(near), exact_sum(v[1] for v in near) / len(near)))
    if line and line[0][0] > line[-1][0]:
        line.reverse()
    inner = [v for v in line if ends[0][0] < v[0] < ends[1][0]]
    return [ends[0], *inner, ends[1]]


def cut_lines(graph: GraphOut, paths: list[Path]) -> tuple[list[LineSeries], set[int]] | None:
    """The lines of a plot whose transparency was flattened: every line cut
    where it crosses another, its pieces filled ribbons, the crossings of
    the two colours' blend (Fine_grainedDataSetAndAnalysi-033's right
    panel: five lines).  A line is the pieces of its colour and of the
    blends of its colour, left to right; one line to a colour.  Returns
    the lines and the steps of their pieces, or None when the plot holds
    no such lines; no lines when two of a colour cannot be told apart."""
    by_rgb, share, long_share = ribbon_pieces(graph, paths)
    if share < _THIN_SHARE or long_share < _LONG_SHARE or len(by_rgb) < _LINES_MIN + _BLENDS_MIN:
        return None
    blends: dict[RGB, tuple[RGB, RGB]] = {}
    inked = {c: exact_sum(p.area for p in ps) for c, ps in by_rgb.items()}
    most = sorted(by_rgb, key=lambda c: -inked[c])[:_COLOURS_MAX]
    for c in by_rgb:
        for a, b in itertools.permutations(most, 2):
            if inked[a] > inked[c] and inked[b] > inked[c] and blend_share(c, a, b) is not None:
                blends[c] = (a, b)
                break
    # (a blend of a blend is a crossing of three)
    base = [c for c in by_rgb if c not in blends]
    mains = [c for c in base if c in most]
    if len(blends) < _BLENDS_MIN or len(base) < _LINES_MIN or \
            sum(1 for c in mains if len(by_rgb[c]) > 1) < _CUT_SHARE * len(mains):
        return None
    width = median([p.width for c in base for p in by_rgb[c]])
    span = _SPAN_FRAC * (graph["rect"][2] - graph["rect"][0])
    out: list[LineSeries] = []
    used = {p.idx for ps in by_rgb.values() for p in ps}
    for c in base:
        own = sorted(by_rgb[c], key=lambda p: p.box[0])
        long = max(p.box[2] for p in own) - own[0].box[0]
        if long < span:
            continue
        lap = exact_sum(max(0.0, min(a.box[2], b.box[2]) - b.box[0]) for a, b in zip(own, own[1:]))
        if lap > _LAP_FRAC * long:
            # (lines of one colour crossing, blended with all they meet -
            # not the rings of thousands of translucent circles in a few
            # blends: cheyette2024limited-011, 205 colours in 7666 pieces)
            return ([], used) if len(by_rgb) >= _BLEND_SHARE * len(used) else None
        mine = sorted(own + [p for b, pair in blends.items() if c in pair for p in by_rgb[b]], key=lambda p: p.box[0])
        pts: list[Point] = []
        for p in mine:
            pts += [q for q in _middle(p, width) if not pts or q[0] >= pts[-1][0] - SAME_POINT_PT]
        pts = simplify(pts, width / 4)
        out.append({"pts": pts, "points": pts, "rgb": c, "dashed": False, "width": round(width, 2), "idx": min(p.idx for p in own),
                    "pieces": len(mine)})
    return (out, used) if len(out) >= _LINES_MIN else None
