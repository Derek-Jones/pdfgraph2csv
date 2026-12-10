"""Reading a page's text: the normalisation stage, then the words that may
be labels.
"""

from __future__ import annotations

from ..model import Blob, PartKey, Text, text_of
from ..page import Page
from ..read.interpreter import Interpreter
from ..rules import Tracer
from ..text.items import join_subscripts, split_numbers
from ..text.normalise import normalise_page

_NOMINAL_MAX_CHARS = 40  # category label candidates are at most 40 characters


def read_page_text(it: Interpreter, *, page: Page, tracer: Tracer | None = None) -> tuple[list[Text], set[PartKey], list[Blob]]:
    """All text of the page, as the analysis needs it: the normalisation
    stage (normalise.py) run on the drawing - text as it is seen, discs
    of strips, break marks, outlined text read by shape, words, minus signs
    - and the page's category-label candidates.  Returns (texts, outline
    parts that are text, unreadable outlined words).  The outline parts are
    returned so that the letters 'o' and full stops of outlined text are
    not taken for markers; the unreadable words still serve as category and
    legend labels (numbered #1, #2, ...)."""
    d = normalise_page(it, page, tracer)
    texts = d.words
    # short texts and unreadable words: the candidates for category labels
    # (several numbers set as one string, "12.8 25.6", one label each)
    # (subscripts joined to their words: "N2", "DT3")
    labels, page.text_facts.subscripts = join_subscripts(texts)
    page.text_facts.nominal_labels = [u for t in labels if text_of(t).strip()
                           and len(text_of(t).strip()) <= _NOMINAL_MAX_CHARS for u in split_numbers(t)] + d.blobs
    return texts, d.text_parts, d.blobs
