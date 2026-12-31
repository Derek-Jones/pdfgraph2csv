"""What tells the panels of a group apart, found by place (graphs.lattice).

One search (`same_place`): a line of words that stands in the same place
beside every one of some boxes, different for each.  The boxes are the
panels; or the panels of the top row, for the names of the columns; or
the rows, or the runs of panels in a row, for the headings over them.
Where a name stands - over the plot, in a corner of it, under it, turned
at its side - is not laid down, only that it is one place for all.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Sequence
from typing import Literal, NamedTuple

from ..geometry import height, mid_point, mid_x, mid_y, union_box, width
from ..model import Box, GraphText, Orient, Text, axes_of
from ..model.basic import resolve_named_tuple
from ..spatial import SortedIndex
from ..text.captions import SUBFIG_LABEL, SUBFIG_RE
from .lattice_pairs import axis_names, panel_description, panel_places, strip_pair
from .nongraphs import texts_inside

_LEVEL_FRAC = 0.55      # words of one line: middles within 0.55 of the first one's size (RankPseudo-RankIndependentObs-065, a superscript: 0.53)
_GAP_EMS = 1.6          # no further apart than 1.6 of its size (SciCompMATLAB-Octave-379: 1.3)
_SPACE_EMS = 0.2        # apart by a space: 0.2 of its size or more (0.29 round a times sign; 0.07 before a superscript)


class Words(NamedTuple):
    """A line of words, or a turned one."""
    text: str
    box: Box
    size: float
    turned: bool
    number: bool        # nothing but a number

    @property
    def letter(self) -> bool:
        return LETTER_RE.match(self.text) is not None


resolve_named_tuple(Words, globals())

LETTER_RE = re.compile(r"^\s*(?:\(?([A-Za-z])[.):]?|\[([A-Za-z])\])\s*$")
_PANEL_LETTER_RE = re.compile(r"^\s*(?:\(?[A-La-l]\)|[A-L]\.)\s*$")
_FIGURE_LETTER_RE = re.compile(r"^\s*[\[(]?[A-La-l][\]).:]?\s*$")
_LEAD_LETTER_RE = re.compile(r"^\s*[\[(]?[A-La-l][\]).:]?(?=\s|$)")
_NEXT_LETTER_RE = re.compile(r"\s+[A-L]\.$")    # (the letter of the next panel, level with a description: 2309.04414v1-003's "B.")
SUB_CAPTION_RE = re.compile(rf"(?:^|\s){SUBFIG_LABEL}\s.*$")


def page_lines(texts: list[Text], graphs: list[GraphText]) -> list[Words]:
    """The lines of words of a page, the numbers and names along the axes
    left out."""
    labels = {id(t) for g in graphs for _k, a in axes_of(g) for _v, t in a["labels"]}
    # (a mark alone is no word: RankPseudo-RankIndependentObs-065's dots of a font 32 pt high)
    free = [t for t in texts if t.text.strip(" .^\u02c6?") and id(t) not in labels]
    out: list[Words] = []

    def parted(a: float, b: float, at: float, near: float, k: int) -> bool:
        """Does a plot level with a line, or right under it, end or start between a and b?"""
        return any(g["rect"][1 - k] - near <= at <= g["rect"][3 - k] + near and (a < g["rect"][k] < b or a < g["rect"][k + 2] < b) for g in graphs)
    for turned in (False, True):
        k = 1 if turned else 0
        level = SortedIndex([t for t in free if t.rotated == turned], key=lambda t: mid_x(t.bbox) if t.rotated else mid_y(t.bbox))
        used: set[int] = set()
        for first in sorted(level.items, key=lambda t: t.bbox[k]):
            if id(first) in used:
                continue
            at = (first.bbox[1 - k] + first.bbox[3 - k]) / 2
            reach = _LEVEL_FRAC * first.size
            words, end, box, size, n = "", first.bbox[k], first.bbox, first.size, 0
            for t in sorted((t for t in level.between(at - reach, at + reach) if id(t) not in used and t.bbox[k] >= first.bbox[k]), key=lambda t: t.bbox[k]):
                gap = t.bbox[k] - end
                # (a panel's letter starts a line: 2309.04414v1-003's "B."; the
                # side of a plot between two words ends it: BayesianModelsCog_
                # ReverseEngMind-114's "Human data" and "Bayesian model")
                if gap > _GAP_EMS * max(size, t.size) or n and _PANEL_LETTER_RE.match(t.text) or \
                        gap > _SPACE_EMS * size and parted(end, t.bbox[k], at, _OVER_EMS * size, k):
                    break
                words += (" " if words and gap >= _SPACE_EMS * size else "") + t.text.strip()
                used.add(id(t))
                n += 1
                end, size = max(end, t.bbox[k + 2]), max(size, t.size)
                box = union_box((box, t.bbox))
            out.append(Words(words, box, size, turned, n == 1 and first.value is not None and not _WORD_RE.search(words)))
    return out


_WORD_RE = re.compile(r"[^\W\d]")   # a letter


def _named(words: str) -> bool:
    """Do words name a panel: two letters or more, one and a number, or a
    panel's letter (not an axis's "x")?"""
    return len(re.findall(r"\w", words)) > 1 and _WORD_RE.search(words) is not None or _FIGURE_LETTER_RE.match(words) is not None



Spot = tuple[str, str]              # the side of the box, and which end of the line is measured
Zone = str

_OVER_EMS = 3.0         # over a box: its foot within 3 of its size of the top (2411.16433v1-211's headings: 1.0; interaction-structure...-004: 1.6)
_OVER_HIGH_FRAC = 0.6   # a letter: within 0.6 of the box's height (Derex_etal_NatHumBeh_2019-004, over a colour bar: 0.37)
_OVER_UNDER_PT = 0.5    # (or 0.5 pt under it: 2411.16433v1-211)
_OVER_LEFT_FRAC = 0.5   # starting within half the box's width left of it (2309.04414v1-003: 0.35)
_SIDE_EMS = 6.0         # at its side: ending within 6 of its size of it (2610.03095v1-019: 5.6)
_SIDE_WIDE = 0.5        # level words there: up to half as wide as the box (Memory_systems_cacheDRAMdisk-895: 0.12)
_CORNER = 0.35          # in its upper left corner: within 0.35 of its sides (1707.08356v2-018: 0.2)
_SAME_PT = 4.0          # one place: within 4 pt (2607.13438v1-007: 3.5)
_SAME_FRAC = 0.08       # or, across, 0.08 of a box's width (Memory_systems_cacheDRAMdisk-895: 0.075)
_HEAD_CENTRED = 0.03    # a row's heading: its middle over the row's within 3% of the row's width (interaction-structure...-004: 0.002)
_SUB_CENTRED = 0.1      # a row's sub-caption: within 10% (Story_Points_Changes_in_Agile-050: 0.04)
_NOTE_RE = re.compile(r"[=\u2248<>]|\d\s+[-.\d]")  # a note in a plot, "n = 12", or a row of its numbers: no name
_UNDER_EMS = 3.0        # under a box, past its scale: its top within 3 of its size of the foot (IWPD2017-006: 1.6)
_LETTER_UNDER_EMS = 5.0  # a panel's letter under it: within 5 of its size (pellegrin2021-042: 2.4)
_CENTRED = 0.25         # a line's middle within a quarter of the box's width of its middle (SciCompMATLAB-Octave-379)


def _spots(w: Words, r: Box) -> dict[Spot, tuple[float, float]]:
    """Where a line stands about a box: from the nearest of its corners or
    its middle, for the line's start and middle."""
    x0, y0, x1, y1 = r
    b = w.box
    mx, my = mid_point(b)
    wide, tall = x1 - x0, y1 - y0
    out: dict[Spot, tuple[float, float]] = {}
    if w.turned or b[2] <= x0 and y0 - w.size <= my <= y1 + w.size and width(b) <= _SIDE_WIDE * wide:
        if -_OVER_UNDER_PT <= x0 - b[2] <= _SIDE_EMS * w.size and abs(my - mid_y(r)) <= _CENTRED * tall + (0 if w.turned else w.size):
            out["left", "middle" if w.turned else "level"] = (0.0, my - mid_y(r))
        if w.turned:
            return out
    if -_OVER_UNDER_PT <= b[1] - y1 <= max(_OVER_EMS * w.size, _OVER_HIGH_FRAC * tall if w.letter else 0.0) or \
            w.letter and b[2] <= x0 + _CORNER * wide and abs(my - y1) <= _OVER_EMS * w.size / 2:
        if x0 - _OVER_LEFT_FRAC * wide <= b[0] <= x0 + _CENTRED * wide:
            out["over", "start"] = (b[0] - x0, b[1] - y1)
        if abs(mx - mid_x(r)) <= _CENTRED * wide:
            out["over", "middle"] = (mx - mid_x(r), b[1] - y1)
    elif 0 <= y0 - b[3] <= _UNDER_EMS * w.size:
        if abs(mx - mid_x(r)) <= _CENTRED * wide:
            out["under", "middle"] = (mx - mid_x(r), b[3] - y0)
    elif x0 <= b[0] and b[2] <= x1 and y0 <= b[1] and b[3] <= y1 and not _NOTE_RE.search(w.text):
        if b[0] - x0 <= _CORNER * wide and y1 - my <= _CORNER * tall:
            out["corner", "start"] = (b[0] - x0, my - y1)
        if abs(mx - mid_x(r)) <= _CENTRED * wide:
            out["middle", "middle"] = (mx - mid_x(r), my - mid_y(r))
    return out


