"""Category names set in two rows by turns under their ticks, every tick
named, with the names of groups of them in a row above."""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

from ..geometry import mid_y
from ..model import Line, NameLabel, Text, text_of
from ..spatial import SortedIndex

if TYPE_CHECKING:
    from ..page import Page

_TICKS_MIN = 6        # six ticks or more (1217935.1217942-008: 23)
_CENTRED_FRAC = 0.1   # a name centred on its tick within a tenth of the ticks' spacing (0.004)
_REACH_EMS = 6.0      # its row within six of its size under the axis line (4.6)
_LEVEL_EMS = 0.2      # a row: middles level within 0.2 of a size (0.0)


def alternating_names(pos: Sequence[float], line: Line, page: Page) -> list[NameLabel] | None:
    """The names of an x axis's ticks when each has one centred under it, the
    odd ticks' in one row and the even ticks' in the next (1217935.1217942-
    008's Linux releases, "0-5", "5-10", "10-15" ...).  A row nearer the
    axis, naming the first tick and some others, holds the names of the
    groups that start there ("2.4", "2.5", "2.6"): each tick's name begins
    with its group's.  None for ticks not named so."""
    ticks = sorted(pos)
    if len(ticks) < _TICKS_MIN:
        return None
    tol = _CENTRED_FRAC * min(b - a for a, b in zip(ticks, ticks[1:]))
    words = page.index.get("words by middle", page.text_facts.nominal_labels, lambda: SortedIndex(
        [t for t in page.text_facts.nominal_labels if isinstance(t, Text) and not t.rotated and t.text.strip()], key=lambda t: t.center[0]))
    rows: list[dict[int, Text]] = []
    under = sorted(((mid_y(t.bbox), k, t) for k, c in enumerate(ticks) for t in words.between(c - tol, c + tol)
                    if 0 <= line.pos - t.bbox[3] <= _REACH_EMS * t.size), key=lambda r: (-r[0], r[1]))
    level = None
    for y, k, t in under:
        if level is None or level - y > _LEVEL_EMS * t.size:
            rows.append({})
            level = y
        rows[-1].setdefault(k, t)
    for n, (a, b) in enumerate(zip(rows, rows[1:])):
        if len(a) + len(b) != len(ticks) or a.keys() & b.keys() or any((k in a) == (k + 1 in a) for k in range(len(ticks) - 1)):
            continue
        heads = rows[n - 1] if n == 1 and 0 in rows[0] else {}
        if n and not heads:
            return None               # (another row between: not read)
        out: list[NameLabel] = []
        head = ""
        for k, c in enumerate(ticks):
            if k in heads:
                head = text_of(heads[k]).strip() + " "
            t = (a.get(k) or b[k]).copy()
            t.text = head + text_of(t).strip()
            t.value = None
            out.append(((c, t.text), t))
        return out
    return None
