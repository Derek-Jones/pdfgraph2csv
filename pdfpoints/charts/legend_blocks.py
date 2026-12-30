"""Legends found as a whole, top down: a sequence of symbols, no two alike,
a short text near each, every text at the same place beside its symbol (the
user's definition, 2026-12-28).  Used twice: when lines are read, for the
lines a legend names and nothing else has written (charts.expected_lines),
and when series are named, beside the keys found one by one
(naming.legend.blocks).

A symbol is a marker, a patch, a line sample, or a line with a marker on
its middle or the same one twice, at its ends (0609184v2-002)."""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from typing import TYPE_CHECKING, NamedTuple

from ..geometry import (
    encloses,
    height,
    inside_rect,
    median,
    mid_x,
    mid_y,
    overlap_area,
    union_box,
    vertices,
    width,
)
from ..marks.symbols import symbol_signature
from ..model import (
    BAND_SHAPES,
    RGB,
    Box,
    GraphOut,
    Path,
    RectPart,
    Symbol,
    Text,
)
from ..model.basic import resolve_named_tuple
from ..parse import parse_number
from ..parts import parts_of
from ..spatial import PointGrid, SortedIndex
from .boxes import BOX_SHAPES
from .line_legend import with_rest
from .samples import legend_samples

if TYPE_CHECKING:
    from ..page import Page

PLACE_PT = 0.9        # one place beside the symbol within 0.9 pt (Dev_productivity_commercial_software-005, whole points: 0.8)
_PLACE_EMS = 0.18      # and 0.18 of the text's size (under 5 pt: stress-wk-split-text-turned, 1 pt)
_RISE_EMS = 0.35       # and one height over it within 0.35 of the text's size
REACH_EMS = 3.3       # a text within 3.3 of its size of its symbol (tsai2013-002: 3.1)
_OVERLAP_EMS = 0.25    # or over its side by a quarter
LEVEL_EMS = 0.8       # level with it within 0.8 (WRL-98-9-012: half a line)
_STEP_EMS = (0.7, 3.2)  # the entries of a column 0.7 to 3.2 sizes apart (1.0 to 2.2)
_EDGE_EMS = 2.0        # a symbol 2 sizes from a plot's top or foot may be of a legend over it (boxer-1: 1.2)
_LINES_EMS = 1.4       # the two lines of a name 1.4 sizes apart or less (s10664-022-10192-9-033: 1.05)
_NAME_MAX = 60         # a short text: 60 characters or fewer
_KEY_MAX_PT = 40.0     # a marker or patch 40 pt across or less (418878main_FSWC_Final_Report-031: 28)
_PATCH_MIN_PT = 1.2    # a patch 1.2 pt or more either way (2507.19457v2-030: 1.4)
_PIECE_GAP_PT = 5.0    # the dashes of one sample 5 pt apart or less
_SAMPLE_MIN_PT = 4.0   # a line sample 4 pt long or more (6: Maj-Petr_PhD-084)
_SAMPLE_MAX_PT = 70.0  # and 70 pt or less
ON_PT = 0.6           # a marker on its line within 0.6 pt (0.0)
_CROWD = 60            # a text with more marks level with it is among the data
_PATCH_SAME = 0.08     # the patches of one legend: of one size within 8%
_LINE_SAME = 0.35      # its samples of one length within 35% (the program's rounding: 8.5 and 10)
_LIGHT = 0.9           # a key's background: every channel 0.9 or more
_WHITE = 0.97         # white: every channel 0.97 or more
SAME_RGB = 0.01           # one colour: each channel within 0.01
_HOLE_EMS = 1.6        # a name goes on past a hole of 1.6 sizes (2610.25798v1-013: 1.43)
_SIZE_SAME = 0.05     # one size of text within 5% (2607.13438v1-021, drawn as outlines: 9.4 and 9.6 pt)
_COLUMN_GAP_EMS = 6.0  # the columns of one legend within 6 sizes (2610.13708v1-016: 4.4)
_ROW_GAP_EMS = 1.5     # its rows within 1.5 (2610.13809v1-010: 0.5)
_IN_LINE = 0.75       # three names in four in line (ITRS_2011ExecSum-031: 5 of 6)
_NUMBERED_MIN = 3      # numbers name three entries or more
_ROW_WIDER = 2.0       # (and twice the gaps before: interaction-structure-constrains-emergence-conventions-004, 56 pt after 19)
_EVEN = 0.1            # at steps even within a tenth
_ALIKE_MIN = 3         # symbols all alike: three or more (stress-gnuplot-point-by-key: 3)
ENTRIES_MIN = 2       # two entries or more
ENTRIES_SHOWN = 0.5           # a graph shows half of a legend's entries or more, two at least (2309.04414v1-003: 2 of 2)
_FRAME_ROOM_EMS = 5.0  # a legend's own frame: at most 5 sizes higher than its entries
PATCHED = frozenset(BOX_SHAPES) | frozenset(BAND_SHAPES) | {"bar", "area"}
NO_KEYS = PATCHED | {"stem", "tick", "tile", "errorbar", "line"}


