"""Error bars (option --errbars).

An error bar is a straight line through a marker's centre, along one of the
page axes, reaching beyond the marker; programs draw it as one segment from
the low to the high end (matplotlib), or as two halves that start at the
marker's centre (Excel), usually with a short cap across each end (the caps
are not needed).  Vertical bars give the y range of a point, horizontal ones
the x range (in a graph turned by 90 degrees the other way round).

For each marker the straight (nearly) axis-aligned segments of open stroked paths
(and strokes converted to thin filled rectangles) that lie on its centre
line are gathered; pieces that continue each other end to end are chained
(the two halves of a bar), but overlapping ones are not (they are the bars
of different points at the same x).  The chain that touches the marker is
its bar.  Chains that span nearly the whole plot (grid lines, axes, frame)
and pieces wholly outside the plot box (tick marks) are not bars; neither is
a chain that does not reach beyond the marker (the stroke of a '+').  When
several markers touch one chain, it belongs to the marker at which a piece
of it starts or ends (Excel's halves), else to the one nearest its middle.

A bar (symbol 'bar') is measured as a marker of 1 pt at the middle of its
end, its error bar along it only.

The vertices of lines without markers (symbol 'line') have no size to
measure a bar against, so their vertical bars must be capped: a short
horizontal stroke centred on each end (_vertex_bars).
"""

from __future__ import annotations

import array
import bisect
import math
from collections.abc import Iterator
from typing import TYPE_CHECKING, Callable, Optional, cast

from ..geometry import line_strokes, median, tolerance
from ..marks.dashes import written_dashes
from ..model import Box, ErrorBar, GraphOut, Path, Point, Shape, Symbol, is_nominal
from ..outlined_strokes import as_strokes
from ..spatial import BoxGrid

if TYPE_CHECKING:
    from ..page import Page

_BUCKET = 0.5                     # pt: bucket size of the segment index

# a marker's error bars: {"v": (low, high) | None, "h": (low, high) | None}
# in page coordinates, an end None where the bar does not pass the marker
BarEnds = tuple[Optional[float], Optional[float]]   # (Optional: runs on Python 3.9)
ErrorBars = dict[str, Optional[BarEnds]]


_ALIGNED_PT = 0.3    # a nearly axis-aligned stroke: off by 0.3 pt
_ALIGNED_FRAC = 0.1  # or a tenth of its length


def _nearly_aligned(a: Point, b: Point) -> tuple[str, float, float, float] | None:
    """('h' | 'v', lo, hi, pos) for a segment within 0.3 pt (or a tenth of its
    length) of horizontal or vertical, else None.  Excel rounds coordinates
    to a grid, so its bars lean slightly: (433.14, 303.6) - (433.38, 306.96)."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    if abs(dx) <= tolerance(_ALIGNED_PT, _ALIGNED_FRAC, abs(dy)) and abs(dy) > abs(dx):
        return "v", min(a[1], b[1]), max(a[1], b[1]), (a[0] + b[0]) / 2
    if abs(dy) <= tolerance(_ALIGNED_PT, _ALIGNED_FRAC, abs(dx)) and abs(dx) > abs(dy):
        return "h", min(a[0], b[0]), max(a[0], b[0]), (a[1] + b[1]) / 2
    return None


def _segments(p: Path) -> Iterator[tuple[str, float, float, float]]:
    """A stroked path's axis-aligned straight segments that may be error
    bars, one by one: ("h" | "v", lo, hi, pos) (pos = the y of a
    horizontal segment, the x of a vertical one)."""
    if not p.stroke:
        return
    for sp in p.subpaths:
        if sp.closed:
            continue                      # marker outlines, boxes
        a = sp.start
        for seg in sp.segs:
            b = seg[-1]
            if seg[0] == "l":
                aa = _nearly_aligned(a, b)
                if aa:
                    yield aa
            a = b


_SegKey = tuple[str, float, float, float]


def _key(k: str, lo: float, hi: float, pos: float) -> _SegKey:
    return (k, round(lo, 2), round(hi, 2), round(pos, 2))


def _colours(paths: list[Path]) -> dict[_SegKey, set[tuple[float, ...]]]:
    """The colours each possible error-bar segment is drawn in, by its
    rounded (direction, lo, hi, pos): _segments' segments, with colour."""
    out: dict[_SegKey, set[tuple[float, ...]]] = {}
    for p in as_strokes(paths):
        for seg in _segments(p) if p.stroke_rgb is not None else ():
            out.setdefault(_key(*seg), set()).add(tuple(p.stroke_rgb or ()))
    return out


def _bar_colours(paths: list[Path], page: Page) -> dict[_SegKey, set[tuple[float, ...]]]:
    """_colours made once a page (page.index)."""
    return page.index.get("errbar colours", paths, lambda: _colours(paths))


def _cut_segments(paths: list[Path]) -> dict[_SegKey, Box]:
    """The possible error-bar segments that run out of their clipping box,
    with that box: a bar cut at its plot's edge is no bar of the plot
    beyond (pdf-stress seed 20's 388453fc61be, R through TikZ: the lower
    panel's bar, cut at its top edge, ended on the upper panel's marker)."""
    out: dict[_SegKey, Box] = {}
    for p in as_strokes(paths):
        c = p.clip
        if c is None:
            continue
        for k, lo, hi, pos in _segments(p):
            if (lo < c[1] - _TOL or hi > c[3] + _TOL) if k == "v" else (lo < c[0] - _TOL or hi > c[2] + _TOL):
                out[_key(k, lo, hi, pos)] = c
    return out


def _bar_index(paths: list[Path], page: Page) -> SegmentIndex:
    """The page's possible error-bar segments filed by position across,
    made once for lone_capped_bars and find_error_bars (page.index)."""
    return page.index.get("errbar segments", paths, lambda: _index(seg for p in as_strokes(paths) for seg in _segments(p)))


