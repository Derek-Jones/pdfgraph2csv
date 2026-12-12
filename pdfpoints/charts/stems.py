"""The stems of stem (lollipop) plots: upright strokes from the baseline to
a marker.
"""

from __future__ import annotations

import math

from ..geometry import median, single_line, tolerance
from ..model import Axis, GraphOut, Path, Symbol
from ..scales import map_number

_STEM_FOOT_PT = 0.25     # a stem's foot: within 0.25 pt of the zero line
_STEM_EDGE_PT = 0.3      # the plot's edge: within 0.3 pt
_STEM_EDGE_FRAC = 0.003  # or 0.3% of its width
_STEM_ON_TICK_PT = 0.1   # a stem on a tick: within 0.1 pt
_STEM_UPRIGHT_PT = 0.01  # upright within 0.01 pt
_STEM_MAX_FRAC = 0.99    # under 99% of the plot's height
_STEMS_EVEN_MIN = 4      # evenly spaced stems: 4 or more
_STEMS_EVEN_PT = 0.05    # gaps equal within 0.05 pt
_STEM_HEIGHTS_MIN = 3    # 3 heights or more
_STEM_SPINE_PT = 2.5     # an axis line set in from the plot box's side by up to 2.5 pt
_STEM_ON_AXIS_PT = 0.5   # a stroke on the y axis's own line (within 0.5 pt) is that line
_STEM_LEVEL_FRAC = 0.5   # stems of one height on the zero line: over half the plot high


_LOG_MINOR = 0.02  # a log minor tick: a whole multiple of a power of ten within 2%


def _log_minor(xa: Axis, x: float) -> bool:
    """Does page position x on log axis xa stand at a whole multiple (2 to
    9) of a power of ten, within 2%?"""
    m = xa["map"]
    if m["kind"] == "nominal":
        return False
    v = float(map_number(m, x))
    if v <= 0:
        return False
    k = v / 10 ** math.floor(math.log10(v))
    return bool(abs(k - round(k)) <= _LOG_MINOR * k)


