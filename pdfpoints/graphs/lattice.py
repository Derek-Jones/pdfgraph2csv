"""Lattices of panels, judged top down (the user's rule, 2026-12-16: a
lattice is known by more than how its strips are drawn - repeated or
shared tick values, panels of one plotting style in rows and columns,
names over or beside each panel).

Run once the titles are known (pipeline._graph_rows).  Three judgements
(the study of 2026-12-19, claude/lattice-rules-study-2026-12-19.md):

1. Arrangement.  The graphs of a page are put into blocks: panels whose
   plots line up in rows (tops and feet level) and columns (sides level),
   close together, of one figure and drawn in one style, plus the cells
   the graph search tagged as one grid of light strips
   (facets.add_facet_graphs) - _neighbours, _blocks.
2. Identity.  What tells the panels apart: strips (light, outlined, in
   the margins, over the corners), titles (over a row, over rows, in the
   gaps, over a figure of one description, over a full grid), numbers
   (nothing, the outer panels labelled only), or descriptions under each
   panel (dpqv-049) - lattice_names.panels_identity.
3. Scales.  Each pair of neighbours graded on each axis: shared (the
   values read from a scale labelled elsewhere), repeated (labelled
   again), the same names in another order, or free -
   lattice_pairs.grade.  The
   decision table (_accepts) says which grades each kind of naming needs:
   a facet grid's (rows y, columns x) for all; one margin, or any number
   scales, for strips; none for descriptions (the user's dpqv-049: 36
   density plots of their own scales).

Panels of a block that is not one graph stay graphs of their own, each
named by its strips (2510.06844v1-028: every panel its own y scale, the
user's 32 graphs); rows of a block nothing names apart are judged alone.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Callable

from ..axes.category_labels import box_keyed_labels
from ..geometry import height, mid_x, mid_y, path_bbox, width
from ..model import Along, Axis, Box, FacetInfo, GraphText, Path, Text, text_of
from ..spatial import DisjointSets
from .lattice_names import (
    IdentityKind,
    complete_titles,
    figure_names,
    headed_columns,
    panels_identity,
    titled_grid,
)
from .lattice_pairs import (
    BY_COLOUR,
    INSIDE_PT,
    LEVEL_PT,
    OUTER_PT,
    OWN_AXIS_FRAC,
    Pair,
    all_agree,
    axis_names,
    both_numbered,
    is_facet,
    marginal_text,
    one_name_set,
    outer_scale,
    panel_description,
    panel_places,
    searched_grid,
    strip_pair,
)
from .panel_headings import (
    caption_words,
    coloured_headings,
    own_captions,
)
from .twin_axes import axis_title

if TYPE_CHECKING:
    from ..page import Page


_COLUMN_WIDTH_FRAC = 0.5   # panels of a column: the narrower half the wider or more (2309.13638-027: 0.37; more-is-easier-testing-role-of-fluency-024: 0.58)
_COLUMN_OVERLAP = 0.8    # panels of a column: one side level, overlapping by 0.8 of the narrower (Liyanage_PhD-075: 0.91)
_SHARED_GAP_FRAC = 0.5   # neighbours on one scale: under half a panel apart (2411.16433v1-050: 0.43; 2016syllogisms-indvl-diffs-003, three graphs: 0.54)
_RIGHT_LABELS_GAP = 0.8  # (0.8 of a panel, the labels right of the first one: pdf-stress seed 20, 537a52e9cc9f: 0.72)
_TITLED_GAP_FRAC = 1.4    # one titled panel over another: titles of up to eight lines (technology-and-development-exploration-data-034: 1.27)
_LOW_PLOT_PT = 40.0      # titled plots up to 40 pt high, both sides level, on one scale each way (Stated Preference Methods Using R-189: 12)
_LOW_GAP_PT = 60.0       # one over another within 60 pt: x labels, a description and a title take that (55)
_OWN_GAP_FRAC = 1.25     # neighbours each with its own labels between them: under 1.25 panels apart (dpqv-049: 0.97 across, 0.95 down)
_STYLE_SAME = 0.5        # one plotting style: half the kinds of mark of the two panels in both (ICSE24_Extrapolation-007: heat maps no line panels)
_MARKS_MIN = 3           # a panel's style judged from 3 marks or more (an empty panel is any style: ICSE24_Extrapolation-007)


def _marks(g: GraphText, paths_between: Callable[[float, float], list[Path]], outlined: list[Box]) -> dict[str, int]:
    """A panel's plotting style: how many paths of each kind lie in its
    plot - filled or stroked, with curves or without (colours left out:
    the panels of a facet grid may differ only in colour, 2401.16228v1-004)."""
    x0, y0, x1, y1 = g["rect"]
    out: dict[str, int] = {}
    for p in paths_between(x0 - INSIDE_PT, x1 + INSIDE_PT):
        b = path_bbox(p)
        if b[0] < x0 - INSIDE_PT or b[2] > x1 + INSIDE_PT or b[1] < y0 - INSIDE_PT or b[3] > y1 + INSIDE_PT:
            continue
        # (the scale's numbers drawn as outlines, starting on the plot's
        # side: pdf-stress seed 13's 572eb6b5a02d)
        if p.fill and any(t[0] - INSIDE_PT <= b[0] and b[2] <= t[2] + INSIDE_PT and t[1] - INSIDE_PT <= b[1] and
                          b[3] <= t[3] + INSIDE_PT for t in outlined):
            continue
        k = ("F" if p.fill else "S") + ("c" if any(sg[0] == "c" for sp in p.subpaths for sg in sp.segs) else "")
        out[k] = out.get(k, 0) + 1
    return out


def _one_style(a: dict[str, int], b: dict[str, int]) -> bool:
    """Are two panels drawn in one style (kinds of mark shared, half of
    them or more)?  A panel of few marks matches any."""
    if sum(a.values()) < _MARKS_MIN or sum(b.values()) < _MARKS_MIN:  # whole numbers
        return True
    ka, kb = set(a), set(b)
    return len(ka & kb) >= _STYLE_SAME * len(ka | kb)


def _slanted_depth(g: GraphText) -> float:
    """How far a panel's own slanted x labels reach down from its plot: no
    gap between it and the panel below (pdf-stress seed 13's b42ad769da72:
    names of 40 letters at 45 degrees, 32 pt under panels 25 pt tall)."""
    if g["x"].get("shared"):
        return 0.0
    lows = [t.bbox[1] for _, t in g["x"]["labels"] if t.rotated]
    return max(0.0, g["rect"][1] - min(lows)) if lows else 0.0


_CENTRED_WIDE = 0.1       # one panel centred under another: as wide within a tenth (3624062.3624200-006: 0.06)
_CORNER_PT = 0.5          # the corner's tick, and half a point more


def _foot(g: GraphText) -> float:
    """The foot of a panel's plot: its x axis, where the y axis runs on
    below it by the x axis's own tick at the corner (2612.14811v1-010: 2.2
    pt, in the panels whose first tick stands there)."""
    y0, pos = g["rect"][1], g["x"]["pos"]
    return pos if g["x"].get("orient") == "x" and 0 < pos - y0 <= g["x"]["tick_len"] + _CORNER_PT else y0


def _neighbours(graphs: list[GraphText], paths_between: Callable[[float, float], list[Path]]) -> list[Pair]:
    """Pairs of panels next to each other: ("row", left, right) - tops and
    feet level, nothing between them - and ("column", upper, lower) - sides
    level.  The gap: under half a panel where the second reads the first
    one's scale, under 1.25 panels where each has labels of its own."""
    out: list[Pair] = []
    for a in graphs:
        ra = a["rect"]
        right = [b for b in graphs if b is not a and (abs(b["rect"][1] - ra[1]) <= LEVEL_PT or abs(_foot(a) - _foot(b)) <= LEVEL_PT) and
                 abs(b["rect"][3] - ra[3]) <= LEVEL_PT and b["rect"][0] >= ra[2] - LEVEL_PT]
        if right:
            b = min(right, key=lambda b: b["rect"][0])
            gap = b["rect"][0] - ra[2]
            reach = (_SHARED_GAP_FRAC if outer_scale(b, "y") else _OWN_GAP_FRAC) * min(width(ra), width(b["rect"]))
            if outer_scale(b, "y") and any(_labelled_right(g) for g in graphs if abs(g["rect"][1] - ra[1]) <= LEVEL_PT and
                                            g["rect"][0] <= ra[0]):
                # (the first panel's labels at its right widen every gap)
                reach *= _RIGHT_LABELS_GAP / _SHARED_GAP_FRAC
            if gap > reach and (m := marginal_text(a, b["rect"][0], paths_between, over=False)) is not None:
                gap -= m[1] - m[0]      # (a histogram of a's own points between)
            if gap <= reach:
                out.append(("row", a, b))
        # (one side level and overlapping mostly: panels of a column whose
        # y labels differ in width start apart - Liyanage_PhD-075's bottom
        # row 5 pt left of the rows above; of like widths: 2309.13638-027's
        # small bar panel, 69 pt, over a 187 pt line panel is none; or
        # one under the other's middle, a little wider, both titled:
        # 3624062.3624200-006's (e) and (g))
        below = [b for b in graphs if b is not a and
                 (abs(b["rect"][0] - ra[0]) <= LEVEL_PT or abs(b["rect"][2] - ra[2]) <= LEVEL_PT or
                  abs(mid_x(b["rect"]) - mid_x(ra)) <= LEVEL_PT and a.get("title") and b.get("title") and
                  abs(width(b["rect"]) - width(ra)) <= _CENTRED_WIDE * width(ra)) and
                 min(b["rect"][2], ra[2]) - max(b["rect"][0], ra[0]) >= _COLUMN_OVERLAP *
                 min(width(b["rect"]), width(ra)) and b["rect"][3] <= ra[1] + LEVEL_PT and
                 min(width(b["rect"]), width(ra)) >= _COLUMN_WIDTH_FRAC * max(width(b["rect"]), width(ra))]
        if below:
            b = max(below, key=lambda b: b["rect"][3])
            gap = ra[1] - b["rect"][3]
            reach = (_SHARED_GAP_FRAC if outer_scale(a, "x") else _TITLED_GAP_FRAC if a.get("title") and b.get("title") else
                     _OWN_GAP_FRAC) * min(height(ra), height(b["rect"]))
            if a.get("title") and b.get("title") and max(height(ra), height(b["rect"])) <= _LOW_PLOT_PT and \
                    abs(b["rect"][0] - ra[0]) <= LEVEL_PT and abs(b["rect"][2] - ra[2]) <= LEVEL_PT and all_agree([("column", a, b)]):
                reach = max(reach, _LOW_GAP_PT)
            if gap > reach and (m := marginal_text(b, ra[1], paths_between, over=True)) is not None:
                gap -= m[1] - m[0]
            if gap - _slanted_depth(a) <= reach:
                out.append(("column", a, b))
    return out


