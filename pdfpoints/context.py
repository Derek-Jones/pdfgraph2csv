"""Command-line settings that change how markers are read.  (Facts about
the page being analysed live in the page model: page.Page.)"""

from __future__ import annotations


class Settings:
    """Options that change how markers are read (set from the command line)."""
    glyph_centre = "marker"       # "marker" or "bbox", see producers.recorded.DINGBAT_ANCHOR
    max_words = 20                # --max-words: running text allowed in a graph
    value_name: str | None = None  # --value-name: series of a printed value column
    decimal_comma = False         # --decimal-comma: a comma is the decimal point, not a thousands separator
    json = False                  # --json: rows carry the extra fields of the JSON output (output/jsonout.py)
    guess_weights = False         # --guess-weights: the program guess takes the configuration's proposed weights


SETTINGS = Settings()


class PageProducer:
    """What the producer profiles say of the page being read
    (producers.page_producers), for steps deep in the reading that see no
    graph: set as each page is drawn, back to these defaults as it ends
    (pipeline.extract_page).  Both stay 0 unless every producer of the
    page's drawing is known."""
    tolerance_pt = 0.0            # positions within this (page points) are one place
    colour_tolerance = 0.0        # colours within this (each channel, 0..1) are one colour

    def reset(self) -> None:
        self.tolerance_pt = 0.0
        self.colour_tolerance = 0.0


PRODUCER = PageProducer()
