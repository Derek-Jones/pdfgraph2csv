# How pdfgraph2csv works

`pdfgraph2csv.py` is a thin command-line wrapper; the work is done by the
`pdfpoints` package next to it.  It uses four packages:

* **pikepdf** opens the file (`read/document.py`): qpdf repairs damaged files,
  decrypts and decodes streams; streams that cannot be decoded are emptied
  with a warning; the cleaned file is handed, in memory, to pdfminer.six.
* Content streams are tokenized by `read/tokenizer.py`, one operator at a time
  (much faster than pdfminer.six's parser, and unlike qpdf's
  `parse_content_stream` it does not hold a whole stream as objects in
  memory: a 92 MB stream of 2.3 million operators needed 2.5 GB that way).
  Path coordinates come out as floats and are appended to the current path
  directly.  Content with inline images goes to qpdf's tokenizer, and
  pdfminer.six's parser is the last fallback.
* **pdfminer.six** interprets the pages (`read/interpreter.py`): its
  `PDFPageInterpreter` keeps the matrix,
  q/Q stack, text state, fonts and resources.  `ContentInterpreter`
  overrides the painting, clipping, colour, ExtGState, text-showing and
  XObject operators to record what plot extraction needs (pdfminer ignores
  clipping and opacity, and starts Form XObjects with a fresh graphics
  state).
* **fontTools** maps glyph names in /Differences to Unicode (Adobe Glyph
  List) in `read/fonts.py`.
* **python-dateutil** reads month names and date labels in `text/items.py`.

## Pipeline (one page at a time)

`pipeline.extract_page()` runs these steps, each in its own function:

| Step | Function (module) | Result |
|---|---|---|
| 0. Open the file | `Document` (document) | decrypted, repaired file parsed by pdfminer |
| 1. Draw the page | `Interpreter.run_page` (interpreter) | painted paths, text items, Dingbats markers, image boxes — all in page coordinates and drawing order |
| 2. Read the text | `read_page_text` (stages.text) → `drop_hidden_glyphs` (occlusion), `outlined_text` (outlined_text), `merge_texts`, `attach_vector_minus` (text) | labels and words, including text drawn as outlines; text painted over by white boxes removed |
| 3. Find the graphs | `find_page_graphs` (stages.graphs) → `find_axes` (with `_one_label_log_axes`), `drop_scattered_tick_axes` (axes), `resolve_shared_labels`, `apply_axis_multipliers` (labels), `build_graphs`, `add_panel_graphs` (graphs), `drop_tables` (nongraphs) | axes with value mappings, paired into plot boxes; tables and text pages rejected |
| 3a. Charts without axes | `find_radial`, `drop_covered_graphs`, later `take_symbols`, `radial_rows` (graphs.radial) | polar plots, radar charts and ternary plots (rings, spokes or a triangle, and their labels); their markers taken from the page's symbols; their rows (angle and radius, category and value, or three components), merged with the other graphs' in reading order |
| 4. Find the markers | `find_page_symbols` (stages.symbols) → `find_symbols`, `drop_*` (symbols), `rebuild_fragmented_circles`, `rebuild_strip_discs` (fragments), `image_symbols` (image_marks); then `drop_corner_ticks`, `drop_symbols_in_prose`, `drop_box_dashes`, `drop_rule_joints`, `drop_plot_backgrounds` (strays); box plots (`find_boxes`, charts), then bars, stems (`find_stems`) or line vertices for graphs without markers | visible marker symbols, less shapes that only look like markers |
| 5. Describe graphs | `describe_graphs` (stages.titles) → `graph_rotation` (graphs), `find_title`, `find_figure_caption` (titles) | number, title, figure number and caption, 90° turns |
| 6. Bars and lines | `add_bars_and_lines` (charts.assemble) → `find_bars`, `find_line_series` (charts) | data points of charts without markers |
| 7. Legends | `find_page_legend`, `SeriesNamer` (legend) | series name of every point |
| 7b. Data labels | `add_data_labels` (datalabels) | the text printed beside points (`label` column) |
| 7a. Error bars (`--errbars`) | `find_error_bars` (errbars) | each marker's bar ends, and the capped vertical bars of line vertices, page coordinates |
| 8. Rows | `make_rows` (rows) → `map_value` (scales), `error_bar_values`, `value_digits` (rows), `twin_view` (twin) | the CSV rows, graph by graph in increasing x (`x_order`, kept beside the rows) |
| 9. Meta records | `graph_meta` (meta) → `tick_range` (meta) | one record per graph for the -meta file |

