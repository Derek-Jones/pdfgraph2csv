"""Series told apart by how far one colour shows through: a legend whose
patches are one colour at two opacities or more (the user's
2605.17119v1-008: "Malloc" in one blue at 0.25, 0.5, 0.75 and 1).  Every
shape filled in that colour takes the shade it shows on white, so that the
bars and their keys agree and the shades are colours of their own.
"""

from __future__ import annotations

from ..geometry import path_bbox, rect_of
from ..model import RGB, Path

_SAME_PT = 0.1         # keys of one legend: as wide and as high within 0.1 pt (0.0)
_KEY_MAX_PT = 30.0     # a key up to 30 pt wide (14)
_FLAT = 1.3            # lying, 1.3 times as wide as high or more, or as high as wide (2.9)


def _key_shades(paths: list[Path]) -> set[RGB]:
    """The colours that small rectangles of one size, level or in a
    column, are filled with at two opacities or more."""
    # (by size and colour, then by left side and by foot: ESEUR-030's 189 000
    # little rectangles are looked at once each)
    opacities: dict[tuple[int, int, RGB], dict[tuple[str, int], set[tuple[int, float]]]] = {}
    for p in paths:
        if not p.fill or p.fill_rgb is None or p.style is None or len(p.subpaths) != 1 or rect_of(p.subpaths[0]) is None:
            continue
        b = path_bbox(p)
        w, h = b[2] - b[0], b[3] - b[1]
        if 1.0 < w <= _KEY_MAX_PT and (w >= _FLAT * h or abs(w - h) <= _SAME_PT) and h > 1.0:
            x, y = round(b[0] / _SAME_PT), round(b[1] / _SAME_PT)
            lines = opacities.setdefault((round(w / _SAME_PT), round(h / _SAME_PT), p.fill_rgb), {})
            lines.setdefault(("column", x), set()).add((y, p.style.alpha))
            lines.setdefault(("row", y), set()).add((x, p.style.alpha))
    # (two places or more: one patch painted twice is no two keys)
    return {rgb for (_w, _h, rgb), lines in opacities.items()
            if any(len({a for _at, a in on}) > 1 and len({at for at, _a in on}) > 1 for on in lines.values())}


def shade_keys(paths: list[Path]) -> list[Path]:
    """The page's paths, those filled in a colour its legend shows in
    several shades given the shade each has on white."""
    shades = _key_shades(paths)
    if not shades:
        return paths

    def on_white(p: Path) -> Path:
        if not p.fill or p.fill_rgb not in shades or p.style is None or p.style.alpha >= 1.0:
            return p
        a = p.style.alpha
        r, g, b = p.fill_rgb
        return p.replace(fill_rgb=(round(1 - a + a * r, 4), round(1 - a + a * g, 4), round(1 - a + a * b, 4)))
    return [on_white(p) for p in paths]
