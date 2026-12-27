"""Letters known by their outlines.  Text converted to filled outlines
keeps the exact shapes of its font's glyphs, whatever its size and turn,
and so do the glyphs of fonts whose character maps are lost.  Each part of
a glyph (an outer contour with its holes: "i" has two) is described by its
area, its centre and its second and third moments, compared with those of
the fonts figures are set in (letter_shapes.txt, made by
tests/make_letter_templates.py: numbers only, no outlines; read when a
page first asks for it).

A lone part tells little ("l", "I" and "|" are all upright bars).  Parts
are read together: one font, one size, one direction and one baseline
must fit every one of them (read_line), so a word is read whole or not at
all.
"""

from __future__ import annotations

import math
import os
from collections.abc import Iterator, Mapping, Sequence
from typing import NamedTuple

from .model import Point
from .model.basic import resolve_named_tuple

# area, centre x and y, then the moments about it divided by the area to
# the power that makes them free of size: xx, xy, yy, xxx, xxy, xyy, yyy
Moments = tuple[float, float, float, float, float, float, float, float, float, float]


def moments(polys: Sequence[Sequence[Point]]) -> Moments | None:
    """The moments of a part: the first polygon (the outer contour) less
    the others (its holes); None for one of no area."""
    m = [0.0] * 10
    ox, oy = polys[0][0] if polys and len(polys[0]) else (0.0, 0.0)
    for k, poly in enumerate(polys):
        s = [0.0] * 10
        n = len(poly)
        if n < 3:
            continue
        x0, y0 = poly[n - 1][0] - ox, poly[n - 1][1] - oy
        for qx, qy in poly:
            x1, y1 = qx - ox, qy - oy
            c = x0 * y1 - x1 * y0
            if c:
                s[0] += c
                s[1] += c * (x0 + x1)
                s[2] += c * (y0 + y1)
                s[3] += c * (x0 * x0 + x0 * x1 + x1 * x1)
                s[4] += c * (x0 * (2 * y0 + y1) + x1 * (y0 + 2 * y1))
                s[5] += c * (y0 * y0 + y0 * y1 + y1 * y1)
                s[6] += c * (x0 + x1) * (x0 * x0 + x1 * x1)
                s[7] += c * (x0 * x0 * (3 * y0 + y1) + 2 * x0 * x1 * (y0 + y1) + x1 * x1 * (y0 + 3 * y1))
                s[8] += c * (y0 * y0 * (3 * x0 + x1) + 2 * y0 * y1 * (x0 + x1) + y1 * y1 * (x0 + 3 * x1))
                s[9] += c * (y0 + y1) * (y0 * y0 + y1 * y1)
            x0, y0 = x1, y1
        sign = (1.0 if s[0] > 0 else -1.0) * (1.0 if k == 0 else -1.0)
        for i in range(10):
            m[i] += sign * s[i]
    a = m[0] / 2
    if a <= 0:
        return None
    cx, cy = m[1] / 6 / a, m[2] / 6 / a
    xx, xy, yy = m[3] / 12, m[4] / 24, m[5] / 12
    xxx, xxy, xyy, yyy = m[6] / 20, m[7] / 60, m[8] / 60, m[9] / 20
    a2, a3 = a * a, a ** 2.5
    return (a, cx + ox, cy + oy, (xx - a * cx * cx) / a2, (xy - a * cx * cy) / a2, (yy - a * cy * cy) / a2,
            (xxx - 3 * cx * xx + 2 * a * cx ** 3) / a3,
            (xxy - 2 * cx * xy - cy * xx + 2 * a * cx * cx * cy) / a3,
            (xyy - 2 * cy * xy - cx * yy + 2 * a * cx * cy * cy) / a3,
            (yyy - 3 * cy * yy + 2 * a * cy ** 3) / a3)


def turned(m: Moments, c: float, s: float) -> Moments:
    """The moments of the same part turned about the origin by the angle
    whose cosine and sine are c and s."""
    a, x, y, xx, xy, yy, xxx, xxy, xyy, yyy = m
    return (a, c * x - s * y, s * x + c * y,
            c * c * xx - 2 * c * s * xy + s * s * yy,
            c * s * (xx - yy) + (c * c - s * s) * xy,
            s * s * xx + 2 * c * s * xy + c * c * yy,
            c ** 3 * xxx - 3 * c * c * s * xxy + 3 * c * s * s * xyy - s ** 3 * yyy,
            c * c * s * xxx + (c ** 3 - 2 * c * s * s) * xxy + (s ** 3 - 2 * c * c * s) * xyy + c * s * s * yyy,
            c * s * s * xxx + (2 * c * c * s - s ** 3) * xxy + (c ** 3 - 2 * c * s * s) * xyy - c * c * s * yyy,
            s ** 3 * xxx + 3 * c * s * s * xxy + 3 * c * c * s * xyy + c ** 3 * yyy)