class Stroke(NamedTuple):
    """How a line is drawn: its colour, its dashes (empty: solid; one 0:
    each dash a piece of its own), and whether the sample is a filled piece,
    which may be a flat patch as well."""
    rgb: RGB | None
    dash: tuple[float, ...]
    filled: bool = False

    def like(self, o: Stroke) -> bool:
        return alike(self.rgb, o.rgb) and self.dash == o.dash


class Key(NamedTuple):
    """One symbol of a legend: its box, the markers it holds (one, or the
    same twice), its patch, and its line."""
    box: Box
    marks: tuple[Symbol, ...]
    patch: Symbol | None
    line: Stroke | None

    def bare(self) -> bool:
        """Is it a line alone, no marker or patch with it?"""
        return not self.marks and self.patch is None

    def look(self) -> tuple[object, ...]:
        """What tells it from the others."""
        s = self.patch or (self.marks[0] if self.marks else None)
        return (self.line, None if s is None else (symbol_signature(s), s.rgb, s.outline_rgb, s.hatched), bool(self.patch))


resolve_named_tuple(Stroke, globals())
resolve_named_tuple(Key, globals())


class Entry(NamedTuple):
    """One entry of a legend: its symbol, its text, and its whole name (the
    words and scripts that follow the text on its line: 2610.25798v1-013's
    "DL-ADMM, βr = 0.7, L = 16", three texts)."""
    key: Key
    text: Text
    name: str


resolve_named_tuple(Entry, globals())
Block = list[Entry]     # the entries of one legend, in order


def alike(a: RGB | None, b: RGB | None) -> bool:
    return a is b or a is not None and b is not None and all(abs(p - q) <= SAME_RGB for p, q in zip(a, b))


def pattern(dash: Sequence[float] | None) -> tuple[float, ...]:
    """The dashes of a pattern (dash, gap, dash ...) to compare by; empty for
    a solid line.  (Dashes of no length are round dots: Generalized_Linear_
    Models_in_R-book-245's "m = 10".)"""
    return tuple(round(d, 1) for d in dash[0::2]) if dash and any(d > 0 for d in dash) else ()


def _line_keys(paths: list[Path], marks: PointGrid[Symbol], names: Sequence[Text]) -> list[Key]:
    """The line samples with a name near, their dashes joined, each with the
    marker on it."""
    level = SortedIndex(names, key=lambda t: mid_y(t.bbox))
    most = max([t.size for t in names], default=0.0)
    reach = (REACH_EMS + LEVEL_EMS) * most
    rows: list[tuple[Box, Stroke]] = []
    for sm in sorted(legend_samples(paths), key=lambda m: (round(mid_y(m.outline), 1), str(m.rgb), m.outline[0])):
        b = sm.outline
        if rows:
            last, how = rows[-1]
            if how.rgb == sm.rgb and abs(mid_y(last) - mid_y(b)) <= PLACE_PT / 4 and -1 <= b[0] - last[2] <= _PIECE_GAP_PT and \
                    b[2] - last[0] <= _SAMPLE_MAX_PT:
                rows[-1] = (union_box([last, b]), how._replace(dash=(0.0,)))
                continue
        rows.append((b, Stroke(sm.rgb, tuple(round(d, 1) for d in sm.dash), sm.kind in ("dash", "band"))))
    out: list[Key] = []
    for b, how in rows:
        if width(b) < _SAMPLE_MIN_PT or not any(t.bbox[0] - reach <= b[2] and b[0] <= t.bbox[2] + reach
                                                for t in level.between(mid_y(b) - LEVEL_EMS * most, mid_y(b) + LEVEL_EMS * most)):
            continue
        on = {(round(s.cx, 1), symbol_signature(s)): s for s in marks.near(mid_x(b), mid_y(b), math.ceil(width(b) / _KEY_MAX_PT) + 1)
              if abs(s.cy - mid_y(b)) <= ON_PT and b[0] - s.size <= s.cx <= b[2] + s.size}
        held = sorted(on.values(), key=lambda s: s.cx)
        # (one on its very middle is its own, whatever point of the data is level with it: stress-octave-legend-wide)
        if len(held) > 1 and len(mid := [s for s in held if abs(s.cx - mid_x(b)) <= ON_PT]) == 1:
            held = mid
        # (one on its middle, or the same one twice about it)
        if len(held) > 2 or held and (symbol_signature(held[0]) != symbol_signature(held[-1]) or
                                      abs((held[0].cx + held[-1].cx) / 2 - mid_x(b)) > max(1.0, _LINE_SAME * width(b) / 2)):
            held = []
        out.append(Key(union_box([b] + [_box(s) for s in held]), tuple(held), None, how))
    return out


