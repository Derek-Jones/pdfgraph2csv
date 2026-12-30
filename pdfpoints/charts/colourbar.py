"""Heat maps: colour bars found and read (their tiles: charts.heat_tiles).

The user asked for heat maps to be read (Maj-Petr_PhD-077: four ggplot
geom_bin2d panels, thousands of grey tiles whose shade gives a count on a
log colour bar): one point per tile, at its centre, with the value its
colour stands for on the colour bar beside the graph.

A colour bar is a gradient image one pixel wide or tall (ggplot draws it as
an inline image, the interpreter records it as a colour strip), with
numeric labels along one long side and its title above it.  A tile's colour
is matched along the bar's pixels (between the two neighbouring pixels it
lies between, as the image is drawn interpolated), and the place found is
turned into a value by a scale fitted to the bar's labels (linear or log,
as for an axis).
"""

from __future__ import annotations

import math
import re
from collections.abc import Sequence
from typing import Callable, cast

from ..geometry import exact_sum, height, mid_y, transform_box, union_box, width
from ..model import (
    RGB,
    Box,
    ColourBar,
    ColourStrip,
    GraphOut,
    Matrix,
    Orient,
    Point,
    RectPart,
    ScaleTicks,
    Symbol,
    Text,
    text_of,
)
from ..normalise.words import split_numbers
from ..scales import fit_axis, map_number
from ..scope import PageCache
from ..spatial import BoxGrid
from ..text.axis_notes import scale_notes

# a tile colour farther than this (RGB, 0..1) from the bar's colours has no value
_FAR = 0.08


def _apply(ctm: Matrix, u: float, v: float) -> Point:
    a, b, c, d, e, f = ctm
    return (a * u + c * v + e, b * u + d * v + f)


BAR_MIN_PT = 5              # a colour bar is 5 pt long or more
_BAR_LABEL_REACH_EMS = 0.6   # bar labels within its extent plus 0.6 of a font size
_BAR_LABEL_BEFORE_EMS = 0.2  # from 0.2 of a font size inside
_BAR_LABEL_AFTER_EMS = 3     # to 3 font sizes beside it


_WHITE_GAP = 0.03            # Derex_etal_NatHumBeh_2019-004: a gap between bars in one picture, 3% of its length or more (0.13)
_GAP_WHITE = 0.995           # white (1.0)


def _parted(st: ColourStrip) -> list[ColourStrip]:
    """The bars of a level strip that holds a row of them, a stretch of
    white between each and the next: one picture for the bars over four
    heat maps (Derex_etal_NatHumBeh_2019-004)."""
    n, rgb = st["w"], st["rgb"]
    a, b, c, d, e, f = st["ctm"]
    if st["h"] != 1 or "places" in st or len(rgb) != n:
        return [st]
    parts: list[tuple[int, int]] = []
    last = -n
    for i, q in enumerate(rgb):
        if min(q) >= _GAP_WHITE:
            continue
        if parts and i - last - 1 <= _WHITE_GAP * n:
            parts[-1] = (parts[-1][0], i + 1)
        else:
            parts.append((i, i + 1))
        last = i
    if len(parts) < 2:
        return [st]
    # (each without its end pixels, blended with the white beside them)
    return [cast("ColourStrip", {**st, "w": j - i, "rgb": rgb[i:j], "ctm": (a * (j - i) / n, b * (j - i) / n, c, d, e + a * i / n, f + b * i / n)})
            for i, j in ((i + 1, j - 1) for i, j in parts if j - i > 4)]


