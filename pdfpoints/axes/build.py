"""Making an axis from a group of tick places and its labels, and the
helpers the ways of finding axes share.
"""

import bisect
import math
import sys

from ..geometry import median
from ..labels import assign_labels, nominal_axis, snapped_angle, split_labels_at_ticks
from ..scales import (
    LabelPairs, compose_month_axis, duration_axis, fit_axis, fix_short_year_centuries, nominal_map,
    piecewise_axis)
from ..text import month_index


_TICK_SAME_PT = 0.05         # ticks this close (pt) are one tick (filled and outlined)
_RUN_MIN_TICKS = 3    # an even run has 3 ticks or more
_INTERIOR_MIN_PT = 5  # a line runs into the plot by more than 5 pt


def _interior_side(a, perp_lines):
    """+1 / -1: the side of an axis line on which its plot box lies, from
    the perpendicular frame lines that meet the axis' ends (0 = unknown)."""
    if not a["has_line"]:
        return 0
    side = 0
    for end in (a["lo"], a["hi"]):
        for lo, hi, pos in perp_lines:
            if abs(pos - end) > 1.0:
                continue
            if abs(lo - a["pos"]) < 1.0 and hi - a["pos"] > _INTERIOR_MIN_PT:
                side += 1
            elif abs(hi - a["pos"]) < 1.0 and a["pos"] - lo > _INTERIOR_MIN_PT:
                side -= 1
    return (side > 0) - (side < 0)


_TICK_COLOURS = {"h": {}, "v": {}}       # orientation -> position -> colours


def _labels_in_use(axes, strong=False):
    """Ids of the text items that already label one of `axes` (with
    strong=True: of an axis fitted to three labels or more, or a category
    axis)."""
    return {id(tx) for a in axes
            if not strong or a["map"]["kind"] == "nominal" or a["map"].get("n", 0) > 2
            for _, tx in a.get("labels", ())}


def _axes_on(axes, orient, line, tol):
    """The axes of `axes` lying along `line` (lo, hi, pos), within `tol`."""
    lo, hi, pos = line
    return [b for b in axes if b["orient"] == orient and abs(b["pos"] - pos) <= tol and
            b["lo"] < hi and lo < b["hi"]]


_EVEN_GAPS_FRAC = 0.05  # evenly spaced: every gap within 5% of the median


def _evenly_spaced(cs):
    """Whether the sorted positions cs step evenly (within 5%)."""
    gaps = [q - p for p, q in zip(cs, cs[1:])]
    med = median(gaps)
    return med > 0 and all(abs(d - med) <= _EVEN_GAPS_FRAC * med for d in gaps)


_LABEL_TICK_EMS = 0.25  # ticks made up for labels: a quarter of the font size long


def _label_tick_group(line, cs, size, **flags):
    """A tick group for an axis without tick marks whose label centres `cs`
    stand in for the ticks: notional ticks a quarter of the labels' size
    long across the line (they decide how far away labels are looked for)."""
    pos = line[2]
    L = _LABEL_TICK_EMS * size
    return dict({"lo": pos - L, "hi": pos + L, "len": L, "grid": False, "label_ticks": True,
                 "pos": cs, "span": cs[-1] - cs[0]}, **flags)


_GROUP_TOL_PT = 0.05        # a tick group's line: within 0.05 pt
_GROUP_TOL_TICKS = 0.3      # or 0.3 tick lengths
_GRID_TOL_PT = 0.5           # line tolerances: at least 0.5 pt
_LINE_TOL_FRAC = 0.01       # positions on a line: within 1% of its length
_PANEL_BORDER_TICKS = 0.15  # a panel border is 0.15 tick spacings from any tick
_BORDER_LONGEST_FRAC = 0.4  # panel borders are 40% of the longest crossing line or more
_FRAME_MIN_PT = 30          # a frame side is 30 pt long or more
_LOW_LABEL_LINE_PT = 1.5  # labels set low: the y axis starts within 1.5 pt of the x line
_LOW_LABEL_DROP_PT = 3.0  # and runs 3 pt below it


