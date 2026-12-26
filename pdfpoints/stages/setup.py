"""Setting a page up before its text is read: scanned pages, and pages
whose text runs turned (the page turned back first).
"""

from __future__ import annotations

import collections
import math
from typing import Callable, NamedTuple

from pdfminer.pdfpage import PDFPage

from ..geometry import height, width
from ..model import QUARTERS, Matrix, Point, Text, Turn, up_of
from ..parse import plain_number
from ..read.interpreter import Interpreter

_LEVEL_DEG = 10       # text within 10 degrees of a direction reads that way
_TURN_MIN_CHARS = 60  # a page is turned with 60 characters or more read one way
_TURN_LINE_CHARS = 20  # one of its turned texts 20 characters long or more (62fbfcb22d7c, pdf-stress: names of 3 to 5, "Response")
_TURN_SHARE = 0.6     # 60% of them
_TURN_OVER = 3        # three times as many as any other way
_NAME_ROW_MIN = 3     # a category axis's turned names: three or more ending level with each other
_LINE_WORDS = 5       # a line of text, no name: five words or more (f4efc7f2e4f0: 6 to 9; a car model's name: 4)
_LETTER_LOST_PT = 2.0  # boxes-box-matplotlib-svg-inkscape-cd9a: a ligature between two pieces of a name 1.5 pt wide
_NAME_END_PT = 1.0    # (within 1 pt)


_SCAN_COVER = 0.9  # a scan: one picture over 90% of the page or more


def scanned_page(it: Interpreter, pdf_page: PDFPage) -> bool:
    """Is the page a scan with recognised text: one picture over 90% of
    the page or more, and text only in invisible mode (Tr 3, laid over the
    picture by OCR)?  Its vector strokes, if any, are lines traced from the
    scan by the OCR program (Adobe Acrobat's Paper Capture: 1953-02_#03-096,
    four scanned graphs, 177 strokes along pieces of their grid lines),
    which made a graph of a few grid pieces and the OCR's garbled words;
    the graphs themselves are in the picture.  A page with any visible text
    is read as usual (a slide's background picture under its charts)."""
    visible, hidden = it.text_shown
    if visible or not hidden or not it.images:
        return False
    try:
        x0, y0, x1, y1 = (float(v) for v in pdf_page.mediabox)
    except (TypeError, ValueError):
        return False
    area = abs((x1 - x0) * (y1 - y0))
    return area > 0 and any((width(b)) * (height(b)) >= _SCAN_COVER * area for b, _ in it.images)


_OVER_MIN_CHARS = 12   # upside down: 12 characters or more (pdf-stress seed 20, acc1c332294e: 25)


_TURNED_TEXTS_MIN = 5   # pdf-stress seed 20, 344d6057a0d3: a chart's turned labels, five or more (10)
_TURNED_NUMBERS_MIN = 20  # e093090c3552: twenty numbers or more (124)
_TURNED_DOWN_MIN = 8      # pg2c's boxes-box-matplotlib-svg-inkscape-1f4b: read down the page, eight numbers or more (8; slanted-hbar-excel-libreoffice-638a: 17)
_TURNED_UNREAD_MIN = 10   # habits-area-excel-libreoffice-826a: ten texts or more of no known character (21)
_RUN_SPACE_EMS = 0.15   # over 0.15 of a size: a space between them (c085cd2db145)
_RUN_GAP_EMS = 0.5      # pdf-stress seed 20, c085cd2db145: letters set one by one, a line's within half a size of each other (a space: 0.25)


def _way(t: Text) -> Turn | None:
    """The quarter turn (0, 90, -90 or 180) at which a text is set, or None."""
    ux, uy = up_of(t)
    if not (ux or uy):
        return None
    a = math.degrees(math.atan2(-ux, uy))
    r = min(QUARTERS, key=lambda r: abs((a - r + 180) % 360 - 180))
    return r if abs((a - r + 180) % 360 - 180) <= _LEVEL_DEG else None


