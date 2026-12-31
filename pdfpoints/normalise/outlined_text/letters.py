"""Words read letter by letter from the exact shapes of their glyphs
(letterforms): text converted to outlines keeps the glyphs of its font, so
a word is read when one font, size, direction and baseline fit every part
of it, spaces included.  Numbers are left to `digits`, which knows signs,
exponents and scales; this module reads names, titles and legends.
"""

from __future__ import annotations

import bisect
import collections
import math
import operator
import re
from collections.abc import Sequence
from collections.abc import Set as AbstractSet
from typing import TYPE_CHECKING, Callable, NamedTuple

from ...colours import is_grey
from ...geometry import (
    bbox_of,
    exact_sum,
    flatten_subpath,
    longer_side,
    median,
    shorter_side,
    subpath_bbox,
    union_box,
)
from ...letterforms import (
    Form,
    Moments,
    font_name,
    form_of,
    forms_like,
    moments,
    plain,
    turned,
)
from ...model import (
    QUARTERS,
    RGB,
    Box,
    PartKey,
    Path,
    Pt,
    Subpath,
    Text,
    above_0,
    up_of,
)
from ...parse import parse_number
from ...parts import parts_of
from ...spatial import SortedIndex
from ..occlusion import Cover, CoverIndex
from .common import CAP_HEIGHT
from .digits import text_item
from .glyphs import group_glyphs, merge_repeated
from .records import Glyph, Part, ReadWord

if TYPE_CHECKING:
    from ...page import Page

_LETTER_MAX_PT = 60.0     # a letter's part at most 60 pt across, as glyph_parts'
_LETTER_MIN_PT = 0.05     # and more than 0.05 pt
_PARTS_MAX = 30000        # pages of more shapes than that are drawings (2204.07073-010: 60 000)
_SIZE_TOL = 0.02          # the parts of a word: sizes within 2% (ggplot2's svg, 0a3fb792a0de: 0.4%)
_BASE_TOL_EMS = 0.03      # on one baseline within 0.03 em
_PLACE_TOL_EMS = 0.04     # the parts of one letter: one origin within 0.04 em
_KERN_EMS = 0.2           # a letter starts at most 0.2 em before the last one's advance ends
_MONO_GAP_EMS = 2.6       # but 2.6 em, four letters, in a font of one width (2355585.2355594-022: 2.4)
_MONO_RE = re.compile(r"Mono|Courier|CMTT|Typewriter", re.IGNORECASE)
_GAP_EMS = 0.75           # and at most 0.75 em after it: a line of words
_SPACE_EMS = 0.18         # a gap over 0.18 em is a space (0.25 to 0.33; 0a3fb792a0de, letters of 2.3 pt placed to 0.1 pt: 0.15)
_WORD_LETTERS = 3         # a line of three letters or more tells its font and size; shorter ones need such a line
_INDEXED_LETTERS = 8      # pellegrin2021-042: an index after a line of eight letters or more (20)
_INDEX_LOW = 0.05         # it reaches a twentieth of the size below the baseline or more (0.18)
_INDEX_LAP = 0.1          # and starts at its end or up to a tenth of the size before (0.03)
_GREEK = re.compile("[\u0391-\u03c9]")
_GREEK_BASE = 0.1         # pellegrin2021-042: on the word's baseline within a tenth of its size (0.0)
_GREEK_GAP = 0.6          # and up to 0.6 of it after its end (0.28)
_GREEK_SIZE = 0.2         # as large as it within 20% (another font's: 7%)
_LETTERED_RE = re.compile(r"\([a-z]\)")
_LETTERED_GLYPHS = 3      # its brackets and it, one shape each
_LETTERED_MIN = 2         # two different ones or more (pellegrin2021-042: 8)
_SHORT_CAPITALS = 2         # a short word of loosely matched letters: two capitals, no more, no fewer
_STRAY_EMS = 0.08         # an unread shape 0.08 em or more across in the line's way: another font's word, left unread
_LINE_LOW_EMS, _LINE_HIGH_EMS = 0.22, 0.75   # the line's way: from 0.22 em under the baseline to 0.75 over
_SIZE_MIN_PT, _SIZE_MAX_PT = 1.0, 100.0      # font sizes read
_NUMBER_CHARS = frozenset("0123456789.,-\u2212%")   # plain numbers (no exponents)
_INK_CHARS = frozenset("0123456789.-\u2212")   # those of digits' height and no lower
_NUMBER_GLYPHS = 2        # a number of two glyphs or more tells its size (dea158ee6072: "10.0")
_FONT_DIGITS = 3          # three different digits or more tell a font (tacl_a_00596-012: 0, 6 and 9)
_BOTH_WAYS = frozenset("01689")     # digits that are digits upside down: they tell nothing of turned text
_RAISED_REACH_EMS = 0.6   # no shape unread within 0.6 em of a number's ends: an exponent, a unit
_DIGIT_GAP_EMS = 0.35     # nor within 0.35 em of a number's: "1" stands apart (cellBiologyByTheNumbersJuly2015-255's "100": 0.23)
_POWER_LAP_EMS = 0.15     # an exponent starts from 0.15 em before the ten's end on,
_POWER_LOW_EMS, _POWER_HIGH_EMS = 0.4, 1.2   # its middle 0.4 to 1.2 em over the baseline (0.8)
_POWER_TEN_EMS = 0.8      # its ten's digits taller than 0.8 of the exponent's size (1.0)
_HYPHEN_EMS = (0.15, 0.45)       # a hyphen's length (Arial Bold's 0.27)
_HYPHEN_THICK_EMS = 0.17         # its thickness at most (0.14)
_HYPHEN_AT_EMS = (0.17, 0.4)     # and its height over the baseline (0.26)
_SLANT_SHARE = 0.2         # a slant is tried when a fifth of the sample are letters of one font at it
_SLANT_SAMPLE = 60        # each slant tried on 60 unread shapes or so
_SLANT_ABOVE = 1.5        # and half as many again as at the middle one of the slants (Fuchs_PhD-121: 1.3; 2355585.2355594-011: 27)
_MARK_SIZE = 0.06         # a bar or dot counts in the sizes within 6% of another letter's of its font (its area, rounded, tells the size to 5%)
_MARK_BASE_EMS = 0.1      # and on its baseline within 0.1 em (a line's own window: 0.06)
_ROUNDING_PT = 0.01       # coordinates written to 0.01 pt (dea158ee6072's names of 2.2 pt)
_END_GAP_EMS = 0.2        # no letter unread within 0.2 em of a word's ends ("Res po" of "Response", dea158ee6072)
_BESIDE_EMS = 0.5         # 2355585.2355594-011: a parallel name's baseline half a size off or more (0.94)
_LOOSE = 0.06             # another version of a font read already: its letters' moments within 9.5% (Myriad: 3.8%, a third moment 0.014 off)
_INK_AREA = (0.006, 0.35)  # a letter's part covers this much of its size squared (a full stop 0.01, "W" 0.25)
_LEAN_WEIGHT = 3.0         # third moments count three times (M 0.057 off, W 0.080; unweighted both 0.031)
_LOOSE_SIZES = 4          # by their areas at sizes within 4 steps of 2% of it (Myriad's "i" dot: 3)
_SLANTS = tuple(a for a in range(-85, 90, 5) if a)  # the slants of names tried on what no quarter turn reads


class _Hit(NamedTuple):
    glyph: int       # its number
    form: Form
    size: float      # the font size the part's area gives
    base: float      # the baseline, in the frame turned upright
    x: float         # the letter's origin along it


class _Line(NamedTuple):
    hits: list[_Hit]
    turn: int        # degrees: a quarter turn, or a name's slant (_SLANTS)
    text: str
    letters: int


