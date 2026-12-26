"""Broken axes drawn as two plots: a lower and an upper plot stacked on one
x axis, each with its own stretch of the y scale, read as one graph.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..geometry import line_strokes
from ..model import (
    Axis,
    GraphGeometry,
    Path,
    PiecewiseMap,
    Point,
    new_axis,
    split_labels,
)
from .resolve import Decision, Proposal, settle

if TYPE_CHECKING:
    from . import GraphSearch


_BROKEN_POS_PT = 1.0     # the two y axes on one line: within 1 pt
_BROKEN_GAP_FRAC = 0.5   # the gap between the plots under half the shorter one's height
_BROKEN_JUMP_FRAC = 0.5  # the upper scale jumps by half a label step or more
_BROKEN_PACE = 2.0       # or rises at twice the lower one's pace, or half of it, or more (2605.22535v1-018: 6.3)
_MARK_MAX_PT = 12.0      # a break mark: a slanted stroke 12 pt long or less (Gold_1-s2.0-S016764232400131X-main-031: 6.3; mpl-combo-broken-log, matplotlib's recipe: 10)
_MARK_REACH_PT = 2.0     # crossing the y axis line's end within 2 pt


def broken_axis_graphs(s: GraphSearch) -> None:
    """Two plots stacked on one x axis (the upper one borrowing the lower
    one's), their y axes on one line, a gap under half the shorter one's
    height between them, the upper one's scale starting well above where
    the lower one's would reach (by half a label step or more), or going at
    another pace: one graph
    whose y axis is broken between them, when break marks cross both ends
    of the gap (broken_proposals, settled by the resolver, pass after
    pass)."""
    from .resolve import note_decisions
    s.graphs, decisions = join_broken_axes(s.graphs, s.paths)
    note_decisions(decisions)


def _linear(a: Axis) -> bool:
    return a["map"]["kind"] == "linear" and bool(a["map"].get("a"))


def _top_piece(a: Axis) -> tuple[float, float, float] | None:
    """The scale (a, b) of an axis's top stretch, and where it starts: the
    whole of a linear axis (from its foot), the part beyond the last cut
    of a broken one; None for any other."""
    m = a["map"]
    if _linear(a):
        return m["a"], m["b"], a["lo"]
    if m["kind"] == "piecewise":
        cut, pa, pb = m["pieces"][-1]
        return pa, pb, cut
    return None


def _step(a: Axis, above: float = float("-inf")) -> float:
    """The value step between neighbouring labels of axis a (0 if unknown),
    of those above `above`."""
    vals = sorted(v for (t, v), _tx in a.get("labels") or () if isinstance(v, (int, float)) and t > above)
    steps = [b - c for c, b in zip(vals, vals[1:]) if b > c]
    return min(steps) if steps else 0.0


def _break_marks(paths: list[Path]) -> list[tuple[Point, Point]]:
    """Short slanted straight strokes (one segment, 12 pt long or less,
    neither level nor upright): the marks drawn where an axis is broken."""
    out = []
    for p, seg in line_strokes(paths):
        a, b = seg
        dx, dy = abs(b[0] - a[0]), abs(b[1] - a[1])
        if 0.1 < dx and 0.1 < dy and dx * dx + dy * dy <= _MARK_MAX_PT ** 2:
            out.append((a, b))
    return out


def _marked(marks: list[tuple[Point, Point]], x: float, y: float) -> bool:
    """Is a break mark across the point (x, y) (within 2 pt)?"""
    return any(min(a[0], b[0]) - _MARK_REACH_PT <= x <= max(a[0], b[0]) + _MARK_REACH_PT and
               min(a[1], b[1]) - _MARK_REACH_PT <= y <= max(a[1], b[1]) + _MARK_REACH_PT for a, b in marks)


def join_broken_axes(graphs: list[GraphGeometry], paths: list[Path]) -> tuple[list[GraphGeometry], list[Decision]]:
    """Pairs of graphs that are the two halves of a plot with a broken y
    axis, each pair joined into one graph: its plot box spanning both, its
    y axis the lower one's below the middle of the gap and the upper one's
    above (a 'piecewise' scale), its labels both axes' (3626717-019:
    matplotlib's broken-axis idiom, decompression speeds 0 to 2 and 8.5 to
    9.5 tuples per cycle, two subplots with slanted break marks; the user
    counts one graph).  Break marks (short slanted strokes) must cross the
    y axis line at the top of the lower plot and at the foot of the upper
    one: stacked plots of unrelated scales are not one plot.  Returns the
    graphs and the resolver's decisions between rival joins."""
    if len(graphs) < 2:
        return graphs, []
    marks = _break_marks(paths)
    if len(marks) < 2:
        return graphs, []
    # (joined again while a pair joins: a plot broken twice, three
    # stretches - Gold_1-s2.0-S016764232400131X-main-031's G2, 0 to 120,
    # 290 to 300 and 525 to 550)
    decisions: list[Decision] = []
    while True:
        out, more = settle(graphs, broken_proposals(graphs, marks))
        decisions += more
        if len(out) == len(graphs):
            return out, decisions
        graphs = out


