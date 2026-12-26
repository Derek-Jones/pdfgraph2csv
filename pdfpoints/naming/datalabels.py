"""Data labels: the short text set beside a data point ("55%", a name).

Charts often print a value or a name next to some points; the user asked
for these labels in a column of their own (`label`).  A line of text (the
text items on one baseline, joined where they are less than 0.6 of a font
size apart) is a point's data label when it
  * lies within (or up to one font size around) a graph's plot box;
  * is short: at most 4 words and 40 characters (longer text is a note or
    a title, and a piece of a longer line is a piece of a note);
  * is real text, at least 3 pt and 60% of the size of the axis labels
    (slivers of flattened markers can be read as the glyph '1'), and no
    more than 1.25 times their size (panel numbers and titles are bigger);
  * is none of the graph's axis labels, no legend entry's name (legends
    of line samples and swatches have no marker key to claim their text;
    text just right of a small filled box, level with it, is a swatch's)
    and not inside a bordered or filled note box (a bar is no note box: its
    value is often printed inside it);
  * holds no "=" or ":" (an equation - a trend line's "R² = 0.40", a
    parameter "λ = 0.1" of a legend entry - or a statistic "p: 0.03");
  * comes within 1.5 of its font size (0.8 for a number: values are set
    tight against their points) of a marker (a bar's top, a line's
    corner), and plainly belongs to that one: labels are set level with
    their point beside it, or centred above or below it, so each marker in
    reach is scored by its gap to the text plus how far it is off that
    alignment, and the best must score under 0.6 of the next (else the
    text, in the middle of a point cloud, is left out).
Text nearest a legend key is the key's name, not a data label.  A label
whose winner is the only labelled marker of its kind goes to another
marker within reach of a kind three or more labels belong to
(_consistent).  A line of several pieces with no plain winner (ids
printed inside touching markers run together) is split into its pieces,
each placed on the marker it lies on.  A line placed nowhere joins a label set directly above or
below it (_attach_leftovers).  Lines
of one point's label are joined, top first.
"""

from __future__ import annotations

import math
import re
from collections.abc import Sequence
from collections.abc import Set as AbstractSet
from typing import TYPE_CHECKING, Callable, TypedDict

from ..geometry import (
    ENCLOSE_SLACK_PT,
    encloses,
    height,
    median,
    mid_x,
    mid_y,
    path_bbox,
    rect_area,
    same_box,
    width,
)
from ..graphs.nongraphs import axis_label_ids, axis_labels, text_boxes
from ..marks.symbols import symbol_signature
from ..model import Box, GraphOut, Legend, Point, Symbol, Text, text_copy
from ..spatial import BoxGrid, SortedIndex

if TYPE_CHECKING:
    from ..page import Page

MAX_WORDS, MAX_CHARS = 4, 40
_KEY_LABEL_EMS = 6  # a legend name within 6 font sizes right of a key is its label
_NUMERIC = re.compile(r"[\d\s.,%x×+\-\u2212()]+")


_BAND_TOL_FRAC = 0.02  # a label in a bar's band: within 2% of the plot
_BAND_TOL_PT = 0.5     # plus 0.5 pt
_BAND_MAX_FRAC = 0.5   # the band under half the plot


def _band(b: Box, rect: Box) -> bool:
    """Whether box b shades a stretch of a plot box across its whole height
    or width (the grey bands of 2204.07073-010), rather than framing a
    note: it spans the box one way and less than half of it the other."""
    x0, y0, x1, y1 = rect
    tol = _BAND_TOL_FRAC * max(x1 - x0, y1 - y0) + _BAND_TOL_PT
    # (the band may run on past the box: over the drawings above a panel)
    across = b[1] <= y0 + tol and b[3] >= y1 - tol and x0 - tol <= b[0] and b[2] <= x1 + tol \
        and width(b) < _BAND_MAX_FRAC * (x1 - x0)
    along = b[0] <= x0 + tol and b[2] >= x1 - tol and y0 - tol <= b[1] and b[3] <= y1 + tol \
        and height(b) < _BAND_MAX_FRAC * (y1 - y0)
    return across or along


def _in_bar(box: Box, s: Symbol) -> bool:
    """Whether the centre of a text box lies within bar s (its column,
    between its base and its top)."""
    if s.shape != "bar" or s.base is None:
        return False
    cx, cy = mid_x(box), mid_y(box)
    if s.horizontal:                # (across is y, along is x)
        lo, hi = sorted((s.foot(), s.cx))
        return abs(cy - s.cy) <= s.size / 2 and lo <= cx <= hi
    lo, hi = sorted((s.foot(), s.cy))
    return abs(cx - s.cx) <= s.size / 2 and lo <= cy <= hi


_BAR_BOX_PT = 0.5  # a box is a bar's: its sides within 0.5 pt of the bar's (phd-thesis-048)


_Cells = tuple[float, dict[tuple[int, int], list[tuple[float, float, float]]]]


