"""Lattices of panels, judged top down (the user's rule, 2026-12-16: a
lattice is known by more than how its strips are drawn - repeated or
shared tick values, panels of one plotting style in rows and columns,
names over or beside each panel).

Run once the titles are known (pipeline._graph_rows).  Every group of
plots is asked the same five questions (the user, 2026-12-30), and one
table (_TABLE) says which answers make it one graph:

1. Are they lined up?  In rows (tops and feet level) and columns (sides
   level), close together, of one figure - _neighbours, _blocks; the
   cells the graph search tagged as one grid of light strips
   (facets.add_facet_graphs) with them.
2. Are they the same kind of drawing?  _one_style, _kinds.
3. Do they show the same measure?  _measures.
4. Do their scales agree?  lattice_pairs.grade.
5. What tells them apart?  graphs.panel_names.names_of.

A group that is not one lattice is asked again in parts: its grids of
strips, else its rows, else its columns; then the panels of a numbered
figure that stand in no line, together.  Panels of no lattice stay graphs
of their own, each named by its strips (2510.06844v1-028: every panel its
own y scale, the user's 32 graphs).
"""

from __future__ import annotations

from copy import copy
from typing import TYPE_CHECKING, Callable, Literal, NamedTuple

from ..axes.category_labels import box_keyed_labels
from ..geometry import height, mid_x, mid_y, path_bbox, union_box, width
from ..model import RGB, Along, Axis, Box, GraphText, Orient, Path, Text, text_of
from ..model.basic import resolve_named_tuple
from ..spatial import DisjointSets, SortedIndex
from .lattice_pairs import (
    INSIDE_PT,
    LEVEL_PT,
    OUTER_PT,
    OWN_AXIS_FRAC,
    SHARED,
    Pair,
    all_agree,
    axis_names,
    grade,
    marginal_text,
    one_name_set,
    outer_scale,
    panel_description,
    panel_places,
    searched_grid,
    shared_direction,
)
from .nongraphs import texts_inside
from .panel_headings import (
    caption_words,
    coloured_headings,
    own_captions,
)
from .panel_names import (
    ROW_REACH_EMS,
    Told,
    Way,
    complete_titles,
    letters_under,
    measure,
    named_apart,
    names_of,
    page_lines,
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
        k = ("F" if p.fill else "S") + ("c" if any(sp.segs.has_curves() for sp in p.subpaths) else "")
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
    (NameRecall22ICPC-006: three plots over two, in no column of theirs;
    Teaching-disciplined-softdev-009: two over one)."""
    rows: list[list[GraphText]] = []
    after = {id(a): b for d, a, b in pairs if d == "row"}
    seconds = {id(b) for b in after.values()}
    for g in graphs:
        if id(g) not in seconds:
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
                    abs(width(a) - width(b)) > _CENTRED_SIZE * width(a) or abs(height(a) - height(b)) > LEVEL_PT or \
                    len(low) > 1 and abs((up[1]["rect"][0] - a[0]) - (low[1]["rect"][0] - b[0])) > LEVEL_PT or \
                    abs((a[0] + up[-1]["rect"][2]) - (b[0] + low[-1]["rect"][2])) > 2 * _CENTRED_ROW_PT:
                continue
            out.append(("column", up[0], low[0]))
    return out


_CENTRED_SIZE = 0.03     # its panels as wide as those above within 3% (Teaching-disciplined-softdev-009: 0.018)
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
# The decision: five questions of every group
# ---------------------------------------------------------------------

Lined = Literal["pair", "line", "grid", "loose"]
Measures = Literal["none", "one", "a row", "each", "mixed"]
Scales = Literal["any", "both", "declared", "along", "names", "one key", "small names"]


class Answers(NamedTuple):
    """What a group of panels answers to the five questions."""
    lined: Lined            # 1. lined up? two side by side, a row or a column of more, a grid; or a whole figure's panels, not in line
    alike: bool             # 2. the same kind of drawing? one kind of axis each way, one size (their marks: _one_style)
    measures: Measures      # 3. the same measure? described by nothing, one for all, one a row, each its own
    scales: frozenset[Scales]  # 4. do their scales agree? both ways; labelled on the outer panels only; along x; or one set of category names
    told: Way               # 5. what tells them apart? (graphs.panel_names)
    panels: int


resolve_named_tuple(Answers, globals())


class TableRow(NamedTuple):
    """A row of the decision table: a group is one lattice when it answers
    each question with one of these."""
    told: tuple[Way, ...]
    lined: tuple[Lined, ...]
    measures: tuple[Measures, ...]
    scales: Scales
    why: str
    least: int = 2          # of so many panels or more


resolve_named_tuple(TableRow, globals())


_ANY_LINE: tuple[Lined, ...] = ("pair", "line", "grid")
_ANY: tuple[Measures, ...] = ("none", "one", "a row", "each", "mixed")
_ONE: tuple[Measures, ...] = ("none", "one")
_NAMED: tuple[Way, ...] = ("titles", "sub-captions")

_TABLE: tuple[TableRow, ...] = (
    TableRow(("strips", "row above", "categories"), _ANY_LINE, _ANY, "any", "strips say that they are one (the user: a range is no reason to part them)"),
    TableRow(("rows and columns",), ("grid",), (*_ONE, "a row"), "any", "each column and each row has a name"),
    TableRow((*_NAMED, "groups", "descriptions"), _ANY_LINE, (*_ONE, "a row", "mixed"), "declared", "the outer panels alone have labels"),
    TableRow(_NAMED, _ANY_LINE, (*_ONE, "a row", "each"), "both", "the same scales both ways"),
    TableRow(_NAMED, ("line", "grid"), _ONE, "any", "one measure of things with names"),
    TableRow(_NAMED, ("grid",), ("a row",), "any", "a measure a row"),
    TableRow(_NAMED, (*_ANY_LINE, "loose"), ("one",), "any", "one measure of two things"),
    TableRow(_NAMED, ("loose",), ("a row",), "names", "a measure a row, over the same names"),
    TableRow(_NAMED, ("loose",), _ONE, "any", "a figure of three charts or more, each with a name", 3),
    TableRow(_NAMED, ("pair",), _ANY, "names", "two things over the same names"),
    TableRow(_NAMED, ("pair",), ("none",), "small names", "strips with no box (stress-gg-dumbbell-minimal)"),
    TableRow(("groups",), _ANY_LINE, _ANY, "both", ""),
    TableRow(("letters",), _ANY_LINE, _ONE, "both", "letters, on the same scales"),
    TableRow(("letters",), ("line", "grid", "loose"), ("one",), "any", "letters, one measure"),
    TableRow(("letters",), ("grid",), ("a row",), "any", ""),
    TableRow(("descriptions",), ("grid",), ("one",), "any", "one measure against many (dpqv-049)"),
    TableRow(("descriptions",), ("grid",), _ONE, "both", ""),
    TableRow(("sides",), _ANY_LINE, _ANY, "both", "each its own measure, of the same things"),
    TableRow(("sides",), _ANY_LINE, _ANY, "declared", ""),
    TableRow(("sides",), ("line", "grid", "loose"), _ANY, "along", ""),
    TableRow(("sides",), ("pair",), _ANY, "one key", "the same things in both, their legend the same (cheyette2024limited-010-12)"),
    TableRow(("nothing",), ("line", "grid"), (*_ONE, "a row"), "both", "panels alike, numbered (jordan-teh-026)", 4),
    TableRow(("nothing",), _ANY_LINE, _ANY, "declared", "the outer panels alone have labels: one plot, numbered"),
)


def is_lattice(a: Answers) -> bool:
    """The decision: is there a row of the table with these answers?"""
    return a.alike and any(a.told in r.told and a.lined in r.lined and a.measures in r.measures and
                           (r.scales == "any" or r.scales in a.scales) and a.panels >= r.least for r in _TABLE)


def _kinds(g: GraphText) -> tuple[bool, bool]:
    """Names, or numbers, along each of a panel's axes?"""
    return g["x"]["map"]["kind"] == "nominal", g["y"]["map"]["kind"] == "nominal"


def _one_wording(said: set[str]) -> bool:
    """One description at most, or all of them words of the longest
    (61676858-107's "GS vs Simulation" and "GS")."""
    words = sorted((set(m.split()) for m in said), key=len)
    return all(w <= words[-1] for w in words)


def _measures(block: list[GraphText], texts: list[Text], *, lettered: bool) -> Measures:
    """What the panels' values are described as: one thing, one a row, one
    each?  (On the axis of values: x where y holds names; and on a second
    y axis: 2605.17119v1-005's L1 and L3 cache misses.  `lettered`: letters
    alone tell the panels apart, so each row must be described, or none.)"""
    k: Orient = "x" if all(g["y"]["map"]["kind"] == "nominal" and g["x"]["map"]["kind"] != "nominal" for g in block) else "y"
    said = [measure(g, texts, k) for g in block]
    right = {" ".join(t.text.strip() for t in axis_title(g["y2"], texts, 1)) for g in block if "y2" in g} - {""}
    told = set(said) - {""}
    if len(right) > 1 and not _one_wording(right):
        return "each"
    if not told:
        return "none"
    rows: dict[int, list[str]] = {}
    for r, _x, m in sorted(zip(panel_places(block).rows, (g["rect"][0] for g in block), said)):
        rows.setdefault(r, []).append(m)
    # (2304.10304v3-007's three plots of mu, sigma and distance under six of one
    # density; 2607.13438v1-007's three of temperatures over six of mitigators)
    if lettered and (len({any(ms) for ms in rows.values()}) > 1 or len(rows) > 1 and any(any(ms[1:]) and not all(ms) for ms in rows.values())):
        return "mixed"
    if _one_wording(told):
        return "one"
    if all(len(set(ms) - {""}) <= 1 for ms in rows.values()):
        return "a row"
    return "each" if named_apart(said) else "mixed"


_COLUMN_MIN = 3         # columns of a grid, a lattice each: of three panels or more (ab-testing-p-hacking-029: 3)
_MANY = 8               # one panel of eight or more may be unlike the others
_TALL = 0.1             # panels as tall as each other within a tenth (3475716.3475783-007: 0.0)
_KEY_WORDS = 3          # cheyette2024limited-010-12: a legend of three words or more ("Time (ms)", 50, 150, 450)


_SMALL_NAME = 1.02       # letters 1.02 times the tick labels' size or less (ggplot2's strips: 1.0; its titles: 1.5)
_SMALL_MIDDLE = 0.1      # over the panel's middle within 10% of its width (0.05)


def _small_name(g: GraphText, name: str, texts: list[Text]) -> bool:
    """Is a panel's name set as a strip's, over its middle in letters no
    bigger than its tick labels (ggplot2's theme_minimal draws no box
    behind it: pdf-stress seed 21's 640e97ed4bb0)?"""
    size = max((t.size for k in (g["x"], g["y"]) for _v, t in k["labels"]), default=0.0)
    x0, _y0, x1, _y1 = g["rect"]
    return any(t.text.strip() == name and t.size <= _SMALL_NAME * size and abs(mid_x(t.bbox) - (x0 + x1) / 2) <= _SMALL_MIDDLE * (x1 - x0) for t in texts)


def _answers(block: list[GraphText], pairs: list[Pair], told: Told, inside: list[Text], texts: list[Text], *, whole: bool = False) -> Answers:
    """The five questions, asked of one group (`whole`: the panels of a
    figure, wherever they stand)."""
    nc, nr = panel_places(block).size
    lined: Lined = "loose" if whole else "pair" if len(block) == 2 else "line" if min(nc, nr) == 1 else "grid"
    scales: set[Scales] = set()
    if pairs and all_agree(pairs):
        scales.add("both")
    if pairs and all_agree(pairs, "x"):
        scales.add("along")
    if pairs and all(grade(d, a, b, shared_direction(d)) == SHARED for d, a, b in pairs):
        scales.add("declared")
    if one_name_set(block) or all(map(all, map(_kinds, block))):
        scales.add("names")
    if told.way == "sides" and "along" in scales:
        # (a legend's words the same in every plot, three or more)
        keys = [{t.text.strip() for t in texts_inside(g, inside)} - {""} for g in block]
        if len(keys[0]) >= _KEY_WORDS and all(k == keys[0] for k in keys):
            scales.add("one key")
    if told.way == "titles" and all(_small_name(g, told.names[id(g)][0], inside) for g in block):
        scales.add("small names")
    # (one of many may be misread: s41467-018-04494-0-02-3, 1 of 19)
    kinds = [_kinds(g) for g in block]
    alike = max(map(kinds.count, kinds)) >= len(kinds) - (len(kinds) >= _MANY)  # whole numbers
    if told.way == "sides" and (len({g["y"]["map"]["kind"] for g in block}) > 1 or
                                max(height(g["rect"]) for g in block) > (1 + _TALL) * min(height(g["rect"]) for g in block)):
        # (measures of their own, drawn to one pattern: not ReliabilityCompSystems-Networks-447's
        # four of three heights, nor 0307278v2-004's path lengths and clustering, one on a log scale)
        alike = False
    # (untitled charts one over another over the same names stay apart: zheng-phd-129)
    if told.way == "nothing" and nc == 1 and "nominal" in (block[0]["x"]["map"]["kind"], block[0]["y"]["map"]["kind"]):
        alike = False
    return Answers(lined, alike or told.way == "strips", _measures(block, texts, lettered=told.way == "letters" and "both" not in scales), frozenset(scales), told.way, len(block))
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


def _captioned_rows(graphs: list[GraphText], texts: list[Text], page: Page) -> list[Pair]:
    """Rows of low panels under strips (axes.free_space), one over another,
    each over a sub-caption, the letters running on: ("column", the first of
    a row, the first of the next), though their panels stand in no columns
    (Story_Points_Changes_in_Agile-050: "(a) AS" to "(g) XD", nine to
    thirteen panels each)."""
    rows: dict[int, list[GraphText]] = {}
    for box, way, _name in page.axis_facts.free_panels:
        g = next((g for g in graphs if abs(g["rect"][0] - box[0]) <= LEVEL_PT and abs(g["rect"][1] - box[1]) <= LEVEL_PT), None)
        if way == "x" and g is not None:
            rows.setdefault(round(box[1]), []).append(g)
    if len(rows) < 2:
        return []
    ordered = [sorted(rows[y], key=lambda g: g["rect"][0]) for y in sorted(rows, reverse=True)]
    lines = SortedIndex(page_lines(texts, graphs), key=lambda w: mid_y(w.box))
    if letters_under([union_box([g["rect"] for g in row]) for row in ordered], lines, _CENTRED_WIDE, ROW_REACH_EMS) is None:
        return []
    return [("column", a[0], b[0]) for a, b in zip(ordered, ordered[1:])]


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
    """Judge every group of panels on the page (see the module's notes).
    The panels of a lattice are tagged "facet", one grid each; the cells of
    a light-strip grid that is no lattice untagged, each keeping its
    strips' names as `strip_names`."""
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
                  not _stacked_grids(d, a, b, cand))] + _captioned_rows(cand, texts, page)
    # (and two figures side by side whose captions differ by a word)
    n = 0
    paired: set[int] = set()
    for k, a in enumerate(cand):
        for b in cand[k + 1:]:
            if (told := caption_words(a, b, texts)) is not None and _one_style(marks[id(a)], marks[id(b)]) and \
                    not any(a in p or b in p for p in pairs):
                n += 1
                _tag([a, b], Told("strips", {id(a): (told[0], ""), id(b): (told[1], "")}, {}), f"{page.number}.s{n}", None, texts)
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
    # (the tops of marginal histograms over the panels: 2020.01.30.927558.full-029)
    tops = {id(g): m[1] for g in cand if (m := marginal_text(g, g["rect"][3] + 2 * height(g["rect"]), paths_between, over=True)) is not None}
    lines = SortedIndex(page_lines(texts, cand), key=lambda w: mid_y(w.box))

    # (what stands in another panel describes none: 2309.04414v1-003's inset)
    boxes = [g["rect"] for g in cand]
    outside = [t for t in unkeyed if not any(b[0] < mid_x(t.bbox) < b[2] and b[1] < mid_y(t.bbox) < b[3] for b in boxes)]
    # (nor does a title over the panel below describe the x axis over it:
    # pdf-stress seed 27's a3a27b626494, "Panel D" under panel A)
    over: dict[str, list[Box]] = {}
    for g in cand:
        over.setdefault(g["title"], []).append(g["rect"])
    measured = [t for t in outside if not any(r[0] <= mid_x(t.bbox) <= r[2] and mid_y(t.bbox) >= r[3] for r in over.get(t.text.strip(), ()))]
    titled: dict[int, str] = {}     # the panels of lattices named by their titles

    apart: set[frozenset[int]] = set()      # the groups judged, and found to be no lattice

    def judged(block: list[GraphText], *, whole: bool = False, tag: bool = True, part: bool = False) -> bool:
        """Is a group of panels one lattice?  If it is, `tag` it."""
        nonlocal n
        mine = {id(g) for g in block}
        inside: list[Pair] = [("column", block[0], g) for g in block[1:]] if whole else [
            (d, a, b) for d, a, b in pairs if id(a) in mine and id(b) in mine]
        if (captions := own_captions(block, texts)) is not None:
            # (a numbered caption over each: monotonicity-026)
            for g in block:
                g["figure"], g["caption"], _word = captions[id(g)]
            told = Told("strips", {i: (word, "") for i, (_n, _c, word) in captions.items()}, {})
        else:
            told = names_of(block, unkeyed, outside, lines, cand, tops)
        inset = any(h["rect"] != g["rect"] and _within(g["rect"], h["rect"]) for g in block for h in cand)
        # (a row of a grid, of other names than the next, is no chart of its panels' categories: pdf-stress seed 23's f7f2469bb5d9)
        if inset and told.way != "strips" or part and told.way == "categories" or not is_lattice(_answers(block, inside, told, unkeyed, measured, whole=whole)):
            apart.add(frozenset(mine))
            return False
        if not tag:
            return True
        n += 1
        if told.way == "groups" and len({(told.names[id(g)][1], _main_colour(g, paths_between)) for g in block}) == len(block):
            # (told apart by their markers' colours, the legend names them: 2020.01.30.927558.full-029)
            told = told._replace(names={i: ("", y) for i, (_x, y) in told.names.items()})
        if told.way in ("titles", "sub-captions", "letters"):
            titled.update((i, x) for i, (x, _y) in told.names.items())
        _tag(block, told, f"{page.number}.s{n}", coloured_headings(block, texts, paths_between) if told.way == "titles" else None, texts)
        return True

    while blocks:
        block = blocks.pop(0)
        if judged(block):
            continue
        # (the parts of a group that is not one lattice: its grids of
        # strips, else its rows, or its columns)
        at = panel_places(block)
        grids = [searched_grid(g) for g in block]
        keys = [grids] if set(grids) != {None} and len(set(grids)) > 1 else [at.rows, at.cols] if min(at.size) > 1 else []
        for key in keys:
            parts = [[g for g, k in zip(block, key) if k == v] for v in sorted(set(key), key=str)]
            # (pairs, and columns, all or none: 2101.10789-010's right column alone has notes in its plots)
            # (rows of the same names each are a chart each: 2505.02346v1-006, three measures of seven programs)
            same = len({tuple(str(axis_names(g["x"])) for g in p) for p in parts}) == 1
            yes = [len(p) > 1 and judged(p, tag=False, part=not same) for p in parts]
            if key is at.rows:
                # (rows next to each other that are one lattice together: 2304.10304v3-007's A to F over G to I)
                k = 0
                while k + 1 < len(parts):
                    # (not a figure and its copy, the same titles again: stress-pgf-boxed-numbers)
                    if yes[k] and yes[k + 1] and not {g["title"] for g in parts[k] if g["title"]} & {g["title"] for g in parts[k + 1]} and judged(parts[k] + parts[k + 1], tag=False):
                        parts[k:k + 2], yes[k:k + 2] = [parts[k] + parts[k + 1]], [True]
                    else:
                        k += 1
            if any(yes) and (all(yes) and (key is not at.cols or len(parts[0]) >= _COLUMN_MIN) or key is grids or
                             key is at.rows and all(len(p) > 2 for p, y in zip(parts, yes) if y)):
                for p, y in zip(parts, yes):
                    if y:
                        judged(p)
                break
    for figure in by_figure.values():
        panels = _main_panels(figure, cand, outside)
        # (rows named by their titles may join each other, or the panels beside them: ssrn-4650660-015)
        if len({f["grid"] if (f := g.get("facet")) else str(id(g)) for g in panels}) > 1 and panels[0].get("figure") and \
                frozenset(map(id, panels)) not in apart and \
                all(id(g) in titled for g in panels if g.get("facet")) and \
                judged([_as_before(g, titled) for g in panels], whole=True, tag=False):
            for g in panels:
                _as_before(g, titled, put=True)
            judged(panels, whole=True)
        if (inner := _insets(panels, figure)) is not None:
            n += 1
            _tag([g for g in figure if id(g) in inner.names], inner, f"{page.number}.s{n}", None, texts)
    for g in cand:
        if g.get("facet") and not g["facet"]["grid"].startswith(f"{page.number}.s"):
            _untag(g)


