"""Producer profiles: what pdf-habits.sh measured about the programs that
write PDF graphs, read from its configuration file (pdf-habits.json).

pdf-habits.sh draws probe graphs of known data with every PDF creation
route it finds on a machine (a plotting program, its backend, and any
converter the drawing passed through), measures where each marker landed
and writes, per route and per machine:

  match      regular expressions for the /Producer and /Creator strings
             the route leaves in the PDF (creator_regex null: the route
             writes no /Creator);
  accuracy   the decimals written, the step they leave after the
             transforms, the error of the marker positions (maximum and
             median, page points) and the kind of loss (rounding,
             float32, device units, computation, ...);
  habits     what the route does to the points: draws coincident points
             once, leaves out the plot corners, adds an invisible copy of
             every marker, splits a marker into fill and stroke, ...;
  measured   the machine, OS, the tool's version and the date.

A PDF (or an embedded graphic that keeps its own document information)
whose Producer and Creator match one or more routes gets a `Profile`: the
routes it may have come from, combined so that what is said of it holds
for each of them (the largest error, every habit).  Several routes share
one producer string (every SVG converted by cairo says "cairo 1.18.0"),
so a profile is a statement about the producer, not about the plotting
program.

What pdfgraph2csv uses a profile for (pdfpoints/producers/__init__.py
lists the places; docs/DESIGN.md says more):
  * the digits written: a value carries no more significant digits than
    the producer's measured accuracy supports (`Profile.resolution`,
    beside recorded.tool_accuracy's values for R and matplotlib), of
    markers, line vertices or bar ends;
  * tolerances of positions and colours (context.PRODUCER);
  * marker offsets: pdfgraph2csv's measured offset of a symbol from its
    point taken off (output.rows.marker_offset);
  * post-processors that write their own Producer and keep the Creator
    (from the details file); the fingerprints (producers.fingerprint);
  * tick marks and labels (producers.tick_figures): the shift of labels
    standing in for tick marks taken off, how good a scale read from tick
    marks is;
  * notes on each graph's points in the JSON (producers.producer_notes),
    and the uncertainties;
  * invisible copies: a marker's fully transparent copy is joined with
    the face drawn inside it when the producer is known to draw such
    copies (wkhtmltopdf);
  * warnings: a producer known to leave out points (coincident points
    drawn once, points at the plot corners left out) is named, so that a
    missing point is not taken for a misreading;
  * versions (from the details file: the Producer and Creator strings
    each route wrote): where a profile's routes were measured with
    several versions of the producer, only those of the PDF's version
    are used; a PDF of a version none was measured with is warned of
    (Profile.version_note);
  * coverage (the details file's not_measured): a graph whose producer
    matches no route is noted with the routes of its program that
    pdf-habits.sh could not measure (Producers.coverage_note);
  * the program guess: weights pdf-habits.sh proposes for the evidence
    of styles.score_tool (guess_weights);
  * the habit record (--habits) and the internal JSON fields show the
    profile matched.

Which file is read: --producers FILE, else the environment variable
PDFPOINTS_PRODUCERS, else the file shipped beside this module (measured on
the author's Linux Mint 22 machine).  "none" reads no file: every output
is then as it was before profiles existed.

Measurements known to have failed are not used: a route with no regular
expression (a raster), no error measured, or no significant digits (the
mapping of its probe was not found, e.g. base R's SVG through cairo, whose
markers came out 150 pt from their place).
"""

from __future__ import annotations

import json
import math
import os
import re
from dataclasses import dataclass, field, replace
from typing import Any

from ..geometry import exact_sum

ENV = "PDFPOINTS_PRODUCERS"
FORMAT = "pdf-habits-config"
VERSION = 1                 # the configuration version this program reads
OFFSETS_REVISION = 5        # marker offsets are read from revision 5 on: earlier ones held the graph's shift
BUNDLED = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pdf-habits.json")

