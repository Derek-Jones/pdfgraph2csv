"""Axes across panels: long lines cut at panel borders, axes between facing
panels, frame sides, a long line's labels shared out.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..geometry import exact_sum, median, mid_x
from ..model import (
    Axis,
    Line,
    Orient,
    Text,
    TickGroup,
    is_nominal,
    label_box,
    label_centre,
)
from ..spatial import SortedIndex
from .build import axes_from_group
from .categories import category_label_ticks_axis, number_category_ticks_axis
from .checks import ticks_in_labels
from .group_tools import (
    BORDER_LONGEST_FRAC,
    GRID_TOL_PT,
    GROUP_TOL_TICKS,
    LINE_TOL_FRAC,
    PANEL_BORDER_TICKS,
    RUN_MIN_TICKS,
    TICK_SAME_PT,
    axes_on,
    crossed_samples,
    far_from_all,
)
from .labelled import label_ticks_axis

if TYPE_CHECKING:
    from ..page import Page
    from . import AxisSearch


def detect_panel_axes(s: AxisSearch) -> None:
    """Axes reworked across panels: lines clipped at panel borders, axes
    between facing panels, frame sides; then axes whose ticks fall in their
    own labels go."""
    axes, debug, page = s.axes, s.debug, s.page
    hs_lines, vs_lines, hs_dark, vs_dark = s.hs_lines, s.vs_lines, s.hs_dark, s.vs_dark
    hs_open, vs_open, numeric = s.hs_open, s.vs_open, s.numeric
    _clip_at_panel_borders(axes, hs_dark, vs_dark, page=page)
    _between_facing_axes(axes, debug, page=page)
    _frame_side_axes(axes, hs_lines, vs_lines, hs_open, vs_open, numeric, debug, page=page)
    axes[:] = [a for a in axes if not ticks_in_labels(a)]


_PANEL_TITLE_FRAC = 0.08  # a panel's title strip: 8% of the line or less
_STEP_TOL_FRAC = 0.02     # an even step: within 2%
_STEP_TOL_PT = 0.1        # plus 0.1 pt


def _clip_at_panel_borders(axes: list[Axis], hs_dark: list[Line], vs_dark: list[Line], *, page: Page) -> None:
    """An axis line run along side-by-side lattice panels whose labelled
    ticks all lie in one panel (ArianeWuerbach-Phd-064: the x axis of the
    Female panel at the bottom, of the Male panel at the top, each line
    across both panels; R lattice's alternating axes) ends at the panel
    border beyond them: a long frame line ending on it away from any tick.
    Only when the ticks beyond the border repeat the labelled ones without
    labels (three or more, spaced alike); they are a bare axis (they may
    lend a scale).  A short end beyond a border (8% of the line or less)
    with no tick and a text in it is a strip, a panel's title box: the axis
    ends below it."""
    for a in axes:
        if not a["has_line"] or not a.get("ticks") or is_nominal(a):
            continue
        lo, hi, pos = a["lo"], a["hi"], a["pos"]
        perp = hs_dark if a["orient"] == "y" else vs_dark
        tol = max(GRID_TOL_PT, GROUP_TOL_TICKS * (a.get("tick_len") or 1.0))
        allpos = sorted(a.get("tick_pos") or [c for c, _ in a["ticks"]])
        # (a border ends on the axis line: it does not cross it)
        # (nor is a tick of the plot beside it a border, where grid lines stand
        # for the ticks and reach far: pdf-stress seed 13's 807e4c18604d)
        meet = [Line(plo, phi, pp) for plo, phi, pp in perp
                if phi - plo > tol and lo + tol < pp < hi - tol and (abs(plo - pos) <= tol or abs(phi - pos) <= tol)
                and far_from_all(pp, allpos, PANEL_BORDER_TICKS)]
        if not meet:
            continue
        longest = max(phi - plo for plo, phi, _ in meet)
        cuts = sorted({round(pp, 3) for plo, phi, pp in meet if phi - plo >= BORDER_LONGEST_FRAC * longest})
        lab = sorted(c for c, _ in a["ticks"])
        if len(lab) < 2:
            continue
        step = median([q - p for p, q in zip(lab, lab[1:])])
        left = [c for c in cuts if c > max(lab)]
        right = [c for c in cuts if c < min(lab)]
        new_lo = max(right) if right else lo
        new_hi = min(left) if left else hi
        if (new_lo, new_hi) == (lo, hi):
            continue
        # beyond the border, the same ticks again without labels (three or
        # more, spaced as the labelled ones): the next panel's axis
        beyond, strip, uneven = [], False, False
        for b_lo, b_hi in ((lo, new_lo), (new_hi, hi)):
            if b_hi - b_lo <= 1.0:
                continue
            rest = [t for t in allpos if b_lo + PANEL_BORDER_TICKS < t < b_hi - PANEL_BORDER_TICKS]
            if not rest and b_hi - b_lo <= _PANEL_TITLE_FRAC * (hi - lo) and _titled(a, b_lo, b_hi, meet, page=page):
                strip = True
                continue        # a strip (panel title box) at the line's end
            gaps = [q - p for p, q in zip(rest, rest[1:])]
            if len(rest) < RUN_MIN_TICKS or any(abs(g - step) > _STEP_TOL_FRAC * step + _STEP_TOL_PT for g in gaps):
                uneven = True
                break
            beyond.append((b_lo, b_hi, rest))
        if uneven or not (beyond or strip):
            continue
        for b_lo, b_hi, rest in beyond:
            page.axis_facts.bare_axes.append({"orient": a["orient"], "pos": pos, "lo": b_lo, "hi": b_hi,
                                   "tick_pos": rest, "tick_len": a.get("tick_len")})
        a["lo"], a["hi"] = new_lo, new_hi
        if a.get("tick_pos"):
            a["tick_pos"] = [t for t in a["tick_pos"] if new_lo - PANEL_BORDER_TICKS <= t <= new_hi + PANEL_BORDER_TICKS]


_TITLED_PT = 0.5  # a border within 0.5 pt of the strip's ends


def _titled(a: Axis, b_lo: float, b_hi: float, meet: list[Line], *, page: Page) -> bool:
    """Does a text lie in the end piece (b_lo, b_hi) of axis a's line,
    beside the borders ending there (a lattice strip holds its panel's
    name: "Female", "Male")?"""
    k = 0 if a["orient"] == "x" else 1
    span = [(plo, phi) for plo, phi, pp in meet if b_lo - _TITLED_PT <= pp <= b_hi + _TITLED_PT]
    if not span:
        return False
    plo, phi = min(s[0] for s in span), max(s[1] for s in span)
    for t in page.text_facts.nominal_texts:
        c = label_centre(t)
        if c and b_lo < c[k] < b_hi and plo <= c[1 - k] <= phi and t.text.strip():
            return True
    return False


_FACING_MIN_PT = 30  # facing axes are 30 pt apart or more


def _between_facing_axes(axes: list[Axis], debug: bool, *, page: Page) -> None:
    """A category x axis with no line and no ticks between two y axes
    that face each other (Seongmin-PhD-036: R barplot()s with a scale on
    each side, axis() drawn for y only, the bar groups named by slanted
    labels under them): neighbouring y axes with lines and numeric scales,
    the left one labelled on its left and the right one on its right,
    whose lines start at one height (within 1 pt), with no x axis between
    them there; the stretch between their feet is the axis line, and the
    category labels under it its categories (category_label_ticks_axis)."""
    ys = sorted((a for a in axes if a["orient"] == "y" and a["has_line"] and
                 a["map"]["kind"] in ("linear", "log") and a.get("labels")),
                key=lambda a: (round(a["lo"]), a["pos"]))

    def side(a: Axis) -> int:
        cs = [mid_x(tx.bbox) for _, tx in a["labels"] if label_box(tx)]
        return 0 if not cs else (-1 if exact_sum(cs) / len(cs) < a["pos"] else 1)
    for a, b in zip(ys, ys[1:]):
        if abs(a["lo"] - b["lo"]) > 1.0 or b["pos"] - a["pos"] < _FACING_MIN_PT or \
                side(a) != -1 or side(b) != 1:
            continue
        lo, hi, pos = a["pos"], b["pos"], 0.5 * (a["lo"] + b["lo"])
        if any(x["orient"] == "x" and abs(x["pos"] - pos) <= 2.0 and
               x["lo"] < hi - 1 and x["hi"] > lo + 1 for x in axes):
            continue
        category_label_ticks_axis("x", Line(lo, hi, pos), axes, debug, page=page)


_FRAME_SIDE_MIN_PT = 20  # a frame side axis runs 20 pt or more
_FRAME_TICK_FRAC = 0.1   # its ticks under 10% of its length
_FRAME_TICK_PT = 0.5     # touching it within 0.5 pt


def _frame_side_axes(axes: list[Axis], hs_lines: list[Line], vs_lines: list[Line], hs_open: list[Line], vs_open: list[Line], numeric: list[Text], debug: bool, *,
                     page: Page) -> None:
    """Axes on the sides of a plot frame whose end labels sit at the
    frame's corners without a tick (and that may have only one tick of
    their own: a right-hand scale of 0.01, 0.1, 1 with a tick at 0.1 only).
    For each axis found with a line, the perpendicular frame lines starting
    at its ends that carry no axis yet are tried with their two ends (and
    any ticks touching them) as tick positions; at least three labels must
    fit."""
    filed = {"y": SortedIndex(vs_open, key=lambda ln: ln[2]), "x": SortedIndex(hs_open, key=lambda ln: ln[2])}
    for a in list(axes):
        if not a["has_line"]:
            continue
        orient: Orient = "y" if a["orient"] == "x" else "x"
        lines = vs_lines if orient == "y" else hs_lines
        ticks = hs_open if orient == "y" else vs_open
        span = a["hi"] - a["lo"]
        tol = max(1.0, LINE_TOL_FRAC * span)
        for end in (a["lo"], a["hi"]):
            for lo, hi, pos in lines:
                if abs(pos - end) > tol or hi - lo < _FRAME_SIDE_MIN_PT:
                    continue
                if not (abs(lo - a["pos"]) <= tol or abs(hi - a["pos"]) <= tol):
                    continue                  # does not start at the axis line
                if axes_on(axes, orient, Line(lo, hi, pos), tol):
                    continue                  # already an axis
                own = [(tlo, thi, tp) for tlo, thi, tp in ticks
                       if lo + tol < tp < hi - tol and thi - tlo < _FRAME_TICK_FRAC * (hi - lo)
                       and (abs(tlo - pos) <= _FRAME_TICK_PT or abs(thi - pos) <= _FRAME_TICK_PT
                            or tlo < pos < thi)]
                by_ends: dict[tuple[float, float], list[float]] = {}
                for tlo, thi, tp_ in own:
                    by_ends.setdefault((round(tlo, 1), round(thi, 1)), []).append(tp_)
                keys = {t for (tlo, thi), at in by_ends.items() for t in crossed_samples(at, tlo, thi, filed[orient])}
                own = [t for t in own if t[2] not in keys]
                L = max([thi - tlo for tlo, thi, _ in own] or [2.0])
                tp: list[float] = []
                for q in sorted([lo, hi] + [t for _, _, t in own]):
                    if not tp or q - tp[-1] > TICK_SAME_PT:
                        tp.append(q)
                g: TickGroup = {"lo": pos - L, "hi": pos + L, "len": L, "grid": False, "frame_ends": True,
                     "pos": tp}
                g["span"] = g["pos"][-1] - g["pos"][0]
                # (numbers that follow no scale first: the line's ends would
                # pair the first and last of them as a two-label scale -
                # VaskeBeaman2006-Lessonslearned-003's 1 ... 150 under bars
                # for days 1, 2 ... 20, 21, ... 198; the rule declines rows
                # that fit a scale)
                if number_category_ticks_axis(orient, Line(lo, hi, pos), axes, debug, page=page):
                    continue
                if not axes_from_group(g, orient, Line(lo, hi, pos), numeric, axes, debug, page=page) and \
                        not label_ticks_axis(orient, Line(lo, hi, pos), numeric, axes, debug, page=page):
                    category_label_ticks_axis(orient, Line(lo, hi, pos), axes, debug, page=page)