def find_stems(graph: GraphOut, paths: list[Path], marks: list[Symbol] | tuple[Symbol, ...]) -> tuple[list[Symbol], set[int]]:
    """Stems of a stem plot: thin vertical strokes standing on the graph's
    baseline (its x axis line, or the line of value 0), each one data point
    at its free end (jordan-teh-026: the atoms of a Dirichlet process
    draw, their masses on the y axis).  Returns (stems, ids of `marks` that
    are stems of no height).

    A stem is a stroked open subpath of one straight segment, vertical
    within 0.01 pt, with one end on a baseline (within 0.25 pt) and inside
    the plot's x range, not on the plot's left or right edge (frame, y
    axis) and shorter than 99% of the plot's height (grid lines), and not
    dashed up to the plot's top (grid lines from a line of value 0).  A stroke
    of no length on the baseline is a stem of no height (an atom of
    negligible mass), and so is a filled dot no larger than 1 pt centred on
    it: Ghostscript draws a round-capped stroke of no length as a dot.
    Tick marks standing on the axis are not stems: a stroke as long as the
    axis's ticks (within 0.1 pt) at a tick position on the run of its
    labelled ticks, or four or more strokes of one length evenly spaced on
    the axis line (minor ticks).  A plot counts as a stem plot only with at least three
    stems with height whose heights differ (by more than 1 pt and more
    than the ticks' length): a row of equal strokes is ticks or a
    pattern, not data - unless they stand on a line of value 0 inside the
    plot and rise over half its height, short of its top.  A stroke up to
    the plot's top within 2.5 pt of its side is an axis line set apart."""
    x0, y0, x1, y1 = graph["rect"]
    w, h = x1 - x0, y1 - y0
    bases = [y0]
    ym = graph["y"]["map"]
    if ym["kind"] == "linear" and ym["a"]:
        yz = -ym["b"] / ym["a"]                  # where value 0 is
        if y0 + _STEM_FOOT_PT < yz < y1:
            bases.append(yz)
    tol = _STEM_FOOT_PT
    edge = tolerance(_STEM_EDGE_PT, _STEM_EDGE_FRAC, w)
    xa = graph["x"]
    tick_len = xa.get("tick_len") or 0.0
    labelled: list[float] = sorted(p for p, _ in xa.get("ticks", ()))
    step = median([b - a for a, b in zip(labelled, labelled[1:])]) if len(labelled) >= 2 else None

    def on_tick_run(x: float) -> bool:
        if not step or step <= 0:
            return False
        # (at a labelled tick, or on their run: the labels' places are
        # rounded, so a run of six steps drifts - langdon_2022_TELO-019's
        # 2000 tick 0.1 pt off it)
        if any(abs(t - x) <= _STEM_ON_TICK_PT for t in labelled):
            return True
        k = round((x - labelled[0]) / step)
        return abs(labelled[0] + k * step - x) <= _STEM_ON_TICK_PT

    found: dict[tuple, Symbol] = {}                # (x, base, top) -> stem
    yax = graph["y"]
    ya_line = yax["pos"] if yax.get("has_line") else None
    for p in paths:
        if not p.stroke or p.fill:
            continue
        for sp in p.subpaths:
            seg = None if sp.closed else single_line(sp)
            if seg is None:
                continue
            a, b = seg
            if abs(a[0] - b[0]) > _STEM_UPRIGHT_PT:
                continue
            x = (a[0] + b[0]) / 2
            if not (x0 + edge < x < x1 - edge):
                continue
            spine = min(x - x0, x1 - x) <= _STEM_SPINE_PT
            if ya_line is not None and abs(x - ya_line) <= _STEM_ON_AXIS_PT:
                # (the y axis line itself, from 0 to the top label, 2.6 pt
                # in from the plot box's side: BassModelWithExplanatory-
                # Parameters-003's Excel axes, read as one stem)
                continue
            for base in bases:
                if abs(a[1] - base) <= tol:
                    top = b[1]
                elif abs(b[1] - base) <= tol:
                    top = a[1]
                else:
                    continue
                if not (y0 - tol <= top <= y1 + tol) or abs(top - base) >= _STEM_MAX_FRAC * h:
                    break
                if spine and abs(top - y1) <= _STEM_EDGE_PT:
                    # (an axis line set apart from the plot box, up to its
                    # top: 2609.19924v1-0017's spines, 2 pt in)
                    break
                if p.dash and abs(top - y1) <= _STEM_EDGE_PT:
                    # (a dotted grid line from the line of value 0 to the
                    # plot's top: 2609.19924v1-0017's TP panels)
                    break
                # (the foot the plot box's, or a line of value 0 on it:
                # langdon_2022_TELO-019's log axis labels its foot "0")
                if (tick_len and abs(base - y0) <= _STEM_FOOT_PT and abs(abs(top - base) - tick_len) <= _STEM_ON_TICK_PT
                        and on_tick_run(x)):
                    break                          # a tick mark of the x axis
                key = (round(x, 2), round(base, 2), round(top, 2))
                found.setdefault(key, {"shape": "stem", "cx": x, "cy": top, "size": 0.0,
                                       "filled": False, "rgb": p.stroke_rgb,
                                       "idx": p.idx, "base": base})
                break
    stems = list(found.values())
    # rows of equal, evenly spaced strokes on the axis line: (minor) tick
    # marks.  (Not on a line of value 0 inside the plot, where no ticks
    # stand: three stems of S1383762124002030's autocorrelations two lags
    # apart are all 0.5 pt long.)
    by_len = {}
    for s in stems:
        n = abs(s["cy"] - s["base"])
        if n > tol and abs(s["base"] - y0) <= _STEM_FOOT_PT:
            by_len.setdefault(round(n, 2), []).append(s)
    ticks = set()
    for group in by_len.values():
        xs = sorted(s["cx"] for s in group)
        gaps = [b - a for a, b in zip(xs, xs[1:])]
        if len(xs) >= _STEMS_EVEN_MIN and max(gaps) - min(gaps) <= _STEMS_EVEN_PT:
            ticks.update(id(s) for s in group)
        elif len(xs) >= _STEMS_EVEN_MIN and xa["map"]["kind"] == "log" and all(_log_minor(xa, x) for x in xs):
            # (or on a log scale at whole multiples of its powers of ten:
            # langdon_2022_TELO-019's gnuplot minor ticks at 2, 3 ... 9)
            ticks.update(id(s) for s in group)
    stems = [s for s in stems if id(s) not in ticks]
    heights = sorted(abs(s["cy"] - s["base"]) for s in stems if abs(s["cy"] - s["base"]) > tol)
    # (stems of one height are data when they stand on the line of value 0
    # inside the plot and rise over half its height, short of its top:
    # 2609.19924v1-0017's transfers of 50 MB every 1.5 ms)
    level = len(heights) >= _STEM_HEIGHTS_MIN and all(
        s["base"] != y0 and _STEM_LEVEL_FRAC * h <= abs(s["cy"] - s["base"]) and abs(s["cy"] - y1) > _STEM_EDGE_PT
        for s in stems)
    if len(heights) < _STEM_HEIGHTS_MIN or (heights[-1] - heights[0] <= max(1.0, tick_len) and not level):
        return [], set()
    dots = set()
    for m in marks:
        if (m["shape"] == "circle" and m.get("filled") and m["size"] <= 1.0
                and x0 + edge < m["cx"] < x1 - edge
                and any(abs(m["cy"] - base) <= tol for base in bases)):
            base = min(bases, key=lambda bb: abs(m["cy"] - bb))
            dots.add(id(m))
            stems.append({"shape": "stem", "cx": m["cx"], "cy": base, "size": 0.0,
                          "filled": False, "rgb": m["rgb"], "idx": m["idx"], "base": base})
    stems.sort(key=lambda s: (s["idx"], s["cx"]))
    return stems, dots
