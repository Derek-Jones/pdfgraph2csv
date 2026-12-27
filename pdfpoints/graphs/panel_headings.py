"""Lines of words over the panels of a row, read to name them apart
(graphs.lattice): a line over each panel and a heading over each group of
them (paired_headings), the same headings for the panels under those
groups (headings_above), or a line alone over each (row_lines), in every row of
a grid (lines_over_rows) or in the row above only (names_of_row_above); and
numbered captions, one over each panel (own_captions)."""

from __future__ import annotations

import re
from collections.abc import Callable
from functools import partial
from statistics import median

from ..colours import is_coloured
from ..geometry import mid_x, mid_y, path_bbox, width
from ..model import RGB, Box, GraphText, Path, Ratio, Text

_LINE_REACH_EMS = 2.5   # 2411.16433v1-211: the line over a panel, its foot within 2.5 of its size of the plot's top (0.7; the heat maps' 0.4)
_LINE_UNDER_PT = 0.5    # (or 0.5 pt under it)
_LINE_SAME_FRAC = 0.5   # words of one line: middles within half the largest one's size (a subscript's: 0.36)
_LINE_GAP_EMS = 1.0     # no further apart than its size (0.35)
_SPACE_EMS = 0.2        # apart by a space: 0.2 of its size or more (0.29 round a times sign; 0.07 before a superscript)
_LEFT_PT = 2.0          # a line starting at a panel's left side, within 2 pt (1.5)
_SPAN_PT = 1.5          # panels under a group: their sides within 1.5 pt of its (0.0)
_HEAD_REACH_EMS = 3.0   # a group's heading within 3 of its size over the panels' own lines (1.0)
_GROUPS_MIN = 2         # two groups or more (4)
_GROUP_PANELS = 2       # of two panels or more (2)
_CENTRE_FRAC = 0.1      # a line centred on its panel within a tenth of its width (0.03)


def _line(first: Text, texts: list[Text], x1: float) -> tuple[str, Box]:
    """The line of words from `first` on, up to x1 or a gap: its words,
    sub- and superscripts among them, and its box."""
    size = first.size
    level = sorted((t for t in texts if t.text.strip() and not t.rotated and first.bbox[0] <= t.bbox[0] <= x1 and
                    abs(mid_y(t.bbox) - mid_y(first.bbox)) <= _LINE_SAME_FRAC * size), key=lambda t: t.bbox[0])
    words, end, box = "", first.bbox[0], first.bbox
    for t in level:
        gap = t.bbox[0] - end
        if gap > _LINE_GAP_EMS * size:
            break
        words += (" " if words and gap >= _SPACE_EMS * size else "") + t.text.strip()
        end = max(end, t.bbox[2])
        box = (box[0], min(box[1], t.bbox[1]), end, max(box[3], t.bbox[3]))
    return words, box


def _line_over(texts: list[Text], x0: float, x1: float, foot: float, reach: Ratio,
               starts: Callable[[Text], bool]) -> tuple[str, Box] | None:
    """The line nearest over the height `foot`, within `reach` of its
    size, between x0 and x1, its first word as `starts` wants it."""
    over = [t for t in texts if t.text.strip() and not t.rotated and x0 - _LEFT_PT <= t.bbox[0] <= x1 and
            -_LINE_UNDER_PT <= t.bbox[1] - foot <= reach * t.size]
    firsts = [t for t in over if starts(t)]
    if not firsts:
        return None
    low = min(t.bbox[1] for t in firsts)
    first = min((t for t in firsts if t.bbox[1] - low <= _LINE_SAME_FRAC * t.size), key=lambda t: t.bbox[0])
    return _line(first, texts, x1)


def _at_left(x0: float, t: Text) -> bool:
    """Does a text start at a panel's left side?"""
    return abs(t.bbox[0] - x0) <= _LEFT_PT


def _one_row(panels: list[GraphText]) -> list[GraphText]:
    """The panels from the left, or [] when they are not in one row."""
    tops = [g["rect"][3] for g in panels]
    return sorted(panels, key=lambda g: g["rect"][0]) if max(tops) - min(tops) <= _SPAN_PT else []


