"""The rows of a document, held page by page: each page's rows are written
to a spill file as the page ends (but the last page's, kept), so that a
long document no longer holds every point of every page until the CSV is
written (claude/refactor-2026-12-07.md section 3.7).  The CSV's columns
depend on all the rows - label appears if any row has one - so what the
pages use is gathered as they are added (ColumnUse), and the JSON
document (--json, --habits) is built at the end by reading the pages
back.  The CSV files are written page by page as each page ends
(cli._PageFiles), so for them no rows are kept, only their counts.

A document of one page never touches the file.  The spill is a temporary
file (deleted when closed), one pickle a page of Row.pack tuples: the
program reads back only what it wrote itself, in the same run.
"""

from __future__ import annotations

import pickle
import tempfile
from collections.abc import Iterable, Iterator
from typing import IO, TYPE_CHECKING

from .row_record import Row

if TYPE_CHECKING:
    _Spill = IO[bytes]
else:
    # (at run time any file object: on Windows TemporaryFile gives a
    # wrapper that is no io class, which typeguard would refuse)
    _Spill = object


class ColumnUse:
    """What a set of rows uses of the optional columns (cli._columns): the
    same tests the CSV writer made over every row, gathered page by page."""

    __slots__ = (
        "axis",
        "confidence",
        "count",
        "first_keys",
        "label",
        "low",
        "value",
        "valued",
        "x_coord_2",
        "x_group",
        "x_printed",
        "x_top",
        "x_top_group",
        "y_base",
        "y_right",
        "z",
    )

    def __init__(self) -> None:
        self.count = 0
        self.value = False                      # some row has a colour-bar value
        self.valued: set[tuple[int, int]] = set()  # (page, graph) of the rows with one
        self.z = self.y_base = self.x_group = self.label = self.axis = self.confidence = self.low = False
        self.x_coord_2 = self.x_printed = self.x_top = self.x_top_group = self.y_right = False
        self.first_keys: frozenset[str] = frozenset()  # the keys of the first row

    @classmethod
    def of(cls, rows: Iterable[Row]) -> ColumnUse:
        use = cls()
        use.add(rows)
        return use

    def add(self, rows: Iterable[Row]) -> None:
        for r in rows:
            if not self.count:
                self.first_keys = frozenset(r.keys())
            self.count += 1
            g = r.get
            if g("value", "") != "":
                self.value = True
                self.valued.add((r["page"], r["graph"]))
            if not self.z and g("z_coord", "") != "":
                self.z = True
            if not self.y_base and g("y_base", "") != "":
                self.y_base = True
            if not self.x_group and g("x_group"):
                self.x_group = True
            if not self.x_coord_2 and g("x_coord_2", "") != "":
                self.x_coord_2 = True
            if not self.x_printed and g("x_printed", "") != "":
                self.x_printed = True
            if not self.x_top and g("x_top", "") != "":
                self.x_top = True
            if not self.x_top_group and g("x_top_group"):
                self.x_top_group = True
            if not self.y_right and g("y_right", "") != "":
                self.y_right = True
            if not self.label and g("label"):
                self.label = True
            ax = g("axis")
            if not self.axis and ax:
                self.axis = True
            # (a series read on the right or top scale: its values in that
            # axis's column - cli._cell_writer)
            if ax == "right":
                self.y_right = True
            elif ax == "top":
                self.x_top = True
            if not self.confidence and g("confidence", "") != "":
                self.confidence = True
            if not self.low and (g("x_coord_low", "") != "" or g("y_coord_low", "") != ""):
                self.low = True


class RowStore:
    """A document's rows, page by page (see the module's docstring)."""

    __slots__ = ("_file", "_held", "_keep", "_spilled", "use")

    def __init__(self, keep: bool = True) -> None:
        """`keep` False: only what the rows use is gathered, the rows not
        kept (the CSV files are written page by page: cli._PageFiles)."""
        self.use = ColumnUse()
        self._keep = keep
        self._file: _Spill | None = None
        self._spilled: list[tuple[int, int]] = []  # (page, offset) of each page written to the file
        self._held: list[Row] = []             # the last page's rows

    def add(self, rows: list[Row], last: bool) -> None:
        """One page's rows; `last`: no page is read after it (its rows are
        kept, not written: a document of one page writes nothing).  Pages
        may come in any order (--jobs: as they end)."""
        if not rows:
            return
        self.use.add(rows)
        if not self._keep:
            return
        if last:
            self._held = rows
            return
        if self._file is None:
            self._file = tempfile.TemporaryFile(prefix="pdfgraph2csv-")  # noqa: SIM115 - kept across pages, closed by close()
        self._file.seek(0, 2)
        self._spilled.append((rows[0]["page"], self._file.tell()))
        pickle.dump([r.pack() for r in rows], self._file, protocol=pickle.HIGHEST_PROTOCOL)

    def pages(self) -> Iterator[list[Row]]:
        """Each page's rows, in page order (read back from the file one
        page at a time)."""
        f = self._file
        held = self._held[0]["page"] if self._held else None
        for pno, offset in sorted(self._spilled):
            if held is not None and held < pno:
                yield self._held
                held = None
            assert f is not None
            f.seek(offset)
            yield [Row.unpack(t) for t in pickle.load(f)]
        if held is not None:
            yield self._held

    def all(self) -> list[Row]:
        """Every row, in one list (the JSON document is built from them all)."""
        out: list[Row] = []
        for rows in self.pages():
            out += rows
        return out

    def close(self) -> None:
        if self._file is not None:
            self._file.close()
            self._file = None
