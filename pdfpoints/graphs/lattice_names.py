"""What tells the panels of a lattice apart (graphs.lattice): strips,
letters, headings, titles, descriptions, or their places alone."""

from __future__ import annotations

import re
from typing import Callable, Literal, NamedTuple

from ..colours import is_grey
from ..geometry import height, mid_x, mid_y, path_bbox, width
from ..model import Axis, Box, GraphText, Orient, Path, Text, is_nominal
from ..panel_grid import Arrangement, ranks
from ..text.axis_ends import end_texts
from ..text.captions import SUBFIG_LABEL, SUBFIG_RE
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
from .twin_axes import axis_title

_CORNER_LINES = 1.5      # a panel's corner name: its foot within 1.5 of its size over the plot (J3-009)
_CORNER_LEFT_FRAC = 0.35  # starting from 0.35 of the plot's width left of it, over its y labels (J3-009: 0.3)
_CORNER_SAME_PT = 1.5    # at one place on every panel of a block, within 1.5 pt (J3-009)
_DESCRIBED_MIN = 2       # described panels: two rows and two columns or more (dpqv-049)
_X_LABELS_MIN = 2        # 2612.26678v1-016: panels labelled along x, two labels or more (5)
_MARGIN_REACH_EMS = 6.0  # 2610.03095v1-019: a row's turned name ending within 6 of its size left of the row (5.6: 30 pt at 5.4 pt)
_MARGIN_WIDE_FRAC = 0.5   # level names beside the rows: up to half a panel wide, no text of the page (Memory_systems_cacheDRAMdisk-895: 0.12)
_MARGIN_CENTRE_FRAC = 0.25  # 2610.03095v1-019: centred on the row within a quarter of its height (0.0)
_ALIKE_FRAC = 0.05       # 2612.26678v1-016: panels of one size, within 5% (0.01)
_GAP_TITLE_EMS = 2.5     # a panel's title: its foot within 2.5 of its size over the plot (RAPL_in_Action_Experiences-022: 0.5)
_GAP_TITLE_CENTRE = 0.25  # centred on the panel within a quarter of its width (SciCompMATLAB-Octave-379)


def _tick_values(a: Axis) -> list[float]:
    """The values of a number axis's labels, in order ([] for a category
    axis)."""
    return [] if is_nominal(a) else sorted(float(v) for (_c, v), _t in a["labels"])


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


_JOINED_EMS = 0.1    # a subscript of a name: right after it, within 0.1 of its size (ArianeWuerbach-Phd-240: 0.0)


def _words_of(line: list[Text]) -> str:
    """The texts of a line, a space between them but before a subscript."""
    out = line[0].text.strip()
    for before, t in zip(line, line[1:]):
        out += ("" if t.size < before.size and t.bbox[0] - before.bbox[2] <= _JOINED_EMS * before.size else " ") + t.text.strip()
    return out


def _flush_names(block: list[GraphText], texts: list[Text]) -> dict[int, str] | None:
    """The names starting at the left side of every panel's plot (within
    1.5 pt), just over it, all different, where the panels have no titles
    but notes inside their plots: {id(panel): name}, or None
    (SingleLetter17ICPC-004's "Perl", "Java", "PHP", "C" and "JS" over
    histograms holding "max=117", "max=115" ...)."""
    out: dict[int, str] = {}
    for g in block:
        x0, y0, x1, y1 = g["rect"]
        if g.get("title") and not any(t.text.strip() == g["title"] and x0 < t.center[0] < x1 and y0 < t.center[1] < y1 for t in texts):
            return None
        over = [t for t in texts if t.text.strip() and not t.rotated and t.value is None and
                0 <= t.bbox[1] - y1 <= _CORNER_LINES * t.size and
                min(abs(t.bbox[0] - x0), abs(t.bbox[0] - g["y"]["pos"])) <= _CORNER_SAME_PT]
        if len(over) != 1:
            return None
        out[id(g)] = over[0].text.strip()
    return out if _named_apart(list(out.values())) else None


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
        out[id(g)] = _words_of(line)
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
_LETTER_AGREE_PT = 4.0    # and, on one scale each way, within 4 pt (2607.13438v1-007: 3.5)
_LETTER_OVER_FRAC = 0.6   # or, on one scale each way, up to 0.6 of the plot's height over it (Derex_etal_NatHumBeh_2019-004: 0.37)
_LETTER_PANELS = 3        # three lettered panels or more (2309.04414v1-003: 4; cheyette2024limited-008's (b) and (c), two plots, stay apart)


