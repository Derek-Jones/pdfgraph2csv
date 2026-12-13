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
from typing import TYPE_CHECKING, Callable, Optional

from ..geometry import single_line, thin_rect_line, tolerance
from ..model import GraphOut, Path, Point, Symbol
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


def _segments(paths: list[Path]) -> Iterator[tuple[str, float, float, float]]:
    """Axis-aligned straight segments that may be error bars, one by one:
    ("h" | "v", lo, hi, pos) (pos = the y of a horizontal segment, the x
    of a vertical one)."""
    for p in paths:
        if p.stroke:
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
        elif p.fill and len(p.subpaths) == 1:
            ln = thin_rect_line(p.subpaths[0])     # a stroke converted to an outline
            if ln is not None:
                aa = _nearly_aligned(*ln)
                if aa:
                    yield aa


def _bar_index(paths: list[Path], page: Page) -> SegmentIndex:
    """The page's possible error-bar segments filed by position across,
    made once for lone_capped_bars and find_error_bars (page.index)."""
    return page.index.get("errbar segments", paths, lambda: _index(_segments(paths)))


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
_BAR_MIN_PT = 0.5       # an error bar is 0.5 pt long or more
_BAR_MAX_FRAC = 0.9     # and under 90% of the plot
_ON_BAR_ALONG = 0.5     # a marker along a bar within half its size
_OWNER_CAP_FRAC = 0.25  # a marker owning a bar is a quarter of its caps or bigger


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
    boxed = {id(graph_of(s)) for s in symbols if s["shape"].startswith("box-")}
    # (the symbols sorted across, so that a stroke looks only at those that
    # may stand on it: every stroke against every symbol took minutes on
    # ESEUR-slowpages' plots of thousands of points)
    marks = [s for s in symbols if not s["shape"].startswith("box-")]
    reach = max([_ON_BAR_PT] + [_ON_BAR_SIZES * s["size"] for s in marks])
    along = _ON_BAR_ALONG * max([s["size"] for s in marks], default=0.0)
    # (filed by place, so that a bar looks only at the symbols near it:
    # ESEUR page 308's 50 000 marks, dense across, 530 looked at for each
    # of 36 000 bars)
    grid: BoxGrid[int] = BoxGrid(max(reach, _ON_BAR_PT))
    for k, s in enumerate(marks):
        grid.add(k, (s["cx"], s["cy"], s["cx"], s["cy"]))
    out: list[Symbol] = []
    seen = set()
    for p in paths:
        if not p.stroke or p.fill:
            continue                      # (filled and stroked: 2401.16279-023's arrows)
        for sp in p.subpaths:
            seg = None if sp.closed else single_line(sp)
            if seg is None:
                continue
            aa = _nearly_aligned(*seg)
            if not aa or aa[0] != "v":
                continue
            _, lo, hi, x = aa
            key = (round(x, 2), round(lo, 2), round(hi, 2))
            if key in seen:
                continue
            seen.add(key)
            probe: Symbol = {"cx": x, "cy": (lo + hi) / 2, "size": 0.0, "shape": "errorbar", "idx": p.idx}
            g = graph_of(probe)
            if id(g) in boxed:
                continue
            gx0, gy0, gx1, gy1 = g["rect"]
            if not (gx0 <= x <= gx1) or hi - lo < _BAR_MIN_PT or hi - lo >= _BAR_MAX_FRAC * (gy1 - gy0):
                continue
            c_lo, c_hi = (_cap_at(hidx, x, e, gx1 - gx0, _LONE_CAP_FRAC) for e in (lo, hi))
            if c_lo is None or c_hi is None or max(c_lo, c_hi) > 2 * min(c_lo, c_hi):
                continue
            # (a marker owning the bar is not much smaller than its caps, or
            # sits at its middle: 120875-008's 2.5 pt dots with 10.2 pt caps;
            # jittered dots, a seventh of the caps' length, fall on it by
            # chance and off its middle)
            cap, mid = max(c_lo, c_hi), (lo + hi) / 2
            near = sorted(grid.near((x - reach, lo - along, x + reach, hi + along)))
            on = [s for s in (marks[k] for k in near) if abs(s["cx"] - x) <= max(_ON_BAR_PT, _ON_BAR_SIZES * s["size"]) and
                  lo - _ON_BAR_ALONG * s["size"] <= s["cy"] <= hi + _ON_BAR_ALONG * s["size"]]
            if any(s["size"] >= _OWNER_CAP_FRAC * cap or s["shape"] in ("line", "bar", "stem") or
                   (len(on) == 1 and abs(s["cy"] - mid) <= max(_ON_BAR_PT, _ON_BAR_SIZES * s["size"]))
                   for s in on):
                continue                          # a marker's (or vertex's, bar's) error bar
            out.append({"shape": "errorbar", "cx": x, "cy": (lo + hi) / 2,
                        "size": max(c_lo, c_hi), "filled": False,
                        "rgb": p.stroke_rgb or (0.0, 0.0, 0.0), "idx": p.idx,
                        "clip": p.clip, "vbar": (lo, hi)})
    return out


