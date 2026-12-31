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
from ..model import Axis, Box, Line, Path, Text, check_step, has_centre
from ..parse import month_index
from ..parts import map_boxes
from ..rules import Step, note_made_by, run_steps
from ..text.boxed_legends import boxed_number_legends, row_number_legends
from ..text.items import outline_specks
from .bar_feet import detect_bar_feet_axes, detect_hung_name_axes
from .bare_bars import (
    detect_bare_bar_axes,
    detect_bare_box_axes,
    detect_bare_column_axes,
)
from .bare_labels import detect_bare_label_axes, detect_ground_label_axes
from .brackets import detect_bracket_axes
from .checks import (
    drop_duplicate_axes as drop_duplicate_axes,
)
from .checks import drop_scattered_tick_axes as drop_scattered_tick_axes
from .checks import (
    finish_axes,
)
from .checks import (
    merge_corner_labels as merge_corner_labels,
)
from .checks import (
    merge_tickless_labels as merge_tickless_labels,
)
from .dot_ticks import detect_dot_tick_axes
from .end_dates import detect_end_dates
from .frame_panels import detect_frame_panel_axes, keep_frame_panel_axes
from .framed_grid import detect_framed_grid_axes
from .free_space import detect_free_space_axes, detect_low_strip_rows
from .inside_names import detect_inside_name_axes
from .interval_names import detect_interval_name_axes
from .label_rest import rest_of_labels
from .labelled import (
    detect_label_column_axes,
    detect_label_row_axes,
    detect_tickless_axes,
)
from .legend_categories import detect_legend_category_axes
from .line_ends import detect_line_end_axes
from .logs import asked_logs, detect_log_axes, join_split_axes
from .lone_names import detect_lone_name_axes
from .name_rows import detect_name_row_axes
from .nested_names import nest_category_axes
from .noted import described_logs, detect_noted_axes
from .numbers_as_names import detect_numbers_as_names, detect_tile_column_names
from .over_lines import detect_over_line_axes
from .paired_rows import detect_paired_row_axes
from .panels import detect_panel_axes
from .second_scales import detect_second_scales
from .segments import background_grid, number_maps
from .segments import page_segments as page_segments
from .ticks import detect_tick_axes
from .unnamed import name_unnamed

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
        # (a heat map drawn as a picture: its box is its frame)
        page.axis_facts.number_maps = number_maps(texts, page=page)
        for x0, y0, x1, y1 in page.axis_facts.number_maps:
            self.hs_all += [Line(x0, x1, y0), Line(x0, x1, y1)]
            self.vs_all += [Line(y0, y1, x0), Line(y0, y1, x1)]
        background_grid(paths, self.hs_all, self.vs_all, self.hs_open, self.vs_open, page=page)
        self.hs_lines = merge_collinear(self.hs_all)
        self.vs_lines = merge_collinear(self.vs_all)
        self.hs_dark, self.vs_dark = merge_collinear(dark_["h"]), merge_collinear(dark_["v"])
        page.axis_facts.dark_lines = (self.hs_dark, self.vs_dark)
        page.axis_facts.all_lines = (self.hs_lines, self.vs_lines)
        page.axis_facts.bare_axes = []
        # (the boxes of grids of frame panels given axes: frame_panels)
        self.frame_grids: list[Box] = []
        # (a subscript is no tick number: the "2" of "N2")
        # (nor is a number inside a heat map: its cell's value - 2604.07769v1-
        # 006's correlations 0.26 ... 1 read as the tick numbers of the
        # rows and columns of the map, whose names are CP20B ... CP100B)
        maps = map_boxes(page)
        # (nor a speck of an outline read as a digit: text.items.outline_specks)
        specks = outline_specks(texts)
        # (nor the name of a boxed legend's entry)
        keyed = {id(t) for entries in boxed_number_legends(texts, paths, page=page) for t, _ in entries}
        keyed |= {id(t) for row in row_number_legends(texts, paths, page=page) for t, _ in row}
        self.numeric = [t for t in texts if t.value is not None and id(t) not in page.text_facts.subscripts
                        and id(t) not in specks and id(t) not in keyed
                        and not (maps and has_centre(t) and any(
                            b[0] < t.center[0] < b[2] and b[1] < t.center[1] < b[3] for b in maps))]
        for t in texts:
            mi = month_index(t.text) if t.value is None else None
            if mi is not None:
                self.numeric.append(t.replace(value=float(mi), month=mi))
        self.axes: list[Axis] = []