class Form(NamedTuple):
    """One part of one glyph of one font, in em."""
    font: int
    char: str
    part: int           # which of the glyph's parts
    parts: int          # of how many
    holes: int
    advance: float
    m: Moments


resolve_named_tuple(Form, globals())


_GLYPHS_MIN = 3         # a font's glyphs known by three of them or more (0586ace7de62: 24 of 24)
_GLYPHS_SHARE = 0.6     # and three fifths of those with an outline
_GLYPH_SIZE = 0.02      # drawn at one size within 2%
_GLYPH_PLACE = 0.03     # on the origin and baseline within 0.03 em


def outline_parts(polys: Sequence[Sequence[Point]]) -> list[list[Sequence[Point]]]:
    """A glyph's outer contours, each with the contours inside its box."""
    boxed = []
    for p in polys:
        xs, ys = [q[0] for q in p], [q[1] for q in p]
        boxed.append(((min(xs), min(ys), max(xs), max(ys)), p))
    boxed.sort(key=lambda bp: -(bp[0][2] - bp[0][0]) * (bp[0][3] - bp[0][1]))
    out: list[tuple[tuple[float, float, float, float], list[Sequence[Point]]]] = []
    for b, p in boxed:
        for ob, group in out:
            if ob[0] - 1e-6 <= b[0] and ob[1] - 1e-6 <= b[1] and b[2] <= ob[2] + 1e-6 and b[3] <= ob[3] + 1e-6:
                group.append(p)
                break
        else:
            out.append((b, [p]))
    return [g for _, g in out]


def letters_of(glyphs: Mapping[int, Sequence[Sequence[Point]]], em: float) -> dict[int, str]:
    """{code: character} of a font's glyphs (their contours by character
    code, `em` units to the em), known by the font that draws most of them
    alike at one size; {} when none does.  For fonts whose character map
    is lost: pdftocairo maps every glyph of matplotlib's Type 3 fonts to
    U+FFFD (pdf-stress seed 20's 0586ace7de62, 55aa94d05914)."""
    fits: dict[int, dict[int, list[tuple[float, str]]]] = {}       # font -> code -> [(size, character)]
    known = 0
    for code, polys in glyphs.items():
        parts = [(p, moments(p)) for p in outline_parts([q for q in polys if len(q) > 2])]
        if not parts or any(m is None for _p, m in parts):
            continue
        known += 1
        got: dict[tuple[int, str], dict[int, float]] = {}
        for p, m in parts:
            assert m is not None
            for f in forms_like(m, len(p) - 1):
                size = math.sqrt(m[0] / f.m[0])
                if f.parts == len(parts) and abs(m[1] - f.m[1] * size) <= _GLYPH_PLACE * size and \
                        abs(m[2] - f.m[2] * size) <= _GLYPH_PLACE * size:
                    got.setdefault((f.font, f.char), {})[f.part] = size
        for (font, char), at in got.items():
            if len(at) == len(parts):
                fits.setdefault(font, {}).setdefault(code, []).append((max(at.values()), char))
    best: dict[int, str] = {}
    for codes in fits.values():
        for size in {round(z / em, 2) * em for cs in codes.values() for z, _c in cs}:
            mine = {code: min(ok)[1] for code, cs in codes.items()
                    if (ok := [(abs(z - size), c) for z, c in cs if abs(z - size) <= _GLYPH_SIZE * size])}
            if len(mine) > len(best):
                best = mine
    return best if len(best) >= max(_GLYPHS_MIN, _GLYPHS_SHARE * known) else {}


_AREA_UNIT, _PLACE_UNIT, _SECOND_UNIT, _THIRD_UNIT = 1e-5, 1e-3, 5e-4, 5e-4    # the units letter_shapes.txt's integers count
_CELL = 0.02         # forms filed in cells of 0.02 by their xx and xy moments
_SECOND_TOL = (0.005, 0.035)   # a part's second moments within 0.005 and 3.5% of a form's (0586ace7de62's DejaVu Sans: 0.001; 13adeec05856's ")" at 6 pt: 3.1%)
_FINE_MAX = 0.25               # smaller than four of the page's rounding steps: no shape left to know
_LONG_TOL = 0.005              # and 0.005 of its yy (cheyette2024limited-011's "%": 0.0059 at 0.87)
_THIRD_TOL = (0.004, 0.06)     # and its third moments within 0.004 and 6%


_PLAIN_THIRD = 0.002  # third moments and tilt under 0.002: a plain shape (a bar: 0; DejaVu Sans's "c": 0.03)


_MIRRORED = {"(": ")", "[": "]", "<": ">", "{": "}"}


SHAPES_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "letter_shapes.txt")


def stored_shapes() -> Iterator[tuple[str, str, list[int]]]:
    """(font, character, its part's integers) of each line of
    letter_shapes.txt, which says what they are."""
    font = ""
    with open(SHAPES_FILE, encoding="utf-8") as f:
        for line in f:
            if line.startswith("font "):
                font = line.split()[1]
            elif font:                    # (the notes come before the first font)
                char, *numbers = line.split()
                yield font, char, [int(v) for v in numbers]


