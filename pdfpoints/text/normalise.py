"""The normalisation stage: the drawing rewritten into one standard form.

The same thing is drawn many ways: a disc as Bezier arcs, a 20-gon, a fan
of thin triangles or the fragments of flattened transparency; a label as
text, as text in a Type 3 font, or as filled glyph outlines; a minus sign
as U+2212, a hyphen, a soft hyphen, an unnamed glyph or a drawn bar; a
drawing placed through several windows, or covered by an opaque box.
Between the interpreter (which records what is drawn) and the analysis
(which finds axes, graphs and data points), this stage rewrites those
variants into one form, so that the analysis meets each thing one way:

  text as it is seen      texts clipped out of view, drawn twice over or
                          painted over are dropped; paths outside their
                          form's window likewise
  discs                   fans of thin triangles become one filled circle
  axis-break wiggles      known before any glyph is read (they are none)
  outlined text           filled glyph outlines read as text items
                          (numbers by shape; unread words kept as blobs)
  fill and stroke         a shape filled and then stroked as two paths
                          becomes one path painted both ways
  words                   glyph runs merged into words and labels
  minus signs             drawn bars before numbers become their minus

Each step is a named `Normaliser` (the list NORMALISERS, in order), run on
a `Drawing`: the interpreter's record plus what the steps produce.  With
--debug (or PDFPOINTS_RULE_STATS) the tracer of rules.py reports, per
step, how many paths and texts it removed and added.

A new way of drawing something already handled is a new normaliser here,
not a change in the analysis.  (Steps that need the graphs - fragmented
circles of flattened transparency, which need the plot boxes to tell
round letters from markers - stay in the symbol rules of pipeline.py.)
"""

from __future__ import annotations

import math
import re
from collections.abc import Set as AbstractSet
from typing import TYPE_CHECKING, Any, Callable

from ..context import PRODUCER
from ..geometry import path_bbox
from ..model import CHECKING, Blob, PartKey, Path, Text, check_step, text_of
from ..scales import find_break_marks
from ..shapes import classify_subpath, pixel_discs_as_paths, strip_discs_as_paths
from .items import (
    attach_vector_minus,
    billions_not_bytes,
    drop_repeated_texts,
    join_dashed_dates,
    merge_texts,
    milli_labels,
)
from .occlusion import (
    cover_rects,
    drop_clipped_texts,
    drop_hidden_glyphs,
    drop_hidden_paths,
)
from .outlined_text import outlined_text

if TYPE_CHECKING:
    from ..page import Page
    from ..read.interpreter import Interpreter
    from ..rules import Tracer


class Drawing:
    """What the normalisers work on: the interpreter `it` (its paths and
    raw texts, rewritten in place), the page model, the boxes that hide
    what is under them (`covers`), and what the steps produce: `words`
    (the page's texts as read), `outlined` (texts read from outlines),
    `text_parts` (outline parts that are text), `read_parts` (those read
    as text) and `blobs` (unread outlined words)."""

    def __init__(self, it: Interpreter, page: Page) -> None:
        self.it = it
        self.page = page
        self.covers = cover_rects(it.paths, it.images)
        self.words: list[Text] = []
        self.outlined: list[Text] = []
        self.text_parts: set[PartKey] = set()
        self.read_parts: set[PartKey] = set()
        self.blobs: list[Blob] = []     # (unread outlined words: outlined_text.blobs)


class Normaliser:
    """One step of the normalisation stage: `run(drawing)` rewrites the
    drawing in place; `why` says what it does."""

    __slots__ = ("name", "run", "why")

    def __init__(self, name: str, run: Callable[..., Any], why: str | None) -> None:
        self.name = name
        self.run = run
        self.why = why

    def __repr__(self) -> str:
        return f"Normaliser({self.name!r})"


def _drop_clipped_texts(d: Drawing) -> None:
    d.it.texts = drop_clipped_texts(d.it.texts)


def _drop_repeated_texts(d: Drawing) -> None:
    d.it.texts = drop_repeated_texts(d.it.texts)


def _drop_hidden_glyphs(d: Drawing) -> None:
    d.it.texts = drop_hidden_glyphs(d.it.texts, d.covers, page=d.page)


def _drop_hidden_paths(d: Drawing) -> None:
    d.it.paths = drop_hidden_paths(d.it.paths)


_HALO_REACH_EMS = 0.3   # a halo within 0.3 of the text's size past its box (and its line width)
_HALO_COVER_W = 0.6     # covering 60% of the text's width or more
_HALO_COVER_H = 0.5     # and half its size up