class SegmentIndex:
    """Horizontal (`h`) and vertical (`v`) segments filed by their position
    across, in buckets of _BUCKET pt: {bucket: packed lo, hi, pos}; and,
    made on first use by _cap_at, each horizontal bucket's segments sorted
    by their middles (`h_mid`: {bucket: (middles, packed segments)})."""

    __slots__ = ("h", "h_mid", "v")

    def __init__(self) -> None:
        self.h: dict[int, array.array[float]] = {}
        self.v: dict[int, array.array[float]] = {}
        self.h_mid: dict[int, tuple[array.array[float], array.array[float]]] | None = None

    def by(self, k: str) -> dict[int, array.array[float]]:
        """The buckets of one direction ("h" or "v")."""
        return self.h if k == "h" else self.v


def _index(segs: Iterator[tuple[str, float, float, float]]) -> SegmentIndex:
    """Segments filed by their position across (buckets of _BUCKET pt): a
    page may hold tens of thousands of strokes and markers.  Each bucket
    is a packed array of lo, hi, pos, three numbers a segment (read with
    _triples): a tuple of three floats each took 136 bytes a segment,
    Eljabri-PhD-155's 78 000 pieces of R curves 10 MB, and more in the
    memory left behind."""
    idx = SegmentIndex()
    for k, lo, hi, pos in segs:
        buckets = idx.by(k)
        b = buckets.get(math.floor(pos / _BUCKET))
        if b is None:
            b = buckets[math.floor(pos / _BUCKET)] = array.array("d")
        b.append(lo)
        b.append(hi)
        b.append(pos)
    return idx


_NO_SEGMENTS = array.array("d")


def _triples(packed: array.array[float], i: int = 0, j: int | None = None) -> Iterator[tuple[float, float, float]]:
    """The segments (lo, hi, pos) i to j - 1 of a packed bucket."""
    it = iter(packed[3 * i:] if j is None else packed[3 * i:3 * j])
    return zip(it, it, it)


def _chains(pieces: list[Point], join: float) -> list[tuple[float, float, list[float]]]:
    """Chain pieces (lo, hi) that continue each other end to end (within
    `join`); overlapping pieces start a separate chain.  Returns
    [(lo, hi, knots)] where knots are the pieces' end points."""
    # (each chain's ends and knots in three lists side by side, not a
    # list of mixed numbers and a list)
    los: list[float] = []
    his: list[float] = []
    knots: list[list[float]] = []
    for lo, hi in sorted(pieces):
        for n in range(len(los)):
            if abs(lo - his[n]) <= join and hi > his[n]:
                his[n] = hi
                knots[n].extend((lo, hi))
                break
            if abs(hi - los[n]) <= join and lo < los[n]:
                los[n] = lo
                knots[n].extend((lo, hi))
                break
            if abs(lo - los[n]) <= join and abs(hi - his[n]) <= join:
                break                             # the same piece drawn twice
        else:
            los.append(lo)
            his.append(hi)
            knots.append([lo, hi])
    return list(zip(los, his, knots))


# a lone bar's caps may be long: a strip chart of two groups is narrow
# (BehavioralNetworkScience-121's caps are 15% of the plot's width)
_LONE_CAP_FRAC = 0.3


_ON_BAR_PT = 0.3        # a marker on a bar: within 0.3 pt
_ON_BAR_SIZES = 0.15    # or 0.15 of its size
BAR_MIN_PT = 0.5       # an error bar is 0.5 pt long or more
_BAR_MAX_FRAC = 0.9     # and under 90% of the plot
_ON_BAR_ALONG = 0.5     # a marker along a bar within half its size
_SHORT_CENTRED = 0.1    # a short one over a bar: its middle at the bar's end within a tenth of its length (2411.16433v1-211: 0.03)
_LONG_CENTRED_FRAC = 0.005  # a longer one: its middle on its marker within 0.5% of the plot (163eb8b02467: 0.0)
_LONG_CLEAR_FRAC = 0.01  # and its ends 1% clear of the plot's edges (0.04)
_OWNER_CAP_FRAC = 0.25  # a marker owning a bar is a quarter of its caps or bigger


_OWN_COLOUR = 0.02   # a bar of its marker's colour: channels within 0.02


def _same_rgb(c: tuple[float, ...], rgb: tuple[float, ...]) -> bool:
    """Two colours alike (a colour without channels, as some markers', is
    like none)."""
    return len(c) == len(rgb) > 0 and max(abs(a - b) for a, b in zip(c, rgb)) <= _OWN_COLOUR


def _own_colour(s: Symbol, keys: list[_SegKey], colours: dict[_SegKey, set[tuple[float, ...]]],
                marker_rgbs: list[tuple[float, ...]], coloured: bool) -> list[int] | None:
    """The pieces (by number) to keep when every piece is drawn in some
    marker's colour (bars in their series' colours): those in this
    marker's colour when some are and some are another's; none when all
    are others' and the marker's bars the other way were its own colour
    (`coloured`); None to keep all - a piece in no marker's colour (black
    bars on coloured markers, Statistica's and MATLAB's), or all in this
    marker's colour (black bars on black and white bars: boxer-1)."""
    own = s.rgb
    if not own:
        return None
    rgb: tuple[float, ...] = tuple(own)
    mine: list[int] = []
    for i, k in enumerate(keys):
        cs = colours.get(k, set())
        if any(_same_rgb(c, rgb) for c in cs):
            mine.append(i)
        elif not any(_same_rgb(c, m) for c in cs for m in marker_rgbs):
            return None
    if mine:
        return mine if len(mine) < len(keys) else None
    return [] if coloured else None


_GREY_SPREAD = 0.05  # a colour: channels over 0.05 apart


