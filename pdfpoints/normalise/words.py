"""Text set in pieces: glyph runs merged into words and labels (programs
set a label glyph by glyph, in pieces out of order, or spaced: Excel,
InDesign, LaTeX, cairo, matplotlib), exponents and subscripts joined to
their bases, numbers set apart in one run split, and the values words
take as a whole ("2.00B" among millions is billions; SPICE's "200m" is
milli: milli.py).
"""

from __future__ import annotations

import math
import re
from typing import NamedTuple

from ..geometry import along_across, baseline, mid_point, mid_y, union_box
from ..model import RGB, Point, Text, resolve_named_tuple, text_of, up_of
from ..parse import (
    RANGES_RE,
    month_index,
    parse_date,
    parse_number,
    parse_pair,
)
from ..scope import once_a_page
from .accents import join_accents


def power_base(s: str) -> bool:
    """Can s take a raised exponent as a power: it ends in 10 ("10",
    "2x10"), or is the base 2 or e of a log axis labelled 2^n or e^n
    (matplotlib's log axes with base=2 or base=e; it writes e as
    2.718281828459045)."""
    s = s.strip()
    return s.endswith("10") or s in ("2", "e") or s.startswith("2.71828")


_SAME_SIZE_FRAC = 0.05  # texts of one size: within 5%
_SIGN_GAP_EMS = 0.3     # an exponent's sign within 0.3 of a font size
# (or 0.6 after a power base at least twice its size: roache_fundamentals_2009-266's
# 1.5 pt exponents of 6.1 pt tens, their signs 0.5 to 0.7 pt before the digit)
_SMALL_SIGN_GAP_EMS = 0.6
_SMALL_SIGN_FRAC = 0.5  # an exponent set at most half its base's size


def _join_exponent_signs(texts: list[Text]) -> list[Text]:
    """A raised sign drawn on its own before the digits of an exponent (TeX
    sets the minus of "10^{-3}" from a symbol font: "10", "−", "3") is
    joined to the digits that follow it at its size and height, so that
    the exponent is read whole ("−3", then "10^−3")."""
    out: list[Text] = []
    k = 0
    while k < len(texts):
        t = texts[k]
        n = texts[k + 1] if k + 1 < len(texts) else None
        prev = out[-1] if out else None
        gap = _SMALL_SIGN_GAP_EMS if prev is not None and power_base(prev.text) and \
            t.size <= _SMALL_SIGN_FRAC * prev.size else _SIGN_GAP_EMS
        if n is not None and t.text.strip() in ("-", "\u2212", "+") and \
                re.fullmatch(r"\s*\d+\s*", n.text) and \
                abs(t.size - n.size) < _SAME_SIZE_FRAC * max(t.size, 1e-6) and \
                math.hypot(n.p0[0] - t.p1[0], n.p0[1] - t.p1[1]) < gap * max(t.size, 1e-6):
            j = t.copy()
            j.text = t.text.strip() + text_of(n).strip()
            j.p1 = n.p1
            if t.glyphs is not None and n.glyphs is not None:
                j.glyphs = t.glyphs + n.glyphs
            out.append(j)
            k += 2
            continue
        out.append(t)
        k += 1
    return out


_ACROSS_EMS = 0.1       # texts on one baseline: within 0.1 of a font size across
_WORD_GAP_EMS = 0.15    # pieces of a word: within 0.15 of a font size
_TIMES = ("\u00d7", "\u00b7", "\u22c5")  # multiplication signs: ×, middle dot, \cdot
_SPACED_GAP_EMS = 0.45  # of a spaced word (or across a times sign): 0.45


def _forwards(t: Text) -> Text:
    """A piece whose glyphs are drawn last first (each glyph ends where the
    one drawn before it begins: InDesign's slanted and turned labels in
    Memory_systems_cacheDRAMdisk-051, "ety" for "yte") in reading order."""
    gl = t.glyphs
    if not gl or len(gl) < 2 or len(gl) != len(t.text.replace(" ", "")):
        return t
    s = max(t.size, 1e-6)
    gaps = [k for k, c in enumerate(t.text.replace("  ", " ")) if c == " "]
    k = 0
    for a, b in zip(gl, gl[1:]):
        k += 1
        ux, uy = a[2][0] - a[1][0], a[2][1] - a[1][1]
        n = math.hypot(ux, uy)
        if n < 1e-6 or math.hypot(b[2][0] - b[1][0], b[2][1] - b[1][1]) < 1e-6:
            return t
        gx, gy = a[1][0] - b[2][0], a[1][1] - b[2][1]
        along, across = (gx * ux + gy * uy) / n, abs(gx * uy - gy * ux) / n
        spaced = k in gaps
        if spaced:
            k += 1
        if across > _ACROSS_EMS * s or not (-_WORD_GAP_EMS * s < along < (_SPACED_GAP_EMS if spaced else _WORD_GAP_EMS) * s):
            return t
    t = t.copy()
    t.glyphs = gl[::-1]
    t.text = t.text[::-1]
    t.p0, t.p1 = gl[-1][1], gl[0][2]
    return t


_SAME_DIRECTION = 0.99  # texts running the same way: cosine 0.99 or more
_UP_SAME_EMS = 0.01     # their up vectors equal within 0.01 of a font size


def _goes_before(t: Text, o: Text) -> str | None:
    """Piece t, drawn after o, ends where o begins on o's baseline (text set
    last letter first; Memory_systems_cacheDRAMdisk-051).  Returns the text
    to put between them ("" or a space for a word gap), or None."""
    s = max(o.size, 1e-6)
    if abs(t.size - o.size) >= _SAME_SIZE_FRAC * s or not t.text.strip() or \
            not o.text.strip() or up_of(t) != up_of(o) and \
            math.hypot(up_of(t)[0] - up_of(o)[0], up_of(t)[1] - up_of(o)[1]) > _UP_SAME_EMS * s:
        return None
    (ux, uy), n = baseline(o)
    (tx, ty), m = baseline(t)
    if n < 1e-6 or m < 1e-6 or ux * tx + uy * ty < _SAME_DIRECTION:
        return None
    along, across = along_across(t.p1, o.p0, (ux, uy))
    if abs(across) > _ACROSS_EMS * s:
        return None
    if abs(along) < _WORD_GAP_EMS * s:
        return ""
    if _WORD_GAP_EMS * s <= along < _SPACED_GAP_EMS * s and t.text[-1:] != " " and text_of(o)[:1] != " ":
        return " "
    return None


