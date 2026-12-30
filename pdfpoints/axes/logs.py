"""Log axes labelled once or twice, scaled by their minor ticks.
"""

from __future__ import annotations

import math
import re
import sys
from collections.abc import Sequence
from typing import TYPE_CHECKING

from ..context import SETTINGS
from ..geometry import exact_sum, tolerance
from ..model import (
    Axis,
    Line,
    LogMap,
    Path,
    ScaleTicks,
    Text,
    axis_copy,
    is_nominal,
    text_of,
)
from ..parts import upright_rect
from ..scales import fit_axis, fit_log
from .group_tools import LINE_TOL_FRAC, TICK_SAME_PT, axes_on
from .log_patterns import POWER_LABEL, log_by_tick_pattern

if TYPE_CHECKING:
    from ..model import GraphOut
    from ..page import Page
    from . import AxisSearch


def detect_log_axes(s: AxisSearch) -> None:
    """Log axes labelled once or twice, scaled by their minor ticks."""
    axes, debug, page = s.axes, s.debug, s.page
    hs_open, vs_open, numeric = s.hs_open, s.vs_open, s.numeric
    axes += _one_label_log_axes(axes, numeric, hs_open, vs_open, debug, page=page)
    _minor_row_logs(axes, page)
    _two_label_log_axes(axes, s.paths, debug)
    _zero_on_log_axes(axes, hs_open, vs_open, debug)


_ROW_TICKS_MIN = 5      # five ticks or more in all (fe00794a5d62's 60, 70, 80, 200 and 300: 5)
_ROW_SAME_PT = 1.0      # a row of minor ticks on the axis's own line, its ends the same, within 1 pt (pdf-stress seed 24, a9a23eacb0e2: 0.0)


def _minor_row_logs(axes: list[Axis], page: Page) -> None:
    """An axis of two labelled ticks whose minor ticks, a row of shorter ones
    on its line, stand at 2, 3 ... 9 times a power of ten between them, is
    logarithmic (gnuplot's 0.1 and 1 alone: pdf-stress seed 24's
    a9a23eacb0e2; matplotlib's "2 x 10^2" and "3 x 10^2" over 60, 70 and 80:
    fe00794a5d62; log_patterns.log_by_tick_pattern)."""
    for a in axes:
        if a["map"]["kind"] != "linear" or a["map"]["n"] != 2 or len(a["labels"]) != 2 or not a["has_line"] or \
                not isinstance(a["ticks"], ScaleTicks):
            continue
        rows = [b for b in page.axis_facts.bare_axes if b["orient"] == a["orient"] and
                max(abs(b["pos"] - a["pos"]), abs(b["lo"] - a["lo"]), abs(b["hi"] - a["hi"])) <= _ROW_SAME_PT]
        ticks = sorted({round(c, 3) for b in [a, *rows] for c in b["tick_pos"]})
        if len(ticks) >= _ROW_TICKS_MIN and (m := log_by_tick_pattern(a["map"], a["ticks"], ticks, a["lo"], a["hi"])) is not None:
            a["map"] = m


_BARS_RATIO_MIN = 10      # labels ten times apart or more (Maj-Petr_PhD-084: 10 and 1000)
_BARS_MIN = 5             # five bars or more on one level (31)
_BARS_LEVEL_PT = 0.1      # within 0.1 pt (0.0)
_BARS_BELOW_STEP = 0.25   # a quarter of the labels' spacing below 0 or more (0.49)


