"""Legend keys and their labels: a marker or line sample with a label to its
right; legends of colour swatches numbered 1, 2, 3 ...; legends whose
labels are numbers.
"""

from __future__ import annotations

import bisect
import math
import re
from collections.abc import Iterable, Sequence
from typing import TYPE_CHECKING

from ...charts.samples import legend_samples
from ...geometry import even_step, median, mid_y, path_bbox, subpath_bbox, width
from ...marks.text_markers import MARK_CHARS
from ...model import (
    BAND_SHAPES,
    Blob,
    Box,
    Line,
    Path,
    Pt,
    Symbol,
    Text,
    number_of,
    text_of,
)
from ...parts import parts_of
from ...scope import once_a_page
from ...spatial import BoxGrid, SortedIndex
from ...text.axis_ends import in_text_column
from ...text.items import is_number, is_point_note

if TYPE_CHECKING:
    from ...page import Page


_KEY_SAMPLE_MIN_PT = 2   # a sample beside a marker legend key: over 2 pt long (Bach-PhD-132)


def legend_line_samples(paths: list[Path]) -> list[Line]:
    """The line samples of legend entries (charts.samples: level strokes,
    filled dashes and bands, round-capped outlines) over 2 pt long, as
    (left, right, level)."""
    return [Line(sm.box[0], sm.box[2], mid_y(sm.box)) for sm in legend_samples(paths)
            if width(sm.box) > _KEY_SAMPLE_MIN_PT]


def find_legend(symbols: list[Symbol], texts: list[Text], hlines: Sequence[Line] = (), *, page: Page) -> dict[int, str]:
    """Legend keys: a marker with a (non-numeric) label just to its right on
    the same line - measured from the end of the line sample the marker sits
    on, if any.  Returns {symbol index: label}.

    Markers stacked on one spot (and repeated line samples) are looked at
    once: ThomasBockPhD-073 stacks tens of thousands of identical markers,
    each with its own line sample, and looking at each pair took minutes.
    Every copy gets the key its spot gets."""
    # (lists only for the spots with copies, and the table of spots let go
    # before the search: Eljabri-PhD-155's 78 000 curve vertices, each on
    # a spot of its own, took 16 MB in lists of one)
    first: dict[tuple[float, float, float], int]
    dups: dict[int, list[int]]
    first, dups = {}, {}
    for i, s in enumerate(symbols):
        j = first.setdefault((s.cx, s.cy, s.size), i)
        if j != i:
            dups.setdefault(j, []).append(i)
    if not dups:
        del first
        return _find_legend(symbols, texts, set(hlines), [1] * len(symbols), page=page)
    rep_of = list(first.values())        # (in increasing order)
    del first
    reps = [symbols[i] for i in rep_of]
    keys = _find_legend(reps, texts, set(hlines), [1 + len(dups.get(i, ())) for i in rep_of], page=page)
    out = {}
    for r, label in keys.items():
        out[rep_of[r]] = label
        for i in dups.get(rep_of[r], ()):
            out[i] = label
    return out


_FRAME_LONG_PT = 20     # BayesianModelsCog_ReverseEngMind-114: a frame holding markers, 20 pt long or more (54)
_FRAME_MARKS_MIN = 3    # and holding 3 marks or more (BayesianModelsCog_ReverseEngMind-114: 60 dots)
_FRAME_ACROSS_PT = 5    # and 5 pt across (a square marker's outline is no frame: log-inset, mpl-twin-axes)
_LEAD_LEVEL_EMS = 0.5  # a value read out after a lead-in: level within half a font size
_LEAD_GAP_EMS = 1.5    # within 1.5 font sizes after it


def _reads_out_value(t: Text, texts: list[Text]) -> bool:
    """Text ending in a colon with a number just after it on its line."""
    if not t.text.strip().endswith(":"):
        return False
    size = t.size
    return any(is_number(o) and abs(o.center[1] - t.center[1]) < _LEAD_LEVEL_EMS * size and
               0 <= o.bbox[0] - t.bbox[2] <= _LEAD_GAP_EMS * size for o in texts)


_LABEL_MAX_CHARS = 60       # a legend label is at most 60 characters
_PARAGRAPH_WORDS = 6   # 2105.11679-003: lines of a paragraph, six words or more each (9 and 11)
_UNIT_KEYS_MIN = 3          # numbers with units name series for 3 keys of different looks or more (Fuchs_PhD-062)
LABEL_LEVEL_EMS = 0.6      # a label level with its key: within 0.6 of a font size
_SAMPLE_CELL_PT = 8.0       # line samples filed in cells of 8 pt
_SAMPLE_REACH_PT = 0.5      # a key on a sample: within 0.5 pt of its ends
_SAMPLE_LEVEL_SIZES = 0.3   # and 0.3 of the key's size across
_LABEL_BEFORE_EMS = 0.2     # a label starts from 0.2 of a font size before the key's right
_LABEL_AFTER_EMS = 3        # to 3 font sizes after it
_NEAR_KEYS_EMS = 20         # keys beside a label: within 20 font sizes to its right
_HELPER_GLYPH = 0.3         # glyphs under 0.3 of the label's size are invisible helpers
_SUBSCRIPT_MAX = 0.9        # a subscript is under 0.9 of the label's size
_SUBSCRIPT_BACK_EMS = 0.1   # it starts from 0.1 of a font size before the label's end
_SUBSCRIPT_GAP_EMS = 0.3    # to 0.3 after
_SUBSCRIPT_LEVEL_EMS = 0.7  # level within 0.7 of a font size
_NEXT_WORD_SIZE = 0.05      # the next word of a label: its size within 5%
_NEXT_WORD_GAP_EMS = 0.4    # within 0.4 of a font size after
_NEXT_WORD_LEVEL_EMS = 0.1  # on the label's baseline within 0.1 of a font size
_CURVE_NEIGHBOUR = 0.5      # a marker on a dense curve has neighbours within half its size across
_CURVE_MIN_GAP = 0.25       # from a quarter of its size
_CURVE_SIZE_RATIO = 2.0     # a neighbour at most twice its size
_ONE_KEY_PT = 0.5           # of markers of other looks before a label's key, those ending before its left side (or 0.5 pt into it) are no keys
_STACKED_PT = 1.6           # stacked legend entries line up within 1.6 pt (ITRS_2011ExecSum-031: 1.5)
_STACKED_ROWS_EMS = 4       # rows within 4 font sizes per entry (those between two


                            # keys of a column, and the copies of the upper: two
                            # labelled points that happen to line up 86 pt apart
                            # are no legend - s41586-025-09215-4-005's "Claude 2"
                            # over "Llama")


_KEY_BOX_SIZES = 3.0  # a legend's box: three times as wide as its key or more (9955e8d45ed6: 14)
_COVER_WHITE = 0.97   # a white box covers what is under it, opaque or not


@once_a_page
def _covers(paths: list[Path]) -> SortedIndex[tuple[int, Box]]:
    """The boxes of the filled paths that hide what is under them, opaque
    or white (matplotlib's legend box is 80% opaque), by drawing step."""
    return SortedIndex(((p.idx, path_bbox(p)) for p in paths
                        if p.fill and (p.opaque or (p.fill_rgb is not None and min(p.fill_rgb) >= _COVER_WHITE))), key=lambda q: q[0])


def _covered_before(o: Symbol, s: Symbol, page: Page) -> bool:
    """Is mark o wholly under a filled path, opaque or white, drawn after
    it and before mark s (a legend's box over a data point, the key drawn
    on it), or outside such a box that holds mark s (a point half under the
    side of the legend's box: pdf-stress seed 13's 9955e8d45ed6)?  By the
    path's box."""
    a, b = o.idx, s.idx
    if a < 0 or b <= a + 1:
        return False
    h, k = o.size / 2, _KEY_BOX_SIZES * s.size / 2
    for _step, (x0, y0, x1, y1) in _covers(page.drawn.paths).between(a, b, lo_open=True, hi_open=True):
        if x0 <= o.cx - h and o.cx + h <= x1 and y0 <= o.cy - h and o.cy + h <= y1:
            return True
        if x0 <= s.cx - s.size / 2 and s.cx + k <= x1 and y0 <= s.cy - s.size / 2 and s.cy + s.size / 2 <= y1 and \
                x1 - x0 >= _KEY_BOX_SIZES * s.size:
            return True
    return False