def _glyphs(paths: Sequence[Path], covers: Sequence[Cover], *, page: Page | None) -> list[Glyph]:
    """Every filled shape in view that may be part of a letter, plain bars
    and dots too ("l", "i", "-")."""
    skip: set[int] = set()
    if page is not None and page.drawn.paths is paths:
        pt = parts_of(page)
        skip = pt.tile_paths | pt.ring_paths
    shapes: list[tuple[Path, int, Subpath]] = []
    for p in paths:
        if not p.fill or p.rebuilt or p.idx in skip:
            continue
        for k, sp in enumerate(p.subpaths):
            if sp.segs:
                b = subpath_bbox(sp)
                if _LETTER_MIN_PT < longer_side(b) <= _LETTER_MAX_PT and shorter_side(b) > 0:
                    shapes.append((p, k, sp))
        if len(shapes) > _PARTS_MAX:
            return []
    out = [Part(p.idx, k, poly, bbox_of(poly), p.fill_rgb) for p, k, sp in shapes for poly in (flatten_subpath(sp),)]
    # (those painted over looked for last: 460-201's 100 000 shapes under
    # as many boxes took a minute)
    if covers:
        cover_ix = CoverIndex(covers)
        out = [q for q in out if not cover_ix.over((q.box[0] + q.box[2]) / 2, (q.box[1] + q.box[3]) / 2, q.path)]
    return merge_repeated(group_glyphs(out))


