"""A column of numbers beside a chart, one per category: one more value
of each category, written rather than drawn.
"""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING

from ..context import SETTINGS
from ..geometry import median
from ..model import GraphOut, Symbol, Text, text_of

if TYPE_CHECKING:
    from ..page import Page

_VALCOL_MIN = 3           # three numbers or more
_VALCOL_COVER = 0.8       # level with 80% of the categories or more
_VALCOL_LEVEL = 0.3       # each within 0.3 of the categories' spacing of its own
_VALCOL_REACH_EMS = 4.0   # starting within 4 label sizes right of the plot
_VALCOL_ALIGN_EMS = 1.0   # one column: their left or right edges within a size
_VALCOL_HEAD_EMS = 1.5    # a heading over it within 1.5 sizes


def value_column(graphs: list[GraphOut], texts: list[Text], *, page: Page, debug: bool = False) -> list[Symbol]:
    """Points for a column of numbers right of a horizontal bar chart, one
    level with each category up its y axis (2028-36058-001-007: each
    social group's mean stereotype valence, 0.47 ... -1.55, printed beside
    its stacked bar).  For a graph with a category y axis and a number
    scale along x: numbers starting right of the plot (within 4 label
    sizes), in one column (their left or right edges within a size), each
    level with a category (within 0.3 of their spacing), for 80% of the
    categories or more (three at least).  Each is a point of shape "bar" in
    its category, its x the printed number (x_value), named by the option
    --value-name, else by the text just over the column (a heading), else
    unnamed.  Returns the new symbols."""
    out: list[Symbol] = []
    numeric = [t for t in texts if t.get("value") is not None and not t.get("rotated")]
    for g in graphs:
        if g.get("rot") or g["y"]["map"]["kind"] != "nominal" or \
                g["x"]["map"]["kind"] not in ("linear", "log"):
            continue
        ticks = sorted(g["y"]["map"].get("ticks") or ())
        if len(ticks) < _VALCOL_MIN:
            continue
        sp = min(b[0] - a[0] for a, b in zip(ticks, ticks[1:]))
        if sp <= 0:
            continue
        _x0, y0, x1, y1 = g["rect"]
        cands = [t for t in numeric if t["bbox"][0] >= x1 - 0.5 and
                 t["bbox"][0] - x1 <= _VALCOL_REACH_EMS * (t.get("size") or 1.0) and
                 y0 - sp <= t["center"][1] <= y1 + sp]
        if len(cands) < _VALCOL_MIN:
            continue
        size = median(t.get("size") or 1.0 for t in cands)
        left = median(t["bbox"][0] for t in cands)
        right = median(t["bbox"][2] for t in cands)
        cands = [t for t in cands if abs(t["bbox"][0] - left) <= _VALCOL_ALIGN_EMS * size or
                 abs(t["bbox"][2] - right) <= _VALCOL_ALIGN_EMS * size]
        got = {}
        for t in cands:
            k = min(range(len(ticks)), key=lambda i: abs(ticks[i][0] - t["center"][1]))
            d = abs(ticks[k][0] - t["center"][1])
            if d <= _VALCOL_LEVEL * sp and (k not in got or d < got[k][0]):
                got[k] = (d, t)
        if len(got) < max(_VALCOL_MIN, _VALCOL_COVER * len(ticks)):
            continue
        col = [t for _, t in got.values()]
        cx0, cx1 = min(t["bbox"][0] for t in col), max(t["bbox"][2] for t in col)
        top = max(t["bbox"][3] for t in col)
        head = [t for t in texts if t.get("value") is None and (t.get("text") or "").strip() and
                0 <= t["bbox"][1] - top <= _VALCOL_HEAD_EMS * size and
                t["bbox"][0] <= cx1 and t["bbox"][2] >= cx0]
        name = SETTINGS.value_name or (text_of(min(head, key=lambda t: t["bbox"][1])).strip() if head else "")
        for k in sorted(got):
            t = got[k][1]
            out.append({"shape": "bar", "cx": x1, "cy": ticks[k][0], "size": 0.0, "filled": True,
                        "rgb": t.get("rgb") or (0.0, 0.0, 0.0), "idx": t.get("idx", -1),
                        "x_value": t["value"], "x_text": text_of(t), "series_name": name,
                        "value_column": True})
        if debug:
            print(f'[debug] graph {g.get("no")} value column: {len(got)} numbers, named {name!r}',
                  file=sys.stderr)
    return out