def _box(s: Symbol) -> Box:
    return s.cx - s.wide / 2, s.cy - s.tall / 2, s.cx + s.wide / 2, s.cy + s.tall / 2


def _keys(symbols: list[Symbol], paths: list[Path], rects: list[RectPart], names: Sequence[Text]) -> list[Key]:
    """Every symbol of the page that a legend might hold (a patch no other
    rule kept as well: gg-legend-inside-corner)."""
    drawn = [s for s in symbols if s.shape not in NO_KEYS and s.size <= _KEY_MAX_PT]
    grid: PointGrid[Symbol] = PointGrid(_KEY_MAX_PT)
    for s in drawn:
        grid.add(s, s.cx, s.cy)
    # (a low bar of the data is no sample: BayesianModelsCog_ReverseEngMind-114)
    data = {s.idx for s in symbols if s.shape in PATCHED}
    lines = _line_keys([p for p in paths if p.idx not in data], grid, names)
    held = {id(s) for k in lines for s in k.marks}
    have = {s.idx for s in symbols}
    # (an empty box, too: 2609.02753v3-015's histograms drawn as outlines)
    drawn += [Symbol(shape="square", cx=r.cx, cy=r.cy, size=min(r.w, r.h), w=r.w, h=r.h, filled=r.filled,
                     rgb=r.fill if r.filled else r.path.stroke_rgb, idx=r.path.idx, clip=r.path.clip, patch=True)
              for r in rects if (r.filled or r.stroked) and _PATCH_MIN_PT <= min(r.w, r.h) and max(r.w, r.h) <= _KEY_MAX_PT and r.path.idx not in have]
    def ground(s: Symbol) -> bool:
        """Is s the white ground of the sample drawn on its middle (ggplot2's
        key background: interaction-structure-constrains-emergence-
        conventions-004's "6 thin", the brown disc)?"""
        return s.shape == "square" and s.filled and s.outline_rgb is None and s.rgb is not None and min(s.rgb) >= _WHITE and \
            any(o.shape not in ("square", "rectangle") and o.idx > s.idx and max(abs(o.cx - s.cx), abs(o.cy - s.cy)) <= PLACE_PT and o.size < s.size
                for o in grid.near(s.cx, s.cy))
    drawn = [s for s in drawn if not ground(s)]
    return lines + [Key(_box(s), () if s.shape in ("square", "rectangle") else (s,), s if s.shape in ("square", "rectangle") else None, None)
                    for s in drawn if id(s) not in held]


def _pairs(keys: list[Key], names: Iterable[Text]) -> list[tuple[Key, Text, bool]]:
    """Each short text with every symbol near it, at its left or right:
    (symbol, text, the text after the symbol)."""
    level = SortedIndex(keys, key=lambda k: mid_y(k.box))
    out: list[tuple[Key, Text, bool]] = []
    for t in names:
        z, y, x0, x1 = t.size, mid_y(t.bbox), t.bbox[0], t.bbox[2]
        near = [(k, after) for k in level.between(y - LEVEL_EMS * z, y + LEVEL_EMS * z)
                for after, gap in ((True, x0 - k.box[2]), (False, k.box[0] - x1)) if -_OVERLAP_EMS * z <= gap <= REACH_EMS * z]
        if len(near) <= _CROWD:
            out += [(k, t, after) for k, after in near]
    return out


