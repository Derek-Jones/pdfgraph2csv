"""Finding axes.

Tick marks are groups of short parallel segments of identical length
(or, on plots without ticks, grid lines) touching an axis line.  Each
group is labelled and fitted (see labels.py and scales.py) to give an axis:
a dict with its orientation, extent, position and value mapping.
"""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING, Callable

from ..geometry import merge_collinear
from ..model import Axis, Path, Text, check_step, text_of
from ..parse import month_index
from ..parts import parts_of
from ..rules import Step, note_made_by, run_steps
from ..text.items import outline_specks
from .bar_feet import detect_bar_feet_axes
from .bare_bars import detect_bare_bar_axes
from .brackets import detect_bracket_axes
from .checks import (
    drop_duplicate_axes as drop_duplicate_axes,
)
from .checks import drop_scattered_tick_axes as drop_scattered_tick_axes
from .checks import finish_axes
from .checks import (
    merge_tickless_labels as merge_tickless_labels,
)
from .inside_names import detect_inside_name_axes
from .labelled import detect_tickless_axes
from .legend_categories import detect_legend_category_axes
from .logs import detect_log_axes, join_split_axes
from .panels import detect_panel_axes
from .segments import background_grid
from .segments import page_segments as page_segments
from .ticks import detect_tick_axes

if TYPE_CHECKING:
    from ..page import Page


class AxisSearch:
    """What the ways of finding axes share on one page: the strokes and
    lines (open ones: tick candidates; all: axis lines; dark: panel
    borders), the numbers among the texts, and the axes found so far
    (`axes`, which each way adds to, or reworks)."""

    def __init__(self, paths: list[Path], texts: list[Text], debug: bool, page: Page) -> None:
        self.paths, self.texts, self.debug, self.page = paths, texts, debug, page
        open_, all_, dark_ = page_segments(paths, page=page)
        # (copies: background_grid adds the edges of background blocks)
        self.hs_open, self.vs_open = list(open_["h"]), list(open_["v"])
        self.hs_all, self.vs_all = list(all_["h"]), list(all_["v"])
        background_grid(paths, self.hs_all, self.vs_all, self.hs_open, self.vs_open, page=page)
        self.hs_lines = merge_collinear(self.hs_all)
        self.vs_lines = merge_collinear(self.vs_all)
        self.hs_dark, self.vs_dark = merge_collinear(dark_["h"]), merge_collinear(dark_["v"])
        page.axis_facts.dark_lines = (self.hs_dark, self.vs_dark)
        page.axis_facts.all_lines = (self.hs_lines, self.vs_lines)
        page.axis_facts.bare_axes = []
        # (a subscript is no tick number: the "2" of "N2")
        # (nor is a number inside a heat map: its cell's value - 2604.07769v1-
        # 006's correlations 0.26 ... 1 read as the tick numbers of the
        # rows and columns of the map, whose names are CP20B ... CP100B)
        maps = parts_of(page).tile_boxes
        # (nor a speck of an outline read as a digit: text.items.outline_specks)
        specks = outline_specks(texts)
        self.numeric = [t for t in texts if t["value"] is not None and id(t) not in page.text_facts.subscripts
                        and id(t) not in specks
                        and not (maps and "center" in t and any(
                            b[0] < t["center"][0] < b[2] and b[1] < t["center"][1] < b[3] for b in maps))]
        for t in texts:
            mi = month_index(text_of(t)) if t["value"] is None else None
            if mi is not None:
                self.numeric.append({**t, "value": float(mi), "month": mi})
        self.axes = []


# the ways of finding axes, in order (each sees what those before found)
DETECTORS: list[Step[Callable[[AxisSearch], None]]] = [
    Step("ticks", detect_tick_axes, detect_tick_axes.__doc__),
    Step("inside_names", detect_inside_name_axes, detect_inside_name_axes.__doc__),
    Step("panels", detect_panel_axes, detect_panel_axes.__doc__),
    Step("brackets", detect_bracket_axes, detect_bracket_axes.__doc__),
    Step("tickless", detect_tickless_axes, detect_tickless_axes.__doc__),
    Step("legend_categories", detect_legend_category_axes, detect_legend_category_axes.__doc__),
    Step("bar_feet", detect_bar_feet_axes, detect_bar_feet_axes.__doc__),
    Step("bare_bars", detect_bare_bar_axes, detect_bare_bar_axes.__doc__),
    Step("logs", detect_log_axes, detect_log_axes.__doc__),
    Step("joined", join_split_axes, join_split_axes.__doc__),
]


def find_axes(paths: list[Path], texts: list[Text], debug: bool = False, *, page: Page) -> list[Axis]:
    """Return a list of axis dicts (orientation 'x' or 'y'): the ways of
    finding axes (DETECTORS) run in order on one search (AxisSearch), then
    the axes are checked (finish_axes).  `--debug` reports the number of
    axes after each way."""
    s = AxisSearch(paths, texts, debug, page)

    # (the axes before held while the detector runs: an axis it drops
    # freed its id for the next one made, which then passed for an old
    # one and went unnamed - provenance changing with memory layout)
    def held(_d: Step[Callable[[AxisSearch], None]]) -> list[Axis]:
        return list(s.axes)

    def noted(d: Step[Callable[[AxisSearch], None]], before: list[Axis], _r: None) -> bool:
        note_made_by(s.axes, {id(a) for a in before}, d.name)
        if debug:
            print(f"[debug] page {page.number} axes {d.name}: {len(before)} -> {len(s.axes)}", file=sys.stderr)
        return False
    run_steps(DETECTORS, lambda d: d.run(s), where="axis detector", before=held, after=noted,
              check=lambda where, _held: check_step(where, axes=s.axes))
    before = list(s.axes)
    out = finish_axes(s)
    note_made_by(out, {id(a) for a in before}, "checks")
    del before
    return out