_BYTE_UNIT = re.compile(r"\d\s*(?:[kKMGTP]i?B|bytes?)\b|\b(?:[kKMGTP]i?B|bytes?)\b")
_WHOLE_B = re.compile(r"[+-]?\d+B")


def billions_not_bytes(texts: list[Text]) -> None:
    """A whole number followed by "B" ("5B", "20B") is billions - as K is
    thousands and M millions (PsychologyToPhylogeny-AnalysisCultEvo-170:
    the user's rule) - unless the page names a byte unit somewhere ("KB",
    "MiB", "bytes": then "512B" is a size).  (A fraction of a byte is no
    size, so "2.00B" is billions anyway: parse_number.)  Sets the texts'
    values in place."""
    if any(_BYTE_UNIT.search(t.text) for t in texts):
        return
    for t in texts:
        s = t.text.strip()
        if _WHOLE_B.fullmatch(s):
            t.value = float(s[:-1]) * 1e9


_SMALLCAP_LO = 0.6      # small capitals: 0.6 to 0.85 of the capitals' size
_SMALLCAP_HI = 0.85     # (the largest small capitals)
_PLAIN_NUMBER = re.compile(r"^[-\u2212+]?(\d+\.\d*|\d+|\.\d+)$")  # a number and nothing else
_SUPER_MAX = 0.9        # a superscript is under 0.9 of the base's size
_SUPER_HIGH = 0.5       # raised over half its size, one nearly as large (tsai2013-002's inset, "1x10^3": 3.7 pt on 4.0, raised 0.72)
_SUPER_HIGH_MAX = 1.0   # up to the base's own size
SUPER_RAISE_LO = 0.15  # raised by 0.15 to 0.8 of its size
SUPER_RAISE_HI = 0.8   # (the highest raise)
_SUPER_GAP_EMS = 0.3    # within 0.3 of its size after the base
_SUPER_TOUCH_EMS = 0.05  # one as large as a lone "10" touches it: within 0.05 of its size (pdf-stress seed 13, a45fc447f874: 0.01)
_UPRIGHT_DEG = 10       # text within 10 degrees of level is not rotated
_SUB_MAX = 0.8          # a subscript is under 0.8 of the base's size
_SUB_DROP_LO = 0.05     # lowered by 0.05 to 0.5 of the base's size
_SUB_DROP_HI = 0.5      # (the lowest drop)
_SUB_GAP_EMS = 0.15     # starting within 0.15 of the base's size after it


def _subscript_of(t: Text, o: Text) -> bool:
    """Is t a subscript of o: a small number, or a letter or two and a
    number, set just lowered right after o's last letter?"""
    if not (t.size < _SUB_MAX * o.size) or not o.text.strip()[-1:].isalpha() or \
            o.rotated or t.rotated:
        return False
    # (letters then digits too: matplotlib mathtext's $C_{g1}$, its g
    # oblique and its 1 upright - 2310.07991-003's category labels)
    if not re.fullmatch(r"\d{1,2}|[A-Za-z]{1,2}\d{0,2}", t.text):
        return False
    u = math.hypot(*up_of(o))
    if u < 1e-9:
        return False
    ux, uy = up_of(o)[0] / u, up_of(o)[1] / u
    gx, gy = t.p0[0] - o.p1[0], t.p0[1] - o.p1[1]
    drop = -(gx * ux + gy * uy)
    along = gx * uy - gy * ux
    return (_SUB_DROP_LO * o.size < drop < _SUB_DROP_HI * o.size and
            -_SUB_GAP_EMS * o.size < along < _SUB_GAP_EMS * o.size)


def join_subscripts(words: list[Text]) -> tuple[list[Text], set[int]]:
    """Words with the subscripts set right after them joined on ("N" and
    "2" -> "N2", "DT" and "3" -> "DT3": 2411.16433v1-066's category labels,
    whose subscripts were read as tick numbers 1, 2, 3), for reading
    category labels; a word ends with its subscript ("DT3" and "N3" set
    close are two labels).  Returns (the words, the ids of the subscripts:
    those joined, and those under an exponent)."""
    out: list[Text] = []
    subs: set[int] = set()
    for t in words:
        o = out[-1] if out else None
        if o is not None and not o._sub and _subscript_of(t, o):
            j: Text = o.replace(text=o.text.rstrip() + text_of(t).strip(), p1=t.p1, _sub=True, value=None, pieces=[o, t])
            if o.glyphs is not None and t.glyphs is not None:
                j.glyphs = o.glyphs + t.glyphs
            b = o.bbox
            tb = t.bbox
            j.bbox = union_box((b, tb))
            j.center = mid_point(j.bbox)
            out[-1] = j
            subs.add(id(t))
            continue
        # (an index under an exponent: 2411.16433v1-211's legend, N with PO
        # raised and 2 lowered at one place - no number of a scale, though
        # not joined on either)
        if len(out) > 1 and t.value is not None and out[-1].size < _SUB_MAX * out[-2].size and \
                abs(out[-1].p0[0] - t.p0[0]) <= _SUB_GAP_EMS * out[-2].size and _subscript_of(t, out[-2]):
            subs.add(id(t))
        out.append(t)
    for k, t in enumerate(out):
        if t._sub:
            out[k] = t.replace(_sub=None)
    return out, subs


_TURNED_NAME_CHARS = 3   # names set on end: three letters or more each (pdf-stress seed 20, 0586ace7de62: "Jay", "Ibis")


def _turned_names(o: Text, t: Text) -> bool:
    """Are two texts up the page two names, the second starting where the
    first ends: a capital after a small letter, three letters or more in
    each (pdf-stress seed 20's 0586ace7de62: "Jay" and "Ibis", names of a
    heat map's rows set on end, overlapping, read "JayIbis")?"""
    a, b = text_of(o).strip(), t.text.strip()
    return len(a) >= _TURNED_NAME_CHARS and len(b) >= _TURNED_NAME_CHARS and a[-1].islower() and b[0].isupper() and \
        abs(t.p1[0] - t.p0[0]) < abs(t.p1[1] - t.p0[1]) and abs(o.p1[0] - o.p0[0]) < abs(o.p1[1] - o.p0[1])


def _apart_forms(o: Text, t: Text) -> bool:
    """Are two texts drawn in forms whose boxes do not overlap?  Each is a
    label of its own however close (boxer 45: Excel's category labels, one
    form each, "75-106 um" ending where "106-250 um" starts)."""
    if _turned_names(o, t):
        return True
    a, b = o.form_box, t.form_box
    if a is None or b is None:
        return False
    return a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1]


