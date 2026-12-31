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
  state).  `do_w` too: line widths are kept as written and scaled when a
  path is painted (pdfminer.six 20260107 scales them in `do_w`, earlier
  versions do not).
* **fontTools** maps glyph names in /Differences to Unicode (Adobe Glyph
  List) in `read/fonts.py`.
* **python-dateutil** reads month names and date labels in `parse.py`.

## Pipeline (one page at a time)

`pipeline.extract_page()` runs these steps, each in its own function:

| Step | Function (module) | Result |
|---|---|---|
| 0. Open the file | `Document` (document) | decrypted, repaired file parsed by pdfminer |
| 1. Draw the page | `Interpreter.run_page` (interpreter) | painted paths, text items, Dingbats markers, image boxes — all in page coordinates and drawing order |
| 2. Read the text | `read_page_text` (stages.text) → `drop_hidden_glyphs` (occlusion), `outlined_text` (outlined_text), `merge_texts`, `attach_vector_minus` (text) | labels and words, including text drawn as outlines; text painted over by white boxes removed |
| 3. Find the graphs | `find_page_graphs` (stages.graphs) → `find_axes` (with `_one_label_log_axes`), `drop_scattered_tick_axes` (axes), `resolve_shared_labels`, `merge_tickless_labels`, `read_tick_labels` (axes.tick_reading), `apply_axis_multipliers` (labels), `build_graphs`, `add_panel_graphs`, `drop_tables` (nongraphs) | axes with value mappings, paired into plot boxes; tables and text pages rejected |
| 3a. Charts without axes | `find_radial`, `drop_covered_graphs`, later `take_symbols`, `radial_rows` (graphs.radial) | polar plots, radar charts and ternary plots (rings, spokes or a triangle, and their labels); their markers taken from the page's symbols; their rows (angle and radius, category and value, or three components), merged with the other graphs' in reading order |
| 4. Find the markers | `find_page_symbols` (stages.symbols) → `find_symbols`, `drop_*` (symbols), `rebuild_fragmented_circles` (fragments), `image_symbols` (image_marks); then `drop_corner_ticks`, `drop_symbols_in_prose`, `drop_box_dashes`, `drop_rule_joints`, `drop_plot_backgrounds` (strays); box plots (`find_boxes`, charts), then bars, stems (`find_stems`) or line vertices for graphs without markers | visible marker symbols, less shapes that only look like markers |
| 5. Describe graphs | `describe_graphs` (stages.titles) → `graph_rotation` (graphs), `find_title`, `find_figure_caption` (titles) | number, title, figure number and caption, 90° turns |
| 6. Bars and lines | the rules of `CHART_RULES` (stages.charts): `add_bars_and_lines` (charts.assemble) → `find_bars`, `find_line_series` (charts); heat tiles, lone capped error bars | data points of charts without markers |
| 7. Legends | `find_page_legend`, `SeriesNamer` (legend) | series name of every point |
| 7b. Data labels | `add_data_labels` (datalabels) | the text printed beside points (`label` column) |
| 7a. Error bars (`--errbars`) | `find_error_bars` (errbars) | each marker's bar ends, and the capped vertical bars of line vertices, page coordinates |
| 8. Rows | `make_rows` (rows) → `axis_reading` (scales), `error_bar_values`, `value_digits` (scales), `twin_view` (twin) | the CSV rows, graph by graph in increasing x (`x_order`, kept beside the rows) |
| 9. Meta records | `graph_meta` (meta) → `tick_range`, `category_range` (meta) | one record per graph for the -meta file |

## Modules and their dependencies

Lower layers never import higher ones at run time (imports made only for
annotations, under `if TYPE_CHECKING:`, may name any layer); the case
"package layering" checks it with `tests/check_layers.py`, which holds the
layers. From the bottom:

```
shared      model  geometry  spatial  colours  context  options  scope  thresholds  page  parts  shapes  rules  observe  parse
scales      axis mappings (no text, no drawing)
producers/  the programs that write PDFs: recorded names, styles, profiles (data)
read/       document  tokenizer  fonts  images  shading  →  interpreter  memory   (pikepdf, pdfminer.six, fontTools)
normalise/  one module per way of drawing several programs share: occlusion  discs  outlined_text/
            fill_stroke  words  drawn_numbers  →  stage (NORMALISERS)  →  copies
text/       items  →  labels  titles  grouplabels   (python-dateutil in parse)
axes/       finding axes
graphs/     graphs  →  nongraphs  twin_axes  radial
marks/      symbols  fragments  image_marks  →  filters/
charts/     bars  lines/  line_legend  areas  boxes  ...  colourbar  errbars
            lines/: shared  →  stroked  resample  outlined  dashed  →  __init__ (find_line_series)
naming/     legend  endnames  barlist  datalabels
output/     rows  meta  jsonout
stages/     the stages of a page
top         pipeline  →  cli  →  pdfgraph2csv.py
dev tools   margins  margins_report (PDFPOINTS_MARGINS, tests/margins.sh)
            roles  roles_report (PDFPOINTS_ROLES, tests/roles.sh)
            scaled (PDFPOINTS_SCALED)
            calls (PDFPOINTS_CALLS, _WATCH, _BREAK; tests/case_index.py)
            rule_matches (PDFPOINTS_RULE_MATCHES, _RULES_OFF; tests/rule_counts.sh)
```

