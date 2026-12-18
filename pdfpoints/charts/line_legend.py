"""The legend of a line chart: each line sample named by the text beside it,
and each series' line matched to its sample.
"""

from __future__ import annotations

import bisect
from collections.abc import Sequence
from typing import TYPE_CHECKING

from ..geometry import (
    height,
    median,
    mid_x,
    mid_y,
    rect_distance,
    width,
)
from ..model import RGB, Box, LineSeries, Path, Point, Text, text_of
from ..text.items import is_number
from .samples import legend_samples

if TYPE_CHECKING:
    from ..page import Page


_GRAPH_REACH_FRAC = 0.25     # samples within a quarter of the graph's size of it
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


class _SampleRow:
    """A legend's line sample being gathered from its pieces: its style
    (("solid",), ("dashed",), ("stroked-dashes",) while stroked dashes are
    joined), colour, box, number of pieces, the length of its last stroked
    dash, its dashes' lengths, and whether a dot began it."""
    __slots__ = ("box", "dot", "last", "lens", "n", "rgb", "style")

    def __init__(self, style: tuple[str, ...], rgb: RGB | None, box: Box, n: int,
                 last: float = 0.0, lens: list[float] | None = None) -> None:
        self.style, self.rgb, self.box, self.n = style, rgb, box, n
        self.last = last
        self.lens: list[float] = lens if lens is not None else []
        self.dot = False