## Modules and their dependencies

Lower layers never import higher ones (there are no import cycles):

The package is divided by stage, one subpackage each (`pdfpoints/read`,
`text`, `axes`, `graphs`, `marks`, `charts`, `naming`, `output`); what
every stage shares stays at the top:

```
read/       document  tokenizer  fonts  →  interpreter  tools  styles  memory   (pikepdf, pdfminer.six, fontTools)
text/       occlusion  items  →  outlined_text  normalise  labels  titles  grouplabels   (python-dateutil in items)
axes/       scales  →  text/labels  →  axes
graphs/     text/titles  →  graphs  →  nongraphs  twin_axes
marks/      symbols  fragments  image_marks  →  filters/
charts/     bars  lines  areas  boxes  ...  colourbar  errbars
naming/     legend  endnames  barlist  datalabels
output/     rows  meta
top         pipeline  →  cli  →  pdfgraph2csv.py
shared      geometry  spatial  colours  context  model  page  parts  rules  scales  thresholds
dev tools   margins  margins_report (PDFPOINTS_MARGINS, tests/margins.sh)
            roles  roles_report (PDFPOINTS_ROLES, tests/roles.sh)
            scaled (PDFPOINTS_SCALED)
```

`margins` is a developer tool, loaded only with PDFPOINTS_MARGINS set: it
rewrites the package's modules as they load so that every comparison
with a threshold reports how far the threshold could move before it comes
out the other way (the comparison worked out again with the threshold
changed by 0.1%; comparisons inside it are not recorded then) and where
the values it is compared with lie (a histogram of the flip factors, which
for "d <= _TOL" are d / _TOL), per page, with each page's coordinate
resolution, drawing scale, line width, text, marker and tick sizes.  A
threshold passed to a function of the package (alone or times other
values, or as a parameter's default) is followed into it: the value
passed is a float or int subclass carrying the threshold's name, only
while recording.  Counts move in whole steps.  Nothing of this is loaded
in a normal run.  tests/margins.sh runs it over PDFs and summarises
(`margins_report`): per threshold the range no page's decisions flip
within, its scaling with the page properties, thresholds used in one
function or compared with one value, and - for copies of one PDF drawn
by different routes or at different sizes (same name, different
directories; the scales suite of make-test-pdfs.sh) - the exponent with
which each threshold's measured values follow res, scale, line width,
text, marker, tick and plot size, each copy against its "base" copy,
with sizes as recorded or as drawn (DIR/sizes.tsv, from the PDFs'
.meta files); with --verify it searches, per PDF, the factors at which the
output itself changes, for the thresholds nearest to flipping.

`scaled` is a developer tool, loaded only with PDFPOINTS_SCALED (or
PDFPOINTS_SCALED_LOG) set: it sets named thresholds again on every page
from an expression of other thresholds and the page's sizes (line width,
font size, resolution and scale once the page is drawn; tick length and
plot size after the graph stage; marker size and the smallest filled
circle before the hidden-dot rule), and keeps orderings between
thresholds, so that a scaled or derived form can be tried without
editing code (margins_report --verify-form, --verify --scaled).