def _way_of(unread: list[Text]) -> Turn | None:
    """The one way that ten texts or more of no known character are set."""
    ways = {_way(t) for t in unread}
    return next(iter(ways)) if len(unread) >= _TURNED_UNREAD_MIN and len(ways) == 1 else None


class _Word(NamedTuple):
    """A text of the page, one set in pieces put together: the way it
    reads, and where it starts and ends."""
    way: Turn
    text: str
    start: Point
    end: Point


def _lettered(s: str) -> bool:
    """Is a text words, no number nor a mark?"""
    return len(s) > 1 and not plain_number(s) and any(c.isalpha() for c in s)


def _titles_across(words: list[_Word], way: Turn) -> set[str]:
    """The words that do not read `way`, the names of a category axis set on
    end left out: three names or more starting or ending level with each
    other, or a long one there more than once (a panel each)."""
    across = [w for w in words if w.way != way and _lettered(w.text)]
    times = collections.Counter(w.text for w in across)
    out = set()
    for w in across:
        k = 1 if w.way in (90, -90) else 0
        level = {o.text for o in across if o.way == w.way and
                 (abs(o.start[k] - w.start[k]) <= _NAME_END_PT or abs(o.end[k] - w.end[k]) <= _NAME_END_PT)}
        # (a piece of the text after it, the letter between them unknown:
        # "Con", "guration ..." of boxes-box-matplotlib-svg-inkscape-cd9a)
        if any(o is not w and o.way == w.way and math.dist(w.end, o.start) <= _LETTER_LOST_PT for o in across):
            continue
        long = len(w.text.split()) >= _LINE_WORDS
        if not (times[w.text] > 1 if long else len(level) >= _NAME_ROW_MIN):
            out.add(w.text)
    return out


def _odd_way(words: list[_Word]) -> Turn:
    """-90 or 180 when the page's words read down it or upside down, which
    few texts of an upright page do, 0 otherwise.  All else on such a page is
    a chart's one y title and what is set on end in its own frame, numbers
    and names; an upright chart has its x title level, its panels' names too
    (pg2c's errbars-eb-ggplot2-svg-6c15, "Response" and four numbers down its
    right side).  Down the page, one row of numbers at least is a y axis's."""
    odd: tuple[Turn, Turn] = (-90, 180)
    for way in odd:
        mine = [w for w in words if w.way == way]
        # (a caption alone, all else outlines: boxes-box-base-r-tikz-e2ae)
        if len(mine) == len(words) and any(_lettered(w.text) and len(w.text) >= _TURN_LINE_CHARS for w in mine):
            return way
        if len(mine) < _TURNED_TEXTS_MIN or not any(_lettered(w.text) for w in mine) or len(_titles_across(words, way)) > 1:
            continue
        k = 1 if way == -90 else 0
        numbers = [w for w in mine if plain_number(w.text.rstrip("%"))]
        if any(abs(a.start[k] - b.start[k]) <= _NAME_END_PT or abs(a.end[k] - b.end[k]) <= _NAME_END_PT
               for i, a in enumerate(numbers) for b in numbers[:i]):
            return way
    # (turned the other way, its words read up the page, as an upright one's y
    # title and names on end do: told by none being level and some upside
    # down, that title or numbers on end - titles-hist-pgfplots-lualatex-8c47
    # turned over - or by every one, numbers too, reading up: bars-hist-
    # matplotlib-svg-wkhtmltopdf-a803)
    ways = {w.way for w in words}
    up = [w for w in words if w.way == 90]
    if len(up) >= _TURNED_TEXTS_MIN and any(_lettered(w.text) for w in up) and (
            ways == {90, 180} and len(_titles_across(words, 90)) <= 1 or
            ways == {90} and sum(1 for w in up if plain_number(w.text)) >= 2):
        return 90
    return 0