_CENTRED_ROW_PT = 1.5     # a short last row centred under the one above within 1.5 pt (NameRecall22ICPC-006: 0.1)


def _centred_rows(graphs: list[GraphText], pairs: list[Pair]) -> list[Pair]:
    """The last panels of a grid, fewer than a row holds, set in the middle
    under the full rows: ("column", upper, lower) for the first of each,
    where the panels are titled, of one size and as far apart in both rows
    (NameRecall22ICPC-006: three plots over two, in no column of theirs)."""
    rows: list[list[GraphText]] = []
    after = {id(a): b for d, a, b in pairs if d == "row"}
    seconds = {id(b) for b in after.values()}
    for g in graphs:
        if id(g) in after and id(g) not in seconds:
            row = [g]
            while id(row[-1]) in after:
                row.append(after[id(row[-1])])
            rows.append(row)
    out: list[Pair] = []
    for up in rows:
        for low in rows:
            a, b = up[0]["rect"], low[0]["rect"]
            if len(low) >= len(up) or not all(g.get("title") for g in up + low) or \
                    not 0 < a[1] - b[3] <= _OWN_GAP_FRAC * height(a) or \
                    abs(width(a) - width(b)) > LEVEL_PT or abs(height(a) - height(b)) > LEVEL_PT or \
                    abs((up[1]["rect"][0] - a[0]) - (low[1]["rect"][0] - b[0])) > LEVEL_PT or \
                    abs((a[0] + up[-1]["rect"][2]) - (b[0] + low[-1]["rect"][2])) > 2 * _CENTRED_ROW_PT:
                continue
            out.append(("column", up[0], low[0]))
    return out


