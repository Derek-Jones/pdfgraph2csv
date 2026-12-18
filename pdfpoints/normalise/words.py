"""Text set in pieces: glyph runs merged into words and labels (programs
set a label glyph by glyph, in pieces out of order, or spaced: Excel,
InDesign, LaTeX, cairo, matplotlib), exponents and subscripts joined to
their bases, numbers set apart in one run split, and the values words
take as a whole ("2.00B" among millions is billions; SPICE's "200m" is
milli: producers/habits/spice.py).
"""

from __future__ import annotations

import math
import re

from ..geometry import (
    mid_x,
    mid_y,
)
from ..model import Point, Text, text_of
from ..parse import (
    month_index,
    parse_date,
    parse_number,
    parse_pair,
)


def power_base(s: str) -> bool:
    """Can s take a raised exponent as a power: it ends in 10 ("10",
    "2x10"), or is the base 2 or e of a log axis labelled 2^n or e^n
    (matplotlib's log axes with base=2 or base=e; it writes e as
    2.718281828459045)."""
    s = s.strip()
    return s.endswith("10") or s in ("2", "e") or s.startswith("2.71828")


_SAME_SIZE_FRAC = 0.05  # texts of one size: within 5%
_SIGN_GAP_EMS = 0.3     # an exponent's sign within 0.3 of a font size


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
        if n is not None and text_of(t).strip() in ("-", "\u2212", "+") and \
                re.fullmatch(r"\s*\d+\s*", text_of(n)) and \
                abs(t["size"] - n["size"]) < _SAME_SIZE_FRAC * max(t["size"], 1e-6) and \
                math.hypot(n["p0"][0] - t["p1"][0], n["p0"][1] - t["p1"][1]) < _SIGN_GAP_EMS * max(t["size"], 1e-6):
            j = t.copy()
            j["text"] = text_of(t).strip() + text_of(n).strip()
            j["p1"] = n["p1"]
            if "glyphs" in t and "glyphs" in n:
                j["glyphs"] = t["glyphs"] + n["glyphs"]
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
    gl = t.get("glyphs")
    if not gl or len(gl) < 2 or len(gl) != len(text_of(t).replace(" ", "")):
        return t
    s = max(t["size"], 1e-6)
    gaps = [k for k, c in enumerate(text_of(t).replace("  ", " ")) if c == " "]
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
    t["glyphs"] = gl[::-1]
    t["text"] = text_of(t)[::-1]
    t["p0"], t["p1"] = gl[-1][1], gl[0][2]
    return t


_SAME_DIRECTION = 0.99  # texts running the same way: cosine 0.99 or more
_UP_SAME_EMS = 0.01     # their up vectors equal within 0.01 of a font size


def _goes_before(t: Text, o: Text) -> str | None:
    """Piece t, drawn after o, ends where o begins on o's baseline (text set
    last letter first; Memory_systems_cacheDRAMdisk-051).  Returns the text
    to put between them ("" or a space for a word gap), or None."""
    s = max(o["size"], 1e-6)
    if abs(t["size"] - o["size"]) >= _SAME_SIZE_FRAC * s or not text_of(t).strip() or \
            not text_of(o).strip() or t["up"] != o["up"] and \
            math.hypot(t["up"][0] - o["up"][0], t["up"][1] - o["up"][1]) > _UP_SAME_EMS * s:
        return None
    dx, dy = o["p1"][0] - o["p0"][0], o["p1"][1] - o["p0"][1]
    tx, ty = t["p1"][0] - t["p0"][0], t["p1"][1] - t["p0"][1]
    n, m = math.hypot(dx, dy), math.hypot(tx, ty)
    if n < 1e-6 or m < 1e-6 or (dx * tx + dy * ty) / (n * m) < _SAME_DIRECTION:
        return None
    gx, gy = o["p0"][0] - t["p1"][0], o["p0"][1] - t["p1"][1]
    along = (gx * dx + gy * dy) / n
    across = abs(gx * dy - gy * dx) / n
    if across > _ACROSS_EMS * s:
        return None
    if abs(along) < _WORD_GAP_EMS * s:
        return ""
    if _WORD_GAP_EMS * s <= along < _SPACED_GAP_EMS * s and text_of(t)[-1:] != " " and text_of(o)[:1] != " ":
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
    if any(_BYTE_UNIT.search(text_of(t)) for t in texts):
        return
    for t in texts:
        s = text_of(t).strip()
        if _WHOLE_B.fullmatch(s):
            t["value"] = float(s[:-1]) * 1e9