def legend_for_lines(series: Sequence[LineSeries], paths: list[Path], texts: list[Text], rect: Box | None = None, *, page: Page,
                     labelled: Box | None = None, grid: bool = False) -> dict[int, str]:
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
    (FSE21-010's legend under 18 panels)."""
    names = {}
    samples: list[tuple[tuple[str, ...], RGB | None, Box]] = []    # (style, colour, box) of each piece
    dashed: list[tuple[RGB | None, Box, list[float]]] = []    # samples stroked with a dash pattern
    dots: set[Box] = set()                                     # dashes under 1 pt (dots)
    if rect is not None:
        o = labelled or rect
        # (a panel of a facet grid: the grid's size - FSE21-010)
        sized = o if grid else rect
        mx, my = _GRAPH_REACH_FRAC * (width(sized)), _GRAPH_REACH_FRAC * (height(sized))
        area = (o[0] - mx, o[1] - my, o[2] + mx, o[3] + my)
        far = (o[0] - 2 * mx, o[1] - 2 * my, o[2] + 2 * mx, o[3] + 2 * my)
        box: Box = rect                     # (near_graph is asked only with a rect)

    def near_graph(cx: float, cy: float) -> bool:
        # within a quarter of the graph's size, or within half of it when
        # no other graph of the page is nearer (Sovinsky-paper-017: a
        # two-row legend under the x axis title, its second key 49 pt below
        # a 161 pt plot)
        if area[0] <= cx <= area[2] and area[1] <= cy <= area[3]:
            return True
        if not (far[0] <= cx <= far[2] and far[1] <= cy <= far[3]):
            return False
        if grid:
            return False                      # (a grid's panels: within its reach only - lattice-panels' 216)
        d = rect_distance(box, cx, cy)
        return all(rect_distance(r, cx, cy) > d for r in page.graph_facts.graph_rects if tuple(r) != tuple(box))
    # (a piece of a data line is no sample: both its ends are the line's
    # vertices - cbook1_2-1507's lines of short pieces, one level piece
    # beside the label "<header>" named all 53 of them)
    corners = {(round(q[0] / _ON_LINE_CELL), round(q[1] / _ON_LINE_CELL)) for s in series for q in s["points"]}
    for sm in legend_samples(paths):
        b = sm.outline
        if rect is not None and not near_graph(mid_x(b), mid_y(b)):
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
        samples.append((sm.style, sm.rgb, sm.box))
        if sm.kind == "dot":
            dots.add(sm.box)            # (in rows of four or more only)
    # rows of dashes form one sample; so do short strokes in a row with gaps
    # between them, dashes stroked one by one (Sovinsky-paper-017's
    # "- - - - -" key, five strokes 2.5 pt apart)
    # (samples are taken left to right, so a row ending 6 pt or more left of
    # one is never continued again: only the open rows of a colour are
    # tried, in the order they were begun - every sample against every row
    # took minutes on ESEUR-slowpages' thousands of short strokes)
    rows: list[_SampleRow] = []
    open_rows: dict[RGB | None, list[_SampleRow]] = {}
    for st, rgb, b in sorted(samples, key=lambda s: s[2][0]):
        live = open_rows[rgb] = [r for r in open_rows.get(rgb, ()) if b[0] - r.box[2] < _ROW_GAP_PT]
        if st == ("dashed",):
            for r in live:
                if r.style == st and r.rgb == rgb and abs(r.box[1] - b[1]) < _ROW_LEVEL_PT and 0 <= b[0] - r.box[2] < _ROW_GAP_PT:
                    r.box = (r.box[0], min(r.box[1], b[1]), b[2], max(r.box[3], b[3]))
                    r.n += 1
                    r.lens.append(width(b))
                    break
            else:
                row = _SampleRow(st, rgb, b, 1, lens=[width(b)])
                rows.append(row)
                live.append(row)
                row.dot = b in dots
        else:
            for r in live:
                if r.rgb == rgb and r.style != ("dashed",) and abs(r.box[1] - b[1]) < _ROW_LEVEL_PT and \
                        _STROKED_GAP_PT <= b[0] - r.box[2] < _ROW_GAP_PT and width(b) < _STROKED_DASH_PT and r.last < _STROKED_DASH_PT:
                    r.style = ("stroked-dashes",)
                    r.box = (r.box[0], min(r.box[1], b[1]), b[2], max(r.box[3], b[3]))
                    r.last = width(b)
                    break
            else:
                row = _SampleRow(st, rgb, b, 2, last=width(b))
                rows.append(row)
                live.append(row)
    for r in rows:
        if r.style == ("stroked-dashes",):
            r.style = ("dashed",)
    # (a stroked row's own dash lengths were never gathered: [])
    # (or short solid keys, under 3 pt, three or more of different colours
    # down one column: ggplot2's keys of a tiny key width - Liyanage_PhD-
    # 075's seven keys of 0.87 pt)
    short = [r for r in rows if r.style != ("dashed",) and width(r.box) <= _SOLID_MIN_PT and not r.dot]
    column = {id(r) for r in short
              if len({q.rgb for q in short if abs(q.box[0] - r.box[0]) <= _ROW_LEVEL_PT}) >= _SHORT_KEYS_MIN}
    kept = [r for r in rows if (r.style == ("dashed",) or width(r.box) > _SOLID_MIN_PT or id(r) in column)
            and not (r.dot and r.n < _DOT_ROW_MIN)]
    rows = kept + [_SampleRow(("dashed",), rgb, b, 2, lens=dl) for rgb, b, dl in dashed if width(b) > _SOLID_MIN_PT]
    # samples set as text: a run of underscores or dashes is a solid line,
    # of full stops a dotted one (640000.640010-007's legend: "_______"
    # beside "Model Output", ". . . . . . . ." beside "Actual Output")
    sample_texts = set()
    for t in texts:
        squeezed = text_of(t).replace(" ", "")
        if t["rotated"] or len(squeezed) < _TEXT_SAMPLE_MIN:
            continue
        b = t["bbox"]
        if rect is not None and not near_graph(mid_x(b), mid_y(b)):
            continue
        if set(squeezed) <= set("_\u2014\u2013-"):
            style = ("solid",)
        elif set(squeezed) <= set(".\u00b7\u2026"):
            style = ("dashed",)
        else:
            continue
        sample_texts.add(id(t))
        rows.append(_SampleRow(style, t.get("rgb") or (0.0, 0.0, 0.0), b, 2))
    def matched(numbers: bool) -> list[tuple[tuple[str, ...], RGB | None, list[float], str]]:
        found = []                 # (style, colour, dash lengths, name)
        # (the words a label may be, by height, so that a row looks only at
        # those level with it, in their order on the page: ESEUR page 308's
        # thousand rows against every word made 4 million tests)
        words = [(k, t) for k, t in enumerate(texts)
                 if not t["rotated"] and text_of(t).strip() and (numbers or not is_number(t)) and id(t) not in sample_texts]
        words.sort(key=lambda kt: kt[1]["center"][1])
        word_ys = [t["center"][1] for _k, t in words]
        level = _LINE_LABEL_LEVEL_EMS * max((t["size"] for _k, t in words), default=0.0)
        for r in rows:
            if r.n < 2:
                continue
            cy = mid_y(r.box)
            best = None
            beside = [t for _k, t in sorted(words[bisect.bisect_left(word_ys, cy - level):
                                                  bisect.bisect_right(word_ys, cy + level)], key=lambda kt: kt[0])]
            for t in beside:
                gap = t["bbox"][0] - r.box[2]
                if -_LINE_LABEL_AFTER_EMS * t["size"] <= gap <= 2 * t["size"] and abs(t["center"][1] - cy) < _LINE_LABEL_LEVEL_EMS * t["size"] and \
                        (best is None or gap < best[0]):
                    best = (gap, _with_rest(t, texts))
            if not best:
                # (or, with none to its right, a label ending just before it:
                # gnuplot sets the names flush right, left of their samples -
                # RAPL_in_Action_Experiences-013's "Power" and "Temperature")
                for t in beside:
                    gap = r.box[0] - t["bbox"][2]
                    if -_LINE_LABEL_AFTER_EMS * t["size"] <= gap <= 2 * t["size"] and \
                            abs(t["center"][1] - cy) < _LINE_LABEL_LEVEL_EMS * t["size"] and \
                            (best is None or gap < best[0]):
                        best = (gap, text_of(t).strip())
            if not best:
                continue
            found.append((r.style, r.rgb, r.lens, best[1]))
        return found
    found = matched(False)
    if not found:
        # (numbers name the lines when only numbers stand beside three
        # samples or more: HasanHassan-PhDMarch2023-054's tRCD values 6,
        # 5, 4, 3 under the legend's title)
        # (each sample a colour of its own and a number of its own: one
        # tick number beside the ends of several lines names none of them -
        # 1209.1411v2-012's "3", w11093-031's "1")
        found = matched(True)
        if len(found) < _NUMBER_NAMES_MIN or len({f[3] for f in found}) < len(found) or \
                len({f[1] for f in found}) < len(found):
            found = []
    for st, rgb, dl, name in found:
        mates = [f for f in found if f[0][0] == st[0] and f[1] == rgb]
        for i, s in enumerate(series):
            if s["style"][0] != st[0] or s["rgb"] != rgb:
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


_SHORT_DASH_PT = 2.5  # dash patterns compared: dashes up to 2.5 pt are short
_NUMBER_NAMES_MIN = 3  # numbers name lines beside three samples or more (HasanHassan-PhDMarch2023-054: 4; 1209.1411v2-012 two tick numbers)


_REST_GAP_EMS = 0.6     # a label's next word: within 0.6 of a font size after it
_REST_LEVEL_EMS = 0.2   # on its baseline within 0.2 of a font size
_REST_SIZE_FRAC = 0.15  # in its size within 15%


def _with_rest(t: Text, texts: list[Text]) -> str:
    """A legend label with the words that follow it on its baseline, each
    within 0.6 of a font size of the last, in its size: words set in
    another font are items of their own (BanditAlgorithms_book-102's "ETC
    with", then an italic "m", then "in (6.5)")."""
    s = t["size"] or 1.0
    label, end, used = text_of(t).strip(), t["bbox"][2], {id(t)}
    while True:
        nxt = [o for o in texts if id(o) not in used and not o["rotated"] and text_of(o).strip() and
               abs(o["size"] - s) <= _REST_SIZE_FRAC * s and abs(o["p0"][1] - t["p0"][1]) <= _REST_LEVEL_EMS * s and
               0 <= o["bbox"][0] - end <= _REST_GAP_EMS * s]
        if not nxt:
            return label
        o = min(nxt, key=lambda u: u["bbox"][0])
        label += " " + text_of(o).strip()
        end = o["bbox"][2]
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
