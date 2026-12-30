"""One output row (Row): a reported point's page, graph, symbol, series and
values, as the CSV and JSON writers read it, and a symbol's reported size.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ..model import RowValues, Symbol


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


# columns a row leaves out when empty (the CSV writes "" for a missing
# one): most rows have none of them
OPTIONAL_COLUMNS = frozenset((
    "part_1", "part_2",
    "z_coord", "y_floor", "x_coord_2", "x_printed", "x_top", "x_top_group", "y_right", "label", "confidence", "x_group", "value", "axis", "y_base",
    "x_coord_low", "x_coord_high", "y_coord_low", "y_coord_high",
    "x_low", "x_high", "y_low", "y_high"))


_DIGITS = 6             # the significant digits written when none are worked out
_MISSING = object()
_NONE: Mapping[str, Any] = {}


class Row:
    """One output row.  The columns every row has are typed attributes
    (slots); the others, empty ones left out, are in a small dict made
    only when needed: a dict of 27 keys took 800 bytes a row, a row of
    slots 170 (Eljabri-PhD-155: 78 000 vertices of R curves, 62 MB of
    rows).  `has` says whether a row has an optional column; row[column]
    and get read any column by its name, for the writers, whose columns
    are known only when they run.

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
    json: dict[str, Any] | None    # what only --json writes of the point (output.jsonout.point_extras)

    def __init__(self, page: int, graph: int, symbol: str,
                 x_num: float | None, x_cat: str | None, y_num: float | None, y_cat: str | None,
                 x_digits: int, y_digits: int, color: str, color_hex: str, series: str,
                 rotation: float, symbol_size: float, legend_key: int, pdf_x: float, pdf_y: float,
                 x_base: float | None = None, json: dict[str, Any] | None = None,
                 extra: dict[str, Any] | None = None) -> None:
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
    def optional(self) -> Mapping[str, Any]:
        """The optional columns the row has."""
        return self._extra or _NONE

    @property
    def side(self) -> str:
        """Which scale the point is read on, in a graph with one on each
        side ("left", "right", "bottom", "top"), else ""."""
        ex = self._extra
        return ex.get("axis", "") if ex is not None else ""

    def has(self, column: str) -> bool:
        """Has the row this optional column, not empty?"""
        ex = self._extra
        return ex is not None and ex.get(column, "") != ""

    def __getitem__(self, k: str) -> Any:
        v = self.get(k, _MISSING)
        if v is _MISSING:
            raise KeyError(k)
        return v

    def __setitem__(self, k: str, v: Any) -> None:
        if k == "x_coord":
            self.x_num, self.x_cat = (None, v) if isinstance(v, str) else (v, None)
        elif k == "y_coord":
            self.y_num, self.y_cat = (None, v) if isinstance(v, str) else (v, None)
        elif k in Row._SLOT:
            setattr(self, k, v)
        elif k in OPTIONAL_COLUMNS and isinstance(v, str) and v == "":
            if self._extra:
                self._extra.pop(k, None)
        else:
            if self._extra is None:
                self._extra = {}
            self._extra[k] = v

    def get(self, k: str, default: Any = None) -> Any:
        """A column's value by its name, or `default` when the row has none."""
        if k == "x_coord":
            v = self.x_num if self.x_cat is None else self.x_cat
        elif k == "y_coord":
            v = self.y_num if self.y_cat is None else self.y_cat
        elif k in Row._SLOT:
            v = getattr(self, k)
        else:
            ex = self._extra
            return ex.get(k, default) if ex else default
        return default if v is None else v

    def update(self, values: Mapping[str, Any]) -> None:
        for k, v in values.items():
            self[k] = v

    def keys(self) -> list[str]:
        return [k for k in Row._KEYS if self.get(k) is not None] + list(self._extra or ())

    def __repr__(self) -> str:
        return f"Row({ {k: self[k] for k in self.keys()}!r})"
