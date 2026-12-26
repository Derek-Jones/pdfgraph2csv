"""Values printed at the ends of horizontal bars as a number and a second
number in brackets, "5032 (166)": phd-thesis-048's uses of each method by
applications (the grey bar) and, in brackets, by languages (the black bar
drawn over it).  The bar the label is at reads the first number, with the
bracketed one after it; the other bars of its row read the bracketed
number.  output/rows.py writes the printed number where the measured one
agrees with it, else both (the user asked for this).
"""

from __future__ import annotations

import re

from ..model import Bar, Symbol

_PAIR = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*\(\s*(-?\d+(?:\.\d+)?)\s*\)\s*$")
_ROW_FRAC = 0.25   # bars of one row: centres within a quarter of the thickness (phd-thesis-048)
_BASE_PT = 0.5     # standing on the same base, within 0.5 pt (phd-thesis-048)


def bar_end_pairs(symbols: list[Symbol]) -> None:
    """Set s["x_printed"] (the number as written, and the bracketed one
    after it or "") on each horizontal bar labelled "N (M)", and (M, "")
    on the other horizontal bars of its row."""
    hbars = [s for s in symbols if isinstance(s, Bar) and s.shape == "bar" and s.horizontal and s.base is not None]
    for s in hbars:
        m = _PAIR.match(s.label)
        if m is None:
            continue
        s.x_printed = (m.group(1), f"({m.group(2)})")
        for o in hbars:
            if o is not s and o.x_printed is None and not _PAIR.match(o.label) and \
                    abs(o.cy - s.cy) <= _ROW_FRAC * s.size and abs(o.foot() - s.foot()) <= _BASE_PT:
                o.x_printed = (m.group(2), "")
