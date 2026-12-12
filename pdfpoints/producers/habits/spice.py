"""SPICE's habits (LTspice, ngspice and their kin): axis labels written
with bare SI prefixes ("200m", "1n"), which the analysis would leave unread.

Plugged into the normalisation stage (normalise.stage.NORMALISERS) after
the step that reads billions among millions.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, cast

from ...geometry import mid_x, mid_y
from ...model import Box, Text, text_of
from ...parse import _BARE_PREFIX_RE, _NUMTXT_RE
from ...rules import plug

if TYPE_CHECKING:
    from ...normalise.stage import Drawing

_MILLI_RE = re.compile(r"([+-]?(?:\d+\.?\d*|\.\d+))m")  # a number with a bare "m" (640000.640010-007)
_MILLI_MIN = 2         # milli labels: two or more in a column or row
_MILLI_LINE_EMS = 1.0  # labels of one column within a font size (middles or right ends)


def milli_labels(texts: list[Text]) -> None:
    """A number with a bare "m" ("200m") is in thousandths where the page
    writes other bare SI prefixes ("1n": SPICE's labels), or where a column
    or row of labels holds two or more such numbers and two or more plain
    ones, every thousandth below every plain number above zero
    (640000.640010-007's y axis: 0, 200m ... 800m, 1, 1.2 ... 1.6, in
    volts).  Otherwise a bare "m" may be minutes, months or millions and
    stays unread.  Sets the texts' values in place."""
    cands = [t for t in texts if t["value"] is None and _MILLI_RE.fullmatch(text_of(t).strip())]
    if not cands:
        return
    def milli(t: Text) -> float:
        m = _MILLI_RE.fullmatch(text_of(t).strip())
        assert m is not None             # (only the labels that match are read)
        return float(m.group(1)) * 1e-3
    if any(_BARE_PREFIX_RE.fullmatch(text_of(t).strip()) for t in texts):
        for t in cands:
            t["value"] = milli(t)
        return
    plain = [t for t in texts if t["value"] is not None and _NUMTXT_RE.match(text_of(t).strip())]
    for t in cands:
        size = t.get("size") or 1.0
        b = t["bbox"]
        def line(o: Text, _b: Box = b, _size: float = size) -> bool:
            ob = o["bbox"]
            column = abs(mid_x(ob) - mid_x(_b)) <= _MILLI_LINE_EMS * _size or \
                abs(ob[2] - _b[2]) <= _MILLI_LINE_EMS * _size
            row = abs(mid_y(ob) - mid_y(_b)) <= 0.5 * _size
            return column or row
        mates = [o for o in cands if line(o)]
        nums = cast("list[float]", [o["value"] for o in plain if line(o)])   # (numbers only)
        positive = [v for v in nums if v > 0]
        if len(mates) >= _MILLI_MIN and len(nums) >= _MILLI_MIN and positive and \
                max(milli(o) for o in mates) < min(positive):
            t["value"] = milli(t)


def _milli(d: Drawing) -> None:
    milli_labels(d.words)


def install() -> None:
    """Plug SPICE's habits into the analysis."""
    from ...normalise.stage import NORMALISERS, Normaliser
    plug(NORMALISERS, Normaliser("milli_labels", _milli,
                                 "'200m' among labels with bare SI prefixes is 0.2 (SPICE)"),
         "spice", "NORMALISERS", after="billions")