def colour_bars(strips: list[ColourStrip], texts: list[Text]) -> list[ColourBar]:
    """The colour bars of a page: [{"box", "orient" ("y" for an upright
    bar, "x" for a level one), "stops" [(place along the bar, rgb)], "map"
    (the scale of its labels), "title"}] for each colour strip with two or
    more numeric labels beside one long side."""
    bars: list[ColourBar] = []
    # (numbers set in one string, "0 15", a label each: Derex_etal_NatHumBeh_2019-004)
    single = [u for t in texts for u in split_numbers(t)]
    first: dict[int, str] = {}      # (the title over the first bar of a row in one picture is all theirs)
    for of, st in ((i, part) for i, whole in enumerate(strips) for part in _parted(whole)):
        w, h, ctm, rgb = st["w"], st["h"], st["ctm"], st["rgb"]
        box = transform_box(ctm)
        bw, bh = width(box), height(box)
        if max(bw, bh) < BAR_MIN_PT or min(bw, bh) <= 0:
            continue
        orient: Orient = "y" if bh >= bw else "x"
        k = 1 if orient == "y" else 0
        n = len(rgb)
        stops: list[tuple[float, RGB]] = []
        for i, col in enumerate(rgb):
            # pixel i's centre: along the image's long side (rows run top
            # to bottom, from v = 1 down)
            if "places" in st:
                stops.append((st["places"][i], col))
                continue
            u, v = ((i + 0.5) / w, 0.5) if h == 1 else (0.5, 1 - (i + 0.5) / h)
            stops.append((_apply(ctm, u, v)[k], col))
        stops.sort(key=lambda s: s[0])
        if n < 2:
            continue
        # the bar runs half a pixel past its end pixels' centres: the
        # gradient carried on to its edges (the darkest tiles of
        # Maj-Petr_PhD-077, #000000, lie past the last centre's #0d0d0d)
        lo_e, hi_e = (box[1], box[3]) if orient == "y" else (box[0], box[2])
        for (pa, ca), (pb, cb), edge in ((stops[0], stops[1], lo_e), (stops[-1], stops[-2], hi_e)):
            if abs(pb - pa) > 1e-9 and abs(edge - pa) > 1e-9:
                f = (edge - pa) / (pa - pb)
                ext = [min(1.0, max(0.0, a + (a - b) * f)) for a, b in zip(ca, cb)]
                stops.append((edge, (ext[0], ext[1], ext[2])))
        stops.sort(key=lambda s: s[0])
        # labels: numbers beside one long side, within the bar's length
        lo, hi = (box[1], box[3]) if orient == "y" else (box[0], box[2])
        side: list[tuple[float, Text]] = []
        for t in single:
            if t.value is None or t.rotated or t.date:
                continue
            s = t.size
            c = t.center[k]
            if not lo - _BAR_LABEL_REACH_EMS * s <= c <= hi + _BAR_LABEL_REACH_EMS * s:
                continue
            if orient == "y":
                gap = max(t.bbox[0] - box[2], box[0] - t.bbox[2])
            else:
                gap = max(t.bbox[1] - box[3], box[1] - t.bbox[3])
            if -_BAR_LABEL_BEFORE_EMS * s <= gap <= _BAR_LABEL_AFTER_EMS * s:
                side.append((c, t))
        if len(side) < 2:
            continue
        pairs = ScaleTicks([(c, tv) for c, t in side if (tv := t.value) is not None], [0.0] * len(side),
                           [t for _, t in side])
        # (a bar cut from a row starts where its white ends: white from its
        # first label on)
        if st is not strips[of] and (start := min(c for c, _t in side)) < lo:
            stops.insert(0, (start, (1.0, 1.0, 1.0)))
        m = fit_axis(pairs)
        if m is None or m["kind"] not in ("linear", "log"):
            continue
        e, _mult = _bar_multiplier(box, orient, texts, side)
        if e:
            m = m.copy()
            if m["kind"] == "linear":
                m["a"], m["b"] = m["a"] * 10.0 ** e, m["b"] * 10.0 ** e
                m["range"] = m.get("range", 1.0) * 10.0 ** e
            else:
                m["b"] = m["b"] + e
        bars.append({"box": box, "orient": orient, "stops": stops, "map": m,
                     "title": first.setdefault(of, _label_under(box, orient, texts, [t for _, t in side]) or
                                               _bar_title(box, texts, [t for _, t in side])), "labels": {id(t) for t in texts if any(t.idx == u.idx for _, u in side)},
                     "label_values": [lv for _, t in side if (lv := t.value) is not None]})
    return bars