def drop_text_halos(paths: list[Path], texts: list[Text]) -> list[Path]:
    """Paths only stroked, lying over a text (their box's middle inside the
    text's box, the whole within 0.3 of its size and the line width past
    it) and covering it (60% of its width, half its size up), are the
    text's glyphs outlined again - a halo round white numbers
    set on bars (3674805.3686691-005: the counts over its bars, each also
    drawn as grey strokes, were read as open triangles and circles, and
    the charts as marker charts)."""
    boxes = []
    for t in texts:
        # (letters or digits: marker characters set as text, "●", with
        # circles stroked over them are points - Seongmin-PhD-044)
        if not any(ch.isalnum() for ch in t.get("text") or "") or not t.get("size"):
            continue
        # (the text's box from its baseline's ends and its up direction:
        # 0.25 of its size below the baseline to its size above)
        (ax, ay), (bx, by) = t["p0"], t["p1"]
        ux, uy = t.get("up") or (0.0, 1.0)
        n = math.hypot(ux, uy) or 1.0
        ux, uy, s = ux / n, uy / n, t["size"]
        pts = [(x + ux * k * s, y + uy * k * s) for x, y in ((ax, ay), (bx, by)) for k in (-0.25, 1.0)]
        boxes.append(((min(q[0] for q in pts), min(q[1] for q in pts),
                       max(q[0] for q in pts), max(q[1] for q in pts)), s))
    if not boxes:
        return paths
    out = []
    for p in paths:
        if p.fill or not p.stroke or not p.subpaths:
            out.append(p)
            continue
        x0, y0, x1, y1 = path_bbox(p)
        cx, cy = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
        st = p.style
        lw = (st[0] or 0.0) * (p.draw.scale or 1.0) if st else 0.0
        halo = False
        for b, size in boxes:
            r = _HALO_REACH_EMS * size + lw
            # (and covering the text: most of its width, half its height -
            # not a tick mark or a small marker beside a tick label)
            if b[0] <= cx <= b[2] and b[1] <= cy <= b[3] and \
                    b[0] - r <= x0 and x1 <= b[2] + r and b[1] - r <= y0 and y1 <= b[3] + r and \
                    x1 - x0 >= _HALO_COVER_W * (b[2] - b[0]) and y1 - y0 >= _HALO_COVER_H * size:
                halo = True
                break
        if not halo:
            out.append(p)
    return out


def _drop_text_halos(d: Drawing) -> None:
    d.it.paths = drop_text_halos(d.it.paths, d.it.texts)


def _strip_discs(d: Drawing) -> None:
    d.it.paths = pixel_discs_as_paths(strip_discs_as_paths(d.it.paths))


def _break_marks(d: Drawing) -> None:
    d.page.text_facts.break_marks = find_break_marks(d.it.paths)


def _outlined_text(d: Drawing) -> None:
    d.outlined, d.text_parts = outlined_text(d.it.paths, d.blobs, d.covers, d.read_parts, page=d.page)
    # (parts of unread "words": a marker drawn as filled strokes may be
    # grouped as one - 1356058.1356080-007's 'x' of four filled half-arms)
    d.page.text_facts.blob_parts = d.text_parts - d.read_parts
    # (the flattened outlines kept while reading glyphs go: the later
    # steps flatten the few they need again - 460-201's 150 000 outlined
    # circles held 700 MB to the end)
    for p in d.it.paths:
        for sp in p.subpaths:
            if hasattr(sp, "_flat"):
                del sp._flat


def fill_stroke_pairs(paths: list[Path], text_parts: AbstractSet[PartKey] = frozenset()) -> list[Path]:
    """A shape filled, then stroked as a separate path of the very same
    outline (or stroked, then filled), drawn one right after the other, is
    one path painted both ways, when it is a marker shape (_marker_outline):
    in the first one's place (drawing step),
    with the filled one's outline, fill and stroke colours both
    (no.ntnu_inspera_146721987_149459097-037 draws each of its 11 700
    markers so; Excel does too).  Parts read as text are left alone.
    Returns the paths.  (_painted_twice finds the pairs; _one_marker
    decides.)"""
    out: list[Path] = []
    i, n = 0, len(paths)
    while i < n:
        a = paths[i]
        if i + 1 < n:
            b = paths[i + 1]
            if _painted_twice(a, b) and _one_marker(a, b, text_parts):
                f, st = (a, b) if a.fill else (b, a)
                out.append(f.replace(idx=a.idx, stroke=True, stroke_rgb=st.stroke_rgb,
                                     style=st.style, painted="fill and stroke"))
                i += 2
                continue
        out.append(a)
        i += 1
    return out


def _painted_twice(a: Path, b: Path) -> bool:
    """The detector: paths drawn one right after the other, one filled and
    the other stroked."""
    return b.idx == a.idx + 1 and a.fill != b.fill and a.stroke != b.stroke and a.fill != a.stroke


