# Regression tests

Run from the top directory of the package:

    tests/run_tests.sh                    # all cases (exit status 0 = pass)
    tests/run_tests.sh -v                 # one line per case
    tests/run_tests.sh -k rofpc           # cases whose name contains "rofpc"
    tests/run_tests.sh --changed --failfast --light
                                          # the cases a change since the last
                                          # commit can touch (by the case
                                          # index), the likeliest to fail
                                          # first, stopping at the first
                                          # failure, the heavy cases left out
    tests/run_tests.sh --heavy            # the cases of 20 s or more
    tests/run_tests.sh --index            # all cases, recording the case index
    tests/attribute.sh --since REV        # which commit since REV broke each
                                          # case that failed last

## The order that costs least time

    tests/check.sh fix       # after each fix: a few minutes; commit it when it passes
    tests/check.sh commit    # before delivery: the whole suite, once

1. **After each fix** `tests/check.sh fix [SECONDS]` runs the linters and the
   cases the uncommitted change can touch, the best 240 seconds of them
   (`run_tests.sh --budget`): where the changed functions decide something,
   few cases of each kind, those broken before (`tests/fragile.txt`) first.
   Tried on twelve pairs of a function and a case from 2026-12-23, it is good
   for a rule that acts in few cases and poor for a function that runs in
   most of them (`_line_by_line`, 634 cases): it finds much, not all.
   Commit each fix by itself, so that a later failure is told apart.
2. **Before delivery** `tests/check.sh commit` runs what is quick first
   (linters, types, `tests/ops.py`), then the whole suite on a copy, so that
   the work may go on meanwhile. Mend **all** the failures it reports before
   running it again: the second time it runs only the cases that failed and
   those that the edits made since can touch. It says so, and runs nothing,
   when these very files have passed already.
3. **No quick run before the full one**: the full one tells the same.
   Speed is judged by `tests/ops.py` (calls counted, one run, machine busy or
   not), not by timing the same PDF again and again: times of one version
   differ by up to 30 % on a shared machine.
4. **Old Pythons**: `OLD_PYTHON=/path/to/python3.10 tests/check.sh commit` also
   runs the axis cases on it; `PYTHON=... tests/run_tests.sh` the whole suite.
   `tests/check_layers.py` refuses what differs between Pythons: `sum()` of
   decimals (`geometry.exact_sum`), types joined by `|` where they are
   evaluated.

The case index is kept in git (`tests/case-index.json.gz`), written by each
whole run of `check.sh commit`.

Each case listed at the end of `tests/run_tests.sh` (a bash script; set `PYTHON`
to choose the interpreter) runs `pdfgraph2csv.py` on a PDF in `tests/data`
and compares the CSV file it writes for each graph with that graph's expected
CSV (`tests/data/NAME_PAGE_GRAPH.csv`): same rows in the same order,
identical text columns, numeric columns within the case's tolerance (a
cell of several values, "1.0,a", compared part by part).
An expected CSV over 500 KB is kept gzipped (`NAME_PAGE_GRAPH.csv.gz`,
written by `--update` with `gzip -n`) and compared whole.

While fixing, the cases a change can touch are run first and the rest
later:

- **The case index** (`tests/.index.json`, built by a run with `--index`, and
  its copy in git, `tests/case-index.json.gz`): for every case, which functions of `pdfpoints` ran and
  which returned something (not None, False, 0 or empty) -
  `pdfpoints/devtools/calls.py` records it (`PDFPOINTS_CALLS`) at little cost.
  `--changed` (`--since REV`) runs the cases where a function changed since
  the last commit (or REV) ran, by `git diff`; a changed line outside any
  function (a threshold constant, a class's field, a list of steps) changes
  the functions that read what it assigns, in any module
  (`tests/case_index.py`). A case whose PDF, block or expected files changed
  is run too.  Rebuild the index after large changes.
- **Order**: the cases that failed last first, then those where a changed
  function returned something, then those where one ran, then the rest;
  `--failfast` stops at the first failure.
- **Time limits**: a case that fails only by its `max-time` while others run
  beside it is run once more alone at the end.
- **Tiers**: `--light` leaves out the cases of 20 s or more (the heavy ones,
  most of the time), `--heavy` runs only them.
- **The stage cache** (`tests/.stage-cache`, `pdfpoints/stages/stage_cache.py`):
  each page's text and graphs are kept while the code of those stages is
  the same, so a change to the marker, chart, naming or output code reads
  the graphs back (`--no-cache`: afresh).
- **Records of why each graph exists** (`.why`): when a case's points and
  meta file are as expected and only its record changed, the new record is
  accepted (written over the old one; the case shows as `why` with the
  change, and is listed in `tests/.why-accepted`). `--strict-why` fails
  such a case instead; `--take-why DIR` copies the records a run in
  another checkout DIR (a snapshot copy) accepted into this one.
- **One fix a commit**: `tests/attribute.sh --since REV` finds, for each case
  that fails, the commit since REV that broke it (bisecting, in worktrees).
- **Inspecting**: `tests/inspect.sh PDF [--pages 1] [--near X0,Y0,X1,Y1]`
  prints every axis found with the detector that made it and what became of
  it (its graph, or the check that dropped it), each graph's box, title,
  steps, axes, lattice and rows by series, the lattice decisions, and with
  `--near` the words and paths in a box (`pdfpoints/devtools/inspect.py`).
- **Watching**: `PDFPOINTS_WATCH=lattice._titled_figure,legend_for_lines`
  prints each call of the functions named with its arguments and result;
  `PDFPOINTS_BREAK=NAME` opens the debugger at the start of one
  (`pdfpoints/devtools/calls.py`).
- **Which rules match**: `tests/rule_counts.sh [PDF|DIR ...]` counts how many
  times each rule listed in `pdfpoints/devtools/rules.tsv` matches, and in
  which PDFs (default: `tests/data`; `--dir DIR`: only the PDFs in DIR itself). A match only says that the rule found
  something; `--effect` reads up to five pages it matched on again without
  the rule and says whether the output changes. `unmatched.txt` lists the
  rules nothing matched; `pdf-stress/match_rules.sh` tries to draw PDFs for
  them (`pdfpoints/devtools/rule_matches.py`: `PDFPOINTS_RULE_MATCHES`,
  `PDFPOINTS_RULES_OFF`).

| Input PDF | What it exercises |
|---|---|
| schumpeter-001.pdf | ggplot2 plot in a LaTeX Form XObject; Bezier circles; legend keys |
| rofpc-19.pdf | four log-log graphs in one stream; ZapfDingbats glyph circles; graph titles |
| mpl-two-panels-log.pdf | matplotlib; side-by-side panels; power-of-ten log axis; marker XObjects; duplicate point |
| mpl-two-label-scales.pdf | drawn with matplotlib for the test (27 December 2026): y axes labelled 1 and 10 only, on a linear and on a log scale (the points of both 1.2 ... 9.3), and one labelled 0, 50, 100 |
| effort-fig2-excel-diamonds.pdf | Word/Excel via Acrobat Distiller; 3 graphs, ~3000 diamonds drawn as four lines; inward ticks; several labels in one TJ with wide character spacing; sub-captions below the plots as titles |
| swed-bank.pdf | 9-page LaTeX paper; four Excel scatter plots on page 6 in separate embedded forms; each diamond drawn as fill + outline (counted once); bar charts with category axes (High/Medium/Low, between-tick Excel labels) on page 4. Refitting the extracted points reproduces Excel's printed R² values exactly. `--pages 6` has its own expected file |
| Schalken_PhD-057.pdf | two R graphs, each mixing ZapfDingbats circles (a71) and crosses (a27); legend gives the `series` column. All markers are anchored at the a71 centre: the integer-valued data confirm it |
| synthetic-line-plus.pdf | made by `tests/make_line_plus_pdf.py`: plus signs drawn as two strokes with all vertical bars first, duplicated points, legend; exact known values |
| King_PhD-214.pdf | graph turned 90° clockwise (y axis across the top, x axis down the left); no tick marks, grid lines act as ticks; Times-Roman labels without width table, all in one TJ; two-line title |
| synthetic-date-axis.pdf | made by `tests/make_date_axis_pdf.py`: x tick labels are dates ("Jan 2010" ... "Jan 2011", python-dateutil); labels and title use glyph names from /Differences, including the /fi ligature (fontTools); exact known values in the hand-made reference |
| synthetic-runon-labels.pdf | made by `tests/make_runon_labels_pdf.py`: tick labels run together with other words into one text ("100 req", "10 20 ... 90 (requests)", whole label rows after, before and between words), read top-down once the axes are found (`axes/tick_reading.py`); exact known values; expected CSV and meta file |
| synthetic-square-chains.pdf | made by `tests/make_square_chains_pdf.py`: a scatter of filled squares, forty chains of them rising from the x axis, each square within 1.5 pt of the corner of the one below; every square a point, none a segment of a stacked bar (`charts/bar_ranges.stacked_bars`); expected CSV |
| synthetic-rotated-cw.pdf, synthetic-rotated-ccw.pdf | the synthetic plot turned both ways; must equal `synthetic-line-plus.csv` exactly |
| ssrn-4204819-016.pdf | 1870 light-grey filled circles; graph turned 90° anticlockwise (y axis along the bottom, x axis up the right); log-log; every line and every label converted to filled outlines, so tick labels are read from glyph shapes. The points reproduce the empirical 1−F(x) steps k/N to 0.2% |
| 2304_10304v3-005.pdf | matplotlib histogram on log-log axes; each marker drawn by the Form XObject /M0 (filled circle of 8 Béziers); labels 10^n with superscript exponents; log minor ticks. The 334 counts are integers summing to 108,745 as the caption says; the "1 month"/"1 year" lines map to 30 and 365 days |
| Estimatingcomputerdepreciationauctiondata-001.pdf | two scatter plots (Desktops, Notebooks) via DVIPSONE + Distiller; every circle outline written twice in a row, runs of 4/6/8 for coincident points; each marker clipped separately. every drawing of a marker is reported (each point twice: all points are output, those with the same x and y too) |
| mpl-multipage-markers.pdf | two pages; open circles, diamonds, x; minus signs drawn as paths; `--pages`, `--internal` |
| broken-axes.pdf | four Excel graphs whose x and/or y axes are broken by wiggle lines; the labels beyond each break were edited by painting white boxes over the old ones. Points on both sides of a break are mapped (piecewise axis) |
| grid-line-axes.pdf | six graphs without tick marks (grid lines act as ticks); every label is outlined text, including '%'; x axes broken with a single label (4091, 3893) beyond the wiggle; legend names read from their outlines (keys flagged, series named) |
| symbols-on-axes.pdf | three graphs; '+' markers lying on the axes; month-resolution x positions; legend of colour swatches |
| log-inset.pdf | log y axis whose decades are the ends of runs of unlabelled minor ticks; ×10^-9 axis multiplier; two inset graphs inside the lower graph |
| nominal-axis.pdf | category x axis: each point gets the label of the nearest tick; the 35 slanted outlined names, closer than they are tall, are read letter by letter |
| short-years.pdf | '95-style year labels; nominal feature-size axis with a log y axis; line-sample legend keys with subscripts |
| lattice-panels.pdf | 216 panels on one page; merged tick-label strings ('510 20') split at the ticks; ring markers; figure-wide legend |
| month-axis.pdf | month names at the ticks with years beneath (x = year + month/12); solid and dashed line series without markers |
| histogram.pdf | 16 small histograms; short bars that look like squares are read as bars |
| frame-corner-axes.pdf | '+' markers; body text beside a graph must not become a legend label; captions below as titles |
| plus-symbols-log-axes.pdf | six panels, ~7700 '+' markers drawn as separate strokes; legend of swatches numbered 1..8; markers beyond the axis ranges (clipped out of view) are reported, in the graph they were clipped to |
| 1209.1411v2-013.pdf | four log-log graphs; labels drawn as outlines whose exponent minus signs are separate dashes (which must not pass for tick marks); points beyond the axis values reported; legend inside a graph, its names read from their outlines |
| 2510.19281v2-013.pdf | SPSS scatter plot converted by Inkscape: a bare move-to after every shape, all text outlined (labels with Bézier-drawn 0s, letters 'o' and full stops that look like markers), legend key beside a line sample converted to a thin filled rectangle; 496 points |
| 2001.10488v4-56.pdf | two scatter plots of 100 000 points each: a 69 MB content stream with 2.9 million operators (tokenized by qpdf); only the point counts are checked |
| overflow-exponent.pdf | body text with '2^2000 ≈ 10^602' (a superscript joined to its base): a number too big for a float is no number; no graph, no crash |
| mpl-errorbars.pdf | made by `tests/make_synthetic_pdfs.py`: matplotlib error bars (`--errbars`) with asymmetric x and y errors, zero errors and two points at one x, and a log y panel labelled 3×10^1 ...; compared with the known values |
| mpl-line-errorbars.pdf | made by `tests/make_synthetic_pdfs.py`: capped error bars (`--errbars`) on the vertices of two lines without markers, one of them zero, with grey drop lines ending at the lower caps; a second panel whose bars have no caps (reported: each centred on its vertex); the two panels' white backgrounds are nearly square (no markers); compared with the known values |
| Rescaling_reliability_bounds_new_opprof-002.pdf | Excel error bars (`--errbars`) drawn as two slightly slanted halves from each marker's centre, with caps; dense stacks of points on log-log axes |
| MollickMooresLawIEEE-009.pdf | two Excel scatter plots (via Distiller): filled diamonds whose corners sit on a coarse grid, outlines stroked as four separate edges (crossing edges of overlapping diamonds are no '+' or 'x'), a fitted curve of small filled slivers running through diamonds (not an outlined word), a y label misprinted 0.4 for 0.2, ticks crossing at the axes corner (no '+') |
| horowitz2014-004.pdf | eight graphs on one page, one an inset with its own axes inside another; y labels with SI units (300 mW, 0.18 um, 500 MHz; "MHz"/"GHz" drawn as outlines, the prefix step found where the values fall from 500 to 1); tick labels in subsets whose glyphs are named s0 ... s9 (read by their outlines); 1x, 2x, 5x, 10x at equal spacing (a log axis fitted to its powers of ten); points coloured along a colour bar named by the shapes of the legend keys; a legend's range dash in a font that is not embedded |
| 0307278v2-003.pdf | two log-log panels with their tick marks repeated on the opposite axes: the right y axis repeats the left one's scale (body text beside it is no set of labels), so there is one scale; each circle is a white fill, a pattern fill and a black outline (one point); the mirrored minor ticks crossing at the top-right corner are no '+' |
| 3368089.3409714-004.pdf | ggplot2 scatter whose 14 points are big discs, squares and pentagons (larger than the usual marker size limit, accepted because they look like the legend keys), each with the subject's id printed inside it (`label`); ids in touching markers run together and are split; the points match the paper's table |
| 2609.00744v2-025.pdf | log y axis labelled 10^-9, 10^-7, ..., 10^3 (exponents in steps of 2) whose minus signs are set from a symbol font, apart from their digits; three points labelled with names, one on two lines, in the `label` column |
| 2014_JPL-State_of_SW_Jun-29-031.pdf | Excel for Mac line chart whose markers are small images (gradient-filled diamonds, squares and triangles with soft masks, each over a faint shadow image): marker shapes are read from the masks and series from the line through each marker; the values printed beside the points (55%, 46%, ...) are reported in the `label` column; a Calibri subset maps the space to "$" and the "ti" ligature to "8" (repaired) |
| 120875-008.pdf | R line chart without tick marks under a translucent watermark image (which hides nothing): y label centres stand in for the ticks (with `y_coord_low`/`y_coord_high`), and the centres of three unreadable outlined category labels (one on two lines) give the x positions; the label centres sit 0.15 em off the ticks, within the error bound |
| ITRS_2011ExecSum-028.pdf, ITRS_2011ExecSum-031.pdf | charts with notes in bordered boxes (yellow, blue) inside the plot: boxed text is not counted against `--max-words`; dashed borders drawn as rows of small squares are no points, nor a shape ringed by a dotted outline of small squares (031) |
| prob-book-057.pdf | two binomial probability functions in a textbook page: open circles drawn as stroked 20-gons, filled circles as fans of thin triangles; markers inside the caption's text, the dots of "X1 + ··· + Xn" and a full stop drawn as a shape are no data points; the 42 values match Binomial(20, 1/2) and Binomial(20, 1/5) to 0.0005 |
| 2206.11102v2-018.pdf | beeswarm plot with venue categories on y (points spread around each category line only to be seen), circles drawn as ellipses (the figure was scaled unequally), `--integer x` for participant counts drawn with jitter; workshop median 26 and mean 33.1, as the paper states |
| 2204.07073-010.pdf | x axis labelled at 1939, 1949, 1965, 1977, 1991 with points at and near them: stacked bars with their percentages printed inside, node-link diagrams of tiny markers above the bars (reported, with y values read through the bars' axis; their nodes are squares turned at each network's own angle), line graphs over grey bands (not bars) and an inset whose coloured legend samples are not an axis |
| 2610.30307v1-003.pdf | a log time axis labelled 1 min, 1 hour, 1 day: read in minutes (the smallest unit of its labels), with "1 day" placed at 8 hours (a day of work) as the ticks show |
| 2610.30307v1-011.pdf | a log time axis labelled 1 s, 15 s, 1 min ... 64 h (durations, read in seconds) with vertical error bars, a point highlighted by a white circle over its dot; a second graph of model names with horizontal error bars (`--errbars`) |
| song2025rigorous-002.pdf | `--sizesymbol`: each marker's size in the `symbol_size` column (filled circles 1.36 and 1.43 pt across, triangles 1.8 pt); stippled drawings of a hare and a lynx over a plot (hundreds of dots of many sizes) are not data; two stacked panels with their own y axis lines share the x axis of the lower one |
| 2017_End-of-Moores-Law-002.pdf | log y axis labelled 1E-21 ... 1E-03 (programming notation) with no tick marks: the label centres stand in for them, and `x_coord_low` ... `y_coord_high` give the range each value may lie in; legend keys filled white with coloured outlines name open and outlined markers |
| LogicProbPragSyllogistic_Reasoning-013.pdf | three ggplot2 facets traced from a bitmap: 31 000 staircase slivers of error bars and dotted lines (not read as digits or markers), labels and legend drawn as outlines, axes with only the ticks 0 and 1 (y labels on the left facet only, shared), panel borders as filled outlines, points as a coloured disc inside a black ring; 576 points per facet |
| number-sense-across-the-lifespan-004.pdf | GraphPad Prism: two stacked graphs share one x axis, labelled under the lower graph only; circles drawn as two Bézier arcs; interdecile bars (`--errbars`) |
| mpl-shared-axes.pdf | made by `tests/make_synthetic_pdfs.py`: matplotlib panels sharing the x axis (stacked) or the y axis (side by side); a stacked panel with other, unlabelled ticks must not take the scale of the one below |
| 2017_End-of-Moores-Law-004.pdf | a left and a right y scale: SRAM read on the left, CGP and M1 pitch on the right (from the axis titles), reported in an `axis` column; ticks drawn as tiny outlined boxes, end labels at the frame corners |
| mpl-twin-axes.pdf | made by `tests/make_synthetic_pdfs.py`: matplotlib twinx graphs whose series' scales are told by the axis titles, by legend labels "(right axis)", or by tick label colours |
| 2205.01842-004.pdf | seaborn darkgrid: no tick marks or axis lines, the white grid lines on the grey background give the tick positions; thin diamond markers |
| mpl-background-grid.pdf | made by `tests/make_synthetic_pdfs.py`: a darkgrid plot, and a plot area tiled with grey blocks whose white gaps are the only tick positions; compared with the known values |
| 3759548.3763370-007.pdf | ggplot2 with grid lines only (no ticks or axis lines): two log-log scatter plots, one with sizes 10kB ... 1MB, and a bar chart of speedups (1x ... 2.5x) with bars below 1x |
| 61676858-74.pdf | R curves drawn as 441 000 one-segment strokes, 9 999 tiny circles per graph: once ran for hours, now about 20 s |
| 2308.04748-008.pdf | six matplotlib panels on light blue backgrounds, grid lines standing in for ticks running through three panels in a row |
| mpl-crossing-axes.pdf | made by `tests/make_synthetic_pdfs.py`: axes crossing inside the plot (through the origin; log axes crossing at 1), compared with the known values |
| 3276496-020.pdf | three Excel scatter plots with log axes crossing at 1 in the middle of the plot |
| mpl-label-ticks.pdf | made by `tests/make_synthetic_pdfs.py`: x labels without tick marks, log y axis with two grid lines, body text above the chart's box; compared with the known values, read with `--log y` |
| 3276496-014.pdf | Excel line chart of 1061 loops: x labels 1 ... 1001 without tick marks, log y axis with lines at 1 and 10 only, read with `--log y` |
| mpl-no-ticks.pdf | made by `tests/make_synthetic_pdfs.py`: axes without any tick marks, labels alone giving the positions; compared with the known values |
| cheyette2024limited-008.pdf | five ggplot2 panels without tick marks (three facets sharing a y axis, two line-and-point graphs); markers flattened with transparent error bars |
| 2610.20068v1-009.pdf | two ggplot2 panels close together sharing project-name categories, a grey block shading the positive side |
| MSR23_Anisha-003.pdf | two R box plots placed by LaTeX after PDFTron rewrote them: text in Type 0 fonts whose /Encoding is an embedded one-byte Identity CMap, y labels written vertically; 33 751 ZapfDingbats outliers, most clipped far above the plots, all output (none taken for legend keys) |
| 2305.15675v1-p7-13.pdf | pages 7 and 13 of 2305.15675v1: labels in Type 3 Arial whose glyph names spell glyph numbers (once output as control characters) |
| mpl-font-type42.pdf, mpl-font-no-unicode.pdf, mpl-font-no-subtype.pdf | made by `tests/make_synthetic_pdfs.py`: one graph with TrueType text, then copies whose font has no map to Unicode (and one whose Type 0 font lost its /Subtype); all must read alike |
| log-clipped-markers.pdf | circles flattened into clipped fragments; rebuilt from their arcs, with stacking counts from the alpha layers |
| random-*.pdf, random10-*.pdf | made by `tests/make_random_symbols_pdf.py`: 1000 points drawn uniformly from [0, 100]², one file per marker kind (circles of 4 or 8 Béziers, Dingbats circles, diamonds of four lines, squares, R's equilateral and matplotlib's triangles, pentagons, hexagons, stars, plus, cross, asterisks); the true values are in `random-*.reference.csv`, and every point must come out within the precision of the PDF's coordinates: written with 3 decimals in random-*.pdf (0.000125 data units), with 10 significant digits in random10-*.pdf (1.25e-8) |
| encrypted*.pdf, enc-*.pdf, bad-stream.pdf | RC4-40/128, AES-128/256 (R2-R6), user password (`--password secret`), all decrypted by pikepdf; corrupt ASCII85 and Flate streams skipped with qpdf's reason as the warning |
| 3297663.3310314-005.pdf | four ruled tables with shaded cells: their headings and row names look like two category axes, but text fills the cells, so they are no graphs |
| Main_causes_of_missing_errors_testing-006.pdf | a 3 × 3 table of percentages: its rules look like axes, one of its columns like y tick labels and words of its caption like categories, but a grid of numbers (axis labels inside the box counted) is no graph |
| 564-010.pdf | a table of numbers ruled with thin filled rectangles: its rules, row names (t14 ... t28) and the squares at the rule joints look like axes, tick labels and points, but a grid of numbers is no graph |
| prob-book-038.pdf | a page of mathematics: shaded definition boxes ruled above and below, bracket glyphs drawn as outlines and numbers in the prose look like axes, but a box full of running text is no graph |
| jordan-teh-026.pdf | four MATLAB stem plots (Dirichlet process draws) of 100, 100, 100 and 99 atoms: each atom a vertical stroke rising from the x axis, its mass on a 0 to 0.5 y axis; atoms of almost no mass drawn as strokes of no length or as 0.43 pt dots on the axis; stems of one length standing on the axis like tick marks (they must not make axes); a blue density curve (not reported: the stems are the data) |
| 2401.16279-023.pdf | a journal page (pdfTeX, matplotlib figures): two scatter plots of DRAM currents whose log y axes label one tick only (10^2), with minor ticks at 2 to 9 times each power of ten; the lower one has a log x axis labelled 10^-2 ... 10^4, the minus signs drawn as filled bars; above them a log bar chart whose error bars run off the page, clipped (its bars are not found: 0 points) |
| sarroRE15-008.pdf | a journal page (pdfTeX) of eight R box plots, eight boxes each (categories NM ... SM): grey boxes with outlines, thick medians, dashed whiskers with caps, boxes of no height (just a median line) and boxes without whiskers; outlier circles drawn in an embedded ZapfDingbatsITC subset that gives the circle code 33, stroked (open circles) |
| 2308.04785-006.pdf | a journal page (pdfTeX, seaborn figures) with two correlation matrices: 19 category labels on each axis, 91 and 95 coloured squares at crossings of the category grid, each with its coefficient printed in it (symmetric, 1.00 on the diagonal); neighbouring values close enough to run together; colour bars as images |
| 3485513-020.pdf | a journal page (pdfTeX, Google Sheets figures) with three charts side by side, no frames, no x tick marks: two bar charts of rounded bars with soft shadows (the tallest above the top grid line) and between them a dot chart of 6 series over 30 benchmark names slanted 60 degrees ("2mm", "3mm" among them); the right bar chart is the average of the dot chart |
| Korotayev_Doomsday_preprint-005.pdf | an Excel scatter plot (Word, macOS Quartz) with decimal commas: x axis 4,0 ... 0,0 (billions of years, falling to the right), log y axis 1,E-10 ... 1,E-01 on the right; 19 points, 11 of them near 0; the fitted equation y = 1,886x^-1,010 printed in the plot |
| Statistical_Test_Coverage_for_Linux.pdf | 14-page IEEE paper (pdfTeX, modified by iText) with R graphs whose labels are glyph outlines: page 6 an accumulation curve of 149 points with uncapped vertical confidence bars; page 7 a scatter of 103 open circles; page 8 six estimates with 95% intervals as horizontal grey boxes without whiskers (one of no width), category names drawn as letter outlines; page 10 a log-log CDF of 238 open circles labelled in e-notation (1e+00 ... 1e+06, 5e-04 ... 5e-01) beside a curve of 10 points; page 11 two curves of 576 points (blue solid, red dotted) with a legend of black keys; circles of a diagram and dots in the other column |
| logpaper5Rediscoveries-007.pdf | two Excel charts (PScript5, Acrobat Distiller 6): left, 37 dash markers (filled rectangles 3.1 x 0.8 pt) with vertical error bars on a log y axis (0.01 ... 100), a solid and a dotted fitted curve, the dotted one drawn as small filled pieces turned along it; right, three lines (dashed, solid, dotted) on a percent log axis with their own legend (Year 1 ... 3); the dotted Year 3 line is not extracted |
| 3576042-018.pdf | six matplotlib line charts (Fig. 5, Recall Rate@k, k = 1 ... 10), all text drawn as outlines; six series per chart (circle, square, x, plus, thin diamond, triangle) and a framed two-row legend just below each x axis; legend names are outlined letters and are not read, so series are unnamed |
| Teaching-disciplined-softdev-008.pdf | three Statistica plots of means with capped 0.95 confidence bars (Figs. 3, 4, 5); Fig. 4 has nine category labels (Exercise 2 ... Exercise 10) staggered over two rows, alternate ticks on each; markers are small images of anti-aliased blue discs with no mask; dotted grid lines through every marker |
| Seongmin-PhD-044.pdf | cairo (Firefox) thesis page with its content turned 90° anticlockwise (no /Rotate): Fig. 2.9, four ggplot figures (commons-cli, commons-csv, guava-escape, replace), each a deleted-lines panel with a legend and a log-2 time panel without one; five boxes per iteration (MOBS-UNI, -APP, -EFF, -ROS, ORBS), ORBS boxes in the deleted-lines panels flat; outliers drawn as a circle plus a black-circle glyph |
| wp_21_1036-019.pdf | R 4.0.3 ggplot2 scatter (Fig. 3): three series (filled squares, open triangles, squares with a plus) of 17 points each, every point drawn 175, 350 or 525 times over, with fitted curves; legend in the top right on grey key squares |
| w21074-042.pdf | Excel line chart (Figure 5, 2000 ... 2012) with the y labels 0% ... 100% repeated on the right side (no ticks there, labels 0.2 pt higher): one scale, no two-scales warning |
| unified-noise-bayes-019.pdf | six MATLAB scatter panels (Figure 2) whose markers were flattened into fragments: 510 circles rebuilt, each with a confidence; the N panels' log axes label the place of 1 "0" (10, 100, 250 above it), and points there read 1 |
| State_IT_Project_Management_in_UK-056.pdf | no graph: one large ruled table (Table 10, project performance by sector: 24 rows of numbers); no points, no meta file |
| ThomasBockPhD-073.pdf | pdfLaTeX thesis page with four scatter plots of plus markers (Figs. 3.7, 3.8), 26 MB of drawing instructions: 153 329 markers, many on the same coordinates (49 032 at one spot); fit annotations "RMSE: 2.14" etc. inside the plots, a stray point beside one |
| Memory_systems_cacheDRAMdisk-051.pdf | InDesign book page (Figure Ov.5): three bar charts (GCC, BZIP, PERL) of cycles per instruction against system bandwidth; each x tick labelled with a bandwidth and each group of bars with its channel configuration ("1 chan x 1 byte" slanted under the axis; "1 x 8-bit x 100 Mhz" slanted above the PERL bars); GCC and BZIP bars stacked in five segments, legend inside BZIP only; text set last letter first |
| cheyette2024limited-011.pdf | PyPDF2 page of a psychology paper (Figure 7): four ggplot panels, all text as outlines and no tick marks; (a) a scatter of 100 participants with y labels 40% and 60% only; (b) 300 translucent open rings (three exposure times) flattened into pieces, joined by grey lines, with a dotted diagonal; (c), (d) two series of 15 points with error bars, markers drawn in layers, two-key line legends |
| ArianeWuerbach-Phd-064.pdf | XeTeX thesis page (Figure 1.6): two R lattice panels side by side, Female and Male, net income against age; alternating axes (x axis at the bottom of the left panel, at the top of the right; y labels on the left only, unlabelled ticks on the right); one graph (strips, shared scales); 86 513 open circles, about ten per observation |
| Maj-Petr_PhD-077.pdf | pdfTeX page of an ACM paper (Fig. 7): four ggplot heat maps of file-hash clones (Java, C/C++, Python, JavaScript), file size against number of duplicates on log axes, grey tiles counted on log colour bars |
| 10.5445IR1000121285-038.pdf | pdfTeX thesis page (Figure 2.10): six matplotlib panels of transistor transfer curves, log current against gate voltage, seven series per panel named by V_DS values in a two-column legend inside each plot; diagrams of Figure 2.11 below |
| 2305.15675v1-015.pdf | pdfTeX page of an ACM paper (Figs. 6, 7): a matplotlib horizontal box plot of permutation importances (10 features) and three histograms, the middle one log-log; 85 MB of drawing instructions |
| BehavioralNetworkScience-121.pdf | Thesis page (Figs. 7.4, 7.5): seven R strip charts of early and late talkers, points jittered about two nominal x labels, each group mean and standard error drawn as a capped bar (an H on its side) |
| monotonicity-025.pdf | Paper page (Figs. 3-8): six Stata scatter plots, each of over 1 600 dots with a lowess curve and confidence band |
| horowitz2014-004.pdf | The same page: the points of the bottom two graphs valued by year from their unlabelled colour bars |
| 978-3-031-36060-2_2-006.pdf | Book page (Fig. 2.3): three d3 line charts of the Software Heritage archive, y axis on the right in M and B, nearly upright date labels, each curve drawn as one filled outline |
| Mohamed_Rakha_PhD-072.pdf | Thesis page (Fig. 4.4): a ggplot hexbin plot of 268 grey hexagons with a log count colour bar, quadrant labels drawn once per data row |
| ArianeWuerbach-Phd-219.pdf | Thesis page (Fig. A.8): 19 R MCMC trace plots turned a quarter turn, Arial labels with no ToUnicode map |
| 1356058.1356080-007.pdf | Paper page (Figs. 4-6): an Excel scatter plot with + and x markers, arrows labelling the + points, and two bar charts |
| 2355585.2355594-006.pdf | Journal page (Fig. 1): four matplotlib violin-plot panels stacked on one x axis of 32 benchmarks, each with its own log scale, all text and strokes outlined |
| PsychologyToPhylogeny-AnalysisCultEvo-170.pdf | Thesis page (Fig. B.3): two ggplot scatter plots sharing a y axis, the right without an axis line, x labels in millions (5M ... 20M) |
| w21074-035.pdf | Working paper page (Table 3): two ruled regression tables, no graph |
| VaskeBeaman2006-Lessonslearned-003.pdf | Journal page (Fig. 1a-1f): six bar charts without ticks, the right-hand ones labelled in two alternating rows of day counts |
| ESEUR-intro.pdf | Book chapter (16 pages, Figs. 1.1-1.20; pages 2, 6, 7, 9, 10, 11 and 16 tested): R scatter and line charts, lines clipped to the plot running beyond its limits |
| roache_fundamentals_2009-193.pdf | Book page (Tables 6.10.2-6.10.4): three Word tables ruled only under the headings and between columns, no graph |
| Sovinsky-paper-017.pdf | Paper page (Fig. 5): Stata line chart with left and right y scales, a solid and a dashed line, printed to PDF by PDF-XChange |
| PhysRevResearch.3.033169-009.pdf | Journal page (Fig. 6): a circuit diagram and two graphs with a log left scale and a linear right scale, tick labels outlined in blue and red, the colours of the series |
| Seongmin-PhD-036.pdf | Thesis page (Fig. 2.3): four R bar charts, a y scale on each side titled with a legend entry, labelled CPD/EPD/TPD points over the bars, slanted category labels |
| 2020.01.30.927558.full-023.pdf | Preprint page (Fig. 4): seven bar charts in two rows sharing each row's y scale, bars hanging from 0 with error bars, asterisks for the best levels |
| 2020.01.30.927558.full-026.pdf | Preprint page (Fig. 6): four horizontal bar charts with error bars, model names flush left |
| 2020.01.30.927558.full-030.pdf | Preprint page (Fig. 8): nine bar charts with error bars, a wide-barred panel A beside two rows of four, panel titles inside the plots |
| 2020.01.30.927558.full-048.pdf | Preprint page (Fig. S2): a heat map stored as a JPEG picture and a bar chart coloured by value, sharing a colour bar at the right; seven bar charts with error bars below |
| economies-open-intelligence-005.pdf | Paper page (Figure 2): two plotly stacked area charts of download shares, by developer and by country, each with its legend below it |
| 3832783.3834484-004.pdf | Paper page (Figure 1): three Excel bar charts of throughput changes, negative bars below a zero line with the category names under the plot |
| 460-201.pdf | Book page (Fig. 5.12): four R diagnostic plots flattened by InDesign - a Q-Q plot, two scatter plots of 37 676 open circles each, a histogram of outlined bars; 39 MB of drawing |
| 2020.01.30.927558.full-012.pdf | Preprint page (Fig. 2): four line panels in a lattice sharing axes and one legend, four scatter panels with error bars sharing a y axis, four low/high panels with error bars |
| 2602.03839v2-029.pdf | Preprint page (Figs. 13, 14): six matplotlib line charts with shaded bands, two rows of three |
| gopinath2014mutations-004.pdf | Paper page (Fig. 2): four R smoothScatter density plots in two rows of two |
| gopinath2014mutations-004.pdf (with --debug) | the catalogue of graph parts: its four heat maps of tiles |
| 2407.03385v3.pdf | A whole 28-page paper: matplotlib figures with Type 3 fonts renumbered from code 0, ten very large raster pictures, heat maps and bar charts |
| no.ntnu_inspera_146721987_149459097-031.pdf | Thesis page: two LaTeX tables drawn cell by cell, no graph |
| ESEUR-slowpages.pdf | A page of R plots with thousands of points each, lines drawn as many separate strokes |
| prob-book-171.pdf | two scatter plots of 1000 crowded filled circles each, every dot a strip of thin triangles, slightly oval (Microsoft Print to PDF); soft hyphens as minus signs; samples of Bivariate Normal (0, 0, 1, 1, 0) and (0, 0, 1, 1, 0.5) |
| no.ntnu_inspera_146721987_149459097-037.pdf | matplotlib scatter plot of 11 714 markers in two clusters; minus signs as an unnamed Type 3 glyph |
| no.ntnu_inspera_146721987_149459097-040.pdf | matplotlib scatter plot coloured by a colour bar (Library), labels in a Type 3 font of 2048 units to the em; each point valued by the colour bar |
| Keynote_LuigiLavazza_EmpiricalSoftEng-003.pdf | slide with a background of fine lines (thousands of inline image tiles), no graph |
| BehavioralNetworkScience-319.pdf | nine grids of coloured squares (spatial prisoner's dilemma), no tick labels, axis titles or legend: no graph |
| 2411.16433v1-066.pdf | Thesis page (Figs. 3.2, 3.3): 4 graphs - twelve small bar charts in a row sharing one y scale (one lattice), six scatter plots side by side (one lattice), two bar charts; category names with subscripts |
| 2411.16433v1-066.pdf (with --debug) | the ways of finding axes, run in order, and the axes each adds |
| 2411.16433v1-066.pdf (with --debug) | the steps of building graphs, run in order, and the graphs each makes |
| 2411.16433v1-066.pdf (with PDFPOINTS_SET) | a threshold changed for one run (also by its name from before its code moved); docs/THRESHOLDS.md current |
| 2411.16433v1-066.pdf (with PDFPOINTS_WHY) | the record of why each graph exists names the step behind a change |
| ArianeWuerbach-Phd-083.pdf | Thesis page (Fig. 3.1): one R plot of 19 estimates in three titled sections, True and Estimated circles drawn as Adobe Pi Std glyphs, confidence intervals as error bars |
| Energy-Efficient_GPU_AllocFreqMan-008.pdf | Paper page (Figs. 7, 8): a heat map of 400 GPUs by 61 frequencies with two marked points, a row of 61 box plots, three bar charts |
| ESEUR-102.pdf | Book page (Fig. 4.2): a network diagram of red dots and grey lines over an R scatter of 81 942 pluses (memory against date, log y) with fitted quantile lines; 100 s before, 22 s now |
| emse-20-perf-bugs-033.pdf (--errbars) | Paper page (Fig. 12): three plots of survival times with 95% intervals, x axes above the plots, y categories marked by brackets with names of two or three lines beside them |
| 2408.10327v1-008.pdf | Paper page (Figs. 4, 5): four bar charts without axis lines, each bar named by the legend entry of its colour under the chart; values read from bar heights |
| 2308.00088v1-005.pdf | Paper page (Fig. 1): an optical spectrum line (power against wavelength, frequency on top) with two diagrams below it that give no points |
| ssrn-305481-031.pdf | Paper page (Fig. 1): an Excel chart of three black dashed lines (short, long, long-and-short dashes) over years set between their ticks |
| discrate-023.pdf | Paper page (Fig. 4): model inclusion in Bayesian model averaging, 22 variables by thousands of models, 400 647 red and blue cells each with an x range (point count, meta and record checked) |
| 3368089.3417046-009.pdf | Paper page (Fig. 8): a diverging stacked bar chart of Likert answers to six questions, its stacks standing on nothing; each segment's x range written "min,max" in x_coord |
| Peruma_PhD-096.pdf | Thesis page (Figs. 6.1, 6.2): two stacked Google Sheets bar charts, the upper drawn wholly as outlines (170 bars, names numbered), the lower with text names (96 bars); only every third or second bar named |
| 2308.16729-015.pdf | Paper page (Figs. 5, 6): four ggplot box plots of energy and page load time whose category names are squashed slanted outlines that cannot be read, beside a table |
| J41-010.pdf | Paper page (Figs. 2, 3): four matplotlib survival plots of vulnerabilities on log axes, each with 11 or 15 step curves and a dot at the median; each figure one lattice (the user, 2026-12-28) |
| issta21-004.pdf | Paper page (Fig. 2): two pgfplots bar charts whose x labels are numeric ranges (1-5, 6-10 ... >100), each bar with its count written over it |
| 2503.15021v1-004.pdf | Paper page (Figs. 4, 5): two matplotlib charts of horizontal bars, SBOM filenames on a linear axis and forges on a log axis |
| 2028-36058-001-007.pdf (--value-name) | Paper page (Fig. 2): a ggplot chart of 40 stacked horizontal bars (five valence shares each) with no axis lines, ticks or grid, all text outlined, a mean valence printed beside each bar |
| agentic-compiler-auto-tuning-reinforcement-learning-008.pdf | Paper page (Fig. 3): a pgfplots chart of three marker series (squares, triangles, crossed circles) with three dashed reference lines, all keyed in one legend |
| s41586-025-09215-4-005.pdf (--errbars) | Nature page (Fig. 4): a row of three panels, nine labelled dots in an embedding, three lines over four layers, and three lines with uncapped error bars over 44 layers under two labelled dashed lines; legends above panels b and c |
| 16016-064.pdf | Paper page (Figure 1): a Stata scatter of log bonus by job level (8 433 open circles) with three percentile lines whose markers are drawn again for every point (34 468 stacked copies of each); point counts and meta file only, as a speed check |
| 1-s2.0-S0166497225000653-main-010.pdf | Paper page (Figs. 5 and 6): two ggplot stacked area charts of 41 technology fields with legends of filled squares; point counts and meta file, within 2 GB of memory and a minute |
| Eljabri-PhD-155.pdf | Thesis page (Figure 6.2): four R graphs of hazard rate curves, four colours each, drawn point by point (78 052 vertices); point counts and meta file, within 220 MB of address space |
| 2602.04824v1-008.pdf | Paper page (Figure 1): two seaborn point plots with lines (Typed, Untyped), four category names under each x axis with no tick marks, error bars without caps; run with --errbars |
| no.ntnu_inspera_146721987_149459097-060.pdf | Thesis page (Figure 26): ten seaborn scatter plots of keyword counts per file, 11 712 dots each, many stacked; point counts and meta file, within 50 s |
| 2308.08991-009.pdf | Paper page (Fig. 5): two matplotlib box plots in one graph, Number read on the left scale (Number of developers), Ratio on the right (Ratio of developers) |
| 2602.04824v1-010.pdf | Paper page (Figures 3 and 4): two seaborn 5 x 5 heat maps of Likert answers, names of two lines over and beside the maps, a colour bar with tick marks |
| (no PDF: cli.x_cell) | a floating bar range with one end at zero written as the other end alone |
| 2518106-005.pdf | Paper page (Fig. 1): a bar chart of papers per year, all text outlined, years turned a quarter between the ticks; the next figure under the caption |
| ESEUR-213.pdf | Book page: a colour-term diagram and two R line charts, each with a legend of coloured squares over its lines (Python versions against the y axis; Java features in the middle); within 60 s |
| madsk-mysql-on-itanium-020.pdf | Thesis page (Figure 3): two stacked bar charts of cycle categories, all text outlined, a shared legend of shaded and hatched boxes under them |
| ESEUR-161.pdf | Book page: cos errors as 52 473 small squares on a log axis, two scatter plots of plus markers with fitted lines; point counts and meta file (the margin captions read in full), within 50 s |
| RAPL_in_Action_Experiences-023.pdf | Journal page (Fig. 10): a gnuplot line chart of power readings (two lines, 164 044 corners) and a table; point counts and meta file, within 12 s |
| RAPL_in_Action_Experiences-013.pdf | Journal page (Fig. 3): two gnuplot panels, power on the left axis and temperature on the right, legend names to the left of their line samples; expected CSV and meta file |
| heuristics-improve-precision-erroneous-010.pdf | Journal page 10 (Fig. 2): a pgfplots stacked bar chart under a table, all text outlined, grid and cross-hatch patterns drawn tile by tile, the legend box over the bars; expected CSV, meta file and bar count |
| out-of-memory-two-pages.pdf | ESEUR-161 and RAPL_in_Action_Experiences-013 joined into two pages, read under --max-memory 300: page 1 runs out of memory and is reported and skipped, page 2 is read in full; point counts and stderr |
| Phister_DataProcessingTechEcon_2ed_1979-265-272.pdf | Book pages 265-272, scanned (Acrobat Paper Capture: pictures with invisible OCR text, some pages blank): no graph, no output, within 400 MB |
| 640000.640010-007.pdf | Paper page (Figs. 5 and 6): two HSPICE waveform plots, time 0 to 3n and voltage 0 to 800m then 1 to 1.6, solid and dotted curves, legend samples set as text; point counts and meta file |
| workload-icse-2023-007.pdf | Paper page (Fig. 2): three panels of horizontal range bars, red negative and green positive influences either side of 0, with a black tick per workload; expected CSV and meta file |
| rationality-handbook-579.pdf | Handbook page (Fig. 9.3.8): a ternary plot shaded in grey patches with a grey scale bar, no tick labels; no output, within 30 s |
| rationality-handbook-244.pdf | Handbook page (Fig. 3.3.1): two tables of grey cells side by side, no colour bar; filled squares per cell, expected CSV, meta file and counts |
| TSE19-006.pdf | Journal page (Fig. 6): six R box plots, 101 000 outliers drawn as font glyphs; expected CSV and meta file, within 30 s |
| Memory_systems_cacheDRAMdisk-062.pdf | Book page: three marker series on two y axes, each named by a description beside one end; expected CSV and meta file |
| Memory_systems_cacheDRAMdisk-602.pdf | Book page: one y axis with three note lines beside the plot's right side (no second scale); expected CSV and meta file |
| Strategies_of_Deception_UnderLies-016.pdf | Journal page (Fig. 2): four ggplot facet grids of bar charts, columns and rows named by strips; expected CSV and meta file, 34, 43, 30 and 30 bars |
| 418878main_FSWC_Final_Report-031.pdf | NASA report page (Figure 3): Excel bar chart of code size by year on a log scale, two legends to its right (series colours; missions by year); expected CSV and meta file |
| 3674805.3686691-005.pdf | ESEM paper page: two bar charts with slanted category names and each bar's count printed near its top; expected CSV and meta file |
| 1-s2.0-S2001037021003627-main.pdf | Journal paper, page 4 tested (--pages 4): a timeline of storage media and a scatter of their capacities, the same legend under both, all chart text outlined; expected CSV and meta file |
| 1408.3821v2-005.pdf | Paper page with coloured drawings, no graphs: no output |
| pgag090_supplementary_data-003.pdf | Supplementary page with two raster heat maps framed by arrows, no vector graphs: no data points |
| 0307278v2-004.pdf | Journal page (Fig. 4): two log-log scatter panels of 29 circles, tick marks mirrored on the right and top edges, one y axis linear and one log; expected CSV and meta file. The log axis's minor ticks reach two of its labels a tick off (the major ticks take them), and the bottom row of a table above the left panel is no top axis |
| SensitizationDegenChanges-010.pdf | Journal page (Fig. 1): an Excel scatter of three series (filled circles, open squares, open triangles) with the legend on the right; expected CSV and meta file. Each triangle repeats a corner and turns back at its apex; those at 0 lie a hair below the x axis, clipped only by the page |
| 2604.19400v1-015.pdf | Journal page (Fig. 3): two matplotlib line charts of four series whose x labels pair a share and a total amount, 50% (71) ... 90% (639), on every other tick; expected CSV and meta file, x written percentage,total_amount |
| 2003.04755v1-024.pdf | Journal page (Fig. 15): an R box plot of five languages at four dates with its legend close on the right; expected CSV and meta file, the legend names no second scale |
| 2401.16228v1-004.pdf | Conference page (Fig. 2): two ggplot facets of stacked bars, without strips, wide bars with text in them, the y scale beside the first only; expected CSV and meta file, one graph, the panel number in x_top_coord |
| pgag090_supplementary_data-003.pdf (page in warning) | the warning for graphs without points names the page |
| 2204.06531-006.pdf | Conference page (Figs. 5 to 9): an R line chart of two series and four ggplot histograms; expected CSV and meta file, the line legend's keys in front of its background box (no stray point) |
| 2406.11717v3-011.pdf | Paper page (Fig. 11): two matplotlib line charts of five series with legends inside, a table above; expected CSV and meta file, every line named, no top axis from the table |
| 2403.16218v4-016.pdf | Journal page (Fig. 15): two matplotlib grouped bar charts of five series with legends inside and titles above; expected CSV and meta file |
| 2605.17119v1-005.pdf | Workshop page (Figs. 1 to 3): a matplotlib log bar chart whose x labels, turned a quarter, are size bins read as categories, two line charts with second scales, two diagrams; expected CSV and meta file |
| s10664-022-10192-9-024.pdf | Journal page (Fig. 8): a ggplot facet row of seven bar panels with strips above only and one y scale; expected CSV and meta file, each strip name in x_top_coord, percentages in the bars as labels |
| 2604.20779v1-029.pdf | Preprint page (Fig. 29): four seaborn box plots with no x labels, boxes named by colour from one legend under the row; expected CSV and meta file |
| 2607.25333v1-009.pdf | Preprint page (Fig. 8): a matplotlib histogram of two series with an orange cumulative line on the orange right scale; expected CSV and meta file |
| 2609.01527v1-004.pdf | Preprint page (Figs. 2, 3): two stacked horizontal bar charts with a percent scale below and an IPC scale above; expected CSV and meta file, the IPC reading in its own column |
| 2411.16433v1-050.pdf | Thesis page (Fig. 2.3): three titled bar panels on one y scale with legends of upright patches under each; expected CSV and meta file, the panel title in x_top_coord |
| (no PDF: mypy over pdfpoints/) | static types, record keys checked against pdfpoints/model/; broken facts (a needless test of a text's size, a misspelt shape or direction, a turn of 45) are reported; no fallback does nothing (tests/check_fallbacks.py); skipped when mypy is not installed (requirements-dev.txt) |
| (no PDF: tests/check_rules.py) | rules that small functions keep on random input (hypothesis, the same input each time): the functions of parse.py that read text never fail ("²¼" once lost its page), the box and point helpers of geometry.py keep to their meaning, each scale of funcscales.py undoes itself, a copy takes the fields of its record; skipped when hypothesis is not installed |
| (record checks: month-axis, mpl-twin-axes) | PDFPOINTS_CHECK_MODEL: bad records and values out of their range (a size of 0, a shape there is not, a colour over 1, an axis with lo over hi) refused with the step named; two cases checked after every step give their usual output |
| (typeguard: 29 small cases) | PDFPOINTS_TYPEGUARD: every annotated call checked as it runs, output unchanged; the first six cases and one PDF of each program that wrote the test PDFs (those quick under typeguard and run with no options); a failure the reader catches and goes past is still reported, at exit; skipped when typeguard is not installed (requirements-dev.txt) |
| (role record: month-axis.pdf) | PDFPOINTS_ROLES: output unchanged; axis lines, ticks, tick labels, title and line legend labels claimed; the data line pieces also taken for outlined text logged as a conflict; summary written |
| (margin recorder: month-axis.pdf twice) | PDFPOINTS_MARGINS via tests/margins.sh: two copies in different directories get their own names and are matched as routes of one source; output unchanged; pages, page properties, histograms and a threshold passed as an argument recorded; verify file and summary tables written |
| (scaled thresholds: month-axis.pdf) | PDFPOINTS_SCALED: forms giving the constants (a threshold set to its own value, a derived count, an ordering already kept) leave the output unchanged; page sizes and thresholds logged; a tolerance set to the line width; unknown names and calls refused |
| 2407.03385v3.pdf (--debug) | 14 of its 28 pages paint no path and are skipped before drawing; the points are unchanged |
| 1953-02_#03-096.pdf | Scanned report page (JBIG2) with four graphs, invisible OCR text and strokes traced from the scan by Acrobat Paper Capture: no graph |
| 2000_005_001_13754-051.pdf | Report documentation page (Standard Form 298), filled in: a ruled form of numbered cells, no graph |
| 2000_005_001_13754-051.pdf (PDFPOINTS_SET) | with the two-names rule off, the cell taken for a plot is dropped as a box of a ruled form full of text |
| ESEUR-013.pdf | Book page with two R graphs in the margin: plus markers under a fitted curve; six line series named by a legend of filled squares; also run under typeguard |
| Energy-Efficient_GPU_AllocFreqMan-002.pdf | Conference page (Fig. 1, Fig. 2): two rows of 61 box plots stacked 9 pt apart, y labels in one column, sharing the lower row's x labels 500MHz ... 1700MHz slanted 74 degrees (no ticks); two scatter plots |
| mpl-scale-symlog.pdf, mpl-scale-logit.pdf, mpl-scale-logit-labels.pdf, mpl-scale-probit.pdf, mpl-scale-sqrt.pdf, mpl-scale-reciprocal.pdf | made by `tests/make_chart_kinds_pdfs.py`: axes on symlog, logit (plain labels, and matplotlib's own 10^-1, 1/2, 1-10^-1 labels), normal probability (percent), square-root and reciprocal scales; compared with the known values |
| mpl-scale-asinh.pdf, mpl-scale-pseudolog.pdf, mpl-scale-asn.pdf, mpl-scale-atanh.pdf, mpl-scale-boxcox.pdf, mpl-scale-modulus.pdf, mpl-scale-yj.pdf, mpl-scale-log1p.pdf | made by `tests/make_func_scale_pdfs.py`: y axes on asinh (matplotlib's own ticks), pseudo_log, arcsine square root (percent), atanh, Box-Cox, modulus, Yeo-Johnson and log1p scales; compared with the known values |
| mpl-bands.pdf, mpl-band-scatter.pdf | made by `tests/make_chart_kinds_pdfs.py`: lines inside translucent confidence bands, named by a legend; markers with a fitted line and its band; compared with the known values |
| mpl-combo-broken-log.pdf, mpl-combo-inset-log.pdf, mpl-combo-outlined-slanted.pdf, mpl-combo-grid-slanted.pdf | made by `tests/make_combination_pdfs.py`: features the graph steps handle apart, combined (a broken y axis over a log x axis with turned labels, an inset with a log scale, outlined labels turned 60 degrees, a shared grid with turned labels); the points compared with the values plotted |
| mpl-combo-facet-broken.pdf, mpl-combo-slanted-log.pdf, mpl-combo-twin-log.pdf, mpl-combo-facet-log.pdf, mpl-combo-bars-slanted-log.pdf, mpl-combo-grid-inset.pdf | made by `tests/make_combination_pdfs.py`: more features combined - strip-named facets each with a broken y axis, plain labels turned 30 degrees on log-log axes, twin scales linear and log told apart by colour, a 2 x 2 facet_wrap on a log scale, bars on a log scale with turned names, an inset in each panel of a grid; compared with their true values |
| mpl-combo-unread-y.pdf | made by `tests/make_combination_pdfs.py`: a scatter plot whose y ticks carry no labels, its y values written NA, and a panel of three points beside it that gives no graph; compared with their true values |
| mpl-hexbin.pdf | made by `tests/make_chart_kinds_pdfs.py`: a hexbin plot with a colour bar; the hexagons' centres compared with the known values |
| mpl-polar.pdf, mpl-radar.pdf, mpl-radar-polygon.pdf | made by `tests/make_chart_kinds_pdfs.py`: a polar plot of markers and a line; a matplotlib radar chart of two named series; an Excel-like radar chart with a polygon grid; compared with the known values |
| mpl-ternary.pdf | made by `tests/make_chart_kinds_pdfs.py`: a ternary plot with ticks and labels on its three sides (x, y, z the bottom, right and left components); compared with the known values |
| mpl-rasterised.pdf | made by `tests/make_chart_kinds_pdfs.py`: a dense scatter drawn rasterised beside a panel of vector markers; the picture in the plot must be warned of |
| dm-book-433.pdf | Book page: a log y axis labelled up to 10^338, beyond the range of a float; points up to 9×10^307 |
| 2605.01575v1-024.pdf | Paper page (Fig. 6): 13 perf plots with an IPC scale on the left and a percent scale on the right, legend names in outlines; the percentage in y_right_coord |
| 1209.1411v2-012.pdf | Preprint page (Fig. 2): three panels and an inset drawn inside the middle one; a log y axis labelled 0, 1, 100; marker series and lines; expected CSV and meta file |
| 2021-GPCE_Gabriela-010.pdf | Paper page: eight line charts in two rows of four, each with its own legend, markers drawn as rows of hairline strokes (1.2 MB); expected CSV and meta file |
| 2355585.2355594-027.pdf | Paper page: two violin plots stacked, sharing the categories of the lower: one lattice (the user, 2026-12-24); expected CSV and meta file |
| 2510.06844v1-028.pdf | Paper page: two ggplot facet grids of 4 x 4 line panels, each panel with its own y axis, legend above; expected CSV and meta file |
| 2609.07542v1-011.pdf | Paper page: a matplotlib bar chart of three bars, two taller than the top grid line; expected CSV and meta file |
| 2609.19924v1-0017.pdf | Paper page: twelve matplotlib panels in three rows of two pairs, x labels under the bottom row and y labels left of each pair; expected CSV and meta file |
| 460-066.pdf | Book page: an R scatter plot of four districts and an R lattice plot of four panels; expected CSV and meta file |
| 3626717-019.pdf | Paper page: two matplotlib plots with broken y axes, the left one with unlabelled x ticks; expected CSV and meta file |
| Bach-PhD-132.pdf | Thesis page: two pgfplots charts with margin captions; overlapping coverage areas, vertical bar marks as markers, a legend with centred labels, a right ratio scale whose 1.1 tick is hidden, callout labels; the lower chart x range read from its description; expected CSV and meta file |
| BanditAlgorithms_book-102.pdf | Book page: pgfplots smooth curves (one dotted), legend outside the plot, a flask icon in the margin; expected CSV and meta file |
| BassModelWithExplanatoryParameters-003.pdf | Paper page: two Excel line charts, x labels Ts-5 ... Ts+25 read as offsets, a dotted curve drawn as tiny parallelograms; expected CSV and meta file |
| BayesianModelsCog_ReverseEngMind-445.pdf | Book page: six small bar charts, figure codes as x categories, white bars drawn as open outlines, one shared legend; expected CSV and meta file |
| BehavioralNetworkScience-303.pdf | Book page: R bar chart of two categories and a scatter plot in a Separation colour; expected CSV and meta file |
| cbook1_2-1507.pdf | Book page: troff graphs, crosses set as Symbol-font text, lines in short pieces; expected CSV and meta file |
| cbook1_2-083.pdf | Book page: troff graph, crosses set as text and an open circle over two curves; expected CSV and meta file |
| Google-consumer-workloads-data-movement-004.pdf | Paper page: an Office stacked bar chart with outlined, hatched segments and two charts drawn as pictures; expected CSV and meta file (0.51 MB) |
| CPP-11-06-004.pdf | Paper page: an event timeline, six dated ticks with event names; expected CSV and meta file |
| download-documents-144.pdf | Report page: a ruled table of text, no graph (0.66 MB) |
| EarlyComputerIndustry-065.pdf | Book page: a bar chart of floating stacks named by labels inside the segments; expected CSV and meta file |
| Employee_Retention_and_Turnover-239.pdf | Book page: hazard curves with open box markers and stepped survival curves, series named by callouts with arrows; expected CSV and meta file |
| fmcad-2016-proceedings-140.pdf | Paper page: six tiny routing grids with X marks and red dots; expected CSV and meta file |
| gordon_cpu-014.pdf | Paper page: two bar charts of paired bars named by arrows; expected CSV and meta file |
| langdon_2022_TELO-019.pdf | Paper page: gnuplot step traces and a step histogram on log scales; expected CSV (gzipped, 58 KB) and meta file |
| 1217935.1217942-011.pdf | Paper page: eleven bar charts, histograms with crowded labels and a log bar chart; expected CSV and meta file |
| logpaper4DynamicCodecoveraage-007.pdf | Paper page: plus markers under three fitted curves; expected CSV and meta file |
| Memory_systems_cacheDRAMdisk-342.pdf | Book page: two diagrams, no graph |
| Gold_1-s2.0-S016764232400131X-main-031.pdf | Paper page (1.5 MB): two matplotlib line charts drawn as outlines, x labels turned 60 degrees and overlapping, a y axis broken twice; expected CSV and meta file |
| phd-thesis-048.pdf | Thesis page: a ggplot column of sixteen panels of horizontal bars named by strips on the right, values printed at the bar ends; expected CSV and meta file |
| argumentative_theory-predictions_evidence-007.pdf | Paper page: three Office bar charts whose bars are gradient shadings in clip rectangles with shadow pictures; expected CSV and meta file |
| 16016-065.pdf | Paper page (Figure 2): four Stata panels from Word, red circles with confidence bars; expected CSV and meta file, and with --errbars |
| small-steps-OBHDP-ECformat-034.pdf | Paper page: four ggplot calibration plots, circles labelled with their shares; expected CSV and meta file |
| multiparty-tangrams-005.pdf | Paper page (Figure 5): a ggplot lattice of two rows of five panels on shared scales (one graph), coloured circles and black means; expected CSV and meta file |
| Liyanage_PhD-051.pdf | Thesis page: two ggplot facet grids of three rows by six panels, outlined strips on top and down the right, each grid one graph; expected CSV and meta file |
| 2310.07991-003.pdf | Paper page: four matplotlib bar charts close together, category names with subscripts, counts printed over the bars; expected CSV and meta file |
| 2355585.2355594-022.pdf | Paper page: seven violins lying down with boxes inside, row names drawn as outlines; expected CSV and meta file |
| 2604.07769v1-006.pdf | Paper page: a ruled table, eight line charts sharing one legend, an annotated heat map; expected CSV and meta file |
| 2610.03095v1-019.pdf | Paper page: sixteen annotated seaborn heat maps in a four by four grid, one colour bar; expected CSV and meta file |
| BEHROOZI_PhD-107.pdf | Thesis page: a seaborn box plot, two dodged boxes, outlined labels, no x ticks; expected CSV and meta file |
| experimental_psychology-book-450.pdf | Book page: two lines of shaded balls over two categories, the y axis from its labels; expected CSV and meta file |
| ISCME2019Zeinab-008.pdf | Paper page: six seaborn box plots on log scales, quartiles of 0 drawn far off the plot; expected CSV and meta file |
| Thesis_SJ_Final2020-147.pdf | Thesis page: a Word bar chart of three series with error bars and a legend; expected CSV and meta file |
| RankPseudo-RankIndependentObs-282.pdf | Book page: ten Statistica box plots by dose and sex, categories named in two rows (M F over the axis line, P D1 ... D4 under it), median squares, arrowed axes; expected CSV and meta file |
| BayesianModelsCog_ReverseEngMind-505.pdf | Book page: a 5 x 5 ggplot facet_wrap of MCMC traces, numbered strips over the panels, shared scales; expected CSV (gzipped) and meta file |
| ICSE24_Extrapolation-009.pdf | Paper page (553 KB): two ggplot lattices, box plots in two columns named by row strips (one graph), and a 2 x 5 facet_grid of line charts on one x scale and a y scale for each row (one graph) named by strips; expected CSVs and meta file |
| 2510.06844v1-039.pdf | Paper page: two 7 x 7 correlation matrices without colour bars, the lower one with each cell cut into four valued triangles; expected CSV and meta file |
| electronics-11-03827-016.pdf | Journal page (1.6 MB): twelve Excel stacked area charts with slanted outlined month labels and a legend under each, and a figure drawn below the page; expected CSV and meta file |
| 011315f5f112ab2d754ce2d45a6d3e13585f-012.pdf | Paper page: an Excel line chart of four series with markers and an inside legend, over a table; expected CSV and meta file |
| 0307278v2-007.pdf | Paper page: two scatter plots with a fitted line and a slope triangle each; expected CSV and meta file |
| 0609184v2-003.pdf | Paper page: a line chart with an inset, and six panels titled inside their top right corners; expected CSV and meta file |
| 0905.3296v1-006.pdf | Paper page: two log-log CCDF plots of stars and crosses on dotted grids; expected CSV and meta file |
| 0802.2306v1-004.pdf | Paper page: fourteen panels of dots and fitted curves, titled inside their top right corners; expected CSV and meta file |
| s10664-022-10192-9-032.pdf | Journal page (Fig. 10): twelve ggplot bar panels in four groups of three strips, value printed on each bar, slanted category names; expected CSV and meta file, one graph with each strip name in x_top_coord and its group in x_top_group, bars of 0 read |
| 2612.13254v1-029.pdf | Paper page (Fig. 15): six matplotlib stacked area panels in two rows, the x numbers under the bottom row only; expected CSV and meta file, six graphs of seven series |
| SoftwareCostEstMetricsManualDefenseSystems-103.pdf | Book page (Fig. 5.19): pgfplots bar chart with printed counts and two-line names, a residual scatter and a log scatter with a fitted line; expected CSV and meta file |
| dm-book-596.pdf | Book page: pgfplots Beta densities, three Gaussian heat maps with a shaded colour bar, three ternary plots (not read); expected CSV and meta file |
| AnalAppTypeDomainProductivity-133.pdf | JMP report page drawn as outlines: one plot of four points on a category axis whose ticks stand between the categories; expected CSV and meta file, names AIS, ENG, MS and RT |
| 2016syllogisms-indvl-diffs-003.pdf | Conference page (843 KB): three grey tables of 64 syllogisms by 9 responses, no colour bar, each cell filled and outlined in one path, names turned 55 degrees about their middles, each table named under it; expected CSVs and meta file |
| w11093-031.pdf | Working paper page: three series stacked in one frame divided by rules, scales right, left, right, thick lines drawn as filled outlines in pieces, years 1890 then 00 ... 2000; expected CSVs and meta file |
| Fuchs_PhD-062.pdf | Thesis page: a stencil diagram of green grids over a matplotlib log-log scatter of seven series (hexagon markers among them) named by a legend of process sizes, turned y labels off their decades, call-out boxes and arrows; expected CSV and meta file |
| 2510.06844v1-047.pdf | Paper page: a ggplot grid of 25 heat maps (tools by projects), no colour bar, rows ticked but unnamed, strips on top and at the right, one graph; expected CSVs and meta file |
| 3030207.3030221-007.pdf | Paper page: four Excel tables of shaded cells (two over two, scenario names over groups of columns, some cells with printed values) and four bar charts with error bars and a legend; expected CSVs and meta file |
| dm-book-640.pdf | Book page: a pgfplots ternary plot of four filled regions parted by white lines, legend at the top right; expected CSV and meta file |
| 10.1515_lingvan-2022-0035-004.pdf | Paper page: two TikZ heat maps with all text drawn as outlines, a JPEG colour bar on the right, x labels at the top; expected CSVs and meta file |
| Ernkvist_PhD-090.pdf | Thesis page: an Excel line chart of three series drawn as round-capped outlines (one dashed), years turned between the ticks, legend under the axis; expected CSV and meta file |
| zheng-phd-143.pdf | Thesis page: two Origin line charts in forms, each with its own legend, program names close together under the ticks; expected CSVs and meta file |
| Ernkvist_PhD-109.pdf | Thesis page: an Excel line chart of three series drawn as filled outlines (one dashed, its dashes bent round the corners), legend under the axis; expected CSV and meta file |
| 3688844-018.pdf | Paper page: six Origin scatter plots with fitted lines and a legend inside each, drawn in a form; expected CSVs and meta file |
| FSE21-010.pdf | Paper page: two ggplot facet grids of three rows by six panels, strips on top and at the right, a legend under each grid; expected CSVs and meta file |
| s10664-022-10192-9-033.pdf | Journal page: ggplot facet_wrap of seven box-plot panels in four rows (XD alone in the last), a legend of two-line labels underneath; expected CSV and meta file |
| 2309.13638-013.pdf | Paper page: ggplot facet grid of two rows by seven bar charts with error bars, outlined strips (one graph), zero bars; expected CSVs and meta file |
| dpqv-022.pdf | Paper page: ggplot facet grid of two by two panels, lines between error bars with tiny markers, outlined strips (one graph), legend at the right; expected CSVs and meta file |
| Google-consumer-workloads-data-movement-005.pdf | Paper page: two Excel line charts, x labels turned, lines filled outlines with round caps and joins; expected CSVs and meta file |
| EarlyComputerIndustry-067.pdf | Book page: floating stacks of rental ranges with no legend, one column on the baseline, names printed in the segments; expected CSV and meta file |
| evolution-debian-linux-software-net-005.pdf | Journal page: six matplotlib scatter plots, an inset with its own legend, markers converted to outlines, a dotted rule down the margin; expected CSVs and meta file |
| icsme22-007.pdf | Paper page: ggplot2 single violin with an inner box, horizontal stacked bars in numbered rows; expected CSVs and meta file |
| Maj-Petr_PhD-135.pdf | Thesis page: a matplotlib ridgeline turned on its side, slanted year labels; expected CSV and meta file |
| logpaper5Rediscoveries-008.pdf | Paper page: two Excel line charts through PScript5, solid, dashed and dotted lines drawn as filled pieces, boxed legends; expected CSVs and meta file |
| Memory_systems_cacheDRAMdisk-788.pdf | Book page: a category line chart with square and diamond markers, legend samples of dash, key and dash; two histogram line plots with dashed average lines; expected CSVs and meta file |
| Modern_Directional_Statistics-054.pdf | Book page: four contour plots drawn mostly as JPEG 2000 tiles; picture warnings; expected CSVs and meta file |
| paper2-011.pdf | Paper page: a matplotlib plot of eight curves, legend in a white rounded box; expected CSV and meta file |
| phd-thesis-055.pdf | Thesis page: a ggplot2 facet grid of 11 by 4 panels with tall column strips and free x scales, under a dendrogram; expected CSV and meta file |
| prob-book-232.pdf | Book page: three histograms of open stroked bars on a zero line above the axis; expected CSVs and meta file |
| s10664-023-10339-2-027.pdf | Journal page: five ggplot2 bar charts of two outlined category names, a turned y title; expected CSVs and meta file |
| SamplingDesign_and_Analysis-318.pdf | Book page: an S-PLUS box plot (white band medians, bracket caps) and a scatter of circles of several sizes; expected CSVs and meta file |
| ssrn-282172-031.pdf | Paper page: two Excel line charts of solid, long-dashed and short-dashed lines; expected CSVs and meta file |
| 2020-sbes-003.pdf | from the user, 2026-12-22: a row of three and a row of three titled ggplot2 violins holding box plots, (a) to (f), one category each under one row of ticks, each on a y scale of its own: six graphs, the five points of each box; expected CSV and meta file |
| 2355585.2355594-010.pdf | from the user, 2026-12-22: a 2 x 4 grid of titled matplotlib scatters, every letter outlined, grey dots and black pluses, scales of their own: one lattice named by the titles, the two series named by the caption alone; the first column's minus signs cut short by the figure's edge; expected CSV and meta file |
| 2503.19548v3-004.pdf | from the user, 2026-12-22: a line chart, and box plots of ten years on a scale linear to 5 and logarithmic beyond (0 1 2 3 4 5 10 100 1000 10000); expected CSV and meta file |
| 2612.26678v1-018.pdf | from the user, 2026-12-22: five charts and a heat map drawn as one picture, its values printed over it as text: 60 cells valued by their numbers; expected CSV and meta file |
| 2612.26678v1-019.pdf | from the user, 2026-12-22: 30 stacked horizontal bars named in two columns, 15 models each with and without the oracle, no y axis line, and a dot strip beside them on the same rows with its medians; expected CSV and meta file |
| 3510003.3510230-006.pdf | from the user, 2026-12-22: ggplot2 facet_wrap of 17 small scatters, 4 x 4 and one under them, log y scales of their own, x labels in thousands running into each other or rounded alike: one lattice named by its strips; libgit2's four labels all read 2.4k, so its x values are good to their rounding only (warned); expected CSV and meta file |
| AnalAppTypeDomainProductivity-078.pdf | from the user, 2026-12-22: JMP's oneway plot, 300 points over four categories each as wide as its share of the data, names outlined; the comparison circles beside it and the table under it give nothing; expected CSV and meta file |
| Maj-Petr_PhD-071.pdf | from the user, 2026-12-22: a 2 x 2 grid of titled ggplot2 histograms on log1p x scales, the y description at the rows' starts only: one lattice; the table under it gives nothing; expected CSV and meta file |
| PhysRevA.104.012214-007.pdf | from the user, 2026-12-22: twelve panels of five lines each, every stroke an outline, four of the five lines dashes in one path; the two scatters under them are pictures (warned); expected CSV and meta file |
| cheyette2024limited-006.pdf | from the user, 2026-12-22: ggplot2 facets, 3 x 3, of 15 curves each, converted by Illustrator to outlines of their strokes with slivers of flattened tints over them: one lattice named by its strips (the alpha set in SymbolMT by glyph numbers), 19 places a curve; expected CSV and meta file |
| technology-and-development-exploration-data-034.pdf | from the user, 2026-12-22: four sets of ggplot2 line graphs with grey confidence bands, 12, 22, 12 and 22 panels, titles of up to eight lines, scales of their own both ways, y numbers over the grid lines: four lattices (the user); expected CSV and meta file |
| ssrn-282172-029.pdf | from the user, 2026-12-22: no graph, a table of growth rates ruled cell by cell; its columns' numbers beside the row rules were six bar charts |
| pgag090_supplementary_data-010.pdf | from the user, 2026-12-22: no graph, two Word tables of model output ruled cell by cell; three bar charts were read in them |
| RankPseudo-RankIndependentObs-252.pdf | from the user, 2026-12-24: a scatter plot with error bars at the numbers 1, 2 and 5, evenly spaced on no known scale, every point at one of them: the numbers are names; expected CSV and meta file |
| 21584_ProofOptimizer_Training_-007.pdf | from the user, 2026-12-24: a 2 x 2 grid of scatter plots, a title over each and a y description for each row: one lattice; a larger scatter plot on its own scales apart; expected CSV and meta file |
| 2355585.2355594-011.pdf | from the user, 2026-12-24: two rows of violin plots one above the other over one row of slanted benchmark names, each with its own y description: one lattice; expected CSV and meta file |
| 2505.02346v1-006.pdf | from the user, 2026-12-24: three rows of seven charts, a name under each: stacked bars, bars of two machines on one foot, box plots; each row one lattice; the series named by swatches in the caption's last line; expected CSV and meta file |
| 2605.22535v1-018.pdf | from the user, 2026-12-24: a 2 x 4 grid of titled scatter plots on broken x axes, the title repeated under each: one lattice; expected CSV and meta file |
| 347-017.pdf | from the user, 2026-12-24: no vector graph, the page is one JPEG picture of a table and a scatter plot |
| AnalAppTypeDomainProductivity-115.pdf | from the user, 2026-12-24: no graph, a table with headings over its sections |
| 2411.16433v1-211.pdf | from the user, 2026-12-24: a row of eight bar charts, a line over each and a heading over each pair; four scatter plots under the pairs with one legend at their right; three heat maps of printed values sharing their row names: three lattices; expected CSV and meta file |
| Coordination-and-Power-031.pdf | from the user, 2026-12-24: no graph, a ruled table of words; a graph of no height among its rules put in reading order without end (over ten minutes, now a second) |
| cheyette2024limited-010-12.pdf | from the user, 2026-12-24: three ggplot2 pages through Illustrator, minutes a page before: two scatter plots with one legend, each mark drawn 200 times over (one lattice named by its y descriptions); four plots of their own; a 3 x 3 grid of 15 curves (one lattice, titles over the columns, strips beside the rows); expected CSV and meta file |
| Teaching-disciplined-softdev-009.pdf | Journal page: three STATISTICA plots of means with error bars joined by a line, a table above; expected CSVs and meta file |
| technology-and-development-exploration-data-031.pdf | Paper page: two ggplot2 charts of horizontal arrows on a log axis, names of several lines; expected CSVs and meta file |
| va_Pietri_Antoine-217.pdf | Thesis page (821 KB): four matplotlib scatter plots drawn as pictures with vector legends; nothing written, warnings and meta file |
| vub-tr-soft-20-08-006.pdf | Report page: two seaborn letter-value (boxen) plots; expected CSVs and meta file |
| yang2010-003.pdf | Journal page: a bar chart with error bars and a line drawn as one picture, a vector legend; nothing written, warnings and meta file |
| zheng-phd-129.pdf | Thesis page: three stacked R scatter panels, every text drawn as outlines, sharing one category axis; expected CSVs and meta file |
| Mohamed_Rakha_PhD-101.pdf | Thesis page: nine R bean plots of two halves named inside their frames; expected CSVs and meta file |
| LLMisBoxChocolatesNon-determinis-05.pdf | Paper page: five seaborn box plots with slanted names, boxes standing on 0; expected CSVs and meta file |
| rsif.2022.0570-006.pdf | Journal page: four plots drawn as pictures inside vector axes; nothing written, warnings and meta file |
| fuzzing-effectiveness-004.pdf | Paper page: an R lattice of 32 line panels and two ggplot2 violins named only by their titles; expected CSVs and meta file |
| Krueger_PhD-066.pdf | Thesis page: seven ggplot2 violins drawn as outlines, parted into three named groups by dotted lines; expected CSV and meta file |
| HasanHassan-PhDMarch2023-054.pdf | Thesis page: three Excel line charts, x labels turned a quarter, legends of numbers; expected CSVs and meta file |
| variability-ibm-2006-002.pdf | Journal page: a JPEG heat map with a range-labelled colour key drawn as a picture, two trajectories over it; expected CSV (gzipped) and meta file |
| C61-008.pdf | Paper page: nine ggplot2 theme_minimal plots, no axis lines, labels in a 1.75 pt font; expected CSVs and meta file |
| diss_finalfinal-138.pdf | Thesis page: two matplotlib plots of notched boxes, the left with notches past the quartiles; expected CSVs and meta file |
| stress-ggplot-title-joined.pdf, stress-negative-bars.pdf, stress-grid-panel-scale.pdf, stress-annotate-arrows.pdf | made by `pdf-stress/pdf-stress.sh` (one case each, known values): ggplot2 bars with the axis title under the middle name; base R bars below zero; a matplotlib 2x2 grid whose top left y axis runs on through a corner tick; matplotlib annotate arrows; expected CSVs and meta files |
| stress-floating-numbered-years.pdf, stress-pgf-floating-past-grid.pdf, stress-ggplot-dotted-grid-bars.pdf, stress-seaborn-slim-violins.pdf, stress-ggplot-minimal-violins.pdf, stress-heat-maps-one-row.pdf, stress-corner-tick-lattice.pdf, stress-narrow-stack.pdf, stress-octave-outlines-panels.pdf, stress-arrow-lattice.pdf, stress-bars-behind-inset.pdf, stress-gnuplot-grouped-years.pdf | made by `pdf-stress/pdf-stress.sh` (seed 1, 27 December 2026): the values drawn are known |
| damaged-hang.pdf | stress-gg-one-violin-each.pdf with ten commands spoiled (`tests/check_damaged.py`): pdfgraph2csv did not finish |
| stress-classic-facets.pdf, stress-right-axis-open-box.pdf, stress-title-over-y-axis.pdf | made by `pdf-stress/pdf-stress.sh --set ordinary` (known values): two theme_classic panels with one y axis; a base R open box with its y axis at the right; a title flush left over the y axis; expected CSVs and meta files |
| stress-stacked-area-mpl.pdf, stress-stacked-area-octave.pdf, stress-seaborn-violin.pdf, stress-hbar-ticks.pdf | made by `pdf-stress/pdf-stress.sh`: stacked areas of seven places (matplotlib stackplot, Octave area); seaborn 0.13 violins with inner boxes; ggplot2 horizontal bars with stroked ticks; expected CSVs and meta files |
| stress-one-box.pdf, stress-one-bar.pdf, stress-flat-lines.pdf | made by `pdf-stress/pdf-stress.sh`: a box plot and a bar chart of one category; three constant line series; expected CSVs and meta files |
| stress-ggplot-wide-caps.pdf, stress-octave-one-bar.pdf, stress-ggplot-one-box.pdf, stress-seaborn-boxen.pdf, stress-baser-heat-clips.pdf, stress-octave-decagons.pdf | from the user's pdf-stress bundle of 2026-12-15 (Linux Mint): ggplot2 error bars with wide caps, one shorter than its dot (--errbars); an Octave bar of one category; a ggplot2 4.0 box of one category; seaborn 0.13 letter-value plots; a base R heat map, each cell clipped to itself; Octave circles drawn as decagons; expected CSVs and meta files |
| stress-ggplot-one-notched.pdf, stress-seaborn-one-violin.pdf, stress-mpl-one-violin.pdf, stress-mpl-violin-outline.pdf, stress-excel-hbar-axis.pdf | from the same bundle (the last redrawn here): a ggplot2 notched box, a seaborn violin, a matplotlib violin with a box over it and a matplotlib violin outline, each of one category; Excel horizontal bars printed by LibreOffice; expected CSVs and meta files |
| stress-baser-open-arrows.pdf, stress-baser-one-box.pdf, stress-baser-one-hbar.pdf, stress-mpl-svg-one-bar.pdf, stress-octave-ring-fill.pdf, stress-mpl-short-step.pdf | from the user's pdf-stress bundle of 2026-12-15 made with --seed 2: base R arrows with open heads; base R box and horizontal bar of one category; a matplotlib SVG bar of one category; Octave markers stroked before they are filled (--errbars); a matplotlib step line of three values; expected CSVs and meta files |
| stress-ggplot-violin-boxes.pdf, stress-seaborn-one-boxen.pdf, stress-seaborn-boxen-year.pdf, stress-seaborn-boxen-grid.pdf, stress-metapost-bullets.pdf | from the same bundle (the last drawn here by `pdf-stress.sh`, metapost/mps): ggplot2 violins holding box plots; seaborn letter-value plots of one category and with grid lines only; a MetaPost graph.mp scatter of TeX bullets; expected CSVs and meta files |
| stress-ggplot-svglite-hbar.pdf, stress-baser-heat-pixels.pdf, stress-pgfplots-wide-bins.pdf, stress-gnuplot-svg-one-bar.pdf, stress-lattice-bwplot.pdf, stress-ggplot-heat-runon.pdf, stress-mpl-inkscape-band.pdf | from the user's pdf-stress bundle of 2026-12-15 made with --seed 3: ggplot2 horizontal bars as thick as their rows; a base R heat map of one pixel a cell; a pgfplots histogram of three wide bins; a gnuplot bar of one category; lattice bwplot boxes with dot medians; a ggplot2 heat map whose 25 names run together; a matplotlib band of three points through Inkscape; expected CSVs and meta files |
| stress-mpl-pgf-band.pdf, stress-mpl-pgf-floating.pdf, stress-ggplot-svg-hbar-outlined.pdf, stress-grap-one-bullet.pdf, stress-ggplot-dense-squares.pdf | from the user's pdf-stress bundle of 2026-12-15 made with --set all --seed 4: a matplotlib band through pgf; floating bars, one near the baseline; ggplot2 bars with outlined names through SVG; a grap scatter of one bullet; 25 000 crowded squares (was a timeout; expected CSV gzipped); expected CSVs and meta files |
| stress-mpl-inline-label.pdf, stress-mpl-crowded-years.pdf, stress-mpl-annotate-arrow.pdf, stress-baser-tikz-plus-errbars.pdf, stress-gnuplot-cairolatex-joined-names.pdf | from the user's pdf-stress bundle of 2026-12-15 made with --set all --seed 5: a line named inline at its end; crowded year labels; an annotation arrow; plus markers on error bars (--errbars); 25 names run together; expected CSVs and meta files |
| stress-gnuplot-ps-marker-halos.pdf, stress-mpl-centred-slanted-dates.pdf | from the user's pdf-stress bundle of 2026-12-15 made with --set all --seed 6, and drawn here with seed 6: gnuplot PostScript error bars whose dots each lie on a white halo (--errbars); matplotlib month labels turned 25 degrees and centred on their ticks; expected CSVs and meta files |
| stress-ggplot-svg-slanted-points.pdf, stress-reportlab-one-bar.pdf, stress-pgfplots-cdot-labels.pdf | from the same seed 6 bundle: ggplot2 SVG labels outlined and turned 45 degrees, their decimal points small diamonds; a reportlab bar chart of one bar, its name between ticks at the line ends; pgfplots labels 2 · 10 with a raised exponent (--errbars); expected CSVs and meta files |
| stress-ggplot-svglite-one-box.pdf, stress-mpl-numbered-legend.pdf, stress-mpl-pgf-cross-errbars.pdf | from the user's pdf-stress bundle of 2026-12-16 made with --seed 8: a ggplot2 box of one category whose y axis has two labels; a matplotlib legend named 3, 2, 1 by the frame, each marker on a line sample; cross markers on error bars as long as their arms (--errbars); expected CSVs and meta files |
| stress-mpl-pgf-numbered-legend-out.pdf, stress-base-r-five-series-errbars.pdf | from the user's pdf-stress bundle of 2026-12-16 made with --seed 9: a matplotlib pgf legend outside on the right, its series named 1, 2, 3; base R error bars of five series overlapping at each x, each marker taking the bars of its own colour (--errbars); expected CSVs and meta files |
| stress-seaborn-boxen-one-slanted.pdf | from the user's pdf-stress bundle of 2026-12-16 made with --seed 10: a seaborn letter-value plot of one category, its name turned 25 degrees about its middle (one category with slanted names found no x axis, 297 cases); expected CSV and meta file |
| stress-ggplot-log-bar-on-one.pdf, stress-svg-numbered-legend-dots.pdf | from the user's pdf-stress bundle of 2026-12-16 made with --seed 11: a ggplot2 bar on a log axis standing on the line of 1 (one-bar log cases found no points); a legend of dots named 3, 2, 1 with keys as big as their labels (numeric legends counting down, keys over 8 pt); expected CSVs and meta files |
| stress-reportlab-line-swatches.pdf, stress-mpl-wkhtml-no-tounicode.pdf, stress-mpl-pgf-open-errbars.pdf | from the user's pdf-stress bundle of 2026-12-16 made with --seed 12: reportlab lines named by square swatches inside the plot (read as a marker chart of three keys); matplotlib through wkhtmltopdf with no ToUnicode map, cmap or glyph names (no labels read); matplotlib pgf open circles filled at alpha 0 and stroked (read filled black); expected CSVs and meta files |
| stress-ggplot-column-strips.pdf, stress-ggplot-white-strips.pdf, stress-ggplot-svg-unread-strips.pdf | from the user's pdf-stress bundle of 2026-12-16 made with --seed 13: ggplot2 lattices on fixed scales whose strips were not found - stacked in a column, white and outlined, their names glyph outlines not read - so each panel was a graph of its own; expected CSVs and meta files |
| stress-mpl-hbar-long-names.pdf, stress-mpl-date-days.pdf, stress-mpl-one-hbar-background.pdf, stress-seaborn-errbars-ticks.pdf, stress-wkhtml-month-year.pdf, stress-seaborn-pdftocairo-type3.pdf | from the user's pdf-stress bundle of 2026-12-17 made with --seed 14: matplotlib horizontal bars of 41-character names; a matplotlib date axis drawn in days (read in days); one matplotlib hbar over the white axes background; two seaborn series of error bars at one x over black ticks (--errbars); wkhtmltopdf month names and years set glyph by glyph; a seaborn bar after pdftocairo, its Type 3 fonts mapping every glyph to U+FFFD; expected CSV and meta file each |
| mpltest-boxplot-one.pdf, mpltest-bar-three.pdf, mpltest-barh-three.pdf, mpltest-two-point-line.pdf, mpltest-hist-log-outlines.pdf | from mpl-tests (matplotlib's own image tests saved as PDFs, scratch-tools/mpl-tests), 2026-12-17: one box plot with only "1" under it; three bars 0.8 wide on a number scale; the same turned (made like it); ax.plot([1, 2]) alone; hist(fill=False, log=True), its bar outlines left open; expected CSV and meta file each |
| mpltest-line-and-dot.pdf | from mpl-tests, 2026-12-17: matplotlib's test_not_covering_scatter_transform, a line and one scatter point of its colour, each named by the legend; expected CSV and meta file |
| mpltest-power-offset.pdf | made like the mpl-tests case autoscale_tiny_range (its third panel), 2026-12-17: a line from 1 to 1 + 1e-13, its y axis note "1e-12+10e-1" a power and an offset in one text; expected CSV and meta file |
| stress-mpl36-glyph-form-names.pdf, stress-base-r-no-ticks.pdf, stress-base-r-font3.pdf, stress-ggplot-font3.pdf, stress-ggplot-area-padding.pdf, stress-ggplot-month-names.pdf | from the user's pdf-stress bundle of 2026-12-17 made with --seed 16 (the R cases redrawn here with R 4.3.3): matplotlib 3.6.3 names with letters drawn as glyph forms; base R axis lines without ticks; base R and ggplot2 text at 3 pt; ggplot2 stacked areas with stat_align padding; ggplot2 month names without a year; expected CSV and meta file each |
| stress-gnuplot-two-line-names.pdf, stress-lo-slanted-glyph-names.pdf, stress-lo-plus-outline.pdf, stress-lo-cross-outline.pdf, stress-lo-no-tounicode.pdf, stress-ggplot-sliver-violins.pdf, stress-ggplot-asym-errbars.pdf, stress-ggplot-no-lines.pdf | from the user's pdf-stress bundle of 2026-12-18 made with --seed 17: gnuplot names of two lines; LibreOffice names slanted 45 degrees glyph by glyph; LibreOffice plus and cross markers as 12-corner outlines; LibreOffice TrueType subsets without ToUnicode; ggplot2 sliver violins with box plots; ggplot2 asymmetric error bars; ggplot2 with no axis lines and a page-sized background; expected CSV and meta file each |
| stress-baser-bare-columns.pdf, stress-baser-dot-ticks.pdf, stress-baser-names-beside-table.pdf, stress-pstricks-dots.pdf, stress-baser-ps-band.pdf, stress-ggplot-free-bars-lattice.pdf, stress-grap-drifting-line.pdf, stress-grap-overstruck-dots.pdf, stress-baser-names-only-x.pdf, stress-octave-outlines-first.pdf | from pdf-stress, seed 18 bundle (2026-12-21): base R bars with no axes, base R axes of ticks of no length, base R names beside a table, PSTricks' dot font, a base R band drawn opaque through postscript, a ggplot2 lattice of free bar charts, a grap line drawn in drifting pieces, grap's overstruck bullets, base R names alone under box plots, Octave's outlines stroked before their fills; expected CSV and meta file |
| stress-seaborn-alike-keys.pdf, stress-mpl-point-under-legend.pdf, stress-mpl-shared-grid.pdf | from pdf-stress, seed 20 bundle (2026-12-21): a framed seaborn legend of numbered keys all alike, a matplotlib point hidden under the legend beside a key, a matplotlib 3 x 3 grid on shared scales; expected CSV and meta file |
| gg-path-category-y.pdf, gg-switched-strips.pdf, gg-legend-inside-centre.pdf, gg-legend-inside-corner.pdf, gg-free-space-facets.pdf, gg-free-space-turned-names.pdf, gg-wrap-row.pdf, gg-month-day-dates.pdf, gg-probit-three-labels.pdf, gg-boxplot-key-backgrounds.pdf | from ggplot2 3.4.4's own visual tests (tests/testthat, run by scratch-tools gg-tests): paths over a category axis; switched facet strips; legends inside a bar chart; free-space facets, also with names turned up the page; a facet_wrap row; month/day dates; a probit axis of three labels; box plot keys on grey backgrounds; expected CSV and meta file each |
| gg-violin-dodged.pdf, gg-violin-fill-overlap.pdf, gg-violin-flipped-dodged.pdf, gg-violin-number-x.pdf | from ggplot2 3.4.4's visual tests (geom-violin, run by scratch-tools gg-tests): violins dodged by fill about one category and about three (overlapping); dodged violins lying under coord_flip; one violin on a number x axis; expected CSV and meta file each |
| ISCME2019Zeinab-007.pdf, Generalized_Linear_Models_in_R-book-045.pdf | a category axis of release numbers cut by dashed lines; titled figures of panels on one scale (a row of three, two by two) read as lattices named by their titles; line keys without markers name plain lines; expected CSV and meta file each |
| Thesis_SJ_Final2020-101.pdf | from the user, 2026-12-18: a Word line chart of four cumulative lines, no tick marks, its x axis line inside the chart area border; expected CSV and meta file |
| 2512.09742v1-059.pdf, 2309.13638-027.pdf | from the user, 2026-12-19: a 2 by 2 lattice of bar charts named Test and Control by a legend of fill styles (solid, hatched); a lattice of small bar panels over a lattice of line panels; expected CSV and meta file each |
| IT_Measurement_Compendium-112.pdf | from the user, 2026-12-19: a bar chart with its values printed over the bars and a caption under its names; expected CSV and meta file |
| 2001.10488v4-210.pdf | from the user, 2026-12-19: a 2 by 2 titled grid of line graphs read as one lattice, and a line graph below; the descriptions at the axis ends; expected CSV and meta file |
| ESEUR-333.pdf | from the user, 2026-12-19: a 2 by 2 R lattice of dotplots with alternating axes; expected CSV and meta file |
| 144071_NEDELEC_2024_archivage-187.pdf | from the user, 2026-12-19: regression tables, no graph; the case expects no graph found |
| 2105.11679-003.pdf | from the user, 2026-12-19: a line graph of a black and a green line, a note inside it; expected CSV and meta file |
| 4945566-018.pdf | from the user, 2026-12-19: three line plots of weights by date; expected CSV and meta file |
| Bach-PhD-162.pdf | from the user, 2026-12-19: three horizontal box plots of their own x scales, one graph; expected CSV and meta file |
| ab-testing-p-hacking-029.pdf | from the user, 2026-12-19: histograms with fitted curves and step histograms, titles at the top left; expected CSV and meta file |
| 2309.04414v1-003.pdf, 2609.37725v1-026.pdf, 460-171.pdf, Derex_Mesoudi_TICS_2020-003.pdf | from the user, 2026-12-19: a row of lettered histograms with dashed fits; two rows of scatter plots under row headings and a row of three with a two-factor legend; an R lattice under stacked strips; density curves over histograms with a counts scale on the right (page 3 of the paper only); expected CSV and meta file each |
| 2311.12139-014.pdf, WRL-98-9-012.pdf, song2025rigorous-004.pdf, method-extractions-in-Java-009.pdf, Liyanage_PhD-096.pdf, BranchingProcesses-255.pdf | from the user, 2026-12-19: two horizontal stacked bar charts, negative and positive, beside one row of names; stacked bars drawn as one outline per layer, numbers grouped under workload names; a log-log panel under unscaled sketches; three violins on log scales, one labelled once plus a median note; a box-plot lattice with the legend in the spare cell; four line charts with stroked decimal points; expected CSV and meta file each |
| AD1200437-035.pdf | from the user, 2026-12-20: no graph, the methodology flowchart (page 35 of the report only), placed as a form whose document information names no Creator or Producer; no points, no meta file; also one of the typeguard case PDFs |
| roache_fundamentals_2009-266.pdf, WRL-98-9-098.pdf, 2310.10887-017.pdf, 2305.04309v2-013.pdf, 2305.04309v2-015.pdf | from the user, 2026-12-20: three log line plots, curves named by words beside them; two stacked bar charts with a CPI row over the names and legends painted from the axis outside the plots; three 100% stacked bar charts with shares in their segments; two line panels and two box plots whose y scales are bare columns of numbers; expected CSV and meta file |
| BehavioralNetworkScience-059.pdf, Dev_productivity_commercial_software-005.pdf, diss_finalfinal-101.pdf, interaction-structure-constrains-emergence-conventions-004.pdf, 2304.10304v3-007.pdf | from the user, 2026-12-20: three R histograms, one scale placed by rounded values; three Excel-style line graphs drawn in filled pieces; seaborn histograms with fits and Q-Q plots; two rows of three titled panels under row headings; two rows of flush-left titled line panels and a lettered row; expected CSV and meta file |
| 2505.12925v1-009.pdf | from the user, 2026-12-20: two scatter or line charts and two box plots, one of nine bins written as ranges turned 45 degrees; expected CSV and meta file |
| 2607.04614v1-022.pdf | from the user, 2026-12-20: ten ridgeline panels and an annotated heat map with a colour bar; expected CSV and meta file |
| 2607.04614v1-022-misfit.pdf | 2607.04614v1-022 with one heat-map cell recoloured, so its printed value disagrees with its colour; expected CSV and the warning |
| 2401.16228v1-005.pdf | from the user, 2026-12-20: two heat maps sharing their row names, values at 45 degrees, column names under numbers in brackets; expected CSV and meta file |
| 3650212.3652114-010.pdf | from the user, 2026-12-20: two 4 x 3 seaborn grids of horizontal bars in frames without axis lines, values printed at the bars; expected CSV and meta file |
| phd-thesis-053.pdf | from the user, 2026-12-20: a ggplot2 facet grid of bars, columns of free width, ticks under two columns only; expected CSV and meta file |
| cellBiologyByTheNumbersJuly2015-255.pdf | from the user, 2026-12-20: twelve histograms on log scales, all text outlined; expected CSV and meta file |
| s41467-018-04494-0-02-3.pdf | from the user, 2026-12-20: nineteen dense scatter panels and three histograms on two pages, read within 120 s; expected CSV and meta file |
| Francis_Carver_Thesis-181.pdf | from the user, 2026-12-21: eight line panels with one legend, read as one lattice; titles and legend names are outlines; expected CSV and meta file |
| ESEUR-382.pdf | from the user, 2026-12-21: a floating stacked bar chart on a mirrored scale with slanted names, a stacked bar chart naming every second stack, and a log-log line plot; expected CSV and meta file |
| ReliabilityCompSystems-Networks-447.pdf | from the user, 2026-12-21: two histograms drawn bin by bin and two line charts with dashed drop lines; expected CSV and meta file |
| Complex_networks_Principles_methods_apps-363.pdf | from the user, 2026-12-21: two stacked scatter panels sharing x labels, read as one lattice; expected CSV and meta file |
| 61676858-134.pdf | from the user, 2026-12-21: four curves with an inside legend of line samples, the solid one drawn as 998 tiny stroked circles |
| 12-BA715-028.pdf | from the user, 2026-12-21: three MCMC trace plots and two autocorrelation graphs with inside legends; a dense trace kept whole |
| 460-310.pdf | from the user, 2026-12-21: a 5 x 5 R lattice of jittered points with alternating axes, fitted curves over them |
| 2020.01.30.927558.full-029.pdf | from the user, 2026-12-21: scatter plots with marginal histograms: a row of three, and eight groups of three under headings, each with a row of patches as legend |
| technology-and-development-exploration-data-035.pdf | from the user, 2026-12-21: 28 titled log-log scatter panels with y scales of their own, the numbers over the grid lines, and a row of six more |
| variability-ibm-2006-004.pdf | from the user, 2026-12-21: a 2-D scatter and three maps of shades that are JPEG pictures between vector axes; no output, a warning for each |
| jrsssc_66_5_893-020.pdf | from the user, 2026-12-21: page 20 turned a quarter, three line graphs with smoothed grey confidence bands as a lattice (b), (c), (d), and a 3-D surface of 72 000 facets left unread, within 90 s |
| ESEUR-030.pdf | from the user, 2026-12-21: three diagrams and no graphs, one picture drawn as 189 000 rectangles, read within a minute; no output |
| 2612.26678v1-016.pdf, BayesianModelsCog_ReverseEngMind-114.pdf, AD1044882-087.pdf, more-is-easier-testing-role-of-fluency-024.pdf, ISSRE21-006.pdf | from the user, 2026-12-18: two titled scatter plots side by side on one scale, a marker legend beside them; bar charts beside unlabelled scatter panels, a caption under them; Minitab confidence interval charts under framed box plots; a ggplot2 lattice under two-line strips; rows of sub-captioned line charts; expected CSV and meta file each |
| RAPL_in_Action_Experiences-022.pdf, SciCompMATLAB-Octave-379.pdf, EAST_2017_paper_4-006.pdf, 0609184v2-002.pdf, 0802.2306v1-003.pdf | from the user, 2026-12-17: titled two-by-two dot plots over one common description (one lattice); eight titled MATLAB line graphs (one lattice); fifteen outlined histograms in three rows; six scatter plots with a legend per column, keys of two markers joined by a line, lines tagged 1/tau; six gnuplot scatter plots titled inside; expected CSV and meta file each |
| stress-mpl-nan-gap.pdf, stress-seaborn-stack2-squeezed.pdf, stress-pgf-two-line-names.pdf, stress-mpl-rot90-pdftocairo.pdf, stress-wkhtml-hbar-word-names.pdf | from the user's pdf-stress bundle of 2026-12-17 made with --seed 15: a line broken by a missing value; a line squeezed upright by a shared x scale; pgfplots names of two lines side by side (redrawn); a page turned by /Rotate through pdftocairo; wkhtmltopdf hbar names set word by word; expected CSV and meta file each |
| FSE20.EmpiricalLaw-004.pdf | from the user, 2026-12-17: four ggplot facet_wrap lattices (2, 2, 12, 12 panels), free scales; expected CSV and meta file |
| Liyanage_PhD-075.pdf | Thesis page (176 KB): a ggplot lattice of three rows of six line graphs (one graph), each panel its own y scale, a legend of tiny keys in the last panel; expected CSV and meta file |
| J3-009.pdf | Paper page (168 KB): four R box plot panels named over their top left corners, one lattice; expected CSV and meta file |
| stress-mpl-long-slanted-names.pdf, stress-pgfplots-log-hbars.pdf, stress-mpl-turned-names-25.pdf, stress-reportlab-two-x-labels.pdf, stress-pgfplots-ligature-names.pdf | cases of the same seed (11) drawn here from their factors: names of 41 characters at 45 degrees; pgfplots log bars from 1; 25 names turned 90 degrees (no page read turned); two x labels and no ticks; a dvips bitmap font's fi ligature; expected CSVs and meta files |
| stress-mpl-constant-boxes.pdf | pdf-stress seed 20: matplotlib box plots of samples of one repeated value, each box drawn flat; expected CSV and meta file |
| stress-r-bare-number-row.pdf | pdf-stress seed 20: base R with no x axis line and no ticks, a bare row of numbers under the plot; expected CSV and meta file |
| stress-asymptote-hanging-bars.pdf | pdf-stress seed 20: asymptote bars, the last hanging below zero; expected CSV and meta file |
| stress-ggplot-outlined-words.pdf | pdf-stress seed 20: ggplot2 through SVG, all text drawn as outlines, its names read letter by letter; expected CSV and meta file |
| stress-grap-text-marks.pdf | pdf-stress seed 20: grap, a scatter whose points are 5000 bullets set as text; expected CSV and meta file |
| stress-two-panels-right-labels.pdf | pdf-stress seed 20: two panels sharing a y scale, labelled at the right of the first; expected CSV and meta file |
| stress-months-run-together.pdf | pdf-stress seed 20: month names set so close that they read as one word; expected CSV and meta file |
| stress-slanted-two-lines.pdf | pdf-stress seed 20: slanted names of two lines each; expected CSV and meta file |
| stress-boxen-slanted-name.pdf | from the user's pdf-stress bundle --seed 21 (45eaf6b2dd64): one seaborn letter-value plot, its name set at 25 degrees |
| stress-boxen-grid-line-name.pdf | from the user's pdf-stress bundle --seed 21 (4f02ee484f56): one seaborn letter-value plot on a grey panel, its category on a grid line, no ticks |
| stress-ggplot-facets-one-bar.pdf | from the user's pdf-stress bundle --seed 21 (e4f15d91ae45): twelve ggplot2 facets of one bar each, all text outlined, strips P1 to P12 |
| stress-ggplot-one-range.pdf | from the user's pdf-stress bundle --seed 21 (75ab1ba5b636): one violin over a category "0 to 0.5", its glyphs set one by one |
| stress-mpl-grid-cells.pdf | from the user's pdf-stress bundle --seed 21 (541e6ac91b1e): a matplotlib 2 x 6 grid of stacked bars, grid lines only, labelled on the outer panels |
| stress-octave-dotted-grid.pdf | from the user's pdf-stress bundle --seed 21 (638f1467da11): one stacked bar in Octave, a dotted grid drawn as filled dashes |
| stress-ggplot-tikz-key-grounds.pdf | from the user's pdf-stress bundle --seed 21 (ccdd473cc5b4): ggplot2 through tikz, three series with a boxed legend over the plot |
| stress-mpl-bare-stacks.pdf | from the user's pdf-stress bundle --seed 21 (2efe919a9cb7): matplotlib stacked bars with no axis lines or ticks, a scale factor 1e8 |
| stress-r-band-line-pieces.pdf | from the user's pdf-stress bundle --seed 21 (f0fbc03b4cc9): a base R confidence band of three points, its line drawn segment by segment |
| stress-violins-arrow-note.pdf | from the user's pdf-stress bundle --seed 21 (0b85bd4aea62): nine violins, each with an arrow and the note "peak load" |
| stress-turned-multiplier.pdf | from the user's pdf-stress bundle --seed 21 (35518fdf18e6): a chart turned a quarter, its x labels on end, a scale factor 1e8 |
| stress-turned-outlined-facets.pdf | from the user's pdf-stress bundle --seed 21 (9ec64a6328da): two ggplot2 facets turned a quarter, all text outlined |
| stress-dumbbell-frame-names.pdf | from the user's pdf-stress bundle --seed 21 (d64fa538fd5d): a ggplot2 2 x 2 lattice of dumbbells on grey panels, names at the left |
| stress-stacks-with-values.pdf | from the user's pdf-stress bundle --seed 21 (8d045799b4a0): nine ggplot2 facets of one stack each, the values printed in the segments |
| stress-gnuplot-repeated-months.pdf | from the user's pdf-stress bundle --seed 21 (9397107c7068): a gnuplot date axis ticked every two weeks, labelled by month |
| stress-own-axis-first.pdf | from the user's pdf-stress bundle --seed 21 (a3d778b0cb00): a page of two 2 x 3 grids, each panel its own y scale |
| stress-slanted-outlined-digits.pdf | from the user's pdf-stress bundle --seed 21 (faed5000789b): two stacked bands, x labels 0 to 6 outlined at 60 degrees |
| stress-turned-right-scale.pdf | from the user's pdf-stress bundle --seed 21 (5ad12701ddcb): two bands on a page turned upside down, the scale at the right, 1e7 |
| stress-mpl-shared-one-stack.pdf | from the user's pdf-stress bundle --seed 20 (e1175643466f): a matplotlib 2 x 2 grid of one stacked bar each on shared scales |
| stress-reportlab-one-hbar.pdf | a reportlab horizontal bar chart of one bar; expected CSV and meta file |
| stress-mpl-pgf-one-bar-grid.pdf | 3 x 3 matplotlib panels of one bar, one name under the bottom row; expected CSV and meta file |
| stress-one-bar-turned.pdf | a chart of one bar turned a quarter, strokes drawn as fills; expected CSV and meta file |
| mpltest-barh-uneven.pdf | matplotlib 3.11.2, two barh charts: four bars of four thicknesses at 0, 1, 2.5 and 3.7, and three centred at 1.2, 2.4 and 3.1, off the ticks (test_barh_decimal_center, test_barh_decimal_height); expected CSV and meta file |
| stress-named-bars-no-line.pdf | pdf-stress seed 18, 664a60598a97: a bar chart of grid lines only in 1.2 pt type, no axis line: the ticks under the bars and the names under them make the x axis, along the bars' feet; expected CSV and meta file |
| stress-ggplot-lone-names.pdf | pdf-stress seed 18, 2662ba303294: ggplot2, three by three violins on grid lines only, one category under each column, the y labels at the right: one lattice, named by its strips; expected CSV and meta file |
| stress-every-second-year.pdf | pdf-stress seed 18, 9d9240aa72c0: LibreOffice's 25 pairs of bars 60 pt across, turned a quarter, 2005, 2007 ... 2029 under every second in outlines at 45 degrees: every pair named by its year; expected CSV and meta file |
| stress-ggplot-slanted-no-ticks.pdf | pdf-stress seed 18, 04fe5ee13971: ggplot2 scatter, x labels slanted 25 degrees, no ticks: ggplot2 hangs them from their top right corner; expected CSV and meta file |
| stress-r-legend-empty-boxes.pdf | pdf-stress seed 18, d71d10472434: base R lines with markers, the legend's keys each an empty box, a line and a dot, over three of the points; expected CSV and meta file |
| stress-r-axis-from-labels.pdf | pdf-stress seed 21, 077f0a251a0f: base R bars, axis lines from the first label to the last without ticks, the labels 30 to 46 pt off; expected CSV and meta file |
| stress-asymptote-bars-both-ways.pdf | pdf-stress seed 21, fa3ad4739db9: Asymptote's level bars either way from 0, no line at 0; expected CSV and meta file |
| stress-half-hidden-numbers.pdf | pdf-stress seed 21, 8f5a8d1e31a9: labels beginning under the next panel's ground, 1990.5 and no 90.5; expected CSV and meta file |
| stress-outlined-accents.pdf | matplotlib through rsvg-convert: six bars named in outlined letters with accents: Naïve, Entraîné, Größe, Año, Übung, Citroën; expected CSV and meta file |
| stress-ggplot-strip-grid-twice.pdf | from the user's pdf-stress bundle --seed 21 (5f181a4928f2): a ggplot2 3 x 3 grid of strip-named panels drawn twice on a turned page; expected CSV and meta file |
| stress-r-months-minus.pdf | base R dates labelled year-month every third month, the dash a minus sign |
| stress-rsvg-months.pdf | matplotlib dates labelled year-month, through rsvg-convert, every digit an outline |
| stress-r-barh-beside.pdf | base R barplot(beside, horiz), names set along the axis, one left out for want of room: its category is empty |
| stress-r-barh-names.pdf | base R barplot(horiz): two of its four names drawn |
| stress-rsvg-letter-a.pdf | matplotlib broken y axis through rsvg-convert: the category Alpha read with its A |
| stress-cairo-powers.pdf | matplotlib log labels through Ghostscript and pdftocairo: 10 as text, its exponent an outline |
| stress-lattice-key-right.pdf | lattice with auto.key: names before their keys, beside three panels |
| stress-gnuplot-one-key.pdf | gnuplot dates every three months, the one series' key inside the plot: 16 points |
| stress-gnuplot-yerrorlines.pdf | gnuplot yerrorlines: a white disc under each point of its very size |
| stress-turned-scatter.pdf | a matplotlib figure turned 90 degrees in an upright LaTeX page: x and y the figure's own |
| stress-turned-facets.pdf | three ggplot2 facets turned 90 degrees in a LaTeX page, through Ghostscript: one lattice |
| stress-turned-broken-axis.pdf | a broken y axis turned 90 degrees in a LaTeX page, through pdftocairo: both parts read |
| stress-turned-tikz.pdf | a pgfplots picture turned in place by rotatebox, no form round it, its legend read |
| stress-mpl-crowded-values.pdf | matplotlib stacked bars, every segment's value printed over its neighbours' in outlines: 300 bars in four panels, the scales' labels read |
| stress-ggplot-point-on-note.pdf | twelve ggplot2 panels of one point each, one touching a letter of an outlined note |
| stress-svg-constant-lines.pdf | an SVG chart through cairo: three series of constant values, each one straight line, named by a legend |
| stress-keys-past-page.pdf | a chart whose legend's second column runs off the page: its keys without names are no points |
| stress-ggplot-free-tight-rows.pdf | ggplot2 3 x 3 facets, scales free, labels 3 pt: the upper panels' tick labels touch the next strips |
| stress-gnuplot-inset-ticks.pdf | gnuplot plot with an inset, a point of the outer plot among the inset's outward ticks |
| stress-ggplot-constant-boxes.pdf | ggplot2 box plots of constant values: seven flat boxes |
| stress-seaborn-boxen-right.pdf | seaborn boxen plot of one category, two sides drawn, the y scale at the right with no line |
| stress-mpl-one-bar-right.pdf | matplotlib, one bar as wide as the plot, the y scale at the right |
| stress-mpl-one-bar-open-right.pdf | matplotlib, one bar, two sides drawn, the y scale at the right with no line |
| stress-ggplot-facet-title-under-name.pdf | ggplot2 facets of free x and widths, the axis title right under the second panel's first name |
| stress-ggplot-labels-alone.pdf | ggplot2 points with axis lines, ticks, grid and panel blank: the scales are their labels alone |
| stress-base-r-labels-alone.pdf | base R points, axes without lines, the y ticks of no length |
| stress-mpl-dates-outer.pdf | pdf-stress seed 13, 6ee5deb8ffbd: matplotlib 2 x 2 line charts by date, no axis lines, only the outer panels labelled; expected CSV and meta file |
| stress-gnuplot-tiny-powers.pdf | pdf-stress seed 13, c08c2dff4945: gnuplot 2 x 2 bars, labels as 6.18x10^7 outlined in 3 pt type; expected CSV and meta file |
| stress-octave-legend-wide.pdf | pdf-stress seed 13, 9955e8d45ed6: Octave 2 x 2 lines with markers, a boxed legend of 33-letter names over a third of each plot; expected CSV and meta file |
| stress-mpl-ps-long-bars.pdf | pdf-stress seed 13, 163eb8b02467: matplotlib 3 x 3 error bars through PostScript, one as long as 0.91 of its plot; expected CSV and meta file |
| stress-gg-heat-twice.pdf | pdf-stress seed 13, fcbc757cadd6: two ggplot2 heat maps of years by animals, the figure drawn twice; expected CSV and meta file |
| stress-gnuplot-key-each.pdf | pdf-stress seed 13, 706b11f47c7c: gnuplot 3 x 3 lines on two y scales, a key of two names in each plot, circles 1 pt across; expected CSV and meta file |
| stress-mpl-violins-headings.pdf | pdf-stress seed 13, d0b98a96065d: matplotlib violins as closed outlines on log scales under row headings; expected CSV and meta file |
| stress-gg-steep-band.pdf | pdf-stress seed 13, 429fcf4f8ab9: a ggplot2 confidence band about a line so steep that it is 2 pt thin; expected CSV and meta file |
| stress-gg-ticks-touching.pdf | pdf-stress seed 13, 7830718436d1: ggplot2 2 x 6 panels, slanted labels 0, 2 and 1990.5, the first two ticks 0.2 pt apart; expected CSV and meta file |
| stress-wk-titled-one-bar.pdf | pdf-stress seed 13, 4e055493f191: matplotlib one-bar panels titled Experiment 1 ... under row headings; expected CSV and meta file |
| stress-gg-number-legend-row.pdf | pdf-stress seed 13, 572eb6b5a02d: ggplot2 2 x 2 panels, a legend 3, 2, 1 in one row over them, its keys small pluses, upside down; expected CSV and meta file |
| stress-octave-hist-3x3.pdf | pdf-stress seed 13, f6e8d32146cc: Octave 3 x 3 histograms, every line a polygon, labels on end; expected CSV and meta file |
| stress-mpl-3x3-turned.pdf | pdf-stress seed 13, 5a57269bb0d8: matplotlib 3 x 3 lines of eight series on a page turned 270 degrees; expected CSV and meta file |
| stress-gg-cut-names.pdf | pdf-stress seed 13, 5b2ca938d15d: ggplot2 2 x 6 grouped bars, long slanted names, the first cut at the figure's edge; expected CSV and meta file |
| stress-wk-hist-no-axes.pdf | pdf-stress seed 13, 7be5f26fd738: matplotlib 2 x 2 histograms with no axis line, tick or grid; expected CSV and meta file |
| stress-gg-second-scale.pdf | pdf-stress seed 13, 7a7986099687: ggplot2 theme_minimal with a second y scale: numbers at both ends of the grid lines, no axis line; expected CSV and meta file |
| stress-seaborn-dash-strokes.pdf | pdf-stress seed 13, 7d7c758fc028: seaborn eight black dashed lines and an inset, every dash a stroke of its own, upside down; expected CSV and meta file |
| stress-wk-plot-over-names.pdf | pdf-stress seed 13, 807e4c18604d: matplotlib 2 x 6 panels, each plot's ground over the last one's legend names; expected CSV and meta file |
| stress-gg-free-number-names.pdf | pdf-stress seed 13, 86b7b2d49a6b: ggplot2 facets of free x scales, one category named by a number in each; expected CSV and meta file |
| stress-gnuplot-heat-stack.pdf | pdf-stress seed 13, 93e3993a4212: two gnuplot heat maps one over the other; expected CSV and meta file |
| stress-pgf-names-log.pdf | pdf-stress seed 13, a45fc447f874: two pgfplots lying bar charts of 25 names on log scales; expected CSV and meta file |
| stress-mpl-ring-six.pdf | pdf-stress seed 13, adff89af2f23: matplotlib 2 x 2 lines, Computer Modern labels rounded to 0.2 pt, 1e10 over each scale; expected CSV and meta file |
| stress-mpl-ring-six-row.pdf | pdf-stress seed 13, bf077c8f0cf8: the same upside down, the 6 in a row of digits; expected CSV and meta file |
| stress-gg-heat-names-under.pdf | pdf-stress seed 13, b42ad769da72: ggplot2 3 x 3 heat maps, names of 40 letters at 45 degrees between the rows, turned 270 degrees; expected CSV and meta file |
| stress-gg-one-violin-each.pdf | pdf-stress seed 13, b7ddd5d147bb: ggplot2 facets of one violin each, the y scale at the right of the last; expected CSV and meta file |
| stress-mpl-ps-spikes.pdf | pdf-stress seed 13, c65526847648: two matplotlib spike charts through PostScript, upside down; expected CSV and meta file |
| stress-pgf-boxed-numbers.pdf | pdf-stress seed 13, cbfaa62c9902: pgfplots 2 x 6 panels, a boxed legend 5 ... 1 over each plot's right side, y ticks at the right; expected CSV and meta file |
| stress-wk-twelve-scales.pdf | pdf-stress seed 13, d073bc8968f2: matplotlib 2 x 6 panels, each on scales of its own, numbers of one set over the next's; expected CSV and meta file |
| stress-gg-area-stack.pdf | pdf-stress seed 13, d3249ff90088: two ggplot2 stacked area charts one over the other, turned 90 degrees; expected CSV and meta file |
| stress-wk-tiny-digits.pdf | pdf-stress seed 13, ef8a5eb0d45a: matplotlib filled bars, digits 0.58 pt high, upside down; expected CSV and meta file |
| stress-gg-star-bars.pdf | pdf-stress seed 13, ed9af42c0458: ggplot2 200 stars with capped error bars, some ending just past the star; expected CSV and meta file |
| stress-gg-one-bar-years.pdf | pdf-stress seed 13, f3ffb5731d38: ggplot2 2 x 2 lying bars, one in each, named by years, turned 90 degrees; expected CSV and meta file |
| stress-wk-split-text-turned.pdf | pdf-stress seed 13, f4efc7f2e4f0: matplotlib 2 x 2 lines, x scales on top set on end, on a page turned 90 degrees, its text in 500 pieces; expected CSV and meta file |
| stress-gg-flat-box.pdf | pdf-stress seed 13, f5915ed030ad: ggplot2 facets of one box each, one 0.7 pt high, turned 90 degrees; expected CSV and meta file |
| stress-octave-rect-grid.pdf | pdf-stress seed 13, f92e67dacd10: Octave 2 x 2 histograms, grid lines written as thin rectangles; expected CSV and meta file |
| stress-mpl-inset-5000.pdf | pdf-stress seed 13, f9b83748c7b0: matplotlib lines of 5000 points and an inset, upside down; expected CSV and meta file |
| stress-mpl-range-names.pdf | pdf-stress seed 13, ff0cd2a74b69: two matplotlib lying bar charts of 25 bins named 0 to 0.5 ...; expected CSV and meta file |
| stress-gg-two-scales-3x3.pdf | pdf-stress seed 13, ff266e055f49: ggplot2 3 x 3 panels on two y scales, labelled left of each row and right of it, turned 270 degrees; expected CSV and meta file |
| stress-pgf-times-ten.pdf | pdf-stress faults of 2026-12-24, ticks-pgfplots-lualatex-c1d46251e3b3: pgfplots histograms, y labels 1·10^1 with the exponent as large as its base; expected CSV |
| stress-gnuplot-ps-turned.pdf | pdf-stress faults of 2026-12-24, bars-gnuplot-postscript-6b594847a28d: 18 gnuplot histograms on a page set sideways, its only text numbers with their minus signs apart; expected CSV |
| stress-gg-errbars-over.pdf | pdf-stress faults of 2026-12-24, errbars-ggplot2-svglite-da76fbc3c114: two ggplot2 scatter plots upside down, pluses and error bars drawn as filled bars; counts |
| stress-mpl-ps-tiny-heat.pdf | pdf-stress faults of 2026-12-24, heat-matplotlib-ps-f984cf07894c: two pages of matplotlib heat maps 1 inch high; expected CSV |
| stress-octave-square-dots.pdf | pdf-stress faults of 2026-12-24, marks-octave-qt-9be5cbac3085: four Octave panels, their grid of 7000 small squares; counts |
| stress-asy-times-ten.pdf | pdf-stress faults of 2026-12-24, bars-hbar-asymptote-pdf-92fb: Asymptote's lying bars, outlined labels 2 × 10^10; expected CSV |
| stress-excel-hbar-ticks.pdf | pdf-stress faults of 2026-12-24, slanted-hbar-excel-libreoffice-638a: Excel's lying bars on a page turned clockwise, ticks between the categories; expected CSV |
| stress-excel-area-turned.pdf | pdf-stress faults of 2026-12-24, habits-area-excel-libreoffice-826a: Excel's area chart on a turned page, few numbers, names of no known character; expected CSV |
| stress-r-tikz-notches.pdf | pdf-stress faults of 2026-12-24, background-band-base-r-tikz-83f1: base R's notched boxes through tikz, corners rounded to 0.1 pt; expected CSV |
| stress-pstricks-twice.pdf | pdf-stress faults of 2026-12-24, fonts-sc-pstricks-dvips-7499: pstricks, each text and marker drawn twice; expected CSV |
| stress-mpl-many-boxes.pdf | pdf-stress faults of 2026-12-24, boxes-nbox-matplotlib-cairo-bc86: matplotlib box plots without an axis line; expected CSV |
| stress-rl-hbar-intervals.pdf | pdf-stress faults of 2026-12-24, slanted-hbar-reportlab-pdf-7fb6: reportlab's lying bars, a black box for each missing ligature; expected CSV |
| stress-mpl-heat-intervals.pdf | pdf-stress faults of 2026-12-24, panels-heat-matplotlib-svg-rsvg-1593: matplotlib heat maps, columns named 0 to 0.5 ... on a slant; expected CSV |
| stress-r-svg-one-point-five.pdf | pdf-stress seed 23, 6fdfc5dba092: base R svg(): four plots of lines, all text outlines, tick labels 1.0, 1.5: the 1 and the rest drawn a little apart are one number; expected CSV and meta file |
| stress-r-line-behind-legend.pdf | pdf-stress seed 23, bae8c3ef4dc7: base R cairo_pdf(): two series on two scales, one of them running behind the boxed legend: its vertices there are read; expected CSV and meta file |
| stress-r-errbars-behind-legend.pdf | pdf-stress seed 23, bae33bb7e953: base R pdf(): five series with error bars, some behind the boxed legend: five names, five keys; expected CSV and meta file |
| stress-gnuplot-crosses-errbars.pdf | pdf-stress seed 23, 41e74bc33056: gnuplot pdfcairo: crosses with error bars, no legend; expected CSV and meta file |
| stress-mpl-zero-bars.pdf | pdf-stress seed 23, 5a32a4b5d307: matplotlib: seven bars, some of value 0: a bar of no height is 0; expected CSV and meta file |
| stress-seaborn-constant-boxes.pdf | pdf-stress seed 23, 58a17443f085: seaborn: box plots of one value repeated, each a filled box of no height; expected CSV and meta file |
| stress-mpl-titled-grid.pdf | pdf-stress seed 23, 0192d48a8e3f: matplotlib: four scatter plots Panel A to Panel D, scales of their own, no figure number: one lattice; expected CSV and meta file |
| stress-r-grid-two-by-six.pdf | pdf-stress seed 23, 2bb7d95c2be0: base R pdf(): two rows of six small plots, titles flush left: one lattice of twelve names; expected CSV and meta file |
| stress-mpl-comma-grid.pdf | pdf-stress seed 23, 5164a0282291: matplotlib cairo: nine small bar charts with titles, decimal commas, dotted grid: one lattice; expected CSV and meta file |
| stress-svg-one-bar.pdf | pdf-stress seed 23, 602c9b17470b: SVG through wkhtmltopdf: a chart of one bar on four grid lines, no axis line; expected CSV and meta file |
| stress-gnuplot-one-lying-bar.pdf | pdf-stress seed 23, 53dc864271f0: gnuplot SVG: a chart of one lying bar, no tick at its name; expected CSV and meta file |
| stress-seaborn-one-violin-grid.pdf | pdf-stress seed 23, f7f2469bb5d9: seaborn: four plots of one violin each named by a year; expected CSV and meta file |
| stress-gg-svg-inset-legend.pdf | pdf-stress seed 23, c712461705c7: ggplot2 SVG: three lines, one behind a legend with no frame in the bottom left corner; expected CSV and meta file |
| stress-gg-tikz-inset-legend.pdf | pdf-stress seed 23, 590eede22bde: ggplot2 tikz: three lines and a legend with no frame in the bottom left corner; expected CSV and meta file |
| stress-octave-grid-bars.pdf | pdf-stress seed 23, d50e91f87859: Octave qt: seven bars over a grid as dark as they are; expected CSV and meta file |
| stress-r-log-lying-bars.pdf | pdf-stress seed 23, 821e02c95bb5: base R cairo_pdf(): lying bars on a log scale, one of them 1 long, from the side of the plot; expected CSV and meta file |
| stress-gnuplot-constant-lines.pdf | pdf-stress seed 23, 764ba8347b32: gnuplot pdfcairo: three level lines from side to side, names before their keys: three constant series; expected CSV and meta file |
| stress-gnuplot-number-names.pdf | pdf-stress seed 23, 1d5ea143f371: gnuplot pdfcairo: five series named 5 to 1 in a legend flush right; expected CSV and meta file |
| stress-tikz-black-dots.pdf | pdf-stress seed 23, e6ef99de28b6: pgfplots: three series of the same black dots, a boxed legend over points of the data; expected CSV and meta file |
| stress-gnuplot-latex-keys.pdf | pdf-stress seed 23, 41fc6ec48623: gnuplot cairolatex: two series, names before their keys, a point of the data just before one; expected CSV and meta file |
| stress-gnuplot-point-by-key.pdf | pdf-stress seed 21, 52a2d44c64c8: three series of black dots, a framed legend whose keys follow its names, a point of the data 3 pt under the first key |
| stress-lattice-constant-boxes.pdf | pdf-stress seed 23, 01c4a8b74a28: lattice bwplot(): boxes of one value repeated, a dot for each median; expected CSV and meta file |
| stress-tikz-constant-boxes.pdf | pdf-stress seed 23, 4d44606fa56e: pgfplots: boxes of one value repeated, each cap drawn in two halves; expected CSV and meta file |
| stress-gg-svg-log-bars.pdf | pdf-stress seed 23, 958ef5b62922: ggplot2 SVG: lying bars with long names on a log scale, bars from 1 outwards; expected CSV and meta file |
| stress-r-days-no-year.pdf | pdf-stress seed 23, 59aed4ca37ca: base R pdf(): a line over two months, ticks named Jan 01, Jan 15, Feb 01: days of a month, no years; expected CSV and meta file |
| stress-r-legend-over-labels.pdf | pdf-stress seed 23, d82f8de4bf97: base R tikz: four line plots, the box of a legend over the numbers under the upper plot: its scale is its own; expected CSV and meta file |
| stress-r-ps-one-lying-bar.pdf | match_rules.sh, 2026-12-27: base R postscript(): one lying bar, no ticks at its name; expected CSV and meta file |
| stress-octave-touching-bars.pdf | match_rules.sh, 2026-12-27: Octave qt: a histogram of 25 bars, neighbours of one height filled as one; expected CSV and meta file |
| stress-wk-open-circles.pdf | match_rules.sh, 2026-12-27: matplotlib SVG through wkhtmltopdf: open circles, each with an invisible copy; expected CSV and meta file |
| stress-hidden-copies.pdf | match_rules.sh, 2026-12-27: a scatter plot, each marker with an invisible copy over it: 12 points, not 24; expected CSV and meta file |
| stress-polar-axes.pdf | match_rules.sh, 2026-12-27: a polar plot whose two axes are ticked lines across the ring: one graph, the axes no data; expected CSV and meta file |
| stress-type3-plus.pdf | match_rules.sh, 2026-12-27: an offset +1e6 whose plus is a Type 3 glyph with a private code: known by its shape; expected CSV and meta file |
| stress-cid-plus.pdf | match_rules.sh, 2026-12-27: an offset +1e6 whose plus is a composite font glyph with a private code: known by its shape; expected CSV and meta file |
| stress-boxes-without-boxes.pdf | match_rules.sh, 2026-12-27: box plots drawn as medians, whiskers and caps, no boxes (matplotlib showbox=False); expected CSV and meta file |
| stress-flat-violins.pdf | match_rules.sh, 2026-12-27: five violins of one value repeated, each a flat outline; expected CSV and meta file |
| stress-thin-plot.pdf | match_rules.sh, 2026-12-27: a scatter plot 10 pt high, two labels to each scale: its 12 points are read; expected CSV and meta file |
| stress-size-key.pdf | match_rules.sh, 2026-12-27: two dots between two-label scales 10 pt apart: a key, no graph; no output |
| stress-cross-halo.pdf | pdf-stress seed 24, 22689e662572: small crosses drawn twice, a white halo under each: the halo is no second marker; expected CSV and meta file |
| stress-long-names-cut.pdf | pdf-stress seed 24, 35c770c8a0b5: hbar names so long that the page cuts them at its left edge: still the names of the bars; expected CSV and meta file |
| stress-minor-row.pdf | pdf-stress seed 24, 6c4cc9795f4e: Asymptote minor ticks midway between the numbers make no second scale; expected CSV and meta file |
| stress-clipped-ends.pdf | pdf-stress seed 24, 71c82a8638a1: points outside the axis limits, clipped by wkhtmltopdf on a ground of the figure: not data; expected CSV and meta file |
| stress-two-label-log.pdf | pdf-stress seed 24, a9a23eacb0e2: gnuplot log scale of one bar with two labels and minor ticks spaced as a decade: log; expected CSV and meta file |
| stress-few-tick-log.pdf | pdf-stress seed 24, fe00794a5d62: matplotlib log scale with 200 and 300 labelled over ticks at 60, 70 and 80: log; expected CSV and meta file |
| stress-lattice-one-box.pdf | pdf-stress seed 24, 2f0d7be9e89b: lattice box plot of one box with no tick at its name: read; expected CSV and meta file |
| stress-four-line-frame.pdf | pdf-stress seed 24, d4ddf2387e7a: Asymptote frame drawn as four lines round one bar named by a number: read; expected CSV and meta file |
| stress-boxen-numbered.pdf | pdf-stress seed 24, aa9c0d7f13d8: letter-value plots of categories that are years: whiskers, quartiles and median read; expected CSV and meta file |
| stress-dot-grid.pdf | pdf-stress seed 24, 41bc95d16c7e: grid lines set as rows of grey dots: grid, no markers; expected CSV and meta file |
| stress-foot-line-bars.pdf | pdf-stress seed 24, 47efcf646dc1: Octave grey axis line across the foot of the bars and ticks at the far side: no bars; expected CSV and meta file |
| stress-open-arrow.pdf | pdf-stress seed 24, 907598baba1b: an arrow drawn as three strokes over a band: a note, not a curve; expected CSV and meta file |
| stress-white-key.pdf | pdf-stress seed 24, 9ff04d17d1a6: a plain legend whose keys have white boxes with a line sample: no bars; expected CSV and meta file |
| stress-corner-plus.pdf | pdf-stress seed 24, 318560fd14e9: Excel plus markers on the limits of the axes: kept, only grey or black ones are ticks; expected CSV and meta file |
| stress-same-spot-bars.pdf | pdf-stress seed 24, 1934f96d2483: error bars of points drawn twice on one spot: each point has its bars; expected CSV and meta file |
| stress-grid-only-steps.pdf | pdf-stress seed 24, cab452a3f184: base R step lines on grid lines with no axis: the grid lines are no stems; expected CSV and meta file |
| stress-twin-dates.pdf | pdf-stress seed 24, b78d024c18d9: slanted dates under a plot with two y scales: a date axis, not names; expected CSV and meta file |
| stress-titles-between-rows.pdf | pdf-stress seed 24, 975de04d652a: two rows of letter-value plots with a shared x axis: the titles of the lower row are not the names of the upper; expected CSV and meta file |
| stress-grid-right-scale.pdf | pdf-stress seed 24, 4ff240e3a50b: one notched box a panel, white grid, numbers at the right, the whisker past the lowest grid line: all four read; expected CSV and meta file |
| stress-word-by-word-name.pdf | pdf-stress seed 24, 05d9e99bb2bd: a box whose long name is set word by word: the whole name; expected CSV and meta file |
| stress-top-axis-titles.pdf | pdf-stress seed 24, adf6c7ce0be3: 3 x 3 scatter plots on shared scales, the axis title over each: one lattice, no titles; expected CSV and meta file |
| stress-one-note-each.pdf | pdf-stress seed 24, f8df080324f4: 3 x 3 grouped bars on shared scales, the same note at the top of each plot: one lattice; expected CSV and meta file |
| stress-r-range-boxes.pdf | pdf-stress seed 26, 3adb8b86ebea: base R through cairo: box plots over names that are ranges, 0 to 0.5, 0.5 to 1 ..., a name each, not one line of numbers; expected CSV and meta file |
| stress-pgf-two-number-grounds.pdf | pdf-stress seed 26, 594f73adf23d: matplotlib through pgf: 2 x 3 panels with no axis lines under row headings, one labelled by two numbers only: its own scale, not its neighbour one; expected CSV and meta file |
| stress-gg-level-areas.pdf | pdf-stress seed 26, d478bb30c5b8: ggplot2: two areas, one level between two points and one of its padding vertices left out by the drawing program: every point kept; expected CSV and meta file |
| stress-pgf-long-line-names.pdf | pdf-stress seed 26, 84f49896cb39: matplotlib through pgf: a line named at its end by a name of 33 letters in its colour; expected CSV and meta file |
| stress-gg-clipped-colour-bars.pdf | pdf-stress seed 26, 5f3fe33f46f8: ggplot2 through cairo: 3 x 3 heat maps, the picture of each colour bar wider than its clip; expected CSV and meta file |
| stress-pgf-corner-by-key.pdf | pdf-stress seed 26, 738b6ddd5a2a: matplotlib through pgf: two dotted lines, a corner of one beside its own name in the legend is a point of the data; expected CSV and meta file |
| stress-seaborn-names-on-ground.pdf | pdf-stress seed 26, 2cfda2b3bfbf: seaborn: notched boxes with no axis lines, their names under the white ground of the plot; expected CSV and meta file |
| stress-pgf-hatched-tiles.pdf | pdf-stress seed 26, 668aa27a2b3a: matplotlib through pgf: one lying bar, its hatching drawn in tiles, a path of slanted lines each: no line of the data; expected CSV and meta file |
| stress-mpl-3x3-one-note.pdf | pdf-stress seed 26, d230887c8423: matplotlib through cairo: 3 x 3 scatter plots on shared scales, the same note in each: one lattice, numbered; expected CSV and meta file |
| stress-mpl-symlog-grid.pdf | pdf-stress seed 26, ed45b02a84d9: matplotlib: 2 x 2 line charts on one symlog scale, the outer panels labelled: one lattice; expected CSV and meta file |
| stress-mpl-heat-tall-bar.pdf | pdf-stress seed 27, 8b6ee989c3ce: matplotlib cairo: a heat map without ticks, its colour bar as tall and labelled at both ends: the rows by their names, not by the bar's numbers; expected CSV and meta file |
| stress-mpl-two-line-rows.pdf | pdf-stress seed 27, 3014142fc565: matplotlib cairo: arrows on rows named in two lines, 0.6 of a size apart (matplotlib's own spacing); expected CSV and meta file |
| stress-mpl-one-two-line-name.pdf | pdf-stress seed 27, 543d6062158a: matplotlib pdf: one bar named in two lines, the axis title under them; expected CSV and meta file |
| stress-gg-arrows-ticks-in.pdf | pdf-stress seed 27, de28b3a5565e: ggplot2 cairo_pdf: twelve facets of arrows, ticks inwards: the frames' sides are no grid lines; expected CSV and meta file |
| stress-r-spikes-ticks-in.pdf | pdf-stress seed 27, e92d87e4975f: base R through mutool: spikes from the line of 0; the ticks inwards end on that line and are no stems; expected CSV and meta file |
| stress-gg-names-touching.pdf | pdf-stress seed 27, dad47062d772: ggplot2 pdf: twelve facets of grouped bars, their seven names run together in two strings; expected CSV and meta file |
| stress-mpl-titles-below.pdf | pdf-stress seed 27, a3a27b626494: matplotlib cairo: 3 x 3 dumbbell plots, a title over each: one lattice; the titles of the next row describe no x axis; expected CSV and meta file |
| stress-gg-bare-band.pdf | pdf-stress seed 27, ef8438008b62: ggplot2 SVG through Ghostscript: a line in a band, no axis lines, ticks or grid; one label 0.11 pt smaller; expected CSV and meta file |
| stress-mpl-heat-rows-clipped.pdf | pdf-stress seed 27, 67fc5dd6f1f5: matplotlib SVG through Ghostscript: a heat map whose first and last rows are clipped apart from the others; expected CSV and meta file |
| stress-gnuplot-ring-halos.pdf | pdf-stress seed 27, b2e6fc267309: gnuplot PostScript: error bars with open circles, a white disc under each; expected CSV and meta file |
| stress-gnuplot-dot-halos.pdf | pdf-stress seed 27, a8c936fb6789: gnuplot PostScript: error bars with dots of 0.5 pt, a white disc of 3 pt under each; expected CSV and meta file |
| stress-r-d050000l.pdf | pdf-stress seed 27, 99e9b211debf: base R pdf through pdftocairo on Linux: markers set in D050000L, the copy of ZapfDingbats; expected CSV and meta file |
| stress-r-grid-no-ticks.pdf | pdf-stress seed 27, 01d0ae6ea594: base R pdf: 3 x 3 dumbbell plots without ticks, the numbers midway between two plots; expected CSV and meta file |
| stress-r-errbars-grid.pdf | pdf-stress seed 27, 401e2337b873: base R SVG: 2 x 6 plots with error bars and a minor grid, no ticks: caps beside two numbers are no ticks; expected CSV and meta file |
| stress-pstricks-diamonds.pdf | pdf-stress seed 27, ce43981cd991: PSTricks through dvips: a line with diamonds of PSTricksDotFont; expected CSV and meta file |
| stress-wk-rings-ghostscript.pdf | pdf-stress seed 27, dac9fab8acb3: matplotlib SVG through wkhtmltopdf and Ghostscript: open circles, a transparent black copy under each; expected CSV and meta file |
| stress-octave-ground-bars.pdf | pdf-stress seed 27, 07c3003435f8: Octave gnuplot: 3 x 3 plots of two bars; the white ground of a plot is no bar; expected CSV and meta file |
| digits-lost.pdf | made from stress-r-d050000l.pdf, every digit of its numbers set as 0: no points, a warning |
| stress-gg-bare-strips-side.pdf | pdf-stress seed 26, d7d2206ef1d7: ggplot2: two histograms side by side with no axis lines under the names P1 and P2: one lattice; expected CSV and meta file |
| stress-symlog-one-sided.pdf | pdf-stress seed 1, ffec897533f6: matplotlib symlog scale from 0 up, labelled 0, 1, 10, 100, 1000: linear to 1, not a log scale with a stray 0; expected CSV and meta file |
| stress-lone-box-ruled.pdf | pdf-stress seed 1, 05194d5c6f39: one matplotlib box of 0.15 of the plot on grid lines with no axis: read, its name found; expected CSV and meta file |
| stress-lone-bar-ruled.pdf | pdf-stress seed 1, 016f7eb40d89: one base R bar on grid lines with no axis, its name 2.5 sizes under the plot: read; expected CSV and meta file |
| stress-lone-bar-upright.pdf | pdf-stress seed 1, f699e4e2cf08: one pgfplots bar standing below the lowest labelled grid line, an upright grid line at its name: read; expected CSV and meta file |
| stress-twin-corner-ticks.pdf | pdf-stress seed 1, 17aeea5fa16c: gnuplot plot of two y scales, the left axis line run on by the corner ticks at both ends: both scales read; expected CSV and meta file |
| stress-tex-words-hbar.pdf | pdf-stress seed 1, 8cfdfb4783fc: names of lying bars set word by word in Computer Modern, 0.354 of a size apart: whole names; expected CSV and meta file |
| dot-row-squares.pdf | 16 small grey squares in a level row, a path each: points of a series, no dotted grid line (independent review, 2026-12-28) |
| dot-row-triangles.pdf | 16 small grey triangles, as wide as tall, in a level row: points, no dotted grid line (independent review, 2026-12-28) |
| mpl-symlog-one-side.pdf | matplotlib symlog scales labelled 0, 1, 10 and 0, -1, -10 (linthresh 2): the points under 0 are read as those over it, 0.5, 1.5, 3 and 7; expected CSV and meta file |
| Fuchs_PhD-121.pdf | from the user: two flow charts, no graph: their arrowheads and round corners are letters at no slant; the page took 1.3 GB and two minutes; no output, under a memory limit |
| 3368089.3417046-005.pdf | from the user: diagrams of small figures, no graph: 854 plain bars and dots, each tried as a letter of 45 fonts, took 1.4 GB; no output, under a memory limit |
| 2000_005_001_13754-022.pdf | from the user: clip art of 18 430 slices, no graph: it took 1.8 GB; no output, under a memory limit |
| BYTE-Printers-1993-11-018.pdf | from the user: a scanned table, no graph: 15 fonts whose maps name all 65 536 codes took 150 MB; no output, under a memory limit |
| Beyond_Good_and_Evil-025.pdf | from the user, 2026-12-24: no graph: a scanned page of text in ClearScan fonts, their outlines read once a glyph (over 100 s, now 2); no output but the message |
| BYTE-Printers-1993-11-001.pdf | from the user, 2026-12-24: no graph: a scanned page with a table, in ClearScan fonts (over 100 s, now 6); no output but the message |
| 3650212.3652114-012.pdf | from the user, 2026-12-24: two lying bar charts on one row of names, values printed at the bars' ends no tick labels, bars of 0 kept; expected CSV and meta file |
| 2403.05812v1-008.pdf | from the user, 2026-12-24: stacked areas on a log scale and five named points; exponents of two digits set one by one, a bracket beside the plot; expected CSV and meta file |
| WorkFragDevInteractiondata-015.pdf | from the user, 2026-12-24: three scatter plots in the cells of a table; an x axis of minutes with no 0; expected CSV and meta file |
| Teaching-disciplined-softdev-012.pdf | from the user, 2026-12-24: a 2 x 2 grid of histograms, each described under its x axis, hatched sliver by sliver: one lattice; a scatter plot with error bars; expected CSV and meta file |
| Stated_Preference_Methods_Using_R-189.pdf | from the user, 2026-12-24: seven low titled bar plots in base R, 2 x 3 + 1: one lattice, bars of 0 counted; expected CSV and meta file |
| monotonicity-026.pdf | from the user, 2026-12-24: a 3 x 2 grid of Stata scatter plots with fitted lines and bands, a numbered figure caption over each: one lattice named by the captions' last word; expected CSV and meta file |
| I4R-DP107-120.pdf | from the user, 2026-12-24: a 2 x 2 grid of Stata bar charts, each with its legend, titled outside its picture: one lattice; a bar of 0.00 not drawn; expected CSV and meta file |
| Fuchs_PhD-046.pdf | from the user, 2026-12-24: two rows of five scatter plots, one legend a row, the panels named over the upper row: two lattices; expected CSV and meta file |
| Complex_networks_Principles_methods_apps-181.pdf | from the user, 2026-12-24: a 2 x 2 grid of scatter plots lettered (a) to (d), log-linear over log-log: one lattice; expected CSV and meta file |
| 460-149.pdf | from the user, 2026-12-24: an R lattice of 2 x 2 scatter plots, one strip under the numbers over its column: one lattice; expected CSV and meta file |
| 3297663.3310314-007.pdf | from the user, 2026-12-24: four Excel charts of stacked bars in patterned fills, two with a line on a right scale, categories named in two levels: two lattices named by the captions; expected CSV and meta file |
| 2609.12708v2-033.pdf | from the user, 2026-12-24: three charts of lying stacked bars over one x axis, one legend: one lattice; expected CSV and meta file |
| 2607.05188v1-008.pdf | from the user, 2026-12-24: a 2 x 2 grid of line-and-marker plots, a mark before each title, one legend under them: one lattice; expected CSV and meta file |
| green-fuzzing-011.pdf | from the user, 2026-12-25: a 7 x 8 ggplot2 grid of bar charts, a dot before each bar, and a 2 x 2 grid of box plots: two lattices; expected CSV and meta file |
| Rodrigues_PhD-169.pdf | from the user, 2026-12-25: six scatter plots with the same legend in each: one lattice named by the y descriptions; expected CSV and meta file |
| zheng-phd-182.pdf | from the user, 2026-12-25: an SPSS box plot of two series, its legend outside; expected CSV and meta file |
| cellBiologyByTheNumbersJuly2015-154.pdf | from the user, 2026-12-25: six line graphs drawn as pictures: warned of, nothing written; meta file |
| 2001.10488v4-225.pdf | from the user, 2026-12-25: two Mathematica scatter plots of dots drawn as round-capped strokes of no length; expected CSV and meta file |
| NameRecall22ICPC-006.pdf | from the user, 2026-12-25: five step charts, three over two, series told apart by solid and dashed lines: one lattice; expected CSV and meta file |
| s10664-023-10339-2-019.pdf | from the user, 2026-12-25: two box plots under four tables: one lattice; expected CSV and meta file |
| Francis_Carver_Thesis-172.pdf | from the user, 2026-12-25: eight line plots of twelve series, one legend right of them: one lattice; expected CSV and meta file |
| JSS2023_microservice_evolution-011.pdf | from the user, 2026-12-25: eleven plots of stacked areas over their own months, one y scale a row, the series named inside the legend's boxes: one lattice; expected CSV and meta file |
| GovernmentPurchasesPlant-LevelPro_preview-029.pdf | from the user, 2026-12-26: a 2 x 2 grid of line plots turned a quarter anticlockwise, months written 1943m1 (Stata), a line to each y scale told by the colour named in its description; four y ranges, one lattice named by the titles under the plots; expected CSV and meta file |
| Vul_management_Linux_distrib-024.pdf | from the user, 2026-12-26: two distributions back to back on a y scale of 1000, 0, 1000: the lower half read as negative counts, the outlines as lines; expected CSV and meta file |
| King_PhD-248.pdf | from the user, 2026-12-26: a 2 x 2 grid of histograms turned a quarter clockwise, titled [i] Project A to [iv] Project D under the plots: one lattice; the days blocked out in grey are no bars; expected CSV and meta file |
| King_PhD-261.pdf | from the user, 2026-12-26: a 2 x 2 grid of scatter plots of open circles turned a quarter anticlockwise, a title over and a sub-caption under each, dashed grid lines across: one lattice; expected CSV and meta file |
| Memory_systems_cacheDRAMdisk-895.pdf | from the user, 2026-12-26: a grid of four by six little plots of four marked lines each, no legend, 90nm to 32nm over the columns and 16 kB to 512 kB left of the rows: one lattice; expected CSV and meta file |
| LogicProbPragSyllogistic_Reasoning-018.pdf | from the user, 2026-12-26: a row of four ggplot2 scatter plots with error bars both ways, one y scale left of the first, one legend: one lattice; the points over 0 are no ticks of the middle panels; expected CSV and meta file |
| griffiths11a-030.pdf | from the user, 2026-12-26: three matrices of 100 rows drawn as pictures of a pixel to a cell, the first one inline: the black cells as filled squares; expected CSV and meta file |
| 770400a167-006.pdf | from the user, 2026-12-26: eight matplotlib scatter plots in two columns, each with three y scales in the colours of their points, the third on a line of its own: one lattice, the third scale in a column of its own; expected CSV and meta file |
| opeq-012.pdf | from the user, 2026-12-26: a 2 x 2 grid of scatter plots of seven series of 51 points, one legend in the first, triangles up and down two series, one y scale of the four a log one: one lattice; expected CSV and meta file |
| fmcad-2016-proceedings-083.pdf | from the user, 2026-12-26: Excel lines smoothed, copied by Word: a cumulative count of 2408 curves running back a little along x (the page failed: min() of nothing, a path of curves alone), a dashed and a dotted line each one path of round-capped outlines, clipped to the plot; all three named by the legend; expected CSV and meta file |
| phd-thesis-101.pdf | from the user, 2026-12-26: Thesis page: a ggplot2 chart of three horizontal stacked bars, legend at the right, totals printed at the bars' ends; expected CSV and meta file |
| 460-016.pdf | from the user, 2026-12-26: Page of twelve R scatter plots whose points were flattened into about a hundred pictures; expected: no CSV, a warning for each plot |
| 2511.00915v2-004.pdf | from the user, 2026-12-26: Paper page: a 2 x 2 grid of R line charts and a column of three, titled; expected CSV and meta file |
| 3624062.3624200-006.pdf | from the user, 2026-12-26: Paper page: eight MATLAB line charts with a right axis each, the last two larger and centred under the others; expected CSV and meta file |
| SingleLetter17ICPC-004.pdf | from the user, 2026-12-26: Paper page: five R histograms and five stacked bar charts one under another, named flush with their left sides; expected CSV and meta file |
| ipdps25-1-010.pdf | from the user, 2026-12-26: Paper page: a row of three matplotlib line charts and two rows of four bar charts, a legend over each row; expected CSV and meta file |
| 2612.14811v1-010.pdf | from the user, 2026-12-26: Preprint page: twelve matplotlib scatter plots with fitted curves and bands, four to a row; expected CSV and meta file |
| electronics-11-03827-017.pdf | from the user, 2026-12-26: Journal page: six Excel stacked area charts, slanted months written 2020.12; expected CSV and meta file |
| embeddedsystems-study-181105_en-143.pdf | from the user, 2026-12-26: Report page: two ruled tables of numbers with blue headings; expected: no graph |
| 1707.08356v2-018.pdf | from the user, 2026-12-27: 2 x 2 line plots with one legend and a y description a row, two line plots under them: two lattices, their panels named by letter and descriptions; expected CSV and meta file |
| 2001.10488v4-312.pdf | from the user, 2026-12-27: a line and a labelled arrow; expected CSV and meta file |
| 2507.19457v2-030.pdf | from the user, 2026-12-27: six titled bar charts, a legend in each, and a row of two scatter plots: two lattices; expected CSV and meta file |
| 2510.01272v1-022.pdf | from the user, 2026-12-27: two rows of three titled line charts, the upper with a second scale at the right, its lines matched by colour: two lattices; expected CSV and meta file |
| 3475716.3475783-007.pdf | from the user, 2026-12-27: a column of four line plots told apart by their y descriptions, a legend over some lines, and a row of three titled bar charts: two lattices; expected CSV and meta file |
| Generalized_Linear_Models_in_R-book-245.pdf | from the user, 2026-12-27: 2 x 2 line plots, two of one title: one lattice, the two numbered; expected CSV and meta file |
| J3-014.pdf | from the user, 2026-12-27: two rows of three box plots, a description under each: two lattices; expected CSV and meta file |
| Liao_Large-scale_Empirical_Study-009.pdf | from the user, 2026-12-27: three columns of two cumulative line charts with arrows and notes in the plots, a description under each: three lattices; expected CSV and meta file |
| Liao_Large-scale_Empirical_Study-011.pdf | from the user, 2026-12-27: a column of four violin plots and one of two, a description under each: a lattice a figure; expected CSV and meta file |
| Logemann_MSc-077.pdf | from the user, 2026-12-27: a heat map of whole-number squares drawn as one picture; expected CSV and meta file |
| RankPseudo-RankIndependentObs-065.pdf | from the user, 2026-12-27: two rows of three scatter plots with lines, a formula inside each: two lattices; expected CSV and meta file |
| ab-testing-p-hacking-057.pdf | from the user, 2026-12-27: 3 x 3 contour plots, a title over each: one lattice, the contours named by their values; expected CSV and meta file |
| n9qCEP9fd2QoJRYZr-010.pdf | from the user, 2026-12-27: two bar charts with a line and a second scale in percent: one lattice; four bar charts under them, each its own; expected CSV and meta file |
| ssrn-4650660-015.pdf | from the user, 2026-12-27: 4 x 3 box plots and two under them, a description under each: one lattice of 14; expected CSV and meta file |
| 1-s2.0-S0166497225000653-main-018.pdf | from the user, 2026-12-27: three wavelet spectra drawn as pictures on a log period axis (10, 17, 20, 35), a picture for colour bar with numbers beside it, nine plots in all, the text drawn as outlines: the green dashes of a curve are no digits 1, the filled ticks no points (point counts only) |
| 2003.04755v1-021.pdf | from the user, 2026-12-27: four ggplot2 line charts whose x labels are ranges, 1,3 to 22,24: names of categories, each line read at them, no numbers 13, 46 ... 2224; expected CSV and meta file |
| uneven-ticks.pdf | made 2026-12-27: tick values that fit no scale (matplotlib, set_xticklabels): 1, 3, 4, 20, 25, 90 a step apart, the points between two ticks placed evenly between their values; releases 2.4, 2.5, 2.6, 2.6.1, 3.0, 3.1 are names; expected CSV and meta file |
| 1217935.1217942-008.pdf | from the user, 2026-12-27: a bar chart over Linux releases: the ticks named in two rows by turns, 0-5, 5-10 ... under 2.4, 2.5 and 2.6, no scale from 2.4 to 2.6; expected CSV and meta file |
| 1529145-001.pdf | from the user, 2026-12-27: a page of text over a full-page scan (2550 x 3300 grey JPEG): no graph, in little memory (its pixels held 1 GB); no output |
| 1-s2.0-S1877050923012188-main-002.pdf | from the user, 2026-12-27: 2 x 3 Excel line charts, Project P1 to P6, slanted dates under each: one lattice; fonts whose ToUnicode map calls every glyph a space; expected CSV and meta file |
| 2011.11942v1-014.pdf | from the user, 2026-12-27: two LaTeX tables, the larger open at its sides, its column rules cut line by line: no graph; no output |
| 2101.10789-010.pdf | from the user, 2026-12-27: two rows of two histograms with a fitted curve, linear and log: the row label over the left one is both panels title, the legend in the right one names both; accents set over their letters; expected CSV and meta file |
| 220222_2-166.pdf | from the user, 2026-12-27: a curve in the colour of the left scale (carbon dioxide) and dots in that of the right one (temperature): both read, each on its own scale; the 2 of CO2 is no tick label; expected CSV and meta file |
| 2023-78840-001-010.pdf | from the user, 2026-12-28: a row of four line plots, a description over each and one legend in the first, one lattice; at their right a picture of a scatter plot (not read) |
| 460-282.pdf | from the user, 2026-12-28: a 3 x 5 grid of line plots, a boxed description in each at the top right: one lattice |
| 61676858-107.pdf | from the user, 2026-12-28: two line plots of seven curves each, a legend in each and a description over it: one lattice (point counts only) |
| 2607.25361v1-005.pdf | from the user, 2026-12-28: a 2 x 3 grid of filled line plots, a description in each at the top right, one legend underneath: a lattice a row |
| embeddedsystems-study-181105_en-136.pdf | from the user, 2026-12-28: stacked bars of amounts of money (70 b€), the years in groups named under them, a long legend at the right |
| Maj-Petr_PhD-084.pdf | from the user, 2026-12-28: a histogram on a log axis, a dashed vertical line, a legend at the right |
| cellBiologyByTheNumbersJuly2015-174.pdf | from the user, 2026-12-28: two line charts, diagrams inside the right one, the legends outlined glyphs (series unnamed) |
| AER-2022-0522_app-094.pdf | from the user, 2026-12-28: a 2 x 3 grid of scatter plots with error bars, cohort years as names, a legend at the lower right: one lattice |
| ArianeWuerbach-Phd-240.pdf | from the user, 2026-12-28: a turned grid of 22 histograms, a title over each: one lattice |
| 2609.12708v2-024.pdf | from the user, 2026-12-28: a 3 x 2 grid of scatter plots with one legend, one lattice; under it a row of three heat maps, each with its own colour bar, one lattice |
| Derex_etal_NatHumBeh_2019-004.pdf | from the user, 2026-12-28: four maps of four quarters each, scales running out from the middle, one lattice; four heat maps, a row of colour bars one picture; bars with dots of several sizes up their middles |
| tacl_a_00596-012.pdf | from the user, 2026-12-28: page 12 of the paper: six panels in two columns and three rows, error bars drawn as thin filled shapes behind their markers (`--errbars`); two are wholly hidden by theirs. Its caption stopped the page under typeguard |
| 16016-061.pdf | from the user, 2026-12-29: a page of a regression table: two rules across, one upright: no graph |
| 2001.10488v4-126.pdf | from the user, 2026-12-29: three rows of three closed curves, each named by the number in its middle: one lattice |
| 2017-sqj-024.pdf | from the user, 2026-12-29: two figures of two lying bar charts each, a legend under the lower ones |
| 2605.17119v1-008.pdf | from the user, 2026-12-29: two charts of grouped bars, their legends over them with one blue at two to four opacities |
| 2303.07071-007.pdf | from the user, 2026-12-29: a scatter plot of 36 points; the violin beside it, its x axis described but with no category, is left out |
| 460-196.pdf | from the user, 2026-12-29: a scatter plot matrix of five variables, 20 panels of 500 circles set in a symbol font |
| zheng-phd-095.pdf | from the user, 2026-12-29: two scatter plots, a name over the left end of each; one lattice |
| zheng-phd-097.pdf | from the user, 2026-12-29: a turned five by four grid of scatter plots, named over the columns and left of the rows; one lattice |
| yang2010-002.pdf | from the user, 2026-12-29: a scatter plot with fitted lines, drawn as one picture; a vector legend of two columns, each name with an outlined theta; nothing written, warnings and meta file |
| ArianeWuerbach-Phd-241.pdf | from the user, 2026-12-30: a turned grid of five by five stem plots, three missing at the end of the last row: one lattice; the line of zero with two numbers in the row of the x labels is no axis; expected CSV and meta file |
| CanariesintheCoalMine_Nov25-029.pdf | from the user, 2026-12-30: two by three groups of four line plots with bands, a title over each plot and a sub-caption under each group: one lattice, the group in x_top_group; the page number is no tick label; expected CSV and meta file |
| IWPD2017-006.pdf | from the user, 2026-12-30: two by three scatter plots, each named under its x axis, two blue lines and a red one across each: one lattice; a diagram under them and two tables beside; expected CSV and meta file |
| Story_Points_Changes_in_Agile-050.pdf | from the user, 2026-12-30: seven rows of box plots under numbered strips, five projects or so on each x axis, each row with a sub-caption: one lattice, the row in y_right_coord; expected CSV and meta file |
| Vul_management_Linux_distrib-025.pdf | from the user, 2026-12-30: a box plot and five bar charts in a grid of three by two, a legend over each and a sub-caption under it: the box plot by itself, the bar charts one lattice; expected CSV and meta file |
| libprobe-ease-25-009.pdf | from the user, 2026-12-30: four by four panels of 15 907 thin bars (left scale) and as many dots (right scale), the scales at the ends of each row and in the colour of their data, no x ticks: one lattice (`--add-axis x 0,100`); expected CSV and meta file |
| pellegrin2021-042.pdf | from the user, 2026-12-30: two by four histograms with a cumulative line on a right scale, all text drawn as shapes, a letter and a description with a Greek letter or an index under each: one lattice; the bar at the end of the axis half cut off; expected CSV and meta file |
| tawosi2022esem-009.pdf | from the user, 2026-12-30: three by two panels of box plots on the numbers 1, 2, 3, 5, 8, 13 as categories, a coloured line of diamonds, each named under its x axis: one lattice; expected CSV and meta file |
| tbc-146.pdf | from the user, 2026-12-30: two by two plots of three lines, a plot of two lines set in each, a legend in the first of either: a lattice of the outer plots and one of the insets; error bars of no length in three circles are no points; expected CSV and meta file |
| 2000_005_001_13754-038.pdf | from the user, 2026-12-30: a line chart whose line is filled outlines, four corners a piece: eight values (its page stopped with a Typeguard error); expected CSV and meta file |
| 2000_005_001_13754-039.pdf | from the user, 2026-12-30: a line chart whose line is a filled outline with stepped joints: eight values; expected CSV and meta file |
| 2401.02772-027.pdf | from the user, 2026-12-31: a survival function on log2 scales, all text outlined in Computer Modern: the x label 6, read as 9 by its template, read by its exact outline; expected CSV and meta file |
| 220222_2-169.pdf | from the user, 2026-12-31: three plots of curves named by words in their own colours (coal, oil, gas), no legend; expected CSV and meta file |
| 2600821.2600841.pdf | from the user, 2026-12-31: a font whose name is Shift-JIS bytes (Typeguard); 5233 discs, many on one spot, once 88 s; expected CSV and meta file |
| ESEUR-227.pdf | from the user, 2026-12-29: three scatter plot matrices, a lattice each, the third with notched box plots down its diagonal |
| Maj-Petr_PhD-154.pdf | from the user, 2026-12-29: three histograms of dates at half opacity on a pseudo-log scale |
| WorkFragDevInteractiondata-019.pdf | from the user, 2026-12-29: two rows of three box plots under a ruled table, a lattice each |
| 2607.13438v1-005.pdf | from arXiv, 2026-12-29, read for the first time in the work on legends: six panels of bands and lines, one legend in the first; a name of the four missed for its line drawn a little unlike its sample |
| 2607.13438v1-007.pdf | from arXiv, 2026-12-29, read for the first time in the work on legends: nine panels, a legend of black solid and dashed lines naming blue and red ones by their dashes alone; two scales each |
| 2609.02753v3-015.pdf | from arXiv, 2026-12-29, read for the first time in the work on legends: two histograms drawn as step lines, their legend empty boxes above the plot |
| 2610.13704v1-008.pdf | from arXiv, 2026-12-29, read for the first time in the work on legends: four panels of eight lines by colour and dashes, one legend in a row under them |
| 2610.13708v1-010.pdf | from arXiv, 2026-12-29, read for the first time in the work on legends: three panels of markers told apart by fill, their legend in a row above; three more with two lines each |
| 2610.13809v1-010.pdf | from arXiv, 2026-12-29, read for the first time in the work on legends: four figures, each with its own legend of two rows, colours used again from one to the next: box plots, markers, bars |
| 2610.25546v1-003.pdf | from arXiv, 2026-12-29, read for the first time in the work on legends: three black step lines, solid, dashed and dotted, beginning at the tick labels T1, T2 and T5: named by the legend |
| 2610.25798v1-013.pdf | from arXiv, 2026-12-29, read for the first time in the work on legends: two line charts of five markers; legend names with a Greek letter that has no text and a subscript |
| stress-tiny-panels-unread-keys.pdf | pdf-stress seed 23, a371d1aa6eec: 24 panels drawn very small, legend keys whose names cannot be read: the page once stopped at the second look (KeyError). The values are not checked |
| stress-inset-legend-over.pdf | pdf-stress seed 20, 1639d245fb57: an inset whose legend lies over the main plot's, the same names and colours: the keys of both are keys, none of them points |
| stress-inset-legend-over-scales.pdf | pdf-stress seed 20, 19e102a55037: a plot and its inset with a scale on each side, a legend of eight in each: the series are read on both scales |
| stress-mpl-group-zeros.pdf | pdf-stress zeros set, 83d1cb84005b: matplotlib: grouped bars of two series, six of value 0: each a bar of its series at 0 |
| stress-lo-every-other-name.pdf | pdf-stress zeros set, 28036b114b73: LibreOffice: 25 categories, each second name left out for want of room, the names slanted: a bar without a name is #2, #4 ..., not its neighbours |
| stress-lo-twice-size.pdf | pdf-stress zeros set, 9603f87615dd: LibreOffice bars on a page at twice its size: the ticks at the ends of the x axis are no sides of the plot (no graph was found) |
| stress-baser-heat-names-left-out.pdf | pdf-stress seed 25, 4a33854c69bf: base R: a heat map of 25 columns, seven names left out: their tiles are written, numbered by place |
| stress-gg-heat-name-of-sibling.pdf | pdf-stress seed 25, fdb2c4773d73: ggplot2: four heat maps of 25 columns, one name lost in one panel, taken from the others |
| stress-gnuplot-plus-short-bar.pdf | pdf-stress seed 25, 696784c21619: gnuplot: plus signs with error bars, one bar as short as its plus: its white halo is no point |
| stress-baser-star-line.pdf | pdf-stress seed 25, 9801d5ae297c: base R: stars of four strokes on the corners of a line: their level and upright rays are no markers |
| stress-mpl-small-palette.pdf | pdf-stress seed 25, 8228f1089cda: matplotlib: a heat map of nine colours, an image of 4 bits a pixel whose predictor does not say so (its cells came out slanted) |
| stress-gg-facets-no-ticks.pdf | pdf-stress seed 25, 5687db7c3c6f: ggplot2: 3 x 3 heat maps without tick marks: the names between two panels are of the panel they stand next to |
| stress-mpl-violins-log.pdf | pdf-stress seed 25, aa6c29fe613b: matplotlib: violins holding box plots on a log scale: a whisker over half the body long is not the violins own bar |
| stress-mpl-floating-and-foot.pdf | pdf-stress seed 25, 8023fd6af437: matplotlib: two floating bars and one from the foot of the plot: all three are floating |
| stress-pgf-slanted-bin-numbers.pdf | pdf-stress seed 25, 61c015ab5dc4: pgfplots: a histogram with 26 slanted numbers: read in twos they are no names |
| stress-mpl-dumbbell-big.pdf | pdf-stress seed 25, e5c1fff7722e: matplotlib through cairo: large round markers of many edges are no violins |
| stress-gg-violins-minimal.pdf | pdf-stress seed 25, 6e2e0a90dec6: ggplot2 theme_minimal: four panels of violins under names with no strip, one violin past the last grid line: one lattice |
| stress-gg-dumbbell-minimal.pdf | pdf-stress seed 25, a7f7daf6dfb6: ggplot2 theme_minimal: two dumbbell charts, a point past the last grid line |
| stress-baser-bins-bare.pdf | pdf-stress seed 25, 7497c5001aea: base R: a histogram with no axis lines, its numbers under the sides of the bins |
| stress-mpl-titles-left.pdf | pdf-stress seed 2612, 760976f6db85: seaborn: two bar charts titled at the left, sharing their scales: each its own title, one lattice |
| stress-mpl-feet-no-ticks.pdf | pdf-stress seed 2612, 43ac902a034e: matplotlib through pgf: bars, no tick marks, the numbers in another font: the scale stands on the feet of the bars |
| stress-pgf-bar-keys.pdf | pdf-stress seed 2612, b6997f5e65eb: pgfplots: a legend over the feet of the bars, two little bars to each key: none is a bar |
| gg-huge-points.pdf | ggplot2, two see-through points 107 pt across, running out of the plot |
| gg-facets-lone-names.pdf | ggplot2 facets of one category each: the strips' names as x_top |
| gg-violin-dodged-outlines.pdf | ggplot2 violins dodged by a colour: white, told apart and keyed by their outlines |
| gg-violin-number-blunt.pdf | ggplot2 violins on a number x axis with their points: two of the three blunt at their ends |
| mpltest-symlog-few.pdf | matplotlib symlog scales labelled -10, -1, 0, 1, 10 only (linthresh 20, 2 and the default) |
| mpltest-big-markers.pdf | three open diamonds of 30 pt, alone in their plot |
| mpltest-fillstyles.pdf | matplotlib's fillstyle: thirteen markers full, half filled four ways, and open; 156 points |
| mpltest-box-nobox.pdf | matplotlib's boxplot(showbox=False): medians, whiskers and caps, no boxes |
| mpltest-bar-offset.pdf | matplotlib's bar(bottom=...): three bars floating over a number scale with an offset, +2e4 |
| mpltest-barh-single.pdf | matplotlib's barh([1], [3]) over grid lines: one lying bar over 91% of the plot, the grid lines no values on it |
| mpltest-bar-single.pdf | matplotlib's bar([1], [3]): one bar over 91% of the plot |
| 2604.20779v1-027.pdf | Paper page (Figs. 24, 25): a seaborn bar chart with names turned 30 degrees about their middles; a stacked area chart on a date axis (dates with minus signs), clipped to its plot, with two purple lines on the purple right scale; expected CSVs and meta file |
| Flexible-learning-002.pdf | Journal page (Fig. 1): two ggplot panels flattened into 9000 slivers and seven pictures; axes read, no points, a warning for each; meta file |
| apiace-jwe-2024-033.pdf | Journal page (127 KB): a pgfplots bar chart of ten series in four groups, values printed turned at the bar tops, small ones in powers of ten, legend keys of two little bars each; expected CSV and meta file |
| Fine_grainedDataSetAndAnalysi-033.pdf | Journal page (354 KB): three matplotlib line panels of translucent lines flattened into slivers, one lattice (the third's five lines read, and of the others the lines that meet no other of their colour), and a bar chart with outlined names; expected CSVs and meta file |
| tsai2013-002.pdf | Journal page (105 KB): a line chart of four series with an inset (outlined labels, read), one legend for both, dotted lines drawn as tiny dots; expected CSV and meta file |
| ARTEAGA_PhD-056.pdf | Thesis page (83 KB): three Vega-Lite stacked bar charts with one shared legend under the middle one, counts printed on white backing boxes; expected CSVs and meta file |
| dasilva2016-007.pdf | Paper page (205 KB): two tables (one of decimal-comma numbers) and a line graph that is a picture; no graph |
| ICSE24_Extrapolation-007.pdf | Paper page (274 KB): three ggplot2 lattices (each one graph), box plots and five triangular heat maps with printed values; expected CSVs and meta file |
| diss_finalfinal-067.pdf | Thesis page (Fig. 3.14): four hatched bar charts of quarters (Q1 14 ... Q1 18) with a framed legend over the top right panel; expected CSVs and meta file |
| dpqv-049.pdf | Paper page (Fig. 11): 36 base R density plots, six by six, each with its own x description: one lattice graph, the descriptions in x_top_coord; expected CSV (gzipped) and meta file |
| 460-314.pdf | Book page (Fig. 6.46, 6.47): a line in a smoothed 95% credible band, and a table of MCMC panels with no y references (not read); expected CSV and meta file |
| 460-022.pdf | Book page (Fig. 1.9): heat map of 836 cells, runs of like cells drawn as one rectangle, with a stepped colour legend of rectangles; expected CSV and meta file |
| ssrn-1029383-026.pdf | Paper page: an Excel stacked area chart (Imports over Net US production) on a grey background; must be read as stacked areas, not a confidence band |
| mpl-varwidth.pdf, mpl-marimekko.pdf | made by `tests/make_chart_kinds_pdfs.py`: a histogram of unequal bins and a Marimekko chart, bars whose width carries a value (x written min,max); compared with the known values |
| mpl-varwidth-horizontal.pdf, mpl-dumbbell-upright.pdf | made by `tests/make_chart_kinds_pdfs.py`: the unequal bins turned on their side (y written as the bin top with y_base) and a dumbbell chart standing up; compared with the known values |
| mpl-parallel.pdf, mpl-slope.pdf, mpl-dumbbell.pdf | made by `tests/make_chart_kinds_pdfs.py`: parallel coordinates (four axes with scales of their own), a slope chart with names beside the line ends, a dumbbell chart with a legend of two years; compared with the known values |
| mpl-slope-lines.pdf, mpl-ridgeline-polygons.pdf | made by `tests/make_chart_kinds_pdfs.py`: a slope chart of lines only named at their ends; ridges drawn as filled and outlined polygons; compared with the known values |
| mpl-legend-of-next-panel.pdf | made by `tests/make_chart_kinds_pdfs.py`: two scatter plots, the legend in the first of its filled squares; the open triangles of the second, in the same colours, have no name |
| mpl-ridgeline.pdf | made by `tests/make_chart_kinds_pdfs.py`: a ridgeline plot of five densities over a category axis (y written category,height); compared with the known values |
| mpl-tick-clock.pdf, mpl-tick-ampm.pdf, mpl-tick-datetime.pdf, mpl-tick-degrees.pdf, mpl-tick-latlon.pdf, mpl-tick-decibels.pdf, mpl-tick-currency.pdf, mpl-tick-fractions.pdf, mpl-tick-pi.pdf | made by `tests/make_tick_label_pdfs.py`: tick labels in units of their own (clock times, hours with AM and PM, dates with times, degrees and map coordinates, decibels, euros and pounds, fractions, multiples of pi), points between the ticks; read as numbers, not categories; compared with the known values |
| mpl-linear-decades.pdf | made by `tests/make_tick_label_pdfs.py`: a linear axis labelled at 1, 10, 100 and 1000, with tick marks and with labels alone; read as numbers, not categories or a log axis; compared with the known values |
| mpl-log2.pdf, mpl-loge.pdf, mpl-forest.pdf | made by `tests/make_tick_label_pdfs.py`: log axes of base 2 and e labelled 2^n and e^n; a forest plot whose narrow log axis is labelled only 6x10^-1 and 10^0; compared with the known values |
| mpl-steps.pdf, mpl-hist-step.pdf, mpl-kaplan-meier.pdf, mpl-rug.pdf | made by `tests/make_tick_label_pdfs.py`: step lines (post and pre) and an outlined histogram, one point per value or bin; a survival curve with censor ticks; a rug plot; compared with the known values |
| mpl-violin-upright.pdf, mpl-violin-lying.pdf, mpl-polar-bars.pdf | made by `tests/make_tick_label_pdfs.py`: matplotlib violins (body, bar, caps, median) standing and lying; a rose of polar bars; compared with the known values |
| mpl-middle-turned-numbers.pdf, mpl-middle-turned-names.pdf | made by `tests/make_tick_label_pdfs.py`: numbers, and names of 1 to 11 letters, turned 45 degrees about their middles under an axis without tick marks; compared with the known values |
| ggplot-hung-numbers.pdf, ggplot-hung-names.pdf | made by `tests/make_hung_label_pdfs.R`: the same with ggplot2, which hangs turned labels by the middle of their upper edge, half their length over the axis line; compared with the known values |
| mpl-label-shift-on-end.pdf, mpl-label-shift-slanted.pdf, mpl-label-shift-other-font.pdf | made by `tests/make_label_shift_pdfs.py` with matplotlib 3.10.1: no tick marks, x labels turned 90 and 30 degrees; known values; the third in a font whose shift was not measured, expected CSV |
| bokeh-pixel-ticks.pdf | made by `pdf-habits.sh`: bokeh's tick probes through rsvg, tick marks on whole pixels; expected CSV, meta file and warning |
| pg2c-boxed-letters.pdf | from the coverage tests' handoff (pg2c), 2026-12-25: two reportlab bar charts, a black box for each letter the font lacks, something painted over the page later (KeyError, the page lost); counts |
| pg2c-pattern-strokes.pdf | from the coverage tests' handoff (pg2c), 2026-12-25: a matplotlib plot and inset, a stroke in a pattern at the place of a coloured one (TypeError, the page lost); counts |
| pg2c-violins-dotted.pdf | from the coverage tests' handoff (pg2c), 2026-12-25: nine matplotlib violin plots, 10,849 dots of dotted lines each an outline; counts, within 60 s |
| pg2c-slow-bars.pdf | from the coverage tests' handoff (pg2c), 2026-12-25: gnuplot bar charts, 2934 outlined labels, 3864 plot boxes; counts, within 90 s |
| pg2c-slow-legends.pdf | from the coverage tests' handoff (pg2c), 2026-12-25: 18 Octave bar charts, 28,482 paths, 12,836 outlined labels; counts, within 200 s |
| pg2c-turned-boxes.pdf, pg2c-turned-names.pdf, pg2c-turned-histograms.pdf, pg2c-turned-bands.pdf | from the coverage tests' handoff (pg2c), 2026-12-25: matplotlib and pgfplots graphs on pages drawn turned clockwise, read as upright (checked against the data drawn); expected CSVs and meta files |
| pg2c-turned-names-up.pdf, pg2c-turned-lines-up.pdf | from the coverage tests' handoff (pg2c), 2026-12-25: the same turned anticlockwise; expected CSVs and meta files |
| json/*.json | snapshots of the --json output of nine cases (mpl-kaplan-meier, mpl-forest with --errbars --internal, 2610.25798v1-013, Teaching-disciplined-softdev-009 (a lattice, a record a panel), mpl-twin-axes, mpl-polar-bars, mpl-tick-currency, month-axis, mpl-hexbin): `tests/check_json.py` validates each against docs/output.schema.json, checks its points against the CSV of the same run and compares it with its snapshot |
| (no PDF: `tests/check_layers.py`) | the package layering: every run-time import of pdfpoints goes down its layers (records and geometry, scales, read, text, axes, graphs, marks, charts, naming, output, stages, pipeline, command line); and a named tuple that other modules use has its field types read in its own module, so that typeguard finds them |
| (no PDF: `tests/check_together.py`) | eight pages of different kinds in one document, in both orders and from the kept stages: each graph's CSV and JSON as from its page alone |
| (no PDF: `tests/enlarged.txt`) | 29 of the PDFs above, one of each kind of axis and graph, read half, 1.25 times and twice as large: the same points (`tests/check_enlarged.py --sample`; needs pikepdf, skipped without it) |
| (no PDF: `pdf-stress/src/stress.py --selftest`) | pdf-stress.sh (pdf-stress/SPEC.md): its comparer and reporter find each fault injected into a fake pdfgraph2csv output as its difference class, at the pdfgraph2csv step behind it (two kinds failing at one step make one signature); the CSV, meta and numbering checks, legend keys, exact duplicates and self-checks find their injected faults; its copies of pdf-habits.sh's run_p2c.py and extract.py, and its README's Options (made from `--help`), are current (`pdf-stress/sync.py --check`) |
| boxer-1.pdf ... boxer-45.pdf | eleven small bar charts (cairo, R, Excel, LibreOffice) supplied with the values used to draw them: no x axis line (16, 25, 29, 45) or no y axis line (1), two categories (1, 3, 31), rotated names drawn as outlines (22), grid lines for ticks (15), a legend left of the y axis title (28), large error bars (3), ranges as labels written min,max (29, 32, 45, in um) |
| swed-bank-namecol.csv | swed-bank.pdf again with `--namecol --integer y`: the rows of the pages before the last are written to a spill file as each page ends and read back for the CSV; the expected file was made by the program of 2026-12-08, which held every row |
| number-run.pdf | made by `tests/make_synthetic_pdfs.py`: mpl-tick-clock.pdf with 60 whole numbers and no operator after its plot (a damaged stream); read at once, as the original |
| damaged.pdf (beyond qpdf's repair), not-a-pdf.pdf, no-graph.pdf, many-shapes.pdf, zero-width-glyph.pdf, doubtful-axes.pdf | must fail cleanly or report that no graph was found (cases without `--expect` check only the exit status and the message) |

`schumpeter-001.reference.csv` is the reference supplied with the PDF
(compared with tolerance 0.001 and never overwritten).  The other expected
CSVs were produced by the program; for the matplotlib files they equal the
plotted values to within 5e-7 (relative), the error of the axis mapping fitted
to the tick marks, which matplotlib writes with 5 decimals.

## Adding a case

1. Copy the PDF into `tests/data/`.
2. Add a case at the end of `tests/cases.txt`: a block of `case NAME`,
   `pdf`, `expect`, optionally `tol`, `exit`, `stderr`, `counts`, `meta`,
   `args` ... (the comment at the top of the file lists them all);
   `tests/check_cases.py` checks the file.
3. `tests/run_tests.sh --update -k "<case name>"` to write the expected CSV.
4. Check that CSV by hand before trusting it; then it is a regression baseline.

After an intended change in the program's output, run `--update` and review
the changed CSVs (e.g. with `git diff`) before accepting them.

Cases with `--meta` also compare the `-meta` file with an expected CSV
(`*.meta.csv` in `tests/data`).

The synthetic test PDFs are made by Python programs in `tests/`;
`tests/run_tests.sh --generate` re-creates them and then runs the cases:

    make_line_plus_pdf.py    synthetic-line-plus.pdf, synthetic-rotated-*.pdf
    make_date_axis_pdf.py    synthetic-date-axis.pdf and its reference CSV
    make_runon_labels_pdf.py synthetic-runon-labels.pdf
    make_hung_label_pdfs.R   ggplot-hung-*.pdf (needs R and ggplot2; run by hand)
    make_square_chains_pdf.py synthetic-square-chains.pdf: squares in chains rising from the x axis, none a stacked bar
    make_random_symbols_pdf.py  random-*.pdf, random10-*.pdf: 1000 random points per marker kind, with their true values
    make_synthetic_pdfs.py   mpl-*.pdf (needs matplotlib)

`tests/make_letter_templates.py PDF ...` writes pdfpoints/letter_shapes.txt,
the moments of the letters of the fonts installed here and of those
embedded in the PDFs named (numbers only, no outlines).

`tests/make_digit_templates.py` prints the digit templates embedded in
`pdfpoints/normalise/outlined_text/digits.py` (needs Pillow and the Liberation/DejaVu fonts,
which the program itself does not use).

`tests/perf.sh [DIR]` times the program on five large PDFs written by
`tests/perf_pdfs.py` (100 000 circles, 100 000 squares, 50 line panels, a
line of 1 000 000 vertices, 5 000 circles with error bars; plain PDF, no
plotting library), printing each one's time, rows and five slowest stages,
steps or rules.  It is not part of run_tests.sh: times depend on the
machine, so compare two versions of the code on one machine.

`tests/ops.py [REV] [--pdf PDF ...]` counts the calls made on eight heavy PDFs
against a commit, and names the functions that grew where a PDF makes 10 %
more. It does not see a loop that calls nothing.