def _lines(hits: list[_Hit], turn: int) -> list[_Line]:
    """The lines of text one font's hits make: of one size, on one
    baseline, letter after letter."""
    out: list[_Line] = []
    hits.sort(key=lambda h: h.size)
    k = 0
    while k < len(hits):
        # (the sizes in a run, each within 2% of the first)
        j = k
        while j < len(hits) and hits[j].size <= hits[k].size * (1 + 2 * _SIZE_TOL):
            j += 1
        group = hits[k:j]
        # (the window moves on by its first distinct size)
        n = k + 1
        while n < j and hits[n].size <= hits[k].size * (1 + _SIZE_TOL):
            n += 1
        k = n if j < len(hits) or n >= j else j
        size = group[len(group) // 2].size
        by_base = sorted(group, key=lambda h: h.base)
        i = 0
        while i < len(by_base):
            e = i
            while e < len(by_base) and by_base[e].base - by_base[i].base <= 2 * _BASE_TOL_EMS * size:
                e += 1
            if e - i > 1:
                out += _runs(by_base[i:e], size, turn)
            elif by_base[i].form.parts == 1:
                h = by_base[i]
                out.append(_Line([h], turn, h.form.char, int(h.form.char.isalpha())))
            # (the next window half a one on: a letter a little low, "r",
            # must not leave the word with those of a line just under it)
            half = i + 1
            while half < e and by_base[half].base - by_base[i].base <= _BASE_TOL_EMS * size:
                half += 1
            i = half if e < len(by_base) or half >= e else e
    return out


def _runs(row: list[_Hit], size: float, turn: int) -> list[_Line]:
    """The runs of whole letters of a row of hits along a baseline."""
    # (a letter of several parts is there when all are)
    whole: dict[tuple[str, int], list[_Hit]] = {}
    for h in row:
        whole.setdefault((h.form.char, round(h.x / (_PLACE_TOL_EMS * size))), []).append(h)
    letters: list[tuple[float, float, str, list[_Hit]]] = []        # (origin, end, character, parts)
    for (char, at), hs in whole.items():
        if hs[0].form.parts > 1:
            near = hs + whole.get((char, at + 1), [])
            parts = {h.form.part: h for h in near}
            if len(parts) < hs[0].form.parts or len({h.glyph for h in parts.values()}) < hs[0].form.parts:
                continue
            hs = list(parts.values())
        else:
            hs = hs[:1]
        letters.append((hs[0].x, hs[0].x + hs[0].form.advance * size, char, hs))
    letters.sort(key=lambda q: (q[0], -len(q[3])))
    # (letters of one width stand in columns, some left empty: "[003]-O3
    # B C." of 2355585.2355594-022)
    widest = _MONO_GAP_EMS if row and _MONO_RE.search(font_name(row[0].form.font)) else _GAP_EMS
    out: list[_Line] = []
    run: list[tuple[float, float, str, list[_Hit]]] = []
    used: set[int] = set()
    ells = {h.glyph for h in row if h.form.char == "l"}

    def close() -> None:
        if run:
            text = ""
            # (a bar after a small letter is "l", not "I")
            for k in range(1, len(run)):
                if run[k][2] == "I" and run[k - 1][2].islower() and run[k][0] - run[k - 1][1] <= _SPACE_EMS * size:
                    run[k] = (run[k][0], run[k][1], "l", run[k][3])
                # (nor the "1" it looks like as well: 1209.1411v2-013's
                # "Email", in a font whose 1 is near its l)
                if run[k][2] == "1" and run[k - 1][2].islower() and run[k][0] - run[k - 1][1] <= _SPACE_EMS * size and \
                        run[k][3][0].glyph in ells:
                    run[k] = (run[k][0], run[k][1], "l", run[k][3])
            for a, b in zip([None, *run], run):
                if a is not None and b[0] - a[1] > _SPACE_EMS * size:
                    text += " "
                text += b[2]
            out.append(_Line([h for q in run for h in q[3]], turn, text, sum(1 for q in run if q[2].isalpha())))
    for q in letters:
        if any(h.glyph in used for h in q[3]):
            continue                    # (its shape read already: "I" for "l")
        if run and not -_KERN_EMS * size <= q[0] - run[-1][1] <= widest * size:
            if q[0] - run[-1][1] < -_KERN_EMS * size:
                continue
            close()
            run = []
        run.append(q)
        used.update(h.glyph for h in q[3])
    close()
    return out


def _box(b: Box, c: float, s: float) -> Box:
    """A glyph's box in the frame turned by (c, s): exact for quarter
    turns, round it for slants."""
    xs = [x * c - y * s for x in (b[0], b[2]) for y in (b[1], b[3])]
    ys = [x * s + y * c for x in (b[0], b[2]) for y in (b[1], b[3])]
    return min(xs), min(ys), max(xs), max(ys)


_MARKS_MIN = 1000     # one shape a thousand times or more (PhysRevA.104.012214-007: 3135 discs)
_MARKS_SHARE = 0.33   # and a third of the page's shapes (0.45): no letter is ("e": an eighth)


_DOT_SOLID = 0.0075     # the determinant of a solid dot's second moments: a disc 0.0063, a square 0.0069 (rings and strokes: more)
_DOT_ROUND = 0.4        # its extents within this ratio (pg2c's violins-matplotlib-cairo-979b239bd3ae, dots 0.23 pt across set to 0.01 pt: 10 849 of 13 909)

_DOT_SAME = 0.02         # areas within 2% (outlined-fbar-ggplot2-pdf-aeb0: the points' 0.35 and the letters' 0.33 pt2)
_DOT_RARE = 0.01         # dots of a size fewer than one in a hundred have (0.004) are letters'

def _dot(m: Moments) -> bool:
    """A solid dot, about as wide as tall, whatever its outline."""
    return m[3] * m[5] - m[4] ** 2 <= _DOT_SOLID and min(m[3], m[5]) >= _DOT_ROUND * max(m[3], m[5])


def _without_marks(found: list[Moments | None]) -> list[Moments | None]:
    """The shapes' moments, those of one shape that makes a third of a
    page's shapes, a thousand or more, left out: a scatter's markers, each
    tried as a full stop beside every other (a minute on PhysRevA.104.
    012214-007).  So are solid dots of any outline that make as many: those
    of dotted lines, each outline rounded its own way (pg2c's violins-
    matplotlib-cairo-979b239bd3ae: 10 849 of 13 909, over four minutes)."""
    if len(found) < _MARKS_MIN:
        return found
    dots = [m is not None and _dot(m) for m in found]
    if dots.count(True) >= max(_MARKS_MIN, _MARKS_SHARE * len(found)):
        # (but not the few of a size of their own: the dots of "i" among the
        # squares of outlined-fbar-ggplot2-pdf-aeb0's points, 21 of 5304)
        sizes = SortedIndex([m[0] for m, dot in zip(found, dots) if m is not None and dot], key=lambda area: area)

        def common(area: float) -> bool:
            first, end = sizes.span(area / (1 + _DOT_SAME), area * (1 + _DOT_SAME))
            return end - first >= _DOT_RARE * len(sizes)
        return [None if dot and m is not None and common(m[0]) else m for m, dot in zip(found, dots)]
    kinds = [None if m is None else tuple(round(v, 2) for v in m[3:]) for m in found]
    most = collections.Counter(k for k in kinds if k is not None).most_common(1)
    if not most or most[0][1] < max(_MARKS_MIN, _MARKS_SHARE * len(found)):
        return found
    return [None if k == most[0][0] else m for m, k in zip(found, kinds)]


_TINTS_MIN = 100      # cheyette2024limited-010-12: flattened tints, a hundred colours or more (216)
_TINT_SHAPES = 20     # a colour of 20 shapes or more is judged (up to 765)
_TINT_SAMPLE = 40     # by 40 of them
_TINT_GREY_SHARE = 0.1  # a grey, as text often is, by a tenth of its sample (0.05; the page's black text 0.55)


def _without_tints(glyphs: list[Glyph], found: list[Moments | None]) -> list[Moments | None]:
    """The shapes' moments without those of the tints of a flattened
    drawing: on a page of a hundred colours or more, a colour of 20 shapes
    or more of which a sample is not letters of one font for a fifth of it
    (a grey: a tenth), level or turned by quarters (cheyette2024limited-010-12's
    second page: 11 000 slivers of see-through rings, half its time)."""
    of_colour: dict[RGB, list[int]] = {}
    for k, gl in enumerate(glyphs):
        if gl["rgb"] is not None:
            of_colour.setdefault(gl["rgb"], []).append(k)
    if len(of_colour) < _TINTS_MIN:
        return found
    out = list(found)
    for rgb, ks in of_colour.items():
        if len(ks) < _TINT_SHAPES:
            continue
        left = [k for k in ks if (m := found[k]) is not None and not plain(m)]
        sample = left[::max(1, len(left) // _TINT_SAMPLE)]
        most = 0
        for turn in QUARTERS:
            c, s = math.cos(math.radians(-turn)), math.sin(math.radians(-turn))
            fonts: collections.Counter[int] = collections.Counter()
            for k in sample:
                if (m := found[k]) is not None:
                    fonts.update({f.font for f in forms_like(turned(m, c, s), len(glyphs[k]["polys"]) - 1, _ROUNDING_PT / math.sqrt(m[0]))})
            most = max(most, max(fonts.values(), default=0))
        # (nor a colour of bars and dots alone: 600 white faces of rings)
        if not sample or most < (_TINT_GREY_SHARE if is_grey(rgb) else _SLANT_SHARE) * len(sample):
            for k in ks:
                out[k] = None
    return out


def read_letters(paths: Sequence[Path], covers: Sequence[Cover] = (), *, page: Page) -> list[tuple[list[Glyph], Text]]:
    """The words drawn as outlines that can be read letter by letter: [(the
    glyphs, the text item)].  Lines of three letters or more first, in the
    font that reads most of them; then shorter ones of the same fonts and
    sizes."""
    glyphs = _glyphs(paths, covers, page=page)
    if len(glyphs) < _WORD_LETTERS:
        return []
    found = _without_tints(glyphs, _without_marks([moments(gl["polys"]) for gl in glyphs]))
    taken: set[int] = set()
    good: set[tuple[int, int]] = set()       # (font, size in 2% steps) of the lines read
    out: list[tuple[list[Glyph], Text]] = []
    told: set[tuple[int, int]] = set()       # (font, direction) that numbers alone told
    out += _read(glyphs, found, QUARTERS, taken, good, told)
    if good and len(taken) < len(glyphs):
        # (the same words again in the fonts and sizes read, more loosely:
        # another version of a font draws some of its letters a little
        # otherwise - cellBiologyByTheNumbersJuly2015-255's Myriad, "a",
        # "e", "o" and "s" as in the template, "n", "p", "r" and "t" 4% off)
        out = _joined(out, _read(glyphs, found, QUARTERS, taken, good, told, loose=True))
    if len(taken) < len(glyphs):
        out += _read(glyphs, found, _slants(found, [len(gl["polys"]) - 1 for gl in glyphs], taken), taken, good, told)
    return out


_TURN_SHAPES_MAX = 4000   # a page's turn told by its outlined names on up to 4000 shapes (pdf-stress seed 21: a few hundred)


def quarter_words(paths: Sequence[Path]) -> list[Text]:
    """The words set as outlines level or turned by quarters, for the test
    of a page drawn turned (stages.setup.page_turn), which has only texts
    to go by."""
    if sum(len(p.subpaths) for p in paths if p.fill) > _TURN_SHAPES_MAX:
        return []
    glyphs = _glyphs(paths, (), page=None)
    if len(glyphs) < _WORD_LETTERS:
        return []
    return [t for _word, t in _read(glyphs, [moments(gl["polys"]) for gl in glyphs], QUARTERS, set(), set(), set())]


def _joined(first: list[tuple[list[Glyph], Text]], then: list[tuple[list[Glyph], Text]]) -> list[tuple[list[Glyph], Text]]:
    """The words read, those read later joined with one read first that
    they stand a space before or after on its line ("green" and "leaves")."""
    out = list(first)
    for word, t in then:
        n = math.dist(t.p0, t.p1)
        for i, (w, o) in enumerate(out):
            if n <= 0 or t.value is not None or o.value is not None or parse_number(t.text) is not None or \
                    parse_number(o.text) is not None or abs(o.size - t.size) > 2 * _SIZE_TOL * t.size or o.rgb != t.rgb:
                continue
            a, b = (t, o) if math.dist(t.p1, o.p0) < math.dist(o.p1, t.p0) else (o, t)
            gap = math.dist(a.p1, b.p0)
            off = abs((b.p1[0] - a.p0[0]) * (t.p1[1] - t.p0[1]) - (b.p1[1] - a.p0[1]) * (t.p1[0] - t.p0[0])) / n
            if _SPACE_EMS * t.size < gap <= _GAP_EMS * t.size and off <= 2 * _BASE_TOL_EMS * t.size:
                out[i] = (w + word, Text(text=f"{a.text} {b.text}", p0=a.p0, p1=b.p1, up=a.up, size=a.size,
                                         idx=min(a.idx, b.idx), rgb=a.rgb, outlined=True))
                break
        else:
            out.append((word, t))
    return out


def _hits(found: list[Moments | None], holes: list[int], turn: int, taken: set[int],
          known: dict[tuple[float, ...], list[Form]],
          near: set[tuple[int, int]] | None = None) -> dict[int, list[_Hit]]:
    """The letters each shape may be in the frame turned so that text
    running `turn` degrees up reads level, by font.  Bars, dots and rings
    only in fonts that some other shape speaks for.  `known`: the answers
    by the shape's moments, rounded (a page sets a letter many times).
    `near`: only letters of these fonts and sizes, the likest one of each
    font, matched more loosely."""
    c, s = math.cos(math.radians(-turn)), math.sin(math.radians(-turn))
    by_font: dict[int, list[_Hit]] = collections.defaultdict(list)
    marks: list[int] = []
    on_lines: dict[tuple[int, int], list[float]] = {}      # (font, size step) -> the baselines of its letters
    least = most = 0.0
    sizes_of: dict[int, list[float]] = collections.defaultdict(list)      # (the sizes each font was read at)
    around: set[tuple[int, int]] = set()          # (and those near enough to them)
    if near:
        for font, k in near:
            sizes_of[font].append(math.exp(k * _SIZE_TOL))
            around.update((font, k + d) for d in range(-_LOOSE_SIZES, _LOOSE_SIZES + 1))
        sizes = [math.exp(k * _SIZE_TOL) for _font, k in near]
        least, most = _INK_AREA[0] * min(sizes) ** 2, _INK_AREA[1] * max(sizes) ** 2

    def add(k: int, m: Moments, only: set[int] | None) -> None:
        up = turned(m, c, s)
        fine = _ROUNDING_PT / math.sqrt(m[0]) + (_LOOSE if near is not None else 0.0)
        key = (holes[k], round(fine, 2), *(round(v, 3) for v in up[3:]))
        forms = known.get(key)
        if forms is None:
            forms = known[key] = forms_like(up, holes[k], fine)
        if near is not None:
            # (one shape near "M" and "W" both, the font's own "M" too
            # narrow: the letter it is nearest in any font - AnalAppType-
            # DomainProductivity-133's "MS" of 6.7 pt read "WS")
            mw = min((f for f in forms if f.char in "MW"), key=lambda f: _unlike(up, f), default=None)
            forms = _likest(up, forms, around)
            if mw is not None:
                forms = [g for f in forms if (g := f if f.char not in "MW" else form_of(f.font, mw.char)) is not None]
        for f in forms:
            if only is None or f.font in only:
                size = math.sqrt(up[0] / f.m[0])
                if near is not None:
                    # (at the size the font was read at: a stem's area, its
                    # width rounded, tells the size to 5% only)
                    read = size
                    size = min(sizes_of[f.font], key=lambda z: abs(z - read))
                if not _SIZE_MIN_PT <= size <= _SIZE_MAX_PT:
                    continue
                base = up[2] - f.m[2] * size
                if only is None or near is not None or _on_line(on_lines.get((f.font, _size_step(size))), base, size):
                    by_font[f.font].append(_Hit(k, f, size, base, up[1] - f.m[1] * size))
    for k, m in enumerate(found):
        if m is None or k in taken:
            continue
        # (too small or too large for a letter of the sizes read)
        if near is not None and not least <= m[0] <= most:
            continue
        if plain(m):
            marks.append(k)
        else:
            add(k, m, None)
    fonts = set(by_font)
    # (and on the baselines of those shapes, in their sizes: 18 430 slices of clip art, each a
    # bar in 45 fonts, made 640 000 hits a turn of 2000_005_001_13754-022)
    for hits in by_font.values():
        for h in hits:
            k = _size_step(h.size)
            for near_k in (k - 1, k, k + 1):
                on_lines.setdefault((h.form.font, near_k), []).append(h.base)
    for bases in on_lines.values():
        bases.sort()
    if fonts:
        for k in marks:
            if (mk := found[k]) is not None:
                add(k, mk, fonts)
    return by_font


def _size_step(size: float) -> int:
    """A size, in steps of _MARK_SIZE."""
    return round(math.log(size) / _MARK_SIZE)


def _on_line(bases: list[float] | None, base: float, size: float) -> bool:
    """Does a letter of about this size stand on this baseline (`bases`:
    those of its font and size, in order)?"""
    if bases is None:
        return False
    i = bisect.bisect_left(bases, base - _MARK_BASE_EMS * size)
    return i < len(bases) and bases[i] <= base + _MARK_BASE_EMS * size


def _centres(good: set[tuple[int, int]]) -> set[tuple[int, int]]:
    """The middle one of each run of sizes (in 2% steps) of a font."""
    out: set[tuple[int, int]] = set()
    run: list[tuple[int, int]] = []
    for g in [*sorted(good), None]:
        if run and (g is None or g[0] != run[-1][0] or g[1] > run[-1][1] + 1):
            out.add(run[len(run) // 2])
            run = []
        if g is not None:
            run.append(g)
    return out


def _unlike(m: Moments, f: Form) -> float:
    """How far a shape's moments are from a form's."""
    return exact_sum(abs(a - b) for a, b in zip(m[3:6], f.m[3:6])) + _LEAN_WEIGHT * exact_sum(abs(a - b) for a, b in zip(m[6:], f.m[6:]))


def _likest(m: Moments, forms: list[Form], around: set[tuple[int, int]]) -> list[Form]:
    """The form of each font likest a shape, among those whose size is
    near one that font has been read at (`around`: fonts and sizes)."""
    best: dict[tuple[int, int, str], tuple[float, Form]] = {}
    for f in forms:
        k = round(math.log(math.sqrt(m[0] / f.m[0])) / _SIZE_TOL)
        if (f.font, k) in around:
            # (how a letter leans tells more than its proportions: a wide "M"
            # as near a "W" else - AnalAppTypeDomainProductivity-133)
            off = _unlike(m, f)
            # (bars and dots all: where they stand on the line tells "l",
            # "I" and the stem of "i" apart)
            slot = (f.font, f.parts, f.char if plain(m) else "")
            if slot not in best or off < best[slot][0]:
                best[slot] = (off, f)
    return [f for _off, f in best.values()]


def _slants(found: list[Moments | None], holes: list[int], taken: set[int]) -> list[int]:
    """The slants some of the unread shapes are letters at: tried on a
    sample of them, three of one font at least and a fifth of it (thousands
    of slivers of flattened rings look like a letter or two at any slant:
    cheyette2024limited-011, 11 000 shapes, two minutes), and more than at
    most slants: arrowheads and round corners pass for letters at every
    one alike (Fuchs_PhD-121's flow chart, 9 to 13 of 40 at each of the 34:
    a gigabyte of lines; names set at 50 degrees, 27 of 66 and no more
    than 5 elsewhere)."""
    left = [k for k, m in enumerate(found) if m is not None and k not in taken and not plain(m)]
    sample = left[::max(1, len(left) // _SLANT_SAMPLE)]
    votes: dict[int, int] = {}
    for turn in _SLANTS:
        c, s = math.cos(math.radians(-turn)), math.sin(math.radians(-turn))
        fonts: collections.Counter[int] = collections.Counter()
        for k in sample:
            m = found[k]
            assert m is not None
            fonts.update({f.font for f in forms_like(turned(m, c, s), holes[k], _ROUNDING_PT / math.sqrt(m[0]))})
        votes[turn] = max(fonts.values(), default=0)
    least = max(min(_WORD_LETTERS, len(sample)), _SLANT_SHARE * len(sample), _SLANT_ABOVE * median(list(votes.values())))
    return [turn for turn, n in votes.items() if 0 < n >= least]


def _turned_box(gl: Glyph, turn: int) -> Box:
    """The box of a shape in the frame its line reads level in."""
    c, s = math.cos(math.radians(-turn)), math.sin(math.radians(-turn))
    pts = [(x * c - y * s, x * s + y * c) for poly in gl["polys"] for x, y in poly]
    return min(x for x, _y in pts), min(y for _x, y in pts), max(x for x, _y in pts), max(y for _x, y in pts)


def _hyphen(b: Box, base: float, size: float) -> bool:
    """A level bar at the height of a hyphen, of its length."""
    return _HYPHEN_EMS[0] * size <= b[2] - b[0] <= _HYPHEN_EMS[1] * size and b[3] - b[1] <= _HYPHEN_THICK_EMS * size and \
        _HYPHEN_AT_EMS[0] * size <= 0.5 * (b[1] + b[3]) - base <= _HYPHEN_AT_EMS[1] * size


def _with_hyphens(ln: _Line, bars: list[Box], size: float) -> str:
    """A line's text with the bars between its letters as hyphens (Arial
    Bold's, not among the shapes known: s10664-023-10339-2-027's
    "Characteristic-1")."""
    chars = [(h.x, h.x + h.form.advance * size, h.form.char) for h in ln.hits if h.form.part == 0]
    chars += [(b[0], b[2], "-") for b in bars]
    chars.sort()
    text = ""
    for k, (x0, _x1, ch) in enumerate(chars):
        if k and x0 - chars[k - 1][1] > _SPACE_EMS * size:
            text += " "
        elif ch == "I" and k and chars[k - 1][2].islower():
            ch = "l"
        text += ch
    return text


_VALUED_RE = re.compile(r"[^\W\d_] ?= ?\d[\d.]\d[\d.]*")
_NUMBERED_RE = re.compile(r"([A-Za-z]{1,2})\d{1,3}")   # "P12"
_NUMBERED_MIN = 2   # two of them or more (e4f15d91ae45: 12; 9ec64a6328da: 2)


_NAME_LETTERS = 4        # words of four letters or more are names of their own (apiace-msr2024-apistic-007: 9; not 2355585.2355594-022's "-O3 A C.")


def _take_short(short: list[_Line], good: set[tuple[int, int]], take: Callable[[_Line], None]) -> None:
    """Take the lines too short to tell their font and size alone, by the
    words read (`good`: their fonts and sizes) or by others alike."""
    # (or a letter or two with a number, two or more alike in one size:
    # pdf-stress seed 21's e4f15d91ae45, strips "P1" to "P12")
    alike: dict[tuple[int, str], int] = {}
    fonts_read = {f for f, _k in good}

    def series_key(ln: _Line) -> tuple[int, str] | None:
        m = _NUMBERED_RE.fullmatch(ln.text)
        return (round(math.log(ln.hits[0].size) / _SIZE_TOL), m.group(1)) if m and ln.hits[0].form.font in fonts_read else None
    for ln in short:
        if (at := series_key(ln)) is not None:
            alike[at] = alike.get(at, 0) + 1
    valued = collections.Counter(ln.hits[0].form.font for ln in short if _VALUED_RE.fullmatch(ln.text))
    for ln in short:
        if (at := series_key(ln)) is not None and alike[at] >= _NUMBERED_MIN:
            take(ln)
            continue
        # (a letter, "=" and a number of three glyphs or more, two such or
        # more in one font, need no longer word: 1707.08356v2-018's legend
        # "k=0.02", "k=0.17", "k=0.63")
        if _VALUED_RE.fullmatch(ln.text) and valued[ln.hits[0].form.font] >= _NUMBERED_MIN:
            take(ln)
            continue
        k = round(math.log(ln.hits[0].size) / _SIZE_TOL)
        if any((ln.hits[0].form.font, k + d) in good for d in (-1, 0, 1)) and \
                (parse_number(ln.text) is None or len(ln.hits) >= _NUMBER_GLYPHS + 1):
            take(ln)


def _fonts_of_numbers(lines: list[_Line], taken: set[int]) -> set[tuple[int, int]]:
    """The fonts that numbers alone tell, each with the direction told, on a
    page without a name in them: enough different digits of one font, one size and one direction, each
    the exact shape (2401.02772-027: the only words are "log2(k)" in two
    fonts, and "6" was left to the digit reader, which read "9").  No digit
    of one known font is another digit of any other, and none has letters
    like two digits of another; but upside down 6 and 9 are each other."""
    digits: dict[tuple[int, int, int], set[str]] = {}
    for ln in lines:
        if ln.turn in QUARTERS and not ln.letters and set(ln.text) <= _NUMBER_CHARS and parse_number(ln.text) is not None and \
                not any(h.glyph in taken for h in ln.hits):
            step = round(math.log(ln.hits[0].size) / _SIZE_TOL)
            for d in (-1, 0, 1):
                digits.setdefault((ln.hits[0].form.font, step + d, ln.turn), set()).update(
                    ch for ch in ln.text if ch.isdigit() and (ln.turn == 0 or ch not in _BOTH_WAYS))
    return {(font, turn) for (font, _step, turn), seen in digits.items() if len(seen) >= _FONT_DIGITS}


def _read(glyphs: list[Glyph], found: list[Moments | None], turns: Sequence[int], taken: set[int],
          good: set[tuple[int, int]], told: set[tuple[int, int]], *, loose: bool = False) -> list[tuple[list[Glyph], Text]]:
    lines: list[_Line] = []
    frames: dict[int, dict[int, Box]] = {}
    holes = [len(gl["polys"]) - 1 for gl in glyphs]
    known: dict[tuple[float, ...], list[Form]] = {}
    letter_at: dict[tuple[int, int, int], str] = {}      # (turn, glyph, font) -> the letter it would be
    for turn in turns:
        by_font = _hits(found, holes, turn, taken, known, _centres(good) if loose else None)
        if not by_font:
            continue
        c, s = math.cos(math.radians(-turn)), math.sin(math.radians(-turn))
        boxes = {k: _box(gl["box"], c, s) for k, gl in enumerate(glyphs) if k not in taken}
        frames[turn] = boxes
        for hits in by_font.values():
            # (the letters of a line are of one colour: the thousand tints of
            # flattened rings, all tried together, took 18 s on
            # cheyette2024limited-010-12's second page)
            of_colour: dict[RGB | None, list[_Hit]] = {}
            for h in hits:
                of_colour.setdefault(glyphs[h.glyph]["rgb"], []).append(h)
            for same in of_colour.values():
                lines += _lines(same, turn)
            letter_at.update({(turn, h.glyph, h.form.font): h.form.char for h in hits if h.form.parts == 1})
    lines.sort(key=lambda ln: (-len(ln.hits), abs(ln.turn)))
    out: list[tuple[list[Glyph], Text]] = []
    # (the letters of slanted names set closer than they are tall, each in
    # the way of its neighbours' lines: 2355585.2355594-011's 32 programs at
    # 50 degrees, "rijndael_d" across the line of "blowfish_e")
    beside: dict[int, list[tuple[int, int, float, float]]] = collections.defaultdict(list)
    for ln in lines:
        if ln.turn not in QUARTERS and ln.letters >= _WORD_LETTERS:
            z, foot = median(h.size for h in ln.hits), median(h.base for h in ln.hits)
            for h in ln.hits:
                beside[h.glyph].append((ln.turn, h.form.font, z, foot))

    def take(ln: _Line, reach: Pt = _RAISED_REACH_EMS, *, alone: bool = False) -> None:
        mine = {h.glyph for h in ln.hits}
        if mine & taken:
            return
        size, base = median(h.size for h in ln.hits), median(h.base for h in ln.hits)
        x0, x1 = min(h.x for h in ln.hits), max(h.x + h.form.advance * size for h in ln.hits)
        low, high = base - _LINE_LOW_EMS * size, base + _LINE_HIGH_EMS * size
        # (no shape of the word's colour unread among its letters: a word
        # of another font, a few of whose letters look alike)
        rgb = glyphs[ln.hits[0].glyph]["rgb"]
        gap = _END_GAP_EMS if ln.letters else _DIGIT_GAP_EMS
        bars: list[int] = []
        index: list[tuple[int, str]] = []
        for k, b in frames[ln.turn].items():
            if not alone and k not in mine and glyphs[k]["rgb"] == rgb and longer_side(b) >= _STRAY_EMS * size and \
                    b[2] >= x0 - gap * size and b[0] <= x1 + gap * size and \
                    x0 - reach * size <= 0.5 * (b[0] + b[2]) <= x1 + reach * size and \
                    low <= 0.5 * (b[1] + b[3]) <= high and b[3] - b[1] <= size:
                if any(turn == ln.turn and font == ln.hits[0].form.font and abs(z - size) <= _SIZE_TOL * size and
                       abs(foot - base) >= _BESIDE_EMS * size for turn, font, z, foot in beside.get(k, ())):
                    continue
                # (aslant, by its own points: the box round it is square -
                # 1-s2.0-S2001037021003627-main page 4's "Mini-Disc")
                if ln.letters and k not in taken and x0 < b[0] and b[2] < x1 and \
                        _hyphen(b if ln.turn in QUARTERS else _turned_box(glyphs[k], ln.turn), base, size):
                    bars.append(k)
                    continue
                # (the index of its last letter, lower than the line: the same
                # PDF's "Number of left clicks c" and its "L")
                below = letter_at.get((ln.turn, k, ln.hits[0].form.font))
                if below is not None and ln.letters >= _INDEXED_LETTERS and not index and k not in taken and \
                        b[0] >= x1 - _INDEX_LAP * size and b[1] <= base - _INDEX_LOW * size:
                    index = [(k, below)]
                    continue
                return
            # (nor, by a number, a power's exponent over its end or the ten
            # below its start: 1209.1411v2-013's "10" and "-6")
            if not ln.letters and k not in mine and glyphs[k]["rgb"] == rgb and \
                    (0 <= b[0] - x1 + _POWER_LAP_EMS * size <= reach * size and
                     base + _POWER_LOW_EMS * size <= 0.5 * (b[1] + b[3]) <= base + _POWER_HIGH_EMS * size or
                     0 <= x0 - b[2] + _POWER_LAP_EMS * size <= reach * size and
                     base - _POWER_HIGH_EMS * size <= 0.5 * (b[1] + b[3]) <= base - _POWER_LOW_EMS * size + b[3] - b[1] and
                     b[3] - b[1] > _POWER_TEN_EMS * size):
                return
        if bars:
            ln = ln._replace(text=_with_hyphens(ln, [frames[ln.turn][k] if ln.turn in QUARTERS else _turned_box(glyphs[k], ln.turn) for k in bars], size))
            mine |= set(bars)
        if index:
            ln = ln._replace(text=ln.text + index[0][1])
            mine.add(index[0][0])
        c, s = math.cos(math.radians(ln.turn)), math.sin(math.radians(ln.turn))

        def back(x: float, y: float) -> tuple[float, float]:
            return x * c - y * s, x * s + y * c
        p0, p1, top = back(x0, base), back(x1, base), back(x0, base + CAP_HEIGHT * size)
        text = Text(text=ln.text, p0=p0, p1=p1, up=(top[0] - p0[0], top[1] - p0[1]), size=above_0(size),
                    idx=min(glyphs[k]["path"] for k in mine), rgb=rgb, outlined=True)
        letters = [ch for ch in ln.text if not ch.isspace()]
        if ln.turn == 0 and len(letters) == len(ln.hits) < len(ln.text) and all(len(w) >= _NAME_LETTERS for w in ln.text.split()):
            # (words of a level line, each letter's place kept: two names set
            # close under neighbouring ticks are told apart by them -
            # apiace-msr2024-apistic-007's "SwaggerHub APIs.Guru")
            text.glyphs = [(ch, back(h.x, base), back(h.x + h.form.advance * size, base))
                           for ch, h in zip(letters, sorted(ln.hits, key=lambda h: h.x))]
        quarter = next((q for q in QUARTERS if q == ln.turn), None)
        if not ln.letters and quarter is not None and set(ln.text) <= _INK_CHARS:
            # (a number is placed by its ink, as those the digit reader
            # reads: the middles of labels without ticks are the scale)
            ink = [frames[ln.turn][k] for k in mine]
            text = text_item([glyphs[k] for k in sorted(mine)], quarter, ln.text,
                             union_box(ink))
        out.append(([glyphs[k] for k in sorted(mine)], text))
        taken.update(mine)
        good.add((ln.hits[0].form.font, round(math.log(size) / _SIZE_TOL)))
    short: list[_Line] = []
    for ln in lines:
        # (or two letters after or before two digits: "50ms", cheyette2024limited-008)
        if ln.letters >= _WORD_LETTERS and len(set(ln.text)) >= _WORD_LETTERS or \
                ln.letters >= 2 and sum(ch.isalnum() for ch in ln.text) >= _WORD_LETTERS + 1 and \
                len(set(ln.text)) >= _WORD_LETTERS:
            take(ln)
        elif ln.letters and (not loose or ln.letters == len(ln.hits) == len(set(ln.text)) == _SHORT_CAPITALS and ln.text.isupper()):
            # (matched loosely, two capitals only: "MS" among "AIS", "ENG"
            # and "RT", its M another version's - AnalAppTypeDomain-
            # Productivity-078)
            short.append(ln)
    _take_short(short, good, take)
    # (panels' letters, "(a)" and "(b)", two or more of one font and size:
    # a letter between brackets on its baseline - pellegrin2021-042)
    lettered: dict[tuple[int, int], list[_Line]] = {}
    for ln in lines:
        if not loose and ln.turn == 0 and len(ln.hits) == _LETTERED_GLYPHS and _LETTERED_RE.fullmatch(ln.text.replace(" ", "")):
            lettered.setdefault((ln.hits[0].form.font, round(math.log(ln.hits[0].size) / _SIZE_TOL)), []).append(ln._replace(text=ln.text.replace(" ", "")))
    for key, group in lettered.items():
        near = [ln for d in (-1, 0, 1) for ln in lettered.get((key[0], key[1] + d), [])]
        if len({ln.text for ln in near}) >= _LETTERED_MIN:
            for ln in group:
                take(ln)
    # (a Greek letter of the Symbol font after a word on its baseline, no
    # letter or digit of any other font like it: gnuplot's "Duration δ(sec)"
    # and "key strokes κ", the same PDF)
    if not loose:
        single: dict[tuple[int, int], list[_Line]] = {}
        for ln in lines:
            if len(ln.hits) == 1 and ln.hits[0].glyph not in taken:
                single.setdefault((ln.turn, ln.hits[0].glyph), []).append(ln)
        words = [(t, t.size) for _g, t in out if len(t.text) >= _WORD_LETTERS]
        for (turn, _k), alike in single.items():
            h = alike[0].hits[0]
            if turn == 0 and _GREEK.fullmatch(alike[0].text) and all(ln.text == alike[0].text for ln in alike) and \
                    any(abs(t.p0[1] - h.base) <= _GREEK_BASE * z and 0 <= h.x - t.p1[0] <= _GREEK_GAP * z and
                        abs(h.size - z) <= _GREEK_SIZE * z for t, z in words):
                take(alike[0], alone=True)
    # (numbers in the fonts of the names read: the short ones of a size a
    # longer one has)
    fonts = {f for f, _k in good}
    if not loose:
        told |= {(font, turn) for font, turn in _fonts_of_numbers(lines, taken) if font not in fonts}
    fonts -= {font for font, _turn in told}
    sizes: set[tuple[int, int]] = set()
    for ln in lines:
        key = (ln.hits[0].form.font, round(math.log(ln.hits[0].size) / _SIZE_TOL))
        # (a font told by numbers is told for their direction: "650" upside
        # down is "059", stress-wk-plot-over-names)
        if key[0] not in fonts and (key[0], ln.turn) not in told or ln.letters or not set(ln.text) <= _NUMBER_CHARS or parse_number(ln.text) is None:
            continue
        # (turned, "6" is "9" the other way up: such digits alone are left to
        # the digit reader, which looks at the labels beside them -
        # Derex_Mesoudi_TICS_2020-003's right scale, read downwards)
        if ln.turn in (90, -90, 180) and set(ln.text) <= set("0689"):
            continue
        # (a slanted one, of the font and size of a line read: pdf-stress
        # seed 21's faed5000789b, x labels "0" to "6" at 60 degrees)
        if len(ln.hits) >= _NUMBER_GLYPHS or any((key[0], key[1] + d) in sizes for d in (-1, 0, 1)) or \
                ln.turn not in QUARTERS and any((key[0], key[1] + d) in good for d in (-1, 0, 1)):
            n = len(out)
            take(ln)
            if len(out) > n:
                sizes.add(key)
    return out


def members(words: list[tuple[list[Glyph], Text]]) -> set[PartKey]:
    """The contours of the words read."""
    return {m for word, _t in words for gl in word for m in gl["members"]}


_EQ_GAP_EMS = 0.6         # "=" and the variable each within 0.6 of a size of what follows (2105.11679-003: 0.3)
_EQ_LONG_EMS = (0.35, 0.8)  # the bars of "=": 0.35 to 0.8 of a size long (0.51)
_EQ_TALL_EMS = 0.4        # both within 0.4 of a size (0.23)
_VAR_SIZE_FRAC = 0.1      # the variable at the number's size within 10%
_VAR_LOOSE = 0.05         # a symbol font's own theta, 5% off the one known (yang2010-002)
_VAR_BASE_EMS = 0.12      # on its baseline within 0.12 of a size
_LEVEL_PT = 0.01          # level: its up direction within 0.01 pt of upright
_DECIMALS_GAP_EMS = 0.3   # the decimals after "0.": within 0.3 of a size (0.19)
_ONE_POINT_EMS = 0.4      # the point after a "1": within 0.4 of a size (6fdfc5dba092: 0.33)


def variable_values(texts: list[Text], glyphs: Sequence[Glyph], set_texts: list[Text]) -> tuple[list[Text], list[Glyph]]:
    """Numbers drawn as outlines with "=" and one letter before them read
    as one text, "r = 0.12", no number: a note that names what it stands by
    (2105.11679-003's two lines).  A number cut after its decimal point
    ("0." and "12"), or between a 1, narrow in its place, and the point
    ("1" and ".5": pdf-stress seed 23's 6fdfc5dba092), is put together first.  A letter set as text (`set_texts`)
    before the "=" is taken from there, and a letter drawn before an "=" set
    as text goes to that text (yang2010-002's legend: "Adolescents (", an
    outlined theta, "= 0.1)").  Level text only.  Returns the texts and the glyphs taken."""
    level = [t for t in texts if t.up is not None and abs(t.up[0]) < _LEVEL_PT and t.up[1] > 0 and
             parse_number(t.text) is not None]
    gone: set[int] = set()
    new: dict[int, Text] = {}

    def joined(x0: float, last: Text, text: str) -> Text:
        u = last.copy()
        u.text, u.p0 = text, (x0, last.p0[1])
        return u
    for a in level:
        for b in level:
            whole, rest = a.text.strip(), b.text.strip()
            if (re.fullmatch(r"\d+\.", whole) and rest.isdigit() and b.p0[0] - a.p1[0] <= _DECIMALS_GAP_EMS * a.size or
                    whole.endswith("1") and re.fullmatch(r"\.\d+", rest) and b.p0[0] - a.p1[0] <= _ONE_POINT_EMS * a.size) and \
                    abs(b.size - a.size) <= _VAR_SIZE_FRAC * a.size and 0 <= b.p0[0] - a.p1[0] and \
                    abs(b.p0[1] - a.p0[1]) <= _VAR_BASE_EMS * a.size:
                new[id(b)] = joined(a.p0[0], b, a.text.strip() + b.text.strip())
                gone.add(id(a))
    taken: list[Glyph] = []
    known: dict[tuple[float, ...], list[Form]] = {}
    by_end = SortedIndex(enumerate(glyphs), key=lambda q: q[1]["box"][2])

    def letter(g: Glyph, s: float, base: float) -> str:
        """The letter a glyph is, of a number's size and on its line, or ""."""
        hits = [h for hs in _hits([moments(g["polys"])], [len(g["polys"]) - 1], 0, set(), known).values() for h in hs
                if h.form.char.isalpha() and h.form.parts == 1 and abs(h.size - s) <= _VAR_SIZE_FRAC * s and
                abs(h.base - base) <= _VAR_BASE_EMS * s]
        return collections.Counter(h.form.char for h in hits).most_common(1)[0][0] if hits else ""
    for k, q in enumerate(set_texts):
        if q.text.startswith("=") and q.up is not None and abs(q.up[0]) < _LEVEL_PT and q.up[1] > 0:
            near = [g for _n, g in by_end.between(q.p0[0] - _EQ_GAP_EMS * q.size, q.p0[0]) if
                    q.p0[1] < 0.5 * (g["box"][1] + g["box"][3]) < q.p0[1] + q.size]
            m = moments(near[0]["polys"]) if len(near) == 1 else None
            if m is None:
                continue
            # (matched loosely: its size, its line and the "=" are known, and one letter alone may fit)
            chars = {f.char for f in forms_like(m, len(near[0]["polys"]) - 1, _VAR_LOOSE) if f.parts == 1 and f.char.isalpha() and
                     abs(math.sqrt(m[0] / f.m[0]) - q.size) <= _VAR_SIZE_FRAC * q.size}
            if len(chars) == 1:
                set_texts[k] = joined(near[0]["box"][0], q, f"{chars.pop()} {q.text}")
                taken += near
    for t0 in level:
        if id(t0) in gone:
            continue
        t = new.get(id(t0), t0)
        s, (x, base) = t.size, t.p0

        def ahead(end: float, _s: float = s, _base: float = base, _rgb: RGB | None = t.rgb) -> list[Glyph]:
            """The glyphs just left of `end`, on the number's line."""
            return [g for _n, g in sorted(by_end.between(end - _EQ_GAP_EMS * _s, end), key=operator.itemgetter(0))
                    if g["rgb"] == _rgb and 0 <= end - g["box"][2] <= _EQ_GAP_EMS * _s and
                    _base < (g["box"][1] + g["box"][3]) / 2 < _base + _s]
        bars = [g for g in ahead(x) if _EQ_LONG_EMS[0] * s <= g["box"][2] - g["box"][0] <= _EQ_LONG_EMS[1] * s and
                g["box"][3] - g["box"][1] <= _EQ_TALL_EMS * s]
        if not bars or len({m for g in bars for m in g["members"]}) != 2:
            continue
        x0 = min(g["box"][0] for g in bars)
        named = [q for q in set_texts if len(q.text.strip()) == 1 and q.text.strip().isalpha() and
                 0 <= x0 - q.p1[0] <= _EQ_GAP_EMS * s and abs(q.p1[1] - base) <= _VAR_BASE_EMS * s]
        if named:
            new[id(t0)] = joined(named[0].p0[0], t, f"{named[0].text.strip()} = {t.text.strip()}")
            set_texts.remove(named[0])
            taken += bars
            continue
        before = ahead(x0)
        if len(before) != 1:
            continue
        g = before[0]
        if (char := letter(g, s, base)):
            new[id(t0)] = joined(g["box"][0], t, f"{char} = {t.text.strip()}")
            taken += [g, *bars]
    return [new.get(id(t), t) for t in texts if id(t) not in gone], taken


_TIMES_GAP = 0.8          # "2 × 10^10" (bars-hbar-asymptote-pdf-92fb): gaps either side of the times sign up to 0.8 of the digit's height (0.59)
_TIMES_SQUARE = 0.8       # the sign as wide as high within a fifth (0.99)
_TIMES_TALL = (0.5, 1.0)  # half to all of the digit's height (0.85)
_TIMES_BASE = 0.1         # digit and ten on one baseline within a tenth of the digit's height (0.03)


def times_tens(texts: list[Text], glyphs: Sequence[Glyph], read_keys: AbstractSet[PartKey],
               read: ReadWord) -> tuple[list[Text], list[Glyph]]:
    """A power of ten after a digit and a times sign, all drawn as
    outlines, the sign left unread: "2 × 10^10" (asymptote's labels, pdf-
    stress's bars-hbar-asymptote-pdf-92fb, read as 10^10 three times over).
    The digit is a text already, or a glyph alone (a "6" taken for a ring).
    (A plain "10" is a label of its own after "1" and its neighbour:
    cellBiologyByTheNumbersJuly2015-255.)  Level text only.  Returns the texts and the glyphs taken."""
    tens = [t for t in texts if t.up is not None and abs(t.up[0]) < _LEVEL_PT and t.up[1] > 0 and
            re.fullmatch(r"10\^[-\u2212+]?\d+", t.text.strip())]
    if not tens:
        return texts, []
    by_end = SortedIndex(glyphs, key=lambda g: g["box"][2])
    digits = [t for t in texts if t.up is not None and abs(t.up[0]) < _LEVEL_PT and re.fullmatch(r"\d(?:\.\d+)?", t.text.strip())]
    new: dict[int, Text] = {}
    gone: set[int] = set()
    taken: list[Glyph] = []

    def mantissa(sign: Box, t: Text) -> tuple[str, float, Glyph | None, Text | None] | None:
        """The digit before the sign: its text and left side, as a glyph or a text."""
        def fits(x1: float, y0: float, h: float) -> bool:
            return 0 <= sign[0] - x1 <= _TIMES_GAP * h and 0 <= t.p0[0] - sign[2] <= _TIMES_GAP * h and \
                abs(y0 - t.p0[1]) <= _TIMES_BASE * h and _TIMES_TALL[0] * h <= sign[3] - sign[1] <= _TIMES_TALL[1] * h
        for q in digits:
            assert q.up is not None
            if fits(q.p1[0], q.p0[1], q.up[1]):
                return q.text.strip(), q.p0[0], None, q
        for g in by_end.between(sign[0] - _TIMES_GAP * t.size, sign[0]):
            b = g["box"]
            if read_keys.isdisjoint(g["members"]) and fits(b[2], b[1], b[3] - b[1]):
                text = read([g], 0)[0].strip()
                if text.isdigit():
                    return text, b[0], g, None
        return None
    for t in tens:
        for g in by_end.between(t.p0[0] - _TIMES_GAP * t.size, t.p0[0]):
            b = g["box"]
            w, h = b[2] - b[0], b[3] - b[1]
            if read_keys.isdisjoint(g["members"]) and min(w, h) >= _TIMES_SQUARE * max(w, h) and \
                    (m := mantissa(b, t)) is not None:
                u = t.copy()
                u.text, u.p0 = f"{m[0]} \u00d7 {t.text.strip()}", (m[1], t.p0[1])
                new[id(t)] = u
                taken += [g] if m[2] is None else [g, m[2]]
                if m[3] is not None:
                    gone.add(id(m[3]))
                break
    return [new.get(id(t), t) for t in texts if id(t) not in gone], taken


_EQ_SAME_PT = 0.1         # the bars of one "=": their ends level within 0.1 pt (1209.1411v2-012: 0.0)
_EQ_APART = (1.0, 4.0)    # apart by 1 to 4 of their thickness (3)
_EQ_ASPECT = 6.0          # each 6 times as long as thick or more (11)
_DIGITS_GAP_EMS = 0.3     # digits of one number: gaps under 0.3 of a size (0.08)


def equal_notes(glyphs: Sequence[Glyph], taken: set[int]) -> list[tuple[list[Glyph], Text]]:
    """Level notes "C = 200" drawn as outlines and left unread as words
    (1209.1411v2-012's inset, its legend's names at 4 pt): the two bars of
    "=", one letter of a font known just left of them, and digits known
    just right, all of one size on one baseline.  `taken`: the ids of the
    glyphs read already."""
    left = [g for g in glyphs if id(g) not in taken]
    bars = [g for g in left if g["box"][2] - g["box"][0] >= _EQ_ASPECT * (g["box"][3] - g["box"][1]) and len(g["polys"]) == 1]
    out: list[tuple[list[Glyph], Text]] = []
    known: dict[tuple[float, ...], list[Form]] = {}

    def hits(group: list[Glyph]) -> dict[int, list[_Hit]]:
        # (together: rings and bars are letters only beside others of a font)
        got: dict[int, list[_Hit]] = collections.defaultdict(list)
        for hs in _hits([moments(g["polys"]) for g in group], [len(g["polys"]) - 1 for g in group], 0, set(), known).values():
            for h in hs:
                got[h.glyph].append(h)
        return got
    bars.sort(key=lambda g: (round(g["box"][0]), g["box"][1]))
    for low, high in zip(bars, bars[1:]):
        a, b = low["box"], high["box"]
        thick = max(a[3] - a[1], b[3] - b[1])
        if low["rgb"] != high["rgb"] or abs(a[0] - b[0]) > _EQ_SAME_PT or abs(a[2] - b[2]) > _EQ_SAME_PT or \
                not _EQ_APART[0] * thick <= b[1] - a[3] <= _EQ_APART[1] * thick:
            continue
        reach = (a[2] - a[0]) / _EQ_LONG_EMS[0]           # (a size at most)
        row = [g for g in left if g["rgb"] == low["rgb"] and g is not low and g is not high and
               a[1] - reach / 2 < (g["box"][1] + g["box"][3]) / 2 < b[3] + reach / 2 and
               g["box"][3] - g["box"][1] <= reach]
        before = [g for g in row if 0 <= a[0] - g["box"][2] <= _EQ_GAP_EMS * reach]
        after = sorted((g for g in row if g["box"][0] >= a[2]), key=lambda g: g["box"][0])
        if len(before) != 1 or not after:
            continue
        found = hits([*before, *after])
        lead = [h for h in found[0] if h.form.char.isalpha() and h.form.parts == 1]
        if not lead:
            continue
        size, base = median([h.size for h in lead]), median([h.base for h in lead])
        mine, end, text = [before[0], low, high], a[2], ""
        for k, g in enumerate(after, 1):
            if g["box"][0] - end > (_DIGITS_GAP_EMS if text else _EQ_GAP_EMS) * size:
                break
            chars = collections.Counter(h.form.char for h in found[k] if h.form.char.isdigit() and
                                        abs(h.size - size) <= _VAR_SIZE_FRAC * size and abs(h.base - base) <= _VAR_BASE_EMS * size)
            if not chars:
                text = ""
                break
            text += chars.most_common(1)[0][0]
            mine.append(g)
            end = g["box"][2]
        if text:
            char = collections.Counter(h.form.char for h in lead).most_common(1)[0][0]
            out.append((mine, Text(text=f"{char} = {text}", p0=(before[0]["box"][0], base), p1=(end, base),
                                   up=(0.0, CAP_HEIGHT * size), size=above_0(size), idx=min(g["path"] for g in mine),
                                   rgb=low["rgb"], outlined=True)))
    return out


_RAISED_GAP_EMS = (-0.3, 0.5)  # an exponent starts within 0.5 of a size of the end of its power, or 0.3 before it (tsai2013-002: -0.02)
_RAISED_EMS = (0.4, 0.9)       # raised by 0.4 to 0.9 of a size (0.72)


def exponents_after(texts: list[Text]) -> list[Text]:
    """The texts with each number raised at the end of a power read letter
    by letter ("1x10" and the digits' "3", tsai2013-002's inset) put just
    after it, where normalise.words joins an exponent."""
    powers = [t for t in texts if t.up is not None and re.search(r"[x\u00d7*]\s*10$", t.text)]
    out = list(texts)
    for t in powers:
        assert t.up is not None
        s = t.size
        c, z = t.up[1] / math.hypot(*t.up), -t.up[0] / math.hypot(*t.up)
        for q in texts:
            dx, dy = q.p0[0] - t.p1[0], q.p0[1] - t.p1[1]
            if q is not t and q.text.strip().isdigit() and q.size <= s and \
                    _RAISED_GAP_EMS[0] * s <= dx * c + dy * z <= _RAISED_GAP_EMS[1] * s and \
                    _RAISED_EMS[0] * s <= dy * c - dx * z <= _RAISED_EMS[1] * s:
                out = [u for u in out if u is not q]
                out.insert(next(n for n, u in enumerate(out) if u is t) + 1, q)
                break
    return out


_DRAWN_POWERS_MIN = 2     # stress-cairo-powers: two powers or more whose exponents alone are outlines (2)
_DRAWN_RAISE_EMS = (0.3, 0.9)  # raised by 0.3 to 0.9 of the ten's size (0.41)


def exponents_of_text(texts: list[Text], outlined: list[Text]) -> tuple[list[Text], list[Text]]:
    """Powers of ten whose "10" is text and whose exponent is an outline
    (pdftocairo's copies of matplotlib's PostScript log labels, a glyph
    set at another size drawn as a path: stress-cairo-powers): the
    exponents put among the texts, each after its ten, where
    normalise.words joins them; the rest of the outlined words."""
    tens = [t for t in texts if re.search(r"(?:^|[x\u00d7*]\s*)10$", t.text.strip())]
    after: dict[int, Text] = {}
    if len(tens) >= _DRAWN_POWERS_MIN:
        numbers = [q for q in outlined if q.text.strip().lstrip("-\u2212").isdigit()]
        for t in tens:
            s, n = t.size, math.hypot(*up_of(t))
            if not n:
                continue
            c, z = up_of(t)[1] / n, -up_of(t)[0] / n
            for q in numbers:
                dx, dy = q.p0[0] - t.p1[0], q.p0[1] - t.p1[1]
                if q.size < s and _RAISED_GAP_EMS[0] * s <= dx * c + dy * z <= _RAISED_GAP_EMS[1] * s and \
                        _DRAWN_RAISE_EMS[0] * s <= dy * c - dx * z <= _DRAWN_RAISE_EMS[1] * s:
                    after[id(t)] = q
                    break
    if len(after) < _DRAWN_POWERS_MIN:
        return texts, outlined
    moved = {id(q) for q in after.values()}
    return [u for t in texts for u in ((t, after[id(t)]) if id(t) in after else (t,))], [q for q in outlined if id(q) not in moved]