def _all_in(s: Symbol, keys: list[_SegKey], colours: dict[_SegKey, set[tuple[float, ...]]]) -> bool:
    """Is every piece drawn in the marker's own colour, no black or grey
    (stress-gnuplot-ps-marker-halos: its bars blue, the ticks beside a
    marker on the plot's side black)?"""
    rgb = tuple(s.rgb or (0.0, 0.0, 0.0))
    return max(rgb) - min(rgb) > _GREY_SPREAD and all(any(_same_rgb(c, rgb) for c in colours.get(k, set())) for k in keys)


def lone_capped_bars(graphs: list[GraphOut], symbols: list[Symbol], paths: list[Path], graph_of: Callable[[Symbol], GraphOut], *,
                     page: Page) -> list[Symbol]:
    """Capped error bars standing alone, with no marker on them: a group's
    mean and its error bar drawn as a capped vertical bar - an "H" on its
    side - among the jittered points of an R strip chart
    (BehavioralNetworkScience-121: the mean +/- standard error of each
    group).  A vertical stroke inside a graph, 0.5 pt long or more and
    shorter than 90% of the plot, with a cap (a horizontal stroke 0.5 pt
    to 30% of the plot's width long) centred on each end, the two caps no
    more than twice each other's length; no marker, line vertex or bar top
    (a quarter of the caps' length or bigger, or of any size at its middle
    when alone on it) lies on it (those bars are their points',
    find_error_bars); the stroke is not also filled (2401.16279-023's
    arrows); and the
    graph has no box plot (a whisker meeting a box's edge looks alike).
    Each is a point at its middle, symbol "errorbar", in the stroke's
    colour, its ends kept for --errbars.  Returns the new symbols."""
    hidx = _bar_index(paths, page)
    boxed = {id(graph_of(s)) for s in symbols if s.shape.startswith("box-")}
    # (the symbols sorted across, so that a stroke looks only at those that
    # may stand on it: every stroke against every symbol took minutes on
    # ESEUR-slowpages' plots of thousands of points)
    marks = [s for s in symbols if not s.shape.startswith("box-")]
    reach = max([_ON_BAR_PT] + [_ON_BAR_SIZES * s.size for s in marks])
    along = _ON_BAR_ALONG * max([s.size for s in marks], default=0.0)
    # (filed by place, so that a bar looks only at the symbols near it:
    # ESEUR page 308's 50 000 marks, dense across, 530 looked at for each
    # of 36 000 bars)
    # (filed when the first capped stroke is found)
    grid: BoxGrid[int] | None = None
    out: list[Symbol] = []
    seen = set()
    dashes = written_dashes(paths)
    for p, seg in line_strokes(paths, open_only=True):  # (filled and stroked: 2401.16279-023's arrows)
        if p.idx in dashes:
            continue
        aa = _nearly_aligned(*seg)
        if not aa or aa[0] != "v":
            continue
        _, lo, hi, x = aa
        key = (round(x, 2), round(lo, 2), round(hi, 2))
        if key in seen:
            continue
        seen.add(key)
        probe: Symbol = ErrorBar(cx=x, cy=(lo + hi) / 2, size=0.0, shape="errorbar", idx=p.idx)
        g = graph_of(probe)
        if id(g) in boxed:
            continue
        gx0, gy0, gx1, gy1 = g["rect"]
        if not (gx0 <= x <= gx1) or hi - lo < BAR_MIN_PT or hi - lo >= _BAR_MAX_FRAC * (gy1 - gy0):
            continue
        # (on the plot's side, or its middle outside the plot: a piece
        # of the frame between two ticks - 0802.2306v1-003's gnuplot
        # border at the left foot of two panels, under their y range)
        # (a category axis's box ends at its outer categories: a bar
        # there may be the first category's - J3-009's Blob)
        if (min(x - gx0, gx1 - x) <= _IN_GRAPH_PT and not is_nominal(g["x"])) or not gy0 <= (lo + hi) / 2 <= gy1:
            continue
        c_lo, c_hi = (_cap_at(hidx, x, e, gx1 - gx0, _LONE_CAP_FRAC) for e in (lo, hi))
        if c_lo is None or c_hi is None or max(c_lo, c_hi) > 2 * min(c_lo, c_hi):
            continue
        # (a marker owning the bar is not much smaller than its caps, or
        # sits at its middle: 120875-008's 2.5 pt dots with 10.2 pt caps;
        # jittered dots, a seventh of the caps' length, fall on it by
        # chance and off its middle)
        cap, mid = max(c_lo, c_hi), (lo + hi) / 2
        if grid is None:
            grid = BoxGrid(max(reach, _ON_BAR_PT))
            for k, s in enumerate(marks):
                grid.add(k, (s.cx, s.cy, s.cx, s.cy))
        near = sorted(grid.near((x - reach, lo - along, x + reach, hi + along)))
        on = [s for s in (marks[k] for k in near) if abs(s.cx - x) <= max(_ON_BAR_PT, _ON_BAR_SIZES * s.size) and
              lo - _ON_BAR_ALONG * s.size <= s.cy <= hi + _ON_BAR_ALONG * s.size]
        if any(s.size >= _OWNER_CAP_FRAC * cap or s.shape in ("line", "bar", "stem") or
               (len(on) == 1 and abs(s.cy - mid) <= max(_ON_BAR_PT, _ON_BAR_SIZES * s.size))
               for s in on):
            continue                          # a marker's (or vertex's, bar's) error bar
        # (or one marker alone on it, in its colour, between its caps:
        # an asymmetric bar's, off its middle - ggplot2's small points
        # under wide caps, pdf-stress bundle of 2026-12-18, seed 17,
        # dc50d748edbc)
        # (or the one marker of its colour among several series' on it, their
        # bars at one x running over each other: ggplot2's wide caps, seed
        # 20's ef0089da5799 and 76fe75e5f5c9)
        stroke = p.stroke_rgb
        mine = [s for s in on if s.rgb is not None and stroke is not None and _same_rgb(cast("tuple[float, ...]", s.rgb), stroke)]
        if len(mine) == 1 and lo < mine[0].cy < hi:
            continue
        out.append(ErrorBar(shape="errorbar", cx=x, cy=(lo + hi) / 2,
                    size=max(c_lo, c_hi), filled=False,
                    rgb=p.stroke_rgb or (0.0, 0.0, 0.0), idx=p.idx,
                    clip=p.clip, vbar=(lo, hi)))
    return out


