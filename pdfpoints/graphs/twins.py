"""Graphs of one plot with two scales (a second y axis on the right, a
second x axis on top) joined into one.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal

from ..axes.group_tools import unlabelled_copy
from ..colours import is_grey
from ..geometry import tolerance
from ..model import Axis, AxisMap, GraphGeometry, Orient, Pt, is_nominal, label_rgb
from ..scales import map_number
from .lookup import order_graphs
from .resolve import Decision, Proposal, settle

if TYPE_CHECKING:
    from . import GraphSearch


def twin_graphs(s: GraphSearch) -> None:
    """Graphs of one plot with two scales joined (merge_twin_axes, settled
    by the resolver); then in reading order."""
    from .resolve import note_decisions
    graphs, decisions = merge_twin_axes(s.graphs)
    note_decisions(decisions)
    third_scales(graphs, s.ys)
    s.graphs = order_graphs(graphs)


_THIRD_APART_FRAC = 0.4   # a third y axis within 0.4 of the plot's width right of the second (770400a167-006: 0.2)


def third_scales(graphs: list[GraphGeometry], ys: list[Axis]) -> None:
    """A third y scale, on an axis line of its own right of the second, as
    tall as it and serving no graph (matplotlib's twinx with a spine moved
    outward: 770400a167-006, its labels in the colour of the points read on
    it): the graph's "y3"."""
    used = {id(g[k]) for g in graphs for k in ("y", "y2") if k in g}
    for g in graphs:
        if "y2" not in g:
            continue
        b, w = g["y2"], g["rect"][2] - g["rect"][0]
        far = [a for a in ys if id(a) not in used and a["has_line"] and a["labels"] and
               0 < a["pos"] - b["pos"] <= _THIRD_APART_FRAC * w and
               max(abs(a["lo"] - b["lo"]), abs(a["hi"] - b["hi"])) <= _TWIN_TOL_FRAC * (b["hi"] - b["lo"])]
        if far:
            g["y3"] = min(far, key=lambda a: a["pos"])


_ROW_PANELS_MIN = 3    # pdf-stress seed 13, ff266e055f49: a row of three panels or more (3)
_ROW_LEVEL_PT = 1.5    # their feet and tops level within 1.5 pt (1.0: a foot at the lowest grid line)


def twin_rows(s: GraphSearch) -> None:
    """Rows of three panels or more on one pair of scales, the first
    scale's numbers left of the first panel and the second's right of the
    last, the panels between unlabelled (ggplot2's facets with sec_axis:
    pdf-stress seed 13's ff266e055f49, 3 by 3): every panel has both
    scales."""
    rows: list[list[GraphGeometry]] = []
    for g in sorted(s.graphs, key=lambda g: (-g["rect"][3], g["rect"][0])):
        for row in rows:
            r = row[0]["rect"]
            if abs(r[1] - g["rect"][1]) <= _ROW_LEVEL_PT and abs(r[3] - g["rect"][3]) <= _ROW_LEVEL_PT:
                row.append(g)
                break
        else:
            rows.append([g])
    for row in rows:
        row.sort(key=lambda g: g["rect"][0])
        if len(row) < _ROW_PANELS_MIN or any(is_nominal(g["y"]) for g in row) or \
                any(p["rect"][2] > q["rect"][0] for p, q in zip(row, row[1:])):
            continue
        first, last = row[0]["y"], row[-1].get("y2") or row[-1]["y"]
        x0, x1 = row[0]["rect"][0], row[-1]["rect"][2]
        if "y2" in row[0] or not first["labels"] or not last["labels"] or \
                not all(t.bbox[2] < x0 for _c, t in first["labels"]) or not all(t.bbox[0] > x1 for _c, t in last["labels"]) or \
                any((a := g[k]) is not first and a is not last and a["labels"] for g in row for k in ("y", "y2") if k in g) or \
                _mirrored(first, last):
            continue
        for g in row:
            r = g["rect"]
            g["y"] = first if g is row[0] else unlabelled_copy(first, r[0])
            g["y2"] = last if g is row[-1] else unlabelled_copy(last, r[2])


_TWIN_TOL_FRAC = 0.02  # twin axes line up within 2% of the span
_TWIN_APART = 0.8      # on opposite sides: 80% of the span apart

Twin = tuple[Orient, Orient, Literal["x2", "y2"]]