def _second_lines(pairs: list[tuple[Key, Text, bool]]) -> dict[int, Text]:
    """The second lines of names on two lines, by the first: one symbol
    midway between two texts that begin, or end, in line
    (s10664-022-10192-9-033: "CART" over "(ours)")."""
    of: dict[tuple[int, bool], list[Text]] = {}
    own: set[int] = set()
    for k, t, after in pairs:
        of.setdefault((id(k), after), []).append(t)
        if abs(mid_y(k.box) - mid_y(t.bbox)) <= near(t):
            own.add(id(t))
    at = {id(k): mid_y(k.box) for k, _t, _a in pairs}
    out: dict[int, Text] = {}
    for (k_id, after), ts in of.items():
        side = 0 if after else 2
        for t in ts:
            for u in ts:
                if id(t) not in own and id(u) not in own and abs(t.size - u.size) <= _SIZE_SAME * t.size and abs(t.bbox[side] - u.bbox[side]) <= near(t) and \
                        _STEP_EMS[0] * t.size <= mid_y(t.bbox) - mid_y(u.bbox) <= _LINES_EMS * t.size and abs((mid_y(t.bbox) + mid_y(u.bbox)) / 2 - at[k_id]) <= near(t):
                    out[id(t)] = u
    return out


def _across(k: Key) -> float:
    """Where a symbol is across a column: its markers' middle, whatever
    was read of its line (tsai2013-002: 22 and 27 pt)."""
    return mid_x(union_box([_box(m) for m in k.marks]) if k.marks else k.box)


def near(t: Text) -> float:
    """How far off one place may be beside a name of t's size."""
    return min(PLACE_PT, _PLACE_EMS * t.size)


def _runs(pairs: list[tuple[Key, Text, bool]], whole: Callable[[Text], str], places_of: Callable[[Key, Text], set[int]],
          level: Callable[[Text], float]) -> list[tuple[bool, Block]]:
    """The columns and rows of pairs with one relative position, in one
    plot or in none (2308.04748-008: the panels' legends are level), and
    whether their texts are after the symbols."""
    places: dict[tuple[object, ...], dict[int, list[tuple[Key, Text]]]] = {}

    def put(place: tuple[object, ...], k: Key, t: Text) -> None:
        places.setdefault(place, {}).setdefault(id(t), []).append((k, t))

    def kind(k: Key) -> str:
        return "line" if k.line is not None else "patch" if k.patch is not None else "mark"

    def light(k: Key) -> bool:
        s = k.patch or (k.marks[0] if k.marks else None)
        return k.line is None and s is not None and s.rgb is not None and min(s.rgb) >= _LIGHT

    def size(k: Key) -> float:
        return round(height(k.box), 1)

    def chosen(found: dict[int, list[tuple[Key, Text]]]) -> list[tuple[Key, Text]]:
        """One symbol for each name: of the kind most of the names have
        (plus-symbols-log-axes: crosses of the data over a legend's boxes),
        and of the size (stress-tiny-panels-unread-keys: larger ones);
        not a key's background; the one more level with the name."""
        many = Counter(w for es in found.values() for w in {kind(k) for k, _t in es})
        sizes = Counter(w for es in found.values() for w in {size(k) for k, _t in es})
        # (and of the kind that tells them apart: ICSE24_Extrapolation-007's
        # boxes, the medians across them all black)
        kinds = {w: len({k.look() for es in found.values() for k, _t in es if kind(k) == w and not light(k)}) for w in many}

        def rank(e: tuple[Key, Text]) -> tuple[bool, int, int, bool, bool, int, float]:
            k, t = e
            return light(k), -many[kind(k)], -kinds[kind(k)], k.line is None, k.patch is not None, -sizes[size(k)], round(abs(mid_y(k.box) - mid_y(t.bbox)), 1)
        # (and one name for each symbol, the nearer: Rescaling_reliability_
        # bounds_new_opprof-002's "λ", then "=0.1")
        best: dict[int, tuple[Key, Text]] = {}
        for k, t in (min(es, key=rank) for es in found.values()):
            other = best.get(id(k))
            if other is None or abs(mid_x(t.bbox) - mid_x(k.box)) - width(t.bbox) / 2 < abs(mid_x(other[1].bbox) - mid_x(k.box)) - width(other[1].bbox) / 2:
                best[id(k)] = k, t
        return list(best.values())
    for k, t, after in pairs:
        rise = math.floor((mid_y(k.box) - level(t)) / (_RISE_EMS * t.size))
        gap = t.bbox[0] - k.box[2] if after else k.box[0] - t.bbox[2]
        size_of = math.floor(math.log(t.size) / math.log1p(_SIZE_SAME))
        for plot, z in ((p, size_of + e) for p in places_of(k, t) for e in (0, 1)):
            for d in (0, 1):
                for e in (0, 1):
                    put(("column", after, plot, z, math.floor(_across(k) / near(t)) + d, rise + e), k, t)
                put(("row", after, plot, z, math.floor(gap / near(t)) + d, round(mid_y(k.box) / near(t))), k, t)
    out: list[tuple[bool, Block]] = []
    for place, found in places.items():
        if len(found) < ENTRIES_MIN:
            continue
        run: Block = []
        column = place[0] == "column"
        rows = sorted(chosen(found), key=lambda e: -mid_y(e[0].box) if column else e[0].box[0])
        # (a column of symbols all alike says which are keys, in a frame of
        # its own - find_blocks: stress-gnuplot-point-by-key's black dots)
        if column and len(rows) >= _ALIKE_MIN and len({k.look() for k, _t in rows}) == 1 and len({t.text for _k, t in rows}) == len(rows) and all(
                _STEP_EMS[0] * t.size <= mid_y(k.box) - mid_y(q.box) <= _STEP_EMS[1] * t.size for (k, t), (q, _u) in zip(rows, rows[1:])):
            out.append((bool(place[1]), [Entry(k, t, whole(t)) for k, t in rows]))
        for n, (k, t) in enumerate(rows):
            # (a symbol or a name seen before starts the next legend, and a wide step a column's or a row's: a legend
            # under each column of panels, interaction-structure-constrains-emergence-conventions-004)
            name = whole(t)
            if run and (any(k.look() == q.look() or name == nm for q, _u, nm in run) or column and not
                        _STEP_EMS[0] * t.size <= mid_y(run[-1][0].box) - mid_y(k.box) <= _STEP_EMS[1] * t.size or not column and _parted(run, [Entry(*q, whole(q[1])) for q in rows[n:n + 2]])):
                out.append((bool(place[1]), run))
                run = []
            run.append(Entry(k, t, name))
        out.append((bool(place[1]), run))
    return [(a, r) for a, r in out if len(r) >= ENTRIES_MIN and (_in_line([t for _k, t, _n in r]) or abs(mid_y(r[0][0].box) - mid_y(r[-1][0].box)) <= near(r[0].text))]


