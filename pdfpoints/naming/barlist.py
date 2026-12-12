"""A framed list naming each bar: lines in a box, each starting with the
category value of one bar and set in (about) its colour, e.g.
418878main_FSWC_Final_Report-031's "1968 Apollo (8.5K)", "1969 Mariner-6
(30)" ... beside its bar chart of code sizes by year, robotic missions in
blue, human ones in red.  Each bar so listed takes the rest of its line
("Apollo (8.5K)") as its label.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Callable

from ..geometry import mid_x, mid_y
from ..graphs.lookup import graph_for_symbol
from ..model import RGB, AxisMap, GraphOut, Symbol, Text
from ..parts import parts_of
from ..scales import axis_reading, category_slot_number

if TYPE_CHECKING:
    from ..page import Page

_LINE = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s+(\S.*?)\s*$")
_AMOUNT = re.compile(r"\(\s*(\d+(?:\.\d+)?)\s*([kKmMbBgG]?)\s*\)")
_SCALE = {"": 1.0, "k": 1e3, "m": 1e6, "b": 1e9, "g": 1e9}
_LIST_MIN = 3          # a list of three lines or more
_LIST_MATCHED = 0.8    # 80% of its lines naming a bar
_AMOUNT_FACTOR = 2.0   # an amount in brackets within a factor of 2 of the bar's value
_SAME_VALUE = 1e-6     # a line's number equal to the bar's category value


def _amount(text: str) -> float | None:
    """The amount in brackets at a line's end ("(8.5K)" -> 8500), or None."""
    m = _AMOUNT.search(text)
    if not m:
        return None
    return float(m.group(1)) * _SCALE[m.group(2).lower()]


def _rgb_gap(a: RGB, b: RGB) -> float:
    return sum((u - v) ** 2 for u, v in zip(a, b))


def bar_list_labels(graphs: list[GraphOut], symbols: list[Symbol], texts: list[Text], category_of: Callable[[GraphOut, Symbol], tuple[float | None, float | None]], *, page: Page) -> None:
    """Label the bars named by a framed list (module docstring): lines of
    one frame (stroked, or an outline drawn as a filled band), three or
    more, each "<number> <name>"; a line names the bar of its graph whose
    category value (`category_of(graph, symbol)` -> (x, y)) is its number
    and whose colour is the bar colour nearest the line's; when the line
    ends with an amount in brackets, the bar's value must be within a
    factor of 2 of it.  80% of the lines must name a bar, each bar once,
    or none are taken."""
    bars = [s for s in symbols if s["shape"] == "bar" and not s.get("label")]
    if not bars:
        return
    pt = parts_of(page)
    boxes = [r["box"] for r in pt.frames] + list(pt.rings)
    for x0, y0, x1, y1 in boxes:
        lines = []
        for t in texts:
            b = t["bbox"]
            cx, cy = mid_x(b), mid_y(b)
            m = _LINE.match(t.get("text") or "")
            if m and x0 <= cx <= x1 and y0 <= cy <= y1 and not t.get("rotated"):
                lines.append((float(m.group(1)), m.group(2), t))
        if len(lines) < _LIST_MIN:
            continue
        found, used = [], set()
        for num, name, t in lines:
            rgb = t.get("rgb") or (0.0, 0.0, 0.0)
            cands = []
            for s in bars:
                g = graph_for_symbol(graphs, s, page=page)[1]
                x, y = category_of(g, s)
                cat, val = (y, x) if g["rot"] else (x, y)
                if cat is None or abs(cat - num) > _SAME_VALUE * max(1.0, abs(num)):
                    continue
                cands.append((s, g, val))
            if not cands:
                continue
            # (the bar colour nearest the line's: blue text #0066ff for the
            # blue #0000ff bars)
            colours = {c for s, _g, _v in cands if (c := s["rgb"]) is not None}
            near = min(colours, key=lambda c: _rgb_gap(c, rgb))
            cands = [c for c in cands if c[0]["rgb"] == near and id(c[0]) not in used]
            amt = _amount(name)
            if amt is not None:
                cands = [c for c in cands if (v := c[2]) is not None and v > 0 and
                         1 / _AMOUNT_FACTOR <= v / amt <= _AMOUNT_FACTOR]
            if len(cands) != 1:
                continue
            used.add(id(cands[0][0]))
            found.append((cands[0][0], name))
        if len(found) >= _LIST_MATCHED * len(lines):
            for s, name in found:
                s["label"] = name


def category_value(g: GraphOut, s: Symbol) -> tuple[float | None, float | None]:
    """A bar's (x, y) through its graph's scales, each its category's value
    on an axis whose ticks part categories (scales.category_slot_number);
    None on a category axis."""
    xc, yc = (s["cy"], s["cx"]) if g["rot"] else (s["cx"], s["cy"])
    return _slot_number(g["x"]["map"], xc), _slot_number(g["y"]["map"], yc)


def _slot_number(m: AxisMap, c: float) -> float | None:
    v = axis_reading(m, c)[0]
    return None if v is None else category_slot_number(m, v)