# the ways of finding axes, in order (each sees what those before found)
DETECTORS: list[Step[Callable[[AxisSearch], None]]] = [
    Step("frame_panels", detect_frame_panel_axes, detect_frame_panel_axes.__doc__),
    Step("framed_grid", detect_framed_grid_axes, detect_framed_grid_axes.__doc__),
    Step("ticks", detect_tick_axes, detect_tick_axes.__doc__),
    Step("rest_of_labels", rest_of_labels, rest_of_labels.__doc__),
    Step("numbers_as_names", detect_numbers_as_names, detect_numbers_as_names.__doc__),
    Step("nested_names", nest_category_axes, nest_category_axes.__doc__),
    Step("tile_columns", detect_tile_column_names, detect_tile_column_names.__doc__),
    Step("over_lines", detect_over_line_axes, detect_over_line_axes.__doc__),
    Step("inside_names", detect_inside_name_axes, detect_inside_name_axes.__doc__),
    Step("panels", detect_panel_axes, detect_panel_axes.__doc__),
    Step("brackets", detect_bracket_axes, detect_bracket_axes.__doc__),
    Step("noted", detect_noted_axes, detect_noted_axes.__doc__),
    Step("interval_names", detect_interval_name_axes, detect_interval_name_axes.__doc__),
    Step("tickless", detect_tickless_axes, detect_tickless_axes.__doc__),
    Step("end_dates", detect_end_dates, detect_end_dates.__doc__),
    Step("label_columns", detect_label_column_axes, detect_label_column_axes.__doc__),
    Step("legend_categories", detect_legend_category_axes, detect_legend_category_axes.__doc__),
    Step("bar_feet", detect_bar_feet_axes, detect_bar_feet_axes.__doc__),
    Step("hung_names", detect_hung_name_axes, detect_hung_name_axes.__doc__),
    Step("label_rows", detect_label_row_axes, detect_label_row_axes.__doc__),
    Step("bare_bars", detect_bare_bar_axes, detect_bare_bar_axes.__doc__),
    Step("bare_columns", detect_bare_column_axes, detect_bare_column_axes.__doc__),
    Step("dot_ticks", detect_dot_tick_axes, detect_dot_tick_axes.__doc__),
    Step("name_rows", detect_name_row_axes, detect_name_row_axes.__doc__),
    Step("line_ends", detect_line_end_axes, detect_line_end_axes.__doc__),
    Step("lone_names", detect_lone_name_axes, detect_lone_name_axes.__doc__),
    Step("free_space", detect_free_space_axes, detect_free_space_axes.__doc__),
    Step("low_strip_rows", detect_low_strip_rows, detect_low_strip_rows.__doc__),
    Step("paired_rows", detect_paired_row_axes, detect_paired_row_axes.__doc__),
    Step("bare_labels", detect_bare_label_axes, detect_bare_label_axes.__doc__),
    Step("ground_labels", detect_ground_label_axes, detect_ground_label_axes.__doc__),
    Step("bare_boxes", detect_bare_box_axes, detect_bare_box_axes.__doc__),
    Step("second_scales", detect_second_scales, detect_second_scales.__doc__),
    Step("logs", detect_log_axes, detect_log_axes.__doc__),
    Step("joined", join_split_axes, join_split_axes.__doc__),
    Step("described_logs", described_logs, described_logs.__doc__),
    Step("asked_logs", asked_logs, asked_logs.__doc__),
    Step("frame_panels_own", keep_frame_panel_axes, keep_frame_panel_axes.__doc__),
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
    out = name_unnamed(finish_axes(s), page.axis_facts.bare_axes)
    note_made_by(out, {id(a) for a in before}, "checks")
    del before
    return out
