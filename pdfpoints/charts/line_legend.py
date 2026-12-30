"""The legend of a line chart: each line sample named by the text beside it,
and each series' line matched to its sample.
"""

from __future__ import annotations

import bisect
import math
from collections.abc import Sequence
from typing import TYPE_CHECKING, Optional

from ..geometry import (
    bbox_of,
    height,
    inside_rect,
    median,
    mid_x,
    mid_y,
    rect_distance,
    vertices,
    width,
)
from ..model import RGB, Box, LineSeries, Path, Point, Text
from ..scope import once_a_page
from ..spatial import SortedIndex
from ..text.items import is_number, is_point_note
from .samples import legend_samples, samples_by_place

if TYPE_CHECKING:
    from ..page import Page


_GRAPH_REACH_FRAC = 0.25     # samples within a quarter of the graph's size of it
_GRID_LEGEND_WIDE = 0.08     # or, a row of low panels, 0.08 of the grid's width from it (2510.01272v1-022: 0.05)
_ROW_GAP_PT = 6              # dashes of a row under 6 pt apart
_ROW_LEVEL_PT = 0.5          # level within 0.5 pt
_STROKED_GAP_PT = 0.3        # stroked dashes at least 0.3 pt apart
_STROKED_DASH_PT = 10        # and under 10 pt long
_SOLID_MIN_PT = 3            # a solid sample is over 3 pt long
_SHORT_KEYS_MIN = 3          # or shorter, three colours or more down one column (Liyanage_PhD-075: 7)
_ON_LINE_CELL = 0.05         # a sample's end on a data line's vertex: the same 0.05 pt cell
_DOT_ROW_MIN = 4             # in a row of four or more
_TEXT_SAMPLE_MIN = 3         # a sample set as text: 3 underscores, dashes or stops or more
_LINE_LABEL_AFTER_EMS = 0.2  # a line's label from 0.2 of a font size before its sample's end
_LINE_LABEL_LEVEL_EMS = 0.6  # level within 0.6 of a font size


_LEVEL_DOT = 0.05        # and level: 0.05 of its length high
_CAP_DOT_PT = 0.3        # a dot stroked with a round cap: under 0.3 pt long (ISSRE21-006: 0.07)


@once_a_page
def _stroked_dots(paths: list[Path]) -> list[tuple[RGB | None, Box]]:
    """The dots drawn as level strokes of next to no length: (colour, box)."""
    out = []
    for p in paths:
        if not p.stroke or p.fill or len(p.subpaths) != 1 or len(p.subpaths[0].segs) != 1:
            continue
        b = bbox_of(vertices(p.subpaths[0]))
        if width(b) <= _CAP_DOT_PT and height(b) <= _LEVEL_DOT * max(width(b), _LEVEL_DOT):
            out.append((p.stroke_rgb, b))
    return out


class _SampleRow:
    """A legend's line sample being gathered from its pieces: whether
    dashed, colour, box, number of pieces, the length of its last stroked
    dash, its dashes' lengths,
    whether a dot began it, and whether it is dashes stroked one by one."""
    __slots__ = ("box", "dashed", "dot", "last", "lens", "n", "rgb", "stroked")

    def __init__(self, dashed: bool, rgb: RGB | None, box: Box, n: int,
                 last: float = 0.0, lens: list[float] | None = None) -> None:
        self.dashed, self.rgb, self.box, self.n = dashed, rgb, box, n
        self.last = last
        self.lens: list[float] = lens if lens is not None else []
        self.dot = False
        self.stroked = False      # dashes stroked one by one


class _OpenRows:
    """The rows of pieces being gathered, left to right, filed by colour and
    level, so that a piece looks only at the rows it may go on (technology-
    and-development-exploration-data-035's thousands of short strokes, for
    each of its 30 graphs)."""

    def __init__(self) -> None:
        self.rows: list[_SampleRow] = []             # in the order begun
        self._place: dict[int, int] = {}             # a row's place in it, by its id
        self._cells: dict[tuple[RGB | None, int], list[_SampleRow]] = {}

    def begin(self, row: _SampleRow) -> None:
        self._place[id(row)] = len(self.rows)
        self.rows.append(row)
        self.file(row)

    def file(self, row: _SampleRow) -> None:
        """A row begun, or whose foot a piece has lowered."""
        cell = self._cells.setdefault((row.rgb, math.floor(row.box[1] / _ROW_LEVEL_PT)), [])
        if not any(r is row for r in cell):
            cell.append(row)

    def level_with(self, rgb: RGB | None, b: Box) -> list[_SampleRow]:
        """The rows of a colour about level with piece b and not ended
        well left of it, in the order they were begun."""
        k = math.floor(b[1] / _ROW_LEVEL_PT)
        near: dict[int, _SampleRow] = {}
        for i in (k - 1, k, k + 1):
            cell = self._cells.get((rgb, i))
            if cell:
                cell[:] = [r for r in cell if b[0] - r.box[2] < _ROW_GAP_PT]
                near.update((self._place[id(r)], r) for r in cell)
        return [near[n] for n in sorted(near)]