def _parted(run: Block, more: Sequence[Entry]) -> bool:
    """Is the next entry of a row (`more`: it and those after it) too far
    from the ones before for one legend: further than its columns stand, and
    twice the widest gap between those, or after a lone one the gap to come?"""
    # (a name of several texts goes on past its first: "6 full" "feedback")
    ends = [(min(q.box[0], u.bbox[0]), max(q.box[2], u.bbox[0] + width(u.bbox) * len(nm) / max(len(u.text.strip()), 1))) for q, u, nm in [*run, *more[:2]]]
    gaps = [b[0] - a[1] for a, b in zip(ends, ends[1:])]
    n = len(run)
    return n >= 1 and len(more) >= ENTRIES_MIN and gaps[n - 1] > max(_COLUMN_GAP_EMS * more[0].text.size, _ROW_WIDER * max(gaps[:n - 1] or gaps[n:]))


def _numbered(run: Block) -> bool:
    """Are the names of a legend, some or all numbers, three or more at even
    steps, one colour or shape for each (10.5445IR1000121285-038's V_DS), rising
    or falling (not 2510.06844v1-039's values in the cells of a map)?"""
    values = [v for e in run if (v := parse_number(e.name)) is not None]
    if values != sorted(values) and values != sorted(values, reverse=True):
        return False
    at = [mid_y(e.key.box) if abs(mid_y(run[0].key.box) - mid_y(run[-1].key.box)) > PLACE_PT else mid_x(e.key.box) for e in run]
    steps = [abs(b - a) for a, b in zip(at, at[1:])]
    return len(run) >= _NUMBERED_MIN and max(steps) - min(steps) <= _EVEN * max(steps)


def _in_line(texts: Sequence[Text]) -> bool:
    """Do the texts begin, end or have their middles in one line?"""
    # (one in four may be out: ITRS_2011ExecSum-031's "2005 ITRS (18%)", 1.4 pt)
    return any(len([x for x in v if abs(x - median(v)) <= near(texts[0])]) >= _IN_LINE * len(v) for v in ([t.bbox[0] for t in texts], [t.bbox[2] for t in texts], [mid_x(t.bbox) for t in texts]))