_STACK_GAP_NAMED = 0.55   # or within 0.55 where the strips' names go on (5f181a4928f2: 0.34; 3510003.3510230-006, panels 31 pt tall: 0.51)
_STACK_GAP_HEIGHT = 0.3  # (or, with no row gap inside, 0.3 of a panel's height: FSE20.EmpiricalLaw-004, 0.27)
_STACK_GAP_FRAC = 1.5   # grids stacked as one: the gap between them at most 1.5 times a row gap within (FSE20.EmpiricalLaw-004: 1.0; FSE21-010: legend between)


def _stacked_grids(d: Along, a: GraphText, b: GraphText, panels: list[GraphText]) -> bool:
    """Are panels a over b, of two light-strip grids the graph search
    found, a column of one grid stacked on the other's: their sides level,
    the gap between them no wider than 1.5 times the gap between rows
    inside a grid (FSE20.EmpiricalLaw-004's 12 ggplot panels found as
    grids of 3, 6 and 3) - not two figures one over the other, their
    legend and x labels between them (FSE21-010), nor grids side by side
    (Strategies of Deception UnderLies-016)?"""
    ra, rb = a["rect"], b["rect"]
    if d != "column" or abs(ra[0] - rb[0]) > LEVEL_PT or abs(ra[2] - rb[2]) > LEVEL_PT:
        return False
    gap = ra[1] - rb[3]
    inner = []
    for g in panels:
        if searched_grid(g) not in (searched_grid(a), searched_grid(b)):
            continue
        for h in panels:
            if h is not g and searched_grid(h) == searched_grid(g) and abs(h["rect"][0] - g["rect"][0]) <= LEVEL_PT \
                    and h["rect"][3] < g["rect"][1]:
                inner.append(g["rect"][1] - h["rect"][3])
    if inner:
        return gap <= _STACK_GAP_FRAC * min(inner)
    # (grids of one row each: the gap within 0.3 of a panel's height -
    # FSE20.EmpiricalLaw-004's right block, 12.5 pt under 47 pt panels)
    # (a little wider when no strip's name comes back: "P1" to "P3" over
    # "P4" to "P6" - pdf-stress seed 21's 5f181a4928f2, slanted x labels
    # between them)
    def names(at: GraphText) -> set[str]:
        return {str(n) for g in panels if searched_grid(g) == searched_grid(at) and "facet" in g for n in g["facet"]["names"]}

    def first(some: set[str]) -> float:
        return max(g["rect"][3] for g in panels if searched_grid(g) is not None and names(g) == some)
    # (and none starts again: 5f181a4928f2's figure drawn twice, its "P7"
    # to "P9" over the copy's "P1" to "P3", 0.5 of a panel apart)
    na, nb = names(a), names(b)
    if na and nb and not na & nb and first(na) > first(nb):
        return gap - _slanted_depth(a) <= _STACK_GAP_NAMED * min(ra[3] - ra[1], rb[3] - rb[1])
    return gap <= _STACK_GAP_HEIGHT * min(ra[3] - ra[1], rb[3] - rb[1])


