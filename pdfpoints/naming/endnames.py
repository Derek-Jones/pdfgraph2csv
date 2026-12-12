"""Series named by a description at one end: a graph with no legend keys
whose marker series each have a few words standing near their first or
last point (Memory_systems_cacheDRAMdisk-062: "Subthreshold Leakage
Power" by the first square, "Phy. Gate Length" by the last circle,
"Dynamic Power" by the last diamond).
"""

from __future__ import annotations

import math
from typing import NamedTuple

from ..geometry import mid_x, mid_y, vertices
from ..graphs.nongraphs import axis_label_ids
from ..marks.symbols import symbol_signature
from ..model import (
    BAND_SHAPES,
    Box,
    GraphOut,
    Legend,
    Path,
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
                     abs(mid_x(bb) - mid_x(b)) <= _LINE_ALIGN_EMS * s):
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
        own = axis_label_ids(g)
        words = [t for t in texts if id(t) not in own and id(t) not in used and not t["rotated"] and
                 text_of(t).strip() and not is_number(t) and
                 x0 <= mid_x(t["bbox"]) <= x1 and y0 <= mid_y(t["bbox"]) <= y1]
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


_ARROW_TEXT_EMS = 1.0   # a callout's words within a font size of its arrow's free end
_ARROW_REACH_PT = 8.0   # the series it points at: within 8 pt of the tip
_ARROW_REACH_SIZES = 3  # (or 3 head sizes)
_ARROW_SERIES_MIN = 2   # callouts in a graph name two series or more


def _to_polyline(pts: list[tuple[float, float]], q: tuple[float, float]) -> float:
    """Distance from q to a polyline (one point: to that point)."""
    if len(pts) == 1:
        return math.dist(pts[0], q)
    best = math.inf
    for a, b in zip(pts, pts[1:]):
        dx, dy = b[0] - a[0], b[1] - a[1]
        L2 = dx * dx + dy * dy
        t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((q[0] - a[0]) * dx + (q[1] - a[1]) * dy) / L2))
        best = min(best, math.dist((a[0] + t * dx, a[1] + t * dy), q))
    return best


_WORD_GAP_EMS = 0.5    # words of one line: level, under half a font size apart


def _join_level_words(texts: list[Text]) -> list[Text]:
    """Words set apart on one line joined into one text (left to right),
    under half a font size apart: "RJP" and "Nurses" of one callout."""
    out: list[Text] = []
    for t in sorted(texts, key=lambda t: (round(t["bbox"][1]), t["bbox"][0])):
        size = t.get("size") or 1.0
        if out:
            u = out[-1]
            if abs(u["bbox"][1] - t["bbox"][1]) <= 0.2 * size and 0 <= t["bbox"][0] - u["bbox"][2] <= _WORD_GAP_EMS * size:
                out[-1] = {**u, "text": f"{text_of(u).strip()} {text_of(t).strip()}",
                           "bbox": (u["bbox"][0], min(u["bbox"][1], t["bbox"][1]), t["bbox"][2], max(u["bbox"][3], t["bbox"][3])),
                           "pieces": [*u.get("pieces", [u]), t]}
                continue
        out.append(t)
    return out


def _to_mark(s: Symbol, q: tuple[float, float]) -> float:
    """Distance from q to a marker's middle, or to a bar's end (across
    its width: gordon_cpu-014's arrows point at a bar's top)."""
    if s["shape"] == "bar":
        return math.hypot(max(abs(q[0] - s["cx"]) - s["size"] / 2, 0.0), q[1] - s["cy"])
    return math.dist((s["cx"], s["cy"]), q)