def same_place(boxes: Sequence[Box], lines: SortedIndex[Words], zones: Sequence[Zone], *, centred: bool = False, but: Collection[str] = ()) -> tuple[Zone, list[str]] | None:
    """The names of some boxes: lines of words, one to a box, in the same
    place beside each (within 4 pt), all different.  Of several such places
    the first of `zones`, and there the one nearest the boxes; `centred`:
    over their middles only (a row's heading, not its first panel's name); `but`: other words than these."""
    if len(boxes) < 2:
        return None
    by_spot: list[dict[Spot, list[tuple[float, float, str]]]] = []
    for r in boxes:
        reach = max(_OVER_HIGH_FRAC * height(r), _OVER_EMS * max(w.size for w in lines.items)) if lines.items else 0.0
        here: dict[Spot, list[tuple[float, float, str]]] = {}
        for w in lines.between(r[1] - reach, r[3] + reach):
            if w.text in but:
                continue
            for spot, (across, up) in _spots(w, r).items():
                if spot[0] in zones and (not centred or spot[1] == "middle" and abs(across) <= _HEAD_CENTRED * width(r)) and (not w.number or spot[0] not in ("over", "corner")):
                    here.setdefault(spot, []).append((across, up, w.text))
        if len(level := here.get(("left", "level"), [])) > 1:
            # (of two lines: "16" over "kB", Memory_systems_cacheDRAMdisk-895)
            here["left", "level"] = [(0.0, 0.0, " ".join(n for _a, _u, n in sorted(level, key=lambda e: -e[1])))]
        by_spot.append(here)
        if not here:
            return None
    found: list[tuple[int, float, float, list[str]]] = []
    scale = min(1.0, _SAME_PT / (_SAME_FRAC * min(width(r) for r in boxes)))
    for spot, first in by_spot[0].items():
        for across, up, name in first:
            names, off = [name], 0.0
            for here in by_spot[1:]:
                near = [(max(abs(a - across) * scale, abs(u - up)), n) for a, u, n in here.get(spot, [])]
                if not near or min(near)[0] > _SAME_PT:
                    break
                off = max(off, min(near)[0])
                names.append(min(near)[1])
            if len(names) == len(boxes) == len(set(names)) and (spot[0] == "middle" or all(map(_named, names))):
                found.append((zones.index(spot[0]), round(abs(up)), off, names))
    if not found:
        return None
    k, _up, _off, names = min(found, key=lambda f: f[:3])
    return zones[k], names