def merge_twin_axes(graphs: list[GraphGeometry]) -> tuple[list[GraphGeometry], list[Decision]]:
    """A graph with a scale on both sides (a left and a right y axis over
    one x axis, or a bottom and a top x axis beside one y axis) is found as
    two graphs with the same plot box.  Merge them: the axis at the left
    (bottom) stays the graph's "y" ("x"), the other becomes "y2" ("x2"),
    and each series is later mapped through the one it belongs to
    (twin.assign_twin_axes).  The joins are proposed (twin_proposals) and
    settled by the resolver, round after round (a graph that took in a
    mirrored copy of its scale may then join a second scale); y scales
    first, then x."""
    out = list(graphs)
    decisions: list[Decision] = []
    kinds: tuple[Twin, Twin] = (("x", "y", "y2"), ("y", "x", "x2"))
    for kind in kinds:
        while True:
            props = twin_proposals(out, kind)
            if not props:
                break
            out, more = settle(out, props, in_place=True)
            # (a join that lost to a mirrored copy taken in by the same
            # graph is put off, not lost: it is proposed again next round
            # against the graph as joined)
            decisions += [d for d in more if not (d.same_first and d.beat_by == _MIRROR_WHY)]
    return out, decisions


_MIRROR_WHY = "a scale drawn on both sides"

_CORNER_PT = 0.5     # an axis run on by the corner tick: within half a point (0)
_NESTED_TWIN = True  # Derex_Mesoudi_TICS_2020 p3: a short right scale whose labels are numbers, within the left's


def _nested(a: Axis, b: Axis, tol: Pt) -> bool:
    """Two scales starting together, the shorter ending within the longer
    and both read as numbers: R's axis() drawn only as far as its last tick
    where neither starts at the shared axis line (xaxs "r": Derex_Mesoudi_
    TICS_2020 page 3's probabilities 0 ... 0.025 left, 115 pt, over counts
    0 ... 10 right, 60 pt, both from 0 at 3 pt above the x axis)."""
    short, long_ = (a, b) if a["hi"] - a["lo"] < b["hi"] - b["lo"] else (b, a)
    return (not is_nominal(a) and not is_nominal(b) and len(a["labels"]) >= 2 and
            len(b["labels"]) >= 2 and short["hi"] <= long_["hi"] + tol)


def twin_proposals(graphs: list[GraphGeometry], kind: Twin) -> list[Proposal]:
    """Every join of a graph with a later one (in list order) of the same
    plot whose `other` axes stand on opposite sides of one shared axis:
    a mirrored copy of the scale (one graph, the near axis kept) or a
    second scale (the far axis its "y2" / "x2", the rect spanning both),
    ranked by the first graph's place, then the second's."""
    shared, other, other2 = kind
    out: list[Proposal] = []
    for i, g in enumerate(graphs):
        for j in range(i + 1, len(graphs)):
            h = graphs[j]
            a, b = g[other], h[other]
            span = g[shared]["hi"] - g[shared]["lo"]
            tol = max(1.0, _TWIN_TOL_FRAC * span)
            ends = (g[shared]["lo"], g[shared]["hi"])
            # (the far ends may differ when both axes start on the shared
            # axis line: R draws each axis() only as far as its last
            # tick - Seongmin-PhD-036's 0 ... 2000 left, 0 ... 25000
            # right, 22 pt higher)
            base = g[shared]["pos"]
            # (one run on past the shared line by that axis's own tick at
            # the corner starts on it: pdf-stress seed 21's f8b1b270fab6)
            # (and past the plot's far side by as much, where the shared
            # axis's ticks are drawn there too: gnuplot's mirrored ticks,
            # stress-twin-corner-ticks, 6.0 pt at each end)
            corner = g[shared]["tick_len"] + _CORNER_PT
            ahi, bhi = (ax["hi"] - past if 0 < (past := base - ax["lo"]) <= corner and abs(ax["hi"] - past - o["hi"]) <= _CORNER_PT else ax["hi"]
                        for ax, o in ((a, b), (b, a)))
            alo, blo = (base if 0 < base - ax["lo"] <= corner else ax["lo"] for ax in (a, b)) \
                if abs(ahi - bhi) <= tol else (a["lo"], b["lo"])
            if not (h[shared] is g[shared] and a is not b and
                    abs(alo - blo) <= tol and (
                        abs(ahi - bhi) <= tol or
                        abs(alo - base) <= tol and abs(blo - base) <= tol or
                        _NESTED_TWIN and _nested(a, b, tol)) and
                    abs(a["pos"] - b["pos"]) > _TWIN_APART * span and
                    # (the shared line may run on by the other axes' own
                    # end ticks, drawn along it: 2604.20779v1-027's 0%
                    # ticks, 5.4 pt each side of a plot 217 pt wide)
                    all(min(abs(ax["pos"] - e) for e in ends) <= tol + ax["tick_len"]
                        for ax in (a, b)) and
                    other2 not in g and other2 not in h):
                continue
            if max(a["hi"], b["hi"]) <= min(alo, blo):
                continue                # (the shared line at their top: a rule of a table, Coordination-and-Power-031)
            first, second = (a, b) if a["pos"] < b["pos"] else (b, a)
            made: GraphGeometry = {**g}
            if _mirrored(first, second):
                # the same scale drawn on both sides: one graph
                if g[other] is second:
                    made[other] = first
                out.append(Proposal("twin_graphs", _MIRROR_WHY, (id(g), id(h)), made, (i, j)))
                continue
            made[other], made[other2] = first, second
            lo = min(alo, blo)
            hi = max(ahi, bhi)
            r = g["rect"]
            made["rect"] = (r[0], lo, r[2], hi) if other == "y" else (lo, r[1], hi, r[3])
            out.append(Proposal("twin_graphs", f"a second {other} scale", (id(g), id(h)), made, (i, j)))
    return out