_BAR_MULT_EMS = 3  # a colour bar's multiplier within 3 font sizes past its end


def _bar_note_distance(box: Box, orient: Orient, t: Text) -> float | None:
    """How far a note is past a colour bar's top (right) end, or None when
    it is not where a bar's note is written: from half a font size before
    the end to 3 past it, and across the bar within 3 sizes."""
    sz = t.size
    b = t.bbox
    if orient == "y":
        ok = box[3] - 0.5 * sz <= b[1] <= box[3] + _BAR_MULT_EMS * sz and \
            box[0] - _BAR_MULT_EMS * sz <= b[0] <= box[2] + _BAR_MULT_EMS * sz
        d = abs(b[1] - box[3])
    else:
        ok = box[2] - 0.5 * sz <= b[0] <= box[2] + _BAR_MULT_EMS * sz and \
            abs(t.center[1] - mid_y(box)) <= _BAR_MULT_EMS * sz
        d = abs(b[0] - box[2])
    return d if ok else None


def _bar_multiplier(box: Box, orient: Orient, texts: list[Text], side: list[tuple[float, Text]]) -> tuple[int, Text | None]:
    """The power of ten written once past the top (right) end of a colour
    bar - matplotlib's offset text "1e7", or "x10^7" - not one of its
    labels: (exponent, text) or (0, None) (Energy-Efficient_GPU_AllocFreqMan-
    008's EDP bar, labelled 2 ... 6 under "1e7").  The notes are the axes'
    (text.axis_notes.scale_notes: "\u00b710^7" and matplotlib's "1e\u22127"
    too); where a bar takes one is _bar_note_distance."""
    used = {id(t) for _, t in side}
    best: tuple[float, int, Text] | None = None
    for n in scale_notes(texts):
        if n.power is None or id(n.text) in used:
            continue
        d = _bar_note_distance(box, orient, n.text)
        if d is not None and (best is None or d < best[0]):
            best = (d, n.power, n.text)
    return (best[1], best[2]) if best else (0, None)


_TITLE_REACH_PT = 40     # a turned bar title within 40 pt right of the bar
_TITLE_REACH_EMS = 4     # or 4 of its font size (mpl-hexbin: 3)
_TITLE_COLUMN_EMS = 0.5  # title pieces in one column within half a font size
_TITLE_GAP_EMS = 1.2     # the title starts within 1.2 font sizes past the labels


_UNDER_GAP_EMS = 1.2  # a level bar's own label: within 1.2 font sizes under its labels (2607.04614v1-022)


def _label_under(box: Box, orient: Orient, texts: list[Text], labels: Sequence[Text]) -> str:
    """The words under a level colour bar whose labels are under it: not a
    number, starting within 1.2 of their sizes under the labels, within
    the bar's length - matplotlib's colorbar label of a level bar, set
    under its ticks (2607.04614v1-022's "Mean Percentage (%)" under the
    bar, the heat map's x description "Language" just above the bar);
    else ""."""
    if orient != "x" or not labels or any(t.center[1] > box[1] for t in labels):
        return ""
    foot = min(t.bbox[1] for t in labels)
    best = None
    for t in texts:
        if t.value is not None or t.rotated or not t.text.strip():
            continue
        s = t.size
        gap = foot - t.bbox[3]
        if -_BAR_LABEL_BEFORE_EMS * s <= gap <= _UNDER_GAP_EMS * s and box[0] - s <= t.center[0] <= box[2] + s and \
                (best is None or gap < best[0]):
            best = (gap, t.text.strip())
    return best[1] if best else ""