def page_turn(texts: list[Text]) -> Turn:
    """The angle (90, -90 or 180) by which a page's content is drawn turned,
    or 0.  Seongmin-PhD-044 (cairo, a thesis page set sideways) turns four
    ggplot figures 90 degrees anticlockwise: caption, titles, legends and
    axis titles read up the page, while each panel's value labels, turned
    in the figure's own frame as R draws them, read across it (or upside
    down) and spoil the turned-graph test of each graph (graph_rotation:
    both axes' labels turned alike).  When 60% or more of the page's
    characters (60 or more) read one turned way, three times as many as
    read any other way (Seongmin-PhD-044: 597 up the page, 110 across, 108
    upside down), the page is read in that frame."""
    count: collections.Counter[Turn] = collections.Counter()
    longest: collections.Counter[Turn] = collections.Counter()
    read: list[tuple[Turn, int, float, str]] = []
    runs: collections.Counter[Turn] = collections.Counter()      # the longest line set in pieces, by its way
    words: list[_Word] = []       # the texts, those set in pieces put together
    piece_of: list[int] = []                # (the one of them each text is in)
    last: tuple[Turn, Point] | None = None
    run = 0
    for t in texts:
        s = t.text.strip()
        n = len(s)
        way = _way(t) if n else None
        if way is not None:
            r = way
            # (where it ends, along the way it reads)
            end = t.p1[1] if r in (90, -90) else t.p1[0]
            read.append((r, n, end, s))
            # (a line set letter by letter - Ghostscript's copy of turned
            # text: pdf-stress seed 20's c085cd2db145)
            size = t.size
            if last is not None and last[0] == r and math.dist(last[1], t.p0) <= _RUN_GAP_EMS * size:
                run += n
                words[-1] = _Word(r, words[-1].text + (" " if math.dist(last[1], t.p0) > _RUN_SPACE_EMS * size else "") + s, words[-1].start, t.p1)
            else:
                run = n
                words.append(_Word(r, s, t.p0, t.p1))
            piece_of.append(len(words) - 1)
            last = (r, t.p1)
            runs[r] = max(runs[r], run)
    # (names turned in a row ending level with each other are a category
    # axis's, set on end beside its ticks, not a page set sideways - gg-
    # tests, ggplot2 3.4.4's "align facet labels, facets vertical": 38 car
    # models up the page, the page read turned and its axes swapped)
    # (nor is a line of five words or more a name, nor its pieces: justified
    # lines end level - pdf-stress seed 13's f4efc7f2e4f0, two columns of
    # text set in 500 pieces)
    lines = [len(words[k].text.split()) >= _LINE_WORDS for k in piece_of]
    ends: dict[Turn, list[float]] = {}
    for (r, _n, end, s), line in zip(read, lines):
        if r and not plain_number(s) and not line:
            ends.setdefault(r, []).append(end)
    for (r, n, end, s), line in zip(read, lines):
        if r and not plain_number(s) and not line and sum(1 for e in ends[r] if abs(e - end) <= _NAME_END_PT) >= _NAME_ROW_MIN:
            continue
        count[r] += n
        longest[r] = max(longest[r], n)
    total = sum(count.values())  # whole numbers
    # (upside down, no row of names or axis title reads so on an upright
    # page: a few labels tell - pdf-stress seed 20's 6f4b313440e9, a chart
    # of 40 characters turned 180 degrees, its /Rotate baked in by
    # pdftocairo, read with its axes swapped)
    if (over := count[180]) >= _OVER_MIN_CHARS and over >= _TURN_SHARE * total and \
            all(over >= _TURN_OVER * m for r, m in count.items() if r != 180):
        return 180
    # (or all the rest read down the page, as the title of the y axis and x
    # labels set on end do then, and no text is level or reads up: errbars-
    # ggplot2-svglite-da76fbc3c114, pdf-stress)
    if over >= _OVER_MIN_CHARS and {q for q, *_ in words} == {180, -90}:
        return 180
    # (a chart alone on its page, turned clockwise: its names, numbers
    # and the title of its x axis read down the page, which no axis's
    # labels do on an upright one, only the y axis's title reads
    # across; turned the other way, that title is upside down - pdf-
    # stress seed 20's 344d6057a0d3, 33 characters)
    facing: tuple[tuple[Turn, Turn], ...] = ((-90, 0), (90, 180))
    for r, odd in facing:
        mine = [s for q, s, *_ in words if q == r]
        others = {s for q, s, *_ in words if q != r}       # (that title, over each panel)
        if len(mine) >= _TURNED_TEXTS_MIN and len(others) <= 1 and (r == -90 or others) and \
                all(q in (r, odd) for q, *_ in words) and not any(plain_number(s) for s in others) and \
                sum(1 for s in mine if plain_number(s)) >= 2 and any(not plain_number(s) for s in mine):
            return r
    # (or its x labels turned a quarter further, on end in its own frame:
    # upside down here, with the y axis's title - pdf-stress seed 21's
    # 35518fdf18e6)
    over_words = [s for q, s, *_ in words if q == 180]
    mine = [s for q, s, *_ in words if q == 90]
    if len(words) >= _TURNED_TEXTS_MIN and len(over_words) + len(mine) == len(words) and \
            all(sum(1 for s in ws if plain_number(s)) >= 2 for ws in (over_words, mine)) and \
            sum(1 for s in over_words if not plain_number(s)) == 1 and any(not plain_number(s) for s in mine):
        return 90
    # (or numbers alone, all of one way: both axes of every plot are
    # labelled so only on a turned page - pdf-stress seed 20's
    # e093090c3552, nine histograms)
    # (or a few numbers with words of no character known set the same way:
    # habits-area-excel-libreoffice-826a, pdf-stress; or eight numbers down
    # the page, which no program sets so on an upright one:
    # slanted-hbar-excel-libreoffice-638a)
    ways = {q for q, *_ in words}
    if len(ways) == 1 and ways != {0} and all(plain_number(w.rstrip("%")) or w in ("-", "\u2212") for _q, s, *_ in words for w in s.split()):
        only = next(iter(ways))
        if len(words) >= (_TURNED_DOWN_MIN if only == -90 else _TURNED_NUMBERS_MIN) or \
                len(words) >= _TURNED_TEXTS_MIN and _way_of([t for t in texts if not t.text.strip(" \ufffd")]) == only:
            return only
    if odd := _odd_way(words):
        return odd
    if total < _TURN_MIN_CHARS:
        return 0
    (r, n), rest = count.most_common(1)[0], count.most_common()[1:]
    # (and a line of text among them, a caption or a title: short names
    # turned under a bar chart's categories are no page set sideways - pdf-
    # stress bundle of 2026-12-16, seed 11, 62fbfcb22d7c's 25 animals and
    # "Response" up the page, the numbers and "Time (s)" across)
    return r if r and n >= _TURN_SHARE * total and all(n >= _TURN_OVER * m for _, m in rest) and \
        max(longest[r], runs[r]) >= _TURN_LINE_CHARS else 0


def turn_matrix(page: PDFPage, rot: Turn) -> tuple[Matrix, Callable[[Point], Point]]:
    """(ctm drawing the page turned upright, the map from that frame back to
    PDF page points), for content turned by `rot` (geometry.to_frame)."""
    x0, y0, x1, y1 = page.mediabox
    if rot == 90:            # (x, y) -> (y, x0 + x1 - x)
        w = x0 + x1
        return (0, -1, 1, 0, 0, w), lambda p: (w - p[1], p[0])
    if rot == -90:           # (x, y) -> (y0 + y1 - y, x)
        h = y0 + y1
        return (0, 1, -1, 0, h, 0), lambda p: (p[1], h - p[0])
    w, h = x0 + x1, y0 + y1  # (x, y) -> (w - x, h - y)
    return (-1, 0, 0, -1, w, h), lambda p: (w - p[0], h - p[1])