_MARK_MIN_PT = 0.5      # markers counted 0.5 pt at least
_BAR_TOL_SIZES = 0.15   # a bar through a marker: within 0.15 of its size
_BAR_TOL_PT = 0.3       # or 0.3 pt
_IN_GRAPH_PT = 0.5      # a bar inside its graph within 0.5 pt
_JOIN_SIZES = 0.1       # pieces of a bar join within 0.1 of the marker's size
_BAR_REACH_SIZES = 0.6  # a bar reaches within 0.6 of the marker's size of it
_BAR_BOTH_SIZES = 0.55  # a bar on both sides: 0.55 of its size each way


def find_error_bars(symbols: list[Symbol], paths: list[Path], graph_of: Callable[[Symbol], GraphOut | None], *, page: Page) -> dict[int, ErrorBars]:
    """{symbol index: {"v": (low, high) | None, "h": (low, high) | None}} in
    page coordinates, for the markers that have error bars.  `graph_of(s)`
    gives a symbol's graph.  A side without a bar ends at the marker's
    centre."""
    index = _bar_index(paths, page)
    claims = {}                    # (direction, chain) -> [(score, symbol index, ends)]
    out: dict[int, ErrorBars] = {}
    for si, s in enumerate(symbols):
        if s["shape"] == "errorbar":
            out[si] = {"v": s["vbar"], "h": None}     # a lone capped bar: its own ends
            continue
        if s["shape"] in ("line", "stem") or s["shape"].startswith("box-"):
            continue
        g = graph_of(s)
        if g is None:
            continue
        x0, y0, x1, y1 = g["rect"]
        # (a bar's error bar crosses the middle of its end, along the bar:
        # 2020.01.30.927558.full-023's bars hanging from 0, -026's
        # horizontal bars; measured as a marker of 1 pt there)
        is_bar = s["shape"] == "bar"
        size = 1.0 if is_bar else max(s["size"], _MARK_MIN_PT)
        tol = max(_BAR_TOL_SIZES * size, _BAR_TOL_PT)
        dirs: tuple[tuple[str, float, float, float], ...] = (("v", s["cx"], s["cy"], y1 - y0), ("h", s["cy"], s["cx"], x1 - x0))
        if is_bar:
            dirs = dirs[1:] if s.get("horizontal") else dirs[:1]
        # k: the bar's direction; centre: the marker's position across the
        # bar, along: its position along it; span: the plot's extent that way
        for k, centre, along, span in dirs:
            pieces = []
            for b in range(math.floor((centre - tol) / _BUCKET),
                           math.floor((centre + tol) / _BUCKET) + 1):
                for lo, hi, pos in _triples(index.by(k).get(b, _NO_SEGMENTS)):
                    if abs(pos - centre) > tol:
                        continue
                    # wholly outside the plot box: a tick mark, not a bar
                    if k == "v" and (hi < y0 - _IN_GRAPH_PT or lo > y1 + _IN_GRAPH_PT):
                        continue
                    if k == "h" and (hi < x0 - _IN_GRAPH_PT or lo > x1 + _IN_GRAPH_PT):
                        continue
                    pieces.append((lo, hi))
            if not pieces:
                continue
            for lo, hi, knots in _chains(pieces, join=max(_BAR_TOL_PT, _JOIN_SIZES * size)):
                if hi - lo >= _BAR_MAX_FRAC * span:
                    continue                      # grid line, axis, frame
                if lo > along + _BAR_REACH_SIZES * size or hi < along - _BAR_REACH_SIZES * size:
                    continue                      # does not touch the marker
                reach = _BAR_BOTH_SIZES * size
                low = lo if lo < along - reach else None
                high = hi if hi > along + reach else None
                if low is None and high is None:
                    continue                      # inside the marker ('+' stroke)
                # who owns the chain: a piece starting or ending at the
                # marker's centre (Excel's halves), else the marker nearest
                # its middle (a bar drawn in one piece)
                score = min(*(abs(q - along) for q in knots[1:-1] or [math.inf]), abs((lo + hi) / 2 - along))
                key = (k, round(centre / tol), round(lo, 2), round(hi, 2))
                claims.setdefault(key, []).append((score, si, (low, high)))
    taken: set[tuple[float, float | None, float | None]] = set()   # (x, low, high) of the markers' vertical bars
    for (k, *_), cands in claims.items():
        score, si, ends = min(cands)
        bars = out.setdefault(si, {"v": None, "h": None})
        if bars[k] is None:
            bars[k] = ends
            if k == "v":
                taken.add((symbols[si]["cx"], *ends))
    for si, ends in _vertex_bars(symbols, graph_of, index, taken).items():
        out.setdefault(si, {"v": None, "h": None})["v"] = ends
    return out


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


