"""Numbers whose shapes are nearly as good as another number's, and the way
up of a row of them: what one label leaves open, the labels beside it tell
(scales.expected_readings).
"""

from __future__ import annotations

import itertools
import math
import re
from collections.abc import Sequence

from ...geometry import exact_sum, frame_rect
from ...model import QUARTERS, TURN_BACK, Box, Turn
from .common import READ_QUALITY, readable
from .digits import close_digits
from .records import Best, Glyph, Reading, ReadWord

_CLOSE = 0.05            # a reading within 0.05 of the best (2401.02772-027's "6": 0.013; of 6254 digits read in the suite 203 have one)
_CLOSE_DIGITS = 6        # of numbers of 6 digits or fewer
_CLOSE_MAX = 64          # and no more than 64 readings
_ROW_MIN = 3             # a row of three numbers or more tells its way up (2401.02772-027: 5)
_ROW_LEVEL = 0.3         # their middles level within 0.3 of their height
# no number starts so: "100" the other way up, stress-wk-twelve-scales
_LEADING_ZERO_RE = re.compile(r"-?0\d")
_UPSIDE_DOWN: dict[Turn, Turn] = {0: 180, 180: 0, 90: -90, -90: 90}


def close_readings(word: list[Glyph], best: Best, read: ReadWord) -> tuple[str, ...] | None:
    """The number as read, then the others its shapes are nearly as good as,
    the same way up or upside down; None without any."""
    raw, quality, _box = read(word, best.turn)
    if not raw.replace(".", "").replace("-", "").isdigit() or len(raw) != len(word) or not best.text.endswith(raw):
        return None
    out: list[str] = []
    if sum(ch.isdigit() for ch in raw) <= _CLOSE_DIGITS:
        slots = close_digits(word, best.turn, raw, _CLOSE)
        if math.prod(len(s) for s in slots) <= _CLOSE_MAX:
            out = ["".join(chars) for chars in itertools.product(*slots)]
    text, q, _box = read(word, _UPSIDE_DOWN[best.turn])
    if q >= max(READ_QUALITY, quality - _CLOSE) and readable(text):
        out.append(text)
    others = [t for t in dict.fromkeys(out) if t != raw and not _LEADING_ZERO_RE.match(t)]
    return (raw, *others) if others else None


def _middle(box: Box, turn: Turn) -> tuple[float, float]:
    """The middle of a reading's box, on the page (its frame turned back)."""
    b = frame_rect(box, TURN_BACK[turn])
    return (b[0] + b[2]) / 2, (b[1] + b[3]) / 2


def rows_way_up(readings: Sequence[Reading], page_rot: Turn | None, read: ReadWord) -> dict[int, Best]:
    """Numbers read upside down beside others: a row of three or more, read
    the way up that suits all of them best, where the page's longer words
    say nothing of that direction (6 and 9, 0 and 1 are read both ways:
    2401.02772-027's x labels 2, 4, "9", 8, 10).  Keyed by id(word)."""
    out: dict[int, Best] = {}
    for pair in ((0, 180), (90, -90)):
        if page_rot in pair:
            continue
        rows: list[tuple[float, float, list[tuple[list[Glyph], Best]]]] = []
        for word, best in readings:
            if not word or best.turn not in pair or best.quality < READ_QUALITY or not readable(best.text):
                continue
            across = _middle(best.box, best.turn)[1 if pair[0] == 0 else 0]
            high = best.box[3] - best.box[1]
            row = next((r for r in rows if abs(r[0] - across) <= _ROW_LEVEL * high and abs(r[1] - high) <= _ROW_LEVEL * high), None)
            if row is None:
                rows.append((across, high, [(word, best)]))
            else:
                row[2].append((word, best))
        for _across, _high, words in rows:
            if len(words) < _ROW_MIN:
                continue
            up = max((t for t in QUARTERS if t in pair), key=lambda t: exact_sum(read(w, t)[1] for w, _b in words))
            for word, best in words:
                if best.turn != up:
                    text, q, box = read(word, up)
                    if q >= READ_QUALITY and readable(text):
                        out[id(word)] = Best(up, q, text, box)
    return out