`roles` is the start of a shared record of what each drawn item is (a
grid line, a tick label, a legend key, a data point ...), so that later
steps can leave alone what earlier ones have firmly claimed.  For now it
is recorded only, with PDFPOINTS_ROLES set, and no step reads it: the
output is unchanged, and the record shows where steps disagree.  Each
item (drawing step) has three bytes - role, level and the step that set
it - in bytearrays per page; a path whose subpaths differ gets bytes per
subpath.  Levels are named and ordinal (guess, likely, firm, certain), not
probabilities.  A higher level replaces a claim; at the same level the
first claim stays; a claim of another role is logged as a conflict either
way ("excluded" says what an item is not, and conflicts with nothing).
Steps claim in bulk at their decisions: the text stage (outline pieces
read as text), the axes (axis lines, ticks, grid lines and frame sides
matched to the axes' geometry; tick labels), titles and captions, the
rules (symbols added are data guesses, dropped ones excluded), the chart
and naming steps (likewise, by step), line series (their strokes),
legends (keys; labels matched to the names), colour bars, axis titles,
and the rows (points written: data, firm).  A symbol's item is the
subpath under its point (a line vertex: the piece under it).

Small helpers that several steps need live in `geometry`: a subpath's
corners (`vertices`), its points with the Bezier control points
(`control_points`, `subpath_bbox`), rectangle tests (`rect_of` strict,
`box_of` within half a point, `encloses`, `inside_rect`, `overlap_area`,
`rect_area`) and `median` (used for typical sizes and spacings throughout:
one stray glyph or missing tick must not move them).  `nongraphs` holds
the tests that reject a candidate graph (a table, a text page) and
`strays` the filters for shapes that look like markers but, once the
graphs are known, are not data points.

## The records passed between steps

Subpaths and paths are classes of slots in `model.py`, read as
attributes (`p.fill`, `sp.segs`): every field is always set, they are made
by the hundred thousand and seldom copied, and a dict per record took
twice the memory.  Texts, unread words (`Blob`), symbols, axes and graphs
are dicts declared as TypedDicts.  (Symbols were tried as objects of
slots with an instance dict for their rarer fields: on pages of hundreds
of thousands of bars, which are copied and given keys over and over, a
copy took 3.6 us against 0.06 us for a dict, a missing field cost an
exception where a dict's get costs nothing, and discrate-023 took 30%
longer.)  mypy checks every field and key read and written, and
`PDFPOINTS_CHECK_MODEL=1` checks the records at run time.  Coordinates are PDF page points (1/72 inch, y upwards).

Where one value may be of two kinds, the kinds are kept apart rather than
in one variable: an axis map is one of four types told apart by `kind`
(below); a point's value on an axis is read as a number or as a category
(`scales.axis_reading`), joined only when written (`x_coord`); a colour is
`RGB`, an axis-parallel line `Line(lo, hi, pos)`, never a bare triple.
The NamedTuples (`Line`, `Drawn`, `symbols._Stroke`) carry their
annotations as types, not strings (`model.resolve_named_tuple`): typeguard
read "Box | None" in the module of the function it checked, where Box was
not imported, and warned that it could not resolve it.

**Path** (`Interpreter.paths`, a `model.Path`)
: `subpaths` — list of `Subpath(start, segs, closed)` where `segs` (a `Segs`)
  reads as `("l", p)` and `("c", p1, p2, p3)` tuples but keeps a byte per
  segment and its coordinates in one array of floats (a tenth of the
  memory: 460-201's 1 060 000 segments took 325 MB as tuples); `ends()`,
  `points()`, `box_from()` and `has_curves()` read it without making the
  tuples, and it cannot be changed once drawn. A subpath flattened
  (`geometry.flatten_subpath`) is a `Poly`, its points kept the same way
  in one array of floats (a flattened circle 460 bytes, not 2 800 as
  tuples: 460-201's peak fell from 1.15 GB to 0.76 GB); `polygon_area`,
  `point_in_polys` and `bbox_of` read its array directly; `fill`, `stroke` (bool);
  `fill_rgb`, `stroke_rgb`; `style`; `idx` (drawing step); `draw`, a
  `Drawn` tuple (`res`, `scale`, `tool`, `form_box`, `form_key`) shared by
  every path drawn in the same state; `opaque` (False: fill opacity under
  0.99), `clip` (clipping box) and `dash` (None when solid). A path is
  an object of 14 slots, 136 bytes; as a dict of ten keys it took 272.

**Text item** (`Interpreter.texts`, then `merge_texts`)
: `text` (always a string); `p0`, `p1` (baseline start/end); `up`
  (vector to the top of the glyphs); `size`; `idx`; `glyphs` —
  `(char, start, end)` per glyph.  After `merge_texts`: `bbox`, `center`,
  `angle`, `rotated`, `value` (number or None).  Outlined words add
  `outlined: True`.

**Blob** (`outlined_text.blobs`; `axes.build` for the marks under a tick)
: a word drawn as outlines that could not be read: `p0`, `p1` (its
  box's foot), `size`, `idx`, `bbox`, `center`, `rotated`, `angle`,
  `value` (None) and the `centres` of its glyphs - no `text`.  It was a
  text item of text None, and eleven places that called `.strip()` on a
  text missed the case; a separate record makes mypy find every one.
  Where any label will do (category axes number unread names "#1",
  "#2"...; legends name series by them) the type is `Label`, a Text or a
  Blob, read with `model.text_of` ("" for a Blob), `centres_of` and
  `label_rgb`.

**Symbol** (`find_symbols`, `find_bars`, line vertices)
: `shape` (circle, square, triangle, diamond, polygon, plus, cross,
  asterisk, rectangle, bar, line, …); `cx`, `cy` (centre); `size`;
  `filled`; `rgb`; `idx`; `clip` (the clipping box it was drawn with, which
  decides its graph; markers outside the axis ranges are still reported).

**Row** (`output.rows.make_rows`)
: an output row: slots for the columns every row has, x and y each as a
  number (`x_num`) or a category's name (`x_cat`) - `row["x_coord"]`
  reads whichever is set, as the CSV writer does - and a small dict for
  the optional columns that are not empty.

**Axis** (`find_axes`)
: `orient` ("x"/"y"); `lo`, `hi` (extent along the axis); `pos` (position
  of the axis line); `has_line`; `ticks` (tick, value) pairs; `labels`
  ((tick, value), text item); `map` (see below); `tick_len`; `inside`
  (side on which the plot box lies).

**Mapping** (`axis["map"]`, an `AxisMap`, used by `scales.map_value`)
: one of `LinearMap` (value = a·c + b), `LogMap` (log10 value = a·c + b),
  `PiecewiseMap` (two linear pieces either side of `cut`: `a, b` and
  `a2, b2`) or `NominalMap` (`ticks`: (position, label) — nearest label
  wins), told apart by `kind`: mypy lets `ticks` or `cut` be read only
  once `kind` has been tested.  `n` labels were fitted with largest
  relative error `resid`.

**Other records** (`model.py`): `TickGroup` (a group of ticks an axis is
made from), `LinePiece` / `LineSeries` (data lines without markers),
`ColourStrip` / `ColourBar`, `RectPart` (the parts catalogue's
rectangles), `BareAxis`, `TwinInfo` (a graph with a scale on each side),
`FacetInfo` (a cell of a facet grid).

**The parts catalogue** (`parts.Parts`, `parts_of(page)`) is built once
per page: the normalisation stage hands on a new list of paths, and when
it holds the same paths (they are never changed in place) the catalogue
made for them is kept; when only some changed, each path's own parts
(its rectangles, its ring) are taken over and only the page-wide
analysis (heat map tiles, fill patterns) is run again.

Shared axes: `build_graphs` lets a graph use the labelled axis of another
graph in its column (row) only when `borrows_axis` finds the graph's own
axis line with ticks at the same places (`PAGE.bare_axes`, recorded by
`axes_from_group` for tick rows that got no labels), or, without ticks, a
dark axis line spanning the labelled axis (`PAGE.dark_lines`).
Axes left without a corner are paired when their lines cross inside both
(axes through the origin, Excel's log axes crossing at 1).

**Static typing** (`mypy.ini`): besides the records, the caches are
typed - `PageIndex.get(name, source, build)` returns what `build`
returns, `PageIndex.last(name, kind)` checks the class it hands back,
`geometry.memoized` returns what its function does, and module-level
caches declare their key and value types - so no value turns Any by
passing through one (`warn_return_any`).  Values from pdfminer and
fontTools are checked (`isinstance`) or annotated where they come in.
A variable holds one kind of value: a distance and a drawing record, or
a program and a "not yet read" flag, are two variables, not one of a
union type.  Packages export the names others use explicitly ("import x
as x", `no_implicit_reexport`).

**Graph** (`build_graphs`)
: `x`, `y` (axes); `rect` (plot box); later `no`, `title`, `figure`, `caption`, `rot`, `bg`
  (drawing step of its background box, for insets).

## Page state

One `page.Page` is made for each page and passed, as the keyword
argument `page`, to every step that reads or adds a fact about the page as
a whole.  The facts each stage finds are kept together in a typed,
slotted object of their own: `page.text_facts` (reading the text: wiggle
marks, boxes that hide text, minus dashes, unread words' outline parts,
category-label candidates), `page.axis_facts` (axis lines without labels,
merged dark and any-shade lines), `page.graph_facts` (graph boxes, the
axes, typical label size, chart frames) and `page.symbol_facts` (arrows
from labels to points).  `page.index` holds the spatial indexes and other
per-page caches (graph lookups, pattern dashes), built on first use and
dropped with the page.
`context.SETTINGS` holds command-line settings that change how markers and
numbers are read (`decimal_comma`: whether text.items.parse_number takes a
comma for the decimal point or a thousands separator).

## Tolerances

Most decisions compare distances with the font size of nearby text or the
size of the marker or tick concerned (e.g. a legend label must start
within 3 font sizes of its key), so they work at any scale.  Absolute values in points
are used only for things that are fixed in practice, such as the 0.5 pt
slack allowed around a clipping box.

## Error bars (--errbars)

`errbars.find_error_bars` collects straight stroke segments (and strokes
converted to thin filled rectangles) that are nearly vertical or horizontal
(within 0.3 pt or a tenth of their length: Excel's halves lean slightly),
indexed by position in 0.5 pt buckets.  For each marker it gathers the
pieces on its centre line (within max(0.15 × size, 0.3 pt)), chains pieces
that continue each other end to end (Excel's two halves) but not ones that
overlap (bars of other points at the same x), and keeps a chain that
touches the marker, reaches beyond it, does not span 90% of the plot (grid
lines, axes) and is not wholly outside the plot box (ticks).  A chain
touched by several markers goes to the one at which a piece starts or ends,
else to the one nearest its middle.  Line vertices (`_vertex_bars`) take
only vertical bars capped at both ends by short horizontal strokes
(`_capped_runs`: the longest run of end-to-end pieces with a cap at each
end), not ones already given to a marker.  The result is
`{symbol index: {"v": (low, high) | None, "h": ...}}` in page coordinates;
`rows.error_bar_values` maps the ends through the graph's axes (swapping
directions in turned graphs) into `x_low, x_high, y_low, y_high`.

## Background grids

`axes.background_grid` serves plots with neither tick marks nor axis lines:
the edges of a light background rectangle crossed by grid lines, or of a
background tiled from light blocks (whose thin gaps become grid lines), are
added as axis lines, and the ordinary grid-lines-as-ticks fallback does the
rest.

## Two scales (graphs/twin_axes.py)

`graphs.merge_twin_axes` joins the two graphs that a left and a right y
axis over one x axis (or a bottom and a top x axis beside one y axis) make
into one with `y2` (`x2`).  `twin.twin_axes` collects each series of
such a graph (by legend name, or colour when unnamed) and
`twin.assign_twin_axes` places it on one scale from its legend label
("right axis"), the axis titles that name it, or the colour of an axis's
labels (text items carry `rgb`); `twin.twin_view` then maps its points
through that scale and `make_rows` records the side in `axis`.  Frame sides
with labels at the corners become axes in `axes._frame_side_axes`; a
frame side, or any other line without ticks, may take its label centres
as tick positions (`axes.label_ticks_axis`: Excel's category axes,
ggplot2 without ticks, log axes labelled 1E-21 ... 1E-03;
`axes.category_label_ticks_axis` for category labels, readable or not,
whose pieces are joined into words and two-line labels;
`axes.advance_centre` for outlined labels).  Such an axis records its
uncertainty (`axes.label_tick_uncertainty`), which `rows.label_tick_ranges`
turns into the columns `x_coord_low` ... `y_coord_high`.
`graphs.build_graphs` also pairs axes that cross, and rejects an axis
whose labels stand in the gap to the other (`wrong_side`).  Flattened
markers (`fragments`): one shade ladder per hue (`_hue_family`), only
shades that stacks of the marker colour give (`_stack_shade`); whole
markers on the same page are kept.  `symbols.drop_outline_rings` and
`symbols.drop_hidden_dots` remove outline rings (also a black border
round a coloured disc) and dots hidden in lines;
`outlined_text._split_unread` frees labels run into nearby words.
Marks in text: `strays.drop_symbols_in_prose` drops markers set in a
line of running text outside every graph (a caption's sample markers,
"···" in a formula, a full stop drawn as a shape).  Circles drawn as
many-sided polygons are circles (`symbols._classify_subpath`), and discs
filled as fans of thin triangles are rebuilt by
`fragments.rebuild_strip_discs`.
Images with a soft mask, a mask or drawn as a stencil (a translucent
watermark over the page) are not covers: they hide no text or outlines.
Tables: `nongraphs.drop_tables` rejects a graph with category axes both ways
whose cells hold text (at least half of them).  It also rejects a graph whose box
holds more words of running text than `--max-words` (default 20;
`nongraphs.prose_inside`: lines of three words or more; text in bordered
or filled boxes, `nongraphs.text_boxes`, is not counted, and
`strays.drop_box_dashes` drops their dashes drawn as squares).
`nongraphs.numeric_grid` rejects a graph whose box holds a grid of numbers
(3+ columns and 3+ rows of 3+ aligned numbers, 9+ numbers in both,
axis labels inside the box included;
numbers may be split by thin spaces, 0.918 6); `strays.drop_rule_joints`
drops the 0.5 pt squares filling the joints of rules drawn as filled
rectangles.
Figures traced from a bitmap (thousands of staircase slivers):
`outlined_text._crowded_words` refuses numbers overlapped by three or
more other shapes, `_letter_dots` only takes a dot about as wide as its
stem, `symbols.drop_covered_bits` drops small shapes hidden under a later
opaque marker and `symbols.drop_specks` a few tiny one-off shapes; axes
need ticks spanning 8 pt (`axes_from_group`), and panel borders drawn as
filled outlines give axis lines (`axes.outlined_stroke_lines`).
`graphs.set_graph_backgrounds` also records the box drawn round each chart
(`PAGE.chart_frames`); a title is looked for inside it.

## Speed on pages with many points

Pages hold up to 470 000 markers and 50 000 outline fragments; every step
that compares shapes with each other uses an index, and work that several
steps need is done once:

* **Glyph words** (`outlined_text._group_words`): glyphs filed by size
  class (powers of two) in grids (`spatial.BoxGrid`) of cells as big as
  the class; each glyph looks only in its own and bigger classes (a pair
  joins within the bigger glyph's reach), each pair once, union-find.
  `BoxGrid.near` walks the occupied cells instead when a query would touch
  more cells than there are.
* **Reading words**: the one-line test (box geometry only) comes before
  rasterising any glyph; readings are cached per word and direction (the
  split-exponent pass re-read every word for every other word); digit
  templates are integers compared by popcount; round marker discs are
  flattened as possible letters only when the page has real glyphs.
* **Per-subpath results** (`geometry.memoized`): flattening,
  `classify_subpath` and `thin_rect_line` are stored in the subpath's memo
  slots `_flat`, `_cls`, `_thin`, set only once worked out;
  `symbols.as_closed` makes a copy without them.  The classification is kept packed, a shared tuple of its keys and
  a tuple of its values (100 bytes, not a dict of 270: 1-s2.0-S1383762124002030's
  470 000 circles); `classify_subpath` hands out a new dict, and
  `subpath_shape` the shape alone.
* **Point grids** (`spatial.PointGrid.near_within`): a query that then
  tests a distance under r looks only at the cells the square of side 2r
  about the point meets (one to four, not nine), in the same order - the
  circle rebuilder's 20 million cell visits on 460-201, the panel test
  of BehavioralNetworkScience-319's hundreds of panels.
* **Box grids** (`spatial.BoxGrid`): a box touching over 64 cells is kept
  aside with its cell ranges and found by those ranges meeting the
  query's - the same items as filing it in every cell
  (PhysRevResearch.3.033169's page 16 filed half a million boxes in 142
  million cells: +520 MB, 160 s).
* **Pages of a million strokes** (61676858-107, a curve drawn as 1.5
  million one-segment strokes): marker finding classifies path by path
  (no table of every path's classification), crossing strokes are
  matched as tuples (`symbols._Stroke`), not dicts of seven keys, and the
  resolution of each symbol is looked up from the paths that drew the
  symbols only, kept beside them (`make_rows`'s `drawn`) rather than as
  two more keys on each symbol (discrate-041-43's 720 000 bars: dicts of
  ten keys, not twelve). A row's `x_base` is a slot.
* **Parts catalogue**: a rectangle part keeps its subpath, not a copy of
  its corners (Estimating_ANS_Acuity's page 9, 230 000 framed boxes, 500
  bytes each); `image_symbols` builds its table of stroke corners only on
  a page with picture markers.
* **Graphs** (`graphs._cache_for`): the graph of each clipping box and a
  grid of graph boxes, kept for the page's list of graphs and dropped by
  `graphs.forget_graphs` after each page; `tools.PathsByX` hands each graph the paths in
  its column (`graph_tool`, `guess_tool`).
* **Legends**: line samples in a grid by height and x cell; texts sorted
  once.  **Crossing strokes**: identical strokes (stacks of duplicate
  points) merged before the neighbour search; strokes filed by length class
  (factors of 1.2: partners differ by under 20%), cells 0.15 × the class's
  longest stroke, only neighbouring classes searched.  **Highlight boxes**: cells holding only the marker's own
  colour skipped.  **Ticks**: groups bucketed by their low end; labels
  matched to ticks by bisection; "away from any tick" by bisection.
* `doubled_outlines` compares the raw numbers before rounding them.

Every one of these keeps the output identical (checked on the whole
regression suite and byte for byte on the large files).

## The meta file (-meta)

`meta.graph_meta` makes one record per graph after its points are
mapped: page, graph number, title, figure number and caption
(`titles.find_figure_caption`: the nearest "Fig. N" / "Figure N" paragraph
below the graph and across its width; other graphs of the same figure may
lie in between; the paragraph is followed down the column at the spacing of
its first two lines), the program that drew it (`tool`, see below), the number of points output for the graph, and the
values of the lowest and highest labelled ticks of each axis
(`meta.tick_range`, with any ×10^n axis multiplier applied).
`extract()` returns these, as `meta.MetaRecord`s, in `info.meta` (`info` a `meta.RunInfo`); `cli.write_meta` writes them.

## Where a marker's data point is

A marker's data point is the middle of its bounding box, except:

* an equilateral triangle (box aspect about 0.87): its centroid, the
  convention of R (apex r above the point, base r/2 below); a triangle
  filling a square box, as matplotlib draws it, keeps the middle of the box;
* a regular polygon or star: its centre of symmetry (the mean of its
  vertices), which for a pentagon or a star is not the middle of the box;
* ZapfDingbats circles: (0.396, 0.347) em from the glyph origin (R).

`tests/make_random_symbols_pdf.py` draws 1000 random points with each kind
of marker by the drawing program's convention; the regression cases require
every point within the 3-decimal precision of the PDF's coordinates.  Means
of a circle's arc ends or of the strokes' crossing point were tried instead
of the middle of the box: they gained nothing on these files and made
schumpeter-001 (supplied reference values) and symbols-on-axes (values on a
known grid) slightly worse, so the box middle stays.

## How many digits are written

`tokenizer.coordinate_decimals` reads how many decimals a content stream's
numbers are written with (the 95th percentile, so one odd number does not
count); the interpreter turns that into a resolution in page units for each
path and Dingbats glyph (`res`: one unit of the last decimal, scaled by the
transformation matrix).  `rows.value_digits` carries it through the axis
mapping (|a| for a linear axis; |v| ln 10 |a| for a log axis; for the other
scales of `scales.func_fit`, the change of value over one unit of
resolution where the value lies) and writes each
x/y value down to that resolution plus one guard digit, so that rounding the
output adds at most a tenth of the coordinates' own rounding (a value so
near the float limit that the change over one step overflows gets the
fewest digits: dm-book-433's 9×10^307); never fewer
than 6 digits.  `--digits N` fixes the number instead.  For the random test
plots this puts every point within the rounding of the PDF's coordinates:
0.000125 data units with 3 decimals, 1.25e-8 with 10 significant digits.

## The tool that drew a graph (meta file)

`read/tools.py` names the program from what the PDF records.  pdfTeX keeps an
embedded graphic's own document information in its Form XObject
(/PTEX.InfoDict: Creator, Producer); an XObject may also carry XMP metadata
(xmp:CreatorTool).  The interpreter gives each path and Dingbats marker the
tool of the innermost embedded graphic that drew it (`form_tool`), and
`tools.graph_tool` takes the most common one among the paths inside a
graph's box.  Creator is preferred; Producer is used when it only adds a
version ("R" + "R 4.0.2") or when Creator is empty.  Programs that only
convert or print to PDF (Ghostscript, Distiller, PScript5, PDF libraries,
cairo, ...) are never reported.  Failing that, the document's own
Creator/Producer is used, but only when it names a plotting program (a PDF
written by R or matplotlib): the Creator of a LaTeX or Word document says
nothing about the program that drew a chart in it.

## Guessing the tool from the drawing style (meta file)

`styles.guess_tool` scores, for each program, the signs found among the
paths, texts and Dingbats markers in and around a graph: default palettes
(counted only when they make up at least a fifth of the graph's colours,
matching exactly before matching within 2 units per channel), fonts
(Calibri, DejaVu, Helvetica), ZapfDingbats circles, round caps and joins
with 2-3 decimals (R's pdf() device), graphics states A1, A2, ... and marker
drawings M0, M1, ... (matplotlib), axes in #262626 (MATLAB), filled diamonds
with an Office palette (Excel).  The interpreter records each path's style
as a shared tuple (line width, cap, join, decimals, Form XObject name,
ExtGState name).  The best program is reported when it scores at least 2.5
and leads the next by at least 1; otherwise the guess is empty.

On the test files the guess agrees with the recorded tool for every graph
whose tool is recorded (R 19 graphs, "S graphics" 2 as R, matplotlib 21,
MATLAB 4, Visio-pasted Excel charts 10 as Excel); figures saved by Adobe
Illustrator are guessed as R or left empty.  The rules were written from
these files, so fresh matplotlib plots in other styles (default, classic,
ggplot imitation, seaborn darkgrid; scatter, line and bar charts) were used
as a check: all six were guessed as matplotlib (a seventh, seaborn's
"white" style, has no tick marks and is not found as a graph at all).

