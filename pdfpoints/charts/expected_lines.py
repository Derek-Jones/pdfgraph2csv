"""The lines a legend names that no chart step has written: the legends are
looked for as a whole when lines are read (charts.legend_blocks), and each
entry that is a line sample alone is a line to expect in the graph, drawn
exactly as its sample is - colour, width and dash pattern.  The naming stage
looks at the legends again, with every mark known (stages.naming.
_unconfirmed_lines), and takes back a line whose entry is not in one."""

from __future__ import annotations

import math

from ..colours import is_coloured
from ..geometry import (
    bbox_of,
    encloses,
    height,
    inside_rect,
    mid_x,
    mid_y,
    path_bbox,
    rect_distance,
    subpath_bbox,
    union_box,
    width,
)
from ..graphs import graph_for_symbol
from ..model import Box, GraphOut, LineWay, Path, Point, Symbol
from .assembly import Assembly, Chart
from .legend_blocks import (
    ENTRIES_MIN,
    ENTRIES_SHOWN,
    LEVEL_EMS,
    PLACE_PT,
    Block,
    joining,
    page_blocks,
    shows,
)
from .line_naming import in_band, marks_by_colour, unmarked_lines
from .marker_charts import add_level_lines
from .reflines import RefLine, drawn_alike, straight_piece

_DASHED_SPAN = 0.08    # a dashed straight line 8% of the plot long or more (2304_10304v3-005's "1 month": 10%)
_SOLID_SPAN = 0.9      # a solid one across nine tenths of it
_CURVE_SPAN = 0.3      # a curve or slanted line three tenths of it either way (log-inset: 0.66)
_TWO_VALUES = 2        # (charts.lines._next_plots_line)
_GRID_LINES = 4        # four or more straight ones one way are grid lines (log-inset, 2607.05188v1-008: 1)
_EDGE_PT = 0.5         # not on the plot's edge, within 0.5 pt
_SAMPLE_PIECES = 4     # a sample: a path of four pieces at most
_LEVEL_PT = 0.05       # level within 0.05 pt
_OUT_PT = 2.0          # nor running out of it by more than 2 pt


def _box_of(r: Block) -> Box:
    return union_box([b for k, t, _n in r for b in (k.box, t.bbox)])


def _straight(g: GraphOut, style: Path, paths: list[Path], legend: Box, written: set[int]) -> list[RefLine]:
    """The level and upright lines across graph g drawn as the sample is."""
    rect = x0, y0, x1, y1 = g["rect"]
    out: dict[LineWay, list[RefLine]] = {"h": [], "v": []}
    # (a solid black or grey one is a line of the data when no other straight
    # line in the plot is drawn as it is, axis or grid: Energy-Efficient_GPU_
    # AllocFreqMan-008's "default")
    plain = not style.dash and not (style.stroke_rgb and is_coloured(style.stroke_rgb))
    if plain and sum(st is not None and encloses(rect, st[1], _OUT_PT) and not inside_rect(legend, mid_x(st[1]), mid_y(st[1]), _OUT_PT)  # whole numbers
                     for p in paths for sp in p.subpaths for st in (straight_piece(sp),)) != 1:
        return []
    for p in paths:
        for sp in p.subpaths:
            if (st := straight_piece(sp)) is None:
                continue
            way, b = st
            long, span = (width(b), x1 - x0) if way == "h" else (height(b), y1 - y0)
            if inside_rect(legend, mid_x(b), mid_y(b), _OUT_PT) or not encloses(rect, b, _OUT_PT) or \
                    long < (_DASHED_SPAN if style.dash else _SOLID_SPAN) * span:
                continue
            if min(b[1] - y0, y1 - b[1]) <= _EDGE_PT if way == "h" else min(b[0] - x0, x1 - b[0]) <= _EDGE_PT:
                continue
            out[way].append({"points": [(b[0], b[1]), (b[2], b[3])], "rgb": p.stroke_rgb, "idx": p.idx, "name": "", "clip": p.clip})
    return [q for lines in out.values() if len(lines) < _GRID_LINES for q in lines if q["idx"] not in written]


def _curves(a: Assembly, c: Chart, paths: list[Path], written: set[int]) -> list[RefLine]:
    """The curves and slanted lines among `paths` in the chart's graph that
    join no markers."""
    g = c.g
    x0, y0, x1, y1 = g["rect"]
    found = [ln for ln in a.line_series(g, paths) if ln["idx"] not in written and not in_band(ln, c.bands)]

    def long(pts: list[Point]) -> bool:
        b = bbox_of(pts)
        return width(b) >= _CURVE_SPAN * (x1 - x0) or height(b) >= _CURVE_SPAN * (y1 - y0)
    return [{"points": ln["points"], "rgb": ln["rgb"], "idx": ln["idx"], "name": "", "clip": ln.get("clip") or g["rect"]}
            for ln in unmarked_lines(found, c.marks, marks_by_colour(c.marks), g["rect"])
            # (two values, found by the lines of the plots beside: pellegrin2021-042's panel (g))
            if long(ln["points"]) or len(ln["points"]) == _TWO_VALUES]


