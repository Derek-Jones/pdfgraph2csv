"""Reading a page's text: the normalisation stage, then the words that may
be labels.
"""

from __future__ import annotations

import sys

from ..charts.early_legends import legend_words
from ..model import Blob, PartKey, Text
from ..normalise.copies import collapse_copies, drawn_once, keys_drawn_once
from ..normalise.stage import normalise_page
from ..normalise.words import (
    capital_runs,
    join_slanted_lines,
    join_subscripts,
    scattered_marks,
    split_even_names,
    split_numbers,
    split_wide_gaps,
)
from ..page import Page
from ..parse import RANGES_RE
from ..read.interpreter import Interpreter
from ..rules import Tracer
from ..text.items import outline_specks

_NOMINAL_MAX_CHARS = 40  # category label candidates are at most 40 characters
_LEVEL_MAX_CHARS = 48    # level ones 48 (pdf-stress bundle of 2026-12-17, seed 14, 9a8250f2c416: hbar names "Configuration Ant with a rather long name", 41; joined_labels still from 40)
_TURNED_MAX_CHARS = 80   # turned or slanted ones 80: no running text is set so (pdf-stress bundle of 2026-12-16, seed 11, 60cecee87129: "Configuration Ant with a rather long name", 41, at 45 degrees)


def _label_length(s: str, turned: bool) -> bool:
    """Is text `s` short enough for a category label: 40 characters, 80
    turned or slanted, and 48 level when it reads as a name - capitalised,
    not ending a sentence or a clause (pdf-stress bundle of 2026-12-17,
    seed 14, 9a8250f2c416's hbar names of 41; not the lines of body text
    beside Statistical_Test_Coverage_for_Linux's page 5 figure)."""
    if len(s) <= _NOMINAL_MAX_CHARS or turned and len(s) <= _TURNED_MAX_CHARS:
        return True
    return not turned and len(s) <= _LEVEL_MAX_CHARS and s[:1].isupper() and s[-1:] not in ".,;:)"


def read_page_text(it: Interpreter, *, page: Page, tracer: Tracer | None = None) -> tuple[list[Text], set[PartKey], list[Blob]]:
    """All text of the page, as the analysis needs it: the normalisation
    stage (normalise/stage.py) run on the drawing - text as it is seen, discs
    of strips, break marks, outlined text read by shape, words, minus signs
    - and the page's category-label candidates.  Returns (texts, outline
    parts that are text, unreadable outlined words).  The outline parts are
    returned so that the letters 'o' and full stops of outlined text are
    not taken for markers; the unreadable words still serve as category and
    legend labels (numbered #1, #2, ...)."""
    it.paths = keys_drawn_once(drawn_once(it.paths))
    d = normalise_page(it, page, tracer)
    # (paths drawn again exactly alike kept once, the drawing steps of the
    # copies kept: normalise.copies - ThomasBockPhD-073's 306 743 strokes,
    # 2 865 unlike; the symbol stage copies the markers found in them)
    it.paths, page.copies = collapse_copies(it.paths)
    if page.debug and page.copies:
        print(f"[debug] page {page.number}: {sum(len(v) for v in page.copies.values()) - len(page.copies)} exact "
              f"copies of {len(page.copies)} paths kept once, {len(it.paths)} paths", file=sys.stderr)
    texts = d.words
    # short texts and unreadable words: the candidates for category labels
    # (several numbers set as one string, "12.8 25.6", one label each)
    # (subscripts joined to their words: "N2", "DT3")
    labels, page.text_facts.subscripts = join_subscripts(texts)
    labels = join_slanted_lines(labels)
    # (labels run together with a wide gap, one label each)
    # (no specks of outlines read as "1": text.items.outline_specks)
    specks = outline_specks(labels)
    # (nor the points of a scatter set as text)
    specks |= scattered_marks(labels)
    tf = page.text_facts
    # (ranges set as one long string: pdf-stress seed 26's 3adb8b86ebea)
    tf.nominal_texts = [u for t in labels if t.text.strip()
                        and (_label_length(t.text.strip(), bool(t.rotated)) or RANGES_RE.fullmatch(t.text.strip()))
                        and id(t) not in specks
                        for v in split_wide_gaps(t) for w in split_numbers(v) for u in split_even_names(w)]
    tf.nominal_blobs = list(d.blobs)
    tf.outlined_parts = d.text_parts
    # (nor the names of the page's legends, found first: charts.early_legends)
    tf.legend_words = legend_words(it.paths, it.glyph_symbols, texts, d.text_parts, page=page)
    if tf.legend_words:
        tf.nominal_texts = [t for t in tf.nominal_texts if (t.text, t.bbox) not in tf.legend_words]
    tf.nominal_labels = [*tf.nominal_texts, *tf.nominal_blobs]
    # (and names run together with no space, each capitalised:
    # "AntBeeCatDog..." - normalise.words.capital_runs)
    tf.joined_labels = [t for t in labels if len(t.text.strip()) > _NOMINAL_MAX_CHARS and
                        not t.rotated and (" " in t.text.strip() or capital_runs(t))]
    return texts, d.text_parts, d.blobs
