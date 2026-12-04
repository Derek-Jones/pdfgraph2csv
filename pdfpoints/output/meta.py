"""Records of the -meta file: one per graph."""

from __future__ import annotations

from typing import Literal, TYPE_CHECKING

from ..scales import map_number
from ..model import Axis, Graph
from ..graphs.lookup import facet_grid

if TYPE_CHECKING:
    from .rows import Row


def graph_meta(pno: int, graphs: list[Graph], rows: list[Row]) -> list[dict]:
    """One record per graph for the --meta file: page and graph number,
    title, figure number and caption, the number of data points reported,
    and the values at the lowest and highest labelled tick of each axis."""
    counts = {}
    for r in rows:
        counts[r["graph"]] = counts.get(r["graph"], 0) + 1
    out = []
    seen = {}
    for g in graphs:
        grid = facet_grid(g)
        if grid is not None and g["no"] != "" and (grid, g["no"]) in seen:
            # (the cells of a facet grid are one graph: the lowest and
            # highest ticks over its cells)
            m = seen[(grid, g["no"])]
            for k in ("x", "y"):
                lo, hi = tick_range(g[k])
                if isinstance(lo, (int, float)) and isinstance(m[k + "_tick_min"], (int, float)):
                    m[k + "_tick_min"] = min(m[k + "_tick_min"], lo)
                    m[k + "_tick_max"] = max(m[k + "_tick_max"], hi)
            continue
        m = {"page": pno, "graph": g["no"], "title": g["title"],
             "figure": g.get("figure", ""), "caption": g.get("caption", ""),
             "tool": g.get("tool", ""), "tool_guess": g.get("tool_guess", ""),
             "points": counts.get(g["no"], 0)}
        for ax in ("x", "y"):
            m[ax + "_tick_min"], m[ax + "_tick_max"] = tick_range(g[ax])
        k2: Literal["x2", "y2"] | None = "y2" if "y2" in g else "x2" if "x2" in g else None
        m["axis2"] = ("%s %s" % (k2[0], g["twin"]["sides"][1])) if k2 and g.get("twin") else ""
        m["axis2_tick_min"], m["axis2_tick_max"] = tick_range(g[k2]) if k2 else ("", "")
        if "third" in g:
            # a ternary chart: its left side's scale, the z_coord column
            m["axis2"] = "z left"
            m["axis2_tick_min"], m["axis2_tick_max"] = tick_range(g["third"])
        # heat maps: what the tiles' value column holds (the colour bar's title)
        m["value_name"] = g.get("value_name", "")
        out.append(m)
        if grid is not None:
            seen[(grid, g["no"])] = m
    return out


_TICK_AGREE = 0.02  # a labelled tick agrees with its value within 2% of the range


def tick_range(axis: Axis) -> tuple:
    """The values of an axis's lowest and highest labelled ticks (for a
    category axis the first and last category along it), with the axis
    multiplier (e.g. x10^-9) applied.  ("", "") if unknown."""
    m = axis.get("map")
    if not m:
        return "", ""
    if m["kind"] == "nominal":
        pos = sorted(m["ticks"], key=lambda tv: tv[0])
        return (pos[0][1], pos[-1][1]) if pos else ("", "")
    scale = 10.0 ** axis.get("multiplier", 0)
    ticks = [(c, v) for c, v in axis.get("ticks", ())
             if isinstance(v, (int, float)) and not isinstance(v, bool)]
    if not ticks:
        return "", ""
    vals = [v * scale for _, v in ticks]
    if m.get("n", len(ticks)) < len(ticks):
        # the fit set a misread label aside (e.g. "0.5" for -0.5): such a
        # tick's value comes from the mapping, rounded to the decimals of
        # the labels that fit
        mapped = [map_number(m, c) for c, _ in ticks]
        rng = m.get("range") or 1.0
        good = [abs(mv - v * scale) <= _TICK_AGREE * abs(rng) * scale for mv, v in zip(mapped, (v for _, v in ticks))]
        places = max((len(repr(float(v)).split(".")[1].rstrip("0")) for (c, v), ok in zip(ticks, good)
                      if ok and "e" not in repr(float(v))), default=6)
        vals = [v if ok else round(mv, min(places, 10))
                for v, mv, ok in zip(vals, mapped, good)]
    return min(vals), max(vals)
