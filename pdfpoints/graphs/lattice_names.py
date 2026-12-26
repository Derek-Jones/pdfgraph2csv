"""What tells the panels of a lattice apart (graphs.lattice): strips,
letters, headings, titles, descriptions, or their places alone."""

from __future__ import annotations

import re
from typing import Callable, NamedTuple

from ..geometry import height, mid_x, mid_y, path_bbox, width
from ..model import Axis, GraphText, Path, Text, is_nominal
from ..panel_grid import Arrangement, ranks
from ..text.axis_ends import end_texts
from .facets import category_names
from .lattice_pairs import (
    BY_COLOUR,
    LEVEL_PT,
    SHARED,
    Pair,
    all_agree,
    axis_names,
    both_numbered,
    grade,
    is_facet,
    marginal_text,
    one_name_set,
    outer_scale,
    panel_description,
    panel_places,
    searched_grid,
    shared_direction,
    strip_pair,
)
from .nongraphs import texts_inside
from .panel_headings import (
    headings_above,
    lines_over_rows,
    names_of_row_above,
    own_captions,
    paired_headings,
    row_lines,
)

_CORNER_LINES = 1.5      # a panel's corner name: its foot within 1.5 of its size over the plot (J3-009)
_CORNER_LEFT_FRAC = 0.35  # starting from 0.35 of the plot's width left of it, over its y labels (J3-009: 0.3)
_CORNER_SAME_PT = 1.5    # at one place on every panel of a block, within 1.5 pt (J3-009)
_DESCRIBED_MIN = 2       # described panels: two rows and two columns or more (dpqv-049)
_X_LABELS_MIN = 2        # 2612.26678v1-016: panels labelled along x, two labels or more (5)
_MARGIN_REACH_EMS = 6.0  # 2610.03095v1-019: a row's turned name ending within 6 of its size left of the row (5.6: 30 pt at 5.4 pt)
_MARGIN_CENTRE_FRAC = 0.25  # 2610.03095v1-019: centred on the row within a quarter of its height (0.0)
_ALIKE_FRAC = 0.05       # 2612.26678v1-016: panels of one size, within 5% (0.01)
_GAP_TITLE_EMS = 2.5     # a panel's title: its foot within 2.5 of its size over the plot (RAPL_in_Action_Experiences-022: 0.5)
_GAP_TITLE_CENTRE = 0.25  # centred on the panel within a quarter of its width (SciCompMATLAB-Octave-379)


def _tick_values(a: Axis) -> list[float]:
    """The values of a number axis's labels, in order ([] for a category
    axis)."""
    return [] if is_nominal(a) else sorted(float(v) for (_c, v), _t in a.get("labels") or ())


def _same_x_labels(g: GraphText, h: GraphText) -> bool:
    """Do two graphs' x labels read the same values, or the same names (the
    user's 2612.26678v1-016: panels on "the same x and y axis values")?"""
    return _tick_values(g["x"]) == _tick_values(h["x"]) and axis_names(g["x"]) == axis_names(h["x"])


def _declared(pairs: list[Pair]) -> bool:
    """Is every pair SHARED along its direction - the plotting tool labelled
    the outer panels only (matplotlib's sharex and sharey, an R lattice)?"""
    return all(grade(d, a, b, shared_direction(d)) == SHARED for d, a, b in pairs)


def _row_pairs(pairs: list[Pair]) -> list[Pair]:
    return [p for p in pairs if p[0] == "row"]


def _corner_names(block: list[GraphText], texts: list[Text]) -> dict[int, str] | None:
    """The names set over the left part of every panel's plot, just above
    it (the line nearest the plot's top, its foot within 1.5 of its size),
    each at one place relative to its panel (within 1.5 pt), all different:
    {id(panel): name}, or None."""
    out: dict[int, str] = {}
    places: list[tuple[float, float]] = []
    for g in block:
        x0, _y0, x1, y1 = g["rect"]
        # (not the y axis's description over its top, beside a title of the
        # panel's own: 2001.10488v4-210's "MS(4)" and "MS(3)" - text.axis_ends;
        # untitled, a name there is the panel's: J3-009's Android ... Overall)
        ends = {id(t) for t in end_texts(g["y"], texts)} if g.get("title") else set()
        over = [t for t in texts if t.text.strip() and not t.rotated and id(t) not in ends and
                0 <= t.bbox[1] - y1 <= _CORNER_LINES * t.size and
                x0 - _CORNER_LEFT_FRAC * (x1 - x0) <= t.bbox[0] <= x0 + 0.25 * (x1 - x0)]
        if not over:
            return None
        foot = min(t.bbox[1] for t in over)
        line = sorted((t for t in texts if t.text.strip() and abs(t.bbox[1] - foot) <= 1.0 and
                       x0 - _CORNER_LEFT_FRAC * (x1 - x0) <= t.bbox[0] <= x1), key=lambda t: t.bbox[0])
        out[id(g)] = " ".join(t.text.strip() for t in line)
        places.append((line[0].bbox[0] - x0, foot - y1))
    if not _named_apart(list(out.values())) or any(abs(p[0] - places[0][0]) > _CORNER_SAME_PT or
                                                 abs(p[1] - places[0][1]) > _CORNER_SAME_PT for p in places):
        return None
    return out


_LETTER_RE = re.compile(r"^\(?([A-Za-z])[.)]?$")
_LETTER_LEFT_FRAC = 0.5   # 2309.04414v1-003: a panel's letter starting within half the plot's width left of it (0.35)
_LETTER_LEVEL_EMS = 1.5   # its middle within 1.5 of its size of the plot's top (-0.03)
_LETTER_SAME_PT = 1.5     # at one place on every panel within 1.5 pt (0.0)
_LETTER_LOOSE_PT = 3.0    # or, the panels of each column described alike along x, 3 pt (Complex networks_Principles methods apps-181: 2.5;
# 1209.1411v2-013's four measures, each against its own variable, stay apart)
_LETTER_PANELS = 3        # three lettered panels or more (2309.04414v1-003: 4; cheyette2024limited-008's (b) and (c), two plots, stay apart)