_MARK_MIN_PT = 0.5      # markers counted 0.5 pt at least
_BAR_TOL_SIZES = 0.15   # a bar through a marker: within 0.15 of its size
_BAR_TOL_PT = 0.3       # or 0.3 pt
_IN_GRAPH_PT = 0.5      # a bar inside its graph within 0.5 pt
_JOIN_SIZES = 0.1       # pieces of a bar join within 0.1 of the marker's size
_BAR_REACH_SIZES = 0.6  # a bar reaches within 0.6 of the marker's size of it
_BAR_BOTH_SIZES = 0.55  # a bar on both sides: 0.55 of its size each way


_STACK_MIN = 2   # markers at one place: two or more (pdf-stress seed 20, de0a4009659c: 3)


_IN_TICK_FRAC = 0.03     # a tick from the plot's edge inwards: 3% of the plot or less (5fb242144ef4: 0.02)
_ARM_USUAL = 0.25        # a plus read up to a quarter larger or smaller than the middle one (b40ceda174b6: 0.16)
_ARM_PT = 0.02           # a stroke as long as the plus, on its middle, within 0.02 pt (0)
_EDGE_TICK_PT = 0.1      # a stroke ending on the axis line within 0.1 pt, the marker beyond it: a tick
_CORNER_TICK_FRAC = 0.1  # a plot box run on past its axis lines by corner ticks: a tenth of it at most (97f14f6024ac: 0.01)


def _inside_axes(g: GraphOut) -> Box:
    """The plot box from its axis lines on: a tick at a marker's x, below
    the x axis line but in a box run on by the corner's tick, is no error
    bar (pdf-stress seed 21's 97f14f6024ac)."""
    x0, y0, x1, y1 = g["rect"]
    xa, ya = g["x"], g["y"]
    if xa.get("has_line") and xa.get("orient") == "x" and y0 < xa["pos"] < y0 + _CORNER_TICK_FRAC * (y1 - y0):
        y0 = xa["pos"]
    if ya.get("has_line") and ya.get("orient") == "y" and x0 < ya["pos"] < x0 + _CORNER_TICK_FRAC * (x1 - x0):
        x0 = ya["pos"]
    return x0, y0, x1, y1


def _plus_arms(symbols: list[Symbol]) -> dict[tuple[str, int], set[tuple[float, float, float]]]:
    """The strokes of the plus markers, by direction and place across."""
    arms: dict[tuple[str, int], set[tuple[float, float, float]]] = {}     # the strokes of the pluses
    pluses = [s for s in symbols if s.shape in ("plus", "asterisk")]
    usual = median(s.size for s in pluses) if pluses else 0.0
    for s in pluses:
        # (of the usual size: an error bar a little longer than the arm
        # it covers was taken for it - pdf-stress seed 20's b40ceda174b6)
        half = (usual if abs(s.size - usual) <= _ARM_USUAL * usual else s.size) / 2
        for way, across, mid in (("v", s.cx, s.cy), ("h", s.cy, s.cx)):
            for cell in {round(across - _ARM_PT), round(across + _ARM_PT)}:
                arms.setdefault((way, cell), set()).add((across, mid - half, mid + half))
    return arms


def _pieces_through(box: Box, centre: float, tol: float, index: SegmentIndex, k: str, along: float,
                    cut: dict[tuple[str, float, float, float], Box], s: Symbol,
                    arms: dict[tuple[str, int], set[tuple[float, float, float]]]) -> tuple[list[Point], list[float], list[tuple[str, float, float, float]]]:
    """The strokes in direction `k` through a marker that may be its error
    bar: (low, high), each one's place across, and its key."""
    x0, y0, x1, y1 = box
    pieces = []
    at: list[float] = []                  # each piece's position across
    keys: list[_SegKey] = []              # (and its key, for its colours)
    for b in range(math.floor((centre - tol) / _BUCKET),
                   math.floor((centre + tol) / _BUCKET) + 1):
        for lo, hi, pos in _triples(index.by(k).get(b, _NO_SEGMENTS)):
            if abs(pos - centre) > tol:
                continue
            # wholly outside the plot box: a tick mark, not a bar
            # (or up to its axis line)
            if k == "v" and hi <= y0 + _EDGE_TICK_PT and lo < y0 - _EDGE_TICK_PT and along > y0 + _EDGE_TICK_PT or \
                    k == "h" and hi <= x0 + _EDGE_TICK_PT and lo < x0 - _EDGE_TICK_PT and along > x0 + _EDGE_TICK_PT:
                continue
            if k == "v" and (hi < y0 - _IN_GRAPH_PT or lo > y1 + _IN_GRAPH_PT):
                continue
            if k == "h" and (hi < x0 - _IN_GRAPH_PT or lo > x1 + _IN_GRAPH_PT):
                continue
            if cut and (cb := cut.get(_key(k, lo, hi, pos))) is not None and not (
                    cb[0] <= s.cx <= cb[2] and cb[1] <= s.cy <= cb[3]):
                continue
            # (a plus's upright or level stroke is no bar, its own or
            # another's at the same x: pdf-stress seed 21's 5fb242144ef4)
            if arms and any(abs(pos - ap) <= _ARM_PT and abs(lo - alo) <= _ARM_PT and abs(hi - ahi) <= _ARM_PT
                            for ap, alo, ahi in arms.get((k, round(pos)), ())):
                continue
            pieces.append((lo, hi))
            at.append(pos)
            keys.append(_key(k, lo, hi, pos))
    return pieces, at, keys