def _of_one_make(run: Block) -> bool:
    """Are its patches of one size and its lines of one length?"""
    def even(v: list[float], within: float) -> bool:
        return not v or max(v) <= (1 + within) * min(v) + PLACE_PT / 2
    patches = [k.box for k, _t, _n in run if k.patch is not None]
    return even([width(b) for b in patches], _PATCH_SAME) and even([height(b) for b in patches], _PATCH_SAME) and \
        even([width(k.box) for k, _t, _n in run if k.line is not None], _LINE_SAME)


def _in_words(run: Block, by_height: SortedIndex[Text]) -> bool:
    """Do words stand just before the symbols of a column as well: symbols
    set in lines of prose (WorkFragDevInteractiondata-015's circles)?"""
    return abs(mid_y(run[0][0].box) - mid_y(run[-1][0].box)) > PLACE_PT and sum(any(
        u is not t and 0 <= k.box[0] - u.bbox[2] <= t.size for u in by_height.between(mid_y(t.bbox) - t.size / 2, mid_y(t.bbox) + t.size / 2))
        for k, t, _n in run if k.box[0] < t.bbox[0]) > len(run) / 2     # whole numbers


def framed(run: Block, frames: Sequence[Box]) -> bool:
    """Has the legend a frame of its own?"""
    b = union_box([k.box for k, _t, _n in run] + [t.bbox for _k, t, _n in run])
    room = _FRAME_ROOM_EMS * run[0][1].size
    return any(encloses(f, b, 1.0) and height(f) <= height(b) + room and width(f) <= width(b) + 2 * room for f in frames)


def find_blocks(symbols: list[Symbol], texts: list[Text], paths: list[Path], graphs: list[GraphOut],
                rects: list[RectPart], frames: Sequence[Box]) -> list[Block]:
    """The page's legends, the longest first, no text in two of them."""
    taken = {id(t) for g in graphs for a in (g["x"], g["y"], g.get("x2"), g.get("y2")) if a is not None for _at, t in a["labels"]}
    names = [t for t in texts if not t.rotated and id(t) not in taken and 0 < len(t.text.strip()) <= _NAME_MAX and t.size > 0]
    def outside(k: Key, t: Text) -> bool:
        """Is k in a plot and all of t out of it: a point of the data
        (WorkFragDevInteractiondata-015)?  Not where t is in the plot
        round it (tsai2013-002: samples over an inset's corner)."""
        held = [g["rect"] for g in graphs if inside_rect(g["rect"], mid_x(k.box), mid_y(k.box))]
        return bool(held) and all(overlap_area(r, t.bbox) <= 0 for r in held)
    pairs = [(k, t, after) for k, t, after in _pairs(_keys(symbols, paths, rects, names), names) if not outside(k, t)]
    second = _second_lines(pairs)
    lower = {id(u) for u in second.values()} - second.keys()
    pairs = [(k, t, after) for k, t, after in pairs if id(t) not in lower]
    level = SortedIndex([t for t in texts if not t.rotated], key=lambda t: mid_y(t.bbox))
    whole_of: dict[int, str] = {}

    def name_from(t: Text, hole: float) -> str:
        return " ".join(with_rest(v, level.between(mid_y(v.bbox) - v.size, mid_y(v.bbox) + v.size), hole) for v in (t, second.get(id(t))) if v is not None)

    def whole(t: Text) -> str:
        if id(t) not in whole_of:
            # (one name for several entries goes on past a letter that has
            # no text: 2610.25798v1-013's "DL-ADMM,", then a β)
            name = name_from(t, 0.0)
            again = any(u is not t and u.text == t.text and abs(u.bbox[0] - t.bbox[0]) <= PLACE_PT and abs(u.p0[1] - t.p0[1]) <= _STEP_EMS[1] * t.size and
                        name_from(u, 0.0) == name for u in names)
            whole_of[id(t)] = name_from(t, _HOLE_EMS) if again else name
        return whole_of[id(t)]

    # (panels edge to edge are one plot: 3650212.3652114-010's legend lies over two)
    plot = list(range(len(graphs)))
    for i, g in enumerate(graphs):
        for j in range(i):
            a, b = g["rect"], graphs[j]["rect"]
            if abs(a[0] - b[0]) <= PLACE_PT and abs(a[2] - b[2]) <= PLACE_PT and min(abs(a[1] - b[3]), abs(b[1] - a[3])) <= PLACE_PT:
                plot = [plot[j] if q == plot[i] else q for q in plot]

    def plot_of(k: Key) -> int:
        return next((plot[i] for i, g in enumerate(graphs) if inside_rect(g["rect"], mid_x(k.box), mid_y(k.box))), -1)
    def places_of(k: Key, t: Text) -> set[int]:
        """The plot a symbol is in, and none as well near its edge
        (boxer-1's legend, half over the top)."""
        i = plot_of(k)
        return {i, -1} if i >= 0 and min(abs(mid_y(k.box) - g["rect"][e]) for g, q in zip(graphs, plot) if q == i for e in (1, 3)) <= _EDGE_EMS * t.size else {i}

    def middle(t: Text) -> float:
        return (mid_y(t.bbox) + mid_y(second[id(t)].bbox)) / 2 if id(t) in second else mid_y(t.bbox)
    by_height = SortedIndex(texts, key=lambda t: mid_y(t.bbox))
    runs = [(a, r) for a, r in _runs(pairs, whole, places_of, middle) if len({plot_of(e.key) for e in r} - {-1}) <= 1 and _of_one_make(r) and not _in_words(r, by_height) and
            ((all(any(c.isalpha() for c in nm) for _k, _t, nm in r) or _numbered(r)) and r[0].key.look() != r[-1].key.look() or framed(r, frames))]

    def unsteady(r: Block) -> float:
        return round(median([abs(mid_y(k.box) - mid_y(t.bbox)) for k, t, _n in r]), 1)
    out: list[tuple[bool, Block]] = []
    used: set[int] = set()
    # (the text after the symbol where either will do: 2505.02346v1-006's
    # "Legend:", before the first symbol)
    for after, r in sorted(runs, key=lambda q: (-len(q[1]), not q[0], unsteady(q[1]))):
        # (nor a symbol: 10.5445IR1000121285-038, a column of keys between two of names)
        mine = {id(q) for k, t, _n in r for q in (t, *k.marks, k.patch) if q is not None}
        if not used & mine:
            out.append((after, r))
            used |= mine
    return _whole_grids(out, [(a, Entry(k, t, whole(t))) for k, t, a in pairs if id(t) not in used], plot_of)


