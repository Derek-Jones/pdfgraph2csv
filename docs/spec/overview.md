# pdfgraph2csv specification — Overview: purpose, deliverables, command line, output files, the pipeline

Part of the specification; the contents are in [../SPECIFICATION.md](../SPECIFICATION.md).

## 1. Purpose and scope

Given a PDF file, find every graph (x and y axes with numbered or labelled
tick marks) drawn with vector graphics, find the data points drawn in it
(marker symbols, or bar tops / line vertices when there are no markers),
and write the data coordinates of every point as CSV.

**What a graph is** (the user's specification): a graph often contains
two axis lines (which may be implicitly formed by block fill within the
interior of the graph), some form of tick mark or tick lines and
associated label values, and small symbols representing data points
(there may be small text labels associated with some points).  A graph
may contain text describing some characteristics of the data points,
which may be enclosed by a border; such text is not counted against the
words allowed inside a graph.  It holds
little running text: a "graph" whose plot area holds more than
`--max-words` (default 20) words of running text is a page of text, and
one whose two category axes enclose text in at least half of their cells
is a table (section 10).

**In scope**

* Scatter plots, line plots with markers, bar charts, histograms, line
  charts without markers, stem plots, box plots (vertical boxes: five
  points per box, and their outlier markers).
* Any number of graphs per page and per file; multi-page files.
* Graphs embedded in documents (LaTeX `\includegraphics`, Word, InDesign),
  graphs that are the whole file (written by R, matplotlib, ...).
* Linear, logarithmic, category (nominal), date/month and broken axes;
  symlog, logit, probit (normal probability), square-root and reciprocal
  axes (section 9.3).
* Axes whose tick values fit no scale (1, 3, 4, 20, 25, 90 a step apart;
  releases of a program): see the guiding principles.
* Graphs turned by 90 degrees on the page.
* Text drawn as fonts or as filled glyph outlines.
* Encrypted and damaged files that qpdf can repair.

**Out of scope**

* Raster graphs (JPEG/PNG images) — ignored.
* 3-dimensional graphs — not required; must not hang or crash (a file with
  two 3-D cubes must finish in about a second and report no graphs).
* Pie charts, maps, contour maps. (Heat maps of tiles are read: the user
  asked for them, Maj-Petr_PhD-077; section 12.2; and hexbin plots.
  Polar, radar, ternary and parallel-coordinates charts are read: section
  10.3; Marimekko and variable-width bars, ridgeline plots: section 12.
  Step lines and outlined histograms give one point per step or bin;
  censor ticks on survival curves, rug and event plots, forest plots,
  violins standing or lying, and polar bars are read too.)

**Guiding principles** (they came from the user's instructions and from
experience):

* Every detected data point is reported, duplicates included, graph by
  graph and in increasing order of x within a graph (the user asked for
  this order). Points whose values lie beyond the visible axis range (clipped
  out of view) are still reported.
* No output at all when there are no points (no CSV header, no output file).
* One bad page or one bad stream must not lose the rest of the file.
* Tick values that fit no known scale are not forced onto one (the user's
  rule, 2026-12-27). They are names where every tick has a name of its own
  or every point stands at a tick; else, the numbers rising or falling from
  tick to tick, the stretch between two adjacent ticks is divided evenly, so
  that a point midway between the ticks 20 and 50 is at 35. One label off
  the scale among four or more is a misread label: the scale stays, with a
  warning (section 9, "No scale at all").
* A graph with markers reports its markers and not the lines among them,
  which join or fit them. Exceptions are the lines that are data of their
  own: those a legend names, and, on a graph with a y scale on each side
  whose markers are all in the colour one scale is written in, the curves in
  the colour of the other scale, read on that scale (220222_2-166; section
  12, where the rest are given).
* The coordinates must be as accurate as the PDF's own numbers allow
  (section 16).
* Decisions are made relative to the size of the things involved (font
  size, marker size, tick length), not absolute distances, so that the same
  rules work at any scale.


## 2. Deliverables

```
pdfgraph2csv/
  pdfgraph2csv.py          command-line wrapper (run this); puts its own
                           directory on sys.path and calls the package's main()
  <package>/               the implementation, one module per step (section 5)
  requirements.txt         pikepdf>=8, pdfminer.six>=20231228, fonttools>=4,
                           python-dateutil>=2.8
  README.md                user documentation (owned by the user: do not
                           rewrite it; only correct statements your changes
                           make false, and say which)
  docs/DESIGN.md           pipeline, modules, record formats, rules
  docs/PACKAGES.md         packages that could replace hand-written parts
  tests/README.md          the regression tests: running them, what each test
                           PDF exercises (a row per PDF), adding a case
                           (owned by the user, like README.md)
  tests/run_tests.sh       the regression runner: bash only (section 19)
  tests/make_*.py          Python generators of the synthetic test PDFs
  tests/data/              test PDFs, expected CSVs, true-value CSVs
```

* Language: Python 3.9+. The user asked for these packages to be used:
  **pikepdf** (qpdf: open, repair, decrypt, decode), **pdfminer.six**
  (content-stream interpreter, fonts, CMaps, standard-14 metrics),
  **fontTools** (Adobe Glyph List for glyph names), **python-dateutil**
  (month names, dates). Nothing else at run time. (Pillow and matplotlib
  may be used by test generators only.)
* The package must be importable: `from <package> import extract;
  rows = extract("plot.pdf")` returns a list of dicts, one per point, and
  `python3 -m <package> plot.pdf` works.
* Code: one major component per module, every module and function with a
  docstring saying what it does and why; lower layers never import higher
  ones.
* Deliver the program as a `.tgz` that unpacks to a `pdfgraph2csv/`
  directory, and verify the regression suite passes from a fresh unpack.


## 3. Command-line interface

```
python3 pdfgraph2csv.py FILE.pdf [options]
```

| Option | Meaning |
|---|---|
| (no `-o`) | a CSV file of its own for each graph with data points, named `INPUT_PAGE_GRAPH.csv`: INPUT the input's file name without `.pdf`, PAGE the page number, GRAPH the graph's count among the graphs with points on that page (1, 2, ...). Each file has its own header and only the columns its rows need; the `graph` column holds the same number (counted on each page; it was counted through the document until the user asked for this). Nothing on stdout. Replaced the single CSV of every graph (and the `--individual` option) at the user's request. |
| `-o FILE`, `--output FILE` | write what the per-graph CSV files would hold to FILE instead, one after another, each with its header; no per-graph files. The file is created only when points are found. |
| `--dir DIR` | write every CSV file generated to directory DIR (made if missing): the per-graph files, the `-o` file and the `-meta` file, their names taken as relative to DIR; with `--json` and no `-o`, the document goes to DIR/INPUT.json (the input's file name with `.pdf` replaced by `.json`), not stdout. Added at the user's request. |
| `--add-axis AXIS LOWER,UPPER` | the values at the two ends of an axis (x or y) drawn without tick labels: a linear scale in every plot without that axis (`axes/added.py`); may be given for each axis. |
| `--namecol` | name the `x_coord` and `y_coord` columns after the graph's x and y axis descriptions (its axis titles: the words beside the axis beyond its tick labels, centred on it within 25% of its length, at most 1.5 times as long, 12 words at most, not a figure caption and not nearer another graph - the graph measured with its own axes' labels, another graph only on a side where it has an axis: diss_finalfinal-067's "CWE-664" and "N/ A" between two plots; for a facet grid, of the whole grid; for a lattice of described panels, its shared y description and no x name), `x_coord` / `y_coord` where there is none; a header of column names before each graph's rows. A name is the description's first four words once small words are left out ("the", "of", "a", "per", ...; any case: "Installs per year (thousands)" gives "Installs year (thousands)"; the user asked for this; a word broken after a slash, "N/ A", is one word). For a graph with a scale on both sides the y name is the left (first) scale's; the `axis` column says which scale each value is read against. Added at the user's request. |
| `-meta FILE`, `--meta FILE` | also write the per-graph meta CSV (section 4.2); created only when graphs are found. Both the single-dash and double-dash spellings must work. |
| `--meta-only` | write only the -meta file: no CSV of data points. Needs `-meta FILE`; cannot be given with `-o`. |
| `--pages LIST` | comma-separated page numbers (1-based). Graph numbers count from the first graph with points on the selected pages. |
| `--inside-only` | report only symbols inside the plot rectangle (drops legend keys). |
| `--exclude-legend` | do not report the marker symbols of legend keys. |
| `--glyph-centre {marker,bbox}` | data point of a ZapfDingbats marker: R's convention (0.396, 0.347) em (default) or the glyph's box centre. |
| `--max-symbol-frac F` | largest marker size as a fraction of the plot's smaller side (default 0.1). |
| `--rotation` | add a `rotation` column (0, 90, -90, 180). |
| `--sizesymbol` | add a `symbol_size` column: the size of each point's marker in PDF points (1/72 inch). Added at the user's request. |
| `--digits N` | fixed number of significant digits (1..17) for numbers; default: as many as the accuracy of the program that drew the graph justifies when it is recorded and known, else the PDF's precision (section 16). |
| `--internal` | add `pdf_x`, `pdf_y` columns (marker centre in page coordinates); with `--json`, the fields tagged [internal] in docs/json-output.txt as well. |
| `--json` | write one JSON document (docs/json-output.txt, schema docs/output.schema.json) instead of the CSV files, one document for the PDF: to `-o FILE`, `DIR/INPUT.json` with `--dir`, else standard output. Its points are the CSV's rows, with the same digits, as column arrays (a column whose values are all the same written as that one value), beside each graph's description, axes, legend and counts; pages without a graph, or whose graphs gave no points, are not listed. The run time is `extractor.processing_time` (seconds). Cannot be given with `--meta-only`. Added at the user's request. A lattice, one CSV file, is one record a panel, each with its own axes and points and the same `lattice` (`output/jsonout._rows_of_panels`; the user, 2026-12-30). |
| `--errbars` | add `x_low,x_high,y_low,y_high` columns: the ends of each point's error bars (section 12.1). |
| (colour bars) | always: a graded grey or colour scale (a colour bar) beside a graph adds a column, after `y_coord`, of the value each point's (marker's or heat-map tile's) colour stands for on it, named after the scale; the meta file gains `value_name` (sections 12.2, 12.3). Once the `--heatmap` option; made the default, and the option removed, at the user's request. |
| `--max-words N` | the most words of running text a graph's plot area may hold (default 20; section 10). Added at the user's request. |
| `--integer AXIS` | round the values of axis `x` or `y` (may be given twice) to whole numbers: data that can only be integers (counts) drawn with a little jitter. Category labels are left alone. Added at the user's request. |
| `--log AXIS` | the scale of axis `x` or `y` (may be given twice) is logarithmic, on every page read (`--pages` limits it). Two labels, 1 and 10 say, fit a linear and a log scale alike and are read as linear, unless the page shows a log scale: minor ticks at 2, 3 ... 9, labels written 10^k, a description saying "log" (section 4). With the option, every axis named whose labels fit a log scale is read as one; an axis they do not fit (three labels evenly spaced, a 0) keeps its scale, with a warning. Added at the user's request. |
| `--password PW` | user or owner password of an encrypted file. |
| `--max-memory MB` | use at most MB megabytes of address space; default: what is in use at the start plus 90% of the memory free then; 0: no limit. A page that runs out is reported (`warning: page N ran out of memory and was skipped`) and the next page is read. Added at the user's request. |
| `-j N`, `--jobs N` | read the pages in N processes at once (default 1; 0: one per processor). The output is the same as from one process: files, meta records, JSON, warnings and the record of why each graph exists all in page order (the rows of pages that end early wait in the spill file, `output/spill.py`). With `--debug`, or a developer instrument that writes one record of the run (`PDFPOINTS_ROLES`, `PDFPOINTS_MARGINS`, `PDFPOINTS_SCALED`, `PDFPOINTS_SCALED_LOG`, `PDFPOINTS_RULE_STATS`, `PDFPOINTS_TRACE`), the pages are read in one process. See "Pages read in several processes" below. Added at the user's request. |
| `--progress` | before each page is processed, print to standard output "page N: S.S s": its number and the seconds, to one decimal, since processing of the PDF began (opening and repairing the file included). Added at the user's request. |
| `--value-name NAME` | series name of a column of numbers printed beside a horizontal bar chart's categories, one per category (section 12); default: the text just over the column, else none. Added at the user's request (2028-36058-001-007: mean_stereo_valence). |
| `--debug` | print axis candidates, graph boxes, titles, legends, and where a graph's points and its legend differ, to stderr. |
| `--decimal-comma` | read a comma in a number as the decimal point, dots then separating thousands ("4,5" is 4.5, "1.234,5" is 1234.5); by default a comma separates thousands ("2,000", "1,000,000"). Added at the user's request (`--decimal_comma` is accepted too). |

`--help` prints the usage text of README.md word for word (written out in
`cli.HELP`, not laid out by argparse, whose layout varies with the Python
version and terminal width); `tests/run_tests.sh` checks the two agree.

**Exit status**: 0 on success (including "no graphs found"); 1 on a fatal
error (message `error: ...` on stderr); 2 for usage errors.

**Messages** (stderr; exact wording is tested):

| Situation | Message |
|---|---|
| no graph found | `No vector graphics found` (no "warning:" before it, at the user's request) |
| no graph found, or a graph without that scale: an axis whose numbers (three or more) all read as one character over and over, e.g. a font that has lost its digits | `warning: page N: numeric axis values read as all zeroes`, or `... read as all "8"`; no `No vector graphics found` with it |
| graphs found, no points | `warning: page N: graphs found, but no data points in them` (`pages N, M:` for several) |
| a picture in a plot | `warning: page N graph G: an image covers P% of the plot, most likely multiple data points merged as an image (rasterised); they are not read.  The other data points, using vector graphics, are read`, or for smaller pictures that together cover a fifth of it or more, two or more (Modern_Directional_Statistics-054's tiles), `warning: page N graph G: K images cover P% of the plot, most likely multiple data points merged as images (rasterised); they are not read.  The other data points, using vector graphics, are read` (`page N, a graph with no points:` when the graph gives none, the last sentence left out). A picture covering a fifth of a plot or more, half of it or more inside the plot box grown by 5%; not one read as a heat map (filling 90% of the plot), nor one of a single value throughout (its decoded samples all alike, not a JPEG, up to 4 MB: boxer 45's black stencil under the plot). Asked for by the user: matplotlib's `rasterized=True` (mpl-rasterised) |
| not a PDF | `error: not a PDF file` |
| beyond repair | `error: the file is damaged beyond repair (<qpdf reason>)` |
| encrypted, no/empty password fails | `error: the file is encrypted and needs a password (use --password)` |
| wrong password | `error: the password is not correct for this file` |
| corrupt stream skipped | `warning: a corrupt <Filter> stream was skipped (<qpdf reason>)` e.g. `ASCII85Decode` |
| a page failed (a bug) | `warning: page N could not be analysed (<ExceptionType>: <message>)`; with `PDFPOINTS_TRACEBACK=1` set, `page N:` and the traceback follow at once (the other pages are still read; `--debug` stops at the first) |
| a page ran out of memory | `warning: page N ran out of memory and was skipped` (printed at once, not with the other warnings at the end; the next page is tried) |
| a page-reading process stopped (`--jobs`) | `warning: page N was skipped: the process reading it stopped (killed by the system - out of memory? - or crashed)` (with the other warnings at the end; the other pages are read) |
| out of memory reading the file | `error: out of memory reading <file>` |
| huge content | `note: page N has M MB of drawing instructions; this may take a minute or two` (when the page's content exceeds 15 MB) |

Each warning is printed once. Output piped into `head` must not produce a
traceback (handle BrokenPipeError).

**Running out of memory** (`read/memory.py`, at the user's request). On Linux a
process that uses up the memory is usually killed by the kernel with no
report. So the address space is limited (`RLIMIT_AS`) to what is in use at
the start plus 90% of the memory free then (RAM and swap, or what a
container's control group still allows, whichever is less); `--max-memory
MB` sets the limit instead, and `--max-memory 0` sets none. A lower limit
already in force (`ulimit -v`) is kept. An allocation past the limit raises
MemoryError: the page is abandoned, a 16 MB reserve held for the purpose is
given up so that the report can be made, the page's data is freed, the page
number is printed at once and the next page is read (`info
["out_of_memory"]` lists the pages skipped). Code that turns a broken
file's errors into warnings (fonts, streams, operators) lets MemoryError
pass: the interpreter's per-operator handler made a page that ran out fail
operator after operator, four minutes instead of two seconds
(out-of-memory-two-pages). Where no limit can be set (Windows), MemoryError
is still caught the same way.

**Pages read in several processes** (`--jobs N`, `parallel.py` and
`pipeline.read_pages_apart`, at the user's request). Graphs are numbered
from 1 on each page, so no page depends on another and pages can be read
side by side. Each process is started afresh ("spawn", on every system)
and opens the file itself; it is given the main process's settings
(`context.SETTINGS`), producer profiles and `PDFPOINTS_SET` thresholds.
A page writes only to its own part of the run's record (`RunInfo.page_part`),
which the main process merges in page order (`RunInfo.merge`), with the
page's new warnings; one process works the same way (`extract_pages`), so
the two give the same record. At most N pages are given out at once, so
when a process stops (the kernel's out-of-memory killer, a crash) the
pages it may have been reading are known: each is read again alone, and
one whose process stops again is a warning and skipped. Without
`--max-memory` each process's address space is limited to what it uses at
the start plus its share (1/N) of 90% of the memory free; `--max-memory
MB` limits each process to MB. `--progress` prints a page as it is given
out. The drawn-page cache (`read/page_cache.py`) is written whole or not
at all (a temporary file renamed), and a temporary file is removed as
left behind only when an hour old, so processes may share it.
`extractor.peak_memory_mb` in the JSON is the largest process's peak (of
this program's processes, not of the program that started it).
Developer instruments and `--debug` keep one process (see `--jobs`).


## 4. Output files

### 4.1 Points CSV

Columns, in this order:

```
page,graph,symbol,series,legend_key,x_coord,y_coord,color,color_hex
```
plus, after `y_coord`, `z_coord` when a graph is a ternary plot (the
left side's component: section 10.3), `y_base` when a graph is a
stacked area chart (the bottom of each point's band: its own share is
`y_coord` - `y_base`; section 12), plus a colour-bar value column when a
point (a heat map's tile or a coloured marker) has a value (named after
the bar, else `value`; sections 12.2-12.3), plus `label` when some point has a data label, plus `axis` when a graph
has two scales, plus
`x_coord_low,x_coord_high,y_coord_low,y_coord_high` when an axis takes its
tick positions from its label centres, plus `x_low,x_high,y_low,y_high`
with `--errbars` (before `rotation`), plus `rotation` with `--rotation`,
plus `symbol_size` with `--sizesymbol`, plus `pdf_x,pdf_y` with `--internal`.

* `page` — 1-based page number.
* `graph` — graph number: the graphs that have points in the CSV, counted
  1, 2, 3 … through the whole document in reading order: pages in order;
  on a page, rows of graphs top to bottom (graphs whose vertical extents
  mostly overlap share a row), left to right within a row. A graph found
  but giving no points takes no number (Statistical_Test_Coverage_for_Linux,
  before its pages 6, 8 and 11 gave points: the CSV's graphs were 2, 4
  and 5). Debug output numbers every graph found.
* `symbol` — `filled-` or `open-` + shape for closed shapes (`circle`,
  `square`, `triangle`, `diamond`, `thin-diamond`, `polygon`, `rectangle`,
  `bowtie`, `hourglass`), or `plus`,
  `cross`, `asterisk`, `bar`, `stem`, `tick` (a value marked across a
  row of horizontal bars, 12), `box-min`, `box-q1`, `box-median`,
  `box-q3`, `box-max`, `line`, `tile` (heat maps, 12.2), `errorbar` (a
  capped error bar with no marker: its middle, 12.1), `area` (a stacked
  area chart's band, 12), `band-upper` and `band-lower` (a confidence
  band's edges, 12), `candle-high`, `candle-body`, `candle-low` (a
  candlestick chart's day, the body's y "min,max", 12), `ohlc-open`,
  `ohlc-high`, `ohlc-low`, `ohlc-close` (an OHLC chart's day, 12).  A
  ridgeline plot's corners are `line` points whose y is
  `"category,height"` (12).
* `series` — series name from a legend (section 13), else empty.
* `symbol_size` (`--sizesymbol`) — the marker's size in PDF points, for
  data shown by marker size (bubble charts): the diameter of a circle (an
  ellipse: the mean of its two diameters), the average edge length of a
  box ((width + height) / 2); other shapes give the mean of their bounding
  box's width and height (a diamond: its diagonals), crossing strokes and
  glyph markers the larger side of their box. Bars, stems and line
  vertices have no marker: a bar gives its width, a box's five points the
  box's width, a stem or a line vertex 0, a tick its length.
* `legend_key` — 1 if this symbol is itself a legend key, else 0.
* `value` — only when the output holds heat-map tiles: placed after
  `y_coord`, the value a tile's colour stands for on the graph's colour
  bar (section 12.2); empty for other points and for tiles without a bar.
* the top and right columns also hold what names a point's panel in a lattice:
  its strip, title or number, or its column's name, in the top one, its row's
  name or description in the right one (graphs.md, **Rows and columns named**).
* `x_group` — only when some point of the output has one (the user asked
  for tick marks labelled twice): placed after `x_coord`, the name of the
  group of bars the point belongs to, from a second row of x labels
  (section 12, **Groups of bars**); empty for other points.
* `x_top_group` — only when some point of the output has one: placed
  after the top column (`x_top_coord`), the group named over the facet
  strip of the point's panel (words over the first strip of each group of
  strips: s10664-022-10192-9-032's DM, MU, TI, XD); empty for other points.
* `x_coord`, `y_coord` — data values (section 16 for formatting). A
  segment of a floating stack of horizontal bars (section 12) has a range
  of x, written `"min,max"` in `x_coord` (its left and right ends, each
  with the digits of x; its share is max - min); when one end is zero,
  only the other is written (`12.5` for 0 to 12.5: the user asked for
  this). So is y for an upright bar standing on nothing in a chart whose
  bars none stands on the baseline, on a category axis (matplotlib's
  bar(bottom=...), section 12: `1,5` for a bar from 1 to 5). A category whose label names a range of values, on an axis whose
  labels all do (boxer 29, 32 and 45; the user asked for this), is
  written `"min,max"`: "30-39" `30,39`, "(2,4]" `2,4`, "[-Inf,0]"
  `-inf,0`, "< 29" `-inf,29`, "> 60" and "60+" `60,inf`, both ends always
  (an end at zero is kept). Letters after a number are its unit, and the
  numbers are written in it, as printed (the user asked for output in the
  units of the input: "0-75 um" `0,75`, gordon_cpu-014's "0-1 year"
  `0,1`); a label with no unit takes the one its axis's other labels
  share, however spelt (boxer 45's "425-2000" with "um" on a line of its
  own; gordon_cpu-014's ">4" after "3-4 years", `4,inf`). On an x
  axis whose labels pair their value with a second number
  in brackets (`50% (71)`) x is the value on the axis's scale and
  `x_coord_2` the bracketed number (`50` and `71`; the user asked for
  both, each in its own column since 2026-12-12): the bracketed numbers
  interpolated linearly between the two nearest
  labels (beyond the outer labels, on from the outer two) - an estimate
  for a point between labelled ticks (2604.19400v1-015: 55% gets 89,
  half-way between 71 and 107), with the digits the positions resolve on
  that scale. A horizontal bar with a value printed at its end
  (naming/barpairs.py: "5032 (166)") has x the printed number and
  `x_coord_2` the bracketed one (`5032`, `166`), when the measured x agrees with
  the printed number within 3% (or half a unit of its last digit, or
  0.5% of the axis's span - a bar of 0 measured -0.04); otherwise x is
  the measured value and `x_printed` the printed one (`5021.3`, `5032`,
  `166`; the user asked for this: phd-thesis-048). A bar of its row that takes the
  bracketed number has x that number, `166` (or the measured x and
  `x_printed` 166). A chart of rows of categories (a category y axis) with a
  numeric scale along the bottom and another along the top writes every
  point's x read on both scales, the top one's reading in a column of its
  own named after the top axis's description (else `x_top_coord`), and
  no twin warning (2609.01527v1-004: `1.5` and IPC `0.09`; the user asked
  for this). Likewise, in a graph with a scale on
  each side, a series whose scale is not known (no legend label or axis
  title tells: section 10.1) is read on both, the right scale's reading
  in a column named after the right axis's description (else
  `y_right_coord`; a second x scale's: the top column), with no twin
  warning: 2605.01575v1-024's IPC and percent scales, `0.869552` and
  `16.28445` (the user asked for both; each in its own column since
  2026-12-12, when the comma-joined forms went: one csv per graph has
  room for a column each). Category
  axes give the category label (unreadable outlined labels: `#1`, `#2`,
  ... in axis order; on an axis that names only every k-th bar of an
  evenly spaced row, the bars between are left empty). In a facet grid
  (section 10.2) the category is followed by the names of the cell's
  column and row strips, `"win,all,cooperative"` (the user asked for
  this). Month axes give
  year + month/12 (month 0..11).
* `color` — nearest CSS colour name; `color_hex` — `#rrggbb`.
* `label` — only when some point of the output has one (the user asked
  for it for all graphs with labelled data points): the text printed
  beside the point ("55%", a name).  A line of text (items on one
  baseline, subscripts included, joined across gaps under 0.6 em; two
  decimal numbers side by side are not joined, they are two values:
  Seongmin-PhD-036's crowded "0.99" and "9.81") is a
  point's label when it lies within or up to 1 em around a graph's box;
  has at most 4 words and 40 characters; is at least 3 pt and 0.6 × the
  axis labels' size and at most 1.25 × it (panel numbers and titles are
  bigger); is no axis label, no legend name (nor a word of
  one) beside a legend key (within 6 em to its right: the same name by a
  point of a graph with no key there is that point's label -
  s41586-025-09215-4-005's panel a names its Llama and Centaur dots, the
  names of panels b and c's keys), not just right of a small filled box level with it (a legend
  swatch's name), and not in a note box (a bar is no note box, nor a
  figure's frame round a whole plot: 3674805.3686691-005's second chart,
  its counts 51, 20, 20 inside it); holds no
  "=" or ":" (equations, statistics); and is within 1.5 em (0.8 em for a
  number) of a marker or bar top (line corners take no labels) that
  plainly owns it: each candidate scores its gap plus its distance from
  the nearer of the text's centre lines, and the best must score under
  0.6 × the next (bars compete only when no point marker - not a square
  or rectangle, which may be a short bar - is in reach: points labelled
  over bars keep their values, Seongmin-PhD-036).  A lone value lying on
  a marker (not a bar) with no plain winner goes to the marker whose
  centre is nearest (ids in touching big markers, 3368089.3409714-004).
  Text whose centre lies beyond a bar's foot, or off its column (across
  the bar more than half its width and a quarter of a text size from its
  middle), is no label of that bar (2020.01.30.927558.full-023: asterisks
  and panel titles above bars hanging from 0).  Text nearest a legend key is its name.  A chart labels
  one series' points: a label won by the only labelled marker of its kind
  moves to another marker within reach of a kind with 3+ labels, and a
  label with no plain winner goes to the one (or plainly best) marker in
  reach of such a kind.  A line with no marker in reach joins a label line
  set directly above or below it (same size, aligned, < 0.6 em apart, 4
  words at most together); lines of one label are joined top first.  A
  line of several pieces with no plain winner (ids printed in touching
  markers run together) is split into its pieces, each placed on the
  marker it lies on, nearest centre first.  So is a line whose pieces are
  each centred on a marker of their own, whatever the scores: values
  printed in neighbouring cells of a correlation matrix ("0.40 0.31 0.56"
  across three squares, 2308.04785-006). Axis labels join no other text
  into a line ("0.26" set 2.7 pt after the y label "EST" was lost with
  it).  A square marker is no note box.
* `axis` — only when some graph of the document has a scale on both sides
  (section 10.1): `left` / `right` (`bottom` / `top` for two x scales), the
  scale the point's value was read against; empty for graphs with one.
  A point read against the right (top) scale has its value in that
  axis's column - named after its description, else `y_right_coord`
  (`x_top_coord`) - and `y_coord` (`x_coord`) empty; its other columns
  (error bars, ranges) are on that scale too (the user's rule,
  2026-12-12; `cli._cell_writer`).
* `confidence` — only when some point of the output was reconstructed (the
  user asked for a measure of how sure such a point is): 0 to 1 for a
  point rebuilt from flattened marker fragments (section 11.5), empty for
  markers drawn whole. It is the fraction of the circle's outline found
  among the fragments' arcs (in 5 degree steps; about 1 for a marker in
  plain view, less for one mostly hidden under others or clipped at the
  plot's edge); a further marker stacked at the same place, known only
  from the blended colour, is also divided by the number of markers whose
  circles overlap where its colour was sampled (1 when the sample saw it
  alone, its count otherwise inferred by subtracting its neighbours').
  log-clipped-markers: 891 rebuilt points, 0.01 to 1;
  cheyette2024limited-008: 77, 0.67 to 1.
* `x_coord_low`, `x_coord_high`, `y_coord_low`, `y_coord_high` — only when
  some axis of the output has no tick marks and its label centres stand in
  for them (the user asked for these): the range the value may really lie
  in, as an error bar.  The page position is moved by the axis's
  uncertainty each way and mapped through the axis (asymmetric on a log
  axis).  The uncertainty is 0.2 of the labels' font size (programs centre
  a label on its cap height, its em box or its ink; an R plot's labels sit
  0.15 em above their ticks, measured on 120875-008 against the paper's
  confidence intervals) plus the largest distance of a label centre from
  the fitted scale; 0.02 of the size, in place of 0.2, for level labels
  whose shift pdf-habits.sh measured for the program, its version and the
  font, which is then taken off the scale (`producers.tick_figures`).
  Empty for an axis
  with tick marks or grid lines, and for category axes.
* The graph title is **not** a column (the user asked for it to be
  removed).
* Rows are grouped by graph (in graph-number order within a page) and
  sorted by increasing x within each graph; a category axis gives the
  order of its categories along the axis, and rows with the same x keep
  their drawing order (stable sort). CSV uses `\n` line endings.
* No points: write nothing (no header) and do not create the `-o` file.

### 4.2 Meta CSV (`-meta FILE`)

One row per graph found (also graphs with no points, whose `graph` is
empty):

```
page,graph,title,figure,caption,tool,tool_guess,points,x_tick_min,x_tick_max,y_tick_min,y_tick_max
```

* `title` — section 14.1; empty if none.
* `figure` — the figure number from a caption "Fig. 5" / "Figure 3.2" /
  "FIGURE 12" / "Figure S3" / "Figure B.3" (an appendix's:
  PsychologyToPhylogeny-AnalysisCultEvo-170) / "Figure 1.1.2" (any number
  of levels: horowitz2014-004); empty if none.
* `caption` — the caption text without the "Fig. N." label (section 14.2).
* `tool` — the program recorded in the PDF as having drawn the graph
  (section 15.1); empty if not recorded.
* `tool_guess` — best guess from the drawing style (section 15.2); empty
  when no program stands out. Independent of `tool`.
* `points` — number of rows written for this graph.
* `x_tick_min` ... `y_tick_max` — the values of the lowest and highest
  labelled ticks (with any ×10^n axis multiplier applied); for a category
  axis the first and last category along it.
* `axis2`, `axis2_tick_min`, `axis2_tick_max` — only when some graph has a
  second scale (section 10.1): which (`y right`, `x top`) and its lowest
  and highest labelled ticks; empty for graphs with one scale per axis.
  A ternary plot's third scale (its left side) is `z left` (10.3).  For
  polar and radar charts the x ticks are the angles (or the first and
  last categories clockwise from the top) and the y ticks the radii.
* Not created when no graph is found.


## 5. Processing pipeline

Process the file page by page. For each page, run these steps; wrap the
whole page in an exception handler that records the page warning and moves
on (unless `--debug`, which re-raises).

| Step | Result |
|---|---|
| 0. Open the file | decrypted, repaired document (section 6) |
| 1. Execute the page | painted paths, text items, Dingbats markers, image boxes — page coordinates, drawing order (section 7) |
| 2. Read the text | labels and words, including text drawn as outlines; text hidden under later opaque boxes removed (section 8) |
| 2a. Find the legends | the sure ones, whole; their words are then no category's name, title or axis description (section 13) |
| 3. Find axes and graphs | axes with value mappings, paired into plot boxes (sections 9, 10) |
| 4. Find markers | marker symbols (section 11) |
| 5. Describe graphs | number, title, figure, caption, rotation, tool, tool guess |
| 6. Bars and lines | points of graphs without markers (section 12) |
| 7. Legends | series name of every point (section 13) |
| 8. Rows | map every point through its graph's axes; meta records |

Suggested modules (lower layers first; no import cycles):

```
opening the file    document
drawing             tokenizer  fonts  ->  interpreter
text                text (labels, titles, groups)
axes                scales (labels into a map)  ->  labels  ->  axes/ (segments, ticks, labelled,
                    categories, panels, logs, checks; build shared)
graphs              titles  ->  graphs/ (pairing, sharing, twins, panels,
                    lookup; common shared)
marks               symbols  fragments  charts/ (bars, lines, stems, boxes, areas)
                    marks/filters/ (drawn: judged from the shapes; placed: by where
                    they sit)
naming              legend
tools               producers (recorded names, styles, profiles)
top                 pipeline  ->  cli  ->  pdfgraph2csv.py
normalisation       normalise/ (between drawing and analysis: occlusion, discs,
                    outlined_text, fill_stroke, words, drawn_numbers; stage)
shared              geometry  spatial(indexes, union-find)  colours
                    page(page model)  model(record keys)  context(settings)
                    thresholds(the constants as data)  parse(values from strings)
```

**Split by subject.** Modules hold one subject each, whatever their
size: the chart readers are the `charts` package, one module per kind
of chart (bars 398 lines, lines 649, stems 121, boxes and violins 381,
stacked areas 92; `charts.find_bars` and the others as before); the
filters of marks are the `filters` package - `marks/filters/drawn.py`, the
drop rules judged from the shapes alone, once in marks/symbols.py, and
`marks/filters/placed.py`, those judged by where marks sit, once strays.py -
so that marks/symbols.py only finds marker shapes; and turning labels into a
map is scales.py's alone (the month and year axes, '95-style years,
durations and LabelPairs moved there from text/labels.py, whose pairing of
ticks with labels is now text/tick_labels.py). The splits changed no output.

**A cache of drawn pages** (`read/page_cache.py`). With
`PDFPOINTS_PAGE_CACHE` naming a directory, the record of each drawn page
(the interpreter's paths, texts, glyph markers, images, colour strips and
counts, and the size note it printed) is pickled there and read back when
the same page is drawn again by the same code: drawing is the slowest step
on pages of many megabytes of drawing instructions (2305.15675v1-015: 18 s
of 33; read back in under 2 s).  A file is named by a hash of the drawing
code (`read/`, `model`, `context`, `geometry`, the image and colour strip
readers, the pdfminer and pikepdf versions) and one of the page (the PDF's
bytes, the page number, the matrix it is drawn with, `--glyph-centre`); a
change to that code misses, and the first new file deletes those of other
code.  Without the variable nothing is cached; the regression tests set
it to `tests/.cache`.

**A record of why each graph exists.** Each axis carries the detectors
that made and reworked it (`made_by`: "ticks > panels"), each graph the
graph steps that made and remade it ("corner_pairs > twin_graphs"; the
step that chose the pair first). `stages.report.why_lines` writes one line a
graph - "page 1 graph 3: corner_pairs; x: tickless, nominal, 5 labels;
y: ticks, linear, 4 labels", graphs without points as "graph -" - to the
file named by `PDFPOINTS_WHY`. The regression tests keep this record
next to every expected output (`tests/data/<stem>.why`, 182 files;
`<stem>.<pdf stem>.why` when the case's PDF has another name), check it
in every case with an expected CSV or meta file, and show its
differences after those in the points: a change in the output names the
step behind it ("< page 1 graph 2: row_scale_graphs ..."). `--update`
writes the records too. A line ends with the composites the graph is part
of that its axes do not show ("figure: y broken in 3 stretches", "figure:
inset in graph 1") and with what a well-read graph shows and this one
does not ("checks: 11 of 77 points outside the plot"; section 10.4), so
that a fragile graph is seen in the records.

**Thresholds as data** (`thresholds.py`). Every tolerance, limit and
ratio stays a named constant next to the code that uses it, its comment
saying what it measures and its name's suffix its unit (_PT points, _EMS
font sizes, _SIZES marker sizes, _FRAC fractions, _DEG degrees, ...).
`thresholds.catalogue()` reads them all from the source as one table -
module, name, value, kind (by the suffix), meaning (the comment), the
test PDFs named where it is set or in the docstrings of the functions
that use it, and whether it is fixed when its module loads (used to work
out other constants or as a default argument). `docs/THRESHOLDS.md` is
that table grouped by kind (1016 thresholds; `python3 -m
pdfpoints.thresholds --markdown` writes it, and the regression tests
check it is current). `PDFPOINTS_SET="name=value,module.name=value"`
changes thresholds for one run without editing code (in their module and
every module importing them; noted on stderr; an unknown, ambiguous or
fixed name is refused). `tests/sensitivity.sh NAME` runs the regression
tests with the threshold 10% lower and 10% higher (`-p` for another
step, at least one for a count) and lists the cases failing each way:
a threshold no test notices is free, one failing both ways is fragile.

**The page model.** Facts about the page that several steps share (graph
boxes, typical label size, category-label candidates, wiggle marks, boxes
that hide text, paths that are minus signs, unread outlined words, bare
axes, the page's merged lines, chart frames, arrows, the turn of a page
drawn sideways) live in one `page.Page`, made per page by
`extract_page` and passed explicitly - the keyword argument `page` - to
every step that reads or adds one; each field's comment names the step
that sets it and the steps that read it. There is no module-level page
state: a step's dependence on another shows in its signature. (This was
once a global object reset per page; the hidden link that cost most was
outlined_text's reading of specks as text deciding, through the unread
words' parts, which shapes symbols.find_symbols kept.) Command-line
settings that change how markers are read stay in `context.SETTINGS`.

**Records** are plain dicts (fast to make by the hundred thousand; copied
with a change by `dict(s, size=...)`), or objects of slots where a field
read wrongly is worth catching: a path and its subpaths (`Path`,
`Subpath`), and a label - a read text (`Text`) or an unread word
(`Blob`), read as attributes and copied with a change by
`t.replace(size=...)`, or `text_copy` for a label of either kind (since
2026-12-20).  The `model` package declares, as TypedDicts or classes, the fields
each kind may carry - Path, Subpath, Text, Blob, Symbol, Axis, Graph -
and what they mean. With the environment variable
`PDFPOINTS_CHECK_MODEL` set the pipeline checks the records between its
steps and stops on an undeclared key (a misspelt key reads as missing and
gives a wrong answer silently); run the suite this way once whenever a
key is added, and declare it.

**Spatial indexes** (`spatial.py`): `SortedIndex` (items sorted by one
coordinate, a range by bisection, ties in the items' order), `PointGrid`,
`BoxGrid` and `DisjointSets`; and `PageIndex` (`page.index`), which builds
an index of the page's content once, on first use, and gives the same one
to every step that asks for it by name (rebuilt if asked for a different
collection). Shared this way: the page's horizontal and vertical pieces
(`axes.page_segments`, for find_axes and nongraphs.ruled_tables), the
possible error-bar segments with their cap lookup (for lone_capped_bars
and find_error_bars), the paths sorted across (tools.PathsByX). New code
uses these indexes rather than all-pairs loops or cell dictionaries of
its own.

**The ways of finding axes** (the `axes` package). Axes are found by
several methods, each in its own module, behind one interface
(`axes.find_axes`): an `AxisSearch` holds what they share on one page
(the open strokes that may be ticks - not the pieces of an open chain
of more than 500, a curve's steps: RAPL_in_Action_Experiences-023 - all
lines, the dark lines of panel
borders, the numbers among the texts, the axes found so far), and the
detectors of `DETECTORS` (`rules.Step`s) run on it in order, each adding axes or
reworking those found before:

| detector | module | what it finds |
|---|---|---|
| ticks | `axes/ticks.py` | groups of tick marks (or grid lines) touching an axis line, split by the lines they touch, at runs of even spacing and at panel borders along a shared line |
| panels | `axes/panels.py` | lines clipped at panel borders, axes between facing panels, frame sides; axes whose ticks fall in their labels go |
| tickless | `axes/labelled.py`, `axes/categories.py` | axis lines without ticks: numbers (upright or slanted) beside the line, else category labels (words, unread outlines, numbers that fit no scale) |
| legend_categories | `axes/legend_categories.py` | bar charts without an x axis line or x labels: each bar on the zero grid line a category named by the legend entry of its colour |
| bar_feet | `axes/bar_feet.py` | upright bar charts with no x axis at the bars' zero level: a line along the bars' feet takes the labels under them (words, numbers, two names over two groups, unread outlines one per group) |
| bare_bars | `axes/bare_bars.py` | horizontal bar charts with no axis lines, ticks or grid: the numbers under the bars and the bars' feet make the axes |
| bare_boxes | `axes/bare_bars.py` | box plots beside a scale with nothing under them: categories #1, #2 |
| low_strip_rows | `axes/free_space.py` | rows of low panels under strips, the scale at the first of each row |
| logs | `axes/logs.py` | log axes labelled once or twice, scaled by their minor ticks |

then `axes/checks.py` (`finish_axes`) checks them: each axis's inside
side, labels standing inside the plot (kept as bare axes), shadowed
axes, labels nearer other lines or past the plot, a long line's labels
shared out, category axes that are part of longer ones; and drops
duplicate and scattered axes (drop_duplicate_axes,
drop_scattered_tick_axes). `axes/segments.py` reads the page's strokes
and lines (and background blocks), `axes/build.py` makes an axis from a
group of tick places and its labels (axes_from_group) and holds the
helpers the methods share. A new way of drawing an axis is a new
detector, or a change in one module. `--debug` reports the axes after
each detector ("page 1 axes tickless: 3 -> 31"). (The split from one
2 054-line module changed no output.)

**The steps of building graphs** (the `graphs` package). Axes become
graphs by named steps (`GRAPH_STEPS`) run in order on one search
(`GraphSearch`: the axes, the x and y axes taken for pairing, the pairs
chosen so far, the graphs made), behind one interface
(`graphs.build_page_graphs`):

| step | module | what it does |
|---|---|---|
| strip_sides | `graphs/pairing.py` | an axis whose ticks hang from a facet strip between it and its plot (ggplot2's switched strips) moved to the plot's side |
| lined_axes | `graphs/pairing.py` | axes with lines preferred; lineless ones kept where no lined one covers them (a heat map's ticks hanging from its frame; a labels-only y axis at a lined x axis's corner) |
| corner_pairs | `graphs/pairing.py` | each axis takes the one closest to forming a corner with it; a far axis only when it shares the scale (borrows_axis) |
| in_line_pairs | `graphs/sharing.py` | an axis left over in line with a graph's, and next to it, takes that graph's other axis: stacks on one x axis, rows on one y axis |
| crossing_pairs | `graphs/pairing.py` | axes crossing inside the plot |
| pair_graphs | `graphs/pairing.py` | each pair a graph, with its plot box |
| twin_graphs | `graphs/twins.py` | one plot with two scales joined; reading order |
| shared_panels | `graphs/sharing.py` | the panels that have not both scales beside them (section 10): a place where a column's x axis meets a row's y axis, shown to hold a panel by any of several signs |
| same_plot_graphs | `graphs/panels.py` | one plot found twice: the graph with more labels stays |
| facet_graphs | `graphs/facets.py` | the cells of facet grids, named by their column and row strips (section 10.2) |
| unread_scale_graphs | `graphs/unread.py` | a numeric axis and an unread row of ticks at a corner: values NA (section 10.3a) |
| no_table_graphs | `graphs/nongraphs.py` | candidates that are tables or text go |

`graphs/lookup.py` answers questions about the graphs once built (reading
order, turned graphs, plot backgrounds, the graph a symbol belongs to,
clipping). `--debug` reports each step that changes the axes, pairs or
graphs ("page 1 graphs shared_panels: axes 20+9 -> 20+9, pairs 9 -> 9,
graphs 9 -> 20"), so the question why a panel is no graph has an answer
in the output. A new way of pairing axes is a new step; a new way a panel shows itself
is a new sign in `sharing._Shown`. (The
split from one 845-line module changed no output.)

**The catalogue of graph parts** (`parts.py`). Steps that each looked
for the same things in the raw paths, with their own tolerances, ask one
catalogue built once per page after the normalisation stage (on first
use, through the page's index: `parts_of(page)`):

| part | what it is | read by |
|---|---|---|
| rects | every filled or stroked upright rectangle (3 or 4 straight segments, or more reduced to four corners, two x and two y values to 0.001 pt) | heat map tiles, legend patches |
| tiles | heat map tiles over the whole page: fifty or more filled rectangles without outline, of one size (within 5%), their middles inside their clipping boxes, in three or more colours, half of them or more beside another one tile away; one block per clipping box (fifty or more each, or a full grid of 3 x 3 or more: 2602.04824v1-010); `tile_boxes`: each block's box | page segments, symbol and bar finding, the graph rules |
| light_rects | filled rectangles in a light, not white, colour (every channel 0.75 to 0.995), not tiles, 2 pt or more each way (to 0.01 pt from the drawn corners), by colour | background grids |
| frames | stroked rectangles drawn alone | legend patches |
| rings | rectangle outlines drawn as filled bands (a stroke turned into a fill, InDesign): every vertex within 2 pt of the box's edge and three or more 0.1 to 2 pt inside it, or two boxes the inner sharing sides with the outer, or one contour enclosing a quarter of its box at most - no rectangles, no tiles, no glyphs (rationality-handbook-244's cell frames were black tiles and unread words) | heat maps' framed cells |
| pattern_paths | fill patterns drawn piece by piece: lattices of crosses ("+" or "x", two straight strokes of one length, 0.5 to 6 pt, at right angles, meeting at their middles, each with two neighbours one stroke length away), seeded by twelve or more on filled rectangles in a colour (not white, no light background) that they fill (eight or more inside a shape with room for sixteen, at least half as many as there is room for; every shape of such a shape's colour counts too), grown to every cross and single stroke of the length one step from the lattice within two stroke lengths of a coloured shape; and dots over a legend swatch (four or more filled shapes of one colour and size, no larger than 0.4 of the swatch, on even steps of up to three shapes both ways, covering it, some crossing the outline of the outlined 3 to 15 pt rectangle) - heuristics-improve-precision-erroneous-010's grid and cross-hatch tiles, 1 900 strokes that made tick groups, false graphs and "x" markers, and its dotted "Framework" key; markers of scatter plots on whole numbers (ESEUR-102, plus-symbols-log-axes) and squares overlapping square markers (2204.07073-010) are none | page segments, symbol and bar finding |

Pattern pieces are left out wherever tiles are (no ticks, lines, markers
or bars).
Tiles are no tick marks and no lines; the box of each block gives its
heat map's four frame sides instead (Energy-Efficient_GPU_AllocFreqMan-
008's 24 400 tiles, 0.36 pt high, were strokes converted to thin
rectangles: tick candidates along every column of the map). They are no
markers, no bars and no dash markers either (gopinath2014mutations-004's
63 504 smoothScatter tiles were each a square marker checked against every
bar, and their edges 13 364 dash markers: 20 s to 15 s). Tiles of two maps
side by side, each clipped to its own axes, are two blocks
(2308.04785-006); bars of a log chart, nearly of one size, reach below the
plot and are no tiles (2401.16279-023). `--debug` reports the catalogue
("parts: 65544 rectangles, 63504 tiles in 4 heat map(s), 0 light blocks,
8 frames"). The heat map's own tiles are still chosen per graph
(heat_tiles.heat_tiles: inside its box, joined edge rows), from the
catalogue's rectangles.

**The normalisation stage** (`normalise/stage.py`). Between the interpreter
(what is drawn) and the analysis (axes, graphs, points), the drawing is
rewritten into one standard form, so that the analysis meets each thing
one way, by a list of named `Normaliser`s (NORMALISERS, in order) run on a
`Drawing` (the interpreter's record, rewritten in place, and what the
steps produce):

| normaliser | what it does |
|---|---|
| drop_clipped_texts | text whose middle is outside its clipping box or form is not seen |
| drop_repeated_texts | text drawn again in the same place is one text |
| drop_hidden_glyphs | glyphs painted over by a later opaque box are not seen |
| drop_hidden_paths | paths of a form drawn through several windows, outside the window they are drawn in |
| drop_text_halos | paths only stroked lying over a text of letters or digits (their middle inside its box, within 0.3 of its size and the line width past it, covering 60% of its width and half its size) are its glyphs outlined again, a halo: 3674805.3686691-005's white counts on its bars, each also outlined in grey, were read as open triangles and circles and the charts as marker charts. Marker characters set as text ("●") with circles stroked over them are points (Seongmin-PhD-044).. A shape also stroked away from any text is a marker with a label over it, and kept (Rodrigues_PhD-169) |
| point_strokes | round-capped strokes of no length, 1.4 pt wide or more, at ten places or more in one width and colour and not evenly apart (a dotted line's dots are), are filled circles as wide as the stroke: Mathematica's points (2001.10488v4-225) |
| strip_discs | a fan of thin triangles filling a disc becomes one filled circle (a 24-gon carrying its classification, "rebuilt": "strip disc"); the pieces are gone for every later step (prob-book-171: 10 s to 2 s, its 36 000 triangles no longer read as glyphs) |
| break_marks | axis-break wiggles, known before glyphs are read (they are none) |
| outlined_text | filled glyph outlines read as text: numbers by shape, other words kept as unread blobs |
| fill_stroke | a marker shape (at most 20 pt, not a rectangle) filled and then stroked as a separate path of the same outline (every coordinate within 0.01 pt; a stroke left open, ending where it began, counts: monotonicity-025's Stata dots), drawn one right after the other, becomes one path painted both ways, in the first one's place (no.ntnu_inspera_146721987_149459097-037's 11 714 markers: 23 428 paths to 11 714). Bars, frames and tick rectangles are left as drawn: the axes and bars read their pairs as they are (S1383762124002030 lost two graphs when they were joined) |
| words | glyph runs merged into words and labels |
| billions | "2.00B" among millions is billions, not bytes |
| milli_labels (`normalise/milli.py`; SPICE's) | "200m" is 0.2 where the page writes other bare SI prefixes ("1n", read as 1e-9 by parse_number: f, p, n, u, µ), or where a column or row holds two or more such numbers and two or more plain ones, every thousandth below every plain number above zero (640000.640010-007's 0, 200m ... 800m, 1 ... 1.6 volts); a bare "m" otherwise stays unread (minutes, months, millions) |
| comma_ranges | "1,3", "4,6", "7,9" in a row or a column, each range beginning where the last ends or one after, are names of ranges, no numbers (2003.04755v1-021) |
| vector_minus | a drawn bar just before a number is its minus sign |

`--debug` reports, per normaliser, the paths, raw texts and words it
removed and added (PDFPOINTS_RULE_STATS records them as
"normalise:NAME"). A new way of drawing something already handled is a
new normaliser, not a change in the analysis. Steps that need the graphs
stay in the symbol rules (rebuilding fragmented circles of flattened
transparency needs the plot boxes to tell round letters from markers),
and the turning of a page drawn sideways happens as it is drawn
(extract_page draws it again turned). All test outputs were unchanged by
the stage.

**The filter chain as named rules** (`rules.py`). The steps that decide
which shapes are data points run as two lists of `Rule`s in
`stages/symbols.py`: `FIND_RULES` (the shapes that may be markers; markers
broken by flattened transparency rebuilt; shapes painted over, highlight boxes, marker faces and
rings, hidden dots, covered bits, specks and arrowheads dropped; image
markers added) and `GRAPH_RULES`, run once the graphs are known (plot
backgrounds, letters of unread names, corner
ticks, markers in prose, note-box dashes, rule joints, pattern dashes,
dash markers, foreign crowds, legend frames, dots under circles, crossed
squares). Each rule has a name, its function `(symbols, ctx) -> symbols`
and a one-sentence reason (the first sentence of its docstring);
`rules.describe(rules)` lists them. A `Tracer` watches a run:

* `--debug`: per page, each rule that dropped, added or changed symbols
  (changed: kept with another shape, fill, place, size, colour or legend
  frame), with the counts;
* `PDFPOINTS_TRACE=x,y[,r]`: every symbol within r pt (default 3) of the
  page point (x, y) - the coordinates `--internal` writes - that a rule
  drops, adds or changes, by rule: why a point is missing;
* `PDFPOINTS_RULE_STATS=FILE`: a line per rule and page, "page, rule,
  dropped, added, changed", appended to FILE. Summed over the regression
  suite (`PDFPOINTS_RULE_STATS=/tmp/s tests/run_tests.sh`), a rule that
  never changes anything is one no test exercises (November 2026:
  drop_rule_joints, written for 564-010, which is not in the suite);
* `PDFPOINTS_RULE_MATCHES=FILE`: a line per page and rule listed in
  `devtools/rules.tsv` (detectors and tests of every stage, not only the
  steps of the chains), "page, rule, calls, matches, lines run, lines",
  appended to FILE; `PDFPOINTS_RULES_OFF=NAMES` reads with those rules
  finding nothing (`tests/rule_counts.sh`).

With no tracer active a chain costs nothing extra.

**Named thresholds.** The numbers of the rules are module constants,
defined just above the function that uses them, each with a comment
saying what it bounds. Names end in their unit:

| suffix | unit |
|---|---|
| `_PT` | page points (1/72 inch) |
| `_SIZES` | multiples of the marker's size |
| `_EMS` | multiples of the font size |
| `_R` | multiples of a circle's radius |
| `_TICKS`, `_WIDTHS`, `_HEIGHTS`, `_SIDES`, `_LENGTHS` | multiples of a tick length, line width, box height, side, thickness |
| `_FRAC` | a fraction (of a box, a count, an area) |
| `_DEG` | degrees |
| `_MIN`, `_MAX`, a count | numbers of things |

`tests/check_units.py` reads the suffixes and reports a sum or comparison
of unlike units (`gap <= _GAP_EMS`: "* size" forgotten), as far as it can
tell the unit of both sides; a parameter annotated `Pt` or `Ratio`
(`model/basic.py`) tells it. A line right as it stands ends in
`# units: ok` and the reason.

One name is used wherever a number means the same thing (so a change
moves all its uses together); two uses of one value that mean different
things get two names. Every module's thresholds are named this way
(about 975 constants for about 1 500 uses). What stays inline is no
threshold: halves taken for a middle (`0.5 * (a + b)`), guards against
dividing by zero (`1e-9`), unit conversions (255, 1000, 360, 12 months),
counts of a shape's segments or a colour's components (3, 4), bit masks
and character codes, and the command line's defaults (named in its help
text). A new rule's numbers are named the same way when it is written.
The renaming was checked byte for byte: every expected output of the
regression suite regenerated before and after, identical.
