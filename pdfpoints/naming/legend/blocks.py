"""The legends found as a whole (charts.legend_blocks) put together with the
keys found one by one (`keys`, `page`), which say what each symbol is; the
block says which of them make a legend: `settle` (a data point beside a
key's name is no key) and `name_from_blocks` (series no key named)."""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Callable
from typing import NamedTuple

from ...charts.boxes import BOX_SHAPES
from ...charts.legend_blocks import (
    ENTRIES_MIN,
    ENTRIES_SHOWN,
    NO_KEYS,
    ON_PT,
    PATCHED,
    PLACE_PT,
    REACH_EMS,
    SAME_RGB,
    Block,
    Stroke,
    alike,
    hollow,
    joining,
    pattern,
    shows,
)
from ...colours import is_coloured
from ...geometry import (
    inside_rect,
    mid_x,
    mid_y,
)
from ...marks.symbols import symbol_signature
from ...model import BAND_SHAPES, RGB, GraphOut, Legend, Path, Symbol
from ...model.basic import resolve_named_tuple
from .homes import LegendHomes, by_colour, legend_box
from .keys import clean_label

_COVERED = 0.8         # and they are four in five of its unnamed marks or more (1.0)


def settle(symbols: list[Symbol], legend: dict[int, str], blocks: list[Block]) -> set[int]:
    """Put the keys found one by one, {place in symbols: name}, right by
    the legends they stand in, where half of a legend's entries or more are
    keys named alike: a mark beside an entry's text that is not its symbol
    is a point of the data (pdf-stress seed 21's 52a2d44c64c8), the
    symbol itself is the key.  Returns the places of the second marks of
    symbols that hold one twice: one key, written once."""
    at = {id(s): i for i, s in enumerate(symbols)}
    second: set[int] = set()
    for r in blocks:
        # (a square may be found as a patch; an entry that is a line alone has no mark to settle: 1707.08356v2-018)
        own = [([at[id(s)] for s in k.marks if id(s) in at] or
                [i for i in legend if k.patch is not None and inside_rect(k.box, symbols[i].cx, symbols[i].cy)][:1],
                clean_label(nm), k.box, t) for k, t, nm in r if k.marks or k.patch is not None]
        if len(own) < ENTRIES_MIN or not all(ids for ids, *_ in own) or sum(any((had := legend.get(i)) and had in name for i in ids) for ids, name, _b, _t in own) < len(own) / 2:     # whole numbers
            continue
        # (the other marks beside each name, not the key's own background, dpqv-022, nor a drawn box's ends: Seongmin-PhD-044)
        others = [[i for i, nm in legend.items() if nm and nm in name and i not in ids and symbols[i].shape not in NO_KEYS and
                   not symbols[i].shape.startswith("box-") and not inside_rect(b, symbols[i].cx, symbols[i].cy, ON_PT) and
                   abs(symbols[i].cy - mid_y(t.bbox)) <= t.size and
                   t.bbox[0] - REACH_EMS * t.size <= symbols[i].cx <= t.bbox[2] + REACH_EMS * t.size] for ids, name, b, t in own]
        # (as many beside every one, in the same places: the symbol drawn two or
        # three times - 1707.08356v2-018's figure S7 (b))
        beside = [sorted(symbols[i].cx - symbols[ids[0]].cx for i in more) for more, (ids, *_) in zip(others, own)]
        again = all(len(b) == len(beside[0]) and all(abs(u - v) <= PLACE_PT for u, v in zip(b, beside[0])) for b in beside)
        for more, (ids, name, _b, _t) in zip(others, own):
            if again:
                second.update(more)
            else:
                for i in more:
                    del legend[i]
            # (the whole name where the key has a part of it, one line of two:
            # s10664-022-10192-9-033's "LR" over "(ours)", 2411.16433v1-050)
            had = legend.get(ids[0]) or ""
            legend.update(dict.fromkeys(ids, name if had in name else had))
            second.update(ids[1:])
    return second