def _groups(panels: list[GraphText], texts: list[Text]) -> list[tuple[list[GraphText], list[str], str]]:
    """The groups of a row of panels: [(panels, the line over each, the
    heading over them)], each of as many panels, or []."""
    row = _one_row(panels)
    if len(row) < _GROUPS_MIN * _GROUP_PANELS:
        return []
    names: list[tuple[str, Box]] = []
    for g in row:
        x0, _y0, x1, y1 = g["rect"]
        line = _line_over(texts, x0, x1, y1, _LINE_REACH_EMS, partial(_at_left, x0))
        if line is None or line[1][2] > x1 + _LEFT_PT:
            return []
        names.append(line)
    foot = max(b[3] for _n, b in names)
    out: list[tuple[list[GraphText], list[str], str]] = []
    for g, (name, _b) in zip(row, names):
        x0 = g["rect"][0]
        head = _line_over(texts, x0, x0 + _LEFT_PT, foot, _HEAD_REACH_EMS, partial(_at_left, x0))
        if head is not None:
            following = [h["rect"][0] for h in row if h["rect"][0] > x0]
            first = min((t for t in texts if t.bbox[0] == head[1][0] and head[1][1] <= mid_y(t.bbox) <= head[1][3]), key=lambda t: t.bbox[1])
            words = _line(first, texts, max(row[-1]["rect"][2], *following, x0))[0]
            out.append(([g], [name], words))
        elif not out:
            return []
        else:
            out[-1][0].append(g)
            out[-1][1].append(name)
    if len(out) < _GROUPS_MIN or len(out[0][0]) < _GROUP_PANELS or len({len(gs) for gs, _n, _h in out}) != 1 or \
            len({h for _g, _n, h in out}) != len(out) or any(len(set(ns)) != len(ns) for _g, ns, _h in out):
        return []
    return out


def paired_headings(block: list[GraphText], texts: list[Text]) -> dict[int, tuple[str, str]] | None:
    """The names of a row of panels standing in groups, a line of words
    over each panel from its left side and a heading over each group from
    its first panel's: {id(panel): (its line, the heading)}, or None (the
    user's 2411.16433v1-211: eight bar charts "PO (s-PE: -0.55)", "DO
    (s-PE: 2.16)" ... under "A. Core", "B. Verbs More Similar" ...)."""
    groups = _groups(block, texts)
    return {id(g): (n, h) for gs, ns, h in groups for g, n in zip(gs, ns)} or None


def headings_above(block: list[GraphText], graphs: list[GraphText], texts: list[Text]) -> dict[int, str] | None:
    """The headings of a row of panels each standing under one group of
    another row (paired_headings), as wide as it: {id(panel): heading},
    or None (2411.16433v1-211's four scatter plots under the pairs of bar
    charts, "A. Core" ... "D. Nouns+Verbs More Similar")."""
    row = _one_row(block)
    if len(row) < _GROUPS_MIN or any(g.get("title") for g in row):
        return None
    top = row[0]["rect"][3]
    over = [g for g in graphs if g["rect"][1] >= top - _SPAN_PT and g["rect"][0] >= row[0]["rect"][0] - _SPAN_PT]
    if not over:
        return None
    foot = min(g["rect"][1] for g in over)
    groups = _groups([g for g in over if g["rect"][1] - foot <= _SPAN_PT], texts)
    if len(groups) != len(row) or any(abs(g["rect"][0] - gs[0]["rect"][0]) > _SPAN_PT or abs(g["rect"][2] - gs[-1]["rect"][2]) > _SPAN_PT
                                      for g, (gs, _n, _h) in zip(row, groups)):
        return None
    return {id(g): h for g, (_g, _n, h) in zip(row, groups)}


def row_lines(block: list[GraphText], texts: list[Text]) -> tuple[dict[int, str], str] | None:
    """A line of words centred over each panel of a row, all different,
    and the heading centred over the row above them ("" for none):
    ({id(panel): line}, heading), or None (2411.16433v1-211's three heat
    maps, "PM1(TPO|PPO) x PM2(TPO|PPO)" ..., under "Inter-model Spearman
    Correlations", the heading read as the middle one's title)."""
    row = _one_row(block)
    if len(row) < _GROUPS_MIN:
        return None
    lines: list[tuple[str, Box]] = []
    for g in row:
        x0, _y0, x1, y1 = g["rect"]
        line = _line_over(texts, x0, x1, y1, _LINE_REACH_EMS, lambda t: t.value is None)
        if line is None or abs(mid_x(line[1]) - 0.5 * (x0 + x1)) > _CENTRE_FRAC * (x1 - x0) or line[1][2] > x1 + _LEFT_PT:
            return None
        lines.append(line)
    if len({n for n, _b in lines}) != len(lines):
        return None
    left, right, foot = row[0]["rect"][0], row[-1]["rect"][2], max(b[3] for _n, b in lines)
    size = median(b[3] - b[1] for _n, b in lines)
    heads = [t for t in texts if t.text.strip() and not t.rotated and 0 <= t.bbox[1] - foot <= _HEAD_REACH_EMS * size and
             abs(mid_x(t.bbox) - 0.5 * (left + right)) <= _CENTRE_FRAC * (right - left) and width(t.bbox) > width(row[0]["rect"])]
    return {id(g): n for g, (n, _b) in zip(row, lines)}, min(heads, key=lambda t: t.bbox[1]).text.strip() if heads else ""


