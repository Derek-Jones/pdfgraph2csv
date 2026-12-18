# pdfpoints — the analysis package

`pdfgraph2csv.py` is a thin wrapper around this package. The package reads
the vector drawing of each PDF page, finds the graphs on it and writes
one CSV row per data point. The diagrams below are Mermaid; they render on
GitHub and in most Markdown viewers.

From Python:

    from pdfpoints import extract
    rows = extract("plot.pdf")          # list of rows (read like dicts), one per point

or `python3 -m pdfpoints plot.pdf` (the same as `pdfgraph2csv.py`).
The output columns and every rule the program follows are in
`docs/SPECIFICATION.md` (an index of `docs/spec/`, one file per stage; the
regression corpus in `docs/CORPUS.md`); the thresholds are listed in
`docs/THRESHOLDS.md`.

## The pipeline

The program works page by page. Each page goes through these stages
(`pipeline.extract` and `pipeline.extract_page`):

```mermaid
flowchart TD
    A[PDF file] -->|read/document.py: pikepdf repairs and decrypts,<br/>pdfminer parses| B[pages]
    B --> C{has_vector_graphics?<br/>read/document.py}
    C -->|no path painted| SKIP[page skipped]
    C -->|yes| D[draw the page<br/>read/interpreter.py, read/fonts.py, read/tokenizer.py]
    D --> E{scanned page?<br/>stages.setup.scanned_page}
    E -->|picture over the page,<br/>only invisible OCR text| SKIP
    E -->|no| F{text turned?<br/>stages.setup.page_turn}
    F -->|yes: drawn again upright| D
    F -->|no| G[normalise the drawing<br/>normalise/stage.py]
    G --> H[find axes<br/>axes/]
    H --> I[build graphs<br/>graphs/]
    I --> R[polar, radar, ternary charts<br/>graphs/radial.py]
    R -->|no graph, no chart| SKIP
    R --> J[find marker symbols<br/>marks/symbols.py + FIND_RULES]
    J --> K[filter by graph<br/>GRAPH_RULES, marks/filters/]
    K --> L[bars, lines, boxes, stems, areas<br/>charts/]
    L --> M[heat maps, error bars,<br/>swatches, legends, data labels]
    M --> N[series names, two scales<br/>naming/legend/, graphs/twin_axes.py]
    N --> O[rows: map every point<br/>through its axes, output/rows.py]
    O --> P[CSV and -meta CSV<br/>cli.py, output/meta.py]
```

### What the records look like as they pass through

Each stage reads records made by the stages before it and adds its own.
The record types and the keys each may carry are declared in `model.py`.
With `PDFPOINTS_CHECK_MODEL=1`, the records are checked after every step
(each normaliser, axis detector, graph step, symbol rule, chart step and
naming step): a record with an undeclared key, one missing a key marked
`Required`, or a value not of its key's declared type stops the run, with
the step named.  With `PDFPOINTS_TYPEGUARD=1` (typeguard, a developer tool
in `requirements-dev.txt`), every annotated function checks its arguments
and result as it runs; `PDFPOINTS_TYPEGUARD=1 tests/run_tests.sh` runs
the whole suite that way.

Every function is annotated: its parameters and what it returns, with the
record types (`paths: list[Path]`, `-> list[Symbol]`, `g: Graph`), the
tuple shapes of `model.py` (`Point`, `Box`, `RGB`, `Matrix`) and the page's
objects (`page: Page`).  Subpaths and paths are classes of slots read as
attributes (`p.fill`, `sp.segs`) and copied with a change by
`p.replace(fill_rgb=...)`; the dict records made as literals are annotated
where they are made (`sym: Symbol = {...}`), and copies with a change are
written `{**s, "size": ...}` or `s.copy()`, which keep the type.  `Any` is left only
for the PDF library's objects and a few dicts of mixed values.
For developers, mypy checks the code statically (`python3 -m mypy` from the
top directory; settings in `mypy.ini`, packages in `requirements-dev.txt`):
`--check-untyped-defs`, and record keys checked wherever a variable is known
to hold one of the records in `model.py`.  The regression suite runs it as
one case, skipped when mypy is not installed.

