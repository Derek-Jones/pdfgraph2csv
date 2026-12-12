"""Glyphs joined into words and lines: crowded and marker-like words split
or set aside, words near real text, lines of a merged word split.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Callable

from ...geometry import median, union_box
from ...model import Box, PartKey
from ...spatial import BoxGrid, DisjointSets, PointGrid
from .common import _READ_QUALITY, _WORD_MAX, readable
from .glyphs import overlap_test
from .records import Best, Glyph, Part, Reading, ReadWord

_CROWDED = 3  # a word overlapped by 3 other shapes is crowded


def crowded_words(shapes: Sequence[Part]) -> Callable[[list[Glyph]], bool]:
    """A test for words overlapped by three or more other filled shapes: a
    label stands clear (one shape may touch it, such as an axis-break
    wiggle), but slivers of error bars and markers traced from a bitmap
    (hundreds of overlapping pieces) can read as '1' or '-1'."""
    if not shapes:
        return lambda _word: False
    grid = BoxGrid(max(median(max(g[3][2] - g[3][0], g[3][3] - g[3][1]) for g in shapes), 1.0))
    for g in shapes:
        grid.add(((g[0], g[1]), g[3]), g[3])

    def crowded(word: list[Glyph]) -> bool:
        mine = {m for gl in word for m in gl["members"]}
        x0 = min(gl["box"][0] for gl in word)
        y0 = min(gl["box"][1] for gl in word)
        x1 = max(gl["box"][2] for gl in word)
        y1 = max(gl["box"][3] for gl in word)
        n = 0
        for key, b in grid.near((x0, y0, x1, y1)):
            if key not in mine and b[0] < x1 and b[2] > x0 and b[1] < y1 and b[3] > y0:
                n += 1
                if n >= _CROWDED:
                    return True
        return False
    return crowded


_SPLIT_MAX = 40      # words over 40 glyphs are not split
_SPLIT_REACH = 0.25  # split with a tighter reach: 0.25 of the bigger glyph


def split_unread(readings: list[Reading], read: ReadWord, markerlike_keys: set[PartKey]) -> list[Reading]:
    """A word that reads as no number may be a label run into a nearby word
    of big glyphs (a y tick label "0.50" 3.5 pt from the sideways axis title,
    whose 8 pt letters reach that far): regroup its glyphs with a tighter
    reach (0.25 of the bigger glyph) and read the pieces.  Only for words of
    up to 40 glyphs.  One glyph alone is read only in a column of such
    pieces (column_digits): 1209.1411v2-012's inset labels its y axis 0, 1,
    2, 3, each a single digit run into the sideways title beside it."""
    split: list[tuple[list[Glyph], Best, list[Reading]]] = []
    singles: list[list[Glyph]] = []
    for word, best in readings:
        _rot, q, text, _wb = best
        if (q >= _READ_QUALITY and readable(text)) or len(word) > _SPLIT_MAX or len(word) < 2:
            split.append((word, best, []))
            continue
        if _rot == 0 and q >= _READ_QUALITY and text.endswith("-") and len(word) >= 3:
            # (a label run into a dash after it - the start of a line drawn
            # from the axis, 2355585.2355594-027's "1.00" and its red line:
            # read "1.00-"): the label without its last glyph
            short = sorted(word, key=lambda g: g["box"][0])[:-1]
            t, qq, bb = read(short, 0)
            if qq >= _READ_QUALITY and readable(t):
                rest = [g for g in word if all(g is not h for h in short)]
                split.append((word, best, [(short, (0, qq, t, bb)), (rest, (0, 0.0, "", (0.0, 0.0, 0.0, 0.0)))]))
                continue
        pieces = words_with_markerlike(group_words(word, reach=_SPLIT_REACH), markerlike_keys)
        if len(pieces) < 2:
            rows = _number_rows(word, read, markerlike_keys)
            split.append((word, best, rows))
            continue
        got: list[Reading] = []
        for piece in pieces:
            pb: Best | None = None
            # (one glyph alone is no label here: a round fragment of a
            # clipped marker reads as "0" - unless in a column of them)
            if 2 <= len(piece) <= _WORD_MAX:
                for r in (0, 90, -90, 180):
                    t, qq, b = read(piece, r)
                    if pb is None or qq > pb[1]:
                        pb = (r, qq, t, b)
            elif len(piece) == 1:
                singles.append(piece)
            got.append((piece, pb or (0, 0.0, "", (0.0, 0.0, 0.0, 0.0))))
        split.append((word, best, got))
    column = column_digits(singles, read)
    out: list[Reading] = []
    for word, best0, got in split:
        if not got:
            out.append((word, best0))
            continue
        got = [(piece, column.get(id(piece), pb)) for piece, pb in got]
        # only a split that frees a number counts (a word of letters stays
        # whole: it may be a category label)
        if any(b[1] >= _READ_QUALITY and readable(b[2]) for _, b in got):
            out.extend(got)
        else:
            out.append((word, best0))
    return out


def _number_rows(word: list[Glyph], read: ReadWord, markerlike_keys: set[PartKey]) -> list[Reading]:
    """The rows of an unreadable word whose glyphs stand in rows set close,
    each row read upright (split_lines asks a gap of a fifth of a row's
    height; 2355585.2355594-027's y labels 1.30 ... 0.95, 6.8 pt tall, stand
    0.7 pt apart): readings of the rows when three or more of them read
    as numbers, else none."""
    if len(word) < 2 * _LINES_MIN:
        return []
    rows: list[_LineRow] = []
    for g in sorted(word, key=lambda g: g["box"][1] - g["box"][3]):
        b = g["box"]
        h = max(b[3] - b[1], 1e-6)
        for r in rows:
            if min(r.hi, b[3]) - max(r.lo, b[1]) >= _LINES_OVERLAP * min(h, r.hi - r.lo):
                r.glyphs.append(g)
                break
        else:
            rows.append(_LineRow(b[1], b[3], [g]))
    if len(rows) < _LINES_MIN:
        return []
    got: list[Reading] = []
    for r in rows:
        for piece in words_with_markerlike(group_words(r.glyphs), markerlike_keys):
            t, q, bb = read(piece, 0) if 2 <= len(piece) <= _WORD_MAX else ("", 0.0, (0.0, 0.0, 0.0, 0.0))
            got.append((piece, (0, q, t, bb)))
    if sum(1 for _, b in got if b[1] >= _READ_QUALITY and readable(b[2])) < _LINES_MIN:
        return []
    return got


_COLUMN_MIN = 3          # a column of single-digit labels: 3 or more
_COLUMN_ALIGN = 0.5      # their middles in line within half a glyph's width
_COLUMN_EVEN = 0.1       # evenly spaced within 10%


def column_digits(singles: list[list[Glyph]], read: ReadWord) -> dict[int, Best]:
    """Readings of one-glyph pieces (split_unread) that stand as the tick
    labels of a y axis: upright digits, three or more, their middles in a
    vertical line (within half a glyph's width) and evenly spaced (within
    10%).  Keyed by id of the piece."""
    cand: list[tuple[list[Glyph], Best]] = []
    for piece in singles:
        t, q, b = read(piece, 0)
        if q >= _READ_QUALITY and len(t) == 1 and t.isdigit():
            cand.append((piece, (0, q, t, b)))
    out: dict[int, Best] = {}
    used: set[int] = set()
    for piece, best in sorted(cand, key=lambda c: (c[1][3][0] + c[1][3][2]) / 2):
        if id(piece) in used:
            continue
        b = best[3]
        mid, w = (b[0] + b[2]) / 2, b[2] - b[0]
        col = [(p, bb) for p, bb in cand if id(p) not in used and
               abs((bb[3][0] + bb[3][2]) / 2 - mid) <= _COLUMN_ALIGN * max(w, bb[3][2] - bb[3][0])]
        if len(col) < _COLUMN_MIN:
            continue
        col.sort(key=lambda c: (c[1][3][1] + c[1][3][3]) / 2)
        ys = [(bb[3][1] + bb[3][3]) / 2 for _, bb in col]
        gaps = [y2 - y1 for y1, y2 in zip(ys, ys[1:])]
        if min(gaps) <= 0 or max(gaps) - min(gaps) > _COLUMN_EVEN * max(gaps):
            continue
        for p, bb in col:
            out[id(p)] = bb
            used.add(id(p))
    return out


def near_real(glyphs: list[Glyph], markerlike_keys: set[PartKey], reach: float = 6.0) -> list[Glyph]:
    """The glyphs that may be part of a word: the real ones, and marker-
    like ones ('o', '.') within `reach` sizes of a real one - a word of
    marker-like shapes alone is no text (words_with_markerlike), so the
    rest can only make markers into words, or join real fragments in a
    cloud of markers into clusters further apart than that.  460-201's
    two scatter plots hold 150 000 open circles; grouping them all into
    "words" took four minutes, for nothing."""
    real, ml = [], []
    for g in glyphs:
        (ml if set(g["members"]) <= markerlike_keys else real).append(g)
    if not ml:
        return glyphs
    if not real:
        return []
    def size(g: Glyph) -> float:
        b: Box = g["box"]
        return max(b[2] - b[0], b[3] - b[1], 1e-6)
    # each real glyph's box grown by its reach, filed by cell: a marker-like
    # shape looks only at the cells it lies in (searching every real glyph
    # within the biggest one's reach gathered sets of thousands per shape)
    grown = []
    for g in real:
        r, lim = g["box"], reach * size(g)
        grown.append((r[0] - lim, r[1] - lim, r[2] + lim, r[3] + lim))
    grid = BoxGrid(max(1.0, median(max(u[2] - u[0], u[3] - u[1]) for u in grown)))
    for k, u in enumerate(grown):
        grid.add(k, u)
    # (only distance: dropping marker-like shapes that overlap others too
    # cut real fragments in a cloud of markers loose from their unreadable
    # clusters, read alone as "1" - cumulative-evol-hollywood-film-crews-007)
    near = []
    for g in ml:
        b = g["box"]
        if any(b[0] < u[2] and u[0] < b[2] and b[1] < u[3] and u[1] < b[3]
               for u in (grown[k] for k in grid.near(b))):
            near.append(g)
    keep = {id(g) for g in real} | {id(g) for g in near}
    return [g for g in glyphs if id(g) in keep]       # (in their order)


_CAPITAL_SLACK = 0.5   # capitals reach above small letters by half a glyph
_SINGLE_SPAN = 1.5     # a word of one glyph spans under 1.5 glyphs
_MARKERLIKE_MAX = 1.6  # marker-like glyphs join words when no bigger than 1.6 glyphs


def words_with_markerlike(words: list[list[Glyph]], markerlike_keys: set[PartKey]) -> list[list[Glyph]]:
    """Shapes that look like markers - an 'o' (a circle with a round hole),
    a full stop (a small square) - are characters only inside a word of
    real characters: no bigger than they are, not overlapping another
    glyph (characters of a word never overlap; a run of markers does), and
    within the line of the word's real characters.  A word of marker-like
    shapes alone is markers (stacked open circles, say), not text.
    "No bigger" allows a capital among small letters ('N' of "New")."""
    def size(g: Glyph) -> float:
        b: Box = g["box"]
        return max(b[2] - b[0], b[3] - b[1])

    out = []
    lone = []
    for word in words:
        real = [g for g in word if not set(g["members"]) <= markerlike_keys]
        if not real:
            if len(word) == 1:
                lone.append(word[0])
            continue
        big = max(size(g) for g in real)
        rx0 = min(g["box"][0] for g in real)
        ry0 = min(g["box"][1] for g in real)
        rx1 = max(g["box"][2] for g in real)
        ry1 = max(g["box"][3] for g in real)
        slack = _CAPITAL_SLACK * big                 # (capitals reach above small letters)
        horizontal = rx1 - rx0 >= ry1 - ry0       # the line the real glyphs form
        # real glyphs that make one letter ('i' and its dot) set no direction
        single = rx1 - rx0 < _SINGLE_SPAN * big and ry1 - ry0 < _SINGLE_SPAN * big
        keep = []
        overlaps_any = overlap_test(word)
        real_ids = {id(g) for g in real}
        for g in word:
            if id(g) in real_ids:
                keep.append(g)
                continue
            b = g["box"]
            in_line = (ry0 - slack <= b[1] and b[3] <= ry1 + slack) if horizontal or single \
                else False
            if not horizontal or single:
                in_line = in_line or (rx0 - slack <= b[0] and b[2] <= rx1 + slack)
            if size(g) <= _MARKERLIKE_MAX * big and in_line and not overlaps_any(g, word):
                keep.append(g)
        out.append(keep)
    # a word of one marker-like letter ("C" of "C Arrays") is a word when a
    # word of three letters or more follows it on its line: as tall as that
    # word's tallest letter and on its baseline (within a tenth of its
    # height), less than a letter's height before it - heuristics-improve-
    # precision-erroneous-010's outlined legend names; a lone "C" was a
    # filled circle in the plot, and markers there kept its bars unread
    # (words filed by their left end; a lone shape among others of its
    # size within three heights is a marker of a set: cumulative-evol-
    # hollywood-film-crews-007's circles beside their labels)
    starts = {}
    for word in out:
        if len(word) < _LONE_NEXT_MIN:
            continue
        w0 = min(q["box"][0] for q in word)
        top = max(q["box"][3] for q in word)
        bottom = median(q["box"][1] for q in word)      # (its baseline: "y" reaches below)
        if max(q["box"][2] for q in word) - w0 < 2 * (top - bottom):
            continue                 # (a word along a line across the page only)
        starts.setdefault(int(w0 // _LONE_CELL_PT), []).append((w0, bottom, top))
    lone_cells = PointGrid(_LONE_CELL_PT)
    for g in lone:
        b = g["box"]
        lone_cells.add(b, b[0], b[1])
    for g in lone:
        b = g["box"]
        h = b[3] - b[1]
        if h <= 0:
            continue
        if any(o is not b and abs((o[3] - o[1]) - h) <= _LONE_LEVEL * h and
               abs(o[0] - b[0]) <= _LONE_CROWD * h and abs(o[1] - b[1]) <= _LONE_CROWD * h
               for o in lone_cells.near(b[0], b[1])):
            continue
        for c in (int(b[2] // _LONE_CELL_PT), int(b[2] // _LONE_CELL_PT) + 1):
            if any(0 < w0 - b[2] < h and abs(b[1] - bottom) <= _LONE_LEVEL * h and abs(b[3] - top) <= _LONE_LEVEL * h
                   for w0, bottom, top in starts.get(c, ())):
                out.append([g])
                break
    return out


_LONE_NEXT_MIN = 3   # a lone marker-like letter: before a word of 3 letters or more
_LONE_LEVEL = 0.1    # level with it within a tenth of its height
_LONE_CROWD = 3      # and no other of its size within 3 heights
_LONE_CELL_PT = 10   # (filed in cells of 10 pt)


_DIRECT_MAX = 16   # up to 16 glyphs grouped pair by pair (BehavioralNetworkScience-305: 15 000 small calls)


def group_words(glyphs: list[Glyph], reach: float = 0.45) -> list[list[Glyph]]:
    """Words = glyphs of one colour closer to each other than 0.45 times
    the bigger glyph's size.

    Pages can hold 100 000+ shapes of very different sizes (clipped marker
    fragments of 0.1 pt beside 7 pt glyphs), so glyphs are filed by size
    class (powers of two), each class in a grid of cells as big as its
    biggest glyph.  Each glyph looks for partners in its own class and the
    bigger ones, within 0.45 times the biggest size of that class (a pair
    joins within reach of its bigger glyph): the cells of a bigger class are
    big, so a lookup touches only a few cells, and small glyphs are never
    scanned cell by cell from a big one.  Each pair is examined once."""
    n = len(glyphs)
    sets = DisjointSets(n)
    parent = sets.parent
    find = sets.find
    boxes = [g["box"] for g in glyphs]
    rgbs = [g["rgb"] for g in glyphs]
    size = [max(b[2] - b[0], b[3] - b[1], 1e-6) for b in boxes]
    if n <= _DIRECT_MAX:
        # (a few glyphs - a word split again, split_unread: thousands of
        # calls on BehavioralNetworkScience-305 - compared pair by pair: the
        # same pairs join, as the buckets below only spare pairs that
        # cannot, and the groups come out in order of their first glyph)
        for i in range(n):
            bx0, by0, bx1, by1 = boxes[i]
            for j in range(i + 1, n):
                if rgbs[j] != rgbs[i]:
                    continue
                jx0, jy0, jx1, jy1 = boxes[j]
                dx = jx0 - bx1 if jx0 > bx1 else (bx0 - jx1 if bx0 > jx1 else 0.0)
                dy = jy0 - by1 if jy0 > by1 else (by0 - jy1 if by0 > jy1 else 0.0)
                lim = reach * (max(size[j], size[i]))
                if dx < lim and dy < lim and math.hypot(dx, dy) < lim:
                    parent[find(j)] = find(i)
        return [[glyphs[i] for i in members] for members in sets.groups()]
    klass = [math.floor(math.log2(s)) for s in size]
    # glyphs of one colour and size class whose middles share a cell of
    # reach x 2^k / 1.5 are within reach of each other (their gap is no
    # more than the distance of their middles, under the least reach of
    # the class): each such bucket is one word at once, and the buckets
    # are then paired, members compared only until one pair joins (each
    # bucket is joined within) and not at all when the two are joined
    # already - 460-201's 14 000 glyphs and marker pieces, piled up, made
    # 54 million pairs to look at (20 s, now under 2)
    buckets = {}
    for i in range(n):
        k = klass[i]
        f = reach * 2.0 ** k / 1.5
        b = boxes[i]
        key = (k, rgbs[i], math.floor((b[0] + b[2]) / 2 / f), math.floor((b[1] + b[3]) / 2 / f))
        got = buckets.get(key)
        if got is None:
            buckets[key] = [i]
        else:
            got.append(i)
            parent[find(i)] = find(got[0])
    blist = []                        # (members, class, colour, box of the members)
    for (k, rgb, _gx, _gy), members in buckets.items():
        blist.append((members, k, rgb, union_box([boxes[i] for i in members])))
    grids = {}
    for bi, (_m, k, _rgb, box) in enumerate(blist):
        grid = grids.get(k)
        if grid is None:
            grid = grids[k] = BoxGrid(2.0 ** (k + 1))
        grid.add(bi, box)
    order = sorted(grids)
    for bi, (mi, ki, rgb, abox) in enumerate(blist):
        ax0, ay0, ax1, ay1 = abox
        for k in order:
            if k < ki:
                continue
            same = k == ki
            for bj in grids[k].near(abox, reach * 2.0 ** (k + 1)):
                if (same and bj <= bi) or blist[bj][2] != rgb:
                    continue                  # (a pair in one class: from its first bucket)
                mj, _kj, _rj, cbox = blist[bj]
                if find(mi[0]) == find(mj[0]):
                    continue                  # (joined already)
                # (no pair can join when the members' boxes are beyond the
                # widest reach of the two buckets)
                cx0, cy0, cx1, cy1 = cbox
                dx = cx0 - ax1 if cx0 > ax1 else (ax0 - cx1 if ax0 > cx1 else 0.0)
                dy = cy0 - ay1 if cy0 > ay1 else (ay0 - cy1 if ay0 > cy1 else 0.0)
                if math.hypot(dx, dy) >= reach * 2.0 ** (k + 1):
                    continue
                joined = False
                for i in mi:
                    bx0, by0, bx1, by1 = boxes[i]
                    si = size[i]
                    for j in mj:
                        jx0, jy0, jx1, jy1 = boxes[j]
                        dx = jx0 - bx1 if jx0 > bx1 else (bx0 - jx1 if bx0 > jx1 else 0.0)
                        dy = jy0 - by1 if jy0 > by1 else (by0 - jy1 if by0 > jy1 else 0.0)
                        sj = size[j]
                        lim = reach * (max(sj, si))
                        if dx < lim and dy < lim and math.hypot(dx, dy) < lim:
                            parent[find(j)] = find(i)
                            joined = True
                            break
                    if joined:
                        break
    return [[glyphs[i] for i in members] for members in sets.groups()]


_LINES_MIN = 3         # a word of lines: three rows or more of 2 glyphs or more
_LINES_MIN_PT = 1.5    # each 1.5 pt tall or more (no specks of a marker in pieces)
_LINES_OVERLAP = 0.5   # a glyph joins a row overlapping it up by half its height
_LINES_HEIGHT_FRAC = 0.4  # rows as tall as each other within 40%
_LINES_GAP_FRAC = 0.2  # and apart by a fifth of their height or more


class _LineRow:
    """A row of glyphs in a word (split_lines): the bottom and top of its
    first (tallest) glyph and the glyphs that overlap them."""

    __slots__ = ("glyphs", "hi", "lo")

    def __init__(self, lo: float, hi: float, glyphs: list[Glyph]) -> None:
        self.lo = lo
        self.hi = hi
        self.glyphs = glyphs


def split_lines(words: list[list[Glyph]]) -> list[list[Glyph]]:
    """Words that are several lines of upright text set close (lines under
    half a glyph apart join by group_words' reach) cut into their lines,
    each grouped into words again.  2028-36058-001-007's 40 category names
    and values, rows 6.5 pt apart in 4.6 pt glyphs: each column was one
    unreadable "word".  A word is cut only when three or more of its rows
    hold two glyphs or more, the rows 1.5 pt tall or more
    (cumulative-evol-hollywood-film-crews-007's specks stay whole), the rows are alike in height (within 40%) and
    a fifth of it or more apart (a word set sideways is a column of single
    glyphs, and stays whole)."""
    out: list[list[Glyph]] = []
    for word in words:
        if len(word) < 2 * _LINES_MIN:
            out.append(word)
            continue
        boxes = [g["box"] for g in word]
        tall = max(b[3] - b[1] for b in boxes)
        if max(b[3] for b in boxes) - min(b[1] for b in boxes) <= 2.0 * tall:
            out.append(word)
            continue
        rows: list[_LineRow] = []  # by height of glyph, tallest first
        for g in sorted(word, key=lambda g: g["box"][1] - g["box"][3]):
            b = g["box"]
            h = max(b[3] - b[1], 1e-6)
            for r in rows:
                if min(r.hi, b[3]) - max(r.lo, b[1]) >= _LINES_OVERLAP * min(h, r.hi - r.lo):
                    r.glyphs.append(g)
                    break
            else:
                rows.append(_LineRow(b[1], b[3], [g]))
        rows.sort(key=lambda r: r.lo)
        hs = sorted(r.hi - r.lo for r in rows)
        hm = hs[len(hs) // 2]
        # (lines of text: rows alike in height, apart by a fifth of it or
        # more - not the touching halves of a marker drawn in pieces,
        # cheyette2024limited-008, nor a label set close over another,
        # horowitz2014-004's "10 mW")
        if sum(1 for r in rows if len(r.glyphs) >= 2) < _LINES_MIN or hm < _LINES_MIN_PT or \
                any(abs((r.hi - r.lo) - hm) > _LINES_HEIGHT_FRAC * hm for r in rows) or \
                any(b.lo - a.hi < _LINES_GAP_FRAC * hm for a, b in zip(rows, rows[1:])):
            out.append(word)
            continue
        for r in rows:
            out.extend(group_words(r.glyphs))
    return out
