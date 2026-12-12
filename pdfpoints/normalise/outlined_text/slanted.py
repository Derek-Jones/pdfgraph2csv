"""Words of outlined glyphs set on a slant (neither level nor upright):
matplotlib's x labels turned 60 degrees, drawn as outlines, one path per
glyph (Gold_1-s2.0-S016764232400131X-main-031: "1.0e-06" ...
"5.0e-01" under a log axis, crowded labels overlapping each other).  The
glyphs of such a label are drawn one after another, so a word is a run of
glyphs consecutive in the drawing order, each near the one before; the
run's slant is that of the line through its glyphs' middles, and the word
is read in the frame turned by it.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

from ...geometry import bbox_of, principal_axis
from ...model import Box, Point, Text
from .common import _CAP_HEIGHT, _READ_QUALITY, _WORD_MAX, readable
from .digits import read_word
from .glyphs import is_upright_poly
from .records import Glyph

_STEP_PATHS = 2      # glyphs of a word: drawn within 2 drawing steps of each other
_STEP_SIZES = 1.3    # their middles within 1.3 of the bigger glyph's size
_RUN_MIN = 3         # a slanted word: 3 glyphs or more
_SLANT_LO = 15.0     # its slant between 15
_SLANT_HI = 75.0     # and 75 degrees from level (either way)
_SNAP_DEG = 4.0      # a slant within 4 degrees of a multiple of 15 is that multiple
_SNAP_STEP = 15.0    # (multiples of 15 degrees)
_ALIKE_PT = 0.05     # shapes alike: boxes of one size within 0.05 pt


def _size(gl: Glyph) -> float:
    b = gl["box"]
    return max(b[2] - b[0], b[3] - b[1])


def _mid(gl: Glyph) -> Point:
    b = gl["box"]
    return ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)


def _turn(q: Point, c: float, s: float) -> Point:
    """q turned by the angle whose cosine and sine are c and s."""
    return (q[0] * c - q[1] * s, q[0] * s + q[1] * c)


def _slant(run: list[Glyph]) -> float | None:
    """The slant of a run of glyphs in degrees (-90 to 90, read left to
    right): the least-squares line through their middles, snapped to a
    multiple of 15 degrees within 4; None when it is no slant or near no
    such multiple (Gold_1-s2.0-S016764232400131X-main-031: 60 degrees)."""
    ang = math.degrees(principal_axis([_mid(gl) for gl in run])[0])      # (-90, 90]
    if not _SLANT_LO <= abs(ang) <= _SLANT_HI:
        return None
    # (labels are turned by round angles: markers up a curve are not -
    # 460-201's circles drawn one after another at 36.5 and -38.5 degrees)
    snap = round(ang / _SNAP_STEP) * _SNAP_STEP
    return snap if abs(ang - snap) <= _SNAP_DEG else None


def _shape(gl: Glyph) -> tuple[tuple[tuple[float, float], ...], ...]:
    """A glyph's outlines relative to its box's corner (to 0.01 pt)."""
    x0, y0 = gl["box"][0], gl["box"][1]
    return tuple(tuple((round(q[0] - x0, 2), round(q[1] - y0, 2)) for q in poly) for poly in gl["polys"])


def _markers(run: list[Glyph]) -> bool:
    """Is a run markers in a line, no word: its shapes all alike, or half of
    them upright rectangles (the glyphs of slanted text are turned with it)
    - 460-201's Q-Q plot, open squares drawn one after another up a
    diagonal, read "000"."""
    if len({_shape(gl) for gl in run}) == 1:
        return True
    b0 = run[0]["box"]
    if all(len(gl["polys"]) == len(run[0]["polys"]) and
           abs((gl["box"][2] - gl["box"][0]) - (b0[2] - b0[0])) <= _ALIKE_PT and
           abs((gl["box"][3] - gl["box"][1]) - (b0[3] - b0[1])) <= _ALIKE_PT for gl in run):
        return True                         # (of one size and number of outlines)
    return sum(1 for gl in run if is_upright_poly(gl["polys"][0], gl["box"])) * 2 >= len(run)


def _runs(glyphs: list[Glyph]) -> list[list[Glyph]]:
    """Glyphs in drawing order cut into runs: each glyph drawn within two
    steps of the one before and its middle near it
    (Gold_1-s2.0-S016764232400131X-main-031: each label's glyphs drawn one
    after another, two tick paths between labels)."""
    order = sorted(glyphs, key=lambda gl: (gl["path"], gl["members"][0]))
    runs: list[list[Glyph]] = []
    run: list[Glyph] = []
    for gl in order:
        if run:
            last = run[-1]
            (ax, ay), (bx, by) = _mid(last), _mid(gl)
            if gl["path"] - last["path"] <= _STEP_PATHS and gl["rgb"] == last["rgb"] and \
                    math.hypot(bx - ax, by - ay) <= _STEP_SIZES * max(_size(last), _size(gl)):
                run.append(gl)
                continue
            runs.append(run)
        run = [gl]
    if run:
        runs.append(run)
    return [r for r in runs if _RUN_MIN <= len(r) <= _WORD_MAX]


def slanted_words(glyphs: list[Glyph]) -> list[tuple[list[Glyph], Text]]:
    """The slanted numeric words among glyphs left unread: (the word's
    glyphs, its text item) - Gold_1-s2.0-S016764232400131X-main-031's x
    labels."""
    out: list[tuple[list[Glyph], Text]] = []
    for run in _runs(glyphs):
        ang = _slant(run)
        if ang is None or _markers(run):
            continue
        rad = math.radians(ang)
        c, s = math.cos(rad), math.sin(rad)
        # (turned back by the slant: the word level, read as level text)
        level: list[Glyph] = []
        for gl in run:
            polys: list[Sequence[Point]] = [[_turn(q, c, -s) for q in poly] for poly in gl["polys"]]
            level.append(Glyph(path=gl["path"], box=bbox_of([q for poly in polys for q in poly]),
                               polys=polys, members=gl["members"], rgb=gl["rgb"]))
        text, q, wb = read_word(level, 0)
        if q < _READ_QUALITY or not readable(text):
            continue
        out.append((run, _text_item(run, text, wb, c, s)))
    return out


def _text_item(word: list[Glyph], text: str, wb: Box, c: float, s: float) -> Text:
    """A text item for a word read level in the frame turned back by the
    slant (cosine c, sine s): its points turned onto the page."""
    p0 = _turn((wb[0], wb[1]), c, s)
    p1 = _turn((wb[2], wb[1]), c, s)
    top = _turn((wb[0], wb[3]), c, s)
    return {"text": text, "p0": p0, "p1": p1, "up": (top[0] - p0[0], top[1] - p0[1]),
            "size": (wb[3] - wb[1]) / _CAP_HEIGHT, "idx": min(gl["path"] for gl in word),
            "rgb": word[0].get("rgb"), "outlined": True}