def _look_again(r: Block, blocks: list[Block]) -> bool:
    """Does r's column go on, at its own step, with a look of r under another
    name?  Then the look does not say which series it is (2407.03385v3 page
    2: ten colours for 22 processors)."""
    ys = [mid_y(k.box) for k, _t, _n in r]
    step = (ys[0] - ys[-1]) / (len(r) - 1)
    for q in blocks:
        if q is r or step <= PLACE_PT or abs(mid_x(q[0][0].box) - mid_x(r[0][0].box)) > PLACE_PT:
            continue
        gaps = (ys[-1] - mid_y(q[0][0].box), mid_y(q[-1][0].box) - ys[0])
        if any(abs(g - step) <= PLACE_PT for g in gaps) and any(
                k.look() == u.look() and nm != vm for k, _t, nm in r for u, _v, vm in q):
            return True
    return False


class _Look(NamedTuple):
    """How the marks of one series are drawn: one of them, the stroke of a
    line, and all of them."""
    one: Symbol
    stroke: Stroke | None
    marks: list[Symbol]


resolve_named_tuple(_Look, globals())
_NEAR_RGB = 0.13     # a series drawn a little unlike its key: channels within 0.13 (2204.07073-010's reds: 0.128)
_WHITE = 0.97        # white: every channel 0.97 or more
_NEXT_RGB = 0.08     # and 0.08 off or more (0.18)
_NEAR_ALONE = 3.0    # the next entry's colour three times as far or more (6)


def _off(a: RGB | None, b: RGB | None) -> float:
    return math.inf if a is None or b is None else max(abs(p - q) for p, q in zip(a, b))


def _alone(offs: list[tuple[float, str]], within: float) -> bool:
    """Is the first of the entries' colours near enough, the next far off?"""
    return bool(offs) and offs[0][0] <= within and (len(offs) == 1 or offs[1][0] > max(_NEAR_ALONE * offs[0][0], _NEXT_RGB))


def _within(s: Symbol) -> float:
    """How far off its key's colour a series may be: greys, a scale of
    their own, not at all (stress-tiny-panels-unread-keys: 0.06 apart)."""
    return SAME_RGB if s.rgb is None or max(s.rgb) - min(s.rgb) <= SAME_RGB else _NEAR_RGB


def _inked(s: Symbol) -> RGB | None:
    """The colour that tells a mark's series: its fill, or its outline
    round white or nothing (ESEUR-213's patches are edged in black,
    2610.13708v1-010's circles white inside)."""
    return s.rgb if s.filled and s.rgb is not None and min(s.rgb) < _WHITE else s.outline_rgb or s.rgb


