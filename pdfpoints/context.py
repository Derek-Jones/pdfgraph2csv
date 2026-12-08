"""Command-line settings that change how markers are read.  (Facts about
the page being analysed live in the page model: page.Page.)"""


class Settings:
    """Options that change how markers are read (set from the command line)."""
    glyph_centre = "marker"       # "marker" or "bbox", see DINGBAT_ANCHOR
    max_words = 20                # --max-words: running text allowed in a graph
    value_name: str | None = None  # --value-name: series of a printed value column
    decimal_comma = False         # --decimal-comma: a comma is the decimal point, not a thousands separator
    json = False                  # --json: rows carry the extra fields of the JSON output (output/jsonout.py)


SETTINGS = Settings()
