"""The output of the charts without x and y axes: each chart's data lines,
wedges and parallel lines read into rows of values, named by their legend,
and each chart as a graph for the meta file.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from typing import Any

from ..colours import color_name
from ..geometry import path_bbox, vertices
from ..model import (
    RGB,
    Axis,
    Box,
    GraphGeometry,
    GraphOut,
    LinearMap,
    NameTicks,
    NominalMap,
    Path,
    Point,
    ScaleTicks,
    Symbol,
    Text,
    Ticks,
    axis_copy,
    new_axis,
    text_of,
)
from ..scales import map_number, value_digits
from .polar import _RING_ROUND
from .radial_common import Chart, distinct_corners

_EDGE_SLACK = 0.03     # inside it within 3%
_LINE_MIN_FRAC = 0.05   # a data line spans 5% of the radius or more
_OUTLINE_SIZE = 1.5     # a marker's outline at most 1.5 times its size
_ON_MARK_SHARE = 0.8    # a line joining markers: 80% of its corners on one
_ON_MARK_PT = 1.0       # (within 1 pt, or half the marker's size)
_SAMPLE_MAX_PT = 40     # a legend sample is under 40 pt long
_SAMPLE_TEXT_EMS = 1.5  # its text starts within 1.5 font sizes past it
_SAMPLE_LEVEL_EMS = 0.7  # level with it within 0.7 of a font size


def _data_lines(c: Chart, paths: list[Path], texts: Sequence[Text] = ()) -> list[tuple[Path, list[Point]]]:
    """The data lines and filled polygons inside a polar or radar chart:
    [(path, corners)], a polygon drawn both filled and as its outline
    once (the outline), its closing corner left out.  Paths within a
    text's box are its glyphs (labels drawn as outlines: the user's
    matplotlib-svg-rsvg-kinds page 6, its radius labels)."""
    marks = {s["idx"] for s in c.symbols}
    boxes = [t["bbox"] for t in texts if t.get("outlined") and "bbox" in t]
    out: list[tuple[Path, list[Point]]] = []
    seen: dict[tuple[tuple[Point, ...], tuple[float, ...]], int] = {}
    for p in paths:
        if p.idx in c.grid or p.idx in marks or len(p.subpaths) != 1:
            continue
        sp = p.subpaths[0]
        pts = distinct_corners(vertices(sp))
        if len(pts) < 2 or not all(c.inside(x, y, _EDGE_SLACK) for x, y in pts):
            continue
        b = path_bbox(p)
        if math.hypot(b[2] - b[0], b[3] - b[1]) < _LINE_MIN_FRAC * c.big:
            continue
        if any(t[0] - 0.5 <= b[0] and b[2] <= t[2] + 0.5 and t[1] - 0.5 <= b[1] and b[3] <= t[3] + 0.5 for t in boxes):
            continue
        rgb = p.stroke_rgb if p.stroke else p.fill_rgb
        if rgb is None or (not p.stroke and all(v > 0.97 for v in rgb)):
            continue                       # (a white background)
        ds = [math.hypot(x - c.cx, y - c.cy) for x, y in pts]
        if len(pts) > 2 and max(ds) - min(ds) <= _RING_ROUND * max(ds):
            continue                       # (a ring of another kind)
        key = (tuple(sorted((round(x, 1), round(y, 1)) for x, y in pts)), tuple(round(v, 3) for v in rgb))
        if key in seen:
            k = seen[key]
            if p.stroke and not out[k][0].stroke:
                out[k] = (p, pts)          # (the outline kept)
            continue
        seen[key] = len(out)
        out.append((p, pts))
    if c.symbols:
        def on_mark(q: Point) -> bool:
            return any(math.dist(q, (s["cx"], s["cy"])) <= max(_ON_MARK_PT, 0.5 * s.get("size", 0.0))
                       for s in c.symbols)
        # (nor a marker's own outline, drawn apart from its fill: centred
        # on it, no bigger - pdftocairo's copies, the user's
        # pdftocairo-outlines matplotlib-pdf-kinds page 6)
        def outline(p: Path) -> bool:
            b = path_bbox(p)
            mx, my, d = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2, max(b[2] - b[0], b[3] - b[1])
            return any(math.dist((mx, my), (s["cx"], s["cy"])) <= max(_ON_MARK_PT, 0.25 * s.get("size", 0.0)) and
                       d <= _OUTLINE_SIZE * max(s.get("size", 0.0), _ON_MARK_PT) for s in c.symbols)
        out = [(p, pts) for p, pts in out
               if sum(1 for q in pts if on_mark(q)) < _ON_MARK_SHARE * len(pts) and not outline(p)]
    return out


_WEDGE_CENTRE_PT = 0.5   # a polar bar reaches the centre within 0.5 pt (or starts from an inner arc)
_WEDGE_ROUND = 0.02      # its outer arc round the centre within 2% of its radius
_WEDGE_MAX_DEG = 180.0   # and less than half a turn
_WEDGE_DEPTH = 0.2       # a bar from a bottom value: 20% of its outer radius deep or more


def _wedge_top(c: Chart, p: Path) -> Point | None:
    """The data point of a polar bar (a rose or wind-rose sector: matplotlib's
    bar() on polar axes): a filled sector whose corners lie at the centre
    (or on an inner arc round it, a bar from a bottom value, 20% of the
    outer radius deep or more: not a marker far out) and on an outer
    arc round it (within 2% of its radius), spanning less than half a turn.
    The point is the outer arc's middle - the bar's angle and its value - in
    place of the sector's corners; None if `p` is no such sector."""
    if not p.fill or len(p.subpaths) != 1:
        return None
    pts = vertices(p.subpaths[0])
    if len(pts) < 3:
        return None
    ds = [math.hypot(x - c.cx, y - c.cy) for x, y in pts]
    r_out = max(ds)
    if r_out <= _WEDGE_CENTRE_PT:
        return None
    outer = [(q, d) for q, d in zip(pts, ds) if d >= (1 - _WEDGE_ROUND) * r_out]
    rest = [d for d in ds if d < (1 - _WEDGE_ROUND) * r_out]
    if len(outer) < 2 or not rest:
        return None
    r_in = max(rest)
    if any(abs(d - r_in) > max(_WEDGE_CENTRE_PT, _WEDGE_ROUND * r_out) for d in rest):
        return None                        # (corners at more than two radii: no sector)
    if r_in > _WEDGE_CENTRE_PT and r_out - r_in < _WEDGE_DEPTH * r_out:
        return None                        # (a marker far out: no bar from the centre or a bottom)
    angs = [math.atan2(q[1] - c.cy, q[0] - c.cx) for q, _ in outer]
    ref = angs[0]
    rel = [(a - ref + math.pi) % (2 * math.pi) - math.pi for a in angs]
    lo, hi = min(rel), max(rel)
    if math.degrees(hi - lo) >= _WEDGE_MAX_DEG or hi - lo <= 1e-6:
        return None
    mid = ref + (lo + hi) / 2
    return (c.cx + r_out * math.cos(mid), c.cy + r_out * math.sin(mid))


