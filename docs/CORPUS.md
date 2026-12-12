# pdfgraph2csv — the regression corpus

Every real PDF of the regression suite (`tests/data`) and what it tests
(section 19.3 of the specification: [spec/testing.md](spec/testing.md)).

| File | What it exercises |
|---|---|
| schumpeter-001 | ggplot2 plot in a LaTeX Form XObject; Bézier circles; legend; supplied reference CSV (tolerance 0.001) |
| rofpc-19 | four log-log graphs in one stream; ZapfDingbats circles; titles; figure caption below stacked graphs |
| mpl-two-panels-log, mpl-multipage-markers | matplotlib; panels; marker XObjects; duplicates; vector minus signs; `--pages`, `--internal` |
| effort-fig2-excel-diamonds | Excel via Distiller; ~3000 diamonds of four lines; inward ticks; several labels in one TJ; sub-caption titles |
| swed-bank | 9 pages; Excel scatter plots in separate forms; fill+outline diamonds; bar charts with category axes; captions set apart from their labels |
| Schalken_PhD-057 | R graphs mixing Dingbats circles and crosses; legend series |
| King_PhD-214 | graph turned 90° clockwise; no tick marks (grid lines); Times-Roman without widths; labels in one TJ |
| ssrn-4204819-016 | 1870 grey circles; turned anticlockwise; log-log; all text and lines outlined |
| 2304_10304v3-005 | matplotlib histogram markers via /M0; 10^n labels with superscripts; minor ticks |
| Estimatingcomputerdepreciationauctiondata-001 | every outline written twice (Distiller); clipped markers |
| broken-axes | Excel graphs with axis breaks and labels edited by white boxes |
| grid-line-axes | axes from grid lines; outlined labels including '%'; breaks with one label beyond |
| symbols-on-axes | '+' markers on the axes; colour-swatch legend |
| log-inset | log axis with unlabelled minor ticks; ×10^-9 multiplier; insets; MATLAB |
| nominal-axis | outlined category names (#1..#35) |
| short-years | '95-style years; nominal axis with log y axis |
| lattice-panels | 216 panels on one page; merged tick labels '510 20'; figure legend |
| month-axis | month names with years beneath; solid and dashed line series |
| histogram | 16 small histograms; short bars that look like squares |
| frame-corner-axes | body text beside a graph is no legend |
| plus-symbols-log-axes | ~7700 '+' markers as separate strokes; numbered legend; clipped markers reported; the panel numbers 42 and 26, past the axis title above them, are no x labels; no sliver graph from '+' strokes and legend numbers |
| 1209.1411v2-013 | outlined labels with exponent minus dashes; points beyond the axes; in-graph legend with unreadable names |
| 2510.19281v2-013 | SPSS scatter converted by Inkscape: empty subpath after every shape; all text outlined (Bézier 0s, letters that look like markers); legend key beside a line sample converted to a thin rectangle |
| log-clipped-markers | circles flattened into clipped fragments |
| mpl-errorbars | `--errbars`: matplotlib bars in one piece, asymmetric x and y errors, zero errors, two points at one x, log y panel with "3×10^1" labels; compared with the known values (tolerance 1e-6) |
| mpl-line-errorbars | `--errbars` on line vertices: capped bars on two lines without markers (one zero, both lines at every x), drop lines ending at the lower caps (not bars), a second panel whose uncapped bars, centred on every vertex, are reported (they were not, before s41586-025-09215-4-005); side-by-side panels whose nearly square white backgrounds are no markers; known values (tolerance 1e-6) |
| Rescaling_reliability_bounds_new_opprof-002 | `--errbars`: Excel bars as two slightly slanted halves with caps; dense stacks of points; log-log |
| number-sense-across-the-lifespan-004 | GraphPad Prism: two stacked graphs sharing the x axis (labels under the lower one only); circles of two Bézier arcs, filled then stroked; interdecile bars (`--errbars`) |
| mpl-shared-axes | matplotlib sharex (stacked) and sharey (side by side); a stacked panel with other, unlabelled ticks takes no scale and its markers are not reported |
| 2017_End-of-Moores-Law-004 | two y scales: SRAM left, CGP and M1 pitch right (by the axis titles); InDesign ticks as tiny outlined boxes; end labels at the frame corners; one-tick right scale; small-caps caption |
| mpl-twin-axes | matplotlib twinx: the scale of each series from the axis titles, from legend labels "(left axis)" / "(right axis)", and from tick label colours (no legend) |
| 2205.01842-004 | seaborn darkgrid: no ticks or axis lines, white grid lines on grey; thin diamonds; the caption is not the title |
| mpl-background-grid | darkgrid with thin diamonds; a plot area tiled with grey blocks whose white gaps are the only tick positions; known values (tolerance 1e-6) |
| 2308.04748-008 | six matplotlib panels on light blue, grid lines through three panels in a row; sub-captions as titles; a centred caption above two-column text; the 0 under the corner goes to the x axis, whose scale fits it |
| mpl-crossing-axes | spines through the origin (four quadrants); log axes crossing at 1 with grid lines at the y ends and a frame round the figure; known values (tolerance 1e-6) |
| 3276496-020 | three Excel scatter plots, log axes 0.1 ... 10 crossing at 1 in the middle of the plot, grid lines at the y ends, frames |
| mpl-label-ticks | x labels without ticks (1, 101, ... 1001), log y with grid lines at 1 and 10 only, body text above the chart box |
| 3276496-014 | Excel line chart: category x axis without ticks (1 ... 1001), log y axis from two grid lines; body text above the chart box |
| mpl-no-ticks | no tick marks: label centres as positions (0.00 ... 1.00; 4, 8, 12), a facet sharing its left neighbour's y axis, dots hidden in a line |
| cheyette2024limited-008 | five ggplot2 panels without ticks; facets sharing a y axis in grey frames; flattened markers with transparent error bars; whole markers with outline rings; model-curve dots |
| 2610.20068v1-009 | two ggplot2 panels sharing project-name categories, a grey block over the positive side, grid lines only; means over per-generator markers; small-capital two-word legend labels; keys drawn once per layer |
| 2305.15675v1-p7-13 | pages 7 and 13 of 2305.15675v1: Type 3 Arial whose glyph names spell glyph numbers; four histograms, a grouped bar chart with category labels |
| mpl-font-type42, mpl-font-no-unicode, mpl-font-no-subtype | the same matplotlib graph with TrueType text, then with the text's codes made glyph numbers and every map to Unicode removed (no ToUnicode, no cmap table), once with the Type 0 font's /Subtype removed too: all three must give the same CSV |
| 61676858-74 | R curves of 441 000 one-segment strokes beside long axes (once ran for hours); 9 999 tiny circles per graph |
| 3759548.3763370-007 | ggplot2 theme_minimal (major and minor grid lines only): two log-log scatter plots (one labelled 10kB ... 1MB) and a bar chart of speedups from 1x (labels 1x ... 2.5x, bars below 1x, 57 upright category labels); running header |
| 2001.10488v4-56 | 69 MB stream (counts only) |
| 2001.10488v4-121 | 3-D cubes and a degenerate box: no graph, fast |
| S1383762124002030 | 92 MB form on page 9 (counts only, within 1300 MB of address space); two-column journal pages 6–7 with captions (points and meta); four autocorrelation stem plots with stems up and down from the 0 line (every lag, checked against the maxima and minima in the text) |
| jordan-teh-026 | MATLAB stem plots: one point per atom, atoms of no height as strokes of no length or dots; stems on the axis line making groups of fake ticks |
| cumulative-evol-hollywood-film-crews-007 | outlined tick labels drawn up to four times over in the same place (repeated glyphs merged); three log panels (points and meta) |
| 2401.16279-023 | log axes with one label scaled by their minor ticks; 10^-n with drawn minus signs; clipped error bars (points and meta) |
| sarroRE15-008 | box plots (five points per box: degenerate boxes, no whiskers); re-encoded ZapfDingbats subset (points and meta) |
| 2308.04785-006 | annotated heatmaps (correlation matrices): numbers in coloured cells are labels, not a table; cell squares no box dashes; cells are heat-map tiles with colour-bar values (matplotlib image bar, indexed colours) (points and meta) |
| 3485513-020 | slanted category labels as positions (their ends); rounded bars above the plot box; grid split by bar edges; grid axes 86 pt apart not duplicates (points and meta) |
| Korotayev_Doomsday_preprint-005 | decimal commas (4,0 ... 0,0; 1,E-01) (points and meta) |
| Statistical_Test_Coverage_for_Linux | graphs without points take no number; outlined e-notation labels (points and meta) |
| logpaper5Rediscoveries-007 | dash markers (thin rectangles as a set); dotted lines of turned pieces are no markers; line legends per graph; `--errbars` (points and meta) |
| 3576042-018 | outlined text: fills of no area ignored, two-glyph words vote on reading direction, upright bars bridge words; framed legends go to the graph nearest the frame |
| Teaching-disciplined-softdev-008 | category labels staggered over two rows; unmasked anti-aliased image discs are circles; grid dots do not colour image markers; `--errbars` |
| Seongmin-PhD-044 | page drawn turned read turned; tick rows split into even runs; turned y labels ending at ticks; two-label log axes; legend key medians; page-wide swatch names; box dodge slots; outliers named by box; dot glyphs fill circles; titles over panel pairs |
| wp_21_1036-019 | square-plus markers (not boxes); key line samples and names inside the plot no scale; duplicates (counts and meta) |
| w21074-042 | a scale repeated on the right with no ticks of its own is one scale (no warning; points and meta) |
| unified-noise-bayes-019 | flattened markers rebuilt with confidences, no warning (points and meta) |
| State_IT_Project_Management_in_UK-056 | a 'graph' inside a ruled table of numbers is dropped (no points, no meta file) |
| ThomasBockPhD-073 | 153 329 stacked plus markers: legend search once per spot (30 s, was many minutes); "RMSE:" before a value is no series name (counts and meta) |
| Memory_systems_cacheDRAMdisk-051 | tick labels in two rows: category ticks of numbers (bandwidths) and slanted group names (`x_group`) under or above the bars; text set last letter first; stacked bars with thick-stroke and thin segments; outline-only white swatch; tickless category axis of numbers |
| cheyette2024limited-011 | four panels, all text outlined, no tick marks (labels as ticks: two labels at a plot's corner; minus signs no ticks; two-label fits do not block); markers drawn in layers (faces dropped); flattened translucent rings rebuilt from their white faces; a dotted diagonal in one path; two-key line legends with unreadable names |
| ArianeWuerbach-Phd-064 | side-by-side lattice panels with alternating x axes: axis lines cut at the panel border; the right panel borrows the left y scale (counts and meta) |
| Maj-Petr_PhD-077 | heat maps: a point per tile with its colour-bar value (now with `--heatmap`, in a column named after the bar, `count`; meta `value_name`); colour bars from inline images; bar ticks no minus signs; titles below the axis title of the graph above; two-label log axis (10, 1000) |
| 10.5445IR1000121285-038 | six matplotlib log panels with numeric legends (V_DS values as series names, the heading no key); legend numbers no right axis or x axis; a key under the figure caption dropped |
| 2305.15675v1-015 | speed (minus-sign search indexed); covers clipped; log bars clipped at the plot bottom stand there; powers-of-ten labels make a two-label log axis; short horizontal boxes; bar-legend patches as swatches (2401.16279-023's Figure 6 named) |
| BehavioralNetworkScience-121 | two level words on an axis with exactly two ticks make a category axis (was "no vector graphics found"); lone capped bars (mean +/- SE, an H on its side) reported as `errorbar` points with y_low/y_high |
| monotonicity-025 | dots under a smooth of their colour are data unless they are at least half the dots of their colour and size (194 Stata dots were dropped as curve vertices) |
| horowitz2014-004 (--heatmap) | new `--heatmap` option: markers valued by the colour bar beside their graph, the column named from the bar title, the caption or (whole-year labels) `year`; grey points off the bar and legend keys have none; colour bars are assigned only to the graph they are beside; tile value columns named after their bar (`count`) |
| 978-3-031-36060-2_2-006 | lines converted to outlines traced along their centre lines; `B` after a decimal number is billions; y axis on the right, nearly upright date labels |
| 2308.04785-006 (--heatmap) | tile values reported only with `--heatmap` (the option had no effect); the value column named from the caption's "Correlation matrices": `correlation` |
| Mohamed_Rakha_PhD-072 (--heatmap) | repeated copies of a text read once (88 s -> 3 s); colour bars painted by a tiling pattern (Cairo); hexagons valued by the log `count` bar |
| ArianeWuerbach-Phd-219 | speed (56 s -> 10 s: tick groups visit only nearby lines and labels); CID fonts in Mac standard glyph order; straight curves in polylines; turned R labels (las = 0); one plot found twice kept once; subscripts starting at the title's end |
| 1356058.1356080-007 | '+' of half strokes and 'x' of filled half-arms found; arrowheads dropped and arrow labels given to the points they point at; fill + slightly smaller outline one point; one-bar-per-category charts not named by other legends |
| 2355585.2355594-006 | stacked panels on one axis line split at their borders; violin plots (inner box) as box points; fractional exponents and square '+' glyphs; constant marks no medians; unread names numbered by ticks; grid dots no tiles; letters no markers |
| PsychologyToPhylogeny-AnalysisCultEvo-170 | captions numbered with an appendix letter ("Figure B.3") or three levels ("1.1.2", horowitz2014-004); whole-number `B` labels are billions unless the page names a byte unit (horowitz2014-004's "1B" transistors join its log scale); side-by-side graphs sharing a y axis (already read) |
| w21074-035 | a graph lying across ruled tables is dropped; regression cells (stars, bracketed standard errors) count as numbers (no points, no meta file) |
| VaskeBeaman2006-Lessonslearned-003 | two alternating rows of number labels merged into categories; frame-side two-label scales dropped; short bars matched by place; labels of a nearer axis left to it; left-aligned titles; a "Figure 1c." title over a graph is no caption of the one above |
| ESEUR-intro (pages 2, 6, 7, 9, 10, 11, 16) | R line charts clipped to the plot: lines with vertices outside the box kept whole (four of five GSR regions and all eight Wang topics had given nothing), pieces wholly out of view joined to their colour, R's device-edge cuts dropped; the axis title of the upper of two same-width panels is no title. All points checked against values recomputed from the scripts' data: within 0.13%. The same pages read with `--jobs 2`, and with `--jobs 0 -o`, give the same output as one process |
| roache_fundamentals_2009-193 | a graph whose category axis names one category at every tick (a heading word repeated across columns or tables: R R, actual actual) is a table (no points, no meta file) |
| Sovinsky-paper-017 | lines printed as one stroke per piece with extra vertices read back on their evenly spaced x grid; dashed lines stroked dash by dash chained; level pieces of a line kept; stroked-dash legend keys; legends below the plot farther off when no other graph is nearer; a form's /BBox clips its content (a hidden old caption) |
| PhysRevResearch.3.033169-009 | text read from outlines keeps its colour, so outlined tick labels in a series' colour choose its scale; circles rebuilt from curved pieces outside every plot box (round letters of coloured labels) dropped |
| Seongmin-PhD-036 | x category axes between facing y axes with no x line; one-name category axes rejected; twin scales whose axis lines differ in height; axis titles cut to the nearest column; bars beside markers; point labels: numbers side by side kept apart, points win over bars; plotmath colons joined; numbers in one run split |
| 2020.01.30.927558.full-023 | panels sharing one x axis line split; row y scale borrowed; bars hanging from 0 with error bars not box plots; crosses on bars; zero-line title axes dropped; titles dipping into the plot; labels beyond a bar's foot or off its column refused; error bars of bars |
| 2020.01.30.927558.full-026 | horizontal bars (and their error bars); flush-left y category labels; comma-joined names; square outlines of short horizontal bars; mid-line "(B)" no sub-caption |
| 2020.01.30.927558.full-030 | bars up to 90% of the category spacing wide; titles inside the top of the plot (not the axis title above, not crowded by bar tops, not labels) |
| 2020.01.30.927558.full-048 | heat map pictures (JPEG) read cell by cell, valued by colour or brightness on a colour bar at the row's right end; bars valued by colour; flush-left labels on ticked y axes; frame-hanging tick axes; category rows borrowed across a gap; colour-bar scales no axes; turned colour-bar titles; titles of separate words; short-bar outlines |
| economies-open-intelligence-005 | stacked area bands (one point per top vertex, `y_base`); legend keys to the chart whose paper they are on; areas named by keys of any shape; numbers inside legend labels |
| 3832783.3834484-004 | a drawing placed through several form windows read once per window; category labels set below the plot for an axis on the zero line; bar values matched by the number they state; two-part running headers 4 sizes apart |
| 460-201 | 6 min 40 s to under 2 min (outlined-text grouping near real glyphs only; indexed circle centres, arcs, stacked segments, short bars), later 72.5 s to 41 s (glyph buckets in word grouping, copies left out of bar stacking, bars found once per graph); outlined rectangles as bars (markers drawn twice over: both reported, under the rule that every point is output) |
| 2020.01.30.927558.full-012 | x axes borrowed down a column past a redrawn unlabelled axis line; open-axes lattice panels; band line samples; line legends shared across panels joined by axes; titles centred as whole lines; turned words crowd no title; fill, stroke and twice-outlined markers kept once |
| 2602.03839v2-029 | outlined-line slices cut by spanning edges only, slice middles chained through a grid: 25 min to 7 s |
| gopinath2014mutations-004 | bars sorted across for on-bar checks, stacked segments filed once: 12 min to 20 s; bars of heat-map cells dropped |
| 2411.16433v1-066 (--debug) | the axes package: the ways of finding axes run in order, the axes after each reported |
| ESEUR-102 | 81 942 pluses and 164 000 strokes in 22 s (was 100 s): boxes and asterisks found by index |
| emse-20-perf-bugs-033 | y categories marked by brackets (no axis line, no ticks), names of several lines, x axes above the plots |
| 3368089.3417046-009 | diverging stacked horizontal bars standing on nothing: each segment's x range "min,max" in x_coord, shares of 0 included |
| 2408.10327v1-008 | bar charts without axis lines: categories named by the legend entry of each bar's colour |
| 2308.00088v1-005 | a spectrum line with a few true curves among its segments; diagrams below it, their icons no markers |
| ssrn-305481-031 | three black dashed lines (short, long, long-and-short dashes) parted by drawing order, read at the years, named by their legend samples' dash patterns |
| discrate-023 | a model inclusion chart of Bayesian model averaging: 400 647 cells, each an x range; 263 s to about 30 s |
| Peruma_PhD-096 | stacked grids of one width split; outlined turned names numbered; lone N no marker; every k-th bar named, the bars between with an empty x |
| 2308.16729-015 | box plots whose category names cannot be read: ticks with small shapes under them made categories #1 to #4; slanted label images no colour bars; grid lines no whiskers; rounded tiny octagons as circles |
| J41-010 | survival step curves (axis-parallel pieces only) read as lines; a lone dot among many curves of other colours leaves the curves in |
| issta21-004 | numeric ranges under an axis are category names; the bar counts inside the plot beyond inward ticks are no tick labels |
| 2503.15021v1-004 | horizontal bars along a log x axis, their feet clipped at the left side of the plot; a second chart of horizontal bars on a linear axis |
| 2028-36058-001-007 | stacked horizontal bars with no axis lines, ticks or grid, all text outlined: bars no glyphs, close lines of outlined text cut apart, axes from the bars and labels alone; the column of mean valences beside the bars a series (`--value-name`) |
| agentic-compiler-auto-tuning-reinforcement-learning-008 | pgfplots oplus* circles (a cross stroked inside a filled circle) are circles; centred legend labels line up; dashed reference lines named by the legend are series |
| s41586-025-09215-4-005 | labelled dots no legend (keys stack only with rows between them); legend names as data labels; markers outside the plot no reason to skip its lines; lines running out at their ends; stray two-label axes yield labels; error bars no stems; uncapped centred error bars on line vertices; dashed lines named by the words along them; a row shares its figure caption |
| 16016-064 | speed: 103 404 percentile markers stacked on 6 spots, each outlined in its own colour, beside 8 433 open circles (a Stata scatter with lines through the percentiles): marker filters skip lines too thin to hide a dot, colours a face cannot be a tint of, and repeated stacked copies: 144 s to 13 s, output unchanged |
| 1-s2.0-S0166497225000653-main-010 | memory: two ggplot stacked area charts of 41 fields; bands about 0 thick (widths of 1e-14 pt) are no outlined lines (each was to be cut into 10^16 slices): tens of gigabytes to 104 MB |
| Eljabri-PhD-155 | memory: four R graphs of four curves each drawn point by point (78 052 vertices): rows of slots with empty optional columns left out, legend copies listed only for stacked spots, error-bar segments packed: 204 MB to 134 MB, output unchanged |
| 2602.04824v1-008 | two seaborn point plots, four categories under x axes with no tick marks, error bars without caps: two error bars hanging from a grid line are no ticks; subfigure captions are no category names; two names need real ticks (2411.16433v1-066 no longer makes, then drops, an axis of its panel letters "A." and "B.": axis counts 4 to 3 in its debug case) |
| no.ntnu_inspera_146721987_149459097-060 | speed: ten seaborn scatter plots of 11 712 dots each (97 MB of drawing instructions): data labels test only bars for a label inside one, against a set; the area, violin and box finders see only the paths near each plot: 60 s to 25 s, output unchanged |
| 2308.08991-009 | two box plots in one graph, each over a third of it wide (boxes up to half the plot); a scale on each side, each category read against the scale whose title shares its word |
| 2602.04824v1-010 | two seaborn 5 x 5 heat maps: colour-bar tick marks no minus signs (a column with one before 0); grid lines leave a colour bar's labels to it; category names over the grid's top end; full grids under fifty tiles are heat maps, tiles of any size; two-line names joined; "relationship" names no value (2407.03385v3's two attention matrices on pages 21 and 22 now tiles, not stacked bars) |
| 2518106-005 | outlined years turned a quarter, read the page's way up (not "9661") and read as category names between the ticks; shapes beyond the caption (the next figure's icons) are no points (cumulative-evol-hollywood-film-crews-007 and 2510.19281v2-013: labels once read upside down now in their fits, values shift by under 0.05% of the range) |
| ESEUR-213 | speed and legends: two R line charts with legends of coloured squares over their lines; keys compared within their column and row only (445 s to 3 s); line corners no neighbours of keys and no keys beside a label that has a marker; numeric version names placed in a column with named ones (ESEUR-intro: the red canals line no longer has corners keyed "telegraph wire" and "railways") |
| madsk-mysql-on-itanium-020 | stacked bars whose segments start halfway along their bottom (five straight pieces) read as rectangles; a category between the last tick and the frame; names with letters unread (outlined text): categories #1 ... #11, legend keys unnamed |
| ESEUR-161 | speed: an R plot of 52 473 small squares and two scatter plots of plus markers: square markers tested against short bars as a set of ids, outlines with a point off their box no rectangle at once, bare-bars rows bisected: 58 s to 23 s, output unchanged |
| RAPL_in_Action_Experiences-023 | speed: a gnuplot line chart of 164 044 corners: pieces of open chains over 500 pieces no tick candidates, the caption check only for shapes under a caption, rows read by slot: 8.5 s to 4.6 s, output unchanged (its lines were named PKG and DRAM later, by RAPL_in_Action_Experiences-013's rule) |
| RAPL_in_Action_Experiences-013 | two gnuplot panels, power left and temperature right: legend labels left of their line samples name the lines, each read against the axis whose title holds its name; panel a's right axis found once the left axis's mirrored ticks are set aside |
| heuristics-improve-precision-erroneous-010 | a pgfplots stacked bar chart, all text outlined: grid and cross-hatch patterns drawn tile by tile no ticks or markers (parts pattern_paths), the dotted key swatch no markers, the legend box standing on the axis no category labels, turned names kept whole with their dash glyphs (#1 ... #6), the lone C of a legend name a letter, a square bar segment no marker, 0.05 pt segments reported; changed madsk-mysql-on-itanium-020 (six thin segments more) and Memory_systems_cacheDRAMdisk-051 (two outline squares fewer) |
| out-of-memory-two-pages | ESEUR-161 then RAPL_in_Action_Experiences-013 joined (pdfunite) under --max-memory 300: page 1 runs out, is reported at once and skipped, page 2 read in full, in 2 s (MemoryError let through the interpreter's per-operator handler) |
| Phister_DataProcessingTechEcon_2ed_1979-265-272 | eight scanned pages (Paper Capture), no graph: the fonts, outlines, form tools and scratch content document of each page let go after it (8.6 MB a page kept before) |
| 640000.640010-007 | two HSPICE waveform plots: bare SI prefixes (1n ... 3n seconds) and milli (200m ... 800m, then 1 ... 1.6 volts); start markers piled at 0, 0 leave the lines read; dash-pattern strokes a series of their own; legend samples set as text; captions of two columns kept apart |
| workload-icse-2023-007 | three matplotlib panels: horizontal bars as thick level strokes; red and green ranges either side of 0 read as "min,max" ranges; black ticks across the rows reported as `tick` points |
| rationality-handbook-579 | a ternary plot of grey patches, no tick labels: no graph, rejected in 15 s (was 69 s) |
| rationality-handbook-244 | two grey tables side by side, no colour bar: framed cells as filled squares, cell frames drawn as filled bands no tiles or words, two heat maps and two graphs |
| TSE19-006 | six R box plots, 101 000 ZapfDingbats outliers: 6.5 s to 5.7 s (font details once per resource and name; fast tokenizer paths for a name or a plain string before an operator) |
| Memory_systems_cacheDRAMdisk-062 | three marker series, power left and gate length right: named by descriptions at their ends, each read against the axis whose title shares more words ("Phy." for "Physical"); compass-point octagons are circles; ticks crossing the right axis are no minus signs |
| Memory_systems_cacheDRAMdisk-602 | one y axis; three note lines beside the plot's right side, level with the legend inside, are no category axis: no second scale |
| Strategies_of_Deception_UnderLies-016 | four ggplot facet grids of bar charts: every cell a graph on its column's x axis and its row's y axis, each grid one graph with categories bar,column,row; bars exactly 90% of the spacing wide kept (137 of 137) |
| 418878main_FSWC_Final_Report-031 | Excel bar chart on a log scale over a gradient background image (no colour bar: its x axis kept); years between the ticks, each bar its year; series from 21.8 pt legend patches; the boxed mission list is no axis and labels the 13 bars |
| 3674805.3686691-005 | two bar charts, rounded bar tops, slanted category names, counts in white outlined in grey over the bars (halos, no markers); the tallest bar crossing the grid leaves the grid the y axis (to 60); the figure frame is no note box |
| 1-s2.0-S2001037021003627-main (page 4) | a timeline of 27 storage media as spans "start,end" (white bars framed in grey or black take the frame colour) and a log scatter of their capacities; all names outlined, numbered alike from the top and from the left; both legends' keys found (a column of names split by line, the lower rows under long slanted names); rings over white faces are open circles |
| 1408.3821v2-005 | coloured drawings, no graph: stacks of layers over node labels fit no scale of three labels |
| pgag090_supplementary_data-003 | two heat-map pictures framed by arrows filled as one shape: the arrowheads are no points |
| 0307278v2-004 | two log-log scatter panels with mirrored ticks (linear and log y): tied labels on one log axis line go to the tick row fitting more of them (the major ticks); a table row above a panel is no top axis on its mirrored log ticks |
| SensitizationDegenChanges-010 | Excel scatter of 21 bins in three series: triangles with a doubled corner and a 0.1 pt spur at the apex (vertices merged at 5% when 1% gives no shape); points just outside the plot box, clipped by the page, are reported |
| 2604.19400v1-015 | two line charts whose x labels pair a share and a total amount, "50% (71)": read on the share scale (points between labelled ticks too), x written percentage,total_amount with the totals interpolated between labels |
| 2003.04755v1-024 | R box plot with the legend close beside the plot: names after key swatches are no category axis on the plot's right side |
| 2401.16228v1-004 | two strip-less ggplot facets of stacked bars on one y scale: bars 98% of the spacing wide; the left panel's in-bar words no axis of the right panel; one graph, panels numbered; the caption no title |
| 2204.06531-006 | R line chart and four histograms: a legend's background box is no neighbour that unmakes a key |
| 2406.11717v3-011 | two matplotlib line charts with legends inside: two-segment line samples; table cells beyond the title no top axis; a dashed line under the legend not named by it; a line behind the legend gives no keys |
| 2403.16218v4-016 | two matplotlib grouped bar charts with legends inside and titles above (read correctly as they were) |
| 2605.17119v1-005 | log bar chart of size bins: numbers turned a quarter turn, fitting no scale, are categories |
| s10664-022-10192-9-024 | facet row with column strips only: one graph, x category,panel; in-bar percentages are labels, not cell scales; a two-category panel read |
| 2604.20779v1-029 | box plots without x labels named by box colour from a shared legend; equal y axis lines are no grid of a top axis |
| 2607.25333v1-009 | histogram with a cumulative line over it, the line on the right scale drawn in its colour, the bars on the black left one |
| 2609.01527v1-004 | stacked horizontal bars under two x scales: every point written bottom,top; two legends on one baseline |
| 2411.16433v1-050 | titled bar panels on one y scale as one graph (x category,series,title); upright and hatched legend patches, two-line names; legend box tops are no x axes |
| 2407.03385v3 (--debug) | pages painting no path skipped before drawing (14 of 28), points unchanged |
| 2411.16433v1-066 (PDFPOINTS_WHY) | the record of why each graph exists: a scale no longer shared, the record's difference names row_scale_graphs |
| 2411.16433v1-066 (PDFPOINTS_SET) | thresholds as data: docs/THRESHOLDS.md current; a threshold changed for one run, unknown and ambiguous names refused |
| 640000.640010-007 (PDFPOINTS_HABITS) | habits of single programs: each plugged in after its anchor and tagged; -spice leaves the milli labels unread |
| 2411.16433v1-066 (--debug, graphs) | the graphs package: the steps of building graphs run in order, those that change the pairs or graphs reported |
| gopinath2014mutations-004 (--debug) | the catalogue of graph parts: four tile blocks, no markers, bars, dash markers, ticks or lines from tiles (20 s to 15 s) |
| 2407.03385v3 | colour-strip candidates sampled before being read whole; image predictors undone by qpdf: 3.5 min to 6 s; Type 3 fonts renumbered from code 0 read by glyph number; Type 3 em from the font box |
| no.ntnu_inspera_146721987_149459097-031 | category names standing inside the box: a table |
| ESEUR-slowpages | (the test file is page 3 of the original four) 7.7 min to 1.5 min: stroked pieces join series by indexed end points; lone capped bars, caps, legend neighbours and line-sample rows looked up by sorted index |
| prob-book-171 | strip discs split at their no-width end slivers (crowded dots drawn one after another), oval up to 0.7; soft hyphen as a minus sign |
| no.ntnu_inspera_146721987_149459097-037 | markers filled, then stroked apart, joined into one path (normalisation stage); a renumbered Type 3 glyph that is a lone bar about the middle is a minus |
| no.ntnu_inspera_146721987_149459097-040 | Type 3 em from the font box for glyphs with Adobe Glyph List names too (a matrix of 0.004883: labels were 0.6 pt) |
| Keynote_LuigiLavazza_EmpiricalSoftEng-003 | inline images read by the streaming tokenizer (ends from length, Flate end or EI): 6 s to 2 s |
| BehavioralNetworkScience-319 | grids of coloured squares, no graph: legend-key box test through a grid of the boxes, decided early: 8 min to 11 s |
| BehavioralNetworkScience-305 | network diagram of outlines, no graph: specks under 1 pt not rasterised; glyph raster by spans: 113 s to 36 s |
| Energy-Efficient_GPU_AllocFreqMan-008 | heat map tiles past the labelled range joined on; colour bar "1e7"; markers bigger than a tile kept over a heat map; legend keys over tiles; labels-only y axis at a lined x axis's corner; slanted labels put on box columns; boxes of strokes only; bars on the axis line above the plot foot; outlined and side-by-side legend patches; one reading per colour (96 s to under 1 s) |
| ArianeWuerbach-Phd-083 | Adobe Pi Std glyphs as ZapfDingbats markers; one plot in titled sections: the section titles joined |
| 2411.16433v1-066 | 20 graphs: a row of small bar charts sharing one y scale (zero-line x axes, sides under 30 pt); scatter plots on backgrounds clipped to each (no tiled grid), y labels to the nearer plot side; subscripted category names; band edge no category axis; markers as big as the one under them are points, not highlights; stacked legend scripts |
| mpl-scale-symlog, -logit, -logit-labels, -probit, -sqrt, -reciprocal | generated (`tests/make_chart_kinds_pdfs.py`): scales other than linear and log, fitted only when neither fits every label; logit labels "1 − 10^−2" and a stacked fraction ½; known values |
| mpl-bands, mpl-band-scatter | generated: confidence bands (lone `fill_between` polygons) give `band-upper` and `band-lower` points named after their line; a fitted line inside a band among markers of its colour is reported; known values |
| mpl-hexbin | generated: hexbin hexagons are heat-map tiles valued by the colour bar; known centres |
| mpl-combo-broken-log, -inset-log, -outlined-slanted, -grid-slanted | generated (`tests/make_combination_pdfs.py`): features combined - a broken y axis over a log x axis with turned labels (found matplotlib's 10 pt break marks too long), an inset with a log scale, outlined labels turned 60 degrees, a shared grid with turned labels; known values |
| mpl-combo-facet-broken, -slanted-log, -twin-log, -facet-log, -bars-slanted-log, -grid-inset | generated (`tests/make_combination_pdfs.py`): facet panels each with a broken y axis (two graphs); log-log with turned plain labels; twin scales linear/log assigned by axis colour; a 2 x 2 facet_wrap on a log scale (one graph: found the upper strip row running into the lower one's panels, fixed); bars on a log scale with turned names; an inset in each panel of a grid |
| mpl-polar, mpl-radar, mpl-radar-polygon | generated: polar plot (angles snapped to the spokes), radar charts with circle and polygon grids, radial labels paired with rings by one shift, legend names, closing corners and fill-outline pairs taken once; known values |
| mpl-ternary | generated: ternary plot, labels placed at their slanted ticks, components by barycentric weights, `z_coord`; known values |
| mpl-rasterised | generated: a picture covering a plot (matplotlib's rasterized=True) is warned of as data points drawn as an image |
| dm-book-433 | log axis labelled 10^0, 10^154, 10^338 (the last beyond a float, left out); values near 10^308 whose resolution step overflows get the least digits (was: the page failed with OverflowError); values written in exponent form like the labels |
| 2605.01575v1-024 | two y scales, no series' scale known: y written left,right (value,percentage); unread label text (None) no longer fails a page; a plot title's "809." and an outlined letter read as 5 are no top x axis (two labels of different sizes); data line spikes into a legend are no category axis |
| ssrn-1029383-026 | Excel stacked areas: the lowest band's baseline a straight edge (drawn as a curve) from its last corner back to its first, its height taken at every x position; a band sharing an edge with it is a stack, not a confidence band |
| mpl-varwidth, mpl-marimekko | generated: bars over a quarter of the plot kept when they abut others; bars of different widths that abut write x min,max and y_base; legend patches up to 8 pt tall; known values |
| mpl-varwidth-horizontal, mpl-dumbbell-upright | generated: unequal bins up a numeric y axis (bars from the left side, three or more edge to edge) write y top with y_base; a dumbbell chart with categories along x; known values |
| mpl-parallel, mpl-slope, mpl-dumbbell | generated: parallel coordinates (axes no graph pairs, each named); slope chart markers joined by lines are no legend keys and take the names beside them; two numeric legend keys standing for series; known values |
| mpl-slope-lines, mpl-ridgeline-polygons | generated: two-corner lines between categories (a slope chart without markers), named by the words at their ends, no legend keys; ridges as polygons (their tops); known values |
| mpl-ridgeline | generated: ridges over category baselines, y category,height; known values |
| boxer-1, -3, -15, -16, -22, -25, -28, -29, -31, -32, -45 | small bar charts with their drawing values: x axes at the bars' feet (no line, two names, unread outlines one per bar); numbers under pairs of bars name the pairs; ranges written min,max (bins between labels filled in, in the labels' own unit); the axis title under a row of names; legend beside the chart; a hidden old legend; a bar's frame layer; labels in forms of their own; "2 d", "8 w" in one run |
| overflow-exponent | "10^602" in body text |
| encrypted*, enc-* | RC4-40/128, AES-128/256, user password |
| 1953-02_#03-096 | a scanned page with OCR text and traced strokes: no graph |
| 2000_005_001_13754-051 | a filled-in ruled form: no graph (two cell headings are no category axis; a box of a ruled form full of text is no plot) |
| ESEUR-013 | line legend under typeguard: `legend_for_lines` takes the series with their `points` (LineSeries), as typeguard checks a TypedDict's keys exactly |
| Energy-Efficient_GPU_AllocFreqMan-002 | stacked box plots: a frame side shorter than its grid lines is the y axis line; slanted labels put on whisker columns of the lower plot only; whiskers inside a plot leave the labels beyond its foot alone |
| 1209.1411v2-012 | a 0 among powers of ten on a linear-read axis whose minor ticks fit m x 10^j: the axis is log and the 0 is the decade below; lines inside an inset kept to the inset; a polyline along the plot frame through three corners is the frame; translucent full-height bands (transparency group alpha) are not bars; tick labels as a column of single outlined digits |
| 2021-GPCE_Gabriela-010 | discs drawn as stacked hairline strokes (pixel rows) rebuilt as filled circles, half discs joined; an even-run split of an axis refused when a run's fit has fewer ticks than labels; running header 3 ems above a plot is no title |
| 2355585.2355594-027 | two violins are enough when each stands on a category tick (the third is flat against the plot top); outlined labels drawn as one word split into rows |
| 2510.06844v1-028 | two facet grids stacked, a y axis per panel, x labels under each grid's bottom row: each panel on the nearest x axis below in its column and its own y axis; top right panels framed inside axes running along both strips; strips cut off the panels (not bars); gridlines 47 pt long no ticks of unread names |
| 2609.07542v1-011 | bars rising past the top grid line kept up to the axes box they are clipped to; value labels set over such bars read |
| 2609.19924v1-0017 | open panels with spines set 2 pt apart (allowance grows by the set-apart); stems of one height on the zero line are data; dotted grid lines and a set-apart y axis line are no stems; a unit written on the top label only ("0, 50, 256 MB") read for the bare labels too |
| 460-066 | R lattice with alternating axis sides: stacked one-row strip grids joined into one facet grid, panel names written after x (numeric axes; once in the series column); tick labels never cut across a word space |
| 3626717-019 | matplotlib broken y axes (two subplots, slanted break marks) joined into one graph on a piecewise scale; unlabelled ticks numbered from 1; plot-wide clip boxes are no hatch |
| Bach-PhD-132 | pgfplots: overlapping areas on one baseline; "|" stroke markers; legend with centred labels and samples through the markers; twin y scales by a series named in a title; a hidden tick label read top-down; callout labels and paragraph lines no titles; margin captions; x range from the axis description |
| BanditAlgorithms_book-102 | smooth Bezier curves through their points read as lines; dash-patterned and curve-written legend samples; label continued past an italic word; a margin icon is no point |
| BassModelWithExplanatoryParameters-003 | category names offset from one symbol (Ts-5 ... Ts+25) read as a scale; dotted curves of slanted dots traced through their middles; dot-row legend samples; the y axis line is no stem |
| BayesianModelsCog_ReverseEngMind-445 | number codes as categories in any order; open outlines drawn back to their start (no ticks, bar outlines); outlined bars beside filled ones named white; a legend shared over the page |
| BehavioralNetworkScience-303 | axis title under two category names no third category; Separation colour with a PostScript tint transform |
| cbook1_2-1507 | markers set as text (Symbol-font x); crossing line pieces no marker; a line's corner key names that line only |
| cbook1_2-083 | text markers kept where set (snapped only within 0.15 of a font size) |
| Google-consumer-workloads-data-movement-004 | bar outlines as filled bands, several per path (no bars); axis lines and ticks as thin rectangles (no bars, no lines); run-together category names parted; hatched segments coloured by their pattern picture; pictured charts warned of; dashed grid rows and a far dotted rule no data |
| CPP-11-06-004 | event timeline: dated ticks not in proportion, one point per event at its decimal-year date |
| download-documents-144 | a table heading set word by word is no category axis (no graph) |
| EarlyComputerIndustry-065 | floating stacks of bars, segments written min,max, names inside as labels |
| Employee_Retention_and_Turnover-239 | oblong box markers on line vertices; slanted callout arrows from frames, their heads no points; series named by callouts |
| fmcad-2016-proceedings-140 | letters X on grid points as cross markers, big for tiny plots; marker letters no labels |
| gordon_cpu-014 | bar series named by callout arrows; a shaft in the axes path; no group names from titles; year ranges in years, as printed |
| langdon_2022_TELO-019 | gnuplot step traces (level pieces no stroke markers); log minor ticks and foot ticks no stems |
| 1217935.1217942-011 | histogram bars between numeric category labels estimated; numbers take no second line; log axis line past the x axis |
| logpaper4DynamicCodecoveraage-007 | plus markers as four uneven arms (within 15%) |
| Memory_systems_cacheDRAMdisk-342 | diagrams only: category axes far from their box no graph |
| Gold_1-s2.0-S016764232400131X-main-031 | outlined x labels turned 60 degrees, overlapping, paired at their common offset; y axis broken twice (three stretches); outlined note letters no markers |
| phd-thesis-048 | facet column named by side strips; bars of 0 and as thick as a panel; x the printed bar-end values, "5032,(166)"; bar values in frames no scales; short bars no swatches; legend brackets dropped |
| argumentative_theory-predictions_evidence-007 | bars painted as axial shadings in clip rectangles (sh), coloured as the stretch shown; a CFF "ti" ligature with no ToUnicode entry read from its outline; a second line under a name that reads as a quantity ("10 year" / "olds") |
| 16016-065 | Stata panels on light backgrounds side by side are no side strips (a strip under 0.6 of its panel's width); error bars |
| small-steps-OBHDP-ECformat-034 | data labels set as one word ("5%2%") split between their points |
| multiparty-tangrams-005 | a ggplot lattice of ten panels, jittered circles and means with error bars |
| Liyanage_PhD-051 | a two-way facet grid's right-hand row strips make no one-column side-strip grid: 36 graphs |
| 2310.07991-003 | axis lines 0.017 pt apart across a rounding edge kept apart; subscripts of two pieces (g oblique, 1 upright); printed counts used as bar values; sub-captions as titles |
| 2355585.2355594-022 | violins lying down; whisker ends past a violin's tip; a red line's sliver no box; outlined row names with digits numbered |
| 2604.07769v1-006 | a ruled table's column rules are no ticks; one panel's legend names the figure's like panels; cell values no tick numbers; y names along the axis centred; printed cell values used |
| 2610.03095v1-019 | heat-map cells edged in white; heat maps as plot boxes for panels without axes; the page's one colour bar shared; rows of cell values split; cell outlines no series |
| BEHROOZI_PhD-107 | two category names under the foot of a y axis make an axis |
| experimental_psychology-book-450 | shading patterns (radial, Separation over CMYK) give a colour; two names at the foot of a y axis read from its labels |
| ISCME2019Zeinab-008 | boxes clipped far below a log scale read as 0, medians left out; framed legend patches over box plots |
| Thesis_SJ_Final2020-147 | a Word bar chart with error bars, read whole |
| RankPseudo-RankIndependentObs-282 | categories named in two rows, one inside the plot (axes/categories.grouped_category_ticks_axis), written "P,M"; a label read from pieces stands where they all do (axes/checks._labels_inside); box medians drawn as small squares and whiskers as one stroke under the box (charts/boxes); triangles at the ends of the axis lines are arrowheads (marks/filters/drawn._line_end_head) |
| BayesianModelsCog_ReverseEngMind-505 | a facet strip's name written after the value of the axis on its side, "x,strip" (output/rows; FacetInfo x_names, y_names), no longer in the series column |
| ICSE24_Extrapolation-009 | side-strip grids reaching left over more columns of panels, each column named by its turned y title (facets._columns_left, _column_title); panels of their own named by their grid's strips, outlined or not (facets.strip_named_panels, `strip_names`); a facet grid's cells share one figure and caption (titles._share_grid_captions); box plot points named by their colour, a little box plot in a key labelled by its median (naming/legend/namer); dodged boxes touching (a hairline between their outlines) written at their shared side, after the slots are named (output/rows._touching_boxes; also Seongmin-PhD-044, 2003.04755v1-024): the user's rule |
| mpl-combo-unread-y | a scatter plot with an unread axis: NA; three points give no graph |
| bad-stream, damaged, not-a-pdf, no-graph, many-shapes, zero-width-glyph, doubtful-axes | clean failures and "no graph" |