def _label_texts(texts: list[Text]) -> tuple[set[int], SortedIndex[Text]]:
    """The texts that may name a key, by height on the page, and the ids of
    those that are a number with its unit."""
    # possible labels (a long line of a paragraph is none), by height on
    # the page, so each marker only looks at the texts on its own line
    # (a lead-in to a value - "RMSE: 2.14", in a fit annotation beside a
    # stray data point, ThomasBockPhD-073 - names no series)
    # (a marker set as text, "×", names nothing - cbook1_2-1507)
    # (a number with its unit may name a series - Fuchs_PhD-062's "45nm"
    # ... "5nm", one per process - kept below only when three keys of
    # different looks or more are named so)
    with_unit = {id(t) for t in texts if is_number(t) and any(ch.isalpha() for ch in t.text)}
    labels = SortedIndex([t for t in texts
                          if not ((is_number(t) and id(t) not in with_unit) or t.rotated or not t.text.strip()
                                  or t.text.strip() in MARK_CHARS or is_point_note(t)
                                  or len(t.text.strip()) > _LABEL_MAX_CHARS) and not _reads_out_value(t, texts)
                          # (a line of a paragraph beside the plot is no
                          # label: 2105.11679-003's "critical value ... is
                          # compatible with a prob-" by its lines' ends)
                          # (justified: a legend's rows of entries side
                          # by side start level but end apart - 2411.16433v1-
                          # 066's "N2PO × N2DO" ..., 2408.10327v1-008's)
                          and not in_text_column(t, texts, _PARAGRAPH_WORDS, justified=True)],
                         key=lambda t: t.center[1])
    return with_unit, labels


def _mark_frames(page: Page, symbols: list[Symbol]) -> list[Box]:
    """The page's plot-sized stroked frames that hold marks."""
    # (plot-sized frames only, holding three marks or more: a square
    # marker's own outline, a legend patch, a key's box are none -
    # mpl-marimekko's 20 x 7 pt patches, gg-free-space-facets' key boxes)
    frames = [r.box for r in parts_of(page).frames
              if max(r.w, r.h) >= _FRAME_LONG_PT and min(r.w, r.h) >= _FRAME_ACROSS_PT and
              # (nor run out of its window: 2507.19457v2-030's bars, from
              # their 0 unseen down through the scatter plot below)
              ((c := r.path.clip) is None or r.box[0] >= c[0] - 1 and r.box[1] >= c[1] - 1 and
               r.box[2] <= c[2] + 1 and r.box[3] <= c[3] + 1)]
    # (on the page: a box plot's box run off it to a clipped quartile far
    # below is none - ISCME2019Zeinab-008's)
    pb = page.media
    if pb is not None:
        frames = [f for f in frames if f[0] >= pb[0] - 1 and f[1] >= pb[1] - 1 and f[2] <= pb[2] + 1 and f[3] <= pb[3] + 1]
    if frames:
        by_cy = SortedIndex(symbols, key=lambda u: u.cy)
        frames = [f for f in frames
                  if sum(1 for u in by_cy.between(f[1], f[3]) if f[0] < u.cx < f[2]) >= _FRAME_MARKS_MIN]
    return frames


def _key_sides(symbols: list[Symbol], hl_grid: BoxGrid[Line]) -> tuple[dict[int, float], dict[int, float]]:
    """Where each marker that may be a key ends on the right, and where the
    line sample through it begins: {marker: x}."""
    rights: dict[int, float] = {}
    lefts: dict[int, float] = {}        # (where its line sample begins)
    for i, s in enumerate(symbols):
        # (a bar stands on the baseline: never a key - the tallest bars of
        # Memory_systems_cacheDRAMdisk-051 reach the subtitle beside them.
        # A box plot's legend key is read as a little box plot, and must be
        # found as a key: Seongmin-PhD-044)
        if s.shape in ("bar", "stem", "tick", "tile", "errorbar", "area") or s.shape in BAND_SHAPES or s.bean:
            continue                 # (nor a bean plot's point: its category names it -
                                     # Mohamed_Rakha_PhD-101's "Classical")
        right = s.cx + s.size / 2
        tol = _SAMPLE_LEVEL_SIZES * max(s.size, 1.0)
        for x0, x1, y in hl_grid.near((s.cx, s.cy - tol, s.cx, s.cy + tol)):
            if x0 - _SAMPLE_REACH_PT <= s.cx <= x1 + _SAMPLE_REACH_PT and abs(y - s.cy) < tol:
                right = max(right, x1)
                lefts[i] = min(lefts.get(i, x0), x0)
        rights[i] = right
    return rights, lefts


def _leaving_insets(page: Page, rights: dict[int, float],
                    symbols: list[Symbol]) -> list[tuple[float, Box]]:
    """The keys (their x, the inset) whose line sample runs out of an inset."""
    insets = [r for r in page.graph_facts.graph_rects if any(
        q is not r and q[0] <= r[0] and q[1] <= r[1] and r[2] < q[2] and r[3] <= q[3] for q in page.graph_facts.graph_rects)]
    leaving = [(symbols[i].cx, r) for r in insets for i, right in rights.items()
               if r[0] < symbols[i].cx < r[2] < right and r[1] < symbols[i].cy < r[3]]
    return leaving


def _nearest_label(labels: SortedIndex[Text], s: Symbol, reach: Pt, right: float,
                   within: list[Box],
                   leaving: list[tuple[float, Box]]) -> tuple[float, Text] | None:
    """The nearest text after a key, level with it: (gap, text), or None."""
    best = None
    for t in labels.between(s.cy - reach, s.cy + reach):
        size = t.size
        gap = t.bbox[0] - right
        if not (-_LABEL_BEFORE_EMS * size <= gap <= _LABEL_AFTER_EMS * size):
            continue
        if abs(t.center[1] - s.cy) > LABEL_LEVEL_EMS * size:
            continue
        # text outside the graph that holds the marker (a data point at
        # the edge of the plot next to the body text) is no legend label
        # (its left end inside counts: a legend over the plot's top
        # right corner, its labels running out of the box -
        # BayesianModelsCog_ReverseEngMind-445's "Human" and "Model")
        # (and so for a stroked frame holding the marker that is no
        # graph: BayesianModelsCog_ReverseEngMind-114's unlabelled
        # scatter panels, a dot by the right side of one beside the
        # next panel's letter "B" read as a key)
        if any(r[0] < s.cx < r[2] and r[1] < s.cy < r[3] and
               not (r[0] <= t.center[0] <= r[2] and r[1] <= t.center[1] <= r[3]) and
               not (r[0] <= t.bbox[0] <= r[2] and r[1] <= t.center[1] <= r[3]) and
               not any(q is r and abs(cx - s.cx) <= _STACKED_PT for cx, q in leaving)
               for r in within):
            continue
        if best is None or gap < best[0]:
            best = (gap, t)
    return best


COMPARISONS = frozenset("<>=\u2264\u2265\u2248~")     # a sign before a number, one name with it
_HEADING_SIZE = 0.1       # a heading: over a tenth larger or smaller than the number before it (green-fuzzing-011: 6.3 pt, 4.9)


def _past_a_number(numbers: SortedIndex[Text], s: Symbol, right: float, t: Text) -> bool:
    """Does a number of another size stand between a key and the text t:
    the key's own name, t the heading of the next legend in the row
    (green-fuzzing-011: the key "2" before "Avg. Number of Missed Bugs:")?"""
    return any(right - _LABEL_BEFORE_EMS * u.size <= u.bbox[0] and u.bbox[2] <= t.bbox[0] and not u.rotated and
               abs(u.center[1] - s.cy) <= LABEL_LEVEL_EMS * u.size and abs(u.size - t.size) > _HEADING_SIZE * t.size
               for u in numbers.between(s.cy - t.size, s.cy + t.size))