_SMALLCAP_LO = 0.6      # small capitals: 0.6 to 0.85 of the capitals' size
_SMALLCAP_HI = 0.85     # (the largest small capitals)
_PLAIN_NUMBER = re.compile(r"^[-\u2212+]?(\d+\.\d*|\d+|\.\d+)$")  # a number and nothing else
_SUPER_MAX = 0.9        # a superscript is under 0.9 of the base's size
SUPER_RAISE_LO = 0.15  # raised by 0.15 to 0.8 of its size
SUPER_RAISE_HI = 0.8   # (the highest raise)
_SUPER_GAP_EMS = 0.3    # within 0.3 of its size after the base
_UPRIGHT_DEG = 10       # text within 10 degrees of level is not rotated
_SUB_MAX = 0.8          # a subscript is under 0.8 of the base's size
_SUB_DROP_LO = 0.05     # lowered by 0.05 to 0.5 of the base's size
_SUB_DROP_HI = 0.5      # (the lowest drop)
_SUB_GAP_EMS = 0.15     # starting within 0.15 of the base's size after it


def _subscript_of(t: Text, o: Text) -> bool:
    """Is t a subscript of o: a small number, or a letter or two and a
    number, set just lowered right after o's last letter?"""
    if not (t["size"] < _SUB_MAX * o["size"]) or not text_of(o).strip()[-1:].isalpha() or \
            o.get("rotated") or t.get("rotated"):
        return False
    # (letters then digits too: matplotlib mathtext's $C_{g1}$, its g
    # oblique and its 1 upright - 2310.07991-003's category labels)
    if not re.fullmatch(r"\d{1,2}|[A-Za-z]{1,2}\d{0,2}", text_of(t)):
        return False
    u = math.hypot(*o["up"])
    if u < 1e-9:
        return False
    ux, uy = o["up"][0] / u, o["up"][1] / u
    gx, gy = t["p0"][0] - o["p1"][0], t["p0"][1] - o["p1"][1]
    drop = -(gx * ux + gy * uy)
    along = gx * uy - gy * ux
    return (_SUB_DROP_LO * o["size"] < drop < _SUB_DROP_HI * o["size"] and
            -_SUB_GAP_EMS * o["size"] < along < _SUB_GAP_EMS * o["size"])


def join_subscripts(words: list[Text]) -> tuple[list[Text], set[int]]:
    """Words with the subscripts set right after them joined on ("N" and
    "2" -> "N2", "DT" and "3" -> "DT3": 2411.16433v1-066's category labels,
    whose subscripts were read as tick numbers 1, 2, 3), for reading
    category labels; a word ends with its subscript ("DT3" and "N3" set
    close are two labels).  Returns (the words, the ids of the subscripts
    joined)."""
    out: list[Text] = []
    subs: set[int] = set()
    for t in words:
        o = out[-1] if out else None
        if o is not None and not o.get("_sub") and _subscript_of(t, o):
            j: Text = {**o, "text": text_of(o).rstrip() + text_of(t).strip(), "p1": t["p1"],
                       "_sub": True, "value": None}
            if "glyphs" in o and "glyphs" in t:
                j["glyphs"] = o["glyphs"] + t["glyphs"]
            b = o["bbox"]
            tb = t["bbox"]
            j["bbox"] = (min(b[0], tb[0]), min(b[1], tb[1]), max(b[2], tb[2]), max(b[3], tb[3]))
            j["center"] = (mid_x(j["bbox"]), mid_y(j["bbox"]))
            out[-1] = j
            subs.add(id(t))
            continue
        out.append(t)
    for k, t in enumerate(out):
        if t.get("_sub"):
            t = t.copy()
            del t["_sub"]
            out[k] = t
    return out, subs


