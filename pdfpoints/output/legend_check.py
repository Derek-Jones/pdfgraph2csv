"""The rows of a graph compared with its legend (--debug): what is written
that no entry names, and the entries nothing written is of."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from difflib import SequenceMatcher

from .row_record import Row

_ALIKE = 0.75      # names alike in three characters of four (2610.12616v1-045: scripts read into one and not the other)


def _of(entry: str, series: str) -> bool:
    """Is a series an entry's: its name, or the entry's with a panel's or
    shape's name beside it, or nearly?"""
    return bool(series) and (entry in series or series in entry or SequenceMatcher(None, entry, series).ratio() >= _ALIKE)


def legend_differs(rows: Iterable[Row], serving: Mapping[int, Sequence[str]]) -> list[str]:
    """Where a graph's points and its legend - `serving`, {graph: the names
    of its entries} (naming.legend.blocks) - differ, one line a graph.  A
    series like no entry is one misread, or outliers or a reference line,
    which legends seldom name; an entry with no data is a series not read,
    or hidden, or a point outside the plot."""
    written: dict[int, Counter[tuple[str, str, str]]] = {}
    own: dict[int, set[str]] = {}      # the names of the legend symbols written with each graph
    for r in rows:
        if r.legend_key and r.series:
            own.setdefault(r.graph, set()).add(r.series)
        if r.graph in serving and not r.legend_key:
            shape = "band" if r.symbol.startswith("band") else "box" if r.symbol.startswith("box-") else r.symbol
            written.setdefault(r.graph, Counter())[shape, r.color, r.series] += 1
    # (named by another part of the legend: madsk-mysql-on-itanium-020's nine
    # in two columns)
    keyed = {k for names in own.values() for k in names}
    out: list[str] = []
    for no, seen in sorted(written.items()):
        # (a graph with a legend of its own is not its neighbour's: 2021-GPCE_
        # Gabriela-010's "LOC")
        mine = own.get(no, set())
        names = serving[no] if not mine or any(_of(nm, k) for nm in serving[no] for k in mine) else sorted(mine)
        said = [f'"{nm}" has no data' for nm in names if not any(_of(nm, series) for _shape, _color, series in seen)] + \
               [f"{n} {color} {shape} like no entry" for (shape, color, series), n in seen.items() if not any(_of(nm, series) for nm in names) and series not in keyed]
        if said:
            out.append(f"graph {no}: legend of {len(names)}: " + "; ".join(said))
    return out
