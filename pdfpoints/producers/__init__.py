"""Everything pdfgraph2csv knows about the programs that write PDF graphs.

  recorded.py   which program the PDF records as having drawn a graph
                (Creator, Producer, XMP, pdfTeX's /PTEX.InfoDict) and the
                readers of those records; R's ZapfDingbats marker glyphs;
                the coordinate rounding of R's and matplotlib's PDF writers
  styles.py     a guess at the program from the drawing style
                (palettes, fonts, graphics-state names, ...)
  profiles.py   producer profiles: what pdf-habits.sh measured about each
                creation route (pdf-habits.json): accuracy and habits
  tick_figures.py  how a program sets its tick marks and labels off the
                places of their values: taken off, or allowed for
  fingerprint.py  a guess at the route of a graph with no profile, from
                the fingerprints in the details file (a hint in the JSON)
  pdf-habits.json  the profiles shipped (revision 7, Linux Mint 22): only
                what profiles.py reads; pdf-habits-details.json, the rest
                pdf-habits.sh measured (read in part), and the JSON schemas

This module holds the steps of the pipeline that use a profile:

  page_producers         (once a page is drawn) the producers of its
                         drawing: the tolerances
  producer_notes         what a graph's producer's habits mean for its
                         points (JSON)

  merge_invisible_copies (after drawing a page) a marker's fully
                         transparent (or white) copy joined with the face
                         drawn on it, where the producer draws such copies,
                         laid out as it was measured to
  graph_profile          (with the graph's recorded tool) the profile of
                         the producer of the paths of one graph
  resolution             (output/rows.py) the page step a value is good to,
                         from the recorded tool's accuracy and the profile
  warn_point_loss        a warning naming a producer known to leave out
                         points
  warn_version           a warning naming a producer of a version none of
                         its profile's routes was measured with
  coverage_notes         (no profile) the routes of the programs a graph's
                         Producer and Creator name that were not measured

A graph whose producer matches no profile, and every graph under
--producers none, is read exactly as before.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Callable

from ..geometry import longer_side, path_bbox, subpath_bbox
from .profiles import (
    COINCIDENT_DRAWN_ONCE,
    CORNER_POINTS_DROPPED,
    DRAWS_OUTSIDE_LIMITS,
    INVISIBLE_COPIES,
    LOSES_POINTS,
    Profile,
    Route,
    current,
    profile,
)
from .recorded import GRAPH_MARGIN

if TYPE_CHECKING:
    from ..model import Box, GraphOut, Path, ProducerNote
    from ..output.row_record import Row

_COPY_PARTS = 4        # the visible parts of a marker: within the 4 paths drawn after its copy
_COPY_SLACK_PT = 0.05  # their centres within 0.05 pt of the copy's
_COPY_CENTRE = 0.1     # plus 10% of its size
_COPY_SIZE_LO = 0.5    # their size half the copy's
_COPY_SIZE_HI = 2.0    # to twice it
_COPY_RATIO_SLACK = 1.25   # or to 1.25 x the largest size ratio measured (Profile.copy_layout)
_WHITE = (1.0, 1.0, 1.0)


def merge_invisible_copies(paths: list[Path], invisible: list[int], doc_source: tuple[str, str]) -> list[Path]:
    """wkhtmltopdf (Qt) paints every marker twice: first its whole shape
    fully transparent, then the visible marker, a smaller face and its
    edge drawn as a filled ring (Qt fills the outline of a stroke), all
    about the copy's size and on its centre.  Read
    as they are, the transparent shape gave a point in black and the face
    another: about 470 extra points, and the series' colours lost, on
    pdf-habits.sh's probes; and the face and ring alone read as a box,
    not the square or triangle drawn.  Where the producer's profile says
    it draws such copies (invisible_copies), each transparent path (its
    drawing step in `invisible`) takes the colour of the face drawn on it,
    in the paths that follow, and those paths go: one marker of the
    shape drawn, in the colour seen.  A transparent path with nothing
    drawn inside it goes.  Paths of other producers are kept as they are.

    How each producer lays its copies out, where pdf-habits.sh measured it
    (Profile.copy_layout, from the details file), widens what is looked
    for: copies drawn after their visible parts (order "after") are
    joined with the paths before them; a copy hidden by being painted
    white on the white page (how "white on white") is a copy too, not
    only one painted with alpha 0; the visible parts may be as large as
    1.25 times the largest size ratio measured, and as many as measured.
    Without a measured layout: before, alpha 0, up to twice the size."""
    layouts: dict[tuple[str, str], tuple[frozenset[str], int, float] | None] = {}

    def layout(p: Path) -> tuple[frozenset[str], int, float] | None:
        src = p.draw.source or doc_source
        if src not in layouts:
            prof = profile(*src)
            # (no profile, but the Creator's own files have such copies:
            # wkhtmltopdf's through Ghostscript, pdf-stress seed 27's
            # dac9fab8acb3)
            draws = INVISIBLE_COPIES in prof.habits if prof is not None else current().first_drew(src[0].strip(), INVISIBLE_COPIES)
            layouts[src] = None if not draws else \
                (prof is not None and prof.copy_layout() or (frozenset({"before", "alpha 0"}), 0, 0.0))
        return layouts[src]
    # (white-on-white copies, for producers measured hiding copies so)
    white = [p.idx for p in paths if p.fill and not p.stroke and p.fill_rgb == _WHITE
             and (lay := layout(p)) is not None and "white on white" in lay[0]]
    if not invisible and not white:
        return paths
    gone_idx = set(invisible) | set(white)
    order = {id(p): k for k, p in enumerate(paths)}
    drop: set[int] = set()
    swaps: dict[int, Path] = {}             # id(copy) -> the copy in the face's colours
    changed = False
    for p in paths:
        if p.idx not in gone_idx:
            continue
        lay = layout(p)
        if lay is None:
            continue
        changed = True
        x0, y0, x1, y1 = path_bbox(p)
        cx, cy, size = (x0 + x1) / 2, (y0 + y1) / 2, max(x1 - x0, y1 - y0)
        k = order[id(p)]
        n_parts = max(_COPY_PARTS, lay[1] + 1)
        hi = max(_COPY_SIZE_HI, _COPY_RATIO_SLACK * lay[2])
        parts = []
        sides = ([paths[k + 1:k + 1 + n_parts]] if "after" not in lay[0] else []) + \
            ([paths[max(0, k - n_parts):k][::-1]] if "after" in lay[0] else [])
        if "after" in lay[0] and "before" in lay[0]:
            sides.insert(0, paths[k + 1:k + 1 + n_parts])
        for side in sides:
            for q in side:
                if q.idx in gone_idx or id(q) in drop:
                    break
                a0, b0, a1, b1 = path_bbox(q)
                qsize = max(a1 - a0, b1 - b0)
                # (the same centre, a size not far off: the face is drawn a
                # little larger or smaller than the copy)
                if max(abs((a0 + a1) / 2 - cx), abs((b0 + b1) / 2 - cy)) > _COPY_CENTRE * size + _COPY_SLACK_PT or \
                        not _COPY_SIZE_LO * size <= qsize <= hi * size:
                    break
                parts.append(q)
            if parts:
                break
        faces = [q for q in parts if q.fill and q.fill_rgb is not None]
        if not faces:
            drop.add(id(p))
            continue
        if len(parts) == 1 and _hollow(faces[0]):
            # (the ring alone, no face in it: an open marker, its outline)
            swaps[id(p)] = p.replace(fill=False, fill_rgb=None, opaque=False, stroke=True, stroke_rgb=faces[0].fill_rgb)
            drop.update(id(q) for q in parts)
            continue
        edges = [q for q in parts if q is not faces[0]]
        # (a new path in its place: a path's fields are not changed once
        # drawn - model.Path)
        if edges and edges[0].fill_rgb is not None and edges[0].fill_rgb != faces[0].fill_rgb:
            swaps[id(p)] = p.replace(fill=True, fill_rgb=faces[0].fill_rgb, opaque=True,
                                     stroke=True, stroke_rgb=edges[0].fill_rgb)   # (an edge of another colour)
        else:
            swaps[id(p)] = p.replace(fill=True, fill_rgb=faces[0].fill_rgb, opaque=True)
        drop.update(id(q) for q in parts)
    if not changed:
        return paths
    return [swaps.get(id(p), p) for p in paths if id(p) not in drop]


_HOLE_MIN = 0.3   # a ring's hole 0.3 of its size or more (pdf-stress seed 20, fdd9d1e14d5b: 0.6)
_HOLE_MAX = 0.98


def _hollow(p: Path) -> bool:
    """Is a filled path a ring - two outlines or more, the smallest inside
    the largest about one middle, a hole of a third of its size or more -
    so the stroke of an open marker drawn as its outline (pdf-stress seed
    20's fdd9d1e14d5b: matplotlib's open circles through wkhtmltopdf)?"""
    if len(p.subpaths) < 2:
        return False
    boxes = sorted((subpath_bbox(sp) for sp in p.subpaths), key=lambda b: b[2] - b[0])
    a, b = boxes[0], boxes[-1]
    size = longer_side(b)
    if size <= 0:
        return False
    off = max(abs(a[0] + a[2] - b[0] - b[2]), abs(a[1] + a[3] - b[1] - b[3])) / 2
    return _HOLE_MIN * size <= longer_side(a) <= _HOLE_MAX * size and off <= _COPY_CENTRE * size


def graph_source(rect: Box, paths: list[Path]) -> tuple[str, str] | None:
    """The (Creator, Producer) recorded for the embedded graphic most of a
    graph's paths were drawn in (inside its box plus 5%); None when they
    were drawn by the document itself."""
    x0, y0, x1, y1 = rect
    mx, my = GRAPH_MARGIN * (x1 - x0), GRAPH_MARGIN * (y1 - y0)
    count: dict[tuple[str, str] | None, int] = {}
    for p in paths:
        x, y = p.subpaths[0].start
        if x0 - mx <= x <= x1 + mx and y0 - my <= y <= y1 + my:
            s = p.draw.source
            count[s] = count.get(s, 0) + 1
    if not count:
        return None
    return max(count, key=lambda s: (count[s], s is not None, s or ("", "")))


_TOLERANCE_MAX_PT = 1.0   # a producer's tolerance used up to 1 pt (page_producers)
_TOLERANCE_ERRORS = 1.5   # a producer's tolerance: 1.5 x its largest position error (outliers left out)


class PageProducers:
    """What the profiles say of one page's drawing (page_producers): the
    profiles of its producers (the document's and those of the embedded
    graphics its paths were drawn in), whether every one is known, and
    the tolerances of positions and colours."""

    __slots__ = ("colour_tolerance", "known", "profiles", "tolerance_pt")

    def __init__(self, profiles: list[Profile], known: bool, tolerance_pt: float, colour_tolerance: float) -> None:
        self.profiles, self.known = profiles, known
        self.tolerance_pt, self.colour_tolerance = tolerance_pt, colour_tolerance


def page_producers(paths: list[Path], doc_source: tuple[str, str]) -> PageProducers:
    """The producers of a page's drawing and what follows from them.  When
    every one is known (each source matches a profile):
      * tolerance_pt: 1.5 x the largest position error of their routes
        (half the step each is good to, Route.error_pt, so that a series
        far off - plotly through Inkscape: 0.42 pt for its anchors, under
        0.005 pt for the rest - does not set it), at most 1 pt.  Positions
        within it are one place: the steps that join a marker's fill and
        stroke, its pieces, its centre on a line, widen their own to it.
        Not the routes' tolerance_pt, which is at least half the step and
        so takes a step measured wrong: 1 pt for some routes through
        Inkscape, whose errors are under 0.01 pt;
      * colour_tolerance: half the step of their coarsest colour decimals.
    A page with an unknown producer is read as before profiles.  Every
    rule runs on every page: skipping the rules a known producer's probes
    did not need saved under 1% of the time even with every page known,
    and lost whole charts the probes did not cover (2602.03839v2-029)."""
    sources = {p.draw.source or doc_source for p in paths} or {doc_source}
    profs = [profile(*src) for src in sorted(sources)]
    known = all(pr is not None for pr in profs)
    found = [pr for pr in profs if pr is not None]
    if not known or not found:
        return PageProducers(found, False, 0.0, 0.0)
    tol = min(_TOLERANCE_MAX_PT, max((_TOLERANCE_ERRORS * _robust_error(r) for pr in found for r in pr.routes),
                                     default=0.0))
    col = max((pr.colour_tolerance or 0.0 for pr in found), default=0.0)
    return PageProducers(found, True, tol, col)


def _robust_error(r: Route) -> float:
    """A route's largest position error without its outliers: half the
    step it is good to (Route.error_pt), or the largest error with
    outlier series left out where pdf-habits.sh measured it
    (error_pt_without_outliers: Ghostscript's EPS, 0.24 pt for its anchor
    points and 0.0006 pt without them), whichever is smaller."""
    e = (r.error_pt or 0.0) / 2
    return min(e, r.robust_error_pt) if r.robust_error_pt is not None else e


def graph_profile(rect: Box, paths: list[Path], doc_source: tuple[str, str]) -> Profile | None:
    """The profile of the producer that drew a graph's paths (the embedded
    graphic's, else the document's); None when no profile matches."""
    return profile(*(graph_source(rect, paths) or doc_source))


def resolution(tool_acc: float | None, prof: Profile | None, res: float | None,
               scale: float, kind: str = "marker") -> float | None:
    """The page step a value drawn at `scale` with numbers of resolution
    `res` is good to: the coarser of the recorded tool's rounding
    (recorded.tool_accuracy, drawing space units) and the producer
    profile's accuracy; None when neither is known (the PDF's own
    resolution and a guard digit are then used, as before).  The digits
    written for a step put the last one's place at or under it
    (scales.value_digits): one more than pdf-habits.sh counts as
    supported when the step is not a power of ten, so that rounding the
    value never adds more error than the producer's own.  `kind`: "line"
    for line vertices, "bar" for bar ends, whose accuracy the profile may
    give apart (pdf-habits.sh measures them on their own probes);
    "marker" otherwise."""
    steps = []
    if tool_acc:
        steps.append(tool_acc * scale)
    if prof is not None:
        r = prof.resolution(res, scale, kind)
        if r:
            steps.append(r)
    return max(steps) if steps else None


_CORNER_PT = 1.0   # a point at a plot corner: within 1 pt of it


def producer_notes(g: GraphOut, rows: list[Row], turned: bool) -> list[ProducerNote]:
    """What the habits every route of a graph's producer showed mean for
    its points (each note: the habit, what it means, and what was found):
      coincident_drawn_once   points closer than closer_than_pt may have
                              been drawn once (the smallest separation
                              the producer drew twice, when measured);
      corner_points_dropped   the plot corners with no point reported
                              (corners_without_points): any there were
                              left out;
      draws_outside_limits    the points reported outside the plot
                              (points_outside): drawn beyond the axis
                              limits and hidden by clipping, they are data.
    `rows`: the graph's rows (page positions pdf_x, pdf_y); the corners
    and the points outside are not looked for on a page read turned."""
    prof = g.get("producer")
    if prof is None or not prof.routes:
        return []
    every = frozenset.intersection(*(r.habits for r in prof.routes))
    out: list[ProducerNote] = []
    if prof.version_note:
        out.append({"habit": "version_not_measured", "note": f"the producer's profile was {prof.version_note}: "
                    "its habits and accuracy may differ"})
    if COINCIDENT_DRAWN_ONCE in every:
        d = prof.coincident_pt
        out.append({"habit": COINCIDENT_DRAWN_ONCE, "closer_than_pt": d,
                    "note": "the producer draws coincident points once" +
                            (f" (points closer than {d:g} pt)" if d else "") +
                            ": a point reported may stand for several"})
    pts = [(r.pdf_x, r.pdf_y) for r in rows if not r.legend_key]
    if turned:
        return out
    x0, y0, x1, y1 = g["rect"]
    if CORNER_POINTS_DROPPED in every:
        names = {"lower left": (x0, y0), "lower right": (x1, y0), "upper left": (x0, y1), "upper right": (x1, y1)}
        empty = [k for k, (cx, cy) in names.items()
                 if not any(abs(x - cx) <= _CORNER_PT and abs(y - cy) <= _CORNER_PT for x, y in pts)]
        if empty:
            out.append({"habit": CORNER_POINTS_DROPPED, "corners_without_points": empty,
                        "note": "the producer leaves out points at the plot corners: any at these corners are missing"})
    if DRAWS_OUTSIDE_LIMITS in every:
        n = sum(1 for x, y in pts if not (x0 - 1e-6 <= x <= x1 + 1e-6 and y0 - 1e-6 <= y <= y1 + 1e-6))
        if n:
            out.append({"habit": DRAWS_OUTSIDE_LIMITS, "points_outside": n,
                        "note": "the producer draws markers beyond the axis limits, hidden by clipping: the points "
                                "reported outside the plot are data"})
    return out


def coverage_notes(source: tuple[str, str]) -> list[ProducerNote]:
    """For a graph whose producer matches no profile: a note naming the
    measured programs its Producer and Creator name, and their routes
    pdf-habits.sh could not measure (Producers.coverage_note) - a route
    missing from the configuration is not a route without habits."""
    note = current().coverage_note(*source)
    return [{"habit": "not_measured", "note": note}] if note else []


def warn_version(prof: Profile | None, warn: Callable[[str], Any]) -> None:
    """Warn (once per producer: warn keeps one copy) that a graph's
    producer is of a version none of its profile's routes was measured
    with (Profile.version_note): its profile's accuracy and tolerances are
    used."""
    if prof is not None and prof.version_note:
        warn("graphs written by {}{}: its producer profile was {}; its accuracy and habits may differ".format(
            prof.producer, f" (Creator {prof.creator})" if prof.creator else "", prof.version_note))


def warn_point_loss(prof: Profile | None, warn: Callable[[str], Any]) -> None:
    """Warn (once per producer and habit: warn keeps one copy) that the
    producer of a graph leaves out points: when every route measured
    through it does (LibreOffice Calc draws coincident points once; a
    habit of only some routes through cairo is one of the program that
    drew the SVG, not of cairo)."""
    if prof is None:
        return
    for habit, what in sorted(LOSES_POINTS.items()):
        if all(habit in r.habits for r in prof.routes):
            if habit == COINCIDENT_DRAWN_ONCE and prof.coincident_pt:
                what = f"points closer than {prof.coincident_pt:g} pt drawn once (each place is reported once)"
            names = prof.names
            warn("graphs written by {}{}: pdf-habits.sh found {} ({}); points may be missing".format(
                prof.producer, f" (Creator {prof.creator})" if prof.creator else "", what,
                ", ".join(names[:3]) + (", ..." if len(names) > 3 else "")))