def _low_category_labels(g, orient, line, m, axes, debug, *, page):
    """Category labels of an x axis drawn at a zero line inside the plot
    and set below the plot, at the foot of its y axis (Excel's "label
    position: low" - 3832783.3834484-004: the ticks at 0.00%, the names
    SELECT ... TPC-C under -5.00%, the bars below 0 kept clear of them).
    For an x axis line with ticks whose numbers are none or two (bar value
    labels by the line, "0.42%", "2.88%"), starting within 1.5 pt of a
    lined y axis with a scale that runs on below it (by 3 pt or more):
    category labels found as if the axis line were at that y axis's foot,
    one between each pair of ticks or at each tick, all of them.  Returns
    the labels, or None."""
    if orient != "x" or line is None or (m is not None and m["n"] > 2):
        return None
    alo, ahi, apos = line
    for y in axes:
        if y["orient"] != "y" or not y["has_line"] or y["map"]["kind"] == "nominal" or \
                abs(y["pos"] - alo) > _LOW_LABEL_LINE_PT or not y["lo"] < apos - _LOW_LABEL_DROP_PT < y["hi"]:
            continue
        lab = nominal_axis(g, orient, (alo, ahi, y["lo"]), debug, page=page)
        if lab is not None and len(lab) >= len(g["pos"]) - 1:
            return lab
    return None


# Helvetica / Arial digit metrics (1/1000 em): advance, ink left, ink right.
# Labels are centred by their advance width; a label drawn as outlines has
# only its ink box, which "1" (ink well right of its middle) and others pull
# off centre by up to 0.04 em.
_DIGIT_INK = {"0": (556, 37, 519), "1": (556, 101, 359), "2": (556, 26, 507),
              "3": (556, 34, 522), "4": (556, 25, 523), "5": (556, 32, 514),
              "6": (556, 38, 518), "7": (556, 37, 523), "8": (556, 38, 517),
              "9": (556, 42, 514), ".": (278, 87, 191), ",": (278, 87, 191),
              "-": (333, 44, 289), "\u2212": (584, 39, 545)}


def _advance_centre(t):
    """Middle of a horizontal label along x: of its advance box when known
    (real text), estimated from the ink box with standard digit metrics for
    a label drawn as outlines."""
    b = t["bbox"]
    s = t.get("text", "").strip()
    if not t.get("outlined") or not s or any(ch not in _DIGIT_INK for ch in s):
        return 0.5 * (b[0] + b[2])
    adv = sum(_DIGIT_INK[ch][0] for ch in s)
    ink_l = _DIGIT_INK[s[0]][1]
    ink_r = adv - _DIGIT_INK[s[-1]][0] + _DIGIT_INK[s[-1]][2]
    if ink_r <= ink_l:
        return 0.5 * (b[0] + b[2])
    scale = (b[2] - b[0]) / (ink_r - ink_l)
    return b[0] + (0.5 * adv - ink_l) * scale


_LABEL_LEVEL_EMS = 0.3  # labels in a row: level within 0.3 of a font size
_SLANT_MIN_DEG = 5    # slanted labels: 5 to 175 degrees
_SLANT_MAX_DEG = 175  # (not upright)
_SLANT_OFF_DEG = 15   # and over 15 degrees from vertical


def _slanted(t, orient):
    """A label turned at a slant to an x axis (not upright, not level)."""
    if orient != "x" or not t.get("rotated"):
        return False
    ang = abs(t.get("angle", 0.0)) % 180
    return _SLANT_MIN_DEG < ang < _SLANT_MAX_DEG and abs(ang - 90) > _SLANT_OFF_DEG


_FITTED_FRAC = 0.15  # labels on a fitted grid: within 15% of a step


