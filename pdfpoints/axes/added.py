"""Axes the user adds (`--add-axis x 0,100`): a plot whose x (or y) axis
has neither ticks nor numbers is read on a linear scale from the one value
to the other, over the length of its axis line.
"""

from __future__ import annotations

from ..context import SETTINGS
from ..model import (
    Axis,
    GraphOut,
    Line,
    LinearMap,
    Orient,
    ScaleTicks,
    is_nominal,
    new_axis,
)
from ..page import Page
from ..panel_grid import at_side

_CORNER_PT = 3.0        # the line starts level with the end of the other scale, within 3 pt (libprobe-ease-25-009: 0.0)
_LINE_MIN_PT = 20.0     # it is 20 pt long or more (85)
_LENGTH_FRAC = 0.5      # the lines of the panels beside: half as long as the longest or more (0.85)
_SAME_PT = 1.0          # one line drawn twice: ends within 1 pt
_NAMES_MIN = 2          # an axis of two names or more, or two numbers, is there already

ADDED = "added"         # (made_by)


def _read(a: Axis) -> bool:
    """Does an axis have a scale or categories of its own to read?  (Not a
    lone word under it, its description, nor ticks numbered for want of
    labels.)"""
    return len(a["labels"]) >= _NAMES_MIN


def _lines(other: Axis, lines: list[Line], long: float) -> list[Line]:
    """The axis lines level with the foot (or left end) of a scale at right
    angles to them: its own plot's, and those of the panels in its row."""
    out: list[Line] = []
    for ln in sorted(lines):
        if abs(ln.pos - other["lo"]) <= _CORNER_PT and ln.hi - ln.lo >= max(_LINE_MIN_PT, _LENGTH_FRAC * long) and \
                not any(abs(ln.lo - o.lo) <= _SAME_PT and abs(ln.hi - o.hi) <= _SAME_PT for o in out):
            out.append(ln)
    return out


def add_asked_axes(axes: list[Axis], *, page: Page) -> list[Axis]:
    """--add-axis: for the direction named, the axis lines at the foot (x)
    or left side (y) of a plot with a scale the other way, and of the
    panels level with it, that have no numbers or names to be read by, are
    linear scales from the lower bound at their left end (or foot) to the
    upper one at the other end."""
    for way, lower, upper in SETTINGS.added_axes:
        orient: Orient = "x" if way == "x" else "y"
        made: list[Axis] = []
        lent: list[Axis] = []
        lines = [Line(*ln) for ln in page.axis_facts.dark_lines[0 if orient == "x" else 1]]
        for other in axes:
            if other["orient"] == orient or is_nominal(other) or not other["labels"]:
                continue
            mine = [ln.hi - ln.lo for ln in lines if abs(ln.pos - other["lo"]) <= _CORNER_PT and
                    min(abs(ln.lo - other["pos"]), abs(ln.hi - other["pos"])) <= _CORNER_PT]
            for ln in _lines(other, lines, max(mine)) if mine else []:
                here = [a for a in axes if a["orient"] == orient and abs(a["pos"] - ln.pos) <= _CORNER_PT and a["lo"] < ln.hi and ln.lo < a["hi"]]
                if any(map(_read, here)) or any(abs(a["lo"] - ln.lo) <= _SAME_PT and abs(a["pos"] - ln.pos) <= _SAME_PT for a in made):
                    continue
                slope = (upper - lower) / (ln.hi - ln.lo)
                m: LinearMap = {"kind": "linear", "a": slope, "b": lower - slope * ln.lo, "n": 2, "resid": 0.0, "range": abs(upper - lower)}
                made.append(new_axis({"orient": orient, "pos": ln.pos, "lo": ln.lo, "hi": ln.hi, "has_line": True, "made_by": ADDED, "labels": [],
                                      "ticks": ScaleTicks([(ln.lo, lower), (ln.hi, upper)], [0.0, 0.0]), "tick_pos": [ln.lo, ln.hi], "tick_len": 0.0, "map": m}))
                # (a panel between those at the ends of its row, which have the scales)
                if not any(a["orient"] != orient and a["labels"] and not is_nominal(a) and abs(a["lo"] - ln.pos) <= _CORNER_PT and
                           min(abs(ln.lo - a["pos"]), abs(ln.hi - a["pos"])) <= _CORNER_PT for a in axes):
                    lent.append(at_side(other, ln.lo))
        # (what was read for want of an axis goes: a lone word, ticks numbered;
        # and the titles over the plots, a column of names at the lines' ends)
        ends = {round(e) for a in made for e in (a["lo"], a["hi"])}
        axes = [a for a in axes if not (
            a["orient"] == orient and not _read(a) and any(abs(a["pos"] - b["pos"]) <= _CORNER_PT and a["lo"] < b["hi"] and b["lo"] < a["hi"] for b in made) or
            a["orient"] != orient and is_nominal(a) and round(a["pos"]) in ends and sum(1 for b in made if a["lo"] - 1 <= b["pos"] <= a["hi"] + 1) > 1)] + made + lent
    return axes


def warn_not_added(pno: int, graphs: list[GraphOut], warnings: list[str]) -> None:
    """Warn of the axes --add-axis names that every plot of the page has
    already."""
    for way, _lower, _upper in SETTINGS.added_axes:
        if graphs and not any(a.get("made_by") == ADDED for g in graphs for a in (g["x"], g["y"]) if a["orient"] == way):
            warnings.append(f"page {pno}: --add-axis {way}: no plot without {'an' if way == 'x' else 'a'} {way} axis found")