def _panel_letters(block: list[GraphText], texts: list[Text]) -> dict[int, str] | None:
    """The letters naming a block's panels: a letter alone ("A.", "(b)",
    "c)") beside or over each panel's top left corner - from half the
    plot's width left of it to its left quarter, its middle within 1.5 of
    its size of the plot's top - at one place on every panel (within 1.5
    pt), the letters running on in reading order (A, B, C ...), the panels
    of one size and one kind of y scale: {id(panel): letter}, or None
    (2309.04414v1-003's A. to D. over four histograms, each on scales of
    its own, the user's one lattice; two lettered panels are as often two
    plots of their own - cheyette2024limited-008's (b) and (c), their
    series by exposure time and by trial kind)."""
    if len(block) < _LETTER_PANELS or not _alike(block) or len({g["y"]["map"]["kind"] for g in block}) != 1:
        return None
    out: dict[int, str] = {}
    places: list[tuple[float, float]] = []
    for g in block:
        x0, _y0, x1, y1 = g["rect"]
        w = x1 - x0
        cands = [t for t in texts if not t.rotated and _LETTER_RE.match(t.text.strip()) and
                 x0 - _LETTER_LEFT_FRAC * w <= t.bbox[0] <= x0 + 0.25 * w and
                 abs(mid_y(t.bbox) - y1) <= _LETTER_LEVEL_EMS * t.size]
        if len(cands) != 1:
            return None
        t = cands[0]
        out[id(g)] = t.text.strip()
        places.append((t.bbox[0] - x0, mid_y(t.bbox) - y1))
    cols: dict[int, set[str]] = {}
    for g, c in zip(block, panel_places(block).cols):
        cols.setdefault(c, set()).add(panel_description(g, texts, "x"))
    same = _LETTER_LOOSE_PT if len(cols) < len(block) and all(len(d) == 1 and "" not in d for d in cols.values()) else _LETTER_SAME_PT
    letters = [(m.group(1).lower() if (m := _LETTER_RE.match(out[id(g)])) else "") for g in block]
    if any(abs(p[0] - places[0][0]) > same or abs(p[1] - places[0][1]) > same for p in places) or \
            any(ord(b) - ord(a) != 1 for a, b in zip(letters, letters[1:])):
        return None
    return out


def _margin_names(block: list[GraphText], texts: list[Text]) -> dict[int, tuple[str, str]] | None:
    """The names of a grid's columns and rows set in its margins, with no
    strips: a full grid of two rows and two columns or more, the top row's
    panels titled, all different, the other rows untitled, and beside each
    row, ending left of its first panel within 6 of its size, a turned name (no
    number) centred on the row within a quarter of its height, the
    outermost there, all different: {id(panel): (its column's name, its
    row's name)}, or None (the user's 2610.03095v1-019: sixteen heat maps,
    the judges named over the columns, the peers turned at the left of the
    rows, Judge and Peer over all)."""
    grid = _full_grid(block)
    if grid is None:
        return None
    cols, rows = grid
    nc, nr = len(set(cols)), len(set(rows))
    top = {c: g["title"] for g, c, r in zip(block, cols, rows) if r == 1}
    if not all(top.values()) or len(set(top.values())) != nc or \
            any(g.get("title") for g, r in zip(block, rows) if r != 1):
        return None
    side: dict[int, str] = {}
    for r in range(1, nr + 1):
        first = min((g for g, rr in zip(block, rows) if rr == r), key=lambda g: g["rect"][0])
        x0, y0, _x1, y1 = first["rect"]
        h, cy = y1 - y0, 0.5 * (y0 + y1)
        names = [t for t in texts if t.text.strip() and t.value is None and
                 height(t.bbox) > width(t.bbox) and t.bbox[2] <= x0 and
                 x0 - t.bbox[2] <= _MARGIN_REACH_EMS * t.size and
                 abs(mid_y(t.bbox) - cy) <= _MARGIN_CENTRE_FRAC * h]
        if not names:
            return None
        side[r] = min(names, key=lambda t: t.bbox[0]).text.strip()
    if len(set(side.values())) != nr:
        return None
    return {id(g): (top[c], side[r]) for g, c, r in zip(block, cols, rows)}


def _column_heads(block: list[GraphText]) -> dict[int, str] | None:
    """The names of a full grid's columns from the titles of its top row
    (all different; the other rows untitled): {id(panel): its column's
    name}, or None."""
    grid = _full_grid(block)
    if grid is None:
        return None
    cols, rows = grid
    top = {c: g["title"] for g, c, r in zip(block, cols, rows) if r == 1}
    if not _named_apart(list(top.values())) or any(g.get("title") for g, r in zip(block, rows) if r != 1):
        return None
    return {id(g): top[c] for g, c in zip(block, cols)}


_HEAD_REACH_EMS = 2.0     # 2609.37725v1-026: a row's heading within 2 of its size over the row (0.53)
_HEAD_CENTRE_FRAC = 0.15  # centred on the row within 15% of its width (0.02)
_HEAD_COL_EMS = 3.0       # a column's name within 3 of its size over the heading (1.15)
_HEAD_COL_CENTRE = 0.25   # centred on its column within a quarter of its width


def _row_headings(block: list[GraphText], texts: list[Text]) -> dict[int, tuple[str, str]] | None:
    """The names of a full grid's rows set as headings across them, each
    just over its row, centred on it and wider than a panel, all
    different - and of its columns, if names stand centred over each
    column of the top row above its heading: {id(panel): (column name or
    "", row heading)}, or None (2609.37725v1-026's "Assisted evolution:
    ..." and "Self-evolution: ..." over the two rows of four, the tasks
    Needle Retention ... Log Triage over the columns)."""
    grid = _full_grid(block)
    if grid is None:
        return None
    cols, rows = grid
    heads: dict[int, Text] = {}
    for r in set(rows):
        row = [g for g, rr in zip(block, rows) if rr == r]
        rx0, rx1 = min(g["rect"][0] for g in row), max(g["rect"][2] for g in row)
        top = max(g["rect"][3] for g in row)
        pw = min(width(g["rect"]) for g in row)
        over = [t for t in texts if t.text.strip() and not t.rotated and t.value is None and
                0 <= t.bbox[1] - top <= _HEAD_REACH_EMS * t.size and
                abs(mid_x(t.bbox) - 0.5 * (rx0 + rx1)) <= _HEAD_CENTRE_FRAC * (rx1 - rx0) and
                width(t.bbox) > pw]
        if not over:
            return None
        heads[r] = min(over, key=lambda t: t.bbox[1])
    names = {r: t.text.strip() for r, t in heads.items()}
    if len(set(names.values())) != len(names):
        return None
    first = min(set(rows))
    h = heads[first]
    col_names: dict[int, str] = {}
    for g, c, r in zip(block, cols, rows):
        if r != first:
            continue
        cx, w = mid_x(g["rect"]), width(g["rect"])
        over = [t for t in texts if t.text.strip() and not t.rotated and t.value is None and
                0 <= t.bbox[1] - h.bbox[3] <= _HEAD_COL_EMS * t.size and
                abs(mid_x(t.bbox) - cx) <= _HEAD_COL_CENTRE * w]
        if over:
            col_names[c] = min(over, key=lambda t: t.bbox[1]).text.strip()
    if len(col_names) != len(set(cols)) or len(set(col_names.values())) != len(col_names):
        col_names = {}
    return {id(g): (col_names.get(c, ""), names[r]) for g, c, r in zip(block, cols, rows)}


