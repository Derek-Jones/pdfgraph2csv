"""Lattices of panels, judged top down (the user's rule, 2026-12-16: a
lattice is known by more than how its strips are drawn - repeated or
shared tick values, panels of one plotting style in rows and columns,
names over or beside each panel).

Run once the titles are known (pipeline._graph_rows).  The graphs of a
page are put into blocks: panels whose plots line up in rows (tops and
feet level) and columns (sides level), close together, of one figure and
drawn in one style, plus the cells the graph search tagged as one grid of
light strips (facets.add_facet_graphs).  A block is one graph when

- something names its panels apart: strips over or beside them (light or
  outlined darker: facets.add_facet_graphs, facets.strip_named_panels),
  titles of their own over panels that read the first one's scale, a
  number for panels of one category axis that read the first one's
  scale, or descriptions under each of them (dpqv-049); and
- its panels share their scales as a facet grid's do: along each row the
  y scale (the same values at the same heights, or the same categories),
  along each column the x scale - the other axis of a panel may be a
  category axis of its own names (free category scales: phd-thesis-055,
  s10664-022-10192-9-024).

A lattice of described panels is one graph whatever its scales (the
user's dpqv-049: 36 density plots of their own scales).  Panels of a
block that is not one graph stay graphs of their own, each named by its
strips (2510.06844v1-028: every panel its own y scale, the user's 32
graphs).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Callable, Literal

from ..geometry import height, mid_x, mid_y, path_bbox, width
from ..model import Axis, FacetInfo, GraphText, Path, Text, text_of
from ..spatial import DisjointSets
from .facets import category_names
from .twin_axes import axis_title

if TYPE_CHECKING:
    from ..page import Page


_LEVEL_PT = 1.5          # panels of a row: tops and feet level within 1.5 pt; of a column, sides (2510.06844v1-047: 0.3)
_COLUMN_OVERLAP = 0.8    # panels of a column: one side level, overlapping by 0.8 of the narrower (Liyanage_PhD-075: 0.91)
_SHARED_GAP_FRAC = 0.5   # neighbours on one scale: under half a panel apart (2411.16433v1-050: 0.43; 2016syllogisms-indvl-diffs-003, three graphs: 0.54)
_OWN_GAP_FRAC = 1.25     # neighbours each with its own labels between them: under 1.25 panels apart (dpqv-049: 0.97 across, 0.95 down)
_SCALE_SAME = 0.01       # one scale: the values at the panel's edges within 1% of its span (FSE21-010: 0.000)
_STYLE_SAME = 0.5        # one plotting style: half the kinds of mark of the two panels in both (ICSE24_Extrapolation-007: heat maps no line panels)
_MARKS_MIN = 3           # a panel's style judged from 3 marks or more (an empty panel is any style: ICSE24_Extrapolation-007)
_INSIDE_PT = 1.0         # a mark of a panel: its box inside the plot within 1 pt (ICSE24_Extrapolation-007)
_OWN_AXIS_FRAC = 0.2     # an axis set off from its plot by under a fifth of the plot is its own (J3-009: 0.09)
_CORNER_LINES = 1.5      # a panel's corner name: its foot within 1.5 of its size over the plot (J3-009)
_CORNER_LEFT_FRAC = 0.35  # starting from 0.35 of the plot's width left of it, over its y labels (J3-009: 0.3)
_CORNER_SAME_PT = 1.5    # at one place on every panel of a block, within 1.5 pt (J3-009)
_OUTER_PT = 1.0          # an axis read from another panel: more than 1 pt beyond the panel's side (2401.16228v1-004; madsk-mysql-on-itanium-020's own 3 pt inside)
_DESCRIBED_CENTRE = 0.25  # a description centred on its panel within a quarter of its width (dpqv-049)
_DESCRIBED_MIN = 2       # described panels: two rows and two columns or more (dpqv-049)
_GAP_TITLE_EMS = 2.5     # a panel's title: its foot within 2.5 of its size over the plot (RAPL_in_Action_Experiences-022: 0.5)
_GAP_TITLE_CENTRE = 0.25  # centred on the panel within a quarter of its width (SciCompMATLAB-Octave-379)


def _marks(g: GraphText, paths_between: Callable[[float, float], list[Path]]) -> dict[str, int]:
    """A panel's plotting style: how many paths of each kind lie in its
    plot - filled or stroked, with curves or without (colours left out:
    the panels of a facet grid may differ only in colour, 2401.16228v1-004)."""
    x0, y0, x1, y1 = g["rect"]
    out: dict[str, int] = {}
    for p in paths_between(x0 - _INSIDE_PT, x1 + _INSIDE_PT):
        b = path_bbox(p)
        if b[0] < x0 - _INSIDE_PT or b[2] > x1 + _INSIDE_PT or b[1] < y0 - _INSIDE_PT or b[3] > y1 + _INSIDE_PT:
            continue
        k = ("F" if p.fill else "S") + ("c" if any(sg[0] == "c" for sp in p.subpaths for sg in sp.segs) else "")
        out[k] = out.get(k, 0) + 1
    return out


def _one_style(a: dict[str, int], b: dict[str, int]) -> bool:
    """Are two panels drawn in one style (kinds of mark shared, half of
    them or more)?  A panel of few marks matches any."""
    if sum(a.values()) < _MARKS_MIN or sum(b.values()) < _MARKS_MIN:
        return True
    ka, kb = set(a), set(b)
    return len(ka & kb) >= _STYLE_SAME * len(ka | kb)


def _values(a: Axis, lo: float, hi: float) -> tuple[float, float] | None:
    """The values at a numeric axis's positions lo and hi (None for a
    category axis or a scale with no linear map)."""
    m = a["map"]
    if m["kind"] not in ("linear", "log") or not m.get("a"):
        return None
    return m["a"] * lo + m["b"], m["a"] * hi + m["b"]


def _names(a: Axis) -> list[str]:
    """The names along a category axis, in order ([] for a numeric one)."""
    m = a["map"]
    return [str(n) for _, n in m["ticks"]] if m["kind"] == "nominal" else []


def _one_scale(g: GraphText, h: GraphText, k: Literal["x", "y"]) -> bool:
    """Do panels g and h read their k values on one scale: the same axis,
    the same category names in order, or the same values at the same
    places along their plots (repeated tick values, or a scale labelled
    on the outer panel only)?"""
    a, b = g[k], h[k]
    if a is b:
        return True
    if a["map"]["kind"] == "nominal" or b["map"]["kind"] == "nominal":
        na, nb = _names(a), _names(b)
        return bool(na) and na == nb
    if a["map"]["kind"] != b["map"]["kind"]:
        return False
    j = 0 if k == "x" else 1
    va = _values(a, g["rect"][j], g["rect"][j + 2])
    vb = _values(b, h["rect"][j], h["rect"][j + 2])
    if va is None or vb is None:
        return False
    span = abs(va[1] - va[0]) or 1.0
    return abs(va[0] - vb[0]) <= _SCALE_SAME * span and abs(va[1] - vb[1]) <= _SCALE_SAME * span


def _outer_scale(g: GraphText, k: Literal["x", "y"]) -> bool:
    """Does panel g read its k values from a scale labelled elsewhere -
    an axis beyond its own side (left of it, below it), an axis marked
    shared, or one with no labels of its own?  (An axis a little inside
    the plot is its own: madsk-mysql-on-itanium-020's y axes 3 pt in.)"""
    a = g[k]
    side = g["rect"][0] if k == "y" else g["rect"][1]
    span = width(g["rect"]) if k == "y" else height(g["rect"])
    # (an axis set off from its own plot is its own: J3-009's y axes 8 pt
    # left of their plots, a twelfth of a panel)
    return bool(a.get("shared")) or not a.get("labels") or a["pos"] < side - max(_OUTER_PT, _OWN_AXIS_FRAC * span)


def _description(g: GraphText, texts: list[Text], k: Literal["x", "y"]) -> str:
    """The words set beside graph g's x (k "x") or y axis beyond its labels,
    centred on the panel (within a quarter of its side): its description;
    "" if none."""
    a = g[k]
    r = g["rect"]
    words = [t for t in axis_title(a, texts, -1 if (a["pos"] <= mid_y(r) if k == "x" else a["pos"] <= mid_x(r)) else 1)
             if text_of(t).strip()]
    if not words:
        return ""
    j = 0 if k == "x" else 1
    lo = min(t["bbox"][j] for t in words)
    hi = max(t["bbox"][j + 2] for t in words)
    span = (r[2] - r[0]) if k == "x" else (r[3] - r[1])
    if abs(0.5 * (lo + hi) - 0.5 * (r[j] + r[j + 2])) > _DESCRIBED_CENTRE * span or hi - lo > 1.5 * span:
        return ""
    return " ".join(text_of(t).strip() for t in words)


def _neighbours(graphs: list[GraphText]) -> list[tuple[str, GraphText, GraphText]]:
    """Pairs of panels next to each other: ("row", left, right) - tops and
    feet level, nothing between them - and ("column", upper, lower) - sides
    level.  The gap: under half a panel where the second reads the first
    one's scale, under 1.25 panels where each has labels of its own."""
    out: list[tuple[str, GraphText, GraphText]] = []
    for a in graphs:
        ra = a["rect"]
        right = [b for b in graphs if b is not a and abs(b["rect"][1] - ra[1]) <= _LEVEL_PT and
                 abs(b["rect"][3] - ra[3]) <= _LEVEL_PT and b["rect"][0] >= ra[2] - _LEVEL_PT]
        if right:
            b = min(right, key=lambda b: b["rect"][0])
            gap = b["rect"][0] - ra[2]
            reach = (_SHARED_GAP_FRAC if _outer_scale(b, "y") else _OWN_GAP_FRAC) * min(width(ra), width(b["rect"]))
            if gap <= reach:
                out.append(("row", a, b))
        # (one side level and overlapping mostly: panels of a column whose
        # y labels differ in width start apart - Liyanage_PhD-075's bottom
        # row 5 pt left of the rows above)
        below = [b for b in graphs if b is not a and
                 (abs(b["rect"][0] - ra[0]) <= _LEVEL_PT or abs(b["rect"][2] - ra[2]) <= _LEVEL_PT) and
                 min(b["rect"][2], ra[2]) - max(b["rect"][0], ra[0]) >= _COLUMN_OVERLAP *
                 min(width(b["rect"]), width(ra)) and b["rect"][3] <= ra[1] + _LEVEL_PT]
        if below:
            b = max(below, key=lambda b: b["rect"][3])
            gap = ra[1] - b["rect"][3]
            reach = (_SHARED_GAP_FRAC if _outer_scale(a, "x") else _OWN_GAP_FRAC) * min(height(ra), height(b["rect"]))
            if gap <= reach:
                out.append(("column", a, b))
    return out


_STACK_GAP_HEIGHT = 0.3  # (or, with no row gap inside, 0.3 of a panel's height: FSE20.EmpiricalLaw-004, 0.27)
_STACK_GAP_FRAC = 1.5   # grids stacked as one: the gap between them at most 1.5 times a row gap within (FSE20.EmpiricalLaw-004: 1.0; FSE21-010: legend between)


def _numbered(g: GraphText) -> bool:
    """Are both of a panel's axes number scales (not categories)?"""
    return g["x"]["map"]["kind"] != "nominal" and g["y"]["map"]["kind"] != "nominal"


def _stacked_grids(d: str, a: GraphText, b: GraphText, panels: list[GraphText]) -> bool:
    """Are panels a over b, of two light-strip grids the graph search
    found, a column of one grid stacked on the other's: their sides level,
    the gap between them no wider than 1.5 times the gap between rows
    inside a grid (FSE20.EmpiricalLaw-004's 12 ggplot panels found as
    grids of 3, 6 and 3) - not two figures one over the other, their
    legend and x labels between them (FSE21-010), nor grids side by side
    (Strategies of Deception UnderLies-016)?"""
    ra, rb = a["rect"], b["rect"]
    if d != "column" or abs(ra[0] - rb[0]) > _LEVEL_PT or abs(ra[2] - rb[2]) > _LEVEL_PT:
        return False
    gap = ra[1] - rb[3]
    inner = []
    for g in panels:
        if _searched_grid(g) not in (_searched_grid(a), _searched_grid(b)):
            continue
        for h in panels:
            if h is not g and _searched_grid(h) == _searched_grid(g) and abs(h["rect"][0] - g["rect"][0]) <= _LEVEL_PT \
                    and h["rect"][3] < g["rect"][1]:
                inner.append(g["rect"][1] - h["rect"][3])
    if inner:
        return gap <= _STACK_GAP_FRAC * min(inner)
    # (grids of one row each: the gap within 0.3 of a panel's height -
    # FSE20.EmpiricalLaw-004's right block, 12.5 pt under 47 pt panels)
    return gap <= _STACK_GAP_HEIGHT * min(ra[3] - ra[1], rb[3] - rb[1])


def _strips(g: GraphText) -> tuple[str, str] | None:
    """The names of a panel's strips (column, row), from a light-strip
    grid of the graph search or the strips found later; None if none."""
    f = g.get("facet")
    if f is not None and ("x_names" in f or "y_names" in f):
        return ",".join(f.get("x_names", [])), ",".join(f.get("y_names", []))
    sn = g.get("strip_names")
    if sn and (sn.get("x") or sn.get("y")):
        return sn.get("x") or "", sn.get("y") or ""
    return None


def _searched_grid(g: GraphText) -> str | None:
    """The light-strip grid the graph search put a panel in (None if none)."""
    f = g.get("facet")
    return f["grid"] if f is not None and "x_names" in f else None


Pair = tuple[str, GraphText, GraphText]


def _shared(pairs: list[Pair]) -> bool:
    """Do the panels share their scales as a facet grid's do: along each
    row the y scale, along each column the x scale?  (The other axis of a
    panel may differ: free x scales by column, FSE21-010; category axes of
    their own names, phd-thesis-055.)"""
    return all(_one_scale(a, b, "y" if d == "row" else "x") for d, a, b in pairs)


def _corner_names(block: list[GraphText], texts: list[Text]) -> dict[int, str] | None:
    """The names set over the left part of every panel's plot, just above
    it (the line nearest the plot's top, its foot within 1.5 of its size),
    each at one place relative to its panel (within 1.5 pt), all different:
    {id(panel): name}, or None."""
    out: dict[int, str] = {}
    places: list[tuple[float, float]] = []
    for g in block:
        x0, _y0, x1, y1 = g["rect"]
        over = [t for t in texts if (t.get("text") or "").strip() and not t.get("rotated") and
                0 <= t["bbox"][1] - y1 <= _CORNER_LINES * (t.get("size") or 1.0) and
                x0 - _CORNER_LEFT_FRAC * (x1 - x0) <= t["bbox"][0] <= x0 + 0.25 * (x1 - x0)]
        if not over:
            return None
        foot = min(t["bbox"][1] for t in over)
        line = sorted((t for t in texts if (t.get("text") or "").strip() and abs(t["bbox"][1] - foot) <= 1.0 and
                       x0 - _CORNER_LEFT_FRAC * (x1 - x0) <= t["bbox"][0] <= x1), key=lambda t: t["bbox"][0])
        out[id(g)] = " ".join(text_of(t).strip() for t in line)
        places.append((line[0]["bbox"][0] - x0, foot - y1))
    if len(set(out.values())) < len(out) or any(abs(p[0] - places[0][0]) > _CORNER_SAME_PT or
                                                 abs(p[1] - places[0][1]) > _CORNER_SAME_PT for p in places):
        return None
    return out


def _gap_titles(block: list[GraphText], texts: list[Text]) -> dict[int, str] | None:
    """The titles of a block's panels read top down: over each plot the
    line of words nearest its top (its foot within 2.5 of its size, no
    number alone), centred on the panel within a quarter of its width -
    in the gap under the panel above, below that panel's description.
    All present and all different, and none the description the panels
    share under their x axes (the user: "once the common description is
    ignored" - RAPL_in_Action_Experiences-022's "RAPL update #" under
    every panel, (a) t2.xlarge ... (d) c4.xlarge over them;
    SciCompMATLAB-Octave-379's "x"; dm-book-466's iteration 1 ... 6,
    the lower row's titles read as no title): {id(panel): title}, or
    None."""
    # (the description shared: one repeated under panels - not the titles
    # of the row below, read as the descriptions of the row above them,
    # each different: EAST_2017_paper_4-006's "The 1st month" ...)
    # (a grid: two rows and two columns or more - a row alone, judged apart
    # from its block, is not one: 2612.13254v1-029's bottom row)
    if len(set(_ranks([g["rect"][0] for g in block], 1))) < _DESCRIBED_MIN or \
            len(set(_ranks([g["rect"][1] for g in block], 1))) < _DESCRIBED_MIN:
        return None
    descs = [_description(g, texts, "x") for g in block]
    out: dict[int, str] = {}
    for g in block:
        x0, _y0, x1, y1 = g["rect"]
        w, cx = x1 - x0, 0.5 * (x0 + x1)
        over = [t for t in texts if text_of(t).strip() and not t.get("rotated") and t.get("value") is None and
                -0.5 <= t["bbox"][1] - y1 <= _GAP_TITLE_EMS * (t.get("size") or 1.0) and
                x0 - _GAP_TITLE_CENTRE * w <= mid_x(t["bbox"]) <= x1 + _GAP_TITLE_CENTRE * w]
        if not over:
            return None
        # (the line by its largest words: a subscript stands lower -
        # SciCompMATLAB-Octave-379's "phi_k")
        foot = min(t["bbox"][1] for t in over)
        main = max((t for t in over if t["bbox"][1] - foot <= (t.get("size") or 1.0)),
                   key=lambda t: t.get("size") or 1.0)
        mb = main["bbox"]
        line = sorted((t for t in texts if text_of(t).strip() and not t.get("rotated") and
                       min(t["bbox"][3], mb[3]) - max(t["bbox"][1], mb[1]) >=
                       0.5 * min(t["bbox"][3] - t["bbox"][1], mb[3] - mb[1]) and
                       x0 - _GAP_TITLE_CENTRE * w <= t["bbox"][0] and t["bbox"][2] <= x1 + _GAP_TITLE_CENTRE * w),
                      key=lambda t: t["bbox"][0])
        if not line or abs(0.5 * (line[0]["bbox"][0] + line[-1]["bbox"][2]) - cx) > _GAP_TITLE_CENTRE * w:
            return None
        out[id(g)] = " ".join(text_of(t).strip() for t in line)
    # (and one description under every panel's x axis, the same: titled
    # panels with descriptions of their own, or under the bottom row only,
    # stay apart - 16016-065's Stata panels A. to D., 2612.13254v1-029's,
    # dm-book-466's)
    # (descriptions that are the titles of the row below, or their words
    # read apart from their numbers, are titles: dm-book-466's "iteration")
    descs = [d if not any(set(d.split()) <= set(t.split()) for t in out.values()) else "" for d in descs]
    common = {d for d in descs if d and descs.count(d) > 1}
    if len(set(out.values())) < len(out) or set(out.values()) & common or len(common) != 1 or \
            any(d not in common for d in descs):
        return None
    return out


def _margin_shared(pairs: list[Pair]) -> bool:
    """Do strips name a lattice sharing one margin's scales: every row
    neighbour the y scale, or every column neighbour the x scale (each
    panel of a column its own y scale - facet_grid's free y: the user's
    Liyanage_PhD-075, one lattice of three rows of six line graphs, each
    row its own measure; ICSE24_Extrapolation-009's figure 7a)?"""
    rows = [(a, b) for d, a, b in pairs if d == "row"]
    cols = [(a, b) for d, a, b in pairs if d == "column"]
    return bool(rows) and all(_one_scale(a, b, "y") for a, b in rows) or \
        bool(cols) and all(_one_scale(a, b, "x") for a, b in cols)


def _named(block: list[GraphText], pairs: list[Pair]) -> str | None:
    """How the panels of a block are told apart: "grid" (one light-strip
    grid of the graph search), "strips", "titles", "numbers", or None
    (nothing names them apart: plots side by side; then perhaps their
    descriptions, _described)."""
    grids = {_searched_grid(g) for g in block}
    if None not in grids:
        return "grid"
    names = [_strips(g) for g in block]
    if all(n is not None for n in names):
        # (strips over the columns only, rows of panels under them: the
        # rows numbered - ICSE24_Extrapolation-007's figure 5, t0 = 25hrs
        # ... over five rows; and so for strips beside the rows only)
        return "strips"
    inner = all(_outer_scale(b, "y") if d == "row" else _outer_scale(a, "x") for d, a, b in pairs)
    titles = [g.get("title") or "" for g in block]
    # (in rows, columns or a grid: matplotlib's sharex and sharey label the
    # outer panels only - pdf-stress bundle of 2026-12-16, seed 13,
    # d9a8931d4ac7's 2 x 2 bar panels, one graph numbered 1 ... 4)
    # (unnamed panels on both scales at once: stacked panels each on a y
    # scale of their own over one category axis stay apart - 2355585.
    # 2355594-006, zheng-phd-129)
    same = all(len(category_names(g)) >= 2 and category_names(g) == category_names(block[0]) for g in block) and \
        all(_one_scale(a, b, "x") and _one_scale(a, b, "y") for _d, a, b in pairs)
    # (titled panels in a row only - zheng-phd-129's stacked panels
    # titled inside stay apart; and panels of a value axis: two matrices of
    # one set of names stacked stay apart, 2510.06844v1-039)
    valued = all(g["y"]["map"]["kind"] != "nominal" for g in block)
    if inner and same and valued and all(titles) and len(set(titles)) == len(titles) and \
            {d for d, _a, _b in pairs} == {"row"}:
        return "titles"
    # (numbers for panels side by side: a column of unnamed panels alone
    # stays apart - zheng-phd-129's three stacked R panels)
    if inner and same and valued and not any(titles) and "row" in {d for d, _a, _b in pairs}:
        return "numbers"
    return None


def _described(block: list[GraphText], texts: list[Text]) -> dict[int, tuple[str, str]] | None:
    """The descriptions of a lattice of described panels (two rows and two
    columns or more, untitled, unnamed by strips, of one figure; each
    panel an x description of its own, the x descriptions not all the
    same, one y description for all): {id(panel): (x, y)}, or None
    (dpqv-049; the user asked for one lattice, its x descriptions as top
    x labels)."""
    if any(g.get("title") or _strips(g) for g in block) or len({g.get("figure") for g in block}) != 1:
        return None
    cols = _ranks([g["rect"][0] for g in block], 1)
    rows = _ranks([g["rect"][1] for g in block], 1)
    # (every row and column two panels or more: a lattice, not a scatter
    # of plots - Memory_systems_cacheDRAMdisk-051's two bar charts, their
    # tops 0.9 pt apart, one row)
    if len(set(cols)) < _DESCRIBED_MIN or len(set(rows)) < _DESCRIBED_MIN or \
            any(cols.count(c) < _DESCRIBED_MIN for c in cols) or any(rows.count(r) < _DESCRIBED_MIN for r in rows):
        return None
    out = {id(g): (_description(g, texts, "x"), _description(g, texts, "y")) for g in block}
    if any(not x for x, _y in out.values()) or len({y for _x, y in out.values()}) != 1 or \
            not next(iter(out.values()))[1] or len({x for x, _y in out.values()}) < 2:
        return None
    return out


def _blocks(graphs: list[GraphText], pairs: list[Pair]) -> list[list[GraphText]]:
    """The panels joined by neighbouring pairs and by light-strip grids,
    each block in reading order (top row first, left to right)."""
    at = {id(g): i for i, g in enumerate(graphs)}
    sets = DisjointSets(len(graphs))
    for _d, a, b in pairs:
        sets.union(at[id(b)], at[id(a)])
    grids: dict[str, int] = {}
    for i, g in enumerate(graphs):
        if (gr := _searched_grid(g)) is not None:
            sets.union(grids.setdefault(gr, i), i)
    out = [[graphs[i] for i in members] for members in sets.groups()]
    return [sorted(b, key=lambda g: (-round(g["rect"][3]), g["rect"][0])) for b in out if len(b) > 1]


def find_lattices(graphs: list[GraphText], texts: list[Text], paths_between: Callable[[float, float], list[Path]], *,
                  page: Page) -> None:
    """Judge every block of panels on the page (see the module's notes):
    the panels of a lattice tagged "facet", one grid each, named by their
    strips, titles, numbers or descriptions; the cells of a light-strip
    grid that is no lattice untagged, each keeping its strips' names as
    `strip_names`."""
    cand = [g for g in graphs if not g.get("radial") and not g.get("timeline") and not g.get("rot")]
    marks = {id(g): _marks(g, paths_between) for g in cand}
    # (neighbours of one figure and one style)
    pairs = [(d, a, b) for d, a, b in _neighbours(cand)
             if (a.get("figure") or "") == (b.get("figure") or "") and _one_style(marks[id(a)], marks[id(b)]) and
             # (two grids the strips tell apart stay apart: Strategies of
             # Deception UnderLies-016's four grids side by side)
             not (_searched_grid(a) and _searched_grid(b) and _searched_grid(a) != _searched_grid(b) and
                  not _stacked_grids(d, a, b, cand))]
    blocks = _blocks(cand, pairs)
    n = 0
    while blocks:
        block = blocks.pop(0)
        n += 1
        mine = {id(g) for g in block}
        inside = [(d, a, b) for d, a, b in pairs if id(a) in mine and id(b) in mine]
        named = _named(block, inside)
        if named is None and inside and not any(g.get("title") for g in block) and all(_one_scale(a, b, "x") and _one_scale(a, b, "y") for _d, a, b in inside) and \
                (corner := _corner_names(block, texts)) is not None:
            # (on both scales at once: twelve small bar charts of their own
            # categories, each titled, stay apart - 2411.16433v1-066; and
            # untitled: titled panels are the titles rule's, 2308.16729-015's
            # ggplot panels and dm-book-596's heat maps stay apart)
            # (names over each panel's left corner, at one place on every
            # panel, as strips with no box: J3-009's Android, Eclipse,
            # Apache, Overall)
            for g in block:
                g["strip_names"] = {"x": corner[id(g)]}
            named = "strips"
        if named is None and inside and not any(_strips(g) for g in block) and _shared(inside) and \
                all(g["x"]["map"]["kind"] != "nominal" and g["y"]["map"]["kind"] != "nominal" for g in block) and \
                (gap := _gap_titles(block, texts)) is not None:
            # (titled panels of number scales, rows and columns sharing
            # their scales, each panel its own labels: one lattice named by
            # its titles, read top down - RAPL_in_Action_Experiences-022)
            for g in block:
                g["title"] = gap[id(g)]
            named = "titles"
        grids = {_searched_grid(g) for g in block}
        if named is None and grids != {None}:
            # (a light-strip grid with panels beside it that nothing names:
            # each grid judged alone, the other panels apart)
            for gr in grids:
                part = [g for g in block if _searched_grid(g) == gr]
                if gr is not None and len(part) > 1:
                    blocks.insert(0, part)
                elif gr is None:
                    for g in part:
                        _untag(g)
            continue
        described = _described(block, texts) if named is None else None
        if described is not None:
            for g in block:
                x, y = described[id(g)]
                g["facet"] = {"grid": f"{page.number}.d{n}", "names": [], "title": "", "x_names": [x], "y_names": [],
                              "x_group": "", "axis_titles": ("", y)}
            continue
        # (one margin shared only where the strips name the columns or rows,
        # each name repeated down its column or along its row: an R lattice
        # of 32 panels each named apart, each its own y scale, stays apart -
        # fuzzing-effectiveness-004)
        strip_sets = [[(_strips(g) or ("", ""))[k] for g in block] for k in (0, 1)]
        margin = named in ("grid", "strips") and _margin_shared(inside) and \
            any(all(ns) and len(set(ns)) < len(ns) for ns in strip_sets)
        # (or panels each under a strip, on number scales: a facet grid
        # whatever its ranges - the user: "The tick labels are numeric,
        # there is no reason to treat difference in min/max range as being
        # significant" (FSE20.EmpiricalLaw-004's four lattices; 2510.06844v1-
        # 028, 32 panels, one lattice)
        if named is not None and (margin or _shared(inside) or
                                  (named in ("grid", "strips") and all(_numbered(g) for g in block))):
            _tag(block, named, f"{page.number}.{'s' if named == 'strips' else named[0]}{n}", texts)
            continue
        rows = _ranks([g["rect"][3] for g in block], -1)
        if named is None and len(set(rows)) > 1:
            # (rows of panels nothing names apart as a block: each row judged
            # alone - two figures of a row of panels each, one above the
            # other, pdf-stress lattice-fixed-two)
            for r in sorted(set(rows), reverse=True):
                part = [g for g, rr in zip(block, rows) if rr == r]
                if len(part) > 1:
                    blocks.insert(0, part)
                else:
                    _untag(part[0])
            continue
        for g in block:
            _untag(g)


def _tag(block: list[GraphText], named: str, grid: str, texts: list[Text]) -> None:
    """Tag a lattice's panels as one grid, each named as `named` says."""
    if named == "grid":
        first = next(g["facet"]["grid"] for g in block if g.get("facet"))
        for g in block:
            g["facet"]["grid"] = first
        return
    rows = _ranks([g["rect"][3] for g in block], -1)
    cols = _ranks([g["rect"][0] for g in block], 1)
    names = [_strips(g) or ("", "") for g in block]
    row_titles: dict[int, str] = {}
    for r in set(rows):
        lead = min((g for g, rr in zip(block, rows) if rr == r), key=lambda g: g["rect"][0])
        y0, y1 = lead["rect"][1], lead["rect"][3]
        row_titles[r] = " ".join(text_of(t).strip() for t in axis_title(lead["y"], texts, -1)
                                 if y0 <= mid_y(t["bbox"]) <= y1 and t["bbox"][1] >= y0 - 1 and t["bbox"][3] <= y1 + 1).strip()
    if len(set(row_titles.values())) < len(row_titles) or not all(row_titles.values()):
        row_titles = {}
    by_x = {x for x, _y in names}
    by_y = {y for _x, y in names}
    for k, g in enumerate(block, 1):
        f: FacetInfo
        if named == "strips":
            x, y = names[k - 1]
            if len(set(names)) < len(names):
                # (names repeated: the strips name only the columns (rows),
                # the rows (columns) numbered from the top (left))
                if len(by_y) == 1 and len(by_x) > 1:
                    # (each row by its y title where the rows' titles
                    # differ: Liyanage_PhD-075's "Discovered BBs (Sn)",
                    # "f1 - f2", "mean relative bias")
                    y = row_titles.get(rows[k - 1]) or str(rows[k - 1])
                elif len(by_x) == 1 and len(by_y) > 1:
                    x = str(cols[k - 1])
                elif len(set(names)) == 1:
                    # (every panel under one name: each by its own y
                    # description where those differ, else by its column -
                    # FSE20.EmpiricalLaw-004's two "libxml2" panels, seeds
                    # added and map coverage)
                    ys = [_description(h, texts, "y") for h in block]
                    y = ys[k - 1] if all(ys) and len(set(ys)) == len(ys) else str(cols[k - 1])
            f = {"grid": grid, "names": [n for n in (x, y) if n], "title": "", "x_names": [x] if x else [],
                 "y_names": [y] if y else [], "x_group": ""}
            # (a strip's name is no title: the lattice is one graph)
            g["title"] = ""
        elif named == "titles":
            f = {"grid": grid, "names": [g["title"]], "title": "", "series": True}
        else:
            f = {"grid": grid, "names": [str(k)], "title": ""}
        g["facet"] = f


def _ranks(vals: list[float], sign: int) -> list[int]:
    """Each value's place, 1 up, among the distinct values (within the
    level tolerance), in order of sign * value."""
    levels: list[float] = []
    for v in sorted(vals, key=lambda v: sign * v):
        if not levels or abs(v - levels[-1]) > _LEVEL_PT:
            levels.append(v)
    return [next(i for i, lv in enumerate(levels, 1) if abs(v - lv) <= _LEVEL_PT) for v in vals]


def _untag(g: GraphText) -> None:
    """A panel of a block that is no lattice: a graph of its own, a cell
    of a light-strip grid keeping its strips' names as strip_names."""
    f = g.get("facet")
    if f is None or "x_names" not in f:
        return
    sn = {k: ",".join(v) for k, v in (("x", f.get("x_names", [])), ("y", f.get("y_names", []))) if v}
    if sn:
        g["strip_names"] = sn
    del g["facet"]
