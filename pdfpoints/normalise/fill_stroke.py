"""Fill and stroke drawn apart: a marker filled and then stroked as two
paths (Excel, Stata, LibreOffice, LaTeX, matplotlib) becomes one path
painted both ways, so that the marks stage meets one marker.
"""

from __future__ import annotations

from collections.abc import Set as AbstractSet

from ..context import PRODUCER
from ..model import PartKey, Path
from ..shapes import classify_subpath


def fill_stroke_pairs(paths: list[Path], text_parts: AbstractSet[PartKey] = frozenset()) -> list[Path]:
    """A shape filled, then stroked as a separate path of the very same
    outline (or stroked, then filled), drawn one right after the other, is
    one path painted both ways, when it is a marker shape (_marker_outline):
    in the first one's place (drawing step),
    with the filled one's outline, fill and stroke colours both
    (no.ntnu_inspera_146721987_149459097-037 draws each of its 11 700
    markers so; Excel does too).  Parts read as text are left alone.
    Returns the paths.  (_painted_twice finds the pairs; _one_marker
    decides.)"""
    out: list[Path] = []
    i, n = 0, len(paths)
    while i < n:
        a = paths[i]
        if i + 1 < n:
            b = paths[i + 1]
            if _painted_twice(a, b) and _one_marker(a, b, text_parts):
                f, st = (a, b) if a.fill else (b, a)
                out.append(f.replace(idx=a.idx, stroke=True, stroke_rgb=st.stroke_rgb,
                                     style=st.style, painted="fill and stroke"))
                i += 2
                continue
        out.append(a)
        i += 1
    return out


def _painted_twice(a: Path, b: Path) -> bool:
    """The detector: paths drawn one right after the other, one filled and
    the other stroked."""
    return b.idx == a.idx + 1 and a.fill != b.fill and a.stroke != b.stroke and a.fill != a.stroke


def _one_marker(a: Path, b: Path, text_parts: AbstractSet[PartKey]) -> bool:
    """The decision on such a pair: the same outline (_same_outline), of
    one marker shape (_marker_outline), no part of it read as text."""
    return (_same_outline(a, b) and _marker_outline(a)
            and not any((p.idx, k) in text_parts for p in (a, b) for k in range(len(p.subpaths))))


_MARKER_MAX_PT = 20          # only marker-sized shapes (bars and frames are left as drawn)
_SAME_OUTLINE_PT = 0.01      # one marker outline: centre, size, width and height within 0.01 pt


def _marker_outline(p: Path) -> bool:
    """Is path p one closed marker shape, at most 20 pt (a circle, square,
    triangle, diamond ...: classify_subpath)?  A bar, a frame or a tick's
    rectangle filled and stroked apart is left as drawn: the analysis of
    axes and bars reads such pairs as they are (S1383762124002030-p6-7)."""
    if len(p.subpaths) != 1:
        return False
    c = classify_subpath(p.subpaths[0])
    return c is not None and c["shape"] not in ("rectangle",) and c["size"] <= _MARKER_MAX_PT


def _same_outline(a: Path, b: Path) -> bool:
    """Are paths a and b one marker's outline: one subpath each, read as the
    same marker shape (classify_subpath) whose centre, size, width and
    height agree within 0.01 pt?  The same test as the symbols'
    merge_fill_outline (same shape, place and size) but held to 0.01 pt,
    so it joins only what that step joined.  Programs write one outline in
    several ways: Stata's fill and stroke a few millionths of a point
    apart, the stroke left open (monotonicity-025's 9 900 dots); the
    stroke closed by a last segment back to its start where the fill
    closes itself (swed-bank's and horowitz2014-004's diamonds); a
    rounded square's stroke starting at another corner (2308.16729-015,
    read as a circle).  Squares only when written the very same way."""
    if len(a.subpaths) != 1 or len(b.subpaths) != 1:
        return False
    p, q = a.subpaths[0], b.subpaths[0]
    if p.start == q.start and p.segs == q.segs and p.closed == q.closed:
        return True                      # (the very same outline)
    ca, cb = classify_subpath(p), classify_subpath(q)
    if ca is None or cb is None or ca["shape"] != cb["shape"] or ca["shape"] == "square":
        # (a square written two ways may be a heat map's cell, filled then
        # framed: 2407.03385v3's page 21, whose cells joined so were no
        # tiles but bars; the symbols' merge_fill_outline joins square
        # markers)
        return False
    tol = max(_SAME_OUTLINE_PT, PRODUCER.tolerance_pt)    # (the producer's own: context.PRODUCER)
    return (abs(ca["cx"] - cb["cx"]) <= tol and abs(ca["cy"] - cb["cy"]) <= tol and
            abs(ca["size"] - cb["size"]) <= tol and abs(ca.get("w", 0.0) - cb.get("w", 0.0)) <= tol and
            abs(ca.get("h", 0.0) - cb.get("h", 0.0)) <= tol)