# a chain of strokes: its direction, its place across and its ends; and a
# marker's claim to it: (score, symbol index, the bar's ends)
_Claim = tuple[str, int, float, float]
_Bid = tuple[float, int, tuple[Optional[float], Optional[float]]]


def _settled(claims: dict[_Claim, list[_Bid]], out: dict[int, ErrorBars],
             symbols: list[Symbol], graph_of: Callable[[Symbol], GraphOut | None],
             index: SegmentIndex) -> dict[int, ErrorBars]:
    """Each bar given to the marker that claims it best; and the bars of the
    lines' vertices."""
    taken: set[tuple[float, float | None, float | None]] = set()   # (x, low, high) of the markers' vertical bars
    for (k, *_), cands in claims.items():
        _score, si, ends = min(cands)
        bars = out.setdefault(si, {"v": None, "h": None})
        if bars[k] is None:
            bars[k] = ends
            if k == "v":
                taken.add((symbols[si].cx, *ends))
    for si, ends in _vertex_bars(symbols, graph_of, index, taken).items():
        out.setdefault(si, {"v": None, "h": None})["v"] = ends
    return out


def find_error_bars(symbols: list[Symbol], paths: list[Path], graph_of: Callable[[Symbol], GraphOut | None], *, page: Page) -> dict[int, ErrorBars]:
    """{symbol index: {"v": (low, high) | None, "h": (low, high) | None}} in
    page coordinates, for the markers that have error bars.  `graph_of(s)`
    gives a symbol's graph.  A side without a bar ends at the marker's
    centre."""
    index = _bar_index(paths, page)
    # (lone capped bars, symbols of their own: (x, low, high))
    lone_bars = [(s.cx, *s.vbar) for s in symbols if s.shape == "errorbar" and s.vbar]
    cut = page.index.get("errbar segments cut", paths, lambda: _cut_segments(paths))
    claims: dict[_Claim, list[_Bid]] = {}
    out: dict[int, ErrorBars] = {}
    # the markers' colours: a piece in another marker's colour is that
    # marker's bar or cap (pdf-stress seed 9, fede8b28941f: green's top cap
    # through the blue marker beside it read as blue's x error bar)
    marker_rgbs = [tuple(c) for s in symbols
                   if (c := s.rgb) and s.shape not in ("errorbar", "line", "stem", "bar")]
    stacks: dict[tuple[str, float, float, float], list[int]] = {}   # markers drawn alike at one place
    for si, s in enumerate(symbols):
        stacks.setdefault((s.shape, round(s.cx, 2), round(s.cy, 2), round(s.size, 2)), []).append(si)
    arms = _plus_arms(symbols)
    for si, s in enumerate(symbols):
        if s.shape == "errorbar":
            out[si] = {"v": s.vbar, "h": None}     # a lone capped bar: its own ends
            continue
        if s.shape in ("line", "stem") or s.shape.startswith("box-"):
            continue
        g = graph_of(s)
        if g is None:
            continue
        box = x0, y0, x1, y1 = _inside_axes(g)
        # (a bar's error bar crosses the middle of its end, along the bar:
        # 2020.01.30.927558.full-023's bars hanging from 0, -026's
        # horizontal bars; measured as a marker of 1 pt there)
        is_bar = s.shape == "bar"
        size = 1.0 if is_bar else max(s.size, _MARK_MIN_PT)
        tol = max(_BAR_TOL_SIZES * size, _BAR_TOL_PT)
        dirs: tuple[tuple[str, float, float, float], ...] = (("v", s.cx, s.cy, y1 - y0), ("h", s.cy, s.cx, x1 - x0))
        if is_bar:
            dirs = dirs[1:] if s.horizontal else dirs[:1]
        # k: the bar's direction; centre: the marker's position across the
        # bar, along: its position along it; span: the plot's extent that way
        coloured = False                          # a bar in the marker's colour
        for k, centre, along, span in dirs:
            pieces, at, keys = _pieces_through(box, centre, tol, index, k, along, cut, s, arms)
            if not pieces:
                continue
            # (bars of several colours on one line: those of the marker's
            # colour only - base R's five series at one x, a blue bar inside
            # an orange one ending where a purple one begins, all chained
            # into one: pdf-stress seed 9, fede8b28941f; one colour for
            # every bar, black, matches no marker and keeps them all)
            # (pieces wholly beyond the plot's edge take no part in the
            # choice: black tick marks under seaborn's coloured bars at
            # each x kept every series' bars on every marker - pdf-stress
            # bundle of 2026-12-17, seed 14, 8cf5fc0d2388)
            lo_edge, hi_edge = (y0, y1) if k == "v" else (x0, x1)
            # (a bar longer than that, its middle on the marker, its ends clear
            # of the plot's: pdf-stress seed 13's 163eb8b02467, 0.91)
            longs = {(lo, hi) for lo, hi in pieces if hi - lo >= _BAR_MAX_FRAC * span and
                     abs((lo + hi) / 2 - along) <= _LONG_CENTRED_FRAC * span and
                     lo > lo_edge + _LONG_CLEAR_FRAC * span and hi < hi_edge - _LONG_CLEAR_FRAC * span}
            # (nor black ticks inside the plot's edge: 5fb242144ef4;
            # nor lines right across the plot: ggplot2's grey grid lines
            # behind the bars at each x, seed 21's 640e97ed4bb0)
            inner = [i for i, (lo, hi) in enumerate(pieces) if hi > lo_edge + _TOL and lo < hi_edge - _TOL and
                     (hi - lo < _BAR_MAX_FRAC * span or (lo, hi) in longs) and not (
                         (abs(lo - lo_edge) <= _TOL or abs(hi - hi_edge) <= _TOL) and hi - lo <= _IN_TICK_FRAC * span)]
            mine = _own_colour(s, [keys[i] for i in inner], _bar_colours(paths, page), marker_rgbs, coloured)
            if mine is not None:
                mine = [inner[i] for i in mine]
            if k == "v" and (mine or mine is None and inner and _all_in(s, [keys[i] for i in inner], _bar_colours(paths, page))):
                coloured = True
            if mine is not None and len(mine) < len(pieces):
                pieces = [pieces[i] for i in mine]
                at = [at[i] for i in mine]
                if not pieces:
                    continue                      # all other markers' bars
            # strokes either side of the centre and none on it: the two caps
            # of a bar the other way shorter than the marker, not a bar this
            # way (pdf-stress case 931e5c4609e7, ggplot2's wide caps 0.8 pt
            # apart round a dot of 3.5 pt)
            if not is_bar and min(at) < centre - _TOL and max(at) > centre + _TOL and \
                    all(abs(q - centre) > _TOL for q in at):
                continue
            # (markers drawn alike at one place, as many strokes through it:
            # a bar each, in drawing order - pdf-stress seed 20's
            # de0a4009659c, three points at 1990, 95 with bars of their own
            # chained into one)
            stack = stacks[(s.shape, round(s.cx, 2), round(s.cy, 2), round(s.size, 2))]
            if len(stack) >= _STACK_MIN and not is_bar:
                through = [(lo, hi) for lo, hi in pieces if lo < along - _BAR_BOTH_SIZES * size and
                           hi > along + _BAR_BOTH_SIZES * size and hi - lo < span - 2 * _TOL]
                if len(through) == len(stack) and len(set(through)) == len(through):
                    lo, hi = through[stack.index(si)]
                    out.setdefault(si, {"v": None, "h": None})["v" if k == "v" else "h"] = (lo, hi)
                    continue
            for lo, hi, knots in _chains(pieces, join=max(_BAR_TOL_PT, _JOIN_SIZES * size)):
                if hi - lo >= _BAR_MAX_FRAC * span and (lo, hi) not in longs:
                    continue                      # grid line, axis, frame
                if lo > along + _BAR_REACH_SIZES * size or hi < along - _BAR_REACH_SIZES * size:
                    continue                      # does not touch the marker
                reach = _BAR_BOTH_SIZES * size
                low = lo if lo < along - reach else None
                high = hi if hi > along + reach else None
                # (a bar's error bar shorter than that, its middle at the
                # bar's end: 2411.16433v1-211's, 0.3 pt long)
                if is_bar and lo < along < hi and abs((lo + hi) / 2 - along) <= _SHORT_CENTRED * (hi - lo):
                    low, high = lo, hi
                # (an end within the marker still counts when it carries a
                # cap wider than the marker: Teaching-disciplined-softdev-
                # 009's narrow confidence intervals, their stems hidden
                # under the dots, their caps - each drawn in two halves -
                # showing either side)
                if k == "v" and not is_bar:
                    if low is None and lo < along and _cap_across(index, centre, lo, size, x1 - x0):
                        low = lo
                    if high is None and hi > along and _cap_across(index, centre, hi, size, x1 - x0):
                        high = hi
                    # (one end or both within the marker, each with a cap of
                    # the same length, however wide: ggplot2's caps are 0.9 of
                    # the spacing of the points, pdf-stress case 931e5c4609e7;
                    # one only: seed 21's 640e97ed4bb0)
                    # (not a lone capped bar's, a symbol of its own that a dot
                    # lies on: BehavioralNetworkScience-121's mean and
                    # standard error over the jittered dots)
                    if (low is None or high is None) and lo < along < hi and not any(
                            abs(bx - centre) <= tol and abs(blo - lo) <= tol and abs(bhi - hi) <= tol
                            for bx, blo, bhi in lone_bars):
                        w_lo = _cap_run(index, centre, lo, size, _BAR_MAX_FRAC * (x1 - x0))
                        w_hi = _cap_run(index, centre, hi, size, _BAR_MAX_FRAC * (x1 - x0))
                        if w_lo is not None and w_hi is not None and abs(w_lo - w_hi) <= _PAIR_FRAC * max(w_lo, w_hi):
                            low, high = lo, hi
                        elif s.shape in _STROKED_SHAPES:
                            # (or past the ink of a marker of strokes, whose
                            # pen counts in its size: ends 2.8 pt from the
                            # middle of a star of 4.9 pt, 5.9 with its pen,
                            # each with a cap - pdf-stress seed 13's ed9af42c0458)
                            c_lo, c_hi = _cap_at(index, centre, lo, x1 - x0), _cap_at(index, centre, hi, x1 - x0)
                            if c_lo is not None and c_hi is not None and abs(c_lo - c_hi) <= _PAIR_FRAC * max(c_lo, c_hi):
                                low, high = lo, hi
                if low is None and high is None:
                    continue                      # inside the marker ('+' stroke)
                # who owns the chain: a piece starting or ending at the
                # marker's centre (Excel's halves), else the marker nearest
                # its middle (a bar drawn in one piece)
                score = min(*(abs(q - along) for q in knots[1:-1] or [math.inf]), abs((lo + hi) / 2 - along))
                key = (k, round(centre / tol), round(lo, 2), round(hi, 2))
                claims.setdefault(key, []).append((score, si, (low, high)))
    return _settled(claims, out, symbols, graph_of, index)


