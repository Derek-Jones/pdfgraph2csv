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

from ...geometry import bbox_of, exact_sum, height, principal_axis, union_box, width
from ...letterforms import forms_like, moments
from ...model import Box, PartKey, Point, Text, above_0
from .common import CAP_HEIGHT, READ_QUALITY, WORD_MAX, readable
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
_ROUNDING_PT = 0.01  # outlines are written to 0.01 pt (letters._ROUNDING_PT)
_DOT_SIZE_FRAC = 0.45  # a decimal point inside a slanted word: at most 0.45 of its glyphs' size (pdf-stress seed 6, dbc098367e39)


def _size(gl: Glyph) -> float:
    b = gl["box"]
    return max(b[2] - b[0], b[3] - b[1])


def _mid(gl: Glyph) -> Point:
    b = gl["box"]
    return ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)


def _turn(q: Point, c: float, s: float) -> Point:
    """q turned by the angle whose cosine and sine are c and s."""
    return (q[0] * c - q[1] * s, q[0] * s + q[1] * c)


_COMMON_MIN = 4          # words along one slant that is no multiple of 15: four or more (9)
_COMMON_DEG = 2.0        # their lines' slants within 2 degrees of each other's middle (0.9)
_COMMON_TRIES = (0, -1, 1, -2, 2, -3, 3)  # read at so many degrees from it, the best kept (-1)


def _raw_slant(run: list[Glyph]) -> float:
    """The slant of the line through a run's middles, in degrees (-90 to 90]."""
    return math.degrees(principal_axis([_mid(gl) for gl in run])[0])


