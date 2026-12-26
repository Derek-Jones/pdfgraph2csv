"""What must hold of a page's graphs once they are built, and what should.

Strict invariants (`strict_problems`) hold of every graph after every graph
step; with PDFPOINTS_CHECK_MODEL set a step that breaks one stops the run,
naming the step (graphs.build_page_graphs).  They cost nothing in normal
runs.

Soft checks (`soft_problems`) are what a well-read page shows but a
misreading may not: a tick label read by two graphs' axes, two plots
largely over each other, an axis reaching far past its plot.  They are
recorded on each graph ("checks") once the graphs are found, and written
in the record of why each graph exists (stages.report.why_lines), so that a
fragile graph is seen in the regression records.
"""

from __future__ import annotations

import math

from ..geometry import box_area, encloses, overlap_area
from ..model import Axis, GraphGeometry
from .figures import grouped, page_figures

_AXIS_KEYS = ("x", "y", "x2", "y2")
_OVERLAP_FRAC = 0.5     # two plots over each other: more than half the smaller's area
_REACH_FRAC = 0.5       # an axis reaching past its plot by more than half the plot's length
_REACH_PT = 20.0        # (and more than 20 pt)


def _axes(g: GraphGeometry) -> list[tuple[str, Axis]]:
    return [(k, g[k]) for k in _AXIS_KEYS if g.get(k)]  # type: ignore[literal-required]


def _finite(*vs: object) -> bool:
    return all(isinstance(v, (int, float)) and math.isfinite(v) for v in vs)


def strict_problems(graphs: list[GraphGeometry]) -> list[str]:
    """What breaks the strict invariants: a plot box with no area, an axis
    of the wrong direction, a scale with a coefficient that is not a
    finite number, a broken scale whose cuts are out of order or outside
    the plot.  An empty list when all hold."""
    out: list[str] = []
    for n, g in enumerate(graphs, 1):
        x0, y0, x1, y1 = g["rect"]
        if not (_finite(x0, y0, x1, y1) and x1 > x0 and y1 > y0):
            out.append(f"graph {n}: plot box {g['rect']} has no area")
        for k, a in _axes(g):
            if a["orient"] != k[0]:
                out.append(f"graph {n}: its {k} axis runs along {a['orient']}")
            m = a.get("map")
            if m is None:
                continue
            # (an axis left unread has no scale, fitted to no label: graphs.unread)
            if m.get("n") != 0 and not _finite(m.get("a", 0.0), m.get("b", 0.0)):
                out.append(f"graph {n}: its {k} scale is not finite")
            if m["kind"] == "piecewise":
                lo, hi = (x0, x1) if k[0] == "x" else (y0, y1)
                cuts = [c for c, _a, _b in m["pieces"]]
                coeffs = [v for _c, pa, pb in m["pieces"] for v in (pa, pb)]
                if not cuts or not _finite(*coeffs, *cuts) or not all(lo < c < hi for c in cuts) or cuts != sorted(cuts):
                    out.append(f"graph {n}: its {k} scale's cuts {cuts} are not in order inside {lo:.1f} to {hi:.1f}")
    return out


def soft_problems(graphs: list[GraphGeometry]) -> dict[int, list[str]]:
    """What a well-read page shows and this one does not, by graph (its
    index in `graphs`): a tick label read by axes of two graphs (neither
    lending a shared scale), two plots largely over each other (neither
    an inset in the other, neither a panel grid's cell: graphs.figures), an
    axis reaching far past its plot."""
    out: dict[int, list[str]] = {}
    figures = page_figures(graphs)
    cells = grouped(figures, "panel_grid")
    insets = {(f["members"][0], f["host"]) for f in figures if f["kind"] == "inset"}
    # a label is one axis's, or one scale's lent to others
    owner: dict[int, tuple[int, str, int]] = {}
    for i, g in enumerate(graphs):
        for k, a in _axes(g):
            if a.get("shared"):
                continue
            for _tv, tx in a.get("labels") or ():
                prev = owner.get(id(tx))
                if prev is None:
                    owner[id(tx)] = (i, k, id(a))
                elif prev[0] != i and prev[2] != id(a):
                    text = (tx.text if tx.text is not None else "?")[:20]
                    out.setdefault(i, []).append(f"{k} label {text!r} also read by graph {prev[0] + 1}'s {prev[1]}")
    for i, g in enumerate(graphs):
        r = g["rect"]
        for j in range(i):
            h = graphs[j]
            q = h["rect"]
            if i in cells or j in cells or (i, j) in insets or (j, i) in insets or encloses(q, r, 0.0) or encloses(r, q, 0.0):
                continue
            small = min(box_area(r), box_area(q))
            if small > 0 and overlap_area(r, q) > _OVERLAP_FRAC * small:
                out.setdefault(i, []).append(f"plot over graph {j + 1}'s")
        for k, a in _axes(g):
            if a.get("shared") or i in cells:
                continue
            lo, hi = (r[0], r[2]) if k[0] == "x" else (r[1], r[3])
            past = max(lo - a["lo"], a["hi"] - hi, 0.0)
            if past > max(_REACH_FRAC * (hi - lo), _REACH_PT):
                out.setdefault(i, []).append(f"{k} axis {past:.0f} pt past the plot")
    return out


def record_soft_problems(graphs: list[GraphGeometry]) -> None:
    """Put each graph's soft problems on it ("checks")."""
    for i, notes in soft_problems(graphs).items():
        graphs[i]["checks"] = graphs[i].get("checks", []) + notes