_CAP_WIDER = 1.2  # a cap over a marker: 1.2 times its size or wider (Teaching-disciplined-softdev-009: 1.5)


_PAIR_FRAC = 0.05  # the two caps of a bar: lengths within 5% (pdf-stress case 931e5c4609e7)


_STROKED_SHAPES: tuple[Shape, ...] = ("plus", "cross", "asterisk")


def _cap_across(index: SegmentIndex, x: float, y: float, size: float, width: float) -> bool:
    """Whether level strokes at y, joined end to end (a cap drawn in two
    halves from its middle), run across x wider than a marker of `size`
    (1.2 times) and no longer than a cap may be (_CAP_FRAC of the plot's
    `width`), centred on x within a tenth of their length."""
    return _cap_run(index, x, y, size, _CAP_FRAC * width) is not None


def _cap_run(index: SegmentIndex, x: float, y: float, size: float, longest: float) -> float | None:
    """The length of the level strokes at y, joined end to end, that run
    across x wider than a marker of `size` (1.2 times) and no longer than
    `longest`, centred on x within a tenth of their length; or None."""
    runs: list[list[float]] = []
    for b in range(math.floor((y - _TOL) / _BUCKET), math.floor((y + _TOL) / _BUCKET) + 1):
        for lo, hi, pos in _triples(index.by("h").get(b, _NO_SEGMENTS)):
            # (no grid line running past the cap: pdf-stress seed 21's 640e97ed4bb0)
            if abs(pos - y) <= _TOL and lo - _TOL <= x + longest and hi + _TOL >= x - longest and hi - lo <= longest:
                runs.append([lo, hi])
    runs.sort()
    joined: list[list[float]] = []
    for r in runs:
        if joined and r[0] <= joined[-1][1] + _TOL:
            joined[-1][1] = max(joined[-1][1], r[1])
        else:
            joined.append(list(r))
    for lo, hi in joined:
        if lo <= x <= hi and _CAP_WIDER * size <= hi - lo <= longest and \
                abs((lo + hi) / 2 - x) <= max(_TOL, _CAP_CENTRE_FRAC * (hi - lo)):
            return hi - lo
    return None