def _fitted_grid(cs):
    """Evenly spaced positions fitted (least squares on their order) to
    the sorted positions cs, or None when one is more than 15% of a step
    off its place."""
    n = len(cs)
    mi = (n - 1) / 2.0
    mc = sum(cs) / n
    den = sum((i - mi) ** 2 for i in range(n))
    step = sum((i - mi) * (c - mc) for i, c in enumerate(cs)) / den
    if step <= 0:
        return None
    grid = [mc + (i - mi) * step for i in range(n)]
    if any(abs(c - q) > _FITTED_FRAC * step for c, q in zip(cs, grid)):
        return None
    return grid


def _far_from_all(x, sorted_vals, d):
    """Is x more than d away from every value of the sorted list?"""
    k = bisect.bisect_left(sorted_vals, x)
    return all(abs(x - sorted_vals[j]) > d for j in (k - 1, k) if 0 <= j < len(sorted_vals))


_FIT_MIN_TICKS = 3        # a fitted scale needs 3 ticks
_EXT_SPACING_FRAC = 0.03  # an extended tick: on the spacing within 3%
_EXTRA_GAPS_FRAC = 0.02   # extra ticks: gaps within 2% of the spacing
_RESID_SLACK = 1e-4       # residual allowance when comparing fits
_LONG_TICKS_PT = 8.0      # ticks spanning less than 8 pt
_LABEL_REACH_EMS = 6      # labels within 6 font sizes across the axis
_FEW_LABELS_TICKS = 6     # a two-label scale with 6 ticks or more