def _panel_letters(block: list[GraphText], pairs: list[Pair], texts: list[Text]) -> dict[int, str] | None:
    """The letters naming a block's panels: a letter alone ("A.", "(b)",
    "c)") beside or over each panel's top left corner - from half the
    plot's width left of it to its left quarter, its middle within 1.5 of
    its size of the plot's top - at one place on every panel (within 1.5
    pt), the letters running on in reading order (A, B, C ...), the panels
    of one size and one kind of y scale: {id(panel): letter}, or None
    (2309.04414v1-003's A. to D. over four histograms, each on scales of
    its own, the user's one lattice; two lettered panels are as often two
    plots of their own - cheyette2024limited-008's (b) and (c), their
    series by exposure time and by trial kind).  On one scale each way the
    letters may stand higher, over a colour bar of each panel's own
    (Derex_etal_NatHumBeh_2019-004's e to h), and a little less in line
    (2607.13438v1-007's A to C and D to I): both the user's lattices."""
    agree = all_agree(pairs)
    if len(block) < _LETTER_PANELS or not _alike(block) or len({g["y"]["map"]["kind"] for g in block}) != 1:
        return None
    out: dict[int, str] = {}
    places: list[tuple[float, float]] = []
    for g in block:
        x0, _y0, x1, y1 = g["rect"]
        w = x1 - x0
        cands = [t for t in texts if not t.rotated and _LETTER_RE.match(t.text.strip()) and
                 x0 - _LETTER_LEFT_FRAC * w <= t.bbox[0] <= x0 + 0.25 * w and
                 abs(mid_y(t.bbox) - y1) <= _LETTER_LEVEL_EMS * t.size] or [
                     t for t in texts if agree and not t.rotated and _LETTER_RE.match(t.text.strip()) and
                     x0 - _LETTER_LEFT_FRAC * w <= t.bbox[0] <= x0 + 0.25 * w and 0 < mid_y(t.bbox) - y1 <= _LETTER_OVER_FRAC * (y1 - _y0)]
        if len(cands) != 1:
            return None
        t = cands[0]
        out[id(g)] = t.text.strip()
        places.append((t.bbox[0] - x0, mid_y(t.bbox) - y1))
    cols: dict[int, set[str]] = {}
    for g, c in zip(block, panel_places(block).cols):
        cols.setdefault(c, set()).add(panel_description(g, texts, "x"))
    same = _LETTER_AGREE_PT if agree else _LETTER_LOOSE_PT if len(cols) < len(block) and all(len(d) == 1 and "" not in d for d in cols.values()) else _LETTER_SAME_PT
    letters = [(m.group(1).lower() if (m := _LETTER_RE.match(out[id(g)])) else "") for g in block]
    if any(abs(p[0] - places[0][0]) > same or abs(p[1] - places[0][1]) > same for p in places) or \
            any(ord(b) - ord(a) != 1 for a, b in zip(letters, letters[1:])):
        return None
    return out


_WORD_RE = re.compile(r"[^\W\d]")   # a letter


def _over_column(g: GraphText, texts: list[Text]) -> str:
    """The quantity centred just over panel g, which is no title ("90nm";
    "" if none, or a bare number)."""
    x0, _y0, x1, y1 = g["rect"]
    over = " ".join(t.text.strip() for t in texts if t.value is not None and not t.rotated and abs(mid_x(t.bbox) - (x0 + x1) / 2) <= _MARGIN_CENTRE_FRAC * (x1 - x0) and
                    0 <= t.bbox[1] - y1 <= _HEAD_COL_EMS * t.size)
    return over if _WORD_RE.search(over) else ""


def _margin_names(block: list[GraphText], texts: list[Text]) -> dict[int, tuple[str, str]] | None:
    """The names of a grid's columns and rows set in its margins, with no
    strips: a full grid of two rows and two columns or more, the top row's
    panels titled, all different, the other rows untitled or titled as
    their columns are (zheng-phd-097), and beside each
    row, ending left of its first panel within 6 of its size, a turned name (no
    number) centred on the row within a quarter of its height, the
    outermost there, all different: {id(panel): (its column's name, its
    row's name)}, or None (the user's 2610.03095v1-019: sixteen heat maps,
    the judges named over the columns, the peers turned at the left of the
    rows, Judge and Peer over all).  Or level names there, of a line or two,
    and quantities over the columns, which are no titles (Memory_systems_
    cacheDRAMdisk-895: "90nm" to "32nm", "16 kB" to "512 kB")."""
    grid = _full_grid(block)
    if grid is None:
        return None
    cols, rows = grid
    nc, nr = len(set(cols)), len(set(rows))
    top = {c: g["title"] or _over_column(g, texts) for g, c, r in zip(block, cols, rows) if r == 1}
    if not all(top.values()) or len(set(top.values())) != nc or \
            any(g.get("title") not in (None, "", top[c]) for g, c in zip(block, cols)):
        return None
    side: dict[int, str] = {}
    # (where the lower rows are titled too, turned words are the y axes'
    # descriptions, one on every row: zheng-phd-097's "Size of ECS"; two
    # measures are no lattice: interaction-structure-constrains-emergence-conventions-004)
    repeated = any(g.get("title") for g, r in zip(block, rows) if r != 1)
    if repeated and len({panel_description(g, texts, "y") for g in block} - {""}) > 1:
        return None
    for r in range(1, nr + 1):
        first = min((g for g, rr in zip(block, rows) if rr == r), key=lambda g: g["rect"][0])
        x0, y0, _x1, y1 = first["rect"]
        h, cy = y1 - y0, 0.5 * (y0 + y1)
        names = [t for t in texts if t.text.strip() and t.value is None and
                 height(t.bbox) > width(t.bbox) and not repeated and t.bbox[2] <= x0 and
                 x0 - t.bbox[2] <= _MARGIN_REACH_EMS * t.size and
                 abs(mid_y(t.bbox) - cy) <= _MARGIN_CENTRE_FRAC * h]
        if names:
            side[r] = min(names, key=lambda t: t.bbox[0]).text.strip()
            continue
        labels = {id(t) for _v, t in first["y"]["labels"]}
        words = [t for t in texts if t.text.strip() and not t.rotated and id(t) not in labels and
                 0 <= x0 - t.bbox[2] <= _MARGIN_REACH_EMS * t.size and width(t.bbox) <= _MARGIN_WIDE_FRAC * width(first["rect"]) and y0 - t.size <= mid_y(t.bbox) <= y1 + t.size]
        side[r] = " ".join(t.text.strip() for t in sorted(words, key=lambda t: (-round(t.bbox[1]), t.bbox[0])))
        if not _WORD_RE.search(side[r]):
            return None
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
        out[id(g)] = _words_of(line)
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
    return all(len(g["x"]["labels"]) >= _X_LABELS_MIN for g in block)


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
        (shared_rows or all(g["y"]["map"]["kind"] != "nominal" for g in block)) and _untitled(block)