# a cap is at most this fraction of the plot's width long
_CAP_FRAC = 0.06
_TOL = 0.3                         # pt


_CAP_CENTRE_FRAC = 0.1  # a cap centred within a tenth of its length
_CAP_MIN_PT = 0.5       # a cap is 0.5 pt long or more


def _cap_at(index: SegmentIndex, x: float, y: float, width: float, frac: float = _CAP_FRAC) -> float | None:
    """Length of the short horizontal stroke centred on (x, y) - an error
    bar's cap, at most `frac` of the plot's `width` - or None."""
    # (each bucket's strokes sorted by their middles, made on first use, so
    # that only those that may be centred on x are tried: a bucket holds
    # thousands of strokes on ESEUR-slowpages' dense plots)
    mids = index.h_mid
    if mids is None:
        mids = index.h_mid = {}
        for b, packed in index.h.items():
            ordered = sorted(_triples(packed), key=lambda q: (q[0] + q[1]) / 2)
            mids[b] = (array.array("d", [(lo + hi) / 2 for lo, hi, _ in ordered]),
                       array.array("d", [v for q in ordered for v in q]))
    reach = max(_TOL, _CAP_CENTRE_FRAC * frac * width)
    best = None
    for b in range(math.floor((y - _TOL) / _BUCKET), math.floor((y + _TOL) / _BUCKET) + 1):
        ms, segs = mids.get(b, (_NO_SEGMENTS, _NO_SEGMENTS))
        for lo, hi, pos in _triples(segs, bisect.bisect_left(ms, x - reach - 1e-9), bisect.bisect_right(ms, x + reach + 1e-9)):
            n = hi - lo
            if (abs(pos - y) <= _TOL and abs((lo + hi) / 2 - x) <= max(_TOL, _CAP_CENTRE_FRAC * n)
                    and _CAP_MIN_PT <= n <= frac * width):
                best = n if best is None else max(best, n)
    return best


def _end_to_end(pieces: list[Point]) -> list[list[Point]]:
    """The pieces (lo, hi) of one upright, chained where one starts at
    another's end."""
    chains: list[list[Point]] = []
    for p in sorted(set(pieces)):
        for c in chains:
            if abs(p[0] - c[-1][1]) <= _TOL and p[1] > c[-1][1]:
                c.append(p)
                break
        else:
            chains.append([p])
    return chains


def _capped_runs(pieces: list[Point], cx: float, cy: float, index: SegmentIndex, width: float, height: float) -> list[Point]:
    """(lo, hi) of the capped error bars through a vertex at (cx, cy) made
    of `pieces` (vertical (lo, hi) at its x).  Pieces that continue each
    other end to end are chained as for markers, but a bar is any run of
    consecutive pieces of a chain with a cap at both ends, the longest
    first: a drop line from the axis that ends where a bar's lower cap is
    continues the bar end to end (mpl-line-errorbars), and the chain as a
    whole has no cap at its foot."""
    chains = _end_to_end(pieces)
    out = []
    for c in chains:
        # (the runs are not all listed - a chain of n pieces has n(n+1)/2 -
        # only the ends with a cap that the vertex lies between; of the runs
        # between them that pass, the longest, the first of equals in the
        # order lo then hi, as when every run was sorted by length)
        los = [(i, p[0], w) for i, p in enumerate(c)
               if p[0] - _TOL <= cy and (w := _cap_at(index, cx, p[0], width)) is not None]
        his = [(j, p[1], w) for j, p in enumerate(c)
               if cy <= p[1] + _TOL and (w := _cap_at(index, cx, p[1], width)) is not None] if los else []
        best: tuple[float, int, int] | None = None
        for i, lo, w_lo in los:
            for j, hi, w_hi in his:
                if j < i or hi - lo < BAR_MIN_PT or hi - lo >= _BAR_MAX_FRAC * height or \
                        max(w_lo, w_hi) > 2 * min(w_lo, w_hi):
                    continue
                key = (lo - hi, i, j)
                if best is None or key < best:
                    best = key
        if best is not None:
            out.append((c[best[1]][0], c[best[2]][1]))
    return out