_SLANT_WORD_EMS = 0.5  # s10664-022-10192-9-032: a slanted label's next word within 0.5 of a font size
_SLANT_OFF_EMS = 0.1   # on its baseline within 0.1 of a font size
_SLANT_SAME_SIN = 0.1  # running the same way: directions within about 6 degrees


def _next_slanted_word(o: Text, t: Text) -> bool:
    """Is t the next word of o, a slanted or turned text: as large, its
    start on o's baseline (within _SLANT_OFF_EMS) a word space beyond o's
    end (up to _SLANT_WORD_EMS)?  Distiller rewrote R's slanted names
    without their spaces, each word a piece of its own ("typo" and
    "fixing" 1.47 pt apart at 5.3 pt) - s10664-022-10192-9-032's TI and
    XD panels.  Neighbouring labels lie side by side, off the baseline.
    Letters on both sides of the gap: 2610.03095v1-019's cell values,
    turned in a column of small cells, are numbers of their own."""
    s = max(o.size, 1e-6)
    (ux, uy), long = baseline(o)
    if not long or abs(t.size - o.size) >= _SAME_SIZE_FRAC * s or \
            not o.text.strip()[-1:].isalpha() or not text_of(t).strip()[:1].isalpha():
        return False                       # (words: numbers turned in a column of cells are not)
    ang = math.degrees(math.atan2(uy, ux))
    if abs(ang) < _UPRIGHT_DEG or abs(abs(ang) - 180) < _UPRIGHT_DEG:
        return False
    (tx, ty), long = baseline(t)
    if not long or abs(tx * uy - ty * ux) > _SLANT_SAME_SIN:
        return False                       # (not running the same way)
    along, off = along_across(o.p1, t.p0, (ux, uy))
    return _WORD_GAP_EMS * s <= along <= _SLANT_WORD_EMS * s and abs(off) <= _SLANT_OFF_EMS * s


def _slanted_range(o: Text, t: Text) -> bool:
    """Are o and t, two numbers slanted on one baseline a dash apart, the
    ends of a range whose dash was not set as text (2505.12925v1-009's
    bins "0.45-0.50" ... turned 45 degrees, each two numbers 1.1 sizes
    apart)?  The second the larger: neighbouring labels lie side by side,
    off the baseline."""
    s = max(o.size, 1e-6)
    a, b = o.text.strip(), text_of(t).strip()
    if not (_PLAIN_NUMBER.fullmatch(a) and _PLAIN_NUMBER.fullmatch(b)) or abs(t.size - o.size) >= _SAME_SIZE_FRAC * s:
        return False
    va, vb = parse_number(a), parse_number(b)
    if va is None or vb is None or vb <= va:
        return False
    (ux, uy), long = baseline(o)
    if not long:
        return False
    ang = math.degrees(math.atan2(uy, ux)) % 90
    # (slanted, not turned a quarter: R's turned y labels lie one after
    # another along one line - BehavioralNetworkScience-121's 0.2 0.3 ...)
    if ang < _UPRIGHT_DEG or ang > 90 - _UPRIGHT_DEG:
        return False
    along, off = along_across(o.p1, t.p0, (ux, uy))
    return _RANGE_GAP_EMS[0] * s <= along <= _RANGE_GAP_EMS[1] * s and abs(off) <= _SLANT_OFF_EMS * s


_RANGE_GAP_EMS = (0.3, 1.5)  # a missing dash's gap: 0.3 to 1.5 sizes (2505.12925v1-009: 1.0)


_TIMES_TEN = re.compile(r"\d\.?\s*[\u00d7\u00b7\u22c5]\s*10\s*$")
_SIGNED = re.compile(r"\s*[-\u2212+]\d+\s*")


# an exponent's digits set one by one touch: within 0.05 of a font size
# (2403.05812v1-008's Type 3 labels: 0.000 pt between the "1" and "2" of 10^12)
_DIGIT_TOUCH_EMS = 0.05


def _next_exponent_digit(raised: Text, t: Text) -> bool:
    """Is t, a digit drawn on its own, the next of the exponent whose last
    piece is raised (matplotlib's Type 3 fonts: "10", "1", "2" for 10^12,
    read 10^1 and a 2)?"""
    return t.text.strip().isdigit() and text_of(raised).strip()[-1:].isdigit() and \
        abs(t.size - raised.size) < _SAME_SIZE_FRAC * max(t.size, 1e-6) and \
        math.hypot(t.p0[0] - raised.p1[0], t.p0[1] - raised.p1[1]) < _DIGIT_TOUCH_EMS * t.size


def _along_end(o: Text, t: Text) -> Point:
    """The end of o's baseline once t, an exponent, is joined to it."""
    (ux, uy), long = baseline(o)
    d, _across = along_across(o.p0, t.p1, (ux, uy))
    return (o.p0[0] + ux * d, o.p0[1] + uy * d) if d > long > 0 else o.p1


def _joined(o: Text, t: Text, text: str) -> Text:
    """Texts o and t as one, reading `text`, from o's start to t's end."""
    out = o.copy()
    out.text, out.p1 = text, t.p1
    if o.glyphs is not None and t.glyphs is not None:
        out.glyphs = o.glyphs + t.glyphs
    return out