def _one_marker(a: Path, b: Path, text_parts: AbstractSet[PartKey]) -> bool:
    """The decision on such a pair: the same outline (_same_outline), of
    one marker shape (_marker_outline), no part of it read as text."""
    return (_same_outline(a, b) and _marker_outline(a)
            and not any((p.idx, k) in text_parts for p in (a, b) for k in range(len(p.subpaths))))


_MARKER_MAX_PT = 20          # only marker-sized shapes (bars and frames are left as drawn)
_SAME_OUTLINE_PT = 0.01      # one marker outline: centre, size, width and height within 0.01 pt


def _marker_outline(p: Path) -> bool:
    """Is path p one closed marker shape, at most 20 pt (a circle, square,
    triangle, diamond ...: classify_subpath)?  A bar, a frame or a tick's
    rectangle filled and stroked apart is left as drawn: the analysis of
    axes and bars reads such pairs as they are (S1383762124002030-p6-7)."""
    if len(p.subpaths) != 1:
        return False
    c = classify_subpath(p.subpaths[0])
    return c is not None and c["shape"] not in ("rectangle",) and c["size"] <= _MARKER_MAX_PT


def _same_outline(a: Path, b: Path) -> bool:
    """Are paths a and b one marker's outline: one subpath each, read as the
    same marker shape (classify_subpath) whose centre, size, width and
    height agree within 0.01 pt?  The same test as the symbols'
    merge_fill_outline (same shape, place and size) but held to 0.01 pt,
    so it joins only what that step joined.  Programs write one outline in
    several ways: Stata's fill and stroke a few millionths of a point
    apart, the stroke left open (monotonicity-025's 9 900 dots); the
    stroke closed by a last segment back to its start where the fill
    closes itself (swed-bank's and horowitz2014-004's diamonds); a
    rounded square's stroke starting at another corner (2308.16729-015,
    read as a circle).  Squares only when written the very same way."""
    if len(a.subpaths) != 1 or len(b.subpaths) != 1:
        return False
    p, q = a.subpaths[0], b.subpaths[0]
    if p.start == q.start and p.segs == q.segs and p.closed == q.closed:
        return True                      # (the very same outline)
    ca, cb = classify_subpath(p), classify_subpath(q)
    if ca is None or cb is None or ca["shape"] != cb["shape"] or ca["shape"] == "square":
        # (a square written two ways may be a heat map's cell, filled then
        # framed: 2407.03385v3's page 21, whose cells joined so were no
        # tiles but bars; the symbols' merge_fill_outline joins square
        # markers)
        return False
    tol = max(_SAME_OUTLINE_PT, PRODUCER.tolerance_pt)    # (the producer's own: context.PRODUCER)
    return (abs(ca["cx"] - cb["cx"]) <= tol and abs(ca["cy"] - cb["cy"]) <= tol and
            abs(ca["size"] - cb["size"]) <= tol and abs(ca.get("w", 0.0) - cb.get("w", 0.0)) <= tol and
            abs(ca.get("h", 0.0) - cb.get("h", 0.0)) <= tol)


def _fill_stroke(d: Drawing) -> None:
    d.it.paths = fill_stroke_pairs(d.it.paths, d.text_parts)


def _merge_words(d: Drawing) -> None:
    d.words = merge_texts(d.it.texts) + merge_texts(d.outlined)


_FRAC_ALIGN_EMS = 0.25  # a fraction's numbers centred within 0.25 of their size
_FRAC_STEP_LO = 0.7     # baselines 0.7 to 1.4 sizes apart
_FRAC_STEP_HI = 1.4
_FRAC_BAR_EMS = 0.12    # its bar under 0.12 of their size thick,
_FRAC_GAP_EMS = 0.25    # in the gap between them (within 0.25 of their size)
_FRAC_RE = re.compile(r"\d{1,3}")


