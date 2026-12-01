"""Reading text that was converted to filled glyph outlines.

Some PDF writers turn every character into a path.  Glyph contours are
grouped into glyphs (outer contour + holes) and words (neighbouring glyphs
of one colour); each glyph is rasterised to a 12x16 grid and compared with
built-in digit templates in each of the four reading directions.  Words
that cannot be read are returned as "blobs" (usable as category labels or
legend labels whose text is unknown).
"""

import bisect
import collections
import math
import re

from .geometry import (
    bbox_of, encloses, flatten_subpath, median, polygon_area, subpath_bbox, thin_rect_line,
    to_frame, union_box)
from .spatial import BoxGrid, DisjointSets
from .occlusion import CoverIndex
from .symbols import classify_subpath
from .text import parse_number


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
    ("e", 0.866, "0f83fc70e606e07c03e07ffffffc00e00e0060670e3fc0f8"),
    ("+", 0.993, "060060060060060060060ffffff060060060060060060060"),
]


_TGW, _TGH = 12, 16


_NCELLS = _TGW * _TGH

# each template as one integer: cell i (row-major, top row first) is bit
# _NCELLS - 1 - i, so a glyph's agreement with it is a popcount of the XOR
_TEMPLATES = [(ch, asp, int(hx, 16)) for ch, asp, hx in _DIGIT_TEMPLATES]
_SHORT = [(ch, asp, int(hx, 16)) for ch, asp, hx in _SHORT_TEMPLATES]

# number of set bits (int.bit_count is Python 3.10+)
_popcount = int.bit_count if hasattr(int, "bit_count") else (lambda v: bin(v).count("1"))


_SUPERSAMPLE = 3  # samples per raster cell each way


def _raster(polys, box):
    """Even-odd fill of polygons inside box onto the template grid with 3x3
    supersampling; returns the cells as an integer (cell i, row-major from
    the top row, is bit _NCELLS - 1 - i; set when most samples are inside)."""
    x0, y0, x1, y1 = box
    w, h = max(x1 - x0, 1e-9), max(y1 - y0, 1e-9)
    edges = []
    for poly in polys:
        for a, b in zip(poly, poly[1:] + poly[:1]):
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
    rows = [[] for _ in ys]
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
_PLUS_QUALITY = 0.9       # the quality of a '+' recognised from its outline