def series_arrow_names(graphs: list[GraphOut], symbols: list[Symbol], texts: list[Text], legend: Legend,
                       arrows: list[tuple[tuple[float, float], tuple[float, float], tuple[float, float], float]],
                       taken: set[int], paths: list[Path]) -> tuple[dict[tuple[int, tuple[str, bool, str]], str], dict[int, str], set[int]]:
    """Series named by callouts: words (lines stacked) at the free end of an
    arrow whose tip touches a series - its markers or its line, within 8 pt
    (or three head sizes) - in a graph with no legend keys
    (Employee_Retention_and_Turnover-239: "RJP Nurses" and "Control
    Nurses" in boxes, an arrow from each to its curve; a line measured
    along its path, steps and all; a bar series by the bar whose end the
    tip touches - gordon_cpu-014's "Sample" and "Predicted").  Returns
    ({(graph no, marker signature): name}, {id(line point): name}, ids of
    the texts used); texts in `taken` are left alone.  A graph's callouts
    must name two series or more, else none counts.  The arrows used
    leave `arrows` (in place): they name no single point."""
    by_sig: dict[tuple[int, tuple[str, bool, str]], str] = {}
    by_line: dict[int, str] = {}
    used: set[int] = set()
    spent: list[tuple[tuple[float, float], tuple[float, float], tuple[float, float], float]] = []
    if not arrows:
        return by_sig, by_line, used
    by_idx = {p.idx: p for p in paths}
    keyed = {g["no"] for s in legend.symbols() for g in graphs
             if g["rect"][0] <= s["cx"] <= g["rect"][2] and g["rect"][1] <= s["cy"] <= g["rect"][3]}
    words = [t for t in texts if id(t) not in taken and not t["rotated"] and text_of(t).strip() and not is_number(t)]
    blocks = [b for b in _text_blocks(_join_level_words(words)) if sum(ch.isalpha() for ch in b[0]) >= _LETTERS_MIN]
    for g in graphs:
        if g["no"] in keyed:
            continue
        g_sig: dict[tuple[int, tuple[str, bool, str]], str] = {}
        g_line: dict[int, str] = {}
        g_used: set[int] = set()
        g_spent: list[tuple[tuple[float, float], tuple[float, float], tuple[float, float], float]] = []
        x0, y0, x1, y1 = g["rect"]
        mine = [s for s in symbols if s not in legend and x0 <= s["cx"] <= x1 and y0 <= s["cy"] <= y1]
        markers: dict[tuple[str, bool, str], list[Symbol]] = {}
        lines: dict[tuple[object, int], list[Symbol]] = {}
        for s in mine:
            if s["shape"] == "line":
                lines.setdefault((s["rgb"], s["idx"]), []).append(s)
            elif s["shape"] == "bar" or s["shape"] not in _SKIP and not s["shape"].startswith("box-"):
                markers.setdefault(symbol_signature(s), []).append(s)
        for tip, _u, end, size in arrows:
            if not (x0 - _ARROW_REACH_PT <= tip[0] <= x1 + _ARROW_REACH_PT and
                    y0 - _ARROW_REACH_PT <= tip[1] <= y1 + _ARROW_REACH_PT):
                continue
            blk = [b for b in blocks if id(b[3][0]) not in used | g_used and _gap_to_point(b[1], end[0], end[1]) <= _ARROW_TEXT_EMS * b[2]]
            if not blk:
                continue
            name_block = min(blk, key=lambda b: _gap_to_point(b[1], end[0], end[1]))
            reach = max(_ARROW_REACH_PT, _ARROW_REACH_SIZES * size)
            near_m = [(min(_to_mark(s, tip) for s in pts), key) for key, pts in markers.items()]
            near_l = []
            for lkey, pts in lines.items():
                drawn = by_idx.get(lkey[1])
                polys = [vertices(sp) for sp in drawn.subpaths] if drawn is not None else \
                    [[(s["cx"], s["cy"]) for s in sorted(pts, key=lambda s: s["cx"])]]
                near_l.append((min(_to_polyline(q, tip) for q in polys if q), lkey))
            best_m = min((c for c in near_m if c[0] <= reach), default=None, key=lambda c: c[0])
            best_l = min((c for c in near_l if c[0] <= reach), default=None, key=lambda c: c[0])
            if best_m is not None and (best_l is None or best_m[0] <= best_l[0]):
                if (g["no"], best_m[1]) in g_sig:
                    continue
                g_sig[(g["no"], best_m[1])] = name_block[0]
            elif best_l is not None:
                pts = lines[best_l[1]]
                if any(id(s) in g_line for s in pts):
                    continue
                for s in pts:
                    g_line[id(s)] = name_block[0]
            else:
                continue
            g_used.update(id(u) for t in name_block[3] for u in [t, *t.get("pieces", [])])
            g_spent.append((tip, _u, end, size))
        # (callouts name two series or more: one arrow to a series is a
        # data label - 1356058.1356080-007's "-O1" ... "-Os", four arrows to
        # four markers of one series)
        named = len(g_sig) + len({v for v in g_line.values()})
        if named >= _ARROW_SERIES_MIN:
            by_sig.update(g_sig)
            by_line.update(g_line)
            used |= g_used
            spent += g_spent
    # (the arrows that named series name no point too: data labels)
    arrows[:] = [a for a in arrows if a not in spent]
    return by_sig, by_line, used