def _parallel_lines(c: Chart, paths: list[Path]) -> list[tuple[Path, list[Point]]]:
    """The records of parallel coordinates: stroked lines with corners on
    two axes or more ([(path, its corners on the axes)]); a line along an
    axis, or a tick, stands on one."""
    out = []
    for p in paths:
        if not p.stroke or len(p.subpaths) != 1:
            continue
        pts = distinct_corners(vertices(p.subpaths[0]))
        on = [q for q in pts if c.axis_at(q[0]) is not None and c.inside(q[0], q[1])]
        if len({c.axis_at(q[0]) for q in on}) >= 2 and len(on) == len(pts):
            out.append((p, on))
    return out


def _legend_names(c: Chart, paths: list[Path], texts: list[Text], colours: Iterable[RGB]) -> dict[tuple[float, ...], str]:
    """Series names: for each colour, the text just right of a legend
    sample of that colour outside the chart (a level stroke or a small
    filled patch, under 40 pt), when one text is found."""
    names: dict[tuple[float, ...], str] = {}
    want = {tuple(round(v, 3) for v in rgb) for rgb in colours}
    x0, y0, x1, y1 = c.box
    found: dict[tuple[float, ...], set[str]] = {}
    for p in paths:
        b = path_bbox(p)
        if b[2] - b[0] > _SAMPLE_MAX_PT or b[3] - b[1] > _SAMPLE_MAX_PT / 2 or b[2] - b[0] <= 0:
            continue
        if x0 <= 0.5 * (b[0] + b[2]) <= x1 and y0 <= 0.5 * (b[1] + b[3]) <= y1 and c.kind != "ternary" and \
                c.inside(0.5 * (b[0] + b[2]), 0.5 * (b[1] + b[3])):
            continue
        rgb = p.stroke_rgb if p.stroke else p.fill_rgb
        if rgb is None:
            continue
        key = tuple(round(v, 3) for v in rgb)
        if key not in want:
            continue
        mid = 0.5 * (b[1] + b[3])
        for t in texts:
            s = t.get("size") or 1.0
            if 0 <= t["bbox"][0] - b[2] <= _SAMPLE_TEXT_EMS * s and abs(t["center"][1] - mid) <= _SAMPLE_LEVEL_EMS * s:
                found.setdefault(key, set()).add(text_of(t).strip())
    for key, got in found.items():
        if len(got) == 1:
            names[key] = got.pop()
    return names


