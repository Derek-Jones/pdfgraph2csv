"""What pdf-habits.sh measured of a program's tick marks and tick labels,
put to use on a graph's axes (tick_figures; the pipeline calls it once a
graph's producer is known):

  * an axis with no tick marks takes the middles of its labels for them.
    Each program sets its labels off those places in a way of its own,
    always the same share of the text's size (matplotlib's y labels 0.030
    of it low, gnuplot's TikZ ones 0.083 high): the axis is moved back by
    it (label_shift);
  * an axis with tick marks is as good as the marks: bokeh and vega put
    them on whole pixels, up to 0.4 and 0.6 pt off the values they stand
    for, while their markers are exact.  How far a value read through them
    may be off (scale_uncertainty) goes into the digits written, the JSON
    output's uncertainties and a warning.
"""

from __future__ import annotations

import math
from typing import Any, Callable, Union, cast

from ..geometry import exact_sum, median
from ..model import (
    Axis,
    Bar,
    GraphGeometry,
    GraphOut,
    Label,
    LinearMap,
    LogMap,
    Path,
    Point,
    ScaleAxis,
    is_nominal,
)
from .profiles import Profile

_LEVEL_DEG = 2.0       # labels turned within 2 degrees of level, 45 or 90 are of that row
_SETTABLE_EMS = 0.2    # a larger shift is an alignment a user sets otherwise (ggplot2's x labels on end: 0.38, none with vjust = 0.5), not taken off
_KNOWN_EMS = 0.02      # what is left of a level row's shift once taken off: pdf-habits' SHIFT_VARIES_EMS (two machines: 0.001)
_SCALE_WARN_PT = 0.1   # a scale off by 0.1 pt or more (bokeh 0.26, vega 0.4; the next, gnuplot's postscript, 0.02)
_SNAPPED_MIN = 4       # four ticks or more (bokeh's probes: five and seven)
_SNAPPED_PT = 0.05     # ticks on whole pixels: a scale leaving 0.05 pt or more (bokeh's probes 0.15 to 0.35; half a pixel is 0.375)
_CSS_PIXEL = 0.75      # an SVG's pixel is 0.75 pt (rsvg, cairosvg and Inkscape write points)
_SNAPPED_UNITS = 0.02  # each a whole number of pixels from the first to 0.02 (0.001)
_SCALE_LIMITS = 2.0    # and by twice as much as the markers

# the scales moved on a page: id of the scale as it was -> (it, the scale moved, by how much, whether little is left)
MovedScales = dict[int, tuple[Union[LinearMap, LogMap], Union[LinearMap, LogMap], float, bool]]


def _row_of(labels: list[Label], pos: float, orient: str) -> tuple[str, float]:
    """(Which row of the probes an axis's labels are like: "y" or "x"
    (level), "x45" or "x90" (under the axis, reading up), "slant" at another
    angle; "" for none; the angle)."""
    turns = {round(t.angle % 360.0) for t in labels if hasattr(t, "angle")}
    if len(turns) != 1:
        return "", 0.0
    turn = turns.pop()
    if min(turn, 360 - turn) <= _LEVEL_DEG:
        return orient, turn
    if orient == "x" and turn < 90 + _LEVEL_DEG and all(t.center[1] < pos for t in labels):
        return next((f"x{d}" for d in (45, 90) if abs(turn - d) <= _LEVEL_DEG), "slant"), turn
    return "", turn


def _by_end(labels: list[Label], ticks: list[float]) -> bool:
    """Were slanted labels placed by their ends (nearer the places taken for
    ticks), not by their middles?"""
    ends = median(abs(t.p1[0] - c) for t, c in zip(labels, ticks))
    return ends < median(abs(t.center[0] - c) for t, c in zip(labels, ticks))