_GROUP_PANELS_MIN = 2     # panels under one heading: two or more (2020.01.30.927558.full-029: 3)
_GROUP_HEAD_EMS = 2.0     # the heading's foot within 2 of its size over the panels, or their marginal histograms (0.0)
_GROUP_CENTRE_FRAC = 0.15  # centred on them within 15% of their width (0.03)


def _main_colour(g: GraphText, paths_between: Callable[[float, float], list[Path]]) -> tuple[float, ...] | None:
    """The colour most paths inside a panel's plot are drawn in."""
    x0, y0, x1, y1 = g["rect"]
    count: dict[tuple[float, ...], int] = {}
    for p in paths_between(x0, x1):
        b = path_bbox(p)
        rgb = p.stroke_rgb if p.stroke else p.fill_rgb
        if rgb is not None and x0 <= b[0] and b[2] <= x1 and y0 <= b[1] and b[3] <= y1:
            count[tuple(rgb)] = count.get(tuple(rgb), 0) + 1
    return max(count, key=lambda c: count[c]) if count else None


_GROUP_ROWS_MIN = 2   # 2609.19924v1-0017: groups under headings in two rows or more (2020.01.30.927558.full-029: 4)


def _group_headings(block: list[GraphText], texts: list[Text],
                    paths_between: Callable[[float, float], list[Path]]) -> dict[int, tuple[str, str]] | None:
    """The names of a block's panels standing in groups under one heading
    each: in every row, runs of two panels or more, as many in each, the
    first with y labels of its own and the others reading them from it,
    and over each run - over its marginal histograms, when it has them -
    a line of words centred on it, all the headings different: {id(panel):
    (its place in its group, the heading)}, or None (2020.01.30.927558.
    full-029's eight groups "E1, S1" ... "E8, S1" of three scatter plots,
    two groups a row).  Not panels each with a title of its own, the
    middle one's centred on its row (2612.13254v1-029, 2020.01.30.927558.
    full-012), nor one row alone (2609.19924v1-0017's "Execution 1" over
    a forward and a backward pass, each on its own x scale)."""
    rows = panel_places(block).rows
    if len(set(rows)) < _GROUP_ROWS_MIN or _named_apart(_titles(block)):
        return None
    groups: list[list[GraphText]] = []
    for r in sorted(set(rows)):
        run: list[GraphText] = []
        for g in sorted((g for g, rr in zip(block, rows) if rr == r), key=lambda g: g["rect"][0]):
            if run and outer_scale(g, "y"):
                run.append(g)
            else:
                run = [g]
                groups.append(run)
    if len(groups) < 2 or len(groups[0]) < _GROUP_PANELS_MIN or len({len(run) for run in groups}) != 1:
        return None
    out: dict[int, tuple[str, str]] = {}
    heads = []
    for run in groups:
        x0, x1 = run[0]["rect"][0], run[-1]["rect"][2]
        top = max(g["rect"][3] for g in run)
        over = [m[1] for g in run if (m := marginal_text(g, top + 2 * height(g["rect"]), paths_between, over=True)) is not None]
        names = [t for t in texts if t.text.strip() and not t.rotated and t.value is None and
                 abs(mid_x(t.bbox) - 0.5 * (x0 + x1)) <= _GROUP_CENTRE_FRAC * (x1 - x0) and
                 any(-t.size <= t.bbox[1] - f <= _GROUP_HEAD_EMS * t.size for f in [top, *over]) and
                 t.bbox[1] >= top]
        if not names:
            return None
        head = min(names, key=lambda t: t.bbox[1]).text.strip()
        heads.append(head)
        # (told apart by their markers' colours, the legend names them)
        looks = [_main_colour(g, paths_between) for g in run]
        for k, g in enumerate(run, 1):
            out[id(g)] = ("" if len(set(looks)) == len(run) else str(k), head)
    return out if _named_apart(heads) else None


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
    if len(set(panel_places(block).cols)) < _DESCRIBED_MIN or \
            len(set(ranks([g["rect"][1] for g in block], LEVEL_PT))) < _DESCRIBED_MIN:
        return None
    descs = [panel_description(g, texts, "x") for g in block]
    out: dict[int, str] = {}
    for g in block:
        x0, _y0, x1, y1 = g["rect"]
        w, cx = x1 - x0, 0.5 * (x0 + x1)
        over = [t for t in texts if t.text.strip() and not t.rotated and t.value is None and
                -0.5 <= t.bbox[1] - y1 <= _GAP_TITLE_EMS * t.size and
                x0 - _GAP_TITLE_CENTRE * w <= mid_x(t.bbox) <= x1 + _GAP_TITLE_CENTRE * w]
        if not over:
            return None
        # (the line by its largest words: a subscript stands lower -
        # SciCompMATLAB-Octave-379's "phi_k")
        foot = min(t.bbox[1] for t in over)
        main = max((t for t in over if t.bbox[1] - foot <= t.size),
                   key=lambda t: t.size)
        mb = main.bbox
        line = sorted((t for t in texts if t.text.strip() and not t.rotated and
                       min(t.bbox[3], mb[3]) - max(t.bbox[1], mb[1]) >=
                       0.5 * min(t.bbox[3] - t.bbox[1], mb[3] - mb[1]) and
                       x0 - _GAP_TITLE_CENTRE * w <= t.bbox[0] and t.bbox[2] <= x1 + _GAP_TITLE_CENTRE * w),
                      key=lambda t: t.bbox[0])
        if not line or abs(0.5 * (line[0].bbox[0] + line[-1].bbox[2]) - cx) > _GAP_TITLE_CENTRE * w:
            return None
        out[id(g)] = " ".join(t.text.strip() for t in line)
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


def _titles(block: list[GraphText]) -> list[str]:
    return [g["title"] for g in block]


def _named_apart(names: list[str]) -> bool:
    """Is every panel named, each by a name of its own?"""
    return all(names) and len(set(names)) == len(names)


def _alike(block: list[GraphText]) -> bool:
    """Are the panels of one size (within 5%)?"""
    w0, h0 = width(block[0]["rect"]), height(block[0]["rect"])
    return all(abs(width(g["rect"]) - w0) <= _ALIKE_FRAC * w0 and abs(height(g["rect"]) - h0) <= _ALIKE_FRAC * h0
               for g in block)


