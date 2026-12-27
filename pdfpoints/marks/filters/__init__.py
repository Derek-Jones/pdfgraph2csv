"""The filters of marks: shapes that have a marker's form but are no data
points, and marks added or joined once the page's graphs are known.  The
symbol rules (stages.symbols.FIND_RULES, GRAPH_RULES) run them by name.

  drawn.py   judged from the drawn shapes alone (no graphs needed):
             dots hidden in lines, covered bits, specks, outline rings,
             halos, outlines drawn before their fills, dotted outlines,
             key backgrounds, marker faces, highlight boxes, arrowheads,
             lone turned shapes
  placed.py  judged by where marks sit: in prose, at axis corners or grid
             crossings, on a note's dashed border or a table's joints,
             crowds foreign to a graph, plot backgrounds, pattern dashes,
             the icons of a diagram, far from every graph, in captions,
             a legend's sample dashes; dash markers added, legend frames
             marked, circles under dots filled, crossed squares joined
"""

from .arrowheads import drop_arrowheads as drop_arrowheads
from .dashes import add_dash_markers as add_dash_markers
from .dashes import drop_box_dashes as drop_box_dashes
from .dashes import drop_pattern_dashes as drop_pattern_dashes
from .dashes import drop_rule_joints as drop_rule_joints
from .dashes import drop_sample_dashes as drop_sample_dashes
from .drawn import drop_canvas_ends as drop_canvas_ends
from .drawn import drop_covered_bits as drop_covered_bits
from .drawn import drop_dotted_outlines as drop_dotted_outlines
from .drawn import drop_hidden_dots as drop_hidden_dots
from .drawn import drop_highlight_boxes as drop_highlight_boxes
from .drawn import drop_key_backgrounds as drop_key_backgrounds
from .drawn import drop_lone_turned as drop_lone_turned
from .drawn import drop_marker_halos as drop_marker_halos
from .drawn import drop_outline_rings as drop_outline_rings
from .drawn import drop_outlines_of_fills as drop_outlines_of_fills
from .drawn import drop_specks as drop_specks
from .faces import drop_marker_faces as drop_marker_faces
from .placed import drop_broken_copies as drop_broken_copies
from .placed import drop_caption_marks as drop_caption_marks
from .placed import drop_corner_ticks as drop_corner_ticks
from .placed import drop_diagram_icons as drop_diagram_icons
from .placed import drop_far_symbols as drop_far_symbols
from .placed import drop_foreign_crowds as drop_foreign_crowds
from .placed import drop_grid_crossings as drop_grid_crossings
from .placed import drop_plot_backgrounds as drop_plot_backgrounds
from .placed import drop_side_ticks as drop_side_ticks
from .placed import drop_symbols_in_prose as drop_symbols_in_prose
from .placed import fill_circles_under_dots as fill_circles_under_dots
from .placed import mark_big_series as mark_big_series
from .placed import mark_legend_frames as mark_legend_frames
from .placed import merge_crossed_squares as merge_crossed_squares
