"""Plot boxes: the regions of a page that look like plots, found from the
drawing alone, before any axis is paired - the most reliable evidence a
PDF holds of where its plots are.

* a frame: a stroked rectangle of plot size;
* a background: a filled light rectangle of plot size (ggplot2's grey
  panel, seaborn's);
* a clip: an upright clipping box that many paths are drawn in (plotting
  programs clip their data to the plot);
* a heat map: the box of a heat map's tiles (parts.tile_boxes).

A box seen several ways is one box with each kind of evidence.  The graph
steps build graphs from axes as before; each graph is then matched with the
plot box that fits its rect (`match_plot_boxes`), the match recorded on the
graph ("plot_box": its evidence), and a box that fits no graph - or a graph
whose rect falls well short of the box it lies in - is a check
(graphs.invariants): one sign of a plot misread or missed.
"""

from __future__ import annotations

from typing import TypedDict

from ..geometry import covered_share, same_box
from ..model import Box, GraphGeometry, Path
from ..page import Page
from ..parts import parts_of

_PLOT_MIN_PT = 30.0       # a plot box: at least 30 pt by 20 pt
_PLOT_THIN_PT = 20.0      # (and 20 pt across)
_PLOT_PAGE_FRAC = 0.9     # and not the page's own frame (90% of it or more)
_LIGHT_LO = 0.7           # a background: a fill light (each channel 0.7 or more)
_LIGHT_HI = 0.99          # and not white
_CLIP_PATHS = 5           # a clip box: five paths or more drawn in it
_SAME_PT = 2.0            # two kinds of evidence of one box: sides within 2 pt
_FIT_PT = 4.0             # a graph's rect fits a plot box: sides within 4 pt (mpl-combo-inset-log: 3.5)
_TAKEN_FRAC = 0.8         # a box another graph covers 80% of is that graph's
_SHORT_FRAC = 0.25        # a rect well short of its box: missing over a quarter of it


def _reach(r: Box, boxes: list[PlotBox]) -> Box:
    """The rect stretched over the plot boxes standing on one of its sides
    within its span (sides within 4 pt): the drawn plot reaching past an
    axis line drawn short (2204.07073-010's top panel: grey bands from the
    0 line up past its 100, its spine drawn 0 to 100, the network diagrams
    above it read on its scale)."""
    x0, y0, x1, y1 = r
    for pb in boxes:
        b = pb["box"]
        if r[0] - _FIT_PT <= b[0] and b[2] <= r[2] + _FIT_PT and \
                (abs(b[1] - r[1]) <= _FIT_PT or abs(b[3] - r[3]) <= _FIT_PT):
            y0, y1 = min(y0, b[1]), max(y1, b[3])
        if r[1] - _FIT_PT <= b[1] and b[3] <= r[3] + _FIT_PT and \
                (abs(b[0] - r[0]) <= _FIT_PT or abs(b[2] - r[2]) <= _FIT_PT):
            x0, x1 = min(x0, b[0]), max(x1, b[2])
    return (x0, y0, x1, y1)


class PlotBox(TypedDict):
    """A region that looks like a plot and why: "frame", "background",
    "clip", "heatmap"."""
    box: Box
    evidence: list[str]


def _plot_sized(b: Box, page_box: Box | None) -> bool:
    w, h = b[2] - b[0], b[3] - b[1]
    if max(w, h) < _PLOT_MIN_PT or min(w, h) < _PLOT_THIN_PT:
        return False
    if page_box is not None:
        pw, ph = page_box[2] - page_box[0], page_box[3] - page_box[1]
        if w >= _PLOT_PAGE_FRAC * pw and h >= _PLOT_PAGE_FRAC * ph:
            return False
    return True