_ODD_OF = 5              # a figure of five panels or more may have one unlike the rest (Vul_management_Linux_distrib-025: 6)


def _main_panels(figure: list[GraphText], cand: list[GraphText], texts: list[Text]) -> list[GraphText]:
    """The panels of a figure that may be one lattice: those in no other's
    plot (tbc-146's insets), less one alone whose values are described
    otherwise than all the others' (Vul_management_Linux_distrib-025's box
    plots of a score beside five bar charts of vulnerabilities)."""
    main = [g for g in figure if not any(h["rect"] != g["rect"] and _within(g["rect"], h["rect"]) for h in cand)] or figure
    said = [measure(g, texts, "y") for g in main]
    if len(main) < _ODD_OF or len(set(said)) != 2:    # whole numbers
        return main
    odd = min(set(said), key=said.count)
    return [g for g, d in zip(main, said) if d != odd] if said.count(odd) == 1 and all(said) else main


def _insets(panels: list[GraphText], figure: list[GraphText]) -> Told | None:
    """The plots inside the panels of a lattice, one in each, a lattice as
    well, each named as the panel it is in (tbc-146: a plot in the corner of
    each of four)."""
    grids = {f["grid"] for g in panels if (f := g.get("facet")) is not None}
    if len(grids) != 1 or not all(g.get("facet") for g in panels):
        return None
    names: dict[int, tuple[str, str]] = {}
    for g in panels:
        within = [h for h in figure if h["rect"] != g["rect"] and _within(h["rect"], g["rect"])]
        if len(within) != 1 or within[0].get("facet"):
            return None
        f = g["facet"]
        names[id(within[0])] = ",".join(f.get("x_names", [])), ",".join(f.get("y_names", []))
    inner = [h for h in figure if id(h) in names]
    return Told("titles", names, {}) if len({_kinds(h) for h in inner}) == 1 and len(set(names.values())) == len(names) else None