def _drawn_again(d: Along, a: GraphText, b: GraphText) -> bool:
    """Are panels a over b of two figures, the strip on each its own and
    both by one name, each on labelled scales of its own: a figure and its
    copy, or another of the same facets, under it (pdf-stress seed 13's
    fcbc757cadd6, heat maps "P1" and "P2" twice)?  A grid's strip stands
    over its columns once.  Another row of the same facets shows another
    measure, on a y scale of its own (Liyanage_PhD-075), or against another
    x (2309.13638-027)."""
    if d != "column" or not a.get("strip_own") or not b.get("strip_own"):
        return False
    na, nb = a.get("strip_names") or {}, b.get("strip_names") or {}
    return na == nb and set(na) == {"x"} and all(g[k]["labels"] and not g[k].get("shared") for g in (a, b) for k in ("x",)) and \
        all(_label_words(a[k]) == _label_words(b[k]) for k in ("x", "y"))


def _label_words(a: Axis) -> list[str]:
    """An axis's label texts, in order."""
    return [text_of(tx).strip() for _v, tx in a["labels"]]


def _labelled_right(g: GraphText) -> bool:
    """Do g's own y labels stand at the right of its plot?"""
    return bool(g["y"]["labels"]) and not g["y"].get("shared") and \
        abs(g["y"]["pos"] - g["rect"][2]) <= max(OUTER_PT, OWN_AXIS_FRAC * width(g["rect"]))