def _apart_forms(o: Text, t: Text) -> bool:
    """Are two texts drawn in forms whose boxes do not overlap?  Each is a
    label of its own however close (boxer 45: Excel's category labels, one
    form each, "75-106 um" ending where "106-250 um" starts)."""
    a, b = o.get("form_box"), t.get("form_box")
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
    s = max(o["size"], 1e-6)
    bx, by = o["p1"][0] - o["p0"][0], o["p1"][1] - o["p0"][1]
    bl = math.hypot(bx, by)
    if bl <= 1e-9 or abs(t["size"] - o["size"]) >= _SAME_SIZE_FRAC * s or \
            not text_of(o).strip()[-1:].isalpha() or not text_of(t).strip()[:1].isalpha():
        return False                       # (words: numbers turned in a column of cells are not)
    ux, uy = bx / bl, by / bl
    ang = math.degrees(math.atan2(uy, ux))
    if abs(ang) < _UPRIGHT_DEG or abs(abs(ang) - 180) < _UPRIGHT_DEG:
        return False
    tx, ty = t["p1"][0] - t["p0"][0], t["p1"][1] - t["p0"][1]
    tl = math.hypot(tx, ty)
    if tl <= 1e-9 or abs(tx / tl * uy - ty / tl * ux) > _SLANT_SAME_SIN:
        return False                       # (not running the same way)
    dx, dy = t["p0"][0] - o["p1"][0], t["p0"][1] - o["p1"][1]
    along = dx * ux + dy * uy
    off = abs(dx * uy - dy * ux)
    return _WORD_GAP_EMS * s <= along <= _SLANT_WORD_EMS * s and off <= _SLANT_OFF_EMS * s