def _capped_runs(pieces: list[Point], cx: float, cy: float, index: SegmentIndex, width: float, height: float) -> list[Point]:
    """(lo, hi) of the capped error bars through a vertex at (cx, cy) made
    of `pieces` (vertical (lo, hi) at its x).  Pieces that continue each
    other end to end are chained as for markers, but a bar is any run of
    consecutive pieces of a chain with a cap at both ends, the longest
    first: a drop line from the axis that ends where a bar's lower cap is
    continues the bar end to end (mpl-line-errorbars), and the chain as a
    whole has no cap at its foot."""
    pieces = sorted(set(pieces))
    chains = []                            # [[(lo, hi), ...]] end to end
    for p in pieces:
        for c in chains:
            if abs(p[0] - c[-1][1]) <= _TOL and p[1] > c[-1][1]:
                c.append(p)
                break
        else:
            chains.append([p])
    out = []
    for c in chains:
        runs = sorted(((c[i][0], c[j][1]) for i in range(len(c)) for j in range(i, len(c))),
                      key=lambda r: r[0] - r[1])
        for lo, hi in runs:
            if not (lo - _TOL <= cy <= hi + _TOL) or hi - lo < _BAR_MIN_PT or hi - lo >= _BAR_MAX_FRAC * height:
                continue
            c_lo, c_hi = _cap_at(index, cx, lo, width), _cap_at(index, cx, hi, width)
            if c_lo is None or c_hi is None or max(c_lo, c_hi) > 2 * min(c_lo, c_hi):
                continue
            out.append((lo, hi))
            break
    return out


_VERTEX_PT = 0.5  # a bar on a line vertex: within 0.5 pt


def _vertex_bars(symbols: list[Symbol], graph_of: Callable[[Symbol], GraphOut | None], index: SegmentIndex,
                 taken: set[tuple[float, float | None, float | None]]) -> dict[int, Point]:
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
    claims = {}                    # chain -> [(distance to middle, symbol index, ends)]
    for si, s in enumerate(symbols):
        if s["shape"] != "line":
            continue
        g = graph_of(s)
        if g is None:
            continue
        x0, y0, x1, y1 = g["rect"]
        cx, cy = s["cx"], s["cy"]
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
    out = {}
    loose = {}                     # line -> [(symbol index, ends)] of uncapped bars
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
        loose.setdefault(symbols[si]["idx"], []).append((si, ends))
    if loose:
        verts = {}
        for s in symbols:
            if s["shape"] == "line":
                verts[s["idx"]] = verts.get(s["idx"], 0) + 1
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
    pieces = sorted(set(pieces))
    chains = []
    for p in pieces:
        for c in chains:
            if abs(p[0] - c[-1][1]) <= _TOL and p[1] > c[-1][1]:
                c.append(p)
                break
        else:
            chains.append([p])
    out = []
    for c in chains:
        lo, hi = c[0][0], c[-1][1]
        if not (lo - _TOL <= cy <= hi + _TOL) or hi - lo < _BAR_MIN_PT or hi - lo >= _BAR_MAX_FRAC * height:
            continue
        if abs((lo + hi) / 2 - cy) > _CENTRED_FRAC * (hi - lo):
            continue
        out.append((lo, hi))
    return out
