"""The legend of a line chart: each line sample named by the text beside it,
and each series' line matched to its sample.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

from ..geometry import (
    bbox_of,
    height,
    median,
    mid_x,
    mid_y,
    rect_distance,
    rect_of,
    vertices,
    width,
)
from ..model import RGB, Box, LineSeries, Path, Point, Text, text_of
from ..text.items import is_number

if TYPE_CHECKING:
    from ..page import Page


_SAMPLE_LEVEL_PT = 0.05  # a line sample is level within 0.05 pt
_SAMPLE_MAX_PT = 60      # and under 60 pt long
_GRAPH_REACH_FRAC = 0.25     # samples within a quarter of the graph's size of it
_DASH_FILL_PT = 1.5          # a filled dash is under 1.5 pt thick
_SAMPLE_SEGS = 3             # a stroked sample: up to 3 straight segments
_DASH_MAX_PT = 10            # and 1 to 10 pt long
_BAND_MAX_PT = 3             # a band sample is under 3 pt thick
_BAND_MIN_PT = 10            # and 10 to 60 pt long
_BAND_ASPECT = 5             # at least 5 times as long as thick
_ROW_GAP_PT = 6              # dashes of a row under 6 pt apart
_ROW_LEVEL_PT = 0.5          # level within 0.5 pt
_STROKED_GAP_PT = 0.3        # stroked dashes at least 0.3 pt apart
_STROKED_DASH_PT = 10        # and under 10 pt long
_SOLID_MIN_PT = 3            # a solid sample is over 3 pt long
_ON_LINE_CELL = 0.05         # a sample's end on a data line's vertex: the same 0.05 pt cell
_DOT_MIN_PT = 0.2            # a dot of a dotted sample: 0.2 to 1 pt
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


def legend_for_lines(series: Sequence[LineSeries], paths: list[Path], texts: list[Text], rect: Box | None = None, *, page: Page) -> dict[int, str]:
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
    1, 2, 3)."""
    names = {}
    samples: list[tuple[tuple[str, ...], RGB | None, Box]] = []    # (style, colour, box) of each piece
    dashed: list[tuple[RGB | None, Box, list[float]]] = []    # samples stroked with a dash pattern
    dots: set[Box] = set()                                     # dashes under 1 pt (dots)
    if rect is not None:
        mx, my = _GRAPH_REACH_FRAC * (width(rect)), _GRAPH_REACH_FRAC * (height(rect))
        area = (rect[0] - mx, rect[1] - my, rect[2] + mx, rect[3] + my)
        far = (rect[0] - 2 * mx, rect[1] - 2 * my, rect[2] + 2 * mx, rect[3] + 2 * my)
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
        d = rect_distance(box, cx, cy)
        return all(rect_distance(r, cx, cy) > d for r in page.graph_facts.graph_rects if tuple(r) != tuple(box))
    # (a piece of a data line is no sample: both its ends are the line's
    # vertices - cbook1_2-1507's lines of short pieces, one level piece
    # beside the label "<header>" named all 53 of them)
    corners = {(round(q[0] / _ON_LINE_CELL), round(q[1] / _ON_LINE_CELL)) for s in series for q in s["points"]}
    for p in paths:
        for sp in p.subpaths:
            pts = vertices(sp)
            b = bbox_of(pts)
            if rect is not None and not near_graph(mid_x(b), mid_y(b)):
                continue
            if len(pts) >= 2 and all((round(q[0] / _ON_LINE_CELL), round(q[1] / _ON_LINE_CELL)) in corners
                                     for q in (pts[0], pts[-1])):
                continue
            # (a level stroke of up to three straight segments: matplotlib
            # draws each sample as two, through its middle - 2406.11717v3-011)
            # (or straight curves, their control points level too:
            # BanditAlgorithms_book-102's pgfplots samples, two "c" segments)
            if p.stroke and not sp.closed and len(sp.segs) <= _SAMPLE_SEGS and \
                    (not sp.segs.has_curves() or all(abs(c[1] - sp.start[1]) < _SAMPLE_LEVEL_PT
                                                     for seg in sp.segs for c in seg[1:])) and \
                    abs(height(b)) < _SAMPLE_LEVEL_PT and 1 < width(b) < _SAMPLE_MAX_PT:
                # (strokes of 1 to 3 pt only as dashes of a row: a dash
                # pattern may end on a short one)
                dash = [d for d in (p.dash or ()) if d > 0]
                if dash:
                    # (stroked with a dash pattern: a dashed sample, its
                    # dashes the pattern's - BanditAlgorithms_book-102's
                    # dotted "Upper bound in (6.6)" over the solid "ETC")
                    dashed.append((p.stroke_rgb, b, list(p.dash or ())[0::2]))
                else:
                    samples.append((("solid",), p.stroke_rgb, b))
            elif p.fill and len(sp.segs) in (3, 4) and abs(height(b)) < _DASH_FILL_PT and 1 < width(b) < _DASH_MAX_PT:
                samples.append((("dashed",), p.fill_rgb, b))
            elif p.fill and not p.stroke and len(sp.segs) in (3, 4) and \
                    _DOT_MIN_PT <= max(width(b), height(b)) <= 1 and abs(height(b)) < _DASH_FILL_PT:
                # (a dot of a dotted sample, under 1 pt: in rows of four or
                # more only - BassModelWithExplanatoryParameters-003's Excel
                # dots, 0.66 x 0.3 pt)
                samples.append((("dashed",), p.fill_rgb, b))
                dots.add(b)
            elif p.fill and not p.stroke and len(sp.segs) in (3, 4) and \
                    0 < height(b) < _BAND_MAX_PT and _BAND_MIN_PT <= width(b) < _SAMPLE_MAX_PT and width(b) >= _BAND_ASPECT * (height(b)) and \
                    rect_of(sp):
                # a line sample filled as a thin band, its height the line's
                # width (2020.01.30.927558.full-012's "True value" and
                # "Slider value", 12.8 x 1.7 pt, for 0.7 pt strokes)
                samples.append((("solid",), p.fill_rgb, b))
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
    kept = [r for r in rows if (r.style == ("dashed",) or width(r.box) > _SOLID_MIN_PT)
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
    found = []                 # (style, colour, dash lengths, name)
    for r in rows:
        if r.n < 2:
            continue
        cy = mid_y(r.box)
        best = None
        for t in texts:
            if t["rotated"] or not text_of(t).strip() or is_number(t) or id(t) in sample_texts:
                continue
            gap = t["bbox"][0] - r.box[2]
            if -_LINE_LABEL_AFTER_EMS * t["size"] <= gap <= 2 * t["size"] and abs(t["center"][1] - cy) < _LINE_LABEL_LEVEL_EMS * t["size"] and \
                    (best is None or gap < best[0]):
                best = (gap, _with_rest(t, texts))
        if not best:
            # (or, with none to its right, a label ending just before it:
            # gnuplot sets the names flush right, left of their samples -
            # RAPL_in_Action_Experiences-013's "Power" and "Temperature")
            for t in texts:
                if t["rotated"] or not text_of(t).strip() or is_number(t) or id(t) in sample_texts:
                    continue
                gap = r.box[0] - t["bbox"][2]
                if -_LINE_LABEL_AFTER_EMS * t["size"] <= gap <= 2 * t["size"] and \
                        abs(t["center"][1] - cy) < _LINE_LABEL_LEVEL_EMS * t["size"] and \
                        (best is None or gap < best[0]):
                    best = (gap, text_of(t).strip())
        if not best:
            continue
        found.append((r.style, r.rgb, r.lens, best[1]))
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
