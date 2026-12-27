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
from collections.abc import Iterator, Sequence
from typing import IO, TYPE_CHECKING

from .row_record import Row

if TYPE_CHECKING:
    _Spill = IO[bytes]
else:
    # (at run time any file object: on Windows TemporaryFile gives a
    # wrapper that is no io class, which typeguard would refuse)
    _Spill = object


class ColumnUse:
    """What a set of rows uses of the optional columns (cli._columns),
    gathered page by page."""

    __slots__ = ("columns", "count", "first_keys", "valued")

    def __init__(self) -> None:
        self.count = 0
        self.columns: set[str] = set()          # the optional columns some row has
        self.valued: set[tuple[int, int]] = set()  # (page, graph) of the rows with a colour-bar value
        self.first_keys: frozenset[str] = frozenset()  # the keys of the first row

    @classmethod
    def of(cls, rows: Sequence[Row]) -> ColumnUse:
        use = cls()
        use.add(rows)
        return use

    def __contains__(self, column: str) -> bool:
        return column in self.columns

    def add(self, rows: Sequence[Row]) -> None:
        if rows and not self.count:
            self.first_keys = frozenset(rows[0].keys())
        self.count += len(rows)
        for r in rows:
            extra = r.optional
            if not extra:
                continue
            self.columns.update(extra)
            if "value" in extra:
                self.valued.add((r.page, r.graph))
            # (a series read on the right or top scale: its values in that
            # axis's column - cli._cell_writer)
            side = extra.get("axis")
            if side == "right":
                self.columns.add("y_right")
            elif side == "outer right":
                self.columns.add("y_outer")
            elif side == "top":
                self.columns.add("x_top")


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
        self._spilled.append((rows[0].page, self._file.tell()))
        pickle.dump([r.pack() for r in rows], self._file, protocol=pickle.HIGHEST_PROTOCOL)

    def pages(self) -> Iterator[list[Row]]:
        """Each page's rows, in page order (read back from the file one
        page at a time)."""
        f = self._file
        held = self._held[0].page if self._held else None
        for pno, offset in sorted(self._spilled):
            if held is not None and held < pno:
                yield self._held
                held = None
            assert f is not None
            f.seek(offset)
            yield [Row(*t) for t in pickle.load(f)]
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