def _rows_of(panels: list[GraphText]) -> list[list[GraphText]]:
    """Panels parted into rows by their tops, the top row first."""
    rows: list[list[GraphText]] = []
    for g in sorted(panels, key=lambda g: -g["rect"][3]):
        if rows and abs(rows[-1][0]["rect"][3] - g["rect"][3]) <= _SPAN_PT:
            rows[-1].append(g)
        else:
            rows.append([g])
    return rows


def lines_over_rows(block: list[GraphText], texts: list[Text]) -> dict[int, str] | None:
    """A line of words centred over each panel (row_lines) in every one of
    two rows or more, all of them different: {id(panel): line}, or None
    (2607.05188v1-008's "WELL-FORMEDNESS" ... "REGRESSION" over a 2 x 2
    grid, those of the lower row read as descriptions of the upper)."""
    rows = _rows_of(block)
    if len(rows) < _GROUPS_MIN:
        return None
    out: dict[int, str] = {}
    for row in rows:
        told = row_lines(row, texts)
        if told is None:
            return None
        out.update(told[0])
    return out if len(set(out.values())) == len(block) else None


def names_of_row_above(block: list[GraphText], graphs: list[GraphText], texts: list[Text]) -> dict[int, str] | None:
    """The names over the panels of the row above (row_lines), for a row
    with none of its own, as many panels, each under one of them: {id(panel):
    name}, or None (Fuchs_PhD-046: "Crysis 3 FHD" ... "GTA V FHD 99th perc."
    over five plots of frames a second, the same games' frames a joule
    under them, with a caption between)."""
    row = _one_row(block)
    # (titled themselves, though alike: Generalized_Linear_Models_in_R-book-
    # 245's two "Binomial distribution"s)
    if len(row) < _GROUPS_MIN or row_lines(row, texts) is not None or all(g.get("title") for g in row):
        return None
    over = [r for r in _rows_of([g for g in graphs if g["rect"][1] >= row[0]["rect"][3]]) if len(r) == len(row)]
    if not over:
        return None
    above = sorted(over[-1], key=lambda g: g["rect"][0])
    if any(abs(mid_x(a["rect"]) - mid_x(g["rect"])) > _CENTRE_FRAC * width(g["rect"]) or a.get("figure") != g.get("figure")
           for a, g in zip(above, row)):
        return None
    told = row_lines(above, texts)
    return {id(g): told[0][id(a)] for a, g in zip(above, row)} if told is not None else None


_CAPTION_RE = re.compile(r"(?:Figure|Fig\.)\s*(\d+)\s*[:.]\s*(\S.*)")
_CAPTION_REACH_EMS = 4.0   # monotonicity-026: a caption of two lines over its plot, its first within 4 of its size (3.0)
_CAPTION_PANELS = 4        # over four panels or more (6)
_CAPTION_WORDS = 3         # the words they share: three or more ("Estimation results for puzzle")


def own_captions(block: list[GraphText], texts: list[Text]) -> dict[int, tuple[str, str, str]] | None:
    """The number and the caption of the figure caption over each of a
    block's panels, and the one word by which it differs from the others:
    the captions numbered on in reading order, their words the same but for
    the last, all different: {id(panel): (number, caption, that word)}, or
    None (monotonicity-026: "Figure 9: Estimation results for puzzle
    3.3.2" ... "Figure 14: ... 4.2.2.2" over six plots, "could be treated
    as a lattice plot": the user)."""
    if len(block) < _CAPTION_PANELS or any(k["map"]["kind"] == "nominal" for g in block for k in (g["x"], g["y"])):
        return None
    words: list[list[str]] = []
    numbers: list[int] = []
    for g in (g for row in _rows_of(block) for g in sorted(row, key=lambda g: g["rect"][0])):
        x0, _y0, x1, y1 = g["rect"]
        over = [t for t in texts if t.text.strip() and not t.rotated and x0 <= mid_x(t.bbox) <= x1 and
                0 <= t.bbox[1] - y1 <= _CAPTION_REACH_EMS * t.size]
        over.sort(key=lambda t: (-round(mid_y(t.bbox)), t.bbox[0]))
        m = _CAPTION_RE.match(" ".join(t.text.strip() for t in over))
        if m is None:
            return None
        numbers.append(int(m.group(1)))
        words.append(m.group(2).split())
    if any(b - a != 1 for a, b in zip(numbers, numbers[1:])) or len({tuple(w[:-1]) for w in words}) != 1 or \
            len(words[0]) <= _CAPTION_WORDS or len({w[-1] for w in words}) != len(words):
        return None
    ordered = [g for row in _rows_of(block) for g in sorted(row, key=lambda g: g["rect"][0])]
    return {id(g): (str(k), " ".join(w), w[-1]) for g, k, w in zip(ordered, numbers, words)}