def letters_under(boxes: Sequence[Box], lines: SortedIndex[Words], centred: float = _CENTRED, reach: float = _LETTER_UNDER_EMS) -> list[str] | None:
    """The sub-captions of some boxes, in reading order: under each, over its
    middle, the nearest line that starts with a letter in brackets, the
    letters running on from box to box - "(b) Awareness", "(c) Integration";
    "(a)" to "(h)" (within `reach` of its size)."""
    out: list[str] = []
    for r in boxes:
        near = [w for w in lines.between(r[1] - _LETTER_REACH_PT, r[1]) if not w.turned and SUBFIG_RE.match(w.text) and
                0 <= r[1] - w.box[3] <= reach * w.size and abs(mid_x(w.box) - mid_x(r)) <= centred * width(r)]
        if not near:
            return None
        out.append(max(near, key=lambda w: w.box[3]).text.strip())
    letters = [m.group(0) for n in out if (m := SUBFIG_RE.match(n))]
    return out if len(out) > 1 and _in_turn(letters) else None


ROW_REACH_EMS = 8.0          # a row's sub-caption, slanted names between: within 8 of its size (Story_Points_Changes_in_Agile-050: 6.2)
_LETTER_REACH_PT = 100.0   # (no line further under a box is looked at)


# ---------------------------------------------------------------------
# What tells the panels of one group apart
# ---------------------------------------------------------------------