def merge_texts(texts: list[Text]) -> list[Text]:
    """Join text pieces that continue each other on the same baseline."""
    out: list[Text] = []
    texts = [_forwards(t) for t in _join_exponent_signs(texts)]
    for t in texts:
        if out:
            o = out[-1]
            before = _goes_before(t, o)
            if before is not None:
                o = o.copy()
                o["text"] = text_of(t) + before + text_of(o)
                o["p0"] = t["p0"]
                if "glyphs" in o and "glyphs" in t:
                    o["glyphs"] = t["glyphs"] + o["glyphs"]
                out[-1] = o
                continue
            d = math.hypot(t["p0"][0] - o["p1"][0], t["p0"][1] - o["p1"][1])
            # mathtext spaces a multiplication sign: "3 × 10^1" (matplotlib's
            # log-axis labels)
            # (or a dot: pgfplots' "4 · 10^1" - pdf-stress seed 6, da580a822ef5)
            times = (text_of(t).strip() in _TIMES and text_of(o).strip()[-1:].isdigit()) or \
                (text_of(o).strip().endswith(_TIMES) and text_of(t).strip()[:1].isdigit())
            # and a minus: "1 \u2212 10^-2" (matplotlib's logit labels)
            times = times or (text_of(t).strip() == "\u2212" and text_of(o).strip() == "1") or \
                (text_of(o).strip() == "1" and text_of(t).strip() == "\u22121") or \
                (text_of(o).strip() == "1\u2212" and text_of(t).strip()[:1] == "1")
            # (R's plotmath spaces ":" and "=" as operators too:
            # Seongmin-PhD-036's slanted "VSM(γ : 0.6)" labels, 1.2 pt gaps
            # at 6.6 pt)
            spaced = (text_of(t).strip() in (":", "=") and text_of(o).strip()[-1:].isalnum()) or \
                (text_of(o).strip().endswith((":", "=")) and text_of(t).strip()[:1].isalnum()) or \
                text_of(o).rstrip().endswith(",")
            # (a month name and its year, set as two words a space apart:
            # wkhtmltopdf's "Jan" "2020" read as categories "2020" - pdf-
            # stress bundle of 2026-12-17, seed 14, f4d52c6f2d91)
            # (the year's first digit, glyphs being set one by one)
            spaced = spaced or (month_index(text_of(o).strip()) is not None and
                                text_of(t).strip()[:1].isdigit())
            # (a comma and a word space go on: "M-Avg," and "ε=|Δ|" in two
            # fonts, 2020.01.30.927558.full-026's model names)
            gap = _SPACED_GAP_EMS if times or spaced else _WORD_GAP_EMS
            # (two numbers that join into no number stay apart, however
            # close: crowded tick labels running into each other,
            # "1990.001990.25..." - pdf-stress bundle of 2026-12-15, seed 5,
            # b7dbb40d9aa9's nine x labels, each a text of its own)
            # (level, of one size, on one baseline: not an exponent)
            apart_numbers = bool(_PLAIN_NUMBER.match(text_of(o).strip()) and _PLAIN_NUMBER.match(text_of(t).strip())) and \
                parse_number(text_of(o).strip() + text_of(t).strip()) is None and \
                abs(t["size"] - o["size"]) < _SAME_SIZE_FRAC * max(t["size"], 1e-6) and \
                abs(o["up"][0]) < 1e-6 and abs(t["p0"][1] - o["p0"][1]) < SUPER_RAISE_LO * max(o["size"], 1e-6)
            if not apart_numbers and (abs(t["size"] - o["size"]) < _SAME_SIZE_FRAC * max(t["size"], 1e-6) and
                    d < gap * max(t["size"], 1e-6) and text_of(t).strip() and
                    text_of(o).strip() and not _apart_forms(o, t) and not t.get("apart")):
                o = o.copy()
                # (a spaced operator keeps its space: "G = 0.9")
                if spaced and d >= _WORD_GAP_EMS * max(t["size"], 1e-6) and not text_of(o).endswith(" ") \
                        and not text_of(t).startswith(" "):
                    o["text"] = text_of(o) + " "
                o["text"] = text_of(o) + text_of(t)
                o["p1"] = t["p1"]
                if "glyphs" in o and "glyphs" in t:
                    o["glyphs"] = o["glyphs"] + t["glyphs"]
                out[-1] = o
                continue
            if _next_slanted_word(o, t):
                o = o.copy()
                o["text"] = text_of(o).rstrip() + " " + text_of(t).lstrip()
                o["p1"] = t["p1"]
                if "glyphs" in o and "glyphs" in t:
                    o["glyphs"] = o["glyphs"] + t["glyphs"]
                out[-1] = o
                continue
            # small capitals: "F" then a smaller "ULL" on the same baseline,
            # touching it (LaTeX \textsc: the word keeps the larger size)
            ts, os_ = text_of(t).strip(), text_of(o).strip()
            if (_SMALLCAP_LO * o["size"] <= t["size"] <= _SMALLCAP_HI * o["size"] and ts.isalpha() and
                    ts.isupper() and os_[-1:].isalpha() and os_[-1:].isupper() and
                    d < _WORD_GAP_EMS * o["size"] and not text_of(t)[:1].isspace()):
                o = o.copy()
                o["text"] = text_of(o) + text_of(t)
                o["p1"] = t["p1"]
                if "glyphs" in o and "glyphs" in t:
                    o["glyphs"] = o["glyphs"] + t["glyphs"]
                out[-1] = o
                continue
            # superscript exponent, e.g. "10" followed by a smaller raised "3"
            raise_ = ((t["p0"][0] - o["p1"][0]) * o["up"][0] +
                      (t["p0"][1] - o["p1"][1]) * o["up"][1]) / max(
                math.hypot(*o["up"]), 1e-9)
            along = math.hypot(t["p0"][0] - o["p1"][0] - (o["up"][0] * raise_ / max(math.hypot(*o["up"]), 1e-9)),
                               t["p0"][1] - o["p1"][1] - (o["up"][1] * raise_ / max(math.hypot(*o["up"]), 1e-9)))
            if (t["size"] < _SUPER_MAX * o["size"] and SUPER_RAISE_LO * o["size"] < raise_ < SUPER_RAISE_HI * o["size"]
                    and along < _SUPER_GAP_EMS * o["size"] and power_base(text_of(o))
                    and re.fullmatch(r"\s*[-\u2212+]?\d+\s*", text_of(t))):
                o = o.copy()
                o["text"] = text_of(o).strip() + "^" + text_of(t).strip()
                # extend the label along its baseline to the exponent's end
                bx, by = o["p1"][0] - o["p0"][0], o["p1"][1] - o["p0"][1]
                bl = math.hypot(bx, by)
                if bl > 1e-9:
                    ux, uy = bx / bl, by / bl
                    d = (t["p1"][0] - o["p0"][0]) * ux + (t["p1"][1] - o["p0"][1]) * uy
                    if d > bl:
                        o["p1"] = (o["p0"][0] + ux * d, o["p0"][1] + uy * d)
                out[-1] = o
                continue
        out.append(t.copy())
    for t in out:
        p0, p1, up = t["p0"], t["p1"], t["up"]
        xs = [p0[0], p1[0], p0[0] + up[0], p1[0] + up[0]]
        ys = [p0[1], p1[1], p0[1] + up[1], p1[1] + up[1]]
        t["bbox"] = (min(xs), min(ys), max(xs), max(ys))
        t["center"] = ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2)
        ang = math.degrees(math.atan2(p1[1] - p0[1], p1[0] - p0[0])) if p1 != p0 else 0.0
        t["rotated"] = not (abs(ang) < _UPRIGHT_DEG or abs(abs(ang) - 180) < _UPRIGHT_DEG)
        t["angle"] = ang
        t["value"] = parse_number(text_of(t))
        if t["value"] is None and (pv := parse_pair(text_of(t))) is not None:
            t["value"], t["pair"] = pv
        t["date"] = t["value"] is not None and parse_date(text_of(t)) is not None
    return out