def _digits(per_pt: float, v: float, res: float | None) -> int:
    """Significant digits for value v that changes by per_pt a page unit."""
    return value_digits(LinearMap(kind="linear", a=per_pt, b=0.0, n=0, resid=0.0, range=0.0), v, res)


def _numbers(ticks: Sequence[tuple[float, float]]) -> ScaleTicks:
    return ScaleTicks(ticks, [0.0] * len(ticks))


def _names(ticks: Sequence[tuple[float, str]]) -> NameTicks:
    return NameTicks(ticks, [0.0] * len(ticks))


def _axis(orient: str, box: Box, ticks: Ticks, m: LinearMap | NominalMap) -> Axis:
    """A stand-in axis record for the meta file: the chart's labels
    (numbers on a scale, the spokes' names around a radar chart)."""
    lo, hi = (box[0], box[2]) if orient == "x" else (box[1], box[3])
    return new_axis({"orient": orient, "pos": box[1] if orient == "x" else box[0], "lo": lo, "hi": hi,
                     "ticks": ticks, "map": m, "labels": [],
                     "made_by": "radial"})


def chart_graph(c: Chart) -> GraphGeometry:
    """The graph record of a chart (for numbering, titles and the meta
    file): its box, and stand-in axes holding its scales' labels - polar:
    the angles and the radii; radar: the categories and the radii;
    ternary: the bottom and right sides (the left one as `third`)."""
    g: GraphGeometry
    if c.kind == "parallel":
        ticks0: list[tuple[float, str]] = [(float(k), name) for k, (_, name, _) in enumerate(c.parallel)]
        nom0: NominalMap = {"kind": "nominal", "ticks": list(ticks0), "a": 0.0, "b": 0.0, "n": len(ticks0),
                            "resid": 0.0, "range": 1.0}
        first = c.parallel[0][2]
        g = {"rect": c.label_box, "x": _axis("x", c.box, _names(ticks0), nom0), "y": first}
    elif c.kind == "ternary":
        axes = []
        for f in c.sides:
            axes.append(_axis("x", c.box, _numbers([(u, v) for u, v in f["ticks"]]), f["map"]))
        g = {"rect": c.label_box, "x": axes[0], "y": axis_copy(axes[1], orient="y"),
             "third": axis_copy(axes[2], orient="y")}
    else:
        assert c.rmap is not None
        rad = _axis("y", c.box, _numbers([(r, v) for r, v in c.radial_ticks]), c.rmap)
        if c.kind == "polar":
            m = LinearMap(kind="linear", a=1.0, b=0.0, n=len(c.angle_ticks), resid=0.0,
                          range=max(c.angle_ticks) - min(c.angle_ticks))
            ang = _axis("x", c.box, _numbers([(v, v) for v in c.angle_ticks]), m)
        else:
            ticks: list[tuple[float, str]] = [(float(k), name) for k, (_, name) in enumerate(c.spokes)]
            nom: NominalMap = {"kind": "nominal", "ticks": list(ticks), "a": 0.0, "b": 0.0, "n": len(ticks),
                               "resid": 0.0, "range": 1.0}
            ang = _axis("x", c.box, _names(ticks), nom)
        g = {"rect": c.label_box, "x": ang, "y": rad}
    g["radial"] = c.kind
    g["made_by"] = f"radial ({c.kind})"
    return g


