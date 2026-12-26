"""Series named by the figure's caption alone: "KDataSets is shown using
gray dots, and MiDataSets is shown using black crosses"
(2355585.2355594-010); or by swatches set among its words (2505.02346v1-
006).
"""

from __future__ import annotations

import re

from ..geometry import exact_sum, inside_rect, mid_x
from ..graphs import graph_locator
from ..marks.symbols import symbol_signature
from ..model import BAND_SHAPES, RGB, Box, GraphOut, Legend, Shape, Symbol, Text
from ..page import Page
from ..parts import parts_of

_Look = tuple[str, bool, str]      # a marker's shape, whether filled, its colour (symbol_signature)

_SAID = re.compile(
    r"(?P<name>[A-Z][\w-]*(?: [\w-]+){0,2}?),? (?:is|are) (?:shown|plotted|drawn|represented|marked|indicated|denoted|displayed) "
    r"(?:using|by|with|as|in)(?: the)? (?:(?:small|solid|filled|open|hollow) )?"
    r"(?P<colour>black|gr[ae]y|red|green|blue|orange|purple|yellow|brown|pink|cyan) "
    r"(?P<shape>dot|circle|cross|plus(?: sign)?|square|triangle|diamond|star|asterisk)(?:e?s)?\b")
_SHAPES = {"dot": ("circle",), "circle": ("circle",), "cross": ("cross", "plus"), "plus": ("plus",), "plus sign": ("plus",),
           "square": ("square",), "triangle": ("triangle",), "diamond": ("diamond", "thin-diamond"), "star": ("star",), "asterisk": ("asterisk", "star")}
# (the plain colours a caption names, as matplotlib and CSS draw them)
_COLOURS = {"black": (0.0, 0.0, 0.0), "gray": (0.6, 0.6, 0.6), "red": (0.9, 0.1, 0.1), "green": (0.1, 0.6, 0.1), "blue": (0.1, 0.3, 0.9),
            "orange": (1.0, 0.6, 0.1), "purple": (0.5, 0.2, 0.7), "yellow": (0.95, 0.9, 0.2), "brown": (0.55, 0.35, 0.2),
            "pink": (1.0, 0.65, 0.8), "cyan": (0.1, 0.85, 0.9)}
_NAMES_MIN = 2         # 2355585.2355594-010: two series or more named so (2)
_SKIP: tuple[Shape, ...] = ("bar", "line", "tile", "area", "stem", "tick", "errorbar", "rectangle", *BAND_SHAPES)


def _plain_colour(s: Symbol) -> str:
    """The plain colour nearest a symbol's."""
    rgb = s.rgb or (0.0, 0.0, 0.0)
    return min(_COLOURS, key=lambda c: exact_sum((a - b) ** 2 for a, b in zip(rgb, _COLOURS[c])))


def caption_names(graphs: list[GraphOut], symbols: list[Symbol], legend: Legend, *, page: Page) -> dict[tuple[int, _Look], str]:
    """{(graph, marker signature): name} for the graphs with no legend key
    whose caption tells the looks of two series or more, every marker of
    the graph being of one of them and each of them of one marker."""
    said = {g["no"]: got for g in graphs if len(got := list(_SAID.finditer(g["caption"]))) >= _NAMES_MIN}
    if not said:
        return {}
    locate = graph_locator(graphs, page=page)
    looks: dict[int, dict[_Look, Symbol]] = {}
    keyed = {locate(s)[1]["no"] for s, _name in legend.items()}
    for s in symbols:
        if s.shape in _SKIP or s.shape.startswith(("box-", "lv-")):
            continue
        d, g = locate(s)
        if d == 0 and g["no"] in said and g["no"] not in keyed:
            looks.setdefault(g["no"], {}).setdefault(symbol_signature(s), s)
    out: dict[tuple[int, _Look], str] = {}
    for no, marks in looks.items():
        names: dict[_Look, str] = {}
        for m in said[no]:
            colour = m["colour"].replace("grey", "gray")
            fits = [sig for sig, s in marks.items() if s.shape in _SHAPES[m["shape"]] and _plain_colour(s) == colour]
            if len(fits) != 1 or fits[0] in names:
                break
            names[fits[0]] = m["name"]
        else:
            if len(names) == len(marks):
                out.update({(no, sig): name for sig, name in names.items()})
    return out