def _whole_label(t: Text, by_y: SortedIndex[Symbol], by_left: list[Text]) -> str:
    """A label with the subscripts, superscripts and words set as separate
    pieces after it, up to its last word that is no number."""
    # (markers: not the legend's frame box; the markers at the label's
    # height found by bisection: thousands of points beside a label
    # took minutes on ESEUR-slowpages)
    ty, reach_y = t.center[1], 2 * t.size
    near_keys = [u for u in by_y.between(ty - reach_y, ty + reach_y)
                 if u.size < 2 * t.size and abs(u.cy - ty) < reach_y
                 and t.bbox[2] < u.cx < t.bbox[2] + _NEAR_KEYS_EMS * t.size]
    # subscripts / superscripts that continue the label: f + 16
    # (found once per label: they depend on it alone - ESEUR page
    # 308's thousands of points beside one label each read every
    # word of the page again)
    end = t.bbox[2]
    label = whole = t.text.strip()       # (the label up to its last word that is no number)
    joined: set[int] = set()

    def script(o: Text, at: float, t: Text = t, joined: set[int] = joined) -> bool:
        return o is not t and id(o) not in joined and o.size < _SUBSCRIPT_MAX * t.size and \
            o.size >= _HELPER_GLYPH * t.size and \
            -_SUBSCRIPT_BACK_EMS * t.size <= o.bbox[0] - at < _SUBSCRIPT_GAP_EMS * t.size and \
            abs(o.center[1] - t.center[1]) < _SUBSCRIPT_LEVEL_EMS * t.size
    for o in by_left:
        if o.size < _HELPER_GLYPH * t.size or id(o) in joined:
            continue                 # invisible helper glyphs
        if script(o, end):
            # (a subscript and a superscript set one over the other,
            # the lower first: 2411.16433v1-066's legend names, N
            # with 2 below and PO above -> "N2PO")
            stack = sorted((u for u in by_left if u is o or script(u, o.bbox[0])),
                           key=lambda u: u.center[1])
            for u in stack:
                label += u.text.strip()
                joined.add(id(u))
            end = max(u.bbox[2] for u in stack)
            whole = label
        elif o is not t and abs(o.size - t.size) <= _NEXT_WORD_SIZE * t.size and \
                0 < o.bbox[0] - end <= _NEXT_WORD_GAP_EMS * t.size and \
                abs(o.p0[1] - t.p0[1]) < _NEXT_WORD_LEVEL_EMS * t.size and \
                not o.rotated and \
                not any(end < u.cx < o.bbox[0] and
                        abs(u.cy - t.center[1]) < t.size for u in near_keys):
            # the next word of the label, set as a separate piece
            # ("FULL" in small capitals, then "higher"); a number
            # only when a word follows it (economies-open-
            # intelligence-005's "Top 20 (Inclusive)")
            compared = label in COMPARISONS
            label += " " + o.text.strip()
            end = o.bbox[2]
            # (or after a sign of comparison: green-fuzzing-011's "≤ 1")
            if o.value is None or compared:
                whole = label
    return whole


def _one_key_a_label(entries: dict[int, tuple[str, Text]], symbols: list[Symbol], rights: dict[int, float]) -> None:
    """Of several markers of different looks before one label, the key alone
    is kept."""
    # (one marker keys a label: of several of different looks before it,
    # the key (below), the others wholly before the key data - a point
    # hidden under the legend's box just left of the key: pdf-stress seed
    # 20, 31bb4f3a0262's orange point ending 0.5 pt before the blue
    # "alpha" key)
    by_label: dict[int, list[int]] = {}
    for i, (_lab, t) in entries.items():
        if symbols[i].shape != "line":
            by_label.setdefault(id(t), []).append(i)
    for ids in by_label.values():
        if len({(symbols[i].shape, symbols[i].rgb) for i in ids}) > 1:
            # (the key: the one most level with the label, then the nearest -
            # 2401.16279-023's "IDD5B": its green square level with it, a
            # blue plus of the data 2.8 pt higher just before the square)
            ty = entries[ids[0]][1].center[1]
            k = min(ids, key=lambda i: (round(abs(symbols[i].cy - ty), 1), -rights[i]))
            left = symbols[k].cx - symbols[k].size / 2
            # (wholly before the key, to 0.5 pt into it, and of another look:
            # the layers of one key overlap - a ggplot2 key's grey band
            # swatch behind its point, schumpeter-001)
            look = (symbols[k].shape, symbols[k].rgb)
            for i in ids:
                if rights[i] <= left + _ONE_KEY_PT and (symbols[i].shape, symbols[i].rgb) != look:
                    del entries[i]


def _beside_key(o: Symbol, s: Symbol, left: float, page: Page) -> bool:
    """Is mark o a neighbour of key s along a curve: level with it, as
    large at most, just left or right of it?  (`left`: where the key's line
    sample begins.)"""
    # (heat map tiles under a key are no curve: the legend drawn over
    # Energy-Efficient_GPU_AllocFreqMan-008's heat map; nor the corners of
    # lines passing the key: ESEUR-213's curves through its legends)
    if o.shape in ("tile", "line", *BAND_SHAPES):
        return False
    # (nor the legend's own background, a box several times the key's size:
    # 2204.06531-006's 41 pt box behind its 10 pt "links" key)
    if o.size > _CURVE_SIZE_RATIO * s.size or abs(o.cy - s.cy) >= _CURVE_NEIGHBOUR * s.size or \
            not _CURVE_MIN_GAP * s.size < abs(o.cx - s.cx) < 2.0 * s.size:
        return False
    # (nor an empty box the key's line sample begins in: R's legend(fill =
    # NA, lty =, pch =) - pdf-stress seed 18's d71d10472434)
    if o.shape in ("square", "rectangle") and not o.filled and left <= o.cx < s.cx:
        return False
    # (nor a point painted over by a box before the key was drawn: pdf-
    # stress seed 20, 31bb4f3a0262's orange point under the legend's box,
    # 4.5 pt left of the blue "alpha" key)
    return not _covered_before(o, s, page)