def _x_labelled(block: list[GraphText]) -> bool:
    """Is each panel labelled along x (two labels or more)?"""
    return all(len(g["x"].get("labels") or ()) >= _X_LABELS_MIN for g in block)


def _full_grid(block: list[GraphText]) -> Arrangement | None:
    """The columns and rows of a full grid - two rows and two columns or
    more, every place filled once - or None."""
    at = panel_places(block)
    return at if at.full(_DESCRIBED_MIN) else None


def _stacked_titles(block: list[GraphText], pairs: list[Pair], inset: bool) -> bool:
    """Titles over panels of number y scales in rows (stacked rows too),
    each after the first in its row reading the y scale of the one before,
    on the same x values (or the same category names): the user's
    2612.26678v1-016, (a) and (b) scatter plots side by side, (b)
    unlabelled on y (two titled charts each labelled on y stay apart);
    2512.09742v1-059's four bar charts of five triggers each; the user's
    2020.01.30.927558.full-023, two rows of titled bar charts, each row on
    the y scale at its left.  Panels of one size, none inside another
    graph's plot (log-inset's two titled insets side by side in plot (b)
    stay apart), each labelled along x (2020-023's bar charts, their x
    ticks numbered 1 to 8 with no labels, stayed apart before the user's
    ruling)."""
    rows = _row_pairs(pairs)
    return bool(rows) and not inset and all(grade(d, a, b, "y") == SHARED for d, a, b in rows) and \
        all(g["y"]["map"]["kind"] != "nominal" for g in block) and _alike(block) and _x_labelled(block) and \
        _named_apart(_titles(block)) and all(_same_x_labels(a, b) for _d, a, b in pairs)


def _numbers(block: list[GraphText], pairs: list[Pair]) -> bool:
    """Untitled panels side by side, of one category axis or of number
    scales, the outer ones labelled only (matplotlib's sharex and sharey -
    pdf-stress bundle of 2026-12-16, seed 13, d9a8931d4ac7's 2 x 2 bar
    panels, one graph numbered 1 ... 4; the user, 2026-12-19: so too
    mpl-combo-grid-slanted's 2 x 2 number panels, a lattice making fewer
    files of one dataset); a column of them alone stays apart
    (zheng-phd-129's three stacked R panels)."""
    # (heat maps too, side by side on one category axis each way, the row
    # names at the left of the first only: the user's 2401.16228v1-005,
    # "a lattice" of its two maps; panels with category names of their
    # own on each y axis stay apart)
    shared_rows = block[0]["y"]["map"]["kind"] == "nominal" and all(g["y"] is block[0]["y"] for g in block) and \
        _one_category_axis(block)
    # (one y axis object for all, the row names drawn once: declared shared)
    # (or stacked in a column, the x scale labelled under the bottom one
    # only, on a number scale: the user's Complex_networks_Principles_
    # methods_apps-363, two panels on one x scale "can be treated as a
    # lattice plot")
    # (or a grid whose rows share their y scale, labelled left of the first
    # column only, each panel labelled its own x scale, the same in every
    # row: the user's Francis_Carver_Thesis-181, four rows of two)
    rows_declared = any(d == "row" for d, _a, _b in pairs) and any(d == "column" for d, _a, _b in pairs) and \
        _declared(_row_pairs(pairs))
    # (a column alone on a category axis stays apart: zheng-phd-129)
    column = any(d == "column" for d, _a, _b in pairs) and all(g["x"]["map"]["kind"] != "nominal" for g in block)
    return (any(d == "row" for d, _a, _b in pairs) or column) and (_declared(pairs) or shared_rows or rows_declared) and \
        all_agree(pairs) and \
        (_one_category_axis(block) or all(both_numbered(g) for g in block)) and \
        (shared_rows or all(g["y"]["map"]["kind"] != "nominal" for g in block)) and not any(_titles(block))


def _stacked_measures(block: list[GraphText], texts: list[Text]) -> dict[int, str] | None:
    """Panels one over another on one row of category names, drawn once
    under the lowest, each its own number scale and its own y description,
    all different: {id(panel): description} (the user's 2355585.2355594-
    011: "Speedup" and "Fraction" violins of 32 programs, "each set of
    violin plots has a description on the y-axis.  This can be treated as
    a lattice plot"); or None.  Untitled, in one column."""
    x = block[0]["x"]
    if x["map"]["kind"] != "nominal" or any(g["x"] is not x or g["y"]["map"]["kind"] == "nominal" for g in block) or \
            any(_titles(block)) or any(strip_pair(g) for g in block) or len(set(panel_places(block).cols)) > 1:
        return None
    names = {id(g): panel_description(g, texts, "y") for g in block}
    return names if _named_apart(list(names.values())) else None


_LEGEND_WORDS_MIN = 3   # cheyette2024limited-010-12: a legend's words the same in every plot, three or more ("Time (ms)", 50, 150, 450)


def _one_legend(block: list[GraphText], pairs: list[Pair], texts: list[Text]) -> dict[int, str] | None:
    """Panels side by side, or in a full grid, of one size, on one x scale of numbers with one
    x description, each with its own y description, the same legend
    repeated in every plot: {id(panel): y description} (the user's
    cheyette2024limited-010-12: "Mean estimate" and "Standard deviation"
    by "Time (ms)", 50, 150 and 450, "could be treated as a lattice plot";
    Rodrigues_PhD-169: three rows of two, "Exec. Time: BT benchmark" ...);
    or None (not cheyette2024limited-011's (c) and (d), each with a legend
    of its own; nor titled panels of different measures, 2604.19400v1-015's
    "(a) Precision ..." and "(b) F1-score ...")."""
    if any(t and not _LETTER_RE.match(t.strip()) for t in _titles(block)) or \
            len(set(panel_places(block).rows)) > 1 and _full_grid(block) is None or not all(both_numbered(g) for g in block) or \
            not _alike(block) or not all_agree(pairs, "x"):
        return None
    x_words = {panel_description(g, texts, "x") for g in block}
    names = {id(g): panel_description(g, texts, "y") for g in block}
    inside = [{t.text.strip() for t in texts_inside(g, texts)} - {""} for g in block]
    if len(x_words) != 1 or "" in x_words or not _named_apart(list(names.values())) or \
            len(inside[0]) < _LEGEND_WORDS_MIN or any(w != inside[0] for w in inside):
        return None
    return names


def _one_category_axis(block: list[GraphText]) -> bool:
    """Is every panel's x axis the same two category names or more?"""
    return all(len(category_names(g)) >= 2 and category_names(g) == category_names(block[0]) for g in block)