_ONE_WORDS_MIN = 3       # the same words over three panels or more and half of them (seed 24's adf6c7ce0be3: 9 of 9; f8df080324f4: 6 of 9)


def _untitled(block: list[GraphText]) -> bool:
    """Has no panel a title of its own?  The same words over half of
    them or more, and no others, name none: the axis title over axes numbered at their
    tops, or a note at the top of each plot (matplotlib's grids of
    pdf-stress seed 24, adf6c7ce0be3 "Time (s)", f8df080324f4 "peak load")."""
    names = [t for t in _titles(block) if t]
    return not names or len(set(names)) == 1 and len(names) >= max(_ONE_WORDS_MIN, len(block) / 2)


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


_TITLED_TALL = 0.1   # titled panels as tall as each other within a tenth, each to its own highest tick (technology-and-development-exploration-data-034: 0.06)
_BRACKETED_RE = re.compile(r"\s*[(\[][^)\]]*[)\]]")


_SUB_CAPTION_RE = re.compile(rf"(?:^|\s){SUBFIG_LABEL}\s.*$")


def _measure(g: GraphText, texts: list[Text], k: Orient) -> str:
    """What panel g's axis k is described as, less its own title, a
    sub-caption under it (King_PhD-261's "[i] Normal Distribution ...") and
    what is said in brackets (opeq-012's "Best Fitness (Log Scale)" beside
    "Best Fitness")."""
    words = panel_description(g, texts, k).replace(g["title"], "")
    return _BRACKETED_RE.sub("", _SUB_CAPTION_RE.sub("", words)).strip()


_LINE_MIN = 3          # titled panels of their own scales in one row or column: three or more (ipdps25-1-010: 3 and 4)
_FREE_TITLED_MIN = 6   # titled panels of their own scales with no common description: six or more on one x scale (technology-and-development-exploration-data-035: 28 and 6)
_FREE_BOTH_MIN = 8     # or eight in a grid (technology-and-development-exploration-data-034: 12 and 22)


def _same_ticks(block: list[GraphText]) -> bool:
    """Have all panels the same numbers on their y axes, three or more?"""
    ticks = [_tick_values(g["y"]) for g in block]
    return len(ticks[0]) >= _SAME_TICKS_MIN and all(t == ticks[0] for t in ticks)


def _one_wording(measures: set[str]) -> bool:
    """One description at most, or all of them words of the longest."""
    words = sorted((set(m.split()) for m in measures), key=len)
    return all(w <= words[-1] for w in words)


def _titled_panels(block: list[GraphText], pairs: list[Pair], texts: list[Text], inset: bool, graphs: list[GraphText]) -> bool:
    """Titled panels, all titles different, that are one lattice:

    - on one scale each way, of one measure (the user, 2026-12-19:
      "creating a lattice plot reduces the number of csv files associated
      with a particular dataset"), one description holding the other's
      words (61676858-107's "GS vs Simulation" and "GS"), or of two with
      nothing written in them (s10664-023-10339-2-019);
    - each on scales of its own, in rows and columns, as tall as each
      other, one x description and one y description for all or for each
      row, or written once for the whole figure (2612.14811v1-010), on
      scales of numbers or over the same category names (the
      user, 2026-12-26: opeq-012, 770400a167-006 and Government-
      PurchasesPlant-LevelPro_preview-029; 21584_ProofOptimizer_Training_
      -007, Maj-Petr_PhD-071, JSS2023_microservice_evolution-011);
    - three or more in one row or one column (or two with the same numbers
      up both their axes: 61676858-107), the whole of their figure, on
      one x scale (or the same category names) with one x description at
      most, of one measure at most (the user, 2026-12-26: ipdps25-1-010's
      row of three line charts and two rows of four bar charts,
      2511.00915v2-004's column of three);
    - so many that no description is needed (ggplot2's facet_wrap of free
      scales, technology-and-development-exploration-data-034 and -035).

    Insets stay apart (log-inset).  (One rule for the seven there were.)"""
    if not pairs or inset or not _named_apart(_titles(block)):
        return False
    at = panel_places(block)
    rows: dict[int, set[str]] = {}
    for g, r in zip(block, at.rows):
        rows.setdefault(r, set()).add(_measure(g, texts, "y"))
    measures = set().union(*rows.values()) - {""}
    if all_agree(pairs):
        return _one_wording(measures) or all(d == "row" for d, _a, _b in pairs) and not any(texts_inside(g, texts) for g in block)
    named = one_name_set(block)
    if not (named or all(both_numbered(g) for g in block)) or _spread([height(g["rect"]) for g in block]) > _TITLED_TALL:
        return False
    # (under a panel, the lines of the next row's titles are none of its own)
    titles = set(" ".join(_titles(block)).split())
    along = {n for g in block if (n := _measure(g, texts, "x")) and not set(n.split()) <= titles}
    line = (len(block) >= _LINE_MIN or _same_ticks(block)) and (len(rows) == 1 or len(set(at.cols)) == 1) and all_agree(pairs, "x") and \
        _one_wording(measures) and len(along) <= 1 and bool(block[0].get("figure")) and \
        {id(g) for g in graphs if g.get("figure") == block[0]["figure"]} == {id(g) for g in block}
    if line:
        return True
    # (nothing described, but one set of category names in rows and columns:
    # f044239068ef, pdf-stress seed 1, "Panel A" to "Panel I")
    if not measures and not along and named:
        return len(rows) > 1 and len(set(at.cols)) > 1 and len(block) >= _FREE_TITLED_MIN
    if not measures and not along:
        return len(block) >= (_FREE_TITLED_MIN if all_agree(pairs, "x") else _FREE_BOTH_MIN)
    # (the whole figure or none of it: electronics-11-03827-016's six charts,
    # two of them a little off the others' level)
    if any(g not in block and g["title"] and g.get("figure") == block[0].get("figure") and block[0].get("figure") and
           _measure(g, texts, "y") in measures and _alike([block[0], g]) for g in graphs):
        return False
    return len(rows) > 1 and len(set(at.cols)) > 1 and len(along) <= 1 and \
        (all(len(names - {""}) == 1 for names in rows.values()) or len(measures) == 1 and len(block) >= _FREE_TITLED_MIN)