Way = Literal["strips", "titles", "letters", "rows and columns", "groups", "row above", "sub-captions", "descriptions", "sides", "categories", "nothing"]


class Told(NamedTuple):
    """What tells the panels apart: how, and each panel's names, of itself
    or its column, and of its row; and the group it is in."""
    way: Way
    names: dict[int, tuple[str, str]]
    groups: dict[int, str]


resolve_named_tuple(Told, globals())


def named_apart(names: Sequence[str]) -> bool:
    """Is every panel named, each by a name of its own?"""
    return all(names) and len(set(names)) == len(names)


def _rows(block: list[GraphText]) -> list[list[GraphText]]:
    """The panels by rows, the top one first, from the left."""
    at = panel_places(block).rows
    return [sorted((g for g, k in zip(block, at) if k == r), key=lambda g: g["rect"][0]) for r in sorted(set(at))]


def _each(block: list[GraphText], names: Sequence[str]) -> dict[int, tuple[str, str]]:
    return {id(g): (n, "") for g, n in zip(block, names)}


def _columns(block: list[GraphText], rows: list[list[GraphText]], lines: SortedIndex[Words], tops: dict[int, float]) -> tuple[dict[int, str], dict[int, str]]:
    """The names of a grid's columns: the titles of its top row, or what
    stands in one place over it, the panels under it untitled or titled
    the same (zheng-phd-097); and the headings over runs of columns, whose
    names may come again under each (2609.19924v1-0017's "Forward pass" and
    "Backward pass" under "Execution 1" and "Execution 2")."""
    if not panel_places(block).full(1) or len(rows) < 2 or len(rows[0]) < 2:
        return {}, {}
    top = [g["title"] for g in rows[0]]
    runs: dict[int, tuple[int, str]] = {}
    if not named_apart(top):
        got = same_place([g["rect"] for g in rows[0]], lines, ("over", "corner"))
        if got is not None:
            top = got[1]
        elif all(top):
            runs = _runs(rows[0], rows[:1], lines, tops, top) or {}
            if len({(n, runs[id(g)][1]) for n, g in zip(top, rows[0]) if id(g) in runs}) < len(top):
                return {}, {}
        else:
            return {}, {}
    # (titles over some of a row are its caption, or notes: Fuchs_PhD-046's "(b) Energy efficiency")
    if any(len({t for g, n in zip(row, top) if (t := g["title"]) != n and _named(t)}) > (not all(g["title"] for g in row)) for row in rows[1:]):
        return {}, {}
    return {id(g): n for row in rows for g, n in zip(row, top)}, {id(g): runs[id(h)][1] for row in rows for g, h in zip(row, rows[0]) if id(h) in runs}