# Habit names, as pdf-habits.sh writes them (analyse.py, route_entry)
COINCIDENT_DRAWN_ONCE = "coincident_drawn_once"   # points at one place drawn once
CORNER_POINTS_DROPPED = "corner_points_dropped"   # points at the plot corners left out
INVISIBLE_COPIES = "invisible_copies"             # every marker also painted with alpha 0
FILL_STROKE = "fill_stroke"                       # a marker drawn as a fill and a stroke
FACE_EDGE = "face_edge"                           # a marker's face and edge of different sizes
HALO = "halo"                                     # a larger copy behind a marker
MARKER_GLYPH = "marker_glyph"                     # markers drawn as glyphs (Dingbats)
LEGEND_SAMPLES = "legend_samples"                 # legend keys drawn as markers
DRAWS_OUTSIDE_LIMITS = "draws_outside_limits"     # markers beyond the axis limits drawn
SECOND_COPY = "second_copy"                       # a hover or selection layer drawn later
# drawing forms pdf-habits.sh counts in the PDFs (extract.py's DRAWING_FORMS),
# each read since by the code named (pdf-stress bundles of 2026-12-17/18)
GLYPH_FORMS = "glyph_forms"                       # Type 3 glyphs beyond 256 drawn as forms (read.interpreter._glyph_form)
GLYPH_PER_TM = "glyph_per_tm"                     # glyphs each placed by a Tm of its own (read.interpreter._join_turned)
TJ_SINGLE_GLYPHS = "tj_single_glyphs"             # TJ arrays of single glyphs (read.interpreter.show)
PLUS_OUTLINES = "plus_outlines"                   # plus and cross markers as 12-corner outlines (shapes._plus_outline)
ZERO_LENGTH_STROKES = "zero_length_strokes"       # stroked paths of no length (R's ticks with tcl = 0)
PAGE_BACKGROUND = "page_background"               # a page-sized filled rectangle (axes.labelled._page_border)
CONTROL_CODES = "control_codes"                   # simple TrueType subsets renumbered from 1 (read.font_shapes.simple_tt_outlines)
# the habits that lose points: worth a warning
LOSES_POINTS = {
    COINCIDENT_DRAWN_ONCE: "points at the same position drawn once (each is reported once)",
    CORNER_POINTS_DROPPED: "points at the corners of the plot area left out",
}

_ERROR_MEDIAN_FACTOR = 4.0  # 4 x the median |error| is about the step of a rounding loss
_ERROR_MAX_FACTOR = 2.0     # 2 x the maximum |error| is the step of a rounding loss
_UNIT_FRAC = 0.5            # a route is refused when the PDF's unit is under half of its own
_YEAR = 1900                # a "version" from 1900 up is a year or a date
_VERSION_RE = re.compile(r"(?<![\w.])v?(\d+(?:\.\d+)+)")   # "1.18.0", "v3.6.3", "pdfTeX-1.40.25"
_CONFIRM_FRAC = 0.5         # a profile's step under half the numbers' resolution is not used
_SHIFT_AGREE = 0.005        # routes' label shifts used when they agree within 0.005 of the text's size (two machines: 0.001)
_GUESSED_TOOLS: dict[str, tuple[str, ...]] = {   # the programs styles.score_tool names, as pdf-habits.sh does
    "R": ("base-r",), "R (ggplot2)": ("ggplot2",), "matplotlib": ("matplotlib", "seaborn"), "gnuplot": ("gnuplot",),
    "Excel": ("excel",)}
_OFFSET_AGREE = 0.02        # routes' marker offsets used when they agree within 2% of the size


class ProducersError(ValueError):
    """A configuration file that cannot be used."""


def _float(v: Any) -> float | None:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else None


def _axis_max(d: Any) -> float | None:
    """The larger of an {"x": .., "y": ..} pair (None when either is missing)."""
    if not isinstance(d, dict):
        return None
    xs = [_float(d.get(k)) for k in ("x", "y")]
    return None if any(v is None for v in xs) else max(v for v in xs if v is not None)


def versions_in(s: str) -> list[tuple[int, ...]]:
    """The version numbers in a Producer or Creator string ("cairo 1.18.0
    (https://cairographics.org)": [(1, 18, 0)]).  A string of years or
    dates gives none (1.40.25 is a version, 2024-02-29 is not)."""
    out = [tuple(int(x) for x in m.group(1).split(".")) for m in _VERSION_RE.finditer(s)]
    return [v for v in out if v[0] < _YEAR]       # (" TeX output 2026.01.01:0000": a date)


def _same_release(a: tuple[int, ...], b: tuple[int, ...]) -> bool:
    """Versions of one release: the same major and minor numbers (1.18.0
    and 1.18.2: a patch changes no drawing)."""
    return a[:2] == b[:2]


def _measured_version(v: tuple[int, ...], seen: frozenset[tuple[int, ...]]) -> bool:
    """Was version v measured: of one release with a version seen, or
    between two seen versions of its major number."""
    if any(_same_release(v, w) for w in seen):
        return True
    same = sorted(w for w in seen if w[:1] == v[:1])
    return len(same) >= 2 and same[0] <= v <= same[-1]


