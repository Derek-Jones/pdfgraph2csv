"""Labels claimed by two axes: each goes to the axis it fits."""

from __future__ import annotations

import math
from typing import TypeVar

from ..model import (
    Axis,
    Label,
    LabelPairs,
    NameLabel,
    NumberLabel,
    Turn,
    is_nominal,
    new_axis,
)
from ..scales import fit_axis, map_number, nominal_map, without_stray_end

_L = TypeVar("_L", NumberLabel, NameLabel)   # labelled ticks of one kind


_SNAP_DEG = 15  # angles snapped to 0, 90, 180 within 15 degrees
_SNAPS: tuple[tuple[int, Turn], ...] = ((0, 0), (90, 90), (-90, -90), (180, 180), (-180, 180))


def snapped_angle(angles: list[float]) -> Turn | None:
    """Common reading direction of labels: 0, 90, -90 or 180 (None if mixed
    or oblique)."""
    if not angles:
        return None
    snaps = []
    for a in angles:
        at, turn = min(_SNAPS, key=lambda q: abs(a - q[0]))
        if abs(a - at) > _SNAP_DEG:
            return None
        snaps.append(turn)
    return snaps[0] if all(s == snaps[0] for s in snaps) else None


_WEAK_BESIDE = 5           # an axis fitted to two labels yields them to one fitted to five or more (pdf-stress seed 20, b7ed8718767f: 7)
_FAR_END_EMS = 0.3         # grid lines' far end counts 0.3 of the labels' size further off (b03e1141313f: 0.2)
_GRID_LONG_PT = 20.0       # grid lines standing in for ticks: over 20 pt long (pdf-stress seed 20, 79ada833faa6: 116)
_WEAK_PAST = 0.05          # its line past the other's by 5% of its length at most (b7ed8718767f: 0.03)
_OTHER_SIDE_COST = 1000.0  # a label on the far side costs this much more
_SHARED_SLACK_PT = 0.5     # a label within an axis's extent: 0.5 pt
_SHARED_MIN = 3            # a shared axis keeps 3 labels or more


_MISFIT_MIN = 3        # a scale judges a label it shares when fitted to 3 labels or more
_MISFIT_FRAC = 0.05    # and the label is off it by over 5% of its range (log: 0.05 decade) (2308.04748-008)


def _misfits(a: Axis, tick: float, v: float | str) -> bool:
    """Does axis a's scale, fitted to three labels or more, leave out the
    label of value v at `tick` (off by over 5% of its range; log scales
    0.05 decade)?  2308.04748-008: the x axis's 0 under the plot's corner,
    straddling the y axis line, taken by the y axis for its lowest tick
    (8, 10 ... 16 above it; the fit dropped it)."""
    m = a["map"]
    if m["kind"] not in ("linear", "log") or m.get("n", 0) < _MISFIT_MIN or \
            isinstance(v, str):
        return False
    got = map_number(m, tick)
    if m["kind"] == "log":
        return v > 0 and got > 0 and abs(math.log10(got / v)) > _MISFIT_FRAC
    return abs(got - v) > _MISFIT_FRAC * m["range"]


_WEAK_NEAR_PT = 4.0  # a two-label axis within 4 pt of a stronger one yields
_ROWS_SAME_PT = 1.0  # two tick rows of one axis: line and ends within 1 pt


def _same_axis_rows(a: Axis, b: Axis) -> bool:
    """Whether axes a and b are two tick rows (major and minor) of one
    axis: one orientation, one line, the same ends (within 1 pt)."""
    return (a["orient"] == b["orient"] and a["has_line"] and b["has_line"] and
            abs(a["pos"] - b["pos"]) <= _ROWS_SAME_PT and
            abs(a["lo"] - b["lo"]) <= _ROWS_SAME_PT and abs(a["hi"] - b["hi"]) <= _ROWS_SAME_PT)


_OFF_TICK_EMS = 0.35     # pdf-stress seed 24, 6c4cc9795f4e: numbers half a size or so from the minor ticks they were matched to (0.66)
_OFF_LABELS_MIN = 3      # three upright labels or more, all off to one side (9)


def _off_ticks(a: Axis) -> bool:
    """Do the numbers of a scale all stand off their ticks, to one side?"""
    k = 0 if a["orient"] == "x" else 1
    offs = [(t.center[k] - c) / t.size for (c, _v), t in a["labels"] if not t.rotated]
    return len(offs) >= _OFF_LABELS_MIN and len(offs) == len(a["labels"]) and (min(offs) > _OFF_TICK_EMS or max(offs) < -_OFF_TICK_EMS)