def merge_texts(texts: list[Text]) -> list[Text]:
    """Join text pieces that continue each other on the same baseline."""
    out: list[Text] = []
    texts = [_forwards(t) for t in _join_exponent_signs(join_accents(texts))]
    raised: Text | None = None                  # the exponent just joined to out's last text
    for t in texts:
        exponent, raised = raised, None
        if out:
            o = out[-1]
            if exponent is not None and _next_exponent_digit(exponent, t):
                o.text = o.text + t.text.strip()
                o.p1 = _along_end(o, t)
                raised = t
                continue
            before = _goes_before(t, o) if not _turned_names(t, o) else None
            if before is not None:
                o = o.copy()
                o.text = t.text + before + text_of(o)
                o.p0 = t.p0
                if o.glyphs is not None and t.glyphs is not None:
                    o.glyphs = t.glyphs + o.glyphs
                out[-1] = o
                continue
            d = math.hypot(t.p0[0] - o.p1[0], t.p0[1] - o.p1[1])
            # mathtext spaces a multiplication sign: "3 × 10^1" (matplotlib's
            # log-axis labels)
            # (or a dot: pgfplots' "4 · 10^1" - pdf-stress seed 6, da580a822ef5)
            times = (t.text.strip() in _TIMES and text_of(o).strip()[-1:].isdigit()) or \
                (o.text.strip().endswith(_TIMES) and text_of(t).strip()[:1].isdigit())
            # and a minus: "1 \u2212 10^-2" (matplotlib's logit labels)
            times = times or (t.text.strip() == "\u2212" and text_of(o).strip() == "1") or \
                (o.text.strip() == "1" and text_of(t).strip() == "\u22121") or \
                (o.text.strip() == "1\u2212" and text_of(t).strip()[:1] == "1")
            # (R's plotmath spaces ":" and "=" as operators too:
            # Seongmin-PhD-036's slanted "VSM(γ : 0.6)" labels, 1.2 pt gaps
            # at 6.6 pt)
            spaced = (t.text.strip() in (":", "=") and text_of(o).strip()[-1:].isalnum()) or \
                (o.text.strip().endswith((":", "=")) and text_of(t).strip()[:1].isalnum()) or \
                o.text.rstrip().endswith(",")
            # (a month name and its year, set as two words a space apart:
            # wkhtmltopdf's "Jan" "2020" read as categories "2020" - pdf-
            # stress bundle of 2026-12-17, seed 14, f4d52c6f2d91)
            # (the year's first digit, glyphs being set one by one)
            spaced = spaced or (month_index(o.text.strip()) is not None and
                                t.text.strip()[:1].isdigit())
            # (a comma and a word space go on: "M-Avg," and "ε=|Δ|" in two
            # fonts, 2020.01.30.927558.full-026's model names)
            gap = _SPACED_GAP_EMS if times or spaced else _WORD_GAP_EMS
            # (two numbers that join into no number stay apart, however
            # close: crowded tick labels running into each other,
            # "1990.001990.25..." - pdf-stress bundle of 2026-12-15, seed 5,
            # b7dbb40d9aa9's nine x labels, each a text of its own)
            # (level, of one size, on one baseline: not an exponent)
            apart_numbers = bool(_PLAIN_NUMBER.match(o.text.strip()) and _PLAIN_NUMBER.match(text_of(t).strip())) and \
                parse_number(o.text.strip() + text_of(t).strip()) is None and \
                abs(t.size - o.size) < _SAME_SIZE_FRAC * max(t.size, 1e-6) and \
                abs(up_of(o)[0]) < 1e-6 and abs(t.p0[1] - o.p0[1]) < SUPER_RAISE_LO * max(o.size, 1e-6) or \
                bool(RANGES_RE.fullmatch(o.text.strip()) and RANGES_RE.fullmatch(t.text.strip()))
            if not apart_numbers and (abs(t.size - o.size) < _SAME_SIZE_FRAC * max(t.size, 1e-6) and
                    d < gap * max(t.size, 1e-6) and t.text.strip() and
                    o.text.strip() and not _apart_forms(o, t) and not t.apart):
                # (a spaced operator keeps its space: "G = 0.9")
                space = " " if spaced and d >= _WORD_GAP_EMS * max(t.size, 1e-6) and not o.text.endswith(" ") \
                    and not t.text.startswith(" ") else ""
                out[-1] = _joined(o, t, o.text + space + text_of(t))
                continue
            if _slanted_range(o, t):
                out[-1] = _joined(o, t, o.text.strip() + "-" + text_of(t).strip())
                out[-1].value = None
                continue
            if _next_slanted_word(o, t):
                out[-1] = _joined(o, t, o.text.rstrip() + " " + text_of(t).lstrip())
                continue
            # small capitals: "F" then a smaller "ULL" on the same baseline,
            # touching it (LaTeX \textsc: the word keeps the larger size)
            ts, os_ = t.text.strip(), text_of(o).strip()
            if (_SMALLCAP_LO * o.size <= t.size <= _SMALLCAP_HI * o.size and ts.isalpha() and
                    ts.isupper() and os_[-1:].isalpha() and os_[-1:].isupper() and
                    d < _WORD_GAP_EMS * o.size and not t.text[:1].isspace()):
                out[-1] = _joined(o, t, o.text + text_of(t))
                continue
            # superscript exponent, e.g. "10" followed by a smaller raised "3"
            raise_ = ((t.p0[0] - o.p1[0]) * up_of(o)[0] +
                      (t.p0[1] - o.p1[1]) * up_of(o)[1]) / max(
                math.hypot(*up_of(o)), 1e-9)
            along = math.hypot(t.p0[0] - o.p1[0] - (up_of(o)[0] * raise_ / max(math.hypot(*up_of(o)), 1e-9)),
                               t.p0[1] - o.p1[1] - (up_of(o)[1] * raise_ / max(math.hypot(*up_of(o)), 1e-9)))
            # (or as large as its base, after "×10": Asymptote's labels in 3 pt
            # type, TeX's smallest size - pdf-stress seed 21's 67e636bda147)
            # (or after a lone "10" it touches: pgfplots' decades in 3 pt type,
            # "10" and a "2" as large raised 0.39 - seed 13's a45fc447f874; "1·10" and a "1" as large
            # raised 0.40 - ticks-pgfplots-lualatex-c1d46251e3b3)
            small = t.size < (_SUPER_HIGH_MAX if raise_ > _SUPER_HIGH * o.size else _SUPER_MAX) * o.size or \
                t.size <= o.size * (1 + _SAME_SIZE_FRAC) and (
                    bool(_TIMES_TEN.search(o.text) and _SIGNED.fullmatch(t.text)) or
                    ((o.text.strip() == "10" or _TIMES_TEN.search(o.text) is not None) and along <= _SUPER_TOUCH_EMS * o.size))
            if (small and SUPER_RAISE_LO * o.size < raise_ < SUPER_RAISE_HI * o.size
                    and along < _SUPER_GAP_EMS * o.size and power_base(o.text)
                    and re.fullmatch(r"\s*[-\u2212+]?\d+(?:\.\d+)?\s*", t.text)):
                # (a fractional exponent too: song2025rigorous-004's
                # 10^-0.5 ... 10^1.5 on its log-log panel f)
                o = o.copy()
                o.text = o.text.strip() + "^" + text_of(t).strip()
                # extend the label along its baseline to the exponent's end
                o.p1 = _along_end(o, t)
                out[-1] = o
                raised = t
                continue
        out.append(t.copy())
    for t in out:
        p0, p1, up = t.p0, t.p1, up_of(t)
        xs = [p0[0], p1[0], p0[0] + up[0], p1[0] + up[0]]
        ys = [p0[1], p1[1], p0[1] + up[1], p1[1] + up[1]]
        t.bbox = (min(xs), min(ys), max(xs), max(ys))
        t.center = ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2)
        ang = math.degrees(math.atan2(p1[1] - p0[1], p1[0] - p0[0])) if p1 != p0 else 0.0
        t.rotated = not (abs(ang) < _UPRIGHT_DEG or abs(abs(ang) - 180) < _UPRIGHT_DEG)
        t.angle = ang
        t.value = parse_number(t.text)
        if t.value is None and (pv := parse_pair(t.text)) is not None:
            t.value, t.pair = pv
        t.date = t.value is not None and parse_date(t.text) is not None
    return out


