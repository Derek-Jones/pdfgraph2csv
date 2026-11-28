"""Small multiples: panels framed (or drawn open) between a column's x axis
and a row's y axis; one plot found twice.
"""

from ..geometry import axis_aligned, merge_collinear, overlap_area, rect_area, straight_segments
from .lookup import order_graphs


def panel_graphs(s):
    """Panels of small multiples framed or drawn open (add_panel_graphs)."""
    s.graphs = add_panel_graphs(s.graphs, s.axes, s.paths, page=s.page)


def same_plot_graphs(s):
    """One plot found twice: the graph with more labels stays
    (drop_same_plot_graphs)."""
    s.graphs = drop_same_plot_graphs(s.graphs)


_SAME_PLOT = 0.85  # graphs overlapping by 85% are one plot


def drop_same_plot_graphs(graphs):
    """Two graphs whose plot boxes overlap by 85% or more of each are one
    plot found twice (ArianeWuerbach-Phd-219: a trace plot's own axis, and
    the scale of the plot at the foot of its column borrowed along the
    shared iteration axis): the one whose axes carry more labels stays (on
    a tie, the first)."""
    def labels(g):
        return sum(g[k]["map"].get("n", 0) for k in ("x", "y"))
    out = []
    for g in sorted(graphs, key=lambda g: -labels(g)):
        a = rect_area(g["rect"])
        if a > 0 and any(overlap_area(g["rect"], o["rect"]) >= _SAME_PLOT * max(a, rect_area(o["rect"]))
                         for o in out):
            continue
        out.append(g)
    keep = {id(g) for g in out}
    return [g for g in graphs if id(g) in keep]


_DARK_SUM = 1.5  # a dark line: channels sum under 1.5


def dark_frame_lines(paths):
    """Merged dark horizontal and vertical stroked lines (frames, borders)."""
    hs, vs = [], []
    for p in paths:
        if not p["stroke"] or sum(p["stroke_rgb"] or (0, 0, 0)) >= _DARK_SUM:
            continue
        for a, b in straight_segments(p):
            aa = axis_aligned(a, b)
            if aa:
                (hs if aa[0] == "h" else vs).append(aa[1:])
    return merge_collinear(hs), merge_collinear(vs)


_PANELS_MIN = 4        # a lattice has 4 panels or more
_PANEL_COVER_PT = 0.6  # a panel side covered by a line within 0.6 pt
_PANEL_OVERLAP = 0.5   # a panel over half covered by a graph is no new graph


def add_panel_graphs(graphs, axes, paths, *, page):
    """Small multiples (lattice / facet plots): only the outer panels carry
    labelled axes; every panel shares the x scale of its column and the y
    scale of its row.  Each framed rectangle spanned by a column's x axis
    and a row's y axis is a graph."""
    xs = [a for a in axes if a["orient"] == "x" and a["has_line"]]
    ys = [a for a in axes if a["orient"] == "y" and a["has_line"]]
    if len(xs) * len(ys) < _PANELS_MIN:
        return graphs
    hl, vl = dark_frame_lines(paths)

    def covered(lines, pos, lo, hi, tol=_PANEL_COVER_PT):
        """Is there a frame line at `pos` running at least from lo to hi?"""
        return any(abs(pp - pos) <= tol and l0 <= lo + tol and l1 >= hi - tol
                   for l0, l1, pp in lines)

    have = [g["rect"] for g in graphs]
    out = list(graphs)
    for xa in xs:
        for ya in ys:
            r = (xa["lo"], ya["lo"], xa["hi"], ya["hi"])
            if any(all(abs(u - v) < 1.0 for u, v in zip(r, h)) for h in have):
                continue                      # already a graph
            if r[2] - r[0] <= 0 or r[3] - r[1] <= 0:
                continue
            # a panel is a rectangle framed on all four sides by dark lines
            if (covered(hl, r[1], r[0], r[2]) and covered(hl, r[3], r[0], r[2]) and
                    covered(vl, r[0], r[1], r[3]) and covered(vl, r[2], r[1], r[3])) or \
                    (_open_panel(r, ya, hl, vl, page=page) and not any(
                        overlap_area(r, h) > _PANEL_OVERLAP * min(rect_area(r), rect_area(h)) for h in have)):
                out.append({"x": xa, "y": ya, "rect": r})
                have.append(r)
    return order_graphs(out) if len(out) > len(graphs) else graphs


def _open_panel(r, ya, hl, vl, *, page):
    """A panel of open axes in a lattice: a line along its foot and one up
    its left side (within 2 pt of the column's and row's ends), the left
    one ticked at two or more of the row's y ticks (an unlabelled tick row
    there, within 1 pt) - 2020.01.30.927558.full-012's upper right panel,
    its x scale that of the panel below, its y scale that of the panel to
    its left, both axes drawn again without labels.  (The caller refuses a
    rectangle over half covered by a graph: a twin-scale plot's right axis
    paired with its own x axis, PhysRevResearch.3.033169-009.)"""
    x0, y0, x1, y1 = r
    foot = any(abs(pp - y0) <= 2.0 and l0 <= x0 + 2.0 and l1 >= x1 - 2.0 for l0, l1, pp in hl)
    side = [pp for l0, l1, pp in vl if abs(pp - x0) <= 2.0 and l0 <= y0 + 2.0 and l1 >= y1 - 2.0]
    if not foot or not side:
        return False
    ticks = list(ya.get("tick_pos") or ())
    return any(b["orient"] == "y" and any(abs(b["pos"] - pp) <= 1.0 for pp in side) and
               sum(1 for t in b.get("tick_pos") or () if any(abs(t - u) <= 1.0 for u in ticks)) >= 2
               for b in page.bare_axes)
