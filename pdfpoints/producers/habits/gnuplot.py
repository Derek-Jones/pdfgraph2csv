"""gnuplot's habits: the ticks of each axis drawn again (mirrored) on the
opposite side of the plot, where a second scale's own ticks fall among
them.

Plugged in as another reading of a tick group (axes.ticks.TICK_REREADS).
"""

from __future__ import annotations

import bisect
from typing import Callable

from ...axes.ticks import _MIRROR_MIN, TICK_REREADS
from ...model import Axis, Line, TickGroup
from ...rules import Step, plug

_MIRROR_PT = 0.3  # a mirrored tick: at a tick of the axis across the plot within 0.3 pt


def without_mirrored(g: TickGroup, orient: str, line: Line, axes: list[Axis]) -> list[float] | None:
    """(Tried when group g makes no numeric axis with three labels fitted
    and evenly spaced ticks.) The tick places of group g on
    `line` less those that repeat the
    ticks of an axis already found across the plot (its span shared), or
    None if fewer than three repeat or fewer than three are left: a second
    scale's ticks mixed with the first scale's ticks mirrored on its side
    (RAPL_in_Action_Experiences-013's panel (a): gnuplot's right axis 20
    ... 80 every 13 pt among the left axis's ticks every 15.6 pt, two of
    them 2.6 pt apart - too close for its labels to be paired)."""
    lo, hi, pos = line
    for a in axes:
        if a["orient"] != orient or not a.get("tick_pos") or abs(a["pos"] - pos) <= 1.0 or \
                min(a["hi"], hi) - max(a["lo"], lo) < 0.5 * (hi - lo):
            continue
        # (by bisection in the other axis's sorted ticks: BehavioralNetwork-
        # Science-319's grids, every tick against every tick - 106 s)
        us = sorted(a["tick_pos"])
        mirrored: list[float] = []
        rest: list[float] = []
        for t in g["pos"]:
            k = bisect.bisect_left(us, t - _MIRROR_PT)
            (mirrored if k < len(us) and us[k] <= t + _MIRROR_PT else rest).append(t)
        if len(mirrored) >= _MIRROR_MIN and len(rest) >= _MIRROR_MIN:
            return rest
    return None


def install() -> None:
    """Plug gnuplot's habits into the analysis."""
    step: Step[Callable[[TickGroup, str, Line, list[Axis]], list[float] | None]]
    step = Step("without_mirrored", without_mirrored, without_mirrored.__doc__)
    plug(TICK_REREADS, step, "gnuplot", "TICK_REREADS")