def _drop_curve_points(symbols: list[Symbol], page: Page, keys: dict[int, str], lefts: dict[int, float]) -> None:
    """Leave out the keys that have neighbours just beside them, as markers
    along a dense data curve have."""
    grid: dict[tuple[int, int], list[int]] = {}
    cell = max(1.0, median(s.size for s in symbols))
    for j, s in enumerate(symbols):
        grid.setdefault((int(s.cx // cell), int(s.cy // cell)), []).append(j)
    rects = page.graph_facts.graph_rects

    def in_plot(u: Symbol) -> bool:
        # (within half its size: a point on the plot's corner, its centre
        # rounded a little outside - the cairo copy of the user's
        # reportlab-svg-wkhtmltopdf-sigdigits)
        h = u.size / 2
        return any(r[0] - h <= u.cx <= r[2] + h and r[1] - h <= u.cy <= r[3] + h for r in rects)
    for i in list(keys):
        s = symbols[i]
        reach = 2.0 * s.size
        # (a key well outside every plot - farther than its size - has no
        # curve neighbour in one: the user's reportlab-svg-libreoffice-
        # sigdigits, its "anchor" key 11 pt right of the data point at
        # the plot's corner; a point on a plot's edge is no key -
        # 0307278v2-003)
        sz = s.size
        outside = not any(r[0] - sz <= s.cx <= r[2] + sz and r[1] - sz <= s.cy <= r[3] + sz for r in rects)
        gx, gy = int(s.cx // cell), int(s.cy // cell)
        n = int(reach // cell) + 1
        for dx in range(-n, n + 1):
            for dy in (-1, 0, 1):
                for j in grid.get((gx + dx, gy + dy), ()):
                    o = symbols[j]
                    if j != i and _beside_key(o, s, lefts.get(i, math.inf), page) and not (outside and in_plot(o)):
                        keys.pop(i, None)


def _lined_up(keys: dict[int, str], symbols: list[Symbol], entries: dict[int, tuple[str, Text]],
              weight: list[int]) -> tuple[list[int], set[int]]:
    """The keys (all, and those that line up with another, stacked or side by
    side, as a legend's entries do)."""
    ids = list(keys)
    grouped: set[int] = set()
    # (each key against the keys of its column - within _STACKED_PT across -
    # and of its row - within 1 pt up the page - only, and the weight of
    # the keys between two of a column summed from the column sorted up
    # the page: ESEUR-213's many line vertices beside the labels, every
    # pair against every other key, took seven minutes)
    by_x = sorted(ids, key=lambda i: symbols[i].cx)
    xs = [symbols[i].cx for i in by_x]
    ids_by_y = sorted(ids, key=lambda i: symbols[i].cy)
    ys = [symbols[i].cy for i in ids_by_y]
    for a in ids:
        sa, ta = symbols[a], entries[a][1]
        col = by_x[bisect.bisect_left(xs, sa.cx - _STACKED_PT):bisect.bisect_right(xs, sa.cx + _STACKED_PT)]
        col = [c for c in col if abs(symbols[c].cx - sa.cx) <= _STACKED_PT]
        col.sort(key=lambda c: symbols[c].cy)
        col_y = [symbols[c].cy for c in col]
        acc = [0]
        for c in col:
            acc.append(acc[-1] + weight[c])
        row = ids_by_y[bisect.bisect_left(ys, sa.cy - 1.0):bisect.bisect_right(ys, sa.cy + 1.0)]
        for b in set(col) | set(row):
            if a >= b or entries[a][1] is entries[b][1]:
                continue
            sb, tb = symbols[b], entries[b][1]
            # (labels set flush left, centred or flush right: pgfplots
            # centres them - agentic-compiler-auto-tuning-reinforcement-
            # learning-008's "SFT-Qwen-1.5B" over "SFT-Qwen-3B")
            stacked = False
            if abs(sa.cx - sb.cx) <= _STACKED_PT and (
                    abs(ta.bbox[0] - tb.bbox[0]) <= _STACKED_PT or
                    abs(ta.center[0] - tb.center[0]) <= _STACKED_PT or
                    abs(ta.bbox[2] - tb.bbox[2]) <= _STACKED_PT):
                lo, hi = min(sa.cy, sb.cy), max(sa.cy, sb.cy)
                between = acc[bisect.bisect_left(col_y, hi)] - acc[bisect.bisect_right(col_y, lo)]
                stacked = hi - lo < _STACKED_ROWS_EMS * max(ta.size, 1.0) * (weight[a] + between)
            side = abs(sa.cy - sb.cy) <= 1.0 and abs(ta.center[1] - tb.center[1]) <= 1.0
            if stacked or side:
                grouped.update((a, b))
    return ids, grouped


def _find_legend(symbols: list[Symbol], texts: list[Text], hlines: set[Line], weight: list[int], *, page: Page) -> dict[int, str]:
    """find_legend on distinct markers; weight[i]: copies of marker i."""
    entries = {}
    with_unit, labels = _label_texts(texts)
    reach = LABEL_LEVEL_EMS * max((t.size for t in labels.items), default=1.0)
    # line samples (horizontal), so a marker looks only at the samples
    # around itself
    hl_grid: BoxGrid[Line] = BoxGrid(_SAMPLE_CELL_PT)
    for x0, x1, y in hlines:
        hl_grid.add(Line(x0, x1, y), (x0 - _SAMPLE_REACH_PT, y, x1 + _SAMPLE_REACH_PT, y))
    by_left = sorted(texts, key=lambda o: o.bbox[0])     # (for label continuations)
    frames = _mark_frames(page, symbols)
    by_y = SortedIndex(symbols, key=lambda u: u.cy)
    numbers = SortedIndex([t for t in texts if t.value is not None], key=lambda t: t.center[1])
    whole_by_label: dict[int, str] = {}
    rights, lefts = _key_sides(symbols, hl_grid)
    # (a key whose line sample runs out of the graph is not that graph's,
    # nor the keys above and below it: tsai2013-002's legend, its samples
    # begun over the corner of the inset, its names right of it.  An inset
    # only: beside a panel stands its neighbour's letter)
    within = page.graph_facts.graph_rects + frames
    leaving = _leaving_insets(page, rights, symbols)
    for i, right in rights.items():
        s = symbols[i]
        best = _nearest_label(labels, s, reach, right, within, leaving)
        if best and not _past_a_number(numbers, s, right, best[1]):
            t = best[1]
            # (once per label: it depends on that alone - ESEUR page 308's
            # thousands of points beside one label each read every word of
            # the page again)
            if id(t) not in whole_by_label:
                whole_by_label[id(t)] = _whole_label(t, by_y, by_left)
            entries[i] = (_label_lines(s, t, whole_by_label[id(t)], labels), t)
    if with_unit:
        unit_keys = [i for i, e in entries.items() if id(e[1]) in with_unit]
        if len({(symbols[i].shape, symbols[i].rgb) for i in unit_keys}) < _UNIT_KEYS_MIN:
            for i in unit_keys:
                del entries[i]
    _one_key_a_label(entries, symbols, rights)
    _centred_labels(symbols, entries, rights, labels, reach, leaving, page=page)
    keys = {i: e[0] for i, e in entries.items()}
    # a label with a marker for its key is not named also by corners of
    # lines that pass beside it (ESEUR-213: its curves run through both
    # legends, past the coloured squares' names); a line's corner keys
    # only a label with no marker (2602.03839v2-029's "Qwen2.5 7B" on its
    # flat line)
    marked = {id(entries[i][1]) for i in keys if symbols[i].shape != "line"}
    keys = {i: v for i, v in keys.items() if symbols[i].shape != "line" or id(entries[i][1]) not in marked}
    # a key stands apart on its line; markers along a dense data curve have
    # neighbours just left and right of them (concentric layers are fine)
    if keys:
        _drop_curve_points(symbols, page, keys, lefts)
    # legend entries line up with each other (stacked or side by side); an
    # annotation next to a data point does not.  When a page has an aligned
    # legend, unaligned candidates are dropped.
    ids, grouped = _lined_up(keys, symbols, entries, weight)
    if grouped:
        same_spot = {i for i in ids if any(
            j in grouped and entries[j][1] is entries[i][1] for j in ids)}
        # (a bar-legend patch is a key alone too: patch_swatches found it
        # by its own rules - Energy-Efficient_GPU_AllocFreqMan-008's lone
        # "V-FORGE" patch beside a line sample)
        keys = {i: v for i, v in keys.items() if i in grouped or i in same_spot or symbols[i].patch or
                _framed_alone(symbols, i, entries[i][1], page=page)}
    elif len(keys) == 1:
        # (one key alone, its marker on a long line running on past it
        # both ways, is a data point with a note: song2025rigorous-004's
        # "Chaotic food web" beside its point on panel f's diagonal)
        (i,) = keys
        if _on_long_line(symbols[i], page.drawn.paths):
            keys = {}
    elif len({(symbols[i].shape, symbols[i].filled, symbols[i].rgb) for i in keys}) == 1 and len(set(keys.values())) == len(keys):
        # (markers of one look, in no row or column, each with a name of its
        # own: points and their labels - 2403.05812v1-008's LSTM, GPT-2 and
        # Turing-NLG, a legend's keys on a page 3% larger)
        keys = {}
    return _with_next_lines(keys, {i: entries[i][1] for i in keys if i in grouped}, symbols, labels)


_NEXT_LINES_KEYS = 3        # embeddedsystems-study-181105_en-136: names run on to a line below in a column of three keys or more (8)
_NEXT_LINE_STEP = 0.6       # the lines of a name nearer each other than 0.6 of the keys' step (0.43)


def _with_next_lines(keys: dict[int, str], texts: dict[int, Text], symbols: list[Symbol], labels: SortedIndex[Text]) -> dict[int, str]:
    """The names of a column of keys with their second lines: words flush
    left under a name level with its key, no key's own name, nearer it than
    the next key's is (Excel's legends: "Consumer Electronics and" over
    "Intelligent Homes")."""
    if len(texts) < _NEXT_LINES_KEYS:
        return keys
    named = {id(t) for t in texts.values()}
    for i, t in texts.items():
        size, ty = t.size, t.center[1]
        rows = sorted({round(symbols[j].cy, 1) for j, u in texts.items() if abs(symbols[j].cx - symbols[i].cx) <= _STACKED_PT and
                       abs(u.bbox[0] - t.bbox[0]) <= _STACKED_PT})
        if len(rows) < _NEXT_LINES_KEYS or abs(ty - symbols[i].cy) > _TWO_LINES_OFF_EMS * size:
            continue
        reach = min(_STACK_STEP_EMS * size, _NEXT_LINE_STEP * min(b - a for a, b in zip(rows, rows[1:])))
        under = [o for o in labels.between(ty - reach, ty - _TWO_LINES_OFF_EMS * size)
                 if id(o) not in named and not o.rotated and abs(o.bbox[0] - t.bbox[0]) <= _STACK_LEFT_EMS * size and
                 abs(o.size - size) <= 0.1 * size and o.value is None]
        if len(under) == 1 and not keys[i].endswith(under[0].text.strip()):
            keys[i] = f"{keys[i]} {under[0].text.strip()}"
    return keys


_THROUGH_PT = 1.0       # song2025rigorous-004: a line through a marker's middle within 1 pt (0.1)
_THROUGH_ON_PT = 60.0   # running on past it 60 pt or more both ways, longer than any line sample (126, 160)


def _on_long_line(s: Symbol, paths: list[Path]) -> bool:
    """Whether a stroked straight piece passes through the symbol's middle
    and runs on 60 pt or more past it on both sides."""
    cx, cy = s.cx, s.cy
    for p in paths:
        if not p.stroke:
            continue
        for sp in p.subpaths:
            if sp.segs.has_curves():
                continue
            pts = [sp.start] + [q[1] for q in sp.segs]
            for (ax, ay), (bx, by) in zip(pts, pts[1:]):
                L = ((bx - ax) ** 2 + (by - ay) ** 2) ** 0.5
                if L < 2 * _THROUGH_ON_PT:
                    continue
                t = ((cx - ax) * (bx - ax) + (cy - ay) * (by - ay)) / (L * L)
                off = abs((bx - ax) * (cy - ay) - (by - ay) * (cx - ax)) / L
                if off <= _THROUGH_PT and t * L >= _THROUGH_ON_PT and (1 - t) * L >= _THROUGH_ON_PT:
                    return True
    return False


_FRAME_BEFORE = 3  # a legend's frame: drawn among the 3 paths before its key (va_Pietri_Antoine-217: just before)


def _framed_alone(symbols: list[Symbol], i: int, t: Text, *, page: Page) -> bool:
    """Whether key i and its label stand in a box of their own: a closed
    path drawn just before the key (within 3 paths) whose box holds them
    and no other marker - a legend of one entry (va_Pietri_Antoine-217's
    third plot: matplotlib's framed "dO : forge - p-cliques" alone in its
    top right corner, dropped as unaligned beside the stacked legend of the
    figure below)."""
    s = symbols[i]
    paths = page.drawn.paths
    by_idx = page.index.get("paths by idx", paths, lambda: {q.idx: q for q in paths})
    for k in range(s.idx - _FRAME_BEFORE, s.idx):
        q = by_idx.get(k)
        if q is None or len(q.subpaths) != 1 or not q.subpaths[0].closed:
            continue
        b = subpath_bbox(q.subpaths[0])
        tb = t.bbox
        if b[0] <= s.cx - s.size / 2 and s.cx + s.size / 2 <= b[2] and b[1] <= s.cy <= b[3] and \
                b[0] <= tb[0] and tb[2] <= b[2] and b[1] <= tb[1] and tb[3] <= b[3] and \
                not any(j != i and b[0] <= u.cx <= b[2] and b[1] <= u.cy <= b[3] for j, u in enumerate(symbols)):
            return True
    return False


_STACK_LEFT_EMS = 0.5   # lines of a label beside an upright patch: flush left within half a size
_STACK_STEP_EMS = 1.6   # each within 1.6 sizes of the next


_CENTRED_GAP_EMS = 12   # a centred label: up to 12 font sizes after its key


def _centred_labels(symbols: list[Symbol], entries: dict[int, tuple[str, Text]], rights: dict[int, float],
                    labels: SortedIndex[Text], reach: Pt, leaving: list[tuple[float, Box]], *, page: Page) -> None:
    """Labels centred in a legend's column (pgfplots centres them: Bach-
    PhD-132's "ratio=OAG/SG", 24 pt past its sample, under four longer
    names): a key with no label within reach takes the text level with
    it (within 0.6 of a font size) that starts after it (within 12 font
    sizes of its right end, its sample's when it has one) and is centred
    (within 1.5 pt) on the label of a key found in its column (keys
    within 1.5 pt across), in the same graph as it (`leaving`: the keys past whose graph's side
    their line samples run).  Adds to `entries`."""
    if not entries:
        return
    taken = {id(e[1]) for e in entries.values()}
    # (the keys with a label by their x, for the column of each key: every
    # key looked at every labelled key, ESEUR-213's thousands of markers
    # 15 s; a window a little wider, then the test as it was)
    across = sorted((symbols[j].cx, j) for j in entries)
    for i, right in rights.items():
        if i in entries:
            continue
        s = symbols[i]
        lo = bisect.bisect_left(across, (s.cx - 2 * _STACKED_PT, -1))
        hi = bisect.bisect_right(across, (s.cx + 2 * _STACKED_PT, math.inf))
        col = [entries[j][1] for _x, j in across[lo:hi] if abs(symbols[j].cx - s.cx) <= _STACKED_PT]
        if not col:
            continue
        for t in labels.between(s.cy - reach, s.cy + reach):
            size = t.size
            gap = t.bbox[0] - right
            if id(t) in taken or not _LABEL_AFTER_EMS * size < gap <= _CENTRED_GAP_EMS * size or \
                    abs(t.center[1] - s.cy) > LABEL_LEVEL_EMS * size or \
                    not any(abs(t.center[0] - c.center[0]) <= _STACKED_PT for c in col):
                continue
            if any(r[0] < s.cx < r[2] and r[1] < s.cy < r[3] and
                   not (r[0] <= t.center[0] <= r[2] and r[1] <= t.center[1] <= r[3]) and
                   not any(q is r and abs(cx - s.cx) <= _STACKED_PT for cx, q in leaving)
                   for r in page.graph_facts.graph_rects):
                continue
            entries[i] = (t.text.strip(), t)
            bisect.insort(across, (s.cx, i))
            taken.add(id(t))
            break


def _label_lines(s: Symbol, t: Text, label: str, labels: SortedIndex[Text]) -> str:
    """A key's label with its other lines: those beside an upright patch
    (_stacked_label), or the line above or below a label of two lines
    centred on its key (_two_line_label)."""
    if s.patch and (s.h or 0.0) > (s.w or 0.0):
        return _stacked_label(s, t, label, labels)
    return _two_line_label(s, t, label, labels)


_TWO_LINES_OFF_EMS = 0.25  # a label of two lines: each line off its key's level by over 0.25 of a size
_TWO_LINES_MID_EMS = 0.25  # and their middle level with it within 0.25 (s10664-022-10192-9-033)


def _two_line_label(s: Symbol, t: Text, label: str, labels: SortedIndex[Text]) -> str:
    """The label set on two lines, flush left, centred on the key's level
    (s10664-022-10192-9-033: "LR" over "(ours)" beside each box-plot key,
    the key between the lines): the line found joined with the other, of
    its size, within 1.6 sizes of it, read top down.  A label level with
    its key is one line; so is the label of a line's vertex (2610.30307v1-
    003's vertices beside a note of two lines, "Actual: 986" over "in Sep
    2026", each named by the line nearest it)."""
    size = t.size
    ty = t.center[1]
    if s.shape == "line" or abs(ty - s.cy) <= _TWO_LINES_OFF_EMS * size:
        return label
    best = None
    for o in labels.between(ty - _STACK_STEP_EMS * size, ty + _STACK_STEP_EMS * size):
        if o is t or abs(o.bbox[0] - t.bbox[0]) > _STACK_LEFT_EMS * size or \
                abs(o.size - size) > 0.1 * size or o.rotated:
            continue
        oy = o.center[1]
        if (oy - s.cy) * (ty - s.cy) >= 0 or abs((oy + ty) / 2 - s.cy) > _TWO_LINES_MID_EMS * size:
            continue                    # (not on the key's other side, or not centred on it)
        if best is None or abs(oy - ty) < abs(best.center[1] - ty):
            best = o
    if best is None:
        return label
    other = best.text.strip()
    return f"{other} {label}" if best.center[1] > ty else f"{label} {other}"


def _stacked_label(s: Symbol, t: Text, label: str, labels: SortedIndex[Text]) -> str:
    """The label of an upright legend patch set on two lines or more
    beside it (2411.16433v1-050: "Main Verb +" over "All Nouns" beside a
    patch 10.5 pt tall): lines flush left with the one found, of its size,
    within the patch's height and each near the next, read top down."""
    size = t.size
    lo, hi = s.cy - s.tall / 2, s.cy + s.tall / 2
    lines = [o for o in labels.between(lo - size, hi + size)
             if abs(o.bbox[0] - t.bbox[0]) <= _STACK_LEFT_EMS * size and
             abs(o.size - size) <= 0.1 * size and lo <= o.center[1] <= hi]
    lines.sort(key=lambda o: -o.center[1])
    k = next((j for j, o in enumerate(lines) if o is t), None)
    if k is None or len(lines) < 2:
        return label
    a = b = k
    while a > 0 and lines[a - 1].center[1] - lines[a].center[1] <= _STACK_STEP_EMS * size:
        a -= 1
    while b + 1 < len(lines) and lines[b].center[1] - lines[b + 1].center[1] <= _STACK_STEP_EMS * size:
        b += 1
    if a == b:
        return label
    return " ".join(label if o is t else text_of(o).strip() for o in lines[a:b + 1])


_NUMBERED_RUN = 3  # a numbered legend: runs of 3 or more
_NUMBERED_MARKS = 2  # (of markers other than swatches, each of its own look: 2 or more)
_COLUMN_EMS = 1.5  # its labels in one column within 1.5 font sizes


_SAMPLES = 3             # 1707.08356v2-018: a key of three markers in a row (matplotlib before 2.0)
_SAMPLES_GAP_EMS = 1.5   # the last within 1.5 font sizes before the name (0.5)
_SAMPLES_LEVEL_EMS = 0.8 # each within 0.8 of a font size of the name's middle (they stand at 3/8, 1/2 and 5/16 of its height)
_SAMPLES_STEP = 3.0      # their steps under three marker sizes (1.6)
_SAMPLES_ROWS_EMS = 4.0  # 1707.08356v2-018: two such keys one under the other, within 4 of the markers' sizes (2)
_SAMPLES_SAME_PT = 0.7   # their gaps and steps alike within 0.7 pt (0.4: the names' first letters)
_SAMPLES_EVEN = 0.1      # and even within a tenth (0.0)


def sample_runs(symbols: list[Symbol], texts: list[Text], blobs: list[Blob]) -> dict[int, str]:
    """The keys of legends that show each marker three times, side by side
    before its name (matplotlib's numpoints=3, its default before 2.0, or a
    scatter's three points at three heights): three markers alike, evenly
    set, the last just before the name and none like them running on to the
    left - else they are points of a curve named at its end.  Before words
    drawn as outlines that cannot be read the name is left blank.  Two
    keys or more on the page, each as far before its name, are a legend's;
    one alone is three points beside a word (cheyette2024limited-008)."""
    by_y = SortedIndex(range(len(symbols)), key=lambda i: symbols[i].cy)
    found: list[tuple[list[int], str, float, float]] = []       # (the markers, the name, its gap, their step)
    names = [(t.bbox, t.size, t.text.strip()) for t in texts if not t.rotated and t.value is None and re.search(r"[^\W_]", t.text)]
    for box, size, name in [*((b.bbox, b.size, "") for b in blobs), *names]:
        x0, mid, reach = box[0], mid_y(box), _SAMPLES_LEVEL_EMS * size
        level = [i for i in by_y.between(mid - reach, mid + reach) if symbols[i].cx < x0]
        near = [i for i in level if x0 - symbols[i].cx - symbols[i].size / 2 <= _SAMPLES_GAP_EMS * size]
        if not near:
            continue
        last = symbols[max(near, key=lambda i: symbols[i].cx)]
        alike = sorted((i for i in level if symbols[i].shape == last.shape and symbols[i].rgb == last.rgb and symbols[i].filled == last.filled and
                        abs(symbols[i].size - last.size) <= _SAMPLES_EVEN * last.size), key=lambda i: -symbols[i].cx)
        if len(alike) < _SAMPLES:
            continue
        xs = [symbols[i].cx for i in alike]
        step = xs[0] - xs[1]
        if 0 < step <= _SAMPLES_STEP * last.size and abs(xs[1] - xs[2] - step) <= _SAMPLES_EVEN * step and \
                (len(xs) == _SAMPLES or xs[2] - xs[3] > _SAMPLES_STEP * step):
            found.append((alike[:_SAMPLES], name, x0 - last.cx, step))
    def column(a: Symbol, b: Symbol, size: Pt) -> bool:
        return abs(a.cx - b.cx) <= _SAMPLES_SAME_PT and 0 < abs(a.cy - b.cy) <= _SAMPLES_ROWS_EMS * size and \
            (a.shape, a.filled, a.rgb) != (b.shape, b.filled, b.rgb)
    # (two of different looks one under the other; a legend of one entry
    # elsewhere on the page set as they are)
    sure = [(gap, step) for ids, _n, gap, step in found
            if any(column(symbols[ids[1]], symbols[other[1]], symbols[ids[1]].size) for other, _m, _g, _s in found)]
    return {i: name for ids, name, gap, step in found for i in ids
            if any(abs(g - gap) <= _SAMPLES_SAME_PT and abs(st - step) <= _SAMPLES_SAME_PT for g, st in sure)}


def numbered_legend(symbols: list[Symbol], texts: list[Text]) -> dict[int, str]:
    """Colour swatches labelled 1, 2, 3, ... stacked in a column - or
    other markers inside a legend's frame, each in a look of its own or
    all in one: a legend whose series names are numbers (find_legend
    ignores numeric labels).  Returns {symbol index: label}."""
    cands = []
    # (the numbers, by height: each key looks only at those level with it)
    digits = SortedIndex([t for t in texts if t.value is not None and not t.rotated and
                          t.value == int(t.value) and t.text.strip().isdigit()],
                         key=lambda t: t.center[1])
    reach = LABEL_LEVEL_EMS * max((t.size for t in digits.items), default=1.0)
    for i, s in enumerate(symbols):
        swatch = s.shape in ("square", "rectangle") and s.filled
        # (or markers of other shapes, in looks of their own - checked by
        # the run below: pdf-stress bundle of 2026-12-16, seed 11,
        # e1d8a896c31c's dots keyed 3, 2, 1)
        if not swatch and (s.shape in ("square", "rectangle", "bar", "stem", "tick", "tile", "line", *BAND_SHAPES)
                           or not s.rgb):
            continue
        right = s.cx + s.size / 2
        best = None
        for t in digits.between(s.cy - reach, s.cy + reach):
            size = t.size
            gap = t.bbox[0] - right
            if -_LABEL_BEFORE_EMS * size <= gap <= _LABEL_AFTER_EMS * size and abs(t.center[1] - s.cy) <= LABEL_LEVEL_EMS * size and \
                    (swatch or s.size <= max(_NUMERIC_MAX_PT, (_FRAMED_KEY_EMS if s.frame else _NUMERIC_KEY_EMS) * size)) and \
                    (best is None or gap < best[0]):
                best = (gap, t)
        if best:
            cands.append((i, best[1]))
    keys: dict[int, str] = {}
    used: set[int] = set()
    for i, t in cands:
        if i in used:
            continue
        swatch_i = symbols[i].shape in ("square", "rectangle")
        # (swatches and other markers in columns of their own: plus-symbols-
        # log-axes's '+' markers beside numbers broke its run of swatches)
        col = [(j, u) for j, u in cands
               if abs(symbols[j].cx - symbols[i].cx) <= 1.0 and
               (symbols[j].shape in ("square", "rectangle")) == swatch_i and
               abs(u.bbox[0] - t.bbox[0]) <= _COLUMN_EMS * t.size]
        col.sort(key=lambda ju: -symbols[ju[0]].cy)          # top down
        # runs of consecutive numbers (one legend per panel), counting up
        # or down the column (matplotlib lists the last series first)
        runs = []
        for step in (1, -1):
            run: list[tuple[int, Text]] = []
            for j, u in col:
                if run and int(number_of(u)) != int(number_of(run[-1][1])) + step:
                    runs.append(run)
                    run = []
                run.append((j, u))
            runs.append(run)
        for run in runs:
            looks = {(symbols[j].shape, symbols[j].filled, symbols[j].rgb) for j, _ in run}
            swatches = all(symbols[j].shape in ("square", "rectangle") for j, _ in run)
            # (markers other than swatches: each in a look of its own, two
            # or more, inside a legend's frame - points of one series
            # labelled 1, 2, 3 are no legend, nor plus-symbols-log-axes's
            # coloured '+' markers beside their numbers, nor TSE19-006's
            # outlier glyphs; or all in one look, framed outside every
            # plot: seaborn's legend of series alike, black circles 3, 2,
            # 1 - pdf-stress seed 20, 556efdfac00c)
            if (len(run) >= _NUMBERED_RUN and swatches) or \
                    (not swatches and len(run) >= _NUMBERED_MARKS and len(looks) in (1, len(run)) and
                     all(symbols[j].frame for j, _ in run)):
                for j, u in run:
                    keys.setdefault(j, u.text.strip())
        used.update(j for j, _ in col)
    return keys


_ROW_LEVEL_PT = 0.5        # a row's markers level within 0.5 pt (0)
_ROW_GAP_EMS = 2.0         # each number within 2 font sizes after its key (0.8)
_ROW_EVEN = 0.1            # evenly spaced within a tenth (0)


def _lines_by_level(hlines: Iterable[Line]) -> dict[int, list[Line]]:
    """Level lines by their rounded level, each under its neighbours' too."""
    out: dict[int, list[Line]] = {}
    for ln in set(hlines):
        for k in (round(ln.pos) - 1, round(ln.pos), round(ln.pos) + 1):
            out.setdefault(k, []).append(ln)
    return out


def numbered_row(symbols: list[Symbol], texts: list[Text], hlines: Sequence[Line] = ()) -> dict[int, str]:
    """A legend set in a row whose names are whole numbers counting up or
    down (pdf-stress seed 21's 640e97ed4bb0: 5, 4, 3, 2, 1 over a grid of
    panels): three markers or more on one level, of one shape, each in a
    colour of its own, evenly spaced, each with its number after it (after
    the line sample it sits on)."""
    digits = SortedIndex([t for t in texts if t.value is not None and not t.rotated and t.text.strip().isdigit()],
                         key=lambda t: t.center[1])
    if len(digits.items) < _NUMERIC_MIN:
        return {}
    reach = LABEL_LEVEL_EMS * max(t.size for t in digits.items)
    by_level = _lines_by_level(hlines)
    by_name: dict[int, tuple[float, int, Text]] = {}       # (the nearest marker before each number)
    for i, s in enumerate(symbols):
        if s.shape in ("bar", "stem", "tick", "tile", "line", "errorbar", "area", *BAND_SHAPES) or not s.rgb:
            continue
        near = digits.between(s.cy - reach, s.cy + reach)
        if not near:
            continue
        right = max([s.cx + s.size / 2] + [ln.hi for ln in by_level.get(round(s.cy), [])
                                               if ln.lo <= s.cx <= ln.hi and abs(ln.pos - s.cy) <= s.size / 2])
        for t in near:
            size = t.size
            gap = t.bbox[0] - right
            if 0 <= gap <= _ROW_GAP_EMS * size and abs(t.center[1] - s.cy) <= LABEL_LEVEL_EMS * size and \
                    (id(t) not in by_name or gap < by_name[id(t)][0]):
                by_name[id(t)] = (gap, i, t)
    rows: dict[tuple, list[tuple[int, Text]]] = {}
    for _gap, i, t in by_name.values():
        rows.setdefault((symbols[i].shape, symbols[i].filled, round(symbols[i].cy / _ROW_LEVEL_PT),
                         round(t.size, 1)), []).append((i, t))
    keys: dict[int, str] = {}
    for row in rows.values():
        if len(row) < _NUMERIC_MIN or len({symbols[i].rgb for i, _ in row}) < len(row):
            continue
        row.sort(key=lambda it: symbols[it[0]].cx)
        xs = [symbols[i].cx for i, _ in row]
        ns = [int(t.text) for _, t in row]
        step = (xs[-1] - xs[0]) / (len(xs) - 1)
        if {b - a for a, b in zip(ns, ns[1:])} not in ({1}, {-1}) or \
                any(abs(b - a - step) > _ROW_EVEN * step for a, b in zip(xs, xs[1:])):
            continue
        keys.update({i: t.text.strip() for i, t in row})
    return keys


def clean_label(label: str) -> str:
    """A legend name: one unknown character between numbers ("85\ufffd90",
    a dash in a font that cannot be read) is a range dash; a bracket left
    open or closed alone at its start or end, apart from its words, is
    dropped (phd-thesis-048's "Application (" and "Language )", of the
    legend "Application (Language)" with a key before each word)."""
    if not label:
        return label
    label = re.sub(r"(?<=\d)\ufffd(?=\d)", "\u2013", label)
    if label.count("(") != label.count(")"):
        label = re.sub(r"\s+\($|^\)\s+|\s+\)$", "", label) or label
    return label


_NUMERIC_LEVEL_EMS = 0.4   # a numeric key's label level within 0.4 of a font size
_NUMERIC_MAX_PT = 8        # numeric legend keys are at most 8 pt
_NUMERIC_KEY_EMS = 1.2     # or as big as 1.2 of their label's size (e1d8a896c31c, pdf-stress: 16 pt dots, labels 16 pt)
_FRAMED_KEY_EMS = 2.0      # (in a legend's frame: twice it - pdf-stress seed 20, a62db89230d2: stars of 15.2 pt beside numbers 10.4 pt)
_NUMERIC_BIG = 4           # (never over 4 times 8 pt)
_NUMERIC_GAP_EMS = 2.0     # the label within 2 font sizes (matplotlib: a marker in the middle of a slot 2 sizes wide, its name 0.8 after it - up to 1.8 from its edge: pdf-stress seed 9, 0d8dd9ef2fd5)
_NUMERIC_ROW_EMS = 3       # keys of a column within 3 font sizes
_NUMERIC_MIN = 3           # 3 keys or more
_SERIES_MARKS = 3          # (2 framed, or each with 3 more markers of its look)
_SMALL_COUNT = 100         # (and not whole numbers under 100)
_NUMERIC_EVEN = 0.15       # evenly spaced within 15%
_NUMERIC_COLS_LEVEL = 0.3  # columns' rows level within 0.3 of a step
_NUMERIC_COLS_REACH = 12   # columns within 12 steps
_HEADING_BELOW = 0.5       # a heading from half a step below the top
_HEADING_ABOVE = 1.6       # to 1.6 steps above


def numeric_legend(symbols: list[Symbol], texts: list[Text], known: dict[int, str],
                   hlines: Sequence[Line] = ()) -> tuple[dict[int, str], set[str]]:
    """Legend keys named by numbers (10.5445IR1000121285-038: V_DS 0.01,
    0.1, 0.2 | 0.4, 0.6, 0.8, 1 in two columns): three or more markers, each
    with a number just to its right on its line (within 1.5 of the number's
    size), standing in columns (one x each, two or more keys, evenly
    spaced), the columns' rows level with each other, all in different
    colours and with different numbers.  Returns ({symbol index: number as
    printed}, {texts of the heading just above the keys}).  Keys already
    found (`known`, named by words: "2.4.3") stand in the columns too
    (ESEUR-213's Python versions 2.0 ... 3.6.0, some read as numbers, some
    not: the numbers alone left gaps in the column) and keep their names."""
    # (the gap to a number is measured from the end of the line sample a
    # marker sits on, `hlines`, as find_legend's: matplotlib's legend "3",
    # "2", "1", each marker in the middle of its line sample, 12.4 pt short
    # of its number at 8 pt - pdf-stress seed 8, dbf8840a727e)
    found = {}
    # (the numbers sorted by height, so a marker looks only at those level
    # with it - every marker against every text cost seconds on big pages;
    # each one's candidates are taken in the texts' order, as before)
    nums = SortedIndex([(k, t) for k, t in enumerate(texts) if is_number(t) and not t.rotated],
                       key=lambda kt: kt[1].center[1])
    reach = _NUMERIC_LEVEL_EMS * max((t.size for _, t in nums.items), default=1.0)
    # (the line samples by rounded level, each under its neighbours' too:
    # a marker looks only at those level with it - ThomasBockPhD-073's
    # tens of thousands of markers, each with a sample of its own)
    by_level = _lines_by_level(hlines)
    for i, s in enumerate(symbols):
        if s.shape in ("bar", "stem", "tick", "tile", "line", *BAND_SHAPES) or \
                s.size > _NUMERIC_MAX_PT * _NUMERIC_BIG or not s.rgb:
            continue
        right = s.cx + s.size / 2
        near = sorted(nums.between(s.cy - reach, s.cy + reach), key=lambda kt: kt[0])
        if not near:
            continue
        for ln in by_level.get(round(s.cy), []):
            if ln.lo <= s.cx <= ln.hi and abs(ln.pos - s.cy) <= s.size / 2:
                right = max(right, ln.hi)
        best = None
        for _k, t in near:
            ts = t.size
            gap = t.bbox[0] - right
            # (a key as big as its label may be bigger than 8 pt: pdf-stress
            # bundle of 2026-12-16, seed 11, e1d8a896c31c's 16 pt dots
            # beside numbers 16 pt high, the plot drawn twice the size)
            if 0 <= gap <= _NUMERIC_GAP_EMS * ts and abs(t.center[1] - s.cy) <= _NUMERIC_LEVEL_EMS * ts and \
                    s.size <= max(_NUMERIC_MAX_PT, _NUMERIC_KEY_EMS * ts) and (best is None or gap < best[0]):
                best = (gap, t)
        if best:
            found[i] = best[1]
    cols: dict[float, list[int]] = {}
    named = {i for i in known if i not in found and symbols[i].shape not in ("bar", "stem", "tick", "tile", "line", *BAND_SHAPES)
             and symbols[i].size <= _NUMERIC_MAX_PT}
    for i in list(found) + sorted(named):
        cols.setdefault(round(symbols[i].cx * 2) / 2, []).append(i)
    if not found:
        return {}, set()
    # (a column runs on only while its keys are close: the legends of
    # panels one above the other share their x)
    runs = []
    for x, ids in cols.items():
        ids = sorted(ids, key=lambda i: symbols[i].cy)
        cur = [ids[0]]
        for i in ids[1:]:
            lab = found.get(i) or found.get(cur[-1])
            if lab is None or symbols[i].cy - symbols[cur[-1]].cy > _NUMERIC_ROW_EMS * lab.size:
                runs.append((x, cur))
                cur = [i]
            else:
                cur.append(i)
        runs.append((x, cur))
    good = []
    for x, ids in runs:
        if len(ids) < 2:
            continue
        ys = sorted(symbols[i].cy for i in ids)
        g = even_step(ys, _NUMERIC_EVEN)
        if g is None:
            continue
        good.append((x, g, ys, ids))
    keys, heads = {}, set()
    used = set()
    for x, g, ys, ids in good:
        if id(ids) in used:
            continue
        block = [(x, g, ys, ids)]
        for x2, g2, ys2, ids2 in good:
            short, long_ = (ys, ys2) if len(ys) <= len(ys2) else (ys2, ys)
            level = all(any(abs(a - b) <= _NUMERIC_COLS_LEVEL * g for b in long_) for a in short)
            if x2 != x and id(ids2) not in used and abs(g2 - g) <= _NUMERIC_EVEN * g and level and \
                    abs(x2 - x) <= _NUMERIC_COLS_REACH * g:
                block.append((x2, g2, ys2, ids2))
        # (the legends of panels side by side, each with the same names in
        # the same colours, are no columns of one legend: pdf-stress seed
        # 13, cbfaa62c9902, six of "5" ... "1" in a row)
        if len(block) > 1 and {(symbols[i].rgb, found[i].text.strip()) for i in block[0][3] if i in found} == \
                {(symbols[i].rgb, found[i].text.strip()) for i in block[1][3] if i in found}:
            block = block[:1]
        allm = [i for _, _, _, b in block for i in b]
        members = [i for i in allm if i in found]
        colours = {symbols[i].rgb for i in allm}
        values = {found[i].text.strip() for i in members}
        # (two keys suffice inside a legend's frame, or when each stands
        # for a series - three or more other markers of its shape and
        # colour: mpl-dumbbell's "2000" and "2020" over the plot)
        def stands_for(i: int) -> bool:
            look = (symbols[i].shape, symbols[i].rgb)
            return sum(1 for j, o in enumerate(symbols) if j != i and (o.shape, o.rgb) == look) >= _SERIES_MARKS
        # (not small whole numbers: numbered legends have their own reader,
        # and plus-symbols-log-axes's "1" ... "8" beside its markers stay so)
        counts = all(float(found[i].value or 0) == int(float(found[i].value or 0)) and
                     abs(float(found[i].value or 0)) < _SMALL_COUNT for i in members)
        framed = len(members) >= 2 and not counts and \
            all(symbols[i].frame or stands_for(i) for i in members)
        if (len(members) < _NUMERIC_MIN and not framed) or len(colours) != len(allm) or len(values) != len(members):
            continue
        for _, _, _, b in block:
            used.add(id(b))
        for i in members:
            keys[i] = found[i].text.strip()
        # the heading: a text just above the top row, over the block
        top = max(symbols[i].cy for i in members)
        x0 = min(symbols[i].cx for i in members) - g
        x1 = max(found[i].bbox[2] for i in members) + g
        # (any other text over the keys' block: it may stand level with the
        # top key of a longer column - panel (f)'s "V_DS" beside "0.4")
        bottom = min(symbols[i].cy for i in members)
        labels = {id(found[i]) for i in members}
        names = {known[i] for i in allm if i in known}
        head = sorted((t for t in texts
                       if t.text.strip() and not t.rotated and id(t) not in labels
                       and t.text.strip() not in names
                       and bottom - _HEADING_BELOW * g <= t.center[1] <= top + _HEADING_ABOVE * g
                       and x0 <= t.center[0] <= x1 and not is_number(t)), key=lambda t: t.bbox[0])
        for t in head:
            heads.add(t.text.strip())
        if head:
            # (as one label reads it: "V" and subscript "DS" -> "VDS")
            heads.add("".join(t.text.strip() for t in head))
            heads.add(" ".join(t.text.strip() for t in head))
    return keys, heads


def clipped_out(s: Symbol) -> bool:
    """Whether a symbol lies wholly outside the clipping box it was drawn
    with (so is not seen)."""
    c = s.clip
    if not c:
        return False
    r = s.size / 2
    return (s.cx + r < c[0] or s.cx - r > c[2] or
            s.cy + r < c[1] or s.cy - r > c[3])
