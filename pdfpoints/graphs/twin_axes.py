"""Graphs with a scale on both sides (no option needed).

A graph may carry two y scales, one on the left and one on the right (or
two x scales, at the bottom and the top).  Each series belongs to one of
them; the reader is told which by
  * the legend: "SRAM (left axis)", "Pitch [right]", "CGP (RHS)", ...;
  * the axis titles: "SRAM area (µm²)" on the left, "CGP/M1 pitch (µm)" on
    the right name the series they carry;
  * colour: the labels or the title of an axis drawn in the colour of its
    series;
  * the categories: on a category axis, each category named by a word of
    one scale's title ("Number", "Ratio" under "Number of developers" on
    the left and "Ratio of developers" on the right) is read against that
    scale, whatever its series.
`assign_twin_axes` decides, per series name, which axis it uses, in that
order of evidence.  Series that none of these settles are mapped through
the left (bottom) axis, and a warning names them.
"""

from __future__ import annotations

import re
import sys
from typing import TYPE_CHECKING, Literal

from ..colours import color_name, is_grey
from ..geometry import median, mid_x, mid_y, width
from ..model import (
    Axis,
    Bar,
    GraphOut,
    Orient,
    Symbol,
    Text,
    is_nominal,
    label_box,
    label_rgb,
)
from . import graph_for_symbol

if TYPE_CHECKING:
    from ..naming.legend.namer import SeriesNamer
    from ..output.row_record import Row
    from ..page import Page

_SIDE_WORDS = {
    "y": ((r"\bleft\b|\blhs\b|\(l\)|\[l\]|primary", "first"),
          (r"\bright\b|\brhs\b|\(r\)|\[r\]|secondary|\baxis 2\b|\by2\b", "second")),
    "x": ((r"\bbottom\b|\blower\b|primary", "first"),
          (r"\btop\b|\bupper\b|secondary|\baxis 2\b|\bx2\b", "second")),
}


def _norm(s: str) -> str:
    return " ".join(re.sub(r"[^0-9a-z]+", " ", s.lower()).split())


_TITLE_BAND_PT = 40     # an axis title within 40 pt outside the axis
_TITLE_INSIDE_PT = 0.5  # or 0.5 pt inside it
_TITLE_ALONG_PT = 5     # along the axis within 5 pt of its ends
_TITLE_LINE_EMS = 1.6   # title lines within 1.6 font sizes of each other


_SAME_LINE_FRAC = 0.5   # turned words of one line lie over half of each other's width (1707.08356v2-018: 0 between two)


