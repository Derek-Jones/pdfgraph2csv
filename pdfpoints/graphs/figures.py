"""The composite structures a page's graphs form, as records of their own:

* a panel grid: the cells of one facet grid (graphs.facets), written as one
  graph;
* a broken axis: one graph whose scale runs in stretches (graphs.broken,
  scales.piecewise_axis), each stretch with its own scale;
* a twin scale: one graph with a second scale on its other side
  (graphs.twins);
* an inset: a graph whose plot lies within another's (or mostly within it,
  and much smaller).

The steps that find these mark the graphs they make (a facet cell, a
piecewise map, x2 or y2); `page_figures` reads the marks once into these
records, so that the checks (graphs.invariants, stages.validate) and the
record of why each graph exists (stages.report) ask one place what is part
of what, not each mark in its own way.
"""

from __future__ import annotations

from typing import Literal, TypedDict, Union

from ..model import Box, GraphGeometry

FigureKind = Literal["panel_grid", "broken_axis", "twin_scale", "inset"]


# A composite of graphs: its kind, its members (indices into the page's
# graph list, in page order) and what the kind adds.

class PanelGrid(TypedDict):
    """A facet grid, by its name."""
    kind: Literal["panel_grid"]
    members: list[int]
    grid: str


class BrokenAxis(TypedDict):
    """An axis ("x" or "y") in stretches, each one's page extent along it."""
    kind: Literal["broken_axis"]
    members: list[int]
    axis: str
    stretches: list[tuple[float, float]]


class TwinScale(TypedDict):
    """A second scale, "x2" or "y2"."""
    kind: Literal["twin_scale"]
    members: list[int]
    axis: str


class Inset(TypedDict):
    """A graph inside another, its host."""
    kind: Literal["inset"]
    members: list[int]
    host: int


Figure = Union[PanelGrid, BrokenAxis, TwinScale, Inset]


_INSET_IN_FRAC = 0.8      # an inset: 80% or more of its plot within its host's (horowitz2014-004's Vdd inset pokes 12 pt out)
_INSET_AREA_FRAC = 0.5    # and at most half its host's area


def _within(a: Box, b: Box) -> bool:
    """Is box a within box b, or mostly within it and much smaller (an
    inset poking out of its host's plot)?"""
    if b[0] <= a[0] and b[1] <= a[1] and a[2] <= b[2] and a[3] <= b[3] and a != b:
        return True
    area_a = (a[2] - a[0]) * (a[3] - a[1])
    area_b = (b[2] - b[0]) * (b[3] - b[1])
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    return (area_a > 0 and w > 0 and h > 0 and w * h >= _INSET_IN_FRAC * area_a
            and area_a <= _INSET_AREA_FRAC * area_b)


def page_figures(graphs: list[GraphGeometry]) -> list[Figure]:
    """The composites among a page's graphs (see the module's notes):
    panel grids first, in the order of their first cell, then each graph's
    broken axes and twin scales, then insets."""
    out: list[Figure] = []
    grids: dict[str, list[int]] = {}
    for i, g in enumerate(graphs):
        f = g.get("facet")
        if f:
            grids.setdefault(f["grid"], []).append(i)
    out += [{"kind": "panel_grid", "members": m, "grid": name} for name, m in grids.items()]
    for i, g in enumerate(graphs):
        for k in ("x", "y"):
            a = g["x"] if k == "x" else g["y"]
            m = a["map"]
            if m["kind"] == "piecewise":
                cuts = [c for c, _a, _b in m["pieces"]]
                ends = [a["lo"], *cuts, a["hi"]]
                out.append({"kind": "broken_axis", "members": [i], "axis": k,
                            "stretches": list(zip(ends, ends[1:]))})
        for k in ("x2", "y2"):
            if g.get(k):
                out.append({"kind": "twin_scale", "members": [i], "axis": k})
    in_grid = {i for f in out if f["kind"] == "panel_grid" for i in f["members"]}
    for i, g in enumerate(graphs):
        if i in in_grid:
            continue
        hosts = [j for j, h in enumerate(graphs) if j != i and j not in in_grid and _within(g["rect"], h["rect"])]
        if hosts:
            # (the smallest plot it lies in)
            host = min(hosts, key=lambda j: (graphs[j]["rect"][2] - graphs[j]["rect"][0]) *
                       (graphs[j]["rect"][3] - graphs[j]["rect"][1]))
            out.append({"kind": "inset", "members": [i], "host": host})
    return out


def grouped(figures: list[Figure], kind: FigureKind) -> set[int]:
    """The graphs (indices) that are members of a figure of one kind."""
    return {i for f in figures if f["kind"] == kind for i in f["members"]}


def describe(f: Figure) -> str:
    """A figure in a few words: "panel grid of 4", "y broken in 3
    stretches", "second y scale", "inset in graph 2" (graph numbers from 1)."""
    if f["kind"] == "panel_grid":
        return f"panel grid of {len(f['members'])}"
    if f["kind"] == "broken_axis":
        return f"{f['axis']} broken in {len(f['stretches'])} stretches"
    if f["kind"] == "twin_scale":
        return f"second {f['axis'][0]} scale"
    return f"inset in graph {f['host'] + 1}"
