# pdfgraph2csv specification — Axes

Part of the specification; the contents are in [../SPECIFICATION.md](../SPECIFICATION.md).

## 9. Axes

### 9.1 Tick marks

* **Mirrored ticks among a second scale's**: when a tick group on a line
  makes no numeric axis with three labels and evenly spaced ticks, the
  ticks repeating (within 0.3 pt) those of an axis already found across the
  plot over the same span are set aside, if three or more repeat and three
  or more are left, and the rest are tried alone (RAPL_in_Action_Experiences-013's
  panel a: gnuplot draws the left scale's ticks on the right side too, among
  the right scale's 20 ... 80; two of them 2.6 pt apart, the labels could
  not be paired and a nominal axis was made). Panel b's mixed ticks fit at
  once and keep all their labels.
* Collect axis-aligned straight segments of stroked paths; also thin filled
  axis-aligned shapes (strokes converted to outlines, with butt, round or
  square ends) except minus-sign dashes. Merge collinear pieces into lines.
  A stroked piece drawn in a clip box counts only as far as it lies
  inside it (within 0.5 pt of its sides): 2604.20779v1-027's stacked
  areas start 54 pt left of the plot, clipped at its side, and their
  bottom edge had made the x axis line run out there.
  (Pieces are taken in runs of positions each within 0.05 pt of the
  run's first, then along the line: sorting by position rounded to 0.1 pt
  put 2310.07991-003's first axis line, 465.058, after the third's,
  465.041, and it vanished into it.)
* A group of ticks running from its axis line to another line as long and
  parallel (within 1 pt), with text inside three quarters of the cells
  between them, is a row of a ruled table, no axis (2604.07769v1-006's
  Table 2; not the letters set on a routing grid's points,
  fmcad-2016-proceedings-140).
