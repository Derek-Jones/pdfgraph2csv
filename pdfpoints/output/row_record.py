"""One output row (Row): a reported point's page, graph, symbol, series and
values, as the CSV and JSON writers read it, and a symbol's reported size.
"""

from __future__ import annotations

from typing import Any, TypedDict

from ..model import Box, RowValues, Symbol


def symbol_size(s: Symbol) -> float:
    """--sizesymbol: the size of a point's marker in PDF points (1/72 inch):
    the diameter of a circle, the average edge length of a box (the mean of
    its bounding box's width and height, which other shapes use too).
    Shapes recorded without their box (crossing strokes, glyph markers,
    bars, line vertices) give their 'size': the larger side, a bar's
    width, 0."""
    w, h = s.w, s.h
    if w is None or h is None:
        return s.size
    return (w + h) / 2


class RowExtras(TypedDict, total=False):
    """The columns a row has only when they are not empty: most rows have
    none of them.  A column that holds a number or words has a key for
    each, the words' after WORDS."""
    axis: str               # the scale it is read on, of two
    label: str
    direction: str          # which way a triangle points (written with --redraw)
    line_style: str         # a line's: "solid", "dash" ... (marks.line_styles), in graphs where some are not solid
    confidence: float
    x_group: str
    part_1: str
    part_2: str
    value: float            # what a tile's colour stands for
    value_words: str        # (or a range, or four numbers)
    x_exp: bool             # its axis labelled in exponent form
    y_exp: bool
    y_base: float
    y_floor: float
    y_right: float
    y_right_words: str      # a side strip's name (after the number, when both)
    y_right_digits: int
    x_top: float
    x_top_words: str        # a top strip's name, or one over a group of columns
    x_top_digits: int
    x_top_group: str
    x_coord_2: float
    x_coord_2_words: str    # a number as it is printed
    x_coord_2_digits: int
    x_printed: str
    x_coord_low: float
    x_coord_high: float
    y_coord_low: float
    y_coord_high: float
    x_low: float
    x_high: float
    y_low: float
    y_high: float
    z_coord: float
    z_digits: int


class PointExtras(TypedDict, total=False):
    """What only --json writes of a point (row_values.point_extras)."""
    d: float                # its distance outside the plot
    res: float | None       # the step its drawing's coordinates are written to
    idx: int                # its drawing step
    made_by: str
    filled: bool
    x_unc: float | None
    y_unc: float | None
    width: float            # a bar's or tile's size, in the axes' units
    height: float
    fill_hex: str
    outline_hex: str
    hatched: int
    picture: int
    x_text: str
    rank: int
    clipped: int
    dash: str               # a line's dashes and gaps, points: "3.7 1.6"
    line_width: float
    label_x: float          # the middle of its label's text on the page
    label_y: float
    direction: str          # which way a triangle points
    panel: tuple[float, ...]    # its plot (panel_key): which record of a lattice it is written in


def panel_key(rect: Box) -> tuple[float, ...]:
    """A plot by its box, to 0.01 pt: a point's panel in a lattice."""
    return tuple(round(v, 2) for v in rect)


WORDS = "_words"
_DIGITS = 6             # the significant digits written when none are worked out
_NONE: RowExtras = {}


