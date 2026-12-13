"""One output row (Row): a reported point's page, graph, symbol, series and
values, as the CSV and JSON writers read it, and a symbol's reported size.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from ..model import Symbol


def symbol_size(s: Symbol) -> float:
    """--sizesymbol: the size of a point's marker in PDF points (1/72 inch):
    the diameter of a circle, the average edge length of a box (the mean of
    its bounding box's width and height, which other shapes use too).
    Shapes recorded without their box (crossing strokes, glyph markers,
    bars, line vertices) give their 'size': the larger side, a bar's
    width, 0."""
    w, h = s.get("w"), s.get("h")
    if w is None or h is None:
        return s["size"]
    return (w + h) / 2


# columns a row leaves out when empty (the CSV writes "" for a missing
# one): most rows have none of them
OPTIONAL_COLUMNS = frozenset((
    "z_coord", "x_coord_2", "x_printed", "x_top", "x_top_group", "y_right", "label", "confidence", "x_group", "value", "axis", "y_base",
    "x_coord_low", "x_coord_high", "y_coord_low", "y_coord_high",
    "x_low", "x_high", "y_low", "y_high"))


class Row:
    """One output row, read and written like a dict.  The columns every row
    has are slots, the others (empty optional columns left out) in a small
    dict made only when needed: a dict of 27 keys took 800 bytes a row, a
    row of slots 170 (Eljabri-PhD-155: 78 000 vertices of R curves, 62 MB
    of rows).  x_base is a slot too, though optional: every bar of a chart
    of horizontal bars has one, and a dict for it alone took 200 bytes a
    row (discrate-041-43: 720 000 bars).

    x and y are each kept as two typed fields, a number (`x_num`) or a
    category's name (`x_cat`), one of them set; row["x_coord"] reads and
    writes whichever it is, as the CSV writer and the chart steps do."""

    FIELDS = ("page", "graph", "symbol", "x_num", "x_cat", "y_num", "y_cat", "x_digits", "y_digits",
              "color", "color_hex", "series", "rotation", "symbol_size", "legend_key",
              "pdf_x", "pdf_y", "x_base")
    __slots__ = FIELDS + ("_extra",)
    _SLOT = frozenset(FIELDS)
    # the dict keys and their places among the keys (keys(): x_coord where x_num is)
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
    x_base: float | str

    def __init__(self, values: Mapping[str, Any] | Row | Iterable[tuple[str, Any]] = ()) -> None:
        self._extra: dict[str, Any] | None = None
        self.update(values)

    @classmethod
    def new(cls, page: int, graph: int, symbol: str,
            x_num: float | None, x_cat: str | None, y_num: float | None, y_cat: str | None,
            x_digits: int, y_digits: int, color: str, color_hex: str, series: str,
            rotation: float, symbol_size: float, legend_key: int, pdf_x: float, pdf_y: float,
            extra: dict[str, Any] | None) -> Row:
        """A row made straight from its typed fields (make_rows: a dict per
        row read back through update() took a fifth of the time of S1383762124002030's
        472 000 rows).  x and y each come as a number or a category's name,
        never merged.  `extra`: the optional columns that are not empty, in
        the order they are written."""
        r = cls.__new__(cls)
        r._extra = extra or None
        r.page, r.graph, r.symbol = page, graph, symbol
        r.x_num, r.x_cat, r.y_num, r.y_cat = x_num, x_cat, y_num, y_cat
        r.x_digits, r.y_digits = x_digits, y_digits
        r.color, r.color_hex, r.series = color, color_hex, series
        r.rotation, r.symbol_size, r.legend_key = rotation, symbol_size, legend_key
        r.pdf_x, r.pdf_y = pdf_x, pdf_y
        return r

    def pack(self) -> tuple[Any, ...]:
        """The row as a tuple of plain values, for the page spill
        (output/spill.py): its fields, whether x_base is set and its value,
        and the optional columns.  Row.unpack makes the same row again."""
        try:
            core = (self.page, self.graph, self.symbol, self.x_num, self.x_cat, self.y_num, self.y_cat,
                    self.x_digits, self.y_digits, self.color, self.color_hex, self.series, self.rotation,
                    self.symbol_size, self.legend_key, self.pdf_x, self.pdf_y)
        except AttributeError:
            # (a row made field by field, some fields never set: radial rows)
            return (None, {f: getattr(self, f) for f in Row.FIELDS if hasattr(self, f)}, self._extra)
        try:
            return (core, True, self.x_base, self._extra)
        except AttributeError:
            return (core, False, None, self._extra)

    @classmethod
    def unpack(cls, t: tuple[Any, ...]) -> Row:
        """The row Row.pack gave `t` for."""
        r = cls.__new__(cls)
        core = t[0]
        if core is None:
            for k, v in t[1].items():
                setattr(r, k, v)
            r._extra = t[2]
            return r
        (r.page, r.graph, r.symbol, r.x_num, r.x_cat, r.y_num, r.y_cat, r.x_digits, r.y_digits, r.color,
         r.color_hex, r.series, r.rotation, r.symbol_size, r.legend_key, r.pdf_x, r.pdf_y) = core
        if t[1]:
            r.x_base = t[2]
        r._extra = t[3]
        return r

    def x_value(self) -> float | None:
        """x as a number, or None when it is a category."""
        return getattr(self, "x_num", None)

    def x_category(self) -> str | None:
        """x as a category's name, or None when it is a number."""
        return getattr(self, "x_cat", None)

    def _coord(self, axis: str) -> float | str:
        """row["x_coord"] / row["y_coord"]: the number or the name."""
        cat = getattr(self, axis + "_cat", None)
        if cat is not None:
            c: str = cat
            return c
        num: float | None = getattr(self, axis + "_num", None)
        if num is None:
            raise KeyError(axis + "_coord")
        return num

    def _set_coord(self, axis: str, v: float | str) -> None:
        if isinstance(v, str):
            setattr(self, axis + "_cat", v)
            setattr(self, axis + "_num", None)
        else:
            setattr(self, axis + "_num", v)
            setattr(self, axis + "_cat", None)

    def __getitem__(self, k: str) -> Any:
        if k in Row._SLOT:
            try:
                return getattr(self, k)
            except AttributeError:
                raise KeyError(k) from None
        if k == "x_coord" or k == "y_coord":
            try:
                return self._coord(k[0])
            except (KeyError, AttributeError):
                raise KeyError(k) from None
        if self._extra is None or k not in self._extra:
            raise KeyError(k)
        return self._extra[k]

    def __setitem__(self, k: str, v: Any) -> None:
        if k in Row._SLOT:
            setattr(self, k, v)
        elif k == "x_coord" or k == "y_coord":
            self._set_coord(k[0], v)
        elif k in OPTIONAL_COLUMNS and isinstance(v, str) and v == "":
            if self._extra:
                self._extra.pop(k, None)
        else:
            if self._extra is None:
                self._extra = {}
            self._extra[k] = v

    def __contains__(self, k: str) -> bool:
        try:
            self[k]
        except KeyError:
            return False
        return True

    def get(self, k: str, default: Any = None) -> Any:
        # (slots first, without the exception of a missing key: millions of
        # cells read - RAPL_in_Action_Experiences-023's 164 000 rows)
        if k in Row._SLOT:
            return getattr(self, k, default)
        if k == "x_coord" or k == "y_coord":
            cat = getattr(self, k[0] + "_cat", None)
            if cat is not None:
                return cat
            num = getattr(self, k[0] + "_num", None)
            return default if num is None else num
        ex = self._extra
        return ex.get(k, default) if ex else default

    def update(self, values: Mapping[str, Any] | Row | Iterable[tuple[str, Any]]) -> None:
        slot = Row._SLOT
        pairs: Iterable[tuple[str, Any]] = values.items() if isinstance(values, (Mapping, Row)) else values
        for k, v in pairs:
            if k in slot:
                setattr(self, k, v)
            elif k == "x_coord":          # (as _set_coord, inline: every row has them)
                if isinstance(v, str):
                    self.x_cat, self.x_num = v, None
                else:
                    self.x_num, self.x_cat = v, None
            elif k == "y_coord":
                if isinstance(v, str):
                    self.y_cat, self.y_num = v, None
                else:
                    self.y_num, self.y_cat = v, None
            else:
                self[k] = v

    def keys(self) -> list[str]:
        return [k for k in Row._KEYS if k in self] + list(self._extra or ())

    def items(self) -> list[tuple[str, Any]]:
        return [(k, self[k]) for k in self.keys()]

    def __repr__(self) -> str:
        return f"Row({dict(self.items())!r})"