def broken_proposals(graphs: list[GraphGeometry], marks: list[tuple[Point, Point]]) -> list[Proposal]:
    """Every join of a graph with a plot above it that may be the upper
    stretch of its broken y axis (see join_broken_axes), ranked lowest
    plot first, then by the upper plot's place in the list: the bottom
    stretch takes the one above it, and the pair the next one up in the
    next pass (3626717-019; Gold_1-s2.0-S016764232400131X-main-031,
    broken twice).  Each graph is part of one join at most (settle)."""
    out: list[Proposal] = []
    order = sorted(range(len(graphs)), key=lambda k: graphs[k]["rect"][1])
    for rank, k in enumerate(order):
        lo = graphs[k]
        top = _top_piece(lo["y"])
        if top is None or lo["y"].get("shared"):
            continue
        h_lo = lo["y"]["hi"] - top[2]
        for n, up in enumerate(graphs):
            if up is lo or up["x"] is not lo["x"] or not _linear(up["y"]) or \
                    "y2" in up or "y2" in lo or up["y"].get("shared"):
                continue
            ya, yb = lo["y"], up["y"]
            gap = yb["lo"] - ya["hi"]
            if abs(ya["pos"] - yb["pos"]) > _BROKEN_POS_PT or not \
                    0 <= gap <= _BROKEN_GAP_FRAC * min(h_lo, yb["hi"] - yb["lo"]):
                continue
            ma, mb = ya["map"], yb["map"]
            ta, tb, start = top
            step = _step(ya, start)
            # the value at the foot of the upper plot: by its own scale,
            # and by the lower one's (top stretch) carried on
            v_own = mb["a"] * yb["lo"] + mb["b"]
            v_on = ta * yb["lo"] + tb
            # (or going on from about there at another pace: 2605.22535v1-
            # 018's commands, 0 to 260 below the marks, 200 to 1 300 above)
            paced = mb["a"] * ta > 0 and max(mb["a"] / ta, ta / mb["a"]) >= _BROKEN_PACE
            if not step or ((v_own - v_on) * (1 if ta > 0 else -1) < _BROKEN_JUMP_FRAC * step and not paced):
                continue
            if not (_marked(marks, ya["pos"], ya["hi"]) and _marked(marks, yb["pos"], yb["lo"])):
                continue
            cut = ya["hi"] + 0.5 * gap
            # (an axis broken already keeps its stretches, this one beyond them)
            below = ma["pieces"] if ma["kind"] == "piecewise" else []
            pm: PiecewiseMap = {"kind": "piecewise", "a": ma["a"], "b": ma["b"], "pieces": [*below, (cut, mb["a"], mb["b"])],
                                "n": ma.get("n", 0) + mb.get("n", 0),
                                "resid": max(ma.get("resid", 0.0), mb.get("resid", 0.0)),
                                "range": (mb["a"] * yb["hi"] + mb["b"]) - (ma["a"] * ya["lo"] + ma["b"])}
            y = new_axis({**ya, "hi": yb["hi"], "map": pm,
                          "labels": [*split_labels(ya.get("labels") or ())[0], *split_labels(yb.get("labels") or ())[0]],
                          "tick_pos": list(ya.get("tick_pos") or ()) + list(yb.get("tick_pos") or ())})
            g: GraphGeometry = {**lo, "y": y, "stretches": [*(lo.get("stretches") or [(ya["lo"], ya["hi"], ma["a"], ma["b"])]),
                                                            (yb["lo"], yb["hi"], mb["a"], mb["b"])],
                                "rect": (min(lo["rect"][0], up["rect"][0]), lo["rect"][1],
                                         max(lo["rect"][2], up["rect"][2]), up["rect"][3])}
            out.append(Proposal("broken_axis_graphs", "a broken y axis", (id(lo), id(up)), g, (rank, n)))
    return out