class Row:
    """One output row.  The columns every row has are typed attributes
    (slots); the others, empty ones left out, are in a small dict made
    only when needed: a dict of 27 keys took 800 bytes a row, a row of
    slots 170 (Eljabri-PhD-155: 78 000 vertices of R curves, 62 MB of
    rows).  `optional` reads them and `more` writes them, each with its
    type; `has`, row[column] and get read any column by its name, for the
    writers, whose columns are known only when they run.

    x and y are each kept as two typed fields, a number (`x_num`) or a
    category's name (`x_cat`), one of them set; row["x_coord"] is
    whichever it is."""

    FIELDS = ("page", "graph", "symbol", "x_num", "x_cat", "y_num", "y_cat", "x_digits", "y_digits",
              "color", "color_hex", "series", "rotation", "symbol_size", "legend_key",
              "pdf_x", "pdf_y", "x_base", "json")
    __slots__ = FIELDS + ("_extra",)
    _SLOT = frozenset(FIELDS)
    # the columns the attributes stand for (keys(): x_coord where x_num is)
    _KEYS = ("page", "graph", "symbol", "x_coord", "y_coord", "x_digits", "y_digits",
             "color", "color_hex", "series", "rotation", "symbol_size", "legend_key",
             "pdf_x", "pdf_y", "x_base")

    page: int
    graph: int
    symbol: str
    x_num: float | None        # x as a number (NaN: no reading), or None for a category
    x_cat: str | None          # x as a category's name, or None for a number
    y_num: float | None
    y_cat: str | None
    x_digits: int
    y_digits: int
    color: str
    color_hex: str
    series: str
    rotation: float
    symbol_size: float
    legend_key: int
    pdf_x: float
    pdf_y: float
    x_base: float | None       # the near end of a floating bar's x range
    json: PointExtras | None

    def __init__(self, page: int, graph: int, symbol: str,
                 x_num: float | None, x_cat: str | None, y_num: float | None, y_cat: str | None,
                 x_digits: int, y_digits: int, color: str, color_hex: str, series: str,
                 rotation: float, symbol_size: float, legend_key: int, pdf_x: float, pdf_y: float,
                 x_base: float | None = None, json: PointExtras | None = None,
                 extra: RowExtras | None = None) -> None:
        """x and y each come as a number or a category's name, never merged.
        `extra`: the optional columns that are not empty, in the order they
        are written."""
        self._extra = extra or None
        self.page, self.graph, self.symbol = page, graph, symbol
        self.x_num, self.x_cat, self.y_num, self.y_cat = x_num, x_cat, y_num, y_cat
        self.x_digits, self.y_digits = x_digits, y_digits
        self.color, self.color_hex, self.series = color, color_hex, series
        self.rotation, self.symbol_size, self.legend_key = rotation, symbol_size, legend_key
        self.pdf_x, self.pdf_y = pdf_x, pdf_y
        self.x_base, self.json = x_base, json

    @classmethod
    def of(cls, v: RowValues) -> Row:
        """The row of a step that gives its values by name (graphs.radial_rows)."""
        return cls(v["page"], v["graph"], v["symbol"], v.get("x_num"), v.get("x_cat"), v.get("y_num"), None,
                   v.get("x_digits", _DIGITS), v.get("y_digits", _DIGITS), v["color"], v["color_hex"], v["series"],
                   v["rotation"], v["symbol_size"], v["legend_key"], v["pdf_x"], v["pdf_y"],
                   extra={"z_coord": v["z_coord"], "z_digits": v["z_digits"]} if "z_coord" in v else None)

    def pack(self) -> tuple[Any, ...]:
        """The row as a tuple of plain values, for the page spill
        (output/spill.py); Row(*values) makes the same row again."""
        return (self.page, self.graph, self.symbol, self.x_num, self.x_cat, self.y_num, self.y_cat,
                self.x_digits, self.y_digits, self.color, self.color_hex, self.series, self.rotation,
                self.symbol_size, self.legend_key, self.pdf_x, self.pdf_y, self.x_base, self.json, self._extra)

    @property
    def optional(self) -> RowExtras:
        """The optional columns the row has (to read)."""
        return self._extra or _NONE

    @property
    def more(self) -> RowExtras:
        """The optional columns, to give the row one."""
        if self._extra is None:
            self._extra = {}
        return self._extra

    @property
    def side(self) -> str:
        """Which scale the point is read on, in a graph with one on each
        side ("left", "right", "bottom", "top"), else ""."""
        return self.optional.get("axis", "")

    def has(self, column: str) -> bool:
        """Has the row this optional column?"""
        ex = self._extra
        return ex is not None and (column in ex or column + WORDS in ex)

    def __getitem__(self, k: str) -> Any:
        v = self.get(k)
        if v is None:
            raise KeyError(k)
        return v

    def get(self, k: str, default: Any = None) -> Any:
        """A column's value by its name, or `default` when the row has none."""
        v: object
        if k == "x_coord":
            v = self.x_num if self.x_cat is None else self.x_cat
        elif k == "y_coord":
            v = self.y_num if self.y_cat is None else self.y_cat
        elif k in Row._SLOT:
            v = getattr(self, k)
        elif (ex := self._extra) is None:
            return default
        else:
            v = ex.get(k + WORDS, ex.get(k))
        return default if v is None else v

    def keys(self) -> list[str]:
        return [k for k in Row._KEYS if self.get(k) is not None] + list(self._extra or ())

    def __repr__(self) -> str:
        return f"Row({ {k: self[k] for k in self.keys()}!r})"