def _bars_below_zero(a: Axis, c0: float, c1: float, c2: float, paths: Sequence[Path]) -> bool:
    """Do bars along axis `a` stand on one level that its linear scale, 0
    at c0, puts below zero, none reaching down from it?  Bars stand on 0,
    or on the least value of a log scale (Maj-Petr_PhD-084: a histogram of
    log counts, its y axis labelled 10 and 1000, its bars from 1)."""
    k = 0 if a["orient"] == "x" else 1
    up = 1.0 if c2 > c1 else -1.0
    ends: dict[int, int] = {}
    for p in paths:
        if not p.fill or len(p.subpaths) != 1 or (b := upright_rect(p.subpaths[0])) is None:
            continue
        lo, hi = (b[k], b[k + 2]) if up > 0 else (b[k + 2], b[k])
        # (within the plot, and not all of its height: a panel's background)
        if not (a["lo"] + _BARS_LEVEL_PT < min(lo, hi) and max(lo, hi) <= a["hi"] + _BARS_LEVEL_PT and
                (c0 - lo) * up >= _BARS_BELOW_STEP * abs(c2 - c1)):
            continue
        ends[round(lo / _BARS_LEVEL_PT)] = ends.get(round(lo / _BARS_LEVEL_PT), 0) + 1
    return len(ends) == 1 and max(ends.values()) >= _BARS_MIN


_LOG_MIN = 3            # a two-label log axis: 3 values or more
_LOG_REACH_STEP = 0.25  # a label's reach: a quarter step


def _two_label_log_axes(axes: list[Axis], paths: Sequence[Path], debug: bool = False) -> None:
    """An axis of two ticks, labelled v and 2v or v and 10^k v (both
    positive; more ticks mean labels left unread: jordan-teh-026), whose line runs on past where 0 would stand on a linear
    scale, by a label spacing or more, with no label there: a log scale
    (a linear one would label 0 and the negative values below).
    Seongmin-PhD-044's replace panel shows only 1000 and 2000 on its time
    axis (the other time axes are log 2), and read as linear its boxes
    went down to -2700 seconds.  The mapping is turned into a log one
    through the same two ticks.  Only on a page with another log axis
    whose labels step by the same ratio (histogram's small panels label
    2.5 and 5 on linear axes) - or when both labels are written as powers
    of ten ("10^2", "10^4"), which needs neither, or when bars stand on
    a level that the linear scale puts below zero (_bars_below_zero)."""
    ratios = set()
    for a in axes:
        m = a["map"]
        if is_nominal(a):
            continue
        vals = sorted(v for (_, v), _ in a["labels"] if v > 0)
        if m["kind"] == "log" and len(vals) >= _LOG_MIN:
            # (2, or a power of ten: Maj-Petr_PhD-077 labels 10, 1000,
            # 100000 on three panels and only 10 and 1000 on the fourth)
            for r in (2.0, 10.0, 100.0, 1000.0):
                if all(abs(b / x - r) <= 1e-6 * r for x, b in zip(vals, vals[1:])):
                    ratios.add(r)
    for a in axes:
        m = a["map"]
        labs = a["labels"]
        if is_nominal(a) or m["kind"] != "linear" or m.get("n") != 2 or len(labs) != 2 or not a["has_line"]:
            continue
        if len(a.get("ticks") or ()) != 2:
            continue                          # unlabelled ticks: labels left unread
        (c1, v1), (c2, v2) = sorted((p for p, _ in a["labels"]), key=lambda p: p[1])
        if v1 <= 0 or c1 == c2:
            continue
        ratio = v2 / v1
        # (labels written as powers of ten, 10^2 and 10^4, mark a log
        # axis by themselves: 2305.15675v1-015's log-log histogram, alone
        # on its page)
        powers = all(POWER_LABEL.match(text_of(tx).strip()) for _, tx in labs)
        c0 = -m["b"] / m["a"]                 # where 0 would stand
        if not powers and not any(abs(ratio - r) <= 1e-9 * r for r in ratios) and \
                not (ratio >= _BARS_RATIO_MIN and _bars_below_zero(a, c0, c1, c2, paths)):
            continue
        step = abs(c2 - c1)
        # the line runs on below the smaller label, unlabelled, past where 0
        # would stand and by a quarter step at least (ratio 100:
        # Maj-Petr_PhD-077's 10 and 1000, 0 within half a point of the 10)
        down = -1.0 if c2 > c1 else 1.0
        end = a["lo"] if down < 0 else a["hi"]
        reach = max(abs(c0 - c1), _LOG_REACH_STEP * step) - 0.5
        if not powers and ((end - c1) * down < reach or abs(c0 - c1) > abs(c0 - c2)):
            continue                          # 0 not beyond the smaller value
        la = (math.log10(v2) - math.log10(v1)) / (c2 - c1)
        # (the linear fit's other fields kept, by name: mypy's extra_checks
        # will not have a LinearMap spread into a LogMap)
        lm: LogMap = {"kind": "log", "a": la, "b": math.log10(v1) - la * c1,
                      "n": m["n"], "resid": m["resid"], "range": m["range"]}
        if "prefix_steps" in m:
            lm["prefix_steps"] = m["prefix_steps"]
        if "between" in m:
            lm["between"] = m["between"]
        # (an axis of numbers: its map was checked linear above)
        a["map"] = lm
        if debug:
            print("[debug] {}-axis at {:.2f}: labels {:g}, {:g} only, 0 inside the line: log scale".format(a["orient"], a["pos"], v1, v2), file=sys.stderr)