_VERTEX_PT = 0.5  # a bar on a line vertex: within 0.5 pt


def _vertex_bars(symbols: list[Symbol], graph_of: Callable[[Symbol], GraphOut | None], index: SegmentIndex,
                 taken: set[tuple[float, float | None, float | None]]) -> dict[int, BarEnds]:
    """{symbol index: (low, high)}: vertical error bars at the vertices of
    line charts, which have no marker to measure a bar against.  The bars
    of 2204.07073-010's polarisation lines (graphs 2 and 3) are a vertical
    stroke through each vertex with a short horizontal cap centred on each
    end.  Without a marker, a vertical stroke at a vertex could also be a
    step of a step chart or a drop line, so the caps are required: a run
    of vertical pieces end to end (_capped_runs) within 0.3 pt of the
    vertex's x, reaching it and longer than 0.5 pt, shorter than 90% of the
    plot's height, with a horizontal stroke centred on each end, 0.5 pt to
    6% of the plot's width long, the two caps no more than twice each
    other's length.  A bar already given to a marker at that x is not
    taken again; of several vertices on one bar (lines crossing at an x)
    it goes to the one nearest its middle.  A side that ends at the vertex
    has no bar on that side."""
    claims: dict[tuple[int, float, float], list[tuple[float, int, BarEnds, bool]]] = {}  # chain -> [(distance to middle, symbol index, ends)]
    for si, s in enumerate(symbols):
        if s.shape != "line":
            continue
        g = graph_of(s)
        if g is None:
            continue
        x0, y0, x1, y1 = g["rect"]
        cx, cy = s.cx, s.cy
        pieces = []
        for b in range(math.floor((cx - _TOL) / _BUCKET), math.floor((cx + _TOL) / _BUCKET) + 1):
            for lo, hi, pos in _triples(index.v.get(b, _NO_SEGMENTS)):
                if abs(pos - cx) <= _TOL and hi >= y0 - _VERTEX_PT and lo <= y1 + _VERTEX_PT:
                    pieces.append((lo, hi))
        runs = _capped_runs(pieces, cx, cy, index, x1 - x0, y1 - y0)
        uncapped = False
        if not runs:
            runs = _centred_runs(pieces, cx, cy, y1 - y0)
            uncapped = bool(runs)
        for lo, hi in runs:
            if any(abs(tx - cx) <= _TOL and abs((tl if tl is not None else cy) - lo) <= _TOL
                   and abs((th if th is not None else cy) - hi) <= _TOL for tx, tl, th in taken):
                continue                          # a marker's bar
            ends = (lo if lo < cy - _TOL else None, hi if hi > cy + _TOL else None)
            if ends == (None, None):
                continue
            key = (round(cx / _TOL), round(lo, 2), round(hi, 2))
            claims.setdefault(key, []).append((abs((lo + hi) / 2 - cy), si, ends, uncapped))
    out: dict[int, BarEnds] = {}
    loose: dict[int, list[tuple[int, BarEnds]]] = {}  # line -> [(symbol index, ends)] of uncapped bars
    for cands in claims.values():
        _, si, ends, unc = min(cands)
        if not unc:
            out.setdefault(si, ends)
    # (uncapped bars: each to the vertex nearest its middle, a vertex
    # taking one only - two lines close together, their bars overlapping)
    used_bar, used_v = set(), set(out)
    for d, key, si, ends in sorted((c[0], key, c[1], c[2]) for key, cands in claims.items()
                                   for c in cands if c[3]):
        if key in used_bar or si in used_v:
            continue
        used_bar.add(key)
        used_v.add(si)
        loose.setdefault(symbols[si].idx, []).append((si, ends))
    if loose:
        verts: dict[int, int] = {}
        for s in symbols:
            if s.shape == "line":
                verts[s.idx] = verts.get(s.idx, 0) + 1
        for idx, got in loose.items():
            if len(got) >= max(_UNCAPPED_MIN, _UNCAPPED_FRAC * verts.get(idx, 0)):
                for si, ends in got:
                    out.setdefault(si, ends)
    return out


_UNCAPPED_MIN = 3        # uncapped bars on a line: at 3 vertices or more
_UNCAPPED_FRAC = 0.8     # and at 80% of its vertices
_CENTRED_FRAC = 0.25     # each vertex within a quarter of its bar's length of its middle


def _centred_runs(pieces: list[Point], cx: float, cy: float, height: float) -> list[Point]:
    """(lo, hi) of the uncapped bars that may pass through a vertex: runs of
    vertical pieces end to end through it, 0.5 pt or longer, shorter than
    90% of the plot's height, the vertex within a quarter of its length of
    its middle - a step of a step chart or a drop line ends at the vertex
    (s41586-025-09215-4-005's panel c: matplotlib's error bars without
    caps at each layer of three lines).  Only counted when most of a
    line's vertices have one (_vertex_bars)."""
    chains = _end_to_end(pieces)
    out = []
    for c in chains:
        lo, hi = c[0][0], c[-1][1]
        if not (lo - _TOL <= cy <= hi + _TOL) or hi - lo < BAR_MIN_PT or hi - lo >= _BAR_MAX_FRAC * height:
            continue
        if abs((lo + hi) / 2 - cy) > _CENTRED_FRAC * (hi - lo):
            continue
        out.append((lo, hi))
    return out