def axis_title(axis: Axis, texts: list[Text], side: int) -> list[Text]:
    """The text set beside an axis beyond its tick labels (its title),
    joined in reading order; `side` is -1 when it lies below / left of the
    axis line, +1 above / right."""
    if "between" in axis:
        return [axis["between"]]
    k = 0 if axis["orient"] == "y" else 1           # across the axis
    labels = [tx for _, tx in axis["labels"] if label_box(tx)]
    pos = axis["pos"]
    if labels:
        outer = min(tx.bbox[k] for tx in labels) if side < 0 else \
            max(tx.bbox[k + 2] for tx in labels)
    else:
        outer = pos
    band = (outer - _TITLE_BAND_PT, outer + _TITLE_INSIDE_PT) if side < 0 else (outer - _TITLE_INSIDE_PT, outer + _TITLE_BAND_PT)
    lo, hi = axis["lo"], axis["hi"]
    used = {id(tx) for tx in labels}
    picked = []
    for t in texts:
        if id(t) in used or not t.text or t.value is not None:
            continue
        b = t.bbox
        c_across = (b[k] + b[k + 2]) / 2
        c_along = (b[1 - k] + b[3 - k]) / 2
        if band[0] <= c_across <= band[1] and lo - _TITLE_ALONG_PT <= c_along <= hi + _TITLE_ALONG_PT:
            picked.append(t)
    # only the column (row) of text nearest the labels, and lines within
    # 1.6 text sizes of it: Seongmin-PhD-036's "Executions" beside its right
    # axis is followed, 11 pt further out, by the next chart's "Deletions(line)"
    if picked:
        def across(t: Text) -> float:
            return 0.5 * (t.bbox[k] + t.bbox[k + 2])
        first = min(picked, key=lambda t: abs(across(t) - outer))
        keep = [first]
        for t in sorted(picked, key=lambda t: abs(across(t) - outer)):
            if t is not first and any(abs(across(t) - across(o)) <= _TITLE_LINE_EMS * o.size for o in keep):
                keep.append(t)
        picked = keep
    if k == 1:
        return sorted(picked, key=lambda t: (-t.bbox[1], t.bbox[0]))
    # (turned words: the lines from the left, a panel's letter beside them
    # none of them - 1707.08356v2-018's "number of core" / "components, cN"
    # and "(c)")
    turned = [t for t in picked if t.rotated]
    if not turned:
        # (one line, a subscript among its words: Complex_networks_Principles
        # methods_apps-181's "N" and "k")
        if picked and max(t.bbox[1] for t in picked) < min(t.bbox[3] for t in picked):
            return sorted(picked, key=lambda t: t.bbox[0])
        return sorted(picked, key=lambda t: (t.bbox[1], t.bbox[0]))
    lines: list[list[Text]] = []
    for t in sorted(turned, key=lambda t: t.bbox[0]):
        if lines and max(o.bbox[2] for o in lines[-1]) - t.bbox[0] > _SAME_LINE_FRAC * width(t.bbox):
            lines[-1].append(t)
        else:
            lines.append([t])
    return [t for line in lines for t in sorted(line, key=lambda t: t.bbox[1])]




def axis_colours(axis: Axis, title_items: list[Text]) -> set[str]:
    """The colours (hex) of an axis's labels and title, black apart: an axis
    drawn in its series' colour says which series it carries."""
    cols = [label_rgb(tx) for _, tx in axis["labels"]] + \
        [t.rgb for t in title_items]
    # (dark greys are black too: seaborn's labels, 0.15 grey, at the left
    # of 2604.20779v1-027, its right ones purple)
    return {color_name(c)[1] for c in cols if c and not is_grey(c)} - {"#000000"}


_CAT_WORD_MIN = 3  # a category's word matched to an axis title: 3 letters or more


_ALL_WORDS_MIN = 2  # a name of two words or more, each a word of an axis title


def _word_set(s: str) -> set[str]:
    return {w for w in _norm(s).split() if len(w) >= _CAT_WORD_MIN and w.isalpha()}


def _shared_words(name: str, title: str) -> int:
    """How many words of `name` (three letters or more) are words of
    `title`; a word ending in "." (an abbreviation) counts when a title word
    starts with it."""
    have = _word_set(title)
    n = 0
    for raw in name.lower().split():
        w = re.sub(r"[^a-z.]", "", raw)
        if w.endswith(".") and len(w) > _CAT_WORD_MIN:
            if any(t.startswith(w[:-1]) for t in have):
                n += 1
        elif len(w) >= _CAT_WORD_MIN and w.rstrip(".") in have:
            n += 1
    return n


def _category_sides(g: GraphOut, key: str, n1: str, n2: str) -> dict[float, str] | None:
    """{category place: "first" | "second"} when the graph's other axis is
    a category axis and every category's name shares a word with exactly
    one of the two scales' titles, n1 and n2 (2308.08991-009: two box
    plots, "Number" read on "Number of developers" at the left, "Ratio" on
    "Ratio of developers" at the right); else None."""
    across: Orient = "x" if key == "y" else "y"
    m = g[across]["map"]
    if m["kind"] != "nominal" or not m["ticks"]:
        return None
    w1, w2 = _word_set(n1), _word_set(n2)
    out = {}
    for pos, label in m["ticks"]:
        lw = _word_set(label)
        a, b = bool(lw & w1), bool(lw & w2)
        if a == b:
            return None
        out[pos] = "first" if a else "second"
    if len(set(out.values())) < 2:
        return None                       # (all on one side: no evidence of a choice)
    return out