_SAME_TICKS_MIN = 3       # 61676858-107: two panels' y axes both labelled with the same three numbers or more (5)
_FIGURE_PANELS_MIN = 2    # a whole figure's panels: two or more (Liao_Large-scale_Empirical_Study-009: 2)
_FIGURE_ALIKE_NAMES = 3   # titles, one of them twice, numbered where three or more differ (Generalized_Linear_Models_in_R-book-245: 3)
_INSIDE_ROW_MIN = 3       # named by a line inside each plot: three or more in a row (RankPseudo-RankIndependentObs-065: 3)
_INSIDE_SAME_FRAC = 0.05  # at one place in each, within 5% of the plot's sides (0.02)
_LINE_OVERLAP = 0.8       # one column: the sides common to all 0.8 of the narrowest or more (3475716.3475783-007: 1.0)
_INSIDE_LETTER_FRAC = 0.35  # a panel's letter in the upper left third of its plot, or beside it (1707.08356v2-018: 0.2)


def _inside_names(panels: list[GraphText], texts: list[Text]) -> list[str] | None:
    """The line of words inside each of a row of panels, the only one
    there, at one place in all ("c-(x)", "c+(x)", "c(x)"); or the number at
    the middle of each of a full grid (the user's 2001.10488v4-126: 0.2 to
    0.99, each in its closed curve)."""
    if len(panels) < _INSIDE_ROW_MIN or any(_titles(panels)):
        return None
    if _full_grid(panels) is not None:
        inside = [texts_inside(g, texts) for g in panels]
        if all(len(ts) == 1 and ts[0].value is not None and not ts[0].rotated and
               abs(mid_x(ts[0].bbox) - mid_x(g["rect"])) <= _INSIDE_SAME_FRAC * width(g["rect"]) and
               abs(mid_y(ts[0].bbox) - mid_y(g["rect"])) <= _INSIDE_SAME_FRAC * height(g["rect"]) for g, ts in zip(panels, inside)):
            middles = [ts[0].text.strip() for ts in inside]
            return middles if _named_apart(middles) else None
    if len(set(panel_places(panels).rows)) != 1:
        return None
    out, places = [], []
    for g in panels:
        x0, y0, x1, y1 = g["rect"]
        words = sorted((t for t in texts_inside(g, texts) if t.text.strip(" .^\u02c6?") and t.value is None and not t.rotated), key=lambda t: t.bbox[0])
        if not words or max(mid_y(t.bbox) for t in words) - min(mid_y(t.bbox) for t in words) > words[0].size:
            return None
        out.append("".join(t.text.strip() for t in words))
        places.append(((words[0].bbox[0] - x0) / (x1 - x0), (mid_y(words[0].bbox) - y0) / (y1 - y0)))
    level = all(abs(p[k] - places[0][k]) <= _INSIDE_SAME_FRAC for p in places for k in (0, 1))
    return out if level and _named_apart(out) else None


def _corner_lines(block: list[GraphText], texts: list[Text]) -> dict[int, str] | None:
    """The line of words in the upper left corner of each plot, at one place
    in all (the user's small-steps-OBHDP-ECformat-034: "A. Large, infrequent"
    ... "D. Small, frequent"): {id(panel): its line}, or None."""
    out: dict[int, str] = {}
    places: list[tuple[float, float]] = []
    for g in block:
        x0, y0, x1, y1 = g["rect"]
        inside = sorted((t for t in texts_inside(g, texts) if not t.rotated and t.text.strip()), key=lambda t: (-mid_y(t.bbox), t.bbox[0]))
        top = [t for t in inside if abs(mid_y(t.bbox) - mid_y(inside[0].bbox)) <= inside[0].size / 2]
        words = " ".join(t.text.strip() for t in sorted(top, key=lambda t: t.bbox[0]))
        if not top or sum(c.isalpha() for c in words) < _CORNER_LETTERS:
            return None
        b = min(top, key=lambda t: t.bbox[0]).bbox
        places.append(((b[0] - x0) / (x1 - x0), (y1 - mid_y(b)) / (y1 - y0)))
        out[id(g)] = words
    if any(p[0] > _CORNER_FRAC or p[1] > _CORNER_FRAC or abs(p[0] - places[0][0]) > _INSIDE_SAME_FRAC or abs(p[1] - places[0][1]) > _INSIDE_SAME_FRAC
           for p in places) or not _named_apart(list(out.values())):
        return None
    return out


