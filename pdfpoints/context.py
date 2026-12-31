"""Command-line settings that change how markers are read.  (Facts about
the page being analysed live in the page model: page.Page.)"""

from __future__ import annotations

from .model import CHECKING


class Settings:
    """Options that change how markers are read (set from the command line,
    then frozen: cli.main and a -j worker freeze them once set, so that a
    step that sets one by mistake fails at once instead of changing how
    the pages after it are read)."""
    glyph_centre = "marker"       # "marker" or "bbox", see producers.recorded.DINGBAT_ANCHOR
    max_words = 20                # --max-words: running text allowed in a graph
    value_name: str | None = None  # --value-name: series of a printed value column
    decimal_comma = False         # --decimal-comma: a comma is the decimal point, not a thousands separator
    log_axes: tuple[str, ...] = ()  # --log: "x", "y": axes read as log scales where their labels fit one
    added_axes: tuple[tuple[str, float, float], ...] = ()  # --add-axis: ("x", lower, upper): the scale of plots drawn without that axis
    json = False                  # --json: rows carry the extra fields of the JSON output (output/jsonout.py)
    guess_weights = False         # --guess-weights: the program guess takes the configuration's proposed weights
    _frozen = False

    def __setattr__(self, name: str, value: object) -> None:
        if self._frozen:
            raise AttributeError(f"SETTINGS.{name} set after the settings were frozen (context.Settings)")
        object.__setattr__(self, name, value)

    def freeze(self) -> None:
        """No setting may change from now on."""
        object.__setattr__(self, "_frozen", True)

    def thaw(self) -> None:
        """The settings may be set again (a new run in the same process:
        cli.main)."""
        object.__setattr__(self, "_frozen", False)


SETTINGS = Settings()


class PageProducer:
    """What the producer profiles say of the page being read
    (producers.page_producers), for steps deep in the reading that see no
    graph: set for one page as it is drawn (`start`), back to the defaults
    as it ends (`end`: pipeline.extract_page).  Both stay 0 unless every
    producer of the page's drawing is known.  With PDFPOINTS_CHECK_MODEL,
    reading them with no page being read is an error (a step run after the
    page ended would see the defaults, not the page's values)."""

    __slots__ = ("_colour", "_page", "_tol")

    def __init__(self) -> None:
        self._page: int | None = None
        self._tol = 0.0
        self._colour = 0.0

    def start(self, pno: int, tolerance_pt: float, colour_tolerance: float) -> None:
        """The page `pno` is being read, its producers' tolerances these."""
        self._page, self._tol, self._colour = pno, tolerance_pt, colour_tolerance

    def end(self) -> None:
        """The page has ended: the defaults again."""
        self._page, self._tol, self._colour = None, 0.0, 0.0

    @property
    def tolerance_pt(self) -> float:
        """Positions within this (page points) are one place."""
        if CHECKING and self._page is None:
            raise RuntimeError("PRODUCER read with no page being read (context.PageProducer)")
        return self._tol

    @property
    def colour_tolerance(self) -> float:
        """Colours within this (each channel, 0..1) are one colour."""
        if CHECKING and self._page is None:
            raise RuntimeError("PRODUCER read with no page being read (context.PageProducer)")
        return self._colour


PRODUCER = PageProducer()
