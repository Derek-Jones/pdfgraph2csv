"""Figures set sideways on an upright page (LaTeX's \\rotatebox round an
\\includegraphics): each read apart, in a frame turned upright, as a page
whose whole content is turned is (stages.setup.page_turn).  Read in the
page's frame, such a figure's panels made no lattice, its legend's
squares were points and its broken axis one half (the turned figures of
claude/pdf-combos-2026-12-11.md, drawn again 2026-12-22)."""

from __future__ import annotations

import collections
import math
from collections.abc import Sequence
from typing import NamedTuple

from ..geometry import (
    encloses,
    exact_sum,
    median,
    mid_x,
    mid_y,
    path_bbox,
    rects_gap,
    transform_box,
    union_box,
)
from ..graphs import graph_rotation
from ..model import QUARTERS, Axis, Box, GraphGeometry, Path, Point, Text, Turn, up_of
from ..model.basic import resolve_named_tuple
from ..page import Page
from ..parse import plain_number
from ..read.interpreter import Interpreter

_LEVEL_DEG = 2.0         # a turned figure's text within 2 degrees of its quarter turn (0)
_TURNED_TEXTS = 4        # four texts or more so (stress-turned-scatter: 13)
_TURNED_SHARE = 0.6      # 60% of the figure's characters (stress-turned-scatter: 0.84)
_TURNED_NUMBERS = 3      # three numbers among them or more (11)


class TurnedPart(NamedTuple):
    """A figure set sideways: its box on the page and its turn (degrees)."""
    box: Box
    turn: Turn


resolve_named_tuple(TurnedPart, globals())


def _way(t: Text) -> Turn | None:
    """The quarter turn a text reads at, None for a slanted one."""
    ux, uy = up_of(t)
    if not (ux or uy):
        return None
    a = math.degrees(math.atan2(-ux, uy))
    r = min(QUARTERS, key=lambda r: abs((a - r + 180) % 360 - 180))
    return r if abs((a - r + 180) % 360 - 180) <= _LEVEL_DEG else None


def _middle(t: Text) -> Point:
    """The middle of a text as shown (no box is made of it yet)."""
    return (t.p0[0] + t.p1[0]) / 2, (t.p0[1] + t.p1[1]) / 2


def turned_parts(it: Interpreter, graphs: Sequence[GraphGeometry]) -> list[TurnedPart]:
    """The figures of an upright page set sideways in which no graph was
    found as the page stands: the outermost forms
    drawn a quarter turn round (or upside down) most of whose text reads
    that way, with three numbers or more in them (R's y labels read up
    their axis, a quarter turn further)."""
    boxes: list[TurnedPart] = []
    for box, turn in it.turned_forms:
        if any(encloses(p.box, box) for p in boxes) or any(rects_gap(box, g["rect"]) == 0 for g in graphs):
            continue
        inside = [(t, _way(t)) for t in it.texts if t.text.strip() and _in(box, _middle(t))]
        chars: collections.Counter[int | None] = collections.Counter()
        for t, r in inside:
            chars[r] += len(t.text.strip())
        mine = [t for t, r in inside if r == turn]
        if len(mine) >= _TURNED_TEXTS and chars[turn] >= _TURNED_SHARE * exact_sum(chars.values()) and \
                sum(1 for t, _r in inside if plain_number(t.text.strip())) >= _TURNED_NUMBERS:
            boxes.append(TurnedPart(box, turn))
    return boxes


_NEAR_PT = 60.0          # graphs of one turned figure: apart by 60 pt or less (stress-turned-facets: 6)
_REACH_EMS = 3.0         # its texts within 3 font sizes of it or of each other (an axis's title: 1.6)
_PAD_PT = 2.0            # its box grown by 2 pt (markers on the plot's side)


class TurnedFigures(Exception):
    """Raised where a page's graphs show that some of its figures are set
    sideways: the page is read again in parts (pipeline.extract_page)."""

    def __init__(self, parts: list[TurnedPart]) -> None:
        super().__init__(f"{len(parts)} figures set sideways")
        self.parts = parts


def _labels_way(a: Axis) -> Turn | None:
    """The quarter turn an axis's labels, names too, all read at; None for
    unread or slanted ones."""
    # (outlined numbers of a few digits read upside down as well: "0" and
    # "1" of LogicProbPragSyllogistic_Reasoning-013)
    ways = {_way(tx) if isinstance(tx, Text) and not (tx.outlined and _way(tx) == 180) else None for _, tx in a.get("labels") or ()}
    return ways.pop() if len(ways) == 1 else None


