# pdfgraph2csv — the regression corpus

Every real PDF of the regression suite (`tests/data`) and what it tests
(section 19.3 of the specification: [spec/testing.md](spec/testing.md)).

| File | What it exercises |
|---|---|
| schumpeter-001 | ggplot2 plot in a LaTeX Form XObject; Bézier circles; legend; supplied reference CSV (tolerance 0.001) |
| rofpc-19 | four log-log graphs in one stream; ZapfDingbats circles; titles; figure caption below stacked graphs |
| mpl-two-panels-log, mpl-multipage-markers | matplotlib; panels; marker XObjects; duplicates; vector minus signs; `--pages`, `--internal` |
| mpl-two-label-scales | scales._fit_axis (two labels: linear), axes.logs.asked_logs (`--log`) |
| effort-fig2-excel-diamonds | Excel via Distiller; ~3000 diamonds of four lines; inward ticks; several labels in one TJ; sub-caption titles |
| swed-bank | 9 pages; Excel scatter plots in separate forms; fill+outline diamonds; bar charts with category axes; captions set apart from their labels |
| Schalken_PhD-057 | R graphs mixing Dingbats circles and crosses; legend series |
| King_PhD-214 | graph turned 90° clockwise; no tick marks (grid lines); Times-Roman without widths; labels in one TJ |
| ssrn-4204819-016 | 1870 grey circles; turned anticlockwise; log-log; all text and lines outlined |
| 2304_10304v3-005 | matplotlib histogram markers via /M0; 10^n labels with superscripts; minor ticks; charts.expected_lines (lines only the legend names) |
| Estimatingcomputerdepreciationauctiondata-001 | every outline written twice (Distiller); clipped markers |
| broken-axes | Excel graphs with axis breaks and labels edited by white boxes |
| grid-line-axes | axes from grid lines; outlined labels including '%'; breaks with one label beyond; charts.expected_lines (lines only the legend names) |
| symbols-on-axes | '+' markers on the axes; colour-swatch legend |
| log-inset | log axis with unlabelled minor ticks; ×10^-9 multiplier; insets; MATLAB; charts.expected_lines (lines only the legend names) |
| nominal-axis | outlined category names read letter by letter, each in the way of its neighbours' lines (outlined_text.letters) |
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
| mpl-label-ticks | x labels without ticks (1, 101, ... 1001), log y with grid lines at 1 and 10 only, body text above the chart box, read with `--log y` |
| 3276496-014 | Excel line chart: category x axis without ticks (1 ... 1001), log y axis from two grid lines; body text above the chart box, read with `--log y` |
| mpl-no-ticks | no tick marks: label centres as positions (0.00 ... 1.00; 4, 8, 12), a facet sharing its left neighbour's y axis, dots hidden in a line |
| cheyette2024limited-008 | five ggplot2 panels without ticks; facets sharing a y axis in grey frames; flattened markers with transparent error bars; whole markers with outline rings; model-curve dots |
| 2610.20068v1-009 | two ggplot2 panels sharing project-name categories, a grey block over the positive side, grid lines only; means over per-generator markers; small-capital two-word legend labels; keys drawn once per layer |
| 2305.15675v1-p7-13 | pages 7 and 13 of 2305.15675v1: Type 3 Arial whose glyph names spell glyph numbers; four histograms, a grouped bar chart with category labels |
| mpl-font-type42, mpl-font-no-unicode, mpl-font-no-subtype | the same matplotlib graph with TrueType text, then with the text's codes made glyph numbers and every map to Unicode removed (no ToUnicode, no cmap table), once with the Type 0 font's /Subtype removed too: all three must give the same CSV |
| 61676858-74 | R curves of 441 000 one-segment strokes beside long axes (once ran for hours); 9 999 tiny circles per graph |
| 144071_NEDELEC_2024_archivage-187 | a scale whose labels stand in a column of other numbers is a table's column (graphs.nongraphs._labels_in_number_column) |
| 2105.11679-003 | marks beside words, on no line, are a note's outlined letters: the lines are the data (charts.marker_charts.marker_chart, _beside_words); a paragraph's lines name no legend keys (text.axis_ends.in_text_column) |
| 4945566-018 | a pale plus at a crossing of ticks is two grid lines crossing (marks.filters.placed.drop_grid_crossings) |
| Bach-PhD-162 | caption lines name no y categories; a two-line name; a lone y category at its tick; panels each one category of their own are one graph (graphs.lattice._TABLE); a figure not found for a panel is no other figure |
| ab-testing-p-hacking-029 | titles flush with the plot's left side (text.titles); a curve over bars on one scale (charts.assemble._line_over_bars); a labelled point on a line kept, the lines read |
| 2309.04414v1-003 | panels lettered A. to D. as one lattice (graphs.panel_names.same_place); plot boxes past corner ticks (graphs.pairing); a dashed fit of few corners over bars (charts.assemble._line_over_bars); naming.legend.blocks (a patch and a line) |
| 2609.37725v1-026 | rows headed by a centred heading as a lattice (graphs.panel_names.same_place); round markers up to 0.15 of the plot (charts.eligible.marker_sized) |
| 460-171 | strips stacked over a panel joined into one name (graphs.facets._stack_strips); framed panels between a column's x axis and a row's y axis (graphs.sharing) |
| Derex_Mesoudi_TICS_2020-003 | a column of labels turned against the page read their own way (normalise.outlined_text._turned_columns); a short right scale nested in the left as a twin (graphs.twins._nested); a series past one scale read on the other (graphs.twin_axes); bar outlines no dashed line (charts.lines.dashed._bar_sides); an outlined curve sliced where a slice crosses it twice (charts.lines.outlined._runs) |
| 2311.12139-014 | y names set flush left kept through the nearest-row filter (axes.categories); bars from 0 at the plot's right side (charts.bars.find_bars); a two-label scale beside a scaled axis on its level (axes.labelled._beside_scaled); squares on bars are bar pieces (charts.marker_charts.marks_outside, _bar_chart) |
| WRL-98-9-012 | a row of bars drawn as one outline split into rectangles (normalise.skyline); its sides no ticks (axes.segments._skyline); numbers as the inner row of grouped categories (axes.categories.grouped_category_ticks_axis); outlined legend key columns no axis (axes.ticks._key_edges); keys painted one over another dropped and naming bars by colour (charts.line_naming.overpainted_keys); a bar painted over shows the later colour (charts.bars) |
| song2025rigorous-004 | fractional superscript exponents joined, 10^-0.5 (normalise.words); symbols beyond another plot's line not reported (charts.eligible._line_between); a lone legend key on a long line is a point (naming.legend.keys._on_long_line) |
| method-extractions-in-Java-009 | grid lines one per panel no axis (axes.ticks._one_per_panel); a scale of one label and a note over a level line (axes.noted.detect_noted_axes); two-label scales made log by their description (axes.noted.described_logs) |
| Liyanage_PhD-096 | log labels 10 to fractional powers (normalise.words): a five-panel lattice named by strips |
| BranchingProcesses-255 | decimal points drawn as short strokes among outlined digits (normalise.stroked_dots); words of question marks name no lines (charts.line_legend) |
| AD1200437-035 | no graph: a flowchart in a form whose /PTEX.InfoDict names neither Creator nor Producer, read as no program (producers.recorded._info_text; also checked under typeguard) |
| roache_fundamentals_2009-266 | 1.5 pt exponent signs set apart from their digits joined (normalise.words); a family of black curves named by words beside them, each curve's halves joined (charts.line_naming.name_tagged_curves) |
| WRL-98-9-098 | a "NAME=number" row between the x axis and the names (axes.category_labels.numbers_between); names centred on bars in uneven groups (_on_bars); legend keys painted from the axis beside the plot (charts.assemble._key_columns_beside); two keys of one colour told apart by stacking order (charts.line_naming.name_by_stack_order) |
| 2310.10887-017 | stacked segments with shares written in them: no panels made of them (graphs.sharing), no table (graphs.nongraphs._cell_numbers_boxed, outlined white cells) |
| 2305.04309v2-013 | a y scale as a bare column of numbers (axes.labelled.detect_label_column_axes); two lines' ends taken for one grid scale refused (axes.tick_labels.column_between); x labels between the axis and the frame's foot (axes.labelled._nearer_line_beyond) |
| 2305.04309v2-015 | category axes in pieces on one line (box plots' whiskers as ticks) give way to the row of names (axes.labelled.detect_tickless_axes) |
| BehavioralNetworkScience-059 | a row of labels placed by their rounded values, unevenly (axes.labelled._placed_by_value) |
| Dev_productivity_commercial_software-005 | axis lines drawn as filled boxes and ticks as five-segment filled boxes (axes.segments._stub_ticks); lines and dotted lines drawn with a square pen (normalise.pen); ticks crossing the axis line no bars (charts.bars) |
| diss_finalfinal-101 | a plot's own background no strip (graphs.facets.strip_named_panels); a fit of the bars' colour over them (charts.assemble._line_over_bars); bins of rare colours named by line samples |
| interaction-structure-constrains-emergence-conventions-004 | a row heading over a row of panel titles not the middle panel's title (text.titles._row_heading, _row_of_titles); a legend under each column (charts.legend_blocks._parted); rows named by their headings, one lattice of two measures (graphs.panel_names.row_names) |
| 2304.10304v3-007 | panel titles flush left with the y labels (text.titles._title_gap); the page's top line of titles no running header (_running_headers) |
| 2505.12925v1-009 | two slanted numbers a dash apart joined as a range (normalise.words._slanted_range); a drawn dash inside a label no legend key (axes.categories); slanted names placed by their middles where ticks stand (_ticks_on); one category piece gives way to a row of twice its names (axes.labelled) |
| 2607.04614v1-022 | medians on rows of densities no data (charts.assemble._density_medians); an annotated heat map's own grid lines no ruled table (graphs.nongraphs); a level colour bar's label under its ticks (charts.colourbar._label_under); printed cell values checked against the colours (stages.validate: no warning) |
| 2607.04614v1-022-misfit | the same page, one cell's colour changed: the warning of printed values off their colours (output.rows.printed_cell_misfits) |
| 2401.16228v1-005 | heat maps side by side on one row axis, one lattice numbered (graphs.lattice._TABLE); shares printed in cells as values; a number in brackets over a category name written in x_coord_2 (text.labels, output.row_values.category_pair) |
| 3650212.3652114-010 | panels as light frames with grid lines, no axis lines (axes.frame_panels); a legend reaching over its panel's foot kept with that panel (naming.legend.homes); printed values with K and M suffixes (output.rows); turned words and stacked values kept out of bar labels (naming.datalabels); legend words no inner title (stages.titles) |
| phd-thesis-053 | a facet grid of column and row strips with no graph found in it: each cell made from its column's and row's axes (graphs.facets); row strips of any size known by their places |
| cellBiologyByTheNumbersJuly2015-255 | labels past an axis line's ends cost more in resolve_shared_labels (text.labels); twelve histograms, text all outlines |
| s41467-018-04494-0-02-3 | speed: small filled boxes and turned labels filed by place for the legend-key test of category names (axes.category_labels.labels_beside); 19 dense scatter panels |
| GovernmentPurchasesPlant-LevelPro_preview-029 | parse.parse_date; graphs.twin_axes.assign_twin_axes; graphs.lattice._TABLE |
| Vul_management_Linux_distrib-024 | axes.tick_labels.mirrored_scale |
| King_PhD-248 | axes.labelled.detect_tickless_axes; charts.bar_rules.drop_bands; text.captions.SUBFIG_LABEL |
| King_PhD-261 | graphs.lattice._TABLE |
| Memory_systems_cacheDRAMdisk-895 | graphs.panel_names.same_place; axes.labelled.label_ticks_axis |
| LogicProbPragSyllogistic_Reasoning-018 | graphs.pairing.borrows_axis |
| griffiths11a-030 | charts.heat_tiles._marked_cells; read.interpreter._wide_strip |
| 770400a167-006 | graphs.twins.third_scales |
| opeq-012 | shapes._on_its_tip; graphs.lattice._TABLE |
| Estimating_ANS_Acuity-009 (taken out of the suite, 2026-12-29: its size) | graphs.lattice._TABLE |
| fmcad-2016-proceedings-083 | axes.segments._page_segments: a path of curves alone, its pieces a list; charts.lines.stroked._smooth_through_points: one way up; charts.lines.dashed._pattern_line; charts.samples: round dots |
| phd-thesis-101 | names at every tick of a y axis before two numbers printed inside the plot (tick_names._values_inside) |
| 460-016 | an axis line with its corner cut off is no data (lines.stroked.on_frame, _FRAME_CUT_PT); plots of a drawing cut into tiles each warned of (report.warn_pictures) |
| 2511.00915v2-004 | titles down a column like the title of its highest plot (titles._titled_as_top_row); a column of three titled plots, the whole figure, one lattice (graphs.lattice._TABLE) |
| 3624062.3624200-006 | titled panels centred under each other in one column (lattice._neighbours, _CENTRED_WIDE); a line with no upright piece is no step plot (lines.find_line_series) |
| SingleLetter17ICPC-004 | names flush with the plots' left sides before notes inside them (graphs.panel_names.same_place); a column of five on one row of names (graphs.lattice._TABLE) |
| ipdps25-1-010 | numbers one step apart under bars as names (numbers_as_names._steps_as_names); a row of patches over bar charts (swatches.heading_patches), one colour in the legends of two figures (namer._figure_series_uncached); the row of titles under a legend's frame no axis (nongraphs._strung_over_panels); rows of titled plots, each the whole figure, one lattice (graphs.lattice._TABLE) |
| 2612.14811v1-010 | feet level at the x axes, a tick at the corner aside (lattice._foot); one y description for a whole figure of titled panels (graphs.lattice._TABLE); a legend of grey keys names points of any colour, trends and bands (legend.grey_keys); panels grouped by headings in their colour (panel_headings.coloured_headings); a level trend along the middle of its band (lines.shared.level_trend) |
| electronics-11-03827-017 | year.month labels as dates (build._fitted_scale, date_scales.date_time_axis); plots one over another end at their outer grid lines (ticks._clip_line); prose beginning Figure 11 is no caption (captions.find_figure_caption); a legend's key goes to its own plot (homes.LegendHomes); a legend under a plot is no description (lattice.find_lattices) |
| embeddedsystems-study-181105_en-143 | the shading of one heading row is no row of bars (cell_tables._holds_bars) |
| 1707.08356v2-018 | graphs.panel_names: figure letters and descriptions; naming.legend.blocks.settle (a symbol three times: one key) |
| 2001.10488v4-312 | the arrow is no data |
| 220222_2-169 | naming.own_colours |
| 2600821.2600841 | read.font_shapes.name_text; normalise.fill_stroke.half_markers, charts.areas._stroked (speed) |
| 2507.19457v2-030 | graphs.panel_names.same_place; naming.legend.blocks (flat patches) |
| 2510.01272v1-022 | graphs.lattice._TABLE; graphs.twin_axes |
| 3475716.3475783-007 | graphs.panel_names: y descriptions in a line |
| Generalized_Linear_Models_in_R-book-245 | graphs.panel_names.same_place |
| J3-014 | graphs.panel_names: sub-captions |
| Liao_Large-scale_Empirical_Study-009 | graphs.panel_names: sub-captions |
| Liao_Large-scale_Empirical_Study-011 | graphs.panel_names: sub-captions |
| Logemann_MSc-077 | charts.heat_tiles |
| RankPseudo-RankIndependentObs-065 | graphs.panel_names.same_place |
| ab-testing-p-hacking-057 | charts.line_naming: name_contours |
| n9qCEP9fd2QoJRYZr-010 | graphs.panel_names: figure letters |
| ssrn-4650660-015 | graphs.panel_names: sub-captions |
| 1-s2.0-S0166497225000653-main-018 | charts.colour_key: a key with numbers; normalise.outlined_text: _dash_words; marks.filters.placed: drop_side_ticks; charts.lines.dashed: _filled_ticks |
| uneven-ticks | scales.fits_no_scale, between_ticks |
| 1217935.1217942-008 | axes.alternating |
| 1529145-001 | read.images._rgb_pixels |
| 1-s2.0-S1877050923012188-main-002 | read.fonts._blank_map; axes.ticks._nearly_fits; text.titles._titled_as_top_row |
| 2011.11942v1-014 | graphs.cell_tables: _OPEN_UPS_MIN |
| 2101.10789-010 | normalise.accents; stages.titles.share_row_labels; naming.legend.blocks; naming.legend.swatches: _SAMPLE_NEAR |
| 220222_2-166 | charts.marker_charts._lines_of_other_scale; read.fonts: _BAKOMA_SYMBOLS; axes.build: _SUBSCRIPT_FRAC |
| 2003.04755v1-021 | normalise.comma_ranges |
| Francis_Carver_Thesis-181 | a lattice whose rows share y while each panel repeats its x labels (graphs.lattice._TABLE) |
| ESEUR-382 | a mirrored y scale (axes.tick_labels.mirrored_scale); a category axis from names hung under floating bars (axes.bar_feet.detect_hung_name_axes); floating stacks among standing ones (charts.bars); every second stack named (text.grouplabels.unlabelled_categories); no names from the next chart's legend, sharing two of its six colours (naming.legend.namer._page_swatch) |
| ReliabilityCompSystems-Networks-447 | histogram bins drawn as top and right side (charts.bar_shapes.shouldered_bins); drop lines are no stems (charts.stems._drop_lines); sub-captions under panels (text.titles); a dashed curve, one Bézier, over bars (charts.reflines.dashed_curves_over_bars) |
| Complex_networks_Principles_methods_apps-363 | a hairline drawn as its filled outline is no band (charts.areas); bare ticks take a read axis's scale (graphs.unread._same_ticks_scale); square markers traced as rings (shapes._square_ring) |
| 61676858-134 | a run of tiny stroked circles drawn one after another, evenly a fraction of their size apart, is one line (normalise.brush) |
| 12-BA715-028 | a dense trace with slanted pieces is no step plot (charts.lines _STEP_SLANTED_FRAC) |
| 460-310 | a level chain of many pieces is one line, not ticks (axes.segments._level_chain); panel borders standing at unlabelled ticks cut a row of ticks (axes.ticks._borders_at_ticks) |
| 2020.01.30.927558.full-029 | an open circle converted to its outline, filled and stroked, is one marker (normalise.fill_stroke._one_ring); a row of patches over a figure names its markers (swatches.heading_patches); marginal histograms between panels, headings over groups of panels (graphs.lattice_pairs.marginal_text, _group_headings) |
| technology-and-development-exploration-data-035 | y numbers standing over the ends of grid lines (axes.over_lines); six titled panels or more on one x scale are a lattice whatever their y scales (graphs.lattice._TABLE); a line sample on a white key box (stages.naming._key_line_colours) |
| variability-ibm-2006-004 | a picture between number scales with no colour bar is no heat map (charts.heat_tiles.add_heat_tiles); a warning says where a plot with no points stands (stages.report._place) |
| jrsssc_66_5_893-020 | a mesh of filled facets sharing their edges is no outlined text (outlined_text.glyphs.mesh_facets); legend-key boxes found once a page (category_labels._keyed_labels); smoothed bands with a line inside (areas._line_inside); a panel letter under the plot its own (titles) |
| ESEUR-030 | a heat map's odd columns grown from an index of cell edges (parts._uneven_columns): 189 000 rectangles in 20 s, not 112 |
| 3759548.3763370-007 | ggplot2 theme_minimal (major and minor grid lines only): two log-log scatter plots (one labelled 10kB ... 1MB) and a bar chart of speedups from 1x (labels 1x ... 2.5x, bars below 1x, 57 upright category labels); running header |
| 2001.10488v4-56 | 69 MB stream (counts only) |
| 2001.10488v4-121 | 3-D cubes and a degenerate box: no graph, fast |
| S1383762124002030 (taken out of the suite, 2026-12-29: its size) | 92 MB form on page 9 (counts only, within 1300 MB of address space); two-column journal pages 6–7 with captions (points and meta); four autocorrelation stem plots with stems up and down from the 0 line (every lag, checked against the maxima and minima in the text) |
| jordan-teh-026 | MATLAB stem plots: one point per atom, atoms of no height as strokes of no length or dots; stems on the axis line making groups of fake ticks; nameless panels numbered (graphs.panel_names.same_place) |
| cumulative-evol-hollywood-film-crews-007 (taken out of the suite, 2026-12-29: its size) | outlined tick labels drawn up to four times over in the same place (repeated glyphs merged); three log panels (points and meta) |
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
| ArianeWuerbach-Phd-064 | side-by-side lattice panels with alternating x axes: axis lines cut at the panel border; the right panel borrows the left y scale; strips and shared scales: one graph (counts and meta) |
| Maj-Petr_PhD-077 | heat maps: a point per tile with its colour-bar value (now with `--heatmap`, in a column named after the bar, `count`; meta `value_name`); colour bars from inline images; bar ticks no minus signs; titles below the axis title of the graph above; two-label log axis (10, 1000) |
| 10.5445IR1000121285-038 | six matplotlib log panels with numeric legends (V_DS values as series names, the heading no key); legend numbers no right axis or x axis; a key under the figure caption dropped |
| 2305.15675v1-015 | speed (minus-sign search indexed); covers clipped; log bars clipped at the plot bottom stand there; powers-of-ten labels make a two-label log axis; short horizontal boxes; bar-legend patches as swatches (2401.16279-023's Figure 6 named) |
| BehavioralNetworkScience-121 | two level words on an axis with exactly two ticks make a category axis (was "no vector graphics found"); lone capped bars (mean +/- SE, an H on its side) reported as `errorbar` points with y_low/y_high |
| monotonicity-025 | dots under a smooth of their colour are data unless they are at least half the dots of their colour and size (194 Stata dots were dropped as curve vertices) |
| horowitz2014-004 (--heatmap) | new `--heatmap` option: markers valued by the colour bar beside their graph, the column named from the bar title, the caption or (whole-year labels) `year`; grey points off the bar and legend keys have none; colour bars are assigned only to the graph they are beside; tile value columns named after their bar (`count`) |
| 978-3-031-36060-2_2-006 | lines converted to outlines traced along their centre lines; `B` after a decimal number is billions; y axis on the right, nearly upright date labels |
| 2308.04785-006 (--heatmap) | tile values reported only with `--heatmap` (the option had no effect); the value column named from the caption's "Correlation matrices": `correlation` |
| Mohamed_Rakha_PhD-072 (--heatmap) | repeated copies of a text read once (88 s -> 3 s); colour bars painted by a tiling pattern (Cairo); hexagons valued by the log `count` bar |
| ArianeWuerbach-Phd-219 | speed (56 s -> 10 s: tick groups visit only nearby lines and labels); CID fonts in Mac standard glyph order; straight curves in polylines; turned R labels (las = 0); no panel framed with the scale of the plot beside it (graphs.sharing._between_axes; before, one plot found twice kept once); subscripts starting at the title's end |
| 1356058.1356080-007 | '+' of half strokes and 'x' of filled half-arms found; arrowheads dropped and arrow labels given to the points they point at; fill + slightly smaller outline one point; one-bar-per-category charts not named by other legends |
| 2355585.2355594-006 | stacked panels on one axis line split at their borders; violin plots (inner box) as box points; fractional exponents and square '+' glyphs; constant marks no medians; unread names numbered by ticks; grid dots no tiles; letters no markers |
| PsychologyToPhylogeny-AnalysisCultEvo-170 | captions numbered with an appendix letter ("Figure B.3") or three levels ("1.1.2", horowitz2014-004); whole-number `B` labels are billions unless the page names a byte unit (horowitz2014-004's "1B" transistors join its log scale); side-by-side graphs sharing a y axis (already read) |
| w21074-035 | a graph lying across ruled tables is dropped; regression cells (stars, bracketed standard errors) count as numbers (no points, no meta file) |
| VaskeBeaman2006-Lessonslearned-003 | two alternating rows of number labels merged into categories; frame-side two-label scales dropped; short bars matched by place; labels of a nearer axis left to it; left-aligned titles; a "Figure 1c." title over a graph is no caption of the one above |
| ESEUR-intro (pages 2, 6, 7, 9, 10, 11, 16) | R line charts clipped to the plot: lines with vertices outside the box kept whole (four of five GSR regions and all eight Wang topics had given nothing), pieces wholly out of view joined to their colour, R's device-edge cuts dropped; the axis title of the upper of two same-width panels is no title. All points checked against values recomputed from the scripts' data: within 0.13%. The same pages read with `--jobs 2`, and with `-j 0 -o` (`-j` short for `--jobs`), give the same output as one process |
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
| 2020.01.30.927558.full-012 | x axes borrowed down a column past a redrawn unlabelled axis line; open-axes lattice panels; band line samples; line legends shared across panels joined by axes; titles centred as whole lines; turned words crowd no title; fill, stroke and twice-outlined markers kept once; charts.expected_lines (lines only the legend names) |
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
| madsk-mysql-on-itanium-020 | stacked bars whose segments start halfway along their bottom (five straight pieces) read as rectangles; a category between the last tick and the frame; outlined names read: categories 1.b ... 5, all nine legend keys named |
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
| 418878main_FSWC_Final_Report-031 | Excel bar chart on a log scale over a gradient background image (no colour bar: its x axis kept); years between the ticks, each bar its year; series from 21.8 pt legend patches; the boxed mission list is no axis and labels the 13 bars; charts.expected_lines (lines only the legend names) |
| 3674805.3686691-005 | two bar charts, rounded bar tops, slanted category names, counts in white outlined in grey over the bars (halos, no markers); the tallest bar crossing the grid leaves the grid the y axis (to 60); the figure frame is no note box |
| 1-s2.0-S2001037021003627-main (page 4) | a timeline of 27 storage media as spans "start,end" (white bars framed in grey or black take the frame colour; colour and frame together name the kind of medium) and a log scatter of their capacities; all names outlined, read on the level and at 45 degrees; both legends' keys found (a column of names split by line, the lower rows under long slanted names); rings over white faces are open circles |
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
| s10664-022-10192-9-024 | facet row with column strips only: one graph, x the category, the strip name in x_top_coord; in-bar percentages are labels, not cell scales; a two-category panel read |
| 2604.20779v1-029 | box plots without x labels named by box colour from a shared legend; equal y axis lines are no grid of a top axis; naming.legend.blocks (boxes) |
| 2607.25333v1-009 | histogram with a cumulative line over it, the line on the right scale drawn in its colour, the bars on the black left one |
| 2609.01527v1-004 | stacked horizontal bars under two x scales: every point read on both, the top reading in a column named IPC; two legends on one baseline |
| 2411.16433v1-050 | titled bar panels on one y scale as one graph (x the category, the title in x_top_coord); upright and hatched legend patches, two-line names; legend box tops are no x axes |
| 2407.03385v3 (--debug) | pages painting no path skipped before drawing (14 of 28), points unchanged; naming.legend.blocks (bars) |
| 2411.16433v1-066 (PDFPOINTS_WHY) | the record of why each graph exists: a scale no longer shared, the record's difference names row_scale_graphs |
| 2411.16433v1-066 (PDFPOINTS_SET) | thresholds as data: docs/THRESHOLDS.md current; a threshold changed for one run, unknown and ambiguous names refused |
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
| BehavioralNetworkScience-305 (taken out of the suite, 2026-12-29: its size) | network diagram of outlines, no graph: specks under 1 pt not rasterised; glyph raster by spans: 113 s to 36 s |
| Energy-Efficient_GPU_AllocFreqMan-008 | heat map tiles past the labelled range joined on; colour bar "1e7"; markers bigger than a tile kept over a heat map; legend keys over tiles; labels-only y axis at a lined x axis's corner; slanted labels put on box columns; boxes of strokes only; bars on the axis line above the plot foot; outlined and side-by-side legend patches; one reading per colour (96 s to under 1 s) |
| ArianeWuerbach-Phd-083 | Adobe Pi Std glyphs as ZapfDingbats markers; one plot in titled sections: the section titles joined |
| 2411.16433v1-066 | 4 graphs, two of them lattices named by lines and headings over their rows (graphs.panel_headings): a row of small bar charts sharing one y scale (zero-line x axes, sides under 30 pt); scatter plots on backgrounds clipped to each (no tiled grid), y labels to the nearer plot side; subscripted category names; band edge no category axis; markers as big as the one under them are points, not highlights; stacked legend scripts |
| mpl-scale-symlog, -logit, -logit-labels, -probit, -sqrt, -reciprocal | generated (`tests/make_chart_kinds_pdfs.py`): scales other than linear and log, fitted only when neither fits every label; logit labels "1 − 10^−2" and a stacked fraction ½; known values |
| mpl-scale-asinh, -pseudolog, -asn, -atanh, -boxcox, -modulus, -yj, -log1p | generated (`tests/make_func_scale_pdfs.py`): the function scales of `pdfpoints/funcscales.py`, a parameter (asinh width, Box-Cox family lambda) fitted; pseudo_log read as asinh; known values |
| mpl-bands, mpl-band-scatter | generated: confidence bands (lone `fill_between` polygons) give `band-upper` and `band-lower` points named after their line; a fitted line inside a band among markers of its colour is reported; known values |
| mpl-hexbin | generated: hexbin hexagons are heat-map tiles valued by the colour bar; known centres |
| mpl-combo-broken-log, -inset-log, -outlined-slanted, -grid-slanted | generated (`tests/make_combination_pdfs.py`): features combined - a broken y axis over a log x axis with turned labels (found matplotlib's 10 pt break marks too long), an inset with a log scale, outlined labels turned 60 degrees, a shared grid with turned labels; known values |
| mpl-combo-facet-broken, -slanted-log, -twin-log, -facet-log, -bars-slanted-log, -grid-inset | generated (`tests/make_combination_pdfs.py`): facet panels each with a broken y axis (two graphs); log-log with turned plain labels; twin scales linear/log assigned by axis colour; a 2 x 2 facet_wrap on a log scale (one graph: found the upper strip row running into the lower one's panels, fixed); bars on a log scale with turned names; an inset in each panel of a grid |
| mpl-polar, mpl-radar, mpl-radar-polygon | generated: polar plot (angles snapped to the spokes), radar charts with circle and polygon grids, radial labels paired with rings by one shift, legend names, closing corners and fill-outline pairs taken once; known values |
| mpl-ternary | generated: ternary plot, labels placed at their slanted ticks, components by barycentric weights, `z_coord`; known values |
| mpl-rasterised | generated: a picture covering a plot (matplotlib's rasterized=True) is warned of as data points drawn as an image |
| dm-book-433 | log axis labelled 10^0, 10^154, 10^338 (the last beyond a float, left out); values near 10^308 whose resolution step overflows get the least digits (was: the page failed with OverflowError); values written in exponent form like the labels |
| 2605.01575v1-024 | two y scales, no series' scale known: the right reading in y_right_coord; unread label text (None) no longer fails a page; a plot title's "809." and an outlined letter read as 5 are no top x axis (two labels of different sizes); data line spikes into a legend are no category axis |
| ssrn-1029383-026 | Excel stacked areas: the lowest band's baseline a straight edge (drawn as a curve) from its last corner back to its first, its height taken at every x position; a band sharing an edge with it is a stack, not a confidence band |
| mpl-varwidth, mpl-marimekko | generated: bars over a quarter of the plot kept when they abut others; bars of different widths that abut write x min,max and y_base; legend patches up to 8 pt tall; known values |
| mpl-varwidth-horizontal, mpl-dumbbell-upright | generated: unequal bins up a numeric y axis (bars from the left side, three or more edge to edge) write y top with y_base; a dumbbell chart with categories along x; known values |
| mpl-parallel, mpl-slope, mpl-dumbbell | generated: parallel coordinates (axes no graph pairs, each named); slope chart markers joined by lines are no legend keys and take the names beside them; two numeric legend keys standing for series; known values |
| mpl-slope-lines, mpl-ridgeline-polygons | generated: two-corner lines between categories (a slope chart without markers), named by the words at their ends, no legend keys; ridges as polygons (their tops); known values |
| mpl-legend-of-next-panel | generated: a legend of squares in the panel beside open triangles of the same colours: no name by colour alone (naming.legend.homes.by_colour) |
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
| 2355585.2355594-027 | two violins are enough when each stands on a category tick (the third is flat against the plot top, its median read as the others'); median marks 9.7 times as long as the box is wide (violins._VIOLIN_MEDIAN_WIDE); outlined labels drawn as one word split into rows |
| 2510.06844v1-028 | two facet grids stacked, a y axis per panel, x labels under each grid's bottom row: each panel on the nearest x axis below in its column and its own y axis; top right panels framed inside axes running along both strips; strips cut off the panels (not bars); gridlines 47 pt long no ticks of unread names |
| 2609.07542v1-011 | bars rising past the top grid line kept up to the axes box they are clipped to; value labels set over such bars read |
| 2609.19924v1-0017 | open panels with spines set 2 pt apart (allowance grows by the set-apart); stems of one height on the zero line are data; dotted grid lines and a set-apart y axis line are no stems; a unit written on the top label only ("0, 50, 256 MB") read for the bare labels too |
| 460-066 | R lattice with alternating axis sides: stacked one-row strip grids joined into one facet grid, panel names in x_top_coord (numeric axes; once in the series column); tick labels never cut across a word space |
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
| phd-thesis-048 | facet column named by side strips; bars of 0 and as thick as a panel; x the printed bar-end values, the bracketed number in x_coord_2; bar values in frames no scales; short bars no swatches; legend brackets dropped |
| argumentative_theory-predictions_evidence-007 | bars painted as axial shadings in clip rectangles (sh), coloured as the stretch shown; a CFF "ti" ligature with no ToUnicode entry read from its outline; a second line under a name that reads as a quantity ("10 year" / "olds") |
| 16016-065 | Stata panels on light backgrounds side by side are no side strips (a strip under 0.6 of its panel's width); error bars |
| small-steps-OBHDP-ECformat-034 | data labels set as one word ("5%2%") split between their points; graphs.panel_names.same_place |
| multiparty-tangrams-005 | a ggplot lattice of ten panels on shared scales, one graph, the rows numbered under strips over each panel (lattice.find_lattices); jittered circles and means with error bars |
| Liyanage_PhD-051 | a two-way facet grid's right-hand row strips make no one-column side-strip grid; outlined strips and shared scales (y by row, x by column): each grid one graph, as FSE21-010 (lattice.find_lattices) |
| 2310.07991-003 | axis lines 0.017 pt apart across a rounding edge kept apart; subscripts of two pieces (g oblique, 1 upright); printed counts used as bar values; sub-captions as titles |
| 2355585.2355594-022 | violins lying down; whisker ends past a violin's tip; a red line's sliver no box; outlined row names with digits numbered |
| 2604.07769v1-006 | a ruled table's column rules are no ticks; one panel's legend names the figure's like panels; cell values no tick numbers; y names along the axis centred; printed cell values used |
| 2610.03095v1-019 | heat-map cells edged in white; heat maps as plot boxes for panels without axes; the page's one colour bar shared; rows of cell values split; cell outlines no series |
| 2512.09742v1-059 | a hatch pattern over a ground colour marks its path hatched (read.interpreter); a legend of one hatched and one plain swatch names bars by fill style in every panel of its figure (naming.legend.swatches, namer._by_fill); prose is mostly lower case (text.labels); the nearest row of names (axes.categories); a title nearer its plot than the labels above is its own (text.titles); category x axes of one set of names make a titled lattice (graphs.lattice) |
| 2309.13638-027 | panels of a column of like widths only (graphs.lattice._neighbours); turned strip lines read in their direction (graphs.facets._strip_name); a point beyond a strip on its graph is none (charts.eligible) |
| IT_Measurement_Compendium-112 | words beyond a nominal axis's nearest row measured in that row's size: a larger caption under the names is no name (axes.categories) |
| 2001.10488v4-210 | axis descriptions past the x axis end or over the y axis top, not running text (text.axis_ends), not titles, labels or corner names of titled panels; titled panels on one scale are a lattice (graphs.lattice._TABLE) |
| ESEUR-333 | a row of ticks over panels side by side splits at their border with an unlabelled run (axes.ticks._split_even_runs); names beyond a plot frame are not an axis's own (text.labels) |
| BayesianModelsCog_ReverseEngMind-114 | a frame of a graph's size beside it, with marks and no axis: a panel on its scales (graphs.sharing._frames_beside); titles over the top row only name the columns (graphs.panel_names.same_place) |
| dm-book-596 | a title line wider than its narrow panel, over no other graph (text.titles._line_span); a neighbour's title judged by its whole line (crowding) |
| lattice-panels | an axis beyond either side of a panel is read from elsewhere: R lattice's alternating axes (graphs.lattice_pairs.outer_scale); untitled panels on shared number scales numbered (graphs.lattice._TABLE) |
| 61676858-74 | titled panels of different y descriptions stay apart (graphs.lattice._TABLE) |
| BEHROOZI_PhD-107 | two category names under the foot of a y axis make an axis; naming.legend.blocks (boxes) |
| experimental_psychology-book-450 | shading patterns (radial, Separation over CMYK) give a colour; two names at the foot of a y axis read from its labels |
| ISCME2019Zeinab-008 | boxes clipped far below a log scale read as 0, medians left out; framed legend patches over box plots |
| Thesis_SJ_Final2020-147 | a Word bar chart with error bars, read whole |
| RankPseudo-RankIndependentObs-282 | categories named in two rows, one inside the plot (axes/categories.grouped_category_ticks_axis), the outer name in x_group; a label read from pieces stands where they all do (axes/checks._labels_inside); box medians drawn as small squares and whiskers as one stroke under the box (charts/boxes); triangles at the ends of the axis lines are arrowheads (marks/filters/arrowheads._line_end_head) |
| BayesianModelsCog_ReverseEngMind-505 | a facet strip's name a value of the axis on its side, in x_top_coord or y_right_coord (output/rows; FacetInfo x_names, y_names), no longer in the series column |
| ICSE24_Extrapolation-009 | side-strip grids reaching left over more columns of panels, each column named by its turned y title (facets._columns_left, _column_title); figure 7a's columns each on one x scale one graph (strips and one margin shared), figure 8 one graph (lattice.find_lattices); panels named by their grid's strips, outlined or not (facets.strip_named_panels, `strip_names`); a facet grid's cells share one figure and caption (titles._share_grid_captions); box plot points named by their colour, a little box plot in a key labelled by its median (naming/legend/namer); dodged boxes touching (a hairline between their outlines) written at their shared side, after the slots are named (output/rows._touching_boxes; also Seongmin-PhD-044, 2003.04755v1-024): the user's rule |
| apiace-jwe-2024-033 | a value printed in powers of ten (7·10^-2) used as the bar value (output/rows._plain_printed); a label over a bar reaching the plot top (datalabels._AT_TOP_PT); an unread word of two or three plain rectangles 1 to 8 pt long is no text, so two-bar legend keys stay shapes (outlined_text._KEY_BARS_MAX) |
| UCL_PhD_LusineTarkhanyan_2015-162 (taken out of the suite, 2026-12-29: its size) | ticks 0.6 pt short of their axis line (ticks._TICK_LINE_GAP_PT); whiskers up to two line widths short of the box, of its colour (boxes._WHISKER_GAP_LWS); a plus and a cross 10% off centre one asterisk (symbols._ASTERISK_CENTRE, cells of 0.5 pt); a caption over its graph when there is none under it, or the one under it heads sub-figures (captions._caption_over, _heads_subfigures; also Ernkvist_PhD-090, -109, cheyette2024limited-008, -011, discrate-023); no sub-caption past a figure caption whose line crosses the graph |
| Fine_grainedDataSetAndAnalysi-033 | specks of outlines read as lone digits are no labels (text.items.outline_specks); unread words on the far side of the axis are no category names (labels.nominal_axis); translucent lines flattened into specks of 400 colours or more, with no picture, are slivers (glyphs._BLEND_COLOURS_MIN); five lines cut where they cross joined again by colour and blend (charts.lines.cut); of a tangle of several lines to a colour, those that meet no other of theirs, each piece's colour taken apart into the lines on each other there (charts.lines.tangled) |
| tsai2013-002 | shapes under 0.05 pt are no markers (symbols._MARKER_MIN_PT): dotted lines drawn as dots 0.04 pt wide; an exponent nearly as large as its power (normalise.words._SUPER_HIGH); a legend begun over the corner of an inset names both graphs (naming.legend.namer._inset_keyed) |
| ARTEAGA_PhD-056 | legend patches under a graph's x labels within 3 of their sizes (swatches._SWATCH_UNDER_EMS); a plot's own box is no note box (datalabels._PLOT_BOX_PT); a box hugging one label is its backing, no note (datalabels._BACKING_EMS) |
| dasilva2016-007 | table cells with a decimal comma are numbers (nongraphs._CELL_NUM) |
| ICSE24_Extrapolation-007 | heat maps whose places are half filled or more in a staircase (parts._GRID_FILLED, _staircase; the user asked for 50%), of one colour when the page's tiles of their size are coloured; a scale that misfits a shared label ranks with category axes (shared_labels.resolve_shared_labels); a number after stars is a cell's printed value (rows._plain_printed); no grid title from a figure caption above (facets._grid_title); three lattices of outlined strips, each one graph, figures 4 and 5 parted by the caption between them, figure 5's rows and columns named by strips, its panels each with their own number-named categories (axes.numbers_as_names) (lattice.find_lattices) |
| 2510.06844v1-039 | heat map tiles with any outline (parts); a matrix over another named by the lower one's column labels (nongraphs._axis_astray); numbers on coloured shapes, three colours or more, are a heat map's values (nongraphs.numbers_on_colour); cells cut into triangles read as one point per category crossing, value top,right,bottom,left (heat_tiles.add_number_cells); framed cells' printed numbers as values (rows._printed_value) |
| electronics-11-03827-016 | drawing wholly off the page dropped (pipeline._drop_off_page); grid line ends of charts one above another split at gaps (ticks._gap_runs, _panel_gap), even runs against the mean step; ISO dates read from slanted outlines (outlined_text.common.readable); year-month labels a time scale, a quarter unread allowed (date_scales.date_time_axis); slanted names matched by their anchor (tick_names._unread_tick_labels) and given no second line (label_lines.join_second_lines); legend keys outside every graph go to the nearest graph with its tick labels (homes._nearest_graph). P2's areas: two values in one month drawn as a step at one x, the band's edges paired vertex by vertex (areas._paired_edges) |
| 011315f5f112ab2d754ce2d45a6d3e13585f-012 | read as it was: four marker series joined by lines, keys on lines inside the plot |
| 0307278v2-007 | read as it was: fitted diagonals and slope triangles not points |
| 0609184v2-003 | line points drawn unclipped keep the graph they were found in (assembly.Assembly.add_line_points: the inset curve's last vertex 0.1 pt outside its box); titles inside a plot's top (stages.titles._inner_title) |
| 0905.3296v1-006 | read as it was: stars and crosses on dotted grids, the line above each plot its title |
| 0802.2306v1-004 | titles inside a plot's top (stages.titles._inner_title); fitted curves over markers not points |
| s10664-022-10192-9-032 | numbers on the far side of outward ticks with names beyond the ticks are bar values (build: _named_outside toward, 2 or more, names marked small_multiple); slanted words without spaces joined (words._next_slanted_word); upright bars of 0 drawn as level lines (bar_rules.zero_bars); strip groups in x_top_group (facets._grouped_columns) |
| ESEUR-161 (captions) | margin caption lines not joined with body lines of another size (captions._other_size); stacked fraction π/2 bridged (captions._stacked_bridge); a trailing link tag "Github–Local" left out (captions._link_tag); ESEUR-213 and ESEUR-intro captions read in full too |
| 2612.13254v1-029 | a white plot box with no outline up to the y axis top is no bar (bar_feet._white_background): the top row keeps its shared x axis |
| SoftwareCostEstMetricsManualDefenseSystems-103 | built-in encoding of a Type1C program with no /Encoding (fonts.FontInfo._builtin_names: CMMI period); invisible marks with no letter or digit dropped (interpreter.show); upright bar values standing on bars are no scale (categories._on_bars); x names of two lines set flush (label_lines.join_second_lines); data label size limit 1.26 for LaTeX 10 over 8 pt |
| dm-book-596 | an axial shading in a long box is a colour strip (interpreter._shaded_strip, shading.axis_ends): pgfplots colour bars value the heat maps; a level line of 10 or more samples is a series (lines.stroked._sampled_level) |
| AnalAppTypeDomainProductivity-133 | category cells bounded by ticks and the axis line ends, each end a spacing beyond (labels: _END_BOTH_FRAC, _END_BOTH_CELLS); outlined names AIS, ENG, MS, RT read |
| 2016syllogisms-indvl-diffs-003 | heat-map cells filled and thinly outlined in one path are tiles (heat_tiles._thin_frame); slanted names turned about their middles placed by them (labels: _NOM_MIDDLE_FIT); panels named under their x names titled (facets.under_named_rows) |
| w11093-031 | a frame divided by rules into bands, a y scale each, one graph per band (graphs/bands.py); strokes outlined as ribbons read along their middles (lines.outlined._ribbon_lines), else in sliced pieces (lines.outlined._outlined_pieces); a short year after a full one never repeats a full year (label_values.fix_short_year_centuries); band titles (stages.titles._band_title); a title inside another graph's plot is not this one's |
| Fuchs_PhD-062 | cells as wide as a tick step are no unread names (tick_names._UNREAD_CELL_FRAC); powers of ten placed on the decades of minor ticks (log_patterns.log_by_decades); overlapping hexagons are markers, no hexbin (heat_tiles._HEX_OVERLAP); numbers with units name series in a legend of three looks or more (keys._UNIT_KEYS_MIN); far touching squares and shapes beyond another figure's caption dropped (placed.drop_far_symbols); an earlier figure's caption is no title; words in a rounded call-out with other words are notes (datalabels) |
| 2510.06844v1-047 | a heat map's rows ticked but unnamed numbered #1 up (tick_names._heat_row_labels), unless words level with them stand to the left; tiles never chained into line series (assembly.Assembly.line_series); no bars in a heat map (assemble._HEAT_PLOT_FRAC); 25 heat maps on shared category scales named by outlined strips: one graph (lattice.find_lattices) |
| 3030207.3030221-007 | copies drawn outside their windows dropped when a quarter of a window's paths lie outside it (occlusion._WINDOW_HIDDEN); 0.35 pt texts dropped (stage.drop_tiny_texts); uneven column widths in a block of tiles (parts._uneven_columns); names over groups of columns in x_top_coord (titles._top_spans); a tile's printed number its value when it has none (rows._printed_value); dodged bars no histogram (rows._dense_bars) |
| dm-book-640 | a ternary plot's filled regions written as "area" points by their corners (radial_rows), named by the legend patch of their fill; level ticks along a slanted side no minus signs (drawn_numbers._DASH_ROW_MIN) |
| 10.1515_lingvan-2022-0035-004 | a JPEG colour bar read as a strip: 2 edge pixels each side dropped, rows even within 0.06 (images._STRIP_WIDE); an outlined '%' whose slash holds one ring (digits._PERCENT_MERGED_MIN); words inside a block of tiles no category names (labels.nominal_axis), numbers on a scale beside heat maps left to the scale (labels._NOM_SCALE_MIN) |
| Ernkvist_PhD-090 | slanted labels pair between the ticks by where they point (tick_labels._points_at); each contour of an outlined line a run of it (lines.outlined._outline_centre); round-capped dashes (geometry.capsule) in lines and legend samples; traced lines read at each category slot, none in a dashed line's holes (lines.resample.at_slots, _HOLE_GAPS); line legends reached from the graph with its axis labels |
| zheng-phd-143 | Type 3 glyphs named by their codes (s97) get the font's em from its box (fonts._code_named); tiny text only when its glyphs also advance under 1 pt (stage._drop_tiny_texts); labels joined into one text split into words on the ticks (label_lines.words_on_places, page.text_facts.joined_labels) |
| Ernkvist_PhD-109 | outlined lines of 30 edges or more when round-capped at both ends, else 40 (outlined._OUTLINE_MIN_SEGS, _round_capped); bent dashes half a chain at most (dashed._BENT_SHARE); dashes bent round a corner read by their spread (geometry.strip_ends, dashed._round_or_bent); capsules closed by closepath alone; filled legend dashes up to 2 pt thick (samples._DASH_FILL_PT) |
| 3688844-018 | read once the Type 3 labels have their size (as zheng-phd-143) |
| FSE21-010 | a facet grid's panels reach their legend from the whole grid (assembly.reach_box, line_legend grid=); in a facet grid's panel, lines named by the legend and joining no markers are series beside the markers (marker_charts.marker_chart); legend samples found once a page, round caps tried on long flat boxes only (samples._CAPSULE_ASPECT); strips stopping short of the panel's corner trimmed (graphs.panels.trim_strips) |
| s10664-022-10192-9-033 | a lone strip under the first column of a facet_wrap's rows is its short last row (facets.find_facet_grids, _join_stacked_rows); a legend label on two lines centred on its key is both lines (charts.legend_blocks._second_lines, naming.legend.blocks.settle) |
| 2309.13638-013 | outlined strips name the panels of a lattice on shared scales, one graph (facets.strip_named_panels, lattice.find_lattices); a strip's words read line by line (facets._strip_name); a zero bar drawn as an outlined box of no height (not in white), and zero bars in panels of one or two bars when filled in a bar's colour (bar_rules.zero_bars) |
| dpqv-022 | outlined strips name the panels of a lattice on shared scales: one graph (facets.strip_named_panels, lattice.find_lattices) |
| Google-consumer-workloads-data-movement-005 | Excel lines outlined with round caps and joins: runs of curves taken as chords, the caps the turns back farthest apart whose sides lie a width apart (outlined._chorded, _ribbon tries) |
| synthetic-square-chains (and tests/perf_pdfs.py squares100k) | squares of a dense scatter chained up from the axis as stacked bars: a segment's sides must lie on the bar's within a tenth of its width, not the plot-scaled tolerance (bar_ranges.stacked_bars) |
| EarlyComputerIndustry-067 | floating columns with a bar or two standing among them read as one chart of ranges (bar_rules.with_floating_columns); a two-line name over the boundary of two segments joined, given to the segment its middle lies in (datalabels._join_split_bar_labels) |
| evolution-debian-linux-software-net-005 | a disc begun with a short spur out and back is a circle (shapes._without_spur); a marker's edge drawn as one filled contour after it is no glyph, so markers drawn over it hide no text (glyphs._marker_outline); a long dotted rule outside every plot, gaps whole spacings, no points (placed._RULE_LONG_MIN, _RULE_FILL); legend keys inside an inset name the inset (homes._nearest_graph) |
| icsme22-007 | one box inside a violin's body is a box plot (boxes._BOX_IN_VIOLIN_PT); two corner names on different rows or sizes are no categories, the nearer alone one when centred on the line (category_labels._LONE_CENTRE_EMS); horizontal bars centred on the ticks of a numeric y axis (bars._numbered_lying) |
| Maj-Petr_PhD-135 | a ridgeline turned on its side, its baselines upright at the x labels (ridges.find_turned_ridges); the mark before a figure caption no point or key (placed.drop_caption_marks) |
| logpaper5Rediscoveries-008 | long dashes from 2.5 : 1 (dashes._LONG_DASH_RATIO); dotted lines of square dots chained through their middles, joints and stray dots left out (dashed._dotted_lines) |
| Memory_systems_cacheDRAMdisk-788 | a dashed line's foot on the axis no bar (bar_rules.drop_dash_feet); a marker over its own line's dashes hides no text (glyphs: fill_of); a legend sample's dashes beside its key no markers (dashes.drop_sample_dashes) |
| Modern_Directional_Statistics-054 | pictures in tiles warned of together (report.warn_pictures); closed lines converted to outlines read as rings (outlined._outlined_ring) |
| paper2-011 | a bar holding line samples of two colours or more is a legend box (bar_rules.drop_legend_boxes) |
| phd-thesis-055 | strips known by their places, tall column strips (facets._PLACED_STRIPS); a strip's thickness its smaller side; cells of one category named by the turned label ending at their middle (facets._cell_lone_category); a lone category's bar fills the cell (bars: one tick) |
| prob-book-232 | open bar outlines with segments of no length (bar_shapes.open_bar_outlines) |
| s10664-023-10339-2-027 | unread names under ticks make #1, #2 categories at those ticks (numbered._NUMBERED_NAME_EMS); bars in an outlined word no minus (drawn_numbers._MINUS_WORD_CURVES); flat bars on a category axis kept under five (bars._FLAT_LINE_MIN) |
| SamplingDesign_and_Analysis-318 | white band medians, bracket caps, caps within 1 pt of a through whisker (boxes._BAND_WHITE, _bracket_cap, _CAP_REACH_PT); an end-of-proof square after prose no point (placed._ends_prose) |
| ssrn-282172-031 | tick-dash rule only for a left y axis, beside a right one long dashes no line (dashed._DASH_RIGHT_MAX_PT); chains of pieces under 1 pt apart solid (dashed._SOLID_GAP_PT); stubby dashes of a dashed line no markers (marker_charts.marker_chart); a line of few corners along the plot's side no series (lines._SIDE_LINE_PT) |
| 2020-sbes-003 | axes.lone_names._on_own_grounds: a category row over separate grounds is a panel's one category each; panels each titled are no lattice of their categories |
| 2355585.2355594-010 | series named by their looks in the caption (naming.captionnames); outlined_text: a minus found for a short word kept |
| 2503.19548v3-004 | funcscales linlog: p up to T, T + log10(p - T + 1) beyond |
| 2612.26678v1-018 | axes.segments.number_maps; signed values "+8.7" in cells |
| 2612.26678v1-019 | axes.paired_rows |
| 3510003.3510230-006 | interpreter: runs of labels in thousands in one TJ; scales.rounded_repeats; stacked strip grids 0.55 of a panel apart |
| AnalAppTypeDomainProductivity-078 | axes.interval_names; graphs.cell_tables |
| Maj-Petr_PhD-071 | graphs.lattice._TABLE |
| PhysRevA.104.012214-007 | charts.lines.whole.dashed_wholes; a scatter's discs are no letters (63 s, now 8) |
| cheyette2024limited-006 | axes.framed_grid; charts.lines.whole.whole_lines; fonts: SymbolMT glyph numbers |
| technology-and-development-exploration-data-034 | graphs.lattice._TABLE; axes.over_lines of two lines; titles of many lines; band outlines are no lines |
| ssrn-282172-029 | graphs.cell_tables: a table ruled cell by cell |
| pgag090_supplementary_data-010 | graphs.cell_tables: two tables ruled cell by cell |
| RankPseudo-RankIndependentObs-252 | charts.tick_names: numbers that fit no scale, the points all at them, name categories |
| 21584_ProofOptimizer_Training_-007 | graphs.lattice._TABLE; text.titles._crowded_title: points clipped away crowd no title |
| 2355585.2355594-011 | graphs.lattice._TABLE; slanted crowded names (normalise.outlined_text.letters, axes.build._numbered_ticks); violins of one value (charts.violins._collapsed_violins) |
| 2505.02346v1-006 | axes.ticks._one_per_line; normalise.fill_stroke.half_markers: bars on one foot are no halves; charts.bars: a bar as wide in another colour is no frame; naming.captionnames.name_by_text_swatches; graphs.nongraphs._strung_over_panels: the table's last row over the bars |
| 2605.22535v1-018 | graphs.broken (_BROKEN_PACE, stretches); marks.filters.placed.drop_broken_copies; naming.legend.blocks |
| 347-017 | a scanned picture (562 x 363 pixels) |
| AnalAppTypeDomainProductivity-115 | graphs.cell_tables: column rules summed over section headings |
| 2411.16433v1-211 | graphs.panel_headings: lines and headings over a row of panels; charts.bars: bars lower than the tolerance going down from 0; normalise.words.join_subscripts: an index under an exponent; naming.legend.two_parts (shapes and colours, a column each) |
| Coordination-and-Power-031 | graphs.lookup.order_graphs: a graph of no height |
| cheyette2024limited-010-12 | normalise.copies.drawn_once; charts.finance: a cap is no open or close tick; graphs.lattice._TABLE; axes.build: one number at two places up the page names nothing, slivers in the next row's panels neither; axes.labelled: numbers set as text before shapes read as numbers; normalise.outlined_text.letters._without_tints; graphs.lookup.order_graphs |
| Teaching-disciplined-softdev-009 | an axis found in two halves at a missing tick joined (logs.join_split_axes); caps in two halves over a marker hiding the stem (errbars._cap_across) |
| technology-and-development-exploration-data-031 | arrow charts, x tail,head (charts.arrows); y names of three lines or more centred on their ticks (label_lines.join_block_lines) |
| va_Pietri_Antoine-217 | plots drawn as pictures with only their legends read write nothing (report.drop_raster_legends); a lone legend entry in its own frame kept beside aligned legends (keys._framed_alone) |
| vub-tr-soft-20-08-006 | letter-value plots: box-q1/median/q3 and lv-N-lower/upper (charts.letters) |
| yang2010-003 | a plot drawn as one picture, its legend alone read: warned, nothing written (report.drop_raster_legends) |
| zheng-phd-129 | rings of open circle markers no letters (outlined_text._ring_glyph); filled ticks on an axis line though stubby (segments._stub_ticks); unread names as tall as the row's labels in rows of five places or more (labels._NOM_UNREAD_PLACES); names beside another plot's y axis no categories (categories: walled) |
| Mohamed_Rakha_PhD-101 | categories named inside the frame over two areas (axes.inside_names); two-sided bean plots: halves written category,width, bean-line, the line across (charts.beans); bean points no legend keys |
| LLMisBoxChocolatesNon-determinis-05 | one slanted name no division by zero (group_tools.fitted_grid); names turned about their middles in a row by their middles (labels.match); boxes on 0 kept with a cap at their foot (boxes._CAP_FOOT_FRAC); boxes capped at both whisker ends sure though their medians lie on an end (two 2 pt tall: boxes._CAPPED_TALL_PT) |
| rsif.2022.0570-006 | every plot a picture: warned, nothing written |
| fuzzing-effectiveness-004 | one name alone centred under a plot names its one category, a long one too (categories: lone) |
| Krueger_PhD-066 | violins drawn as outlines: box-min, box-max (charts.violin_outlines; the violins step before ridgelines); groups parted by dotted lines named under the names (grouplabels.divider_groups) |
| HasanHassan-PhDMarch2023-054 | numbers turned a quarter under an x axis without ticks (labelled._TURNED_OFF_DEG); numbers name lines in a legend (line_legend._NUMBER_NAMES_MIN); a level line of eight corners is data (stroked._LEVEL_SAMPLES, _LEVEL_SAME_PT) |
| variability-ibm-2006-002 | a picture heat map read against a range-labelled key drawn as a picture (charts.colour_key; narrow pictures recorded); lines of curves and straight pieces read through their joints (stroked._smooth_through_points) |
| C61-008 | axes of grid lines only meet at the panel's corner (pairing._grid_panel) |
| diss_finalfinal-138 | notched boxes (boxes._notched_box); shapes that are boxes no ridgelines (assemble._ridgelines) |
| stress-ggplot-title-joined | a lone second line centred on the axis is its title (label_lines.join_second_lines) |
| stress-negative-bars | a bar from the plot's foot up to 0, among bars standing on 0, goes down from 0 (bars.find_bars) |
| stress-classic-facets | a strip over each plot, the second with neither y axis line nor ticks, reads on the first one's scale (graphs.sharing: under_strip) |
| stress-right-axis-open-box | a y axis at the right shorter than the plot: the line at the left gives the height (pairing._side_opposite) |
| stress-title-over-y-axis | the graph's title at the y axis's top is not its description (stages/report.py) |
| stress-grid-panel-scale | a framed panel half covered by a graph already found is that graph (graphs.sharing._between_axes) |
| stress-annotate-arrows | arrow shafts drawn as straight curves; round-joined stroked heads set back by the mitre's reach (arrows._shaft, arrows._stroked_tip) |
| stress-floating-numbered-years | charts.bar_rules.floating_numbered: narrow floating bars centred on ticks |
| stress-pgf-floating-past-grid | graphs.pairing.on_grid_lines, _bars_past |
| stress-ggplot-dotted-grid-bars | charts.bars._is_ground: grey grid strokes |
| stress-seaborn-slim-violins | charts.violins: slim outlines, short boxes |
| stress-ggplot-minimal-violins | graphs.pairing._bars_past |
| stress-heat-maps-one-row | axes.build (borrowed numbers); axes.checks.drop_duplicate_axes: named rows |
| stress-corner-tick-lattice | graphs.sharing._between_axes: corner |
| stress-narrow-stack | charts.areas.find_stacked_areas: narrow stacks |
| stress-octave-outlines-panels | marks.filters.drawn.drop_outlines_of_fills: a run a panel |
| stress-arrow-lattice | graphs.lattice._TABLE: nothing described |
| stress-bars-behind-inset | charts.assembly.Assembly.bars_of |
| stress-gnuplot-grouped-years | text.grouplabels.groups_on_numbers |
| damaged-hang | loops sized by numbers in the PDF: normalise.stage.drop_huge_texts, spatial.BoxGrid |
| stress-stacked-area-mpl, stress-stacked-area-octave | stacked bands of 4 x positions or more (areas.find_stacked_areas) |
| stress-seaborn-violin | violins of straight edges, of any width; medians narrower than the box in another colour; lines filled and stroked (violins._violins) |
| stress-hbar-ticks | y axis ticks stroked are no horizontal bars (bar_rules.is_tick) |
| stress-one-box | a lone box on the one tick of a one-category axis (boxes._boxes_upright lone_at) |
| stress-one-bar | the y axis's corner tick carrying the x line (labelled._at_foot); a lone name needs the only tick to be at the middle (categories.category_label_ticks_axis); the plot background no bar (bars.find_bars) |
| stress-flat-lines | level lines of 4 vertices or more sampled at the same places, at two levels or more, across half the plot (stroked._shared_levels) |
| stress-ggplot-wide-caps | an error bar shorter than its marker, caps of one length at both ends however wide (errbars._cap_run, _PAIR_FRAC); strokes either side of a marker's centre and none on it are caps, no bar the other way (errbars.find_error_bars) |
| stress-octave-one-bar | a rectangle filling the plot box within 0.15 pt is its background (bars._BACKGROUND_PT) |
| stress-ggplot-one-box | a line under a lone name is the axis title (label_lines.join_second_lines); a lone box on its tick up to 0.9 of the plot wide (boxes._BOX_LONE_SPAN) |
| stress-seaborn-boxen | a letter-value level drawn as two boxes under and over the wider level (letters.find_letter_values) |
| stress-baser-heat-clips | a clip round one tile is the tile's own (parts._OWN_CLIP) |
| stress-octave-decagons | a round polygon of 10 corners or more is a circle (shapes._ROUND_POLYGON) |
| stress-ggplot-one-notched | a notched box from any corner, either way round (boxes._notched_box) |
| stress-seaborn-one-violin | a lone violin on the one category's tick, two strokes and a thick inner box enough (violins._violins, _LONE_VIOLIN_STROKES) |
| stress-mpl-one-violin | over category places a confidence band's x positions stand on them (areas._CI_ON_PLACES) |
| stress-mpl-violin-outline | one outline violin on a lone category, mirrored about its own middle, holding no box (violin_outlines.find_outline_violins) |
| stress-excel-hbar-axis | a level stroke no thicker than an axis line across 90% of the plot is no horizontal bar (bars._AXIS_SPAN_FRAC) |
| stress-baser-open-arrows | an open arrow head, two strokes from an upright base (arrows._open_head) |
| stress-baser-one-box | a lone name up to 3 sizes off its line (categories._LONE_GAP_EMS) |
| stress-baser-one-hbar | a lone name on a y line, alone on its row nearest the line; a lone hbar the plot's height (categories.category_label_ticks_axis, bars.find_bars) |
| stress-mpl-svg-one-bar | the lone tick measured at the name, the title's words on a farther row (categories.category_label_ticks_axis mid_tick) |
| stress-octave-ring-fill | a ring stroked up to three steps before its filled body is dropped (drawn.drop_outline_rings) |
| stress-mpl-short-step | a staircase of 4 alternating steps, levels 5 pt or more (stroked._STAIR_SHORT_STEPS, _STAIR_SHORT_LEVEL_PT) |
| stress-ggplot-violin-boxes | a violin outline holding a box is left to the box plots (violin_outlines.find_outline_violins) |
| stress-seaborn-one-boxen | one letter-value stack on a lone category's tick (letters._LV_LONE_PT) |
| stress-seaborn-boxen-year | a number centred under the lone tick names the category (categories.category_label_ticks_axis) |
| stress-seaborn-boxen-grid | letter-value boxes by their middles inside the plot (letters.find_letter_values) |
| stress-metapost-bullets | CMSY bullets centred at 0.222 of a size (text_markers.CMSY_UP); the frame no marker under them (text_markers._ON_MARK_SIZES) |
| 2604.20779v1-027 | names turned about their middles placed by their middles, their row by their nearer edges (categories.category_label_ticks_axis, labels.nominal_axis); ISO dates with minus signs (parse.parse_date); axis lines cut to their clip box (segments._clipped); stacked bands running past their clip (areas.band_chains); a side labelled in colour is a second scale (twins._inked_apart); lines over stacked areas on it (assemble._lines_over_areas); grey labels count as black (twin_axes._axis_colours) |
| Flexible-learning-002 | a picture over text that shows the text again hides nothing (occlusion._ShownGlyphs); slivers of a flattened drawing are no glyphs (glyphs.sliver_paths) and its plots give no points, with a warning (report.drop_flattened) |
| diss_finalfinal-067 | quarter dates Q1 14 (parse.parse_date); a hatched tile's ground colour (interpreter._ground_colour); framed legend patches up to 30 x 8 pt (swatches._framed_big_patch); an axis title judged by the graph's box with its own labels, another graph's box only on a side where it has an axis (report._axis_name, _titled_side); N/ A kept as one word (cli.short_name) |
| dpqv-049 | a lattice of panels each described under its x axis: one graph, the descriptions in x_top_coord (lattice.find_lattices, _described); level curves clipped to the plot are curves (stroked._LEVEL_CURVE_MIN) |
| 460-314 | a confidence band whose outline holds a few curves and whose edges' corners differ in x: read across at every corner (areas._resampled_edges) |
| 460-022 | heat cells joined in runs cut into tiles (parts.split_runs); a stepped colour bar of rectangles (colourbar.rect_strips) |
| stress-ggplot-svglite-hbar | horizontal bars up to 0.95 of their category row thick (bars.find_bars) |
| stress-baser-heat-pixels | heat-map pictures of 2 pixels or more each way (interpreter._PICTURE_MIN_PX) |
| stress-pgfplots-wide-bins | wide bars of one colour edge to edge, with no narrower bar, are bars (bar_rules.abutting_wide_bars) |
| stress-gnuplot-svg-one-bar | a lone tick found among the pieces of a path (categories.category_label_ticks_axis, mid_tick) |
| stress-lattice-bwplot | box outlines with repeated corners and side midpoints (geometry.outline_corners); a dot at the median is the median (boxes.find_boxes, marker_charts.box_plots) |
| stress-ggplot-heat-runon | names run together, each capitalised, cut at the capitals (words.capital_runs, label_lines.words_on_places) |
| stress-mpl-inkscape-band | a band of three x positions with a line of its colour through it (areas._line_through); a fill's closing edge counted (areas.band_chains) |
| stress-mpl-pgf-band | a band's start repeated twice at its end dropped (areas.band_chains) |
| stress-mpl-pgf-floating | floating columns counted with the standing bars among them (bar_rules.with_floating_columns, bar_ranges.floating_columns least) |
| stress-ggplot-svg-hbar-outlined | level strokes under 1 pt thick wholly left of the plot are no bars (bars.find_bars, _LEFT_STROKE_PT) |
| stress-grap-one-bullet | one bullet, square, triangle or diamond character is a marker (text_markers.add_text_markers) |
| stress-ggplot-dense-squares | heat-map tiles stand in columns and rows (parts.on_lattice); the white band test against white rectangles only (boxes._boxes_upright); marks by place in data labels (datalabels._cells): 239 s to 7 s |
| stress-mpl-inline-label | a short word past a line's end names the line, its end no legend key (assemble._name_slope_lines, short) |
| stress-mpl-crowded-years | touching plain numbers that join into no number stay apart (words.merge_texts) |
| stress-mpl-annotate-arrow | an arrowhead at the end of a curved shaft is no line (stroked._shaft_at) |
| stress-baser-tikz-plus-errbars | level open and close ticks of one length are plus markers, not OHLC days (finance.find_price_days) |
| stress-gnuplot-cairolatex-joined-names | joined names all off their ticks alike still split (label_lines.words_on_places, _NOM_WORD_SHIFT) |
| stress-ggplot-log-bar-on-one, stress-pgfplots-log-hbars | bars of categories on a log axis from the line of value 1 when none stand on the foot (bars.find_bars `log_origin`; horizontal: find_bars) |
| stress-svg-numbered-legend-dots | numbered legends of markers other than swatches, each its own look, in a legend frame, in columns apart from swatches, counting up or down (keys.numbered_legend, _NUMBERED_MARKS); numeric keys as big as 1.2 of their label (keys._NUMERIC_KEY_EMS) |
| stress-reportlab-line-swatches | markers that are a legend's square swatches, a name right of each, the colours of lines that join no markers: the lines are the data (line_naming.swatch_keys) |
| stress-mpl-wkhtml-no-tounicode | a CID font glyph nothing names (no ToUnicode entry, cmap or glyph names) drawn as its filled outline and read by shape (fonts.FontInfo.glyph_outline, interpreter._glyph_path) |
| stress-mpl-pgf-open-errbars | a path filled at alpha 0 and stroked is an outline only (interpreter._record) |
| stress-ggplot-column-strips | level strips stacked in a column, of one span and thickness, are strips (facets.strip_named_panels) |
| stress-ggplot-white-strips | white strips outlined are strips (facets.strip_named_panels) |
| stress-ggplot-svg-unread-strips | strips named by outlined letters with numbers, "P1" ... "P9" (outlined_text.letters) |
| Liyanage_PhD-075 | a lattice of strips sharing one margin (each column one x scale, each panel its own y scale) is one graph (lattice._margin_shared); rows named by their own y titles; panels of a column one side level (lattice._COLUMN_OVERLAP); tiny legend keys down a column (line_legend._SHORT_KEYS_MIN, samples._STROKE_MIN_PT) |
| J3-009 | names over each panel's top left corner, at one place on each, are strips with no box (graphs.panel_names.same_place); a y axis set off from its plot is its own (lattice_pairs.OWN_AXIS_FRAC) |
| stress-mpl-hbar-long-names | level category names up to 48 characters when they read as names (stages.text._label_length) |
| stress-mpl-date-days | a date axis drawn in days read in days, each day a decimal year of twelfths (axes.checks.date_days, scales.day_to_year) |
| stress-mpl-one-hbar-background | a rectangle over 98% of the plot both ways is its background, no lone bar (bar_rules.PLOT_FILL_FRAC) |
| stress-seaborn-errbars-ticks | error-bar pieces wholly beyond the plot's edge take no part in the colour choice (errbars.find_error_bars) |
| stress-wkhtml-month-year | a month name and its year set as two words joined into one label (normalise.words.merge_texts) |
| stress-seaborn-pdftocairo-type3 | Type 3 glyphs nothing names drawn from their procedures and read by shape (fonts._type3_outline) |
| mpltest-boxplot-one | a lone number centred under the one tick at the line's middle names a lone category (axes.categories.category_label_ticks_axis) |
| mpltest-bar-three | wide bars of one colour and width, evenly spaced with gaps, tops not level, are bars (charts.bar_rules.abutting_wide_bars) |
| mpltest-barh-three | horizontal bars on numbered rows up to half the plot thick, when no thinner ones are rows (charts.bars._numbered_lying) |
| mpltest-two-point-line | one straight stroke of two corners alone in the plot is a line series (charts.lines.lone_segment) |
| mpltest-hist-log-outlines | a bar outline left open at its foot, its sides ending level, is a bar (charts.bar_shapes.open_bar_outlines) |
| mpltest-line-and-dot | the legend read first: a line it names by a line sample is a series beside the markers (charts.line_naming.legend_named_lines) |
| mpltest-power-offset | matplotlib's power and offset in one axis note, "1e-12+10e-1": value = label x 10^-12 + 1; the meta file's tick ends take the offset (text.axis_notes.scale_notes, output.meta.tick_range) |
| stress-mpl36-glyph-form-names | matplotlib's glyphs beyond its 256 codes, drawn as forms "F1-DejaVuSans-delta", read as their letters and joined to the text they touch (read.interpreter._glyph_form) |
| stress-base-r-no-ticks | x labels beside an axis line without ticks within 2.75 font sizes, y labels 2 (axes.labelled._LABEL_GAP_X_EMS) |
| stress-base-r-font3 | tick labels paired up to 18 pt beyond the tick ends as well as 5 font sizes (text.tick_labels._PAIR_AFTER_PT) |
| stress-ggplot-font3 | a TJ of single glyphs with hinting moves is one word: no split between numbers (read.interpreter.show) |
| stress-ggplot-area-padding | ggplot2's stat_align padding left out of area bands: vertices within 2% of the widest step of a neighbour, on the straight piece between their neighbours, and ends of no thickness (charts.areas._without_padding) |
| stress-ggplot-month-names | month names alone (no year) read month by month between their own ticks: the linear map's "months" knots (axes.date_scales.month_pieces, scales.map_number) |
| stress-gnuplot-two-line-names | second lines within 0.75 of a font size when none is within 0.6 and every name has one, all different (text.label_lines._LINE_GAP_WIDE_EMS) |
| stress-lo-slanted-glyph-names | turned glyphs set each by its own matrix in one BT joined along their baseline (read.interpreter._join_turned) |
| stress-lo-plus-outline | a 12-corner outline of a plus sign is a plus marker (shapes._plus_outline) |
| stress-lo-cross-outline | the same turned 45 degrees is a cross (shapes._plus_outline) |
| stress-lo-no-tounicode | a simple TrueType font's glyphs drawn from its program by its cmap, read by shape (read.font_shapes.simple_tt_outlines) |
| stress-ggplot-sliver-violins | a box centred in a violin outline and within its height is a box plot inside it, however wide (charts.violin_outlines) |
| stress-ggplot-asym-errbars | one marker alone on a capped bar, in its colour, between its caps owns it (charts.errbars.lone_capped_bars) |
| stress-ggplot-no-lines | a line along the page border from end to end is no axis line (axes.labelled._page_border; page.media) |
| stress-baser-bare-columns | upright bars with no axis lines, ticks or grid (axes.bare_bars.detect_bare_column_axes) |
| stress-baser-dot-ticks | ticks of no length, labels only (axes.dot_ticks) |
| stress-baser-names-beside-table | numbers behind a row of names are not the axis's (axes.tick_labels._not_behind_names); names as close as their height at every tick (text.labels._accepted_pairs) |
| stress-pstricks-dots | PSTricksDotFont's Bullet glyph is a filled circle (read.fonts, producers.recorded.PSTRICKS_DOT_SYMBOLS) |
| stress-baser-ps-band | a band filled with a tint of its line's colour (charts.areas._tint_of) |
| stress-ggplot-free-bars-lattice | strip panels sharing one set of category names, free number scales, one lattice (graphs.lattice_pairs.one_name_set) |
| stress-grap-drifting-line | a piece drawn next within 0.15 pt of the last one's end goes on it (charts.lines.stroked, _DRIFT_PT) |
| stress-grap-overstruck-dots | a word of one mark character set on itself is that many marks (marks.text_markers) |
| stress-baser-names-only-x | a row of names alone under a y axis's foot makes a category x axis (axes.name_rows) |
| stress-octave-outlines-first | open markers each on a filled twin dropped (marks.filters.drawn.drop_outlines_of_fills) |
| stress-seaborn-alike-keys | numbers each after a marker key of one look are a legend, no axis (axes.labelled._marker_keys); a framed numbered legend of one look (naming.legend.keys.numbered_legend) |
| stress-mpl-point-under-legend | a point under the legend's box is no curve neighbour of a key (naming.legend.keys._covered_before); of keys of other looks before one label, the level one (naming.legend.keys._find_legend) |
| stress-mpl-shared-grid | a panel's own x title, repeated over the panel below, is no title there (text.titles._title_gap); one numbered lattice |
| gg-path-category-y | a thin stroke from a plot's left side to its right is a grid line, no horizontal bar (charts.bars.find_bars) |
| gg-switched-strips | an axis whose ticks hang from a facet strip is moved to the plot's side (graphs.pairing.strip_sides) |
| gg-legend-inside-centre | key squares with names beside them inside a bar chart leave the bars to be read (charts.marker_charts.marker_chart) |
| gg-legend-inside-corner | a colour bar against the plot's y axis line takes no axis over twice its length (stages.graphs._off_colour_bars); legend keys and their box at a plot's foot are no bars (charts.line_naming.swatch_bars); naming.legend.blocks (patches no other rule kept) |
| gg-free-space-facets | names of two or three categories along a facet panel's side make a category axis (text.labels.facet_side; axes.build); axes.free_space |
| gg-free-space-turned-names | turned names ending level in a row are an axis's, the page not turned (stages.setup.page_turn); markers in a long narrow panel up to 0.4 of its width (charts.eligible) |
| gg-wrap-row | a row of two or three panels, each fitting a plot box, takes the first one's y scale (graphs.sharing._between_axes) |
| gg-month-day-dates | labels month/day with no year are months (text.label_values.month_day_axis) |
| gg-probit-three-labels | a function scale is judged from three labels (funcscales.FUNC_MIN) |
| gg-boxplot-key-backgrounds | light squares touching in a column, each named, are a legend's key backgrounds (marks.filters.drawn.drop_key_backgrounds) |
| ISCME2019Zeinab-007 | numbers cut by lines across the plot that run on are one category axis (axes.ticks._steps_back); line samples with no marker name plain lines (charts.line_legend, markers) |
| Generalized_Linear_Models_in_R-book-045 | a row of three titled panels on one scale: a lattice (graphs.lattice._TABLE) |
| gg-violin-dodged | two or more violin outlines evenly spaced about a category are dodged: each at its own centre, in its fill (charts.violin_outlines._dodged) |
| gg-violin-fill-overlap | dodged violins that overlap each other, two per category (charts.violin_outlines) |
| gg-violin-flipped-dodged | violin outlines lying over a category y axis (charts.violin_outlines, `lying`) |
| gg-violin-number-x | on a number x axis a violin outline must be truly mirrored, narrow at its tips and no ellipse; a shaded band is none (charts.violin_outlines._twinned, _violin_profile) |
| Thesis_SJ_Final2020-101 | labels between a line and a nearer line within its span, half its length or more, belong to the nearer one (axes.labelled._nearer_line_beyond) |
| 2612.26678v1-016 | names each led by a marker are a legend's, no y axis (text.labels._marker_keyed); titled panels in a row on number scales, each after the first reading the y scale before it, all on the same x tick values: one lattice, rows of them stacked too (graphs.lattice._named; 2020.01.30.927558.full-023) |
| BayesianModelsCog_ReverseEngMind-114 | words of a prose line running past an x axis are no names (text.labels._prose_lines); a marker in a stroked frame names nothing outside it (naming.legend.keys) |
| AD1044882-087 | a point inside a stroked frame that is no part of its graph is not reported (charts.eligible.reportable); a filled diamond under a round outline of its box is one round dot (marks.symbols.merge_fill_outline) |
| more-is-easier-testing-role-of-fluency-024 | a strip may be 0.4 as thick as it is long: two-line strips over narrow panels (graphs.facets._STRIP_THIN) |
| ISSRE21-006 | a sub-caption may follow another on its line: panels side by side (text.titles); a whole row split off a block of rows on their own scales is judged as found (graphs.lattice.find_lattices) |
| 2610.03095v1-019 | column names over a full grid's top row and turned row names at the left of its rows, no strips: one lattice named as by strips (graphs.panel_names.same_place) |
| RAPL_in_Action_Experiences-022 | titles over a grid of panels read top down, the description common to every panel set aside: one lattice (graphs.panel_names.same_place) |
| SciCompMATLAB-Octave-379 | a title line read by its largest words, a subscript set lower (graphs.panel_names.same_place) |
| EAST_2017_paper_4-006 | squares as wide as a stroke at its ends are line joints (marks.filters.dashes.drop_rule_joints); dots are no candle bodies (charts.finance._BODY_MIN_PT) |
| 0609184v2-002 | two keys of one label joined to each other are one legend sample (stages.naming._drop_joined_keys); a panel takes the legend of its column (naming.legend.namer); straight lines tagged by a word (charts.line_naming.text_tagged_lines); naming.legend.blocks.settle (a symbol twice on its line: one key) |
| 0802.2306v1-003 | a piece of the frame is no lone error bar (charts.errbars.lone_capped_bars) |
| stress-mpl-nan-gap | a two-corner piece beyond a kept line's span, in its look, is that line's (charts.lines.find_line_series) |
| stress-seaborn-stack2-squeezed | an upright line turning up and down at new x is no grid line (charts.lines.stroked._squeezed) |
| stress-pgf-two-line-names | second lines side by side under their names join them (text.label_lines._under_other) |
| stress-mpl-rot90-pdftocairo | a heading over turned top labels is an axis title (graphs.lookup._beyond_top_labels) |
| stress-wkhtml-hbar-word-names | y names set word by word joined (text.label_lines.joined_word_runs) |
| FSE20.EmpiricalLaw-004 | strip-named panels on number scales are one lattice whatever their ranges; strip grids stacked a row gap apart are one (graphs.lattice._stacked_grids) |
| stress-mpl-long-slanted-names | turned or slanted category names up to 80 characters (stages.text._TURNED_MAX_CHARS) |
| stress-mpl-turned-names-25 | a page is read turned only with a turned line of 20 characters or more (setup._TURN_LINE_CHARS) |
| stress-reportlab-two-x-labels | two numbers at a plot's foot, once the y axis is known (labelled.detect_tickless_axes) |
| stress-pgfplots-ligature-names | a dvips Type 3 glyph aNN at TeX's ligature codes is its letters (fonts._pk_ligature) |
| stress-mpl-constant-boxes | a box drawn flat, its five points at one value, on most of the categories (charts.boxes.constant_boxes) |
| stress-r-bare-number-row | an x scale from a row of numbers under the foot of the y axis (axes.labelled.detect_label_row_axes) |
| stress-asymptote-hanging-bars | the row of bars reaches to a bar hanging below 0 (axes.bar_feet._hanging_end) |
| stress-ggplot-outlined-words | letters known by the moments of their outlines (letterforms, normalise.outlined_text.letters) |
| stress-grap-text-marks | marks strewn over a plot are no label pieces (normalise.words.scattered_marks) |
| stress-two-panels-right-labels | a row's scale written at the right of its first panel (graphs.lattice._labelled_right) |
| stress-months-run-together | names of months and years run together parted (normalise.words.split_month_years) |
| stress-slanted-two-lines | the two lines of a slanted name joined (normalise.words.join_slanted_lines) |
| stress-boxen-slanted-name | a lone slanted name stands at its tick (stages.validate._lone_name) |
| stress-boxen-grid-line-name | a lone category's grid line stands in for its tick (axes.category_labels._mid_tick) |
| stress-ggplot-facets-one-bar | a name in every row of panels is no title; numbered strip names (axes.category_labels._titles_elsewhere, outlined_text.letters) |
| stress-ggplot-one-range | a range set word by word is one name (normalise.words.join_name_rows) |
| stress-mpl-grid-cells | grid cells told by their grid lines (graphs.sharing._ruled) |
| stress-octave-dotted-grid | dotted grid lines, level and upright, are no lines (charts.lines.dashed._grid_rows) |
| stress-ggplot-tikz-key-grounds | white grounds of legend keys are no boxes (charts.marker_charts._key_grounds) |
| stress-mpl-bare-stacks | the y scale of bare columns runs up their stacks (axes.bare_bars.detect_bare_column_axes) |
| stress-r-band-line-pieces | a band's line may be drawn in pieces (charts.areas._line_through) |
| stress-violins-arrow-note | a box's end is no legend key without its median (naming.legend.page) |
| stress-turned-multiplier | a chart turned with its x labels on end; notes of turned scales (stages.setup.page_turn, text.axis_notes) |
| stress-turned-outlined-facets | a page's turn told by its outlined words (outlined_text.letters.quarter_words) |
| stress-dumbbell-frame-names | names left of a grid of frames make their y axis (axes.frame_panels._names_left) |
| stress-stacks-with-values | values printed in bars are no names (axes.categories, axes.bar_feet) |
| stress-gnuplot-repeated-months | ticks a week or two apart labelled by month (axes.date_scales._week_ticks) |
| stress-own-axis-first | a panel's own axis before its neighbour's (graphs.panels.same_plot_proposals) |
| stress-slanted-outlined-digits | slanted digits of a font already read (outlined_text.letters) |
| stress-turned-right-scale | a scale note beside labels across the plot (text.axis_notes._axis_note_distance) |
| stress-mpl-shared-one-stack | a panel's middle from its frame; light grounds no bars (axes.category_labels._mid_tick, charts.bars) |
| stress-reportlab-one-hbar | one name beside an upright line between the ticks at its ends is its category (stages.validate._lone_name); those ticks are no bars (charts.bar_rules.is_tick) |
| stress-mpl-pgf-one-bar-grid | an axis title under every panel is no category (axes.category_labels._titles_elsewhere); a cell with one tick at its column's one category (graphs.sharing._tick_under) |
| stress-one-bar-turned | ticks drawn as thin fills mark a lone category (axes.category_labels._mid_tick); an axis line from side to side is no bar (charts.bars._ACROSS_FRAC) |
| mpltest-barh-uneven | charts.bar_rules.apart_rows: one series of lying bars off the ticks |
| stress-named-bars-no-line | ticks._bars_line: names under the bars' ticks |
| stress-ggplot-lone-names | axes.lone_names: a panel of one upright grid line |
| stress-every-second-year | slanted words with a 7; numbers under every k-th group name it (axes.bar_feet, text.grouplabels) |
| stress-ggplot-slanted-no-ticks | text.labels.label_anchor for ggplot2's grey labels |
| stress-r-legend-empty-boxes | naming.legend.keys: an empty box before the key |
| stress-r-axis-from-labels | axes.line_ends |
| stress-asymptote-bars-both-ways | ticks._bars_line: bars both ways |
| stress-half-hidden-numbers | normalise.occlusion: half-shown numbers kept |
| stress-outlined-accents | letter_shapes.txt: accented letters |
| stress-ggplot-strip-grid-twice | stacked strip grids are one while their names go on; names starting again are a second figure (graphs.lattice._stacked_grids) |
| stress-r-months-minus | year-month labels with U+2212 (parse.year_month) |
| stress-rsvg-months | the dash of an outlined year-month label taken for a minus sign (normalise.drawn_numbers.join_dashed_dates) |
| stress-r-barh-beside | lying bars in groups with no axis line (axes.bare_bars._grouped) and rows without a name (text.grouplabels.unlabelled_rows) |
| stress-r-barh-names | two names of four rows (axes.bare_bars._two_names) |
| stress-rsvg-letter-a | a letter A of 6.7 pt is no rectangle's outline (outlined_strokes.ring_box) |
| stress-cairo-powers | outlined exponents after text (outlined_text.letters.exponents_of_text) and a Type 3 font's em by its digits (read.fonts) |
| stress-lattice-key-right | legends whose names come first (naming.legend.repeated.names_first) |
| stress-gnuplot-one-key | gnuplot's key of one series (naming.legend.repeated.names_first) |
| stress-gnuplot-yerrorlines | halos of a marker's own size (marks.filters.drawn.drop_marker_halos) |
| stress-turned-scatter | figures set sideways on an upright page (stages.turned_parts) |
| stress-turned-facets | a turned lattice (stages.turned_parts) |
| stress-turned-broken-axis | a turned broken axis, its categories turned too (stages.turned_parts) |
| stress-turned-tikz | a turned figure told by its graph alone (stages.turned_parts.turned_figures) |
| stress-mpl-crowded-values | numbers drawn glyph after glyph among labels printed over them (outlined_text.words._drawn_numbers); a 1 of 16 pt is no rectangle's outline (outlined_strokes.ring_box) |
| stress-ggplot-point-on-note | a disc like those standing alone is a marker in an unread word (outlined_text) |
| stress-svg-constant-lines | level lines of one extent keyed by the legend (charts.expected_lines) |
| stress-keys-past-page | keys at the page's edge (naming.legend.page._keys_at_page_edge) |
| stress-ggplot-free-tight-rows | tick labels over strips are no group names (graphs.facets); a word set glyph by glyph has no space where cairo's hinting moves it (read.interpreter._HINT_MOVE_PT) |
| stress-gnuplot-inset-ticks | a point outside the inset's axis lines is the outer plot's (graphs.lookup._past_axis_lines) |
| stress-ggplot-constant-boxes | a flat filled outline with two whiskers of no length (charts.boxes.constant_boxes) |
| stress-seaborn-boxen-right | a scale at the open side of a plot (axes.labelled._across_open_plot) |
| stress-mpl-one-bar-right | the x line run on by the scale's tick at the right (axes.category_labels._mid_tick, axes.labelled._at_foot) |
| stress-mpl-one-bar-open-right | a white ground past the top tick is no bar (charts.bars) |
| stress-ggplot-facet-title-under-name | a line centred on the whole row of names is the axis title (text.labels) |
| stress-ggplot-labels-alone | a column and a row of numbers with points in their corner (axes.bare_labels) |
| stress-base-r-labels-alone | the same, the y scale found by its dots (axes.bare_labels) |
| stress-mpl-dates-outer | axes.bare_labels.detect_ground_label_axes: scales on the sides of a white ground, lent across a grid |
| stress-gnuplot-tiny-powers | normalise.outlined_text.digits: the letter x before 10 and an exponent (_LETTER_X) |
| stress-octave-legend-wide | names split over a legend's lines; dots half under its box are markers |
| stress-mpl-ps-long-bars | charts.errbars: a long bar centred on its marker, clear of the plot's edges |
| stress-gg-heat-twice | axes.numbers_as_names.detect_tile_column_names; graphs.lattice._drawn_again |
| stress-gnuplot-key-each | naming.legend.repeated.corner_keys: the keys, not points level with the names |
| stress-mpl-violins-headings | charts.violin_outlines |
| stress-gg-steep-band | charts.lines.outlined._band_sides: a band is no line's outline |
| stress-gg-ticks-touching | text.tick_labels: a step next to nothing sets no spacing |
| stress-wk-titled-one-bar | graphs.lattice._TABLE: panels with titles of their own |
| stress-gg-number-legend-row | text.boxed_legends.row_number_legends |
| stress-octave-hist-3x3 | charts.bars: a white outline's sides drawn as slivers |
| stress-mpl-3x3-turned | line pieces and scales of a dense grid |
| stress-gg-cut-names | graphs.lattice_pairs._same_or_cut, _bare_strips; axes.segments._packed_bars |
| stress-wk-hist-no-axes | axes.bare_labels.detect_ground_label_axes |
| stress-gg-second-scale | axes.second_scales.detect_second_scales |
| stress-seaborn-dash-strokes | charts.lines.stroked: _line_by_line, _corner_between, _corners_only; axes.segments._dashed_lines; marks.dashes |
| stress-wk-plot-over-names | normalise.outlined_text._cut_by; axes.segments._plus_mark |
| stress-gg-free-number-names | axes.categories; charts.bars: thick white grid strokes |
| stress-gnuplot-heat-stack | axes and names of stacked heat maps |
| stress-pgf-names-log | axes.categories, normalise.words |
| stress-mpl-ring-six | normalise.outlined_text: the e of Latin Modern, a 6 like a ring in a column of digits |
| stress-mpl-ring-six-row | normalise.outlined_text.words._digit_columns |
| stress-gg-heat-names-under | graphs.lattice._slanted_depth; axes.segments: blocks ruled dot by dot |
| stress-gg-one-violin-each | graphs.facets (at_right); text.labels: a name's second line under one name |
| stress-mpl-ps-spikes | charts of thin upright strokes |
| stress-pgf-boxed-numbers | text.boxed_legends.boxed_number_legends; axes.ticks._spines_across |
| stress-wk-twelve-scales | axes.build: an odd label of another axis's, on_lines_between, _not_over_strip |
| stress-gg-area-stack | axes.tick_labels._not_over_strip; charts.areas._padded_by_thirds |
| stress-wk-tiny-digits | normalise.outlined_text.digits: small digits with curves read (_MIN_DIGIT) |
| stress-gg-star-bars | charts.errbars: narrow caps past a marker of strokes |
| stress-gg-one-bar-years | axes.lone_names._one_bar_sides; graphs.lattice._one_name_each |
| stress-wk-split-text-turned | stages.setup.page_turn: lines of text are no names; axes.tick_labels._label_gap by the near edges |
| stress-gg-flat-box | charts.boxes: a flat box's median (_FLAT_MEDIAN) |
| stress-octave-rect-grid | charts.bar_rules.rect_grid |
| stress-mpl-inset-5000 | axes.segments: a long chain's steep pieces are no axis lines (_CURVE_SEGS) |
| stress-mpl-range-names | axes.segments._packed_bars: bars a little apart are no ticks |
| stress-gg-two-scales-3x3 | axes.second_scales, graphs.twins.twin_rows, axes.labelled._ruled_for_below |
| stress-pgf-times-ten | axes.logs: two labels of one value; normalise.words: an unsigned exponent as large as its ten |
| stress-gnuplot-ps-turned | axes.second_scales._across_rows; stages.setup.page_turn: numbers alone, minus signs apart |
| stress-gg-errbars-over | stages.setup.page_turn: texts upside down and down the page only; axes.group_tools.crossed_samples; normalise.fill_stroke._bars_through |
| stress-mpl-ps-tiny-heat | charts.heat_tiles._cells: a scale of no number; axes.tick_labels.every_few_named; text.label_pieces._own_scale |
| stress-octave-square-dots | normalise.dotted_rules |
| stress-asy-times-ten | normalise.outlined_text.letters.times_tens |
| stress-excel-hbar-ticks | charts.bar_rules.is_tick; stages.setup.page_turn: a dozen numbers down the page |
| stress-excel-area-turned | stages.setup.page_turn: numbers and unread names one way |
| stress-r-tikz-notches | charts.boxes._NOTCH_CENTRE_PT |
| stress-pstricks-twice | normalise.stage._drop_repeated_texts: markers set as glyphs |
| stress-mpl-many-boxes | axes.bare_labels._drawn |
| stress-rl-hbar-intervals | normalise.stage: boxed_letters |
| stress-mpl-heat-intervals | normalise.outlined_text.slanted._interval; text.tick_labels._MID_FAR_NEARER; nameless panels numbered |
| stress-r-svg-one-point-five | normalise.outlined_text.letters: 1 and .5 |
| stress-r-line-behind-legend | charts.lines.stroked: a line behind a box |
| stress-r-errbars-behind-legend | charts.legend_blocks (symbols alike in a frame) |
| stress-gnuplot-crosses-errbars | charts.marker_charts |
| stress-mpl-zero-bars | charts.bar_rules: zero_bars |
| stress-seaborn-constant-boxes | charts.boxes: constant_boxes |
| stress-mpl-titled-grid | graphs.lattice: a full titled grid |
| stress-r-grid-two-by-six | graphs.panel_names: complete_titles |
| stress-mpl-comma-grid | graphs.lattice: a full titled grid |
| stress-svg-one-bar | axes.lone_names |
| stress-gnuplot-one-lying-bar | axes.lone_names |
| stress-seaborn-one-violin-grid | axes.lone_names: a violin; graphs.lattice |
| stress-gg-svg-inset-legend | naming.legend.page: corner keys |
| stress-gg-tikz-inset-legend | naming.legend: line keys |
| stress-octave-grid-bars | charts.bars |
| stress-r-log-lying-bars | charts.bars: _log_side |
| stress-gnuplot-constant-lines | charts.expected_lines |
| stress-gnuplot-number-names | naming.legend.repeated: numeric names |
| stress-tikz-black-dots | charts.legend_blocks (symbols alike in a frame) |
| stress-gnuplot-latex-keys | naming.legend.repeated: corner_keys |
| stress-gnuplot-point-by-key | charts.legend_blocks (symbols alike in a frame) |
| stress-lattice-constant-boxes | charts.boxes: constant_boxes |
| stress-tikz-constant-boxes | charts.boxes: constant_boxes |
| stress-gg-svg-log-bars | charts.bars: log bars |
| stress-r-days-no-year | text.label_values: _named_month_days |
| stress-r-legend-over-labels | axes.checks: _labels_in_frame |
| stress-r-ps-one-lying-bar | axes.line_ends: _one_category |
| stress-octave-touching-bars | normalise.skyline: _run_together |
| stress-wk-open-circles | producers: merge_invisible_copies |
| stress-hidden-copies | producers: merge_invisible_copies |
| stress-polar-axes | graphs.radial: drop_covered_graphs; graphs.radial_rows: _data_lines |
| stress-type3-plus | read.font_shapes: type3_shape_char, _shape_of |
| stress-cid-plus | read.font_shapes: shape_char, _shape_of |
| stress-boxes-without-boxes | charts.boxes: boxless_boxes |
| stress-flat-violins | charts.violin_outlines: _flat_violins |
| stress-thin-plot | graphs.nongraphs: _points_along |
| stress-size-key | graphs.nongraphs: _two_label_sliver |
| stress-cross-halo | marks.filters.drawn: halo of strokes |
| stress-long-names-cut | normalise.occlusion: _cut_names |
| stress-minor-row | text.shared_labels: _without_minor_rows |
| stress-clipped-ends | marks.filters.drawn: drop_canvas_ends |
| stress-two-label-log | axes.logs: _minor_row_logs |
| stress-few-tick-log | axes.logs: _minor_row_logs, five ticks |
| stress-lattice-one-box | axes.lone_names: _one_shapes |
| stress-four-line-frame | axes.lone_names: _ruled_box |
| stress-boxen-numbered | charts.letters |
| stress-dot-grid | normalise.dotted_rules: dotted_rules |
| dot-row-squares | normalise.dotted_rules._rectangle, _beside |
| dot-row-triangles | normalise.dotted_rules._rectangle, _beside |
| stress-foot-line-bars | charts.bars |
| stress-open-arrow | charts.lines.stroked: _open_heads |
| stress-white-key | charts.bars: _key_grounds |
| stress-corner-plus | marks.filters.placed: drop_corner_ticks |
| stress-same-spot-bars | charts.errbars: lone_capped_bars |
| stress-grid-only-steps | charts.stems |
| stress-twin-dates | axes.tick_names: names_scale, dates |
| stress-titles-between-rows | axes.category_labels: _column_foot |
| stress-grid-right-scale | axes.lone_names: _ruled_box, whiskers |
| stress-word-by-word-name | axes.lone_names, text.label_lines: joined_word_runs |
| stress-top-axis-titles | graphs.lattice._TABLE |
| stress-one-note-each | graphs.lattice._TABLE |
| stress-r-range-boxes | parse.RANGES_RE; normalise.words.split_numbers |
| stress-pgf-two-number-grounds | axes.bare_labels._two_labels |
| stress-gg-level-areas | charts.areas._without_padding |
| stress-pgf-long-line-names | charts.assemble._name_slope_lines |
| stress-gg-clipped-colour-bars | read.interpreter._crop_strip |
| stress-pgf-corner-by-key | stages.naming._page_legend |
| stress-seaborn-names-on-ground | axes.bare_labels.detect_ground_label_axes |
| stress-pgf-hatched-tiles | parts._hatch_tiles |
| stress-mpl-3x3-one-note | graphs.lattice._TABLE |
| stress-mpl-symlog-grid | graphs.lattice_pairs._values; graphs.lattice._TABLE |
| stress-mpl-heat-tall-bar | axes.labelled._on_loan |
| stress-mpl-two-line-rows | text.label_lines |
| stress-mpl-one-two-line-name | text.label_lines |
| stress-gg-arrows-ticks-in | axes.frame_panels |
| stress-r-spikes-ticks-in | charts.stems |
| stress-gg-names-touching | normalise.words.split_even_rows |
| stress-mpl-titles-below | graphs.lattice.find_lattices |
| stress-gg-bare-band | axes.bare_labels |
| stress-mpl-heat-rows-clipped | parts._tile_blocks |
| stress-gnuplot-ring-halos | marks.filters.drawn.drop_marker_halos |
| stress-gnuplot-dot-halos | marks.filters.drawn.drop_marker_halos |
| stress-r-d050000l | read.fonts |
| stress-r-grid-no-ticks | axes.labelled._hung_outside |
| stress-r-errbars-grid | axes.labelled._whose_labels |
| stress-pstricks-diamonds | producers.recorded.PSTRICKS_DOT_SYMBOLS |
| stress-wk-rings-ghostscript | producers.merge_invisible_copies |
| stress-octave-ground-bars | charts.bars |
| digits-lost | graphs.unread.misread_scales |
| stress-gg-bare-strips-side | graphs.lattice._TABLE |
| stress-symlog-one-sided | funcscales: _zero_as_drawn |
| stress-lone-box-ruled | axes.lone_names: _BOX_THICK_FRAC |
| stress-lone-bar-ruled | axes.lone_names: _BAR_NAME_FAR_EMS |
| stress-lone-bar-upright | axes.lone_names: _upright_line |
| stress-twin-corner-ticks | graphs.twins: twin_proposals |
| stress-tex-words-hbar | text.label_lines: joined_word_runs |
| mpl-symlog-one-side | funcscales: _symlog_few |
| Fuchs_PhD-121 | normalise.outlined_text.letters: _slants, _on_line |
| 3368089.3417046-005 | normalise.outlined_text.letters: _on_line |
| 2000_005_001_13754-022 | normalise.outlined_text.letters: _on_line |
| BYTE-Printers-1993-11-018 | read.code_map |
| Beyond_Good_and_Evil-025 | read.fonts.glyph_outline (the font's outlines kept) |
| BYTE-Printers-1993-11-001 | read.fonts.glyph_outline (the font's outlines kept) |
| 2023-78840-001-010 | graphs.panel_names; page of a JPEG and four plots |
| 460-282 | graphs.panel_names |
| 61676858-107 | graphs.panel_names; charts.lines |
| 2607.25361v1-005 | charts.assemble._lines_round_areas |
| embeddedsystems-study-181105_en-136 | parse._money; axes.nested_names._groups_under |
| Maj-Petr_PhD-084 | axes.logs; charts.bars |
| cellBiologyByTheNumbersJuly2015-174 | charts.lines.stroked |
| AER-2022-0522_app-094 | graphs.panel_names; axes: whole numbers as names |
| ArianeWuerbach-Phd-240 | stages.turned_parts; graphs.panel_names |
| 2609.12708v2-024 | read.images.read_image (4 bits); charts.heat_tiles |
| Derex_etal_NatHumBeh_2019-004 | charts.colourbar._parted; graphs.panel_names._letters_beside; charts.marker_charts._bars_under_dots |
| 120875-008 | naming.legend.blocks (lines solid and dashed name the markers on them) |
| tacl_a_00596-012 | text.captions.CaptionHead (typeguard); charts.errbars |
| 16016-061 | graphs.nongraphs._labels_in_number_column (a cell of the column taken for a category's name) |
| 2001.10488v4-126 | charts.violin_outlines._violin_profile (mirrored both ways); graphs.panel_names.same_place |
| 2017-sqj-024 | charts.bar_rules.printed_zeros; naming.legend.namer._figure_series_uncached; text.titles._on_chart_middle; graphs.lattice (legend words no descriptions) |
| 2605.17119v1-008 | normalise.shades; charts.early_legends; graphs.nongraphs._strung_over_panels |
| 2303.07071-007 | axes.checks._described_only |
| BehavioralNetworkScience-298 (taken out of the suite, 2026-12-29: its size) | marks.filters.placed._caption_heads, _caption_line |
| ESEUR-227 | graphs.scatter_matrix; charts.boxes._notched_from; text.captions._other_size |
| 460-196 | graphs.scatter_matrix (panels of font markers) |
| zheng-phd-095 | read as it was |
| zheng-phd-097 | graphs.panel_names.same_place (titles repeated down a column; a repeated description names no row); lattice_pairs.panel_places |
| yang2010-002 | normalise.outlined_text.letters.variable_values: a drawn letter before "=" set as text |
| ArianeWuerbach-Phd-241 | graphs.lattice (a last row short of panels); axes.checks._shadowed (a two-label axis whose labels are a stronger one's) |
| CanariesintheCoalMine_Nov25-029 | graphs.panel_names (runs named by sub-captions); axes.tick_labels._of_one_size |
| IWPD2017-006 | graphs.panel_names.same_place under the panels |
| Story_Points_Changes_in_Agile-050 | axes.free_space.detect_low_strip_rows; charts.boxes.boxes_in_order; graphs.lattice._captioned_rows |
| Vul_management_Linux_distrib-025 | graphs.lattice._main_panels |
| libprobe-ease-25-009 | axes.added; charts.bar_rules.even_row; graphs.twin_axes._labelled_scales; naming.legend.page.described_plots |
| pellegrin2021-042 | charts.bar_rules.uncut_ends; normalise.outlined_text.letters (Greek letters, an index, bracketed letters) |
| tawosi2022esem-009 | axes.numbers_as_names._uneven_steps |
| tbc-146 | graphs.lattice._insets; marks.filters.drawn._without_middles |
| 2000_005_001_13754-038 | charts.lines.outlined._thin_piece; model.axes_of |
| 2000_005_001_13754-039 | charts.lines.outlined._ribbon |
| Maj-Petr_PhD-154 | funcscales._pseudo_log; normalise.milli; normalise.copies.keys_drawn_once; charts.bars._seen_through; graphs.pairing._on_ground; text.captions.in_paragraph |
| WorkFragDevInteractiondata-019 | graphs.nongraphs._strung_over_panels |
| 2607.13438v1-005 | naming.legend.blocks.name_from_blocks; charts.legend_blocks |
| 2607.13438v1-007 | naming.legend.blocks.name_from_blocks; charts.legend_blocks; graphs.panel_names.same_place |
| 2609.02753v3-015 | naming.legend.blocks.name_from_blocks; charts.legend_blocks |
| 2610.13704v1-008 | naming.legend.blocks.name_from_blocks; charts.legend_blocks |
| 2610.13708v1-010 | naming.legend.blocks.name_from_blocks; charts.legend_blocks |
| 2610.13809v1-010 | naming.legend.blocks.name_from_blocks; charts.legend_blocks |
| 2610.25546v1-003 | naming.legend.blocks.name_from_blocks; charts.legend_blocks |
| 2610.25798v1-013 | naming.legend.blocks.name_from_blocks; charts.legend_blocks |
| stress-tiny-panels-unread-keys | stages.naming._block_names (a key with no readable name) |
| stress-inset-legend-over | naming.legend.blocks.name_from_blocks (a legend's twin) |
| stress-inset-legend-over-scales | graphs.twin_axes.twin_axes (names given by whole legends) |
| stress-mpl-group-zeros | charts.bar_rules.zero_bars (groups) |
| stress-lo-every-other-name | axes.unnamed |
| stress-lo-twice-size | axes.group_tools.interior_side |
| stress-baser-heat-names-left-out | axes.unnamed |
| stress-gg-heat-name-of-sibling | axes.unnamed |
| stress-gnuplot-plus-short-bar | marks.symbols.match_crossing_strokes |
| stress-baser-star-line | marks.stroke_markers |
| stress-mpl-small-palette | read.document._mend_predictor |
| stress-gg-facets-no-ticks | axes.labelled._rival_line |
| stress-mpl-violins-log | charts.violins._plain_violins |
| stress-mpl-floating-and-foot | charts.bar_ranges.floating_columns |
| stress-pgf-slanted-bin-numbers | axes.labelled._names_of_scale |
| stress-mpl-dumbbell-big | charts.violin_outlines._round |
| stress-gg-violins-minimal | graphs.pairing.on_grid_lines, graphs.panel_names.same_place |
| stress-gg-dumbbell-minimal | graphs.pairing.on_grid_lines |
| stress-baser-bins-bare | axes.bare_bars._edge_numbers |
| stress-mpl-titles-left | stages.titles._flush_pair |
| stress-mpl-feet-no-ticks | producers.tick_figures.feet_shift |
| stress-pgf-bar-keys | stages.naming._page_legend |
| cellBiologyByTheNumbersJuly2015-154 | warnings |
| 3650212.3652114-012 | axes.group_tools.at_bar_ends |
| 2403.05812v1-008 | normalise.words._next_exponent_digit; stages.naming._drop_named_points; naming.datalabels (_LABEL_MAX_TICK) |
| WorkFragDevInteractiondata-015 | graphs.cell_tables._holds_curve; scales.axis_without_zero |
| Teaching-disciplined-softdev-012 | normalise.hatching; graphs.lattice._TABLE; charts.bar_rules (_TICK_START_PT) |
| Stated_Preference_Methods_Using_R-189 | axes.bar_feet._flat_end; text.titles._over_plots_alike; graphs.lattice (_LOW_GAP_PT) |
| monotonicity-026 | graphs.panel_headings.own_captions |
| I4R-DP107-120 | text.titles._over_frame_row; axes.legend_categories._bars_of_zero |
| Fuchs_PhD-046 | graphs.panel_headings.names_of_row_above; charts.line_naming (dashed trends) |
| Complex_networks_Principles_methods_apps-181 | graphs.panel_names.same_place (_LETTER_SAME_PT) |
| 460-149 | graphs.panel_headings.lines_over_rows |
| 3297663.3310314-007 | axes.nested_names; read.images (tile); graphs.panel_headings.caption_words; graphs.twin_axes._title_under |
| 2609.12708v2-033 | graphs.cell_tables._holds_bars; axes.tick_names._shares_of_bars |
| 2607.05188v1-008 | graphs.panel_headings.lines_over_rows; stages.titles.drop_title_marks; charts.expected_lines (lines only the legend names) |
| green-fuzzing-011 | graphs.lattice; charts.marker_charts._bars_under_dots; naming.legend.keys (COMPARISONS); naming.legend.page; axes.checks (_through_frames, _stray_names) |
| apiace-msr2024-apistic-007 (taken out of the suite, 2026-12-29: its size) | axes.label_rest; charts.violins._mark_ink; normalise.outlined_text.letters.take; charts.finance (_ONE_FOOT_PT) |
| Rodrigues_PhD-169 | normalise.occlusion.drop_text_halos; graphs.lattice._TABLE |
| zheng-phd-182 | charts.boxes (_capped_whisker, _less_medians); axes.tick_names._uneven_values |
| 2001.10488v4-225 | normalise.point_strokes |
| NameRecall22ICPC-006 | graphs.lattice._centred_rows; naming.line_styles |
| s10664-023-10339-2-019 | graphs.nongraphs._strung_over_panels; graphs.lattice._TABLE |
| Francis_Carver_Thesis-172 | axes.ticks._legend_samples |
| JSS2023_microservice_evolution-011 | axes.end_dates; axes.checks.merge_corner_labels; charts.areas._same_edge; graphs.lattice._TABLE; graphs.nongraphs._on_scale; naming.boxed_names; stages.titles._lettered_like_the_row |
| gg-huge-points | discs that are all a plot holds are points (marks.filters.placed._huge_discs) |
| gg-facets-lone-names | a row of strips names the categories (stages.titles._strip_spans); panel grounds are no boxes (charts.boxes._panel_grounds) |
| gg-violin-dodged-outlines | white violins take their outline's colour, and its key's name (charts.violin_outlines, naming.legend.namer) |
| gg-violin-number-blunt | violins drawn like one beside them, however blunt (charts.violin_outlines) |
| mpltest-symlog-few | symlog scales of five labels, the linear part of matplotlib's length (funcscales._symlog_few, _asinh_or_symlog) |
| mpltest-big-markers | markers over a tenth of the plot, all it has (marks.filters.placed.mark_big_series) |
| mpltest-fillstyles | markers drawn as two halves (normalise.fill_stroke.half_markers) |
| mpltest-box-nobox | box plots without boxes: the whiskers' inner ends are the quartiles (charts.boxes.boxless_boxes) |
| mpltest-bar-offset | floating bars on a number scale (charts.bar_rules.floating_numbered) |
| mpltest-barh-single | the same lying down; grid lines from the x axis line up are no row ticks (charts.assemble._row_ticks) |
| mpltest-bar-single | the one bar of a chart on two number scales (charts.bar_rules.lone_wide_bar) |
| mpl-combo-unread-y | a scatter plot with an unread axis: NA; three points give no graph |
| number-run | a damaged stream: a long run of numbers without an operator (read.tokenizer) |
| bad-stream, damaged, not-a-pdf, no-graph, many-shapes, zero-width-glyph, doubtful-axes | clean failures and "no graph" |
| mpl-middle-turned-numbers, mpl-middle-turned-names | slanted labels placed by their middles, no tick marks (axes.group_tools.middles_straighter) |
| ggplot-hung-numbers, ggplot-hung-names | slanted labels hung over the axis line (axes.group_tools.hung_over) |
| mpl-label-shift-on-end, mpl-label-shift-slanted, mpl-label-shift-other-font | producers.tick_figures.label_shift, profiles.Profile.slant_shift |
| bokeh-pixel-ticks | producers.tick_figures: scale_unc, _seen_off |
| pg2c-boxed-letters | normalise.stage._boxed_letters: the box's own glyph |
| pg2c-pattern-strokes | charts.finance.find_price_days: strokes sorted by place, one of no colour among them |
| pg2c-violins-dotted | normalise.outlined_text.letters._without_marks: solid dots are no full stops |
| pg2c-slow-bars | axes.category_labels.labels_beside: the plot boxes tested last |
| pg2c-slow-legends | axes.category_labels._within_reach; stages.symbols._flanked_by_letters |
| pg2c-turned-boxes, pg2c-turned-names, pg2c-turned-histograms, pg2c-turned-bands | stages.setup._odd_way: words down the page; eight numbers alone |
| pg2c-turned-names-up, pg2c-turned-lines-up | stages.setup._odd_way: words up the page, none level |
| 2401.02772-027 | normalise.outlined_text.letters._fonts_of_numbers: no word in the numbers' font, whose digits tell it; outlined_text.close.rows_way_up and axes.expected_values read the same label where the font is unknown |
