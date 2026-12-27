"""Checks of each graph once its points are mapped: what a well-read graph
shows and a misread one may not.

* its points inside its plot (a few outside are normal: markers on the
  frame, points past a clipped axis; many are not; points drawn outside
  their own clipping box, out of view, are not counted - MSR23_Anisha-003's
  outliers above the y limit);
* its labels on its scale (the largest residual of the fitted scale small
  beside the labels' range);
* no number labels left unpaired along a scale axis, outside the plot.

Each finding is put on the graph ("checks") and written in the record of
why each graph exists (stages.report.why_lines); none changes the points.
"""

from __future__ import annotations

import math

from ..graphs.figures import grouped, page_figures
from ..model import Box, GraphOut, Point, Symbol, Text, pieces_of
from ..output.row_record import Row
from ..output.rows import printed_cell_misfits
from ..parse import parse_number
from ..scales import map_number, prefix_stepped

_KEYS = ("x", "y")
_OUT_MARGIN_FRAC = 0.05   # a point outside its plot: past 5% of its width or height
_OUT_MARGIN_PT = 3.0      # (and past 3 pt)
_OUT_FRAC = 0.1           # many outside: over a tenth of its points
_OUT_MIN = 3              # (three or more)
_HIDDEN_PT = 0.5          # a point out of view: past its clipping box by over 0.5 pt (MSR23_Anisha-003)
_FIT_FRAC = 0.02          # labels off their scale: the largest residual over 2% of their range
_FIT_LABELS = 3           # (fitted to three labels or more)
_UNPAIRED_EMS = 2.0       # an unpaired number label: within 2 sizes of the axis line, outside the plot
_UNPAIRED_MIN = 2         # two or more
_WARN_OUT_FRAC = 0.5      # warned of: over half the points outside the plot
_WARN_FIT_FRAC = 0.1      # or labels off their scale by over 10% of their range


def hidden_points(symbols: list[Symbol]) -> set[Point]:
    """The positions (rounded to 0.01 pt) of the symbols drawn outside
    their own clipping box: out of view, reported but no sign of a misread
    plot (MSR23_Anisha-003: R's outlier circles above the y limit)."""
    out: set[Point] = set()
    for s in symbols:
        c = s.clip
        if c is None:
            continue
        x, y = s.cx, s.cy
        if x < c[0] - _HIDDEN_PT or x > c[2] + _HIDDEN_PT or y < c[1] - _HIDDEN_PT or y > c[3] + _HIDDEN_PT:
            out.add((round(x, 2), round(y, 2)))
    return out


def _outside(rects: list[Box], rows: list[Row], hidden: set[Point]) -> tuple[str, bool] | None:
    """'N of M points outside the plot' when many are outside every plot
    box of the graph (a facet grid's cells are one graph's); points out of
    view (`hidden`: hidden_points) are left out."""
    boxes = []
    for x0, y0, x1, y1 in rects:
        mx = max(_OUT_MARGIN_FRAC * (x1 - x0), _OUT_MARGIN_PT)
        my = max(_OUT_MARGIN_FRAC * (y1 - y0), _OUT_MARGIN_PT)
        boxes.append((x0 - mx, y0 - my, x1 + mx, y1 + my))
    pts = [(r.pdf_x, r.pdf_y) for r in rows if not r.legend_key
           and (round(r.pdf_x, 2), round(r.pdf_y, 2)) not in hidden]
    out = sum(1 for x, y in pts if not any(b[0] <= x <= b[2] and b[1] <= y <= b[3] for b in boxes))
    if out >= _OUT_MIN and out > _OUT_FRAC * len(pts):
        return f"{out} of {len(pts)} points outside the plot", out > _WARN_OUT_FRAC * len(pts)
    return None