_SWATCHES_MIN = 3          # 2505.02346v1-006: a list of three swatches or more in a line of text (9)
_SWATCH_EMS = (0.3, 1.2)   # each a square 0.3 to 1.2 of the words' size (0.5)
_SWATCH_NAME_EMS = 1.0     # its name starting within a size right of it (0.27)
_SWATCH_LEVEL_EMS = 0.5    # level with it within half a size
_SWATCH_SAME = 0.01        # a bar of a swatch's colour: each channel within 0.01 (0.0)
_SWATCH_NEAR = 0.35        # a box of a paler shade of it: within 0.35 of it in all (0.21)
_COLUMN_PT = 0.5           # bars of one column: their middles within 0.5 pt (0.0)


def _text_swatches(texts: list[Text], graphs: list[GraphOut], page: Page) -> list[tuple[RGB, str]]:
    """The swatches listed in a line of text outside every plot, each just
    before its name, the names parted by commas: [(colour, name)]."""
    rows: dict[int, list[tuple[Box, RGB, Text]]] = {}
    for r in parts_of(page).rects:
        b, rgb = r["box"], r["fill"]
        if rgb is None or not r["filled"] or abs(r["w"] - r["h"]) > 0.1 * r["w"] or \
                any(inside_rect(g["rect"], mid_x(b), b[1]) for g in graphs):
            continue
        name = min((t for t in texts if t.text.strip() and not t.rotated and
                    _SWATCH_EMS[0] * t.size <= r["w"] <= _SWATCH_EMS[1] * t.size and 0 <= t.bbox[0] - b[2] <= _SWATCH_NAME_EMS * t.size and
                    abs(t.center[1] - 0.5 * (b[1] + b[3])) <= _SWATCH_LEVEL_EMS * t.size), key=lambda t: t.bbox[0], default=None)
        if name is not None:
            rows.setdefault(round(b[1]), []).append((b, rgb, name))
    for row in rows.values():
        row.sort(key=lambda q: q[0][0])
        names = [t.text.strip() for _b, _c, t in row]
        if len(row) >= _SWATCHES_MIN and all(n.endswith((",", ";")) for n in names[:-1]) and \
                len({n.rstrip(",;.") for n in names}) == len({c for _b, c, _t in row}) == len(row):
            return [(c, n.rstrip(",;.")) for (_b, c, _t), n in zip(row, names)]
    return []


def name_by_text_swatches(graphs: list[GraphOut], symbols: list[Symbol], texts: list[Text], legend: Legend, *, page: Page) -> None:
    """Name the bars and boxes of a figure with no other legend by swatches
    set among the words of its caption ("Legend: [] CPython, [] PyPy, ...":
    2505.02346v1-006).  A bar of a swatch's colour gives its name to its
    whole column - lighter and darker shades of it are its parts; a box
    plot takes the swatch nearest its colour, when each box of its plot
    has one of its own (seaborn draws boxes a little greyer)."""
    if legend.labels() or any(s.series_name for s in symbols):
        return
    swatches = _text_swatches(texts, graphs, page)
    if not swatches:
        return

    def off(a: RGB | None, b: RGB) -> float:
        return max(abs(u - v) for u, v in zip(a, b)) if a is not None else 1.0
    for g in graphs:
        mine = [s for s in symbols if inside_rect(g["rect"], s.cx, s.cy, _COLUMN_PT) and s.rgb is not None]
        columns: dict[int, list[Symbol]] = {}
        for s in mine:
            if s.shape == "bar":
                columns.setdefault(round(s.cx / _COLUMN_PT), []).append(s)
        for column in columns.values():
            told = {n for s in column for c, n in swatches if off(s.rgb, c) <= _SWATCH_SAME}
            if len(told) == 1:
                for s in column:
                    s.series_name = min(told)
        boxes = {s.rgb for s in mine if s.shape.startswith("box-")}
        nearest = {rgb: min(swatches, key=lambda q: exact_sum(abs(u - v) for u, v in zip(rgb or (0.0, 0.0, 0.0), q[0]))) for rgb in boxes}
        if len({n for _c, n in nearest.values()}) == len(boxes) and all(off(rgb, c) <= _SWATCH_NEAR for rgb, (c, _n) in nearest.items()):
            for s in mine:
                if s.shape.startswith("box-"):
                    s.series_name = nearest[s.rgb][1]
            # (its outliers, drawn in one grey, stand over their box)
            at = {round(s.cx / _COLUMN_PT): s.series_name for s in mine if s.shape == "box-median"}
            for s in mine:
                if s.shape == "circle" and (k := round(s.cx / _COLUMN_PT)) in at:
                    s.series_name = at[k]