def label_shift(prof: Profile, guess: str, a: Axis) -> tuple[float, bool] | None:
    """(How far along the axis, page points, the places taken from its
    labels lie from the true ones, by the graph's producer; whether what is
    left is small: a level row's, by a version measured - matplotlib 3.11
    sets labels on end 0.016 of their size otherwise than 3.10, level ones
    alike); None when that is not known: another font than the one measured,
    text drawn as shapes, routes that differ."""
    labels = [t for _, t in a.get("labels") or ()]
    if not a.get("label_ticks") or not a.get("tick_unc") or not labels or a["map"]["kind"] not in ("linear", "log"):
        return None
    row, turn = _row_of(labels, a["pos"], a["orient"])
    fonts = {(getattr(t, "font", None) or "") for t in labels}
    if not row or len(fonts) != 1 or not (font := fonts.pop()):
        return None
    ems = prof.slant_shift(turn, font, guess) if row == "slant" else prof.label_shift(row, font, guess)
    if ems is None or abs(ems) > _SETTABLE_EMS:
        return None
    if row in ("x45", "slant") and prof.slanted_by_end(guess) is not _by_end(labels, [c for (c, _v), _t in a.get("labels") or ()]):
        return None
    return ems * median(t.size for t in labels), row in ("x", "y") and not prof.version_note


def _moved(m: LinearMap | LogMap, shift: float) -> LinearMap | LogMap:
    """A linear or log scale read `shift` further along."""
    out: dict[str, Any] = {**m, "b": m["b"] + m["a"] * shift}
    if days := out.get("days"):
        out["days"] = (days[0], days[1] + days[0] * shift)
    if months := out.get("months"):
        out["months"] = [(c - shift, v) for c, v in months]
    return cast("LinearMap | LogMap", out)


def scale_uncertainty(accuracy_pt: float, ticks: list[float], lo: float, hi: float) -> float | None:
    """How far (page points) a value read through a scale fitted to `ticks`
    may be off at the worse end of its axis, each tick good to
    `accuracy_pt` (twice its largest distance from its place): that
    distance times the fit's leverage there (bokeh's probe, seven ticks:
    0.26 pt; measured 0.15)."""
    n = len(ticks)
    if n < 2:
        return None
    mid = exact_sum(ticks) / n
    spread = exact_sum((c - mid) ** 2 for c in ticks)
    if spread <= 0:
        return None
    return accuracy_pt / 2 * math.sqrt(1 / n + max(lo - mid, hi - mid, mid - lo, mid - hi) ** 2 / spread)


def _seen_off(a: Axis, ticks: list[tuple[float, float]], unit: float) -> float:
    """How far (page points) an axis's ticks are seen to stand off their
    values' places, where that is a program's putting them on whole units of
    its drawing (`unit` page points: a pixel, or the point an SVG's pixels
    were converted to): unevenly spaced, each a whole
    number of units from the next, their scale leaving _SNAPPED_PT or more;
    0 otherwise (numbers rounded in the labels leave as much, no whole
    units)."""
    m = a["map"]
    if m["kind"] != "linear" or m["a"] == 0 or len(ticks) < _SNAPPED_MIN:
        return 0.0
    off = max(abs((v - m["b"]) / m["a"] - c) for c, v in ticks)
    if off < _SNAPPED_PT:
        return 0.0
    for pixel in (unit, _CSS_PIXEL * unit):
        gaps = [(c - ticks[0][0]) / pixel for c, _v in ticks]
        if all(abs(g - round(g)) <= _SNAPPED_UNITS for g in gaps):
            return off
    return 0.0


def _drawn_scale(paths: list[Path], g: GraphGeometry) -> float | None:
    """The page points per unit of the space most of a graph's paths were
    drawn in."""
    x0, y0, x1, y1 = g["rect"]
    count: dict[float, int] = {}
    for p in paths:
        x, y = p.subpaths[0].start
        if p.draw.scale and x0 <= x <= x1 and y0 <= y <= y1:
            count[p.draw.scale] = count.get(p.draw.scale, 0) + 1
    return max(count, key=lambda s: count[s]) if count else None