def _bar_title(box: Box, texts: list[Text], labels: Sequence[Text] = ()) -> str:
    """The text just above a colour bar ("count"): not a number, within 3
    of its sizes above the bar's top, overlapping it across; else the
    words turned along the right side of an upright bar (within 40 pt),
    level with it, in one column, in reading order, starting within 1.2 of
    their sizes past the bar's labels (horowitz2014-004's right axis title,
    two sizes past its bar's years, is the axis's)."""
    best = None
    for t in texts:
        if t.value is not None or t.rotated or not t.text.strip():
            continue
        s = t.size
        gap = t.bbox[1] - box[3]
        if -_BAR_LABEL_BEFORE_EMS * s <= gap <= _BAR_LABEL_AFTER_EMS * s and t.bbox[0] <= box[2] + s and t.bbox[2] >= box[0] - s and \
                (best is None or gap < best[0]):
            best = (gap, t.text.strip())
    if best:
        return best[1]
    # (none: words turned along an upright bar's right side, past its
    # labels, level with it - 2020.01.30.927558.full-048's "Log likelihood
    # difference", three words read top to bottom)
    _bx0, by0, bx1, by1 = box
    col = [t for t in texts if t.rotated and t.text.strip() and
           bx1 < t.center[0] <= bx1 + max(_TITLE_REACH_PT, _TITLE_REACH_EMS * t.size) and by0 - 2 <= t.center[1] <= by1 + 2]
    if not col:
        return ""
    x = min(col, key=lambda t: t.center[0]).center[0]
    col = [t for t in col if abs(t.center[0] - x) <= _TITLE_COLUMN_EMS * t.size]
    edge = max([t.bbox[2] for t in labels if t.center[0] > bx1] or [bx1])
    if min(t.bbox[0] for t in col) - edge > _TITLE_GAP_EMS * col[0].size:
        return ""
    down = col[0].angle < 0
    col.sort(key=lambda t: -t.center[1] if down else t.center[1])
    return " ".join(text_of(t).strip() for t in col)


# readings of colours on colour bars, by bar (the stops' identity: the
# stops kept with them) and colour: a heat map repeats its colours
# (Energy-Efficient_GPU_AllocFreqMan-008: 24 400 tiles, 255 colours -
# 96 s to under 1 s); a page cache
_READINGS: PageCache[tuple[int, str], tuple[list[tuple[float, RGB]], dict[tuple, float | None]]] = PageCache()


def _memo(bar: ColourBar, kind: str) -> dict[tuple, float | None]:
    """The readings of `kind` already made on `bar`: a dict colour -> value."""
    key = (id(bar["stops"]), kind)
    hit = _READINGS.get(key)
    if hit is None or hit[0] is not bar["stops"]:
        hit = _READINGS[key] = (bar["stops"], {})
    return hit[1]


def _memoized(bar: ColourBar, kind: str, rgb: Sequence[float],
              read: Callable[[ColourBar, Sequence[float]], float | None]) -> float | None:
    """read(bar, rgb), each colour read once per bar and kind of reading."""
    memo = _memo(bar, kind)
    key = tuple(rgb)
    if key not in memo:
        memo[key] = read(bar, key)
    return memo[key]


def bar_value(bar: ColourBar, rgb: Sequence[float]) -> float | None:
    """The value colour `rgb` stands for on colour bar `bar` (None if it is
    not among the bar's colours).  Each colour is read once per bar."""
    return _memoized(bar, "rgb", rgb, _bar_value)


def _bar_value(bar: ColourBar, rgb: Sequence[float]) -> float | None:
    best = None
    stops = bar["stops"]
    for (p0, c0), (p1, c1) in zip(stops, stops[1:]):
        d = [b - a for a, b in zip(c0, c1)]
        dd = exact_sum(x * x for x in d)
        t = 0.0 if dd == 0 else max(0.0, min(1.0, exact_sum((r - a) * x for r, a, x in zip(rgb, c0, d)) / dd))
        far = math.dist(rgb, [a + t * x for a, x in zip(c0, d)])
        if best is None or far < best[0]:
            best = (far, p0 + t * (p1 - p0))
    if best is None or best[0] > _FAR:
        return None
    return map_number(bar["map"], best[1])


def _luma(c: Sequence[float]) -> float:
    return 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]


_LUMA_DROP = 0.01  # a bar's brightness rises steadily (drops of 0.01 allowed)


def bar_value_luma(bar: ColourBar, rgb: Sequence[float]) -> float | None:
    """bar_value by brightness alone, each colour read once per bar (see
    _bar_value_luma)."""
    return _memoized(bar, "luma", rgb, _bar_value_luma)