def _fit(g: GraphOut) -> list[tuple[str, bool]]:
    """'x labels off their scale by 3%' for each scale its labels stray
    from: the largest gap between a label's value and the scale's value at
    its tick, beside the labels' range (log scales: in decades).  Scales
    with a written multiplier or offset are left out (their labels are not
    their values).  Labels whose unit's SI prefix steps up are compared
    in the unit of the lowest (as the scale was fitted)."""
    out = []
    for k in _KEYS:
        a = g["x"] if k == "x" else g["y"]
        m = a["map"]
        if m["kind"] not in ("linear", "log", "piecewise") or a.get("multiplier") or a.get("offset"):
            continue
        log = m["kind"] == "log"
        pairs = [(c, float(v)) for (c, v), _tx in a["labels"]
                 if isinstance(v, (int, float)) and not isinstance(v, bool) and (v > 0 or not log)]
        if len(pairs) < _FIT_LABELS:
            continue
        if m.get("prefix_steps"):
            pairs = prefix_stepped(pairs)  # 1, 2, 5 GHz after 500 MHz (horowitz2014-004)
        def f(v: float, log: bool = log) -> float:
            return math.log10(v) if log else v
        vals = [f(v) for _c, v in pairs]
        span = max(vals) - min(vals)
        if span <= 0:
            # (one rounded number at every tick: scales.rounded_repeats)
            out.append((f"{k} labels all read {pairs[0][1]:g}: its values are good to their rounding only", True))
            continue
        worst = 0.0
        for c, v in pairs:
            got = map_number(m, c)
            if log and got <= 0:
                continue
            worst = max(worst, abs(f(got) - f(v)))
        if worst > _FIT_FRAC * span:
            out.append((f"{k} labels off their scale by {100 * worst / span:.0f}%", worst > _WARN_FIT_FRAC * span))
    return out


def _unpaired(g: GraphOut, texts: list[Text], used: set[int], cell: bool) -> list[str]:
    """'x: 2 number labels unpaired' for numbers along a scale axis,
    outside the plot, that no axis took."""
    out = []
    x0, y0, x1, y1 = g["rect"]
    for k in _KEYS:
        a = g["x"] if k == "x" else g["y"]
        m = a["map"]
        if m["kind"] == "nominal" or a.get("shared") or cell:
            continue
        n = 0
        for t in texts:
            if id(t) in used or parse_number(t.text) is None:
                continue
            b, reach = t.bbox, _UNPAIRED_EMS * t.size
            if k == "x":
                below = a["pos"] - reach <= b[3] <= a["pos"] and b[3] <= y0 + 0.5
                above = a["pos"] <= b[1] <= a["pos"] + reach and b[1] >= y1 - 0.5
                along = a["lo"] <= (b[0] + b[2]) / 2 <= a["hi"]
                hit = along and (below if a["pos"] <= (y0 + y1) / 2 else above)
            else:
                left = a["pos"] - reach <= b[2] <= a["pos"] and b[2] <= x0 + 0.5
                right = a["pos"] <= b[0] <= a["pos"] + reach and b[0] >= x1 - 0.5
                along = a["lo"] <= (b[1] + b[3]) / 2 <= a["hi"]
                hit = along and (left if a["pos"] <= (x0 + x1) / 2 else right)
            n += hit
        if n >= _UNPAIRED_MIN:
            out.append(f"{k}: {n} number labels unpaired")
    return out


_LONE_NAME_TICKS = 3   # a category axis of one name over 3 ticks or more: its other names unread (pdf-stress bundle of 2026-12-17, seed 14)


def _lone_name(g: GraphOut) -> list[str]:
    """'x: 1 name over 6 ticks' for a category axis that names one of its
    several ticks: the others' names unread, or a title taken for the
    one category."""
    out = []
    for k in _KEYS:
        a = g["x"] if k == "x" else g["y"]
        m = a["map"]
        n = len(a["tick_pos"])
        # (a facet panel's shared axis names its own categories: phd-thesis-055)
        if m["kind"] == "nominal" and len(m.get("ticks") or ()) == 1 and n >= _LONE_NAME_TICKS \
                and not a.get("shared"):
            out.append(f"{k}: 1 name over {n} ticks")
    return out


_BAR_PLOT_FRAC = 0.9   # a bar nine tenths of its plot's width: a panel, band or legend box read as a bar (suggestions of 2026-12-17, from the seed 2-14 bundles' bar misreadings)