_REACH_FRAC = 0.5  # Derex_Mesoudi_TICS_2020 p3: a series reaching half a scale's length past its end is not on it (1.1)


def _beyond(axis: Axis, span: tuple[float, float]) -> bool:
    """Whether a series' extent along the data axis runs past the scale."""
    reach = _REACH_FRAC * (axis["hi"] - axis["lo"])
    return span[0] < axis["lo"] - reach or span[1] > axis["hi"] + reach


_END_TITLE_EMS = 4.0       # 3297663.3310314-007: a y scale's name under its foot within 4 of its size (2.8)
_END_TITLE_CENTRED = 0.5   # its middle within half its size of the labels' (0.04)


def _title_under(axis: Axis, texts: list[Text]) -> list[Text]:
    """The name of a y scale set level under its column of labels, alone
    there (3297663.3310314-007's "IPC" beside the category names)."""
    boxes = [tx.bbox for _, tx in axis["labels"] if label_box(tx)]
    if axis["orient"] != "y" or not boxes:
        return []
    column = (min(b[0] for b in boxes) + max(b[2] for b in boxes)) / 2
    foot = min(b[1] for b in boxes)         # (the axis line may run on down between the category names)
    under = [t for t in texts if t.text and t.text.strip() and t.value is None and not t.rotated and
             0 <= foot - t.bbox[3] <= _END_TITLE_EMS * t.size and
             abs(mid_x(t.bbox) - column) <= _END_TITLE_CENTRED * t.size]
    return under if len(under) == 1 else []


def _beside_labels(axis: Axis, texts: list[Text]) -> list[Text]:
    """The texts less those level and under a y scale's lowest label: the
    name under the next chart's scale (3297663.3310314-007's Figure 3 took
    Figure 1's "IPC")."""
    boxes = [tx.bbox for _, tx in axis["labels"] if label_box(tx)]
    if axis["orient"] != "y" or not boxes:
        return texts
    foot = min(b[1] for b in boxes)
    return [t for t in texts if t.rotated or t.bbox[3] >= foot]


_Scale = tuple[str, int, int, float, float]


def _scale_of(axis: Axis, which: str) -> _Scale:
    """Which of its plot's two scales an axis is ("first", "second"), its
    ends and the line of its scale, to know the same one beside another
    plot by."""
    m = axis["map"]
    a, b = (m["a"], m["b"]) if m["kind"] == "linear" else (0.0, 0.0)
    return which, round(axis["lo"]), round(axis["hi"]), round(a, 4), round(b, 2)


def _labelled_scales(graphs: list[GraphOut]) -> dict[_Scale, Axis]:
    """The scales of a page's plots of two scales that have labels: a panel
    between those at the ends of its row has the two scales of the row, their
    names and colours beside those panels only (libprobe-ease-25-009)."""
    out: dict[_Scale, Axis] = {}
    for g in graphs:
        for which, axis in (("first", g["y"]), ("second", g.get("y2"))):
            if axis is not None and axis["labels"]:
                out.setdefault(_scale_of(axis, which), axis)
    return out