def _common_slant(runs: list[list[Glyph]]) -> float | None:
    """The slant four words or more share that is no multiple of 15, some
    of them more than 4 degrees off any: pdf-stress seed 21's 6ae47e41edf7,
    years at 25 degrees, three of nine read at 30 and none of the rest.
    Whole degrees, the best reading of all the words together."""
    raw = [(a, run) for run in runs if _SLANT_LO <= abs(a := _raw_slant(run)) <= _SLANT_HI]
    if len(raw) < _COMMON_MIN:
        return None
    mid = sorted(a for a, _ in raw)[len(raw) // 2]
    like = [(a, run) for a, run in raw if abs(a - mid) <= _COMMON_DEG]
    if len(like) < _COMMON_MIN or all(_slant(run) is not None for _, run in like):
        return None
    best: tuple[float, float] | None = None
    for d in _COMMON_TRIES:
        ang = round(mid) + d
        read = [_turned_word(run, ang) for _, run in like]
        if any(q < READ_QUALITY or not readable(text) for text, q, _ in read):
            continue
        total = exact_sum(q for _, q, _ in read)
        if best is None or total > best[0]:
            best = (total, float(ang))
    return best[1] if best else None


def _slant(run: list[Glyph]) -> float | None:
    """The slant of a run of glyphs in degrees (-90 to 90, read left to
    right): the least-squares line through their middles, snapped to a
    multiple of 15 degrees within 4; None when it is no slant or near no
    such multiple (Gold_1-s2.0-S016764232400131X-main-031: 60 degrees)."""
    ang = _raw_slant(run)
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


def _runs(glyphs: list[Glyph], least: int = _RUN_MIN) -> list[list[Glyph]]:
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
    return [r for r in runs if least <= len(r) <= WORD_MAX]


def _inner_dots(run: list[Glyph], dots: set[PartKey]) -> list[Glyph] | None:
    """A run with its `dots` glyphs (diamonds) kept only inside it, each
    between two other glyphs and at most 0.45 of their middle size: a
    decimal point turned 45 degrees with its label is a diamond (pdf-stress
    seed 6, dbc098367e39: R's svg labels "8.650" ... at 45 degrees read
    8650, their points left as diamond markers).  None when the run has
    other dots (a run of diamonds along a curve stays no word)."""
    def dot(gl: Glyph) -> bool:
        return bool(gl["members"]) and set(gl["members"]) <= dots
    if not any(dot(gl) for gl in run):
        return run
    real = [_size(gl) for gl in run if not dot(gl)]
    if len(real) < 2:
        return None
    real.sort()
    mid = real[len(real) // 2]
    for i, gl in enumerate(run):
        if dot(gl) and not (0 < i < len(run) - 1 and not dot(run[i - 1]) and not dot(run[i + 1])
                            and _size(gl) <= _DOT_SIZE_FRAC * mid):
            return None
    return run


def slanted_words(glyphs: list[Glyph], dots: set[PartKey]) -> list[tuple[list[Glyph], Text]]:
    """The slanted numeric words among glyphs left unread: (the word's
    glyphs, its text item) - Gold_1-s2.0-S016764232400131X-main-031's x
    labels.  `dots`: the parts of diamond glyphs, which may only be the
    decimal points inside a word (_inner_dots)."""
    out: list[tuple[list[Glyph], Text]] = []
    found: list[tuple[float, Text]] = []
    off: list[tuple[float, list[Glyph]]] = []       # (off every multiple of 15: raw slant, run)
    common = _common_slant([r for r in _runs(glyphs) if not _markers(r)])
    for whole in _runs(glyphs):
        run = _inner_dots(whole, dots)
        if run is None:
            continue
        # (its slant and shapes from its glyphs less the points: a point
        # sits on the baseline, off the line through the middles)
        # (or any small glyph inside the word: a square point turned 60
        # degrees is no diamond - pdf-stress seed 20's 7ccb0a8abd4c)
        sizes = sorted(_size(gl) for gl in run)
        small = _DOT_SIZE_FRAC * sizes[len(sizes) // 2]
        shapes = [gl for gl in run if not (gl["members"] and set(gl["members"]) <= dots)]
        core = [gl for i, gl in enumerate(run) if any(gl is q for q in shapes) and
                not (0 < i < len(run) - 1 and _size(gl) <= small)]
        ang = _slant(core) if len(core) >= 2 else None
        if common is not None and len(core) >= 2 and abs(_raw_slant(core) - common) <= _COMMON_DEG + max(_COMMON_TRIES):
            ang = common
        if _markers(shapes):
            continue
        if ang is None:
            if len(core) >= _RUN_MIN:
                off.append((_raw_slant(core), run))
            continue
        got = _read_turned(run, ang)
        if got is not None:
            out.append((run, got))
            found.append((ang, got))
    # (a last digit whose middle lies off the others', as a 7's does: at the
    # slant of three words or more like it - pdf-stress seed 18's
    # 9d9240aa72c0, "2007", "2017" and "2027" along 49.3 to 49.8 degrees
    # among ten years along 45.9 to 47.4)
    for raw, run in off:
        like = [(a, t) for a, t in found if abs(a - raw) <= _LIKE_DEG]
        if len(like) >= _SHORT_AS_MIN and len({a for a, _ in like}) == 1:
            got = _read_turned(run, like[0][0])
            if got is not None and got.rgb == like[0][1].rgb and \
                    any(abs(got.size - t.size) <= _SHORT_SIZE_FRAC * t.size for _, t in like):
                out.append((run, got))
    return out + _short_words(glyphs, out, found)


_SHORT_AS_MIN = 3        # pdf-stress seed 20, e662b928c8dc: short words read at the slant of three words or more (12)
_LIKE_DEG = 6.0          # pdf-stress seed 18, 9d9240aa72c0: a word at the others' slant within 6 degrees (4.8)
_PAIR_SNAP_DEG = 7.4     # half a step at most (5.1)
_PAIRS_MIN = 2           # two numbers of two digits (4)
_SHORT_MIN = 3           # three of them or more (24)
_SHORT_SIZE_FRAC = 0.05  # as tall as those within 5% (0.01)


def _pair_slant(run: list[Glyph]) -> float | None:
    """The multiple of 15 degrees two glyphs stand along, within half a step: their
    middles lie off the line by the digits' shapes ("10": 65 for 60)."""
    ang = _raw_slant(run)
    snap = round(ang / _SNAP_STEP) * _SNAP_STEP
    return snap if _SLANT_LO <= abs(snap) <= _SLANT_HI and abs(ang - snap) <= _PAIR_SNAP_DEG else None


def _short_words(glyphs: list[Glyph], words: list[tuple[list[Glyph], Text]],
                 found: list[tuple[float, Text]]) -> list[tuple[list[Glyph], Text]]:
    """Numbers of one or two digits, too short to show their slant, read at
    the slant of three longer ones or more, as tall and of their colour,
    when three or more read so (pdf-stress seed 20's e662b928c8dc: 0, 1 ...
    4 under one panel, 1990 ... under the next)."""
    slants = [a for a in {a for a, _ in found} if sum(1 for b, _ in found if b == a) >= _SHORT_AS_MIN]
    if not found:
        # (or at the slant two numbers of two digits or more show by the
        # line through them: pdf-stress seed 21's 5fb242144ef4, "0" and "10"
        # at 60 degrees under four panels)
        pairs = [(a, t) for run in _runs(glyphs, 2) if len(run) == 2 and not _markers(run) and (a := _pair_slant(run)) is not None and
                 (t := _read_turned(run, a)) is not None and t.text.isdigit()]
        for a in {a for a, _ in pairs}:
            same = [t for b, t in pairs if b == a]
            if len(same) >= _PAIRS_MIN and all(abs(t.size - same[0].size) <= _SHORT_SIZE_FRAC * same[0].size and
                                               t.rgb == same[0].rgb for t in same):
                slants, found = [a], pairs
                break
    if len(slants) != 1:
        return []
    like = [t for a, t in found if a == slants[0]]
    size = sorted(t.size for t in like)[len(like) // 2]
    used = {id(gl) for run, _ in words for gl in run}
    out = []
    for run in _runs([gl for gl in glyphs if id(gl) not in used], 1):
        if len(run) >= _RUN_MIN:
            continue
        got = _read_turned(run, slants[0])
        if got is not None and got.text.isdigit() and abs(got.size - size) <= _SHORT_SIZE_FRAC * size and got.rgb == like[0].rgb:
            out.append((run, got))
    return out if len(out) >= _SHORT_MIN else []


_STRAY_AS_MIN = 4        # pdf-stress seed 13, f9b83748c7b0: strays read at the slant of four words or more (6)
_STRAY_LEVEL_EMS = 0.3   # one end level with an end of two of them within 0.3 of a size (0.05)
_STRAY_LIKE = 2          # (two of them)


def slanted_strays(glyphs: list[Glyph], words: list[Text]) -> list[tuple[list[Glyph], Text]]:
    """Numbers of a row of slanted ones whose glyphs were taken for
    something else: a "1" at 60 degrees read alone as a "7" on its side,
    the "000" after it and a lone "0" as rings (pdf-stress seed 13's
    f9b83748c7b0).  `glyphs`: those read alone or left as rings; each run
    of them is read at the slant of `words`, four or more along one, and
    kept when it is a number as tall as they are, in their colour, one of
    its ends level with theirs."""
    slants = [round(t.angle) if t.angle else round(math.degrees(math.atan2(t.p1[1] - t.p0[1], t.p1[0] - t.p0[0]))) for t in words]
    common = max(set(slants), key=slants.count, default=0)
    like = [t for t, a in zip(words, slants) if a == common]
    if len(like) < _STRAY_AS_MIN:
        return []
    size = sorted(t.size for t in like)[len(like) // 2]
    out = []
    for run in _runs(glyphs, 1):
        got = _read_turned(run, float(common))
        if got is None or not got.text.isdigit() or abs(got.size - size) > _SHORT_SIZE_FRAC * size or got.rgb != like[0].rgb:
            continue
        if any(sum(1 for t in like if abs((t.p0, t.p1)[k][1] - (got.p0, got.p1)[k][1]) <= _STRAY_LEVEL_EMS * size) >= _STRAY_LIKE
               for k in (0, 1)):
            out.append((run, got))
    return out


def _levelled(run: list[Glyph], ang: float) -> list[Glyph]:
    """A run turned back by its slant."""
    rad = math.radians(ang)
    c, s = math.cos(rad), math.sin(rad)
    level: list[Glyph] = []
    for gl in run:
        polys: list[Sequence[Point]] = [[_turn(q, c, -s) for q in poly] for poly in gl["polys"]]
        level.append(Glyph(path=gl["path"], box=bbox_of([q for poly in polys for q in poly]),
                           polys=polys, members=gl["members"], rgb=gl["rgb"]))
    return level


def _turned_word(run: list[Glyph], ang: float) -> tuple[str, float, Box]:
    """read_word of a run turned back by its slant: (text, quality, box)."""
    return read_word(_levelled(run, ang), 0)


_WORD_GAP = 0.3       # panels-heat-matplotlib-svg-rsvg-1593: words a gap of 0.3 of a digit's height apart or more (0.5; between digits 0.2)


def _interval(level: list[Glyph]) -> str | None:
    """"0 to 0.5": three words, the middle one a "t" and an "o", between two
    numbers (pdf-stress's panels-heat-matplotlib-svg-rsvg-1593, the names of
    its columns read as 100.5, 0.5101, ...)."""
    tall = max(gl["box"][3] - gl["box"][1] for gl in level)
    words = [[level[0]]]
    for a, b in zip(level, level[1:]):
        if b["box"][0] - a["box"][2] >= _WORD_GAP * tall:
            words.append([])
        words[-1].append(b)
    if len(words) != 3 or len(words[1]) != 2:
        return None
    # (the "o" by its shape; the "t" by its place, narrower and taller: its
    # own shape is not known at 25 degrees rounded off)
    t, o = words[1]
    m = moments(o["polys"])
    if m is None or not any(f.char == "o" for f in forms_like(m, len(o["polys"]) - 1, _ROUNDING_PT / math.sqrt(m[0]))) or \
            width(t["box"]) >= width(o["box"]) or height(t["box"]) <= height(o["box"]):
        return None
    ends = [read_word(w, 0) for w in (words[0], words[2])]
    return " to ".join(text for text, _q, _b in ends) if all(q >= READ_QUALITY and readable(text) for text, q, _b in ends) else None


def _read_turned(run: list[Glyph], ang: float) -> Text | None:
    """A run read as level text once turned back by its slant, or None."""
    level = _levelled(run, ang)
    text, q, wb = read_word(level, 0)
    if between := _interval(level):
        text, wb = between, union_box([gl["box"] for gl in level])
    elif q < READ_QUALITY or not readable(text):
        return None
    if wb[3] <= wb[1]:
        return None                     # (of no height: no text has a size of 0)
    return _text_item(run, text, wb, math.cos(math.radians(ang)), math.sin(math.radians(ang)))


def _text_item(word: list[Glyph], text: str, wb: Box, c: float, s: float) -> Text:
    """A text item for a word read level in the frame turned back by the
    slant (cosine c, sine s): its points turned onto the page."""
    p0 = _turn((wb[0], wb[1]), c, s)
    p1 = _turn((wb[2], wb[1]), c, s)
    top = _turn((wb[0], wb[3]), c, s)
    return Text(text=text, p0=p0, p1=p1, up=(top[0] - p0[0], top[1] - p0[1]),
            size=above_0((wb[3] - wb[1]) / CAP_HEIGHT), idx=min(gl["path"] for gl in word),
            rgb=word[0].get("rgb"), outlined=True)
