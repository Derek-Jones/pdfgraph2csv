"""Heat maps drawn as pictures whose colour key names ranges: a colour
bar drawn as a picture, a label beside each stretch of it ("3+",
"2.50178 to 3", ... "0.5089 to 1.00712"), and a picture filling the plot
whose pixels are read against it (variability-ibm-2006-002's tolerance map
of I-V space).  Each pixel block of the map becomes a tile whose value is
the label of the stretch of the key its colour matches."""

from __future__ import annotations

import itertools
import math
import re
from collections.abc import Sequence
from typing import NamedTuple

from ..geometry import least_squares, mid_x, mid_y, rect_distance
from ..model import RGB, Box, GraphOut, Picture, Symbol, Text, Tile, resolve_named_tuple
from ..read.images import read_image

_KEY_ASPECT = 3.0       # a key: three times as long as wide or more (variability-ibm-2006-002: 7.6)
_KEY_LABELS_MIN = 3     # with 3 labels or more beside it (variability-ibm-2006-002: 6)
_KEY_GAP_EMS = 2.0      # starting within 2 font sizes of its side
_KEY_PIECE_PT = 0.5     # pieces of one bar: their sides within 0.5 pt (0.0)
_KEY_FIT = 0.02         # numbers beside it are its scale: each within 2% of their range of a line (1-s2.0-S0166497225000653-main-018: 0.002)
_KEY_MATCH = 0.12       # a pixel matches the key within 0.12 (RGB, 0..1; JPEG noise)
_KEY_SHARE = 0.5        # a map: half its sampled pixels or more match the key
_KEY_COVER = 0.9        # the map picture fills 90% of the plot (as heat_tiles._PICTURE_COVER)
_KEY_MAX_CELLS = 50000  # at most 50 000 tiles: pixels taken in square blocks

_RANGE = re.compile(r"^\s*(-?[\d.]+(?:[eE][-+]?\d+)?)\s+to\s+(-?[\d.]+(?:[eE][-+]?\d+)?)\s*$")

class Key(NamedTuple):
    """A key: its box, and its colours, top to bottom (or left to right),
    each with the label of its stretch."""
    box: Box
    rows: list[tuple[RGB, str]]


resolve_named_tuple(Key, globals())


def range_value(label: str) -> str:
    """A key label as a value: "a to b" as "a,b" (a range, as elsewhere);
    any other label as it is ("3+")."""
    m = _RANGE.match(label)
    return f"{m.group(1)},{m.group(2)}" if m else label.strip()


def _number_scale(labels: list[Text]) -> tuple[float, float] | None:
    """(slope, value at 0) of the line through a key's labels when they are
    all numbers standing on one; else None."""
    pts = [(t.center[1], t.value) for t in labels if t.value is not None and not _RANGE.match(t.text)]
    if len(pts) < len(labels) or len({v for _, v in pts}) < _KEY_LABELS_MIN:
        return None
    line = least_squares([y for y, _ in pts], [v for _, v in pts])
    span = max(v for _, v in pts) - min(v for _, v in pts)
    if line is None or not line[0] or max(abs(line[0] * y + line[1] - v) for y, v in pts) > _KEY_FIT * span:
        return None
    return line