# a line sample with its label: (dashed, colour, dash lengths, name)
_NamedSample = tuple[bool, Optional[RGB], list[float], str]


class _Reach:
    """Where a graph's legend may stand: within a quarter of the graph's
    size, or within half of it when no other graph of the page is nearer
    (Sovinsky-paper-017: a two-row legend under the x axis title, its
    second key 49 pt below a 161 pt plot)."""

    def __init__(self, rect: Box, o: Box, grid: bool, page: Page) -> None:
        # (a panel of a facet grid: the grid's size - FSE21-010)
        sized = o if grid else rect
        mx, my = _GRAPH_REACH_FRAC * (width(sized)), _GRAPH_REACH_FRAC * (height(sized))
        if grid:
            my = max(my, _GRID_LEGEND_WIDE * width(sized))
        self.near = (o[0] - mx, o[1] - my, o[2] + mx, o[3] + my)
        self.far = (o[0] - 2 * mx, o[1] - 2 * my, o[2] + 2 * mx, o[3] + 2 * my)
        # (a grid's panels: within its reach only - lattice-panels' 216)
        self.rect, self.grid, self.page = rect, grid, page

    def holds(self, cx: float, cy: float) -> bool:
        if inside_rect(self.near, cx, cy):
            return True
        if self.grid or not inside_rect(self.far, cx, cy):
            return False
        d = rect_distance(self.rect, cx, cy)
        return all(rect_distance(r, cx, cy) > d for r in self.page.graph_facts.graph_rects if tuple(r) != tuple(self.rect))


def _held(r: _SampleRow, q: Box) -> bool:
    return inside_rect(q, mid_x(r.box), mid_y(r.box))


def _named_rows(rows: list[_SampleRow], texts: list[Text], numbers: bool, sample_texts: set[int],
                marks_at: SortedIndex[Point], on_keys: set[str]) -> list[_NamedSample]:
    """The samples with a label beside them: (dashed, colour, dash lengths,
    name) of each; `numbers`: a number may be a name; `on_keys` gets the
    names of those with a marker on them."""
    found: list[_NamedSample] = []
    # (the words a label may be, by height, so that a row looks only at
    # those level with it, in their order on the page: ESEUR page 308's
    # thousand rows against every word made 4 million tests)
    # (no word of question marks: characters of a font with no map -
    # BranchingProcesses-255's "???", a tick label of the next panel,
    # named panel (a)'s lines)
    words = [(k, t) for k, t in enumerate(texts)
             if not t.rotated and t.text.strip() and (numbers or not is_number(t)) and id(t) not in sample_texts
             and t.text.strip().strip("?") and not is_point_note(t)]
    words.sort(key=lambda kt: kt[1].center[1])
    word_ys = [t.center[1] for _k, t in words]
    level = _LINE_LABEL_LEVEL_EMS * max((t.size for _k, t in words), default=0.0)
    for r in rows:
        if r.n < 2:
            continue
        cy = mid_y(r.box)
        best = None
        beside = [t for _k, t in sorted(words[bisect.bisect_left(word_ys, cy - level):
                                              bisect.bisect_right(word_ys, cy + level)], key=lambda kt: kt[0])]
        for t in beside:
            gap = t.bbox[0] - r.box[2]
            if -_LINE_LABEL_AFTER_EMS * t.size <= gap <= 2 * t.size and abs(t.center[1] - cy) < _LINE_LABEL_LEVEL_EMS * t.size and \
                    (best is None or gap < best[0]):
                best = (gap, with_rest(t, texts))
        if not best:
            # (or, with none to its right, a label ending just before it:
            # gnuplot sets the names flush right, left of their samples -
            # RAPL_in_Action_Experiences-013's "Power" and "Temperature")
            for t in beside:
                gap = r.box[0] - t.bbox[2]
                if -_LINE_LABEL_AFTER_EMS * t.size <= gap <= 2 * t.size and \
                        abs(t.center[1] - cy) < _LINE_LABEL_LEVEL_EMS * t.size and \
                        (best is None or gap < best[0]):
                    best = (gap, t.text.strip())
        if not best:
            continue
        found.append((r.dashed, r.rgb, r.lens, best[1]))
        # (a key's marker: on the sample's middle - not a stubby dash
        # amid its dashes, ssrn-282172-031's 1.5 pt square)
        mx = mid_x(r.box)
        if any(abs(m[0] - mx) <= _MARKED_PT and abs(m[1] - cy) <= _MARKED_PT for m in marks_at.between(mx - 2 * _MARKED_PT, mx + 2 * _MARKED_PT)):
            on_keys.add(best[1])
    return found