def _bar_value_luma(bar: ColourBar, rgb: Sequence[float]) -> float | None:
    """The value colour `rgb` stands for on colour bar `bar` by brightness
    alone, when the bar's brightness rises (or falls) all along it (no step
    back over 0.01: MATLAB's parula, 0.24 to 0.89), else None.  For heat
    maps stored as JPEG pictures, whose colour is kept at half resolution:
    cells narrower than two pixels blend their neighbours' colours, while
    brightness is kept per pixel (2020.01.30.927558.full-048: where a
    cell's colour is on the bar, the two readings differ by 0.7 in median,
    1.6 at the 90th percentile, on a scale of 0 to 50)."""
    st = [(p, _luma(c)) for p, c in bar["stops"]]
    if len(st) < 2:
        return None
    if st[-1][1] < st[0][1]:
        st = [(p, -y) for p, y in st]
        y = -_luma(rgb)
    else:
        y = _luma(rgb)
    if any(b < a - _LUMA_DROP for (_, a), (_, b) in zip(st, st[1:])):
        return None
    mono, m = [], -math.inf
    for p, v in st:
        m = max(m, v)
        mono.append((m, p))
    if y <= mono[0][0]:
        return map_number(bar["map"], mono[0][1])
    for (y0, p0), (y1, p1) in zip(mono, mono[1:]):
        if y0 <= y <= y1:
            t = 0.0 if y1 == y0 else (y - y0) / (y1 - y0)
            return map_number(bar["map"], p0 + t * (p1 - p0))
    return map_number(bar["map"], mono[-1][1])


_BAR_OVERLAP = 0.5  # a bar beside a graph overlaps it by half


def _bar_gap(rect: Box, b: ColourBar) -> float | None:
    """How far colour bar b lies outside plot `rect`, if beside it - an
    upright bar level with half the plot's height or more, a level one
    over half its width or more (beside the right axis, above the plot) -
    else None."""
    x0, y0, x1, y1 = rect
    bx0, by0, bx1, by1 = b["box"]
    if bx0 < x1 and bx1 > x0 and by0 < y1 and by1 > y0:
        return None                        # inside the plot: not its bar
    if b["orient"] == "y":
        if min(by1, y1) - max(by0, y0) < _BAR_OVERLAP * min(by1 - by0, y1 - y0):
            return None
    elif min(bx1, x1) - max(bx0, x0) < _BAR_OVERLAP * min(bx1 - bx0, x1 - x0):
        return None
    return math.hypot(max(bx0 - x1, x0 - bx1, 0.0), max(by0 - y1, y0 - by1, 0.0))


_BAR_REACH_FRAC = 0.5  # within half the graph's width


def graph_bar(g: GraphOut, bars: list[ColourBar], graphs: Sequence[GraphOut] = ()) -> ColourBar | None:
    """The colour bar of graph g: the nearest one beside its plot (_bar_gap)
    within half the plot's width, and no nearer to another of `graphs`
    (horowitz2014-004: the bars of the bottom row are not the middle
    row's)."""
    near = None
    for b in bars:
        d = _bar_gap(g["rect"], b)
        if d is None or d > _BAR_REACH_FRAC * (width(g["rect"])):
            continue
        if any(h is not g and (_bar_gap(h["rect"], b) or math.inf) < d for h in graphs):
            continue
        if near is None or d < near[0]:
            near = (d, b)
    return near[1] if near else None


# a caption naming what colour shows: "colour indicates the year", "points
# coloured by temperature", "colour represents density (a.u.)"
_COLOUR_SAYS = re.compile(
    r"\bcolou?r(?:s|ed|ing)?(?: scale| bar| map| code)?\s+"
    r"(?:by|indicates?|shows?|represents?|denotes?|gives?|encodes?|is|are|of)\s+"
    r"(?:the\s+|their\s+|its\s+|each\s+(?:point's\s+)?)?"
    r"([A-Za-z][\w\-]*(?:\s+[a-z][\w\-]*)?)", re.IGNORECASE)