def _load() -> dict[tuple[int, int], list[Form]]:
    """The forms of letter_shapes.txt, filed by their second moments."""
    out: dict[tuple[int, int], list[Form]] = {}
    opening: list[Form] = []
    for name, char, (part, parts, holes, adv, *q) in stored_shapes():
        if name not in _FONTS:
            _FONTS.append(name)
        m: Moments = (q[0] * _AREA_UNIT, q[1] * _PLACE_UNIT, q[2] * _PLACE_UNIT,
                      q[3] * _SECOND_UNIT, q[4] * _SECOND_UNIT, q[5] * _SECOND_UNIT,
                      q[6] * _THIRD_UNIT, q[7] * _THIRD_UNIT, q[8] * _THIRD_UNIT, q[9] * _THIRD_UNIT)
        f = Form(len(_FONTS) - 1, char, part, parts, holes, adv * _PLACE_UNIT, m)
        out.setdefault((math.floor(min(m[3], 2.0) / _CELL), math.floor(m[4] / _CELL)), []).append(f)
        if f.char in _MIRRORED:
            opening.append(f)
    # (a font's ")" is its "(" turned about: where the fonts these shapes
    # come from held only the one, or drew the other a little otherwise -
    # CMR7, s10664-023-10339-2-027's "(a)")
    for f in opening:
        a, x, y, xx, xy, yy, xxx, xxy, xyy, yyy = f.m
        g = f._replace(char=_MIRRORED[f.char], m=(a, f.advance - x, y, xx, -xy, yy, -xxx, xxy, -xyy, yyy))
        out.setdefault((math.floor(min(xx, 2.0) / _CELL), math.floor(-xy / _CELL)), []).append(g)
    return out


_FONTS: list[str] = []                       # the fonts of the forms, by number
_FORMS: list[dict[tuple[int, int], list[Form]]] = []
_SPAN: list[tuple[int, int, float]] = []     # the lowest and highest cell of xy, the largest yy


def forms_like(m: Moments, holes: int, fine: float = 0.0) -> list[Form]:
    """The forms a part's moments fit, upright as given.  `fine`: how
    coarse the page's numbers are against the part's size (0.01 pt over
    the root of its area): small letters are rounded letters."""
    if not _FORMS:
        _FORMS.append(_load())
        _SPAN.append((min(j for _i, j in _FORMS[0]), max(j for _i, j in _FORMS[0]),
                      max(f.m[5] for fs in _FORMS[0].values() for f in fs)))
    grid = _FORMS[0]
    out: list[Form] = []
    r2, r3, a3 = _SECOND_TOL[1] + fine, _THIRD_TOL[1] + 2 * fine, _THIRD_TOL[0] + 0.2 * fine
    a2 = _SECOND_TOL[0]
    t2, t11 = a2 + r2 * m[3], a2 + r2 * abs(m[4])
    _a, _x, _y, xx, xy, yy, xxx, xxy, xyy, yyy = m
    # (a line, long and thin, is no letter: Peruma_PhD-096's, whose moments
    # reach over millions of cells)
    low, high, tallest = _SPAN[0]
    # (long parts, the stroke of "%", bend further by the same rounding)
    a3 += _LONG_TOL * yy
    if yy - a2 > (1 + r2) * tallest or fine > _FINE_MAX:
        return out
    for i in range(max(0, math.floor(min(xx - t2, 2.0) / _CELL)), math.floor(min(xx + t2, 2.0) / _CELL) + 1):
        for j in range(max(low, math.floor((xy - t11) / _CELL)), min(high, math.floor((xy + t11) / _CELL)) + 1):
            for f in grid.get((i, j), ()):
                g = f.m
                if f.holes == holes and abs(yy - g[5]) <= a2 + r2 * g[5] and abs(xx - g[3]) <= a2 + r2 * g[3] and \
                        abs(xy - g[4]) <= a2 + r2 * abs(g[4]) and abs(yyy - g[9]) <= a3 + r3 * abs(g[9]) and \
                        abs(xxx - g[6]) <= a3 + r3 * abs(g[6]) and abs(xxy - g[7]) <= a3 + r3 * abs(g[7]) and \
                        abs(xyy - g[8]) <= a3 + r3 * abs(g[8]):
                    out.append(f)
    return out


def form_of(font: int, char: str) -> Form | None:
    """The form of a letter drawn in one part in a font, or None."""
    if not _FORMS:
        return None
    return next((f for fs in _FORMS[0].values() for f in fs if f.font == font and f.char == char and f.parts == 1), None)


def plain(m: Moments) -> bool:
    """Whether a part is as good as symmetric both ways: a bar, a dot, a
    ring - a mark as well as a letter."""
    return max(abs(v) for v in m[6:]) <= _PLAIN_THIRD and abs(m[4]) <= _PLAIN_THIRD


def font_name(font: int) -> str:
    return _FONTS[font]
