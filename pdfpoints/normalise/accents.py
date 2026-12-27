"""Accents and degree signs set as texts of their own, joined to their
letters: TeX's "\\tilde q" is a "\u02dc" drawn over a "q"."""

from __future__ import annotations

import math

from ..model import Text, text_of, up_of

# the spacing accents, and the combining characters that say them of a letter
_ACCENTS = {"\u02dc": "\u0303", "\u02c6": "\u0302", "\u00af": "\u0304", "\u02c9": "\u0304", "\u02d9": "\u0307", "\u00a8": "\u0308",
            "\u02c7": "\u030c", "\u02d8": "\u0306", "\u02da": "\u030a"}
_ACCENT_RISE_EMS = 0.5     # 2101.10789-010: an accent raised up to half a size over its letter (0.24)
_DEGREE_GAP_EMS = 0.35     # 220222_2-166: a degree sign within 0.35 of its letter's size of it (0.17)


def _along_up(t: Text, o: Text) -> tuple[float, float]:
    """How far t's start lies along o's baseline from o's start, and over it."""
    ux, uy = up_of(o)
    n = math.hypot(ux, uy) or 1.0
    dx, dy = t.p0[0] - o.p0[0], t.p0[1] - o.p0[1]
    return (dx * uy - dy * ux) / n, (dx * ux + dy * uy) / n


def join_accents(texts: list[Text]) -> list[Text]:
    """An accent drawn on its own over the first letter of the text after it
    is the letter's (2101.10789-010's panel titles, "\u03bb\u0303=0.129, q\u0303=1.365",
    read as three texts, names over the panel), and a raised degree sign
    before "C" or "F" the unit's (220222_2-166: "(\u00b0C)")."""
    if not any(t.text.strip() in _ACCENTS or t.text.strip() == "\u00b0" for t in texts):
        return texts
    out: list[Text] = []
    k = 0
    while k < len(texts):
        t = texts[k]
        n = texts[k + 1] if k + 1 < len(texts) else None
        s = t.text.strip()
        k += 1
        if n is None or not (s in _ACCENTS or s == "\u00b0") or not (word := text_of(n)).strip():
            out.append(t)
            continue
        along, up = _along_up(t, n)
        wide = math.dist(n.p0, n.p1) / len(word) if not n.glyphs else math.dist(n.glyphs[0][1], n.glyphs[0][2])
        mid = along + math.dist(t.p0, t.p1) / 2
        if s in _ACCENTS and word[0].isalpha() and 0 <= mid <= wide and 0 <= up <= _ACCENT_RISE_EMS * n.size:
            j = n.copy()
            j.text = word[0] + _ACCENTS[s] + word[1:]
        elif s == "\u00b0" and word.strip()[0] in "CF" and up > 0 and \
                0 <= -along - math.dist(t.p0, t.p1) <= _DEGREE_GAP_EMS * n.size:
            j = n.copy()
            j.text = "\u00b0" + word
            # (from the bracket before it, where one is)
            prev = out[-1] if out and text_of(out[-1]).rstrip().endswith("(") else None
            ux, uy = up_of(n)
            size = math.hypot(ux, uy) or 1.0
            back = -along
            if prev is not None and 0 <= -_along_up(prev, n)[0] - math.dist(prev.p0, prev.p1) <= back + _DEGREE_GAP_EMS * n.size:
                back = -_along_up(prev, n)[0] - math.dist(prev.p0, prev.p1)
            j.p0 = (n.p0[0] - back * uy / size, n.p0[1] + back * ux / size)
        else:
            out.append(t)
            continue
        if j.glyphs is not None:
            j.glyphs = [(j.text[:2] if s in _ACCENTS else j.text[:1] + j.glyphs[0][0], j.p0, j.glyphs[0][2]), *j.glyphs[1:]]
        out.append(j)
        k += 1
    return out