def assign_twin_axes(g: GraphOut, texts: list[Text], series_info: dict[str, set[str]],
                     reach: dict[str, tuple[float, float]] | None = None,
                     shared: dict[_Scale, Axis] | None = None) -> tuple[dict[str, str], list[str]]:
    """({series name: "first" | "second"}, names it could not place) for a
    graph with a second scale (g["y2"] or g["x2"]); series_info is {name:
    set of colour hex codes}; reach is {name: its extent along the data
    axis} (a series running past one scale's end is read on the other,
    and then the unplaced ones on the first: Derex_Mesoudi_TICS_2020
    page 3's density curve rising past the counts' scale, its bars on
    that).  Also sets g["twin"] = {"axis": data axis
    letter, "sides": the two sides' names, "titles": the axis titles}."""
    key: Orient
    key2: Literal["x2", "y2"]
    key, key2 = ("y", "y2") if "y2" in g else ("x", "x2")
    first, second = g[key], g[key2]
    rect = g["rect"]
    mid = mid_x(rect) if key == "y" else mid_y(rect)
    if shared and key == "y":
        first, second = (a if a["labels"] else shared.get(_scale_of(a, which), a) for which, a in (("first", first), ("second", second)))
    t1 = _title_under(first, texts) or axis_title(first, _beside_labels(first, texts), -1 if first["pos"] < mid else 1)
    t2 = _title_under(second, texts) or axis_title(second, _beside_labels(second, texts), -1 if second["pos"] < mid else 1)
    n1 = _norm(" ".join(t.text for t in t1))
    n2 = _norm(" ".join(t.text for t in t2))
    c1, c2 = axis_colours(first, t1), axis_colours(second, t2)
    # (or a colour named in its title: GovernmentPurchasesPlant-LevelPro_
    # preview-029's "log Aircraft (thick, blue)" and "... (medthin, black)")
    for hexes in series_info.values():
        for h in hexes - {""}:            # (a pattern's: of no known colour)
            word = color_name((int(h[1:3], 16) / 255, int(h[3:5], 16) / 255, int(h[5:7], 16) / 255))[0]
            for n, own in ((n1, c1), (n2, c2)):
                if word in _word_set(n):
                    own.add(h)
    names = ("left", "right") if key == "y" else ("bottom", "top")
    g["twin"] = {"axis": key, "sides": names, "titles": (n1, n2)}
    cats = _category_sides(g, key, n1, n2)
    if cats:
        g["twin"]["categories"] = cats
    out, unsure = {}, []
    by_title: set[str] = set()       # the sides of the series an axis title names
    by_words: dict[str, str] = {}    # series placed by a word they share with a title
    for name, colours in series_info.items():
        nn = "" if name.startswith("#colour ") else _norm(name)
        side = None
        for pat, which in _SIDE_WORDS[key]:
            if nn and re.search(pat, f" {name.lower()} "):
                side = which
        if side is None and nn:
            in1 = re.search(rf"\b{re.escape(nn)}\b", n1) is not None
            in2 = re.search(rf"\b{re.escape(nn)}\b", n2) is not None
            if not in1 and not in2 and len(own := _word_set(nn)) >= _ALL_WORDS_MIN:
                # (or its every word: 2605.01575v1-024's "frontend-bound%"
                # on "frontend/backend-bound %")
                in1, in2 = own <= _word_set(n1), own <= _word_set(n2)
            if in1 != in2:
                side = "first" if in1 else "second"
                by_title.add(side)
        if side is None and nn:
            # (else the title sharing more of its words, an abbreviation -
            # a word ending in "." - matching the start of one: Memory_
            # systems_cacheDRAMdisk-062's "Phy. Gate Length" on "Physical
            # Gate Length (nm)", "Dynamic Power" on "Normalized Total Chip
            # Power")
            k1, k2 = _shared_words(name, n1), _shared_words(name, n2)
            if k1 != k2:
                side = "first" if k1 > k2 else "second"
                by_words[name] = side
        if side is None and colours:
            m1, m2 = bool(colours & c1), bool(colours & c2)
            if m1 != m2:
                side = "first" if m1 else "second"
        if side is None and colours and bool(c1) != bool(c2):
            # (one scale drawn in colour, claimed by another series, the
            # other black: the series of other colours use the black one -
            # 2607.25333v1-009's bars on the left, its orange line on the
            # orange right scale)
            coloured = c1 or c2
            if not colours & coloured and any(cs & coloured for nm, cs in series_info.items() if nm != name):
                side = "second" if c1 else "first"
        if side is None and cats:
            side = "category"              # (each point by its category: twin_view)
        if side is None:
            side = "first"
            unsure.append(name)
        out[name] = side
    if reach and unsure:
        past = {name: [k for k, ax in (("first", first), ("second", second)) if _beyond(ax, ext)]
                for name, ext in reach.items() if name in out}
        placed = {"second" if ks == ["first"] else "first" for ks in past.values() if len(ks) == 1}
        if len(placed) == 1:
            side = next(iter(placed))
            other = "second" if side == "first" else "first"
            for name in unsure:
                ks = past.get(name, [])
                out[name] = side if len(ks) == 1 else other
            unsure = []
    if len(by_title) == 1:
        # (one scale's title names its series: the others' scale is the
        # other one - Bach-PhD-132's "ratio=OAG/SG" on the right scale,
        # "Ratio OAG/SG", the coverage series on the left, "Overlap-Aware
        # Greedy (OAG)" too, though it shares "OAG" with that title)
        named = next(iter(by_title))
        other = "second" if named == "first" else "first"
        for name in unsure:
            out[name] = other
        unsure = []
        for name, side in by_words.items():
            if side == named:
                out[name] = other
    return out, unsure