def row_names(block: list[GraphText], texts: list[Text], lines: SortedIndex[Words], names: Collection[str]) -> dict[int, str] | None:
    """What tells the rows of a grid of panels apart (the user, 2026-12-30:
    "row names and/or column names provide clustering information"): a line
    in one place over or beside each, or what its y axis is described as,
    not the same on all of them: {id(panel): its row's}, or None.  (`names`:
    the panels' own.)"""
    rows = _rows(block)
    if min(panel_places(block).size) < 2:
        return None
    titles = " ".join([*names, *(g["title"] for g in block)])
    boxes = [union_box([g["rect"] for g in row]) for row in rows]
    heads = same_place(boxes, lines, ("over",), centred=True, but=names)
    if heads is None and (subs := letters_under(boxes, lines, _SUB_CENTRED, ROW_REACH_EMS)) is not None and not any(n in titles for n in subs):
        # (a sub-caption under each row: Story_Points_Changes_in_Agile-050's "(a) AS")
        return {id(g): n for row, n in zip(rows, subs) for g in row}
    if heads is not None and not any(h in titles or any(len(n) > 1 and n in h for n in names) for h in heads[1]):
        return {id(g): n for row, n in zip(rows, heads[1]) for g in row}
    said = [{d for g in row if (d := measure(g, texts, "y"))} for row in rows]
    if all(len(d) == 1 for d in said) and len(set().union(*said)) > 1:
        full = [{d for g in row if (d := panel_description(g, texts, "y"))} for row in rows]
        return {id(g): next(iter(f if len(f) == 1 else d)) for row, f, d in zip(rows, full, said) for g in row}
    known = set().union(*said)
    if (sides := same_place(boxes, lines, ("left",))) is not None and not any(n in d for n in sides[1] for d in known):
        return {id(g): n for row, n in zip(rows, sides[1]) for g in row}
    return None