def _entry_of(look: _Look, r: Block, joined: Callable[[Symbol], list[Stroke]], pictured: Callable[[Symbol], bool]) -> str | None:
    """The one entry of legend r that a series is drawn like.  `pictured`:
    is a key the picture of other plots' marks, not of this one's?"""
    s = look.one
    if s.shape == "line" or s.shape in BAND_SHAPES or s.shape == "area":
        drawn = [(k, nm) for k, _t, nm in r if k.line is not None or k.patch is not None]
        if look.stroke is not None and (own := [nm for k, nm in drawn if k.line is not None and k.line.like(look.stroke)]):
            return own[0] if len(own) == 1 else None
        # (its colour alone where only one entry has it, or one near it and
        # no other: 2607.13438v1-005)
        offs = sorted((_off(k.line.rgb if k.line is not None else _inked(k.patch) if k.patch is not None else None, s.rgb), nm) for k, nm in drawn)
        if _alone(offs, _within(s)):
            return offs[0][1]
        # (the line fitted to a series, and the band round it, in the very
        # colour of its marker key alone: 2505.12925v1-009's "easy" and "hard";
        # black says nothing, song2025rigorous-002)
        if s.rgb is not None and is_coloured(s.rgb) and \
                len(own := [nm for k, _t, nm in r if _off(_inked(k.marks[0]) if k.marks else k.line.rgb if k.line is not None else _inked(k.patch) if k.patch is not None else None, s.rgb) <= SAME_RGB]) == 1:
            return own[0]
        # (legend samples in a colour no line has name the dashes alone:
        # 2607.13438v1-007's black ones over blue and red lines)
        if look.stroke is not None and all(k.line is not None and k.bare() for k, *_ in r) and len({k.line.rgb for k, *_ in r if k.line}) == 1:
            # (dashes of another length are the one dashed entry's all the same)
            dash = look.stroke.dash
            own = [nm for k, nm in drawn if k.line is not None and k.line.dash == dash] or \
                [nm for k, nm in drawn if k.line is not None and bool(k.line.dash) == bool(dash)]
            return own[0] if len(own) == 1 else None
        return None
    own = [nm for k, _t, nm in r if shows(k, s, joined) and (k.patch is not None or not k.marks or _off(_inked(k.marks[0]), _inked(s)) <= _NEAR_RGB)]
    if not own and s.shape == "bar" and len(r) == len({k.patch.hatched for k, *_ in r if k.patch is not None}):
        # (told apart by fill alone, one hatched, one plain: 2512.09742v1-059's
        # grey keys, its bars of four hues)
        own = [nm for k, _t, nm in r if k.patch is not None and k.patch.hatched == s.hatched]
    if not own and (s.shape in BOX_SHAPES and all(k.patch is None for k, *_ in r) or s.shape == "bar" and all(k.marks for k, *_ in r)):
        # (boxes keyed by lines or markers of their colours: 2610.13809v1-010's Figure 10; bars by
        # discs and rings alone: 1-s2.0-S2001037021003627-main page 4, not diss_finalfinal-101's fitted line)
        own = [nm for k, _t, nm in r if _off(k.line.rgb if k.line is not None else _inked(k.marks[0]) if k.marks else None, s.rgb) <= SAME_RGB]
    if not own and s.shape not in PATCHED:
        # (a marker a little off its key's colour, 1209.1411v2-013, or drawn as
        # another than its key where colours alone tell the entries apart:
        # 2020.01.30.927558.full-029's circles, the keys squares)
        inks = [(m, nm) for k, _t, nm in r if (m := k.marks[0] if k.marks else k.patch) is not None]
        # (horowitz2014-004's open circles, AMD's by their shape, are nearly Intel's blue)
        for some in ([(m, nm) for m, nm in inks if (m.shape, m.filled, hollow(m)) == (s.shape, s.filled, hollow(s))],
                     [(m, nm) for m, nm in inks if m.shape == s.shape and hollow(m) != hollow(s)], inks):
            offs = sorted((_off(_inked(m), _inked(s)), nm) for m, nm in some)
            same = [(m, nm) for m, nm in some if _off(_inked(m), _inked(s)) <= SAME_RGB]
            if len(same) > 1 and len(edged := [nm for m, nm in same if alike(m.outline_rgb, s.outline_rgb)]) == 1:
                return edged[0]
            if _alone(offs, SAME_RGB if some is inks else _within(s)):
                # (its colour alone last, and only from a key that stands for
                # a colour, and is no picture of another plot's marks)
                key = next(m for m, nm in some if nm == offs[0][1])
                return offs[0][1] if some is not inks or by_colour(key, [m for m, _n in inks]) and not pictured(key) else None
    if len(own) > 1:
        # (a marker on another's line: its own symbol's name, 2610.12616v1-045's blue squares)
        own = [nm for k, _t, nm in r if nm in own and (k.marks or k.patch is not None)]
    if len(own) > 1:
        # (told apart by the ring round them: 1-s2.0-S2001037021003627-main
        # page 4's "Optical" and "Magneto-Optical")
        own = [nm for k, _t, nm in r if nm in own and k.marks and alike(k.marks[0].outline_rgb, s.outline_rgb) and
               (s.shape != "bar" or hollow(k.marks[0]) == hollow(s))]
    return own[0] if len(own) == 1 else None