def stacked_fractions(words: list[Text], paths: list[Path]) -> list[Text]:
    """A whole number over another, centred one above the other with a
    level bar between them as wide as either (filled or stroked, thin),
    is a fraction, joined into one text "1\u20442" of value 1/2: mathtext's
    \\frac, the label 1/2 of matplotlib's logit axes (mpl-scale-logit).
    Returns the words."""
    nums = [t for t in words if not t.get("rotated") and _FRAC_RE.fullmatch(text_of(t).strip())]
    if len(nums) < 2:
        return words
    bars = []
    for p in paths:
        b = path_bbox(p)
        # (filled: mathtext and TeX fill their fraction bars; the strokes
        # of '+' markers between stacked legend numbers are no bars -
        # plus-symbols-log-axes)
        if p.fill and b[2] - b[0] > 0 and b[3] - b[1] < 2.0 and len(p.subpaths) == 1:
            bars.append(b)
    if not bars:
        return words
    gone: set[int] = set()
    new: list[Text] = []
    for top in nums:
        for bot in nums:
            if top is bot or id(top) in gone or id(bot) in gone:
                continue
            sz = top["size"]
            if abs(bot["size"] - sz) > 0.05 * sz:
                continue
            step = top["p0"][1] - bot["p0"][1]
            if not _FRAC_STEP_LO * sz <= step <= _FRAC_STEP_HI * sz or \
                    abs(top["center"][0] - bot["center"][0]) > _FRAC_ALIGN_EMS * sz:
                continue
            w = max(top["bbox"][2] - top["bbox"][0], bot["bbox"][2] - bot["bbox"][0])
            cx = 0.5 * (top["center"][0] + bot["center"][0])
            if not any(b[1] >= bot["bbox"][3] - _FRAC_GAP_EMS * sz and b[3] <= top["bbox"][1] + _FRAC_GAP_EMS * sz and
                       b[3] - b[1] <= _FRAC_BAR_EMS * sz and b[2] - b[0] >= 0.8 * w and
                       b[0] <= cx <= b[2] and b[2] - b[0] <= 3 * w for b in bars):
                continue
            den = float(text_of(bot).strip())
            if den == 0:
                continue
            box = (min(top["bbox"][0], bot["bbox"][0]), bot["bbox"][1],
                   max(top["bbox"][2], bot["bbox"][2]), top["bbox"][3])
            mid = (0.5 * (box[0] + box[2]), 0.5 * (box[1] + box[3]))
            text = text_of(top).strip() + "\u2044" + text_of(bot).strip()
            new.append({**bot, "text": text, "bbox": box, "center": mid,
                        "p0": (box[0], bot["p0"][1]), "p1": (box[2], bot["p0"][1]),
                        "value": float(text_of(top).strip()) / den, "date": False})
            gone.update((id(top), id(bot)))
    if not new:
        return words
    return [t for t in words if id(t) not in gone] + new


def _fractions(d: Drawing) -> None:
    if d.words:
        d.words = stacked_fractions(d.words, d.it.paths)


def _billions(d: Drawing) -> None:
    billions_not_bytes(d.words)
    milli_labels(d.words)


def _vector_minus(d: Drawing) -> None:
    attach_vector_minus(d.words, d.it.paths)


def _dashed_dates(d: Drawing) -> None:
    d.words[:] = join_dashed_dates(d.words, d.it.paths)


NORMALISERS = [
    Normaliser("drop_clipped_texts", _drop_clipped_texts,
               "text whose middle is outside its clipping box or form is not seen"),
    Normaliser("drop_repeated_texts", _drop_repeated_texts,
               "text drawn again in the same place is one text"),
    Normaliser("drop_hidden_glyphs", _drop_hidden_glyphs,
               "glyphs painted over by a later opaque box are not seen"),
    Normaliser("drop_hidden_paths", _drop_hidden_paths,
               "paths of a form drawn through several windows, outside the window they are drawn in"),
    Normaliser("drop_text_halos", _drop_text_halos,
               "paths only stroked over a text are its glyphs outlined again (a halo)"),
    Normaliser("strip_discs", _strip_discs,
               "a fan of thin triangles, or rows of pixels, filling a disc is one filled circle"),
    Normaliser("break_marks", _break_marks,
               "axis-break wiggles, known before glyphs are read (they are none)"),
    Normaliser("outlined_text", _outlined_text,
               "filled glyph outlines read as text: numbers by shape, other words kept unread"),
    Normaliser("fill_stroke", _fill_stroke,
               "a shape filled, then stroked as a separate path of the same outline, is one path"),
    Normaliser("words", _merge_words, "glyph runs merged into words and labels"),
    Normaliser("fractions", _fractions, "a number over another with a bar between is a fraction (1/2)"),
    Normaliser("billions", _billions, "'2.00B' among millions is billions, not bytes"),
    Normaliser("vector_minus", _vector_minus, "a drawn bar just before a number is its minus sign"),
    Normaliser("dashed_dates", _dashed_dates, "numbers joined by drawn dashes into a date (2019-05-13)"),
]


def normalise_page(it: Interpreter, page: Page, tracer: Tracer | None = None) -> Drawing:
    """Run NORMALISERS on the interpreter's record of a page.  Returns the
    Drawing (its words, text_parts and blobs for the analysis)."""
    d = Drawing(it, page)
    for step in NORMALISERS:
        if tracer is not None and tracer.active:
            before = (list(d.it.paths), list(d.it.texts), list(d.words or ()))
            step.run(d)
            tracer.note_drawing(step, before, (d.it.paths, d.it.texts, d.words or ()))
        else:
            step.run(d)
        if CHECKING:
            check_step("normaliser " + step.name, paths=d.it.paths, texts=d.it.texts)
            check_step("normaliser " + step.name, texts=d.words or ())
    return d