_PAIR_LEVEL_FRAC = 0.95   # two figures side by side: level over 0.95 of the taller (3297663.3310314-007: 0.98)
_PAIR_WIDTH_FRAC = 0.05   # as wide within 5% (0.002)
_PAIR_WORDS = 4           # captions of four words or more, all but one the same ("Top Level View of Speed Benchmarks")
_PAIR_LEGEND = 3          # and three words or more of a legend the same in both


def caption_words(a: GraphText, b: GraphText, texts: list[Text]) -> tuple[str, str] | None:
    """The one word by which the captions of two figures side by side
    differ, when they are one chart drawn for two sets of categories: as
    wide, level, on the same numbers up the side, the same legend under
    both (3297663.3310314-007: "Top Level View of Speed Benchmarks" and
    "... Rate Benchmarks", which "could be treated as one or two lattice
    plots": the user); else None."""
    ra, rb = a["rect"], b["rect"]
    if not a.get("figure") or not b.get("figure") or a["figure"] == b["figure"] or \
            min(ra[3], rb[3]) - max(ra[1], rb[1]) < _PAIR_LEVEL_FRAC * max(ra[3] - ra[1], rb[3] - rb[1]) or \
            abs(width(ra) - width(rb)) > _PAIR_WIDTH_FRAC * width(ra):
        return None
    wa, wb = a["caption"].split(), b["caption"].split()
    apart = [(p, q) for p, q in zip(wa, wb) if p.lower() != q.lower()]
    if len(wa) != len(wb) or len(wa) < _PAIR_WORDS or len(apart) != 1:
        return None
    if [v for (_c, v), _t in a["y"]["labels"]] != [v for (_c, v), _t in b["y"]["labels"]] or not a["y"]["labels"]:
        return None

    def under(r: Box) -> set[str]:
        return {t.text.strip() for t in texts if t.value is None and not t.rotated and r[0] <= mid_x(t.bbox) <= r[2] and
                0 <= r[1] - mid_y(t.bbox) <= _LEGEND_UNDER_EMS * t.size}
    return apart[0] if len(under(ra) & under(rb)) >= _PAIR_LEGEND else None


_LEGEND_UNDER_EMS = 3.0   # the legend's line within 3 of its size under the plot (0.6)


_HEADING_COLOUR = 0.01     # drawn in the plots in its colour, each channel within 0.01
_HEADING_EMS = 5.0         # its foot within 5 of its sizes over a plot of its colour (2612.14811v1-010: 2.9)


def coloured_headings(block: list[GraphText], texts: list[Text],
                      paths_between: Callable[[float, float], list[Path]]) -> dict[int, str] | None:
    """The headings that part a lattice's panels into groups by colour:
    two or more lines of words, each in a colour of its own over a panel
    drawn in it, every panel drawn in the colour of one alone: {id(panel):
    heading}, or None (2612.14811v1-010's "Expired", "Weakened",
    "Persists" and "Strengthened", a group a row or half a row)."""
    titles = {g["title"] for g in block}
    heads: dict[RGB, list[Text]] = {}
    for t in texts:
        rgb = t.rgb
        if rgb is not None and is_coloured(rgb) and t.value is None and not t.rotated and t.text.strip() and \
                t.text.strip() not in titles and any(
                    0 <= t.bbox[1] - g["rect"][3] <= _HEADING_EMS * t.size and g["rect"][0] - t.size <= t.bbox[0] <= g["rect"][2] for g in block):
            heads.setdefault(rgb, []).append(t)
    if len(heads) < 2 or any(len(ts) > 1 for ts in heads.values()):
        return None
    out: dict[int, str] = {}
    for g in block:
        x0, y0, x1, y1 = g["rect"]
        inks = {rgb for p in paths_between(x0, x1) if x0 <= (b := path_bbox(p))[0] and b[2] <= x1 and y0 <= b[1] and b[3] <= y1
                for rgb in (p.stroke and p.stroke_rgb, p.fill and p.fill_rgb) if rgb}
        mine = [h for h in heads if any(max(abs(u - v) for u, v in zip(h, rgb)) <= _HEADING_COLOUR for rgb in inks)]
        if len(mine) != 1:
            return None
        out[id(g)] = heads[mine[0]][0].text.strip()
    return out if len(set(out.values())) == len(heads) else None