```mermaid
flowchart LR
    subgraph drawing [Drawing: read/interpreter.py]
        paths[paths<br/>fill, stroke, colours, clip,<br/>subpaths of segments]
        rawtext[text runs<br/>glyph boxes, font, size, angle]
        images[images and<br/>image marks]
    end
    subgraph norm [Normalised page: normalise/stage.py]
        words[words and labels<br/>numbers parsed]
        blobs[blobs<br/>unread outlined words]
        clean[paths as seen<br/>hidden ones dropped]
    end
    subgraph analysis [Analysis]
        parts[parts catalogue<br/>parts.py]
        axes[axes<br/>orient, line, ticks,<br/>labels, map]
        graphs[graphs<br/>plot rect, x, y, x2, y2]
        symbols[symbols<br/>shape, centre, size,<br/>colour, clip]
    end
    rows[rows<br/>page, graph, symbol, series,<br/>x_coord, y_coord, ...]

    paths --> clean
    rawtext --> words
    paths -->|filled glyph outlines| words
    paths --> blobs
    clean --> parts
    clean --> axes
    words --> axes
    blobs --> axes
    axes --> graphs
    clean --> symbols
    images --> symbols
    parts --> symbols
    graphs --> symbols
    symbols --> rows
    graphs --> rows
    words -->|legends, titles,<br/>data labels| rows
```

### The stages in more detail

**1. Opening the file** (`read/document.py`). pikepdf opens the file. It repairs
damaged cross-reference tables and decrypts RC4 and AES files, using an
empty password or the one given on the command line. pdfminer parses the
result. Before a page is drawn, `has_vector_graphics` looks through its
content streams, the forms they use, its Type 3 font glyphs and its
pattern streams for a path-painting operator. A page that paints no path
is skipped.

**2. Drawing the page** (`read/interpreter.py`, `read/fonts.py`, `read/tokenizer.py`). Every
operator is carried out with its graphics state: transformations, clipping
paths, colour spaces, forms, patterns, shadings, inline images and text.
The result is a record of every path (with its colours, line width, clip
and the form it came from) and of every glyph run (with its position,
size and angle). `read/tokenizer.py` streams very large content streams without
holding their tokens in memory. `read/fonts.py` gives glyph widths and Unicode
values, including from broken ToUnicode maps and Type 3 fonts.

**3. Normalising the drawing** (`normalise/stage.py`). The same thing can be drawn
in many ways. These steps rewrite each variant into one form, so that the
analysis meets each thing one way. They run in the order of the list
`NORMALISERS`:

```mermaid
flowchart LR
    a[drop_clipped_texts] --> b[drop_repeated_texts] --> c[drop_hidden_glyphs] --> d[drop_hidden_paths]
    d --> d2[drop_text_halos] --> e[strip_discs] --> f[break_marks] --> g[outlined_text] --> h[fill_stroke]
    h --> i[words] --> i2[fractions] --> j[billions] --> k[vector_minus]
```

Hidden text and paths are found by `normalise/occlusion.py` (text painted over by a
white box, or clipped out of view). Axis-break wiggles are found by `scales.py`.
Glyphs drawn as filled outlines are read by `normalise/outlined_text/`: numbers
are recognised by their shape, and unread words are kept as blobs, which
can still serve as category or legend labels. Glyph runs become words in
`normalise/words.py`; numbers partly drawn as paths (stacked fractions, minus
signs drawn as dashes, dates split by dashes) are joined in
`normalise/drawn_numbers.py`; fill and stroke drawn separately are paired in
`normalise/fill_stroke.py`; discs drawn as fans or pixels are rebuilt in
`normalise/discs.py`. Values are parsed from strings in `parse.py`.

**4. Finding axes** (`axes/`). Several detectors run in order, each seeing the
axes found before it: tick marks, panels, category brackets, axis lines
without ticks, and log axes. `text/tick_labels.py` pairs ticks with their labels and
`scales.py` fits the labels into a map (linear, log, dates, durations,
categories or broken axes; other function scales: `funcscales.py`). See `axes/README.md`.

**5. Building graphs** (`graphs/`). x and y axes are paired into plot boxes.
The pairing handles axes meeting at corners, axes crossing inside the
plot, stacked panels, rows of panels, two scales on one plot and small
multiples. Things that only look like graphs are then dropped by
`graphs/nongraphs.py`: tables, pages of text and the boxes of filled-in forms.
`text/titles.py` finds each graph's title and figure caption. See
`graphs/README.md`.  Polar plots, radar charts and ternary plots, which have
no x and y axes, are found apart (`graphs/radial.py`): their grid rings,
spokes or triangle and labels; the markers inside them are taken from the
page's symbols, and they give their rows themselves (angle and radius,
category and value, or three components) once the other graphs are done.

