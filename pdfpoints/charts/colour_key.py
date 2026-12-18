"""Heat maps drawn as pictures whose colour key names ranges: a colour
bar drawn as a picture, a label beside each stretch of it ("3+",
"2.50178 to 3", ... "0.5089 to 1.00712"), and a picture filling the plot
whose pixels are read against it (variability-ibm-2006-002's tolerance map
of I-V space).  Each pixel block of the map becomes a tile whose value is
the label of the stretch of the key its colour matches."""

from __future__ import annotations

import math
import re
from collections.abc import Sequence

from ..model import RGB, GraphOut, Picture, Symbol, Text, text_of
from ..read.images import read_image

_KEY_ASPECT = 3.0       # a key: three times as long as wide or more (variability-ibm-2006-002: 7.6)
_KEY_LABELS_MIN = 3     # with 3 labels or more beside it (variability-ibm-2006-002: 6)
_KEY_GAP_EMS = 2.0      # starting within 2 font sizes of its side
_KEY_MATCH = 0.12       # a pixel matches the key within 0.12 (RGB, 0..1; JPEG noise)
_KEY_SHARE = 0.5        # a map: half its sampled pixels or more match the key
_KEY_COVER = 0.9        # the map picture fills 90% of the plot (as heat_tiles._PICTURE_COVER)
_KEY_MAX_CELLS = 50000  # at most 50 000 tiles: pixels taken in square blocks

_RANGE = re.compile(r"^\s*(-?[\d.]+(?:[eE][-+]?\d+)?)\s+to\s+(-?[\d.]+(?:[eE][-+]?\d+)?)\s*$")

# a key: its colours, top to bottom (or left to right), each with the label of its stretch
Key = list[tuple[RGB, str]]


def range_value(label: str) -> str:
    """A key label as a value: "a to b" as "a,b" (a range, as elsewhere);
    any other label as it is ("3+")."""
    m = _RANGE.match(label)
    return f"{m.group(1)},{m.group(2)}" if m else label.strip()


def find_range_keys(pictures: Sequence[Picture], texts: list[Text]) -> list[Key]:
    """Colour keys drawn as upright pictures (three times as tall as wide
    or more) with three labels or more beside their right side (starting
    within 2 font sizes of it, centred within the key's height): each row
    of the picture, its middle pixel, takes the label nearest it."""
    out: list[Key] = []
    for pic in pictures:
        bx0, by0, bx1, by1 = pic["box"]
        if bx1 - bx0 <= 0 or by1 - by0 < _KEY_ASPECT * (bx1 - bx0):
            continue
        labels = [t for t in texts if text_of(t).strip() and not t.get("rotated") and
                  0 <= t["bbox"][0] - bx1 <= _KEY_GAP_EMS * (t.get("size") or 1.0) and
                  by0 - 0.5 * (t.get("size") or 1.0) <= t["center"][1] <= by1 + 0.5 * (t.get("size") or 1.0)]
        if len(labels) < _KEY_LABELS_MIN:
            continue
        img = read_image(pic["xobj"])
        if not img:
            continue
        w, h, rgb, _ = img
        key: Key = []
        for r in range(h):
            y = by1 - (r + 0.5) / h * (by1 - by0)
            near = min(labels, key=lambda t: abs(t["center"][1] - y))
            key.append((rgb[r * w + w // 2], text_of(near).strip()))
        out.append(key)
    return out


def _match(key: Key, c: RGB) -> str | None:
    """The label of the key colour nearest c, if within _KEY_MATCH."""
    best = min(key, key=lambda kc: math.dist(kc[0], c))
    return best[1] if math.dist(best[0], c) <= _KEY_MATCH else None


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
        for key in keys:
            tiles: list[Symbol] = []
            for j in range(rows):
                py = j * k + k // 2
                cy = by1 - (py + 0.5) / h * (by1 - by0)
                for i in range(cols):
                    px = i * k + k // 2
                    col = rgb[py * w + px]
                    label = _match(key, col)
                    if label is None:
                        continue
                    tiles.append({"shape": "tile", "cx": bx0 + (px + 0.5) / w * (bx1 - bx0), "cy": cy,
                                  "size": min(cw, ch), "w": cw, "h": ch, "filled": True, "rgb": col, "idx": 0,
                                  "picture": True, "key_value": range_value(label)})
            if len(tiles) >= _KEY_SHARE * cols * rows:
                return tiles
    return []