def _for_graph(r: Block, g: GraphOut, graphs: list[GraphOut]) -> bool:
    """May legend r be graph g's: in it, or in no graph?  (Not that of the
    graph g is an inset of: log-inset's "Unoptimized f4" is drawn like the
    legend's "Model (Optimized Parameters)".)"""
    b = _box_of(r)
    return inside_rect(g["rect"], mid_x(b), mid_y(b)) or not any(inside_rect(h["rect"], mid_x(b), mid_y(b)) for h in graphs)


def _samples(r: Block, strokes: list[Path]) -> list[list[Path]]:
    """The ways the samples of each entry of legend r are drawn: the level
    strokes from side to side of its symbol, level with its name more than
    with any other - two for 1707.08356v2-018's "Analytic predictions", solid
    red over dashed blue."""
    out: list[list[Path]] = [[] for _ in r]
    for p in strokes:
        for sp in p.subpaths if len(p.subpaths) <= _SAMPLE_PIECES else ():
            b = subpath_bbox(sp)
            if height(b) > _LEVEL_PT or len(sp.segs) > _SAMPLE_PIECES:
                continue
            i = min(range(len(r)), key=lambda i: math.hypot(mid_x(r[i][0].box) - mid_x(b), mid_y(r[i][1].bbox) - b[1]))
            k, t, _name = r[i]
            if k.line and k.bare() and abs(b[0] - k.box[0]) <= PLACE_PT and abs(b[2] - k.box[2]) <= PLACE_PT and \
                    abs(b[1] - mid_y(t.bbox)) <= LEVEL_EMS * t.size and not any(drawn_alike(p, q) for q in out[i]):
                out[i].append(p)
    return out


def add_expected_lines(a: Assembly, charts: list[Chart]) -> None:
    """Write the lines the page's legends name that are not written yet, in
    each graph that shows half of a legend's entries or more, two at least,
    the lines found among them."""
    blocks = [r for r in page_blocks(a.symbols, a.texts, a.paths, a.graphs, page=a.page) if any(k.line and k.bare() for k, _t, _n in r)]
    if not blocks:
        return
    # (a level line filled as well is a line still: 2017_End-of-Moores-Law-002's sample of "kT (300)")
    strokes = [p for p in a.paths if p.stroke and (not p.fill or height(path_bbox(p)) <= _LEVEL_PT)]
    samples = {id(r): _samples(r, strokes) for r in blocks}
    drawn: dict[int, list[Path]] = {}        # the strokes drawn as each sample is
    names: dict[int, set[str]] = {}
    written: dict[int, set[int]] = {}
    marks: dict[int, list[Symbol]] = {}
    for s in a.symbols:
        g = graph_for_symbol(a.graphs, s, page=a.page)[1]
        if s.shape == "line":
            written.setdefault(id(g), set()).add(s.idx)
            if id(s) in a.line_names:
                names.setdefault(id(g), set()).add(a.line_names[id(s)])
        else:
            marks.setdefault(id(g), []).append(s)
    joined = joining(a.paths)
    for c in charts:
        g = c.g
        have = names.setdefault(id(g), set())
        done = written.setdefault(id(g), set())
        for r in sorted((r for r in blocks if _for_graph(r, g, a.graphs)), key=lambda r: rect_distance(g["rect"], mid_x(_box_of(r)), mid_y(_box_of(r)))):
            new: list[RefLine] = []
            shown = 0
            for (k, _t, name), styles in zip(r, samples[id(r)]):
                marked = any(shows(k, s, joined) for s in marks.get(id(g), ()))
                lines: list[RefLine] = []
                if not (name in have and len(styles) < 2):
                    for p in styles:
                        if id(p) not in drawn:
                            drawn[id(p)] = [q for q in strokes if drawn_alike(p, q)]
                        lines += _straight(g, p, drawn[id(p)], _box_of(r), done) + _curves(a, c, drawn[id(p)], done)
                for ln in lines:
                    ln["name"] = name
                # (or markers on it, which it names: 120875-008)
                shown += name in have or marked or bool(lines)
                new += lines
            if new and shown >= max(ENTRIES_MIN, ENTRIES_SHOWN * len(r)):
                before = len(a.symbols)
                add_level_lines(new, a.line_names, a.symbols)
                a.page.graph_facts.expected_lines.update(id(s) for s in a.symbols[before:])
                have |= {ln["name"] for ln in new}
                done |= {ln["idx"] for ln in new}
