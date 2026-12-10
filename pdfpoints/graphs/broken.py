"""Broken axes drawn as two plots: a lower and an upper plot stacked on one
x axis, each with its own stretch of the y scale, read as one graph.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..model import Axis, GraphGeometry, Path, PiecewiseMap, Point

if TYPE_CHECKING:
    from . import GraphSearch


_BROKEN_POS_PT = 1.0     # the two y axes on one line: within 1 pt
_BROKEN_GAP_FRAC = 0.5   # the gap between the plots under half the shorter one's height
_BROKEN_JUMP_FRAC = 0.5  # the upper scale jumps by half a label step or more
_MARK_MAX_PT = 6.0       # a break mark: a slanted stroke 6 pt long or less
_MARK_REACH_PT = 2.0     # crossing the y axis line's end within 2 pt


def broken_axis_graphs(s: GraphSearch) -> None:
    """Two plots stacked on one x axis (the upper one borrowing the lower
    one's), their y axes on one line, a gap under half the shorter one's
    height between them, the upper one's scale starting well above where
    the lower one's would reach (by half a label step or more): one graph
    whose y axis is broken between them, when break marks cross both ends
    of the gap (join_broken_axes)."""
    s.graphs = join_broken_axes(s.graphs, s.paths)


def _linear(a: Axis) -> bool:
    return a["map"]["kind"] == "linear" and bool(a["map"].get("a"))


def _step(a: Axis) -> float:
    """The value step between neighbouring labels of axis a (0 if unknown)."""
    vals = sorted(v for (_t, v), _tx in a.get("labels") or () if isinstance(v, (int, float)))
    steps = [b - c for c, b in zip(vals, vals[1:]) if b > c]
    return min(steps) if steps else 0.0


def _break_marks(paths: list[Path]) -> list[tuple[Point, Point]]:
    """Short slanted straight strokes (one segment, 6 pt long or less,
    neither level nor upright): the marks drawn where an axis is broken."""
    out = []
    for p in paths:
        if not p.stroke or p.fill:
            continue
        for sp in p.subpaths:
            if len(sp.segs) != 1 or sp.segs[0][0] != "l":
                continue
            a, b = sp.start, sp.segs[0][-1]
            dx, dy = abs(b[0] - a[0]), abs(b[1] - a[1])
            if 0.1 < dx and 0.1 < dy and dx * dx + dy * dy <= _MARK_MAX_PT ** 2:
                out.append((a, b))
    return out


def _marked(marks: list[tuple[Point, Point]], x: float, y: float) -> bool:
    """Is a break mark across the point (x, y) (within 2 pt)?"""
    return any(min(a[0], b[0]) - _MARK_REACH_PT <= x <= max(a[0], b[0]) + _MARK_REACH_PT and
               min(a[1], b[1]) - _MARK_REACH_PT <= y <= max(a[1], b[1]) + _MARK_REACH_PT for a, b in marks)


def join_broken_axes(graphs: list[GraphGeometry], paths: list[Path]) -> list[GraphGeometry]:
    """Pairs of graphs that are the two halves of a plot with a broken y
    axis, each pair joined into one graph: its plot box spanning both, its
    y axis the lower one's below the middle of the gap and the upper one's
    above (a 'piecewise' scale), its labels both axes' (3626717-019:
    matplotlib's broken-axis idiom, decompression speeds 0 to 2 and 8.5 to
    9.5 tuples per cycle, two subplots with slanted break marks; the user
    counts one graph).  Break marks (short slanted strokes) must cross the
    y axis line at the top of the lower plot and at the foot of the upper
    one: stacked plots of unrelated scales are not one plot."""
    if len(graphs) < 2:
        return graphs
    marks = _break_marks(paths)
    if len(marks) < 2:
        return graphs
    used: set[int] = set()
    out: list[GraphGeometry] = []
    joined: dict[int, GraphGeometry] = {}
    for lo in graphs:
        if id(lo) in used or not _linear(lo["y"]) or lo["y"].get("shared"):
            continue
        h_lo = lo["y"]["hi"] - lo["y"]["lo"]
        for up in graphs:
            if up is lo or id(up) in used or up["x"] is not lo["x"] or not _linear(up["y"]) or \
                    "y2" in up or "y2" in lo or up["y"].get("shared"):
                continue
            ya, yb = lo["y"], up["y"]
            gap = yb["lo"] - ya["hi"]
            if abs(ya["pos"] - yb["pos"]) > _BROKEN_POS_PT or not \
                    0 <= gap <= _BROKEN_GAP_FRAC * min(h_lo, yb["hi"] - yb["lo"]):
                continue
            ma, mb = ya["map"], yb["map"]
            step = _step(ya)
            # the value at the foot of the upper plot: by its own scale,
            # and by the lower one's carried on
            v_own = mb["a"] * yb["lo"] + mb["b"]
            v_on = ma["a"] * yb["lo"] + ma["b"]
            if not step or (v_own - v_on) * (1 if ma["a"] > 0 else -1) < _BROKEN_JUMP_FRAC * step:
                continue
            if not (_marked(marks, ya["pos"], ya["hi"]) and _marked(marks, yb["pos"], yb["lo"])):
                continue
            cut = ya["hi"] + 0.5 * gap
            pm: PiecewiseMap = {"kind": "piecewise", "a": ma["a"], "b": ma["b"], "a2": mb["a"], "b2": mb["b"],
                                "cut": cut, "n": ma.get("n", 0) + mb.get("n", 0),
                                "resid": max(ma.get("resid", 0.0), mb.get("resid", 0.0)),
                                "range": (mb["a"] * yb["hi"] + mb["b"]) - (ma["a"] * ya["lo"] + ma["b"])}
            y: Axis = {**ya, "hi": yb["hi"], "map": pm,
                       "labels": list(ya.get("labels") or ()) + list(yb.get("labels") or ()),
                       "tick_pos": list(ya.get("tick_pos") or ()) + list(yb.get("tick_pos") or ())}
            g: GraphGeometry = {**lo, "y": y,
                                "rect": (min(lo["rect"][0], up["rect"][0]), lo["rect"][1],
                                         max(lo["rect"][2], up["rect"][2]), up["rect"][3])}
            used.update((id(lo), id(up)))
            joined[id(lo)] = g
            break
    for g in graphs:
        if id(g) in joined:
            out.append(joined[id(g)])
        elif id(g) not in used:
            out.append(g)
    return out
