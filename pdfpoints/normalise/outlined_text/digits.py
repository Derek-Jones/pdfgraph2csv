"""Digits read by shape: each glyph rasterised and matched against the
digit templates; signs, exponents and percent signs; a word read into a
text item.
"""

from __future__ import annotations

import bisect
import re
from collections.abc import Sequence
from typing import TYPE_CHECKING, Callable

from ...geometry import bbox_of, exact_sum, frame_rect, longer_side, mid_point, to_frame
from ...model import TURN_BACK, Box, Point, Text, Turn, above_0
from ...scope import once_a_page
from .common import CAP_HEIGHT, READ_QUALITY
from .records import Best, Glyph, Reading, ReadWord

if TYPE_CHECKING:
    from ...page import Page


# a glyph turned into a word's reading frame: (its outlines, their box)
# a glyph and its box in the reading frame (its outlines turned only when
# it is read: read_word)
FramedGlyph = tuple[Glyph, Box]

_DIGIT_TEMPLATES = [  # (char, aspect w/h, 12x16 bitmap rows top->bottom as hex)
    # LiberationSans-Regular.ttf
    ("0", 0.684, "1f83fc70e606e07c03c03c03c03c03c03e0760670e3fc1f0"),
    ("1", 0.636, "0e03e0760460060060060060060060060060060060ffffff"),
    ("2", 0.656, "1f83fe606e0700700600600c0380700c0380700600ffffff"),
    ("3", 0.675, "1f83fc606e0600600600e0f80fc006007003e036077fe1f8"),
    ("4", 0.743, "01c03c03c06c0cc0cc18c30c30c60cc0cfff01c00c00c00c"),
    ("5", 0.684, "7fe7fe6006006006007fc79e006007003003c07e0e7fc1f8"),
    ("6", 0.656, "0f83fe706600600c00cfcf8ee07e07e03e036077063fc0f8"),
    ("7", 0.665, "ffffff00600e00c0180380300700600e00c00c00c01c01c0"),
    ("8", 0.665, "1f87be606e07e0760670e1f879e606c03c03c07e077fe1f8"),
    ("9", 0.656, "1f87fc60ee06c07c07c07e0770f3fb00700600660e7fc1f0"),
    # DejaVuSans.ttf
    ("0", 0.670, "0f83fc70e606e07e07c03c03c03c03e07e0760670e3fc0f8"),
    ("1", 0.603, "3f0ff0c700700700700700700700700700700700707fffff"),
    ("2", 0.628, "3f8ffcc0e00700700700600e01c0380e01c0380700ffffff"),
    ("3", 0.639, "7f87fc00e00700700601c1f801e00700700300780effc7f8"),
    ("4", 0.735, "03c03c07c0dc0dc19c31c31c61c41cffffff01c01c01c01c"),
    ("5", 0.637, "7fe7fc6006006007e07fc41e00700700700700780effc7f0"),
    ("6", 0.670, "0fc1fe380700600e00ffcf8ee07e07e03e036077063fc0f8"),
    ("7", 0.648, "ffffff00600e00c01c0180380380300700600e00c01c0180"),
    ("8", 0.665, "1f87fe606e07e0760630c1f879e606e07c03e07e067fe1f8"),
    ("9", 0.670, "1f03fc60ee06c07c07e07e0771f3ff00700600600c7f83f0"),
    # LiberationSerif-Regular.ttf
    ("0", 0.631, "1f830c606606e07e07e07e07e07e07e07e0760660630c1f8"),
    ("1", 0.535, "0601e0e60060060060060060060060060060060060060fff"),
    ("2", 0.608, "7f861c40e00700700600e00c0180300600c0300600ffffff"),
    ("3", 0.619, "7f841c40e00e00e00e01c1f001c006007007807806c0e7f8"),
    ("4", 0.716, "00c01c03c03c04c08c18c10c20c40cc1cfff01c00c00c00c"),
    ("5", 0.613, "7fc7fc40040040040040077c00e007007007807806c0c7f8"),
    ("6", 0.644, "0fe186302600600e00e30ffee06e07e0760760770638e0f8"),
    ("7", 0.628, "ffffff80280400c0080180100300600400c0080180300300"),
    ("8", 0.631, "1f830c60660660660630c1f870e606e07e07e07e0770e1f8"),
    ("9", 0.639, "1f870c606e06e07e07e076073ff0c700700600640c4187f0"),
    # LiberationMono-Regular.ttf
    ("0", 0.706, "1f83fc70e606e07c03c03c63c63c03c03e0760670e3fc1f8"),
    ("1", 0.732, "0700f03f0f70070070070070070070070070070070ffffff"),
    ("2", 0.687, "1f83fe70ee0700700600e01c0380700e0180300600ffffff"),
    ("3", 0.701, "1f83fe70660600600600c0f80fc006007003e036077fe1f8"),
    ("4", 0.758, "01c03c03c06c0cc08c18c30c60c60ce1cfff00c00c00c00c"),
    ("5", 0.711, "7fe7fe6006006006007fc71e007003003003e0760e7fc1f8"),
    ("6", 0.681, "0f83fc706604600c00dfcf8ee07e07e03e0360770e3fc0f8"),
    ("7", 0.677, "ffffff00600e00c0180380300700600e00c00c00c01c01c0"),
    ("8", 0.696, "1f87fc606e06e0660670c1f879e606c03c03e076067fe1f8"),
    ("9", 0.686, "1f83fc60ee06c07c07e07e0770f3fb0c700640660c7fc1f0"),
]