def _without_minor_rows(axes: list[Axis]) -> list[Axis]:
    """The axes less those of minor ticks midway between the numbers, the
    major ticks of the line being at them (Asymptote's in 12 pt type, both
    rows matched to the same numbers)."""
    off = [a for a in axes if not is_nominal(a) and _off_ticks(a)]
    gone = {id(a) for a in off if any(b is not a and not is_nominal(b) and _same_axis_rows(a, b) and not _off_ticks(b) and
                                      {id(t) for _, t in a["labels"]} <= {id(t) for _, t in b["labels"]} for b in axes)}
    return [a for a in axes if id(a) not in gone] if gone else axes


def resolve_shared_labels(axes: list[Axis]) -> list[Axis]:
    """A tick label belongs to one axis only.  Mirrored tick rows (ticks on
    all four sides of a box) and neighbouring panels can reach the same
    labels; each label goes to the axis line nearest to it, and axes left
    with too few labels are dropped.  Labels that one axis reads as a
    numeric scale go to it rather than to a nearer axis that takes them for
    categories (a grid line of a plot beside the y labels of an inset in
    it) - but never across another claimant's axis line: a label lies on
    the outside of its axis, so an axis whose line runs between the label
    and a second claimant takes it (Memory_systems_cacheDRAMdisk-051: bar
    edges inside a bar chart read as ticks and fitted its category labels
    0.8, 1.6, ... 25.6 to log and linear scales).  A scale fitted to three
    labels or more that leaves a shared label out yields it to a claimant
    whose scale fits it (2308.04748-008)."""
    axes = _without_minor_rows(axes)

    def face(a: Axis, tx: Label) -> float:
        """Where axis a faces label tx: its line, or the far end of the grid
        lines that are its ticks when the label lies beyond that."""
        reach, side = a["tick_len"], a.get("inside") or 0
        far = a["pos"] + side * reach
        k = 1 if a["orient"] == "x" else 0
        return far if reach > _GRID_LONG_PT and side and (tx.center[k] - far) * side > 0 else a["pos"]

    def dist(a: Axis, tx: Label) -> float:
        b = tx.bbox
        lo, hi = (b[0], b[2]) if a["orient"] == "y" else (b[1], b[3])
        d = max(lo - a["pos"], a["pos"] - hi, 0.0)
        # (a scale of grid lines written beyond their far end: as far as
        # from there - pdf-stress seed 20's 79ada833faa6, x labels at the
        # top of plots of grid lines alone)
        far = face(a, tx)
        if far != a["pos"]:
            # (a little further: in the middle of a gap between two panels
            # they go to the one whose line they stand by, all of them -
            # b03e1141313f, shared out between the two by their widths)
            d = max(lo - far, far - hi, 0.0) + _FAR_END_EMS * tx.size
        # a label never lies inside the box of the axis it belongs to
        elif a.get("inside") and ((lo + hi) / 2 - a["pos"]) * a["inside"] > 0:
            d += _OTHER_SIDE_COST
        # nor past the ends of its line, by more than its size: a short
        # "axis" of bar edges ending over another axis's labels
        # (cellBiologyByTheNumbersJuly2015-255's insects histogram, its
        # x labels 0.1 ... 100 taken by "y axes" of its bars' sides)
        along = (b[1] + b[3]) / 2 if a["orient"] == "y" else (b[0] + b[2]) / 2
        reach = (b[3] - b[1]) if a["orient"] == "y" else (b[2] - b[0])
        if along < a["lo"] - reach or along > a["hi"] + reach:
            d += _OTHER_SIDE_COST
        return d
    def across(a: Axis, b: Axis, tx: Label) -> bool:
        """The line of axis a runs between label tx and axis b."""
        if not a["has_line"] or a["orient"] != b["orient"]:
            return False
        k = 0 if a["orient"] == "x" else 1
        c = tx.center[k]
        if not a["lo"] - _SHARED_SLACK_PT <= c <= a["hi"] + _SHARED_SLACK_PT:
            return False
        lab = tx.center[1 - k]
        at = face(b, tx)
        return (lab - a["pos"]) * (at - a["pos"]) < 0 and abs(at - a["pos"]) > _SHARED_SLACK_PT
    claims: dict[int, list[int]] = {}
    for ai, a in enumerate(axes):
        for _, tx in a["labels"]:
            claims.setdefault(id(tx), []).append(ai)
    def scale_n(a: Axis) -> int:
        m = a["map"]
        return 0 if m["kind"] == "nominal" else m.get("n", 0)

    def weak(a: Axis, k: int) -> bool:
        """Fitted to two labels where another claimant of the label, its
        line another within 4 pt and along all of this one's (on one line,
        a long line's panels share labels as before: histogram.pdf), fits a scale to
        three or more (s41586-025-09215-4-005's panel c: stray
        strokes of error bars below the x axis, read as ticks on a line of
        their own, fitted 10, 20 and 30, 40 apart; the axis itself fits
        all four).  Or any way off, where the other fits both its labels
        and three more (pdf-stress seed 20's b7ed8718767f: error bars' caps
        on a grid line in the plot, 20 and 80 of 0 ... 120)."""
        mine = {id(tx) for _, tx in a["labels"]}
        return 0 < scale_n(a) <= 2 and any(
            scale_n(axes[aj]) >= 3 and axes[aj]["orient"] == a["orient"] and
            _SHARED_SLACK_PT < abs(axes[aj]["pos"] - a["pos"]) and
            (abs(axes[aj]["pos"] - a["pos"]) <= _WEAK_NEAR_PT or
             scale_n(axes[aj]) >= _WEAK_BESIDE and mine <= {id(tx) for _, tx in axes[aj]["labels"]}) and
            axes[aj]["lo"] - max(1.0, _WEAK_PAST * (a["hi"] - a["lo"])) <= a["lo"] and
            a["hi"] <= axes[aj]["hi"] + max(1.0, _WEAK_PAST * (a["hi"] - a["lo"])) for aj in claims[k])
    def bare(a: Axis, k: int) -> bool:
        """A plot's side taken for an axis by the label places alone (axes.
        panels), where an axis with ticks of its own across from it fits as
        many of the labels (pdf-stress seed 21's 8f5a8d1e31a9: slanted
        labels under one plot, a little nearer the next one's top)."""
        return a.get("made_by") == "panels" and any(
            axes[aj].get("made_by") == "ticks" and axes[aj]["orient"] == a["orient"] and
            scale_n(axes[aj]) >= max(scale_n(a), 1) and abs(axes[aj]["pos"] - a["pos"]) > _SHARED_SLACK_PT for aj in claims[k])
    owner: dict[int, tuple[tuple[int, int, float], int]] = {}
    for ai, a in enumerate(axes):
        cat = 1 if is_nominal(a) else 0
        for (tick, v), tx in a["labels"]:
            k = id(tx)
            wk = 1 if weak(a, k) or bare(a, k) else 0
            if any(aj != ai and across(axes[aj], a, tx) and (wk or not weak(axes[aj], k)) for aj in claims[k]):
                continue
            # (a scale that leaves the label out yields it to one that
            # fits it: 2308.04748-008's corner 0 - only between claimants)
            mis = 1 if len(claims[k]) > 1 and _misfits(a, tick, v) else 0
            # (a scale that leaves the label out ranks with the category
            # axes, not before them: ICSE24_Extrapolation-007's heat maps,
            # each map's last name "3" also reached by the next map's y
            # scale 25 ... 125, which it misfits, lost to it)
            d = (max(cat, mis), wk + mis, dist(a, tx))
            if k not in owner or d[:2] < owner[k][0][:2] or \
                    (d[:2] == owner[k][0][:2] and d[2] < owner[k][0][2] - 1e-6) or \
                    (d[:2] == owner[k][0][:2] and abs(d[2] - owner[k][0][2]) <= 1e-6 and
                     _same_axis_rows(a, axes[owner[k][1]]) and scale_n(a) > scale_n(axes[owner[k][1]])):
                # (two tick rows of one axis, as near: the scale fitting
                # more labels takes it - 0307278v2-004's right graph, major
                # ticks fitting 10^-3 ... 10^-1 and minor ticks fitting two
                # of them, a tick off; panels sharing a long line keep the
                # first claimant: histogram.pdf)
                owner[k] = (d, ai)
    out: list[Axis] = []
    for ai, a in enumerate(axes):
        def owned(labels: list[_L], ai: int = ai) -> list[_L]:
            return [(tv, tx) for tv, tx in labels if id(tx) in owner and owner[id(tx)][1] == ai]
        b: Axis | None
        if is_nominal(a):
            names = a["labels"]
            kept_names = owned(names)
            if len(kept_names) == len(names):
                out.append(a)
                continue
            name_ticks = LabelPairs.of(kept_names)
            b = None if len(kept_names) < _SHARED_MIN else new_axis(
                {**a, "map": nominal_map(kept_names), "ticks": name_ticks, "labels": kept_names,
                 "label_angle": snapped_angle(name_ticks.angles)})
        else:
            nums = a["labels"]
            kept_nums = owned(nums)
            if len(kept_nums) == len(nums):
                out.append(a)
                continue
            pairs = LabelPairs.of(kept_nums)
            m = fit_axis(pairs)
            if m is not None and m["kind"] == "linear" and a.get("has_line"):
                m = without_stray_end(pairs, m, a["tick_pos"]) or m
            b = None if m is None else new_axis({**a, "map": m, "ticks": pairs, "labels": kept_nums,
                                                 "label_angle": snapped_angle(pairs.angles)})
        if b is not None:
            out.append(b)
    return out