def _plot_bars(g: GraphOut, rows: list[Row]) -> list[str]:
    """'bars: 1 bar as wide as the plot' when an upright bar spans nine
    tenths of the plot's width or more: a shaded panel, band or a box
    behind the bars taken for one."""
    width = g["rect"][2] - g["rect"][0]
    if g["x"].get("shared"):
        return []                   # (facet panels of one category each: phd-thesis-055)
    n = sum(1 for r in rows if r.symbol == "bar" and not r.legend_key
            and width > 0 and r.symbol_size >= _BAR_PLOT_FRAC * width)
    return [f"bars: {n} bar{'s' if n > 1 else ''} as wide as the plot"] if n else []


def check_mapped_graphs(pno: int, graphs: list[GraphOut], rows: list[Row], texts: list[Text], turned: bool,
                        hidden: set[Point]) -> list[str]:
    """Put on each numbered graph what its mapped points and its labels
    say of how well it was read ("checks"); return warnings of the worst
    (over half its points outside its plot, labels off their scale by over
    a tenth of their range).  A page read turned is checked for its labels
    only (its points' page positions are the turned page's)."""
    warnings: list[str] = []
    by_graph: dict[int, list[Row]] = {}
    for r in rows:
        by_graph.setdefault(r.graph, []).append(r)
    used = {id(t) for g in graphs for a in (g["x"], g["y"], g.get("x2"), g.get("y2"), g.get("y3")) if a
            for _tv, tx in a["labels"] for t in (tx, *pieces_of(tx))}
    rects: dict[int, list[Box]] = {}
    for g in graphs:
        # (the plot's drawn area where it reaches past the rect - graphs.plotboxes)
        rects.setdefault(g["no"], []).append(g.get("plot_reach") or g["rect"])
    told: set[int] = set()
    told_cells: set[int] = set()
    cells = grouped(page_figures(list(graphs)), "panel_grid")
    for i, g in enumerate(graphs):
        if not g.get("no") or g.get("radial") or "timeline" in g:
            continue
        found: list[tuple[str, bool]] = []
        if not turned and not g.get("rot") and g["no"] not in told:
            told.add(g["no"])
            o = _outside(rects[g["no"]], by_graph.get(g["no"], []), hidden)
            if o:
                found.append(o)
        found += _fit(g)
        found += [(n, False) for n in _unpaired(g, texts, used, i in cells)]
        found += [(n, False) for n in _lone_name(g)]
        found += [(n, False) for n in _plot_bars(g, by_graph.get(g["no"], []))]
        if found:
            g["checks"] = g.get("checks", []) + [n for n, _bad in found]
            warnings += [f"page {pno} graph {g['no']}: {n}: it may be misread" for n, bad in found if bad]
        if g["no"] not in told_cells:
            told_cells.add(g["no"])
            warnings += _cell_misfits(pno, g["no"], by_graph.get(g["no"], []))
    return warnings


_MISFITS_SHOWN = 3   # the cells named in a warning of printed values off their colours


def _short(v: object) -> object:
    """A coordinate for a message: six figures of a number, a name whole."""
    return f"{v:.6g}" if isinstance(v, float) else v


def _cell_misfits(pno: int, no: int, rows: list[Row]) -> list[str]:
    """A warning naming the heat-map cells whose printed value is not
    close to the value of their colour on the colour bar (the colour's
    value is written: output.rows.printed_cell_misfits)."""
    bad = printed_cell_misfits(rows)
    if not bad:
        return []
    cells = sum(1 for r in rows if r.symbol == "tile" and not r.legend_key)
    shown = "; ".join(f"{_short(r['x_coord'])}, {_short(r['y_coord'])}: {t} printed, {r['value']:g} by colour"
                      for r, t in bad[:_MISFITS_SHOWN])
    more = "" if len(bad) <= _MISFITS_SHOWN else f"; and {len(bad) - _MISFITS_SHOWN} more"
    return [(f"page {pno} graph {no}: {len(bad)} of {cells} cells' printed values differ from the values "
             f"their colours give on the colour bar ({shown}{more}); the colours' values are written")]
