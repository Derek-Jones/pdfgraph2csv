"""Legend keys and their labels: a marker or line sample with a label to its
right; legends of colour swatches numbered 1, 2, 3 ...; legends whose
labels are numbers.
"""

from __future__ import annotations

import bisect
import re
from collections.abc import Sequence
from typing import TYPE_CHECKING, cast

from ...charts.samples import legend_samples
from ...geometry import median, mid_y, subpath_bbox, width
from ...marks.text_markers import MARK_CHARS
from ...model import BAND_SHAPES, Line, Path, Symbol, Text, text_of
from ...spatial import BoxGrid, SortedIndex
from ...text.items import is_number

if TYPE_CHECKING:
    from ...page import Page


_KEY_SAMPLE_MIN_PT = 2   # a sample beside a marker legend key: over 2 pt long (Bach-PhD-132)


def legend_line_samples(paths: list[Path]) -> list[Line]:
    """The line samples of legend entries (charts.samples: level strokes,
    filled dashes and bands, round-capped outlines) over 2 pt long, as
    (left, right, level)."""
    return [Line(sm.box[0], sm.box[2], mid_y(sm.box)) for sm in legend_samples(paths)
            if width(sm.box) > _KEY_SAMPLE_MIN_PT]


def find_legend(symbols: list[Symbol], texts: list[Text], hlines: Sequence[Line] | tuple = (), *, page: Page) -> dict[int, str]:
    """Legend keys: a marker with a (non-numeric) label just to its right on
    the same line - measured from the end of the line sample the marker sits
    on, if any.  Returns {symbol index: label}.

    Markers stacked on one spot (and repeated line samples) are looked at
    once: ThomasBockPhD-073 stacks tens of thousands of identical markers,
    each with its own line sample, and looking at each pair took minutes.
    Every copy gets the key its spot gets."""
    # (lists only for the spots with copies, and the table of spots let go
    # before the search: Eljabri-PhD-155's 78 000 curve vertices, each on
    # a spot of its own, took 16 MB in lists of one)
    first, dups = {}, {}
    for i, s in enumerate(symbols):
        j = first.setdefault((s["cx"], s["cy"], s["size"]), i)
        if j != i:
            dups.setdefault(j, []).append(i)
    if not dups:
        del first
        return _find_legend(symbols, texts, set(hlines), [1] * len(symbols), page=page)
    rep_of = list(first.values())        # (in increasing order)
    del first
    reps = [symbols[i] for i in rep_of]
    keys = _find_legend(reps, texts, set(hlines), [1 + len(dups.get(i, ())) for i in rep_of], page=page)
    out = {}
    for r, label in keys.items():
        out[rep_of[r]] = label
        for i in dups.get(rep_of[r], ()):
            out[i] = label
    return out


_LEAD_LEVEL_EMS = 0.5  # a value read out after a lead-in: level within half a font size
_LEAD_GAP_EMS = 1.5    # within 1.5 font sizes after it


def _reads_out_value(t: Text, texts: list[Text]) -> bool:
    """Text ending in a colon with a number just after it on its line."""
    if not text_of(t).strip().endswith(":"):
        return False
    size = t["size"] or 1.0
    return any(is_number(o) and abs(o["center"][1] - t["center"][1]) < _LEAD_LEVEL_EMS * size and
               0 <= o["bbox"][0] - t["bbox"][2] <= _LEAD_GAP_EMS * size for o in texts)


_LABEL_MAX_CHARS = 60       # a legend label is at most 60 characters
_UNIT_KEYS_MIN = 3          # numbers with units name series for 3 keys of different looks or more (Fuchs_PhD-062)
LABEL_LEVEL_EMS = 0.6      # a label level with its key: within 0.6 of a font size
_SAMPLE_CELL_PT = 8.0       # line samples filed in cells of 8 pt
_SAMPLE_REACH_PT = 0.5      # a key on a sample: within 0.5 pt of its ends
_SAMPLE_LEVEL_SIZES = 0.3   # and 0.3 of the key's size across
_LABEL_BEFORE_EMS = 0.2     # a label starts from 0.2 of a font size before the key's right
_LABEL_AFTER_EMS = 3        # to 3 font sizes after it
_NEAR_KEYS_EMS = 20         # keys beside a label: within 20 font sizes to its right
_HELPER_GLYPH = 0.3         # glyphs under 0.3 of the label's size are invisible helpers
_SUBSCRIPT_MAX = 0.9        # a subscript is under 0.9 of the label's size
_SUBSCRIPT_BACK_EMS = 0.1   # it starts from 0.1 of a font size before the label's end
_SUBSCRIPT_GAP_EMS = 0.3    # to 0.3 after
_SUBSCRIPT_LEVEL_EMS = 0.7  # level within 0.7 of a font size
_NEXT_WORD_SIZE = 0.05      # the next word of a label: its size within 5%
_NEXT_WORD_GAP_EMS = 0.4    # within 0.4 of a font size after
_NEXT_WORD_LEVEL_EMS = 0.1  # on the label's baseline within 0.1 of a font size
_CURVE_NEIGHBOUR = 0.5      # a marker on a dense curve has neighbours within half its size across
_CURVE_MIN_GAP = 0.25       # from a quarter of its size
_CURVE_SIZE_RATIO = 2.0     # a neighbour at most twice its size
_STACKED_PT = 1.5           # stacked legend entries line up within 1.5 pt
_STACKED_ROWS_EMS = 4       # rows within 4 font sizes per entry (those between two


                            # keys of a column, and the copies of the upper: two
                            # labelled points that happen to line up 86 pt apart
                            # are no legend - s41586-025-09215-4-005's "Claude 2"
                            # over "Llama")