def _graph_turn(g: GraphGeometry) -> Turn:
    """The turn a graph's tick labels show: both axes' read one turned way,
    or the page's x axis's a quarter turn further (R's y labels, along
    their axis); 0 for none."""
    ax, ay = _labels_way(g["x"]), _labels_way(g["y"])
    if not ax or not ay:
        return 0
    return ay if ax == ay or (ax - ay) % 360 == 90 else 0


def turned_figures(graphs: Sequence[GraphGeometry], texts: Sequence[Text], *, page: Page) -> list[TurnedPart]:
    """The figures set sideways among a page's graphs, their boxes grown to
    the turned texts round them.  Both axes' labels set on end are not
    enough, R's las = 3 sets them so on an upright chart: such a chart has
    level text of its own, or its upright scale's labels left of it; a
    figure turned 90 degrees has its x scale's right of it, or the title
    of its y axis upside down.  No axis's labels read down the page but a
    turned figure's.  Not a figure whose every graph is read turned as the
    page stands (graphs.graph_rotation), none on another's scale:
    ArianeWuerbach-Phd-219's nineteen."""
    out: list[TurnedPart] = []
    turn: Turn
    for turn in (90, -90, 180):
        boxes: list[tuple[Box, list[GraphGeometry]]] = []
        for g in (g for g in graphs if _graph_turn(g) == turn):
            near = [e for e in boxes if rects_gap(e[0], g["rect"]) <= _NEAR_PT]
            boxes = [e for e in boxes if e not in near] + [
                (union_box([g["rect"], *(b for b, _ in near)]), [g, *(h for _, hs in near for h in hs)])]
        for box, mine in boxes:
            around = [t for t in texts if t.text.strip() and (_way(t) or turn == -90)]
            grown = True
            while grown:
                reach = [t for t in around if rects_gap(box, t.bbox) <= _REACH_EMS * t.size]
                around = [t for t in around if all(t is not q for q in reach)]
                grown = bool(reach)
                box = union_box([box, *(t.bbox for t in reach)])
            box = (box[0] - _PAD_PT, box[1] - _PAD_PT, box[2] + _PAD_PT, box[3] + _PAD_PT)
            inside = [t for t in texts if t.text.strip() and _in(box, t.center)]
            level = [t for t in inside if _way(t) == 0]
            if turn == 90 and (level or not (any(_way(t) == 180 for t in inside) or all(_labels_right(g) for g in mine))):
                continue
            if turn == -90 and len(level) > len(mine):
                continue                    # (the title of each graph's y axis alone reads level)
            if any(graph_rotation(g, list(texts), [], page=page)[0] != turn or g["x"].get("shared") or g["y"].get("shared") for g in mine):
                out.append(TurnedPart(box, turn))
    return out


def _labels_right(g: GraphGeometry) -> bool:
    """Do the labels of the graph's upright axis stand right of its line?"""
    at = [tx.center[0] for _, tx in g["y"].get("labels") or ()]
    return bool(at) and median(at) > g["y"]["pos"]


def _in(b: Box, q: Point) -> bool:
    return b[0] <= q[0] <= b[2] and b[1] <= q[1] <= b[3]


def keep_part(it: Interpreter, box: Box, inside: bool) -> None:
    """Leave of a page's drawing what lies in the box (by its middle), or
    what lies outside it."""
    def kept(b: Box) -> bool:
        return _in(box, (mid_x(b), mid_y(b))) == inside
    def shown(p: Path) -> Box:
        # (a bar of a broken axis's upper half starts far below its clip)
        b, c = path_bbox(p), p.clip
        cut = b if c is None else (max(b[0], c[0]), max(b[1], c[1]), min(b[2], c[2]), min(b[3], c[3]))
        return cut if cut[0] <= cut[2] and cut[1] <= cut[3] else b
    it.paths[:] = [p for p in it.paths if kept(shown(p))]
    it.texts[:] = [t for t in it.texts if _in(box, _middle(t)) == inside]
    it.glyph_symbols[:] = [s for s in it.glyph_symbols if _in(box, (s.cx, s.cy)) == inside]
    it.image_marks[:] = [m for m in it.image_marks if kept(m["box"])]
    it.colour_strips[:] = [c for c in it.colour_strips if kept(transform_box(c["ctm"]))]
    it.pictures[:] = [p for p in it.pictures if kept(p["box"])]
    it.images[:] = [im for im in it.images if kept(im[0])]