_CORNER_FRAC = 0.25      # in the upper left quarter each way (small-steps-OBHDP-ECformat-034: 0.05 and 0.12)
_CORNER_LETTERS = 3      # a name of three letters or more
_BARE_NUMBERED_MIN = 4   # four panels alike or more on one scale each way, nothing on them to name them, are numbered (jordan-teh-026: 4)


def _figure_letters(panels: list[GraphText], texts: list[Text]) -> list[str] | None:
    """The letters of a figure's panels, "(a)" on, at or in the upper left
    corner of each plot, wherever exactly."""
    out = []
    for g in panels:
        x0, y0, x1, y1 = g["rect"]
        w, h = x1 - x0, y1 - y0
        found = [t.text.strip() for t in texts if not t.rotated and _PANEL_LETTER_RE.match(t.text) and
                 x0 - _INSIDE_LETTER_FRAC * w <= mid_x(t.bbox) <= x0 + _INSIDE_LETTER_FRAC * w and
                 y1 - _INSIDE_LETTER_FRAC * h <= mid_y(t.bbox) <= y1 + _INSIDE_LETTER_FRAC * h]
        if len(found) != 1:
            return None
        out.append(found[0])
    return out if [t.strip("()").lower() for t in out] == [chr(ord("a") + k) for k in range(len(out))] else None


_TITLED_HALF = 0.5        # half of a grid's panels titled or more (2bb7d95c2be0: 6 of 12)
_TITLE_SIZE_SAME = 0.02   # in one size within 2% (0)
_TITLE_PLACE_PT = 1.5     # a title's place on its panel: its foot, and an end or its middle, within 1.5 pt (28f988e364fc: 0.0)


def _title_places(t: Text, r: Box) -> tuple[float, float, float, float]:
    """Where a title stands on its panel: its foot from the plot's top, its
    start, middle and end from the plot's."""
    return t.bbox[1] - r[3], t.bbox[0] - r[0], mid_x(t.bbox) - mid_x(r), t.bbox[2] - r[2]


def complete_titles(panels: list[GraphText], texts: list[Text]) -> None:
    """The panels of a full grid of one size left with no title, where half
    of them or more have one, titled by the words at the place and in the
    size of the others' (pdf-stress seed 23's 28f988e364fc: "Panel I"
    taken for an axis's end, a capital I; 2bb7d95c2be0's lower row, its
    titles as near the row above)."""
    named = [g for g in panels if g["title"]]
    if not _TITLED_HALF * len(panels) <= len(named) < len(panels) or not _alike(panels) or _full_grid(panels) is None:
        return
    at: list[tuple[float, float, float, float]] = []
    size = 0.0
    words = [t for t in texts if t.text.strip() and not t.rotated and t.value is None]
    for g in named:
        own = [t for t in words if t.text.strip() == g["title"] and g["rect"][0] <= mid_x(t.bbox) <= g["rect"][2]]
        if not own:
            return
        t = min(own, key=lambda t: abs(t.bbox[1] - g["rect"][3]))
        at.append(_title_places(t, g["rect"]))
        size = t.size
    same = [k for k in range(1, 4) if all(abs(a[k] - at[0][k]) <= _TITLE_PLACE_PT for a in at)]
    if not same or any(abs(a[0] - at[0][0]) > _TITLE_PLACE_PT for a in at):
        return
    found = {id(g): [t.text.strip() for t in words if abs(t.size - size) <= _TITLE_SIZE_SAME * size and
                     all(abs(_title_places(t, g["rect"])[k] - at[0][k]) <= _TITLE_PLACE_PT for k in (0, same[0]))]
             for g in panels if not g["title"]}
    if all(len(ts) == 1 for ts in found.values()) and _named_apart([g["title"] or found[id(g)][0] for g in panels]):
        for g in panels:
            g["title"] = g["title"] or found[id(g)][0]


def titled_grid(panels: list[GraphText]) -> bool:
    """Are the panels a full grid of one size, each with a title of its own?"""
    return _full_grid(panels) is not None and _alike(panels) and _named_apart(_titles(panels))


def _in_line(panels: list[GraphText]) -> bool:
    """Do the panels stand in one column, or one row, their sides over each
    other mostly (3475716.3475783-007: the wider the labels, the further
    right a plot starts)?"""
    def common(lo: int) -> float:
        return min(g["rect"][lo + 2] for g in panels) - max(g["rect"][lo] for g in panels)
    return common(0) >= _LINE_OVERLAP * min(width(g["rect"]) for g in panels) or \
        common(1) >= _LINE_OVERLAP * min(height(g["rect"]) for g in panels)