def split_numbers(t: Text) -> list[Text]:
    """A level text of two or more numbers, or of ranges, set as one string
    with spaces ("12.8 25.6": Memory_systems_cacheDRAMdisk-051's last two
    category labels, close together; "0 to 0.5 0.5 to 1": base R through
    cairo, pdf-stress seed 26's 3adb8b86ebea) as one item per number or
    range, placed by its glyphs; any other text as itself.  Returns a list."""
    words = t.text.split()
    gl = t.glyphs
    ranges = len(words) > _RANGE_WORDS and RANGES_RE.fullmatch(" ".join(words)) is not None
    if len(words) < 2 or t.rotated or not gl or \
            not ranges and any(parse_number(w) is None for w in words) or \
            len([g for g in gl if not g[0].isspace()]) != sum(len(w) for w in words):
        return [t]
    gl = [g for g in gl if not g[0].isspace()]
    out: list[Text] = []
    k = 0
    for w in ([" ".join(words[i:i + _RANGE_WORDS]) for i in range(0, len(words), _RANGE_WORDS)] if ranges else words):
        n = len(w.replace(" ", ""))
        out.append(run_text(t, _glyph_run(t, gl[k:k + n], w)))
        k += n
    return out


_MONTH_YEAR_RE = re.compile(r"([A-Z][a-z]{2,8}\.?)\s?((?:1[89]|2[01])\d\d)\s*")


def split_month_years(texts: list[Text]) -> list[Text]:
    """A level text that is nothing but months with their years, two or
    more ("Nov 2019Jan 2020Mar 2020"), one item each, placed by its
    glyphs: a date axis's labels set so close that they run into one
    string (gnuplot's, pdf-stress seed 20's 16ab409297bf, 0.4 pt apart,
    and 785d1ff888be, a space apart).  So too a number twice, "1 1", two
    scales' ends side by side (Derex_etal_NatHumBeh_2019-004).  The other
    texts as they are."""
    out: list[Text] = []
    for t in texts:
        txt = t.text.strip()
        if len(two := txt.split()) == 2 and two[0] == two[1] and two[0].isdigit():
            out += split_numbers(t)
            continue
        got = list(_MONTH_YEAR_RE.finditer(txt)) if len(txt) > 12 and txt[0].isupper() and not t.rotated else []
        gl = [g for g in t.glyphs or [] if not g[0].isspace()]
        if len(got) < 2 or "".join(m.group(0) for m in got) != txt or t.up is None or \
                any(month_index(m.group(1)) is None for m in got) or len(gl) != len("".join(txt.split())):
            out.append(t)
            continue
        k = 0
        for m in got:
            n = len("".join(m.group(0).split()))
            out.append(run_text(t, _glyph_run(t, gl[k:k + n], f"{m.group(1)} {m.group(2)}")))
            k += n
    return out


_SLANTED_LINE_EMS = (0.8, 1.45)  # the second line of a slanted name 0.8 to 1.45 sizes under the first (matplotlib: 1.2; through its ps backend 0.86, e1175643466f)
_SLANTED_MID_EMS = 0.25          # their middles level along the text within a quarter of a size (centred), or their starts
_SLANTED_LEAST = 10.0            # slanted: 10 degrees or more off level and upright


def join_slanted_lines(texts: list[Text]) -> list[Text]:
    """Names of two lines set at a slant ("Ant" over "setting 1", turned 60
    degrees), one text each, spaces between the lines: every slanted text
    of one angle and size but the last lines' has its second line just
    under it, centred on it or flush with it (matplotlib's tick labels of
    two lines: pdf-stress seed 20's e1175643466f and ed3c4f3318e6, read as
    two rows of names).  Only when all of them pair so; else as they are."""
    groups: dict[tuple[int, float], list[Text]] = {}
    for t in texts:
        if t.rotated and not t.outlined and t.up is not None and t.text.strip():
            ang = math.degrees(math.atan2(t.p1[1] - t.p0[1], t.p1[0] - t.p0[0])) % 180
            if min(ang, 180 - ang, abs(ang - 90)) >= _SLANTED_LEAST:
                groups.setdefault((round(ang), round(t.size, 1)), []).append(t)
    joined: dict[int, Text] = {}
    gone: set[int] = set()
    for (_a, size), ts in groups.items():
        if len(ts) < 2 or len(ts) % 2:
            continue
        up = ts[0].up or (0.0, 1.0)
        n = math.hypot(*up) or 1.0
        ux, uy = up[0] / n, up[1] / n
        # (each text's ends along its direction and its height across it)
        spots: list[tuple[float, float, float, Text]] = [
            (t.p0[0] * uy - t.p0[1] * ux, t.p1[0] * uy - t.p1[1] * ux, t.p0[0] * ux + t.p0[1] * uy, t) for t in ts]
        pairs: list[tuple[Text, Text]] = []
        used: set[int] = set()
        for lo, hi, v, t in sorted(spots, key=lambda q: (q[3].bbox[0], -q[2])):
            if id(t) in used:
                continue
            under = [q for q in spots if q[3] is not t and id(q[3]) not in used and
                     _SLANTED_LINE_EMS[0] * size <= v - q[2] <= _SLANTED_LINE_EMS[1] * size and
                     min(abs(0.5 * (q[0] + q[1]) - 0.5 * (lo + hi)), abs(q[0] - lo)) <= _SLANTED_MID_EMS * size]
            if len(under) == 1:
                used |= {id(t), id(under[0][3])}
                pairs.append((t, under[0][3]))
        if len(pairs) * 2 != len(ts):
            continue
        for a, b in pairs:
            box = union_box((a.bbox, b.bbox))
            long = a if math.dist(a.p0, a.p1) >= math.dist(b.p0, b.p1) else b
            dx, dy = (0.5 * (a.p0[0] + a.p1[0] - b.p0[0] - b.p1[0]) / 2, 0.5 * (a.p0[1] + a.p1[1] - b.p0[1] - b.p1[1]) / 2)
            if long is a:
                dx, dy = -dx, -dy
            joined[id(a)] = a.replace(text=f"{a.text.strip()} {b.text.strip()}", value=None, glyphs=None, bbox=box,
                                      p0=(long.p0[0] + dx, long.p0[1] + dy), p1=(long.p1[0] + dx, long.p1[1] + dy),
                                      center=mid_point(box))
            gone.add(id(b))
    return [joined.get(id(t), t) for t in texts if id(t) not in gone] if joined else texts