# ---------------------------------------------------------------------
# The decision: is a named block one graph?
# ---------------------------------------------------------------------


def _strip_margin(block: list[GraphText], pairs: list[Pair]) -> bool:
    """Do strips name a lattice sharing one margin's scales: every row
    neighbour the y scale, or every column neighbour the x scale (each
    panel of a column its own y scale - facet_grid's free y: the user's
    Liyanage_PhD-075, one lattice of three rows of six line graphs, each
    row its own measure; ICSE24_Extrapolation-009's figure 7a) - each
    strip name repeated down its column or along its row (an R lattice of
    32 panels each named apart, each its own y scale, stays apart -
    fuzzing-effectiveness-004)?"""
    rows = [p for p in pairs if p[0] == "row"]
    cols = [p for p in pairs if p[0] == "column"]
    margin = bool(rows) and all_agree(rows, "y") or bool(cols) and all_agree(cols, "x")
    strip_sets = [[(strip_pair(g) or ("", ""))[k] for g in block] for k in (0, 1)]
    return margin and any(all(ns) and len(set(ns)) < len(ns) for ns in strip_sets)


def _accepts(kind: IdentityKind, block: list[GraphText], pairs: list[Pair]) -> bool:
    """The decision table: is a block whose panels `kind` names apart one
    graph?

    | named by            | accepted when                                   |
    |---------------------|-------------------------------------------------|
    | x descriptions      | always (the user's dpqv-049: 36 density plots   |
    |                     | of their own scales)                            |
    | own categories      | always (the user's Bach-PhD-162: three box      |
    |                     | plots of their own x scales, one graph)         |
    | titles              | always, where one description each way serves    |
    |                     | the grid, or the scales are the same            |
    |                     | (lattice_names._titled_panels)                  |
    | captions, one each  | always (the user's monotonicity-026: six plots  |
    |                     | of their own scales)                            |
    | anything            | the scales shared as a facet grid's (is_facet)    |
    | strips (light grid, | or one margin shared, the strips repeated along |
    | outlined, margins,  | it (_strip_margin); or every panel on number    |
    | corners)            | scales whatever their ranges (the user: "there  |
    |                     | is no reason to treat difference in min/max     |
    |                     | range as being significant" - FSE20.EmpiricalLaw|
    |                     | -004's four lattices; 2510.06844v1-028); or     |
    |                     | every panel one category axis of the same names |
    |                     | (one_name_set: pdf-stress seed 18), or of one  |
    |                     | name each (_one_name_each: seed 13)             |

    (SAME_SET scales: a full grid of titled panels alone,
    lattice_names._names_in_any_order.)"""
    if kind in ("descriptions", "categories", "free titles", "captions"):
        return True
    if is_facet(pairs):
        return True
    return kind in ("grid", "strips") and (_strip_margin(block, pairs) or all(both_numbered(g) for g in block) or
                                           one_name_set(block) or _one_name_each(block))


def _one_name_each(block: list[GraphText]) -> bool:
    """Has every panel one category, along the same way, its other axis a
    number scale (pdf-stress seed 13's f3ffb5731d38: ggplot2's facets of
    free scales, one bar in each, "1990", "2005", "2005" and "2013")?"""
    def one(a: Axis, across: Axis) -> bool:
        return len(axis_names(a)) == 1 and across["map"]["kind"] != "nominal"
    return all(one(g["x"], g["y"]) for g in block) or all(one(g["y"], g["x"]) for g in block)


