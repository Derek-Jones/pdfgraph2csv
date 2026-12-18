"""Markers set as text: a single character such as "×", "∗" or "●" placed
at each data point (troff's pic and grap, and other typesetting tools,
draw a graph's marks as glyphs of the Symbol font).
"""

from __future__ import annotations

from collections.abc import Sequence

from ..geometry import inside_rect, vertices
from ..model import GraphGeometry, Path, Point, Symbol, Text, text_of

# character -> (shape, filled, height of its middle over the baseline in font sizes)
# (not the ASCII "*" and "+": stars of significance over bars and notes -
# 2020.01.30.927558.full-023's "*" over its bars)
MARK_CHARS: dict[str, tuple[str, bool, float]] = {
    "×": ("cross", False, 0.25), "∗": ("asterisk", False, 0.25),
    "•": ("circle", True, 0.33), "●": ("circle", True, 0.33),
    "○": ("circle", False, 0.33), "◦": ("circle", False, 0.33), "■": ("square", True, 0.33),
    "▪": ("square", True, 0.33), "□": ("square", False, 0.33), "▫": ("square", False, 0.33),
    "▲": ("triangle", True, 0.33), "▴": ("triangle", True, 0.33), "△": ("triangle", False, 0.33),
    "▵": ("triangle", False, 0.33), "◆": ("diamond", True, 0.33), "♦": ("diamond", True, 0.33),
    "◇": ("diamond", False, 0.33), "◊": ("diamond", False, 0.33), "⋄": ("diamond", False, 0.33),
}
# (TeX's symbol font sets these in a box 0.444 of a size tall on the
# baseline: centred by their box, as MetaPost's graph.mp marks are, their
# middles 0.222 up - pdf-stress, metapost/mps, read 1 pt high at 0.33)
CMSY_UP: dict[str, float] = {"•": 0.222, "◦": 0.222}
_TEXT_MARKS_MIN = 3     # three marks or more of one character in a graph
_SNAP_EMS = 0.15        # moved to a line's vertex within 0.15 of a font size (the estimate is off by 0.1 pt or so)
_MARK_SIZE_EMS = 0.6    # a mark is about 0.6 of its font size across
_EDGE_PT = 0.5          # its middle inside the plot or on its edge (within 0.5 pt)
_ON_MARK_SIZES = 3.0    # a marker it sits on is at most 3 font sizes across (pdf-stress metapost/mps: the frame, 26)


def _up(t: Text, ch: str) -> float:
    """Height of a marker character's middle over its baseline, in font
    sizes: TeX's symbol font (CMSY) has its own (CMSY_UP)."""
    if ch in CMSY_UP and "CMSY" in str(t.get("font") or "").upper():
        return CMSY_UP[ch]
    return MARK_CHARS[ch][2]