class GlyphRun(NamedTuple):
    """A run of a text's glyphs that may be a text of its own."""
    glyphs: list[tuple[str, Point, Point]]
    word: str
    middle: float          # of its box, across the page


resolve_named_tuple(GlyphRun, globals())


def _glyph_run(t: Text, part: list[tuple[str, Point, Point]], word: str) -> GlyphRun:
    x0, x1, dx = part[0][1][0], part[-1][2][0], up_of(t)[0]
    xs = (x0, x1, x0 + dx, x1 + dx)
    return GlyphRun(part, word, (min(xs) + max(xs)) / 2)


# (both once a text: asked for at every row of ticks of a page, 13 000
# times on ESEUR-slowpages)
@once_a_page
def word_runs(t: Text) -> list[GlyphRun]:
    """The words of a level text of two or more, placed by its glyphs
    (text.labels: category labels set close together, read as one string -
    zheng-phd-143's "diffutils findutils"); [] for any other text (turned,
    or without a glyph for each character)."""
    words = t.text.split()
    gl = [g for g in t.glyphs or [] if not g[0].isspace()]
    out: list[GlyphRun] = []
    if len(words) >= 2 and not t.rotated and t.up is not None and len(gl) == sum(len(w) for w in words):
        k = 0
        for w in words:
            out.append(_glyph_run(t, gl[k:k + len(w)], w))
            k += len(w)
    return out


@once_a_page
def capital_runs(t: Text) -> list[GlyphRun]:
    """The capitalised pieces of a level text of one run of letters with
    capitals inside it ("AntBeeCat"), placed by its glyphs: category names
    set so close that they run into one string (ggplot2's 25 names under a
    heat map 248 pt wide: pdf-stress bundle of 2026-12-15, seed 3,
    b9fa46601116); [] for any other text."""
    txt = t.text
    out: list[GlyphRun] = []
    if not t.rotated and t.up is not None and txt.isalpha():
        gl = [g for g in t.glyphs or [] if not g[0].isspace()]
        cuts = [0] + [i for i in range(1, len(txt)) if txt[i].isupper() and txt[i - 1].islower()] + [len(txt)]
        if len(gl) == len(txt) and len(cuts) >= 3:
            out = [_glyph_run(t, gl[a:b], txt[a:b]) for a, b in zip(cuts, cuts[1:])]
    return out


_EVEN_NAMES_MIN = 4      # pdf-stress seed 26, b164ca33d979: four names or more run together (7)
_EVEN_NAMES_PT = 0.5     # their middles evenly spaced within 0.5 pt (0.1)


def split_even_names(t: Text) -> list[Text]:
    """Capitalised names run together under places evenly spaced, "AntBeeCat
    DogEel FoxGnu", one each (pdf-stress seed 26's b164ca33d979, seaborn's
    box plots with no tick marks); any other text as itself: the parts of
    one name, "ConcurrentHashMap", are not evenly spaced."""
    runs: list[GlyphRun] = capital_runs(t)
    for w in word_runs(t) if t.text.strip()[:1].isupper() and not t.rotated and t.up is not None else []:
        one = run_text(t, w)
        runs += capital_runs(one) or [w]
    mids = [(r.glyphs[0][1][0] + r.glyphs[-1][2][0]) / 2 for r in runs]
    if len(runs) < _EVEN_NAMES_MIN or len(t.text.split()) > len(runs) / 2:     # whole numbers
        return [t]
    step = (mids[-1] - mids[0]) / (len(mids) - 1)
    if any(abs(m - mids[0] - k * step) > _EVEN_NAMES_PT for k, m in enumerate(mids)):
        return [t]
    return [run_text(t, r) for r in runs]


def _middle(t: Text) -> float:
    return (t.p0[0] + t.p1[0]) / 2


def split_even_rows(texts: list[Text]) -> list[Text]:
    """split_even_names for a page's texts; and capitalised names run
    together at the end of such a row, "FoxGnu" after "AntBeeCatDogEel",
    too few to tell by themselves, whose middles go on at the row's step
    (pdf-stress seed 27's dad47062d772, ggplot2's facets)."""
    parts = [split_even_names(t) for t in texts]
    rows = [p for p in parts if len(p) > 1]
    if not rows:
        return texts
    out: list[Text] = []
    for t, part in zip(texts, parts):
        runs = capital_runs(t) if len(part) == 1 else []
        mids = [(r.glyphs[0][1][0] + r.glyphs[-1][2][0]) / 2 for r in runs]
        for row in rows if runs else []:
            first, step = _middle(row[0]), (_middle(row[-1]) - _middle(row[0])) / (len(row) - 1)
            ks = [round((m - first) / step) for m in mids]
            if abs(row[0].p0[1] - t.p0[1]) <= _EVEN_NAMES_PT and row[0].size == t.size and ks[0] in (len(row), -len(runs)) and \
                    ks == list(range(ks[0], ks[0] + len(ks))) and all(abs(m - first - k * step) <= _EVEN_NAMES_PT for m, k in zip(mids, ks)):
                part = [run_text(t, r) for r in runs]
                break
        out += part
    return out


def run_text(t: Text, run: GlyphRun) -> Text:
    """A level text's run of glyphs as a text item of its own, boxed by
    the run's baseline and the text's up vector."""
    up = up_of(t)
    p0, p1 = run.glyphs[0][1], run.glyphs[-1][2]
    xs = [p0[0], p1[0], p0[0] + up[0], p1[0] + up[0]]
    ys = [p0[1], p1[1], p0[1] + up[1], p1[1] + up[1]]
    u: Text = t.replace(text=run.word, p0=p0, p1=p1, glyphs=run.glyphs, value=parse_number(run.word),
                        bbox=(min(xs), min(ys), max(xs), max(ys)))
    u.center = mid_point(u.bbox)
    return u


