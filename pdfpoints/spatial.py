"""Spatial indexes and grouping, shared by every step.

Pages can hold hundreds of thousands of shapes, and a step that compares
every shape with every other takes minutes (ESEUR-slowpages, 2602.03839v2-
029, gopinath2014mutations-004, BehavioralNetworkScience-319: each was
fixed with an index of its own).  The standard indexes here:

  SortedIndex   items sorted by one coordinate: those whose key lies in a
                range (bisection), in key order, ties in the items' order
  BucketIndex   items by one coordinate filed in buckets as wide as the
                reach asked for: those within it of a value (in buckets,
                built as items come, unlike SortedIndex)
  PointGrid     items at points filed in square cells: those in the cells
                around a point
  BoxGrid       boxes filed in every cell they touch: those near a box
  DisjointSets  union-find, to gather pieces into groups
  PageIndex     the indexes of one page, each built once on first use and
                shared by the steps that need it (page.index)

Callers test the exact condition themselves: an index gives a superset.
"""

from __future__ import annotations

import bisect
import math
from collections.abc import Hashable, Iterable, Iterator, Sequence
from typing import (
    TYPE_CHECKING,
    Any,
    Callable,
    Generic,
    TypeVar,
)

from .model import CHECKING, Box, Pt

if TYPE_CHECKING:
    from .page import Page


_I = TypeVar("_I")               # the items an index holds
_H = TypeVar("_H", bound=Hashable)  # items of a BoxGrid (gathered in a set)


class DisjointSets:
    """Union-find over the items 0..n-1."""

    def __init__(self, n: int) -> None:
        self.parent = list(range(n))

    def find(self, i: int) -> int:
        """The representative of i's set (with path halving)."""
        parent = self.parent
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(self, i: int, j: int) -> None:
        """Merge the sets of i and j (j's set joins i's)."""
        self.parent[self.find(j)] = self.find(i)

    def groups(self) -> list[list[int]]:
        """The sets as lists of items, in order of their first item."""
        out: dict[int, list[int]] = {}
        for i in range(len(self.parent)):
            out.setdefault(self.find(i), []).append(i)
        return list(out.values())


class BoxGrid(Generic[_H]):
    """Boxes (x0, y0, x1, y1) filed in square cells of side `cell`, so that
    the boxes near a point or box are found without looking at all of
    them.  A box is filed in every cell it touches, unless it touches
    over _BIG_CELLS of them: such a box is kept aside with its cell
    ranges, and found by those ranges meeting the query's (the same items
    as filing it everywhere).  PhysRevResearch.3.033169's page 16 filed
    half a million boxes in 142 million cells (+520 MB, 160 s)."""

    _BIG_CELLS = 64

    def __init__(self, cell: float) -> None:
        self.cell = max(cell, 1e-6)
        self.cells: dict[tuple[int, int], list[_H]] = {}
        self.big: list[tuple[_H, int, int, int, int]] = []  # (item, gx0, gx1, gy0, gy1), ranges inclusive

    def _span(self, x0: float, y0: float, x1: float, y1: float) -> tuple[range, range]:
        c = self.cell
        return (range(math.floor(x0 / c), math.floor(x1 / c) + 1),
                range(math.floor(y0 / c), math.floor(y1 / c) + 1))

    def add(self, item: _H, box: Box) -> None:
        xs, ys = self._span(*box)
        if len(xs) * len(ys) > self._BIG_CELLS:
            self.big.append((item, xs.start, xs.stop - 1, ys.start, ys.stop - 1))
            return
        cells = self.cells
        for gx in xs:
            for gy in ys:
                cells.setdefault((gx, gy), []).append(item)

    def near(self, box: Box, reach: Pt = 0.0) -> set[_H]:
        """The items filed in the cells that `box` grown by `reach` touches
        (a superset of those within `reach`; each item once)."""
        c = self.cell
        floor = math.floor
        x0, x1 = floor((box[0] - reach) / c), floor((box[2] + reach) / c)
        y0, y1 = floor((box[1] - reach) / c), floor((box[3] + reach) / c)
        cells = self.cells
        out: set[_H] = set()
        if self.big:
            out.update(it for it, a0, a1, b0, b1 in self.big if a0 <= x1 and x0 <= a1 and b0 <= y1 and y0 <= b1)
        if (x1 - x0 + 1) * (y1 - y0 + 1) > len(cells):
            # a big area over a sparse grid: walk the occupied cells instead
            for (gx, gy), got in cells.items():
                if x0 <= gx <= x1 and y0 <= gy <= y1:
                    out.update(got)
            return out
        get = cells.get
        for gx in range(x0, x1 + 1):
            for gy in range(y0, y1 + 1):
                hit = get((gx, gy))
                if hit:
                    out.update(hit)
        return out