_FOOT_OFF_PT = 3.0       # bars standing up to 3 pt off their scale's 0 (Derex_Mesoudi_TICS_2020-003: 0.6)
_FOOT_LEVEL_PT = 0.3     # all on one level, within 0.3 pt
_FOOT_BARS_MIN = 3       # three bars or more
_WHOLE_TOL = 0.05        # their heights over it whole numbers within 0.05 (0.02), read off the scale not (0.1)


def _counts_from_foot(g: GraphOut, bars: list[Symbol]) -> None:
    """Bars counted on a scale drawn beside the plot, not quite level with
    it: when all stand on one foot a little off the scale's 0 and their
    heights over that foot are whole numbers, which the tops read off the
    scale are not, each is moved to stand on the 0 (Derex_Mesoudi_TICS_
    2020-003's counts of 1 to 7, read as 1.11 to 7.12: the scale beside
    the density curve begins lower than the bars)."""
    m = g["y2"]["map"]
    if m["kind"] != "linear" or not m["a"] or len(bars) < _FOOT_BARS_MIN or any(b.base is None for b in bars):
        return
    zero = -m["b"] / m["a"]
    feet = sorted(b.foot() for b in bars)
    off = median(feet) - zero
    if feet[-1] - feet[0] > _FOOT_LEVEL_PT or not 0 < abs(off) <= _FOOT_OFF_PT:
        return

    def off_whole(shift: float) -> float:
        vs = [m["a"] * (b.cy - shift) + m["b"] for b in bars]
        return max(abs(v - round(v)) for v in vs)
    if off_whole(off) <= _WHOLE_TOL < off_whole(0.0):
        for b in bars:
            b.cy -= off
            if isinstance(b, Bar):
                b.base = b.foot() - off


def twin_axes(graphs: list[GraphOut], symbols: list[Symbol], namer: SeriesNamer, texts: list[Text], debug: bool, *, page: Page) -> None:
    """For each graph with a scale on both sides, which scale each of its
    series is read against (g["twin_map"]: series name -> "first" /
    "second")."""
    twins = [g for g in graphs if "y2" in g or "x2" in g]
    if not twins:
        return
    info: dict[int, dict[str, set[str]]] = {}
    reach: dict[int, dict[str, tuple[float, float]]] = {}
    hues: dict[tuple[int, str], set[str]] = {}
    for s in symbols:
        _, g = graph_for_symbol(graphs, s, page=page)
        if s.series_name:
            hues.setdefault((g["no"], s.series_name), set()).add(color_name(s.rgb)[1])
    for s in symbols:
        _, g = graph_for_symbol(graphs, s, page=page)
        if "y2" in g or "x2" in g:
            # (a name given to marks of two colours, a scale in each colour:
            # 2607.13438v1-007's dashes, blue and red - placed_key finds them)
            name = s.series_name or namer.name(s, g)
            key = twin_key("" if len(hues.get((g["no"], name), ())) > 1 else name, s)
            info.setdefault(g["no"], {}).setdefault(key, set()).add(color_name(s.rgb)[1])
            along = s.cy if "y2" in g else s.cx
            lo, hi = reach.setdefault(g["no"], {}).get(key, (along, along))
            reach[g["no"]][key] = (min(lo, along), max(hi, along))
    shared = _labelled_scales(twins)
    for g in twins:
        g["twin_map"], unsure = assign_twin_axes(g, texts, info.get(g["no"], {}), reach.get(g["no"]), shared)
        if debug:
            print("[debug] graph {} has two scales; titles {}; series {}".format(
                g["no"], g["twin"]["titles"], g["twin_map"]), file=sys.stderr)
        if "y3" in g:
            words = axis_title(g["y3"], texts, 1)
            g["twin"]["outer"] = _norm(" ".join(t.text for t in words))
            inks = axis_colours(g["y3"], words)
            for name, colours in info.get(g["no"], {}).items():
                if colours & inks or _norm(name) == g["twin"]["outer"]:
                    g["twin_map"][name] = "third"
                    unsure = [u for u in unsure if u != name]
        g["twin_unsure"] = set(unsure)
        if "y2" in g:
            _counts_from_foot(g, [s for s in symbols if s.shape == "bar" and
                                  graph_for_symbol(graphs, s, page=page)[1] is g and
                                  g["twin_map"].get(twin_key(s.series_name or namer.name(s, g), s)) == "second"])