# shorter glyphs of R's e-notation labels ("1e+00", "5e-04":
# Statistical_Test_Coverage_for_Linux page 10), rendered from Liberation
# Sans by tests/make_digit_templates.py (Arial / Helvetica metrics): 'e'
# stands on the baseline, 0.77 of a digit's height; '+' is centred, 0.69
# of it
_SHORT_TEMPLATES = [
    # LiberationSans-Regular.ttf
    ("e", 0.866, "0f83fc70e606e07c03e07ffffffc00e00e0060670e3fc0f8"),
    ("+", 0.993, "060060060060060060060ffffff060060060060060060060"),
    ("\u00d7", 1.000, "402c0360770e39c1980f80f00f00f01d839c70e606c03402"),
    # DejaVuSans.ttf (matplotlib's "1e-6" multipliers drawn as outlines:
    # the user's matplotlib-svg-* sigdigits page 4; its "×10^−5", the
    # matplotlib-svg-rsvg-styles page 45)
    ("e", 0.890, "0f83fc38e606607c03e07ffffffc00e006007003863fe0fc"),
    ("+", 1.000, "060060060060060060060ffffff060060060060060060060"),
    ("\u00d7", 1.000, "402c0360670e39c1980f00f00f00f019839c70e606c03402"),
    # lmroman5-regular.otf, lmroman10-regular.otf (matplotlib's "1e10" in
    # Computer Modern: pdf-stress seed 13's adff89af2f23)
    ("e", 1.066, "0f818c306606603e03e03fffe00e00e006016033021cc0f8"),
    ("e", 0.854, "0f818c306606603e03e03ffee00e00e006016013021840f8"),
]


# the letter "x" standing for a multiplication sign (gnuplot's "6.18x10^7",
# in 3 pt type: pdf-stress seed 13's c08c2dff4945), read only before "10"
# and an exponent
_LETTER_X = [
    # LiberationSans-Regular.ttf
    ("\u00d7", 0.906, "60660e30c39c1981f80f00600f00f019819830c70e606e07"),
    # DejaVuSans.ttf
    ("\u00d7", 0.976, "60670e30c39c1980f80f00600f00f01f819830c70e606e07"),
]


_TGW, _TGH = 12, 16


_NCELLS = _TGW * _TGH


# each template as one integer: cell i (row-major, top row first) is bit
# _NCELLS - 1 - i, so a glyph's agreement with it is a popcount of the XOR
_TEMPLATES = [(ch, asp, int(hx, 16)) for ch, asp, hx in _DIGIT_TEMPLATES]
_SHORT = [(ch, asp, int(hx, 16)) for ch, asp, hx in _SHORT_TEMPLATES]
_XS = [(ch, asp, int(hx, 16)) for ch, asp, hx in _LETTER_X]


# number of set bits (int.bit_count is Python 3.10+)
_popcount = int.bit_count if hasattr(int, "bit_count") else (lambda v: bin(v).count("1"))


_SUPERSAMPLE = 3  # samples per raster cell each way