class PointGrid(Generic[_I]):
    """Items at points filed in square cells of side `cell`: near(x, y)
    gives those in the cells around (x, y) - the 3 x 3 block, or more
    rings of cells - cell by cell, column by column (dx outer, dy inner),
    each cell in the order its items were filed.  Callers check the exact
    distance themselves."""

    def __init__(self, cell: float) -> None:
        self.cell = cell
        self.cells: dict[tuple[int, int], list[_I]] = {}

    def key(self, x: float, y: float) -> tuple[int, int]:
        c = self.cell
        return int(x // c), int(y // c)

    def add(self, item: _I, x: float, y: float) -> None:
        self.cells.setdefault(self.key(x, y), []).append(item)

    def near(self, x: float, y: float, rings: int = 1) -> Iterator[_I]:
        gx, gy = self.key(x, y)
        cells = self.cells
        for dx in range(-rings, rings + 1):
            for dy in range(-rings, rings + 1):
                got = cells.get((gx + dx, gy + dy))
                if got:
                    yield from got


    def near_within(self, x: float, y: float, r: float, rings: int = 1) -> Iterator[_I]:
        """near(x, y, rings) less the cells that cannot hold an item within
        r of (x, y) (outside the square of side 2r about it), in the same
        order: for callers that then test a distance under r, the same
        items found, faster (460-201: 20 million cells looked at by the
        circle rebuilder)."""
        c = self.cell
        gx, gy = int(x // c), int(y // c)
        cells = self.cells
        for kx in range(max(gx - rings, int((x - r) // c)), min(gx + rings, int((x + r) // c)) + 1):
            for ky in range(max(gy - rings, int((y - r) // c)), min(gy + rings, int((y + r) // c)) + 1):
                got = cells.get((kx, ky))
                if got:
                    yield from got


class BucketIndex(Generic[_I]):
    """Items filed by one coordinate in buckets of width `reach`, so that
    near(v) gives those whose coordinate may lie within `reach` of v (the
    bucket of v and its two neighbours, in filing order bucket by bucket).
    Items may be added at any time.  Callers check the exact distance."""

    __slots__ = ("buckets", "reach")

    def __init__(self, reach: Pt) -> None:
        self.reach = max(reach, 1e-9)
        self.buckets: dict[int, list[_I]] = {}

    def add(self, item: _I, v: float) -> None:
        self.buckets.setdefault(math.floor(v / self.reach), []).append(item)

    def near(self, v: float) -> Iterator[_I]:
        k = math.floor(v / self.reach)
        for kk in (k - 1, k, k + 1):
            got = self.buckets.get(kk)
            if got:
                yield from got

    def __bool__(self) -> bool:
        return bool(self.buckets)


class SortedIndex(Generic[_I]):
    """`items` sorted by `key(item)` (a stable sort: items with equal keys
    keep their order).  `between(lo, hi)` gives, in that order, the items
    whose key k has lo <= k <= hi (lo < k with lo_open, k < hi with
    hi_open)."""

    __slots__ = ("items", "keys")

    def __init__(self, items: Iterable[_I], key: Callable[[_I], float]) -> None:
        listed = list(items)
        places = [key(it) for it in listed]
        order = sorted(range(len(listed)), key=places.__getitem__)
        self.keys = [places[n] for n in order]
        self.items = [listed[n] for n in order]

    def __len__(self) -> int:
        return len(self.items)

    def span(self, lo: float, hi: float, lo_open: bool = False, hi_open: bool = False) -> tuple[int, int]:
        """(start, stop): the positions in `items` of the keys in the range."""
        a = (bisect.bisect_right if lo_open else bisect.bisect_left)(self.keys, lo)
        b = (bisect.bisect_left if hi_open else bisect.bisect_right)(self.keys, hi)
        return a, b

    def between(self, lo: float, hi: float, lo_open: bool = False, hi_open: bool = False) -> list[_I]:
        a, b = self.span(lo, hi, lo_open, hi_open)
        return self.items[a:b]


_T = TypeVar("_T")


def _fingerprint(source: Sequence[Any]) -> tuple[tuple[int, Any], ...]:
    """What a page index's validity rests on besides the collection and its
    length (PageIndex.get): which item is at each place, and a graph's
    box.  With PDFPOINTS_CHECK_MODEL a cached index whose collection no
    longer matches this is an error (none in the test PDFs, 2026-12-13)."""
    return tuple((id(x), tuple(x["rect"]) if isinstance(x, dict) and "rect" in x else None) for x in source)


class PageIndex:
    """The spatial indexes of one page (page.index), each built once, on
    first use, and shared by the steps that need it.  An index is named
    and built from a collection (the page's paths, its texts, a list of
    symbols); it is rebuilt when asked for a different collection (a new
    list, or one whose length changed), so that a step never sees an
    index of a list it no longer uses.  An item replaced in place, or a
    graph's box moved, is not seen; PDFPOINTS_CHECK_MODEL makes it an error
    (_fingerprint)."""

    def __init__(self, page: Page) -> None:
        self.page = page
        self._built: dict[str, tuple[Sequence[Any], int, Any]] = {}  # name -> (collection, its length, index)
        self._prints: dict[str, tuple[tuple[int, Any], ...]] = {}   # (PDFPOINTS_CHECK_MODEL: _fingerprint)

    def get(self, name: str, source: Sequence[Any], build: Callable[[], _T]) -> _T:
        """The index `name` of `source`, made by `build()` when not yet made
        for this very collection."""
        got = self._built.get(name)
        if got is not None and got[0] is source and got[1] == len(source):
            if CHECKING and self._prints.get(name) != _fingerprint(source):
                raise ValueError(f"page index {name!r} is stale: its collection changed in place "
                                 "(an item replaced, or a graph's box moved) since it was built")
            kept: _T = got[2]
            return kept
        index = build()
        self._built[name] = (source, len(source), index)
        if CHECKING:
            self._prints[name] = _fingerprint(source)
        return index

    def changed(self, source: Sequence[Any]) -> None:
        """Forget the indexes of a collection a step has replaced items of:
        the next to ask builds them anew.  (The charts turned a plot's one
        rectangle into its one bar, the list as long as before: the titles'
        list of the bars stayed empty - stress-mpl-one-bar-right.)"""
        for name in [k for k, (of, _n, _index) in self._built.items() if of is source]:
            del self._built[name]

    def drop(self, name: str) -> None:
        """Let go of an index no step needs again, or only on few pages (it
        is made anew when asked for): the memory of a page of 230 000
        markers (Estimating_ANS_Acuity page 9)."""
        self._built.pop(name, None)

    def last(self, name: str, kind: type[_T]) -> _T | None:
        """The index `name` built last, whatever collection it was built
        from (None if none, or not of class `kind`): what a new one may
        take over from."""
        got = self._built.get(name)
        return got[2] if got is not None and isinstance(got[2], kind) else None