def _titled_one_scale(block: list[GraphText], pairs: list[Pair], texts: list[Text], inset: bool) -> bool:
    """Is every panel titled, all different, on one scale in x and in y
    (shared or repeated), none inside another graph's plot?  The user,
    2026-12-19: titled charts on the same scales are one lattice, two of
    them too ("creating a lattice plot reduces the number of csv files
    associated with a particular dataset") - 2403.16218v4-016's two
    grouped bar charts, 2612.13254v1-029's 2 x 3 grid (the top row
    without x numbers), GLM-in-R-book-045's three scatter plots,
    2001.10488v4-210's four Mathematica panels.  Insets stay apart
    (log-inset's two titled insets in plot (b)), and so do panels of
    different measures, their y descriptions different (61676858-74's
    "GS vs Simulation" and "GS", each with its legend of b values)."""
    return bool(pairs) and not inset and _named_apart(_titles(block)) and all_agree(pairs) and \
        len({panel_description(g, texts, "y") for g in block} - {""}) <= 1


def _titled_measures(block: list[GraphText], pairs: list[Pair], texts: list[Text], inset: bool) -> bool:
    """Titled panels side by side of one size and one figure, on the same
    scales both ways with one x description, nothing written in any: two
    measures of the same categories, each described on its own y axis (the
    user's s10664-023-10339-2-019, "(a) string similarity" and "(b)
    semantic similarity", "two box plots that could be treated as a
    lattice plot").  Panels with words in them may each have a legend of
    its own (61676858-74)."""
    # (a subfigure's title under its plot is read with the description)
    xs = {panel_description(g, texts, "x").replace(g["title"], "").strip() for g in block}
    return bool(pairs) and not inset and all(d == "row" for d, _a, _b in pairs) and _named_apart(_titles(block)) and \
        all_agree(pairs) and _alike(block) and len({g.get("figure") for g in block}) == 1 and bool(block[0].get("figure")) and \
        len(xs) == 1 and "" not in xs and \
        not any(texts_inside(g, texts) for g in block)


_FREE_TITLED_MIN = 6   # titled panels on y scales of their own: six or more (technology-and-development-exploration-data-035: 28 and 6)


_SUBFIGURE_RE = re.compile(r"\s*\(?[a-z]\)")


def _titled_free_y(block: list[GraphText], pairs: list[Pair], texts: list[Text], inset: bool) -> bool:
    """Six panels or more of one size, each titled, all different, on one
    x scale of numbers and each its own y scale of numbers, one y
    description at most, none inside another graph's plot: ggplot2's
    facet_wrap(scales = "free_y") with titles for strips (the user's
    technology-and-development-exploration-data-035: 28 technologies
    against income, and six more in a row, "a lattice").  Not titles that
    begin with a letter in brackets, "(a) GCC": subfigures, each a graph
    of its own scale (2308.04748-008, 10.5445IR1000121285-038)."""
    if any(_SUBFIGURE_RE.match(str(t)) for t in _titles(block)):
        return False
    return len(block) >= _FREE_TITLED_MIN and bool(pairs) and not inset and _named_apart(_titles(block)) and \
        all(both_numbered(g) for g in block) and _alike(block) and all_agree(pairs, "x") and \
        len({panel_description(g, texts, "y") for g in block} - {""}) <= 1


def _titled_outer_names(block: list[GraphText], texts: list[Text], inset: bool) -> bool:
    """A full grid of titled panels of one size, number scales of one kind
    along x, the y description set beside the first column's panels only,
    the same for each: it serves the rows, whatever range each panel shows
    (the user's Maj-Petr_PhD-071: ggplot2 histograms of "C++", "Python",
    "Java" and "JavaScript", "% of projects" at the left of each row).
    Not subfigures, "(a) GCC", nor insets."""
    grid = _full_grid(block)
    if grid is None or inset or not all(both_numbered(g) for g in block) or not _alike(block) or \
            not _named_apart(_titles(block)) or any(_SUBFIGURE_RE.match(str(t)) for t in _titles(block)):
        return False
    # (and every scale from one first value: 0609184v2-003's six viruses, x
    # from 0 or 20, stay graphs of their own)
    for g in block:
        for a, b in ((g["x"], block[0]["x"]), (g["y"], block[0]["y"])):
            va, vb = ([v for (_c, v), _t in q.get("labels") or ()] for q in (a, b))
            if not va or not vb or va[0] != vb[0]:
                return False
    m0 = block[0]["x"]["map"]
    if any(g["x"]["map"]["kind"] != m0["kind"] or g["x"]["map"].get("fn") != m0.get("fn") for g in block):
        return False
    names = [panel_description(g, texts, "y") for g in block]
    return bool(names[0]) and all(n == (names[0] if c == 1 else "") for c, n in zip(grid[0], names)) and \
        len({panel_description(g, texts, "x") for g in block} - {"", *_titles(block)}) <= 1


_SERVED_MIN = 6      # six panels or more, three rows or more served by the labels at their start (JSS2023_microservice_evolution-011: 11, 4)
_SERVED_ROWS = 3


def _titled_served_rows(block: list[GraphText], pairs: list[Pair], texts: list[Text], inset: bool) -> bool:
    """Titled panels of one size, subfigures "(a) S01" too, in rows whose
    numbers are written beside the first panel only, all rows on one y
    scale with one description, each panel on an x scale of its own of one
    kind with one description for all at most (the user's JSS2023_microservice_
    evolution-011: eleven systems' shares of three kinds of change, 0 to
    100%, each over its own years, "could be treated as a lattice")."""
    rows: dict[int, list[GraphText]] = {}
    for g in block:
        rows.setdefault(round(g["rect"][1]), []).append(g)
    if len(block) < _SERVED_MIN or len(rows) < _SERVED_ROWS or not pairs or inset or not _named_apart(_titles(block)) or \
            not all(both_numbered(g) for g in block) or not _alike(block) or not all(all_agree([p], "y") for p in pairs):
        return False
    if any(len(row) < 2 or len({tuple(sorted(id(t) for _v, t in g["y"].get("labels") or ())) for g in row}) != 1 for row in rows.values()):
        return False
    m0 = block[0]["x"]["map"]
    return all(g["x"]["map"]["kind"] == m0["kind"] for g in block) and \
        len({panel_description(g, texts, "x") for g in block} - {"", *_titles(block)}) <= 1 and \
        len({panel_description(g, texts, "y") for g in block} - {""}) == 1