def find_plot_boxes(paths: list[Path], page: Page) -> list[PlotBox]:
    """The page's plot boxes (see the module's notes), each with the kinds
    of evidence for it."""
    page_box = getattr(page, "box", None)
    found: list[tuple[Box, str]] = []
    pt = parts_of(page)
    for r in pt.frames:
        if _plot_sized(r["box"], page_box):
            found.append((r["box"], "frame"))
    for r in pt.rects:
        f = r["fill"]
        if f is not None and r["filled"] and _LIGHT_LO <= min(f) and max(f) <= _LIGHT_HI and _plot_sized(r["box"], page_box):
            found.append((r["box"], "background"))
    # (a heat map's tiles fill its plot box: 2610.03095v1-019's sixteen
    # maps, the inner ones with no axes of their own)
    for b in (*pt.tile_boxes, *page.axis_facts.number_maps):
        if _plot_sized(b, page_box):
            found.append((b, "heatmap"))
    clips: dict[Box, int] = {}
    for p in paths:
        if p.clip is not None:
            clips[p.clip] = clips.get(p.clip, 0) + 1
    found += [(b, "clip") for b, n in clips.items() if n >= _CLIP_PATHS and _plot_sized(b, page_box)]
    out: list[PlotBox] = []
    for b, why in found:
        for pb in out:
            if same_box(pb["box"], b, _SAME_PT):
                if why not in pb["evidence"]:
                    pb["evidence"].append(why)
                break
        else:
            out.append({"box": b, "evidence": [why]})
    return out


def match_plot_boxes(graphs: list[GraphGeometry], boxes: list[PlotBox], checks: bool = True) -> None:
    """Record on each graph the plot box its rect fits (sides within 4 pt):
    "plot_box", its evidence; the plot boxes standing on its sides that
    reach past it ("plot_reach": the rect stretched over them, _reach); and, as a check, a rect that fits the plot
    box it lies in one way and falls a quarter or more short of it the
    other (one of its axes read short) unless `checks` is False."""
    for g in graphs:
        r = g["rect"]
        reach = _reach(r, boxes)
        if reach != r:
            g["plot_reach"] = reach
        fit = [pb for pb in boxes if same_box(pb["box"], r, _FIT_PT)]
        if fit:
            g["plot_box"] = sorted(fit[0]["evidence"])
            continue
        if not checks or "facet" in g:
            continue
        cx, cy = (r[0] + r[2]) / 2, (r[1] + r[3]) / 2
        hosts = [pb for pb in boxes if pb["box"][0] - _FIT_PT <= r[0] and pb["box"][1] - _FIT_PT <= r[1]
                 and r[2] <= pb["box"][2] + _FIT_PT and r[3] <= pb["box"][3] + _FIT_PT
                 and pb["box"][0] <= cx <= pb["box"][2] and pb["box"][1] <= cy <= pb["box"][3]]
        if not hosts:
            continue
        b = min(hosts, key=lambda pb: (pb["box"][2] - pb["box"][0]) * (pb["box"][3] - pb["box"][1]))["box"]
        bw, bh = b[2] - b[0], b[3] - b[1]
        # (one way the rect fits the box, the other it falls short: one
        # axis read short - 2204.07073-010's top panel; a box holding
        # several plots, or a page's clip, fits neither way)
        fits_w = abs(r[0] - b[0]) <= _FIT_PT and abs(r[2] - b[2]) <= _FIT_PT
        fits_h = abs(r[1] - b[1]) <= _FIT_PT and abs(r[3] - b[3]) <= _FIT_PT
        short = (bh - (r[3] - r[1])) / bh if fits_w else (bw - (r[2] - r[0])) / bw if fits_h else 0.0
        if short > _SHORT_FRAC and not any(h is not g and covered_share(h["rect"], b) > _TAKEN_FRAC for h in graphs):
            side = "height" if fits_w else "width"
            why = "/".join(sorted(next(pb for pb in hosts if pb["box"] is b)["evidence"]))
            g["checks"] = g.get("checks", []) + [f"plot {100 * short:.0f}% short of its {why} box's {side}"]