_BY_LINE_MAX = 2000    # marks told apart by their lines where there are 2000 or fewer (120875-008: 6)
_IN_ANOTHER = 3        # LegendHomes.reach: the legend stands in a panel of the graph's size
_NEARER = 2.0          # a legend surer than another: twice as near (2610.13809v1-010: 9 times)


def name_from_blocks(symbols: list[Symbol], legend: Legend, graphs: list[GraphOut], blocks: list[Block], paths: list[Path],
                     graph_of: Callable[[Symbol], GraphOut], name_of: Callable[[Symbol, GraphOut], str],
                     homes: LegendHomes, serving: dict[int, list[str]]) -> list[tuple[Symbol, str]]:
    """The second look: each series of a graph takes the name of the one
    entry it is drawn like, of the legend that serves the graph - one in it,
    else the nearest in no graph, else one in a panel of its size.  A legend
    serves a graph that shows half of its entries or more, two at least; if
    none of them had its name yet, they are four in five or more of the
    unnamed marks as well.  Another name goes where the legend is surer:
    another entry's, or another legend's (2610.13708v1-010, 2610.13809v1-010).
    Sets series_name; returns the new keys with their names.
    `serving` is given each graph's legend, the names of its entries."""
    clear = [r for r in blocks if not _look_again(r, blocks)]
    if not clear:
        return []
    by_line = any(k.line is not None and k.bare() for r in clear for k, *_ in r) and len(symbols) <= _BY_LINE_MAX
    joined = joining(paths)
    in_blocks = {id(s) for r in blocks for k, *_ in r for s in (*k.marks, k.patch) if s is not None}
    drawn = {p.idx: Stroke(p.stroke_rgb, pattern(p.dash)) for p in paths if p.stroke}
    looks: dict[int, dict[tuple[object, ...], _Look]] = {}
    for s in symbols:
        if s in legend or id(s) in in_blocks or s.shape in ("tile", "errorbar", "rectangle", "tick"):
            continue
        stroke = drawn.get(s.idx) if s.shape == "line" else None
        look = ("box" if s.shape in BOX_SHAPES else s.shape, symbol_signature(s) if s.shape not in PATCHED | {"line"} else None, s.rgb, s.outline_rgb, s.hatched, s.filled, stroke,
                # (alike but for the line through them: 120875-008)
                frozenset(joined(s)) if by_line and s.shape not in PATCHED | {"line"} else None)
        looks.setdefault(id(graph_of(s)), {}).setdefault(look, _Look(s, stroke, [])).marks.append(s)
    at = {nm: r for r in blocks for _k, _t, nm in r}
    # (the graphs each kind of marker is drawn in)
    drawn_in: dict[tuple[str, bool, str], set[int]] = {}
    for no, series in looks.items():
        for q in series.values():
            drawn_in.setdefault(symbol_signature(q.one), set()).add(no)
    keys: list[tuple[Symbol, str]] = []
    keyed = [(s.cx, s.cy) for s in legend.symbols()]

    def new_keys(r: Block, shown: set[str]) -> list[tuple[Symbol, str]]:
        """The symbols of the entries shown (one with a key already is no
        second one: apiace-jwe-2024-033's boxes, filled and outlined)."""
        return [(s, clean_label(nm)) for k, _t, nm in r if nm in shown and not any(inside_rect(k.box, x, y) for x, y in keyed)
                for s in ([k.patch] if k.patch is not None else k.marks)]

    def misnamed(r: Block) -> list[tuple[Symbol, str, str]]:
        """The symbols that are keys of another name: with theirs, and that."""
        return [(s, name, o) for k, _t, nm in r for s in k.marks if s in legend and (o := legend[s]) and not (name := clean_label(nm)).startswith(o)]

    served: set[int] = set()         # the legends some graph has been served by
    alone: list[GraphOut] = []       # the graphs none has
    for turn, g in enumerate(more := [*graphs]):
        mine = list(looks.get(id(g), {}).values())
        had = [Counter(s.series_name or name_of(s, g) for s in q.marks) for q in mine]
        for r in sorted((r for r in clear if mine and homes.reach(r, g)[0] < 4), key=lambda r: homes.reach(r, g)):
            # (a legend in another plot is of that plot's marks: mpl-legend-of-next-panel)
            aside = homes.reach(r, g)[0] == _IN_ANOTHER

            def pictured(m: Symbol, aside: bool = aside, no: int = id(g)) -> bool:
                return aside and no not in drawn_in.get(symbol_signature(m), {no})
            found = [_entry_of(q, r, joined, pictured) for q in mine]
            shown = {nm for nm in found if nm}
            # (a band goes with its line: 2607.13438v1-007)
            bare = [(q, nm) for q, nm, h in zip(mine, found, had) if h[""] and q.one.shape not in BAND_SHAPES]
            agreed = any(nm and any(o.startswith(nm) for o in h) for nm, h in zip(found, had))
            # (a graph with one series of a legend that serves its like: 0609184v2-002's panels (e) and (f))
            one = turn >= len(graphs) and id(r) in served and all(nm for q, nm in zip(mine, found) if q.one.shape not in BAND_SHAPES)
            if not one and len(shown) < max(ENTRIES_MIN, ENTRIES_SHOWN * len(r)) or not agreed and \
                    sum(len(q.marks) for q, nm in bare if nm) < _COVERED * sum(len(q.marks) for q, _nm in bare):     # whole numbers
                continue
            before = [q.one.series_name or name_of(q.one, g) for q in mine]
            # (its own names are its own, whatever other legend has them: pdf-stress seed 20, 19e102a55037;
            # and marks like no entry, there two crossings of a grid, leave it as sure)
            at.update((nm, r) for _k, _t, nm in r)
            sure = homes.reach(r, g)[0] == 0 and len(shown) == len(r) == len([nm for nm in found if nm])
            for q, nm, h in zip(mine, found, had):
                # (another name goes, but not two for marks alike, told apart by
                # their order, madsk-mysql-on-itanium-020, nor another legend's
                # about as near: electronics-11-03827-016's Project P4)
                # (a number names only what has no name, plus-symbols-log-axes, or one that
                # others have, 2610.25798v1-013's "r";
                # never part of the name it has, one of two lines: ESEUR-382's
                # "Memory Controller"; any name where a legend in the graph has just its lines:
                # 2610.25546v1-003, named by the tick labels they begin at)
                if nm and all(nm not in o or o != nm and at.get(o) is r for o in h) and (h[""] or any(c.isalpha() for c in nm) or len([x for x in had if x.keys() & h.keys()]) > 1) and (sure or len(h) == 1 and all(not o or o not in at and o in nm or o in at and
                                              (at[o] is r or homes.reach(at[o], g) > (homes.reach(r, g)[0], _NEARER * homes.reach(r, g)[1])) for o in h)):
                    for s in q.marks:
                        s.series_name = clean_label(nm)
                elif nm and len(h) == 1 and (o := next(iter(h))) and nm in o:
                    for s in q.marks:       # (the name it has, kept from the keys to come)
                        s.series_name = o
            # (nor where the legend, of another plot, named nothing: 2505.02346v1-006)
            if g is homes.nearest(mid_x(b := legend_box(r)), mid_y(b)) or any(q.one.series_name and q.one.series_name != b for q, b in zip(mine, before)):
                keys += new_keys(r, shown)
            keys += [(s, nm) for s, nm, o in misnamed(r) if sure or at.get(o) is r]
            served.add(id(r))
            serving[g["no"]] = [clean_label(e.name) for e in r]
            break
        else:
            alone.append(g)
        if turn == len(graphs) - 1:
            more += alone
    # (a legend saying what one that serves a graph says is a graph's too,
    # its inset's, both lying over both: pdf-stress seed 20, 1639d245fb57)
    said = [{(e.key.look(), e.name) for e in r} for r in clear if id(r) in served]
    for r in clear:
        if id(r) not in served and {(e.key.look(), e.name) for e in r} in said:
            keys += new_keys(r, {e.name for e in r}) + [(s, nm) for s, nm, _o in misnamed(r)]
    return keys