def _sample_rows(samples: list[tuple[bool, RGB | None, Box]], dots: set[Box],
                 capped: set[tuple[RGB | None, float]]) -> list[_SampleRow]:
    """Rows of dashes form one sample; so do short strokes in a row with gaps
    between them, dashes stroked one by one."""
    # rows of dashes form one sample; so do short strokes in a row with gaps
    # between them, dashes stroked one by one (Sovinsky-paper-017's
    # "- - - - -" key, five strokes 2.5 pt apart)
    # (samples are taken left to right, so a row ending 6 pt or more left of
    # one is never continued again: only the open rows of a colour are
    # tried, in the order they were begun - every sample against every row
    # took minutes on ESEUR-slowpages' thousands of short strokes)
    open_rows = _OpenRows()
    for is_dashed, rgb, b in sorted(samples, key=lambda s: s[2][0]):
        live = open_rows.level_with(rgb, b)
        if is_dashed:
            for r in live:
                if r.dashed and r.rgb == rgb and abs(r.box[1] - b[1]) < _ROW_LEVEL_PT and 0 <= b[0] - r.box[2] < _ROW_GAP_PT:
                    r.box = (r.box[0], min(r.box[1], b[1]), b[2], max(r.box[3], b[3]))
                    r.n += 1
                    r.lens.append(width(b))
                    open_rows.file(r)
                    break
            else:
                row = _SampleRow(True, rgb, b, 1, lens=[width(b)])
                open_rows.begin(row)
                row.dot = b in dots
        else:
            for r in live:
                if r.rgb == rgb and not r.dashed and abs(r.box[1] - b[1]) < _ROW_LEVEL_PT and \
                        _STROKED_GAP_PT <= b[0] - r.box[2] < _ROW_GAP_PT and width(b) < _STROKED_DASH_PT and r.last < _STROKED_DASH_PT:
                    r.stroked = True
                    r.box = (r.box[0], min(r.box[1], b[1]), b[2], max(r.box[3], b[3]))
                    r.last = width(b)
                    open_rows.file(r)
                    break
            else:
                open_rows.begin(_SampleRow(False, rgb, b, 2, last=width(b)))
    rows = open_rows.rows
    for r in rows:
        if r.stroked:
            r.dashed = True
        elif r.dot and (r.rgb, round(r.box[1], 1)) in capped:
            r.stroked = True
    return rows


def _text_samples(texts: list[Text], reach: _Reach | None, rows: list[_SampleRow]) -> set[int]:
    """Add the samples set as text to `rows`; returned: the ids of the texts."""
    # samples set as text: a run of underscores or dashes is a solid line,
    # of full stops a dotted one (640000.640010-007's legend: "_______"
    # beside "Model Output", ". . . . . . . ." beside "Actual Output")
    sample_texts = set()
    for t in texts:
        squeezed = t.text.replace(" ", "")
        if t.rotated or len(squeezed) < _TEXT_SAMPLE_MIN:
            continue
        b = t.bbox
        if reach is not None and not reach.holds(mid_x(b), mid_y(b)):
            continue
        if set(squeezed) <= set("_\u2014\u2013-"):
            dashed_text = False
        elif set(squeezed) <= set(".\u00b7\u2026"):
            dashed_text = True
        else:
            continue
        sample_texts.add(id(t))
        rows.append(_SampleRow(dashed_text, t.rgb or (0.0, 0.0, 0.0), b, 2))
    return sample_texts