def _blocks(graphs: list[GraphText], pairs: list[Pair]) -> list[list[GraphText]]:
    """The panels joined by neighbouring pairs and by light-strip grids,
    each block in reading order (top row first, left to right)."""
    at = {id(g): i for i, g in enumerate(graphs)}
    sets = DisjointSets(len(graphs))
    for _d, a, b in pairs:
        sets.union(at[id(b)], at[id(a)])
    grids: dict[str, int] = {}
    for i, g in enumerate(graphs):
        if (gr := searched_grid(g)) is not None:
            sets.union(grids.setdefault(gr, i), i)
    out = [[graphs[i] for i in members] for members in sets.groups()]
    ordered: list[list[GraphText]] = []
    for block in out:
        if len(block) > 1:
            row = dict(zip([id(g) for g in block], panel_places(block).rows))
            ordered.append(sorted(block, key=lambda g: (row[id(g)], g["rect"][0])))
    return ordered


def _free_space(graphs: list[GraphText], page: Page) -> list[Pair]:
    """The panels of facets of free space (axes.free_space) named by their
    strips, and each paired with the next, however low the panels are."""
    out: list[Pair] = []
    last: dict[str, GraphText] = {}
    for box, way, name in sorted(page.axis_facts.free_panels, key=lambda f: (-f[0][1], f[0][0])):
        g = next((g for g in graphs if abs(g["rect"][0] - box[0]) <= LEVEL_PT and abs(g["rect"][1] - box[1]) <= LEVEL_PT), None)
        if g is None:
            continue
        # (its column's name stays: 2510.06844v1-047's "Kaiaulu")
        g["strip_names"] = {**(g.get("strip_names") or {}), way: name}
        g["title"] = ""
        if way in last:
            out.append(("column" if way == "y" else "row", last[way], g))
        last[way] = g
    return out