def _of_version(prof: Profile) -> Profile:
    """A profile less its routes measured with other versions than the
    PDF's (its Producer and Creator strings): matplotlib 3.6.3 and 3.10.1
    measured on one machine are two profiles.  When none of its routes was
    measured with the PDF's version, all are kept, with a version_note
    (warned of).  Routes with no strings recorded
    (no details file) say nothing of versions."""
    want = list(dict.fromkeys(versions_in(prof.creator) + versions_in(prof.producer)))
    known = [r for r in prof.routes if r.strings_seen]
    if not want or not known:
        return prof
    ok = [r for r in known if all(_measured_version(v, r.versions) for v in want)]
    if ok:
        if len(ok) == len(known):
            return prof
        return replace(prof, routes=tuple(r for r in prof.routes if r in ok or not r.strings_seen))
    seen = sorted({".".join(map(str, v)) for r in known for v in r.versions},
                  key=lambda t: tuple(int(x) for x in t.split(".")))
    return replace(prof, version_note="measured with version{} {}; this PDF has {}".format(
        "s" if len(seen) != 1 else "", ", ".join(seen[:6]) or "none recorded",
        ", ".join(".".join(map(str, v)) for v in want)))


_TOOL_WORDS = {"base-r": ("r",), "ggplot2": ("r",), "excel": ("libreoffice", "excel", "microsoft"),
               "powerpoint": ("libreoffice", "powerpoint", "microsoft"), "libreoffice": ("libreoffice",),
               "pgfplots": ("pgfplots",), "octave": ("octave",), "vega": ("vega",)}


def _names_tool(text: str, tool: str) -> bool:
    """Does a Producer and Creator text (lower case, spaces around) name a
    tool ("matplotlib", "gnuplot"; R by the Creator "R" alone)?"""
    for w in _TOOL_WORDS.get(tool, (tool,)):
        if w == "r":
            if re.search(r"(?:^|\s)r(?:\s|$)", text.strip()):
                return True
        elif re.search(r"(?<![a-z])" + re.escape(w) + r"(?![a-z])", text):
            return True
    return False


@dataclass(frozen=True)
class Route:
    """One route measured on one machine."""
    name: str                     # "ggplot2 svg-cairosvg"
    tool: str                     # "ggplot2"
    machine: str
    producer_re: re.Pattern[str]
    creator_re: re.Pattern[str] | None
    decimals: int | None          # decimals written in the content stream
    step_pt: float | None         # their step after the transforms (page points)
    error_pt: float | None        # the step the marker positions are good to (page points)
    max_error_pt: float | None
    tolerance_pt: float | None
    loss: tuple[str, ...]
    habits: frozenset[str]
    digits_kept: tuple[int | None, int | None]
    tool_version: str
    os: str
    date: str
    # (revision 4 of the configuration; absent in earlier ones)
    ctm_scale: float | None = None            # the probe's page points per unit of the drawing space
    kind_accuracy: tuple[tuple[str, float], ...] = ()   # (line/bar, accuracy in drawing units)
    colour_decimals: int | None = None
    marker_offsets: tuple[tuple[str, float, float], ...] = ()   # (symbol, x, y as shares of its size)
    coincident_pt: float | None = None        # points closer than this may have been drawn once
    # (revision 7)
    tick_accuracy_pt: float | None = None     # its tick marks: twice their largest distance from their values' places
    label_shifts: tuple[tuple[str, float], ...] = ()    # (row of labels, shift in sizes of the text): producers.tick_figures
    label_font: str = ""                      # the font they were measured in ("": drawn as shapes)
    slanted_by_end: bool = False              # its labels at 45 degrees were placed by their ends
    via: str = ""                             # a post-processor its PDFs went through (Producers.profile)
    # (from the details file, when it is there)
    strings_seen: tuple[str, ...] = ()        # the Producer and Creator strings its probes were written with
    copy_layout: tuple[tuple[str, ...], int, float] | None = None   # invisible copies: (orders, visible parts,
    #                                           largest size of the visible over the copy) ("how" in orders)
    robust_error_pt: float | None = None      # the largest position error with outlier series left out

    @property
    def versions(self) -> frozenset[tuple[int, ...]]:
        """The versions in the strings its probes were written with."""
        return frozenset(v for st in self.strings_seen for v in versions_in(st))

    def accuracy_of(self, kind: str) -> float | None:
        """accuracy, of line vertices ("line") or bar ends ("bar") where
        those were measured apart; of markers otherwise."""
        for k, a in self.kind_accuracy:
            if k == kind:
                return a
        return self.accuracy

    @property
    def accuracy(self) -> float | None:
        """The step the route's marker positions are good to, in the units
        of its own drawing space (the page step divided by the scale its
        probe was drawn at: the step after the transforms over the step of
        the decimals written), so that it holds at any page scale, as
        recorded.tool_accuracy's values do.  Rounding gives the step of
        the decimals; float32, device units and computation more
        (LibreOffice's 0.01 mm grid under 3 decimals: about 0.02)."""
        if not self.error_pt:
            return None
        scale = 1.0
        if self.ctm_scale:
            scale = self.ctm_scale            # (measured: revision 4)
        elif self.step_pt and self.decimals is not None:
            scale = self.step_pt / 10.0 ** -self.decimals
        return self.error_pt / scale if scale > 0 else self.error_pt

    def matches(self, creator: str, producer: str) -> bool:
        if not self.producer_re.search(producer):
            return False
        if self.creator_re is None:
            return creator == ""
        return bool(self.creator_re.search(creator))

    def wrote(self, unit: float | None) -> bool:
        """Could the route have written numbers of `unit` (one unit of their
        last decimal, in the drawing's own space)?  Numbers finer than half
        its own were not written by it (the synthetic test plots, 3
        decimals under R's name)."""
        if unit is None or not self.decimals:
            return True
        return unit >= _UNIT_FRAC * 10.0 ** -self.decimals