def _names_of(found: list[_NamedSample], on_keys: set[str],
              series: Sequence[LineSeries], stroked: set[RGB | None]) -> dict[int, str]:
    """The name of each line series, by the samples of its style."""
    names: dict[int, str] = {}
    for is_dashed, rgb, dl, name in found:
        mates = [f for f in found if f[0] == is_dashed and f[1] == rgb]
        if name in on_keys and any(f[3] not in on_keys for f in mates):
            continue
        mates = [f for f in mates if f[3] not in on_keys] or mates
        for i, s in enumerate(series):
            if s["rgb"] != rgb:
                continue
            # (the only sample of its colour, its dashes stroked one by one:
            # so are the line's, each a solid piece - ISSRE21-006's "2")
            if s["dashed"] != is_dashed and not (rgb in stroked and len([f for f in found if f[1] == rgb]) == 1):
                continue
            if len(mates) > 1 and s.get("dash_lens") and all(f[2] for f in mates):
                # (several dashed samples of one colour: each line takes the
                # one whose dashes are most like its own - ssrn-305481-031's
                # short, long, and long-and-short dashes, all black)
                if min(mates, key=lambda f: _dash_unlike(f[2], s["dash_lens"]))[3] == name:
                    names[i] = name
            else:
                names.setdefault(i, name)
    return names