def split_numbers(t: Text) -> list[Text]:
    """A level text of two or more numbers set as one string with spaces
    ("12.8 25.6": Memory_systems_cacheDRAMdisk-051's last two category
    labels, close together) as one item per number, placed by its glyphs;
    any other text as itself.  Returns a list."""
    words = text_of(t).split()
    gl = t.get("glyphs")
    if len(words) < 2 or t.get("rotated") or not gl or \
            any(parse_number(w) is None for w in words) or \
            len([g for g in gl if not g[0].isspace()]) != sum(len(w) for w in words):
        return [t]
    gl = [g for g in gl if not g[0].isspace()]
    out: list[Text] = []
    k = 0
    for w in words:
        out.append(_glyph_piece(t, gl[k:k + len(w)], w))
        k += len(w)
    return out


def split_into_words(t: Text) -> list[Text]:
    """A level text of two or more words as one item per word, placed by
    its glyphs (text.labels: category labels set close together, read as
    one string - zheng-phd-143's "diffutils findutils"); any other text
    (turned, or without a glyph for each character) as itself."""
    words = text_of(t).split()
    gl = [g for g in t.get("glyphs") or [] if not g[0].isspace()]
    if len(words) < 2 or t.get("rotated") or "up" not in t or len(gl) != sum(len(w) for w in words):
        return [t]
    out: list[Text] = []
    k = 0
    for w in words:
        out.append(_glyph_piece(t, gl[k:k + len(w)], w))
        k += len(w)
    return out


def split_at_capitals(t: Text) -> list[Text]:
    """A level text of one run of letters with capitals inside it
    ("AntBeeCat") as one item per capitalised piece, placed by its glyphs:
    category names set so close that they run into one string (ggplot2's
    25 names under a heat map 248 pt wide: pdf-stress bundle of
    2026-12-15, seed 3, b9fa46601116).  Any other text as itself."""
    txt = text_of(t)
    gl = [g for g in t.get("glyphs") or [] if not g[0].isspace()]
    if t.get("rotated") or "up" not in t or not txt.isalpha() or len(gl) != len(txt):
        return [t]
    cuts = [0] + [i for i in range(1, len(txt)) if txt[i].isupper() and txt[i - 1].islower()] + [len(txt)]
    if len(cuts) < 3:
        return [t]
    return [_glyph_piece(t, gl[a:b], txt[a:b]) for a, b in zip(cuts, cuts[1:])]


def _glyph_piece(t: Text, part: list[tuple[str, Point, Point]], w: str) -> Text:
    """A level text's run of glyphs `part` as a text item of its own,
    reading `w`, boxed by the run's baseline and the text's up vector."""
    up = t["up"]
    p0, p1 = part[0][1], part[-1][2]
    xs = [p0[0], p1[0], p0[0] + up[0], p1[0] + up[0]]
    ys = [p0[1], p1[1], p0[1] + up[1], p1[1] + up[1]]
    u: Text = {**t, "text": w, "p0": p0, "p1": p1, "glyphs": part, "value": parse_number(w),
               "bbox": (min(xs), min(ys), max(xs), max(ys))}
    u["center"] = (mid_x(u["bbox"]), mid_y(u["bbox"]))
    return u


_WIDE_GAP_EMS = 0.75  # glyphs of one label: under 0.75 of a font size apart


def split_wide_gaps(t: Text) -> list[Text]:
    """A level text whose words stand 0.75 of a font size apart or more
    (a space is about a quarter) as one item per run of closer words,
    placed by its glyphs: two category labels the reader joined
    (Google-consumer-workloads-data-movement-004's "Gmail" and the first
    line of "Google Calendar", 7 pt apart in 8 pt type, made one label
    between two bars).  Any other text as itself.  Returns a list."""
    words = text_of(t).split()
    gl = [g for g in t.get("glyphs") or [] if not g[0].isspace()]
    if len(words) < 2 or t.get("rotated") or not gl or "up" not in t or \
            len(gl) != sum(len(w) for w in words):
        return [t]
    size = t.get("size") or 1.0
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
    return [_glyph_piece(t, gl[a:e], " ".join(ws)) for a, e, ws in runs]