def warn_twin_unsure(pno: int, graphs: list[GraphOut], rows: list[Row], warnings: list[str]) -> None:
    """Warn about reported series whose scale (left or right) is unknown."""
    for g in graphs:
        if both_x_scales(g):
            continue                    # (every point read on both)
        unsure = g.get("twin_unsure", ())
        # (the key of an unnamed series is its colour, as in twin_key)
        # (rows read on both scales, each in its column, are no guess)
        names = sorted({r.series or r.color_hex for r in rows if r.graph == g["no"]
                           and (r.series or "#colour " + r.color_hex) in unsure
                           and not r.has("y_right") and not r.has("x_top")})
        if names:
            warnings.append("page {} graph {} has a scale on both sides; not known which one "
                            "series {} use{}: read against the {} one".format(
                                pno, g["no"], ", ".join(repr(u) for u in names),
                                "" if len(names) > 1 else "s", g["twin"]["sides"][0]))


OUTER = "outer right"     # the side of a third y scale


def twin_key(series: str, s: Symbol) -> str:
    """A series for choosing its scale: its name, or for unnamed series
    (no legend) its colour."""
    return series if series else "#colour " + color_name(s.rgb)[1]


def placed_key(g: GraphOut, series: str, s: Symbol) -> str:
    """The key its scale was chosen under: a series named after that, by a
    text at its line's end (pdf-stress seed 21's eddf1cb4927a), was placed
    by its colour."""
    key, placed = twin_key(series, s), g.get("twin_map", {})
    return by_colour if key not in placed and (by_colour := twin_key("", s)) in placed else key


def twin_view(g: GraphOut, series: str, s: Symbol | None = None) -> tuple[GraphOut, str]:
    """The graph as seen by one series (and point s): with its own scale as
    the data axis when the graph has two, and the name of that scale's
    side.  A series read by category takes the scale of the category
    nearest the point."""
    tw = g.get("twin")
    if not tw:
        return g, ""
    k = "y" if "y2" in g else "x"
    side = g.get("twin_map", {}).get(series)
    if side == "category" and s is not None:
        along = s.cx if k == "y" else s.cy
        cats = tw["categories"]
        side = cats[min(cats, key=lambda p: abs(p - along))]
    if side == "third":
        return {**g, "y": g["y3"]}, OUTER
    if side == "second":
        twin: GraphOut = {**g, "y": g["y2"]} if k == "y" else {**g, "x": g["x2"]}
        return twin, tw["sides"][1]
    return g, tw["sides"][0]


def both_x_scales(g: GraphOut) -> bool:
    """Whether every point of a graph is read on both its x scales, the
    top one's reading in a column of its own: a chart of rows of categories (a category y axis) with a
    scale along the bottom and another along the top - 2609.01527v1-004's
    stacked bars of pipeline slots in percent under a top scale of IPC,
    one marker per row, the two read alike across the rows."""
    return "x2" in g and not g["rot"] and is_nominal(g["y"]) and \
        g["x"]["map"]["kind"] in ("linear", "log") and g["x2"]["map"]["kind"] in ("linear", "log")