def legend_for_lines(series: Sequence[LineSeries], paths: list[Path], texts: list[Text], rect: Box | None = None, *, page: Page,
                     labelled: Box | None = None, grid: bool = False,
                     markers: Sequence[Point] = (), marked: set[str] | None = None) -> dict[int, str]:
    """Legend entries of line series: a short horizontal line sample (or a
    row of dashes) in the series' style with a label just to its right (or,
    with none there, just to its left).
    `series` are find_line_series' (each with its `points`: typeguard
    checks a TypedDict's keys exactly, and ESEUR-013's page failed when this
    said LinePiece).
    With the graph's box `rect`, only samples within it or beside it (a
    quarter of its size off, or half when no other graph is nearer) count:
    logpaper5Rediscoveries-007's right graph took the names of the left
    one's legend (D-Lognormal for its solid line) instead of its own (Year
    1, 2, 3).  The reach is measured from `labelled`, the graph with its
    axis labels, when given: Ernkvist_PhD-090's legend under years turned
    45 degrees, its last sample 22 pt below the plot's reach; `grid`: it
    is a facet grid's, and the reach is a quarter of the grid's size
    (FSE21-010's legend under 18 panels).  `markers`: the middles of the
    page's markers - a sample with a marker on it is a marker series' key,
    and a line of its style and colour takes a sample with none when there
    is one (ISCME2019Zeinab-007's figure 6b: FixRate_report_before, a red
    dashed sample, under FixRate_resolve_before, red dashed with a diamond
    on it); `marked`, if given, gets the names of such samples."""
    samples: list[tuple[bool, RGB | None, Box]] = []    # (dashed, colour, box) of each piece
    dashed: list[tuple[RGB | None, Box, list[float]]] = []    # samples stroked with a dash pattern
    dots: set[Box] = set()                                     # dashes under 1 pt (dots)
    reach = None if rect is None else _Reach(rect, labelled or rect, grid, page)
    # (those within reach only, in drawing order: technology-and-
    # development-exploration-data-035's 28 panels each went through all)
    drawn = legend_samples(paths) if reach is None else \
        [sm for _n, sm in sorted(samples_by_place(paths).between(reach.far[0], reach.far[2]), key=lambda q: q[0])]
    # (a piece of a data line is no sample: both its ends are the line's
    # vertices - cbook1_2-1507's lines of short pieces, one level piece
    # beside the label "<header>" named all 53 of them)
    corners = {(round(q[0] / _ON_LINE_CELL), round(q[1] / _ON_LINE_CELL)) for s in series for q in s["points"]}
    for sm in drawn:
        b = sm.outline
        if reach is not None and not reach.holds(mid_x(b), mid_y(b)):
            continue
        if sm.ends is not None and all((round(q[0] / _ON_LINE_CELL), round(q[1] / _ON_LINE_CELL)) in corners
                                       for q in sm.ends):
            continue
        if sm.dash:
            # (stroked with a dash pattern: a dashed sample, its dashes the
            # pattern's - BanditAlgorithms_book-102's dotted "Upper bound in
            # (6.6)" over the solid "ETC")
            dashed.append((sm.rgb, sm.box, sm.dash))
            continue
        # (strokes of 1 to 3 pt only as dashes of a row: a dash pattern may
        # end on a short one)
        samples.append((sm.dashed, sm.rgb, sm.box))
        if sm.kind == "dot":
            dots.add(sm.box)            # (in rows of four or more only)
    # (and dots stroked one by one, no longer than a tenth of a point, their
    # round caps all that shows: ISSRE21-006's "6")
    ink_dots = [(rgb, b) for rgb, b in _stroked_dots(paths) if reach is None or reach.holds(mid_x(b), mid_y(b))]
    samples += [(True, rgb, b) for rgb, b in ink_dots]
    dots |= {b for _rgb, b in ink_dots}
    capped = {(rgb, round(b[1], 1)) for rgb, b in ink_dots}
    rows = _sample_rows(samples, dots, capped)
    # (a stroked row's own dash lengths were never gathered: [])
    # (or short solid keys, under 3 pt, three or more of different colours
    # down one column: ggplot2's keys of a tiny key width - Liyanage_PhD-
    # 075's seven keys of 0.87 pt)
    short = [r for r in rows if not r.dashed and width(r.box) <= _SOLID_MIN_PT and not r.dot]
    by_left = SortedIndex(short, key=lambda r: r.box[0])
    column = {id(r) for r in short
              if len({q.rgb for q in _level_with(by_left, r.box[0])}) >= _SHORT_KEYS_MIN}
    kept = [r for r in rows if (r.dashed or width(r.box) > _SOLID_MIN_PT or id(r) in column)
            and not (r.dot and r.n < _DOT_ROW_MIN)]
    rows = kept + [_SampleRow(True, rgb, b, 2, lens=dl) for rgb, b, dl in dashed if width(b) > _SOLID_MIN_PT]
    inside: list[_SampleRow] = []
    if rect is not None and grid:
        # (a panel with samples of its own: not those in another panel -
        # 2309.04414v1-003's four fits, each named in its own panel, all
        # took panel A's "Fit: b = 4.54")
        own = rect
        others = [q for q in page.graph_facts.graph_rects if tuple(q) != tuple(own)]
        inside = [r for r in rows if _held(r, own) or not any(_held(r, q) for q in others)] \
            if any(_held(r, own) for r in rows) else []
    sample_texts = _text_samples(texts, reach, rows)
    marks_at = SortedIndex(markers, key=lambda m: m[0])
    on_keys: set[str] = set() if marked is None else marked
    stroked = {r.rgb for r in rows if r.stroked}
    # (its own samples first, when any is named: Liyanage_PhD-075's level
    # pieces of lines are no samples, its keys beside the grid)
    named_here = rect is not None and any(_held(r, rect) for r in inside) and _named_rows(inside, texts, False, sample_texts, marks_at, on_keys)
    found = named_here or _named_rows(rows, texts, False, sample_texts, marks_at, on_keys)
    if not found:
        # (numbers name the lines when only numbers stand beside three
        # samples or more: HasanHassan-PhDMarch2023-054's tRCD values 6,
        # 5, 4, 3 under the legend's title)
        # (each sample a colour of its own and a number of its own: one
        # tick number beside the ends of several lines names none of them -
        # 1209.1411v2-012's "3", w11093-031's "1")
        # (or of the samples flush left in one column, each a colour of its
        # own: ISSRE21-006's Figure 5, the ends of its lines' dashes beside
        # the next panel's tick labels)
        for some in (rows, _flush_column(rows)):
            found = _named_rows(some, texts, True, sample_texts, marks_at, on_keys)
            if len(found) >= _NUMBER_NAMES_MIN and len({f[3] for f in found}) == len({f[1] for f in found}) == len(found):
                break
            found = []
    names = _names_of(found, on_keys, series, stroked)
    return names


def _level_with(by_left: SortedIndex[_SampleRow], x: float) -> list[_SampleRow]:
    """The sample rows beginning at x."""
    near = by_left.between(x - 2 * _ROW_LEVEL_PT, x + 2 * _ROW_LEVEL_PT)
    return [q for q in near if abs(q.box[0] - x) <= _ROW_LEVEL_PT]