@dataclass(frozen=True)
class Profile:
    """What is known of the producer of one PDF or embedded graphic: the
    routes its Producer and Creator match, combined."""
    creator: str
    producer: str
    routes: tuple[Route, ...]
    version_note: str = ""        # the PDF's version is none its routes were measured with

    @property
    def names(self) -> list[str]:
        return sorted({r.name for r in self.routes})

    @property
    def tools(self) -> list[str]:
        return sorted({r.tool for r in self.routes})

    @property
    def habits(self) -> frozenset[str]:
        return frozenset().union(*(r.habits for r in self.routes))

    @property
    def accuracy(self) -> float | None:
        """The largest of the routes' accuracies (drawing space units)."""
        return self.accuracy_of("marker")

    def accuracy_of(self, kind: str) -> float | None:
        """The largest of the routes' accuracies for symbols of `kind`
        ("marker", "line" or "bar"; drawing space units)."""
        a = [x for r in self.routes if (x := r.accuracy_of(kind)) is not None]
        return max(a) if a else None

    def copy_layout(self) -> tuple[frozenset[str], int, float] | None:
        """How its routes that draw invisible copies lay them out, combined:
        the orders seen (the copy "before" or "after" its visible parts) and
        how a copy is hidden ("alpha 0", "white on white"), the most visible
        parts, the largest size of the visible parts over the copy; None
        when no route measured it."""
        got = [r.copy_layout for r in self.routes if r.copy_layout is not None]
        if not got:
            return None
        return (frozenset(o for g in got for o in g[0]), max(g[1] for g in got), max(g[2] for g in got))

    @property
    def colour_tolerance(self) -> float | None:
        """Half the step of the coarsest colour decimals of its routes."""
        d = [r.colour_decimals for r in self.routes if r.colour_decimals is not None]
        return 0.5 * 10.0 ** -min(d) if d else None

    @property
    def coincident_pt(self) -> float | None:
        c = [r.coincident_pt for r in self.routes if r.coincident_pt]
        return max(c) if c else None

    def marker_offset(self, symbol: str) -> tuple[float, float] | None:
        """pdfgraph2csv's offset from the true point for markers of
        `symbol` (shares of the marker's size), when every route measured
        one and they agree within _OFFSET_AGREE; None otherwise."""
        got = []
        for r in self.routes:
            o = next(((x, y) for sym, x, y in r.marker_offsets if sym == symbol), None)
            if o is None:
                return None
            got.append(o)
        if not got or max(o[0] for o in got) - min(o[0] for o in got) > _OFFSET_AGREE or \
                max(o[1] for o in got) - min(o[1] for o in got) > _OFFSET_AGREE:
            return None
        return (exact_sum(o[0] for o in got) / len(got), exact_sum(o[1] for o in got) / len(got))

    def _likely(self, guess: str) -> tuple[Route, ...]:
        """The routes whose tick figures count for a graph: those of the
        program the drawing's style tells of (`guess`: styles.score_tool),
        where some are its; else all."""
        tools = _GUESSED_TOOLS.get(guess, ())
        return tuple(r for r in self.routes if r.tool in tools) or self.routes

    def tick_accuracy(self, scale: float, guess: str, seen: float = 0.0) -> float | None:
        """Twice how far, page points, the tick marks stand from the places
        of their values in a graph drawn at `scale` (page points a unit):
        of the routes the graph may have come by, the best one's - cairo
        writes the PDFs of bokeh's SVGs, their ticks on whole pixels, and of
        matplotlib's.  `seen`: how far off the graph's own ticks were seen to
        be, more than some of the routes would leave them (tick_figures):
        those did not draw it (nor, where that leaves none, did the program
        guessed).  None when a route was not measured, or none is left."""
        for routes in (self._likely(guess), self.routes):
            got = [r.tick_accuracy_pt / r.ctm_scale * scale for r in routes if r.tick_accuracy_pt is not None and r.ctm_scale]
            if len(got) < len(routes):
                return None
            if left := [t for t in got if t / 2 >= seen]:
                return min(left)
        return None

    def label_shift(self, row: str, font: str, guess: str) -> float | None:
        """The shift of the places taken from a row of labels ("x", "x45",
        "x90", "y") set in `font`, in sizes of the text: when every route the
        graph may have come by was measured so, in that font, and they agree
        within _SHIFT_AGREE; None otherwise."""
        # (a route measured before labels were says nothing where another of
        # its program does: matplotlib 3.6.3's beside 3.10.1's)
        # (nor does one that draws its text as shapes: these are set in a font)
        measured = {r.tool for r in self._likely(guess) if r.label_shifts}
        routes = [r for r in self._likely(guess) if (r.label_font if r.label_shifts else r.tool not in measured)]
        got = [v for r in routes if _face(r.label_font) == _face(font) for k, v in r.label_shifts if k == row]
        if not got or len(got) < len(routes) or max(got) - min(got) > _SHIFT_AGREE:
            return None
        return exact_sum(got) / len(got)

    def slant_shift(self, turn: float, font: str, guess: str) -> float | None:
        """The shift of labels turned by another angle than 45 or 90
        degrees, placed by their middles: that of labels on end times the
        angle's sine, where the one at 45 degrees is so (matplotlib: -0.742
        and -0.524 pt; at 30 degrees -0.37)."""
        on_end, at_45 = self.label_shift("x90", font, guess), self.label_shift("x45", font, guess)
        if on_end is None or at_45 is None or self.slanted_by_end(guess) or \
                abs(at_45 - on_end * math.sin(math.radians(45))) > _SHIFT_AGREE:
            return None
        return on_end * math.sin(math.radians(turn))

    def slanted_by_end(self, guess: str) -> bool:
        """Were the labels at 45 degrees placed by their ends when measured?"""
        return all(r.slanted_by_end for r in self._likely(guess) if r.label_shifts)

    @property
    def via(self) -> str:
        return next((r.via for r in self.routes if r.via), "")

    @property
    def tolerance_pt(self) -> float | None:
        t = [r.tolerance_pt for r in self.routes if r.tolerance_pt is not None]
        return max(t) if t else None

    def for_unit(self, unit: float | None) -> Profile | None:
        """The profile less the routes that could not have written numbers
        of `unit`; None when no route is left."""
        kept = tuple(r for r in self.routes if r.wrote(unit))
        if not kept:
            return None
        return self if len(kept) == len(self.routes) else Profile(self.creator, self.producer, kept)

    def resolution(self, res: float | None, scale: float | None, kind: str = "marker") -> float | None:
        """The page-space step a position drawn by this producer is good
        to, for numbers of resolution `res` (page points per unit of their
        last decimal) drawn at `scale` (page points per unit of the
        drawing space): the producer's accuracy carried to the page, and
        never finer than the numbers themselves; None when the scale is
        unknown, the producer could not have written such numbers, or its
        accuracy is under half their resolution (the numbers' resolution
        is then not the producer's, and the usual digits are kept)."""
        if not scale:
            return None
        p = self.for_unit(res / scale if res else None)
        acc = p.accuracy_of(kind) if p is not None else None
        if acc is None:
            return None
        step = acc * scale
        if res and step < _CONFIRM_FRAC * res:
            # (positions finer than the numbers that drew this symbol: the
            # numbers' resolution is not the producer's - a marker placed
            # by a whole-number matrix, say - and says nothing sure)
            return None
        return max(res or 0.0, step)

    def record(self) -> dict[str, Any]:
        """The profile for the JSON output (--habits, --internal)."""
        return {
            "producer": self.producer,
            "creator": self.creator or None,
            "routes": self.names,
            "tools": self.tools,
            "accuracy": float(f"{self.accuracy:.3g}") if self.accuracy else None,
            "tolerance_pt": self.tolerance_pt,
            "habits": sorted(self.habits),
            "measured": sorted({f"{r.machine}, {r.date}" for r in self.routes}),
            **({"via": self.via} if self.via else {}),
            **({"version_note": self.version_note} if self.version_note else {}),
        }


