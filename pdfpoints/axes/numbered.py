"""X axes with no tick labels at the foot of a labelled y axis: ticks
numbered 1, 2, 3 ... from the left, or a line whose description gives the
values at its two ends ("Time Frame from 2015-06-04 to 2016-11-26").
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from ..geometry import even_step
from ..model import (
    Axis,
    Label,
    LabelPairs,
    LinearMap,
    NameLabel,
    ScaleTicks,
    Text,
    new_axis,
)
from ..parse import parse_date, parse_number
from ..scales import nominal_map

if TYPE_CHECKING:
    from ..page import Page


_NUMBERED_MIN = 3         # three ticks or more
_NUMBERED_EVEN = 0.1      # evenly spaced within 10%
_NUMBERED_TICK_PT = 5.0   # tick marks, not grid lines: 5 pt long or less
_NUMBERED_CORNER_PT = 3.0  # the row starting within 3 pt of the y axis, at its foot
_NUMBERED_SHARED = 0.5     # no labelled x axis covering half its length, above or below
_NUMBERED_NAME_EMS = 3.0   # nor words under two ticks or more, within 3 sizes of the line (s10664-023-10339-2-027)
_NUMBERED_NAME_FRAC = 0.25  # centred on a tick within a quarter of the spacing (or spanning it)
_NUMBERED_ROW_EMS = 0.5    # in the row nearest the line: off it as the nearest word within half a size


_ALIKE_PT = 1.0   # pdf-stress seed 20, 4fc94900538e: a number centred under its tick within 1 pt (0.1)


def _alike_labels(page: Page) -> list[list[float]]:
    """The ticks of x lines with one and the same number under each: the
    one tick of each of a row of panels, on a line through them all; they
    are not 1, 2, 3 (pdf-stress seed 20's 4fc94900538e, "9.8" under three
    panels: one label makes no scale - nor do other marks, one a panel, on
    a line across the row)."""
    out = []
    for b in page.axis_facts.bare_axes:
        if b["orient"] != "x" or len(b["tick_pos"]) < _NUMBERED_MIN:
            continue
        pos = sorted(b["tick_pos"])
        near = [t for t in page.text_facts.nominal_labels
                if 0 < b["pos"] - t.bbox[3] <= _NUMBERED_NAME_EMS * t.size and parse_number((t.text or "").strip()) is not None]
        named = [next((t.text for t in near if abs(t.center[0] - q) <= _ALIKE_PT), None) for q in pos]
        if named[0] is not None and all(n == named[0] for n in named):
            out.append(pos)
    return out


def add_numbered_axes(axes: list[Axis], *, page: Page) -> list[Axis]:
    """An x axis line ticked evenly (three ticks or more, spacing within
    10%, ticks 5 pt long or less) with no labels at all, at the very foot of
    a labelled y axis (its start and the y axis's foot within 3 pt), where no
    x axis stands and no labelled x axis covers half its stretch (above or
    below: a panel sharing that axis): an axis of the ticks numbered 1, 2, 3 ... from the left,
    one unit apart (3626717-019's datasets, ticked but unnamed: the user
    asked them numbered from 1).  Unread outlined words under two of its
    ticks or more instead make categories #1, #2 ... at those ticks only
    (s10664-023-10339-2-027).  Returns `axes` with the new ones added."""
    ys = [a for a in axes if a["orient"] == "y" and a["has_line"] and a.get("labels")]
    xs = [a for a in axes if a["orient"] == "x"]
    if not ys:
        return axes
    out = list(axes)
    made: list[Axis] = []
    alike = _alike_labels(page)
    for b in page.axis_facts.bare_axes:
        if b["orient"] != "x" or len(b["tick_pos"]) < _NUMBERED_MIN or \
                any(len(q) == len(b["tick_pos"]) and b["lo"] <= q[0] and q[-1] <= b["hi"] for q in alike) or \
                (b.get("tick_len") or 0.0) > _NUMBERED_TICK_PT:
            continue
        pos = sorted(b["tick_pos"])
        sp = even_step(pos, _NUMBERED_EVEN)
        if sp is None:
            continue
        ya = next((a for a in ys if abs(a["lo"] - b["pos"]) <= _NUMBERED_CORNER_PT and
                   abs(a["pos"] - b["lo"]) <= _NUMBERED_CORNER_PT), None)
        if ya is None:
            continue
        if any(abs(x["pos"] - b["pos"]) <= _NUMBERED_CORNER_PT and x["lo"] < b["hi"] and b["lo"] < x["hi"]
               for x in xs + made):
            continue                         # an x axis stands there (or one made already)
        if any(x.get("labels") and min(x["hi"], b["hi"]) - max(x["lo"], b["lo"]) >= _NUMBERED_SHARED * (b["hi"] - b["lo"])
               for x in xs):
            continue                         # a labelled axis of its column: a panel sharing it
        # (or several side by side covering it between them: the frames'
        # feet of a row of panels taken for one line - pdf-stress seed 20's
        # 389be2040cb7)
        level: dict[float, float] = {}
        for x in xs:
            if x.get("labels"):
                level[round(x["pos"])] = level.get(round(x["pos"]), 0.0) + max(
                    0.0, min(x["hi"], b["hi"]) - max(x["lo"], b["lo"]))
        if any(w >= _NUMBERED_SHARED * (b["hi"] - b["lo"]) for w in level.values()):
            continue
        # (names under the ticks, read or not, name them: s10664-023-10339-
        # 2-027's outlined "Non Confusing" and "Confusing" under two of
        # three ticks - the third a grid line's stub - were numbered 1 and 3)
        # (unread, they make categories numbered #1, #2 ... at the named
        # ticks only: the others are strokes of the letters above)
        # (the row of words nearest the line only - not the axis title's
        # letters under it - each word spanning a tick or centred on one)
        under = [t for t in page.text_facts.nominal_labels
                 if 0 < b["pos"] - t.bbox[3] <= _NUMBERED_NAME_EMS * t.size and
                 b["lo"] <= t.center[0] <= b["hi"]]
        first = min((b["pos"] - t.bbox[3] for t in under), default=0.0)
        named: dict[int, Label] = {}
        for t in under:
            if b["pos"] - t.bbox[3] > first + _NUMBERED_ROW_EMS * t.size:
                continue
            for k, q in enumerate(pos):
                if t.bbox[0] <= q <= t.bbox[2] or abs(q - t.center[0]) <= _NUMBERED_NAME_FRAC * sp:
                    named.setdefault(k, t)
        # (read words under them are left to the axes they make, as
        # before: 3626717-019)
        if len(named) >= 2 and not any(t.text is not None and t.text.strip() for t in named.values()):
            labs: list[NameLabel] = [((pos[k], f"#{n}"), named[k]) for n, k in enumerate(sorted(named), 1)]
            made.append(new_axis({"orient": "x", "pos": b["pos"], "lo": min(b["lo"], ya["pos"]), "hi": b["hi"],
                                  "ticks": LabelPairs.of(labs), "tick_pos": [p for (p, _n), _t in labs],
                                  "tick_len": b.get("tick_len") or 0.0, "labels": labs, "map": nominal_map(labs),
                                  "has_line": True, "made_by": "numbered"}))
            continue
        m: LinearMap = {"kind": "linear", "a": 1.0 / sp, "b": 1.0 - pos[0] / sp, "n": len(pos),
                        "resid": 0.0, "range": float(len(pos) - 1)}
        ax: Axis = {"orient": "x", "pos": b["pos"], "lo": min(b["lo"], ya["pos"]), "hi": b["hi"],
                    "ticks": ScaleTicks([(t, float(k)) for k, t in enumerate(pos, 1)], [0.0] * len(pos)),
                    "tick_pos": pos, "tick_len": b.get("tick_len") or 0.0, "labels": [], "map": m,
                    "has_line": True, "made_by": "numbered"}
        made.append(ax)
    return out + made


_RANGE_RE = re.compile(r"\bfrom\s+(\S+)\s+(?:to|until|till|-|–)\s+(\S+?)[.,;)]?$", re.IGNORECASE)
_DESC_REACH_EMS = 3.0     # the description within 3 font sizes under the line
_DESC_CENTRE_FRAC = 0.25  # centred on it within a quarter of its length


def _end_value(s: str) -> float | None:
    """A value written at an end of a range: a date (a decimal year) or a
    number."""
    v = parse_date(s)
    return v if v is not None else parse_number(s)


def add_described_axes(axes: list[Axis], texts: list[Text], *, page: Page) -> list[Axis]:
    """A labelled y axis with no x axis at its foot, a dark line along its
    foot from it (within 3 pt) and, under the line (within three font
    sizes, centred on it within a quarter of its length), a description
    that ends "from A to B": an x axis on that line reading A at its start
    and B at its end, dates as decimal years (Bach-PhD-132's Figure 5.9,
    "Time Frame from 2015-06-04 to 2016-11-26" under a frame with no ticks:
    the user's suggestion, the description's start and end taken as the
    series' first and last x, which pgfplots draws at the frame's sides).
    Returns `axes` with the new ones added."""
    ys = [a for a in axes if a["orient"] == "y" and a["has_line"] and a.get("labels")]
    xs = [a for a in axes if a["orient"] == "x"]
    if not ys:
        return axes
    made: list[Axis] = []
    for ya in ys:
        if any(abs(x["pos"] - ya["lo"]) <= _NUMBERED_CORNER_PT and x["lo"] - _NUMBERED_CORNER_PT <= ya["pos"] <= x["hi"]
               for x in xs + made):
            continue
        foot = [ln for ln in page.axis_facts.dark_lines[0]
                if abs(ln[2] - ya["lo"]) <= _NUMBERED_CORNER_PT and abs(ln[0] - ya["pos"]) <= _NUMBERED_CORNER_PT
                and ln[1] - ln[0] > _NUMBERED_CORNER_PT]
        if not foot:
            continue
        lo, hi, pos = max(foot, key=lambda ln: ln[1] - ln[0])
        mid = 0.5 * (lo + hi)
        for t in texts:
            size = t.size
            if t.rotated or not 0 < pos - t.bbox[3] <= _DESC_REACH_EMS * size or \
                    abs(t.center[0] - mid) > _DESC_CENTRE_FRAC * (hi - lo):
                continue
            m = _RANGE_RE.search(t.text.strip())
            if not m:
                continue
            v0, v1 = _end_value(m.group(1)), _end_value(m.group(2))
            if v0 is None or v1 is None or v1 <= v0:
                continue
            a = (v1 - v0) / (hi - lo)
            mp: LinearMap = {"kind": "linear", "a": a, "b": v0 - a * lo, "n": 2, "resid": 0.0, "range": v1 - v0}
            made.append({"orient": "x", "pos": pos, "lo": lo, "hi": hi,
                         "ticks": ScaleTicks([(lo, v0), (hi, v1)], [0.0, 0.0]), "tick_pos": [lo, hi],
                         "labels": [], "map": mp, "has_line": True, "made_by": "described"})
            break
    return axes + made