def add_text_markers(symbols: list[Symbol], paths: list[Path], graphs: list[GraphGeometry], texts: Sequence[Text],
                     used: set[int] | None = None) -> list[Symbol]:
    """Single marker characters set upright inside a plot (their middles
    inside it or on its edge: the first point on the y axis), three or more of one character in a
    graph, are markers of their shape (cylinder1_2 cbook1_2-1507's "×" of
    the Symbol font at each of 20 points): each at the nearest vertex of a
    stroked line within 0.15 of a font size of the character's middle (the
    line joining the marks passes through the points: the "×" sits 0.25
    of its size above its baseline), else at that middle.  Capital X's on
    grid points are crosses too (_grid_letters).  The ids of the letters
    made markers go into `used` (no labels or legend names then)."""
    if not graphs:
        return symbols
    cands: dict[tuple[int, str], list[Text]] = {}
    for t in texts:
        ch = text_of(t).strip()
        if len(ch) != 1 or ch not in MARK_CHARS or t.get("rotated"):
            continue
        size = t["size"] or 1.0
        mx = (t["p0"][0] + t["p1"][0]) / 2
        my = t["p0"][1] + _up(t, ch) * size
        for k, g in enumerate(graphs):
            x0, y0, x1, y1 = g["rect"]
            if inside_rect((x0, y0, x1, y1), mx, my, _EDGE_PT):
                cands.setdefault((k, ch), []).append(t)
                break
    # (fewer, down to one, of a character that is nothing but a mark - a
    # bullet, square, triangle or diamond, not the cross or asterisk that
    # mathematics uses (2609.00744v2-025's "T \u2217"): grap's "\u2022" for
    # a scatter of one point - pdf-stress bundle of 2026-12-15, seed 4,
    # e9edae50b369)
    groups = [(ch, ts) for (_k, ch), ts in cands.items()
              if len(ts) >= _TEXT_MARKS_MIN or MARK_CHARS[ch][0] not in ("cross", "asterisk")]
    letters = _grid_letters(graphs, texts)
    if not groups and not letters:
        return symbols
    corners: list[Point] = [v for p in paths if p.stroke and not p.fill for sp in p.subpaths for v in vertices(sp)]
    out = list(symbols)
    for ch, ts in groups:
        shape, filled, _ = MARK_CHARS[ch]
        for t in ts:
            size = t["size"] or 1.0
            mx = (t["p0"][0] + t["p1"][0]) / 2
            my = t["p0"][1] + _up(t, ch) * size
            # (a marker, not the plot's frame taken for a square of 259 pt:
            # MetaPost's graph.mp sets its marks as \circ in a frame - pdf-
            # stress, metapost/mps)
            if any(abs(o["cx"] - mx) <= max(o.get("size", 0.0), _MARK_SIZE_EMS * size) / 2 and
                   abs(o["cy"] - my) <= max(o.get("size", 0.0), _MARK_SIZE_EMS * size) / 2 and
                   o.get("size", 0.0) <= _ON_MARK_SIZES * size for o in symbols):
                continue           # (a glyph on a marker found already: its dot - Seongmin-PhD-044's outliers)
            near = [v for v in corners if abs(v[0] - mx) <= _SNAP_EMS * size and abs(v[1] - my) <= _SNAP_EMS * size]
            if near:
                mx, my = min(near, key=lambda v: (v[0] - mx) ** 2 + (v[1] - my) ** 2)
            rgb = t.get("rgb")
            out.append({"shape": shape, "cx": mx, "cy": my, "size": _MARK_SIZE_EMS * size, "filled": filled,
                        "rgb": rgb if rgb is not None else (0.0, 0.0, 0.0), "idx": t["idx"], "clip": t.get("clip")})
    for t, (mx, my) in letters:
        if used is not None:
            used.add(id(t))
        rgb = t.get("rgb")
        # (marked a marker: as big as its letter, too big for a marker of
        # a plot so small otherwise - charts.eligible.marker_sized)
        out.append({"shape": "cross", "cx": mx, "cy": my, "size": _MARK_SIZE_EMS * (t["size"] or 1.0), "filled": False,
                    "rgb": rgb if rgb is not None else (0.0, 0.0, 0.0), "idx": t["idx"], "clip": t.get("clip"),
                    "marker": True})
    return out


_GRID_LETTERS = ("X",)  # letters set as marks on grid points
_GRID_ON_EMS = 0.25     # the letter's middle on a tick crossing within a quarter of its size


def _grid_letters(graphs: list[GraphGeometry], texts: Sequence[Text]) -> list[tuple[Text, Point]]:
    """A capital X set upright with its middle on a crossing of an x and
    a y tick of a graph (within a quarter of its size), three or more of
    them on the page in one size: marks on the points of a grid
    (fmcad-2016-proceedings-140's "X" on the inactive vertices of six tiny
    routing grids, two or three in each).  [(text, the crossing)]."""
    found: list[tuple[Text, Point]] = []
    for t in texts:
        if text_of(t).strip() not in _GRID_LETTERS or t.get("rotated") or "bbox" not in t:
            continue
        size = t["size"] or 1.0
        b = t["bbox"]
        mx, my = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
        for g in graphs:
            if not inside_rect(g["rect"], mx, my, _GRID_ON_EMS * size):
                continue
            xs = [p for p, _v in g["x"].get("ticks", ())]
            ys = [p for p, _v in g["y"].get("ticks", ())]
            cx = min(xs, key=lambda v: abs(v - mx), default=None)
            cy = min(ys, key=lambda v: abs(v - my), default=None)
            if cx is not None and cy is not None and abs(cx - mx) <= _GRID_ON_EMS * size and \
                    abs(cy - my) <= _GRID_ON_EMS * size and g["x"]["orient"] == "x":
                found.append((t, (cx, cy)))
                break
    sizes: dict[float, int] = {}
    for t, _q in found:
        sizes[round(t["size"] or 1.0, 1)] = sizes.get(round(t["size"] or 1.0, 1), 0) + 1
    return [(t, q) for t, q in found if sizes[round(t["size"] or 1.0, 1)] >= _TEXT_MARKS_MIN]
