"""Legend line samples: the short level pieces drawn beside a legend's
names - strokes, filled dashes and dots, thin bands, round-capped strokes
converted to outlines - recognised once for the line legends
(charts.line_legend) and the marker legends (naming.legend.keys).
"""

from __future__ import annotations

from typing import Literal, NamedTuple

from ..geometry import (
    bbox_of,
    capsule,
    height,
    longer_side,
    mid_x,
    rect_of,
    vertices,
    width,
)
from ..model import RGB, Box, Path, Point, Subpath
from ..model.basic import resolve_named_tuple
from ..scope import once_a_page
from ..spatial import SortedIndex

_SAMPLE_LEVEL_PT = 0.05  # a line sample is level within 0.05 pt
_SAMPLE_MAX_PT = 60      # and under 60 pt long
_STROKE_MIN_PT = 0.6     # a stroked sample over 0.6 pt long (Liyanage_PhD-075's ggplot keys of 0.87 pt, 1.07 pt wide)
_DASH_FILL_PT = 2.0          # a filled dash is under 2 pt thick (Ernkvist_PhD-109: 1.54)
_SAMPLE_SEGS = 4             # a stroked sample: up to 4 straight segments (2607.25361v1-005: matplotlib step lines)
_DASH_MAX_PT = 10            # and 1 to 10 pt long
_BAND_MAX_PT = 3             # a band sample is under 3 pt thick
_BAND_MIN_PT = 10            # and 10 to 60 pt long
_BAND_ASPECT = 5             # at least 5 times as long as thick
_DOT_MIN_PT = 0.2            # a dot of a dotted sample: 0.2 to 1 pt
_ROUND_DOTS_MIN = 4          # round dots of a sample drawn as one path: 4 or more (fmcad-2016-proceedings page 83: 7)
_CAPSULE_ASPECT = 1.5        # a round-capped sample's box 1.5 times as long as tall or more (Ernkvist_PhD-090: 3.5)

SampleKind = Literal["stroke", "dash", "dot", "band", "capsule-dash", "capsule-line"]


class Sample(NamedTuple):
    """One piece of a legend line sample: its kind, colour and box (a
    round-capped stroke's: its centre line), the dash lengths of a stroke
    drawn with a dash pattern (else empty), and the ends of the subpath
    it was read from (a piece of a data line has both on the line)."""
    kind: SampleKind
    rgb: RGB | None
    box: Box
    dash: list[float]
    ends: tuple[Point, Point] | None
    outline: Box                 # the subpath's own box

    @property
    def dashed(self) -> bool:
        """Is the line shown dashed (dashes, dots and stroked dash
        patterns), not solid?"""
        return self.kind in ("dash", "dot", "capsule-dash") or bool(self.dash)


resolve_named_tuple(Sample, globals())


def sample_piece(p: Path, sp: Subpath) -> Sample | None:
    """The legend sample piece a subpath is, or None:
      * a level stroke of up to four segments (straight, or curves whose
        control points are level too), 1 to 60 pt long: matplotlib draws
        each sample as two segments through its middle (2406.11717v3-011),
        pgfplots as two "c" segments (BanditAlgorithms_book-102) or three
        points through its marker (Bach-PhD-132);
      * a filled quadrilateral under 2 pt thick and 1 to 10 pt long: a
        dash of a row;
      * a filled quadrilateral of 0.2 to 1 pt: a dot of a dotted row
        (BassModelWithExplanatoryParameters-003's 0.66 x 0.3 pt dots), or a
        round one among four or more in one path (fmcad-2016-proceedings
        page 83's 0.89 pt dots, seven);
      * a filled rectangle under 3 pt thick, 10 to 60 pt long, five times
        as long as thick: a solid sample drawn as a band
        (2020.01.30.927558.full-012's 12.8 x 1.7 pt bands);
      * a round-capped stroke converted to an outline, level and under 3 pt
        thick: a dash (1 to 10 pt) or a solid sample (10 to 60 pt) by its
        centre line (Ernkvist_PhD-090's Excel samples)."""
    pts = vertices(sp)
    b = bbox_of(pts)
    ends = (pts[0], pts[-1]) if len(pts) >= 2 else None
    if p.stroke and not sp.closed and len(sp.segs) <= _SAMPLE_SEGS and \
            (not sp.segs.has_curves() or all(abs(c[1] - sp.start[1]) < _SAMPLE_LEVEL_PT
                                             for seg in sp.segs for c in seg[1:])) and \
            abs(height(b)) < _SAMPLE_LEVEL_PT and _STROKE_MIN_PT < width(b) < _SAMPLE_MAX_PT:
        dash = list(p.dash or ())[0::2] if any(d > 0 for d in (p.dash or ())) else []
        return Sample("stroke", p.stroke_rgb, b, dash, ends, b)
    if not p.fill:
        return None
    if len(sp.segs) in (3, 4) and abs(height(b)) < _DASH_FILL_PT and 1 < width(b) < _DASH_MAX_PT:
        return Sample("dash", p.fill_rgb, b, [], ends, b)
    if p.stroke:
        return None
    if (len(sp.segs) in (3, 4) or len(p.subpaths) >= _ROUND_DOTS_MIN) and \
            _DOT_MIN_PT <= longer_side(b) <= 1 and abs(height(b)) < _DASH_FILL_PT:
        return Sample("dot", p.fill_rgb, b, [], ends, b)
    if len(sp.segs) in (3, 4) and 0 < height(b) < _BAND_MAX_PT and _BAND_MIN_PT <= width(b) < _SAMPLE_MAX_PT and \
            width(b) >= _BAND_ASPECT * height(b) and rect_of(sp):
        return Sample("band", p.fill_rgb, b, [], ends, b)
    # (a long flat box only: capsule() looks at every pair of points - a
    # circle marker is no sample, 2001.10488v4-56's 200 000 of them)
    if sp.segs.has_curves() and width(b) >= _CAPSULE_ASPECT * height(b) and 1 < width(b) < _SAMPLE_MAX_PT and \
            height(b) < _BAND_MAX_PT and (cap := capsule(sp)) is not None and \
            abs(cap[0][1] - cap[1][1]) < _SAMPLE_LEVEL_PT and cap[2] < _BAND_MAX_PT:
        (ax, ay), (bx, by) = cap[0], cap[1]
        cb = (min(ax, bx), min(ay, by), max(ax, bx), max(ay, by))
        if 1 < width(cb) < _DASH_MAX_PT:
            return Sample("capsule-dash", p.fill_rgb, cb, [], ends, b)
        if _BAND_MIN_PT <= width(cb) < _SAMPLE_MAX_PT:
            return Sample("capsule-line", p.fill_rgb, cb, [], ends, b)
    return None


# (the samples of a path list, found once a page: a line legend is looked
# for once a graph - lattice-panels' 216 panels)
@once_a_page
def samples_by_place(paths: list[Path]) -> SortedIndex[tuple[int, Sample]]:
    """The legend sample pieces, each with its place in drawing order, by
    the middle of their outlines across the page (a page of 30 graphs asks
    30 times for those near one of them)."""
    return SortedIndex(enumerate(legend_samples(paths)), key=lambda q: mid_x(q[1].outline))


@once_a_page
def legend_samples(paths: list[Path]) -> list[Sample]:
    """Every legend sample piece among the paths, in drawing order (once
    for each path list of a page)."""
    return [sm for p in paths for sp in p.subpaths if (sm := sample_piece(p, sp)) is not None]