_FONT_MINUS_GAP_EMS = 0.3    # a minus set in a font ends within 0.3 of a size before the outlined number (pdf-stress seed 20, 78ee1440e98b: 0.02)
_FONT_MINUS_LEVEL_EMS = 0.3  # their middles level within 0.3 of a size (0.0)


def join_font_minus(words: list[Text]) -> list[Text]:
    """A minus sign set in a font alone just before a number drawn as
    outlines, joined to it: LuaTeX's tick labels, the minus of a math font
    that can be read, the digits of one that cannot (pdf-stress seed 20's
    78ee1440e98b: -40, -20, 0, 20, 40 read 40, 20, 0, 20, 40)."""
    signs = [t for t in words if not t.outlined and t.text.strip() in ("-", "\u2212") and not t.rotated]
    if not signs:
        return words
    gone: set[int] = set()
    out: list[Text] = []
    for t in words:
        size = t.size
        sign = next((m for m in signs if id(m) not in gone and
                     -0.1 * size <= t.bbox[0] - m.bbox[2] <= _FONT_MINUS_GAP_EMS * size and
                     abs(mid_y(t.bbox) - mid_y(m.bbox)) <= _FONT_MINUS_LEVEL_EMS * size), None) \
            if t.outlined and t.value is not None and not t.rotated and t.value > 0 else None
        if sign is None:
            out.append(t)
            continue
        gone.add(id(sign))
        b, m = t.bbox, sign.bbox
        box = (min(b[0], m[0]), b[1], b[2], b[3])
        out.append(t.replace(text="-" + t.text.strip(), value=parse_number("-" + t.text.strip()), p0=(box[0], t.p0[1]),
                             bbox=box, center=mid_point(box)))
    return [t for t in out if id(t) not in gone]


_EXPONENT_END_RE = re.compile(r".*\^[-\u2212]?\d+$")
_EXPONENT_REST_RE = re.compile(r"\.\d+$")
_EXPONENT_GAP_EMS = 0.1   # pdf-stress seed 20, aa4215766935: the decimals within 0.1 of a size after the exponent's digits (0.0)


def join_exponent_decimals(words: list[Text]) -> list[Text]:
    """An exponent's decimals, set in a font of their own after its whole
    digits, joined to it: "10^-0" and ".5" are 10^-0.5 (pgfplots' labels
    of a log axis of under two decades, the point from TeX's maths italic
    font - pdf-stress seed 20's aa4215766935, read 1, 1, 1)."""
    rest = [t for t in words if not t.rotated and _EXPONENT_REST_RE.fullmatch(t.text.strip())]
    if not rest:
        return words
    gone: set[int] = set()
    out: list[Text] = []
    for t in words:
        size = t.size
        tail = next((r for r in rest if id(r) not in gone and r.size < size and
                     abs(r.bbox[0] - t.bbox[2]) <= _EXPONENT_GAP_EMS * size and t.bbox[1] < mid_y(r.bbox)), None) \
            if not t.rotated and _EXPONENT_END_RE.fullmatch(t.text.strip()) else None
        if tail is None:
            out.append(t)
            continue
        gone.add(id(tail))
        txt, b, r = t.text.strip() + tail.text.strip(), t.bbox, tail.bbox
        box = (b[0], b[1], r[2], max(b[3], r[3]))
        out.append(t.replace(text=txt, value=parse_number(txt), p1=(r[2], t.p1[1]), bbox=box,
                             center=((box[0] + box[2]) / 2, t.center[1])))
    return [t for t in out if id(t) not in gone]


_SPACE_GAP_EMS = (0.18, 0.4)  # a word space between two texts: 0.18 to 0.4 of their size (wkhtmltopdf: 0.31)
_ROW_NAMES_MIN = 2            # names side by side: two or more
_ROW_WORDS_MIN = 2            # of two words or more, as many in each
_SPACE_SAME = 0.05            # the word spaces of a line alike within 5% (pdf-stress seed 20, 45de966b14b1: 0.1%)


_MARK_GLYPHS = "\u2022\u25cf\u25cb\u25e6\u25a0\u25aa\u25a1\u25ab\u25b2\u25b4\u25b3\u25b5\u25c6\u2666\u25c7\u25ca\u22c4"
_SCATTER_MARKS_MIN = 50   # pdf-stress seed 20, be3861254e39: a page of 50 marks set as text or more is a scatter (5000)


def scattered_marks(texts: list[Text]) -> set[int]:
    """The ids of the texts that are the points of a scatter: one mark
    character each ("\u2022"; not the cross or asterisk of mathematics),
    50 or more alike in font, size and colour.  They are no copies of each
    other where they lie close, join into no words and name no category
    (pdf-stress seed 20's be3861254e39: 5000 of groff's bullets, 836 taken
    for copies of their neighbours, others for the names of both axes)."""
    groups: dict[tuple[str, str | None, float, RGB | None], list[int]] = {}
    for t in texts:
        ch = t.text.strip()
        if len(ch) == 1 and ch in _MARK_GLYPHS and not t.rotated:
            groups.setdefault((ch, t.font, round(t.size, 1), t.rgb), []).append(id(t))
    return {i for ids in groups.values() if len(ids) >= _SCATTER_MARKS_MIN for i in ids}


def marks_set_apart(texts: list[Text]) -> list[Text]:
    """The marks of a scatter one text each: groff sets two points level
    with each other as one string ("\u2022\u2022" with a move between:
    be3861254e39, five pairs of its 5000)."""
    marks = scattered_marks(texts)
    if not marks:
        return texts
    alike = {(t.text.strip(), t.font) for t in texts if id(t) in marks}
    out: list[Text] = []
    for t in texts:
        chars = "".join(t.text.split())
        if len(chars) > 1 and (chars[0], t.font) in alike and set(chars) == {chars[0]} and t.glyphs:
            for ch, p0, p1 in t.glyphs:
                if ch.strip():
                    one = t.copy()
                    one.text, one.p0, one.p1, one.glyphs = ch, p0, p1, [(ch, p0, p1)]
                    out.append(one)
        else:
            out.append(t)
    return out


_RANGE_WORDS = 3     # "0", "to", "0.5": 75ab1ba5b636


_OVERLAID_GAP_EMS = 0.4   # pdf-stress seed 20, 4123cdb0d2b1: a word space of 0.4 of a size or less (0.23)