def _flush_column(rows: list[_SampleRow]) -> list[_SampleRow]:
    """The most samples that begin at one x, three or more, their colours
    all different; [] when none do."""
    # (filed by where they begin: technology-and-development-exploration-
    # data-035's thousands of rows, for each of its 30 graphs)
    keys = [q for q in rows if q.n >= 2 and width(q.box) > _SOLID_MIN_PT]
    if len(keys) < _NUMBER_NAMES_MIN:
        return []
    place = {id(q): i for i, q in enumerate(keys)}
    by_left = SortedIndex(keys, key=lambda q: q.box[0])
    best: list[_SampleRow] = []
    for x in dict.fromkeys(r.box[0] for r in rows):
        col = _level_with(by_left, x)
        if len(col) > len(best) and len({q.rgb for q in col}) == len(col):
            best = sorted(col, key=lambda q: place[id(q)])
    return best if len(best) >= _NUMBER_NAMES_MIN else []


_SHORT_DASH_PT = 2.5  # dash patterns compared: dashes up to 2.5 pt are short
_MARKED_PT = 1.0       # a marker on a sample: on its middle, within 1 pt each way
_NUMBER_NAMES_MIN = 3  # numbers name lines beside three samples or more (HasanHassan-PhDMarch2023-054: 4; 1209.1411v2-012 two tick numbers)


_REST_GAP_EMS = 0.52    # a label's next word: within 0.52 of a font size after it (Generalized_Linear_Models_in_R-book-245, past a bracket: 0.508)
_REST_LEVEL_EMS = 0.2   # on its baseline within 0.2 of a font size
_REST_SIZE_FRAC = 0.15  # in its size within 15%
_SPACE_EMS = 0.25       # a space is a quarter of the size wide
_REST_JOIN_EMS = 0.1    # pieces under a tenth of a font size apart are one word (2607.25361v1-005: 0.03)
_SCRIPT_MAX = 0.85      # a subscript: 0.5 to 0.85 of the label's size (0.70)
_SCRIPT_MIN = 0.5
_SCRIPT_LEVEL_EMS = 0.5  # its middle within half a font size of the label's (0.27)


def with_rest(t: Text, texts: list[Text], hole: float = 0.0) -> str:
    """A legend label with the words that follow it on its baseline, each
    within 0.6 of a font size of the last, in its size: words set in
    another font are items of their own (BanditAlgorithms_book-102's "ETC
    with", then an italic "m", then "in (6.5)"); a smaller one right after
    a word is its subscript (2607.25361v1-005: "M", a low 1, "-directed
    surrogate").  `hole`: words as far as this many font sizes on, past a
    letter that has no text."""
    s = t.size
    label, end, used = t.text.strip(), t.bbox[2], {id(t)}
    while True:
        nxt = [o for o in texts if id(o) not in used and not o.rotated and o.text.strip() and (
               abs(o.size - s) <= _REST_SIZE_FRAC * s and abs(o.p0[1] - t.p0[1]) <= _REST_LEVEL_EMS * s and
               0 <= o.bbox[0] - end <= max(_REST_GAP_EMS, hole) * s or
               _SCRIPT_MIN * s <= o.size < _SCRIPT_MAX * s and abs(o.center[1] - t.center[1]) < _SCRIPT_LEVEL_EMS * s and
               abs(o.bbox[0] - end) <= _REST_JOIN_EMS * s)]
        if not nxt:
            return label
        o = min(nxt, key=lambda u: u.bbox[0])
        # (of texts one over the other, the one a space on: stress-wk-split-text-turned's two legends)
        o = min((u for u in nxt if u is o or u.size == o.size and abs(u.p0[1] - o.p0[1]) < _REST_JOIN_EMS * s and u.bbox[0] < o.bbox[2] - _REST_JOIN_EMS * s), key=lambda u: abs(u.bbox[0] - end - _SPACE_EMS * s))
        label += (" " if o.bbox[0] - end > _REST_JOIN_EMS * s else "") + o.text.strip()
        end = o.bbox[2]
        used.add(id(o))


def _dash_unlike(a: list[float], b: list[float]) -> float:
    """How unlike two dash patterns are: the difference of their shares of
    short dashes (as a length in points, times 5) and of the median length
    of their long ones."""
    def sig(ls: list[float]) -> Point:
        short = [x for x in ls if x <= _SHORT_DASH_PT]
        long_ = [x for x in ls if x > _SHORT_DASH_PT]
        return len(short) / len(ls), (median(long_) if long_ else 0.0)
    (fa, la), (fb, lb) = sig(a), sig(b)
    return 5 * abs(fa - fb) + abs(la - lb)