def _titled_rows(block: list[GraphText], pairs: list[Pair], texts: list[Text], inset: bool) -> bool:
    """A full grid of titled panels of one size on one x scale of numbers,
    each its own y scale of numbers, a y description at the start of every
    row, none beside the others, not all the same: each names its row's
    measure (the user's 21584_ProofOptimizer_Training_-007: "Proof Length"
    and "% Reduction", each for miniF2F and for Putnam, "can be treated as
    a lattice plot").  Not subfigures, "(a) GCC", nor insets."""
    grid = _full_grid(block)
    if grid is None or inset or not pairs or not all(both_numbered(g) for g in block) or not _alike(block) or \
            not _named_apart(_titles(block)) or any(_SUBFIGURE_RE.match(str(t)) for t in _titles(block)) or not all_agree(pairs, "x"):
        return False
    names = [panel_description(g, texts, "y") for g in block]
    return all(bool(n) == (c == 1) for c, n in zip(grid[0], names)) and len(set(names) - {""}) >= _DESCRIBED_MIN


_FREE_BOTH_MIN = 8   # titled panels on scales of their own both ways: eight or more (technology-and-development-exploration-data-034: 12 and 22)
_FREE_BOTH_COLUMNS = 3  # in three columns or more (4)


_FREE_BOTH_TALL = 0.1   # as tall as each other within a tenth: each to its own highest tick (0.06)


def _spread(vals: list[float]) -> float:
    """The range of the values over their least."""
    return (max(vals) - min(vals)) / max(min(vals), 1e-9)


def _titled_free_both(block: list[GraphText], texts: list[Text], inset: bool) -> bool:
    """Eight titled panels or more of one size, in three columns or more
    and two rows or more, number scales of their own both ways, no
    description of its own beside any (one may serve all): ggplot2's
    facet_wrap(scales = "free") with titles for strips (the user's
    technology-and-development-exploration-data-034: sets (a) to (d), 12
    and 22 technologies' mean adoption over the years with its band,
    "each be treated as a lattice graph").  Not subfigures, nor insets."""
    if len(block) < _FREE_BOTH_MIN or inset or not _named_apart(_titles(block)) or \
            any(_SUBFIGURE_RE.match(str(t)) for t in _titles(block)) or not all(both_numbered(g) for g in block) or \
            _spread([width(g["rect"]) for g in block]) > _ALIKE_FRAC or _spread([height(g["rect"]) for g in block]) > _FREE_BOTH_TALL:
        return False
    cols = panel_places(block).cols
    rows = panel_places(block).rows
    titles = set(" ".join(_titles(block)).split())
    # (under a panel, the lines of the next row's titles; no.ntnu_inspera_
    # 146721987_149459097-060's "raise" and "try" beside each of ten are its own)
    named = [n for g in block if (n := panel_description(g, texts, "x")) and not set(n.split()) <= titles]
    named += [n for g in block if (n := panel_description(g, texts, "y"))]
    return len(set(cols)) >= _FREE_BOTH_COLUMNS and len(set(rows)) >= _DESCRIBED_MIN and len(named) <= 1


def _described(block: list[GraphText], pairs: list[Pair], texts: list[Text]) -> dict[int, tuple[str, str]] | None:
    """The descriptions of a lattice of described panels (two rows and two
    columns or more, untitled, unnamed by strips, of one figure; each
    panel an x description of its own, the x descriptions not all the
    same, one y description for all): {id(panel): (x, y)}, or None
    (dpqv-049; the user asked for one lattice, its x descriptions as top
    x labels).  With no y description beside each - one for them all, at
    the left of the grid - the panels must be on one scale each way and
    each described differently (Teaching-disciplined-softdev-012: "PSP
    Level 0" ... "PSP Level 3" under four histograms)."""
    if any(g.get("title") or strip_pair(g) for g in block) or len({g.get("figure") for g in block}) != 1:
        return None
    cols = panel_places(block).cols
    rows = ranks([g["rect"][1] for g in block], LEVEL_PT)
    # (every row and column two panels or more: a lattice, not a scatter
    # of plots - Memory_systems_cacheDRAMdisk-051's two bar charts, their
    # tops 0.9 pt apart, one row)
    if len(set(cols)) < _DESCRIBED_MIN or len(set(rows)) < _DESCRIBED_MIN or \
            any(cols.count(c) < _DESCRIBED_MIN for c in cols) or any(rows.count(r) < _DESCRIBED_MIN for r in rows):
        return None
    out = {id(g): (panel_description(g, texts, "x"), panel_description(g, texts, "y")) for g in block}
    if any(not x for x, _y in out.values()) or len({y for _x, y in out.values()}) != 1 or \
            not next(iter(out.values()))[1] and not (all_agree(pairs) and _named_apart([x for x, _y in out.values()])) or len({x for x, _y in out.values()}) < 2:
        return None
    return out


_PANEL_LETTER_RE = re.compile(r"^\s*\(?[a-zA-Z]\)\s*$")


def _own_categories(block: list[GraphText], pairs: list[Pair]) -> bool:
    """Are panels stacked in a column (side by side in a row) each a
    category axis across of one name, its own, all different - one chart
    of those categories drawn a panel each, each on its own scale along?
    Not subfigures: charts of their own (2020-sbes-003, "(a) Number
    of commits" over "Commits", "(b) Number of contributors", y scales of
    their own), nor panels with titles of their own, all different (pdf-
    stress seed 13's 4e055493f191, "Experiment 1" ... over one bar each)."""
    dirs = {d for d, _a, _b in pairs}
    if len(dirs) != 1 or all(_SUBFIGURE_RE.match(g["title"]) for g in block):
        return False
    names = [axis_names(g["y"] if dirs == {"column"} else g["x"]) for g in block]
    # (letters of the panels for names, "(a)", under the titles stay one:
    # the user's method-extractions-in-Java-009)
    if _named_apart(_titles(block)) and not all(_PANEL_LETTER_RE.match(n[0]) for n in names if n):
        return False
    return all(len(n) == 1 for n in names) and len({n[0] for n in names}) == len(names)


class Identity(NamedTuple):
    """What tells a block's panels apart: kind ("grid", "strips", "titles",
    "free titles", "captions", "numbers", "categories" or "descriptions"), the slot the names came from, and for
    described panels their descriptions."""
    kind: str
    slot: str
    described: dict[int, tuple[str, str]] | None = None
    heading: str = ""       # the title of them all


_GGPLOT_GREY = 0.922        # theme_minimal's and theme_bw's grid lines, #EBEBEB (0.9216)
_GGPLOT_GREY_TOL = 0.002    # (as text: 0.922)
_GGPLOT_LINES_MIN = 3       # three of them in every panel or more (14)
_STRIP_NAME_SIZES = (0.79, 1.02)  # a strip's name 0.79 to 1.02 times the tick labels' size (0.84, and 0.7998 in 5b2ca938d15d; a ggplot2 title: 1.5)
_STRIP_NAME_CENTRED = 0.1   # over the panel's middle within 10% of its width (0.05)
_STRIP_NAME_ABOVE_EMS = 4.5  # its foot within 4.5 of its sizes over the plot, whose top is its highest grid line (0.6; 5b2ca938d15d: 4.0)