**6. Finding marker symbols** (`marks/symbols.py`, `marks/fragments.py`, `marks/image_marks.py`).
Closed subpaths are classified (`shapes.py`) as circles, squares, triangles, diamonds or
polygons. Crossing strokes are classified as plus signs, crosses and
asterisks, and ZapfDingbats glyphs as their shapes. Markers flattened into
fragments are rebuilt; markers drawn as tiny images are read. The steps
run as the named rules of `FIND_RULES` (`rules.py`). Then the rules of
`GRAPH_RULES` drop what is no data point once the graphs are known
(`marks/filters/`).

```mermaid
flowchart LR
    subgraph FIND_RULES
        f1[find_symbols] --> f2[drop_lone_turned] --> f3[rebuild_fragmented_circles] --> f4[drop_rebuilt_outside]
        f4 --> f5[drop_painted_over] --> f6[drop_highlight_boxes] --> f7[drop_marker_faces] --> f7h[drop_marker_halos] --> f8[drop_outline_rings]
        f8 --> f9[drop_hidden_dots] --> f10[drop_covered_bits] --> f11[drop_specks] --> f12[drop_arrowheads] --> f13[add_image_symbols]
    end
    subgraph GRAPH_RULES
        g1[drop_plot_backgrounds] --> g2[drop_unread_name_letters] --> g3[drop_corner_ticks] --> g4[drop_symbols_in_prose]
        g4 --> g5[drop_box_dashes] --> g6[drop_rule_joints] --> g7[drop_pattern_dashes] --> g8[add_dash_markers]
        g8 --> g8b[add_stroke_markers] --> g8d[mark_line_rectangles] --> g8c[add_text_markers] --> g9[drop_foreign_crowds] --> g10[mark_legend_frames] --> g11[fill_circles_under_dots] --> g12[merge_crossed_squares] --> g13[drop_diagram_icons] --> g14[drop_far_symbols]
    end
    FIND_RULES --> GRAPH_RULES
```

With `--debug` (or `PDFPOINTS_RULE_STATS=1`) each rule reports how many
symbols it dropped, added and changed, and the rules skipped because
something they need is missing (`needs=`: no triangles for the arrowhead
filter, no pictures used as markers, ...). `PDFPOINTS_TRACE=x,y` follows every
symbol near one point through the rules.

**7. Charts without markers** (`charts/`). A graph without markers is read
from its drawing: bars (including stacked, floating, rounded and outlined
bars), the vertices of its lines, box plots and violins, stems and stacked
areas. `text/grouplabels.py` names groups of bars from a second row of labels.
Heat maps are read against their colour bars by `charts/colourbar.py`. See
`charts/README.md`. The kinds of chart are tried as the named steps of
`charts/assemble.py`'s `CHART_STEPS`.

**8. Naming and labelling** (`naming/legend/`, `naming/datalabels.py`, `graphs/twin_axes.py`,
`charts/errbars.py`). Legends name the series. Legend keys are found next to
their labels, including line samples and colour patches, and every symbol
is named by the key of its shape and colour. Data labels (the short text
printed beside a point) are attached to their points. On graphs with a
scale on both sides, each series is mapped through the scale it belongs
to (or each category, when the categories are named by the scales'
titles). With `--errbars`, error bars are found and their ends reported.
These run as the named steps of `NAMING_STEPS` (`stages/naming.py`: `swatches`,
`past_caption`, `page_legend`, `end_names`, `data_labels`, `value_column`,
`series_namer`, `twin_axes`, `error_bars`, `heatmap_values`, `bar_lists`);
`--debug` reports each step's change to the page's symbols.