def radial_rows(pno: int, charts: list[Chart], graphs: list[GraphOut], paths: list[Path], texts: list[Text]) -> list[dict[str, Any]]:
    """The rows of each chart (graphs[i] is charts[i]'s graph record, its
    number in "no"), as dicts of output.rows.Row's columns."""
    rows: list[dict[str, Any]] = []
    for c, g in zip(charts, graphs):
        points: list[tuple[str, Symbol | None, Point, RGB | None, float | None, int]] = []
        by_idx = {p.idx: p for p in paths} if c.kind == "polar" else {}
        for s in c.symbols:
            name = s["shape"] if s["shape"] in ("bar", "line", "tile") else \
                ("filled-" if s.get("filled") else "open-") + s["shape"]
            rgb = s.get("rgb") if s.get("rgb") is not None or not s.get("paint_rgb") else s.get("paint_rgb")
            # (a short polar bar is small enough to pass for a marker)
            sp = by_idx.get(s["idx"])
            top = _wedge_top(c, sp) if sp is not None else None
            if top is not None:
                points.append(("bar", None, top, rgb, sp.draw.res if sp is not None else None, s["idx"]))
                continue
            points.append((name, s, (s["cx"], s["cy"]), rgb, s.get("res"), s["idx"]))
        if c.kind == "parallel":
            for p, pts in _parallel_lines(c, paths):
                rgb = p.stroke_rgb
                for q in pts:
                    points.append(("line", None, q, rgb, p.draw.res, p.idx))
        elif c.kind != "ternary":
            for p, pts in _data_lines(c, paths, texts):
                rgb = p.stroke_rgb if p.stroke else p.fill_rgb
                top = _wedge_top(c, p) if c.kind == "polar" else None
                if top is not None:
                    points.append(("bar", None, top, rgb, p.draw.res, p.idx))
                    continue
                for q in pts:
                    points.append(("line", None, q, rgb, p.draw.res, p.idx))
        names = _legend_names(c, paths, texts, [rgb for *_, rgb, _r, _i in points if rgb is not None])
        out: list[tuple[tuple[float, int], dict[str, Any]]] = []
        for n, (name, sym, (x, y), rgb, res, _idx) in enumerate(points):
            cname, hexs = color_name(rgb)
            key = tuple(round(v, 3) for v in rgb) if rgb is not None else None
            row: dict[str, Any] = {"page": pno, "graph": g["no"], "symbol": name,
                         "series": names.get(key, "") if key is not None else "",
                         "color": cname, "color_hex": hexs, "rotation": 0,
                         "symbol_size": (sym.get("w", sym.get("size", 0.0)) + sym.get("h", sym.get("size", 0.0))) / 2
                         if sym is not None else 0.0,
                         "legend_key": 0, "pdf_x": x, "pdf_y": y}
            d = math.hypot(x - c.cx, y - c.cy)
            order: tuple[float, int]
            if c.kind == "parallel":
                k = c.axis_at(x)
                if k is None:
                    continue
                _ax, name, a = c.parallel[k]
                v = map_number(a["map"], y)
                row["x_coord"], row["x_digits"] = name, 6
                row["y_coord"] = v
                row["y_digits"] = _digits(a["map"]["a"] if a["map"]["kind"] == "linear" else 0.0, v, res)
                order = (k, n)
            elif c.kind == "ternary":
                vals = c.components(x, y)
                height = c.sides[0]["length"] * math.sqrt(3) / 2
                for col, v, f in zip(("x", "y", "z"), vals, c.sides):
                    row[col + "_coord"] = v
                    row[col + "_digits"] = _digits((f["top"] - f["v0"]) / height, v, res)
                order = (vals[0], n)
            else:
                assert c.rmap is not None
                rv = c.radius_value(x, y)
                row["y_coord"] = rv
                row["y_digits"] = _digits(c.rmap["a"], rv, res)
                if c.kind == "polar":
                    av = c.angle_value(x, y)
                    row["x_coord"] = av
                    row["x_digits"] = _digits(180 / math.pi / max(d, 1e-9), av, res)
                    order = (av, n)
                else:
                    k, cat = c.spoke_of(x, y)
                    row["x_coord"] = cat
                    row["x_digits"] = 6
                    order = (k, n)
            out.append((order, row))
        out.sort(key=lambda o: o[0])
        rows += [r for _, r in out]
    return rows