@dataclass(frozen=True)
class PostProcessor:
    """A program that rewrites PDFs (pdftocairo, Ghostscript ...) keeping the
    original Creator, as pdf-habits.sh measured it on one machine: the
    Producer it writes and the error it adds (page points)."""
    stage: str
    machine: str
    producer_re: re.Pattern[str]
    added_max_pt: float


@dataclass
class Producers:
    """A configuration file read: its routes and guess weights, and from
    its details file (when it is there) the post-processors and the
    fingerprint classifier."""
    path: str
    routes: list[Route] = field(default_factory=list)
    guess_weights: dict[str, float] = field(default_factory=dict)
    skipped: int = 0              # routes left out (no match, failed measurement)
    post_processors: list[PostProcessor] = field(default_factory=list)
    fingerprints: dict[str, Any] = field(default_factory=dict)   # machine -> naive Bayes record
    not_measured: list[tuple[str, str, str, str]] = field(default_factory=list)   # (machine, tool, route, status)
    _cache: dict[tuple[str, str], Profile | None] = field(default_factory=dict)

    def profile(self, creator: str | None, producer: str | None) -> Profile | None:
        """The profile of a Producer / Creator pair; None when the producer
        matches no route measured.  A PDF rewritten by a post-processor that
        keeps the original Creator (pdftocairo's "cairo" with "matplotlib
        v3.6"): the routes of that Creator, each with the error the
        post-processor adds (_through)."""
        c, p = (creator or "").strip(), (producer or "").strip()
        if not p:
            return None
        key = (c, p)
        if key not in self._cache:
            hit = tuple(r for r in self.routes if r.matches(c, p))
            if not hit and c:
                hit = self._through(c, p)
            self._cache[key] = _of_version(Profile(c, p, hit)) if hit else None
        return self._cache[key]

    def first_drew(self, creator: str, habit: str) -> bool:
        """Has the program named as Creator the habit, whatever rewrote its
        file since (Ghostscript, which keeps the Creator)?"""
        return bool(creator) and any(r.creator_re is not None and r.creator_re.search(creator) and habit in r.habits for r in self.routes)

    def coverage_note(self, creator: str | None, producer: str | None) -> str:
        """For a Producer / Creator pair that matches no route: the programs
        it names that pdf-habits.sh measured, with the routes of theirs it
        could not measure (not_measured) - a route left out is no route
        without habits; "" when it names none."""
        text = f" {creator or ''} {producer or ''} ".lower()
        tools = sorted({r.tool for r in self.routes} | {t for _m, t, _r, _s in self.not_measured})
        named = [t for t in tools if _names_tool(text, t)]
        if not named:
            return ""
        parts = []
        for t in named:
            done = sorted({r.name for r in self.routes if r.tool == t})
            missing = sorted({f"{rt} ({st})" for _m, tt, rt, st in self.not_measured if tt == t})
            parts.append(f"{t}: {len(done)} route{'s' if len(done) != 1 else ''} measured" +
                         (f", not measured: {', '.join(missing[:4])}{', ...' if len(missing) > 4 else ''}"
                          if missing else ""))
        return ("no measured route writes this Producer and Creator (" + "; ".join(parts) +
                "): read without producer habits")

    def _through(self, creator: str, producer: str) -> tuple[Route, ...]:
        for pp in self.post_processors:
            if not pp.producer_re.search(producer):
                continue
            orig = [r for r in self.routes if r.creator_re is not None and r.creator_re.search(creator)]
            if orig:
                return tuple(replace(r, name=f"{r.name} + {pp.stage}", via=pp.stage,
                                     error_pt=(r.error_pt or 0.0) + 2 * pp.added_max_pt,
                                     max_error_pt=(r.max_error_pt or 0.0) + pp.added_max_pt,
                                     tolerance_pt=max(r.tolerance_pt or 0.0, 1.5 * ((r.max_error_pt or 0.0) + pp.added_max_pt)),
                                     kind_accuracy=(), label_shifts=(),
                                     tick_accuracy_pt=None if r.tick_accuracy_pt is None else r.tick_accuracy_pt + 2 * pp.added_max_pt)
                             for r in orig)
        return ()