def _bare_strips(block: list[GraphText], texts: list[Text], paths_between: Callable[[float, float], list[Path]]) -> bool:
    """Are the panels' titles the strips of ggplot2's facet_wrap with no
    box behind them (theme_minimal: pdf-stress seed 21's 640e97ed4bb0, a
    2 x 2 grid of free scales)?  Every panel ruled by ggplot2's grey grid
    lines and titled in letters no bigger than its tick labels, over its
    middle; ggplot2's own titles are bigger and start at the left."""
    if not _named_apart(_titles(block)):
        return False
    for g in block:
        x0, _y0, x1, y1 = g["rect"]
        size = max((t.size for ax in (g["x"], g["y"]) for _, t in ax["labels"]), default=0.0)
        if not any(t.text.strip() == g["title"] and not t.rotated and
                   _STRIP_NAME_SIZES[0] * size <= t.size <= _STRIP_NAME_SIZES[1] * size and
                   abs(mid_x(t.bbox) - (x0 + x1) / 2) <= _STRIP_NAME_CENTRED * (x1 - x0) and
                   0 <= t.bbox[1] - y1 <= _STRIP_NAME_ABOVE_EMS * t.size for t in texts):
            return False
        greys = sum(1 for p in paths_between(x0 - (x1 - x0) / 2, x1 + (x1 - x0) / 2)
                    if p.stroke and not p.fill and p.stroke_rgb is not None and
                    all(abs(c - _GGPLOT_GREY) <= _GGPLOT_GREY_TOL for c in p.stroke_rgb) and
                    (b := path_bbox(p))[0] <= x1 and b[2] >= x0 and b[1] <= y1 and b[3] >= g["rect"][1])
        if greys < _GGPLOT_LINES_MIN:
            return False
    return True


def _titled_identity(pairs: list[Pair], stripped: bool, inset: bool, block: list[GraphText],
                     texts: list[Text]) -> Identity | None:
    """The last of panels_identity's slots: titles, one category each, descriptions."""
    if pairs and not stripped and not inset and not _named_apart(_titles(block)) and all_agree(pairs) and _alike(block) and \
            (told := row_lines(block, texts)) is not None:
        for g in block:
            g["title"] = told[0][id(g)]
        return Identity("titles", "lines over a row", heading=told[1])
    if pairs and not stripped and not inset and not _named_apart(_titles(block)) and all_agree(pairs) and _alike(block) and \
            (each := lines_over_rows(block, texts)) is not None:
        # (a name over each panel of every row: 460-149's four strips, one
        # of them behind the numbers over its column; 2607.05188v1-008)
        for g in block:
            g["title"] = each[id(g)]
        return Identity("titles", "lines over the rows")
    if pairs and not stripped and not inset and (captions := own_captions(block, texts)) is not None:
        for g in block:
            number, caption, word = captions[id(g)]
            g["strip_names"] = {"x": word}
            g["title"], g["figure"], g["caption"] = "", number, caption
        return Identity("captions", "a caption over each")
    if not stripped and _titled_one_scale(block, pairs, texts, inset):
        return Identity("titles", "titles on one scale")
    if not stripped and _titled_measures(block, pairs, texts, inset):
        return Identity("titles", "titles, two measures on one scale")
    if not stripped and _titled_free_y(block, pairs, texts, inset):
        return Identity("free titles", "titles, y scales their own")
    if not stripped and _titled_free_both(block, texts, inset):
        return Identity("free titles", "titles, scales their own both ways")
    if not stripped and _titled_served_rows(block, pairs, texts, inset):
        return Identity("free titles", "titles")
    if not stripped and _titled_outer_names(block, texts, inset):
        return Identity("free titles", "titles, the y description at the rows' starts")
    if not stripped and _titled_rows(block, pairs, texts, inset):
        return Identity("free titles", "titles, a y description for each row")
    if pairs and not stripped and _own_categories(block, pairs):
        # (each panel the one category of its own axis: Bach-PhD-162's
        # three box plots, SQLite, SAP HANA, SAP HANA with setup, each on
        # its own x scale)
        return Identity("categories", "one category each")
    if {searched_grid(g) for g in block} == {None} and (described := _described(block, pairs, texts)) is not None:
        return Identity("descriptions", "x descriptions", described)
    return None


def _headed_identity(block: list[GraphText], pairs: list[Pair], texts: list[Text], graphs: list[GraphText]) -> Identity | None:
    """panels_identity's slots of lines over the panels, or over those of
    the row above."""
    if (paired := paired_headings(block, texts)) is not None:
        for g in block:
            line, head = paired[id(g)]
            g["strip_names"] = {"x": line, "group": head}
        return Identity("strips", "lines under headings")
    if (above := headings_above(block, graphs, texts)) is not None:
        for g in block:
            g["strip_names"] = {"x": above[id(g)]}
        return Identity("strips", "headings of the row above")
    if all_agree(pairs) and (columns := names_of_row_above(block, graphs, texts)) is not None:
        for g in block:
            g["strip_names"] = {"x": columns[id(g)]}
            g["title"] = ""
        return Identity("strips", "names of the row above")
    return None


