# filters — marks that are no data points

Many shapes on a page look like markers but are not data points. Examples:
the rings drawn round a highlighted point, a marker's face drawn under its
outline, dots hidden inside a line, joints of a table's rules, the dashes
of a note's border, and letters of outlined text. Each filter is a
function that takes the list of symbols (plus whatever context it needs)
and returns the list with some dropped, joined, marked or added.

The filters do not run by themselves. `pipeline.py` lists them by name as
rules (`rules.Rule`), in two chains run by `rules.run_rules`:

- **`FIND_RULES`** run while the marker symbols are found, before the page's graphs are known. They may use only the drawing.
- **`GRAPH_RULES`** run once the graphs are known. They may use where a mark sits relative to plots, axes, text and tables.

```mermaid
flowchart LR
    S[shapes classified<br/>symbols.find_symbols] --> F[FIND_RULES<br/>mostly drawn.py,<br/>plus marks/fragments.py, marks/image_marks.py]
    F --> G[graphs built]
    G --> R[GRAPH_RULES<br/>placed.py]
    R --> M[symbols of the graphs]
```

With `--debug` (or `PDFPOINTS_RULE_STATS=1`), each rule reports how many
symbols it dropped, added and changed. `PDFPOINTS_TRACE=x,y[,r]` names
every rule that touched a symbol near that point.

## The files

| File | What it does |
|---|---|
| `__init__.py` | The interface: the filter functions of these modules, which the rule lists in `stages/symbols.py` refer to. |
| `drawn.py` | Filters that judge from the drawn shapes alone, with no graphs needed: `drop_hidden_dots` (dots hidden in a line of their own colour), `drop_covered_bits` (bits covered by a later marker), `drop_specks` (one-off specks), `drop_outline_rings`, `drop_marker_halos` and `drop_highlight_boxes` (rings, halos and boxes drawn round a point), `drop_outlines_of_fills` (outlines all drawn before their fills), `drop_dotted_outlines`, `drop_key_backgrounds` and `drop_lone_turned` (lone turned shapes). |
| `placed.py` | Filters that judge by where marks sit, and marks added or joined once the graphs are known: `drop_plot_backgrounds`, `drop_corner_ticks` (ticks at axis corners), `drop_side_ticks` (ticks filled as slivers), `drop_grid_crossings`, `drop_symbols_in_prose`, `drop_broken_copies` (points of a broken axis drawn in both its plots), `drop_foreign_crowds` (crowds foreign to a graph), `mark_big_series` (big markers alike, all a plot has), `mark_legend_frames`, `fill_circles_under_dots`, `merge_crossed_squares`, `drop_diagram_icons` (shapes in the small boxes of a diagram's icons), `drop_far_symbols` and `drop_caption_marks`. |
| `dashes.py` | Dashes and dots of lines taken for markers, and markers that are dashes: `drop_box_dashes` (a note's dashed border), `drop_rule_joints` (a table's joints), `drop_sample_dashes`, `drop_pattern_dashes` and `pattern_dash_paths`, `add_dash_markers` (short dashes used as markers). |
| `faces.py` | `drop_marker_faces`: the pale faces of markers drawn in layers. |
| `arrowheads.py` | `drop_arrowheads`: triangles that are the heads of arrows. |

## The rule chains

| Chain | Rules, in order |
|---|---|
| `FIND_RULES` | find_symbols, copy_markers, drop_lone_turned, rebuild_fragmented_circles, drop_rebuilt_outside, drop_painted_over, drop_covered, drop_highlight_boxes, drop_marker_faces, drop_marker_halos, drop_outline_rings, drop_outlines_of_fills, drop_dotted_outlines, drop_hidden_dots, drop_covered_bits, drop_specks, drop_arrowheads, add_image_symbols |
| `GRAPH_RULES` | drop_plot_backgrounds, drop_broken_copies, drop_key_backgrounds, drop_unread_name_letters, drop_lone_letters, drop_corner_ticks, drop_grid_crossings, drop_symbols_in_prose, drop_box_dashes, drop_rule_joints, drop_pattern_dashes, drop_hatch_dots, add_dash_markers, drop_side_ticks, mark_big_series, add_stroke_markers, mark_line_rectangles, add_text_markers, drop_foreign_crowds, mark_legend_frames, fill_circles_under_dots, merge_crossed_squares, drop_diagram_icons, drop_far_symbols, drop_caption_marks, drop_sample_dashes |

A few rules are defined elsewhere:

- `find_symbols` in `marks/symbols.py`;
- `copy_markers` (`expand_symbols`) in `normalise/copies.py`;
- `rebuild_fragmented_circles` in `marks/fragments.py`;
- `add_image_symbols` (`image_symbols`) in `marks/image_marks.py`;
- `add_stroke_markers` and `mark_line_rectangles` in `marks/stroke_markers.py`;
- `add_text_markers` in `marks/text_markers.py`;
- `drop_rebuilt_outside`, `drop_painted_over`, `drop_covered`, `drop_unread_name_letters`, `drop_lone_letters` and `drop_hatch_dots` in `stages/symbols.py`.

## Adding a filter

Write a function that takes the symbols and the rule context and returns
the new list. Each chain has its own context: `rules.FindContext` (page,
drawing, paths, text parts, document) for `FIND_RULES`, if it needs only
the drawing; `rules.GraphContext` (page, drawing, paths, graphs, texts,
boxes) for `GRAPH_RULES`, if it needs the graphs. mypy refuses a rule that
reads what its chain does not have. Give it a docstring naming the PDF
that needed it, export it from `__init__.py`, and add a `Rule` for it at
its place in its list.
