"""Colour naming: the nearest CSS colour name for an RGB triple.
"""

from __future__ import annotations

import functools
from collections.abc import Sequence

from .model import RGB

_CSS = """aliceblue f0f8ff antiquewhite faebd7 aqua 00ffff aquamarine 7fffd4
azure f0ffff beige f5f5dc bisque ffe4c4 black 000000 blanchedalmond ffebcd
blue 0000ff blueviolet 8a2be2 brown a52a2a burlywood deb887 cadetblue 5f9ea0
chartreuse 7fff00 chocolate d2691e coral ff7f50 cornflowerblue 6495ed
cornsilk fff8dc crimson dc143c cyan 00ffff darkblue 00008b darkcyan 008b8b
darkgoldenrod b8860b darkgray a9a9a9 darkgreen 006400 darkkhaki bdb76b
darkmagenta 8b008b darkolivegreen 556b2f darkorange ff8c00 darkorchid 9932cc
darkred 8b0000 darksalmon e9967a darkseagreen 8fbc8f darkslateblue 483d8b
darkslategray 2f4f4f darkturquoise 00ced1 darkviolet 9400d3 deeppink ff1493
deepskyblue 00bfff dimgray 696969 dodgerblue 1e90ff firebrick b22222
floralwhite fffaf0 forestgreen 228b22 fuchsia ff00ff gainsboro dcdcdc
ghostwhite f8f8ff gold ffd700 goldenrod daa520 gray 808080 green 008000
greenyellow adff2f honeydew f0fff0 hotpink ff69b4 indianred cd5c5c
indigo 4b0082 ivory fffff0 khaki f0e68c lavender e6e6fa lavenderblush fff0f5
lawngreen 7cfc00 lemonchiffon fffacd lightblue add8e6 lightcoral f08080
lightcyan e0ffff lightgoldenrodyellow fafad2 lightgray d3d3d3 lightgreen 90ee90
lightpink ffb6c1 lightsalmon ffa07a lightseagreen 20b2aa lightskyblue 87cefa
lightslategray 778899 lightsteelblue b0c4de lightyellow ffffe0 lime 00ff00
limegreen 32cd32 linen faf0e6 magenta ff00ff maroon 800000
mediumaquamarine 66cdaa mediumblue 0000cd mediumorchid ba55d3
mediumpurple 9370db mediumseagreen 3cb371 mediumslateblue 7b68ee
mediumspringgreen 00fa9a mediumturquoise 48d1cc mediumvioletred c71585
midnightblue 191970 mintcream f5fffa mistyrose ffe4e1 moccasin ffe4b5
navajowhite ffdead navy 000080 oldlace fdf5e6 olive 808000 olivedrab 6b8e23
orange ffa500 orangered ff4500 orchid da70d6 palegoldenrod eee8aa
palegreen 98fb98 paleturquoise afeeee palevioletred db7093 papayawhip ffefd5
peachpuff ffdab9 peru cd853f pink ffc0cb plum dda0dd powderblue b0e0e6
purple 800080 rebeccapurple 663399 red ff0000 rosybrown bc8f8f royalblue 4169e1
saddlebrown 8b4513 salmon fa8072 sandybrown f4a460 seagreen 2e8b57
seashell fff5ee sienna a0522d silver c0c0c0 skyblue 87ceeb slateblue 6a5acd
slategray 708090 snow fffafa springgreen 00ff7f steelblue 4682b4 tan d2b48c
teal 008080 thistle d8bfd8 tomato ff6347 turquoise 40e0d0 violet ee82ee
wheat f5deb3 white ffffff whitesmoke f5f5f5 yellow ffff00 yellowgreen 9acd32"""


_CSS_COLORS = [(n, tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)))
               for n, h in zip(_CSS.split()[0::2], _CSS.split()[1::2])]


GREY_MAX = 0.05       # a grey, white or black: the channels within 0.05 of each other
COLOURED_MIN = 0.15   # clearly coloured: over 0.15 apart (2612.14811v1-010's green heading 0.2; habits' pale bands 0.14 are neither)


def is_grey(rgb: Sequence[float]) -> bool:
    """Black, white or a grey between them?"""
    return max(rgb) - min(rgb) <= GREY_MAX


def is_coloured(rgb: Sequence[float]) -> bool:
    """Clearly in a colour?  (A tint so pale that it may be a grey is
    neither coloured nor grey.)"""
    return max(rgb) - min(rgb) > COLOURED_MIN


def color_name(rgb: RGB | None) -> tuple[str, str]:
    """(nearest CSS colour name, '#rrggbb') of an RGB triple in 0..1."""
    return _color_name(None if rgb is None else tuple(rgb))


@functools.lru_cache(maxsize=4096)
def _color_name(rgb: RGB | None) -> tuple[str, str]:
    # cached: pages with 100 000 markers use only a few colours
    if rgb is None:
        return "unknown", ""
    c = tuple(max(0, min(255, round(v * 255))) for v in rgb)
    hexs = "#{:02x}{:02x}{:02x}".format(*c)
    # (whole numbers; of two names as near, the first)
    r, g, b = c
    _off, k = min(((r - x) ** 2 + (g - y) ** 2 + (b - z) ** 2, k) for k, (_name, (x, y, z)) in enumerate(_CSS_COLORS))
    return _CSS_COLORS[k][0], hexs