def _face(font: str) -> str:
    """A font's name, Computer Modern's and Latin Modern's less their design
    size: CMR8 and CMR10, LMRoman8-Regular and LMRoman10-Regular are one
    face, their digits as tall in sizes of the text."""
    return re.sub(r"^(CM[A-Z]+|LM[A-Za-z]+)\d+(?=-|$)", r"\1", font)


def _trimmed(pattern: str) -> str:
    """An expression for a string as pdfgraph2csv reads it, its ends
    trimmed (recorded.raw_info_string): dvipdfmx's Creator is written
    " TeX output 2026.01.01:0000", and pdf-habits.sh's expression for it
    starts "^\\ "."""
    return re.sub(r"(?:\\ )+\$$", "$", re.sub(r"^\^(?:\\ )+", "^", pattern))


def _route(name: str, machine: str, e: dict[str, Any]) -> Route | None:
    """One by_machine entry as a Route; None when it cannot be used."""
    m = e.get("match") or {}
    acc = e.get("accuracy") or {}
    meas = e.get("measured") or {}
    if not m.get("producer_regex"):
        return None                                  # a raster route: nothing to match
    try:
        prod = re.compile(_trimmed(m["producer_regex"]))
        cre = re.compile(_trimmed(m["creator_regex"])) if m.get("creator_regex") else None
    except re.error as err:
        raise ProducersError(f"route {name!r}: a bad regular expression ({err})") from None
    digits = acc.get("digits_kept_unit_axis")
    dk = (digits.get("x"), digits.get("y")) if isinstance(digits, dict) else (None, None)
    mx, med = _axis_max(acc.get("max_error_pt")), _axis_max(acc.get("median_error_pt"))
    if mx is None or med is None or None in dk:
        return None                                  # the measurement failed
    # the step the positions are good to: twice the largest error (a
    # rounding's step), unless a few markers far off make it larger than
    # four times the median error (the step a rounding's median gives)
    good_to = min(_ERROR_MAX_FACTOR * mx, _ERROR_MEDIAN_FACTOR * med)
    dec = acc.get("decimals_written")
    kinds = tuple(sorted((str(k), a / (_float(v.get("ctm_scale")) or 1.0))
                         for k, v in (acc.get("by_kind") or {}).items()
                         if isinstance(v, dict) and (a := _float(v.get("accuracy_pt"))) is not None))
    cdec = acc.get("colour_decimals")
    offs = tuple(sorted((str(k), float(v[0]), float(v[1])) for k, v in (acc.get("marker_offsets") or {}).items()
                        if isinstance(v, list) and len(v) >= 2 and all(_float(x) is not None for x in v[:2])))
    shifts = acc.get("label_shifts") or {}
    return Route(
        name=name, tool=str(e.get("tool") or name.split(" ")[0]), machine=machine,
        producer_re=prod, creator_re=cre,
        decimals=dec if isinstance(dec, int) and not isinstance(dec, bool) else None,
        step_pt=_float(acc.get("step_after_transforms_pt")), error_pt=good_to, max_error_pt=mx,
        tolerance_pt=_float(acc.get("tolerance_pt")),
        loss=tuple(str(x) for x in acc.get("loss") or ()),
        habits=frozenset(str(h) for h in e.get("habits") or () if not str(h).startswith("rule:")),
        digits_kept=(dk[0], dk[1]),
        tool_version=str(meas.get("tool_version") or ""), os=str(meas.get("os") or ""),
        date=str(meas.get("date") or ""),
        ctm_scale=_float(acc.get("ctm_scale")), kind_accuracy=kinds,
        colour_decimals=cdec if isinstance(cdec, int) and not isinstance(cdec, bool) else None,
        marker_offsets=offs,
        coincident_pt=_float((e.get("habit_limits") or {}).get("coincident_drawn_once_pt")),
        tick_accuracy_pt=_float(acc.get("tick_accuracy_pt")),
        label_shifts=tuple(sorted((str(k), x) for k, v in shifts.items() if (x := _float(v)) is not None)),
        label_font=str(shifts.get("font") or ""), slanted_by_end=shifts.get("x45_by") == "end")


