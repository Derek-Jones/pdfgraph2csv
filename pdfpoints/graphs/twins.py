"""Graphs of one plot with two scales (a second y axis on the right, a
second x axis on top) joined into one.
"""

from __future__ import annotations

from typing import Literal, TYPE_CHECKING

from ..scales import map_number
from .lookup import order_graphs
from ..model import Axis, AxisMap, Graph

if TYPE_CHECKING:
    from . import GraphSearch


def twin_graphs(s: GraphSearch) -> None:
    """Graphs of one plot with two scales joined (merge_twin_axes); then in
    reading order."""
    s.graphs = order_graphs(merge_twin_axes(s.graphs))


_TWIN_TOL_FRAC = 0.02  # twin axes line up within 2% of the span
_TWIN_APART = 0.8      # on opposite sides: 80% of the span apart


def merge_twin_axes(graphs: list[Graph]) -> list[Graph]:
    """A graph with a scale on both sides (a left and a right y axis over
    one x axis, or a bottom and a top x axis beside one y axis) is found as
    two graphs with the same plot box.  Merge them: the axis at the left
    (bottom) stays the graph's "y" ("x"), the other becomes "y2" ("x2"),
    and each series is later mapped through the one it belongs to
    (twin.assign_twin_axes)."""
    out = list(graphs)
    shared: Literal["x", "y"]
    other: Literal["x", "y"]
    other2: Literal["x2", "y2"]
    for shared, other, other2 in (("x", "y", "y2"), ("y", "x", "x2")):
        i = 0
        while i < len(out):
            g = out[i]
            j = i + 1
            while j < len(out):
                h = out[j]
                a, b = g[other], h[other]
                span = g[shared]["hi"] - g[shared]["lo"]
                tol = max(1.0, _TWIN_TOL_FRAC * span)
                ends = (g[shared]["lo"], g[shared]["hi"])
                # (the far ends may differ when both axes start on the shared
                # axis line: R draws each axis() only as far as its last
                # tick - Seongmin-PhD-036's 0 ... 2000 left, 0 ... 25000
                # right, 22 pt higher)
                base = g[shared]["pos"]
                if h[shared] is g[shared] and a is not b and \
                        abs(a["lo"] - b["lo"]) <= tol and (
                            abs(a["hi"] - b["hi"]) <= tol or
                            abs(a["lo"] - base) <= tol and abs(b["lo"] - base) <= tol) and \
                        abs(a["pos"] - b["pos"]) > _TWIN_APART * span and \
                        all(min(abs(ax["pos"] - e) for e in ends) <= tol for ax in (a, b)) and \
                        other2 not in g and other2 not in h:
                    first, second = (a, b) if a["pos"] < b["pos"] else (b, a)
                    if _mirrored(first, second):
                        # the same scale drawn on both sides: one graph
                        if g[other] is second:
                            g[other] = first
                        del out[j]
                        continue
                    g[other], g[other2] = first, second
                    lo = min(first["lo"], second["lo"])
                    hi = max(first["hi"], second["hi"])
                    r = g["rect"]
                    g["rect"] = (r[0], lo, r[2], hi) if other == "y" else (lo, r[1], hi, r[3])
                    del out[j]
                    continue
                j += 1
            i += 1
    return out


_AGREE_FRAC = 1e-3  # values agree within 0.1%


def _agree(ma: AxisMap, mb: AxisMap, p: float, tol: float) -> bool:
    """Do two value mappings agree at position p, to within what tol points
    of position mean there?  (w21074-042's right labels stand 0.2 pt above
    the left ones.)"""
    va, vb = map_number(ma, p), map_number(mb, p)
    if va is None or vb is None:
        return False
    vt = map_number(ma, p + tol)
    slack = abs(vt - va) if vt is not None else 0.0
    return abs(va - vb) <= max(slack, _AGREE_FRAC * max(abs(va), abs(vb), 1e-12))


def _same_values(a: Axis, b: Axis, tol: float = 0.5) -> bool:
    """Do two numeric scales give the same values at the labelled ticks of
    each (two or more labels on each side)?"""
    ma, mb = a.get("map"), b.get("map")
    if not ma or not mb or "nominal" in (ma["kind"], mb["kind"]):
        return False
    pts = list(a.get("ticks", ())) + list(b.get("ticks", ()))
    if len(a.get("ticks", ())) < 2 or len(b.get("ticks", ())) < 2:
        return False
    return all(_agree(ma, mb, p, tol) for p, _ in pts)


_MIRROR_MIN = 3           # a mirrored axis has 3 ticks or more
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
    ta, tb = a.get("tick_pos") or [], b.get("tick_pos") or []
    small, big = (ta, tb) if len(ta) <= len(tb) else (tb, ta)
    if len(small) < _MIRROR_MIN:
        return _same_values(a, b)
    tol = max(_MIRROR_TOL_PT, _MIRROR_TOL_FRAC * (max(big) - min(big) if big else 0))
    # (a tick at an end of the axis may be lost in the frame's corner)
    big = [*list(big), a["lo"], a["hi"], b["lo"], b["hi"]]
    if sum(1 for p in small if any(abs(p - q) <= tol for q in big)) < _MIRROR_FRAC * len(small):
        return False
    ma, mb = a.get("map"), b.get("map")
    if not ma or not mb:
        return True
    if (ma["kind"] == "nominal") != (mb["kind"] == "nominal"):
        return True                      # words opposite numbers: not a scale
    if ma["kind"] == "nominal" and mb["kind"] == "nominal":
        return [v for _, v in ma["ticks"]] == [v for _, v in mb["ticks"]]
    # (other values: a second scale)
    return all(_agree(ma, mb, p, tol) for p, _ in b.get("ticks", ()))