def find_lattices(graphs: list[GraphText], texts: list[Text], paths_between: Callable[[float, float], list[Path]], *,
                  page: Page) -> None:
    """Judge every block of panels on the page (see the module's notes):
    1. the arrangement (_neighbours, _blocks); 2. what names the panels
    apart (panels_identity); 3. whether the scales agree as that naming needs
    (_accepts).  The panels of a lattice tagged "facet", one grid each;
    the cells of a light-strip grid that is no lattice untagged, each
    keeping its strips' names as `strip_names`."""
    # (a scatter plot matrix is one already)
    cand = [g for g in graphs if not g.get("radial") and not g.get("timeline") and not g.get("rot") and ("facet" not in g or not g["facet"].get("matrix"))]
    by_figure: dict[str, list[GraphText]] = {}
    for g in cand:
        by_figure.setdefault(g["figure"], []).append(g)
    for panels in by_figure.values():
        complete_titles(panels, texts)
    outlined = list({t.bbox: None for g in cand for a in (g["x"], g["y"]) for _v, t in a["labels"] if t.outlined})
    marks = {id(g): _marks(g, paths_between, outlined) for g in cand}
    captioned = own_captions(cand, texts) is not None
    # (neighbours of one figure and one style)
    beside = _neighbours(cand, paths_between) + _free_space(cand, page)
    pairs = [(d, a, b) for d, a, b in beside + _centred_rows(cand, beside)
             # (a figure not found for one is no other figure: Bach-PhD-
             # 162's caption beside its top panel only)
             # (nor are figures of one panel each, their captions the same
             # but for a word: monotonicity-026)
             if (not a.get("figure") or not b.get("figure") or a.get("figure") == b.get("figure") or captioned) and
             _one_style(marks[id(a)], marks[id(b)]) and not _drawn_again(d, a, b) and
             # (two grids the strips tell apart stay apart: Strategies of
             # Deception UnderLies-016's four grids side by side)
             not (searched_grid(a) and searched_grid(b) and searched_grid(a) != searched_grid(b) and
                  not _stacked_grids(d, a, b, cand))]
    # (and two figures side by side whose captions differ by a word)
    n = 0
    paired: set[int] = set()
    for k, a in enumerate(cand):
        for b in cand[k + 1:]:
            if (told := caption_words(a, b, texts)) is not None and _one_style(marks[id(a)], marks[id(b)]) and \
                    not any(a in p or b in p for p in pairs):
                n += 1
                for g, word in ((a, told[0]), (b, told[1])):
                    g["strip_names"] = {"x": word}
                _tag([a, b], "strips", f"{page.number}.c{n}", texts)
                paired |= {id(a), id(b)}
    cand = [g for g in cand if id(g) not in paired]
    blocks = _blocks(cand, pairs)
    # (a legend under a plot does not describe its x axis: electronics-11-
    # 03827-016's Figure 9, "DEV" ... under five charts, "Serie1" ... under one)
    # (two entries or more: a mark before each panel's title is no legend,
    # 2607.05188v1-008)
    # (those of the legends found first are in no list of labels: 2017-sqj-024)
    texts = [t for t in texts if (t.text, t.bbox) not in page.text_facts.legend_words]
    keyed = box_keyed_labels(page) if blocks else set()
    under = [[id(t) for t in axis_title(g["x"], texts, -1) if id(t) in keyed] for block in blocks for g in block]
    entries = {i for row in under if len(row) > 1 for i in row}
    unkeyed = [t for t in texts if id(t) not in entries]
    rowed: set[int] = set()     # (the rows of a block judged alone)
    while blocks:
        block = blocks.pop(0)
        n += 1
        mine = {id(g) for g in block}
        inside = [(d, a, b) for d, a, b in pairs if id(a) in mine and id(b) in mine]
        inset = any(h is not g and _within(g["rect"], h["rect"]) for g in block for h in cand)
        if (columns := headed_columns(block, texts)) is not None:
            for k, column in enumerate(columns):
                _tag(column, "strips", f"{page.number}.h{n}.{k}", texts)
            continue
        ident = panels_identity(block, inside, unkeyed, inset, paths_between, cand)
        grids = {searched_grid(g) for g in block}
        if ident is None and grids != {None}:
            # (a light-strip grid with panels beside it that nothing names:
            # each grid judged alone, the other panels apart)
            for gr in grids:
                part = [g for g in block if searched_grid(g) == gr]
                if gr is not None and len(part) > 1:
                    blocks.insert(0, part)
                elif gr is None:
                    for g in part:
                        _untag(g)
            continue
        # (one row of a grid is no chart of its panels' categories: pdf-stress
        # seed 23's f7f2469bb5d9, "2013", "2005", "2005" and "2013")
        if ident is not None and _accepts(ident.kind, block, inside) and not (ident.kind == "categories" and id(block[0]) in rowed):
            if ident.described is not None:
                for g in block:
                    x, y = ident.described[id(g)]
                    g["facet"] = {"grid": f"{page.number}.d{n}", "names": [], "title": "", "x_names": [x],
                                  "y_names": [], "x_group": "", "axis_titles": ("", y)}
            else:
                kind = "strips" if ident.kind == "captions" else ident.kind
                groups = coloured_headings(block, texts, paths_between) if kind in ("titles", "free titles") else None
                _tag(block, kind, f"{page.number}.{'s' if kind == 'strips' else kind[0]}{n}", texts,
                     told=ident.slot == BY_COLOUR)
                for g in block:
                    if ident.heading:
                        g["title"] = g["facet"]["title"] = ident.heading
                    if groups:
                        g["facet"]["x_group"] = groups[id(g)]
            continue
        rows = panel_places(block).rows
        if ident is None and len(set(rows)) > 1:
            # (rows of panels nothing names apart as a block: each row judged
            # alone - two figures of a row of panels each, one above the
            # other, pdf-stress lattice-fixed-two)
            # (rows of the same names each, one a panel, are a lattice each:
            # the user's 2505.02346v1-006, three measures of seven programs)
            sets = [[axis_names(g["x"]) for g, rr in zip(block, rows) if rr == r] for r in set(rows)]
            alike = all(names == sets[0] for names in sets)
            for r in sorted(set(rows), reverse=True):
                part = [g for g, rr in zip(block, rows) if rr == r]
                if len(part) > 1:
                    # (a row on scales of its own may be one: the user's
                    # ISSRE21-006, three rows of three sub-captioned panels)
                    blocks.insert(0, part)
                    if not alike:
                        rowed |= {id(g) for g in part}
                else:
                    _untag(part[0])
            continue
        for g in block:
            _untag(g)
    _whole_figures(by_figure, unkeyed, marks, page.number)