def join_overlaid_names(texts: list[Text]) -> list[Text]:
    """Long names lying over each other in one row, one of them set in two
    pieces a word space apart: the pieces, drawn one after the other, are
    one name when another text of the row covers the space between them
    (pdf-stress seed 20's 4123cdb0d2b1: Octave's names 140 pt long at
    ticks 31 pt apart).  Names that stand clear of each other are left."""
    level: dict[int, list[Text]] = {}
    for t in texts:
        if t.text.strip() and not t.rotated and t.p1[0] > t.p0[0]:
            level.setdefault(round(t.p0[1] * 2), []).append(t)
    crowded = {k for k, row in level.items() if len(row) > _RANGE_WORDS}
    if not crowded:
        return texts
    out: list[Text] = []
    for t in texts:
        o = out[-1] if out else None
        k = round(t.p0[1] * 2)
        size = max(t.size, 1e-6)
        if o is not None and k in crowded and not t.rotated and not o.rotated and round(o.p0[1] * 2) == k and \
                abs(o.size - size) <= _SAME_SIZE_FRAC * size and o.value is None and t.value is None and \
                0 < t.p0[0] - o.p1[0] <= _OVERLAID_GAP_EMS * size and \
                sum(1 for q in level[k] if q.p0[0] < o.p1[0] - size and q.p1[0] > t.p0[0] + size and q.text != o.text) > 0:
            j = o.copy()
            j.text = o.text.strip() + " " + t.text.strip()
            j.p1 = t.p1
            j.glyphs = [*(o.glyphs or []), *(t.glyphs or [])] if o.glyphs is not None and t.glyphs is not None else None
            j.bbox = union_box((o.bbox, t.bbox))
            j.center = mid_point(j.bbox)
            out[-1] = j
            continue
        out.append(t)
    return out


def join_name_rows(texts: list[Text]) -> list[Text]:
    """Names side by side on one line whose words were set one by one, each
    a text of its own (wkhtmltopdf), joined into names: level words of one
    size a word space apart, two names or more on the line of as many words
    each, at least one word in each no number, the names not a word space
    apart (pdf-
    stress seed 20's 45de966b14b1, "0 to 0.5", "0.5 to 1" ... under a bar
    chart, their numbers read as the scale; f73dd6efbdbe's "setting 1",
    "setting 2" under "Ant", "Bee").  A line of prose is one long run, and
    stays as set."""
    level: dict[int, list[Text]] = {}
    for t in texts:
        if t.text.strip() and not t.rotated and t.p1[0] > t.p0[0] and abs(t.angle) < 1e-6:
            level.setdefault(round(t.p0[1] * 2), []).append(t)
    joined: dict[int, Text] = {}       # id(first word) -> the name
    gone: set[int] = set()
    for row in level.values():
        if len(row) < _RANGE_WORDS:
            continue
        row.sort(key=lambda t: t.p0[0])
        gaps = [t.p0[0] - o.p1[0] for o, t in zip(row, row[1:])]
        size = max(row[0].size, 1e-6)
        # (the word space of the font: the gap found most often, whatever
        # stands between the names - b247bbfad482's "setting 1" and
        # "setting 2", 1.3 pt apart, their words 2.0)
        spaces = [g for g in gaps if _SPACE_GAP_EMS[0] * size <= g <= _SPACE_GAP_EMS[1] * size]
        if not spaces or any(abs(t.size - size) > _SAME_SIZE_FRAC * size for t in row):
            continue
        space = max(spaces, key=lambda g: (sum(1 for h in spaces if abs(h - g) <= _SPACE_SAME * g), -g))
        runs = [[row[0]]]
        for g, t in zip(gaps, row[1:]):
            if abs(g - space) <= _SPACE_SAME * space:
                runs[-1].append(t)
            else:
                runs.append([t])
        counts = {sum(len(t.text.split()) for t in r) for r in runs}
        if len(row) < _ROW_NAMES_MIN * _ROW_WORDS_MIN or len(runs) < _ROW_NAMES_MIN or len(counts) != 1 or min(counts) < _ROW_WORDS_MIN or \
                all(len(r) == 1 for r in runs) or any(all(t.value is not None for t in r) for r in runs):
            # (a range is one name wherever it stands: "0 to 0.5" under one
            # violin - pdf-stress seed 21's 75ab1ba5b636)
            runs = [r for r in runs if len(r) == _RANGE_WORDS and r[1].text.strip() == "to" and
                    r[0].value is not None and r[2].value is not None]
        for r in runs:
            o = r[0].copy()
            o.text = " ".join(t.text.strip() for t in r)
            o.p1 = r[-1].p1
            o.glyphs = [g for t in r for g in t.glyphs or []] if all(t.glyphs is not None for t in r) else None
            b = [t.bbox for t in r]
            o.bbox = union_box(b)
            o.center = mid_point(o.bbox)
            o.value, o.date = None, False
            joined[id(r[0])] = o
            gone.update(id(t) for t in r[1:])
    if not joined:
        return texts
    return [joined.get(id(t), t) for t in texts if id(t) not in gone]


_WIDE_GAP_EMS = 0.75  # glyphs of one label: under 0.75 of a font size apart


def split_wide_gaps(t: Text) -> list[Text]:
    """A level text whose words stand 0.75 of a font size apart or more
    (a space is about a quarter) as one item per run of closer words,
    placed by its glyphs: two category labels the reader joined
    (Google-consumer-workloads-data-movement-004's "Gmail" and the first
    line of "Google Calendar", 7 pt apart in 8 pt type, made one label
    between two bars).  Any other text as itself.  Returns a list."""
    words = t.text.split()
    gl = [g for g in t.glyphs or [] if not g[0].isspace()]
    if len(words) < 2 or t.rotated or not gl or t.up is None or \
            len(gl) != sum(len(w) for w in words):
        return [t]
    size = t.size
    # (runs of words: (first glyph, end glyph, words))
    runs: list[tuple[int, int, list[str]]] = []
    k = 0
    for w in words:
        if runs and math.dist(gl[k - 1][2], gl[k][1]) < _WIDE_GAP_EMS * size:
            a, _e, ws = runs[-1]
            runs[-1] = (a, k + len(w), [*ws, w])
        else:
            runs.append((k, k + len(w), [w]))
        k += len(w)
    if len(runs) < 2:
        return [t]
    return [run_text(t, _glyph_run(t, gl[a:e], " ".join(ws))) for a, e, ws in runs]