def _raster(polys: Sequence[Sequence[Point]], box: Box) -> int:
    """Even-odd fill of polygons inside box onto the template grid with 3x3
    supersampling; returns the cells as an integer (cell i, row-major from
    the top row, is bit _NCELLS - 1 - i; set when most samples are inside)."""
    x0, y0, x1, y1 = box
    w, h = max(x1 - x0, 1e-9), max(y1 - y0, 1e-9)
    edges = []
    for poly in polys:
        for a, b in zip(poly, [*poly[1:], *poly[:1]]):
            if a[1] != b[1]:
                edges.append((a, b))
    S = _SUPERSAMPLE
    n = _TGW * S
    # the samples' x positions; a sample is inside when the crossings left
    # of it (strictly) are odd, so the samples inside are those in a span
    # (xs[2k], xs[2k + 1]], found by bisection rather than sample by sample
    # (BehavioralNetworkScience-305: 400 000 outlined glyphs of a diagram)
    sxs = [x0 + (rx + 0.5) * w / n for rx in range(n)]
    col = [rx // S for rx in range(n)]
    cov = [0] * (_TGW * _TGH)
    # the sample rows' heights, top row first; each edge gives its crossing
    # to the rows it spans (lo <= y < hi), found by bisection on the
    # negated heights (which rise), rather than every row trying every edge
    ys = [y1 - (ry + 0.5) * h / (_TGH * S) for ry in range(_TGH * S)]
    neg = [-y for y in ys]
    rows: list[list[float]] = [[] for _ in ys]
    for a, b in edges:
        lo, hi = (a[1], b[1]) if a[1] < b[1] else (b[1], a[1])
        for ry in range(bisect.bisect_right(neg, -hi), bisect.bisect_right(neg, -lo)):
            rows[ry].append(a[0] + (ys[ry] - a[1]) * (b[0] - a[0]) / (b[1] - a[1]))
    for ry, xs in enumerate(rows):
        if not xs:
            continue
        xs.sort()
        row = (ry // S) * _TGW
        for k in range(0, len(xs), 2):
            end = bisect.bisect_right(sxs, xs[k + 1]) if k + 1 < len(xs) else n
            for rx in range(bisect.bisect_right(sxs, xs[k]), end):
                cov[row + col[rx]] += 1
    bits = 0
    half = S * S / 2
    for c in cov:
        bits = (bits << 1) | (1 if c > half else 0)
    return bits


_SMALL_GLYPH_FRAC = 0.4   # a glyph under 0.4 of the word's height is '.' or '-'
_DASH_ASPECT = 1.5        # a '-' is 1.5 times as wide as tall
_DASH_MID_FRAC = 0.25     # its middle above a quarter of the word's height
_DOT_MID_FRAC = 0.3       # a '.' has its middle below 0.3 of the word's height
_COMMA_ASPECT = 1.3       # a ',' there is 1.3 times as tall as wide or more
_BOX_CORNER_FRAC = 0.02   # a plain box: every point at a corner within 2% (0; pdf-stress seed 21's 6c1c4ebcd6ef)
_ONE_ASPECT = 0.45        # only '1' is narrower than 0.45 (width / height)
_SOLID_BAR_FRAC = 0.85    # a narrow glyph filling 85% of its box is a solid bar, no '1'
_ONE_QUALITY = 0.95       # the quality given to a '1' read from its shape
_SHORT_GLYPH_FRAC = 0.88  # a glyph under 0.88 of the word's height may be 'e' or '+'
_E_BOTTOM_FRAC = 0.1      # an 'e' sits on the baseline (within 0.1 of the height)
_E_MIN_FRAC = 0.6         # and is taller than 0.6 of it
_PLUS_MID_LO = 0.35       # a '+' is centred between 0.35
_PLUS_MID_HI = 0.65       # and 0.65 of the word's height
_PLUS_BOTTOM_FRAC = 0.05  # clear of the baseline
_PLUS_MIN_FRAC = 0.45     # and taller than 0.45 of it
_SQUARE_LO = 0.8          # an about square glyph (aspect 0.8 to 1.25) may be a '+'
_SQUARE_HI = 1.25         # (no digit is square)
_ASPECT_PENALTY = 0.5     # quality lost per unit of aspect difference from a template
_DEGREE_ASPECT_LO = 0.8   # a degree sign about as wide as tall (0.8 to 1.4: a 0 is narrower)
_DEGREE_ASPECT_HI = 1.4
_PLUS_QUALITY = 0.9       # the quality of a '+' recognised from its outline


def _upright_box(poly: Sequence[Point], box: Box) -> bool:
    """The outline is its box: four corners, upright sides."""
    tol = _BOX_CORNER_FRAC * longer_side(box)
    corners = {(abs(x - box[0]) <= tol, abs(y - box[1]) <= tol) for x, y in poly
               if min(abs(x - box[0]), abs(x - box[2])) <= tol and min(abs(y - box[1]), abs(y - box[3])) <= tol}
    return len(corners) == 4 and all(min(abs(x - box[0]), abs(x - box[2])) <= tol and
                                     min(abs(y - box[1]), abs(y - box[3])) <= tol for x, y in poly)


def _read_glyph(polys: Sequence[Sequence[Point]], box: Box, word_box: Box, speck: bool = False,
                line: tuple[float, float] | None = None, times: bool = False) -> tuple[str, float]:
    """Classify one glyph (polygons in reading orientation): returns
    (char, quality 0..1).  A glyph of a `speck` is only a '1', '.' or '-';
    `times`: a letter "x" on the baseline is a multiplication sign."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    H = word_box[3] - word_box[1]
    if w <= 1e-9 or h <= 1e-9 or H <= 1e-9:
        return "?", 0.0
    if h < _SMALL_GLYPH_FRAC * H:                                # small: '.' or '-'
        mid = (y0 + y1) / 2 - word_box[1]
        if w > _DASH_ASPECT * h and mid > _DASH_MID_FRAC * H:
            return "-", 1.0
        # (a comma is a low glyph clearly taller than wide, its tail below
        # the baseline; a full stop about square: matplotlib's outlined
        # "12,500" read 12.5 - the user's matplotlib-svg-rsvg-styles page 47;
        # a plain upright rectangle has no tail: a full stop drawn taller
        # than wide by rounding, 0.25 x 0.36 pt - pdf-stress seed 21's
        # 6c1c4ebcd6ef)
        if mid < _DOT_MID_FRAC * H and h > _COMMA_ASPECT * w and not (len(polys) == 1 and _upright_box(polys[0], box)):
            return ",", 1.0
        if mid < _DOT_MID_FRAC * H and w < 2.0 * h:
            return ".", 1.0
        return "?", 0.0
    asp = w / h
    if asp < _ONE_ASPECT:                                 # only '1' is this narrow
        area = exact_sum(abs(exact_sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(poly, [*poly[1:], *poly[:1]])))
                   for poly in polys) / 2
        if area > _SOLID_BAR_FRAC * w * h:
            return "?", 0.0                        # a solid bar (tick, error bar), not a '1'
        return "1", _ONE_QUALITY
    if speck:
        return "?", 0.0
    cells = _raster(polys, box)
    best = ("?", 0.0)
    # a glyph clearly shorter than the word may be an 'e' on the baseline
    # or a '+' about the middle (e-notation); full-height glyphs are digits
    short = []
    # (against the digits' own feet and tops, `line`: a comma's tail hangs
    # below them - "2,5e+07" in Computer Modern read "2,56+07", pdf-stress
    # seed 21's 5fb242144ef4)
    foot = line[0] if line else word_box[1]
    H = line[1] - line[0] if line else H
    if h < _SHORT_GLYPH_FRAC * H:
        bottom = (y0 - foot) / H
        mid = ((y0 + y1) / 2 - foot) / H
        short = [t for t in _SHORT if (t[0] == "e" and bottom < _E_BOTTOM_FRAC and h > _E_MIN_FRAC * H) or
                 (t[0] in "+\u00d7" and _PLUS_MID_LO < mid < _PLUS_MID_HI and bottom > _PLUS_BOTTOM_FRAC and
                  h > _PLUS_MIN_FRAC * H)]
        if times and bottom < _E_BOTTOM_FRAC and h > _E_MIN_FRAC * H:
            short += _XS
    if _SQUARE_LO <= asp <= _SQUARE_HI and not any(t[0] == "+" for t in short):
        # a '+' as tall as the digits: no digit is square (2355585.2355594-006's
        # exponents "+4.0", the plus 3.15 x 3.14 pt like its digits)
        short += [t for t in _SHORT if t[0] == "+"]
    for ch, tasp, bits in _TEMPLATES + short:
        agree = (_NCELLS - _popcount(cells ^ bits)) / float(_NCELLS)
        q = agree - _ASPECT_PENALTY * abs(asp - tasp)
        if q > best[1]:
            best = (ch, q)
    if any(t[0] == "+" for t in short) and _is_plus(polys, box):
        best = max(best, ("+", _PLUS_QUALITY), key=lambda b: b[1])
    return best


_PLUS_MIN_CORNERS = 8  # a '+' outline has 8 corners or more
_PLUS_ARM_FRAC = 0.2   # its corners within a fifth of the size of a centre line
_PLUS_END_FRAC = 0.1   # reaching each side within a tenth


def _is_plus(polys: Sequence[Sequence[Point]], box: Box) -> bool:
    """Is the glyph a '+': one contour whose every corner lies near the
    horizontal or the vertical centre line (within a fifth of the size),
    reaching the middle of all four sides?  (Tested on the outline: the
    0.19 pt bars of 2355585.2355594-006's exponent plus, 6% of the glyph,
    are thinner than a raster cell, and the template scored it 0.75.)"""
    if len(polys) != 1 or len(polys[0]) < _PLUS_MIN_CORNERS:
        return False
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    pts = polys[0]
    if not all(abs(q[0] - cx) <= _PLUS_ARM_FRAC * w or abs(q[1] - cy) <= _PLUS_ARM_FRAC * h for q in pts):
        return False
    def reaches(px: float, py: float) -> bool:
        return any(abs(q[0] - px) <= _PLUS_END_FRAC * w + 1e-9 and abs(q[1] - py) <= _PLUS_ARM_FRAC * h for q in pts) \
            if px != cx else any(abs(q[1] - py) <= _PLUS_END_FRAC * h + 1e-9 and abs(q[0] - px) <= _PLUS_ARM_FRAC * w
                                 for q in pts)
    return reaches(x0, cy) and reaches(x1, cy) and reaches(cx, y0) and reaches(cx, y1)


class Dash(list):
    """A short thin shape (a polygon) that may be a minus sign; `idx` is
    the drawing step of its path."""

    def __init__(self, poly: Sequence[Point], idx: int) -> None:
        super().__init__(poly)
        self.idx = idx


_EXP_MINUS_MID_FRAC = 0.45  # an exponent's minus: above 0.45 of the word's height
_EXP_MINUS_MAX_FRAC = 0.6   # and under 0.6 of it wide
_EXP_RAISE_FRAC = 0.2       # exponent glyphs raised by 0.2 of the height


def exponent_minus(word: list[Glyph], best: Best, dashes: list[Dash], *, page: Page) -> Reading:
    """'10^2' whose exponent's minus sign was drawn as a separate thin dash
    (between the 10 and the exponent, raised to the exponent's height) is
    10^-2.  Returns the (word, reading) pair, corrected if so."""
    rot, q, text, wb = best
    m = re.fullmatch(r"([\d.]*)\^(\d+)", text)
    if not m or q < READ_QUALITY:
        return word, best
    H = wb[3] - wb[1]
    boxes = [bbox_of([to_frame(p, rot) for poly in gl["polys"] for p in poly]) for gl in word]
    for d in dashes:
        db = bbox_of([to_frame(p, rot) for p in d])
        cx, cy = mid_point(db)
        if not (wb[0] < cx < wb[2] and wb[1] + _EXP_MINUS_MID_FRAC * H < cy < wb[3] and db[2] - db[0] < _EXP_MINUS_MAX_FRAC * H):
            continue
        left = [b for b in boxes if b[2] <= cx]
        right = [b for b in boxes if b[0] >= cx]
        # the dash sits between the mantissa and the (smaller, raised) exponent
        if left and right and min(b[1] for b in right) > min(b[1] for b in left) + _EXP_RAISE_FRAC * H:
            page.text_facts.minus_paths.add(d.idx)        # text, not a tick mark
            return word, Best(rot, q, f"{m.group(1)}^-{m.group(2)}", wb)
    return word, best


_EXP_MIN_FRAC = 0.4       # a split exponent 0.4 to 0.85 of the base's height
_EXP_MAX_FRAC = 0.85      # (the tallest exponent)
_EXP_GAP_FRAC = 1.6       # within 1.6 heights of the base
_EXP_HIGH_FRAC = 0.6      # its middle above 0.6 of the base's height
_EXP_TOP_FRAC = 0.5       # and no more than half its height over its top
_EXP_DASH_FRAC = 0.1      # a minus between them within 0.1 of the height
_EXP_DASH_LOW_FRAC = 0.2  # and no lower than 0.2 of it below the exponent


def _rotations(best: Best, page_rot: Turn | None) -> list[Turn]:
    """The reading directions to try for a word in the joins below: the
    page's, then the word's own when that is a quarter turn from it (R
    writes y labels sideways and x labels upright on one plot: the user's
    base-svg-* sigdigits page 4, its sideways y labels "-1e-06" ... read
    "06", "07" while only the page's direction was tried)."""
    if page_rot is None:
        return [best.turn]
    if best.turn != page_rot and abs(best.turn - page_rot) != 180:
        return [page_rot, best.turn]
    return [page_rot]


def _join_exponents(readings: list[Reading], read: ReadWord, dashes: list[Dash], page_rot: Turn | None, page: Page,
                    head: Callable[[str], bool], place: Callable[[Box, Box, float], float | None],
                    minus: Callable[[Box, Box, Box, float], bool], glue: Callable[[str, str, str], str],
                    box: Callable[[Box, Box], Box], tail: str = r"\d+") -> list[Reading]:
    """Each word read as a `head` joined with the nearest number after it
    that `place` accepts (its distance; None: not this word's), with a
    minus where a dash lies between them as `minus` says (wb, eb, dash
    box, the head's height): join_split_exponents, join_e_notation."""
    out = list(readings)
    used = set()
    for i, (word, best) in enumerate(out):
        if i in used:
            continue
        for rot in _rotations(best, page_rot):
            text, q, wb = read(word, rot)
            if q >= READ_QUALITY and head(text):
                break
        else:
            continue
        H = wb[3] - wb[1]
        found = []
        for j, (w2, _) in enumerate(out):
            if j == i or j in used:
                continue
            t2, q2, eb = read(w2, rot)
            if q2 < READ_QUALITY or not re.fullmatch(tail, t2):
                continue
            d = place(wb, eb, H)
            if d is not None:
                found.append((d, j, w2, t2, q2, eb))
        for _d, j, w2, t2, q2, eb in sorted(found, key=lambda f: f[:2])[:1]:
            sign = ""
            for dash in dashes if t2[0].isdigit() else ():
                if minus(wb, eb, bbox_of([to_frame(pt, rot) for pt in dash]), H):
                    sign = "-"
                    page.text_facts.minus_paths.add(dash.idx)
            out[i] = (word + w2, Best(rot, min(q, q2), glue(text, sign, t2), box(wb, eb)))
            used.add(j)
    return [r for k, r in enumerate(out) if k not in used]


def join_split_exponents(readings: list[Reading], read: ReadWord, dashes: list[Dash], page_rot: Turn | None, *, page: Page) -> list[Reading]:
    """'10' followed by a small raised number (a superscript whose minus
    sign was drawn as a separate thin dash) is one label 10^n."""
    def place(wb: Box, eb: Box, H: float) -> float | None:
        # (the nearest exponent beside the base, raised but no more than half
        # its height over its top: one well above is the next label's - the
        # user's matplotlib-svg-rsvg-sigdigits, its y labels 10^-8, 10^-6,
        # 10^-4 each given the exponent of the label above)
        h2 = eb[3] - eb[1]
        mid = (eb[1] + eb[3]) / 2
        if _EXP_MIN_FRAC * H <= h2 <= _EXP_MAX_FRAC * H and wb[2] <= eb[0] <= wb[2] + _EXP_GAP_FRAC * H \
                and wb[1] + _EXP_HIGH_FRAC * H < mid <= wb[3] + _EXP_TOP_FRAC * H:
            return eb[0] - wb[2] + abs(mid - wb[3])
        return None

    def minus(wb: Box, eb: Box, db: Box, H: float) -> bool:
        return (wb[2] - _EXP_DASH_FRAC * H <= db[0] and db[2] <= eb[0] + _EXP_DASH_FRAC * H and
                eb[1] - _EXP_DASH_LOW_FRAC * H <= (db[1] + db[3]) / 2 <= eb[3])
    return _join_exponents(readings, read, dashes, page_rot, page,
                           lambda t: t.endswith("10") and "^" not in t, place, minus,
                           lambda t, sign, t2: t + "^" + sign + t2,
                           lambda wb, eb: (wb[0], wb[1], eb[2], max(wb[3], eb[3])))


_ENOT_GAP_FRAC = 2.0    # e-notation's exponent starts within 2 heights of the "e"
_ENOT_LEVEL_FRAC = 0.2  # its bottom level with the mantissa's within 0.2 of its height
_ENOT_DASH_LO = 0.2     # the minus between them: its middle 0.2 to 0.7 of the height up
_ENOT_DASH_HI = 0.7


def join_e_notation(readings: list[Reading], read: ReadWord, dashes: list[Dash], page_rot: Turn | None,
                    *, page: Page) -> list[Reading]:
    """A word read "1e" followed on its line by a number, a dash between
    them, is one label in e-notation "1e-6" (matplotlib's multiplier drawn
    as outlines, its minus a separate dash: the user's matplotlib-svg-*
    sigdigits page 4); without a dash "1e6".  Or by one with its sign:
    "4,00e" "+01" (pdf-stress seed 21's 6c1c4ebcd6ef)."""
    def place(wb: Box, eb: Box, H: float) -> float | None:
        if wb[2] <= eb[0] <= wb[2] + _ENOT_GAP_FRAC * H and abs(eb[1] - wb[1]) <= _ENOT_LEVEL_FRAC * H:
            return eb[0] - wb[2]
        return None

    def minus(wb: Box, eb: Box, db: Box, H: float) -> bool:
        mid = (db[1] + db[3]) / 2
        return wb[2] - 0.1 * H <= db[0] and db[2] <= eb[0] + 0.1 * H and \
            wb[1] + _ENOT_DASH_LO * H <= mid <= wb[1] + _ENOT_DASH_HI * H
    return _join_exponents(readings, read, dashes, page_rot, page,
                           lambda t: re.fullmatch(r"[+-]?\d+(?:[.,]\d+)?e", t) is not None, place, minus,
                           lambda t, sign, t2: t + sign + t2,
                           lambda wb, eb: (wb[0], min(wb[1], eb[1]), eb[2], max(wb[3], eb[3])), r"[+-]?\d+")


_LEAD_GAP_FRAC = 0.5      # a leading minus ends within 0.5 of the word's height before it
_LEAD_LO_FRAC = 0.25      # its middle 0.25 to 0.7 of the height up
_LEAD_HI_FRAC = 0.7
_LEAD_MIN_W_FRAC = 0.2    # 0.2 to 1.0 of the height long
_LEAD_MAX_W_FRAC = 1.0
_LEAD_MAX_H_FRAC = 0.25   # and under 0.25 of it thick


class _ByRightEdge:
    """Boxes in one reading direction filed by their right edge, for the
    range lookups of leading_minus (a page of thousands of outlined labels
    and dashes compared each with each: cumulative-evol-hollywood-film-crews-007)."""

    __slots__ = ("ends", "items")

    def __init__(self, boxes: list[tuple[Box, int]]) -> None:
        boxes.sort(key=lambda bk: bk[0][2])
        self.ends = [b[2] for b, _ in boxes]
        self.items = boxes

    def between(self, lo: float, hi: float) -> list[tuple[Box, int]]:
        """The boxes whose right edge lies in [lo, hi], in filing order (by
        their number, as given)."""
        got = self.items[bisect.bisect_left(self.ends, lo):bisect.bisect_right(self.ends, hi)]
        return sorted(got, key=lambda bk: bk[1])


def leading_minus(readings: list[Reading], read: ReadWord, dashes: list[Dash],
                  *, page: Page) -> list[Reading]:
    """A number whose minus sign was drawn as a separate dash, not grouped
    with its digits, is negative: the dash lies just before the word on its
    line, level with the middle of the digits (the user's base-svg-*
    sigdigits page 4: R's sideways y labels "-1e-06", "-5e-07" read as
    positive).  Dashes already taken as another sign are left alone, and
    so is a dash with another word just before it on its line, within the
    gap: it joins the two (the minus of a split exponent "10" "-" "1.0":
    2355585.2355594-006's log labels 10^-1.0)."""
    out = list(readings)
    dash_boxes: dict[int, _ByRightEdge] = {}     # reading direction -> dashes in that frame
    word_boxes: dict[int, _ByRightEdge] = {}     # reading direction -> words read that way
    for i, (word, best) in enumerate(out):
        rot, q, text, wb = best
        if q < READ_QUALITY or not re.fullmatch(r"\d[\d.]*(?:e[-+]?\d+|\^-?\d+)?", text):
            continue
        H = wb[3] - wb[1]
        if H <= 0:
            continue
        if rot not in dash_boxes:
            dash_boxes[rot] = _ByRightEdge([(bbox_of([to_frame(p, rot) for p in d]), k) for k, d in enumerate(dashes)])
        for db, k in dash_boxes[rot].between(wb[0] - _LEAD_GAP_FRAC * H, wb[0] + 0.05 * H):
            d = dashes[k]
            if d.idx in page.text_facts.minus_paths:
                continue
            w, h = db[2] - db[0], db[3] - db[1]
            mid = (db[1] + db[3]) / 2
            if not (_LEAD_MIN_W_FRAC * H <= w <= _LEAD_MAX_W_FRAC * H and h < _LEAD_MAX_H_FRAC * H and
                    wb[1] + _LEAD_LO_FRAC * H <= mid <= wb[1] + _LEAD_HI_FRAC * H):
                continue
            if rot not in word_boxes:
                word_boxes[rot] = _ByRightEdge([(read(w2, rot)[2], j) for j, (w2, _b) in enumerate(readings)])
            if any(j != i and b2[1] < db[3] + 0.5 * H and b2[3] > db[1] - 0.5 * H
                   for b2, j in word_boxes[rot].between(db[0] - _LEAD_GAP_FRAC * H, db[0] + 0.05 * H)):
                continue
            page.text_facts.minus_paths.add(d.idx)
            out[i] = (word, Best(rot, q, "-" + text, (db[0], wb[1], wb[2], wb[3])))
            break
    return out


_PERCENT_MIN = 4   # a '%' is stripped from words of 4 glyphs or more
_PERCENT_MERGED_MIN = 3   # (3 when its slash holds a ring: 10.1515_lingvan-2022-0035-004's "0%")
_MERGED_POLYS = 2         # (that slash: two outlines or more - 10.1515_lingvan-2022-0035-004)
_FOOT_FRAC = 0.2          # (the other ring at its foot, within 0.2 of the tallest - 10.1515_lingvan-2022-0035-004)
_SLASH_FRAC = 0.8  # its slash 0.8 of the tallest glyph
_RING_LO = 0.3     # its rings 0.3 to 0.65 of it
_RING_HI = 0.65    # (the biggest ring)


def _strip_percent(fr: list[FramedGlyph]) -> tuple[list[FramedGlyph], bool]:
    """A trailing '%' drawn as three separate shapes (two small rings and a
    slash): drop it from the glyph list [(polys, bbox)], sorted along the
    line.  Returns (glyphs, found)."""
    if len(fr) < _PERCENT_MERGED_MIN:
        return fr, False
    hmax = max(b[3] - b[1] for _, b in fr)
    # (its slash grouped with one ring, which lies in the slash's box, the
    # other ring apart, at the slash's foot:
    # 10.1515_lingvan-2022-0035-004's colour bar labels "0%" ... "100%")
    (ga, ba), (gb, bb) = fr[-2], fr[-1]
    if ba[3] - ba[1] >= _SLASH_FRAC * hmax and len(ga["polys"]) >= _MERGED_POLYS and \
            len(gb["polys"]) == 2 and _RING_LO * hmax <= bb[3] - bb[1] <= _RING_HI * hmax and \
            ba[0] < bb[0] <= ba[2] < bb[2] and abs(bb[1] - ba[1]) <= _FOOT_FRAC * hmax:
        return fr[:-2], True
    if len(fr) < _PERCENT_MIN:
        return fr, False
    tail = fr[-3:]
    # (the rings' holes may be counted with the slash, whose box holds them)
    slash = [g for g in tail if g[1][3] - g[1][1] >= _SLASH_FRAC * hmax]
    rings = [g for g in tail if _RING_LO * hmax <= g[1][3] - g[1][1] <= _RING_HI * hmax]
    if len(slash) != 1 or len(rings) != 2:
        return fr, False
    sb = slash[0][1]
    (_, r1), (_, r2) = sorted(rings, key=lambda g: g[1][0])
    c1 = mid_point(r1)
    c2 = mid_point(r2)
    # upper ring on the left, lower ring on the right, the slash between
    if c1[1] > c2[1] and sb[0] - _RING_LO * hmax <= c1[0] <= sb[2] and \
            sb[0] <= c2[0] <= sb[2] + _RING_LO * hmax:
        return fr[:-3], True
    return fr, False


_MIN_WORD = 0.7                    # pt: smaller words are specks
_MIN_DIGIT = 0.5                   # pt: and those under 0.7 pt with no glyph of ten corners or more
_DIGIT_CORNERS = 10                # ("4": 16)
_BASE_FRAC = 0.75        # the baseline from glyphs 0.75 of the tallest or more
_RAISED_MAX_FRAC = 0.85  # a raised (exponent) glyph is under 0.85 of the tallest
_RAISED_MID_FRAC = 0.6   # its middle 0.6 of it above the baseline
_SPLIT_EXP_FRAC = 0.4    # a split exponent has a glyph 0.4 of the tallest or more
_LINE_SPLIT = 1.6        # a word with an exponent is at most 1.6 times its tallest glyph
_LINE_PLAIN = 1.25       # a plain word at most 1.25 times
_GLYPH_OVERLAP = 0.3     # successive glyphs overlap by under 0.3 of the narrower


def _ring(polys: Sequence[Sequence[Point]], b: Box) -> bool:
    """A glyph that is a ring: two outlines, one inside the other, about
    as wide as tall."""
    w, h = b[2] - b[0], b[3] - b[1]
    if len(polys) != 2 or h <= 0 or not _DEGREE_ASPECT_LO <= w / h <= _DEGREE_ASPECT_HI:
        return False
    inner, outer = sorted(polys, key=lambda q: max(v[0] for v in q) - min(v[0] for v in q))
    ox0, ox1 = min(v[0] for v in outer), max(v[0] for v in outer)
    oy0, oy1 = min(v[1] for v in outer), max(v[1] for v in outer)
    return all(ox0 < v[0] < ox1 and oy0 < v[1] < oy1 for v in inner)


@once_a_page
def _outline_box(gl: Glyph) -> Box:
    """The box round all of a glyph's outlines (kept: a glyph is read in
    four directions and in several words)."""
    return bbox_of([q for poly in gl["polys"] for q in poly])


def read_word(word: list[Glyph], rot: Turn) -> tuple[str, float, Box]:
    """Read a word in the frame turned by `rot` degrees.  Returns (text,
    quality 0..1, word box in that frame).  The quality is 0 when the glyphs
    do not form one line of text in that direction."""
    # (each glyph's box turned: for quarter turns the box of the turned
    # outlines exactly - their points are only swapped and negated - so
    # that a word that is no line this way is refused before any outline
    # is turned: BehavioralNetworkScience-305's thousands of slivers, read
    # four ways)
    fr: list[FramedGlyph] = [(gl, frame_rect(_outline_box(gl), rot)) for gl in word]
    fr.sort(key=lambda g: g[1][0])

    def turned(gl: Glyph) -> list[list[Point]]:
        return [[to_frame(q, rot) for q in poly] for poly in gl["polys"]]
    fr, pct = _strip_percent(fr)
    if not fr:
        return "", 0.0, (0, 0, 0, 0)

    def box_of(glyphs: list[FramedGlyph]) -> Box:
        return bbox_of([q for _, b in glyphs for q in ((b[0], b[1]), (b[2], b[3]))])

    wb = box_of(fr)
    # a word under 1 pt each way is a speck: its glyphs are read only from
    # their proportions ('1', '.', '-'), never against the digit templates
    # (the tens of thousands of slivers that make up the edges of
    # BehavioralNetworkScience-305's network diagram, each read four ways,
    # took a minute)
    # (but one of 0.5 pt with curves, a digit in 3 pt type shrunk to a fifth:
    # pdf-stress seed 13's ef8a5eb0d45a, "2", "4", "6", "8" 0.58 pt high)
    side = longer_side(wb)
    speck = side < _MIN_WORD and (side < _MIN_DIGIT or max(sum(len(q) for q in gl["polys"]) for gl, _ in fr) < _DIGIT_CORNERS)
    # a trailing group of smaller, raised glyphs is an exponent (10^-1)
    hmax = max(b[3] - b[1] for _, b in fr)
    base = min(b[1] for _, b in fr if b[3] - b[1] >= _BASE_FRAC * hmax)
    n_main = len(fr)
    while n_main > 1:
        b = fr[n_main - 1][1]
        if b[3] - b[1] < _RAISED_MAX_FRAC * hmax and (b[1] + b[3]) / 2 > base + _RAISED_MID_FRAC * hmax:
            n_main -= 1
        else:
            break
    split = n_main < len(fr) and any(fr[k][1][3] - fr[k][1][1] >= _SPLIT_EXP_FRAC * hmax
                                     for k in range(n_main, len(fr)))
    # the glyphs must form one line of text in this orientation: the
    # word is not much taller than its tallest glyph, and successive
    # glyphs do not overlap along the line (checked first: a word that is
    # no line here is not worth reading glyph by glyph)
    line_ok = (wb[3] - wb[1]) <= (_LINE_SPLIT if split else _LINE_PLAIN) * hmax and all(
        b2[0] - b1[2] > -_GLYPH_OVERLAP * min(b1[2] - b1[0], b2[2] - b2[0])
        for (_, b1), (_, b2) in zip(fr, fr[1:]))
    if not line_ok:
        return "", 0.0, wb
    if n_main == len(fr) - 1 and _ring(turned(fr[-1][0]), fr[-1][1]):
        # a lone raised ring is a degree sign, no exponent (matplotlib's
        # outlined polar labels "45°": the user's matplotlib-svg-rsvg-kinds
        # page 6)
        chars = [_read_glyph(turned(gl), b, box_of(fr[:-1]), speck) for gl, b in fr[:-1]]
        text = "".join(c for c, _ in chars) + "\u00b0"
    elif split:
        main, expo = fr[:n_main], fr[n_main:]
        mb, eb = box_of(main), box_of(expo)
        # (the "x" of "x10": the third glyph from the end)
        chars = [_read_glyph(turned(gl), b, mb, speck, times=0 < k == n_main - 3) for k, (gl, b) in enumerate(main)]
        echars = [_read_glyph(turned(gl), b, eb, speck) for gl, b in expo]
        text = "".join(c for c, _ in chars) + "^" + "".join(c for c, _ in echars)
        chars = chars + echars
    else:
        tall = [b for _, b in fr if b[3] - b[1] >= _BASE_FRAC * hmax]
        line = (min(b[1] for b in tall), max(b[3] for b in tall))
        chars = [_read_glyph(turned(gl), b, wb, speck, line) for gl, b in fr]
        text = "".join(c for c, _ in chars)
    qual = min(q for _, q in chars)
    if not any(c not in ".-" for c, _ in chars):
        line_ok = False                    # punctuation alone is no number
    if pct:
        text += "%"
    text = text.replace("^\u00b0", "\u00b0")     # (a degree sign is no exponent)
    return text, qual if line_ok else 0.0, wb


def close_digits(word: list[Glyph], rot: Turn, raw: str, within: float) -> list[list[str]]:
    """For each glyph of a word read as `raw` in the frame turned by `rot`,
    the digits whose templates it is within `within` of the best of (its own
    first); a point, a minus and a narrow 1 stand for themselves."""
    fr = sorted(((gl, frame_rect(_outline_box(gl), rot)) for gl in word), key=lambda g: g[1][0])
    out: list[list[str]] = []
    for ch, (gl, b) in zip(raw, fr):
        asp = (b[2] - b[0]) / max(b[3] - b[1], 1e-9)
        if not ch.isdigit() or asp < _ONE_ASPECT:
            out.append([ch])
            continue
        cells = _raster([[to_frame(q, rot) for q in poly] for poly in gl["polys"]], b)
        like: dict[str, float] = {}
        for c, tasp, bits in _TEMPLATES:
            q = (_NCELLS - _popcount(cells ^ bits)) / float(_NCELLS) - _ASPECT_PENALTY * abs(asp - tasp)
            like[c] = max(q, like.get(c, 0.0))
        least = max(READ_QUALITY, like[ch] - within)
        out.append([ch, *sorted((c for c, q in like.items() if c != ch and q >= least), key=lambda c: -like[c])])
    return out


def text_item(word: list[Glyph], rot: Turn, text: str, wb: Box) -> Text:
    """A text item (as made by the interpreter) for a word read in the
    frame turned by `rot`."""
    return placed_word(word, text, wb, lambda q: to_frame(q, TURN_BACK[rot]))


def placed_word(word: list[Glyph], text: str, wb: Box, to_page: Callable[[Point], Point]) -> Text:
    """A text item for a word read level in some frame, its box there `wb`:
    its points mapped to the page."""
    p0, p1, top = to_page((wb[0], wb[1])), to_page((wb[2], wb[1])), to_page((wb[0], wb[3]))
    return Text(text=text, p0=p0, p1=p1,
            up=(top[0] - p0[0], top[1] - p0[1]),
            size=above_0((wb[3] - wb[1]) / CAP_HEIGHT), idx=min(gl["path"] for gl in word),
            # (the glyphs of a word share one colour: an axis's labels in
            # its series' colour say which scale the series uses -
            # PhysRevResearch.3.033169-009's blue and red outlined labels)
            rgb=word[0].get("rgb"), outlined=True)