def _cells(marks: list[tuple[float, float, float]], reach: float | None = None) -> _Cells:
    """Marks (x, y, size) filed in square cells as wide as `reach` (by
    default a bar end's reach, _BAR_END_PT)."""
    c = max(_BAR_END_PT if reach is None else reach, 1e-6)
    grid: dict[tuple[int, int], list[tuple[float, float, float]]] = {}
    for m in marks:
        grid.setdefault((int(m[0] // c), int(m[1] // c)), []).append(m)
    return c, grid


def _near_marks(cells: _Cells, x: float, y: float) -> list[tuple[float, float, float]]:
    """The filed marks in the cell of (x, y) and the eight round it: every
    mark within `reach` of it each way, and some further."""
    c, grid = cells
    i, j = int(x // c), int(y // c)
    return [m for di in (-1, 0, 1) for dj in (-1, 0, 1) for m in grid.get((i + di, j + dj), ())]


def _bar_box(s: Symbol) -> Box | None:
    """Bar s's rectangle (its base, end and sides)."""
    if s.shape != "bar" or s.base is None:
        return None
    half = s.size / 2
    if s.horizontal:
        lo, hi = sorted((s.foot(), s.cx))
        return (lo, s.cy - half, hi, s.cy + half)
    lo, hi = sorted((s.foot(), s.cy))
    return (s.cx - half, lo, s.cx + half, hi)


_FOOT_EMS = 0.25  # a label beyond a bar's foot: by a quarter of a font size


def _beyond_foot(box: Box, s: Symbol, em: float = 0.0) -> bool:
    """Is a text box no label of bar s: its centre beyond the bar's foot
    (2020.01.30.927558.full-023: bars hanging from 0, the asterisks and
    panel titles above the 0 line), or off the bar's column (across the
    bar, its centre more than half the bar's width and a quarter of a text
    size from the bar's middle: the asterisks beside bars of almost 0)?"""
    if s.shape != "bar" or s.base is None:
        return False
    k = 0 if s.horizontal else 1
    c = (mid_x(box), mid_y(box))
    across = s.cy if k == 0 else s.cx
    if abs(c[1 - k] - across) > 0.5 * s.size + _FOOT_EMS * em:
        return True
    end = s.cx if k == 0 else s.cy
    foot = s.foot()
    if abs(end - foot) < 1e-6:
        return False
    return c[k] > foot if end < foot else c[k] < foot


def _gap_to_symbol(box: Box, s: Symbol) -> float:
    """The distance between a box and a marker's box (0 if they touch)."""
    half = s.size / 2
    x0, y0, x1, y1 = box
    dx = max(x0 - (s.cx + half), (s.cx - half) - x1, 0.0)
    dy = max(y0 - (s.cy + half), (s.cy - half) - y1, 0.0)
    d: float = (dx * dx + dy * dy) ** 0.5
    return d


def _score(box: Box, s: Symbol) -> float:
    """The gap between a text box and a marker plus the marker's distance
    from the nearer of the text's centre lines: a label beside its point
    is level with it, one above or below is centred on it, and a marker
    off at a diagonal is unlikely to be the text's."""
    x0, y0, x1, y1 = box
    off = min(abs((y0 + y1) / 2 - s.cy), abs((x0 + x1) / 2 - s.cx))
    return _gap_to_symbol(box, s) + off


class LabelLine(TypedDict, total=False):
    """A line of text that may label a point (_lines): its words, box and
    font size, its text items, and what placing it found."""
    text: str
    bbox: Box
    size: float
    base: float             # the baseline (horizontal lines)
    items: list[Text]
    piece: bool             # one item of a line split up (a line of several labels)
    alone: bool             # placed with no rival (may still be a second line: _attach_leftovers)
    close: list[int]        # the other markers in reach, best first


_KIND_MIN = 3      # a kind of marker counts with 3 of it or more
_FIT_MARGIN = 0.6  # one fit better than the next by 40%


def _consistent(got: dict[int, list[LabelLine]], symbols: list[Symbol], unsure: list[tuple[LabelLine, list[tuple[float, int]]]]) -> None:
    """A chart labels the points of one series: a label won by the only
    labelled marker of its kind moves to the best other marker within reach
    of a kind that holds three or more other labels (a label set between a
    dot and a triangle of the labelled series at one x goes to the
    triangle); a label with no plain winner goes to the marker within
    reach of such a kind, if there is one or one plainly best."""
    kinds: dict[tuple[str, bool, str], int] = {}
    for k, labels in got.items():
        kinds[symbol_signature(symbols[k])] = kinds.get(symbol_signature(symbols[k]), 0) + len(labels)
    for ln, rs in unsure:
        fits = [(sc, r) for sc, r in rs if kinds.get(symbol_signature(symbols[r]), 0) >= _KIND_MIN
                and r not in got]
        if len(fits) == 1 or (len(fits) > 1 and fits[0][0] < _FIT_MARGIN * fits[1][0]):
            got[fits[0][1]] = [ln]
    for k in list(got):
        if kinds[symbol_signature(symbols[k])] != 1 or len(got[k]) != 1:
            continue
        ln = got[k][0]
        alt = [r for r in ln.get("close", ()) if kinds.get(symbol_signature(symbols[r]), 0) >= _KIND_MIN
               and r not in got]
        if alt:
            got[alt[0]] = got.pop(k)


_SWATCH_LEVEL_EMS = 0.5  # a label after a swatch level within half a font size


def _after_swatch(ln: LabelLine, boxes: list[Box]) -> bool:
    """Whether a line starts just right of a small filled box (a legend
    swatch: no more than twice the text's size each way), level with it."""
    em = ln["size"]
    cy = mid_y(ln["bbox"])
    return any(width(b) <= 2 * em and height(b) <= 2 * em and
               0 <= ln["bbox"][0] - b[2] <= em and abs(mid_y(b) - cy) <= _SWATCH_LEVEL_EMS * em
               for b in boxes)


def _name_parts(names: set[str]) -> set[str]:
    """Legend names and their words (a name drawn as two texts, "λ =" and
    "0.1", leaves pieces that are no labels)."""
    out = set(names)
    for n in names:
        out.update(w for w in n.replace("=", " ").split() if len(w) >= 2)
    return out


# two numbers side by side are two values, whole, decimal or percentages:
# s10664-022-10192-9-024's "11%" "12%" "14%" over neighbouring bars, nearly
# touching; VaskeBeaman2006-Lessonslearned-003's 206, 210, 211 over three
# bars (once read as one label of one bar)
_SIDE_VALUE = re.compile(r"[+\-\u2212]?(?:\d+(?:\.\d+)?|\.\d+)%?")


_LINE_BACK_EMS = 0.3  # words of a label line from 0.3 of a font size back
_LINE_GAP_EMS = 0.6   # to 0.6 of a font size apart


def _lines(texts: list[Text], apart: AbstractSet[int] = frozenset()) -> list[LabelLine]:
    """Horizontal text items joined into lines: [{"text", "bbox", "size"}].
    Turned text is kept item by item.  Items whose ids are in `apart` (axis
    labels) join only each other: 2308.04785-006's "0.26" stands 2.7 pt
    after the y label "EST" and was lost with it."""
    flat = sorted((t for t in texts if t.text.strip() and
                   (t.up or (0, 1))[0] == 0 and not _turned(t)),
                  key=lambda t: t.bbox[0])
    out: list[LabelLine] = []
    for t in flat:
        em = t.size
        # the line this item continues: overlapping it in height (so that
        # subscripts and superscripts join their line) and starting less
        # than 0.6 of the larger size after its end
        ln = None
        for o in reversed(out[-12:]):
            big = max(em, o["size"])
            lo, hi = max(o["bbox"][1], t.bbox[1]), min(o["bbox"][3], t.bbox[3])
            # (two decimal numbers side by side are two values:
            # Seongmin-PhD-036's crowded point labels "0.99" and "9.81",
            # 0.25 em apart; see _SIDE_VALUE)
            if hi - lo > 0 and \
                    -_LINE_BACK_EMS * big <= t.bbox[0] - o["bbox"][2] <= _LINE_GAP_EMS * big and \
                    (id(t) in apart) == (id(o["items"][-1]) in apart) and \
                    not (_SIDE_VALUE.fullmatch(t.text.strip()) and
                         _SIDE_VALUE.fullmatch(o["items"][-1].text.strip())):
                ln = o
                break
        if ln is not None:
            ln["text"] += " " + t.text.strip()
            ln["bbox"] = (ln["bbox"][0], min(ln["bbox"][1], t.bbox[1]),
                          max(ln["bbox"][2], t.bbox[2]), max(ln["bbox"][3], t.bbox[3]))
            ln["items"].append(t)
            ln["size"] = max(ln["size"], em)
        else:
            out.append({"text": t.text.strip(), "bbox": t.bbox, "size": em,
                        "base": t.p0[1], "items": [t]})
    out += [{"text": t.text.strip(), "bbox": t.bbox, "size": t.size,
             "items": [t]} for t in texts
            if t.text.strip() and ((t.up or (0, 1))[0] != 0 or _turned(t))]
    return out


def _turned(t: Text) -> bool:
    """Is t set upright, turned a quarter (its up vector unknown):
    3650212.3652114-010's row name "axion" beside a value "605.3K"."""
    return bool(t.rotated) and t.up is None and abs(abs(t.angle) - 90) < 1


_VALUE_LINE = re.compile(r"[+\-\u2212]?(?:\d+(?:\.\d*)?|\.\d+)[%kKMG]?")   # a value alone on a label line
_STACK_SIZE_EMS = 0.05  # stacked label lines: sizes within 0.05 of a font size
_STACK_GAP_EMS = 0.6    # under 0.6 of a font size apart
_STACK_ALIGN_EMS = 0.5  # aligned within half a font size


def _stacked(a: LabelLine, b: LabelLine) -> bool:
    """Whether line b is set directly under line a as one label with it
    ("FlashAttention," over "paged KV"): same size, left-aligned or centred
    on it, less than 0.6 of their size below it, and short enough together
    to be a label."""
    em = a["size"]
    text = a["text"] + " " + b["text"]
    # (two values, one over the other, are two labels; and turned words
    # are no line of a level label: 3650212.3652114-010's "3.4M" over
    # "3.6M" inside two bars, the row name "axion" turned beside "605.3K")
    if (_VALUE_LINE.fullmatch(a["text"]) and _VALUE_LINE.fullmatch(b["text"])) or \
            any(t.rotated for t in a["items"]) != any(t.rotated for t in b["items"]):
        return False
    return (abs(a["size"] - b["size"]) <= _STACK_SIZE_EMS * em and
            0 <= a["bbox"][1] - b["bbox"][3] < _STACK_GAP_EMS * em and
            (abs(a["bbox"][0] - b["bbox"][0]) < _STACK_ALIGN_EMS * em or
             abs((a["bbox"][0] + a["bbox"][2]) - (b["bbox"][0] + b["bbox"][2])) < em) and
            len(text) <= MAX_CHARS and len(text.split()) <= MAX_WORDS)


def _attach_leftovers(got: dict[int, list[LabelLine]], cands: list[LabelLine]) -> None:
    """A candidate line with no marker in its reach joins the label
    line set directly above or below it (the second line of a two-line
    label is often too far from the point).  Each line is placed on its
    own first: two separate labels stacked one over the other ("pidigits
    (1.2MB)" over "flexclust (1MB)") belong to two points."""
    placed = {id(ln): k for k, lns in got.items() for ln in lns}
    for ln in cands:
        if id(ln) in placed or not ln.get("alone"):
            continue
        for k, lns in got.items():
            if any(_stacked(o, ln) or _stacked(ln, o) for o in lns) and \
                    len(" ".join(o["text"] for o in [*lns, ln]).split()) <= MAX_WORDS:
                lns.append(ln)
                placed[id(ln)] = k
                break

_BADGE_EMS = (1.0, 3.0)   # a disc round a number: 1 to 3 of its sizes across (2311.12139-014: 1.9)
_BADGE_ROUND = 0.05       # as wide as high within 5%
_BADGE_CENTRE_EMS = 0.4   # the number on its middle within 0.4 of its size


def _in_badges(ln: LabelLine, graphs: list[GraphOut], page: Page) -> bool:
    """Is a line of numbers set in discs drawn beside the plots, each number
    in one of its own: a column of counts, no bar's value (2311.12139-014's
    numbered circles between its two charts, "codes with unknown impact")?"""
    if not _NUMERIC.fullmatch(ln["text"]):
        return False
    em = ln["size"]
    for t in ln["items"]:
        x, y = mid_x(t.bbox), mid_y(t.bbox)
        if any(g["rect"][0] <= x <= g["rect"][2] and g["rect"][1] <= y <= g["rect"][3] for g in graphs):
            return False
        if not any(p.fill and len(p.subpaths) == 1 and p.subpaths[0].segs.has_curves() and
                   _BADGE_EMS[0] * em <= (b := path_bbox(p))[2] - b[0] <= _BADGE_EMS[1] * em and
                   abs((b[2] - b[0]) - (b[3] - b[1])) <= _BADGE_ROUND * (b[2] - b[0]) and
                   abs((b[0] + b[2]) / 2 - x) <= _BADGE_CENTRE_EMS * em and abs((b[1] + b[3]) / 2 - y) <= _BADGE_CENTRE_EMS * em
                   for p in page.drawn.paths):
            return False
    return True


_NUMERATOR_CHARS = 4      # a fraction's top: up to four characters ("ds")
_FRACTION_GAP_EMS = 0.8   # its bar within 0.8 of their size under them (song2025rigorous-004: 0.63)
_FRACTION_WIDE = 3.0      # and no longer than three times their width (1.6)


def _over_fraction_bar(ln: LabelLine, page: Page) -> bool:
    """Are a few letters the top of a fraction, a short level stroke just
    under them: part of a formula, no point's name (song2025rigorous-004's
    "ds" of "ds/dt" under "Chaotic food web")?"""
    if len(ln["text"].replace(" ", "")) > _NUMERATOR_CHARS or _NUMERIC.fullmatch(ln["text"]):
        return False
    x0, y0, x1, _y1 = ln["bbox"]
    return any(p.stroke and not p.fill and len(p.subpaths) == 1 and len(p.subpaths[0].segs) == 1 and
               (b := path_bbox(p))[3] - b[1] <= 0.1 and 0 <= y0 - b[1] <= _FRACTION_GAP_EMS * ln["size"] and
               b[0] <= x0 + 1.0 and b[2] >= x1 - 1.0 and b[2] - b[0] <= _FRACTION_WIDE * (x1 - x0)
               for p in page.drawn.paths)


def _join_split_bar_labels(cands: list[LabelLine], bars: list[Symbol]) -> list[LabelLine]:
    """Two lines of words set one under the other (_stacked) as one name
    over the boundary of two segments of a stacked column, each line's
    middle in a different segment: one label, of the segment its middle
    lies in.  EarlyComputerIndustry-067's "New" over "System" in
    Honeywell's lower range, "New" 1.2 pt above its top.  (Numbers are
    left alone: values printed in thin neighbouring segments are each
    their own segment's.)"""
    if len(bars) < 2:
        return cands

    def bar_of(b: Box) -> int | None:
        hit = [k for k, s in enumerate(bars) if _in_bar(b, s)]
        return hit[0] if len(hit) == 1 else None

    out = list(cands)
    k = 0
    while k < len(out):
        a = out[k]
        for b in out:
            if b is a or _NUMERIC.fullmatch(a["text"]) or _NUMERIC.fullmatch(b["text"]) or not _stacked(a, b):
                continue
            ka, kb = bar_of(a["bbox"]), bar_of(b["bbox"])
            box = (min(a["bbox"][0], b["bbox"][0]), b["bbox"][1], max(a["bbox"][2], b["bbox"][2]), a["bbox"][3])
            if ka is None or kb is None or ka == kb or bar_of(box) not in (ka, kb):
                continue
            joined: LabelLine = {"text": a["text"] + " " + b["text"], "bbox": box, "size": a["size"],
                                 "items": a["items"] + b["items"]}
            out = [joined if ln is a else ln for ln in out if ln is not b]
            k = -1
            break
        k += 1
    return out


_ARROW_MIN_PT = 8.0  # an arrow's label within 8 pt
_ARROW_SIZES = 3     # or 3 sizes of its point
_ARROW_AIM_DEG = 30  # an arrow pointing within 30 degrees


def _arrow_label(ln: LabelLine, symbols: list[Symbol], marks: list[int], keys: AbstractSet[int], got: dict[int, list[LabelLine]], *, page: Page) -> bool:
    """A label at the free end of an arrow (page.symbol_facts.arrows: symbols.
    drop_arrowheads) names the marker just beyond the arrow's tip - within
    8 pt (or three head sizes) of it and 30 degrees of its direction
    (1356058.1356080-007: "-O1" ... "-Os" pointing at the '+' markers of
    GCC's levels).  Sets got[k]; True if the line was so used."""
    arrows = page.symbol_facts.arrows
    x0, y0, x1, y1 = ln["bbox"]
    for tip, (ux, uy), end, size in arrows:
        gap = math.hypot(max(x0 - end[0], end[0] - x1, 0.0), max(y0 - end[1], end[1] - y1, 0.0))
        if gap > 1.0 * ln["size"]:
            continue
        best = None
        for k in marks:
            if k in keys:
                continue
            s = symbols[k]
            dx, dy = s.cx - tip[0], s.cy - tip[1]
            d = math.hypot(dx, dy)
            if d > max(_ARROW_MIN_PT, _ARROW_SIZES * size):
                continue
            if d > 0.5 * s.size and (dx * ux + dy * uy) / d < math.cos(math.radians(_ARROW_AIM_DEG)):
                continue
            if best is None or d < best[0]:
                best = (d, k)
        if best:
            got.setdefault(best[1], []).append(ln)
            return True
    return False


_VALUE = re.compile(r"^\s*([-\u2212]?\d+(?:\.(\d+))?)\s*%?\s*$")


_STATED_REACH_EMS = 1.5  # a stated value within 1.5 font sizes of its bar
_STATED_RANGE = 0.002    # agreeing within 0.2% of the axis range


def _stated_bar(ln: LabelLine, graphs: list[GraphOut], symbols: list[Symbol], marks: list[int], grid: BoxGrid[int], *, page: Page) -> int | None:
    """The one bar within 1.5 of the text's size (gap) whose value, read on
    its graph's scale, is the number the text states (to its last decimal,
    or within 0.2% of the axis's range), when no other bar or marker in
    reach states it; else None."""
    m = _VALUE.match(ln["text"])
    if not m:
        return None
    num = float(m.group(1).replace("\u2212", "-"))
    tol0 = 0.5 * 10 ** -len(m.group(2) or "")
    from ..graphs import graph_for_symbol
    from ..scales import map_number
    reach = _STATED_REACH_EMS * ln["size"]
    hits = []
    for k in grid.near(ln["bbox"], reach):
        s = symbols[k]
        if s.shape != "bar" or s.base is None or _gap_to_symbol(ln["bbox"], s) > reach:
            continue
        _d, g = graph_for_symbol(graphs, s, page=page)
        ax = g["x"] if s.horizontal else g["y"]
        mp = ax.get("map")
        if mp is None or mp["kind"] not in ("linear", "log"):
            continue
        try:
            v = map_number(mp, s.cx if s.horizontal else s.cy)
        except (ValueError, ZeroDivisionError, OverflowError):
            continue
        rng = mp["range"]
        if abs(v - num) <= tol0 + _STATED_RANGE * rng:
            hits.append(k)
    return hits[0] if len(hits) == 1 else None


_LABEL_MIN_PT = 3.0       # data labels are 3 pt or more
_LABEL_MIN_TICK = 0.6     # and 0.6 of the tick labels' size
_LABEL_MAX_TICK = 1.29    # and at most 1.29 times it (2403.05812v1-008: model names of 6.75 pt by 5.25 pt numbers, 1.286; SoftwareCostEstMetricsManualDefenseSystems-103: LaTeX's 10 over 8 pt, 1.2501)
_NOTE_BOX_FRAC = 0.5      # a note box is under half the graph
_BACKING_EMS = 1.0        # a label's own backing box: within a font size of it each way (ARTEAGA_PhD-056)
_PLOT_BOX_PT = 1.5        # a plot's own box: each side within 1.5 pt of its graph's (ARTEAGA_PhD-056)
_BAR_END_PT = 0.5         # a box on a bar's top or end: within 0.5 pt
_LABEL_CELL_PT = 10.0     # marks filed in cells of 10 pt or their size
_NUMERIC_REACH_EMS = 0.8  # a numeric label within 0.8 of a font size of its point
_TEXT_REACH_EMS = 1.5     # a text label within 1.5
_OVER_BAR_EMS = 2.5       # a label on a bar above the plot: its lines within 2.5 font sizes of its top
_AT_TOP_PT = 0.5          # a bar reaching the plot's top: within 0.5 pt of it (apiace-jwe-2024-033's 92.02, the axis ending at the bar)
_RANK_MARGIN = 0.6        # the nearest point nearer than the next by 40%


_RUN_VALUES = re.compile(r"(?:[-\u2212]?\d+(?:\.\d+)?%){2,}|(?:[-\u2212]\d+(?:\.\d+)?){2,}")
_RUN_VALUE = re.compile(r"[-\u2212]?\d+(?:\.\d+)?%|[-\u2212]\d+(?:\.\d+)?")


def split_run_values(texts: list[Text]) -> list[Text]:
    """Upright words that are two or more percentages run together ("5%2%":
    the labels of two points so close that the PDF set them as one word,
    small-steps-OBHDP-ECformat-034's last two bins of panel D), or two or
    more negative numbers ("-14-14": the values of two neighbouring cells,
    3030207.3030221-007), split into
    their values, each given its share of the word's box by its number of
    characters.  Other texts as they
    are; the list is new only when one is split."""
    out: list[Text] | None = None
    for k, t in enumerate(texts):
        s = t.text.strip()
        if t.rotated or not _RUN_VALUES.fullmatch(s):
            if out is not None:
                out.append(t)
            continue
        if out is None:
            out = list(texts[:k])
        x0, y0, x1, y1 = t.bbox
        n = len(s)
        at = 0
        for m in _RUN_VALUE.finditer(s):
            a, b = x0 + (x1 - x0) * m.start() / n, x0 + (x1 - x0) * m.end() / n
            piece = text_copy(t, text=m.group(0), bbox=(a, y0, b, y1), center=((a + b) / 2, (y0 + y1) / 2))
            piece.glyphs = None     # (the run's glyphs are not the piece's)
            out.append(piece)
            at = m.end()
        assert at == n
    return texts if out is None else out


_TILE_LABEL_FRAC = 0.85  # a number centred in a heat-map tile: its font up to 0.85 of the tile (2604.07769v1-006; 3030207.3030221-007: 5.75 pt in 7.0 pt cells)


def _in_tile_most(ln: LabelLine, tiles: list[tuple[float, float, float]]) -> float:
    """The largest size of a data label centred in a heat-map tile (within
    a quarter of the tile): 0.85 of the tile's size - a cell's value may be
    set larger than the tick labels (2604.07769v1-006's 7 pt values by
    5.5 pt row and column names); 0 when in no tile."""
    cx, cy = mid_x(ln["bbox"]), mid_y(ln["bbox"])
    for x, y, sz in tiles:
        if abs(cx - x) <= sz / 4 and abs(cy - y) <= sz / 4:
            return _TILE_LABEL_FRAC * sz
    return 0.0


def _tile_row(ln: LabelLine, tiles: list[tuple[float, float, float]]) -> float:
    """The tiles' size when every piece of a line is a number centred in a
    heat-map tile (within a quarter of it): a row of cell values run
    together, split cell by cell below (2610.03095v1-019's rows of ten
    values, ".02 .01 0 ..."); else 0."""
    if len(ln["items"]) < 2 or not tiles:
        return 0.0
    size = 0.0
    for t in ln["items"]:
        if not _NUMERIC.fullmatch(t.text.strip()):
            return 0.0
        cx, cy = mid_x(t.bbox), mid_y(t.bbox)
        hit = next(((x, y, sz) for x, y, sz in tiles if abs(cx - x) <= sz / 4 and abs(cy - y) <= sz / 4), None)
        if hit is None:
            return 0.0
        size = hit[2]
    return size


def _rounded_notes(page: Page, lines: list[LabelLine], boxes: Sequence[Box], graphs: Sequence[GraphOut]) -> list[Box]:
    """The boxes, rounded or not, that may hold a note (text_boxes with
    rounded corners) round some line of `lines`, not among `boxes`, each
    smaller than a graph by _NOTE_BOX_FRAC.  Only the paths whose box
    holds a line's box are looked at (a subpath's box holds no more)."""
    if not lines:
        return []
    by_x = SortedIndex(lines, key=lambda ln: ln["bbox"][0])
    slack = ENCLOSE_SLACK_PT
    near = []
    for p in page.drawn.paths:
        pb = path_bbox(p)
        if any(encloses(pb, ln["bbox"]) for ln in by_x.between(pb[0] - slack, pb[2] + slack)):
            near.append(p)
    return [b for b in text_boxes(near, rounded=True) if b not in boxes and
            any(rect_area(b) < _NOTE_BOX_FRAC * rect_area(g["rect"]) for g in graphs)]


def _pieces(ln: LabelLine) -> list[LabelLine]:
    """A line's texts, each a line of its own."""
    return [{"text": t.text.strip(), "bbox": t.bbox, "size": ln["size"], "items": [t], "piece": True} for t in ln["items"]]


class _Notes:
    """The boxes that hold notes, not data labels: the small ones of the
    page, and those with rounded corners round a line with other words.
    (A line in a box with rounded corners holding other words too is a
    note: Fuchs_PhD-062's call-outs "Best Energy Efficiency" and
    "Simplification Power Saving", arrows leading from them; a box round
    one value is ggplot's geom_label - small-steps-OBHDP-ECformat-034.)"""

    def __init__(self, small: list[Box], lines: list[LabelLine], texts: list[Text], boxes: list[Box],
                 graphs: list[GraphOut], page: Page) -> None:
        self.small, self.texts = small, texts
        self._rounded: list[Box] | None = None
        self._ask = (lines, boxes, graphs, page)

    def rounded(self) -> list[Box]:
        """(Found when first asked for, and only among the paths round some
        line: finding rounded corners flattens every curve, and a scatter
        plot's thousands of round markers were a sixth of its page's time.)"""
        if self._rounded is None:
            lines, boxes, graphs, page = self._ask
            self._rounded = _rounded_notes(page, lines, boxes, graphs)
        return self._rounded

    def hold(self, ln: LabelLine) -> bool:
        """Is this line in a note's box?"""
        mine = {id(t) for t in ln["items"]}
        return any(encloses(b, ln["bbox"]) and not _own_backing(b, ln) for b in self.small) or any(
            encloses(b, ln["bbox"]) and any(id(t) not in mine and t.text.strip() and encloses(b, t.bbox)
                                            for t in self.texts) for b in self.rounded())


def _own_backing(b: Box, ln: LabelLine) -> bool:
    """A box hugging the label alone, within a font size each way, is its
    own backing, no note: ARTEAGA_PhD-056's white boxes behind the counts
    printed in the stacked bars, "11", "13", "10", "8"."""
    pad = _BACKING_EMS * (ln["size"] or 1.0)
    lb = ln["bbox"]
    return lb[0] - b[0] <= pad and b[2] - lb[2] <= pad and lb[1] - b[1] <= pad and b[3] - lb[3] <= pad


_SAME_LEVEL_PT = 0.5   # a tick label printed again: its middle at the same height within 0.5 pt (ICSE24_Extrapolation-007: 0)


def _axes_own(graphs: list[GraphOut], texts: list[Text]) -> set[int]:
    """The ids of the texts that label the axes."""
    own = {i for g in graphs for i in axis_label_ids(g)}
    # (and the same labels printed again beside another panel of the row,
    # read on this one's scale: ICSE24_Extrapolation-007's last map, its
    # "25", "50" and "75" just left of the cells' values)
    levels: dict[str, list[float]] = {}
    for g in graphs:
        for _v, t in g["y"].get("labels") or ():
            if isinstance(t, Text) and not t.rotated:
                levels.setdefault(t.text.strip(), []).append(mid_y(t.bbox))
    own |= {id(t) for t in texts if any(abs(mid_y(t.bbox) - y) <= _SAME_LEVEL_PT for y in levels.get(t.text.strip(), ())) and
            not any(g["rect"][0] <= mid_x(t.bbox) <= g["rect"][2] and g["rect"][1] <= mid_y(t.bbox) <= g["rect"][3]
                    for g in graphs)}
    return own


def _note_boxes(symbols: list[Symbol], is_marker: Callable[[Symbol], bool], boxes: list[Box],
                graphs: list[GraphOut]) -> tuple[list[tuple[float, float, float]], list[Symbol], list[Box]]:
    """The boxes of the page that may hold a note, less those that are bars,
    markers, tiles, plots and panels; and the heat-map tiles (x, y, size)."""
    # note boxes: not bars (a bar's value is often printed inside it) and
    # not square markers (charts print a point's id inside its marker)
    bar_tops = [(s.cx, s.cy) for s in symbols if s.shape == "bar" and not s.horizontal]
    # (horizontal bars: their far ends - 2305.15675v1 page 7's segments)
    bar_ends = [(s.cx, s.cy) for s in symbols if s.shape == "bar" and s.horizontal]
    # (and heat-map tiles: a cell's value printed in it, 2308.04785-006)
    # (a tile by its larger side: 3030207.3030221-007's cells 6.1 pt wide,
    # 7.1 high, each red one with its number in it)
    marker_boxes = [(s.cx, s.cy, max(s.size, (s.w or 0.0), (s.h or 0.0)) if s.shape == "tile" else s.size)
                    for s in symbols if s.shape in ("square", "tile") and is_marker(s)]
    tiles = [(x, y, sz) for (x, y, sz), s in zip(marker_boxes, (s for s in symbols
             if s.shape in ("square", "tile") and is_marker(s))) if s.shape == "tile"]
    # (the marks filed by place, so that each box meets those near it only:
    # 25 000 square markers against 25 000 boxes, two such tests, took over
    # a minute - pdf-stress bundle of 2026-12-15, seed 4, 1897c3b50559)
    marker_cells = _cells(marker_boxes)
    bar_syms = [s for s in symbols if s.shape == "bar" and s.base is not None]
    small_boxes = [b for b in boxes if any(rect_area(b) < _NOTE_BOX_FRAC * rect_area(g["rect"]) for g in graphs)
                   and not any(abs(mid_x(b) - x) < _BAR_END_PT and
                               min(abs(b[3] - y), abs(b[1] - y)) < _BAR_END_PT for x, y in bar_tops)
                   and not any(abs(mid_y(b) - y) < _BAR_END_PT and
                               min(abs(b[2] - x), abs(b[0] - x)) < _BAR_END_PT for x, y in bar_ends)
                   and not any(abs(mid_x(b) - x) < _BAR_END_PT and abs(mid_y(b) - y) < _BAR_END_PT
                               and abs(max(width(b), height(b)) - sz) < 1.0
                               for x, y, sz in _near_marks(marker_cells, mid_x(b), mid_y(b)))
                   and not any(_band(b, g["rect"]) for g in graphs)
                   # (nor a figure's frame round a whole plot: 3674805.3686691-005's
                   # second chart, its bars' values 51, 20, 20 inside it)
                   and not any(encloses(b, g["rect"]) for g in graphs)
                   # (nor a plot's own box, its sides within 1.5 pt of the
                   # graph's: ARTEAGA_PhD-056's narrow "Total" panel, its box
                   # 1 pt inside the graph's left, under half the next graph
                   # - every label in it was a note's)
                   and not any(all(abs(b[i] - g["rect"][i]) <= _PLOT_BOX_PT for i in range(4)) for g in graphs)
                   # (nor a panel's frame, as high as its graph, the strip
                   # beside it in the graph: phd-thesis-048's panels of one
                   # bar, "180 (1)" inside at its end)
                   and not any(abs(b[0] - g["rect"][0]) <= _BAR_END_PT and abs(b[1] - g["rect"][1]) <= _BAR_END_PT
                               and abs(b[3] - g["rect"][3]) <= _BAR_END_PT for g in graphs)]
    return tiles, bar_syms, small_boxes


def _swatches(tiles: list[tuple[float, float, float]], bar_syms: list[Symbol], boxes: list[Box]) -> list[Box]:
    """The boxes that are a legend's swatches, no bar's and no tile's."""
    # (a short bar is no swatch: phd-thesis-048's bars of 9.6 pt, their
    # values "764 (2)" printed at their ends)
    # (nor is a heat map's tile: each cell's value starts just right of the
    # tile before it - 2610.03095v1-019's 8 pt cells, 4 pt values)
    tile_cells = _cells(tiles, max((sz / 4 for _x, _y, sz in tiles), default=_BAR_END_PT))
    bar_boxes = SortedIndex([q for s in bar_syms if (q := _bar_box(s)) is not None], key=lambda q: q[0])
    swatches = [b for b in boxes if not any(same_box(b, q, _BAR_BOX_PT) for q in bar_boxes.between(b[0] - 2 * _BAR_BOX_PT, b[0] + 2 * _BAR_BOX_PT)) and
                not any(abs(mid_x(b) - x) <= sz / 4 and abs(mid_y(b) - y) <= sz / 4 and
                        abs(max(width(b), height(b)) - sz) <= sz / 4
                        for x, y, sz in _near_marks(tile_cells, mid_x(b), mid_y(b)))]
    return swatches


def _centred_on(ln: LabelLine, grid: BoxGrid[int], symbols: list[Symbol]) -> list[int | None]:
    """The mark each text of a line is centred on, if any."""
    on = []
    for t in ln["items"]:
        tc = (mid_x(t.bbox), mid_y(t.bbox))
        hit = [k for k in grid.near((tc[0], tc[1], tc[0], tc[1]), 0.0)
               if abs(symbols[k].cx - tc[0]) <= symbols[k].size / 2
               and abs(symbols[k].cy - tc[1]) <= symbols[k].size / 2]
        on.append(min(hit, key=lambda k: math.hypot(symbols[k].cx - tc[0],
                                                    symbols[k].cy - tc[1])) if hit else None)
    return on


def _ranked(near: list[int], ln: LabelLine, symbols: list[Symbol], keys: dict[int, str]) -> list[tuple[float, int]]:
    """The marks a label may belong to, the best first: (score, mark), one a
    spot."""
    # best score per spot (coincident markers - a point drawn twice,
    # a legend key on its sample - count as one spot)
    spots: dict[Point, tuple[float, int]] = {}
    for k in near:
        if _beyond_foot(ln["bbox"], symbols[k], ln["size"]):
            continue
        key = (round(symbols[k].cx, 1), round(symbols[k].cy, 1))
        if ln.get("piece"):
            # (an id printed in a marker is centred on it)
            b, m = ln["bbox"], symbols[k]
            sc = (math.hypot(mid_x(b) - m.cx, mid_y(b) - m.cy), k)
        else:
            sc = (_score(ln["bbox"], symbols[k]), k)
        if key not in spots or sc < spots[key]:
            spots[key] = sc
    ranked = sorted(spots.values())
    # a point marker within reach wins over bars: a chart of bars with
    # labelled points over them labels the points (Seongmin-PhD-036's
    # ratios 5.86 and 8.03, printed over bar tops beside their points)
    # (squares and rectangles may be short bars: VaskeBeaman2006-003)
    points = [r for r in ranked if symbols[r[1]].shape not in ("bar", "square", "rectangle", "tile")]
    if any(r[1] not in keys for r in points):
        ranked = points
    # a value printed inside a bar (a segment of a stacked bar) is that
    # bar's, whatever the neighbouring segments' tops
    inside = [r for r in ranked if _in_bar(ln["bbox"], symbols[r[1]])]
    if len(inside) == 1:
        ranked = inside
    return ranked


def _place(queue: list[LabelLine], grid: BoxGrid[int], symbols: list[Symbol], tiles: list[tuple[float, float, float]],
           got: dict[int, list[LabelLine]], bar_marks: list[int], graphs: list[GraphOut], marks: list[int], page: Page,
           keys: dict[int, str]) -> list[tuple[LabelLine, list[tuple[float, int]]]]:
    """Give each label line of `queue` its mark: into `got`.  Returned: the
    lines with no plain winner, with the marks within reach."""
    unsure: list[tuple[LabelLine, list[tuple[float, int]]]] = []  # (line, markers in reach) with no plain winner
    while queue:
        ln = queue.pop(0)
        # each piece of the line centred on a marker of its own: values
        # printed in neighbouring cells (2308.04785-006's correlation
        # matrices: "0.40 0.31 0.56" across three squares) - split at once,
        # though one marker would win the whole line
        if not ln.get("piece") and len(ln["items"]) > 1:
            on = _centred_on(ln, grid, symbols)
            if None not in on and len(set(on)) == len(on):
                queue[:0] = _pieces(ln)
                continue
        # (a number centred in a heat-map tile is that cell's value, however
        # close its neighbours: 2610.03095v1-019's 4 pt values in 8 pt
        # cells, each within reach of four)
        if tiles and _NUMERIC.fullmatch(ln["text"]):
            lc = (mid_x(ln["bbox"]), mid_y(ln["bbox"]))
            cell = [k for k in grid.near((lc[0], lc[1], lc[0], lc[1]), 0.0)
                    if symbols[k].shape == "tile" and abs(symbols[k].cx - lc[0]) <= symbols[k].size / 4
                    and abs(symbols[k].cy - lc[1]) <= symbols[k].size / 4]
            if len(cell) == 1:
                got.setdefault(cell[0], []).append(ln)
                continue
        # (a value is set tight against its point; a name may stand off)
        reach = (_NUMERIC_REACH_EMS if _NUMERIC.fullmatch(ln["text"]) else _TEXT_REACH_EMS) * ln["size"]
        if ln.get("piece"):
            reach = 0.0                    # (a piece must lie on its marker)
        near = [k for k in grid.near(ln["bbox"], reach) if _gap_to_symbol(ln["bbox"], symbols[k]) <= reach]
        # (and a bar it is printed inside, however far its end: the long
        # segments of 2305.15675v1 page 7's horizontal stacked bars)
        if not ln.get("piece"):
            seen = set(near)
            near += [k for k in bar_marks if k not in seen and _in_bar(ln["bbox"], symbols[k])]
        # a bar's value printed beside it, moved off its column clear of
        # its neighbours' labels (3832783.3834484-004: "14.31%" over the
        # gap between two bars, "2.88%" beyond reach of its own): the one
        # bar within 1.5 sizes whose value it states is its bar
        if not ln.get("piece"):
            k = _stated_bar(ln, graphs, symbols, marks, grid, page=page)
            if k is not None:
                if k not in keys:
                    got.setdefault(k, []).append(ln)
                continue
        if not near:
            ln["alone"] = True             # (may still be a second line: _attach_leftovers)
            continue
        ranked = _ranked(near, ln, symbols, keys)
        if not ranked:
            continue                       # (only bars it lies beyond the foot of)
        if len(ranked) > 1 and ranked[0][0] >= _RANK_MARGIN * ranked[1][0]:
            if len(ln["items"]) > 1:
                # ids printed in markers that touch run together into one
                # line ("4168 7640 1157"): each piece on its own marker
                queue[:0] = _pieces(ln)
                continue
            # (a lone value printed in a marker - an id in touching big
            # markers, 3368089.3409714-004 - is that marker's, nearest
            # centre first, as the pieces of a joined line are)
            b = ln["bbox"]
            tc = (mid_x(b), mid_y(b))
            centred = [r for _, r in ranked if r not in keys and symbols[r].shape != "bar" and
                  abs(symbols[r].cx - tc[0]) <= symbols[r].size / 2 and
                  abs(symbols[r].cy - tc[1]) <= symbols[r].size / 2]
            if len(ln["items"]) == 1 and centred:
                k = min(centred, key=lambda r: math.hypot(symbols[r].cx - tc[0], symbols[r].cy - tc[1]))
                got.setdefault(k, []).append(ln)
                continue
            unsure.append((ln, [(sc, r) for sc, r in ranked if r not in keys]))
            continue                       # no plain winner (yet)
        k = ranked[0][1]
        if k in keys:
            continue                       # a legend key's name
        got.setdefault(k, []).append(ln)
        # the other markers within reach, best first
        ln["close"] = [r for _, r in ranked[1:]]
    return unsure


def add_data_labels(graphs: list[GraphOut], symbols: list[Symbol], texts: list[Text], legend: Legend, names: set[str], boxes: list[Box],
                    is_marker: Callable[[Symbol], bool], *, page: Page) -> None:
    """Set s["label"] on each symbol that has a data label.  `names` are
    the legend entries' names; `boxes` the note boxes (nongraphs.text_boxes);
    only symbols for which is_marker(s) holds take part (frames and boxes
    classified as big squares would otherwise lie nearest to every text)."""
    if not graphs or not symbols or not texts:
        return
    texts = split_run_values(texts)
    own = _axes_own(graphs, texts)
    names = _name_parts(names)
    # (the keys' places in this list of symbols: the steps below work with
    # positions)
    keys = legend.positions(symbols)
    keys_at = [(symbols[i].cx, symbols[i].cy) for i in keys]
    tick = median((t.size for g in graphs for t in axis_labels(g)), 0.0)
    least = max(_LABEL_MIN_PT, _LABEL_MIN_TICK * tick)
    most = _LABEL_MAX_TICK * tick if tick else float("inf")
    tiles, bar_syms, small_boxes = _note_boxes(symbols, is_marker, boxes, graphs)
    # (graphs' titles are no labels: 2020.01.30.927558.full-030's "E5",
    # inside the top of its panel over a bar)
    from ..text.titles import find_title
    titles = {find_title(g["rect"], texts, symbols, page=page) for g in graphs} - {""}
    tall_bars = [(s.cx, s.cy, s.size) for s in symbols if s.shape == "bar" and not s.horizontal
                 and any(g["rect"][0] <= s.cx <= g["rect"][2] and s.cy > g["rect"][3] - _AT_TOP_PT
                                                   for g in graphs)]
    cands = []
    # (tiny items - specks of text 0.1 pt high - are dropped before lines
    # are made, so that they join nothing)
    swatches = _swatches(tiles, bar_syms, boxes)
    lines = [ln for ln in _lines([t for t in texts if t.size >= least], own)
             if not _after_swatch(ln, swatches)]
    # labels at the free ends of arrows first: an arrow says which point
    # they name, even when the text is part of a legend name ("-O1" of
    # "GCC -O1,-O2,-O3, -Os") or bigger than tick labels (up to twice
    # their size: 8.7 pt over 5.9 pt there)
    got: dict[int, list[LabelLine]] = {}   # symbol index -> [lines]
    arrowed = set()
    # (a cell made of the numbers in it has its label: 2510.06844v1-039's
    # four values a cell, "0.78,0.77,0.78,0.76")
    marks0 = [k for k, s in enumerate(symbols) if is_marker(s) and not (s.cell and s.label)]
    notes = _Notes(small_boxes, lines, texts, boxes, graphs, page)
    for ln in lines:
        if least <= ln["size"] <= 2 * (most / _LABEL_MAX_TICK) and len(ln["text"]) <= MAX_CHARS and \
                not any(id(t) in own for t in ln["items"]) and not notes.hold(ln) and \
                _arrow_label(ln, symbols, marks0, keys.keys(), got, page=page):
            arrowed.add(id(ln))
    lines = [ln for ln in lines if id(ln) not in arrowed]
    for ln in lines:
        txt, em = ln["text"], ln["size"]
        in_tiles = _tile_row(ln, tiles)
        if (len(txt) > MAX_CHARS or len(txt.split()) > MAX_WORDS) and not in_tiles or \
                not least <= em <= max(most, _in_tile_most(ln, tiles),
                                       _TILE_LABEL_FRAC * in_tiles):
            continue
        if any(id(t) in own for t in ln["items"]) or "=" in txt or ":" in txt:
            continue
        if txt in names and (not keys_at or any(
                ln["bbox"][0] - _KEY_LABEL_EMS * em <= kx <= ln["bbox"][0] + 0.5 * em and
                abs(ky - mid_y(ln["bbox"])) <= em for kx, ky in keys_at)):
            # (a legend name is no data label beside its own key; the same
            # name beside a point of a graph with no key there is: s41586-
            # 025-09215-4-005's panel a labels its Llama and Centaur dots,
            # the names of panels b and c's legend keys)
            continue
        if txt in titles:
            continue                       # a graph's title ("E5" over its bars)
        if notes.hold(ln):
            continue
        cx, cy = mid_x(ln["bbox"]), mid_y(ln["bbox"])
        if any(g["rect"][0] - em <= cx <= g["rect"][2] + em and
               g["rect"][1] - em <= cy <= g["rect"][3] + em for g in graphs) or any(
                abs(cx - bx) <= 0.5 * bw and 0 <= ln["bbox"][1] - by <= _OVER_BAR_EMS * em
                for bx, by, bw in tall_bars):
            # (or set on top of a bar rising above its plot box:
            # 2609.07542v1-011's "137 (48.8%)" over a bar past the top
            # grid line; or reaching its top, the axis ending at the
            # tallest bar - apiace-jwe-2024-033's rotated "92.02")
            cands.append(ln)
    marks = marks0
    if not marks:
        return
    if not cands:
        for k, lns in got.items():
            symbols[k].label = " ".join(ln["text"] for ln in lns)
        return
    grid: BoxGrid[int] = BoxGrid(max(_LABEL_CELL_PT, *(symbols[k].size for k in marks)))
    for k in marks:
        s = symbols[k]
        h = s.size / 2
        grid.add(k, (s.cx - h, s.cy - h, s.cx + h, s.cy + h))
    # (the bars alone, and those within reach as a set:
    # no.ntnu_inspera_146721987_149459097-060's ten scatter plots of
    # 117 120 points, many stacked on one spot, tested every marker
    # against a list of thousands for every label - 31 s)
    bar_marks = [k for k in marks if symbols[k].shape == "bar" and symbols[k].base is not None]
    cands = [ln for ln in cands if not _in_badges(ln, graphs, page) and not _over_fraction_bar(ln, page)]
    cands = _join_split_bar_labels(cands, [symbols[k] for k in bar_marks])
    queue = [ln for ln in cands if id(ln) not in arrowed]
    unsure = _place(queue, grid, symbols, tiles, got, bar_marks, graphs, marks, page, keys)
    _consistent(got, symbols, unsure)
    _attach_leftovers(got, cands)
    for k, lns in got.items():
        # (a bar's value printed level at its end has no turned words with
        # it: 3650212.3652114-010's row name "axion" turned just past
        # "605.3K", both within reach of the bar's end)
        if symbols[k].shape == "bar" and any(_VALUE_LINE.fullmatch(ln["text"]) and
                                                not any(t.rotated for t in ln["items"]) for ln in lns):
            lns = [ln for ln in lns if not any(t.rotated for t in ln["items"])]
        lns.sort(key=lambda ln: (-ln["bbox"][3], ln["bbox"][0]))
        symbols[k].label = " ".join(ln["text"] for ln in lns)