def find_range_keys(pictures: Sequence[Picture], texts: list[Text]) -> list[Key]:
    """Colour keys drawn as upright pictures (three times as tall as wide
    or more) with three labels or more beside their right side (starting
    within 2 font sizes of it, centred within the key's height): each row
    of the picture, its middle pixel, takes the label nearest it, or, the
    labels numbers on one scale, its value on it."""
    out: list[Key] = []
    for pic in pictures:
        bx0, by0, bx1, by1 = pic["box"]
        if bx1 - bx0 <= 0 or by1 - by0 < _KEY_ASPECT * (bx1 - bx0):
            continue
        labels = [t for t in texts if t.text.strip() and not t.rotated and
                  0 <= t.bbox[0] - bx1 <= _KEY_GAP_EMS * t.size and
                  by0 - 0.5 * t.size <= t.center[1] <= by1 + 0.5 * t.size]
        if len(labels) < _KEY_LABELS_MIN:
            continue
        img = read_image(pic["xobj"])
        if not img:
            continue
        w, h, rgb, _ = img
        key: list[tuple[RGB, str]] = []
        # (numbers on a scale beside it: each row the value between them, to
        # the decimals a row resolves - 1-s2.0-S0166497225000653-main-018's 0.2 to 0.8)
        scale = _number_scale(labels)
        step = abs(scale[0]) * (by1 - by0) / h if scale is not None else 1.0
        places = max(0, math.ceil(-math.log10(step)))
        for r in range(h):
            y = by1 - (r + 0.5) / h * (by1 - by0)
            if scale is not None:
                v = scale[0] * y + scale[1]
                key.append((rgb[r * w + w // 2], f"{round(v, places) + 0.0:.{places}f}"))
                continue
            near = min(labels, key=lambda t: abs(t.center[1] - y))
            key.append((rgb[r * w + w // 2], near.text.strip()))
        # (one bar in pieces, drawn over each other's ends: one key)
        for k, o in enumerate(out):
            if abs(o.box[0] - bx0) <= _KEY_PIECE_PT and abs(o.box[2] - bx1) <= _KEY_PIECE_PT and o.box[1] <= by1 and by0 <= o.box[3]:
                out[k] = Key((min(o.box[0], bx0), min(o.box[1], by0), max(o.box[2], bx1), max(o.box[3], by1)), o.rows + key)
                break
        else:
            out.append(Key(pic["box"], key))
    return out


def _match(colours: list[RGB], labels: list[str], c: RGB) -> str | None:
    """The label of the key colour nearest c, if within _KEY_MATCH."""
    far = list(map(math.dist, colours, itertools.repeat(c)))
    least = min(far)
    return labels[far.index(least)] if least <= _KEY_MATCH else None


def key_tiles(g: GraphOut, pictures: Sequence[Picture], keys: list[Key]) -> list[Symbol]:
    """The tiles of a picture filling the plot (90% or more, upright,
    within it but for 2 pt) read against a range key: the picture in square
    blocks of pixels (as few as keep 50 000 tiles or fewer), each block's
    middle pixel valued by the key; blocks of no key colour (lines drawn in
    the picture, its ground) are none.  [] unless half the blocks or more
    match one key."""
    x0, y0, x1, y1 = g["rect"]
    area = (x1 - x0) * (y1 - y0)
    for pic in pictures:
        bx0, by0, bx1, by1 = pic["box"]
        a, b, c, d, _, _ = pic["ctm"]
        if abs(b) > 1e-6 or abs(c) > 1e-6 or a <= 0 or d <= 0 or bx0 < x0 - 2 or by0 < y0 - 2 or \
                bx1 > x1 + 2 or by1 > y1 + 2 or (bx1 - bx0) * (by1 - by0) < _KEY_COVER * area:
            continue
        img = read_image(pic["xobj"])
        if not img:
            continue
        w, h, rgb, _ = img
        k = max(1, math.ceil(math.sqrt(w * h / _KEY_MAX_CELLS)))
        cols, rows = w // k, h // k
        if cols < 2 or rows < 2:
            continue
        cw, ch = (bx1 - bx0) / w * k, (by1 - by0) / h * k
        # (the key beside the plot first: each may have its own scale)
        for key in sorted(keys, key=lambda k: rect_distance(k.box, mid_x(g["rect"]), mid_y(g["rect"]))):
            tiles: list[Symbol] = []
            # (a colour looked up once: 43 000 pixels against 690 steps)
            values: dict[RGB, str | None] = {}
            distinct = {c: v for c, v in reversed(key.rows)}
            colours, labels = list(distinct)[::-1], list(distinct.values())[::-1]
            for j in range(rows):
                py = j * k + k // 2
                cy = by1 - (py + 0.5) / h * (by1 - by0)
                for i in range(cols):
                    px = i * k + k // 2
                    col = rgb[py * w + px]
                    if col not in values:
                        values[col] = _match(colours, labels, col)
                    label = values[col]
                    if label is None:
                        continue
                    tiles.append(Tile(shape="tile", cx=bx0 + (px + 0.5) / w * (bx1 - bx0), cy=cy,
                                  size=min(cw, ch), w=cw, h=ch, filled=True, rgb=col, idx=0,
                                  picture=True, key_value=range_value(label)))
            if len(tiles) >= _KEY_SHARE * cols * rows:
                return tiles
    return []
