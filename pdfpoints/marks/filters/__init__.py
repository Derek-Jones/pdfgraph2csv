"""The filters of marks: shapes that have a marker's form but are no data
points, and marks added or joined once the page's graphs are known.  The
symbol rules (pipeline.FIND_RULES, GRAPH_RULES) run them by name.

  drawn.py   judged from the drawn shapes alone (no graphs needed):
             dots hidden in lines, covered bits, specks, outline rings,
             marker faces, highlight boxes, arrowheads, lone turned shapes
  placed.py  judged by where marks sit: in prose, at axis corners, on a
             note's dashed border or a table's joints, crowds foreign to a
             graph, plot backgrounds, pattern dashes, the icons of a
             diagram; dash markers added,
             legend frames marked, circles under dots filled, crossed
             squares joined
"""

from .drawn import (
    drop_arrowheads as drop_arrowheads,
    drop_covered_bits as drop_covered_bits,
    drop_hidden_dots as drop_hidden_dots,
    drop_highlight_boxes as drop_highlight_boxes,
    drop_lone_turned as drop_lone_turned,
    drop_marker_faces as drop_marker_faces,
    drop_outline_rings as drop_outline_rings,
    drop_specks as drop_specks)
from .placed import (
    add_dash_markers as add_dash_markers,
    drop_box_dashes as drop_box_dashes,
    drop_corner_ticks as drop_corner_ticks,
    drop_diagram_icons as drop_diagram_icons,
    drop_foreign_crowds as drop_foreign_crowds,
    drop_pattern_dashes as drop_pattern_dashes,
    drop_plot_backgrounds as drop_plot_backgrounds,
    drop_rule_joints as drop_rule_joints,
    drop_symbols_in_prose as drop_symbols_in_prose,
    fill_circles_under_dots as fill_circles_under_dots,
    forget_dashes as forget_dashes,
    mark_legend_frames as mark_legend_frames,
    merge_crossed_squares as merge_crossed_squares)
