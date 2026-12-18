"""Setting a page up before its text is read: scanned pages, and pages
whose text runs turned (the page turned back first).
"""

from __future__ import annotations

import collections
import math
from typing import Callable

from pdfminer.pdfpage import PDFPage

from ..geometry import height, width
from ..model import Matrix, Point, Text, text_of
from ..read.interpreter import Interpreter

_LEVEL_DEG = 10       # text within 10 degrees of a direction reads that way
_TURN_MIN_CHARS = 60  # a page is turned with 60 characters or more read one way
_TURN_LINE_CHARS = 20  # one of its turned texts 20 characters long or more (62fbfcb22d7c, pdf-stress: names of 3 to 5, "Response")
_TURN_SHARE = 0.6     # 60% of them
_TURN_OVER = 3        # three times as many as any other way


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


def page_turn(texts: list[Text]) -> int:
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
    count = collections.Counter()
    longest: collections.Counter[int] = collections.Counter()
    for t in texts:
        n = len(text_of(t).strip())
        ux, uy = t["up"]
        if not n or not (ux or uy):
            continue
        a = math.degrees(math.atan2(-ux, uy))
        r = min((0, 90, -90, 180), key=lambda r: abs((a - r + 180) % 360 - 180))
        if abs((a - r + 180) % 360 - 180) <= _LEVEL_DEG:
            count[r] += n
            longest[r] = max(longest[r], n)
    total = sum(count.values())
    if total < _TURN_MIN_CHARS:
        return 0
    (r, n), rest = count.most_common(1)[0], count.most_common()[1:]
    # (and a line of text among them, a caption or a title: short names
    # turned under a bar chart's categories are no page set sideways - pdf-
    # stress bundle of 2026-12-16, seed 11, 62fbfcb22d7c's 25 animals and
    # "Response" up the page, the numbers and "Time (s)" across)
    return r if r and n >= _TURN_SHARE * total and all(n >= _TURN_OVER * m for _, m in rest) and \
        longest[r] >= _TURN_LINE_CHARS else 0


def turn_matrix(page: PDFPage, rot: int) -> tuple[Matrix, Callable[[Point], Point]]:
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