* Numbers inside a heat map are cell values, never tick numbers.
* Two category names under the foot of a y axis fitted to three labels or
  more make a category axis on that line (a second look after the y axes
  found from labels alone): BEHROOZI_PhD-107, experimental_psychology-
  book-450, ISCME2019Zeinab-008. The two must stand on one row (within 0.6 of
  their size) in one size (within 25%); else the nearer alone names one
  category when centred on the line's middle within half its size
  (ggplot2's lone category: icsme22-007's violin, its title "Partially
  Correct Rules" under it, the subfigure caption below no category).  Three numbers or more read from outlines
  that fit no scale at a row of ticks are digits inside outlined names:
  the names are numbered (2355585.2355594-022's "[000]-O3 A B C." rows).
* An x axis line without ticks named in two rows (`axes/categories.
  grouped_category_ticks_axis`, tried when one row of names makes no
  axis): an inner row naming the categories, the same names in every
  group, and an outer row naming the groups, each name centred on its
  group (within 0.2 of the groups' spacing), the outer names evenly
  spaced; both rows within 4 label sizes of the line, on either side of
  it. The inner labels' centres are the categories, each named by both
  labels, the lower first (the user's rule): RankPseudo-RankIndependentObs-
  282's "P,M" ... "D4,F", M and F just above the line inside the plot.
  Such a label is read from both (`pieces`), and stands where they do: a
  row of labels inside the plot is not all of it (`checks._labels_inside`).
* Category labels along a y axis (turned a quarter, parallel to it) point
  at their tick with their middle (2604.07769v1-006's CP20B ... CP100B).
* Horizontal short open segments are candidate ticks of a y axis; vertical
  ones of an x axis.
* Group parallel segments with identical extent (lo, hi within
  max(0.05, min(0.1·L, 1)) pt); a group needs ≥ 2 distinct positions.
  A group whose length exceeds a quarter of its span is a set of **grid
  lines**: used only when an axis has no real ticks (plots without tick
  marks), and then only grid lines that start on the axis line. A grid's
  axis line runs at least 0.3 of the grid lines' length - or is a plot's
  frame side, shorter: where the grid lines start or end, holding three or
  more of them, from the first to the last within 1 pt
  (Energy-Efficient_GPU_AllocFreqMan-002's two stacked box plots, 227 pt
  wide and 49 pt high, their y labels in one column, made one axis of
  labels 99 ... 106, 70 ... 140, which is no scale). A group of
  long segments is a row of grid lines when they are longer than a quarter
  of the group's span or than three times their median spacing (one row
  of grid lines may run through several side-by-side panels, making the
  span large). When no
  axis line is found at either end of the grid lines (ggplot2's
  theme_minimal draws only major and minor grid lines: no ticks, no axis
  lines), or the line across them is not at their ends (the lowest minor
  grid line of the other direction, a few points in), the grid's own low
  end is the axis line: (first grid line, last grid line, low end) - or,
  for a category axis whose names all stand beyond the grid's high end,
  that end (2602.04824v1-010: the column names over its heat maps).
  Grid lines do not take labels that a stronger axis with no line of its
  own already reads (a colour bar's: 2602.04824v1-010's hidden grid at
  the heat maps' row middles took 1, 4 and 7 of the colour bar beyond
  its right end, not the row names at its left).
  Grid lines without labels (minor ones, a line at a mean) are harmless:
  the fit uses only labelled positions.
  Grid lines that are each the line of a labelled axis across (ends
  within 1 pt of theirs), or the side of a filled frame of their extent,
  a different frame each, one of them a labelled axis, are panels side by
  side and make no axis (2604.20779v1-029: four box plots' y axis lines,
  of one height, read as the grid of an x axis along the tops named by
  the titles; 2411.16433v1-050: three bar panels, a y scale on the first
  only).
* One group of identical ticks may belong to several axes (side-by-side
  panels): split it by the axis lines its ticks touch (an axis line must be
  at least 3 tick lengths long and span at least half the ticks). Keep the
  closest line for each set of ticks. For grid lines standing in for
  ticks, a set cut off by a line across them (not at their ends: no axis
  line) whose ticks all lie in another set cut off by a line is dropped:
  the vertical edges of 3485513-020's bars cut its grid of 0 … 1.5 (the
  tallest bar's edge spans it all, a lower one only 0, 0.5, which took
  the axis). Side-by-side panels' sets lie within the leftover set, which
  has no line, and stay. When the only line cutting a grid crosses it (a
  bar's side), the whole grid is the axis's, not the stretch along that
  line: 3674805.3686691-005's tallest bar, 51, stops short of the grid
  line at 60, and Peruma_PhD-096's upper chart's of 500 - both were left
  out with their labels.
* An axis line may be an edge of a stroked rectangle.
* **Background grids** (no tick marks, no axis lines: seaborn's darkgrid,
  ggplot2's grey theme). A filled axis-aligned rectangle in a light, not
  white, colour (every component ≥ 0.75), at least 40 pt each way, with
  two or more lines running right across it (white grid lines), gives
  its four edges as axis lines; the grid lines then stand in for ticks
  (they start on those lines). A background tiled with ≥ 4 blocks of one
  light colour covering ≥ 80% of their union, separated by thin gaps
  (≤ 8 pt and ≤ 15% of the blocks beside them), gives a grid line through
  the middle of each gap, across the whole union, and the union's edges as
  axis lines - unless two or more of the blocks are boxes that drawing is
  clipped to (within 0.5 pt): those are plots side by side, each on its own
  background (2411.16433v1-066's six scatter plots, 5.5 pt apart, their y
  labels in the gaps).
* A tick may be drawn as a closed subpath of one line, out and back
  (reportlab's SVG ticks "M x y L x y Z", drawn by cairo as "m l h S":
  the user's reportlab-svg-rsvg-sigdigits had no ticks, its labels standing
  in for them, 3 digits).
* A tick may be drawn as a tiny closed rectangle that is stroked (and maybe
  also filled), as InDesign does (0.3 × 1.5 pt): a thin rectangle up to
  12 pt long counts as its centre line, and its edges are not lines (the
  tips of a row of such ticks would join into a false axis line). The same
  tick filled and then outlined gives two copies: positions closer than
  0.05 pt are one tick.
* **Labels at the frame corners**: boxed plots often put the first and last
  labels at the ends of the axis line without a tick there. When the ticks
  are evenly spaced (within 2%) and an end of the axis line lies one
  spacing (within 3%) beyond the outer tick, try that end as a tick too;
  keep it only if more labels then fit, and (unless the ticks alone fit
  fewer than 3) the fit is no worse than 3 × its residual + 1e-4 — an axis
  starting before its first value puts a label near the line's end that is
  not at it. Not for pieces of a frame line split at lattice panel borders.
* **Frame sides as axes**: a frame side starting at the end of a found axis
  (a right-hand scale) may have only one tick of its own, its other labels
  sitting at the corners. Try it with its two ends plus the ticks touching
  it as tick positions; it needs ≥ 3 fitting numeric labels, and when it
  fails it is not recorded as a bare axis (section 10).
* An axis placed by its labels alone (no tick marks) whose labels all lie
  inside its plot is dropped: they are a legend's numbers by the frame
  (10.5445IR1000121285-038: V_DS 0.4 ... 1 by each panel's right side read
  as a right y axis, with a warning of a scale on both sides). So is an
  axis fitted to two labels whose line runs within 2 pt of an axis fitted
  to three or more, along 80% of its stretch, with its labels on the far
  side of that axis's line from its own (that page's panel (f): the legend's
  "0.2" and "1" read for an x axis on the 10^-11 grid line, splitting the
  panel in two).
* **Labels as ticks**: an axis line with no ticks at all (Excel's category
  axis of a line chart: labels 1, 101, ... 1001; ggplot2 with axis.ticks
  blank: 0.00 ... 1.00, or only 4, 8, 12 on a 1..15 axis). Tried for that
  frame side, and then for every line of 30 pt or more that carries no
  axis, or only one fitted with two labels (the frame's side lines taken
  for two "ticks"): a row of at least three numbers beside it, not labels
  of another axis, within its span, at most 2 label sizes away, on one
  side, one baseline (x) or one edge (y), evenly spaced (within 5%) with
  values in equal steps, gives the tick positions: the label centres. A
  horizontal label is centred by its advance width: for a label drawn as
  outlines (only the ink box known) the advance box is estimated from
  Helvetica / Arial digit metrics ("1" has its ink well right of its
  middle; uncorrected, 4 / 8 / 12 put every point 0.03 too high). Label
  positions are less exact than ticks: vertical centring differs between
  programs. Labels claimed by an axis fitted to only two of them do not
  stop a line from using them (the nearer axis line takes them later,
  section 10.0): cheyette2024limited-011's error-bar caps in panel (c)
  read as ticks reached panel (d)'s y labels 0, 1, 2, 36 pt away. Two
  labels do when the line meets, at one end, an axis of the other
  direction fitted to three or more: a plot's corner (that page's panel
  (a): y labels 40% and 60% only, under an x axis 40% ... 80%; the user
  confirmed no graph there has tick marks). An axis without a line whose
  "ticks" run through its own labels (the minus signs of -4 ... -1 drawn as
  separate dashes, panel (c)) is no axis; it is dropped before this rule
  is tried.
  Category labels (words) work alike: a row of three or more, evenly
  spaced, within 4 label sizes, their centres the positions. Labels
  between the line and a longer line on their far side, as near them
  (within half a label size more) and spanning them all, are that line's
  when this line is the side of a filled box (rounded corners allowed)
  with words in it, facing the labels: a legend's frame under them
  (2411.16433v1-050's panel B, its labels between the frame's foot and
  the top of the legend box below). Beside a
  plot that has a numeric y axis (a box of numeric x and y axes, the line
  one of its vertical sides), words each level (within one label size)
  with a text inside the plot, in the third nearest that side, are a note
  set beside it, no axis (Memory systems_cacheDRAMdisk-602's "tRC = 60
  ns", "8B wide channel", "Burst Length = 8" beside the right side, no
  tick marks, level with the legend lines inside, made a nominal right
  axis and a second scale). A horizontal bar chart's names may be level
  with value labels in its bars, but there the y axis is the category
  axis, so the rule does not apply. Labels
  slanted to an x axis (not upright, not level) point at their category
  with the end nearest the line: the middle of that end (0.35 em up from
  the baseline end), within one font size of the line's span; their ends
  wander with their last letters (0.36 to 1.06 pt in 3485513-020, 60°),
  so evenly spaced positions are fitted to them (least squares on their
  order), each within 15% of a step of its place; slanted boxes overlap,
  so they are not joined as pieces of one word. The row is also read by
  the labels' middles (its own span test and order), and the middles taken
  when a grid fitted to them is three times straighter than one fitted to
  the ends, these over 0.1 of a size off it, or when they make as even a
  row of more labels (mpl-middle-turned-names, 45°). Read so, a label may
  reach over the line, its middle 0.3 of a size beyond it or more
  (ggplot2 hangs turned labels by the middle of their upper edge:
  ggplot-hung-names; in its grey the middle of that edge is the place,
  as the upper corner is for its ends). Slanted numbers on a line without tick marks are
  placed by the same choice (mpl-middle-turned-numbers: 2.5% of the axis
  off by their ends). Labels all of one length keep their ends. When the
  ends fit no such grid, the middles of the names' boxes are tried (matplotlib's
  `ha="center"` turns names about their middles: 2604.20779v1-027's
  "Expert Nitpicker" ... "Mind Changer", 30°); their row is then judged by
  their nearer edges as well as their middles (the middles hang as deep as
  the names are long: its short "Other"). A word that reads as a
  quantity with a unit ("2mm", a benchmark's name) is a category among
  words.
  A row of four or more level numbers beside a tickless x axis line (within
  2 label sizes, one baseline, within its span) that rise along it but fit
  no linear or log scale names categories, at their centres
  (Memory_systems_cacheDRAMdisk-051's PERL chart: bandwidths 0.1, 0.2, 0.4
  ... 25.6, each centred under its set of bar groups). Numbers turned a
  quarter turn count too, all of the row turned alike, their ends nearest
  the line level (2605.17119v1-005's size bins 8, 16 ... 4096 under its
  bars, set upwards). Several numbers set
  as one string ("12.8 25.6") are offered as one category label each.
* A long frame line shared by a column of lattice panels is split at the
  perpendicular panel borders that cross it away from any tick.
* So is an axis line whose labelled ticks all lie in one of the panels it
  runs along, even when it reads as one axis (R lattice's alternating
  axes, ArianeWuerbach-Phd-064: the Female panel's x axis at the bottom,
  the Male panel's at the top, each line across both): it ends at the
  panel border beyond its labelled ticks (a long frame line ending on it
  away from any tick, 40% or more of the longest such) - only when the
  ticks beyond repeat the labelled ones without labels (three or more,
  spaced alike); they are a bare axis. A short end beyond such a border
  (8% of the line or less) with no tick and a text in it is a strip, the
  panel's title box ("Female"): the axis ends below it, and the strip's
  text is the graph's title. The right panel then borrows
  the left panel's y scale through its unlabelled ticks on the right edge
  (section 10, borrowed axes): two graphs, not one graph with a second x
  scale.

- The line samples of a legend, level and spaced like ticks, are no ticks,
  pale ones included (`ticks._legend_samples`, Francis_Carver_Thesis-172:
  its twelve names became the categories of a second graph).
- A category axis whose names all are unread and whose line runs through
  two plot frames or more is made of pieces of the plots' own marks, no
  axis (`checks._through_frames`, green-fuzzing-011).

### 9.2 Labels

* **Categories named by a legend** (2408.10327v1-008: survey bar charts
  drawn with no axis lines, only grid lines and numbers up the side, each
  bar a colour of its own named by the legend under its chart): for a y
  axis with a linear scale and no x axis on its zero line, the filled
  rectangles standing on the grid line there (within 0.75 pt, taller than
  0.1 pt, narrower than half the grid) are the bars, two or more in
  different colours. Each must match a legend entry: a filled square of
  its colour no larger than two font sizes, below the zero line within
  80 pt, starting no more than a quarter of the chart's width to its
  side, with words level with it starting within 1.5 font sizes to its
  right (an entry's words no more than a font size apart). Of the
  entries of a colour, the one lying most under the chart wins, then the
  nearest below (charts side by side share colours). The zero line
  becomes a category x axis (detector `legend_categories`, after
  `tickless`), a category at each bar's middle named by its entry; each
  bar's series is its category's name. Squares outside the plot in the
  bars' colours are their legend's keys and do not stop the bars being
  read, and a square drawn by a bar's own path is that bar.
  The legend's squares may be as large as 2.2 font sizes (matplotlib's
  patches, two font sizes long, are drawn just over: 2604.20779v1-029).
  Box plots are named the same way (2604.20779v1-029: four box plots side
  by side, no x labels, one legend under the row): the x axis is the
  frame line at the y axis's foot, starting at it; the boxes are the
  filled rectangles over it within its width, each of its own colour,
  each with a whisker (a vertical stroke at its middle leaving its top or
  bottom, within 0.75 pt); the legend squares are sought within the width
  of the row of charts whose y axes have the same extent (within 1 pt).
  The legend may stand beside the chart instead (boxer 28: two bars, the
  legend left of the y axis title, each name two lines left of its
  swatch): a filled box of the bar's colour left of the y axis or right
  of the bars, within the y axis's height, no larger than twice the bar's
  width, with lines of words level with it (their middles within its
  height, 0.6 font sizes slack) ending (or starting) within 1.5 font
  sizes of it, no more than 1.6 font sizes apart, read top to bottom as
  one name. Two bars are enough, and the line may be shorter than 30 pt.
  An axis named so is kept whatever side of its line the legend stands on
  (its names are no labels beside the line).
* **Categories at the feet of bars** (boxer 16, 25, 29 and 45: R's
  barplot() and Excel charts drawn with no x axis line; boxer 1, 3 and
  31: two categories): for a y axis with a linear scale whose zero level
  lies on it, and no x axis at that level, the filled rectangles standing
  on it to its right (within 0.75 pt) are the bars: one chart's run, gaps
  under four bar widths, the first no further from the axis than the run
  is wide, none wider than half the run, two or more taller than 0.1 pt
  (bars of height 0 count for the run). A box over the middles of two
  others or more is the plot's background, and layers of one bar (fill,
  frame, outline: sides within 1 pt) count as one. A line along their
  feet, from the y axis to the last bar, is the x axis; its labels are
  read as on a drawn line without ticks: category labels, numbers that
  fit no scale, or evenly spaced numbers. Where the bars stand in groups
  of two or more side by side (touching, gaps under a quarter of a bar's
  width, over half the groups), numbers under them are the groups'
  names (boxer 25's 10, 20 ... 100). Failing three labels, two do when
  each stands over a part of the bars (parted at the widest gap between
  their middles), within its span. Failing that, unread names (outlines)
  under every group of bars, the nearest glyph within 1.5 font sizes of
  the feet and within a font size of the group's span, and none
  elsewhere, make one category each at the group's middle, numbered #1,
  #2 ... (boxer 22's slanted species names, an outline each). Detector
  `bar_feet`, after `legend_categories`.
* **Two durations in different units** ("2 d", "8 w": boxer 31) on an
  axis of two labels are no scale of two points but two category names.
* **Bar charts drawn with bars and labels only** (2028-36058-001-007:
  ggplot's 40 stacked bars of stereotype valence, no axis lines, ticks
  or grid, the percentages under them and the group names to their left,
  all text outlined): three or more rows of filled rectangles as thick
  as each other (within 10%), set close (gaps under half their
  thickness), each row starting at one x (within 0.5 pt), make the
  bars' feet. A row of three or more numbers under the lowest row
  (within 3 label sizes), one centred on the feet (within half a size),
  is the x axis, along the bars' bottom from the feet to the farthest
  bar end (rectangles as thick as the bars only: not the minus signs
  and 1s of numbers beside them) or number; the feet are a category y
  axis named by the labels to their left (detector `bare_bars`, after
  `legend_categories`). Not where an axis already runs along the bars.
  Names that cannot be read are numbered #1 ... #40 from the top. Three or
  more of the numbers must fit the scale (1408.3821v2-005's drawing of
  wire stacks, "130nm", "90nm" ... under its layers, fits two: no graph).
* **Icons of diagrams** (2308.00088v1-005: a photodetector, a diode's
  triangle in a rounded box, in a diagram under a spectrum): a shape
  outside every graph inside a closed box 1.5 to 6 times its size across
  that holds no text and more drawing than the shape (the diode's bar),
  with no text level with the box within a box width beside it (a legend
  key's box has its label there), is part of an icon, no data point (rule
  `drop_diagram_icons`, the last of the graph rules). The triangle, the
  only marker nearest the spectrum, hid its curve.
* **Category brackets** (emse-20-perf-bugs-033: survival times with the
  x axis above each plot): no y axis line and no tick marks; each category
  is a group of rows marked by a bracket, an upright stroke with a short
  tick at either end pointing into the plot, its name in two or three
  lines beside it. Two or more brackets in a column (within 0.6 pt), their
  ticks of one length (within 10%, under 0.6 of the bracket's height),
  meeting its ends within 0.6 pt, no tick between its ends (R's axis
  lines run from the first tick to the last, ticks between), the ticks'
  far ends free (the sides of a frame meet there: ArianeWuerbach-Phd-219's
  narrow trace plots), and on no line that already carries a scale, make
  a category axis (detector `brackets`, after `panels`): the words (no
  numbers) ending within 3 font sizes of
  the bracket, centred within its span, are its name, read line by line
  from the top and joined by spaces; names in one bracket set more than a
  font size apart are separate categories (one bracket round both "bugs
  (unrelated to perf.)" groups), each at the middle of its lines. A column
  of brackets through plots one above another is parted where an x axis
  runs between two brackets. Axes found before on that line (two bracket
  ends and two words taken for ticks and names) give way.
* A category axis with one name at every tick is no axis (categories
  differ): Seongmin-PhD-036's "W-ORBS" under each of two charts, at the
  feet of their left y axes taken for ticks.
* Between two neighbouring y axes that face each other - lines, numeric
  scales, the left one labelled on its left and the right one on its
  right, starting at one height (within 1 pt) - with no x axis there, the
  stretch between their feet is an x axis line without ticks, and the
  category labels under it (slanted ones by their end nearest it) are its
  categories (Seongmin-PhD-036: R barplot()s with axis(2) and axis(4)
  only).
* A category label stands next to its axis line: a label set more than 2
  font sizes off the line with a word between them is left out - a word,
  not a number, of another size (by over 25%: a heading, not another row
  of labels as 2411.16433v1-066's two rows of names), overlapping it along
  the axis, and not another line of the same label (which overlaps it by
  half the narrower's width or more); unread outlined names are not
  judged (2406.11717v3-011's table cells above the left plot, beyond its
  title "Bypass score", made categories of its top grid line).
* An axis title in the labels' own font, under a row of four or more
  category labels at one level (their gaps to the line within half a font
  size, second lines of labels apart), a line further off than all of
  them and over none of them, is no category (boxer 15: "Colour" under
  white, black, red and yellow, between two of them, broke the even
  spacing; boxer 45: "Particle diameter").
* A name with a small filled box (1 to 20 pt) just before it, ending
  within a font size of its start, at its height and at most 2.5 font
  sizes tall, is a legend entry: no category label of a line without
  ticks (2003.04755v1-024's Java ... Ruby, keyed by swatches beside the
  plot's right side, made a category y axis there).
* A category axis over half of whose labels stand inside the plot box of
  another graph (an x axis and a y axis with a scale meeting at its lower
  left corner, within 1 pt) that does not hold the axis's line is dropped,
  its ticks kept as a bare axis (which may share another graph's scale):
  the words in that graph's bars, reached by the grid lines of the panel
  beside it (2401.16228v1-004's right panel took "missing", "29.3%",
  "newline" ... from the left panel's stacked bars).
* A y axis's category labels may be set flush left: three or more labels
  left of the line whose left edges agree within 1 pt, evenly spaced, one
  of them within 4 text sizes of the line, count however far the others
  end from it (up to 25 sizes), one name per line (not joined as the
  lines of two-line labels), each matched at the column's distance
  (2020.01.30.927558.full-026: model names, "IIAB, ε=|Δ|" ending 35 pt
  short of the axis).
* Category names of two lines are joined (a name that reads as a
  quantity, "10 year" over "olds", is still a name:
  argumentative_theory-predictions_evidence-007; 2602.04824v1-010: seaborn's
  "Strongly" over "Disagree" above and beside its heat maps): a label
  line of the same size (within 10%) that no category took, under 0.6
  of a font size from a paired name, alone on its line (no word level
  with it a size away: 2408.10327v1-008's legend lines), and - for an x
  axis - centred on the name (within half a size) or flush with it (its
  left or right edge level within 0.1 size: SoftwareCostEstMetricsManual-
  DefenseSystems-103's pgfplots "Ground" over "Site") on the far side
  from the axis line, or - for a y axis - above or below it, its edge on the
  axis side level with the name's, bringing the pair's middle nearer
  the tick. The lines read top to bottom. (A word level with the line
  counts beside it only within half a size: Google-consumer-workloads-
  data-movement-004's "Calendar" and "Press", 0.6 size apart, are each
  a second line.) A first line ending in a hyphen after a letter joins
  without a space: before a lowercase letter the hyphen goes ("Ani-" over
  "mation" is "Animation"), before a capital it stays ("Word-Press").
* A number takes no second line: the line under it is the axis title
  (1217935.1217942-011's "n" under "30" made "30 n").
* One line joined to one name of three or more, centred on the axis's
  middle (within half a size), is the axis title under the middle name,
  not its second line (ggplot-title-joined-de3c9fa27f81, pdf-stress:
  "Dog Time (s)"); so is a line joined to a lone name (ggplot2 4.0 sets
  the title 0.55 of a size under the one category's name: stress-ggplot-
  one-box, "Ant Time (s)").
* A lone category: one name nearest the line, alone on its row (the axis
  title's words on a farther row), centred under the one tick, names it on
  an x or a y line, up to 3 font sizes off (base R: stress-baser-one-box,
  stress-baser-one-hbar; matplotlib's title in two words: stress-mpl-svg-
  one-bar); a number centred nearer the line than that name is the name
  instead (seaborn's "2013": stress-seaborn-boxen-year).
* Range categories in one unit however spelt ("year", "years") take it
  for a range without one (gordon_cpu-014's ">4" after "3-4 years"); the
  numbers are written as printed, in that unit.
* A category x axis whose names all lie past a y axis's ends is a zero
  line inside the plot only when it lies between that axis's labelled
  ticks (1217935.1217942-011's log axis line runs 3 pt past its "1",
  below the x axis).
* Category labels run together by the reader are parted where two words
  stand 0.75 of a font size apart or more (a space is about a quarter):
  that page's "Gmail" and "Google" (the first line of "Google Calendar"),
  7 pt apart in 8 pt type, one label between two bars.
* A y axis with tick marks takes flush-left labels too: three or more
  labels level with its ticks, left edges agreeing within 2 pt, one
  within 4 sizes of the line, their distances differing by more than 0.6
  of a size (2020.01.30.927558.full-048's heat map rows).
* **Category labels set low** (Excel's label position "low";
  3832783.3834484-004: ticks on the 0.00% line, the names SELECT ... TPC-C
  under -5.00%, between the ticks). An x axis line with ticks and no
  numbers, or two (bar values beside the line, "0.42%", "2.88%"), starting
  within 1.5 pt of a lined y axis with a scale that runs on 3 pt or more
  below it, takes category labels found as if its line were at that y
  axis's foot - one for each gap between ticks or each tick, all of them.
  The axis stays at its line (the bars' base); the rule below for labels
  past the plot does not apply to it.
* A category x axis on a line that a y axis with a scale spans well
  inside (beyond 5% of it from its ends), whose labels all have their
  centres past that y axis's ends, is no axis: a zero line inside the
  plot with the panel titles above the plot (2020.01.30.927558.full-023).
* Panels side by side on one axis line, each with ticks and labels of its
  own (2020.01.30.927558.full-023: 1 ... 8 under each of three and four
  panels, the line drawn across each row): numeric axes on one line
  (within 1 pt) spanning the same stretch (within 2 pt), whose ticks do
  not overlap, share the line out at the midpoints between their tick
  ranges.

* Pair each tick with the numeric label just beyond it: centred on the tick
  within min(0.8 × font size, half the tick spacing) (1.5 × size for oblique
  labels, which point at their tick with the end nearest the axis); its gap
  beyond the tick end between −0.5 and 5 font sizes. Greedy matching, best
  centred and closest first; each label and tick used once. Oblique x
  labels that all stand at one offset from their ticks (the offset three
  labels or more share within 0.5 pt) are paired at that offset, within
  0.5 pt, when that pairs two labels more: Gold_1-s2.0-S016764232400131X-
  main-031's labels turned 60 degrees end 4.2 pt past their ticks, the
  ticks 3.8 pt apart where crowded, each end nearer the next tick. When that
  leaves ticks without labels, labels reaching up to a font size inside
  the tick ends (their middles still beyond them) are paired too, if that
  pairs two more: reportlab places its labels by Helvetica's widths, and
  the SVG renderers draw them in a wider font, up to 5.5 pt over the ticks
  (the user's reportlab-svg-libreoffice-sigdigits page 4).
* Try labels beyond the outer tick end and (for inward ticks, as Excel draws
  them) beyond the axis line on the other side; keep whichever pairs more
  labels.
* A numeric string covering two or more ticks ("510 20") is cut into digit
  groups centred on the ticks.
* Upright x digit strings in one size on one baseline, under half a size
  apart, are joined into one number when the join is centred on a tick
  (within 0.12 of the spacing), every part is nearest that tick and the
  join is at most half as far from it as each part: the digits of one
  label set as separate numbers, drawn one by one or moved apart in a TJ
  by more than a space (make-test-pdfs.sh's thr-read.interpreter._SPACE_EMS
  and _TJ_SPLIT_EMS above their thresholds: 2 and 0 for 20 read alone
  fit a scale ten times too small as well).
* A tick label belongs to one axis only: resolve labels reached by mirrored
  tick rows or neighbouring panels to the nearest axis line; drop axes left
  with too few labels. When two tick rows of one axis (one line, the same
  ends within 1 pt: major and minor ticks) are as near a label, the row
  whose scale fits more labels takes it; panels sharing a long line keep
  the first claimant. 0307278v2-004's log y axis (panel B) had its minor
  ticks fit 10^-2 and 10^-1 a tick off (the labels' superscripts pull
  their centres down) and its major ticks fit 10^-3 ... 10^-1; the minor
  row, found first, took the shared labels and the major row was dropped.
* An axis fitted to two labels whose ticks (3 or more) mirror those of the
  opposite side of its box (90% of them on that side's ticks within
  0.1 pt, the two lines spanning the same stretch within 1 pt, an axis
  across running from one line to the other), where the opposite axis fits
  three labels or more to a scale of the other kind (log against linear),
  is dropped: the mirrored ticks carry that axis's scale and the two
  "labels" are stray numbers beyond them. In 0307278v2-004 the bottom row
  of a table above panel A (1488, 3526) stood over two of the mirrored log
  ticks and made a linear top axis, which made the panel a two-scale graph.
* Before that, a linear axis whose ticks are not evenly spaced is dropped
  when an evenly spaced axis with labels covers the same stretch of the
  same line (within 0.5 pt): its "ticks" are strokes that happen to stand
  on the axis line at one length. Evenly spaced: with four ticks or more,
  at least half the gaps between neighbouring ticks are one gap (within
  1%, or 0.1 pt). The stems of jordan-teh-026 stand on the x axis like
  tick marks; stems of one length made groups of four to seven "ticks",
  two or three of them near labels, which took labels from the real axis
  (the first axis found won a tie), and the real axis fitted a slightly
  wrong scale to the two labels it kept. The real axis stays evenly
  spaced though stems of its tick length join it (8 of its 13 gaps are
  9.62 pt). Log and category axes are left alone. (Tied labels go to the
  tick row fitting more of them only between two rows of one axis, above:
  0307278v2-003's log axes now keep their major rows, labels on the right
  ticks, where the minor rows had them one tick off.)
* **A log axis with one label** is scaled by its minor ticks: an axis line
  with tick marks but no scale and exactly one numeric label beside it, a
  power of ten 10^k at one of its ticks (within 0.4 of the label's size).
  Every other tick on the line must stand where some m×10^j (m = 1 … 9)
  would on a log axis through 10^k with one decade length D (within
  max(0.15 pt, 1% of D)). D is tried from each tick and value in turn and
  the D placing most ticks kept: at least four ticks and 80% of them, at
  four or more different m (evenly spaced ticks place few at once); then
  D is refitted to them by least squares. Values grow up and to the
  right. 2401.16279-023: the y axes of the two lower right graphs label
  10^2 only; the gaps between the ticks below it (9.87, 7.01, 5.43, 4.44,
  3.75 … pt) shrink as those between log10(2) … log10(9) do, the decade is
  57.55 and 56.05 pt (in proportion to the panels' heights), and all 325
  currents of each graph come out whole numbers of mA. The meta file's y
  tick range is then the one label (100 to 100).
* Month names on an axis read as 0..11; year numbers written beyond them
  (one per run of months) give year + month/12.
* '95-style years next to full years: give each the century that keeps the
  labels in axis order.
* "×10^n" (often just "10^n", the × being a symbol glyph or a drawing;
  "·10^n" with a centred dot, pgfplots; "1e-6", matplotlib) written at
  the end of an axis scales its values. Beside a y axis it starts from
  half a label size below the axis's top to 3 sizes above it; along an x
  axis its span reaches within 3 sizes of the axis's end (pgfplots sets
  it under the end, ending there), level with the labels within 2.5
  sizes.
* matplotlib's offset text, "+1e6" or "−2.5e3" (a "+", or a sign and an
  exponent: a plain "−1.55" beside an axis's end is a value, 2028-36058-
  001-007), written there on a linear axis is added to every value, in
  the axis's own units: with a multiplier too, value × 10^n + offset.
  Multipliers and offsets used are no labels or names of anything else.

* **Rows of ticks across panels**: ticks of panels side by side (or one
  above another) with no axis lines (at most the edges of the panels'
  backgrounds, run together) form one row. When the whole row reads no
  numeric scale, or one that explains two or more labels fewer than its
  runs do, it is split into runs of even spacing (3%), each starting at
  the tick that breaks the last run's step: every run must give a numeric
  scale (three labels or more, or both ticks of a run of two), and some
  run must have three ticks or more (Memory_systems_cacheDRAMdisk-051's
  category ticks 0.8 ... 25.6, spaced 24, 35, 41, 35, 24 pt, are no three
  panels of two). Each run's
  line is the shortest unmerged piece of the line holding its ticks (a
  panel background's edge), else half a spacing beyond its ticks
  (Seongmin-PhD-044: four Iteration axes 1 ... 6, 1 ... 6, 1 ... 5, 1 ... 5
  in one row; deleted lines 100 ... 300 above 250 ... 1000).
* **Legend keys are no ticks**: a group of short strokes (grid-like or
  not) most of which lie across a small filled box, inside it, over 60% or
  more of its width (2.5 pt thick or more, the stroke 0.8 pt inside: a tick
  drawn as a thin filled rectangle runs across its own outline,
  2510.19281v2-013) are legend keys: the medians of box-plot keys
  (Seongmin-PhD-044: the keys MOBS-UNI ... ORBS made a category y axis that
  displaced the panel's own) or line samples on ggplot's grey key squares
  (wp_21_1036-019: a second scale on the right).
* Category labels beside a line without ticks are never inside a plot
  (the box of a numeric x axis and a numeric y axis; for a y axis, of any
  x axis and a numeric y axis): wp_21_1036-019's legend names, in the
  plot's top right corner, made a category scale on its right side;
  Memory_systems_cacheDRAMdisk-051's notes "32-Byte Burst" ... by the
  GCC plot's right side stand over bandwidths that fit no scale. (The frames are checked last, for names near the line
  only: rationality-handbook-579's ternary plot made 905 million
  comparisons first, 69 s to reject, now 15 s.) Nor inside a framed box
  shorter than 0.9 of the line
  (a legend standing on the axis line): heuristics-improve-precision-
  erroneous-010's seven legend names, in a box 0.2 pt above the axis,
  outnumbered the six outlined names under it.
* A number scale over half of whose labels stand inside plots' frames
  that do not reach its line (within 0.25 pt) is no scale: the values
  printed at the bars' ends in the panel below, reached by the grid
  lines ending on the panel above (phd-thesis-048's "228 (3)", "1174
  (3)" ... in each of its stacked ggplot panels; frames 20 pt long and 5
  across or more). (So too s10664-022-10192-9-024's percentages in the
  bars of the panel before, once a shared scale of no labels; its
  panels now take the left scale through the facet grid, the same
  points.)
* Turned numbers matched on the side of an x axis line away from its
  outward ticks, inside the plot, while a word (no number) stands beyond
  the ticks at every numbered tick, two or more, are the bars' values
  (upright numbers there are a heat map's cells, 2610.03095v1-019, unless
  each stands on a bar's top, its foot within a font size above it:
  SoftwareCostEstMetricsManualDefenseSystems-103's "3", "5", "5"): no
  scale, the names on the ticks' side only, and the panel may be
  narrower than an axis (s10664-022-10192-9-032: turned values "6", "7",
  "4" by the bars' feet, slanted category names under each of twelve
  panels 19.5 to 32 pt wide). The mirror of issta21-004's inward ticks.
* Unread names (outlines) need no words by the ticks: when readable
  words (not numbers) stand by every tick, within 2 font sizes of the
  line beyond their own half, the ticks have names and there are no
  unread ones (phd-thesis-048's method names left of each panel, its
  bars on the right taken for slivers of names).
* **Turned y labels at their ticks**: a y label turned along the axis may
  end at its tick instead of centring on it (ggplot's turned y labels,
  justified): either end may pair with a tick, at a cost of 0.3 of its
  size over the centre - used only when it pairs two or more labels more
  than centring does.  X labels turned by 1 to 75 degrees may pair so
  too (make-test-pdfs.sh's thr-axes.group_tools._SLANT_MIN_DEG: labels turned
  about 5 degrees, right ends at their ticks); upright or quarter-turned
  x labels never do.

* **Two labels out of a row**: an x scale fitted to two upright numbers
  that do not stand level (middles apart by over 0.6 of their size) or
  differ in size by over 15% is no axis: x labels stand in a row, in one
  font (2605.01575v1-024: a title's "809." and an outlined letter of it
  read as "5" made a top x axis that took the plot's left y axis).
* **Category lines in a plot**: a category y axis made by the tickless
  detector whose line stands well inside an x axis's span (2% of its
  length from either end) with its foot on that x axis line or inside
  the plot over it (below the top of the plot's numeric y axes) is a
  stroke of the data, and its categories the words beside it
  (2605.01575v1-024: the spikes of a jagged line up into the legend).
* Text that could not be read (outlined words, text None) is no label
  anywhere (it failed 2605.01575v1-024's page in the panels detector),
  and an unread category name takes no second line of words
  (Memory_systems_cacheDRAMdisk-095, a diagram of boxes: not a test, at
  the user's request).

* Names run together into one word, each capitalised ("AntBeeCat..."),
  are cut at their capitals when every piece then lies on a place
  (ggplot2's 25 names under a 248 pt heat map), or three pieces or more
  all lie off their places alike (within 5% of the spacing of each other,
  their offset a quarter of the spacing at most: glyph widths a little
  off - stress-gnuplot-cairolatex-joined-names, each 0.5 pt left). A lone category's tick
  may be one piece of a path of several (gnuplot draws a tick and its
  mirror as one path).

* Quarters are dates: "Q1'14", "Q1 2014", "2014 Q1", "2014-Q1" read as
  the year plus a quarter for each quarter after the first
  (diss_finalfinal-067's Q1'14 ... Q1'18); and an ISO date written with
  minus signs (U+2212, matplotlib's "2026-02-15") is a date too
  (2604.20779v1-027).

* Category labels that are a date and a clock time in two lines joined
  as words ("01 Mar" over "00:00": matplotlib's "%d %b\n%H:%M"; pgfplots'
  "01/03" over "00:00") make a date-time axis, read as the day of the year
  plus the fraction of the day (01 Mar 06:00 = 60.25). Two-number dates
  are read day/month or month/day, whichever fits every label as one
  scale. The times alone (00:00 12:00 00:00 ...) fit no scale, and a fit of
  only some of the ticks (pgfplots' "01/03" read as the fraction 1/3) gives
  way to the date-time labels when they fit more. Values had come out as
  the nearest tick label (06:00 as "01 Mar 00:00").

* **A label beyond the row of the others**: of upright x labels paired
  with a scale's ticks, three or more, one standing beyond the row the
  others form by over 2.5 of their sizes is none of theirs
  (plus-symbols-log-axes: R left 1000 unprinted, and the pairing took the
  panel numbers 42 and 26 of the row below, past the axis title, for it).
* **A unit written on one label only** ("0, 50, 256 MB": the top label
  alone carries the unit): when the labels do not all fit a scale as read,
  the bare numbers are read in the unit too (50 MB), provided every
  labelled number's prefix multiplies by one factor, a power of 1000, and
  the labels then all fit (2609.19924v1-0017's DP axis, fitted through 0
  and 256 MB alone, 50 left off).

Further rules on which texts are labels:

- Values written at the ends of lying bars (two or more, each starting
  within 0.3 of its size after a filled rectangle level with it, all as far
  from it) are no labels of the grid lines the bars stand on
  (`group_tools.at_bar_ends`, 3650212.3652114-012); nor are shares printed
  in the middle of lying bars of different lengths category names
  (`tick_names._shares_of_bars`, 2609.12708v2-033).
- Two category x axes under one plot, the long ticks of one parting the
  categories of the other into groups and its names just under theirs, are
  one axis, the groups written in `x_group`
  (`axes/nested_names.py`, 3297663.3310314-007).
- Bars named by a legend, evenly spaced but for one place with a nought
  printed over it, have a bar of 0 there, named by the entry between its
  neighbours' (`legend_categories._bars_of_zero`, I4R-DP107-120). A row of
  bars runs on over bars of no height, drawn as level lines
  (`bar_feet._flat_end`).

- An x axis whose "ticks" stand in the plot (box plots' whiskers) and whose
  row of labels goes on evenly in numbers it has not taken is read from the
  whole row, on the scale found (`axes/label_rest.py`,
  apiace-msr2024-apistic-007: 11 years, 4 of them on whiskers).
- Two outlined labels that would put the ticks between them at values no scale has (a
  step of more than three digits) are misread names, and give no scale
  (`tick_names._uneven_values`, zheng-phd-182: 8001 and 1800).

- A label at an end of an axis, a little off the line all the others stand on
  within 0.15 pt, is left out of the scale (`scales.without_stray_end`): off
  by 0.05 to 0.3 of their step (2311.12139-014), or by less where a tick
  stands just where it should be (stress-wk-twelve-scales). Tried again when
  labels claimed by two axes have been given to one (`resolve_shared_labels`).
- A label off the scale of the others (`axes/expected_values.py`) is no
  label of the axis when four others are on it and it is turned where they
  are not, or lies wholly outside their row or column (220222_2-169: the
  "2" of "CO2" in the y title, level with a minor tick). An outlined one is
  read as the number expected at its tick when its shapes are nearly as
  good as that number (text.md, close readings) and three others are on the scale,
  or two, one on either side. Where the labels fit no scale, the one choice
  of close readings that fits them all is taken. A number the shapes do not
  support is never put in: a misprint stays, with its warning
  (1209.1411v2-012's "0" between 1 and 100). `--debug` and the JSON's
  `labels.corrected` tell what was changed.

### 9.3 Value mapping

* **Two labels, log**: an axis with an axis line and two ticks only,
  labelled v and 2v or v and 10^k v (v > 0) - or both written as powers
  of ten ("10^2", "10^4"), which needs no other log axis and no line run
  on (2305.15675v1-015's log-log histogram) - whose line runs on, unlabelled,
  beyond the smaller label, past where 0 would stand on a linear scale and
  by a quarter of the label spacing at least (Maj-Petr_PhD-077's 10 and
  1000: 0 would stand within half a point of the 10), is a log scale
  through the two ticks (a linear axis would
  label 0 and the negatives below) - on a page with another log axis whose
  labels step by the same ratio (histogram's small linear panels label
  2.5 and 5; jordan-teh-026's axes have unlabelled ticks). Seongmin-PhD-044's replace time panel shows
  only 1000 and 2000; read linearly its boxes went down to −2700 s.

* Least squares fit `value = a·c + b`, or `log10(value) = a·c + b` when the
  labels are successive powers of ten or the log fit is ten times better.
  Two labels fit both: their values, 1 and 10 say, tell no scale, and the
  commoner, linear, is taken (the user, 2026-12-27; mpl-two-label-scales) -
  unless something else tells: labels written as powers (10^0, 10^1),
  minor ticks on d x 10^n, a description that says "log", or the user
  (`--log AXIS`: `logs.asked_logs`).
* **Other scales.** Linear and log scales are by far the most common, so
  another scale is tried only when neither fits *every* label within 2%,
  before any label is dropped (dropping labels one by one would read a
  square-root axis as linear through three of them). With 4 labels or
  more (all different), `t = a·c + b` is fitted to the labels transformed
  by each kind of `funcscales.FUNC_SCALES` (p = v / `mult`): square root
  (ggplot2's `scale_*_sqrt`); reciprocal `1/v` (an Arrhenius plot's
  temperatures); logit `ln(p/(1−p))` and probit (the standard normal
  quantile of p) for labels between 0 and 1, or in percent between 0 and
  100 (normal probability paper); log1p `log10(1+v)` (labels with 0);
  arcsine square root `asin(√p)` (proportions, or percent); atanh (labels
  between −1 and 1); asinh `asinh(v/w)` (matplotlib's asinh scale; ggplot2's
  pseudo_log(σ) is the same reading with w = 2σ); Box-Cox `(v^λ−1)/λ`
  (v > 0), modulus `sign(v)((|v|+1)^λ−1)/λ` and Yeo-Johnson, λ between −3
  and 3; and symlog (matplotlib's: `sign(v)·(k + log10(|v|/lt))` beyond the
  threshold `lt`, `k·v/lt` within). A kind with a parameter (w, λ) needs 5
  labels; the parameter is searched on 60 points of its range, then
  narrowed by golden section; and linlog (v up to a threshold T that is one of the labels, T + log10(v − T + 1) beyond: 2503.19548v3-004). The best fit is accepted when it fits every
  label within 0.3% of the range and every fit within five times its
  residual reads every position between the labels alike (within 0.3%:
  logit and probit part over more labels); the simplest of those names
  the scale (square root before Box-Cox with λ 0.5, asinh and symlog
  before Box-Cox). None is accepted when a linear or log fit reads the
  labels alike, or when, with 5 labels or more, all but one fit a linear
  or log scale (gnuplot's 0 at the foot of a log scale,
  langdon_2022_TELO-019, is no asinh axis). Symlog needs labels that are 0
  or 1, 2 or 5 times a power of ten, some negative or 0, spanning two
  decades or more, five or more of them (four when they are 0 and
  decades); `lt` is searched on a grid between the labels (largest
  first, so that when every label lies beyond it - all `lt` up to the
  smallest label fit alike - it stands on the smallest label, where
  matplotlib puts a tick), then narrowed by golden section when a label
  lies within it (matplotlib's default `lt` 2 holds the label 1), taking
  it only when it halves the residual. Values within 10^-6 lt of 0 are 0.
  The map's kind is `func`, its transform `fn`, `params` its parameters,
  `mult` 100 for labels in percent; an axis multiplier (×10^k) scales
  `mult`. JSON reports `scale_parameters` (width, lambda, linthresh).
  Made for the generated mpl-scale-symlog, -logit, -logit-labels,
  -probit, -sqrt and -reciprocal (`tests/make_chart_kinds_pdfs.py`) and
  mpl-scale-asinh, -pseudolog, -asn, -atanh, -boxcox, -modulus, -yj and
  -log1p (`tests/make_func_scale_pdfs.py`).
* Accept a fit when every label lies within 2% of the value range of the
  line; otherwise drop the worst label (a misread or misassigned one) and
  refit while more than half the labels remain. Record `n` labels used and
  the largest relative residual `resid`.
* For axes with an axis line only, if that fails, try dropping each single
  label: accept when the others fit within 0.2% and the dropped label lies
  at least 10% off their line (a wrong label pulls the least-squares line
  towards itself, so the label farthest from it can be a right one: "0.5
  0.0 0.5 1.0", where the first should read −0.5, lost the 0.0). Not for
  axes without a line (some subset of stray numbers nearly always fits) and
  not for labels that only roughly follow a scale (a category axis of sizes
  250, 180, 130, 100, 70).
* The meta file's tick range uses the read label values, but a label the
  fit set aside gets the mapped value, rounded to the decimals of the
  labels that fit.
* Without an axis line, demand at least 3 labels (short parallel strokes of
  '+' markers easily pass for ticks).
* **Broken axes**: when the labels form two linear runs with the same scale
  and a jump in value, and a wiggle mark (short open curved strokes) crosses
  the axis between them, map piecewise with a cut at the wiggle. A single
  label beyond the break continues the scale.
* **Broken axes drawn as two plots** (graph step `broken_axis_graphs`,
  3626717-019): two plots stacked on one x axis, their y axes on one line
  (within 1 pt), a gap under half the shorter one's height, the upper
  scale starting at least half a label step above where the lower one's
  would reach, and short slanted strokes (break marks, 7 pt or less:
  Gold_1-s2.0-S016764232400131X-main-031's are 6.3)
  crossing the y axis line at the top of the lower plot and at the foot
  of the upper one: one graph, its y scale piecewise, cut at the middle of
  the gap. Pairs are joined lowest first and joined again while one joins:
  a plot broken twice is one graph of three stretches, cut twice (that
  page's G2: 0 to 120, 290 to 300 and 525 to 550). matplotlib draws every
  point in both stretches: a copy outside its own stretch is dropped
  (2605.22535v1-018, `marks/filters/placed.py`).
* **Unlabelled ticks numbered** (`axes/numbered.py`, 3626717-019): an x
  axis line ticked evenly (3 ticks or more, spacing within 10%, ticks 5 pt
  or shorter) with no labels at all, at the foot of a labelled y axis
  (within 3 pt), where no x axis stands and no labelled x axis covers half
  its stretch, is numbered 1, 2, 3 ... from the left (the user's choice).
  Unread outlined words under two of its ticks or more (the row nearest
  the line, each word spanning a tick or centred on one within a quarter
  of the spacing) make categories #1, #2 ... at those ticks only: the
  others are letter stems (s10664-023-10339-2-027's "Non Confusing" and
  "Confusing").
* **A range in the axis description** (`axes/numbered.py`, the user's
  suggestion, Bach-PhD-132): a labelled y axis with no x axis at its foot,
  a dark line along its foot, and under the line (within 3 font sizes,
  centred within a quarter of its length) a description ending "from A to
  B": an x axis reading A at the line's start and B at its end (dates as
  decimal years).
* **Dates at the corners** (`axes/end_dates.py`, JSS2023_microservice_
  evolution-011): a category x axis of three names, the first and last two
  dates ("2017-08", "2021-02") flush with the sides of the plot's frame
  (within 0.2 of their size) and a word between, is a time scale in decimal
  years from side to side, the word its description.
* **Corner labels joined** (`axes.checks.merge_corner_labels`, the same
  plots): two labels read as an axis at the two ends of its line, level with
  a scale of three ticks or more, in its labels' column and on its values
  (within 0.5 pt), join that scale at the places its ticks give them.
* **Tickless labels joined** (`axes.checks.merge_tickless_labels`,
  Bach-PhD-132): a tickless axis whose labels stand in one column with a
  ticked axis's labels, and whose values lie on that axis's scale (within
  2% of its range), adds its labels to that axis and goes.
* **Tick labels read top-down** (`axes/tick_reading.py`, after the tickless
  labels are joined): text no axis took, standing at a tick or where a
  tick should be, is read as a number, a word of a text, or fragments of
  one label joined (`parse.parse_number`: units, prefixes,
  durations, dates). A scale axis (linear or log, two numeric labels or
  more) takes a reading at each tick it has no label for and, on a linear
  axis, at each value missing from an evenly stepped run of its labels
  (a tick hidden under a fill or a line: 3485513-020's "1" under the C&P
  line) when the text stands on the labels' side at their distance
  (within a font size), in their size (within 25%), centred within 0.4 of
  the tick spacing, and its value agrees with the axis's map there
  (within 1% of the labels' range; log10 for log axes). The map is not
  refitted. A row of ticks with no labels found becomes an axis when
  readings beside it, at half its ticks or more and on the side away from
  its plot, fit one linear scale (synthetic-runon-labels: "10 20 ... 90
  seconds" as one text). A label read from a word or fragments lists
  those texts (`pieces`), which count as used.
* **Names offset from a symbol** (`axes/tick_reading.read_relative_axes`,
  BassModelWithExplanatoryParameters-003): a category axis whose three
  names or more are one symbol alone or plus or minus a number ("Ts-5",
  "Ts", "Ts+5") and fit one linear scale is a scale of the offsets (Ts 0).
* **Number codes as categories** (BayesianModelsCog_ReverseEngMind-445):
  whole numbers of one number of digits (two or more), all different, are
  categories in any order (not only rising), and when only two of three
  or more fit a scale they are tried as categories.
* A y category axis whose names are all turned and none straddles its
  tick is none (the x labels of stacked plots, their x axis lines taken
  for grid lines).
* An outline drawn back to its start without closing it gives no short
  sides as tick candidates (its long sides may still be grid lines:
  2407.03385v3's tile edges).
* An x category row nearest the line of two names or more drops a lone
  label on a farther row that is no second line of a name (the axis title:
  BehavioralNetworkScience-303's "Subcorpus").
* Tick labels written as one string are cut at ticks, never across a word
  space (460-066's "1940 1960 1980 2000", reached by grid lines taken for
  ticks).
* **Category axes**: when there are no numbers (or only two stray "numbers"
  on a row of ≥ 6 ticks), use words at the ticks — or midway between ticks
  as Excel draws them — as categories (between the ticks also between an
  outer tick and the axis line's end when that lies a tick spacing beyond
  it, within 25%, if names fill 80% of five or more places between the
  ticks and every one keeps its place: a frame's corner took the last
  tick of madsk-mysql-on-itanium-020, whose eleventh bar stands past it). Ticks between the
  categories with the axis line's ends bounding the outer two - both ends one tick spacing beyond
  the outer ticks (within 10%), a name in every cell, three or more, all on one side - name the
  cells (JMP: AnalAppTypeDomainProductivity-133's four outlined names between three ticks); a point gets the nearest category
  (binary search over sorted positions; first in axis order on a tie).
* **Numbers between the ticks**: when pairing the labels with the ticks
  pairs three or more but leaves some out, and pairing them with the
  ticks' midpoints pairs more, with under half the mean offset, the labels
  stand between the ticks (Excel's ticks parting categories:
  418878main_FSWC_Final_Report-031's years 1968, 1970 ... 2004, each
  centred in its year's slot; at the ticks only 12 of 19 paired, every
  year half a year early). The scale is fitted to the midpoints, and
  marked `between` (the labels' value difference over the slots
  between them, 1 year: the ticks lie on whole points, 7.26 or 7.86 pt
  apart; and the first label's value). A bar on such a scale takes its slot's value -
  clustered bars stand off the slot's middle (1968 Apollo at 1968.29,
  1969 Mariner-6 at 1968.76 before; `scales.category_slot_number`). Labels that pair
  as well or better at the ticks, or that make no scale there (they go on
  to the categories midway between ticks above: 2014_JPL-State_of_SW_Jun-29-031's
  years), are left as they were.
* **Boxed words are no axis**: labels all inside one frame (stroked, or an
  outline drawn as a filled band) that the axis line does not run through
  - the line one of its sides, or outside it - are a legend or a note, no
  category axis (`categories._framed_words`, for words and for numbers
  that fit no scale: 418878main_FSWC_Final_Report-031's list of missions,
  "1969 Mariner-6 (30)" ... "1989 ISS (1.5M)", boxed right of its plot,
  made a nominal right axis on the plot's side and a second graph on the
  box's).
  Category labels that are all month names make a date axis after all.
  At least 3 categories, except two readable words, one in each gap
  between three ticks on an axis line (an Excel bar chart of "Yes" and
  "No"), or two level readable words on an axis line with exactly two
  ticks, one word on each (BehavioralNetworkScience-121's R strip charts
  of "early" and "late", their points jittered about the ticks) - real
  ticks, not grid lines standing in for them (`_NOM_TWO_GRID`:
  2602.04824v1-008's two error bars, ending on a grid line, reached two
  of four names under the plot).
  Labels at the ticks or midway: the layout that labels the larger share
  of its places, shares within 5% being alike, then the better centred;
  ticks at the ends of the axis line (a frame's sides) are no places of
  the "on" layout; and when both layouts label 85% of their places or
  more and one is less than half as far off centre, that one
  (2355585.2355594-006: slanted outlined names 0.6 pt off their ticks,
  1.3 pt off the midpoints - an outlined word may be anchored at any of
  its glyphs, which pairs it loosely with any place). Unread names at the
  ticks are numbered by the ticks: every tick inside the line's ends is a
  category when names were found for 80% of them (two slanted names run
  together would leave a tick without one, its points given to a
  neighbour: 32 benchmarks, 31 names made out).
* Numbers at ticks that fit no scale are categories too (the row of ticks
  gives no numeric scale, so its labels are tried as categories):
  Memory_systems_cacheDRAMdisk-051's bandwidths 0.8, 1.6 ... 25.6 at ticks
  centred under sets of bar groups. A category x axis whose labels all lie
  on its plot's side of the line (known from the frame lines meeting its
  ends) is dropped, its ticks kept as a bare axis: those are values
  printed in its bars (2204.07073-010's "87%" ... "77%"). Not a y axis:
  ggplot panels side by side share one column of category names between
  them (2610.20068v1-009).
* Numbers under an axis line without ticks that follow no scale, rising,
  are categories (Memory_systems_cacheDRAMdisk-051's PERL chart). Two
  rows of them, the second just below (within 1.8 label sizes) with one
  label in each gap of the first (80% or more), are merged into one row:
  labels too crowded for one row (VaskeBeaman2006-Lessonslearned-003: day
  counts 1 3 5 ... over 2 4 6 ..., one per bar, 2.8 pt apart - categories
  that close are allowed when so found, else 3 pt apart at least). A
  label drawn upside down in the row is a misreading (S1383762124002030
  page 7's "7" read as "6"), and the rule is not applied. This
  is tried before the plot's sides are taken for two ticks pairing the
  first and last labels as a scale, and such a scale fitted to two labels
  on a line that also has these categories is dropped.
* An axis line without ticks may be placed by numeric labels slanted to
  it, each pointing at its place with its end nearest the line, level at
  that end, on an evenly spaced grid fitted to them. When upright strokes
  drawn twice or more at one place above the line (the two whiskers of
  each box, pairs of grid lines or stems), two or more per label, stand on
  an evenly spaced lattice (numbered gap by gap) and the labels step k
  lattice steps (within 5%), the labels are put on the columns: the first
  on the column that puts all of them on columns, nearest their ends
  (within 0.8 of a font size on average). Programs anchor turned text
  differently and some set it loosely: Energy-Efficient_GPU_AllocFreqMan-
  008's "500MHz" ... "1700MHz", at 74 degrees under 61 box plots one every
  20 MHz, are up to 2.5 pt - a whole box - off their boxes. The strokes
  counted are those of the plot standing on the line, up to the top of its
  frame side when it has one (Energy-Efficient_GPU_AllocFreqMan-002 stacks
  two rows of box plots: each box side, one stroke, met its twin in the
  other row).
* Ticks with no axis line do not take a label that a line spanning all of
  them separates from their ends: it is that line's (Energy-Efficient_
  GPU_AllocFreqMan-002's six whiskers of one extent, 25 pt up inside the
  lower box plot, took 1400MHz ... 1600MHz below its foot).
* A label standing between an axis line and a nearer parallel line with
  the same ends (within 5% of the length: the side of the plot beside it)
  is that line's, not this one's: 2411.16433v1-066's y labels in the
  5.5 pt gaps between side-by-side scatter plots, 0.8 pt from the plot on
  their right, 3 pt from the right side of the one before (and Figure 1f
  of VaskeBeaman2006-Lessonslearned-003 now reads all eight of its y
  labels, 0 ... 140).
* Ticks that stand off a line by over 1 pt with text in the gap are no
  ticks of that line: labels stand outside their ticks (2411.16433v1-066:
  the left sides of the twelve small bar charts, 26 pt long, 6.5 pt above
  the top edge of the scatter plots, their category names in the gap).
* "Ticks" longer than a tenth of an axis across them already found, on
  one of its grid lines (level with a tick of it, away from its ends,
  the axis at one end of the line), hanging from the line or crossing it
  rather than running from one of its ticks to another, are no ticks of
  that line (2602.04824v1-008's panel (b): two blue error bars of one
  length, 33 pt, ending on the grid line at 0.7, made an x axis there).
  The edges of a grid's cells run from line to line and stay
  (2407.03385v3).
* A subfigure caption under a category axis - the label furthest from
  the line, in a font 1.3 times the others' or more and over one of
  their font sizes beyond them - is no category name (2602.04824v1-008:
  "(a) Code Comprehension", 19 pt below the axis, its names 4 pt).
* A category axis whose labels are all labels of a longer category axis
  of the same direction is a part of that row on another line - the edge
  of a shaded band over the plot - and is dropped (2411.16433v1-066's
  chart B: the band's lower edge, nearer the names than the axis line,
  took four of the eight).
* Names that are ranges in words, "0 to 0.5", are a name each, however close
  they stand and though each holds two numbers (`parse.RANGES_RE`,
  stress-r-range-boxes); four words or more set at even places are names, not
  one line of words (`normalise.words.split_even_names`).
* A plot known by its white ground alone, labelled by two numbers only, has a
  scale of its own, not the panel's beside it (`bare_labels._two_labels`,
  stress-pgf-two-number-grounds); names under such a ground are its
  categories (stress-seaborn-names-on-ground).
* Category names set close (under 0.6 em apart) are joined as pieces of
  one word only when one of them is a single character or unread: two
  names read as text are two names ("N2", "P1", "DT3", "N3", under 0.1 em
  apart). Subscripts set just lowered (by 0.05 to 0.5 of the size, under
  0.8 of it, within 0.15 em after a letter) join the name before them for
  category labels ("N" + "2"), and are then no tick numbers; the word
  ends with its subscript. Nor is a number set lowered under a raised word
  a tick number (a legend's N with PO over 2: 2411.16433v1-211).
* A row of ticks of which three or more each stand alone on a line of their
  own is no axis: each line is an axis of one category
  (2505.02346v1-006's seven charts, a name under each).
* **Numbers that are names** (chart rule `tick_names`, `charts/tick_names.py`):
  the numbers at an x axis's ticks fit no known scale (1, 2 and 5, evenly
  spaced) and every point stands at one of them: the numbers are the names
  of categories (RankPseudo-RankIndependentObs-252).
* An axis placed by its labels (no ticks) is dropped when its labels'
  column stands nearer another parallel axis line with more labels of
  that column (the same page: Figure 1e's right frame side took the top
  three labels, 100 ... 140, of Figure 1f's y axis just right of it).
* Category labels form one row at one distance from the axis, or two
  staggered rows when long names alternate (Teaching-disciplined-softdev-008,
  Fig. 4: "Exercise 2", "Exercise 4" ... under their ticks, "Exercise 3",
  "Exercise 5" ... a line further out): when the places whose nearest label
  lies 0.6 to 2 text sizes beyond the first row, and those on it, alternate
  along the axis (two or more of each), the former take labels from the
  second row.
* Category labels beside grid lines (no axis line: ggplot2's
  theme_minimal) lie outside the grid lines' span; their distance is
  measured from the nearer end of the grid lines.
* A category label's position along the axis: the centre of upright
  (90°) text and of horizontal text; the end nearest the axis for slanted
  text (the middle of that end, 0.35 em up from the baseline).
* Major and minor ticks on one axis line may both match labels: keep one
  axis per line — the one matching the most labels, then the longer ticks,
  then the better fit. "One line": within half a tick; for two numeric
  axes sharing no label, half a tick of at most 10 pt (grid lines standing
  in for ticks are long: 3485513-020's middle chart's y axis, 0 … 3, was
  taken for a duplicate of the left chart's, 0.0 … 1.5, 86 pt away; a
  category axis of grid lines labelled with axis titles still gives way to
  the real axis half a grid line away, 3276496-020).
* `map_number`: values closer to zero than the fit's own error
  (min(max(2·resid, 1e-9), 2e-6) × range) are 0. A log value that
  overflows becomes inf.

* Grid line ends of charts one above another, no axis line, on one line
  (Excel: electronics-11-03827-016's four charts a column): split into
  one axis per chart where a gap is twice the usual step or more
  (`ticks._panel_gap`, `_gap_runs`). Even runs compare each step with the
  run's mean step (Excel's rounded places).
* **Date axes drawn in days** (`axes.checks.date_days`): a linear axis
  whose labels are all dates or months, three or more, whose places fit a
  scale of days (day numbers) with under half the largest residual of a
  scale of decimal years, and within a day, is read in days: each place's
  day, written as a decimal year of twelfths (year + (month - 1 + fraction
  of the month) / 12, as labels are read). A straight line through month
  labels on an axis drawn in days is up to a day off (pdf-stress seed 14,
  86ea5ee5c901: Jan to Apr 2020, values 0.0016 of a year off; now exact).
  Labels evenly spaced by month or quarter (synthetic-date-axis,
  diss_finalfinal-067) keep the straight line.
* Three numbers or more evenly spaced under bars that stand on their axis,
  the steps between their logs 5% apart or more, are category names, not a
  log scale (`numbers_as_names._steps_as_names`: ipdps25-1-010's 100, 300,
  1000).
* Year-month labels ("2014-02") make a time scale in decimal years when
  one of them cannot be a range (its month below its year's last two
  digits), they rise and fit a line; so do labels with a point ("2020.12",
  "2021.01") that fit no scale of decimals (electronics-11-03827-017); a
  quarter of them may be unread
  (spoilt outlines). Read from slanted outlines (`outlined_text.common.
  readable` keeps ISO dates). A slanted name is matched to its tick by its
  end nearest the line (`tick_names._unread_tick_labels`), and joins no second
  line of words (`label_lines.join_second_lines`: Excel's legend under the
  chart).

**Numbers and names between plots** (pdf-stress seed 27). Numbers about as near
two plots of a grid belong to the one they hang from, the plot over them or
right of them, when the outermost plot of the column or row has labels of its
own as far from it and none on its other side (`labelled._hung_outside`); and
a row of numbers of which two are the numbers of the next plot's axis is that
axis's (`labelled._whose_labels`). The end numbers of a colour bar as tall as
its heat map, read on the map's other side, give way to the rows' names there
(`labelled._on_loan`). A frame's own two sides are no grid lines
(`frame_panels`). Capitalised names run together after a row of such names are
split at the row's step (`normalise.words.split_even_rows`).

**Numbers that cannot be right.** Tick marks (up to 10 pt long) with three
numbers or more that all read as one character over and over, beside an axis
across, make no axis: `warning: page N: numeric axis values read as all zeroes`
(or `read as all "8"`), `graphs.unread.misread_scales`.

* Turned powers of ten set off their decades (Fuchs_PhD-062: matplotlib
  2.1 placed 0.01 ... 10 by their top ends, 4.1 pt above the decades,
  their middles up to 8 pt off and nearer the 9 x 10^n ticks): when only
  two labels fit, a run of minor ticks on d x 10^n (80% within 0.3 pt;
  the decade the commonest distance between ticks) places every power of
  ten in the labels' column on its decade (`log_patterns.log_by_decades`).
* A short year after a full one is never a full year printed elsewhere on
  the axis: w11093-031's "'00" after 1890 is 1900, not the 2000 at the end.
* Filled cells as wide as the tick step by each tick are a grid's cells,
  not unread names (Fuchs_PhD-062's diagram).
* Slanted names may be turned about their middles: when their ends leave
  ticks unnamed, their box middles name every tick, each within a quarter
  step (2016syllogisms-indvl-diffs-003, 55 degrees).
* A heat map's rows ticked but not named (2510.06844v1-047): an evenly
  spaced row of y ticks with no text, each tick on a row middle of the
  heat map beside it (80% of its rows or more), no words level with the
  ticks to the left (a neighbour's names shared): the rows are categories
  numbered #1, #2, ... up the axis (`tick_names._heat_row_labels`).
* **Slanted labels between ticks** (Ernkvist_PhD-090): labels turned 45
  degrees that pair as many ticks at the tick middles as at the ticks are
  set between them when where they point (an outlined word's glyph
  nearest the axis, else the middle of its end) is under half as far from
  the middles.
* **Heat maps' cell values are no names** (10.1515_lingvan-2022-0035-004):
  words inside a block of tiles are never category names; on a page of
  heat maps, three numbers or more fitting a linear scale are left to be
  read as a scale (2610.03095v1-019).
* **Colour bars as pictures** (10.1515_lingvan-2022-0035-004): a strip 8
  pixels across or more may have 2 edge pixels each side blended into the
  page, and its rows even within 0.06 of its middle pixel (JPEG noise).

**Axes found in halves** (Teaching-disciplined-softdev-009): two linear
labelled axes on one line (within 1 pt), end to end within two and a half
tick steps, their slopes within 1% and each one's map placing the other's
first tick within a tenth of a step, are one axis: ticks and labels joined
and fitted again (axes step "joined", after "logs").

**Names of several lines** (technology-and-development-exploration-data-031):
a y category's name is the longest run of three lines or more through its
paired line - same size, edges on the axis side level, each at the usual
gap between lines (within 0.5 pt), alone on its line - whose middle lies
on the tick (within half a size) and whose lines are all nearer it than
the next tick.

**Filled ticks** (zheng-phd-129): a filled rectangle up to 0.6 times as
wide as long, at most 12 pt long, standing with one end on a stroked line
30 pt long or more (within 0.2 pt), is a tick mark. For a row of fewer than three names along x, names beside
another plot's numeric y axis (within its span and the line's length of
it) are that plot's; and an unread outlined word whose guessed size is
off the row's may still join a row of five places or more when as tall
as the row's labels (within 25%).

**Names inside the plot** (Mohamed_Rakha_PhD-101): a frame drawn as one
stroked rectangle, a numeric y axis on its left side (within 1 pt), no
labelled x axis along its bottom, holding exactly two names (no numbers,
not turned) and two filled areas of 20 edges or more, of two colours (not
white), meeting on one upright line (within 0.5 pt) between the names: a
category x axis along the bottom, the names placed at the middles of their
areas (axes step "inside_names", after "ticks"); its labels inside the
plot pass the checks of labels standing outside it.

**Slanted names turned about their middles** (LLMisBoxChocolatesNon-
determinis-05): matched to ticks by their middles, their row is measured by
their middles too (names of different lengths hang to different depths).

**One name alone** (fuzzing-effectiveness-004): for a facet-like row of
fewer than three names, one name centred on the line's middle (within half
its size), over a tick at that middle (a stroke of 8 pt or less ending on
the line within 1 pt), names its one category; a text longer than a
category label is taken to be (40 characters; 48 for a level name,
capitalised and not ending a sentence or clause: pdf-stress seed 14,
9a8250f2c416's horizontal bars named "Configuration Ant with a rather long
name") may be that name.
The tick at the middle must be the line's only tick inside it: a ticked
axis with unlabelled ticks has its title under the middle (3626717-019's
"Datasets").  The y axis may stand away from the line's end by its own
tick's length when that tick is at the corner (matplotlib's tick of 0
carries the x line on: one-bar-134656f72cc6, pdf-stress).

**Numbers turned a quarter** (HasanHassan-PhDMarch2023-054): numbers set as
text (not outlines) turned within 2 degrees of 90 under an x axis without
ticks mark their places by their middles, their row by their ends nearest
the line.

**Grid panels** (C61-008): an x and a y axis whose ticks are grid lines
running inward across the other's span (80% of it or more), each lying
within the other's grid lines, meet at the panel's corner though no axis
line is drawn.

**No zero** (`scales.axis_without_zero`): whole-number labels on both sides
of 0, two or more each, a tick at every unit, and one tick fewer between the
last label below 0 and the first above it than their difference: the scale
counts ... -2, -1, 1, 2 ..., a piecewise map cut half a tick beyond -1
(WorkFragDevInteractiondata-015's minutes before and after).

**No scale at all** (`scales.fits_no_scale`, `between_ticks`; the user's
rule, 2026-12-27): two labels or more (one of three) over a tenth of their
range off the scale the others give: the ticks' names are read, where every
tick has one (1217935.1217942-008); else, the numbers rising or falling from
tick to tick, a piecewise map through every tick, each stretch between two
divided evenly (uneven-ticks); else names. A single label off among four or
more is misread, and four on one scale are a scale: it stays, with a
warning. Where every point of the plot stands at a tick the numbers are
names (`charts.tick_names`). Before that a comma among whole numbers is
tried as a decimal point ("1", "1,5", "2"; "2,5x10^9": `scales.decimal_commas`), and a number off the scale and smaller than the
others is no label (the 2 of "CO2" beside 220222_2-166's axis).

**Names by turns** (`alternating.alternating_names`): an x axis whose ticks,
six or more, each have a name centred under them, the odd ones in one row
and the even ones in the next, takes those names; a row nearer the axis that
names the first tick and some others holds the groups that start there, set
before each name ("2.4 0-5", "2.4 5-10" ... "2.5 0-5": 1217935.1217942-008).

**One category** (`lone_names._one_bar_sides`): a plot holding one bar, a
scale along it, with one tick at most on the side the bar starts from, has
one category, named beside the tick or the bar's middle; a violin with its
one tick likewise; a plot drawn as level grid lines alone counts as a frame.

**0 on a log scale**: a label 0 at the foot of a log scale, before its first
power, is the place of 0: points there are 0 (`LogMap.zero_at`,
Liao_Large-scale_Empirical_Study-009, langdon_2022_TELO-019).

**Numbers run together** ("0.2970.2980.299", no space between) are cut at the
ticks as rows of whole numbers are.

**Lone categories, minor ticks and dates** (pdf-stress seed 24, 2026-12-27):

* A plot of one bar or one box is found by the frame's four lines
  (stress-four-line-frame) or by its grid lines alone, the numbers at either
  side; a whisker past the lowest grid line is the plot's foot, its name up
  to 5% of the height further off (stress-grid-right-scale). A name set word
  by word is taken whole (stress-word-by-word-name).
* A name under an upper panel but nearer the top of the frame beneath it is
  that frame's title: the panel's category is named under the column
  (`category_labels._column_foot`, stress-titles-between-rows).
* Two labels with a row of minor ticks on the same line, spaced as a decade
  is, make a log scale (`logs._minor_row_logs`, five ticks or more:
  stress-two-label-log, stress-few-tick-log). Minor ticks midway between the
  numbers make no scale of their own (stress-minor-row).
* Names that are dates each, three or more on one scale, are a date axis
  (`tick_names.names_scale`, stress-twin-dates).
* Runs of 15 single grey dots or more, upright squares, are dotted grid
  lines where three or more, alike, run between the same ends
  (`dotted_rules.dotted_rules`, stress-dot-grid). A lone row of them may be
  a series of points and is read as one (dot-row-squares), and triangles
  and diamonds are always points (dot-row-triangles).
* A symlog scale labelled 0, a decade and the next one may lie on either side
  of 0 (`funcscales._symlog_few`, mpl-symlog-one-side).
* Categories whose names were left out for want of room (`axes.unnamed`,
  after the checks): three names or more on two places in five or more of an
  even row of ticks, or midway between ticks that part the categories (one at
  both ends of the line); the others are numbered by their place, "#2" - or
  named as in another axis of the page with the same names (stress-gg-heat-name-
  of-sibling). Slanted names are matched by their middles or ends, as far off
  their places each (stress-lo-every-other-name). Not where only a place at an
  end has none (EarlyComputerIndustry-067), nor both ends (boxer-15).
* Names between two panels without tick marks are of the panel over them, or
  right of them, where its side is at under half the distance (`labelled.
  _rival_line`, stress-gg-facets-no-ticks). The numbers of a scale found on
  another line name nothing (`_names_of_scale`, stress-pgf-slanted-bin-numbers).
* A scale of numbers without tick marks stands on the feet of the bars where
  one of its numbers is beside them: with no axis at all (`bare_bars`), or
  once the bars are known (`producers.tick_figures.feet_shift`, three bars or more, the
  number within 0.3 of its size). Numbers under the sides of touching bins,
  none at a middle, are a scale (`bare_bars._edge_numbers`, stress-baser-bins-bare).
  Box plots beside a scale with no line, tick or name under them stand on
  categories numbered #1, #2 (`detect_bare_box_axes`, ESEUR-slowpages).

**An axis the user adds** (`--add-axis x 0,100`; `axes/added.py`, called by
`stages.graphs` after the detectors): where a plot has a scale the one way
and the axis line the other way carries neither numbers nor names, that line
is a linear scale from the lower value at its left end (or foot) to the
upper one at the other. The lines level with it in the same row, half as
long as the longest or more, are the same axis for the panels there, and a
panel between those at the ends of the row gets a copy of its y scale
without labels (and of the right-hand one, `facets.twin_rows`):
libprobe-ease-25-009, 4 by 4 panels. A plot with a scale or two names of its
own that way is left as it is; where every plot of a page has one, a warning
says so.

**ggplot2's pseudo-log scale** (`funcscales._pseudo_log`,
Maj-Petr_PhD-154): labels 0 and four decades or more that fit asinh(v / 2)
within 0.0001 of the range, five times nearer than a log scale with its 1
called 0.  10 stands 1.0043 decades over the 0.

**Millions** (`normalise.milli`): "1m" in a column with two labels in
thousands ("10k", "100k") or more, all below it, is 1,000,000.