def tick_figures(g: GraphGeometry, prof: Profile | None, guess: str, paths: list[Path], shared: MovedScales,
                 warn: Callable[[str], Any]) -> None:
    """The measured shift of its labels taken off each axis of graph `g`
    without tick marks, and the uncertainty of the scale noted on each
    with them.  `shared`: the scales moved on this page, by the id of the
    scale as it was: panels that share one share it moved."""
    if prof is None or not prof.routes or g.get("rot"):
        return
    axes: list[Axis] = [cast("dict[str, Axis]", g)[k] for k in ("x", "y", "x2", "y2", "y3") if k in g]
    for a in axes:
        found = None if a.get("label_shift") is not None or id(a["map"]) in shared else label_shift(prof, guess, a)
        if found is not None:
            m = cast("LinearMap | LogMap", a["map"])
            shared[id(m)] = (m, _moved(m, found[0]), *found)
    scale = None
    for a in axes:
        if (moved := shared.get(id(a["map"]))) is not None:
            _old, cast(ScaleAxis, a)["map"], shift, level = moved
            a["label_shift"] = shift
            if level and a.get("tick_unc") and a.get("labels"):
                # (the label size's share of the bound: axes.build.label_tick_uncertainty)
                size = median(t.size for _, t in a.get("labels") or ())
                a["tick_unc"] = max(0.0, a["tick_unc"] - _SETTABLE_EMS * size) + _KNOWN_EMS * size
        elif not a.get("label_ticks") and not a.get("from_labels") and a["map"]["kind"] in ("linear", "log", "func"):
            scale = scale or _drawn_scale(paths, g)
            ticks = [(float(c), float(v)) for c, v in cast("list[Point]", a.get("ticks") or [])]
            seen = _seen_off(a, ticks, scale) if scale else 0.0
            acc = prof.tick_accuracy(scale, guess, seen) if scale else None
            places = [c for c, _v in ticks]
            if acc and (unc := scale_uncertainty(acc, places, a["lo"], a["hi"])) is not None:
                a["scale_unc"] = unc
                marks = (prof.accuracy or 0.0) * (scale or 0.0) / 2
                if unc >= _SCALE_WARN_PT and unc >= _SCALE_LIMITS * marks:
                    # (seen in the graph: on whole pixels, whichever program put them there)
                    warn("graphs written by {}{}: tick marks {}up to {:.2g} pt from the places of their values: the values read through "
                         "them are no better than that".format(
                             prof.producer, f" (Creator {prof.creator})" if prof.creator else "", "on whole pixels, " if seen else "", acc / 2))


_FEET_MIN = 3          # three bars or more on one foot (pdf-stress seed 2612, 43ac902a034e: 14)
_FEET_LEVEL_PT = 0.05  # level within 0.05 pt (0.0)
_FEET_OFF_EMS = 0.3    # a number's middle off the feet it names by under 0.3 of its size (0.12: matplotlib's in another font than the one measured)


def feet_shift(g: GraphOut, bars: list[Bar]) -> None:
    """The y scale of a graph without tick marks, read from the middles of
    its numbers, moved to the feet of its bars, where one of the numbers
    stands beside them: how far a program sets its numbers off their places
    changes with the font."""
    y = g["y"]
    if is_nominal(y) or y["map"]["kind"] != "linear" or not y.get("label_ticks") or y.get("label_shift") is not None or not y["labels"]:
        return
    feet = [b.base for b in bars if b.base is not None and not b.horizontal]
    if len(feet) < _FEET_MIN or max(feet) - min(feet) > _FEET_LEVEL_PT:
        return
    (at, _v), t = min(y["labels"], key=lambda e: abs(e[0][0] - feet[0]))
    shift = at - feet[0]
    if abs(shift) <= _FEET_OFF_EMS * t.size:
        y["map"], y["label_shift"] = _moved(y["map"], shift), shift