def _whole_figures(figures: dict[str, list[GraphText]], texts: list[Text], marks: dict[int, dict[str, int]], page: int) -> None:
    """The panels of one numbered figure, drawn in one style, that the
    blocks left apart - all of them, or some beside its one lattice
    (ssrn-4650660-015's two larger panels under twelve) - one lattice
    when figure_names tells them apart.  On a page with no figure number,
    the panels of a full grid, each titled (pdf-stress seed 23's
    0192d48a8e3f, "Panel A" to "Panel D" on scales of their own)."""
    for number, panels in figures.items():
        if not number and (len(figures) > 1 or not titled_grid(panels)):
            continue
        # (rows already joined by their titles may join each other: pdf-
        # stress seed 23's 5164a0282291)
        grids = {f["grid"] for g in panels if (f := g.get("facet")) is not None}
        if len(grids) > 1 and not all("series" in f for g in panels if (f := g.get("facet")) is not None) or len(grids) == 1 and all(g.get("facet") for g in panels) or \
                any(_within(g["rect"], h["rect"]) for g in panels for h in panels if h is not g) or \
                any(not _one_style(marks[id(panels[0])], marks[id(g)]) for g in panels):
            continue
        names = figure_names(panels, texts)
        if names is not None:
            for g in panels:
                g["title"] = names[id(g)]
            _tag(panels, "free titles", f"{page}.w{number}", texts)


def _within(inner: Box, outer: Box) -> bool:
    """Does one plot lie inside another?"""
    return outer[0] <= inner[0] and outer[1] <= inner[1] and inner[2] <= outer[2] and inner[3] <= outer[3]


def _tag(block: list[GraphText], named: IdentityKind, grid: str, texts: list[Text], *, told: bool = False) -> None:
    """Tag a lattice's panels as one grid, each named as `named` says
    (`told`: panels of one name are told apart by their colours)."""
    if named == "grid":
        first = next(g["facet"]["grid"] for g in block if g.get("facet"))
        for g in block:
            g["facet"]["grid"] = first
        return
    rows = panel_places(block).rows
    cols = panel_places(block).cols
    names = [strip_pair(g) or ("", "") for g in block]
    row_titles: dict[int, str] = {}
    for r in set(rows):
        lead = min((g for g, rr in zip(block, rows) if rr == r), key=lambda g: g["rect"][0])
        y0, y1 = lead["rect"][1], lead["rect"][3]
        row_titles[r] = " ".join(t.text.strip() for t in axis_title(lead["y"], texts, -1)
                                 if y0 <= mid_y(t.bbox) <= y1 and t.bbox[1] >= y0 - 1 and t.bbox[3] <= y1 + 1).strip()
    if len(set(row_titles.values())) < len(row_titles) or not all(row_titles.values()):
        row_titles = {}
    by_x = {x for x, _y in names}
    by_y = {y for _x, y in names}
    for k, g in enumerate(block, 1):
        f: FacetInfo
        if named == "strips":
            x, y = names[k - 1]
            if len(set(names)) < len(names) and not told:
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
                    ys = [panel_description(h, texts, "y") for h in block]
                    y = ys[k - 1] if all(ys) and len(set(ys)) == len(ys) else str(cols[k - 1])
            f = {"grid": grid, "names": [n for n in (x, y) if n], "title": "", "x_names": [x] if x else [],
                 "y_names": [y] if y else [], "x_group": (g.get("strip_names") or {}).get("group", "")}
            # (a strip's name is no title: the lattice is one graph)
            g["title"] = ""
        elif named in ("titles", "free titles"):
            f = {"grid": grid, "names": [g["title"]], "title": "", "series": True}
        elif named == "categories":
            # (the category axis names each panel: nothing added)
            f = {"grid": grid, "names": [], "title": ""}
        else:
            f = {"grid": grid, "names": [str(k)], "title": ""}
        g["facet"] = f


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