**9. Rows and output** (`output/rows.py`, `output/meta.py`, `cli.py`). Each point is mapped
through its graph's axes and written with the significant digits its
position justifies. Each row is a `rows.Row`, read like a dict: the
usual columns in slots, empty optional columns left out (the CSV writes
"" for them). The rows are sorted by graph and x. Graphs are
numbered 1, 2, 3, … counting only those that have points. Each page's
rows go to a spill file as the page ends (`output/spill.py`; all but the
last page's), and the CSV is written from them at the end, its optional
columns from what all the pages used. The `-meta`
file holds one record per graph: title, figure, caption, drawing program,
number of points and tick range. `producers/recorded.py` and `producers/styles.py`
name the program that drew each graph, and `producers/profiles.py` brings in what
pdf-habits.sh measured of the program that wrote its PDF.

## The page model

All facts found about a page are kept in one object, `page.Page`, which is
passed to every step as `page=`. It holds:

- the drawing (`page.drawn`) and whether and how the page was turned;
- the spatial indexes built once and shared by the steps (`page.index`, `spatial.PageIndex`);
- the parts catalogue (`parts.parts_of(page)`): rectangles, heat-map tiles, light blocks and frames, each given its role once;
- the facts each stage finds, kept together in a typed, slotted object per stage: `page.text_facts` (minus signs drawn as paths, boxes hiding text, category-label candidates, subscripts ...), `page.axis_facts` (axis lines without labels, dark lines), `page.graph_facts` (graph boxes, axes, label size, chart frames) and `page.symbol_facts` (arrows).

Command-line settings that change how markers are read live in
`context.SETTINGS`.

## The files

The modules are grouped by stage, one subpackage each; what every stage
shares stays at the top of the package:

| Package | Holds |
|---|---|
| `read/` | Opening the PDF and drawing a page: `document`, `tokenizer`, `interpreter`, `fonts`; pictures read as pixels and colour strips (`images`); `memory`; `page_cache`, drawn pages kept for running the same PDFs again (`PDFPOINTS_PAGE_CACHE`). |
| `producers/` | The programs that write PDFs: what the file records (`recorded`), a guess from the drawing style (`styles`), and the producer profiles measured by pdf-habits.sh (`profiles`, `pdf-habits.json`): accuracy, invisible copies, point loss. |
| `text/` | Text items and words (`items`), tick labels (`labels`), glyph outlines read as text (`outlined_text/`: the stage, with `glyphs`, `words`, `digits`, `blobs`, and `records`, the parts, glyphs and readings they pass), titles and captions (`titles`), group labels (`grouplabels`), and the normalisation stage (`normalise`, with `occlusion`). |
| `axes/` | Finding axes (see `axes/README.md`). |
| `graphs/` | Building graphs from axes, rejecting non-graphs (`nongraphs`), two scales (`twin_axes`) (see `graphs/README.md`). |
| `marks/` | Marker symbols (`symbols`), fragments, image markers, and the filters the symbol rules run (`marks/filters/`). |
| `charts/` | Bars, lines, box plots, stems, areas, heat maps (`colourbar`), error bars (`errbars`) (see `charts/README.md`). |
| `naming/` | Legends and series names (`legend/`: `keys`, `swatches`, `page`, `namer`; line legends are read with the lines: `charts/line_legend`), names at a series' end (`endnames`), lists naming bars (`barlist`), data labels (`datalabels`). |
| `output/` | The CSV rows (`rows`), the `-meta` records (`meta`), the JSON document (`jsonout`) and the rows held page by page (`spill`). |
| (top) | `cli`, `pipeline`, `options`, `stages`, `thresholds`, and the shared `geometry`, `spatial`, `colours`, `context`, `model`, `page`, `parts`, `rules`, `scales`, `funcscales`. |

### Running the program

| File | What it does |
|---|---|
| `__init__.py` | The package description: the method in detail, and `extract`. |
| `__main__.py` | `python3 -m pdfpoints`: runs `cli.main`. |
| `cli.py` | Argument parsing (its `--help` text equals the usage block of the top-level README), the CSV and `-meta` output, warnings, `PDFPOINTS_SET` threshold overrides and the `PDFPOINTS_WHY` record of why each graph exists. |
| `pipeline.py` | The pipeline itself: `extract` over the pages and `extract_page` for one page, which runs the stages below in order (their names are also re-exported here). (Bars and lines are added to graphs by `charts/assemble.py`.) |
| `options.py` | `Options`: what to report, from the command line. |
| `stages/setup.py` | Skipping scanned pages; the page turn (`page_turn`, `turn_matrix`). |
| `stages/text.py` | Reading the page's text (`read_page_text`): the normalisation stage, then the label candidates. |
| `stages/graphs.py` | Finding the page's graphs (`find_page_graphs`): axes found and checked, colour bars left out. |
| `stages/symbols.py` | Finding the marker symbols (`find_page_symbols`): the rule lists `FIND_RULES` and `GRAPH_RULES`. |
| `stages/titles.py` | Graph descriptions (`describe_graphs`), titles over panel pairs, captions shared along a row. |
| `stages/naming.py` | The naming steps `NAMING_STEPS`; points beyond a graph's caption dropped. |
| `stages/charts.py` | The chart rules `CHART_RULES`: bars and line vertices (`charts.assemble`), heat-map tiles, lone capped error bars, run as a rule chain over a `ChartContext`. |
| `stages/run.py` | `PageRun`: what each stage produces for one page (drawing, texts, graphs, the live symbols, legend, namer, rows), the naming steps' and the rule contexts' source. |
| `stages/report.py` | The record of why each graph exists (`why_lines`), axis titles for the meta file, graphs numbered across the document. |
| `context.py` | Command-line settings that change how markers are read (`SETTINGS`). |
| `page.py` | The page model: everything known about the page being analysed. |
| `shapes.py` | The shape of a subpath (circle, square, triangle, diamond, polygon, plus, cross, asterisk: `classify_subpath`), used by every layer that reads the drawing; discs drawn as fans of triangles redrawn as circles. |
| `scope.py` | Caches that live as long as a page (`PageCache`) or a document (`DocumentCache`), each emptied in one place (`forget_page`, `forget_document`). |
| `observe.py` | Developer instruments as observers of a page (`page.observers`, none in normal runs): the steps tell the symbols they add and drop and what they found; the role record listens. |
| `read/memory.py` | Running out of memory without being killed: a limit on the address space a little under the memory free at the start (or `--max-memory`), so that running out raises MemoryError, and a reserve given up so that `extract` can report the page and go on with the next. |
| `model.py` | The records that pass between the steps (paths, texts, symbols, axes, graphs, rows) and the keys each may carry; `PDFPOINTS_CHECK_MODEL=1` checks them. |
| `thresholds.py` | The program's thresholds as data: the catalogue behind `docs/THRESHOLDS.md` (`python3 -m pdfpoints.thresholds --markdown`) and the overrides of `PDFPOINTS_SET`. |
| `devtools/roles.py` | The role record: what each step decided each drawn item is, how sure, and by which step (only with `PDFPOINTS_ROLES`; three bytes an item, subpaths only where they differ). It watches each page as an observer (`observe.py`); no step reads it or knows of it. |
| `devtools/roles_report.py` | Summary of role files: items by role and level, items claimed for two roles, points on firm furniture, items nothing claims (`tests/roles.sh`). |
| `devtools/margins.py` | Developer tool, loaded only with `PDFPOINTS_MARGINS`: rewrites the modules as they load so that comparisons with thresholds record their margins, measured values and the pages' properties. |
| `devtools/margins_report.py` | Summaries of the margins files (ranges, scaling with page properties, pairs, routes or sizes of one source: exponents on res, scale, line width, text, marker, tick and plot size), `--verify`, the search for where a file's output changes (`tests/margins.sh`; `-k` named thresholds, `--scaled` with per-page forms), and `--verify-form`, a per-page form tried on copies of a chart drawn at other sizes. |
| `devtools/scaled.py` | Thresholds worked out page by page from other thresholds and the page's sizes, and orderings kept between thresholds (`PDFPOINTS_SCALED`, a developer tool for trying forms without editing code). |

### Reading the PDF

| File | What it does |
|---|---|
| `read/document.py` | Opening a file: repair, decryption, page list, the fast check for painted paths (`has_vector_graphics`); `forget_page`, which lets pdfminer's fonts and every page cache (`scope.py`: outlines, form tools, scratch content, axis lookups) go once a page is read. |
| `read/tokenizer.py` | A streaming tokenizer for content streams, for streams of tens of megabytes. |
| `read/tint.py` | Tint transforms of Separation colour spaces (exponential functions and the PostScript calculator's stack and arithmetic operators). |
| `read/interpreter.py` | Carries out a page's drawing operators: paths, clipping, colours, forms, patterns, shadings, images and text. It records every path and glyph run, ZapfDingbats markers, colour strips, pictures and image marks. |
| `read/fonts.py` | Glyph widths and Unicode values: simple, CID and Type 3 fonts, broken ToUnicode maps, standard glyph orders. |

### Normalising

| File | What it does |
|---|---|
| `normalise/stage.py` | The normalisation stage: the drawing rewritten into one standard form by the steps of `NORMALISERS`. |
| `normalise/occlusion.py` | What is hidden: text and glyph outlines painted over by a later opaque box or image, and text clipped out of view. |
| `normalise/words.py` | Glyph runs merged into words and labels: subscripts, superscripts, numbers split from words, wide gaps split. |
| `normalise/drawn_numbers.py` | Numbers partly drawn as paths: stacked fractions, minus signs drawn as dashes, dates split by dashes. |
| `normalise/fill_stroke.py` | A shape filled and stroked as two paths becomes one. |
| `normalise/discs.py` | Discs drawn as fans of triangles or as rows of pixels become filled circles. |
| `text/items.py` | The word pattern and `is_number`, used by every stage. |
| `parse.py` | Values parsed from strings, with no page or drawing: numbers (10^n, percentages, SI prefixes, units, '95-style years), quantities, durations, months and dates, pairs and ranges. |
| `normalise/outlined_text/` | Text drawn as filled glyph outlines: glyphs grouped into words, digits read by template in four reading directions, unread words kept as blobs. |
| `marks/fragments.py` | Markers flattened into clipped fragments, rebuilt into circles; points counted from overlapping translucent layers. |

### Finding axes and graphs

| File | What it does |
|---|---|
| `axes/` | Finding axes: tick marks, panels, brackets, tickless lines, legend-named categories, bare bar charts, log axes (see `axes/README.md`). |
| `text/labels.py` | Category labels (nominal axes) and labels shared by neighbouring axes. |
| `text/label_pieces.py` | Tick labels in pieces or run together: pieces of one label joined, one string of several labels cut at the ticks. |
| `text/tick_labels.py` | Numeric tick labels paired with their ticks, and labels set between the ticks that part categories. |
| `text/axis_notes.py` | Notes written once at a scale's end: powers of ten and offsets such as "×10^-9" or "+1e6" (axes and colour bars). |
| `text/label_values.py` | Tick label values read as one run: mixed-unit durations, month names with their years, two-digit years given their century. |
| `funcscales.py` | The function scales tried when neither a linear nor a log scale fits every label: sqrt, reciprocal, logit, probit, log1p, arcsine square root, atanh, asinh (and pseudo_log), Box-Cox, modulus and Yeo-Johnson (a parameter fitted), and those plugged in by habits (matplotlib's symlog), in one table (`FUNC_SCALES`); fits that read the labels alike are named by the simplest kind. |
| `scales.py` | Labels into a map: linear and log fits (failing both, a function scale: `funcscales.py`), months and years, durations, categories, broken axes; `map_value` reads a value through a map. |
| `graphs/` | Building graphs from axes (see `graphs/README.md`). |
| `graphs/nongraphs.py` | Rejecting "graphs" that are not graphs: running text, ruled tables, grids of numbers, boxes of filled-in forms. |
| `graphs/twin_axes.py` | Graphs with a scale on both sides: which series (or category) uses which scale. |
| `graphs/unread.py` | A numeric axis meeting at a plot's corner a row of ticks whose labels cannot be read: a graph whose unread axis reads NA, kept only for a scatter plot of more than four points. |
| `graphs/timeline.py` | Event timelines: a line with dated ticks not in proportion to the dates, one point per tick at its decimal-year date, named by the event over it; a graph found along the same line gives way. |
| `graphs/radial.py` | The charts with no x and y axes - polar plots, radar charts, ternary plots and parallel coordinates - found apart from the graphs of axes (`find_radial`), and the symbols they take. |
| `graphs/radial_common.py`, `graphs/polar.py`, `graphs/ternary.py`, `graphs/parallel.py` | Their shared records (`Chart`, `Ring`) and the finder of each kind. |
| `graphs/radial_rows.py` | Their output: data lines, wedges and parallel lines read into rows, named by their legend; each chart as a graph for the meta file. |
| `text/titles.py` | Graph titles and figure captions, for the `-meta` file. |
| `parts.py` | The catalogue of a page's graph parts (rectangles, heat-map tiles, light blocks, frames, the pieces of fill patterns), built once per page; the tile helpers that `charts/colourbar.py` shares (a tile's place, its neighbours, its point) and `untiled` (the paths less the tiles, pattern pieces and paths outlining several boxes as bands). |

### Finding data points

| File | What it does |
|---|---|
| `marks/symbols.py` | Marker symbols drawn as vector paths: the shape classifier, crossing strokes as plus signs and crosses, asterisks, fills merged with their outlines. |
| `rules.py` | The symbol filter chain as a list of named rules, with the per-rule statistics and the trace; and `Step`, the name, function and reason of one step of the other ordered lists (axis detectors, graph steps, chart steps, naming steps). |
| `marks/filters/` | The filters the rules run (see `marks/filters/README.md`). |
| `marks/image_marks.py` | Markers drawn as small images. |
| `marks/text_markers.py` | Markers set as text: one marker character (×, ●, □ ...) at each point, three or more in a graph (graph rule `add_text_markers`). Capital X on grid points (`_grid_letters`). |
| `marks/stroke_markers.py` | Markers drawn as one short stroke ("|", "_") at the vertices of a line of their colour (graph rule `add_stroke_markers`), and oblong boxes on a line's vertices marked markers (graph rule `mark_line_rectangles`). |
| `charts/` | Bars, lines, box plots, stems and stacked areas (see `charts/README.md`). |
| `text/grouplabels.py` | A second row of x labels naming groups of bars; categories that stand for sets of groups; axes that name only every k-th bar. |
| `charts/colourbar.py` | Colour bars found and read: the value a colour stands for. |
| `charts/heat_tiles.py` | Heat maps: tiles (or pictures) coloured by a value read off a colour bar. |
| `charts/errbars.py` | Error bars (`--errbars`), and capped bars drawn without a marker. |
| `naming/legend/` | Legends: keys with their labels, colour patches, line samples, and the naming of every symbol's series. |
| `naming/datalabels.py` | Data labels: the short text set beside a point. |
| `naming/endnames.py` | Marker series with no legend named by a description beside one end. |
| `naming/barlist.py` | Bars labelled by a framed list of "<category value> <name>" lines in (about) their colours. |

### Output

| File | What it does |
|---|---|
| `output/rows.py` | `make_rows`: each reported symbol mapped through its graph's axes into a row, with the digits its position justifies, in order along x. |
| `output/row_record.py` | The output row (`Row`: slots, read like a dict) and a symbol's reported size. |
| `output/row_values.py` | A row's values worked out from its point and graph: exponent form, ranges written min,max, offsets, uncertainties, category values between numeric labels, error bar ends, the sort key along x. |
| `output/box_slots.py` | Series names for box plots dodged by series. |
| `output/meta.py` | The records of the `-meta` file, one per graph. |
| `output/spill.py` | A document's rows held page by page: each page's written to a temporary file as it ends (`RowStore`), the optional columns they use gathered as they go (`ColumnUse`). |
| `colours.py` | The nearest CSS colour name for an RGB colour. |

### The programs that write PDFs (`producers/`)

| File | What it does |
|---|---|
| `producers/__init__.py` | The pipeline steps that use a producer profile: `merge_invisible_copies` (wkhtmltopdf's transparent marker copies), `graph_profile`, `resolution` (the step a value's digits are based on), `warn_point_loss`. |
| `producers/recorded.py` | Which program drew a graph, from what the PDF records (Creator, Producer, XMP, /PTEX.InfoDict); the rounding of R's and matplotlib's writers (`tool_accuracy`). |
| `producers/styles.py` | A best guess at the program that drew a graph, from its drawing style (weights pdf-habits.sh proposes are applied from `guess_weights`). |
| `producers/profiles.py` | Producer profiles read from pdf-habits.json (`--producers FILE`, `PDFPOINTS_PRODUCERS`, else the file shipped here): the routes a Producer/Creator pair matches, their accuracy and habits. |
| `producers/pdf-habits.json` | The profiles shipped: pdf-habits.sh's measurements on Linux Mint 22 (98 routes used, 18 left out: rasters and failed measurements). |

### The habits of single programs (`producers/habits/`)

Rules written for one program's way of drawing live apart from the
analysis, which knows no program. Each module holds one program's rules
and an `install()` that plugs each into a plug point of the analysis (a
named list of steps, `rules.PlugPoint`, all in `rules.PLUG_POINTS`; `rules.plug`), just after a named step, tagged with the program; the
pipeline installs them on import. They still run on every page, whatever
program drew it. `PDFPOINTS_HABITS="-r,-excel.low_category_labels"` (a
developer switch) leaves habits out for one run; `rules.HABITS` lists those
plugged in.

| File | Habit | Plugged into |
|---|---|---|
| `producers/habits/spice.py` | numbers with bare SI prefixes ("200m" among "1n" labels) | `normalise.stage.NORMALISERS`, after `billions` |
| `producers/habits/r.py` | lattice panels sharing their column's and row's axes; facet strips trimmed off | `graphs.GRAPH_STEPS`, after `twin_graphs` |
| `producers/habits/matplotlib.py` | the symmetrical log scale (`symlog`) | `funcscales.FUNC_SCALES` |
| `producers/habits/gnuplot.py` | ticks mirrored on the opposite side among a second scale's | `axes.ticks.TICK_REREADS` |
| `producers/habits/excel.py` | category labels set low, at the foot of the y axis | `axes.build.CATEGORY_LABELS` |

### Shared helpers

| File | What it does |
|---|---|
| `geometry.py` | Bounding boxes (a subpath's worked out once: `subpath_bbox`; of points: `bbox_of`; of boxes: `union_box`; `width`, `height`, `mid_x`, `mid_y`), tolerances (`tolerance(pt, frac, span)`), single straight strokes (`single_line`), Bezier flattening, axis-aligned segments and rectangles, areas, distances, frame rotations. |
| `model.py` (axes) | An axis is one of two kinds for mypy: `ScaleAxis` (a scale map, ticks with numbers) or `CategoryAxis` (a nominal map, ticks with names); `Axis` is either, `AnyAxis` the record at run time. Build one with `new_axis`, copy one with `axis_copy`, narrow one with `as_scale` / `as_category`. |
| `spatial.py` | Spatial indexes and grouping: grids of boxes and points, sorted indexes, disjoint sets, the page's shared indexes. |

## How the modules depend on each other

The arrows point from a module to the modules it imports. The diagram
leaves out `pipeline.py`, which calls nearly every stage. It also leaves out
the helpers used everywhere (`geometry.py`, `spatial.py`, `model.py`,
`page.py`, `context.py`, `colours.py`, `text/items.py`, `parse.py`).

```mermaid
flowchart TD
    cli --> pipeline
    document --> tools
    interpreter --> fonts & tokenizer & colourbar & image_marks & tools
    normalise --> occlusion & outlined_text & fragments & scales & symbols
    outlined_text --> occlusion & symbols
    axes --> labels & scales & parts
    labels --> scales
    graphs --> nongraphs & titles & scales
    nongraphs --> axes
    twin --> graphs
    filters --> graphs
    legend --> graphs & parts & symbols & fonts
    datalabels --> graphs & nongraphs & scales & symbols & titles
    colourbar --> image_marks & parts & scales
    rows --> charts & graphs & scales & symbols & tools & twin
    charts --> graphs & grouplabels & legend & parts
    meta --> scales
```

## Finding out why

- `--debug` reports each normaliser, detector, graph step and rule as it runs, and why graphs were dropped.
- `PDFPOINTS_WHY=FILE` writes one line per graph: the step that made it and, for each axis, the detector that made it, its kind of scale and its number of labels. The regression tests keep these records next to their expected outputs.
- `PDFPOINTS_TRACE=x,y[,r]` follows every symbol near one point through the rules.
- `PDFPOINTS_TRACEBACK=1` prints the traceback of a page that could not be analysed (with `PDFPOINTS_TYPEGUARD=1`, the call that broke an annotation), and goes on to the next page.
- `PDFPOINTS_HABITS="-tool,-tool.habit"` leaves the habits of a program, or one habit, out of a run (`producers/habits/`), to measure which files each habit changes.
- `PDFPOINTS_SET="name=value"` changes a threshold for one run (one that would break an ordering of `thresholds.ORDERINGS` is clamped to its partner, with a note); `tests/sensitivity.sh` uses it to show how far a threshold can move before a test case changes.
- `PDFPOINTS_ROLES=FILE` records, per page, the role each step gives each drawn item (grid line, frame, tick, tick label, axis title, legend key or label, colour bar, title, caption, data ...), how sure it was (guess, likely, firm, certain) and which step said so, with the items claimed for two roles and the points written on items firmly claimed as furniture (`roles.py`, a developer tool: recorded, never read, so the output is unchanged). `tests/roles.sh` runs it over PDFs and summarises (`roles_report.py`).
- `PDFPOINTS_SCALED="module._NAME=EXPR,module._A<module._B"` sets thresholds again on every page from an expression of numbers, other thresholds, `base` (its own value) and the page's sizes (`text`, `width`, `res`, `scale`, `tick`, `plot`, `marker`, `mindot`), and keeps orderings between thresholds (`scaled.py`, a developer tool); `PDFPOINTS_SCALED_LOG=FILE` writes each page's sizes and the values set. `margins_report --verify-form` and `--verify --scaled` use it.
- `PDFPOINTS_MARGINS=FILE` records, per page, how far each threshold could move before a decision it takes flips, the values it is compared with, and the page's properties (`margins.py`, a developer tool; the run is several times slower, its output unchanged). `tests/margins.sh` runs it over PDFs and summarises (`margins_report.py`); `--verify` also searches where the output itself changes.