def panels_identity(block: list[GraphText], pairs: list[Pair], texts: list[Text], inset: bool,
              paths_between: Callable[[float, float], list[Path]], graphs: list[GraphText]) -> Identity | None:
    """What tells the panels of a block apart: the first slot, in this
    order, that names every panel (the names put on the panels: strips'
    as strip_names, titles as titles), or None (plots side by side that
    nothing names apart).

    - one light-strip grid of the graph search (facets.add_facet_graphs);
    - strips over or beside every panel (facets.strip_named_panels,
      facets.under_named_rows);
    - a letter at each panel's top left corner, A. B. C. ...
      (_panel_letters);
    - a line over each panel of a row and a heading over each group of
      them (paired_headings), or the headings of the groups over the row
      (headings_above), or the names over the panels of the row above
      (names_of_row_above);
    - a heading over each group of panels in the rows (_group_headings);
    - titles over rows of number scales, each row on the y scale at its
      left (_stacked_titles);
    - no names, panels of one category axis labelled on the outer panels
      only: numbered (_numbers);
    - a y description of its own for each of a column of panels on one row
      of category names (_stacked_measures);
    - a y description of its own for each panel of a row, or of a full
      grid, on one x scale, the same legend in each (_one_legend);
    - names over the top row and turned names left of the rows
      (_margin_names), or over the top row only, the rows numbered
      (_column_heads);
    - headings across each row, names over the columns (_row_headings);
    - names over each panel's top left corner (_corner_names);
    - titles in the gaps over each panel (_gap_titles);
    - ggplot2's strips with no box behind them (_bare_strips);
    - a line over each panel of a row, whatever heading over them all was
      read as a title (row_lines), or over each panel of every row
      (lines_over_rows);
    - a numbered figure caption of its own over each panel, the captions
      the same but for one word (own_captions);
    - titles over panels on one scale in x and y (_titled_one_scale), of
      two measures too when nothing is written in them (_titled_measures), or
      over six or more on one x scale (_titled_free_y), or over a full
      grid whose rows are each described at their start (_titled_rows), or
      over rows served by the y labels at their start (_titled_served_rows);
    - one category of its own on each panel's category axis
      (_own_categories);
    - an x description of its own under each panel (_described)."""
    if None not in {searched_grid(g) for g in block}:
        return Identity("grid", "light strips")
    if all(strip_pair(g) is not None for g in block):
        # (strips over the columns only, rows of panels under them: the
        # rows numbered - ICSE24_Extrapolation-007's figure 5, t0 = 25hrs
        # ... over five rows; and so for strips beside the rows only)
        # (titles over the top row name the columns of rows named by strips:
        # cheyette2024limited-010-12's "Human estimation data" ... over
        # "50ms", "150ms", "450ms")
        if all(not (strip_pair(g) or ("",))[0] and g.get("strip_names") for g in block) and (heads := _column_heads(block)) is not None:
            for g in block:
                g["strip_names"]["x"] = heads[id(g)]
        return Identity("strips", "strips")
    if pairs and not any(strip_pair(g) for g in block) and (letters := _panel_letters(block, texts)) is not None:
        # (letters beside each panel's corner, A. B. C. ...: the user's
        # 2309.04414v1-003 - over any titles, its legend lines taken for
        # titles inside B to D)
        for g in block:
            g["strip_names"] = {"x": letters[id(g)]}
            g["title"] = ""
        return Identity("strips", "panel letters")
    if pairs and not inset and not any(strip_pair(g) for g in block) and \
            (headed := _headed_identity(block, pairs, texts, graphs)) is not None:
        return headed
    if pairs and not any(strip_pair(g) for g in block) and (groups := _group_headings(block, texts, paths_between)) is not None:
        # (headings over groups of panels in each row: the user's
        # 2020.01.30.927558.full-029)
        for g in block:
            place, head = groups[id(g)]
            g["strip_names"] = {"x": place, "y": head} if place else {"y": head}
            g["title"] = ""
        return Identity("strips", BY_COLOUR if not any(p for p, _h in groups.values()) else "group headings")
    if _stacked_titles(block, pairs, inset):
        return Identity("titles", "titles over rows")
    if _numbers(block, pairs):
        return Identity("numbers", "none")
    if pairs and not inset and (measures := _stacked_measures(block, texts)) is not None:
        for g in block:
            g["strip_names"] = {"x": measures[id(g)]}
        return Identity("strips", "y descriptions")
    stripped = any(strip_pair(g) for g in block)
    if pairs and not inset and not stripped and (sides := _one_legend(block, pairs, texts)) is not None:
        for g in block:
            g["strip_names"] = {"x": sides[id(g)]}
            g["title"] = ""
        return Identity("strips", "y descriptions, one legend")
    if pairs and not stripped and (margins := _margin_names(block, texts)) is not None:
        # (column names over the top row and row names turned at the
        # left, no strips: one lattice named as by strips - the user's
        # 2610.03095v1-019)
        for g in block:
            g["strip_names"] = {"x": margins[id(g)][0], "y": margins[id(g)][1]}
            g["title"] = ""
        return Identity("strips", "margins")
    if pairs and not stripped and not any(_titles(block)) and (rowheads := _row_headings(block, texts)) is not None:
        # (headings across the rows, names over the columns: the user's
        # 2609.37725v1-026)
        for g in block:
            col, row = rowheads[id(g)]
            g["strip_names"] = {"x": col, "y": row} if col else {"y": row}
        return Identity("strips", "row headings")
    if pairs and not any(_titles(block)) and all_agree(pairs) and (corner := _corner_names(block, texts)) is not None:
        # (on both scales at once: twelve small bar charts of their own
        # categories, each titled, stay apart - 2411.16433v1-066; and
        # untitled: titled panels are the titles rule's, 2308.16729-015's
        # ggplot panels and dm-book-596's heat maps stay apart)
        # (names over each panel's left corner, at one place on every
        # panel, as strips with no box: J3-009's Android, Eclipse,
        # Apache, Overall)
        for g in block:
            g["strip_names"] = {"x": corner[id(g)]}
        return Identity("strips", "corners")
    if pairs and not stripped and is_facet(pairs) and all(both_numbered(g) for g in block) and \
            (gap := _gap_titles(block, texts)) is not None:
        # (titled panels of number scales, rows and columns sharing
        # their scales, each panel its own labels: one lattice named by
        # its titles, read top down - RAPL_in_Action_Experiences-022)
        for g in block:
            g["title"] = gap[id(g)]
        return Identity("titles", "gaps")
    if pairs and not stripped and is_facet(pairs) and (heads := _column_heads(block)) is not None:
        # (after the gap titles: RAPL_in_Action_Experiences-022's lower
        # titles stand where its upper row's descriptions do)
        # (titles over the top row only, naming the columns, the rows
        # numbered: the user's BayesianModelsCog_ReverseEngMind-114, "Human
        # data" and "Bayesian model" over five rows of bar charts)
        for g in block:
            g["strip_names"] = {"x": heads[id(g)]}
            g["title"] = ""
        return Identity("strips", "column headers")
    # (or on one category axis: seed 13's 5b2ca938d15d, free scales, the
    # names under every panel; not two measures beside each other on one
    # panel's names, 2610.20068v1-009)
    if pairs and not stripped and not inset and (all(both_numbered(g) for g in block) or one_name_set(block) and _named_each(block)) and \
            _bare_strips(block, texts, paths_between):
        for g in block:
            g["strip_names"] = {"x": g["title"]}
            g["title"] = ""
        return Identity("strips", "bare strips")
    return _titled_identity(pairs, stripped, inset, block, texts)


def _named_each(block: list[GraphText]) -> bool:
    """Has every panel its categories written beside it, none read from
    another's?"""
    seen: set[int] = set()
    for g in block:
        ids = {id(t) for k in (g["x"], g["y"]) if k["map"]["kind"] == "nominal" for _v, t in k.get("labels") or []}
        if not ids or ids & seen:
            return False
        seen |= ids
    return True