_ONE_LOG_EMS = 0.5        # a 10^k label within half a font size of the axis's ends
_ONE_LOG_GAP_EMS = 4      # and 4 font sizes of it
_ONE_LOG_TICKS = 5        # 5 ticks or more
_ONE_LOG_ALIGN_EMS = 0.4  # the label centred on its tick within 0.4 of a font size
_ONE_LOG_TOL_PT = 0.15    # minor ticks within 0.15 pt
_ONE_LOG_HITS = 4         # 4 minor ticks or more on the log pattern
_ONE_LOG_HIT_FRAC = 0.8   # 80% of them


def _one_label_log_axes(axes: list[Axis], numeric: list[Text], hs_open: list[Line], vs_open: list[Line], debug: bool = False, *,
                        page: Page) -> list[Axis]:
    """Log axes with a single label, scaled by their minor ticks.

    2401.16279-023 (matplotlib): the y axes of the two lower right graphs
    label one tick only, 10^2; below it stand unlabelled ticks whose gaps
    (9.87, 7.01, 5.43, 4.44, 3.75 ... pt) shrink as those between log10(2),
    log10(3) ... log10(9) do: the ticks of a log axis at 2x10^1 ... 9x10^1.
    The decade's length follows from them, and with it where 10^1 would
    stand.

    For an axis line with tick marks but no scale, and exactly one numeric
    label beside it, a power of ten 10^k at one of its ticks (within 0.4 of
    the label's size): every other tick on the line must stand where some
    m x 10^j (m = 1 ... 9) would on a log axis through 10^k with one
    decade length D (within max(0.15 pt, 1% of D)).  D is taken from each
    tick and value in turn and the D that places most ticks kept; it must
    place at least four ticks and 80% of them, at four or more different
    m (evenly spaced ticks place few at once), then it is refitted to
    those ticks by least squares.  Values grow along the page's
    coordinate (up, right)."""
    out: list[Axis] = []
    for b in list(page.axis_facts.bare_axes):
        orient, X, lo, hi = b["orient"], b["pos"], b["lo"], b["hi"]
        line = Line(lo, hi, X)
        if any(not is_nominal(a) for a in axes_on(axes + out, orient, line, 1.0)):
            continue
        ax = 1 if orient == "y" else 0         # coordinate along the axis
        near = []
        for t in numeric:
            if t.rotated:
                continue
            bb, s = t.bbox, t.size
            c = t.center[ax]
            if not lo - _ONE_LOG_EMS * s <= c <= hi + _ONE_LOG_EMS * s:
                continue
            gap = (X - bb[2]) if orient == "y" else (X - bb[3])   # left of / below the line
            if -0.5 <= gap <= _ONE_LOG_GAP_EMS * s:
                near.append(t)
        if len(near) != 1:
            continue
        t = near[0]
        m = re.fullmatch(r"\s*10\^([+-]?\d+)\s*", t.text.replace("−", "-"))
        if not m:
            continue
        k = int(m.group(1))
        # (the ticks only now, for the few lines with one 10^k label: every
        # bare line scanning all segments cost seconds on big pages)
        segs = hs_open if orient == "y" else vs_open
        ticks = sorted({round(p, 3) for s_lo, s_hi, p in segs
                        if (abs(s_lo - X) <= 0.5 or abs(s_hi - X) <= 0.5) and lo - 0.5 <= p <= hi + 0.5})
        if len(ticks) < _ONE_LOG_TICKS:
            continue
        s = t.size
        p0 = min(ticks, key=lambda p: abs(p - t.center[ax]))
        if abs(p0 - t.center[ax]) > _ONE_LOG_ALIGN_EMS * s:
            continue
        minor = [p for p in ticks if abs(p - p0) > TICK_SAME_PT]
        logs = sorted({j + math.log10(mm) for j in range(-4, 5) for mm in range(1, 10)} - {0.0})
        best = None
        for p in minor:
            for L in logs:
                D = (p - p0) / L
                if D <= 1.0:
                    continue
                tol = tolerance(_ONE_LOG_TOL_PT, LINE_TOL_FRAC, D)
                hits = []
                for q in minor:
                    r = (q - p0) / D
                    Lq = min(logs, key=lambda u: abs(u - r))
                    if abs(Lq - r) * D <= tol:
                        hits.append((q, Lq))
                mants = {round(10 ** (Lq - math.floor(Lq + 1e-9))) for _, Lq in hits}
                key = (len(hits), len(mants))
                if best is None or key > best[0]:
                    best = (key, D, hits, mants)
        if best is None:
            continue
        (n_hit, n_mant), D, hits, mants = best
        if n_hit < _ONE_LOG_HITS or n_hit < _ONE_LOG_HIT_FRAC * len(minor) or n_mant < _ONE_LOG_HITS:
            if debug:
                print(f'[debug] {orient}-axis at {X:.2f}: one label {t.text}, ticks fit no log pattern ({n_hit} of {len(minor)})', file=sys.stderr)
            continue
        D = exact_sum((q - p0) * Lq for q, Lq in hits) / exact_sum(Lq * Lq for _, Lq in hits)
        resid = max(abs((q - p0) / D - Lq) for q, Lq in hits)
        a = 1.0 / D
        mp: LogMap = {"kind": "log", "a": a, "b": k - a * p0, "n": 1, "resid": resid,
                      "range": 9.0 * 10.0 ** k, "one_label": True}
        pairs = ScaleTicks([(p0, 10.0 ** k)], [0.0], [t])
        if debug:
            print(f'[debug] {orient}-axis at {X:.2f}: one label {t.text} at {p0:.2f}, {n_hit} minor ticks on a log scale, '
                  f"decade {D:.2f} pt", file=sys.stderr)
        log_axis: Axis = {"orient": orient, "lo": lo, "hi": hi, "pos": X, "has_line": True,
                    "map": mp, "ticks": pairs, "labels": list(zip(pairs, pairs.items)),
                    "tick_pos": list(ticks), "label_ticks": False, "label_angle": 0,
                    "tick_len": b["tick_len"]}
        out.append(log_axis)
    return out


