"""Category x axes named by a legend: bar charts with no x axis line and no
x labels, each bar a category of its own colour, named by the legend entry
of that colour.
"""

import sys

from ..geometry import median
from ..parts import parts_of
from .build import _label_tick_group, axes_from_group

_LEGCAT_BASE_PT = 0.75   # bars stand on the zero line within 0.75 pt
_LEGCAT_BARS_MIN = 2     # two bars or more
_LEGCAT_MIN_PT = 0.1     # a bar taller than 0.1 pt (a count of 1 may be half a point)
_LEGCAT_SWATCH_EMS = 2.0  # a legend swatch no larger than 2 font sizes
_LEGCAT_GAP_EMS = 1.5    # its text starting within 1.5 font sizes to its right
_LEGCAT_LEVEL_EMS = 0.6  # level with it within 0.6 of a font size
_LEGCAT_WORD_EMS = 1.0   # words of one entry no more than a font size apart
_LEGCAT_BELOW_PT = 80    # the legend below the zero line, within 80 pt
_LEGCAT_SIDE_FRAC = 0.25  # and starting no more than a quarter of the chart's width to its side


def detect_legend_category_axes(s):
    """Category x axes named by a legend (2408.10327v1-008: four survey bar
    charts drawn with no axis lines, only grid lines and the numbers up the
    side; each bar a colour of its own, named by the entry of that colour
    in the legend under the chart, a count printed over each).  For a y
    axis with a linear scale and no x axis on its zero line: the filled
    rectangles standing on that line within the grid's width are the bars,
    two or more of different colours; each must match a legend swatch (a
    small filled square of its colour, below the line, a line of text just
    to its right).  The zero line becomes a category x axis, a category at
    each bar's middle named by its legend entry."""
    axes, debug, page = s.axes, s.debug, s.page
    parts = parts_of(page)
    rects = [r for r in parts.rects if r["filled"] and r["path"].get("fill_rgb") is not None]
    for ya in [a for a in axes if a["orient"] == "y" and a["map"]["kind"] == "linear"]:
        m = ya["map"]
        if not m.get("a"):
            continue
        y0 = -m["b"] / m["a"]
        if not ya["lo"] - _LEGCAT_BASE_PT <= y0 <= ya["hi"] + _LEGCAT_BASE_PT:
            continue
        if any(a["orient"] == "x" and abs(a["pos"] - y0) <= _LEGCAT_BASE_PT and
               a["lo"] - 1 <= ya["pos"] <= a["hi"] + 1 for a in axes):
            continue
        # the zero line: the grid line there, starting at the axis
        lines = [(lo, hi) for lo, hi, p in s.hs_lines if abs(p - y0) <= _LEGCAT_BASE_PT and
                 abs(lo - ya["pos"]) <= 2 * _LEGCAT_BASE_PT]
        if not lines:
            continue
        lo, hi = max(lines, key=lambda ln: ln[1] - ln[0])
        bars = [r for r in rects if abs(r["box"][1] - y0) <= _LEGCAT_BASE_PT and r["h"] > _LEGCAT_MIN_PT
                and lo - 1 <= r["box"][0] and r["box"][2] <= hi + 1 and r["w"] < 0.5 * (hi - lo)]
        bars.sort(key=lambda r: r["cx"])
        if len(bars) < _LEGCAT_BARS_MIN or len({r["path"]["fill_rgb"] for r in bars}) < len(bars):
            continue
        pairs = []
        for b in bars:
            entry = _legend_entry(s, rects, b["path"]["fill_rgb"], y0, lo, hi)
            if entry is None:
                break
            pairs.append((b["cx"], entry))
        else:
            line = (lo, hi, y0)
            size = median(e["size"] for _, e in pairs)
            g = _label_tick_group(line, [c for c, _ in pairs], size, extended=True)
            g["label_pairs"] = pairs
            n0 = len(axes)
            if axes_from_group(g, "x", line, [], axes, debug, page=page):
                for a in axes[n0:]:
                    a["legend_names"] = True
                if debug:
                    print("[debug] legend-named x-axis at y=%.2f: %s" % (y0, [e["text"] for _, e in pairs]),
                          file=sys.stderr)


def _legend_entry(s, rects, rgb, y0, lo, hi):
    """The legend entry of a colour under a chart: a small filled square of
    that colour below the zero line, within the chart's width, and the line
    of words just to its right (as one text item)."""
    found = []
    for r in rects:
        if r["path"]["fill_rgb"] != rgb or r["box"][3] > y0 or y0 - r["box"][3] > _LEGCAT_BELOW_PT:
            continue
        # (under the chart: the legend may start left of the grid; of the
        # swatches of a colour, the nearest - neighbouring charts' legends
        # use the same colours)
        if max(lo - r["box"][0], r["box"][0] - hi, 0.0) > _LEGCAT_SIDE_FRAC * (hi - lo):
            continue
        words = []
        for tx in s.texts:
            b = tx["bbox"]
            size = tx.get("size") or 1.0
            if max(r["w"], r["h"]) > _LEGCAT_SWATCH_EMS * size or not tx["text"].strip():
                continue
            if abs((b[1] + b[3]) / 2 - r["cy"]) <= _LEGCAT_LEVEL_EMS * size and b[0] >= r["box"][2] - 0.5:
                words.append(tx)
        words.sort(key=lambda t: t["bbox"][0])
        if not words or words[0]["bbox"][0] - r["box"][2] > _LEGCAT_GAP_EMS * (words[0].get("size") or 1.0):
            continue
        line = [words[0]]
        for w in words[1:]:
            if w["bbox"][0] - line[-1]["bbox"][2] > _LEGCAT_WORD_EMS * (w.get("size") or 1.0):
                break
            line.append(w)
        b = (line[0]["bbox"][0], min(w["bbox"][1] for w in line), line[-1]["bbox"][2], max(w["bbox"][3] for w in line))
        name = " ".join(w["text"].strip() for w in line)
        # (the entry lying most under the chart, then the nearest below it:
        # 2408.10327v1-008's legends start left of their grids, the next
        # chart's legend as far to the right)
        over = min(b[2], hi) - max(r["box"][0], lo)
        found.append(((-over, y0 - r["box"][3]),
                      dict(line[0], text=name, bbox=b, value=None, size=median(w.get("size") or 1.0 for w in line),
                           center=((b[0] + b[2]) / 2, (b[1] + b[3]) / 2), parts=line)))
    return min(found, key=lambda f: f[0])[1] if found else None