def axes_from_group(g, orient, line, numeric, axes, debug, *, page):
    """Turn one group of ticks (and the axis line it touches, if any) into
    an axis with a value mapping; appends to `axes`."""
    if line is not None and not g.get("grid") and not g.get("frame_ends") \
            and not g.get("extended") and len(g["pos"]) >= _FIT_MIN_TICKS:
        # evenly spaced ticks on a frame whose corners carry the end labels
        # without a tick (InDesign, Illustrator): the line's ends one
        # spacing beyond the outer ticks may be ticks too.  Kept only when
        # they let more labels fit than the ticks alone.
        pos = g["pos"]
        gaps = [b - a for a, b in zip(pos, pos[1:])]
        sp = median(gaps)
        extra = [e for e, t in ((line[0], pos[0]), (line[1], pos[-1]))
                 if abs(abs(t - e) - sp) <= _EXT_SPACING_FRAC * sp]
        if extra and all(abs(d - sp) <= _EXTRA_GAPS_FRAC * sp for d in gaps):
            nb = len(page.bare_axes)
            trial = []
            axes_from_group(dict(g, pos=sorted(pos + extra), extended=True), orient, line,
                            numeric, trial, False, page=page)
            base = []
            axes_from_group(dict(g, extended=True), orient, line, numeric, base, False, page=page)
            del page.bare_axes[nb:]
            mt = trial[0]["map"] if trial and trial[0]["map"]["kind"] != "nominal" else None
            mb = base[0]["map"] if base and base[0]["map"]["kind"] != "nominal" else None
            n_ext = mt["n"] if mt else 0
            n_base = mb["n"] if mb else 0
            # more labels, and (unless the ticks alone fit too few) a fit as
            # good: a label at the line's end that is not at a tick (an
            # axis starting before its first value) spoils the fit
            if n_ext > n_base and (n_base < _FIT_MIN_TICKS or
                                   mt["resid"] <= _FIT_MIN_TICKS * mb.get("resid", 0.0) + _RESID_SLACK):
                g = dict(g, pos=sorted(pos + extra))
            g = dict(g, extended=True)
    L = g["len"]
    tol = max(_GROUP_TOL_PT, _GROUP_TOL_TICKS * L)
    tmin, tmax = g["pos"][0], g["pos"][-1]
    if tmax - tmin < _LONG_TICKS_PT:
        # ticks within a few points of each other: strokes of markers or
        # error bars (with misread "labels" among them), not an axis
        if debug:
            print("[debug] %s-axis candidate: ticks at %s span under 8 pt" % (
                orient, ["%.2f" % p for p in g["pos"]]), file=sys.stderr)
        return False
    if line is not None:
        alo, ahi, apos = line
        # the end of the ticks away from the axis line
        far = g["lo"] if abs(apos - g["hi"]) < abs(apos - g["lo"]) else g["hi"]
        if g["lo"] + tol < apos < g["hi"] - tol:      # ticks cross the axis
            outers = [g["lo"], g["hi"]]
        else:
            # ticks normally point outwards with the labels beyond them, but
            # some programs (e.g. Excel) draw them inwards with the labels on
            # the other side of the axis line: try both, keep the better one
            # (grid lines standing in for ticks: labels beyond the axis line
            # first, then beyond the far ends of the grid lines)
            outers = [apos, far] if g.get("grid") else [far, apos]
    else:
        alo, ahi, apos = tmin, tmax, None
        outers = [g["lo"], g["hi"]]
    best = None
    # (only labels that can pair with these ticks: along the axis by the
    # ticks, across it within reach of a tick end - the pairing allows 5
    # label sizes - which spares a page of thousands of tick groups a scan
    # of every label for each: ArianeWuerbach-Phd-219)
    ka = 0 if orient == "x" else 1
    t_lo, t_hi = min(g["pos"]), max(g["pos"])
    o_lo, o_hi = min(outers), max(outers)
    near = [tx for tx in numeric
            if tx["bbox"][ka + 2] >= t_lo - 2 * (tx["size"] or 1.0) - 0.5 * (t_hi - t_lo) and
            tx["bbox"][ka] <= t_hi + 2 * (tx["size"] or 1.0) + 0.5 * (t_hi - t_lo) and
            tx["bbox"][3 - ka] >= o_lo - _LABEL_REACH_EMS * (tx["size"] or 1.0) and
            tx["bbox"][1 - ka] <= o_hi + _LABEL_REACH_EMS * (tx["size"] or 1.0)]
    for outer in outers:
        if apos is not None and abs(outer - apos) > 1e-9:
            sign = 1 if outer > apos else -1
        elif apos is not None:             # labels opposite the tick direction
            sign = -1 if far > apos else 1
        else:
            sign = 1 if outer == g["hi"] else -1
        pairs = assign_labels(g["pos"], orient, outer, sign,
                              split_labels_at_ticks(g["pos"], orient, near))
        if best is None or len(pairs) > len(best[0]):
            best = (pairs, outer)
    pairs, outer = best
    pairs = fix_short_year_centuries(pairs)
    pairs = compose_month_axis(pairs, numeric, orient, apos if apos is not None else outer)
    dur = duration_axis(pairs)
    if dur is not None:
        pairs, work = dur
    m = fit_axis(pairs, rescue=line is not None)
    if dur is not None and work is not None and (m is None or m["n"] < len(pairs)):
        # (a day of work, 8 hours, may be what the ticks are spaced by)
        mw = fit_axis(work, rescue=line is not None)
        if mw is not None and (m is None or mw["n"] > m["n"]):
            m, pairs = mw, work
    if apos is not None and (m is None or m["n"] < len(pairs)):
        pw = piecewise_axis(pairs, orient, apos, page=page)
        if pw is not None:
            m = pw
    if line is None and m is not None and m["kind"] != "nominal" and (
            m["n"] < _FIT_MIN_TICKS):
        # without an axis line, short parallel strokes (e.g. of '+'
        # markers) easily pass for ticks: demand a convincing labelling
        m = None
    if debug:
        print("[debug] %s-axis candidate: ticks at %s, line=%s, labels=%s, map=%s" % (
            orient, ["%.2f" % p for p in g["pos"]], line is not None,
            [(round(c, 2), v) for c, v in pairs], m), file=sys.stderr)
    lab = None
    low = _low_category_labels(g, orient, line, m, axes, debug, page=page)
    if low is not None:
        lab = low
    elif m is None or (m["n"] <= 2 and len(g["pos"]) >= _FEW_LABELS_TICKS):
        # no numbers, or two stray "numbers" (misread letters) on a long
        # row of ticks: try category labels
        lab = nominal_axis(g, orient, line, debug, page=page)
    if lab is not None:
        mi = [month_index(tx["text"]) if tx.get("text") else None for _, tx in lab]
        dated = None
        if all(v is not None for v in mi):
            # category labels that are month names: a date axis after all
            items = [dict(tx, value=float(v), month=v) for (_, tx), v in zip(lab, mi)]
            mp = LabelPairs([(t, float(v)) for ((t, _), _), v in zip(lab, mi)],
                            [0.0] * len(lab), items)
            mp = compose_month_axis(mp, numeric, orient, apos if apos is not None else outer)
            mm = fit_axis(mp)
            if mm is not None and mm["n"] == len(lab):
                dated = (mm, mp)
        if dated:
            m, pairs = dated
        elif len({(tx.get("text") or "").strip().lower() for _, tx in lab}) == 1 and \
                (lab[0][1].get("text") or "").strip():
            # (one name at every tick is no category axis: categories
            # differ - Seongmin-PhD-036's "W-ORBS" under each of two charts,
            # at the feet of their left axes, taken for ticks)
            m = None
        else:
            m = nominal_map(lab)
            pairs = LabelPairs([tv for tv, _ in lab], [0.0] * len(lab), [tx for _, tx in lab])
    if g.get("frame_ends") and m is not None and (m["kind"] == "nominal" or m["n"] < _FIT_MIN_TICKS):
        m = None
    if m is None:
        if line is not None and not g.get("frame_ends"):
            # a graph sharing another graph's labelled axis (stacked panels
            # with the labels under the bottom one only) keeps its own ticks
            page.bare_axes.append({"orient": orient, "pos": apos, "lo": alo, "hi": ahi,
                                   "tick_pos": list(g["pos"]), "tick_len": L})
        return False
    labels = list(zip(pairs, pairs.items))
    axis = {"orient": orient, "lo": alo, "hi": ahi,
            "pos": apos if apos is not None else outer,
            "has_line": line is not None, "map": m, "ticks": pairs, "labels": labels,
            "tick_len": L, "tick_pos": list(g["pos"]),
            "label_ticks": bool(g.get("label_ticks")),
            "low_labels": low is not None and lab is low,
            # (the labels' reading direction: a graph turned on the page)
            "label_angle": snapped_angle(getattr(pairs, "angles", []))}
    if g.get("label_ticks"):
        # label centres as ticks: the error bound the user asked for
        unc = label_tick_uncertainty(m, labels)
        if unc is not None:
            axis["tick_unc"] = unc
    axes.append(axis)
    return True


_UNC_EMS = 0.2  # tick uncertainty: 0.2 of the label size


def label_tick_uncertainty(m, labels):
    """How far (page points) the true positions may be from an axis whose
    ticks are its label centres: programs centre a label on its cap height,
    its em box or its ink - up to 0.2 of the font size apart (an R plot's
    labels sit 0.15 em above their ticks: the error bars against the
    paper's confidence intervals show it) - and the centres stray from the
    fitted scale by the largest residual.  None for
    category and broken axes."""
    if m is None or m["kind"] not in ("linear", "log") or not labels or m["a"] == 0:
        return None
    dev = 0.0
    for (c, v), _t in labels:
        if m["kind"] == "log":
            if v <= 0:
                continue
            v = math.log10(v)
        dev = max(dev, abs((v - m["b"]) / m["a"] - c))
    return _UNC_EMS * median(t.get("size") or 1.0 for _, t in labels) + dev