_ZERO_LOG_HITS = 4          # 4 minor ticks or more on the decades' log pattern
_ZERO_LOG_HIT_FRAC = 0.8    # 80% of the unlabelled ticks


def _zero_on_log_axes(axes: list[Axis], hs_open: list[Line], vs_open: list[Line], debug: bool = False) -> None:
    """A log axis one of whose labels reads 0: the figure's misprint of a
    power of ten.  1209.1411v2-012's panel (a) labels its log y axis 1, 0
    and 100 (Origin; the middle label lost its 1), and read as linear
    through the 0 and the 100 its points fell between 0 and 100 on a
    scale of their own.

    For an axis with a line, read as linear, whose labels are one 0 and
    powers of ten, one above it or several round it (none negative): the decade length D is the
    spacing of the powers of ten (one decade from the 0's tick to the next
    label when there is one power of ten), and the other ticks on the line
    must stand where m x 10^j (m = 2 ... 9) would on that log scale: at
    least four of them, 80% of the unlabelled ticks, at four or more
    different m (as _one_label_log_axes).  Then the 0 is the power of
    ten its tick stands for, and the axis is log through the labels.
    Values must grow along the page's coordinate (up, right)."""
    for a in axes:
        m = a["map"]
        if is_nominal(a) or m["kind"] != "linear" or not a["has_line"]:
            continue
        labs, ticks = a["labels"], a["ticks"]
        nums = [p for p, _ in labs]
        if len(nums) < 2:
            continue
        zeros = [c for c, v in nums if v == 0]
        pos = sorted((c, v) for c, v in nums if v > 0)
        # (each power once: the same label at two ticks is no log axis -
        # ticks-pgfplots-lualatex-c1d46251e3b3, pdf-stress)
        if len(zeros) != 1 or len(pos) != len(nums) - 1 or len({v for _, v in pos}) != len(pos):
            continue
        if not all(abs(math.log10(v) - round(math.log10(v))) < 1e-9 for _, v in pos):
            continue
        c0 = zeros[0]
        if len(pos) == 1 and pos[0][0] <= c0:
            continue                          # (the 0 below the one power of ten, or among several)
        if len(pos) >= 2:
            ds = [(c2 - c1) / (math.log10(v2) - math.log10(v1)) for (c1, v1), (c2, v2) in zip(pos, pos[1:])]
            if min(ds) <= 0 or max(ds) - min(ds) > LINE_TOL_FRAC * max(ds) + _ONE_LOG_TOL_PT:
                continue
            D = exact_sum(ds) / len(ds)
        else:
            D = pos[0][0] - c0
        if D <= 1.0:
            continue
        # (the decade at the 0's tick, by the nearest power of ten above it)
        k0 = math.log10(pos[0][1]) - round((pos[0][0] - c0) / D)
        if abs((pos[0][0] - c0) / D - round((pos[0][0] - c0) / D)) * D > tolerance(_ONE_LOG_TOL_PT, LINE_TOL_FRAC, D):
            continue
        orient, X = a["orient"], a["pos"]
        segs = hs_open if orient == "y" else vs_open
        on = sorted({round(p, 3) for s_lo, s_hi, p in segs
                     if (abs(s_lo - X) <= 0.5 or abs(s_hi - X) <= 0.5) and a["lo"] - 0.5 <= p <= a["hi"] + 0.5})
        labelled = [c for c, _ in nums]
        minor = [p for p in on if all(abs(p - c) > TICK_SAME_PT for c in labelled)]
        tol = tolerance(_ONE_LOG_TOL_PT, LINE_TOL_FRAC, D)
        hits, mants = 0, set()
        for p in minor:
            r = (p - c0) / D
            j = math.floor(r)
            mm = round(10 ** (r - j))
            if 2 <= mm <= 9 and abs(j + math.log10(mm) - r) * D <= tol:
                hits += 1
                mants.add(mm)
        if hits < _ZERO_LOG_HITS or hits < _ZERO_LOG_HIT_FRAC * len(minor) or len(mants) < _ZERO_LOG_HITS:
            continue
        v0 = 10.0 ** round(k0)
        pairs = [(c, v0 if v == 0 else v) for c, v in ticks]
        a["ticks"] = ScaleTicks(pairs, ticks.angles, ticks.items)
        a["labels"] = [((c, v0 if v == 0 else v), tx) for (c, v), tx in a["labels"]]
        la = 1.0 / D
        lm: LogMap = {"kind": "log", "a": la, "b": round(k0) - la * c0, "n": m["n"], "resid": m["resid"],
                      "range": m["range"]}
        a["map"] = lm
        if debug:
            print(f"[debug] {orient}-axis at {X:.2f}: label 0 at {c0:.2f} on a log scale ({hits} minor ticks on its "
                  f"decades of {D:.2f} pt): read as {v0:g}", file=sys.stderr)