_AGREE_FRAC = 1e-3  # values agree within 0.1%


def _agree(ma: AxisMap, mb: AxisMap, p: float, tol: Pt) -> bool:
    """Do two value mappings agree at position p, to within what tol points
    of position mean there?  (w21074-042's right labels stand 0.2 pt above
    the left ones.)"""
    va, vb = map_number(ma, p), map_number(mb, p)
    slack = abs(map_number(ma, p + tol) - va)
    return abs(va - vb) <= max(slack, _AGREE_FRAC * max(abs(va), abs(vb), 1e-12))


def _same_values(a: Axis, b: Axis, tol: Pt = 0.5) -> bool:
    """Do two numeric scales give the same values at the labelled ticks of
    each (two or more labels on each side)?"""
    ma, mb = a["map"], b["map"]
    if "nominal" in (ma["kind"], mb["kind"]):
        return False
    pts = list(a.get("ticks", ())) + list(b.get("ticks", ()))
    if len(a.get("ticks", ())) < 2 or len(b.get("ticks", ())) < 2:
        return False
    return all(_agree(ma, mb, p, tol) for p, _ in pts)


MIRROR_MIN = 3           # a mirrored axis has 3 ticks or more
_MIRROR_TOL_PT = 0.5      # mirrored ticks agree within 0.5 pt
_MIRROR_TOL_FRAC = 0.005  # or 0.5% of the span
_MIRROR_FRAC = 0.9        # 90% of them


def _mirrored(a: Axis, b: Axis) -> bool:
    """Whether axis b, opposite axis a, repeats a's scale: the same series of
    tick marks (one set within the other, as one side may lack the minor
    ticks), and labels that do not say otherwise.  The user asked for such
    ticks to be treated as one scale unless the labels differ: labels that
    give other values at those ticks make b a second scale; labels that are
    words opposite numbers (body text beside the plot) do not.

    A side with fewer than three tick marks (w21074-042, Excel: the right
    side has none, only the frame's corners, labelled 0% and 100%, its
    other labels beside the left side's gridlines) repeats the scale when
    two or more numeric labels give the same values as the other side at
    the same places."""
    ta, tb = a["tick_pos"], b["tick_pos"]
    small, big = (ta, tb) if len(ta) <= len(tb) else (tb, ta)
    if len(small) < MIRROR_MIN:
        return _same_values(a, b)
    tol = tolerance(_MIRROR_TOL_PT, _MIRROR_TOL_FRAC, (max(big) - min(big) if big else 0))
    # (a tick at an end of the axis may be lost in the frame's corner)
    big = [*list(big), a["lo"], a["hi"], b["lo"], b["hi"]]
    if sum(1 for p in small if any(abs(p - q) <= tol for q in big)) < _MIRROR_FRAC * len(small):
        return False
    ma, mb = a["map"], b["map"]
    if _inked_apart(a, b):
        return False
    if (ma["kind"] == "nominal") != (mb["kind"] == "nominal"):
        return True                      # words opposite numbers: not a scale
    if ma["kind"] == "nominal" and mb["kind"] == "nominal":
        return [v for _, v in ma["ticks"]] == [v for _, v in mb["ticks"]]
    # (other values: a second scale)
    return all(_agree(ma, mb, p, tol) for p, _ in b.get("ticks", ()))




def _label_inks(axis: Axis) -> set[tuple[float, ...]]:
    """The colours of an axis's labels, rounded to two places."""
    return {tuple(round(v, 2) for v in rgb) for _, tx in axis["labels"] if (rgb := label_rgb(tx))}


def _inked_apart(a: Axis, b: Axis) -> bool:
    """Are the labels of two opposite axes each of one colour, those
    colours different, one of them neither black nor grey?  A side
    labelled in a series' colour is that series' scale even when it gives
    the same values as the other (2604.20779v1-027: 0% ... 100% at the
    right in purple, for its two purple lines; the same at the left in
    black, for its stacked areas)."""
    ia, ib = _label_inks(a), _label_inks(b)
    if len(ia) != 1 or len(ib) != 1 or ia == ib:
        return False
    return any(not is_grey(c) for c in ia | ib)
