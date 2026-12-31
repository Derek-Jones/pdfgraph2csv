"""Curves named by words in their own colours: "oil" in red beside a red
curve, "gas" in blue beside a blue one, and "coal" in black by the only
other (220222_2-169's three plots).  There is no legend and no key: a
corner of a curve level with its name is a point like the others.
"""

from __future__ import annotations

from collections.abc import Sequence

from ..geometry import inside_rect, mid_point
from ..graphs.nongraphs import axis_label_ids
from ..model import RGB, GraphOut, Symbol, Text

_NAMED_MIN = 2          # two curves or more named by their colours (220222_2-169: 2)
_COLOUR_SAME = 0.02     # a name's colour and its curve's alike within 0.02 (0.0)
_CHROMA_MIN = 0.2       # a colour, no black or grey: its strongest and weakest parts 0.2 apart (1.0)
_LETTERS_MIN = 2        # a name has two letters or more ("oil": 3)
_WORD_GAP_EMS = 0.8     # words of one name: under 0.8 of their size apart (0.4)
_LETTER_GAP_EMS = 0.15  # and written together, the figure of "CO2", under 0.15 (0.0)
_SIZE_SAME = 0.15       # the black name as large as the coloured ones within 15% (0.0)


def _blocks(texts: Sequence[Text]) -> list[tuple[str, float, RGB]]:
    """The names: words level with each other and of one colour, joined;
    (words, size, colour)."""
    runs: list[list[Text]] = []
    for t in sorted(texts, key=lambda t: t.bbox[0]):
        for run in runs:
            last = run[-1]
            level = min(t.bbox[3], last.bbox[3]) - max(t.bbox[1], last.bbox[1])
            if t.rgb == last.rgb and level > 0 and t.bbox[0] - last.bbox[2] <= _WORD_GAP_EMS * max(t.size, last.size):
                run.append(t)
                break
        else:
            runs.append([t])
    out: list[tuple[str, float, RGB]] = []
    for run in runs:
        words = run[0].text.strip()
        for a, b in zip(run, run[1:]):
            words += ("" if b.bbox[0] - a.bbox[2] < _LETTER_GAP_EMS * max(a.size, b.size) else " ") + b.text.strip()
        rgb = run[0].rgb
        if rgb is not None and sum(ch.isalpha() for ch in words) >= _LETTERS_MIN:
            out.append((words, max(t.size for t in run), rgb))
    return out


def _alike(a: RGB, b: RGB) -> bool:
    return max(abs(u - v) for u, v in zip(a, b)) <= _COLOUR_SAME


def _is_colour(c: RGB) -> bool:
    return max(c) - min(c) >= _CHROMA_MIN


def own_colour_names(graphs: list[GraphOut], symbols: list[Symbol], texts: list[Text], line_names: dict[int, str]) -> dict[int, str]:
    """{id(line point): name} for the curves of graphs where two colours or
    more, of lines without a name yet, have one name each.  (The black
    curve may have been given a remark at its end: 220222_2-169's "Total
    Added: 123 ppmV".)"""
    out: dict[int, str] = {}
    for g in graphs:
        rect = g["rect"]
        curves: dict[RGB, list[Symbol]] = {}
        for s in symbols:
            if s.shape == "line" and s.rgb is not None and inside_rect(rect, s.cx, s.cy):
                curves.setdefault(s.rgb, []).append(s)
        if len(curves) < _NAMED_MIN or any(id(s) in line_names for rgb, pts in curves.items() if _is_colour(rgb) for s in pts):
            continue
        own = axis_label_ids(g)
        names = _blocks([t for t in texts if id(t) not in own and t.text.strip() and not t.rotated and inside_rect(rect, *mid_point(t.bbox))])
        found: dict[RGB, tuple[str, float]] = {}
        for rgb in curves:
            mine = [n for n in names if _alike(n[2], rgb)]
            if _is_colour(rgb) and len(mine) == 1:
                found[rgb] = mine[0][:2]
        if len(found) < _NAMED_MIN or len({name for name, _size in found.values()}) < len(found):
            continue
        rest = [rgb for rgb in curves if rgb not in found]
        size = max(size for _name, size in found.values())
        black = [n for n in names if rest and _alike(n[2], rest[0]) and abs(n[1] - size) <= _SIZE_SAME * size and not any(ch.isdigit() for ch in n[0])]
        if len(rest) == 1 and len(black) == 1:
            found[rest[0]] = black[0][:2]
        # (all of a curve: the part that runs out of the plot too)
        steps = {(s.idx, rgb): found[rgb][0] for rgb in found for s in curves[rgb]}
        out.update((id(s), steps[s.idx, s.rgb]) for s in symbols if s.shape == "line" and s.rgb is not None and (s.idx, s.rgb) in steps)
    return out
