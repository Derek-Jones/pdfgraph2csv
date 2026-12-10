"""Series named by a description at one end: a graph with no legend keys
whose marker series each have a few words standing near their first or
last point (Memory_systems_cacheDRAMdisk-062: "Subthreshold Leakage
Power" by the first square, "Phy. Gate Length" by the last circle,
"Dynamic Power" by the last diamond).
"""

from __future__ import annotations

import math
from typing import NamedTuple

from ..graphs.nongraphs import axis_labels
from ..marks.symbols import symbol_signature
from ..model import (
    BAND_SHAPES,
    Box,
    GraphOut,
    Legend,
    Symbol,
    Text,
    resolve_named_tuple,
    text_of,
)
from ..text.items import is_number

_SERIES_MIN = 2         # two marker series or more
_POINTS_MIN = 3         # of three points or more each
_LINE_GAP_EMS = 1.0     # a description's lines: a font size apart at most
_LINE_OVERLAP_EMS = 0.4  # (their boxes may overlap by 0.4 of one)
_LINE_ALIGN_EMS = 1.0   # their left ends or middles within a font size
_REACH_EMS = 4.0        # a description within 4 font sizes of its series' end
_LETTERS_MIN = 2        # a description has two letters or more
_SKIP = ("bar", "line", "tile", "area", "stem", "tick", "errorbar", *BAND_SHAPES)


class TextBlock(NamedTuple):
    """Lines of words stacked into one description (_text_blocks)."""
    text: str               # the lines' words, joined by spaces
    bbox: Box
    size: float             # the first (top) line's font size
    texts: list[Text]       # the lines


resolve_named_tuple(TextBlock, globals())   # (its annotations as types, for typeguard: model.resolve_named_tuple)


def _text_blocks(texts: list[Text]) -> list[TextBlock]:
    """Lines of words stacked into descriptions: a line joins the one above
    it when the gap is at most a font size (or the boxes overlap by
    0.4 of one at most) and their left ends or
    middles lie within a font size.  Returns [(text, bbox, size, [texts])]."""
    lines = sorted(texts, key=lambda t: -t["bbox"][3])
    # (the blocks being built, field by field: words, box, size, lines)
    words: list[str] = []
    boxes: list[Box] = []
    sizes: list[float] = []
    members: list[list[Text]] = []
    for t in lines:
        b, s = t["bbox"], t.get("size") or 1.0
        for n, bb in enumerate(boxes):
            if -_LINE_OVERLAP_EMS * s <= bb[1] - b[3] <= _LINE_GAP_EMS * s and \
                    (abs(bb[0] - b[0]) <= _LINE_ALIGN_EMS * s or
                     abs((bb[0] + bb[2]) / 2 - (b[0] + b[2]) / 2) <= _LINE_ALIGN_EMS * s):
                words[n] += " " + text_of(t).strip()
                boxes[n] = (min(bb[0], b[0]), b[1], max(bb[2], b[2]), bb[3])
                members[n].append(t)
                break
        else:
            words.append(text_of(t).strip())
            boxes.append((b[0], b[1], b[2], b[3]))
            sizes.append(s)
            members.append([t])
    return [TextBlock(*blk) for blk in zip(words, boxes, sizes, members)]


def _gap_to_point(b: Box, x: float, y: float) -> float:
    """Distance from point (x, y) to box b."""
    dx = max(b[0] - x, 0.0, x - b[2])
    dy = max(b[1] - y, 0.0, y - b[3])
    return math.hypot(dx, dy)


def series_end_names(graphs: list[GraphOut], symbols: list[Symbol], texts: list[Text], legend: Legend
                     ) -> tuple[dict[tuple[int, tuple[str, bool, str]], str], set[int]]:
    """{(graph no, marker signature): name} for the marker series of graphs
    with no legend keys of their own, each named by the description (words,
    in lines stacked) nearest one of its ends - its first or last point
    along x - within 4 font sizes; as many
    descriptions by the points as series and every series named, or none.
    Also returns the ids of the texts used."""
    out: dict[tuple[int, tuple[str, bool, str]], str] = {}
    used: set[int] = set()
    keyed = set()
    for s in legend.symbols():
        for g in graphs:
            x0, y0, x1, y1 = g["rect"]
            if x0 <= s["cx"] <= x1 and y0 <= s["cy"] <= y1:
                keyed.add(g["no"])
    for g in graphs:
        if g["no"] in keyed:
            continue
        x0, y0, x1, y1 = g["rect"]
        series: dict[tuple[str, bool, str], list[Symbol]] = {}
        for s in symbols:
            if s in legend or s["shape"] in _SKIP or s["shape"].startswith("box-") or \
                    not (x0 <= s["cx"] <= x1 and y0 <= s["cy"] <= y1):
                continue
            series.setdefault(symbol_signature(s), []).append(s)
        series = {k: v for k, v in series.items() if len(v) >= _POINTS_MIN}
        if len(series) < _SERIES_MIN:
            continue
        own = {id(t) for t in axis_labels(g)}
        words = [t for t in texts if id(t) not in own and id(t) not in used and not t["rotated"] and
                 text_of(t).strip() and not is_number(t) and
                 x0 <= (t["bbox"][0] + t["bbox"][2]) / 2 <= x1 and y0 <= (t["bbox"][1] + t["bbox"][3]) / 2 <= y1]
        # (descriptions are words: "● ●" set as text is no name -
        # Seongmin-PhD-044's ggplot outliers)
        blocks = [b for b in _text_blocks(words) if sum(ch.isalpha() for ch in b[0]) >= _LETTERS_MIN]
        every = [s for pts in series.values() for s in pts]
        near = []
        for bi, (name, box, size, _parts) in enumerate(blocks):
            nearest = min(every, key=lambda s: _gap_to_point(box, s["cx"], s["cy"]))
            if _gap_to_point(box, nearest["cx"], nearest["cy"]) <= _REACH_EMS * size:
                near.append((bi, nearest))
        # (as many descriptions by the points as series, no more: a graph
        # whose points carry labels of their own - Korotayev_Doomsday_
        # preprint-005's "Emergence of life" ... - has none of these)
        if len(near) != len(series):
            continue
        pairs = []
        for bi, nearest in near:
            box, size = blocks[bi][1], blocks[bi][2]
            for key, pts in series.items():
                pts = sorted(pts, key=lambda s: s["cx"])
                d = min(_gap_to_point(box, pts[0]["cx"], pts[0]["cy"]), _gap_to_point(box, pts[-1]["cx"], pts[-1]["cy"]))
                if d <= _REACH_EMS * size:
                    pairs.append((d, bi, key))
        found = {}
        done_b = set()
        for d, bi, key in sorted(pairs):
            if bi in done_b or key in found:
                continue
            done_b.add(bi)
            found[key] = bi
        # (every series named, or none: 2610.30307v1-003's two tools named
        # by notes beside two of its points)
        if len(found) != len(series):
            continue
        for key, bi in found.items():
            out[(g["no"], key)] = blocks[bi][0]
            used.update(id(t) for t in blocks[bi][3])
    return out, used