def asked_logs(s: AxisSearch) -> None:
    """--log: the axes of the directions named (x, y) whose labels a log
    scale fits as well are log scales.  Two labels fit both, and are read as
    linear unless something on the page says otherwise (scales._fit_axis)."""
    for a in s.axes:
        if a["orient"] not in SETTINGS.log_axes or is_nominal(a) or a["map"]["kind"] == "log":
            continue
        m = fit_log([(c, float(v)) for (c, v), _ in a["labels"]])
        if m is not None:
            a["map"] = m


def warn_not_log(pno: int, graphs: Sequence[GraphOut], warnings: list[str]) -> None:
    """Warn of the axes --log names that no log scale fits."""
    for g in graphs:
        for k in SETTINGS.log_axes:
            a = g["x"] if k == "x" else g["y"]
            if not is_nominal(a) and a["map"]["kind"] != "log":
                warnings.append(f"page {pno} graph {g['no']}: --log {k}: its labels fit no log scale; read as {a['map']['kind']}")


_SPLIT_POS_PT = 1.0     # split halves of an axis: on one line within 1 pt
_SPLIT_GAP_STEPS = 2.5  # end to end within two and a half tick steps: one tick between (Teaching-disciplined-softdev-009: two)
_SPLIT_SCALE = 0.01     # read on one scale: slopes within 1%, a tick of each on the other's line within a tenth of a step


