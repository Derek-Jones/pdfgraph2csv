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
  brushed lines           a run of tiny stroked circles along a curve
                          becomes one line
  points                  round-capped strokes of no length become filled
                          circles
  discs                   fans of thin triangles become one filled circle
  axis-break wiggles      known before any glyph is read (they are none)
  stroked dots            a decimal point stroked between outlined digits
                          becomes a small filled square
  outlined text           filled glyph outlines read as text items
                          (numbers by shape; unread words kept as blobs)
  fill and stroke         a shape filled and then stroked as two paths
                          becomes one path painted both ways
  skylines                a row of bars drawn as one outline becomes a
                          rectangle per bar
  words                   glyph runs merged into words and labels
  minus signs             drawn bars before numbers become their minus
  fractions, dates        a number over another with a bar between is a
                          fraction; numbers joined by drawn dashes a date

Each step is a named `Normaliser` (the list NORMALISERS, in order), run on
a `Drawing`: the interpreter's record plus what the steps produce.  With
--debug (or PDFPOINTS_RULE_STATS) the tracer of rules.py reports, per
step, how many paths and texts it removed and added.

A new way of drawing something already handled is a new normaliser here,
not a change in the analysis.  (Steps that need the graphs - fragmented
circles of flattened transparency, which need the plot boxes to tell
round letters from markers - stay in the symbol rules of stages/symbols.py.)
"""

from __future__ import annotations

import collections
import math
from typing import TYPE_CHECKING, Any, Callable

from ..model import Blob, PartKey, Path, Symbol, Text, check_step, up_of
from ..parse import parse_number
from ..rules import run_steps
from ..scales import find_break_marks
from ..spatial import SortedIndex
from .brush import brush_lines, dust_lines
from .comma_ranges import comma_ranges
from .discs import pixel_discs_as_paths, strip_discs_as_paths
from .dotted_rules import dotted_rules
from .drawn_numbers import attach_vector_minus, join_dashed_dates, stacked_fractions
from .fill_stroke import (
    arrow_strokes,
    bold_letters,
    crossed_bars,
    fill_stroke_pairs,
    half_markers,
)
from .hatching import hatched_bars
from .milli import milli_labels
from .occlusion import (
    cover_rects,
    drop_clipped_texts,
    drop_hidden_glyphs,
    drop_hidden_paths,
    drop_repeated_texts,
    drop_text_halos,
)
from .outlined_text import exponents_of_text, outlined_text
from .pen import pen_lines
from .point_strokes import point_strokes
from .shades import shade_keys
from .skyline import split_skylines
from .stroked_dots import stroked_dots
from .words import (
    billions_not_bytes,
    join_exponent_decimals,
    join_font_minus,
    join_name_rows,
    join_overlaid_names,
    marks_set_apart,
    merge_texts,
    scattered_marks,
    split_month_years,
)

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

    def __init__(self, name: str, run: Callable[[Drawing], None], why: str) -> None:
        self.name = name
        self.run = run
        self.why = why

    def __repr__(self) -> str:
        return f"Normaliser({self.name!r})"


def _drop_clipped_texts(d: Drawing) -> None:
    d.it.texts = drop_clipped_texts(d.it.texts)


_TINY_BASE_PT = 2.0   # pdf-stress seed 20, 7549621eb875: a base under 2 pt high with an exponent under 1 (1.2 and 0.8)
_TINY_BASE_EMS = 0.8  # the exponent starting within 0.8 of the base's size of its end (0.4)
_TINY_TEXT_PT = 1.0  # text under 1 pt high, advancing under 1 pt a glyph, is not seen (3030207.3030221-007: 0.35 pt cell values; zheng-phd-143)


def _drop_tiny_texts(d: Drawing) -> None:
    """Text under 1 pt high whose glyphs advance under 1 pt each is not
    seen: 3030207.3030221-007's Excel tables keep each cell's level (-1,
    0, 1, 2) in 0.35 pt text along the table's foot, read as the size
    names.  (A size under 1 pt alone is no sign: zheng-phd-143's labels,
    in a form scaled more across than up, have a size of 0.7 and run 2.6
    pt a letter.)"""
    def tiny(t: Text) -> bool:
        s = t.text.strip()
        if not s or t.size >= _TINY_TEXT_PT:
            return False
        return math.dist(t.p0, t.p1) < _TINY_TEXT_PT * len(s)
    small = {id(t) for t in d.it.texts if tiny(t)}
    if not small or _figure_in_tiny([t for t in d.it.texts if id(t) in small], [t for t in d.it.texts if id(t) not in small]):
        return
    # (but an exponent stays with its base, itself hardly larger: a figure
    # at half size, its labels "10^2" 1.2 pt high - pdf-stress seed 20's
    # 7549621eb875 and 5dbb038d21d9, read 10, 10, 10)
    bases = [t for t in d.it.texts if id(t) not in small and t.size <= _TINY_BASE_PT and t.text.strip().isdigit()]
    d.it.texts = [t for t in d.it.texts if id(t) not in small or (t.text.strip().lstrip("-\u2212").isdigit() and any(
        math.dist(t.p0, b.p1) <= _TINY_BASE_EMS * b.size for b in bases))]


def _drop_huge_texts(d: Drawing) -> None:
    """Text larger than its page is no label (a damaged page's size of
    1e9: every search by font size went on for ever)."""
    if (box := d.it.page_box) is not None:
        most = max(abs(box[2] - box[0]), abs(box[3] - box[1]))
        if any(t.size > most for t in d.it.texts):
            d.it.texts = [t for t in d.it.texts if t.size <= most]


_TINY_LEAST_PT = 0.5   # type of 0.5 pt or more (pdf-stress seed 13, 163eb8b02467: 0.69)
_TINY_NEAR_EMS = 40    # pdf-stress seed 13, 5b2ca938d15d: names within 40 sizes of its numbers (30, the first plot's side)
_TINY_NUMBERS = 10     # ten numbers or more among it (118)


def _figure_in_tiny(small: list[Text], rest: list[Text]) -> bool:
    """Is the tiny text a figure's own, drawn small: ten numbers or more in
    it, and no larger text among them (pdf-stress seed 13's 163eb8b02467,
    nine plots of 1.5 pt type at under half size over a caption)?  Or do
    the figure's ten numbers or more, hardly larger, stand round it (its
    5b2ca938d15d: panel names of 0.8 pt over plots numbered in 1.0 pt)?"""
    if min(t.size for t in small) < _TINY_LEAST_PT:
        return False
    round_ = [t for t in rest if t.size <= _TINY_BASE_PT and parse_number(t.text) is not None]
    if len(round_) >= _TINY_NUMBERS:
        xs, ys = [q[0] for t in round_ for q in (t.p0, t.p1)], [q[1] for t in round_ for q in (t.p0, t.p1)]
        near = _TINY_NEAR_EMS * _TINY_BASE_PT
        if all(min(xs) - near <= t.p0[0] <= max(xs) + near and min(ys) - near <= t.p0[1] <= max(ys) + near for t in small):
            return True
    if sum(1 for t in small if parse_number(t.text) is not None) < _TINY_NUMBERS:
        return False
    xs, ys = [q[0] for t in small for q in (t.p0, t.p1)], [q[1] for t in small for q in (t.p0, t.p1)]
    return not any(min(xs) <= x <= max(xs) and min(ys) <= y <= max(ys) for t in rest if t.text.strip()
                   for x, y in (t.p0, t.p1, ((t.p0[0] + t.p1[0]) / 2, (t.p0[1] + t.p1[1]) / 2)))


_REPEATED_TEXTS_MIN = 5  # fonts-sc-pstricks-dvips-7499: five texts or more, most of them repeated
_REPEATED_TEXTS_FRAC = 0.8  # as many times each: 80% of them or more (48 of 54)


def _drop_repeated_texts(d: Drawing) -> None:
    d.it.texts = marks_set_apart(d.it.texts)
    marks = scattered_marks(d.it.texts)
    kept = {id(t) for t in drop_repeated_texts([t for t in d.it.texts if id(t) not in marks])} | marks
    # (nearly every text drawn as often as the others: the program drew its text
    # over again, and with it the markers set as glyphs - fonts-sc-pstricks-
    # dvips-7499, pdf-stress, six PSTricks dots twice each)
    words = collections.Counter((t.text, t.font, t.rgb, *(round(v, 1) for v in t.p0)) for t in d.it.texts if id(t) not in marks and t.text.strip())
    times, texts = collections.Counter(words.values()).most_common(1)[0] if words else (1, 0)
    if times > 1 and len(words) >= _REPEATED_TEXTS_MIN and texts >= _REPEATED_TEXTS_FRAC * len(words):
        again: dict[tuple[Any, ...], int] = {}
        out: list[Symbol] = []
        for g in d.it.glyph_symbols:
            key = (g.shape, g.filled, g.rgb, round(g.cx, 2), round(g.cy, 2), round(g.size, 2))
            again[key] = again.get(key, 0) + 1
            if again[key] % times == 1:
                out.append(g)
        if all(n % times == 0 for n in again.values()):
            d.it.glyph_symbols[:] = out
    d.it.texts = [t for t in d.it.texts if id(t) in kept]


_BOX_LETTER_EM = 0.691    # a black square of ZapfDingbats: 0.691 of a font size across,
_BOX_LETTER_AT = (0.396, 0.347)  # its anchor so far along and up from its pen (producers.recorded)
_BOX_LETTER_SAME = 0.05   # slanted-hbar-reportlab-pdf-7fb6: at the letters' size within 5% (0.0)


def _boxed_letters(d: Drawing) -> None:
    """The box ReportLab sets for a letter its font does not have, a black
    square of ZapfDingbats, the letters after it begun before the square
    ends (pdf-stress's slanted-hbar-reportlab-pdf-7fb6, "field" and "effect"
    with ligatures), is a letter of its word, no marker: a text "\u25a0"."""
    it = d.it
    boxes = [g for g in it.glyph_symbols if g.shape == "square" and g.filled]
    words = SortedIndex([t for t in it.texts if t.text[:1].isalpha()] if boxes else [], key=lambda t: t.p0[0])
    for g in boxes:
        em = g.size / _BOX_LETTER_EM
        for t in words.between(g.cx - em, g.cx + em):
            if abs(t.size - em) > _BOX_LETTER_SAME * em or t.rgb != g.rgb:
                continue
            n = math.hypot(*up_of(t)) or 1.0
            ux, uy = up_of(t)[0] / n, up_of(t)[1] / n
            dx, dy = t.p0[0] - g.cx, t.p0[1] - g.cy
            along, up = (dx * uy - dy * ux) / em, (dx * ux + dy * uy) / em     # (from the square to the letters)
            if 0 <= along < _BOX_LETTER_EM / 2 and abs(up + _BOX_LETTER_AT[1]) <= _BOX_LETTER_SAME:
                back = along * em + _BOX_LETTER_AT[0] * em
                pen = (t.p0[0] - back * uy, t.p0[1] + back * ux)
                k = next(k for k, o in enumerate(it.texts) if o is t)
                it.texts.insert(k, t.replace(text="\u25a0", p0=pen, p1=t.p0, glyphs=[("\u25a0", pen, t.p0)]))
                it.glyph_symbols[:] = [o for o in it.glyph_symbols if o is not g]
                break


def _drop_hidden_glyphs(d: Drawing) -> None:
    d.it.texts = drop_hidden_glyphs(d.it.texts, d.covers, page=d.page, pictures=d.it.pictures)


def _drop_hidden_paths(d: Drawing) -> None:
    d.it.paths = drop_hidden_paths(d.it.paths)


def _drop_text_halos(d: Drawing) -> None:
    d.it.paths = drop_text_halos(d.it.paths, d.it.texts)


def _brush_lines(d: Drawing) -> None:
    d.it.paths = dust_lines(brush_lines(d.it.paths))


def _pen_lines(d: Drawing) -> None:
    d.it.paths = arrow_strokes(pen_lines(d.it.paths))


def _strip_discs(d: Drawing) -> None:
    d.it.paths = pixel_discs_as_paths(strip_discs_as_paths(d.it.paths))


def _break_marks(d: Drawing) -> None:
    d.page.text_facts.break_marks = find_break_marks(d.it.paths)


def _outlined_text(d: Drawing) -> None:
    d.outlined, d.text_parts = outlined_text(d.it.paths, d.blobs, d.covers, d.read_parts, d.it.texts, page=d.page)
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


def _half_markers(d: Drawing) -> None:
    d.it.paths = half_markers(d.it.paths, d.text_parts)


def _fill_stroke(d: Drawing) -> None:
    d.it.paths = fill_stroke_pairs(d.it.paths, d.text_parts)
    # (a plus's bars may have been taken for letters that read as nothing)
    before = d.it.paths
    d.it.paths = crossed_bars(before, d.read_parts)
    d.text_parts -= {(p.idx, 0) for p, q in zip(d.it.paths, before) if p is not q}


def _merge_words(d: Drawing) -> None:
    marks = scattered_marks(d.it.texts)
    set_texts, outlined = exponents_of_text([t for t in d.it.texts if id(t) not in marks], d.outlined)
    d.words = join_font_minus(join_name_rows(join_overlaid_names(merge_texts(set_texts))) +
                              merge_texts(outlined)) + [w for t in d.it.texts if id(t) in marks for w in merge_texts([t])]
    d.words = join_exponent_decimals(split_month_years(d.words))


_CUT_EDGE_PT = 1.0   # pdf-stress seed 20, dea158ee6072: a number ending within 1 pt of the page's right side (0.3)


def _cut_numbers(d: Drawing) -> None:
    """A number cut off by the page's right side after its decimal point
    ("2002." of "2002.5") is no value: its label no longer reads
    (ggplot2's last tick label, dea158ee6072)."""
    if d.page.media is None:
        return
    for t in d.words:
        if t.value is not None and not t.rotated and t.text.strip().endswith(".") and t.bbox[2] >= d.page.media[2] - _CUT_EDGE_PT:
            t.value = None


def _fractions(d: Drawing) -> None:
    if d.words:
        d.words = stacked_fractions(d.words, d.it.paths)


def _billions(d: Drawing) -> None:
    billions_not_bytes(d.words)


def _milli(d: Drawing) -> None:
    milli_labels(d.words)


def _comma_ranges(d: Drawing) -> None:
    comma_ranges(d.words)


def _vector_minus(d: Drawing) -> None:
    attach_vector_minus(d.words, d.it.paths)


def _on_paths(step: Callable[[list[Path]], list[Path]]) -> Callable[[Drawing], None]:
    """A step that rewrites the paths alone, as one of the drawing."""
    def run(d: Drawing) -> None:
        d.it.paths = step(d.it.paths)
    return run


def _dashed_dates(d: Drawing) -> None:
    d.words[:] = join_dashed_dates(d.words, d.it.paths)


NORMALISERS: list[Normaliser] = [
    Normaliser("drop_clipped_texts", _drop_clipped_texts,
               "text whose middle is outside its clipping box or form is not seen"),
    Normaliser("drop_huge_texts", _drop_huge_texts, "text larger than its page is no label"),
    Normaliser("drop_tiny_texts", _drop_tiny_texts, "text under 1 pt high is not seen"),
    Normaliser("drop_repeated_texts", _drop_repeated_texts,
               "text drawn again in the same place is one text"),
    Normaliser("boxed_letters", _boxed_letters,
               "the black box set for a letter a font does not have is a letter, no marker"),
    Normaliser("drop_hidden_glyphs", _drop_hidden_glyphs,
               "glyphs painted over by a later opaque box are not seen"),
    Normaliser("drop_hidden_paths", _drop_hidden_paths,
               "paths of a form drawn through several windows, outside the window they are drawn in"),
    Normaliser("drop_text_halos", _drop_text_halos,
               "paths only stroked over a text are its glyphs outlined again (a halo)"),
    Normaliser("brush_lines", _brush_lines,
               "a run of tiny stroked circles, each moved on evenly by under a third of its size, is one line through their middles"),
    Normaliser("pen_lines", _pen_lines,
               "filled outlines of a square pen dragged from point to point, each beginning where the last ended, are one line; the three slivers of an outlined arrow are strokes"),
    Normaliser("dotted_rules", _on_paths(dotted_rules),
               "a path of twenty small squares or more, evenly spaced on one line, is a dotted stroke"),
    Normaliser("point_strokes", _on_paths(point_strokes),
               "ten or more round-capped strokes of no length, 1.4 pt wide or more, are filled circles: a scatter plot's points"),
    Normaliser("hatched_bars", _on_paths(hatched_bars),
               "slivers of hatching drawn in outlined white bars are their fill, not marks"),
    Normaliser("shade_keys", _on_paths(shade_keys),
               "one colour at several opacities in a legend's keys: each shape has the shade it shows"),
    Normaliser("strip_discs", _strip_discs,
               "a fan of thin triangles, or rows of pixels, filling a disc is one filled circle"),
    Normaliser("break_marks", _break_marks,
               "axis-break wiggles, known before glyphs are read (they are none)"),
    Normaliser("bold_letters", _on_paths(bold_letters),
               "letters drawn as outlines, filled and then stroked in their colour, are their fills"),
    Normaliser("stroked_dots", _on_paths(stroked_dots),
               "a stroke under 1 pt between outlined digits, at their foot, is a decimal point"),
    Normaliser("outlined_text", _outlined_text,
               "filled glyph outlines read as text: numbers by shape, other words kept unread"),
    Normaliser("fill_stroke", _fill_stroke,
               "a shape filled, then stroked as a separate path of the same outline, is one path; two filled bars crossed in a plus are two strokes"),
    Normaliser("half_markers", _half_markers,
               "a marker drawn as two halves, one filled, the other open or in another colour, is one marker"),
    Normaliser("skylines", _on_paths(split_skylines),
               "a row of bars drawn as one outline from a common foot is a rectangle per bar"),
    Normaliser("words", _merge_words, "glyph runs merged into words and labels"),
    Normaliser("cut_numbers", _cut_numbers, "a number cut off by the page's side after its point is no value"),
    Normaliser("fractions", _fractions, "a number over another with a bar between is a fraction (1/2)"),
    Normaliser("billions", _billions, "'2.00B' among millions is billions, not bytes"),
    Normaliser("milli_labels", _milli, "'200m' among labels with bare SI prefixes is 0.2 (SPICE)"),
    Normaliser("comma_ranges", _comma_ranges, "'1,3', '4,6', '7,9' in a row are ranges, no numbers"),
    Normaliser("vector_minus", _vector_minus, "a drawn bar just before a number is its minus sign"),
    Normaliser("dashed_dates", _dashed_dates, "numbers joined by drawn dashes into a date (2019-05-13)"),
]


def normalise_page(it: Interpreter, page: Page, tracer: Tracer | None = None) -> Drawing:
    """Run NORMALISERS on the interpreter's record of a page.  Returns the
    Drawing (its words, text_parts and blobs for the analysis)."""
    d = Drawing(it, page)
    tracing = tracer is not None and tracer.active

    def held(_step: Normaliser) -> tuple[list[Path], list[Text], list[Text]] | None:
        # (the drawing before the step, for the tracer)
        return (list(d.it.paths), list(d.it.texts), list(d.words or ())) if tracing else None

    def traced(step: Normaliser, before: tuple[list[Path], list[Text], list[Text]] | None, _r: None) -> bool:
        if tracer is not None and before is not None:
            tracer.note_drawing(step, before, (d.it.paths, d.it.texts, d.words or ()))
        return False

    def checked(where: str, _held: object) -> None:
        check_step(where, paths=d.it.paths, texts=d.it.texts)
        check_step(where, texts=d.words or ())
    run_steps(NORMALISERS, lambda step: step.run(d), where="normaliser", before=held, after=traced, check=checked)
    return d