def _runs(block: list[GraphText], rows: list[list[GraphText]], lines: SortedIndex[Words], tops: dict[int, float], but: Collection[str] = ()) -> dict[int, tuple[int, str]] | None:
    """The headings over runs of as many panels in every row, two or more
    to a run and two runs or more to a row: {id(panel): (its place in its
    run, the heading)} (2411.16433v1-211's "A. Core" over two bar charts;
    2020.01.30.927558.full-029's "E1, S1" over three scatter plots, over
    their marginal histograms: `tops`)."""
    wide = len(rows[0])
    if any(len(row) != wide for row in rows):
        return None
    for k in range(2, wide // 2 + 1):
        if wide % k:
            continue
        runs = [row[i:i + k] for row in rows for i in range(0, wide, k)]
        boxes = [(b[0], b[1], b[2], max(tops.get(id(g), b[3]) for g in run)) for run in runs for b in [union_box([g["rect"] for g in run])]]
        heads = same_place(boxes, lines, ("over",), but=but)
        if heads is None and (subs := letters_under(boxes, lines, _HEAD_CENTRED)) is not None:
            # (or a sub-caption under each: CanariesintheCoalMine_Nov25-029's six ages, four quintiles each)
            heads = "under", subs
        # (a letter over four panels is another figure's: Derex_etal_NatHumBeh_2019-004's "b" over e to h)
        if heads is not None and not any(map(_FIGURE_LETTER_RE.match, heads[1])):
            return {id(g): (i, n) for run, n in zip(runs, heads[1]) for i, g in enumerate(run, 1)}
    return None


def _row_above(block: list[GraphText], graphs: list[GraphText], lines: SortedIndex[Words]) -> list[str] | None:
    """The names of the panels, or of the runs of panels, that a row of
    untitled panels each stands under (Fuchs_PhD-046: five games' frames a
    second, over the same games' frames a joule; 2411.16433v1-211: four
    scatter plots under four pairs of bar charts)."""
    row = sorted(block, key=lambda g: g["rect"][0])
    over = [g for g in graphs if g["rect"][1] >= row[0]["rect"][3]]
    if any(g.get("title") for g in row) or not over:
        return None
    level = min(g["rect"][1] for g in over)
    over = [g for g in over if g["rect"][1] - level <= _SAME_PT]
    under = [[h for h in over if g["rect"][0] - _SAME_PT <= mid_x(h["rect"]) <= g["rect"][2] + _SAME_PT] for g in row]
    if len({len(u) for u in under}) != 1 or sum(map(len, under)) != len(over):    # whole numbers
        return None
    boxes = [union_box([h["rect"] for h in u]) for u in under]
    if any(abs(mid_x(b) - mid_x(g["rect"])) > _SAME_PT for b, g in zip(boxes, row)):
        return None
    titles = [u[0]["title"] for u in under]
    if len(over) == len(row) and named_apart(titles):
        return titles
    # (the headings over runs of panels, not the names of their first panels)
    own = same_place([h["rect"] for h in over], lines, ("over",)) if len(over) > len(row) else None
    got = same_place(boxes, lines, ("over",), but=own[1] if own is not None else ())
    return got[1] if got is not None else None


def _in_turn(letters: Sequence[str]) -> bool:
    """Do the panels' letters run on, each the next (a, b, c; not s41467-018-04494-0-02-3's a and c)?"""
    codes = [ord(n.strip(" ()[].:").lower()) for n in letters]
    return all(q - p == 1 for p, q in zip(codes, codes[1:]))


_LONG_WORD_RE = re.compile(r"[^\W\d_]{2}")


def _lettered(letters: Sequence[str], along: list[str]) -> list[str]:
    """The letters of panels, with the descriptions of their x axes where
    those are not all the same (Memory_systems_cacheDRAMdisk-788: "(a) Read
    Service Time (ms)"; the user's pellegrin2021-042, two panels to a
    row with one description)."""
    said = [d.replace(n, "").strip() for n, d in zip(letters, along)]
    # (words, not a formula alone, its indices out of their place: 2309.04414v1-003's "q − q t+1 t")
    if not all(map(_LONG_WORD_RE.search, said)) or len(set(said)) == 1:
        return list(letters)
    return [f"{n} {d}" for n, d in zip(letters, said)]


_ALIKE_NAMES = 3        # names of which some are the same: numbered where three or more differ (Generalized_Linear_Models_in_R-book-245: 3)


def _numbered(names: Sequence[str]) -> list[str] | None:
    """Names of every panel, those the same as another's numbered (1), (2)."""
    if not all(names) or len(set(names)) < min(len(names), _ALIKE_NAMES):
        return None
    return [f"{n} ({names[:k].count(n) + 1})" if names.count(n) > 1 else n for k, n in enumerate(names)]


def _past_description(rect: Box, name: str, lines: SortedIndex[Words]) -> bool:
    """Is there a line of words between a panel's foot and the name under
    it: what its x axis is described as?  (The first line under the axis is
    that description or a note itself: 0307278v2-007's "C (Bv)", its indices
    read apart; Mohamed_Rakha_PhD-101's "Effect Size = 0.700 (large) *".)"""
    under = [w for w in lines.between(rect[1] - _OVER_HIGH_FRAC * height(rect), rect[1]) if not w.turned and not w.number and
             w.box[0] < rect[2] and rect[0] < w.box[2] and w.box[3] <= rect[1]]
    own = next((w for w in under if w.text == name), None)
    return own is not None and any(w.box[1] >= own.box[3] - 1 and w.text != name for w in under)


def names_of(block: list[GraphText], inside: list[Text], texts: list[Text], lines: SortedIndex[Words], graphs: list[GraphText], tops: dict[int, float]) -> Told:
    """What tells the panels of a group apart: the first of

    1. their strips (the graph search's, graphs.facets);
    2. their titles;
    3. a line in one place over each, or in a corner or the middle of it;
    4. a name over each column, and what tells the rows apart;
    5. the names of the row above;
    6. a heading over each run of panels in the rows;
    7. a sub-caption, or a description of its own, under each;
    8. a description of its own up the side of each;
    9. the one category of each;

    or nothing.  (`inside`: with the texts in the plots.)"""
    told = _told(block, inside, texts, lines, graphs, tops)
    at = panel_places(block)
    if min(at.size) > 1 and told.way not in ("nothing", "descriptions", "categories") and all(told.names[id(g)][1] in ("", str(r)) for g, r in zip(block, at.rows)):
        # (what tells the rows apart as well, where the names do not say it: 3475716.3475783-007)
        names = {x for x, _y in told.names.values()}
        said = row_names(block, texts, lines, names)
        if said is not None and not any(all(said[id(g)] in told.names[id(g)][0] for g in row) for row in _rows(block)) and \
                (told.way == "rows and columns" or not names & set(said.values())):
            return told._replace(names={i: (x, said[i]) for i, (x, _y) in told.names.items()})
    return told


def _strip_names(block: list[GraphText], texts: list[Text], lines: SortedIndex[Words]) -> dict[int, tuple[str, str]]:
    """The names on the panels' strips; where they name the columns alone,
    or the rows, the others by the titles over the top row
    (cheyette2024limited-010-12), or their number."""
    names = {id(g): strip_pair(g) or ("", "") for g in block}
    if len({(names[id(g)], f.get("x_group", "") if (f := g.get("facet")) is not None else "") for g in block}) == len(names):
        return names
    at = panel_places(block)
    xs, ys = ({n[k] for n in names.values()} for k in (0, 1))
    if len(xs) > 1 and len(ys) == 1:
        return {id(g): (names[id(g)][0], str(r)) for g, r in zip(block, at.rows)}
    if len(ys) > 1 and len(xs) == 1:
        heads, _over = _columns(block, _rows(block), lines, {})
        return {id(g): (heads.get(id(g), str(c)), names[id(g)][1]) for g, c in zip(block, at.cols)}
    # (every panel under one name: each by its own y description where those
    # differ - FSE20.EmpiricalLaw-004's two "libxml2" panels)
    sides = [panel_description(g, texts, "y") for g in block]
    if len(names) and len(xs) == len(ys) == 1:
        return {id(g): (names[id(g)][0], y if named_apart(sides) else str(c)) for g, y, c in zip(block, sides, at.cols)}
    return names


def _told(block: list[GraphText], inside: list[Text], texts: list[Text], lines: SortedIndex[Words], graphs: list[GraphText], tops: dict[int, float]) -> Told:
    """names_of, before the rows of a grid are named."""
    if all(strip_pair(g) is not None for g in block):
        return Told("strips", _strip_names(block, texts, lines), {})
    rows = _rows(block)
    order = [g for row in rows for g in row]
    names = [g["title"] for g in order]
    if any(map(_NOTE_RE.search, names)) and all(any(t.text.strip() == n for t in texts_inside(g, inside)) for g, n in zip(order, names)):
        # (notes in the plots, "max=117", taken for titles: SingleLetter17ICPC-004)
        names = [""] * len(order)
    if not named_apart(names) and (got := same_place([g["rect"] for g in order], lines, ("over", "corner", "middle"))) is not None and \
            (got[0] != "middle" or all(len(texts_inside(g, inside)) == 1 for g in order)):
        names = got[1]
    if not named_apart(names):
        # (under each, past what its x axis is described as: IWPD2017-006's
        # six programs, those of the upper rows taken for titles of the next)
        below = [g["rect"] for g in order]
        if (lettered := letters_under(below, lines)) is not None:
            names = lettered
        elif (got := same_place(below, lines, ("under",))) is not None and not any(n in panel_description(g, texts, "x") for g, n in zip(order, got[1])) and \
                all(_past_description(r, n, lines) for r, n in zip(below, got[1])):
            names = got[1]
    sides = [panel_description(g, texts, "y") for g in order]
    if any(map(_FIGURE_LETTER_RE.match, names)) and all(leads := [_LEAD_LETTER_RE.match(n) for n in names]):
        # (the words after a letter stand apart from it over some panels: 2607.13438v1-007's "C Swap local warming, emissions")
        names = [m.group(0).strip() for m in leads if m]
    under = [panel_description(g, texts, "x") for g in order]
    subs = [m.group(0).strip() if (m := SUB_CAPTION_RE.search(d)) else "" for d in under]
    if named_apart(subs) and (not named_apart(names) or set(subs) & set(names)):
        # (some of them found as titles: 10.1515_lingvan-2022-0035-004's "(a) police context")
        return Told("sub-captions", _each(order, subs), {})
    letters = all(map(_FIGURE_LETTER_RE.match, names))
    if letters and (named_apart([measure(g, texts, "y") for g in order]) or not _in_turn(names)):
        # (letters alone say less than what each panel measures: cheyette2024limited-010-12)
        names = [""] * len(order)
    if named_apart(names):
        runs = _runs(order, rows, lines, tops, names) if len(rows) == 1 else None
        if letters:
            names = _lettered(names, [_NEXT_LETTER_RE.sub("", panel_description(g, texts, "x")) for g in order])
        return Told("letters" if letters else "titles", _each(order, names), {i: h for i, (_k, h) in (runs or {}).items()})
    runs = _runs(order, rows, lines, tops) if all(names) else None
    if runs is not None and len({(g["title"], runs[id(g)][1]) for g in order}) == len(order) and \
            len({g["title"] for g in order}) * len({h for _k, h in runs.values()}) == len(order):
        # (the panels of a run under the same titles in every run: four quintiles for each of six ages)
        return Told("rows and columns", {id(g): (g["title"], "") for g in order}, {i: h for i, (_k, h) in runs.items()})
    columns, heads = _columns(order, rows, lines, tops)
    if columns:
        return Told("rows and columns", {id(g): (columns[id(g)], str(r)) for r, row in enumerate(rows, 1) for g in row}, heads)
    if len(rows) == 1 and (above := _row_above(order, graphs, lines)) is not None:
        return Told("row above", _each(rows[0], above), {})
    if (runs := runs or _runs(order, rows, lines, tops)) is not None:
        return Told("groups", {i: (str(k), h) for i, (k, h) in runs.items()}, {})
    if (numbered := _numbered(names)) is not None:
        return Told("titles", _each(order, numbered), {})
    beside = _letters_beside(order, texts) if all(sides) and all(under) else {}
    if beside or _numbered(under) is not None:
        return Told("descriptions", _each(order, [f"{beside[id(g)]} {x}; {y}" if beside else x for g, x, y in zip(order, under, sides)]), {})
    if named_apart(sides):
        return Told("sides", _each(order, sides), {})
    for k in ("x", "y"):
        one = [axis_names(g[k]) for g in order]
        if all(len(n) == 1 for n in one) and named_apart([n[0] for n in one]):
            return Told("categories", {}, {})
    return Told("nothing", _each(order, [str(k) for k in range(1, len(order) + 1)]), {})


def _letters_beside(block: list[GraphText], texts: list[Text]) -> dict[int, str]:
    """The letter of the group each panel is in, the nearest at the left of
    it and level with its group's top or over it, as many panels to each
    of two or more: {id(panel): letter}, else {} (Derex_etal_NatHumBeh_
    2019-004's a to d, four quarters of a heat map each)."""
    out: dict[int, str] = {}
    letters = [t for t in texts if not t.rotated and _FIGURE_LETTER_RE.match(t.text)]
    for g in block:
        x0, _y0, _x1, y1 = g["rect"]
        near = [t for t in letters if t.bbox[0] <= x0 and t.bbox[3] >= y1]
        if not near:
            return {}
        left = max(t.bbox[0] for t in near)
        out[id(g)] = min((t for t in near if left - t.bbox[0] <= t.size), key=lambda t: t.bbox[1]).text.strip()
    counts = {list(out.values()).count(t) for t in out.values()}
    said = "".join(sorted(set(out.values())))
    return out if len(said) > 1 and len(counts) == 1 and counts != {1} else {}


_BRACKETED_RE = re.compile(r"\s*[(\[][^)\]]*[)\]]")


def measure(g: GraphText, texts: list[Text], k: Orient) -> str:
    """What panel g's axis k is described as, less a sub-caption under it
    (King_PhD-261's "[i] Normal Distribution ...") and what is said in
    brackets (opeq-012's "Best Fitness (Log Scale)" beside "Best Fitness").
    What stands over the plot has no part in what its x axis is described
    as: that is a general description, this the quantity along the axis (the
    user, 2026-12-30: 2607.04614v1-022's "C" over "Component Count").  A y
    axis described by the title itself, "# of Stars" beside "Stars", is
    described as the next panel's is (method-extractions-in-Java-009)."""
    words = panel_description(g, texts, k)
    if k == "y" and g["title"]:
        words = re.sub(rf"(?<!\w){re.escape(g['title'])}(?!\w)", "", words)
    words = _BRACKETED_RE.sub("", SUB_CAPTION_RE.sub("", words)).strip()
    # (one letter is a piece of a formula: 1209.1411v2-012's k with its index "i")
    return "" if len(words) == 1 and words.isascii() else words


_ALIKE_FRAC = 0.05       # 2612.26678v1-016: panels of one size, within 5% (0.01)


def _alike(block: list[GraphText]) -> bool:
    """Are the panels of one size (within 5%)?"""
    w0, h0 = width(block[0]["rect"]), height(block[0]["rect"])
    return all(abs(width(g["rect"]) - w0) <= _ALIKE_FRAC * w0 and abs(height(g["rect"]) - h0) <= _ALIKE_FRAC * h0
               for g in block)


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
    if not _TITLED_HALF * len(panels) <= len(named) < len(panels) or not _alike(panels) or not panel_places(panels).full(2):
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
    if all(len(ts) == 1 for ts in found.values()) and named_apart([g["title"] or found[id(g)][0] for g in panels]):
        for g in panels:
            g["title"] = g["title"] or found[id(g)][0]