def _find_legend(symbols: list[Symbol], texts: list[Text], hlines: set[Line], weight: list[int], *, page: Page) -> dict[int, str]:
    """find_legend on distinct markers; weight[i]: copies of marker i."""
    entries = {}
    # possible labels (a long line of a paragraph is none), by height on
    # the page, so each marker only looks at the texts on its own line
    # (a lead-in to a value - "RMSE: 2.14", in a fit annotation beside a
    # stray data point, ThomasBockPhD-073 - names no series)
    # (a marker set as text, "×", names nothing - cbook1_2-1507)
    # (a number with its unit may name a series - Fuchs_PhD-062's "45nm"
    # ... "5nm", one per process - kept below only when three keys of
    # different looks or more are named so)
    with_unit = {id(t) for t in texts if is_number(t) and any(ch.isalpha() for ch in text_of(t))}
    labels = SortedIndex([t for t in texts
                          if not ((is_number(t) and id(t) not in with_unit) or t["rotated"] or not text_of(t).strip()
                                  or text_of(t).strip() in MARK_CHARS
                                  or len(text_of(t).strip()) > _LABEL_MAX_CHARS) and not _reads_out_value(t, texts)],
                         key=lambda t: t["center"][1])
    reach = LABEL_LEVEL_EMS * max((t["size"] or 1.0 for t in labels.items), default=1.0)
    # line samples (horizontal), so a marker looks only at the samples
    # around itself
    hl_grid = BoxGrid(_SAMPLE_CELL_PT)
    for x0, x1, y in hlines:
        hl_grid.add((x0, x1, y), (x0 - _SAMPLE_REACH_PT, y, x1 + _SAMPLE_REACH_PT, y))
    by_left = sorted(texts, key=lambda o: o["bbox"][0])     # (for label continuations)
    by_y = SortedIndex(symbols, key=lambda u: u["cy"])
    keys_by_label = {}
    whole_by_label: dict[int, str] = {}
    rights: dict[int, float] = {}
    for i, s in enumerate(symbols):
        # (a bar stands on the baseline: never a key - the tallest bars of
        # Memory_systems_cacheDRAMdisk-051 reach the subtitle beside them.
        # A box plot's legend key is read as a little box plot, and must be
        # found as a key: Seongmin-PhD-044)
        if s["shape"] in ("bar", "stem", "tick", "tile", "errorbar", "area") or s["shape"] in BAND_SHAPES or s.get("bean"):
            continue                 # (nor a bean plot's point: its category names it -
                                     # Mohamed_Rakha_PhD-101's "Classical")
        right = s["cx"] + s["size"] / 2
        tol = _SAMPLE_LEVEL_SIZES * max(s["size"], 1.0)
        for x0, x1, y in hl_grid.near((s["cx"], s["cy"] - tol, s["cx"], s["cy"] + tol)):
            if x0 - _SAMPLE_REACH_PT <= s["cx"] <= x1 + _SAMPLE_REACH_PT and abs(y - s["cy"]) < tol:
                right = max(right, x1)
        rights[i] = right
        best = None
        for t in labels.between(s["cy"] - reach, s["cy"] + reach):
            size = t["size"] or 1.0
            gap = t["bbox"][0] - right
            if not (-_LABEL_BEFORE_EMS * size <= gap <= _LABEL_AFTER_EMS * size):
                continue
            if abs(t["center"][1] - s["cy"]) > LABEL_LEVEL_EMS * size:
                continue
            # text outside the graph that holds the marker (a data point at
            # the edge of the plot next to the body text) is no legend label
            # (its left end inside counts: a legend over the plot's top
            # right corner, its labels running out of the box -
            # BayesianModelsCog_ReverseEngMind-445's "Human" and "Model")
            if any(r[0] < s["cx"] < r[2] and r[1] < s["cy"] < r[3] and
                   not (r[0] <= t["center"][0] <= r[2] and r[1] <= t["center"][1] <= r[3]) and
                   not (r[0] <= t["bbox"][0] <= r[2] and r[1] <= t["center"][1] <= r[3])
                   for r in page.graph_facts.graph_rects):
                continue
            if best is None or gap < best[0]:
                best = (gap, t)
        if best:
            t = best[1]
            label = text_of(t).strip()
            # (markers: not the legend's frame box; the markers at the label's
            # height found once per label, by bisection: thousands of points
            # beside a label took minutes on ESEUR-slowpages)
            near_keys = keys_by_label.get(id(t))
            if near_keys is None:
                ty, reach_y = t["center"][1], 2 * t["size"]
                near_keys = keys_by_label[id(t)] = [
                    u for u in by_y.between(ty - reach_y, ty + reach_y)
                    if u["size"] < 2 * t["size"] and abs(u["cy"] - ty) < reach_y
                    and t["bbox"][2] < u["cx"] < t["bbox"][2] + _NEAR_KEYS_EMS * t["size"]]
            # subscripts / superscripts that continue the label: f + 16
            # (found once per label: they depend on it alone - ESEUR page
            # 308's thousands of points beside one label each read every
            # word of the page again)
            got = whole_by_label.get(id(t))
            if got is not None:
                label = _label_lines(s, t, got, labels)
                entries[i] = (label, t)
                continue
            end = t["bbox"][2]
            whole = label       # (the label up to its last word that is no number)
            joined = set()

            def script(o: Text, at: float, t: Text = t, joined: set[int] = joined) -> bool:
                return o is not t and id(o) not in joined and o["size"] < _SUBSCRIPT_MAX * t["size"] and \
                    o["size"] >= _HELPER_GLYPH * t["size"] and \
                    -_SUBSCRIPT_BACK_EMS * t["size"] <= o["bbox"][0] - at < _SUBSCRIPT_GAP_EMS * t["size"] and \
                    abs(o["center"][1] - t["center"][1]) < _SUBSCRIPT_LEVEL_EMS * t["size"]
            for o in by_left:
                if o["size"] < _HELPER_GLYPH * t["size"] or id(o) in joined:
                    continue                 # invisible helper glyphs
                if script(o, end):
                    # (a subscript and a superscript set one over the other,
                    # the lower first: 2411.16433v1-066's legend names, N
                    # with 2 below and PO above -> "N2PO")
                    stack = sorted((u for u in by_left if u is o or script(u, o["bbox"][0])),
                                   key=lambda u: u["center"][1])
                    for u in stack:
                        label += text_of(u).strip()
                        joined.add(id(u))
                    end = max(u["bbox"][2] for u in stack)
                    whole = label
                elif o is not t and abs(o["size"] - t["size"]) <= _NEXT_WORD_SIZE * t["size"] and \
                        0 < o["bbox"][0] - end <= _NEXT_WORD_GAP_EMS * t["size"] and \
                        abs(o["p0"][1] - t["p0"][1]) < _NEXT_WORD_LEVEL_EMS * t["size"] and \
                        not o["rotated"] and \
                        not any(end < u["cx"] < o["bbox"][0] and
                                abs(u["cy"] - t["center"][1]) < t["size"] for u in near_keys):
                    # the next word of the label, set as a separate piece
                    # ("FULL" in small capitals, then "higher"); a number
                    # only when a word follows it (economies-open-
                    # intelligence-005's "Top 20 (Inclusive)")
                    label += " " + text_of(o).strip()
                    end = o["bbox"][2]
                    if o["value"] is None:
                        whole = label
            label = whole
            whole_by_label[id(t)] = whole
            label = _label_lines(s, t, label, labels)
            entries[i] = (label, t)
    if with_unit:
        unit_keys = [i for i, e in entries.items() if id(e[1]) in with_unit]
        if len({(symbols[i]["shape"], symbols[i].get("rgb")) for i in unit_keys}) < _UNIT_KEYS_MIN:
            for i in unit_keys:
                del entries[i]
    _centred_labels(symbols, entries, rights, labels, reach, page=page)
    keys = {i: e[0] for i, e in entries.items()}
    # a label with a marker for its key is not named also by corners of
    # lines that pass beside it (ESEUR-213: its curves run through both
    # legends, past the coloured squares' names); a line's corner keys
    # only a label with no marker (2602.03839v2-029's "Qwen2.5 7B" on its
    # flat line)
    marked = {id(entries[i][1]) for i in keys if symbols[i]["shape"] != "line"}
    keys = {i: v for i, v in keys.items() if symbols[i]["shape"] != "line" or id(entries[i][1]) not in marked}
    # a key stands apart on its line; markers along a dense data curve have
    # neighbours just left and right of them (concentric layers are fine)
    if keys:
        grid = {}
        cell = max(1.0, median(s["size"] for s in symbols))
        for j, s in enumerate(symbols):
            grid.setdefault((int(s["cx"] // cell), int(s["cy"] // cell)), []).append(j)
        rects = page.graph_facts.graph_rects

        def in_plot(u: Symbol) -> bool:
            # (within half its size: a point on the plot's corner, its centre
            # rounded a little outside - the cairo copy of the user's
            # reportlab-svg-wkhtmltopdf-sigdigits)
            h = u["size"] / 2
            return any(r[0] - h <= u["cx"] <= r[2] + h and r[1] - h <= u["cy"] <= r[3] + h for r in rects)
        for i in list(keys):
            s = symbols[i]
            reach = 2.0 * s["size"]
            # (a key well outside every plot - farther than its size - has no
            # curve neighbour in one: the user's reportlab-svg-libreoffice-
            # sigdigits, its "anchor" key 11 pt right of the data point at
            # the plot's corner; a point on a plot's edge is no key -
            # 0307278v2-003)
            sz = s["size"]
            outside = not any(r[0] - sz <= s["cx"] <= r[2] + sz and r[1] - sz <= s["cy"] <= r[3] + sz for r in rects)
            gx, gy = int(s["cx"] // cell), int(s["cy"] // cell)
            n = int(reach // cell) + 1
            for dx in range(-n, n + 1):
                for dy in (-1, 0, 1):
                    for j in grid.get((gx + dx, gy + dy), ()):
                        o = symbols[j]
                        ddx = abs(o["cx"] - s["cx"])
                        # (heat map tiles under a key are no curve: the
                        # legend drawn over Energy-Efficient_GPU_AllocFreqMan-
                        # 008's heat map)
                        # (nor the corners of lines passing the key: ESEUR-
                        # 213's curves through its legends)
                        # (nor the legend's own background, a box several
                        # times the key's size: 2204.06531-006's 41 pt box
                        # behind its 10 pt "links" key)
                        if j != i and o["shape"] not in ("tile", "line", *BAND_SHAPES) and \
                                o["size"] <= _CURVE_SIZE_RATIO * s["size"] and \
                                abs(o["cy"] - s["cy"]) < _CURVE_NEIGHBOUR * s["size"] and \
                                _CURVE_MIN_GAP * s["size"] < ddx < reach and not (outside and in_plot(o)):
                            keys.pop(i, None)
    # legend entries line up with each other (stacked or side by side); an
    # annotation next to a data point does not.  When a page has an aligned
    # legend, unaligned candidates are dropped.
    ids = list(keys)
    grouped = set()
    # (each key against the keys of its column - within _STACKED_PT across -
    # and of its row - within 1 pt up the page - only, and the weight of
    # the keys between two of a column summed from the column sorted up
    # the page: ESEUR-213's many line vertices beside the labels, every
    # pair against every other key, took seven minutes)
    by_x = sorted(ids, key=lambda i: symbols[i]["cx"])
    xs = [symbols[i]["cx"] for i in by_x]
    ids_by_y = sorted(ids, key=lambda i: symbols[i]["cy"])
    ys = [symbols[i]["cy"] for i in ids_by_y]
    for a in ids:
        sa, ta = symbols[a], entries[a][1]
        col = by_x[bisect.bisect_left(xs, sa["cx"] - _STACKED_PT):bisect.bisect_right(xs, sa["cx"] + _STACKED_PT)]
        col = [c for c in col if abs(symbols[c]["cx"] - sa["cx"]) <= _STACKED_PT]
        col.sort(key=lambda c: symbols[c]["cy"])
        col_y = [symbols[c]["cy"] for c in col]
        acc = [0]
        for c in col:
            acc.append(acc[-1] + weight[c])
        row = ids_by_y[bisect.bisect_left(ys, sa["cy"] - 1.0):bisect.bisect_right(ys, sa["cy"] + 1.0)]
        for b in set(col) | set(row):
            if a >= b or entries[a][1] is entries[b][1]:
                continue
            sb, tb = symbols[b], entries[b][1]
            # (labels set flush left, centred or flush right: pgfplots
            # centres them - agentic-compiler-auto-tuning-reinforcement-
            # learning-008's "SFT-Qwen-1.5B" over "SFT-Qwen-3B")
            stacked = False
            if abs(sa["cx"] - sb["cx"]) <= _STACKED_PT and (
                    abs(ta["bbox"][0] - tb["bbox"][0]) <= _STACKED_PT or
                    abs(ta["center"][0] - tb["center"][0]) <= _STACKED_PT or
                    abs(ta["bbox"][2] - tb["bbox"][2]) <= _STACKED_PT):
                lo, hi = min(sa["cy"], sb["cy"]), max(sa["cy"], sb["cy"])
                between = acc[bisect.bisect_left(col_y, hi)] - acc[bisect.bisect_right(col_y, lo)]
                stacked = hi - lo < _STACKED_ROWS_EMS * max(ta["size"], 1.0) * (weight[a] + between)
            side = abs(sa["cy"] - sb["cy"]) <= 1.0 and abs(ta["center"][1] - tb["center"][1]) <= 1.0
            if stacked or side:
                grouped.update((a, b))
    if grouped:
        same_spot = {i for i in ids if any(
            j in grouped and entries[j][1] is entries[i][1] for j in ids)}
        # (a bar-legend patch is a key alone too: patch_swatches found it
        # by its own rules - Energy-Efficient_GPU_AllocFreqMan-008's lone
        # "V-FORGE" patch beside a line sample)
        keys = {i: v for i, v in keys.items() if i in grouped or i in same_spot or symbols[i].get("patch") or
                _framed_alone(symbols, i, entries[i][1], page=page)}
    return keys


_FRAME_BEFORE = 3  # a legend's frame: drawn among the 3 paths before its key (va_Pietri_Antoine-217: just before)


def _framed_alone(symbols: list[Symbol], i: int, t: Text, *, page: Page) -> bool:
    """Whether key i and its label stand in a box of their own: a closed
    path drawn just before the key (within 3 paths) whose box holds them
    and no other marker - a legend of one entry (va_Pietri_Antoine-217's
    third plot: matplotlib's framed "dO : forge - p-cliques" alone in its
    top right corner, dropped as unaligned beside the stacked legend of the
    figure below)."""
    if page.drawn is None:
        return False
    s = symbols[i]
    paths = page.drawn.paths
    by_idx = page.index.get("paths by idx", paths, lambda: {q.idx: q for q in paths})
    for k in range(s["idx"] - _FRAME_BEFORE, s["idx"]):
        q = by_idx.get(k)
        if q is None or len(q.subpaths) != 1 or not q.subpaths[0].closed:
            continue
        b = subpath_bbox(q.subpaths[0])
        tb = t["bbox"]
        if b[0] <= s["cx"] - s["size"] / 2 and s["cx"] + s["size"] / 2 <= b[2] and b[1] <= s["cy"] <= b[3] and \
                b[0] <= tb[0] and tb[2] <= b[2] and b[1] <= tb[1] and tb[3] <= b[3] and \
                not any(j != i and b[0] <= u["cx"] <= b[2] and b[1] <= u["cy"] <= b[3] for j, u in enumerate(symbols)):
            return True
    return False


_STACK_LEFT_EMS = 0.5   # lines of a label beside an upright patch: flush left within half a size
_STACK_STEP_EMS = 1.6   # each within 1.6 sizes of the next


_CENTRED_GAP_EMS = 12   # a centred label: up to 12 font sizes after its key


def _centred_labels(symbols: list[Symbol], entries: dict[int, tuple[str, Text]], rights: dict[int, float],
                    labels: SortedIndex[Text], reach: float, *, page: Page) -> None:
    """Labels centred in a legend's column (pgfplots centres them: Bach-
    PhD-132's "ratio=OAG/SG", 24 pt past its sample, under four longer
    names): a key with no label within reach takes the text level with
    it (within 0.6 of a font size) that starts after it (within 12 font
    sizes of its right end, its sample's when it has one) and is centred
    (within 1.5 pt) on the label of a key found in its column (keys
    within 1.5 pt across), in the same graph as it.  Adds to `entries`."""
    if not entries:
        return
    taken = {id(e[1]) for e in entries.values()}
    for i, right in rights.items():
        if i in entries:
            continue
        s = symbols[i]
        col = [entries[j][1] for j in entries if abs(symbols[j]["cx"] - s["cx"]) <= _STACKED_PT]
        if not col:
            continue
        for t in labels.between(s["cy"] - reach, s["cy"] + reach):
            size = t["size"] or 1.0
            gap = t["bbox"][0] - right
            if id(t) in taken or not _LABEL_AFTER_EMS * size < gap <= _CENTRED_GAP_EMS * size or \
                    abs(t["center"][1] - s["cy"]) > LABEL_LEVEL_EMS * size or \
                    not any(abs(t["center"][0] - c["center"][0]) <= _STACKED_PT for c in col):
                continue
            if any(r[0] < s["cx"] < r[2] and r[1] < s["cy"] < r[3] and
                   not (r[0] <= t["center"][0] <= r[2] and r[1] <= t["center"][1] <= r[3])
                   for r in page.graph_facts.graph_rects):
                continue
            entries[i] = (text_of(t).strip(), t)
            taken.add(id(t))
            break


def _label_lines(s: Symbol, t: Text, label: str, labels: SortedIndex[Text]) -> str:
    """A key's label with its other lines: those beside an upright patch
    (_stacked_label), or the line above or below a label of two lines
    centred on its key (_two_line_label)."""
    if s.get("patch") and s.get("h", 0.0) > s.get("w", 0.0):
        return _stacked_label(s, t, label, labels)
    return _two_line_label(s, t, label, labels)


_TWO_LINES_OFF_EMS = 0.25  # a label of two lines: each line off its key's level by over 0.25 of a size
_TWO_LINES_MID_EMS = 0.25  # and their middle level with it within 0.25 (s10664-022-10192-9-033)


def _two_line_label(s: Symbol, t: Text, label: str, labels: SortedIndex[Text]) -> str:
    """The label set on two lines, flush left, centred on the key's level
    (s10664-022-10192-9-033: "LR" over "(ours)" beside each box-plot key,
    the key between the lines): the line found joined with the other, of
    its size, within 1.6 sizes of it, read top down.  A label level with
    its key is one line; so is the label of a line's vertex (2610.30307v1-
    003's vertices beside a note of two lines, "Actual: 986" over "in Sep
    2026", each named by the line nearest it)."""
    size = t["size"] or 1.0
    ty = t["center"][1]
    if s["shape"] == "line" or abs(ty - s["cy"]) <= _TWO_LINES_OFF_EMS * size:
        return label
    best = None
    for o in labels.between(ty - _STACK_STEP_EMS * size, ty + _STACK_STEP_EMS * size):
        if o is t or abs(o["bbox"][0] - t["bbox"][0]) > _STACK_LEFT_EMS * size or \
                abs((o["size"] or 1.0) - size) > 0.1 * size or o.get("rotated"):
            continue
        oy = o["center"][1]
        if (oy - s["cy"]) * (ty - s["cy"]) >= 0 or abs((oy + ty) / 2 - s["cy"]) > _TWO_LINES_MID_EMS * size:
            continue                    # (not on the key's other side, or not centred on it)
        if best is None or abs(oy - ty) < abs(best["center"][1] - ty):
            best = o
    if best is None:
        return label
    other = text_of(best).strip()
    return f"{other} {label}" if best["center"][1] > ty else f"{label} {other}"


def _stacked_label(s: Symbol, t: Text, label: str, labels: SortedIndex[Text]) -> str:
    """The label of an upright legend patch set on two lines or more
    beside it (2411.16433v1-050: "Main Verb +" over "All Nouns" beside a
    patch 10.5 pt tall): lines flush left with the one found, of its size,
    within the patch's height and each near the next, read top down."""
    size = t["size"] or 1.0
    lo, hi = s["cy"] - s["h"] / 2, s["cy"] + s["h"] / 2
    lines = [o for o in labels.between(lo - size, hi + size)
             if abs(o["bbox"][0] - t["bbox"][0]) <= _STACK_LEFT_EMS * size and
             abs((o["size"] or 1.0) - size) <= 0.1 * size and lo <= o["center"][1] <= hi]
    lines.sort(key=lambda o: -o["center"][1])
    k = next((j for j, o in enumerate(lines) if o is t), None)
    if k is None or len(lines) < 2:
        return label
    a = b = k
    while a > 0 and lines[a - 1]["center"][1] - lines[a]["center"][1] <= _STACK_STEP_EMS * size:
        a -= 1
    while b + 1 < len(lines) and lines[b]["center"][1] - lines[b + 1]["center"][1] <= _STACK_STEP_EMS * size:
        b += 1
    if a == b:
        return label
    return " ".join(label if o is t else text_of(o).strip() for o in lines[a:b + 1])


_NUMBERED_RUN = 3  # a numbered legend: runs of 3 or more
_NUMBERED_MARKS = 2  # (of markers other than swatches, each of its own look: 2 or more)
_COLUMN_EMS = 1.5  # its labels in one column within 1.5 font sizes


def numbered_legend(symbols: list[Symbol], texts: list[Text]) -> dict[int, str]:
    """Colour swatches labelled 1, 2, 3, ... stacked in a column: a legend
    whose series names are numbers (find_legend ignores numeric labels).
    Returns {symbol index: label}."""
    cands = []
    # (the numbers, by height: each key looks only at those level with it)
    digits = SortedIndex([t for t in texts if t["value"] is not None and not t["rotated"] and
                          t["value"] == int(t["value"]) and text_of(t).strip().isdigit()],
                         key=lambda t: t["center"][1])
    reach = LABEL_LEVEL_EMS * max((t["size"] or 1.0 for t in digits.items), default=1.0)
    for i, s in enumerate(symbols):
        swatch = s["shape"] in ("square", "rectangle") and s["filled"]
        # (or markers of other shapes, in looks of their own - checked by
        # the run below: pdf-stress bundle of 2026-12-16, seed 11,
        # e1d8a896c31c's dots keyed 3, 2, 1)
        if not swatch and (s["shape"] in ("square", "rectangle", "bar", "stem", "tick", "tile", "line", *BAND_SHAPES)
                           or not s.get("rgb")):
            continue
        right = s["cx"] + s["size"] / 2
        best = None
        for t in digits.between(s["cy"] - reach, s["cy"] + reach):
            size = t["size"] or 1.0
            gap = t["bbox"][0] - right
            if -_LABEL_BEFORE_EMS * size <= gap <= _LABEL_AFTER_EMS * size and abs(t["center"][1] - s["cy"]) <= LABEL_LEVEL_EMS * size and \
                    (swatch or s["size"] <= max(_NUMERIC_MAX_PT, _NUMERIC_KEY_EMS * size)) and \
                    (best is None or gap < best[0]):
                best = (gap, t)
        if best:
            cands.append((i, best[1]))
    keys = {}
    used = set()
    for i, t in cands:
        if i in used:
            continue
        swatch_i = symbols[i]["shape"] in ("square", "rectangle")
        # (swatches and other markers in columns of their own: plus-symbols-
        # log-axes's '+' markers beside numbers broke its run of swatches)
        col = [(j, u) for j, u in cands
               if abs(symbols[j]["cx"] - symbols[i]["cx"]) <= 1.0 and
               (symbols[j]["shape"] in ("square", "rectangle")) == swatch_i and
               abs(u["bbox"][0] - t["bbox"][0]) <= _COLUMN_EMS * (t["size"] or 1.0)]
        col.sort(key=lambda ju: -symbols[ju[0]]["cy"])          # top down
        # runs of consecutive numbers (one legend per panel), counting up
        # or down the column (matplotlib lists the last series first)
        runs = []
        for step in (1, -1):
            run: list[tuple[int, Text]] = []
            for j, u in col:
                if run and int(cast(float, u["value"])) != int(cast(float, run[-1][1]["value"])) + step:
                    runs.append(run)
                    run = []
                run.append((j, u))
            runs.append(run)
        for run in runs:
            looks = {(symbols[j]["shape"], symbols[j].get("filled"), symbols[j].get("rgb")) for j, _ in run}
            swatches = all(symbols[j]["shape"] in ("square", "rectangle") for j, _ in run)
            # (markers other than swatches: each in a look of its own, two
            # or more, inside a legend's frame - points of one series
            # labelled 1, 2, 3 are no legend, nor plus-symbols-log-axes's
            # coloured '+' markers beside their numbers, nor TSE19-006's
            # outlier glyphs)
            if (len(run) >= _NUMBERED_RUN and swatches) or \
                    (not swatches and len(run) >= _NUMBERED_MARKS and len(looks) == len(run) and
                     all(symbols[j].get("frame") for j, _ in run)):
                for j, u in run:
                    keys.setdefault(j, text_of(u).strip())
        used.update(j for j, _ in col)
    return keys


def clean_label(label: str) -> str:
    """A legend name: one unknown character between numbers ("85\ufffd90",
    a dash in a font that cannot be read) is a range dash; a bracket left
    open or closed alone at its start or end, apart from its words, is
    dropped (phd-thesis-048's "Application (" and "Language )", of the
    legend "Application (Language)" with a key before each word)."""
    if not label:
        return label
    label = re.sub(r"(?<=\d)\ufffd(?=\d)", "\u2013", label)
    if label.count("(") != label.count(")"):
        label = re.sub(r"\s+\($|^\)\s+|\s+\)$", "", label) or label
    return label


_NUMERIC_LEVEL_EMS = 0.4   # a numeric key's label level within 0.4 of a font size
_NUMERIC_MAX_PT = 8        # numeric legend keys are at most 8 pt
_NUMERIC_KEY_EMS = 1.2     # or as big as 1.2 of their label's size (e1d8a896c31c, pdf-stress: 16 pt dots, labels 16 pt)
_NUMERIC_BIG = 4           # (never over 4 times 8 pt)
_NUMERIC_GAP_EMS = 2.0     # the label within 2 font sizes (matplotlib: a marker in the middle of a slot 2 sizes wide, its name 0.8 after it - up to 1.8 from its edge: pdf-stress seed 9, 0d8dd9ef2fd5)
_NUMERIC_ROW_EMS = 3       # keys of a column within 3 font sizes
_NUMERIC_MIN = 3           # 3 keys or more
_SERIES_MARKS = 3          # (2 framed, or each with 3 more markers of its look)
_SMALL_COUNT = 100         # (and not whole numbers under 100)
_NUMERIC_EVEN = 0.15       # evenly spaced within 15%
_NUMERIC_COLS_LEVEL = 0.3  # columns' rows level within 0.3 of a step
_NUMERIC_COLS_REACH = 12   # columns within 12 steps
_HEADING_BELOW = 0.5       # a heading from half a step below the top
_HEADING_ABOVE = 1.6       # to 1.6 steps above


def numeric_legend(symbols: list[Symbol], texts: list[Text], known: dict[int, str] | None = None,
                   hlines: Sequence[Line] = ()) -> tuple[dict[int, str], set[str]]:
    """Legend keys named by numbers (10.5445IR1000121285-038: V_DS 0.01,
    0.1, 0.2 | 0.4, 0.6, 0.8, 1 in two columns): three or more markers, each
    with a number just to its right on its line (within 1.5 of the number's
    size), standing in columns (one x each, two or more keys, evenly
    spaced), the columns' rows level with each other, all in different
    colours and with different numbers.  Returns ({symbol index: number as
    printed}, {texts of the heading just above the keys}).  Keys already
    found (`known`, named by words: "2.4.3") stand in the columns too
    (ESEUR-213's Python versions 2.0 ... 3.6.0, some read as numbers, some
    not: the numbers alone left gaps in the column) and keep their names."""
    # (the gap to a number is measured from the end of the line sample a
    # marker sits on, `hlines`, as find_legend's: matplotlib's legend "3",
    # "2", "1", each marker in the middle of its line sample, 12.4 pt short
    # of its number at 8 pt - pdf-stress seed 8, dbf8840a727e)
    known = known or {}
    found = {}
    # (the numbers sorted by height, so a marker looks only at those level
    # with it - every marker against every text cost seconds on big pages;
    # each one's candidates are taken in the texts' order, as before)
    nums = SortedIndex([(k, t) for k, t in enumerate(texts) if is_number(t) and not t["rotated"]],
                       key=lambda kt: kt[1]["center"][1])
    reach = _NUMERIC_LEVEL_EMS * max((t["size"] or 1.0 for _, t in nums.items), default=1.0)
    # (the line samples by rounded level, each under its neighbours' too:
    # a marker looks only at those level with it - ThomasBockPhD-073's
    # tens of thousands of markers, each with a sample of its own)
    by_level: dict[int, list[Line]] = {}
    for ln in set(hlines):
        for k in (round(ln.pos) - 1, round(ln.pos), round(ln.pos) + 1):
            by_level.setdefault(k, []).append(ln)
    for i, s in enumerate(symbols):
        if s["shape"] in ("bar", "stem", "tick", "tile", "line", *BAND_SHAPES) or \
                s["size"] > _NUMERIC_MAX_PT * _NUMERIC_BIG or not s.get("rgb"):
            continue
        right = s["cx"] + s["size"] / 2
        near = sorted(nums.between(s["cy"] - reach, s["cy"] + reach), key=lambda kt: kt[0])
        if not near:
            continue
        for ln in by_level.get(round(s["cy"]), []):
            if ln.lo <= s["cx"] <= ln.hi and abs(ln.pos - s["cy"]) <= s["size"] / 2:
                right = max(right, ln.hi)
        best = None
        for _k, t in near:
            ts = t["size"] or 1.0
            gap = t["bbox"][0] - right
            # (a key as big as its label may be bigger than 8 pt: pdf-stress
            # bundle of 2026-12-16, seed 11, e1d8a896c31c's 16 pt dots
            # beside numbers 16 pt high, the plot drawn twice the size)
            if 0 <= gap <= _NUMERIC_GAP_EMS * ts and abs(t["center"][1] - s["cy"]) <= _NUMERIC_LEVEL_EMS * ts and \
                    s["size"] <= max(_NUMERIC_MAX_PT, _NUMERIC_KEY_EMS * ts) and (best is None or gap < best[0]):
                best = (gap, t)
        if best:
            found[i] = best[1]
    cols = {}
    named = {i for i in known if i not in found and symbols[i]["shape"] not in ("bar", "stem", "tick", "tile", "line", *BAND_SHAPES)
             and symbols[i]["size"] <= _NUMERIC_MAX_PT}
    for i in list(found) + sorted(named):
        cols.setdefault(round(symbols[i]["cx"] * 2) / 2, []).append(i)
    if not found:
        return {}, set()
    # (a column runs on only while its keys are close: the legends of
    # panels one above the other share their x)
    runs = []
    for x, ids in cols.items():
        ids = sorted(ids, key=lambda i: symbols[i]["cy"])
        cur = [ids[0]]
        for i in ids[1:]:
            lab = found.get(i) or found.get(cur[-1])
            if lab is None or symbols[i]["cy"] - symbols[cur[-1]]["cy"] > _NUMERIC_ROW_EMS * (lab["size"] or 1.0):
                runs.append((x, cur))
                cur = [i]
            else:
                cur.append(i)
        runs.append((x, cur))
    good = []
    for x, ids in runs:
        if len(ids) < 2:
            continue
        ys = sorted(symbols[i]["cy"] for i in ids)
        gaps = [b - a for a, b in zip(ys, ys[1:])]
        g = median(gaps)
        if g <= 0 or any(abs(d - g) > _NUMERIC_EVEN * g for d in gaps):
            continue
        good.append((x, g, ys, ids))
    keys, heads = {}, set()
    used = set()
    for x, g, ys, ids in good:
        if id(ids) in used:
            continue
        block = [(x, g, ys, ids)]
        for x2, g2, ys2, ids2 in good:
            short, long_ = (ys, ys2) if len(ys) <= len(ys2) else (ys2, ys)
            level = all(any(abs(a - b) <= _NUMERIC_COLS_LEVEL * g for b in long_) for a in short)
            if x2 != x and id(ids2) not in used and abs(g2 - g) <= _NUMERIC_EVEN * g and level and \
                    abs(x2 - x) <= _NUMERIC_COLS_REACH * g:
                block.append((x2, g2, ys2, ids2))
        allm = [i for _, _, _, b in block for i in b]
        members = [i for i in allm if i in found]
        colours = {symbols[i]["rgb"] for i in allm}
        values = {text_of(found[i]).strip() for i in members}
        # (two keys suffice inside a legend's frame, or when each stands
        # for a series - three or more other markers of its shape and
        # colour: mpl-dumbbell's "2000" and "2020" over the plot)
        def stands_for(i: int) -> bool:
            look = (symbols[i]["shape"], symbols[i]["rgb"])
            return sum(1 for j, o in enumerate(symbols) if j != i and (o["shape"], o["rgb"]) == look) >= _SERIES_MARKS
        # (not small whole numbers: numbered legends have their own reader,
        # and plus-symbols-log-axes's "1" ... "8" beside its markers stay so)
        counts = all(float(found[i]["value"] or 0) == int(float(found[i]["value"] or 0)) and
                     abs(float(found[i]["value"] or 0)) < _SMALL_COUNT for i in members)
        framed = len(members) >= 2 and not counts and \
            all(symbols[i].get("frame") or stands_for(i) for i in members)
        if (len(members) < _NUMERIC_MIN and not framed) or len(colours) != len(allm) or len(values) != len(members):
            continue
        for _, _, _, b in block:
            used.add(id(b))
        for i in members:
            keys[i] = text_of(found[i]).strip()
        # the heading: a text just above the top row, over the block
        top = max(symbols[i]["cy"] for i in members)
        x0 = min(symbols[i]["cx"] for i in members) - g
        x1 = max(found[i]["bbox"][2] for i in members) + g
        # (any other text over the keys' block: it may stand level with the
        # top key of a longer column - panel (f)'s "V_DS" beside "0.4")
        bottom = min(symbols[i]["cy"] for i in members)
        labels = {id(found[i]) for i in members}
        names = {known[i] for i in allm if i in known}
        head = sorted((t for t in texts
                       if text_of(t).strip() and not t["rotated"] and id(t) not in labels
                       and text_of(t).strip() not in names
                       and bottom - _HEADING_BELOW * g <= t["center"][1] <= top + _HEADING_ABOVE * g
                       and x0 <= t["center"][0] <= x1 and not is_number(t)), key=lambda t: t["bbox"][0])
        for t in head:
            heads.add(text_of(t).strip())
        if head:
            # (as one label reads it: "V" and subscript "DS" -> "VDS")
            heads.add("".join(text_of(t).strip() for t in head))
            heads.add(" ".join(text_of(t).strip() for t in head))
    return keys, heads


def clipped_out(s: Symbol) -> bool:
    """Whether a symbol lies wholly outside the clipping box it was drawn
    with (so is not seen)."""
    c = s.get("clip")
    if not c:
        return False
    r = s.get("size", 0) / 2
    return (s["cx"] + r < c[0] or s["cx"] - r > c[2] or
            s["cy"] + r < c[1] or s["cy"] - r > c[3])