# a caption naming the matrix or heat map: "Correlation matrices for ...",
# "the confusion matrix", "heat map of the response time"
_MATRIX_OF = re.compile(r"\b([A-Za-z][\w\-]*)\s+(?:matrix|matrices|heat\s*-?\s*maps?)\b", re.IGNORECASE)
_MAP_OF = re.compile(r"\bheat\s*-?\s*maps?\s+(?:of|for|showing)\s+(?:the\s+)?"
                     r"([A-Za-z][\w\-]*(?:\s+[a-z][\w\-]*)?)", re.IGNORECASE)
_STOP = {"and", "with", "in", "on", "for", "from", "of", "to", "at", "as", "the", "a", "an",
         "while", "where", "which", "that", "versus", "vs", "between", "among"}
# words that name a relation between things, not a quantity the colours
# stand for ("Heatmap showing the relationship between developers ...":
# 2602.04824v1-010)
_RELATION = {"relationship", "relationships", "relation", "relations", "association",
             "associations", "comparison", "comparisons", "link", "links", "overview"}


_YEAR_MIN = 1800  # colour values 1800 to 2100 are years
_YEAR_MAX = 2100  # (the latest year)


def value_name(bar: ColourBar, caption: str, title: str = "") -> str:
    """The name of what a colour bar's colours stand for: its title; else
    what the graph's caption or title says colour shows ("colour indicates
    year"); else what they name the heat map ("heat map of latency") or
    the matrix ("Correlation matrices": correlation, 2308.04785-006's
    unlabelled bars), in lower case; else "year" when its labels are all
    whole years (1800-2100: the unlabelled bars of horowitz2014-004,
    1986 ... 2002); else ""."""
    if bar["title"]:
        return bar["title"]
    for rx, lower in ((_COLOUR_SAYS, False), (_MAP_OF, True), (_MATRIX_OF, True)):
        for text in (caption, title):
            m = rx.search(text)
            if not m:
                continue
            words = m.group(1).split()
            while words and words[-1].lower() in _STOP:
                words.pop()
            if words and words[0].lower() not in _STOP and words[0].lower() not in _RELATION and \
                    words[0].lower() not in ("a", "this", "these", "each", "our"):
                name = " ".join(words)
                return name.lower() if lower else name
    vals = bar.get("label_values") or []
    if vals and all(float(v).is_integer() and _YEAR_MIN <= v <= _YEAR_MAX for v in vals):
        return "year"
    return ""


def heatmap_values(graphs: list[GraphOut], symbols: list[Symbol], strips: list[ColourStrip], texts: list[Text], graph_of: Callable[[Symbol], GraphOut]) -> None:
    """Each marker of a graph with a colour bar gets the value
    its colour stands for on that bar (graph_bar, bar_value) - the year of
    each point of horowitz2014-004's bottom two graphs, read off their
    jet bars.  A colour not on the bar (the grey points of Figure 1.1.6,
    shown for comparison) has none.  Lines, tiles (valued already) and
    lone error bars get no value; bars do, when their colour is on the bar.  The graph's value_name is the
    bar's (value_name)."""
    bars = colour_bars(strips, texts) if strips else []
    if not bars:
        return
    of = {}
    tiled = {id(graph_of(s)) for s in symbols if s.shape == "tile"}
    for g in graphs:
        if id(g) in tiled:
            continue
        bar = graph_bar(g, bars, graphs)
        if bar:
            of[id(g)] = bar
            g["value_name"] = value_name(bar, g.get("caption", ""), g.get("title", ""))
    if not of:
        return
    for s in symbols:
        if s.shape in ("line", "stem", "tick", "tile", "errorbar") or s.shape.startswith("box-"):
            continue
        # (bars too: a bar coloured by its value - 2020.01.30.927558.full-
        # 048's "Average" bars, yellow to blue; a bar whose colour is not
        # on the colour bar has none)
        bar = of.get(id(graph_of(s)))
        if bar and (rgb := s.rgb) is not None:
            s.value = bar_value(bar, rgb)