def _parse_details(out: Producers, det: Any) -> None:
    """From the details file: the post-processors that keep the original
    Creator, and the fingerprint classifier of each machine."""
    if not isinstance(det, dict):
        return
    for _key, pp in sorted((det.get("post_processors") or {}).items()):
        for machine, e in sorted(((pp or {}).get("by_machine") or {}).items()):
            add = _float((e or {}).get("added_max_pt"))
            if e.get("creator") != "original kept" or not e.get("producer_regex") or add is None:
                continue
            try:
                out.post_processors.append(PostProcessor(str(e.get("stage") or ""), machine,
                                                         re.compile(e["producer_regex"]), add))
            except re.error:
                continue
    # (only a post-processor that writes a Producer of its own: one that
    # keeps the original's - qpdf, pikepdf - leaves the PDF matching its
    # original route, and says nothing of other Creators)
    own = {r.producer_re.pattern for r in out.routes}
    out.post_processors = [pp for pp in out.post_processors if pp.producer_re.pattern not in own]
    fp = (det.get("fingerprints") or {}).get("by_machine") or {}
    out.fingerprints = {m: c for m, c in fp.items() if isinstance(c, dict) and c.get("counts")}
    # (each route's strings, invisible-copy layout and robust error)
    prods = det.get("producers") or {}
    if isinstance(prods, dict):
        out.routes = [_with_details(r, ((prods.get(r.name) or {}).get("by_machine") or {}).get(r.machine))
                      for r in out.routes]
        # (a route drawn at another page scale - "... scale 2" - is written
        # as changes to its scale-1 route, without strings: its route's)
        base = {(r.name, r.machine): r for r in out.routes}
        out.routes = [replace(r, strings_seen=b.strings_seen)
                      if not r.strings_seen and (b := base.get((re.sub(r" scale [\d.]+$", "", r.name), r.machine)))
                      else r for r in out.routes]
    for machine, nm in sorted((det.get("not_measured") or {}).items()):
        for e in nm if isinstance(nm, list) else ():
            if isinstance(e, dict) and e.get("route"):
                out.not_measured.append((machine, str(e.get("tool") or str(e["route"]).split(" ")[0]),
                                         str(e["route"]), str(e.get("status") or "not measured")))


