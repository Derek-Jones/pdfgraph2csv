"""How the lines of a graph are drawn - solid, dashed, dotted, dash-dot -
where that tells kinds of data apart (2304_10304v3-005's "1 month", dashed,
and "1 year", dash-dot, both black).
"""

from __future__ import annotations

from collections.abc import Sequence
from collections.abc import Set as AbstractSet
from typing import NamedTuple

from ..geometry import median
from ..model import Path
from .dashes import written_dashes

_DOT_WIDTHS = 1.6      # a dash up to 1.6 of the line's width long is a dot (matplotlib and R: 1)
_DOT_PT = 1.0          # or, of a line whose width is not known, up to 1 pt
_SHORT_FRAC = 0.5      # of dashes of two lengths, those up to half the longest are its dots (matplotlib: 0.16; R's "twodash": 0.33)
_LONG_WIDTHS = 5.0     # a dash of 5 widths or more, twice its gap, is a long one (R's "longdash": 7 and 3; matplotlib's "--": 3.7)
_LONG_GAPS = 2.0
_MIXED = 0.2           # pieces of two lengths: a fifth or more of them of each


class LineStyle(NamedTuple):
    name: str                   # "solid", "dot", "dash", "long-dash", "dash-dot", "dash-dot-dot" ...
    dash: tuple[float, ...]     # its dashes and gaps, points; () where solid or not known
    width: float


SOLID = LineStyle("solid", (), 0.0)


def pattern_name(dash: Sequence[float], width: float) -> str:
    """The name of a dash pattern (dash, gap, dash, gap ...)."""
    if len(dash) % 2:
        dash = [*dash, *dash]           # (as PDF repeats an odd one)
    ons, gaps = list(dash[0::2]), list(dash[1::2])
    if not any(g > 0 for g in gaps):
        return "solid"
    dot = _DOT_WIDTHS * width if width > 0 else _DOT_PT
    if max(ons) <= dot:
        return "dot"
    if min(ons) > _SHORT_FRAC * max(ons):
        return "long-dash" if width > 0 and min(ons) >= _LONG_WIDTHS * width and min(ons) >= _LONG_GAPS * max(gaps) else "dash"
    names = ["dot" if d <= _SHORT_FRAC * max(ons) else "dash" for d in ons]
    first = names.index("dash")
    names = names[first:] + names[:first]
    half = len(names) // 2
    if len(names) % 2 == 0 and names[:half] == names[half:]:
        names = names[:half]
    return "-".join(names)


def pieces_name(lengths: Sequence[float]) -> str:
    """The name of a line drawn as pieces of these lengths, in order."""
    longest = max(lengths)
    short = [d for d in lengths if d <= _SHORT_FRAC * longest]
    if not _MIXED * len(lengths) <= len(short) <= (1 - _MIXED) * len(lengths):
        return "dot" if median(lengths) <= 2 * _DOT_PT else "dash"
    return "dash-dot" if len(short) < 1.5 * (len(lengths) - len(short)) else "dash-dot-dot"


def styles_of(paths: Sequence[Path], wanted: AbstractSet[int]) -> dict[int, LineStyle]:
    """The style of the stroked paths drawn at these steps."""
    if not wanted:
        return {}
    out: dict[int, LineStyle] = {}
    for p in paths:
        if p.stroke and p.idx in wanted:
            width = p.line_width or 0.0
            name = pattern_name(p.dash, width) if p.dash and any(d > 0 for d in p.dash) else "solid"
            out[p.idx] = LineStyle(name, tuple(p.dash or ()) if name != "solid" else (), width)
    for step in written_dashes(paths) & wanted:
        out[step] = out.get(step, SOLID)._replace(name="dash")
    return out