Helpers a lower layer needed were moved down to it (2026-12-08): the
subpath shapes to `shapes.py`, picture decoding to `read/images.py`,
the turned-frame copies of texts and symbols to `geometry`, the label
readings of whole axes (durations, months under years, short years) to
`text/labels`, `value_digits` to `scales`, `LabelPairs` to `model`, the
line legends to `charts/line_legend`.  A threshold is named by the
module it is in now; when code moves, every use of the old name is
changed to the new one (no aliases).  No import goes up a layer: the
role record, the last to do so, watches the pages as an observer.

**Tool-specific code apart from common code** (2026-12-11).  The ways of
drawing that two or more programs use are rewritten into one standard
form by `normalise/`, one module each, so that the analysis (text, axes,
graphs, marks, charts, naming: the core layers, which know no program)
meets each thing one way.  A way of drawing first met in one program's
plots (matplotlib's symlog scale, gnuplot's mirrored ticks, Excel's
labels set low, SPICE's "200m") is a rule like any other, where its kind
of thing is read, and is tried whatever program drew the page: the four
kept apart in `producers/habits/` until 2026-12-26 were tried on every
page too.  The core
packages stay at the top level rather than under a `core/` directory: the
layering test names them as the core layers, and their module and
threshold names stay as they were.

**One page run.** What the stages produce for a page is held in one
typed record, `stages.run.PageRun`, each field set by one stage: the
drawing, the texts and unread words, the note boxes, the graphs as found
(`geometry`) and as described (`graphs`: the same list), the radial
charts, the live list of symbols, the line names, the legend, the end
names, the error bars, the namer, the rows.  The naming steps take
the run itself (`step.run(run)`), and the rule chains' contexts are
views made from it (`run.graph_context()`, `run.chart_context()`), so
adding an input to a step no longer means passing it through the
pipeline's argument lists.

**One step runner** (`rules.run_steps`, 2026-12-13).  The normalisers,
axis detectors, graph steps, chart steps and naming steps run through one
loop: for each step, `before` notes what it needs to compare, the step
runs, its records are checked under PDFPOINTS_CHECK_MODEL ("<list>
<step>"), and `after` records what it did (`rules.note_made_by` for the
made_by provenance of axes and graphs, --debug counts); a chart step that
finishes its graph stops the list.  The symbol rules (`rules.run_rules`)
keep their own loop: each returns the new symbol list.

**Legend line samples found once** (`charts/samples.py`, 2026-12-13): the
line legends (`charts.line_legend`) and the marker legends
(`naming.legend.keys`) read the same samples - strokes, filled dashes and
dots, thin bands, round-capped outlines.

**Axes by kind**: `model.is_nominal(axis)` (a TypeIs) tells category
axes from scale axes, so mypy narrows an axis to `CategoryAxis` or
`ScaleAxis` in both branches of the test.

**One way to change the symbols.** Every step that adds or drops
symbols before naming is a rule of a chain run by `rules.run_rules`:
`FIND_RULES`, `GRAPH_RULES` and now `CHART_RULES` (bars and lines, heat
tiles, lone capped error bars, over a `ChartContext` that also carries
the line names out).  So `--debug`, `PDFPOINTS_TRACE` and
`PDFPOINTS_RULE_STATS` count and trace them as they do the filters.  The
naming steps, which mostly annotate (series names, labels), stay steps.

**Rules that state what they need** (`rules.Need`).  A rule may name the
conditions without which it would change nothing (`needs=`): triangles
for `drop_arrowheads`, plus signs for `drop_corner_ticks` and
`merge_crossed_squares`, pictures used as markers for
`add_image_symbols`, words and framed boxes for `drop_box_dashes`, and
so on (`rules.py` for the needs on shapes, `stages/symbols.py` for those
on the context).  `run_rules` tests them before the rule and skips it at
the first that fails, so a rule that would build an index only to find
nothing is not run; `--debug` prints, once a page per chain, the rules
skipped and for what, and `PDFPOINTS_RULE_STATS` writes them with a sixth
field.  A need may only state what holds whenever its rule acts (the
suite and the role record check that skipping changes nothing); needs on
thresholds stay inside the rules, where the margin recorder sees them.

**Copies read once** (`normalise.copies`, 2026-12-21).  After the
normalisers, paths drawn again exactly alike are kept once (the text
stage: `collapse_copies`), group by group - the paths of one marker, each
touching the group's box within 20 pt, a group ending where a path of its
first one's form starts the next - and never a lone stroke or upright box
(lines, ticks, bars, tiles: each step judges their copies as before).
`page.copies` keeps the drawing steps of every copy; the symbol stage's
second step (`copy_markers`) copies each marker found back, with its own
step, where it stood among the symbols, so every later rule and the rows
see the copies as before.  The producers and the tool guess read the
whole drawing (`page.all_paths`).  ThomasBockPhD-073: 306 743 strokes,
2 865 unlike; 73 s to about 30 s, its CSV unchanged.

**Detectors apart from decisions.**  Where a step both searches the
drawing and decides with thresholds, the search is a detector and the
threshold test a small function of its own, so the decision can be read,
tested and recorded alone.  Done so far:

* fill and stroke pairs (`normalise.fill_stroke.fill_stroke_pairs`):
  `_painted_twice` finds paths drawn one after the other, one filled, one
  stroked; `_one_marker` decides: one marker outline (`_same_outline`:
  the very same subpath, or one read as the same marker shape whose
  centre, size, width and height agree within `_SAME_OUTLINE_PT`,
  0.01 pt), marker-sized, not text.  It used to ask for identical
  coordinates, so outlines written two ways - Stata's a few millionths of
  a point apart with the stroke left open, Excel's stroke closed by a last
  segment, a rounded square stroked from another corner - were joined only
  later by the symbols' `merge_fill_outline`: 12 673 joins on 50 test
  files, now 1 116 on 38 (1 006 of them squares and rectangles).  The new test is narrower than that step's (2%
  of place, 15% of size), so it joins nothing the symbols would not have
  joined into the same point; squares still need the very same outline (a
  heat map's cells, filled then framed, must stay tiles: 2407.03385v3).
  `merge_fill_outline` stays for what the path test leaves: squares,
  rectangles and shapes over 20 pt (bars and frames are read as pairs by
  the axes and bars), sizes up to 15% apart, a step between the two,
  pattern overlays.
* notes at a scale's end (`text.axis_notes.scale_notes`): every text reading
  as a power of ten ("x10^-9", "1e7", "\u00b710^n") or an offset ("+1e6"),
  found once; an axis takes the nearest in place by
  `_axis_note_distance`, a colour bar by `charts.colourbar._bar_note_distance`.
  The colour bars' own reader knew neither "\u00b710^n" nor matplotlib's
  unicode minus.

**Developer instruments as observers** (`observe.py`). The steps tell
what they did - `observe.changes(page, symbols, step)` around a step that
changes the list in place, `observe.found(page, what, **facts)` for what
they settled, `emitted` for each point written - to `page.observers`,
which is empty in a normal run: telling is a test of an empty tuple, and
no list is copied.  An instrument registers a starter in
`observe.STARTERS`; the role record does so when the package imports it
(only with PDFPOINTS_ROLES set), and turns what it is told into claims.

**Legend keys are the symbols themselves** (`model.Legend`): the naming
stage turns the legend finders' {position: label} into a record keyed by
symbol identity, so a key stays a key whatever later steps do to the
list; the steps that work with positions ask for those of the list they
hold (`legend.positions(symbols)`).

**Values are a number or a category**: `scales.axis_reading` gives the
two apart, (number, None) or (None, category name); `map_number` reads a
scale, `value_at` a number or None on a category axis.  Colour-bar values are numbers (their maps are
linear or log), `meta.tick_range` and `meta.category_range` are apart
(merged only for writing: `tick_cells`), and a bar's category value and
the rows' sort key and error-bar ends take the number and the category
as two variables.  An axis's ticks are of its kind (`model.Ticks`):
`ScaleTicks` (position, number) or `NameTicks` (position, category
name), never mixed; `isinstance` tells them apart and mypy narrows on it,
so the scale fits (`scales.fit_axis`) and the label readers take numbers
only.

**Records with a lifecycle.** A graph is one dict from the moment it is
found, typed by what the stage holding it may read: `GraphGeometry`
(rect, axes, background, facet cell: the graph steps and the graph
rules), `GraphText` (number, rotation, title, figure, caption and the
tool, required: made by the titles and tools stage alone,
`stages.titles.describe_graphs`) and `GraphOut` (twin scales, the
colour-bar column's name: the chart and naming steps and the writers).
The later types add keys to the earlier, so a function that needs only a
graph's box takes `GraphGeometry` and accepts any of them, and the
lookups give back the type they were given (`graphs.lookup`'s `G`).  A
graph rule cannot read a title: mypy refuses it.  With
`PDFPOINTS_CHECK_MODEL` each stage's records are checked against the
type they should be by then (`check_step(graphs=...)` for the geometry,
`described=...` once titled).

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
Steps tell their decisions to the record as an observer (observe.py), which claims in bulk: the text stage (outline pieces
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

Subpaths and paths are classes of slots in `model/drawing.py`, read as
attributes (`p.fill`, `sp.segs`): every field is always set, they are made
by the hundred thousand and seldom copied, and a dict per record took
twice the memory.  Texts, unread words (`Blob`) and symbols are
classes of slots too; axes and graphs are dicts declared as TypedDicts.
(Symbols were once tried as objects of slots with an instance dict for
their rarer fields, and were slower: a missing field cost an exception.
Now the fields only some marks have belong to variants of the class -
`Bar`, `Tile`, `AreaPoint`, `ErrorBar`, `PrintedValue` - whose slots are
always set; read on another kind of mark such a field is a class
attribute, None.)  mypy checks every field and key read and written, and
`PDFPOINTS_CHECK_MODEL=1` checks the records at run time (and that no
page index is used after its collection changed in place:
spatial.PageIndex).  `PDFPOINTS_TIMES=1` adds up the time spent in each
page phase, step and rule and prints the totals, slowest first, when the
process ends (pdfpoints/timing.py; tests/perf.sh uses it).  Coordinates are PDF page points (1/72 inch, y upwards).

Where one value may be of two kinds, the kinds are kept apart rather than
in one variable: an axis map is one of four types told apart by `kind`
(below); a point's value on an axis is read as a number or as a category
(`scales.axis_reading`), joined only when written (`x_coord`); a colour is
`RGB`, an axis-parallel line `Line(lo, hi, pos)`, never a bare triple.
A tuple of unlike parts read in several places is a NamedTuple with named
fields (`DrawStyle`, `RectOf`, `titles._Candidate`, `records.Best`), not a
bare tuple read by number; a line's look is two fields, `dashed` and
`width`, not one tuple of one or two items.
The NamedTuples (`Line`, `Drawn`, `symbols._Stroke`) carry their
annotations as types, not strings (`model.resolve_named_tuple`): typeguard
read "Box | None" in the module of the function it checked, where Box was
not imported, and warned that it could not resolve it.

Checks that catch mistakes early (2026-12-14):

* **Each naming step sees only what it may use**: the steps are annotated
  with `stages.run.NamingRun`, a Protocol that PageRun satisfies; mypy
  rejects a naming step that reads the document, the run record, the
  tracer, the graphs as found or the rows, and one that sets a field the
  protocol gives as a property (the page, the texts, the graphs ...).
* **Settings are frozen once set** (`context.Settings.freeze`, by cli.main
  and each -j worker): a later write raises.  The producer tolerances
  (`context.PRODUCER`) are set for one page (`start`) and back to the
  defaults as it ends (`end`); with PDFPOINTS_CHECK_MODEL reading them
  with no page being read raises.
* **Paths are not changed once made**: every field of `model.Path` and a
  subpath's geometry are `Final` (mypy rejects an assignment), except the
  symbols stage's note `hatched`; a change is a new path (`Path.replace`:
  `producers.merge_invisible_copies`).
* **Fewer `Any` where stages meet**: a graph record's `producer` is a
  `Profile`, its `producer_notes` `ProducerNote`s, a picture's `xobj` a
  pdfminer `PDFStream`, a page a pdfminer `PDFPage` (`pipeline`,
  `stages.setup`, `read.document`).
* **typeguard over one PDF of each program** (tests/run_tests.sh
  t_typeguard, 29 cases), and every failure it finds reported when the
  process ends, also those the reader catches and goes past (pdfpoints/
  __init__.py): that way it found the colour space of `cs`/`CS` given as a
  name, annotated as an array only (`read.interpreter.colour_space`).

**Why a point was made or lost** (developer tools, no effect on the
output otherwise):

* `PDFPOINTS_TRACE="x,y[,r];step:N"` follows the symbols at a place on
  the page or from one drawing step through every rule, chart step and
  naming step, printing each that added, dropped or changed it
  (`devtools/provenance.py`, through the observers' `traced` hook, fed by
  `rules.run_rules` and `observe.changes`).
* `PDFPOINTS_PROVENANCE=1` marks each symbol with the first rule or step
  that added it, written as `made_by` in `--json --internal`.
* Each graph's `chart_by` (`charts/assemble.add_bars_and_lines`) lists
  the chart steps that changed its number of symbols and the step that
  finished it ("short_bars -3; finished by bar_chart"), printed with
  `--debug` and written in `--json --internal`.  Found this way:
  tests/perf_pdfs.py squares100k, its squares read as stacked bars
  (`charts/bar_ranges.stacked_bars`).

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

**Symbol** (`find_symbols`, `find_bars`, line vertices; a class, with a
variant for bars, tiles, corners of areas, capped bars and printed values)
: `shape` (circle, square, triangle, diamond, polygon, plus, cross,
  asterisk, rectangle, bar, line, …); `cx`, `cy` (centre); `size`;
  `filled`; `rgb`; `idx`; `clip` (the clipping box it was drawn with, which
  decides its graph; markers outside the axis ranges are still reported).

**Row** (`output.rows.make_rows`)
: an output row: slots for the columns every row has, x and y each as a
  number (`x_num`) or a category's name (`x_cat`) - and a small dict for
  the optional columns that are not empty.  Read by attribute
  (`row.graph`); `row.has(column)` asks whether an optional column is set.
  Each optional column has one type (`row_record.RowExtras`): one that
  may hold a number or words (`value`, `x_top`, `y_right`, `x_coord_2`)
  has a key for each, the words' ending in `_words`.

**Axis** (`find_axes`)
: `orient` ("x"/"y"); `lo`, `hi` (extent along the axis); `pos` (position
  of the axis line); `has_line`; `ticks` (tick, value) pairs; `labels`
  ((tick, value), text item); `map` (see below); `tick_len`; `inside`
  (side on which the plot box lies).

**Mapping** (`axis["map"]`, an `AxisMap`, used by `scales.map_number`)
: one of `LinearMap` (value = a·c + b), `LogMap` (log10 value = a·c + b),
  `PiecewiseMap` (linear stretches of a broken axis: `a, b` up to the
  first cut, then `pieces`, a list of (cut, a, b) in order along the
  axis - one for an axis broken once, two for one broken twice) or
  `NominalMap` (`ticks`: (position, label) — nearest label
  wins), told apart by `kind`: mypy lets `ticks` or `pieces` be read only
  once `kind` has been tested.  `n` labels were fitted with largest
  relative error `resid`.

**Other records** (`model/`): `TickGroup` (a group of ticks an axis is
made from), `LinePiece` / `LineSeries` (data lines without markers; `StrokePiece`
and `DashLine`, those of strokes and of drawn dashes, with fields of their own),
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

**Facts in the types** (`model/basic.py`, 2026-12-25): what every caller
keeps to is written into the type, so that mypy refuses a caller that
breaks it and reports a test that it makes needless.

| Type | The fact | mypy | `PDFPOINTS_CHECK_MODEL` |
|---|---|---|---|
| `Size` | above 0 (the size of a `Text` or `Blob`) | yes: `if t.size` and `t.size or 1.0` are errors | yes |
| `Orient` | "x" or "y" | yes | yes |
| `Turn` | 0, 90, -90 or 180 | yes | yes |
| `Side` | -1, 0 or 1 | yes | yes |
| `Shape`, `MarkerShape`, `LetterShape` | one of the marks' names | yes: a misspelt name never matches | yes |
| `Extent`, `Count` | 0 or more | no (`Annotated`: a plain number) | yes |
| `Share` | 0 to 1 | no | yes |
| `DrawStep` | -1 or more | no | yes |
| `Box`, `RGB` | its corners in order; channels 0 to 1 | no | yes |

A `Size` is made by `above_0`, which with the checks on refuses 0 where it
is made.  A new range of numbers is an `Annotated` alias in `basic.py` and
a line in `checks._NAMED_FACTS`; what fields say together (an axis's lo is
at most its hi, its ticks in order, its scale not level)
goes into `checks._FACTS`.  A copy with
changes (`replace` of a `Text`, `Blob`, `Path`, `Symbol` or `Bar`,
`text_copy`, `axis_copy`) takes the record's fields with their types
(`TextChanges`, `PathChanges`, `MarkChanges` ...: a field added to the one
is added to the other, tests/check_rules.py); a copy of an axis as one of
the other kind is `axis_of_numbers` or `axis_of_names`.  A chain of tests that covers every kind
of map ends in `assert_never` (typing_compat.py), so that mypy names the
places a new kind has to be provided for.  A list, dict, set
or grid that starts empty and whose content mypy cannot tell is declared
(`self.axes: list[Axis] = []`): undeclared it holds Any, and nothing done
with it is checked; mypy reports one (`var-annotated`).  With PDFPOINTS_TYPEGUARD the
literal types are checked at every call too.  A parameter that every caller
gives is required, not `| None = None`.  mypy says nothing of `x or ""`
where x is always a string: `tests/check_fallbacks.py` finds those.

**Static typing** (`mypy.ini`): besides the records, the caches are
typed - `PageIndex.get(name, source, build)` returns what `build`
returns, `PageIndex.last(name, kind)` checks the class it hands back,
`geometry.memoized` returns what its function does, and module-level
caches declare their key and value types - so no value turns Any by
passing through one (`warn_return_any`).  A module cache of answers
about the page's objects is a `scope.PageCache` (a function of one list of
them, worked out once a page, is marked `@scope.once_a_page`):
it registers itself, and `scope.forget_page()` empties every one as each
page ends (`Document.forget_page`), so none keeps a page's objects - or
an id freed and reused - to the end of the file.  Values from pdfminer and
fontTools are checked (`isinstance`) or annotated where they come in.
A variable holds one kind of value: a distance and a drawing record, or
a program and a "not yet read" flag, are two variables, not one of a
union type.  Packages export the names others use explicitly ("import x
as x", `no_implicit_reexport`).

**Graph** (`build_graphs`): three types of one dict, by stage (see
"Records with a lifecycle" above)
: `GraphGeometry`: `x`, `y` (axes); `rect` (plot box); `x2`, `y2`, `paper`, `bg`
  (drawing step of its background box, for insets), `facet`, `made_by`, `radial`, `third`.
  `GraphText` adds `no`, `rot`, `title`, `figure`, `caption`, `tool` (required) and
  `caption_box`, `tool_guess`; `GraphOut` adds `twin`, `twin_map`, `twin_unsure`, `value_name`.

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
numbers are read (`decimal_comma`: whether parse.parse_number takes a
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
round a coloured disc) and dots hidden in lines, and
`drawn.drop_marker_halos` the white discs drawn under smaller markers on
their centres (gnuplot PostScript);
`outlined_text._split_unread` frees labels run into nearby words.
Marks in text: `strays.drop_symbols_in_prose` drops markers set in a
line of running text outside every graph (a caption's sample markers,
"···" in a formula, a full stop drawn as a shape).  Circles drawn as
many-sided polygons are circles (`shapes._classify_packed`), and discs
filled as fans of thin triangles are redrawn as circles by
`shapes.strip_discs_as_paths`.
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
filled outlines give axis lines (`outlined_strokes.long_strokes`).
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
  `classify_subpath` and `thin_stroke` are stored in the subpath's memo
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
  grid of graph boxes, kept in the page's index for the page's list of
  graphs, going with the page (the titles stage hands on the same list, so
  the answers hold through the page).  Loops over every symbol ask a
  `graphs.graph_locator`, which holds those answers for the list instead
  of fetching them from the index twice per symbol (2.4 million times on
  S1383762124002030's page 9); `tools.PathsByX` hands each graph the paths in
  its column (`graph_tool`, `score_tool`).
* **Paths near a plot** (`charts.assemble`): each path's box is four
  numbers of one array beside the list of paths, not a (path, box) tuple
  of about 220 bytes (66 MB on 2305.15675v1-015's 306 000 paths, held
  through the chart rules).  A box kept for every subpath of the page was
  measured and not kept: it would save 2-3% of the time on the files of
  most subpaths but hold 11-32 MB through the stages where they peak.
* **Rows written page by page** (`cli._PageFiles`): each page's CSV
  files are written as the page ends (the user asked for this), each
  graph's columns from its own rows; with `-o` the one file is opened with
  the first rows and the graphs follow one another in it.  With `-j N` the
  pages come back in page order, each once it and the pages before it have
  ended and its part of the record is merged, so the output is the same.
  For `--json` and `--habits` each page's rows go to a temporary file as
  the page ends (`output.spill`), all but the last page's, and are read
  back to build the document; a document of one page never touches the
  file.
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
(`captions.find_figure_caption`: the nearest "Fig. N" / "Figure N" paragraph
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
count; the operands of colour operators left out, which many writers give
more decimals than their coordinates: R's "0.000 0.000 0.000 RG" beside
2-decimal points, matplotlib's 10-decimal colours); the interpreter turns that into a resolution in page units for each
path and Dingbats glyph (`res`: one unit of the last decimal, scaled by the
transformation matrix).  `scales.value_digits` carries it through the axis
mapping (|a| for a linear axis; |v| ln 10 |a| for a log axis; for the other
scales of `funcscales.func_fit`, the change of value over one unit of
resolution where the value lies) and writes each
x/y value down to that resolution plus one guard digit, so that rounding the
output adds at most a tenth of the coordinates' own rounding (a value so
near the float limit that the change over one step overflows gets the
fewest digits: dm-book-433's 9×10^307); never fewer
than 6 digits.  When the accuracy of the program is known - R's and
matplotlib's writers (`recorded.tool_accuracy`) or the producer's profile
(below) - the values carry just the digits that accuracy resolves, at
least one.  `--digits N` fixes the number instead.  For the random test
plots this puts every point within the rounding of the PDF's coordinates:
0.000125 data units with 3 decimals, 1.25e-8 with 10 significant digits.

## The tool that drew a graph (meta file)

`producers/recorded.py` names the program from what the PDF records.  pdfTeX keeps an
embedded graphic's own document information in its Form XObject
(/PTEX.InfoDict: Creator, Producer); an XObject may also carry XMP metadata
(xmp:CreatorTool).  The readers of these records are there too
(`document_record` for the file's own, `form_tool` and `form_source` for an
embedded graphic's, read once a page).  The interpreter gives each path and
Dingbats marker the tool of the innermost embedded graphic that drew it
(`form_tool`), and `recorded.graph_tool` takes the most common one among
the paths inside a graph's box.  Creator is preferred; Producer is used when it only adds a
version ("R" + "R 4.0.2") or when Creator is empty.  Programs that only
convert or print to PDF (Ghostscript, Distiller, PScript5, PDF libraries,
cairo, ...) are never reported.  Failing that, the document's own
Creator/Producer is used, but only when it names a plotting program (a PDF
written by R or matplotlib): the Creator of a LaTeX or Word document says
nothing about the program that drew a chart in it.

`producers/recorded.py` also keeps what the reading needs to know of one
program's PDF writer: the ZapfDingbats marker glyphs R's pdf() device
draws and where their data point lies (`DINGBAT_SYMBOLS`,
`DINGBAT_ANCHOR`, used by the interpreter and the legend reading), and the
coordinate rounding of R's and matplotlib's writers (`tool_accuracy`).

## Guessing the tool from the drawing style (meta file)

`styles.score_tool` scores, for each program, the signs found among the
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


## Producer profiles (pdf-habits.json)

pdf-habits.sh draws probe graphs of known data with every PDF creation route
on a machine and writes what it measured to a configuration file,
pdf-habits.json: for each route and machine, regular expressions for the
Producer and Creator it leaves, the decimals it writes, the error of its
marker positions and the habits it showed (coincident points drawn once,
corner points left out, invisible marker copies, fill and stroke apart, ...).
`producers/profiles.py` reads it (`--producers FILE`, else
`PDFPOINTS_PRODUCERS`, else the file shipped in `pdfpoints/producers`,
measured on Linux Mint 22; `none` reads nothing, and every output is then as
it was before profiles).  The file holds only what pdfgraph2csv reads (each
route's tool, match, habits, seven accuracy fields and when it was
measured); everything else pdf-habits.sh measured is in
pdf-habits-details.json beside it, of which pdfgraph2csv reads, when it
is there, the post-processors, the fingerprints, the strings each route
wrote, the invisible-copy layouts, the errors without outlier series and
the routes not measured
(pdf-habits.sh now writes revision 7; the marker offsets are used only from revision 5, the tick figures from revision 7; both files are described by the JSON schemas next to them).  The file shipped is the
user's Linux Mint 22 measurement of December 2026: 101 routes, every one
with rules recorded, no post-processors (pdf-habits.sh run without
`--post`).  Routes with no regular expression (rasters) or
whose measurement failed (no digits kept: base R's SVGs through cairo,
markers 150 pt off) are left out.

A graph's profile comes from the Creator and Producer of the embedded
graphic its paths were drawn in (/PTEX.InfoDict, carried on each path as
`Drawn.source`), else from the document's.  A route matches when its
Producer expression does and its Creator expression does (a route recorded
with no Creator matches only a PDF with none).  Several routes share one
producer - every SVG converted by cairo says "cairo 1.18.0" - so a profile
combines them conservatively: its accuracy is the largest of theirs, its
habits all of theirs.  Routes whose decimals are coarser than the numbers
of the PDF (its unit under half of theirs) could not have written it and
are left out.

What the profiles change:

- **Digits.** Each route's accuracy is the step its marker positions are
  good to: twice its largest error (a rounding loss's step), or four times
  its median error when a few markers far off make that larger, divided by
  the scale its probe was drawn at (the step after the transforms over the
  step of the decimals), so that it holds at any page scale.  Carried to the
  page by the symbol's scale it becomes the step `value_digits` works from,
  with no guard digit and no minimum of 6, unless it is under half the
  resolution of the PDF's numbers (those numbers are then not the
  producer's - a marker placed by a whole-number matrix - and the usual
  digits are kept) or not coarser than the recorded tool's accuracy.  The
  last digit's place is at or under the step: one more digit than
  pdf-habits.sh counts as supported when the step is not a power of ten, so
  that rounding never adds more error than the producer's own.  On
  pdf-habits.sh's probes: 2-, 3- and 6-decimal pages are written with 4.9,
  5.8 and 8.8 significant digits on average (5, 6 and 9 supported; 6.9, 6.9
  and 9.8 before); SVG through wkhtmltopdf with 4.8 (12.2 before), through
  rsvg with 4.8 (6.9 before).
- **Invisible copies.** wkhtmltopdf paints every marker twice: its whole
  shape fully transparent, then a face and an edge ring of about its size
  on its centre.  The interpreter lists the paths painted fully transparent
  (fill and stroke alpha 0); for a producer whose profile lists
  `invisible_copies`, `merge_invisible_copies` gives each copy the face's
  colour and drops the face and ring.  On the probes: 469 extra points and
  three series in black before; 1 extra point and their colours after.
  How a producer lays its copies out, where pdf-habits.sh measured it
  (the details file's `habit_details.invisible_copies`: order, how, the
  visible parts and their size over the copy's), widens what is looked
  for: a copy drawn after its visible parts is joined with the paths
  before it, a copy painted white on the white page ("white on white") is
  a copy as one painted with alpha 0 is, and the visible parts may be up
  to 1.25 times the largest size ratio measured (else twice the copy's).
- **Line vertices and bar ends** have accuracies of their own where
  pdf-habits.sh measured them on its line and bar probes
  (`accuracy.by_kind`): their digits follow those, markers' the route's.
  Where the probe's CTM scale was measured (`accuracy.ctm_scale`), the
  accuracy is carried to any page scale by it, in place of the scale
  worked out from the step and the decimals.
- **Rules.** Every rule runs on every page, whatever its producer.
  Skipping the rules a known producer's probes had not needed (their
  `rule:NAME` habits, up to configuration revision 5) was removed on
  2026-12-09: over the 310 test PDFs the rules that could be skipped took
  under 1% of the time even if every page had a known producer (they were
  skipped on pages of 11 files, with no measurable saving and no memory
  saved), and the probes do not draw every chart a producer can -
  skipping bars_and_lines for matplotlib lost every point of
  2602.03839v2-029.  Configurations of earlier revisions still load;
  their `rule:NAME` habits are ignored.
- **Tolerances.** 1.5 times the page's producers' largest marker error
  (half the step each route is good to, or its largest error with
  outlier series left out - the details file's
  `error_pt_without_outliers`, 0.0006 pt for Ghostscript's EPS against
  0.24 pt with its anchor points - when that is smaller; at most 1 pt)
  widens the steps that take positions as one place: a marker's
  fill and stroke (`normalise._same_outline`), fill and outline and
  pattern overlays (`symbols._same_place`), arcs at one centre
  (`fragments`), a line's ends on markers (`stages.naming`) and a line
  joining markers (`charts.line_naming.joins`).  Half the step of their
  coarsest colour decimals widens the legend colour matches
  (`namer._SWATCH_COLOUR`, `swatches._SWATCH_BAR_RGB`).  A tolerance only
  ever widens a constant (context.PRODUCER, set for each page).  The
  configuration's `tolerance_pt` is not used: it is the step, and some
  Inkscape routes were measured at a 1 pt step (decimals 0) that their
  PDFs do not have, while plotly through Firefox and Inkscape has one
  anchor 0.42 pt off; with the Mint file the largest tolerance is 0.036 pt.
- **Marker offsets.** pdf-habits.sh measures pdfgraph2csv's reading of
  each symbol against the true point, as a share of the marker's size,
  less the same for the graph's circles (`accuracy.marker_offsets`).
  Where every route of a graph's producer measured the same offset for a
  symbol, make_rows takes it off (not on a page or graph read turned).
  Offsets of a configuration before revision 5 are not used: they were
  measured without taking off the graph's own, and pdfgraph2csv reads
  the probes' first graph about 5% of a marker low for every symbol -
  the triangles drawn there seemed to have an offset (4.9% for pgfplots,
  ReportLab and hand-written SVG) that the circles and squares of the
  same graph had too.  With every marker kind drawn on the probes
  (revision 5) no symbol has shown an offset of its own.
- **Labels standing in for tick marks** (`producers/tick_figures.py`).
  Where an axis has no tick marks its scale is read from the middles of its
  labels.  Every program sets them off the places of their numbers, always by
  the same share of the text's size in one font: matplotlib's y labels in
  DejaVu Sans 0.030 of it low (6, 10 and 14 pt alike), its x labels turned 90
  degrees 0.074; in Inter 0.134.  pdf-habits.sh measures that share for level
  labels and labels turned 45 and 90 degrees, with the font
  (`accuracy.label_shifts`, revision 7), and the axis's scale is moved back
  by it (`label_shift_page` in the JSON).  Not where the font is another, the
  labels are drawn as shapes, the routes a graph may have come by differ by
  over 0.005 of the size, or the share is over 0.2 (an alignment the user
  sets: ggplot2's x labels on end).  Labels at another angle take the sine
  rule where the 45 degree ones do.  For level labels, by a version that was
  measured, the axis's uncertainty falls from 0.2 of the size to 0.02 of it;
  turned ones keep the wide one: their alignment is often set by hand, which
  the PDF does not tell.
- **Tick marks off their values** (the same module).  An axis's scale is as
  good as its tick marks (`accuracy.tick_accuracy_pt`): their largest error
  times the leverage of the fit at the axis's worse end is `scale_unc`, in
  the JSON's `scale_uncertainty_page` and the uncertainties of the points;
  the digits written follow it where it is worse than the markers'.  Of the
  routes that share a producer string the best one's counts, less those that
  could not have drawn the ticks seen: bokeh and vega put them on whole
  pixels, which shows as uneven gaps of whole pixels.  A scale off by 0.1 pt
  or more, and by twice the markers' error, is warned of.
- **Post-processors.** A PDF whose Producer is a post-processor's that
  writes its own (the details file's `post_processors`, "original kept")
  and whose Creator is a measured route's gets that route's profile with
  the error the post-processor adds (`via`).  Post-processors that keep
  the original Producer (qpdf, pikepdf) leave the PDF matching its route.
- **Versions.** The details file records the Producer and Creator
  strings each route's probes were written with.  Where a profile's
  routes were measured with several versions (matplotlib 3.6.3 and 3.10.1
  on one machine), only those of the PDF's version are used: one release
  (the same major and minor numbers), or between two versions of its major
  number measured by one route.  A PDF of a version none was measured
  with keeps all the routes, is warned of ("its producer profile was
  measured with versions 3.6.3, 3.10.1; this PDF has 3.11.2; its accuracy
  and habits may differ"), and gets a `version_not_measured` note in
  the JSON.  Numbers from 1900 up are years, not versions.  The
  expressions are matched against the strings as pdfgraph2csv reads them,
  their ends trimmed (dvipdfmx's Creator begins with a space).
- **Coverage.** A graph whose producer matches no route gets a
  `not_measured` note in the JSON when its Producer or Creator names a
  measured program: the routes of it measured, and those pdf-habits.sh
  could not measure (the details file's `not_measured`: "matplotlib cairo
  (failed)", "matlab (all routes) (skipped: tool missing)") - a route
  missing from the configuration is no route without habits.
- **Warnings and notes.** A producer all of whose routes lost points
  (`coincident_drawn_once`, `corner_points_dropped`: LibreOffice Calc, for
  one) is named in a warning, so that a missing point is not taken for a
  misreading; the JSON gives each graph's notes (`producer_notes`): the
  distance under which points may have been drawn once
  (`habit_limits.coincident_drawn_once_pt`), the plot corners with no point,
  the points drawn outside the axis limits that are data.
- **Uncertainty.** The JSON's `x_unc` and `y_unc` use the producer's step
  where it is coarser than the coordinates' resolution.
- **The producer guess.** With no profile, `--json` and `--habits` give a
  guess at the route from the fingerprints of the details file
  (`producers/fingerprint.py`: the features worked out from pdfgraph2csv's
  reading as pdf-habits.sh's extractor defines them, scored as its naive
  Bayes record does), written when the likeliest route's probability is
  0.5 or more.  A hint: nothing follows from it.
- **The program guess.** `guess_weights` (weights pdf-habits.sh proposes for
  the evidence of `styles.score_tool`, keyed "PROGRAM: what was seen", numbers
  as N) replace the built-in ones, but only with `--guess-weights`: the
  Mint file's weights, fitted on the probes alone, named the program of 8
  of the regression files wrongly (seaborn and Maj-Petr as MATLAB, the
  boxer pages as matplotlib) and of 1 rightly (ggplot as R).
- **The records.** The habit record (`--habits`) and the `--internal` JSON
  give the profile matched (`producer_profile`).

Not used: `fingerprint_information` (how well each feature tells tools
apart) and the rest of the details file.  With the Mint file, digits of 46
regression outputs changed (every changed value a rounding of the old one,
checked cell by cell).