def _with_details(r: Route, e: Any) -> Route:
    """A route with what its details-file entry adds (unchanged when there is none)."""
    if not isinstance(e, dict):
        return r
    m = e.get("match") or {}
    seen = tuple(str(x) for k in ("producer_strings_seen", "creator_strings_seen")
                 for x in (m.get(k) or ()) if isinstance(x, str))
    if not seen and (e.get("measured") or {}).get("producer_string"):
        seen = (str(e["measured"]["producer_string"]),)
    layout = None
    ic = (e.get("habit_details") or {}).get(INVISIBLE_COPIES)
    if isinstance(ic, dict) and INVISIBLE_COPIES in r.habits:
        orders = tuple(sorted(set((ic.get("order_counts") or {}) or ([ic["order"]] if ic.get("order") else [])) |
                              set(ic.get("how") or {})))
        rng = ic.get("size_ratio_range") or [ic.get("size_ratio")]
        hi = max((x for x in rng if _float(x)), default=None)
        parts = ic.get("visible_parts")
        layout = (orders, parts if isinstance(parts, int) and not isinstance(parts, bool) else 0, float(hi or 0.0))
    rob = _axis_max({k: (v or {}).get("max") for k, v in ((e.get("accuracy") or {}).get("error_pt_without_outliers")
                                                          or {}).items() if k in ("x", "y")})
    return replace(r, strings_seen=seen, copy_layout=layout, robust_error_pt=rob)


def parse(data: Any, path: str = "") -> Producers:
    """A configuration (the JSON pdf-habits.sh writes) as Producers."""
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise ProducersError(f"not a pdf-habits configuration (no \"format\": \"{FORMAT}\")")
    ver = data.get("version")
    if not isinstance(ver, int) or ver > VERSION:
        raise ProducersError(f"version {ver!r} is not supported (this program reads version {VERSION})")
    out = Producers(path)
    prods = data.get("producers") or {}
    if not isinstance(prods, dict):
        raise ProducersError("\"producers\" is not an object")
    # (marker offsets of a configuration before revision 5 are not used:
    # pdf-habits.sh measured them without taking off the graph's own
    # offset, and its probes' first graph is read about 5% of a marker low
    # for every symbol - the triangles drawn there seemed to have an offset)
    old = not isinstance(data.get("revision"), int) or data["revision"] < OFFSETS_REVISION
    for name, p in sorted(prods.items()):
        for machine, e in sorted(((p or {}).get("by_machine") or {}).items()):
            r = _route(name, machine, e or {})
            if r is not None and old and r.marker_offsets:
                r = replace(r, marker_offsets=())
            if r is None:
                out.skipped += 1
            else:
                out.routes.append(r)
    # proposed evidence weights ("TOOL: why", digits as N; null: not judged)
    for k, w in sorted((data.get("guess_weights") or {}).items()):
        v = _float(w.get("proposed")) if isinstance(w, dict) else _float(w)
        if v is not None:
            out.guess_weights[k] = v
    return out


def load(path: str) -> Producers:
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except OSError as e:
        raise ProducersError(f"cannot read {path} ({e.strerror or e})") from None
    except ValueError as e:
        raise ProducersError(f"{path} is not JSON ({e})") from None
    try:
        out = parse(data, path)
    except ProducersError as e:
        raise ProducersError(f"{path}: {e}") from None
    # (the details file beside it, named by it: optional, and never an error)
    if isinstance(data.get("details"), str):
        try:
            with open(os.path.join(os.path.dirname(os.path.abspath(path)), data["details"]), encoding="utf-8") as f:
                _parse_details(out, json.load(f))
        except (OSError, ValueError):
            pass
    return out


_NONE = Producers("none")
_current: Producers | None = None


def configure(spec: str | None) -> Producers:
    """Choose the configuration for this run: a file's path, "none" (no
    profiles), or None for the default (PDFPOINTS_PRODUCERS, else the
    file shipped with the program).  Raises ProducersError for a file
    that cannot be used."""
    global _current
    spec = spec if spec is not None else os.environ.get(ENV) or BUNDLED
    _current = _NONE if spec.strip().lower() == "none" else load(spec)
    return _current


def install(producers: Producers) -> None:
    """Use `producers` as this run's configuration: the one the main
    process configured, given to a process that reads pages (--jobs)."""
    global _current
    _current = producers


def current() -> Producers:
    """The configuration of this run (the default, read on first use; a
    shipped file that cannot be read gives no profiles)."""
    global _current
    if _current is None:
        try:
            configure(None)
        except ProducersError:
            _current = _NONE
    assert _current is not None
    return _current


def profile(creator: str | None, producer: str | None) -> Profile | None:
    """The profile of a Producer / Creator pair under this run's configuration."""
    return current().profile(creator, producer)
