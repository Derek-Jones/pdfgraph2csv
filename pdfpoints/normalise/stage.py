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
from typing import TYPE_CHECKING, Any, Callable

from ..model import Blob, PartKey, Path, Text, check_step
from ..rules import PlugPoint, run_steps
from ..scales import find_break_marks
from .discs import pixel_discs_as_paths, strip_discs_as_paths
from .drawn_numbers import attach_vector_minus, join_dashed_dates, stacked_fractions
from .fill_stroke import fill_stroke_pairs
from .occlusion import (
    cover_rects,
    drop_clipped_texts,
    drop_hidden_glyphs,
    drop_hidden_paths,
    drop_repeated_texts,
    drop_text_halos,
)
from .outlined_text import outlined_text
from .words import billions_not_bytes, merge_texts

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

    __slots__ = ("name", "run", "tool", "why")

    def __init__(self, name: str, run: Callable[..., Any], why: str | None) -> None:
        self.name = name
        self.run = run
        self.why = why
        self.tool = ""      # the program whose habit it is (rules.plug), or "" for every program

    def __repr__(self) -> str:
        return f"Normaliser({self.name!r})"


def _drop_clipped_texts(d: Drawing) -> None:
    d.it.texts = drop_clipped_texts(d.it.texts)


_TINY_TEXT_PT = 1.0  # text under 1 pt high, advancing under 1 pt a glyph, is not seen (3030207.3030221-007: 0.35 pt cell values; zheng-phd-143)


def _drop_tiny_texts(d: Drawing) -> None:
    """Text under 1 pt high whose glyphs advance under 1 pt each is not
    seen: 3030207.3030221-007's Excel tables keep each cell's level (-1,
    0, 1, 2) in 0.35 pt text along the table's foot, read as the size
    names.  (A size under 1 pt alone is no sign: zheng-phd-143's labels,
    in a form scaled more across than up, have a size of 0.7 and run 2.6
    pt a letter.)"""
    def tiny(t: Text) -> bool:
        s = str(t.get("text", "")).strip()
        if not s or (t.get("size") or 0.0) >= _TINY_TEXT_PT:
            return False
        return math.dist(t["p0"], t["p1"]) < _TINY_TEXT_PT * len(s)
    d.it.texts = [t for t in d.it.texts if not tiny(t)]


def _drop_repeated_texts(d: Drawing) -> None:
    d.it.texts = drop_repeated_texts(d.it.texts)


def _drop_hidden_glyphs(d: Drawing) -> None:
    d.it.texts = drop_hidden_glyphs(d.it.texts, d.covers, page=d.page, pictures=d.it.pictures)


def _drop_hidden_paths(d: Drawing) -> None:
    d.it.paths = drop_hidden_paths(d.it.paths)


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


def _fill_stroke(d: Drawing) -> None:
    d.it.paths = fill_stroke_pairs(d.it.paths, d.text_parts)


def _merge_words(d: Drawing) -> None:
    d.words = merge_texts(d.it.texts) + merge_texts(d.outlined)


def _fractions(d: Drawing) -> None:
    if d.words:
        d.words = stacked_fractions(d.words, d.it.paths)


def _billions(d: Drawing) -> None:
    billions_not_bytes(d.words)


def _vector_minus(d: Drawing) -> None:
    attach_vector_minus(d.words, d.it.paths)


def _dashed_dates(d: Drawing) -> None:
    d.words[:] = join_dashed_dates(d.words, d.it.paths)


NORMALISERS: PlugPoint[Normaliser] = PlugPoint("NORMALISERS", [
    Normaliser("drop_clipped_texts", _drop_clipped_texts,
               "text whose middle is outside its clipping box or form is not seen"),
    Normaliser("drop_tiny_texts", _drop_tiny_texts, "text under 1 pt high is not seen"),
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
])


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