def _whole_grids(found: list[tuple[bool, Block]], lone: list[tuple[bool, Entry]], plot_of: Callable[[Key], int]) -> list[Block]:
    """Legends of several rows and columns put together, and the entries
    left over where a legend's layout has a place for one (2610.13809v1-010:
    two names in a row, one under the first): a row or a column in line with
    the legend and next to it, its texts as far from their symbols, with no
    symbol or name of the legend's own."""
    def fits(after: bool, r: Block, q: Block) -> bool:
        z = r[0].text.size
        if abs(q[0].text.size - z) > _SIZE_SAME * z or plot_of(q[0].key) != plot_of(r[0].key):
            return False

        def gap(e: Entry) -> float:
            return e.text.bbox[0] - e.key.box[2] if after else e.key.box[0] - e.text.bbox[2]

        def middle(e: Entry) -> float:
            return abs((e.text.bbox[0] if after else e.text.bbox[2]) - _across(e.key))
        # (or their middles as far: 2610.12616v1-045's markers in the middle of a line's place)
        if min(abs(gap(q[0]) - gap(r[0])), abs(middle(q[0]) - middle(r[0]))) > near(r[0].text) or any(e.key.look() == f.key.look() or e.name == f.name for e in r for f in q):
            return False
        a, b = (union_box([u for e in x for u in (e.key.box, e.text.bbox)]) for x in (r, q))
        rows = any(abs(mid_y(e.text.bbox) - mid_y(f.text.bbox)) <= near(r[0].text) for e in r for f in q)
        columns = any(abs(e.key.box[0] - f.key.box[0]) <= near(r[0].text) for e in r for f in q)
        return rows and max(a[0] - b[2], b[0] - a[2]) <= _COLUMN_GAP_EMS * z or \
            columns and max(a[1] - b[3], b[1] - a[3]) <= _ROW_GAP_EMS * z
    out = list(found)
    # (the entries left over by their row and by their column: 2610.03095v1-019's
    # 3800 printed cells, each tried against 157 runs of them, took three minutes)
    by_row = SortedIndex(enumerate(lone), key=lambda q: mid_y(q[1][1].text.bbox))
    by_column = SortedIndex(enumerate(lone), key=lambda q: q[1][1].key.box[0])
    gone: set[int] = set()      # places in `lone`

    def beside(after: bool, r: Block) -> Entry | None:
        """The first entry left over that fits legend r."""
        z = near(r[0].text)
        at: dict[int, Entry] = {}
        for e in r:
            y, x = mid_y(e.text.bbox), e.key.box[0]
            at.update((k, q) for k, (a, q) in [*by_row.between(y - z, y + z), *by_column.between(x - z, x + z)] if a == after and k not in gone)
        return next((at[k] for k in sorted(at) if fits(after, r, [at[k]])), None)
    # (what did not fit does not until one of the two has grown: each legend
    # has a number, a new one when it grows; `tried` holds the last number
    # there was when it was tried against all, and the entries left over)
    marks = list(range(len(out)))
    tried: dict[int, int] = {}
    latest = len(out)
    grown = True
    while grown:
        grown = False
        for i, (after, r) in enumerate(out):
            since = tried.get(marks[i], -1)
            j = next((j for j, (a, q) in enumerate(out) if marks[j] > since and i != j and a == after and fits(after, r, q)), None)
            if j is not None:
                out[i] = (after, r + out[j][1])
                marks[i] = latest
                del out[j], marks[j]
            elif since < 0 and (more := beside(after, r)) is not None:
                out[i] = (after, [*r, more])
                marks[i] = latest
                gone |= {k for k, (_a, q) in enumerate(lone) if q.text is more.text or q.key is more.key}
            else:
                tried[marks[i]] = latest - 1
                continue
            latest += 1
            grown = True
            break
    # (names in a list with commas: 2505.02346v1-006's "CPython,", "PyPy,")
    return [sorted([e._replace(name=e.name.rstrip(",")) for e in r] if len([e for e in r if e.name.endswith(",")]) >= len(r) - 1 else r, key=lambda e: (-round(mid_y(e.key.box) / PLACE_PT), e.key.box[0])) for _a, r in out]