def _split_reach(a: Axis, b: Axis) -> float:
    """How far apart two halves of one axis may stand across: where one has
    no line, its place is its labels' side of the ticks, a tick's length
    from the other's line."""
    if a["has_line"] == b["has_line"] or not a["tick_len"] or not b["tick_len"] or \
            abs(a["tick_len"] - b["tick_len"]) > _SPLIT_POS_PT / 10:
        return 0.0
    return a["tick_len"] + _SPLIT_POS_PT / 10


def join_split_axes(s: AxisSearch) -> None:
    """Two linear axes on one line, end to end (within two and a half tick
    steps), each labelled, read on one scale, are one axis: Teaching-
    disciplined-softdev-009's y axes 5 ... 30 and 40 ... 65, its tick at
    35 found only by a third candidate that gave way to them, made two
    panels of one plot.  (Or an inset's axis cut where a legend's frame
    crosses it: pdf-stress seed 20's 351eb6c9767e.)  The ticks and labels
    are joined."""
    axes = s.axes
    joined = True
    while joined:
        joined = False
        for i, a in enumerate(axes):
            for j, b in enumerate(axes):
                if j <= i or a["orient"] != b["orient"] or abs(a["pos"] - b["pos"]) > max(_SPLIT_POS_PT, _split_reach(a, b)) or \
                        is_nominal(a) or is_nominal(b) or a["map"].get("kind") != "linear" or \
                        b["map"].get("kind") != "linear" or not a["labels"] or not b["labels"]:
                    continue
                lo, hi = (a, b) if a["lo"] <= b["lo"] else (b, a)
                ta, tb = sorted(lo["tick_pos"]), sorted(hi["tick_pos"])
                if len(ta) < 2 or len(tb) < 2:
                    continue
                step = min(ta[1] - ta[0], tb[1] - tb[0])
                ma, mb = lo["map"], hi["map"]
                if step <= 0 or not 0 <= tb[0] - ta[-1] <= _SPLIT_GAP_STEPS * step or \
                        abs(ma["a"] - mb["a"]) > _SPLIT_SCALE * abs(ma["a"]) or \
                        abs((ma["a"] * tb[0] + ma["b"]) - (mb["a"] * tb[0] + mb["b"])) > 0.1 * step * abs(ma["a"]):
                    continue
                labels = list(lo["labels"]) + list(hi["labels"])
                ticks = ScaleTicks(list(lo["ticks"]) + list(hi["ticks"]), list(lo["ticks"].angles) + list(hi["ticks"].angles),
                                   list(lo["ticks"].items) + list(hi["ticks"].items))
                m = fit_axis(ticks)
                if m is None or m.get("kind") != "linear":
                    continue
                merged = axis_copy(lo if lo["has_line"] or not hi["has_line"] else hi, lo=min(lo["lo"], hi["lo"]), hi=max(lo["hi"], hi["hi"]), ticks=ticks,
                                   tick_pos=ta + tb, labels=labels, map=m)
                axes[:] = [x for k, x in enumerate(axes) if k not in (i, j)] + [merged]
                if s.debug:
                    print(f"[debug] {a['orient']}-axis halves joined at {round(a['pos'], 2)}: {len(ta)} + {len(tb)} ticks",
                          file=sys.stderr)
                joined = True
                break
            if joined:
                break
