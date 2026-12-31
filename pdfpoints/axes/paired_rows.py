"""Category y axes of rows named twice: a column of names for groups of
rows, and beside the plot the same few names over again, one a row.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from ..geometry import median, mid_y, steps_between
from ..model import Line, Text, is_nominal, text_copy, text_of
from ..panel_grid import lend_scales
from ..parts import filled_rects
from .build import axes_from_group
from .group_tools import FRAME_MIN_PT, label_tick_group, labels_in_use

if TYPE_CHECKING:
    from . import AxisSearch

_ROWS_MIN = 6            # six rows of bars or more (2612.26678v1-019: 30)
_FOOT_PT = 0.5           # their left ends on one upright within 0.5 pt (0.0)
_THICK_FRAC = 0.1        # as thick as each other within 10%
_START_PT = 1.0          # at the start of a scale along x, within 1 pt (0.0)
_NAME_GAP_EMS = 1.0      # a row's name ends within a size before the bars (0.3)
_NAME_OFF_EMS = 0.5      # level with its row within half a size (0.1)
_EDGE_EMS = 0.3          # the names set flush right: right ends within 0.3 of a size (0.0)
_GROUP_GAP_EMS = 6.0     # a group's name within 6 sizes before its rows' names (2.2)
_GROUP_OFF_FRAC = 0.35   # level with the group's middle within 0.35 of the rows' spacing (0.1)
_BESIDE_FRAC = 0.5       # a second plot, its start within half the first one's length of its end (0.23)


def detect_paired_row_axes(s: AxisSearch) -> None:
    """The y axis of a chart of lying bars named in two columns, no line or
    tick on that side (2612.26678v1-019's fifteen models, each "with" and
    "without" the oracle): six rows of bars or more standing on the start
    of an x scale, a name before each, the names the same two or more over
    and over, and before those a name for each group of rows, level with
    its middle.  Each row is a category named by both, its group's name
    first ("GPT-6 Sol,with").  A plot beside it, on an x scale of its own at the same
    level with nothing at its start, reads the same rows."""
    page = s.page
    scales = [a for a in s.axes if a["orient"] == "x" and not is_nominal(a) and a["has_line"] and a["hi"] - a["lo"] >= FRAME_MIN_PT]
    bare = [a for a in scales if not any(b["orient"] == "y" and abs(b["pos"] - a["lo"]) <= _START_PT and
                                         b["hi"] > a["pos"] + FRAME_MIN_PT for b in s.axes)]
    if not bare:
        return
    rects = filled_rects(page)
    taken = labels_in_use(s.axes)
    words = [t for t in page.text_facts.nominal_texts if not t.rotated and id(t) not in taken and re.search(r"[A-Za-z]", t.text)]
    for a in bare:
        feet = [r for r in rects if abs(r.box[0] - a["lo"]) <= _FOOT_PT and r.box[1] >= a["pos"] - _FOOT_PT]
        if len(feet) < _ROWS_MIN:
            continue
        th = median(r.h for r in feet)
        rows: list[float] = []
        for y in sorted(r.cy for r in feet if abs(r.h - th) <= _THICK_FRAC * th):
            if not rows or y - rows[-1] > th / 2:
                rows.append(y)
        named = _named_rows(rows, a["lo"], words)
        if named is None:
            continue
        line = Line(a["pos"], rows[-1] + th, a["lo"])
        n = len(s.axes)
        _add(s, line, rows, named)
        if len(s.axes) == n:
            continue
        beside = [a, *(b for b in bare if b is not a and abs(b["pos"] - a["pos"]) <= _START_PT and
                       0 < b["lo"] - a["hi"] <= _BESIDE_FRAC * (a["hi"] - a["lo"]))]
        for made in [c for c in s.axes[n:] if c["orient"] == "y" and c["pos"] == a["lo"]]:
            s.axes += [ln.axis for ln in lend_scales([made], [(b["lo"], made["lo"], b["hi"], made["hi"]) for b in beside], _START_PT)]


def _named_rows(rows: list[float], x: float, words: list[Text]) -> list[Text] | None:
    """The rows' names, each after its group's, bottom up,
    or None where they are not named so."""
    if len(rows) < _ROWS_MIN:
        return None
    own: list[Text] = []
    for y in rows:
        t = min((t for t in words if 0 <= x - t.bbox[2] <= _NAME_GAP_EMS * t.size and
                 abs(mid_y(t.bbox) - y) <= _NAME_OFF_EMS * t.size), key=lambda t: abs(mid_y(t.bbox) - y), default=None)
        if t is None:
            return None
        own.append(t)
    size = median(t.size for t in own)
    names = [t.text.strip() for t in own]
    k = len(set(names))
    if len({id(t) for t in own}) < len(own) or not 2 <= k <= len(rows) // 2 or len(rows) % k or \
            any(names[i] != names[i % k] for i in range(len(names))) or \
            max(t.bbox[2] for t in own) - min(t.bbox[2] for t in own) > _EDGE_EMS * size:
        return None
    left = min(t.bbox[0] for t in own)
    step = min(steps_between(rows))
    out: list[Text] = []
    groups: list[Text] = []
    for i in range(0, len(rows), k):
        mid = (rows[i] + rows[i + k - 1]) / 2
        g = min((t for t in words if 0 < left - t.bbox[2] <= _GROUP_GAP_EMS * size and
                 abs(mid_y(t.bbox) - mid) <= _GROUP_OFF_FRAC * k * step), key=lambda t: abs(mid_y(t.bbox) - mid), default=None)
        if g is None or any(g is h for h in groups):
            return None
        groups.append(g)
        for t in own[i:i + k]:
            label = text_copy(t, text=f"{g.text.strip()},{t.text.strip()}")
            label.pieces = [t, g]          # (both in use: labels_in_use)
            out.append(label)
    return out if len({text_of(t) for t in out}) == len(out) else None


def _add(s: AxisSearch, line: Line, rows: list[float], named: list[Text]) -> None:
    """The category axis of the named rows."""
    g = label_tick_group(line, rows, median(t.size for t in named), extended=True)
    g["label_pairs"] = list(zip(rows, named))
    axes_from_group(g, "y", line, [], s.axes, s.debug, page=s.page)