def page_blocks(symbols: list[Symbol], texts: list[Text], paths: list[Path], graphs: list[GraphOut], *, page: Page) -> list[Block]:
    """The page's legends as wholes (find_blocks)."""
    parts = parts_of(page)
    return find_blocks(symbols, texts, paths, graphs, parts.rects, [f.box for f in parts.frames])


def hollow(s: Symbol) -> bool:
    """Is a bar or patch white, or an outline alone?"""
    return not s.filled or s.rgb is not None and min(s.rgb) >= _WHITE


def shows(k: Key, s: Symbol, joined: Callable[[Symbol], list[Stroke]]) -> bool:
    """Is mark s of the series key k stands for?"""
    if k.patch is not None:
        # (or it is a square marker: 0609184v2-002)
        # (an outlined patch is a white bar's: Memory_systems_cacheDRAMdisk-051)
        if s.shape == "bar" and hollow(s) != hollow(k.patch):
            return False
        return (alike(s.rgb, k.patch.rgb) or s.shape == "bar" and hollow(s) and not (s.filled and k.patch.filled)) and (s.hatched == k.patch.hatched if s.shape == "bar" else
                                              s.shape in PATCHED or symbol_signature(s) == symbol_signature(k.patch))
    if k.marks:
        return symbol_signature(s) == symbol_signature(k.marks[0]) and alike(s.rgb, k.marks[0].rgb) and \
            (k.line is None or not (drawn := joined(s)) or any(k.line.like(d) for d in drawn))
    if k.line is None:
        return False
    # (a flat patch is a sample as well: 2507.19457v2-030's 5 x 1.4 pt)
    # (a marker on another's line is not that line's: grid-line-axes)
    return alike(s.rgb, k.line.rgb) and (k.line.filled if s.shape in PATCHED else any(k.line.like(d) for d in joined(s)))


def joining(paths: list[Path]) -> Callable[[Symbol], list[Stroke]]:
    """How the lines with a corner at a mark are drawn."""
    corners: PointGrid[tuple[float, float, Stroke]] = PointGrid(1.0)
    for p in paths:
        if p.stroke and not p.fill:
            how = Stroke(p.stroke_rgb, pattern(p.dash))
            for sp in p.subpaths:
                if not sp.closed and not sp.segs.has_curves():
                    for x, y in vertices(sp):
                        corners.add((x, y, how), x, y)

    def joined(s: Symbol) -> list[Stroke]:
        return [how for x, y, how in corners.near(s.cx, s.cy) if math.hypot(x - s.cx, y - s.cy) <= ON_PT]
    return joined