_STEP_BAR_MIN = 3      # a colour bar of rectangles has 3 colours or more (460-022: 9)
_STEP_BAR_PT = 0.1     # its rectangles share their sides and abut within 0.1 pt
_STEP_BAR_LONG = 5     # and it is 5 times as long as it is wide, or more
_STEP_BAR_CELL = 20.0  # (the rectangles filed in cells of 20 pt)
_STEP_BAR_APART = 1.0  # with no filled rectangle within 1 pt of its long sides (3030207.3030221-007's table rows)


def rect_strips(rects: list[RectPart]) -> list[ColourStrip]:
    """Colour bars drawn as stacks of filled rectangles, unoutlined, of one
    width (or height), abutting along the bar, in three colours or more and
    five times as long as wide or more, and no filled rectangle within 1 pt
    of its long sides: one pixel per run of one colour,
    placed at the run's middle (R's image.plot legend through some devices:
    460-022's nine steps of log price, 16.7 pt each, the lowest 19.1).
    Read as colour strips by colour_bars, labels and all."""
    stacks: dict[tuple[Orient, int, int], list[RectPart]] = {}
    for r in rects:
        if not r.filled or r.stroked or r.fill is None:
            continue
        x0, y0, x1, y1 = r.box
        stacks.setdefault(("y", round(x0 / _STEP_BAR_PT), round(x1 / _STEP_BAR_PT)), []).append(r)
        stacks.setdefault(("x", round(y0 / _STEP_BAR_PT), round(y1 / _STEP_BAR_PT)), []).append(r)
    out: list[ColourStrip] = []
    beside: BoxGrid[int] | None = None     # (the filled rectangles by place, when one is looked for)
    for (orient, _, _), rs in stacks.items():
        if len(rs) < _STEP_BAR_MIN:
            continue
        k = 1 if orient == "y" else 0
        rs.sort(key=lambda r: r.box[k])
        # (each run of abutting rectangles: a bar of its own)
        chains: list[list[RectPart]] = [[rs[0]]]
        for r in rs[1:]:
            if abs(r.box[k] - chains[-1][-1].box[k + 2]) <= _STEP_BAR_PT:
                chains[-1].append(r)
            else:
                chains.append([r])
        for ch in chains:
            box = union_box(r.box for r in ch)
            along, across = (box[3] - box[1], box[2] - box[0]) if orient == "y" else (box[2] - box[0], box[3] - box[1])
            if across <= 0 or along < _STEP_BAR_LONG * across or along < BAR_MIN_PT:
                continue
            runs: list[tuple[float, float, RGB]] = []
            for r in ch:
                c = r.fill
                assert c is not None
                if runs and runs[-1][2] == c:
                    runs[-1] = (runs[-1][0], r.box[k + 2], c)
                else:
                    runs.append((r.box[k], r.box[k + 2], c))
            if len({c for _, _, c in runs}) < _STEP_BAR_MIN:
                continue
            # (standing apart: a row or column of a table of shaded cells
            # has cells beside it - 3030207.3030221-007's Excel tables)
            mine = {id(r) for r in ch}
            j = 1 - k
            if beside is None:
                beside = BoxGrid(_STEP_BAR_CELL)
                for n, r in enumerate(rects):
                    if r.filled:
                        beside.add(n, r.box)
            if any(id(r := rects[n]) not in mine and r.box[k] < box[k + 2] and box[k] < r.box[k + 2] and
                   r.box[j] - _STEP_BAR_APART <= box[j + 2] and box[j] - _STEP_BAR_APART <= r.box[j + 2]
                   for n in beside.near(box, _STEP_BAR_APART)):
                continue
            n = len(runs)
            ctm = (box[2] - box[0], 0.0, 0.0, box[3] - box[1], box[0], box[1])
            # (rows of an upright strip run top to bottom)
            ordered = runs[::-1] if orient == "y" else runs
            out.append({"w": 1 if orient == "y" else n, "h": n if orient == "y" else 1, "ctm": ctm,
                        "rgb": [c for _, _, c in ordered], "places": [(a + b) / 2 for a, b, _ in ordered],
                        "idx": ch[0].path.idx})
    return out