def _read_glyph(polys, box, word_box, speck=False):
    """Classify one glyph (polygons in reading orientation): returns
    (char, quality 0..1).  A glyph of a `speck` is only a '1', '.' or '-'."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    H = word_box[3] - word_box[1]
    if w <= 1e-9 or h <= 1e-9 or H <= 1e-9:
        return "?", 0.0
    if h < _SMALL_GLYPH_FRAC * H:                                # small: '.' or '-'
        mid = (y0 + y1) / 2 - word_box[1]
        if w > _DASH_ASPECT * h and mid > _DASH_MID_FRAC * H:
            return "-", 1.0
        if mid < _DOT_MID_FRAC * H and w < 2.0 * h:
            return ".", 1.0
        return "?", 0.0
    asp = w / h
    if asp < _ONE_ASPECT:                                 # only '1' is this narrow
        area = sum(abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(poly, poly[1:] + poly[:1])))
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
    if h < _SHORT_GLYPH_FRAC * H:
        bottom = (y0 - word_box[1]) / H
        mid = ((y0 + y1) / 2 - word_box[1]) / H
        short = [t for t in _SHORT if (t[0] == "e" and bottom < _E_BOTTOM_FRAC and h > _E_MIN_FRAC * H) or
                 (t[0] == "+" and _PLUS_MID_LO < mid < _PLUS_MID_HI and bottom > _PLUS_BOTTOM_FRAC and h > _PLUS_MIN_FRAC * H)]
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


def _is_plus(polys, box):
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
    def reaches(px, py):
        return any(abs(q[0] - px) <= _PLUS_END_FRAC * w + 1e-9 and abs(q[1] - py) <= _PLUS_ARM_FRAC * h for q in pts) \
            if px != cx else any(abs(q[1] - py) <= _PLUS_END_FRAC * h + 1e-9 and abs(q[0] - px) <= _PLUS_ARM_FRAC * w
                                 for q in pts)
    return reaches(x0, cy) and reaches(x1, cy) and reaches(cx, y0) and reaches(cx, y1)


class _Dash(list):
    """A short thin shape (a polygon) that may be a minus sign; `idx` is
    the drawing step of its path."""

    def __init__(self, poly, idx):
        super().__init__(poly)
        self.idx = idx


_READ_QUALITY = 0.75        # a word reads as a number at quality 0.75 or more
_EXP_MINUS_MID_FRAC = 0.45  # an exponent's minus: above 0.45 of the word's height
_EXP_MINUS_MAX_FRAC = 0.6   # and under 0.6 of it wide
_EXP_RAISE_FRAC = 0.2       # exponent glyphs raised by 0.2 of the height


def _exponent_minus(word, best, dashes, *, page):
    """'10^2' whose exponent's minus sign was drawn as a separate thin dash
    (between the 10 and the exponent, raised to the exponent's height) is
    10^-2.  Returns the (word, reading) pair, corrected if so."""
    rot, q, text, wb = best
    m = re.fullmatch(r"([\d.]*)\^(\d+)", text)
    if not m or q < _READ_QUALITY:
        return word, best
    H = wb[3] - wb[1]
    boxes = [bbox_of([to_frame(p, rot) for poly in gl["polys"] for p in poly]) for gl in word]
    for d in dashes:
        db = bbox_of([to_frame(p, rot) for p in d])
        cx, cy = (db[0] + db[2]) / 2, (db[1] + db[3]) / 2
        if not (wb[0] < cx < wb[2] and wb[1] + _EXP_MINUS_MID_FRAC * H < cy < wb[3] and db[2] - db[0] < _EXP_MINUS_MAX_FRAC * H):
            continue
        left = [b for b in boxes if b[2] <= cx]
        right = [b for b in boxes if b[0] >= cx]
        # the dash sits between the mantissa and the (smaller, raised) exponent
        if left and right and min(b[1] for b in right) > min(b[1] for b in left) + _EXP_RAISE_FRAC * H:
            page.minus_paths.add(d.idx)        # text, not a tick mark
            return word, (rot, q, "%s^-%s" % (m.group(1), m.group(2)), wb)
    return word, best


_EXP_MIN_FRAC = 0.4       # a split exponent 0.4 to 0.85 of the base's height
_EXP_MAX_FRAC = 0.85      # (the tallest exponent)
_EXP_GAP_FRAC = 1.6       # within 1.6 heights of the base
_EXP_HIGH_FRAC = 0.6      # its middle above 0.6 of the base's height
_EXP_DASH_FRAC = 0.1      # a minus between them within 0.1 of the height
_EXP_DASH_LOW_FRAC = 0.2  # and no lower than 0.2 of it below the exponent


def _join_split_exponents(readings, read, dashes, page_rot, *, page):
    """'10' followed by a small raised number (a superscript whose minus
    sign was drawn as a separate thin dash) is one label 10^n."""
    out = list(readings)
    used = set()
    for i, (word, best) in enumerate(out):
        rot = page_rot if page_rot is not None else best[0]
        text, q, wb = read(word, rot)
        if q < _READ_QUALITY or not text.endswith("10") or "^" in text:
            continue
        H = wb[3] - wb[1]
        for j, (w2, _) in enumerate(out):
            if j == i or j in used:
                continue
            t2, q2, eb = read(w2, rot)
            if q2 < _READ_QUALITY or not re.fullmatch(r"\d+", t2):
                continue
            h2 = eb[3] - eb[1]
            if not (_EXP_MIN_FRAC * H <= h2 <= _EXP_MAX_FRAC * H and wb[2] <= eb[0] <= wb[2] + _EXP_GAP_FRAC * H
                    and (eb[1] + eb[3]) / 2 > wb[1] + _EXP_HIGH_FRAC * H):
                continue
            sign = ""
            for d in dashes:
                db = bbox_of([to_frame(p, rot) for p in d])
                if (wb[2] - _EXP_DASH_FRAC * H <= db[0] and db[2] <= eb[0] + _EXP_DASH_FRAC * H and
                        eb[1] - _EXP_DASH_LOW_FRAC * H <= (db[1] + db[3]) / 2 <= eb[3]):
                    sign = "-"
                    page.minus_paths.add(d.idx)
            merged = word + w2
            out[i] = (merged, (rot, min(q, q2), text + "^" + sign + t2,
                               (wb[0], wb[1], eb[2], max(wb[3], eb[3]))))
            used.add(j)
            break
    return [r for k, r in enumerate(out) if k not in used]


_PERCENT_MIN = 4   # a '%' is stripped from words of 4 glyphs or more
_SLASH_FRAC = 0.8  # its slash 0.8 of the tallest glyph
_RING_LO = 0.3     # its rings 0.3 to 0.65 of it
_RING_HI = 0.65    # (the biggest ring)


def _strip_percent(fr):
    """A trailing '%' drawn as three separate shapes (two small rings and a
    slash): drop it from the glyph list [(polys, bbox)], sorted along the
    line.  Returns (glyphs, found)."""
    if len(fr) < _PERCENT_MIN:
        return fr, False
    hmax = max(b[3] - b[1] for _, b in fr)
    tail = fr[-3:]
    # (the rings' holes may be counted with the slash, whose box holds them)
    slash = [g for g in tail if g[1][3] - g[1][1] >= _SLASH_FRAC * hmax]
    rings = [g for g in tail if _RING_LO * hmax <= g[1][3] - g[1][1] <= _RING_HI * hmax]
    if len(slash) != 1 or len(rings) != 2:
        return fr, False
    sb = slash[0][1]
    (_, r1), (_, r2) = sorted(rings, key=lambda g: g[1][0])
    c1 = ((r1[0] + r1[2]) / 2, (r1[1] + r1[3]) / 2)
    c2 = ((r2[0] + r2[2]) / 2, (r2[1] + r2[3]) / 2)
    # upper ring on the left, lower ring on the right, the slash between
    if c1[1] > c2[1] and sb[0] - _RING_LO * hmax <= c1[0] <= sb[2] and \
            sb[0] <= c2[0] <= sb[2] + _RING_LO * hmax:
        return fr[:-3], True
    return fr, False


_WORD_MAX = 12      # words longer than 12 glyphs are no tick labels
_VOTE_MIN = 3       # words of 3 real glyphs or more vote for the page's direction
_VOTE_MARGIN = 0.2  # a two-glyph word votes when 0.2 better one way
_PAGE_ROT_MARGIN = 0.1  # a longer word takes the page's direction when it reads within 0.1 as well so


def outlined_text(paths, blobs=None, covers=(), read_parts=None, *, page):
    """Find words drawn as filled outlines and read the numeric ones.

    Returns (text items like those of the interpreter, set of
    (path idx, subpath no) that belong to text and are not markers).
    Unreadable words are appended to `blobs` (as text items without text),
    and outline parts hidden under a later opaque box (`covers`) are
    ignored."""
    parts, dashes, markerlike, stems = _glyph_parts(paths, covers, page=page)
    if not parts:
        return [], set()
    markerlike_keys = {(g[0], g[1]) for g in markerlike}
    words = _words_with_markerlike(
        _split_lines(_group_words(_near_real(_merge_repeated(_group_glyphs(parts + markerlike)), markerlike_keys))),
        markerlike_keys)

    def n_real(word):          # glyphs that are not marker-like ('.', 'o')
        return sum(1 for g in word if not set(g["members"]) <= markerlike_keys)
    cache = {}

    def read(word, rot):       # _read_word, each word and direction read once
        key = (tuple(id(g) for g in word), rot)
        got = cache.get(key)
        if got is None:
            got = cache[key] = _read_word(word, rot)
        return got
    readings = []
    for word in words:
        if len(word) > _WORD_MAX:          # far too long for a tick label
            readings.append((word, (0, 0.0, "", (0, 0, 0, 0))))
            continue
        # read the word in each of the four directions, keep the best
        best = None
        for rot in (0, 90, -90, 180):
            text, q, wb = read(word, rot)
            if best is None or q > best[1]:
                best = (rot, q, text, wb)
        readings.append((word, best))
    readings = _split_unread(readings, read, markerlike_keys)
    words = [word for word, _ in readings]
    # short words (one or two glyphs) are ambiguous: use the reading
    # direction that the longer numeric words on the page agree on
    # (marker-like glyphs do not count towards the length: a full stop must
    # not let "0.5" vote where "05" would not)
    votes = collections.Counter(
        rot for word, (rot, q, text, wb) in readings
        if n_real(word) >= _VOTE_MIN and q >= _READ_QUALITY and parse_number(text) is not None)
    # words of two real glyphs vote too when they read clearly better one
    # way than any other (3576042-018: matplotlib's outlined "0.1" ... "0.8"
    # outvote "(b)" of a caption, read upside down as "191", so that the x
    # labels' "6" and "9" are read upright)
    for word, (rot, q, text, _wb) in readings:
        if n_real(word) == 2 and q >= _READ_QUALITY and parse_number(text) is not None and \
                all(read(word, r)[1] <= q - _VOTE_MARGIN for r in (0, 90, -90, 180) if r != rot):
            votes[rot] += 1
    page_rot = max(votes, key=votes.get) if votes else None
    readings = [_exponent_minus(word, best, dashes, page=page) for word, best in readings]
    readings = _join_split_exponents(readings, read, dashes, page_rot, page=page)
    texts, used = [], set()
    # an unreadable "word" made only of plain upright rectangles is the
    # segments of bars standing side by side, not a label
    # (Memory_systems_cacheDRAMdisk-051: the stacks of a bar chart offered
    # as category labels beside its axis)
    boxy = {(g[0], g[1]) for g in parts + markerlike
            if _upright_rect(g[2], g[3])}
    used.update(_letter_dots(markerlike, stems, {m for word in words for g in word
                                                 for m in g["members"]}))
    # diamonds are never letters: one in a word that reads as no number is
    # a marker beside other shapes (seen: data points on a fitted curve
    # drawn as a chain of small filled slivers)
    crowded = _crowded_words(parts + markerlike)
    by_idx = {p["idx"]: p for p in paths}
    diamonds = set()
    for key in markerlike_keys:
        p = by_idx.get(key[0])
        if p is not None and isinstance(key[1], int) and key[1] < len(p["subpaths"]):
            c = classify_subpath(p["subpaths"][key[1]])
            if c and c["shape"] in ("diamond", "thin-diamond"):
                diamonds.add(key)
    for word, best in readings:
        if len(word) < _VOTE_MIN and page_rot is not None:
            # a short word is read in the page's direction - unless it reads
            # well as a number in its own direction and that direction is
            # not the page's turned upside down (6 / 9): R writes y labels
            # sideways and x labels upright on one plot
            own_rot, own_q, own_text, _ = best
            keep_own = (own_rot != page_rot and abs(own_rot - page_rot) != 180 and
                        own_q >= _READ_QUALITY and parse_number(own_text) is not None)
            if not keep_own:
                text, q, wb = read(word, page_rot)
                best = (page_rot, q, text, wb)
        elif page_rot is not None and abs(best[0] - page_rot) == 180:
            # a longer word that reads as a number the page's way up too,
            # nearly as well, is read so - not upside down: 2518106-005's
            # years, turned a quarter, read best the other way round as
            # "9661", "6661" (1996, 1999: 0.95 against 0.94)
            text, q, wb = read(word, page_rot)
            if q >= _READ_QUALITY and q >= best[1] - _PAGE_ROT_MARGIN and parse_number(text) is not None:
                best = (page_rot, q, text, wb)
        rot, q, text, wb = best
        if q >= _READ_QUALITY and parse_number(text) is not None and not crowded(word):
            texts.append(_text_item(word, rot, text, wb))
            if read_parts is not None:      # (the parts of words read as text)
                read_parts.update(m for gl in word for m in gl["members"])
        else:
            word = [gl for gl in word if not set(gl["members"]) <= diamonds]
            if word and blobs is not None and not all(
                    all(m in boxy for m in gl["members"]) for gl in word):
                blobs.extend(_blob_items(word, dashes))
        for gl in word:
            used.update(gl["members"])
    return texts, used


_RECT_FILL = 0.98  # a contour filling 98% of its box is an upright rectangle
_BOXY_MIN_PT = 2.0  # one 2 pt thick or more and twice as long is a bar, no glyph
_BOXY_RATIO = 2.0


def _upright_rect(poly, b):
    """A contour that fills its bounding box: a plain upright rectangle."""
    area = (b[2] - b[0]) * (b[3] - b[1])
    return area > 0 and len(poly) >= 4 and abs(polygon_area(poly)) >= _RECT_FILL * area


_CROWDED = 3  # a word overlapped by 3 other shapes is crowded


def _crowded_words(shapes):
    """A test for words overlapped by three or more other filled shapes: a
    label stands clear (one shape may touch it, such as an axis-break
    wiggle), but slivers of error bars and markers traced from a bitmap
    (hundreds of overlapping pieces) can read as '1' or '-1'."""
    if not shapes:
        return lambda _word: False
    grid = BoxGrid(max(median(max(g[3][2] - g[3][0], g[3][3] - g[3][1]) for g in shapes), 1.0))
    for g in shapes:
        grid.add(((g[0], g[1]), g[3]), g[3])

    def crowded(word):
        mine = {m for gl in word for m in gl["members"]}
        x0 = min(gl["box"][0] for gl in word)
        y0 = min(gl["box"][1] for gl in word)
        x1 = max(gl["box"][2] for gl in word)
        y1 = max(gl["box"][3] for gl in word)
        n = 0
        for key, b in grid.near((x0, y0, x1, y1)):
            if key not in mine and b[0] < x1 and b[2] > x0 and b[1] < y1 and b[3] > y0:
                n += 1
                if n >= _CROWDED:
                    return True
        return False
    return crowded


_SPLIT_MAX = 40      # words over 40 glyphs are not split
_SPLIT_REACH = 0.25  # split with a tighter reach: 0.25 of the bigger glyph


def _split_unread(readings, read, markerlike_keys):
    """A word that reads as no number may be a label run into a nearby word
    of big glyphs (a y tick label "0.50" 3.5 pt from the sideways axis title,
    whose 8 pt letters reach that far): regroup its glyphs with a tighter
    reach (0.25 of the bigger glyph) and read the pieces.  Only for words of
    up to 40 glyphs."""
    out = []
    for word, best in readings:
        _rot, q, text, _wb = best
        if (q >= _READ_QUALITY and parse_number(text) is not None) or len(word) > _SPLIT_MAX or len(word) < 2:
            out.append((word, best))
            continue
        pieces = _words_with_markerlike(_group_words(word, reach=_SPLIT_REACH), markerlike_keys)
        if len(pieces) < 2:
            out.append((word, best))
            continue
        got = []
        for piece in pieces:
            pb = None
            # (one glyph alone is no label here: a round fragment of a
            # clipped marker reads as "0")
            if 2 <= len(piece) <= _WORD_MAX:
                for r in (0, 90, -90, 180):
                    t, qq, b = read(piece, r)
                    if pb is None or qq > pb[1]:
                        pb = (r, qq, t, b)
            got.append((piece, pb or (0, 0.0, "", (0, 0, 0, 0))))
        # only a split that frees a number counts (a word of letters stays
        # whole: it may be a category label)
        if any(b[1] >= _READ_QUALITY and parse_number(b[2]) is not None for _, b in got):
            out.extend(got)
        else:
            out.append((word, best))
    return out


def _near_real(glyphs, markerlike_keys, reach=6.0):
    """The glyphs that may be part of a word: the real ones, and marker-
    like ones ('o', '.') within `reach` sizes of a real one - a word of
    marker-like shapes alone is no text (_words_with_markerlike), so the
    rest can only make markers into words, or join real fragments in a
    cloud of markers into clusters further apart than that.  460-201's
    two scatter plots hold 150 000 open circles; grouping them all into
    "words" took four minutes, for nothing."""
    real, ml = [], []
    for g in glyphs:
        (ml if set(g["members"]) <= markerlike_keys else real).append(g)
    if not ml:
        return glyphs
    if not real:
        return []
    def size(g):
        b = g["box"]
        return max(b[2] - b[0], b[3] - b[1], 1e-6)
    # each real glyph's box grown by its reach, filed by cell: a marker-like
    # shape looks only at the cells it lies in (searching every real glyph
    # within the biggest one's reach gathered sets of thousands per shape)
    grown = []
    for g in real:
        r, lim = g["box"], reach * size(g)
        grown.append((r[0] - lim, r[1] - lim, r[2] + lim, r[3] + lim))
    grid = BoxGrid(max(1.0, median(max(u[2] - u[0], u[3] - u[1]) for u in grown)))
    for k, u in enumerate(grown):
        grid.add(k, u)
    # (only distance: dropping marker-like shapes that overlap others too
    # cut real fragments in a cloud of markers loose from their unreadable
    # clusters, read alone as "1" - cumulative-evol-hollywood-film-crews-007)
    near = []
    for g in ml:
        b = g["box"]
        if any(b[0] < u[2] and u[0] < b[2] and b[1] < u[3] and u[1] < b[3]
               for u in (grown[k] for k in grid.near(b))):
            near.append(g)
    keep = {id(g) for g in real} | {id(g) for g in near}
    return [g for g in glyphs if id(g) in keep]       # (in their order)


_CAPITAL_SLACK = 0.5   # capitals reach above small letters by half a glyph
_SINGLE_SPAN = 1.5     # a word of one glyph spans under 1.5 glyphs
_MARKERLIKE_MAX = 1.6  # marker-like glyphs join words when no bigger than 1.6 glyphs


def _words_with_markerlike(words, markerlike_keys):
    """Shapes that look like markers - an 'o' (a circle with a round hole),
    a full stop (a small square) - are characters only inside a word of
    real characters: no bigger than they are, not overlapping another
    glyph (characters of a word never overlap; a run of markers does), and
    within the line of the word's real characters.  A word of marker-like
    shapes alone is markers (stacked open circles, say), not text.
    "No bigger" allows a capital among small letters ('N' of "New")."""
    def size(g):
        return max(g["box"][2] - g["box"][0], g["box"][3] - g["box"][1])

    out = []
    lone = []
    for word in words:
        real = [g for g in word if not set(g["members"]) <= markerlike_keys]
        if not real:
            if len(word) == 1:
                lone.append(word[0])
            continue
        big = max(size(g) for g in real)
        rx0 = min(g["box"][0] for g in real)
        ry0 = min(g["box"][1] for g in real)
        rx1 = max(g["box"][2] for g in real)
        ry1 = max(g["box"][3] for g in real)
        slack = _CAPITAL_SLACK * big                 # (capitals reach above small letters)
        horizontal = rx1 - rx0 >= ry1 - ry0       # the line the real glyphs form
        # real glyphs that make one letter ('i' and its dot) set no direction
        single = rx1 - rx0 < _SINGLE_SPAN * big and ry1 - ry0 < _SINGLE_SPAN * big
        keep = []
        overlaps_any = _overlap_test(word)
        real_ids = {id(g) for g in real}
        for g in word:
            if id(g) in real_ids:
                keep.append(g)
                continue
            b = g["box"]
            in_line = (ry0 - slack <= b[1] and b[3] <= ry1 + slack) if horizontal or single \
                else False
            if not horizontal or single:
                in_line = in_line or (rx0 - slack <= b[0] and b[2] <= rx1 + slack)
            if size(g) <= _MARKERLIKE_MAX * big and in_line and not overlaps_any(g, word):
                keep.append(g)
        out.append(keep)
    # a word of one marker-like letter ("C" of "C Arrays") is a word when a
    # word of three letters or more follows it on its line: as tall as that
    # word's tallest letter and on its baseline (within a tenth of its
    # height), less than a letter's height before it - heuristics-improve-
    # precision-erroneous-010's outlined legend names; a lone "C" was a
    # filled circle in the plot, and markers there kept its bars unread
    # (words filed by their left end; a lone shape among others of its
    # size within three heights is a marker of a set: cumulative-evol-
    # hollywood-film-crews-007's circles beside their labels)
    starts = {}
    for word in out:
        if len(word) < _LONE_NEXT_MIN:
            continue
        w0 = min(q["box"][0] for q in word)
        top = max(q["box"][3] for q in word)
        bottom = median(q["box"][1] for q in word)      # (its baseline: "y" reaches below)
        if max(q["box"][2] for q in word) - w0 < 2 * (top - bottom):
            continue                 # (a word along a line across the page only)
        starts.setdefault(int(w0 // _LONE_CELL_PT), []).append((w0, bottom, top))
    lone_cells = {}
    for g in lone:
        b = g["box"]
        lone_cells.setdefault((int(b[0] // _LONE_CELL_PT), int(b[1] // _LONE_CELL_PT)), []).append(b)
    for g in lone:
        b = g["box"]
        h = b[3] - b[1]
        if h <= 0:
            continue
        i, j = int(b[0] // _LONE_CELL_PT), int(b[1] // _LONE_CELL_PT)
        if any(o is not b and abs((o[3] - o[1]) - h) <= _LONE_LEVEL * h and
               abs(o[0] - b[0]) <= _LONE_CROWD * h and abs(o[1] - b[1]) <= _LONE_CROWD * h
               for di in (-1, 0, 1) for dj in (-1, 0, 1) for o in lone_cells.get((i + di, j + dj), ())):
            continue
        for c in (int(b[2] // _LONE_CELL_PT), int(b[2] // _LONE_CELL_PT) + 1):
            if any(0 < w0 - b[2] < h and abs(b[1] - bottom) <= _LONE_LEVEL * h and abs(b[3] - top) <= _LONE_LEVEL * h
                   for w0, bottom, top in starts.get(c, ())):
                out.append([g])
                break
    return out


_LONE_NEXT_MIN = 3   # a lone marker-like letter: before a word of 3 letters or more
_LONE_LEVEL = 0.1    # level with it within a tenth of its height
_LONE_CROWD = 3      # and no other of its size within 3 heights
_LONE_CELL_PT = 10   # (filed in cells of 10 pt)


_OVERLAP_FRAC = 0.1       # glyphs overlap when they share 10% of the smaller's area
_OVERLAP_MAX_WORD = 64    # words tested glyph by glyph up to 64 glyphs
_OVERLAP_REACH_PT = 0.05  # the least reach of the overlap grid (pt)


def _overlap_test(word):
    """overlaps_any(g, word): does glyph g overlap (by more than a tenth of
    the smaller box) another glyph of its word?  Big words (runs of
    overlapping marker fragments: thousands of shapes) use a grid."""
    def overlap(a, b):
        w = min(a[2], b[2]) - max(a[0], b[0])
        h = min(a[3], b[3]) - max(a[1], b[1])
        if w <= 0 or h <= 0:
            return False
        area = min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1]))
        return w * h > _OVERLAP_FRAC * max(area, 1e-12)

    if len(word) <= _OVERLAP_MAX_WORD:
        return lambda g, _w: any(o is not g and overlap(g["box"], o["box"]) for o in word)
    grid = BoxGrid(max(median(max(o["box"][2] - o["box"][0], o["box"][3] - o["box"][1])
                              for o in word), _OVERLAP_REACH_PT))
    for k, o in enumerate(word):
        grid.add(k, o["box"])
    index = {id(o): k for k, o in enumerate(word)}

    def test(g, _w):
        me = index[id(g)]
        return any(k != me and overlap(g["box"], word[k]["box"]) for k in grid.near(g["box"]))
    return test


_EMPTY_MIN_PT = 0.5     # a contour of no area 0.5 pt or more long paints nothing
_GLYPH_MAX_PT = 30      # a shape over 30 pt is far larger than a glyph
_BAR_LETTER_MAX_PT = 6  # an upright bar under 6 pt may be a letter
_BAR_TALL = 2.5         # a tall bar: 2.5 times as tall as wide
_BAR_REACH_FRAC = 0.6   # letters within 0.6 of its height
_BAR_LETTER_HI = 1.4    # of 0.6 to 1.4 times its height
_BAR_LEVEL_FRAC = 0.7   # level with it over 0.7 of its height
_STEM_TALL = 1.8        # a stem is over 1.8 median heights tall
_STEM_THIN = 4          # and over 4 times as tall as wide


def _glyph_parts(paths, covers, *, page):
    """Contours of filled paths that may be characters:
    [(path idx, subpath no, polygon, bbox, rgb)], the short thin shapes
    that may be minus signs, and the contours of paths made only of
    marker-like shapes (letters such as 'o' and '.' look like markers;
    see _words_with_markerlike)."""
    cover_ix = CoverIndex(covers) if covers else None
    parts = []
    dashes = []            # short thin shapes: tick marks or minus signs
    markerlike = []        # contours of paths made only of marker shapes (or
                           # round letters): text only beside real letters
    stems = []             # thin straight bars: stems of 'i' and 'j' (boxes)
    bars = []              # the same as glyph parts (see the end)
    # colours of marker circles: a single round shape of such a colour is a
    # marker (or its converted outline ring), never a character - characters
    # like 'o' or '0' come with a hole, i.e. two contours
    marker_rgb = set()
    # (a disc rebuilt by the normalisation stage is no glyph)
    paths = [p for p in paths if not p.get("rebuilt")]
    for p in paths:
        if p["fill"] and len(p["subpaths"]) == 1:
            c = classify_subpath(p["subpaths"][0])
            if c and c["shape"] == "circle":
                marker_rgb.add(p["fill_rgb"])
    for p in paths:
        if not p["fill"] or p["stroke"]:
            continue
        subs = p["subpaths"]
        if len(subs) == 1 and p["fill_rgb"] in marker_rgb and _round_blob(subs[0]):
            # a marker disc - or a round letter ('c', 'o', '.') beside other
            # letters: decided by _words_with_markerlike (flattened only if
            # the page has characters at all: see the end)
            if subs[0]["segs"]:
                markerlike.append(("disc", p["idx"], subs[0], p["fill_rgb"]))
            continue
        info = []
        for k, sp in enumerate(subs):
            if sp["segs"]:
                poly = flatten_subpath(sp)
                info.append((k, poly, bbox_of(poly), sp))
        if not info:
            continue
        # a filled straight line paints nothing: 3576042-018 (matplotlib)
        # fills each tick mark, a single line segment, and that empty
        # contour joined the label below it into one unreadable word (tiny
        # curved specks of no area are kept: the glyph fragments of
        # cumulative-evol-hollywood-film-crews-007)
        if len(info) == 1 and all(g[0] == "l" for g in info[0][3]["segs"]):
            b = info[0][2]
            if max(b[2] - b[0], b[3] - b[1]) >= _EMPTY_MIN_PT and abs(polygon_area(info[0][1])) < 1e-4:
                continue
        big = max(max(b[2] - b[0], b[3] - b[1]) for _, _, b, _ in info)
        if big > _GLYPH_MAX_PT:                               # far larger than a glyph
            continue
        if len(info) == 1 and _upright_rect(info[0][1], info[0][2]):
            b = info[0][2]
            lo, hi = sorted((b[2] - b[0], b[3] - b[1]))
            if lo >= _BOXY_MIN_PT and hi >= _BOXY_RATIO * lo:
                # a solid oblong this thick is a bar (or a segment of
                # one), no glyph: 2028-36058-001-007's stacked bars 5.8 pt
                # thick, the darkest as black as the outlined names beside
                # them, joined every row's name and value into one "word"
                continue
        if all(classify_subpath(sp) is not None or thin_rect_line(sp) is not None
               for _, _, _, sp in info):
            is_bar = len(info) == 1 and thin_rect_line(info[0][3]) is not None
            if is_bar:
                stems.append(info[0][2])
                bars.append((p["idx"], info[0][0], info[0][1], info[0][2], p["fill_rgb"]))
            if is_bar and big < _BAR_LETTER_MAX_PT:
                dashes.append(_Dash(info[0][1], p["idx"]))  # maybe a minus sign
            elif all(classify_subpath(sp) is not None for _, _, _, sp in info):
                # markers - or letters that look like them ('o', '.'): text
                # only if they join a word of real characters
                markerlike.extend((p["idx"], k, poly, b, p["fill_rgb"]) for k, poly, b, _ in info)
            elif len(info) >= 2:
                # marker shapes and thin bars in one path: a letter such as
                # 'i', 'j', '!' (a dot and a stem)
                markerlike.extend((p["idx"], k, poly, b, p["fill_rgb"]) for k, poly, b, _ in info)
                stems.extend(b for _, _, b, sp in info if thin_rect_line(sp) is not None)
            continue                               # markers / lines only
        for k, poly, b, _sp in info:
            if cover_ix is not None:
                hid = cover_ix.over((b[0] + b[2]) / 2, (b[1] + b[3]) / 2, p["idx"])
                if hid:                            # painted over: not visible
                    page.hiding_paths.update(hid)
                    continue
            parts.append((p["idx"], k, poly, b, p["fill_rgb"]))
    if not parts:
        return parts, dashes, [], stems           # (outlined_text stops here)
    full = []
    for m in markerlike:
        if m[0] == "disc":
            _, idx, sp, rgb = m
            poly = flatten_subpath(sp)
            b = bbox_of(poly)
            if max(b[2] - b[0], b[3] - b[1]) <= _GLYPH_MAX_PT:
                full.append((idx, 0, poly, b, rgb))
        else:
            full.append(m)
    markerlike = full
    # an upright bar between two glyphs of its colour and height is a
    # letter ('I', 'l', '1'): 3576042-018's outlined legend name "HINDBR"
    # fell apart at its 'I', and the 'H' alone was taken for a marker (a
    # tick mark has no glyph level with it on both sides)
    # (the glyphs - and the bars taken for letters so far - filed by box:
    # every bar against every glyph took minutes
    # on pages of tens of thousands of each - 2204.07073-010, Logic-
    # ProbPragSyllogistic_Reasoning-013)
    tall = [bar for bar in bars if bar[3][3] - bar[3][1] >= _BAR_TALL * (bar[3][2] - bar[3][0])]
    others = parts + markerlike
    if tall and others:
        index = BoxGrid(max(1.0, median(bar[3][3] - bar[3][1] for bar in tall)))
        for k, g in enumerate(others):
            index.add(k, g[3])
    for bar in tall:
        b = bar[3]
        h = b[3] - b[1]
        reach = _BAR_REACH_FRAC * h
        left = right = False
        for k in index.near(b, reach):
            g = others[k]
            gb = g[3]
            gh = gb[3] - gb[1]
            if g[4] == bar[4] and _BAR_REACH_FRAC * h <= gh <= _BAR_LETTER_HI * h and \
                    min(gb[3], b[3]) - max(gb[1], b[1]) >= _BAR_LEVEL_FRAC * h:
                left = left or 0 <= b[0] - gb[2] <= reach
                right = right or 0 <= gb[0] - b[2] <= reach
                if left and right:
                    break
        if left and right:
            markerlike.append(bar)
            index.add(len(others), b)          # (a letter for the bars after it)
            others.append(bar)
    # tall slender pieces (axis-break wiggles, brackets) are no digits and
    # would glue neighbouring labels into one unreadable word
    hmed = median(g[3][3] - g[3][1] for g in parts)
    parts = [g for g in parts
             if not (g[3][3] - g[3][1] > _STEM_TALL * hmed and
                     g[3][3] - g[3][1] > _STEM_THIN * (g[3][2] - g[3][0]))]
    return parts, dashes, markerlike, stems


_DOT_CELL_STEMS = 10     # dots filed in cells of 10 stem widths
_DOT_REACH_SIZES = 1.5   # an i's dot within 1.5 of its size of the stem
_DOT_CENTRE_SIZES = 0.6  # centred on it within 0.6 of its size
_DOT_GAP_SIZES = 0.2     # overlapping it by at most 0.2 of its size


def _letter_dots(markerlike, stems, in_words):
    """The dots of 'i' and 'j': a small marker-like shape (a tiny square or
    disc) just beyond one end of a thin bar, centred on it and smaller than
    it.  The bar is set aside as a possible minus sign or tick, so the dot
    finds no character to join; without this it would be reported as a
    marker.  Either end, so that turned text is covered too.  Returns the
    (path idx, subpath no) of the dots."""
    dots = set()
    if not stems:
        return dots
    grid = BoxGrid(max(_DOT_CELL_STEMS * median(min(s[2] - s[0], s[3] - s[1]) for s in stems), 1.0))
    for s in stems:
        grid.add(s, s)
    for idx, k, _poly, b, _rgb in markerlike:
        if (idx, k) in in_words:
            continue
        w, h = b[2] - b[0], b[3] - b[1]
        sz = max(w, h)
        cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
        for s in grid.near(b, _DOT_REACH_SIZES * sz):
            sw, sh = s[2] - s[0], s[3] - s[1]
            # (a dot is about as wide as its stem: a marker disc at the end
            # of a thin error bar is several times wider)
            if sh >= sw:                         # vertical bar: dot above or below
                if sh < _DOT_REACH_SIZES * sz or abs(cx - (s[0] + s[2]) / 2) > _DOT_CENTRE_SIZES * sz or w > 2 * sw:
                    continue
                gap = max(b[1] - s[3], s[1] - b[3])
            else:                                # horizontal bar: dot left or right
                if sw < _DOT_REACH_SIZES * sz or abs(cy - (s[1] + s[3]) / 2) > _DOT_CENTRE_SIZES * sz or h > 2 * sh:
                    continue
                gap = max(b[0] - s[2], s[0] - b[2])
            if -_DOT_GAP_SIZES * sz <= gap <= _DOT_REACH_SIZES * sz:
                dots.add((idx, k))
                break
    return dots


_ROUND_ASPECT = 0.8  # a round blob: sides 0.8 of each other or more
_ROUND_CURVES = 3    # drawn with 3 curves or more


def _round_blob(sp):
    """A single round shape made of curves (a marker disc, not a glyph)."""
    x0, y0, x1, y1 = subpath_bbox(sp)
    w, h = x1 - x0, y1 - y0
    return (w > 0 and h > 0 and min(w, h) / max(w, h) > _ROUND_ASPECT and
            sum(1 for s in sp["segs"] if s[0] == "c") >= _ROUND_CURVES)


def _group_glyphs(parts):
    """Glyphs = an outer contour plus the contours of the same path that lie
    inside it (holes such as the inside of '0').  Each glyph is a dict with
    its path, box, polygons, members (path idx, subpath no) and colour."""
    parts = sorted(parts, key=lambda g: -((g[3][2] - g[3][0]) * (g[3][3] - g[3][1])))
    glyphs = []
    by_path = {}
    for path_idx, k, poly, b, rgb in parts:
        for gl in by_path.get(path_idx, ()):
            if encloses(gl["box"], b, 1e-6):
                gl["polys"].append(poly)
                gl["members"].append((path_idx, k))
                break
        else:
            gl = {"path": path_idx, "box": b, "polys": [poly],
                  "members": [(path_idx, k)], "rgb": rgb}
            glyphs.append(gl)
            by_path.setdefault(path_idx, []).append(gl)
    return glyphs


def _merge_repeated(glyphs):
    """A glyph drawn again in the same place (same colour, box and outline,
    to 0.01 pt) is one glyph: its repeats join its members (they are text,
    not markers) but add no outline.  cumulative-evol-hollywood-film-crews-007
    draws its axes and tick labels up to four times over; each "1910" was
    eight overlapping glyphs, no line of text, and no label was read."""
    def shape(gl):
        return tuple(tuple((round(q[0], 2), round(q[1], 2)) for q in poly)
                     for poly in sorted(gl["polys"], key=len))
    # (outlines compared only between glyphs of one colour and box: their
    # keys for every glyph cost 460-201 seconds)
    out, seen = [], {}                # (colour, box) -> [[glyph, its outline or None]]
    for gl in glyphs:
        key = (gl["rgb"], tuple(round(v, 2) for v in gl["box"]))
        firsts = seen.get(key)
        if firsts is None:
            seen[key] = [[gl, None]]
            out.append(gl)
            continue
        mine = shape(gl)
        for entry in firsts:
            if entry[1] is None:
                entry[1] = shape(entry[0])
            if entry[1] == mine:
                entry[0]["members"].extend(gl["members"])
                break
        else:
            firsts.append([gl, mine])
            out.append(gl)
    return out


def _group_words(glyphs, reach=0.45):
    """Words = glyphs of one colour closer to each other than 0.45 times
    the bigger glyph's size.

    Pages can hold 100 000+ shapes of very different sizes (clipped marker
    fragments of 0.1 pt beside 7 pt glyphs), so glyphs are filed by size
    class (powers of two), each class in a grid of cells as big as its
    biggest glyph.  Each glyph looks for partners in its own class and the
    bigger ones, within 0.45 times the biggest size of that class (a pair
    joins within reach of its bigger glyph): the cells of a bigger class are
    big, so a lookup touches only a few cells, and small glyphs are never
    scanned cell by cell from a big one.  Each pair is examined once."""
    n = len(glyphs)
    sets = DisjointSets(n)
    parent = sets.parent
    find = sets.find
    boxes = [g["box"] for g in glyphs]
    rgbs = [g["rgb"] for g in glyphs]
    size = [max(b[2] - b[0], b[3] - b[1], 1e-6) for b in boxes]
    klass = [math.floor(math.log2(s)) for s in size]
    # glyphs of one colour and size class whose middles share a cell of
    # reach x 2^k / 1.5 are within reach of each other (their gap is no
    # more than the distance of their middles, under the least reach of
    # the class): each such bucket is one word at once, and the buckets
    # are then paired, members compared only until one pair joins (each
    # bucket is joined within) and not at all when the two are joined
    # already - 460-201's 14 000 glyphs and marker pieces, piled up, made
    # 54 million pairs to look at (20 s, now under 2)
    buckets = {}
    for i in range(n):
        k = klass[i]
        f = reach * 2.0 ** k / 1.5
        b = boxes[i]
        key = (k, rgbs[i], math.floor((b[0] + b[2]) / 2 / f), math.floor((b[1] + b[3]) / 2 / f))
        got = buckets.get(key)
        if got is None:
            buckets[key] = [i]
        else:
            got.append(i)
            parent[find(i)] = find(got[0])
    blist = []                        # (members, class, colour, box of the members)
    for (k, rgb, _gx, _gy), members in buckets.items():
        bb = [boxes[i] for i in members]
        blist.append((members, k, rgb, (min(b[0] for b in bb), min(b[1] for b in bb),
                                        max(b[2] for b in bb), max(b[3] for b in bb))))
    grids = {}
    for bi, (_m, k, _rgb, box) in enumerate(blist):
        grid = grids.get(k)
        if grid is None:
            grid = grids[k] = BoxGrid(2.0 ** (k + 1))
        grid.add(bi, box)
    order = sorted(grids)
    for bi, (mi, ki, rgb, abox) in enumerate(blist):
        ax0, ay0, ax1, ay1 = abox
        for k in order:
            if k < ki:
                continue
            same = k == ki
            for bj in grids[k].near(abox, reach * 2.0 ** (k + 1)):
                if (same and bj <= bi) or blist[bj][2] != rgb:
                    continue                  # (a pair in one class: from its first bucket)
                mj, _kj, _rj, cbox = blist[bj]
                if find(mi[0]) == find(mj[0]):
                    continue                  # (joined already)
                # (no pair can join when the members' boxes are beyond the
                # widest reach of the two buckets)
                cx0, cy0, cx1, cy1 = cbox
                dx = cx0 - ax1 if cx0 > ax1 else (ax0 - cx1 if ax0 > cx1 else 0.0)
                dy = cy0 - ay1 if cy0 > ay1 else (ay0 - cy1 if ay0 > cy1 else 0.0)
                if math.hypot(dx, dy) >= reach * 2.0 ** (k + 1):
                    continue
                joined = False
                for i in mi:
                    bx0, by0, bx1, by1 = boxes[i]
                    si = size[i]
                    for j in mj:
                        jx0, jy0, jx1, jy1 = boxes[j]
                        dx = jx0 - bx1 if jx0 > bx1 else (bx0 - jx1 if bx0 > jx1 else 0.0)
                        dy = jy0 - by1 if jy0 > by1 else (by0 - jy1 if by0 > jy1 else 0.0)
                        sj = size[j]
                        lim = reach * (si if si > sj else sj)
                        if dx < lim and dy < lim and math.hypot(dx, dy) < lim:
                            parent[find(j)] = find(i)
                            joined = True
                            break
                    if joined:
                        break
    return [[glyphs[i] for i in members] for members in sets.groups()]


_MIN_WORD = 1.0                    # pt: smaller words are specks
_LINES_MIN = 3         # a word of lines: three rows or more of 2 glyphs or more
_LINES_MIN_PT = 1.5    # each 1.5 pt tall or more (no specks of a marker in pieces)
_LINES_OVERLAP = 0.5   # a glyph joins a row overlapping it up by half its height
_LINES_HEIGHT_FRAC = 0.4  # rows as tall as each other within 40%
_LINES_GAP_FRAC = 0.2  # and apart by a fifth of their height or more


def _split_lines(words):
    """Words that are several lines of upright text set close (lines under
    half a glyph apart join by _group_words' reach) cut into their lines,
    each grouped into words again.  2028-36058-001-007's 40 category names
    and values, rows 6.5 pt apart in 4.6 pt glyphs: each column was one
    unreadable "word".  A word is cut only when three or more of its rows
    hold two glyphs or more, the rows 1.5 pt tall or more
    (cumulative-evol-hollywood-film-crews-007's specks stay whole), the rows are alike in height (within 40%) and
    a fifth of it or more apart (a word set sideways is a column of single
    glyphs, and stays whole)."""
    out = []
    for word in words:
        if len(word) < 2 * _LINES_MIN:
            out.append(word)
            continue
        boxes = [g["box"] for g in word]
        tall = max(b[3] - b[1] for b in boxes)
        if max(b[3] for b in boxes) - min(b[1] for b in boxes) <= 2.0 * tall:
            out.append(word)
            continue
        rows = []                  # [lo, hi, [glyphs]], by height of glyph, tallest first
        for g in sorted(word, key=lambda g: g["box"][1] - g["box"][3]):
            b = g["box"]
            h = max(b[3] - b[1], 1e-6)
            for r in rows:
                if min(r[1], b[3]) - max(r[0], b[1]) >= _LINES_OVERLAP * min(h, r[1] - r[0]):
                    r[2].append(g)
                    break
            else:
                rows.append([b[1], b[3], [g]])
        rows.sort(key=lambda r: r[0])
        hs = sorted(r[1] - r[0] for r in rows)
        hm = hs[len(hs) // 2]
        # (lines of text: rows alike in height, apart by a fifth of it or
        # more - not the touching halves of a marker drawn in pieces,
        # cheyette2024limited-008, nor a label set close over another,
        # horowitz2014-004's "10 mW")
        if sum(1 for r in rows if len(r[2]) >= 2) < _LINES_MIN or hm < _LINES_MIN_PT or \
                any(abs((r[1] - r[0]) - hm) > _LINES_HEIGHT_FRAC * hm for r in rows) or \
                any(b[0] - a[1] < _LINES_GAP_FRAC * hm for a, b in zip(rows, rows[1:])):
            out.append(word)
            continue
        for r in rows:
            out.extend(_group_words(r[2]))
    return out


_BASE_FRAC = 0.75        # the baseline from glyphs 0.75 of the tallest or more
_RAISED_MAX_FRAC = 0.85  # a raised (exponent) glyph is under 0.85 of the tallest
_RAISED_MID_FRAC = 0.6   # its middle 0.6 of it above the baseline
_SPLIT_EXP_FRAC = 0.4    # a split exponent has a glyph 0.4 of the tallest or more
_LINE_SPLIT = 1.6        # a word with an exponent is at most 1.6 times its tallest glyph
_LINE_PLAIN = 1.25       # a plain word at most 1.25 times
_GLYPH_OVERLAP = 0.3     # successive glyphs overlap by under 0.3 of the narrower


def _read_word(word, rot):
    """Read a word in the frame turned by `rot` degrees.  Returns (text,
    quality 0..1, word box in that frame).  The quality is 0 when the glyphs
    do not form one line of text in that direction."""
    fr = []
    for gl in word:
        polys = [[to_frame(q, rot) for q in poly] for poly in gl["polys"]]
        fr.append((polys, bbox_of([q for poly in polys for q in poly])))
    fr.sort(key=lambda g: g[1][0])
    fr, pct = _strip_percent(fr)
    if not fr:
        return "", 0.0, (0, 0, 0, 0)

    def box_of(glyphs):
        return bbox_of([q for _, b in glyphs for q in ((b[0], b[1]), (b[2], b[3]))])

    wb = box_of(fr)
    # a word under 1 pt each way is a speck: its glyphs are read only from
    # their proportions ('1', '.', '-'), never against the digit templates
    # (the tens of thousands of slivers that make up the edges of
    # BehavioralNetworkScience-305's network diagram, each read four ways,
    # took a minute)
    speck = wb[2] - wb[0] < _MIN_WORD and wb[3] - wb[1] < _MIN_WORD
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
    if split:
        main, expo = fr[:n_main], fr[n_main:]
        mb, eb = box_of(main), box_of(expo)
        chars = [_read_glyph(polys, b, mb, speck) for polys, b in main]
        echars = [_read_glyph(polys, b, eb, speck) for polys, b in expo]
        text = "".join(c for c, _ in chars) + "^" + "".join(c for c, _ in echars)
        chars = chars + echars
    else:
        chars = [_read_glyph(polys, b, wb, speck) for polys, b in fr]
        text = "".join(c for c, _ in chars)
    qual = min(q for _, q in chars)
    if not any(c not in ".-" for c, _ in chars):
        line_ok = False                    # punctuation alone is no number
    if pct:
        text += "%"
    return text, qual if line_ok else 0.0, wb


_CAP_HEIGHT = 0.7  # digits are 0.7 of the font size tall


def _text_item(word, rot, text, wb):
    """A text item (as made by the interpreter) for a word read in the
    frame turned by `rot`; its points are mapped back to the page."""
    inv = {0: 0, 90: -90, -90: 90, 180: 180}[rot]
    p0 = to_frame((wb[0], wb[1]), inv)
    p1 = to_frame((wb[2], wb[1]), inv)
    top = to_frame((wb[0], wb[3]), inv)
    return {"text": text, "p0": p0, "p1": p1,
            "up": (top[0] - p0[0], top[1] - p0[1]),
            "size": (wb[3] - wb[1]) / _CAP_HEIGHT, "idx": min(gl["path"] for gl in word),
            # (the glyphs of a word share one colour: an axis's labels in
            # its series' colour say which scale the series uses -
            # PhysRevResearch.3.033169-009's blue and red outlined labels)
            "rgb": word[0].get("rgb"), "outlined": True}


_BLOB_MIN_PT = 1.5      # unread words of glyphs under 1.5 pt are no labels
_BLOB_LINE = 1.5        # an unread word spans at most 1.5 glyph heights
_BLOB_MAX = 60          # and 60 glyphs
_BLOB_GLYPH_FRAC = 0.5  # its glyph boxes: those half the median height or more
_BLOB_COLUMN = 0.6      # a word turned upright: glyph middles within 0.6 of the widest glyph across


def _blob_items(word, dashes=()):
    """Unreadable words as text items without text, usable as category
    labels and legend labels.  Slanted (or merged) words are offered letter
    by letter (flag 'glyph')."""
    gb = [gl["box"] for gl in word]
    hmed = median(b[3] - b[1] for b in gb)
    if hmed < _BLOB_MIN_PT:
        return []
    idx = min(gl["path"] for gl in word)
    xs = [(b[0] + b[2]) / 2 for b in gb]
    ys = [(b[1] + b[3]) / 2 for b in gb]
    if max(ys) - min(ys) > _BLOB_LINE * hmed or len(word) > _BLOB_MAX:
        boxes = [b for b in gb if b[3] - b[1] >= _BLOB_GLYPH_FRAC * hmed]
        wmax = max(b[2] - b[0] for b in gb)
        if len(gb) >= 2 and max(xs) - min(xs) <= _BLOB_COLUMN * wmax < max(ys) - min(ys):
            # a word turned a quarter turn, its glyphs one above another:
            # with its thin glyphs drawn as dashes that continue its column
            # within a glyph of either end ("-I" at the end of "C,CV-I"):
            # without them the names' nearest glyphs stood at different
            # distances from the axis, and two of six names fell out of the
            # row (heuristics-improve-precision-erroneous-010)
            box = union_box(gb)
            mx = sum(xs) / len(xs)
            dboxes = [bbox_of(d) for d in dashes]
            grown = True
            while grown:
                grown = False
                for db in dboxes:
                    if db not in boxes and abs((db[0] + db[2]) / 2 - mx) <= wmax and db[2] - db[0] <= 1.5 * wmax and \
                            (box[3] < db[1] <= box[3] + wmax or box[1] - wmax <= db[3] < box[1]):
                        box = (min(box[0], db[0]), min(box[1], db[1]), max(box[2], db[2]), max(box[3], db[3]))
                        boxes.append(db)
                        grown = True
        return [{"text": None, "value": None, "rotated": True, "angle": 0.0,
                 "center": ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2),
                 "bbox": b, "centres": [((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)],
                 "size": hmed / _CAP_HEIGHT, "idx": idx, "glyph": True}
                for b in boxes]
    return [{"text": None, "value": None, "rotated": True, "angle": 0.0,
             "center": (sum((b[0] + b[2]) / 2 for b in gb) / len(gb),
                        sum((b[1] + b[3]) / 2 for b in gb) / len(gb)),
             "bbox": union_box(gb),
             "centres": [((b[0] + b[2]) / 2, (b[1] + b[3]) / 2) for b in gb],
             "size": hmed / _CAP_HEIGHT, "idx": idx}]