def _as_before(g: GraphText, titled: dict[int, str], *, put: bool = False) -> GraphText:
    """A panel before it was tagged (`put`: the panel itself, not a copy)."""
    h = g if put else copy(g)
    if id(g) in titled:
        h.pop("facet", None)
        h["title"] = titled[id(g)]
    return h


def _within(inner: Box, outer: Box) -> bool:
    """Does one plot lie inside another?"""
    return outer[0] <= inner[0] and outer[1] <= inner[1] and inner[2] <= outer[2] and inner[3] <= outer[3]


def _main_colour(g: GraphText, paths_between: Callable[[float, float], list[Path]]) -> RGB | None:
    """The colour most paths inside a panel's plot are drawn in."""
    count: dict[RGB, int] = {}
    for p in paths_between(g["rect"][0], g["rect"][2]):
        rgb = p.stroke_rgb if p.stroke else p.fill_rgb
        if rgb is not None and _within(path_bbox(p), g["rect"]):
            count[rgb] = count.get(rgb, 0) + 1
    return max(count, key=lambda c: count[c]) if count else None


def _tag(block: list[GraphText], told: Told, grid: str, groups: dict[int, str] | None, texts: list[Text]) -> None:
    """Tag a lattice's panels as one grid, each with its names."""
    # (one title among panels named by other words is the lattice's own: 2411.16433v1-211's
    # "Inter-model Spearman Correlations"; a strip's name is no title: the lattice is one graph)
    names = {x for x, _y in told.names.values()}
    titles = [g["title"] for g in block if g["title"] and g["title"] not in names]
    title = titles[0] if len(titles) == 1 and told.way == "titles" else ""
    own = told.way in ("titles", "sub-captions", "letters", "sides")
    for g in block:
        x, y = told.names.get(id(g), ("", ""))
        f = g.get("facet")
        # (a grid of strips the graph search found keeps its title: FSE20.EmpiricalLaw-004)
        g["facet"] = {"grid": grid, "names": [n for n in (x, y) if n], "title": f["title"] if f is not None else "",
                      "x_names": [x] if x else [], "y_names": [y] if y else [],
                      "x_group": (groups or told.groups).get(id(g), f.get("x_group", "") if f is not None else "")}
        if told.way == "descriptions":
            g["facet"]["axis_titles"] = ("", panel_description(g, texts, "y"))
        if f is None and (told.way != "nothing" or len(titles) > 1):
            g["title"] = title or (x if own else "")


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