def headed_columns(panels: list[GraphText], texts: list[Text]) -> list[list[GraphText]] | None:
    """The columns, each a lattice whose panels are named by their rows'
    headings, of a full grid whose rows are each headed over their middle
    panel, and whose columns are each of one pair of axis descriptions, all
    different (Estimating_ANS_Acuity-009's
    "Dots" and "Fractions" over three scatter plots each)."""
    grid = _full_grid(panels)
    if grid is None or len(set(grid.cols)) % 2 == 0:
        return None
    middle = sorted(set(grid.cols))[len(set(grid.cols)) // 2]
    heads = {r: g["title"] for g, c, r in zip(panels, grid.cols, grid.rows) if c == middle}
    said = [(panel_description(g, texts, "y"), panel_description(g, texts, "x")) for g in panels]
    if not _named_apart(list(heads.values())) or any(g["title"] for g, c in zip(panels, grid.cols) if c != middle) or \
            not all(y and x for y, x in said) or not len(set(said)) == len(set(grid.cols)) == len(set(zip(grid.cols, said))):
        return None
    for g, r in zip(panels, grid.rows):
        g["strip_names"] = {"x": heads[r]}
    return [[g for g, k in zip(panels, grid.cols) if k == c] for c in sorted(set(grid.cols))]


def _value_side(panels: list[GraphText]) -> Orient:
    """The axis the panels' values are on: x where y holds names."""
    return "x" if panels[0]["y"]["map"]["kind"] == "nominal" else "y"


def _one_measure(panels: list[GraphText], texts: list[Text]) -> bool:
    """Is one thing at most measured up the panels' sides, or along lying
    bars, or are they in a column over the same names (figure 13 of
    Liao_Large-scale_Empirical_Study-011, SLOC over WMC)?  (The end of another's: 2510.01272v1-022's "Accuracy" behind the
    left neighbour's "Program Length" on its right axis.)"""
    # (nor two at their right: 2605.17119v1-005's L1 and L3 cache misses)
    right = {" ".join(t.text.strip() for t in axis_title(g["y2"], texts, 1)) for g in panels if "y2" in g}
    if not all(r.startswith(min(right, key=len)) or r.endswith(min(right, key=len)) for r in right):
        return False
    said = sorted({_measure(g, texts, _value_side(panels)) for g in panels} - {""}, key=len)
    names = [axis_names(g["x"]) for g in panels]
    return all(m.endswith(said[0]) for m in said) or \
        bool(names[0]) and all(n == names[0] for n in names) and len(set(panel_places(panels).cols)) == 1


_ROW_APART = 0.5      # panels of one row: their middles within half a panel's height (AER-2022-0522_app-094: 0.02)


def _one_a_row(panels: list[GraphText], texts: list[Text]) -> bool:
    """Is one thing measured up the sides of each row of a grid, two
    panels or more, over the same names (AER-2022-0522_app-094: per
    employee, per 1000 of capital, per 1000 of cost)?"""
    names = [axis_names(g["x"]) for g in panels]
    rows: dict[int, list[str]] = {}
    order = sorted(panels, key=lambda g: -mid_y(g["rect"]))
    k = 0
    for before, g in zip([order[0], *order], order):
        k += mid_y(before["rect"]) - mid_y(g["rect"]) > _ROW_APART * height(g["rect"])
        rows.setdefault(k, []).append(_measure(g, texts, "y"))
    return bool(names[0]) and all(n == names[0] for n in names) and len(rows) > 1 and \
        all(len(said) > 1 and said[0] and len(set(said)) == 1 for said in rows.values())


def _two_measures(panels: list[GraphText], texts: list[Text]) -> bool:
    """Two panels, their scales described by nothing and not the same: the
    titles are what each measures (3650212.3652114-012: "Recall" and
    "Static CG Size")."""
    if len(panels) != _FIGURE_PANELS_MIN:
        return False
    k = _value_side(panels)
    return not any(_measure(g, texts, k) for g in panels) and not all_agree([("row", panels[0], panels[1])], k)


_SECOND_LINE_RE = re.compile(r"[a-z]+ [a-z]+ [a-z]")


def figure_names(panels: list[GraphText], texts: list[Text]) -> dict[int, str] | None:
    """What tells apart the panels that are the whole of one numbered
    figure, whatever their scales, sizes and places: {id(panel): name}, or
    None where they are charts of different kinds, or of two measures.

    - their titles, all different, or numbered where some are the same
      (Generalized_Linear_Models_in_R-book-245);
    - the sub-captions under them, "(a) Android", where their titles say
      the same or are not all titles (J3-014's "Closed Intervals" over all
      three; 2507.19457v2-030);
    - their letters, (a), (b) ..., with the descriptions of their axes in a
      full grid, one a row and one a column (1707.08356v2-018);
    - in one column or row on one x scale described alike, their y
      descriptions (3475716.3475783-007: "CVEs", "Reporters" ...);
    - a heading over the middle panel of each row, with the descriptions of
      the axes (Estimating_ANS_Acuity-009);
    - a line inside each of a row of plots (RankPseudo-RankIndependentObs-
      065: "c-(x)", "c+(x)", "c(x)").

    The user, 2026-12-27, of eleven such figures: each "could be treated
    as a lattice plot"."""
    if len(panels) < _FIGURE_PANELS_MIN or any(strip_pair(g) for g in panels) or \
            len({(g["x"]["map"]["kind"], g["y"]["map"]["kind"]) for g in panels}) != 1:
        return None
    unders = [m.group(0).strip() if (m := _SUB_CAPTION_RE.search(panel_description(g, texts, "x"))) else "" for g in panels]
    names = _titles(panels)
    if _named_apart(unders) and (not _named_apart(names) or set(unders) & set(names)):
        names = unders
    if all(names) and len(set(names)) >= _FIGURE_ALIKE_NAMES:
        names = [f"{t} ({names[:k].count(t) + 1})" if names.count(t) > 1 else t for k, t in enumerate(names)]
    # (the description of an axis for a title: 10.1515_lingvan-2022-0035-004;
    # the second line of one: 2408.10327v1-008)
    if any(t and not SUBFIG_RE.match(t) and t == panel_description(g, texts, "x") for g, t in zip(panels, names)) or \
            any(_SECOND_LINE_RE.match(t) for t in names):
        return None
    if _named_apart(names):
        return {id(g): t for g, t in zip(panels, names)} if (_one_measure(panels, texts) or _one_a_row(panels, texts)) and not _two_measures(panels, texts) else None
    if any(names):
        return None
    if (letters := _figure_letters(panels, texts)) is not None:
        if _one_measure(panels, texts):
            return {id(g): t for g, t in zip(panels, letters)}
        grid = _full_grid(panels)
        said = [(_measure(g, texts, "y"), _measure(g, texts, "x")) for g in panels]
        if grid is not None and all(y and x for y, x in said) and \
                len(set(zip(grid.rows, (y for y, _x in said)))) == len(set(grid.rows)) and \
                len(set(zip(grid.cols, (x for _y, x in said)))) == len(set(grid.cols)):
            return {id(g): f"{t} {y}; {x}" for g, t, (y, x) in zip(panels, letters, said)}
        return None
    if (lines := _inside_names(panels, texts)) is not None and _one_measure(panels, texts):
        return {id(g): t for g, t in zip(panels, lines)}
    if not _in_line(panels) or not _alike(panels) or \
            len({panel_description(g, texts, "x") for g in panels}) != 1 or not all(_same_x_labels(panels[0], g) for g in panels):
        return None
    sides = [panel_description(g, texts, "y") for g in panels]
    return {id(g): t for g, t in zip(panels, sides)} if _named_apart(sides) else None


def _spread(vals: list[float]) -> float:
    """The range of the values over their least."""
    return (max(vals) - min(vals)) / max(min(vals), 1e-9)


def _letters_beside(block: list[GraphText], texts: list[Text]) -> dict[int, str]:
    """The letter of the group each panel is in, the nearest at the left of
    it and level with its group's top or over it, as many panels to each
    of two or more: {id(panel): letter}, else {} (Derex_etal_NatHumBeh_
    2019-004's a to d, four quarters of a heat map each)."""
    out: dict[int, str] = {}
    letters = [t for t in texts if not t.rotated and _LETTER_RE.match(t.text.strip())]
    for g in block:
        x0, _y0, _x1, y1 = g["rect"]
        near = [t for t in letters if t.bbox[0] <= x0 and t.bbox[3] >= y1]
        if not near:
            return {}
        left = max(t.bbox[0] for t in near)
        out[id(g)] = min((t for t in near if left - t.bbox[0] <= t.size), key=lambda t: t.bbox[1]).text.strip()
    counts = {list(out.values()).count(t) for t in out.values()}
    said = "".join(sorted(set(out.values())))
    # (the letters a, b, c ...: not ISCME2019Zeinab-008's "a" and "t", words set letter by letter)
    return out if len(said) > 1 and said.lower() in "abcdefghijkl" and len(counts) == 1 and counts != {1} else {}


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
    letters = _letters_beside(block, texts)
    if letters and all(x and y for x, y in out.values()) and len({(letters[i], *said) for i, said in out.items()}) == len(block):
        return {i: (f"{letters[i]} {x}; {y}", "") for i, (x, y) in out.items()}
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
    if len(dirs) != 1 or all(SUBFIG_RE.match(g["title"]) for g in block):
        return False
    names = [axis_names(g["y"] if dirs == {"column"} else g["x"]) for g in block]
    # (letters of the panels for names, "(a)", under the titles stay one:
    # the user's method-extractions-in-Java-009)
    if _named_apart(_titles(block)) and not all(_PANEL_LETTER_RE.match(n[0]) for n in names if n):
        return False
    return all(len(n) == 1 for n in names) and len({n[0] for n in names}) == len(names)


IdentityKind = Literal["grid", "strips", "titles", "free titles", "captions", "numbers", "categories", "descriptions"]


class Identity(NamedTuple):
    """What tells a block's panels apart: the kind of names, the slot they
    came from, and for described panels their descriptions."""
    kind: IdentityKind
    slot: str
    described: dict[int, tuple[str, str]] | None = None
    heading: str = ""       # the title of them all


_STRIP_NAME_LEAST = 0.74  # an untitled panel's strip name 0.74 of the tick labels' size or more (6e2e0a90dec6: 0.75)
_STRIP_NAME_SIZES = (0.79, 1.02)  # a strip's name 0.79 to 1.02 times the tick labels' size (0.84, and 0.7998 in 5b2ca938d15d; a ggplot2 title: 1.5)
_STRIP_NAME_CENTRED = 0.1   # over the panel's middle within 10% of its width (0.05)
_STRIP_NAME_ABOVE_EMS = 4.5  # its foot within 4.5 of its sizes over the plot, whose top is its highest grid line (0.6; 5b2ca938d15d: 4.0)


_GRID_LINE_LIGHT = 0.8    # a grid line's grey: 0.8 or more, not white (640e97ed4bb0: 0.922; matplotlib's 0.69 stands under bigger titles)
_GRID_LINE_LONG = 0.9     # as long as the plot is wide or high, to a tenth (640e97ed4bb0: 1)
_GRID_LINES_MIN = 3       # three of them in every panel or more (14)


def _ruled(rect: Box, paths_between: Callable[[float, float], list[Path]]) -> bool:
    """Is the plot ruled from side to side by pale grey grid lines?"""
    x0, y0, x1, y1 = rect
    lines = 0
    for p in paths_between(x0 - (x1 - x0) / 2, x1 + (x1 - x0) / 2):
        c = p.stroke_rgb
        if p.stroke and not p.fill and c is not None and is_grey(c) and _GRID_LINE_LIGHT <= min(c) < 1:
            b = path_bbox(p)
            level = b[1] == b[3] and y0 <= b[1] <= y1 and min(b[2], x1) - max(b[0], x0) >= _GRID_LINE_LONG * (x1 - x0)
            upright = b[0] == b[2] and x0 <= b[0] <= x1 and min(b[3], y1) - max(b[1], y0) >= _GRID_LINE_LONG * (y1 - y0)
            lines += level or upright
    return lines >= _GRID_LINES_MIN


def _bare_strips(block: list[GraphText], texts: list[Text], paths_between: Callable[[float, float], list[Path]]) -> dict[int, str] | None:
    """The names of panels by the strips of a facet grid with no box behind
    them (ggplot2's theme_minimal: pdf-stress seed 21's 640e97ed4bb0, a
    2 x 2 grid of free scales): every panel ruled by pale grid lines, a
    line in letters no bigger than its tick labels over its middle, its
    title where it has one (smaller ones are read as none: seed 25's
    6e2e0a90dec6); a plot's own title is bigger
    (matplotlib) or starts at the left (ggplot2).  Else None."""
    names: dict[int, str] = {}
    for g in block:
        x0, _y0, x1, y1 = g["rect"]
        size = max((t.size for ax in (g["x"], g["y"]) for _, t in ax["labels"]), default=0.0)
        over = [t for t in texts if (t.text.strip() == g["title"] or not g["title"] and t.text.strip()) and not t.rotated and
                (_STRIP_NAME_SIZES[0] if g["title"] else _STRIP_NAME_LEAST) * size <= t.size <= _STRIP_NAME_SIZES[1] * size and
                abs(mid_x(t.bbox) - (x0 + x1) / 2) <= _STRIP_NAME_CENTRED * (x1 - x0) and
                0 <= t.bbox[1] - y1 <= _STRIP_NAME_ABOVE_EMS * t.size]
        if not over or not _ruled(g["rect"], paths_between):
            return None
        names[id(g)] = min(over, key=lambda t: t.bbox[1]).text.strip()
    return names if _named_apart(list(names.values())) else None


def _names_in_any_order(block: list[GraphText], pairs: list[Pair]) -> bool:
    """Titled panels of one size in a full grid, on one y scale, each with
    the same category names, in another order in some (the user's
    2020.01.30.927558.full-030: "a 4x2 grid of bar charts", E1 to E8, the
    three models each panel's own way round)?"""
    names = [sorted(axis_names(g["x"])) for g in block]
    return _full_grid(block) is not None and _named_apart(_titles(block)) and _alike(block) and all_agree(pairs, "y") and \
        bool(names[0]) and all(n == names[0] for n in names)


def _titled_identity(pairs: list[Pair], stripped: bool, inset: bool, block: list[GraphText],
                     texts: list[Text], graphs: list[GraphText]) -> Identity | None:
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
    if pairs and not stripped and (flush := _flush_names(block, texts)) is not None:
        before = _titles(block)
        for g in block:
            g["title"] = flush[id(g)]
        if _titled_panels(block, pairs, texts, inset, graphs):
            return Identity("free titles", "names flush with the plots")
        for g, title in zip(block, before):
            g["title"] = title
    if not stripped and _titled_panels(block, pairs, texts, inset, graphs):
        return Identity("free titles", "titles")
    if pairs and not stripped and not inset and _names_in_any_order(block, pairs):
        return Identity("free titles", "titles, the names in another order")
    if pairs and not stripped and not inset and _full_grid(block) is not None and all(both_numbered(g) for g in block) and \
            (middles := _inside_names(block, texts)) is not None:
        for g, t in zip(block, middles):
            g["title"] = t
        return Identity("free titles", "numbers in the plots")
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


def _bare_identity(block: list[GraphText], pairs: list[Pair], texts: list[Text]) -> Identity | None:
    """What tells untitled panels alike, on the same scales each way, apart:
    a line in the corner of each plot, or their number."""
    if not _alike(block) or not all_agree(pairs):
        return None
    if (lines := _corner_lines(block, texts)) is not None:
        for g in block:
            g["title"] = lines[id(g)]
        return Identity("titles", "lines in the plots' corners")
    # (each on the same scales, labelled again or not, and nothing on them
    # that tells them apart: numbered - the user's jordan-teh-026, named in
    # the caption only, and stress-mpl-pgf-one-bar-grid)
    if len(block) >= _BARE_NUMBERED_MIN and len(set(panel_places(block).cols)) > 1:
        return Identity("numbers", "none, the same scales")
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
    - names over the plots, flush with their left sides (_flush_names),
      or titles, over panels on one scale each way, or in a grid with one
      description each way (_titled_panels);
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
    if pairs and not any(strip_pair(g) for g in block) and (letters := _panel_letters(block, pairs, texts)) is not None:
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
        for g in block:
            g["title"] = ""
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
    bare = pairs and not stripped and not inset and (all(both_numbered(g) for g in block) or one_name_set(block) and _named_each(block))
    named = any(_titles(block))
    # (untitled panels last: a rule of titles may find theirs - 2607.05188v1-008)
    if not (bare and named) and (titled := _titled_identity(pairs, stripped, inset, block, texts, graphs)) is not None:
        return titled
    if bare and (over := _bare_strips(block, texts, paths_between)) is not None:
        for g in block:
            g["strip_names"] = {"x": over[id(g)]}
            g["title"] = ""
        return Identity("strips", "bare strips")
    if bare and named:
        return _titled_identity(pairs, stripped, inset, block, texts, graphs)
    return None if named or stripped or inset or not pairs else _bare_identity(block, pairs, texts)


def _named_each(block: list[GraphText]) -> bool:
    """Has every panel its categories written beside it, none read from
    another's?"""
    seen: set[int] = set()
    for g in block:
        ids = {id(t) for k in (g["x"], g["y"]) if k["map"]["kind"] == "nominal" for _v, t in k["labels"]}
        if not ids or ids & seen:
            return False
        seen |= ids
    return True
