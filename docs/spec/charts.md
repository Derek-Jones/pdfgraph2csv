# pdfgraph2csv specification — Bars, lines and other charts without markers

Part of the specification; the contents are in [../SPECIFICATION.md](../SPECIFICATION.md).

## 12. Bars and lines

(Markers crowded outside a graph's box - 100 or more outside, over twice
as many as inside - are reported when they are of one size (80% of them
within 25% of the median size), such as the nodes of the networks drawn
above 2204.07073-010's bars, which the user wants read through the bars'
axes; they do not keep the graph's bars from being reported, as other
markers do. A crowd of mixed sizes is a stippled drawing (panel b of
song2025rigorous-002): those of the crowd's size, up to three times its
median, are dropped; bigger ones, the legend keys, stay.
Likewise, in a graph whose markers are clipped to its box (10 or more),
the symbols in the box drawn with another clipping box are a drawing laid
over the plot when there are 100 or more of them, over twice as many as
the graph's own: the stippled hare and lynx across plot a of
song2025rigorous-002, clipped to the whole figure, are dropped.
And a group of "ticks" in three or more colours, none grey or black, is a
legend's line samples, not an axis.)

For graphs without marker symbols (and, for bars, graphs with markers
too when three or more bars stand on the baseline: bars with labelled
points and lines over them, Seongmin-PhD-036; squares that are short bars
are then no markers; nor are crosses centred on a bar, its error bar over
the edge of a bar of almost 0, 2020.01.30.927558.full-023):

* **A column of values beside the categories** (2028-36058-001-007:
  each social group's mean stereotype valence, 0.47 ... -1.55, printed
  right of its stacked bar): for a graph with a category y axis and a
  number scale along x, numbers starting right of the plot (within 4
  label sizes), in one column (left or right edges within a size), each
  level with a category (within 0.3 of the categories' spacing), for 80%
  of the categories or more (three at least), are one more value of each
  category: a point of symbol `bar` in its category whose x is the
  printed number (no x_coord_low/high: it is exact), its series named by
  `--value-name`, else by the text just over the column, else empty.
* **Bars whose width carries a value** (mpl-varwidth: a histogram of
  unequal bins; mpl-marimekko: columns as wide as their market's share,
  stacked to 100%). A bar over a quarter of the plot wide (under 90%) is
  kept when it abuts another bar (an edge on the other's within 0.75 pt)
  and overlaps none (a background box overlaps the bars). On a numeric x
  axis, bars of widths over 5% apart that abut one another each record
  their span: x is written "min,max" (as floating bar segments are; one
  end 0: the other alone) and y_base holds the bar's foot (a Marimekko
  segment's share is y_coord − y_base).
  Turned on its side (mpl-varwidth-horizontal: the bins up a numeric y
  axis), when no upright bars are found on two number scales: filled
  rectangles standing on the plot's left side (or the line of value 0),
  three or more stacked edge to edge up the plot (each within 0.75 pt of
  the next), none over 90% of the height. Each is a point at the middle of
  its far end; y is written as the bin's top with its bottom in y_base,
  and x "min,max" from its foot (its far end alone when the foot is 0).
* **Horizontal bars**: in a graph with categories up the y axis and a
  number scale along x, filled axis-aligned rectangles at most a quarter
  of the plot's height thick, one end on the plot's left side or on the
  line of value 0; each is a point at the middle of its far end
  (2020.01.30.927558.full-026). The scale may be a log one: a bar then
  stands on the plot's left side, or reaches past it with its clipping
  box ending there - its foot at 0 lies far to the left (2503.15021v1-004:
  forges by SBOM files, 10^2 to 10^4; before, no bars at all). A square or rectangle "marker" centred on
  such a bar (across within 30% of its thickness, along between its foot
  and end) is its outline. Stacked: a rectangle as thick as a bar,
  starting at its end, is the next segment, a point at its own end
  (2305.15675v1 page 7's Fig. 2, shares of four classes: before, only an
  empty graph; its legend does not name the segments yet). A value
  printed inside a horizontal bar is its label (the bar is a candidate
  however far its end, and is no note box).
* A box with no stroke across it takes as its median a small square
  (at most 0.3 of its width) centred on its centre line strictly inside
  it, and one stroke on its centre line from below the box to above it
  (drawn under it) gives both whiskers: Statistica's box plots
  (RankPseudo-RankIndependentObs-282).
* Boxes dodged side by side with no space between them stand for one
  place: the sides that touch (the user's rule, 2026-12-11; x for
  upright boxes, y for lying ones). `output/rows._touching_boxes`: boxes
  of one graph (five points at one x, or one y) in runs whose
  neighbours' sides meet within 0.25 pt or 15% of a box's width (ggplot2
  leaves 10% between them, a hairline between the outlines) and whose
  colours differ; each box of a run stands at the run's middle (for two,
  the middle of the hairline). Applied after `name_box_slots`, which
  names unfilled boxes by their offsets (Seongmin-PhD-044).
  ICSE24_Extrapolation-009's red and teal boxes either side of each t0
  tick: 25, 37.5 ... (the red at tick 25 was 22.656).
* A triangle whose tip lies on the end of a straight stroked line 4 times
  its size or longer (within 0.25 of its size), its middle on the line
  (within 0.2), is that line's arrowhead, no point (`marks/filters/drawn.
  _line_end_head`): axes drawn as arrows, RankPseudo-RankIndependentObs-282.
* Boxes that all end on the line of value 0 are no box plots but bars
  hanging from (or standing on) zero with error bars: the cap inside a
  bar looks like a median, the error bar beyond its end like a whisker
  (2020.01.30.927558.full-023).

* (A bar may be wider than a quarter of the plot on a category axis, up
  to 90% of the categories' spacing and 1% more: 2020.01.30.927558.full-030's
  panel A, three bars 17 pt wide in a 64 pt plot; ggplot2 draws them
  exactly 90% wide, and rounding dropped Strategies of Deception
  UnderLies-016's bars of 8.69 pt against a limit of 8.687. A bar
  narrower than the whole spacing and centred on a category, within 5% of
  the spacing, is a bar too: 2401.16228v1-004's 34.8 pt of 35.65.)
* (Rectangles centred on a bar and as wide, within 20%, are its outline:
  -048's short bars, outlined two drawing steps after their fills.)
* Bars none of which rises 1 pt above the baseline are a line lying on
  it, no bars (ssrn-305481-031: flat dashes of a series at 0 standing on
  the x axis made 21 "bars" of 0.17).
* **Bars**: filled axis-aligned rectangles (an outline may start partway
  along a side: its corners are the points not partway along a straight
  side - madsk-mysql-on-itanium-020's segments, five straight pieces from
  the middle of the bottom; an outline with a point off its bounding box's
  border is none, found at once: ESEUR-161's curves) standing on the graph's baseline
  (the x axis line - also when the plot box reaches past it, within 10% of
  its height: Energy-Efficient_GPU_AllocFreqMan-008's corner ticks, drawn
  outwards, continue the axis lines 1.9 pt beyond the corner - or the
  line of value 0, or reaching below the plot's
  bottom edge with their clipping box ending there: on a log axis a bar's
  foot at 0 lies far below, 2305.15675v1-015's at y = -13 826, and
  2401.16279-023's Figure 6 now gives its 74 bars, named by its legend's
  oblong patches - filled rectangles 4 to 24 pt wide (Excel's are 21.8
  pt: 418878main_FSWC_Final_Report-031's "Robotic", "Human"), 1.5 to 5 pt tall,
  1.8 times as wide as tall or more, two or more in a column in different
  colours, each with a label to its right, are swatches; so are patches
  outlined in another colour, patches up to 10% of the plot's size past it,
  and two or more in a row in different colours, when they have the
  colours of bars - Energy-Efficient_GPU_AllocFreqMan-008's Excel legends
  side by side, 2305.15675v1's legend reaching above its plot - and a lone
  patch of a bar's colour in a legend's frame, a stroked rectangle at most
  15 patches wide round it; band line samples of other colours are none,
  2020.01.30.927558.full-012; a row is taken within one graph's width,
  two figures' legends on one baseline being two rows - 2609.01527v1-004's
  "SMT" patches; patches may stand upright, 1.8 times as tall as wide or
  more, outside the plots, up to half a plot's height under it, and may be
  hatched, keying the hatched bars - 2411.16433v1-050, whose upright
  patches have names of two lines or more, flush left beside them within
  their height, each within 1.6 sizes of the next, read top down: "Main
  Verb + All Nouns"); any key's label set on two lines flush left, the
  key's level between them and their middle level with it (within a
  quarter of a font size), is both lines read top down -
  s10664-022-10192-9-033's "LR (ours)" beside box-plot keys); one point per bar at the middle
  of its top edge, symbol `bar`. A bar's middle (not the whole bar) must be
  within the box: on a category axis the box ends at the outer categories'
  centres. Bars hanging down from the lowest line when it is not 0 (ratios
  plotted from 1x: speedups below 1) count when as wide as the standing
  bars (within 5%) and no deeper than a quarter of the plot. A bar may
  rise above the plot box by a quarter of its height (a chart without a
  frame ends its box at the top grid line; 3485513-020's tallest bars pass
  it), or up to the top of the box it is clipped to when that box is the
  plot's own (sides and foot within 1 pt: matplotlib's axes box,
  2609.07542v1-011's bars of 137 and 131 on a scale labelled to 100); a
  data label set on such a bar (its lines within 2.5 font sizes of its
  top) is read. Bars with rounded corners count: a closed outline of horizontal and
  vertical lines and one to four quarter arcs, each within half the
  shorter side of one corner, every end on the outline's box and the
  straight sides 30% of its length or more (a circle's arcs end on its box;
  matplotlib's FancyBboxPatch rounds all four corners of a short bar,
  48% straight
  too; the soft shadows round 3485513-020's Google Sheets bars have corner
  points inside their box); so do corners rounded by short straight
  pieces (ggplot2 and gnuplot, the user's styles pages "Bars: rounded
  corners"): two square corners or more, every slanted piece within half
  the shorter side of one rounded corner, each corner's pieces bending one
  way, straight sides 30% of the outline or more. Short bars
  that look like squares are bars too, when every square of the graph is
  one of the bars (its path, or the path drawn right after a bar's fill
  at the bar's place: VaskeBeaman2006-Lessonslearned-003's bars of 1,
  as tall as wide, whose square is the outline; or a square whose box is
  a bar's within 0.5 pt, whatever step drew it: heuristics-improve-
  precision-erroneous-010's 16.6 pt segment on a 17 pt bar, and the outline
  squares of Memory_systems_cacheDRAMdisk-051's white segments, once
  reported as "CPU + DRAM" points) or the bars outnumber the other squares (legend keys in
  the bar colours) three to one; the other squares stay. Stacked bars: a
  rectangle as wide as a bar standing on its top is the stack's next
  segment, one point at its own top (2204.07073-010); it may be thin (0.1
  pt or more: Memory_systems_cacheDRAMdisk-051's 0.17 pt grey layers; or
  thinner in a light colour of its own, channels summing to 1.5 or more:
  heuristics-improve-precision-erroneous-010's 0.04 to 0.07 pt "C Arrays"
  layers, and six layers under 0.1 pt in madsk-mysql-on-itanium-020), and
  it may be a vertical line stroked as wide as the bar (butt caps, 0.5 pt
  or more wide: that chart's black "CPU + DRAM" segments; such a stroke is
  only ever a segment, never a bar on the baseline - w21074-042's line
  chart has thick vertical strokes on its axis). Thin segments taken for
  dash markers are segments: a graph whose only "markers" are squares and
  rectangles of its bars has bars. Bars that all run
  the full height of the plot in one light colour are bands shading
  stretches of the x axis, not data; nor are such bands note boxes for
  data labels, so a value printed in a bar inside a band is still that
  bar's label, and a value printed inside a bar belongs to it.
* **Signed ranges of horizontal bars** (workload-icse-2023-007): the
  bars of one colour all left of 0 and of another all right of it (by
  their middles, none across 0), two or more of them with neither end on
  0 (a bar from the plot's left side stands on no 0 either): every bar is
  a range, symbol `bar`, `x_coord` `"min,max"` as below (an end at zero
  left out). A horizontal bar may be a level line stroked as thick as
  the bar (butt caps, 0.5 pt wide or more: matplotlib's hlines), as
  upright bars may be. **Ticks across the rows**: upright strokes in
  another colour than the bars, 0.8 to 2.5 times as long as the bars are
  thick, centred on a row within half its thickness, inside the plot,
  three or more, are values marked along the rows - symbol `tick`, one
  point each at the stroke's x and the row's category (that page's black
  marks, the influence under each workload: 84, 144 and 128). A stroke
  from the plot's foot to its top (within 0.5 pt) is a grid line, no
  tick (phd-thesis-048's panels of one bar, as high as the bar).
* **Horizontal bars in facet panels** (phd-thesis-048): in a panel of a
  facet grid with categories up y a bar may be as thick as 0.95 of the
  row spacing (the whole panel when it has one row). A flat rectangle
  on the base in a row with no bar, as thick as a bar there (within 10%)
  or, with no bars, half a row thick or more, is a bar of 0, one per
  colour. A square drawn by a bar's own path with the bar's box (within
  0.5 pt), left out of the graph's markers, is that bar, no marker - a
  bar 4.3 pt long and 4.7 thick otherwise came back as a square of the
  legend key's look.
* **Plot backgrounds are no bars**: a white rectangle with no outline
  standing on the zero level and reaching the top of the y axis is the
  plot's box (2612.13254v1-029: matplotlib's white axes boxes of the top
  row, whose x axis is the bottom row's, were read as three bars under
  the bottom panels' titles).
* **Long even rows** (`bar_rules.even_row`, libprobe-ease-25-009): on a
  number axis, 20 filled rectangles or more of one paint and width at even
  steps on one foot, each half to 95% of its step wide and not all of one
  height, are bars however thin (0.01 pt), those of no height values of 0.
  (Bins side by side are a histogram's: an empty one is no data.)
* **A bar cut off by the plot's side** (`bar_rules.uncut_ends`,
  pellegrin2021-042): the last or first of a row with gaps between the bars,
  narrower than the others and ending on the plot's side, has its value at
  the middle the whole bar would have (30, not 29.6).
* **Upright bars of 0** (s10664-022-10192-9-032): on a category axis,
  among three bars or more, a filled line of no height (level within
  0.001 pt, three vertices at most: drawn there and back) on a baseline,
  as wide as the bars (within 10%), where no bar stands (overlapping none
  by half its width), is a bar of value 0 in its colour - R draws a zero
  so (MU's and TI's bars printed "0"). A rectangle of no height filled
  and outlined (by its own path or a stroke of the same box) is one too:
  its outline draws the zero (2309.13638-013, geom_col with a black
  outline). Rectangles of no height not outlined, or outlined in white
  (four corners: matplotlib's empty bins and bars, seaborn's white bar
  edges in 2403.16218v4-016) are not read so, but for these: one at the
  middle of its category where every bar stands at the middle of its own;
  one with no outline, in a group of bars of two colours or more each at its
  own place in the groups, at the place of its colour (stress-mpl-group-zeros);
  one at a tick whose number names the bar, the bars apart
  (`numbered_places`). In a panel of one or
  two bars (a facet panel) a zero bar must also be filled in a bar's
  colour (2309.13638-013: each panel's Rare and Common).
* **Event timelines** (CPP-11-06-004: Scientific-Atlanta's ERP
  adoption, graphs/timeline.py): a level line 100 pt long or more
  (stroked, or a filled band up to 1.5 pt thick), three ticks or more
  standing on it or across it (upright, 2 to 20 pt), a date under (or
  over) each - a year, or a month and year - in one row within 4 font
  sizes, every date across its tick and the dates rising along the line,
  and on the other side within 8 sizes a block of lines across each tick
  (lines under 0.8 of a size apart). The ticks need not stand in
  proportion to the dates, so the line is no scale: each tick is a point
  of symbol `tick`, x the date as a decimal year (December 1994 is
  1994.92), its series the event's name (lines joined, a word broken at
  a hyphen joined), y empty (a single unnamed category stands in for the
  y axis). A graph found along the same line (the dates read as a scale,
  the names as categories) gives way, and the marks on it (the
  arrowhead) are no points.
* **Timelines of spans** (1-s2.0-S2001037021003627-main page 4: 27
  storage media, each a bar from the year it came in to the year it went
  out): when the bars standing on the plot's side or 0 are under half the
  bars, and of the rectangles within the plot across, the ones of one
  thickness (within 5%) covering the most length - not the tick marks
  drawn as thin filled rectangles - are three or more, typically twice as
  long as thick or more (not square markers floating in rows,
  emse-20-perf-bugs-033), every one is a span: a point at its right end,
  its left end in base_x (x_coord "start,end"). A white bar framed by a
  band drawn as a filled outline (within 2 pt) has the band's colour (the
  atomic and molecular media, framed in grey and black) and counts as open;
  a bar of another colour keeps it, the band's being its outline (the
  Mini-Disc, grey in a blue frame). A legend of discs and rings names such
  bars by colour, and those of one colour by the disc's ring and by whether
  it is open: grey is "Optical", grey in blue "Magneto-Optical", a grey
  frame round white "Atomic".
* **Floating upright bars** (matplotlib's bar(bottom=...): the user's
  matplotlib-pdf-styles page 28, five ranges): in a chart on a category
  axis where no bar stands on the baseline, three or more rectangles of
  one width (within 5%), one to a column, within the plot, each centred
  on a category, of uneven heights (the tallest 1.2 times the lowest) or
  typically twice as tall as wide (a row of square markers is neither):
  each is a point at its top, y written "min,max" (its bottom and top;
  one end zero, only the other). Several to a column make floating stacks
  (EarlyComputerIndustry-065: rental ranges of each maker's systems,
  starting above 0): when the columns are three or more and each
  column's rectangles stand one over another without overlapping, left
  sides in line, every segment is such a point; a name printed inside a
  segment is its label.  A bar or two standing on the baseline among
  floating columns that outnumber them, as wide as they are and each on
  a category of its own, join them as ranges from the baseline, every
  segment written "min,max" (EarlyComputerIndustry-067: GE's range from
  0 among the other makers' stacks).
* **Horizontal bars in numbered rows** (icsme22-007: rules 1 to 8 up a
  numeric y axis, ggplot2's geom_col turned flat): when x and y are both
  scales and no other bars are found, horizontal bars (stacks too) each
  centred on a labelled y tick within a tenth of the tick step and 0.3 of
  the step thick or more, in two rows or more (grid lines drawn as thin
  filled bands at the ticks are none: Ernkvist_PhD-090).
* **Histograms on numeric categories**: bars standing in more places
  than twice an axis's number categories get their own numbers between
  the labels, as markers do (1217935.1217942-011: counts per n labelled
  0, 10 ... 60, each bar its n, not the nearest label).
* **Waterfall steps** (mpl-waterfall: start and end totals on the
  baseline, six changes between them): on a category axis with bars on
  the baseline, rectangles standing on nothing, as wide as those bars
  (within 5%), each centred alone on a category no bar stands on, two or
  more, read left to right with the bars, each starting where the bar
  before it ends (its bottom at that level, rising, or its top, falling,
  within the tolerance), are steps: each a point at its top, y written
  "min,max" like a floating column's.
* **Candlestick and OHLC charts** (mpl-candlestick, mpl-ohlc; the chart
  step `price_days`, after `box_plots`: a box plot's boxes and whiskers
  look like candles): five or more upright strokes
  in a plot (the high-low lines), 80% of them each with a filled
  rectangle centred on it (within 0.5 pt) inside its span - a candle's
  body - or with a level stroke leaving it to the left and one to the
  right, each at most 0.6 of the spacing between days long - the open
  and close ticks.  A candle gives `candle-high` and `candle-low` at the
  stroke's ends and `candle-body` at the body's top with y written
  "min,max" (which end is the open only its colour says); an OHLC day
  gives `ohlc-open`, `ohlc-high`, `ohlc-low` and `ohlc-close`.  Square
  "markers" made by short bodies go.  An upright stroke reaching from the
  plot's bottom edge to its top (within 1% of its height) is a grid line,
  not a high-low stroke: a scatter plot's squares on vertical grid lines
  are no candles (osdi23-berger page 8).  OHLC days whose open and close
  are level, their ticks of one length (80% of them), are plus markers on
  error bars (stress-baser-tikz-plus-errbars).  Bodies of one height (80% of
  them, not zero) are markers on error bars, not candles (mpl-errorbars
  graph 2): a day's open and close differ.
* **Floating stacks of horizontal bars** (3368089.3417046-009: a
  diverging chart of Likert answers, the neutral share centred on 0): in
  a row, two or more filled rectangles of one thickness, each starting
  where the one before it ends (within the base tolerance), the colour
  changing at each joint, standing on neither the plot's side nor 0. With
  two such rows or more every row of the graph is read as a stack (rows
  starting or ending on 0 included, a lone segment a stack of one): each
  segment is a point, symbol `bar`, whose `x_coord` is its range of x,
  `"min,max"` (the user asked for both ends, written so; an end at zero
  is left out, the other written alone). A segment of no
  width within the row's span - a rectangle of width 0, or a line drawn
  there and back - is a share of 0 and a point too, `"x,x"`. A model
  inclusion chart of Bayesian model averaging is read the same way
  (discrate-023: 22 variables by thousands of models, each included
  variable a red or blue cell spanning its model's share of the
  cumulative posterior probability; 400 647 cells). Stacked segments are
  looked up by their left end and shares of 0 by row and position: that
  chart took 263 s, now about 30 s.
* **Outlined bars**: unfilled stroked closed rectangles (3 or 4 straight
  segments) on the baseline are bars too, when three or more stand there
  (460-201's histogram, R's hist() with no fill colour); they come after
  filled bars, and one within a stroke's width of a filled bar is its
  outline, no bar of its own. They never make stacked segments. One that
  holds a hatch (see marks) is a bar alone too.
* A number
  (with or without %) within 1.5 of its size of one bar only whose value,
  read on the graph's scale, it states (to its last decimal, or within
  0.2% of the axis's range) is that bar's label wherever it stands
  (3832783.3834484-004: "14.31%" moved over the gap between two bars,
  "2.88%" beyond the reach of its own).
* **A line over bars** (2607.25333v1-009: a histogram with its
  cumulative percentage drawn as an orange line, the right scale's
  labels orange): in a graph with a second y scale, the line series of a
  colour no bar has and that the second scale's labels are drawn in
  (black apart) are read too, as `line` points.
* **Groups of bars** (the user asked for tick marks labelled twice):
  bars whose centres lie within twice a bar's width of each other (and
  1.5 times the usual spacing) form a group. A row of three or more labels
  that are not the graph's axis labels - words, not bare numbers, all
  level or all slanted alike (within 30°), each no bigger than 1.5 times
  the axis labels - under the plot (within 8 label sizes) or inside it,
  names the groups: each label points at its group with its middle (level)
  or with its end nearest the bars (slanted: the upper end under the
  axis, the lower end inside the plot, 0.35 em up from the baseline), and
  goes to the nearest group (within half the gap between groups), one
  label per group, nearest first; at least three and 60% of the row must
  find groups. The group's name is every bar's `x_group`
  (Memory_systems_cacheDRAMdisk-051: "1 chan x 1 byte" ... under the GCC
  and BZIP charts' bandwidth labels, "1 x 8-bit x 100 Mhz" ... above the
  PERL chart's bars; every name agrees with its bandwidth, channels × width
  × speed). Not inside the plot of bars on a numeric x scale: words there
  are a legend and notes (2607.25333v1-009's "median 9", "BFS (187)");
  nor when every group holds exactly one category of its own (the words
  under the axis are its title and the next chart's title: gordon_cpu-
  014's "Time since PC was purchased"); nor when categories, fewer than
  half the bars' places, already name the
  groups, every group holding one or more of them: the words under them
  are a legend (2411.16433v1-050's "Core", "Main Verb" under ACT ... DO;
  Energy-Efficient_GPU_AllocFreqMan-008's legend names under Kmeans ...
  geomean, once each group's x_group). On a category axis with more groups (of two or more bars)
  than categories, each category stands for a set of groups: between two
  neighbouring category labels the sets part at the widest gap between
  groups, and a whole group takes its set's category (the first group of a
  set may lie nearer the previous label). A category axis that names only
  every k-th group (boxer 29: R left out the labels of every second pair
  of bars, "[-Inf,0]", "(2,4]" ... "(14,16]"): groups are bars side by
  side touching (gaps under a quarter of a bar's width), every group of
  two or more the same colours in the same order (not the parts of a
  category's group of eight colours: 2407.03385v3's page 16); they stand
  on a grid of slots (the narrowest spacing between them, every other
  spacing a whole number of it within 0.15), each label at a slot's
  middle (within a quarter slot), the labels every k-th slot for one k of
  2 or more. Bars in a labelled slot take its
  label; bars in another take the range of the nearest finite label moved
  by the bins between, when the labels are ranges stepping by their own
  width per slot ("(8,10]" between "(6,8]" and "(10,12]"), else no name.
* **Layers of one bar**: a filled rectangle on the baseline whose every
  side lies within 0.3 pt of a bar already found is that bar's frame
  drawn as a filled band, not another bar (boxer 3: grey frames 0.17 pt
  out from the bars' fills).
* **Stems** (no bars either): stem plots, symbol `stem`, one point per
  stem at its free end (jordan-teh-026: the atoms of Dirichlet process
  draws, their masses on the y axis; S1383762124002030: autocorrelations,
  stems up and down from the 0 line). A stem is a stroked open subpath of
  one straight segment, vertical within 0.01 pt, one end on a baseline
  (the x axis line or the line of value 0, within 0.25 pt), inside the
  plot's x range away from its left and right edges (max(0.3 pt, 0.3% of
  the width): frame, y axis), shorter than 99% of the plot's height (grid
  lines). A stroke of no length on the baseline is a stem of no height (an
  atom of negligible mass). Tick marks are not stems: a stroke on the axis
  line as long as the axis's ticks (within 0.1 pt) at a labelled tick or
  on their run, or four or more strokes of one length evenly spaced on
  the axis line, or on a log scale at whole multiples of its powers of
  ten within 2% (minor ticks: langdon_2022_TELO-019's gnuplot ticks at 2,
  3 ... 9, its foot labelled 0 - a line of value 0 on the plot's foot
  counts as the foot; not on a line of value 0 inside the plot,
  where three autocorrelations two lags apart are all 0.5 pt long). A
  graph is a stem plot only with three or more stems of some height whose
  heights differ by more than max(1 pt, the ticks' length), or that all
  stand on a line of value 0 inside the plot and rise over half its
  height, short of its top (2609.19924v1-0017: 50 MB every 1.5 ms). A
  stroke up to the plot's top within 2.5 pt of its side is an axis line
  set apart, and a dashed one up to the top is a grid line; neither is a
  stem. Its only
  markers may be filled dots of 1 pt or less centred on the baseline:
  Ghostscript draws a round-capped stroke of no length as a dot, so these
  are stems of no height too (jordan-teh-026, 80 of graph 1's 100 atoms),
  and the graph is still a stem plot. With other markers (a stem plot with
  heads, drop lines to markers) the markers are the points.
* **Violin plots with an inner box** (2355585.2355594-006: matplotlib
  violins, every stroke a filled outline), before box plots: at one x
  (within 0.3 pt) thin upright pieces (filled at most 1.5 pt wide and
  0.02 pt tall or more - not wider than tall at 0.8 pt or more, the dots of
  grid lines - or stroked lines; none starting on the plot's edge, the
  ticks), of the colour of the group's widest piece (within 0.3 per channel:
  not the slivers of a red reference line crossing them), some at least
  0.5 pt tall; pieces 1.6 times as wide as the commonest width are the
  inner box (the quartiles), all pieces together the whisker (minimum to
  maximum). A violin outline holds them: a filled closed contour of 20
  edges or more with curves, over 2 pt wide and 0.5 pt tall, centred on
  that x (within 2 pt), holding the whisker (within 1 pt: the density runs
  on past it); groups round one outline (the largest) are one. A short
  level mark centred on the x between the quartiles (1.5 to 6 times the
  box's width) is the median - unless marks at one height (within 0.5 pt)
  are in 80% of the violins marked, a reference line's marks (every violin
  there marked at 10^0, below some first quartiles): then none. Points
  `box-min`, `box-q1`, (`box-median`,) `box-q3`, `box-max` at the violin's
  x; a violin with no inner box gives its minimum and maximum (and median).
  Three violins or more in a graph. The marks inside the violins' outlines
  are no points.  A single box with its median inside, held by a violin's
  body (a filled outline of 20 edges or more, straight or curved, round
  the box and centred on it within 2 pt), is a box plot alone: ggplot2's
  geom_violin with a geom_boxplot inside (icsme22-007, its whiskers of no
  length: the box ends are the minimum and maximum).  More (2355585.2355594-022):
  * Failing upright ones, violins lying down on the rows of a category y
    axis are found the same way with x and y swapped.
  * The outline holds the middle of the group's main piece (the longest
    of the widest); pieces sticking out past it by over 1 pt (a whisker's
    end drawn on past the tip) are dropped. A curved outline of 8 edges
    or more counts when 3 times as long as wide (a violin pointed as a
    diamond).
  * Dashed or dotted strokes are no pieces (a grid row along each lying
    violin, a dashed red line across them); the widest pieces' colour is
    the longest one's (a red line's sliver over a box is as wide as it).
  * (pdf-stress, seaborn-violin-396006cfc931) An outline of straight
    edges counts at 40 edges or more, whatever its width over 0.5 pt
    (seaborn 0.13 draws polygons of about 200; violins of widely spread
    values are narrower than their boxes, 1.7 pt). A median mark may also
    lie inside the box, half its width to all of it, in another colour
    (seaborn 0.13's white line). A level line filled and stroked fills
    nothing and counts as a stroke.
* **Letters of unread names**: a marker flanked closely (within 0.35 of
  their height) on both sides by letters of unread outlined words is a
  round letter ("o", "e") of one (the same page's slanted names); a legend
  key has its name on one side only.
* **S-PLUS box plots** (SamplingDesign_and_Analysis-318): a white filled
  band across a box (under 0.3 of its length thick) is its median, at the
  box's end when it touches it; a whisker drawn as one dashed stroke
  through the box counts with caps within 1 pt of its ends, the caps
  drawn as brackets (their level stroke), the minimum and maximum read at
  the caps; boxes with a band median and whiskers count whatever their
  width (drawn in proportion to the counts).
* **Bars below zero drawn to the plot's foot** (negative-bars-zero-
  5c238b0bc6d9, pdf-stress): base R's barplot() ends its plot at the
  lowest negative bar. A bar from the foot up to the line of value 0,
  among bars standing on that line, goes down from 0: its value is at
  its bottom. So does a bar lower than the tolerance whose top is on the
  line of 0 within 0.01 pt (2411.16433v1-211: 0.25 pt, -0.03), unless it is
  a bar of 0 drawn one step of its program's grid high, every other bar a
  whole number of such steps (2020.01.30.927558.full-048). A rectangle filling the plot box (within 0.15 pt, from the
  y axis line or the box's side) is its background, no bar - a lone
  category's bar may be as wide as the plot (one-bar-134656f72cc6; Octave's
  gnuplot background is 0.1 pt off the frame, pdf-stress bundle of
  2026-12-15, stress-octave-one-bar). A level stroke no thicker than an
  axis line (1 pt) across 90% of the plot or more is the x axis line, no
  horizontal bar (LibreOffice's Excel axis, 0.74 pt: stress-excel-hbar-
  axis). A
  level stroke as long as the y axis's ticks, at one of them, touching
  the axis line, is a tick, no horizontal bar (ggplot2's stroked ticks:
  hbar-ticks-as-bars-82d907f64160).  A lone box with whiskers and its
  median inside, on the one tick of a category axis of one category, is
  a box plot (one-box-966e9c5ccca6), up to 0.9 of the plot wide (ggplot2
  4.0 draws it 0.63 wide: stress-ggplot-one-box). A lone horizontal bar,
  not in a facet panel, may fill the plot's height (stress-baser-one-hbar).
  Likewise a lone violin
  with an inner box of thick strokes - two strokes are enough, a whisker
  and the box - on that tick (stress-seaborn-one-violin); one held by a
  violin outline whose inner box is a rectangle is left to the box plots
  (fuzzing-effectiveness-004).
* **Bars that are no bars**: a bar 1 pt wide or less with three dashes of
  its width over it, each above a gap, is the foot of an upright dashed
  line (Memory_systems_cacheDRAMdisk-788's average); a bar holding line
  samples of two colours or more is a legend box (paper2-011); flat bars
  under 1 pt are a line on the axis on a scale, or five or more on a
  category axis (s10664-023-10339-2-027's two tiny values stay bars).
* **Box plots** (first, before bars, stems and lines; the graph's other
  markers, such as outliers, stay points; never with their values along a
  category axis: Memory_systems_cacheDRAMdisk-051's stacked bar segments,
  over category ticks, passed for horizontal boxes): vertical boxes, five points
  each at the box's centre x, symbols `box-min`, `box-q1`, `box-median`,
  `box-q3`, `box-max` (sarroRE15-008, MSR23_Anisha-003 and
  S1383762124002030 page 9: R's boxplot()). A box is an axis-aligned
  rectangle in the plot (filled or outlined; a fill and an outline within
  0.2 pt of each other are one box, preferring the fill's colour; one of
  no height is allowed), narrower than half the plot (two boxes in one
  plot are over a third of it wide each: 2308.08991-009), with a median:
  a single horizontal stroke spanning its width (within 10%) between its
  bottom and top. Whiskers: single vertical strokes on its centre line
  (within 0.3 pt) running outward from its bottom or top edge; the far end
  is the minimum or maximum (caps not needed); a side without a whisker
  ends at the quartile. Bars with error bars look alike, so a graph is a
  box plot only with two or more boxes whose median lies more than 0.3 pt
  inside both edges and that have a whisker; then boxes without whiskers
  and boxes of no height (just a median line) as wide as those (within
  10%) count too - also one drawn as strokes only, one stroke three times
  over (its two ends and its median; Energy-Efficient_GPU_AllocFreqMan-008's
  box at 1100 MHz, no rectangle drawn). Square and rectangle markers inside a box (its
  rectangle taken for a marker) are dropped. Box points carry their
  rectangle's clipping box, so a whisker clipped above the plot stays with
  its graph (MSR23_Anisha-003's 2012 box). An upright stroke inside the plot
  over 98% of its height, or a light grey one (mean 85% or more, channels
  within 0.05) from its top or bottom edge (within 1 pt), is a grid line
  or a piece of one broken by a box, no whisker (2308.16729-015's ggplot
  lines at each category); MSR23_Anisha-003's black whiskers run on past
  the top, clipped, and its moccasin ones are not grey. Boxes squashed flat (S1383762124002030
  page 9, graph 1: no median clear of the edges) are not found. A graph
  with no whiskers at all is a box plot with three or more boxes whose
  median lies inside (a bar has no stroke across its middle). Failing
  upright boxes, horizontal ones are looked for the same way with x and y
  swapped; their points stand on the box's middle across, the five values
  along x (Statistical_Test_Coverage_for_Linux page 8: six estimates with
  their 95% intervals as grey boxes, a line at each estimate, no whiskers,
  one interval of no width drawn as a flat outline: box-q1 and box-q3 the
  interval, box-median the estimate). A horizontal box may be shorter than
  0.5 pt along x (only its thickness across counts), and a stroke on its
  centre line counts as crossing it (a square with a plus) only within a
  tenth of its length of its ends: 2305.15675v1-015's permutation
  importances, boxes 0.25 to 2.5 pt long with whisker stubs beside them,
  give all 10 features.  A box running out of the plot by more than the
  plot's size, clipped to it (a quartile of 0 on a log scale, drawn at
  y = -14810), keeps its drawn ends, read as 0; such a box with no median
  drawn has its median at that end, and counts only beside a box whose
  median is drawn (ISCME2019Zeinab-008; bars on a log scale run so too).
* **Lines** (no stems either): the vertices of data lines, symbol `line`:
  stroked polylines (pieces that continue each other joined first; a
  curve whose control points lie within 0.02 pt of its chord counts as a
  straight segment: ArianeWuerbach-Phd-219's traces hold about 400 such;
  a polyline of 20 segments or more with no more than one true curve in
  20 passes too, the curves' ends taken as vertices: 2308.00088v1-005's
  spectrum, 3 curves among 468 segments, lost its part from 600 to
  1300 nm),
  dashed lines drawn as many small filled dashes (chained; a vertex where
  the direction changes; on a category axis the line is read at each
  category, as a line's points can only lie there: ssrn-305481-031's
  dashed lines bend a little at many dash joints). **Several dashed lines
  of one colour** (ssrn-305481-031: Excel's three black series, short,
  long and long-and-short dashes): when one in ten successive dashes (by
  x) or more stand side by side, over 2 pt apart, the dashes are parted
  into lines by drawing order - a dash starting 10 pt or more left of the
  one drawn before it begins another line - and dashes as short as 1.8 : 1
  (else 2.5 : 1) count, so the line of short dashes is the third. Each
  such line takes the name of the legend sample of its colour whose dashes
  are most like its own (the share of dashes up to 2.5 pt, times 5, plus
  the difference of the long dashes' median lengths); and **lines converted to outlines** (also closed ones: a path of two
  closed contours, the inner inside the outer, a thin band between them -
  Modern_Directional_Statistics-054's contour pieces - read along the
  band's middle; and dotted lines of dots too square for dashes, 2 pt or
  less, in runs of 8 or more within 6 pt of one another spanning a tenth
  of the plot, none sharing a corner with a dash or lying on a line found,
  none in a crowd (over five dots of any colour within 6 pt) nor an
  axis-aligned square (heat-map tiles: gopinath2014mutations-004,
  ESEUR-slowpages), strays off the line through their neighbours left out:
  logpaper5Rediscoveries-008's W and BadFix); and a dash pattern drawn as
  one path of round-capped outlines, dots or dashes, some bent along the
  line: 8 or more in the plot, 90% of them of one length and area (within
  10%) and one step (30%), read in drawing order through the dots' middles
  or the dashes' ends (fmcad-2016-proceedings page 83)
  (978-3-031-36060-2_2-006: each d3 curve is one filled contour of 1 600 to
  2 300 edges, a staircase of 0.42 pt steps, one loop per overlapping
  short stroke): a filled, unstroked single closed contour of 40 edges or
  more, wholly inside the plot, spanning a fifth of its width or height,
  not an outlined axis-parallel line, long and thin (width = area / half
  the perimeter, at most 3 pt and 2% of the plot's diagonal; half the
  perimeter at least 15 widths; at least 0.05 pt wide: a band of a
  stacked area chart where its value is about 0 has almost no area,
  1-s2.0-S0166497225000653-main-010's widths of 1e-14 pt asked for 10^16
  slices and tens of gigabytes; 2602.03839v2-029's shaded band of 0.003
  pt round its flat orange line gave three duplicate points of it; and
  no shape is cut into more than 100 000 slices each way). Its centre line is the middle of each
  slice across it - vertical slices every half width, and level ones for
  steep parts, each at most 6 widths long - chained from the end farthest
  from the shape's centre (gaps of up to 12 widths bridged; 80% of the
  middles must join), averaged along the chain over a width either way
  (the slices' middles wobble on the steps), and simplified
  (Douglas-Peucker) to within half a width. The original vertices cannot
  be recovered: the points are the trace's corners (25 to 33 per curve
  there; the last ones within 0.5% of the totals printed above the
  charts). **Lines running out of the plot** (ESEUR-intro, R): a stroked
  polyline drawn with the plot box as its clipping box (within the
  tolerance) may have vertices outside the box - R draws every vertex of
  `lines()` and lets the clip hide those beyond the axis limits (the
  semiconductor sales of the smaller regions below the y range set by the
  world total; Wang's counts from 1985, left of `xlim` 1987). It is a data
  line when two or more vertices are inside, and all its vertices are
  reported (as markers clipped out of view are; each vertex keeps the
  clipping box, so it stays with its graph). A clipped piece wholly out of
  view is kept when a line of its colour and width is in view (R breaks a
  line at a missing value: each region's ten months of 1976, before two
  missing months, lie below the plot). Where a line leaves the device
  altogether R cuts it and starts a new polyline where it comes back; the
  two cut ends lie outside the clip box at one x or one y (within 0.01
  pt), are no data, and are dropped as the pieces are joined (E-Commerce
  rises to 1 775 against a y limit of 175: its 1998-2002 counts are not in
  the file, and 14 of its 19 vertices are reported). Lines need three
  vertices; a graph with markers reports no lines: the user does not want
  the regression lines drawn over R scatter plots, nor two-point chords,
  reported. The exceptions: lines named by the legend; and on a graph with a
  scale each side, the curves in the colour of the scale the markers are not
  read on ("The other scale's curve", below). Only a mark or two among three or more lines of other colours
  is a note on them, and the lines are reported too (J41-010: a black dot
  where the overall survival curve crosses 0.5). So are markers all piled
  on one spot (their middles within three marker sizes): they mark where
  the curves start (640000.640010-007's HSPICE symbols, eleven at 0, 0);
  both are reported, less line pieces within the pile (the markers' own
  outlines drawn as open strokes). A stroke with a dash pattern is a
  dashed line, a series apart from the solid ones of its colour (that
  page's dotted "Actual Output" curves). **Reference lines named
  by a legend** are reported beside markers too (`expected_lines`, section 13):
  their two ends are points named by the sample's label
  (agentic-compiler-auto-tuning-reinforcement-learning-008's
  GRPO-1.5B, -3B and -7B baselines, 3.87, 5.12 and 8.46; 2308.04748-008's
  "seed" coverage in three panels). The interpreter records each stroke's
  dash pattern (`dash`, in page points). Failing a legend sample, a level dashed line
  unlike any other across the plot (grid lines come in sets) is named by
  the words written along it inside the plot (on it or within a font size
  over or under it, within its span; set flush with the plot's edge a
  text may pass it by half a size; not a text inside a filled box painted
  over the line, translucent too: a legend's frame - 2406.11717v3-011's
  last legend entry, level with the dashed line under the legend):
  s41586-025-09215-4-005's "Noise
  ceiling", "Ref. 38" and "Cognitive model", in graphs without markers
  too. **Markers all outside the plot** (legend keys over it, a drawing
  beside it) leave its bars or lines to be read (s41586-025-09215-4-005's
  panels b and c, a '+' on each legend sample). Upright strokes at the
  vertices of a line of their colour (within 0.5 pt) are its error bars,
  not stems. **A stroked line may run out of the plot at its ends**,
  unclipped, when 80% of its vertices (three or more) are inside and only
  runs from its ends are out (s41586-025-09215-4-005: panel b's layer-0
  points 3.3 pt left of a y axis drawn outward, panel c's below its y
  range); all its vertices are reported. **Lines printed piece by piece** (Sovinsky-paper-017: Stata
  through PDF-XChange): each piece a two-point stroke; an axis-parallel
  piece is part of a line when drawn within two drawing steps of the piece
  it touches (the line's level stretches), while a line made only of such
  pieces is a grid line or frame - unless it is a staircase: eight steps
  or more, never turning back along x, some upright (J41-010's
  Kaplan-Meier curves, level and upright pieces only); or four or more
  when level and upright pieces alternate throughout, each level 5 pt
  long or more (a step plot of three values: stress-mpl-short-step;
  langdon_2022_TELO-019's gnuplot traces, levels a point wide, are joined
  from pieces instead). A dashed line stroked dash by dash: the
  pieces of one colour and width, in drawing order, whose breaks are five
  or more gaps of one length (0.5 to 1.3 times their median, which is at
  most 3% of the plot's larger side) and otherwise touch, are chained into
  one line; a corner in a gap is where the dashes either side meet when
  extended (turning by more than 2 degrees, the meeting point within the
  gap's x span and no farther from its ends than twice the gap). The
  dashes must run along the line: when more than a quarter of them (those
  0.2 pt long or more) turn by more than 45 degrees into the gap after
  them, they are stems drawn one by one, not a dashed line
  (S1383762124002030 page 7). Solid pieces of different stroke widths
  (the path's line width, rounded to 0.01 pt) are different lines. The
  printer also splits lines into pieces of at most about 12 pt, adds a
  vertex just before most corners, and rounds every vertex to about 0.2
  pt: when one stroked line of a graph has a vertex at every point of an
  evenly spaced x grid from its first to its last vertex (the finest such,
  four steps or more, steps of 1 pt or more, within 0.35 pt), each
  stroked line that runs left to right, starts and ends on that grid, is
  read at the grid points, provided every one of its vertices lies within
  0.4 pt of the line so read; of several grids the one reading the most
  lines is used (a coarser one on a tie). Both lines give their 27
  quarters. Axis-parallel straight lines (grid, axes, frames)
  are not data lines - unless sampled: ten distinct vertices or more on
  one level, each further along than the one before, are a function's
  values (dm-book-596's Beta(1, 1) density, 100 samples at 1 across the
  plot, named in the legend); or four or more, in steps alike (within a
  factor of 4), at the same places as another such line at another
  level, across half the plot or more: series of constant values
  (flat-lines-7f82b6fce9ca, pdf-stress: three of 7 points) - nor lines
  inside a dark framed rectangle within the
  plot smaller than a third of it (an inset or a legend). A line legend (a short line sample in the series'
  style with a label to its right; a row of short strokes 0.3 to 6 pt
  apart, each under 10 pt and the last perhaps only 1 pt, is a dashed
  sample: Sovinsky-paper-017) names the series; only samples centred
in the graph's rectangle grown by a quarter of its size are used (half,
when no other graph of the page is nearer: Sovinsky-paper-017's second
legend row lies 49 pt below a 161 pt plot), so a
neighbour's legend names nothing (logpaper5Rediscoveries-007's right
chart takes Year 1 and Year 2 from its own legend). Arrowheads are no
  data lines: two strokes of one length (within 10%), each under 5% of the
  plot's diagonal, whose tip lies on another line (song2025rigorous-002's
  phase plot: an arrowhead on every yearly step; its 21 corners are the
  (lynx, hare) pairs of panel a) - or whose tip ends a stroke of its
  colour more than twice its sides long, running back between them
  (within 10 degrees): an annotation's arrow, its shaft a curve
  (stress-mpl-annotate-arrow).
* A graph's markers - which decide between points and bars, stems or
  lines - are only shapes that could be reported as its points: not more
  than half the graph's larger side away nor drawn in another plot box,
  and of marker size (`charts.eligible.reportable`, asked by the output
  rows too). The circles of a diagram and dots in
  the other column of Statistical_Test_Coverage_for_Linux's pages 6 and
  11, nearest to the page's only graph, hid its curve; the drawings of
  song2025rigorous-002's panel e hid the phase plot's path.

* **Bars as thick as their rows**: horizontal bars up a category y axis
  may be 0.95 of the category spacing thick (ggplot2's 90%: three
  categories make bars over a quarter of the plot). Wide bars (over a
  quarter of the plot wide) of one colour, edge to edge, with no narrower
  bar, are bars (a histogram of three bins).
* **Box outlines and dot medians**: a box outline of up to 12 straight
  segments (corners repeated, points midway along its sides) is read as
  its rectangle; a filled dot inside a box, centred across it, is its
  median (lattice's bwplot), and one such dot per box longer than twice
  the dot is no marker.
* **Few-point bands**: a band of three or four x positions is a
  confidence band when a stroked line of its fill colour has a vertex at
  each of them between its edges; a fill's closing edge counts whether
  drawn or not.
* **Heat-map tiles in columns and rows**: the tiles' distinct left edges
  times their distinct bottoms (within 0.5 pt) are at most four times the
  tiles; crowded square markers of one size (25 000 in five colours)
  scatter, and are markers.
* **Floating columns among standing bars**: with standing bars among
  them, two floating columns (with the standing ones three or more) are
  floating columns (a range starting just above the baseline reads as
  standing).
* A level stroke under 1 pt thick wholly left of the plot (an outlined
  name's stroke), or reaching just to its left side (a tick mark), is no
  horizontal bar.
* **The other scale's curve** (220222_2-166, `marker_charts._lines_of_other_
  scale`): on a graph with a scale each side, the markers all in the colour
  one scale (its labels or title) is written in, the lines in the colour of
  the other are data too.
* **Filled ticks**: slivers filled along the plot's sides, at the ticks and
  opposite them, three or more to a side, are tick marks and no dashes; the
  shorter ones between them are minor ticks.
* **Lines over stacked areas** (2604.20779v1-027): on a graph with a
  second scale, the data lines in the colour that scale's labels are
  drawn in, which no band has, are read beside the bands (and on that
  scale). A band clipped to a box within the plot may run past the plot,
  unseen there: its vertices beyond its clip box do not keep it from
  being a band.
* **Level curves**: a level polyline of 8 vertices or more drawn clipped
  to the plot is a curve, not a grid line (dpqv-049's uniform densities).
* **Flattened drawings**: a plot holding 500 or more slivers of a drawing
  whose transparency was flattened (glyphs.sliver_paths: a page of 1000
  or more filled pieces 0.3 pt thin or less, 1000 or more specks in 10
  colours or more) gives no points, and a warning says so
  (Flexible-learning-002).
* **Stacked area charts** (economies-open-intelligence-005: plotly through
  svg2pdf, download shares by developer and by country, 16 and 13
  translucent bands). A band is one filled closed polygon of straight
  segments (20 or more) inside the plot, spanning half its width or more,
  whose outline runs left to right along one edge and back along the other
  over the same x positions (within 0.01 pt; each position has one vertex,
  where the band has no thickness, or two). Two or more bands of the same
  x positions, each sharing an edge with another (one's bottom the other's
  top, within 0.05 pt), are a stack; a lone band (a confidence band) is
  not. Each vertex of a band's top is a point, symbol `area`, at the top,
  with the band's bottom in `y_base`. Areas come before every other
  reading of the graph (markers in it are legend keys or nothing); before,
  the thin bands were traced as outlined lines (8 minutes, unnamed). An
  area takes the name of a filled legend key of its colour in its graph,
  whatever the key's shape (circles here), and is never a legend key.
  An edge that passes x positions without a corner there - the lowest
  band's straight baseline, drawn from its last corner back to its first
  (Excel, ssrn-1029383-026) - gives its height at each of them; a curve
  whose control points lie on its chord (within 0.01 pt) is straight
  (Excel draws that baseline as one).  Before, the lowest band was no
  band, and the one above it was read as a confidence band.
  Stacked bands need only 4 x positions (pdf-stress's matplotlib
  stackplot and Octave area() of 7 places, stacked-area-mpl-a36e909a5038
  and stacked-area-octave-e8716aac8668): the shared edges are evidence
  enough; a lone band still needs 10.
* **Areas on one baseline** (`charts.areas.find_baseline_areas`,
  Bach-PhD-132's two coverage curves filled down to the axis, the second
  drawn over the first): two or more bands read as for stacked areas,
  inside the plot and spanning half of it, of different fill colours,
  each bottom level (within 0.05 pt) and all on one level (within 0.5
  pt), none stacked on another and none whose top a separate stroked
  line traces (at 80% of its vertices, within 0.05 pt: the line is
  reported - 1209.1411v2-012's distributions over their own fills).
  Each vertex of a band's top is a point, symbol `area`, with the
  baseline in `y_base`. The step `baseline_areas` (after
  `confidence_bands`) never finishes a graph: its markers are read too.
  An area is named by a legend swatch of its colour (an outlined patch
  may be up to 6 pt tall inside the plot; plain oblongs 5 to 6 pt tall
  are bar segments, 2028-36058-001-007).
* **Smooth lines** (BanditAlgorithms_book-102, pgfplots' `smooth`): an
  open chain of five cubic curves or more, every segment a curve, its
  joints running strictly one way along x, is a data line whose joints
  are its points.
  A chain of 50 curves or more may run back along x if it never turns
  along y: a cumulative count smoothed by Excel (fmcad-2016-proceedings
  page 83, a curve to each of 2408 counts).
* **Dotted lines of slanted dots** (BassModelWithExplanatoryParameters-
  003, Excel): dashes of 1.5 pt or less all slanted one way (within 5
  degrees) are dots; stubbier ones (to 1.8 : 1) join them, and the line
  runs through their middles, simplified to within half a dot.
* **Outlined bars drawn back to their start** (BayesianModelsCog_Reverse-
  EngMind-445): each subpath of an unfilled path that is a rectangle
  closed or ending where it began is a bar outline; level out-and-back
  strokes (bars of no height) and the axis line drawn in the same path
  are passed over. Outlined bars as wide as the filled bars (within 5%),
  three bars or more in all, are kept as a second series; for naming an
  outlined bar shows white (an open square key among filled ones).
* **Crossing pieces** (cbook1_2-1507): in a graph whose only marks are
  crosses or pluses on its lines of their colour (middle within 0.5 pt),
  those marks are the lines' pieces crossing: dropped, the lines read.
* A stroke on the y axis's own line (within 0.5 pt) is no stem
  (BassModelWithExplanatoryParameters-003's Excel axis, 2.6 pt in from
  the plot box).
* **Axis lines and ticks drawn as thin rectangles** (Google-consumer-
  workloads-data-movement-004, Office): a filled strip up to 1 pt wide
  on a y axis line in the plot's left tenth, a "bar" wholly left of that
  line, and one standing on the plot box's foot no higher than an x axis
  line above it (corner ticks carry the axis lines out to their ends)
  are no bars. Filled dashes wholly left of such a y axis line or under
  such an x axis line are tick marks, not a dashed line.
* **Dashed grid lines drawn as filled dashes**: six dashes or more of
  one colour, level and in one row within 0.05 pt, across 80% of the
  plot's width, on a y tick (within 0.5 pt), are a grid line, not data
  (that page's grid rows, all in one path with no drawing order to part
  them, chained into one line zigzagging between them).
* **Outlines of several boxes in one filled path** (outlined_strokes.paired_rings):
  a filled path whose contours pair up, each an outer box and an inner
  one with every side 0.1 to 2 pt in (corners rounded by curves up to
  0.5 pt long; each box three times its band across), outlines boxes as
  bands: no bars, no markers (the same page's segment outlines, seven per
  path, each read as a black bar).
* **Pattern fills**: a fill with a tiling pattern whose tile places one
  picture (not a strip, 65 536 pixels at most) shows the picture's mean
  colour, so that hatched bars and their legend swatch share a colour
  and a name (that page's grey "Other").
* **Confidence bands** (mpl-bands, mpl-band-scatter: matplotlib's
  `fill_between`, seaborn's regplot, ggplot2's `geom_ribbon` and
  `geom_smooth`). A lone band - the polygon read as for stacked areas
  (a corner repeated within 0.01 pt counts once: matplotlib doubles the
  last), with 5 x positions or more spanning a fifth of the plot, half
  its corners or more inside the plot (it may run past it, clipped),
  sharing no edge with another band - whose edges are not level (an
  area filled down to a baseline) and stand apart (0.01 pt) at half its
  x positions or more - over a category x axis, 80% of its x positions
  on the categories' places (a matplotlib violin's outline round its box
  plot is none: stress-mpl-one-violin) - gives two points at each x
  position, symbols `band-upper` and `band-lower`, at its edges.  A band
  smoothed by its program - a few curves among its edges (at most 5%:
  460-314's InDesign-drawn credible band, 3 of 178), its two edges'
  corners at different x positions - is read across at every corner's x
  position (to 0.01 pt): from the lowest to the highest place the outline
  crosses there, straight between corners.  Its two edges (from the
  leftmost corner to the rightmost, and back) must each run one way, and
  it must be the graph's one band (the 41 bands of
  1-s2.0-S0166497225000653-main-010's ggplot stack hold a few curves
  too).  The bands are read for
  every graph (the step `confidence_bands`, after `stacked_areas`, never
  finishes a graph), beside its markers, bars or lines.  A band takes the
  legend name of the line of its colour in its graph; a grey band (red,
  green and blue within 0.02) the name of the one named line inside it
  (schumpeter-001's and wp_21_1036-019's grey ribbons round ggplot2's
  coloured curves).  In a graph with markers, a line inside a band of
  its colour or a grey one (80% of its corners or more over the band's x
  positions and between its edges, within 0.5 pt) is the fitted curve
  the band surrounds and is reported too, whatever the markers' colour
  (in mpl-band-scatter the markers, line and band are all green;
  monotonicity-025's lowess curves among 1 600 dots) - not the band's own
  outline (80% of its corners on the edges within 0.05 pt, or traced from
  the band's path), nor a line joining the markers (80% of its corners
  the middles of markers within 0.25 pt: 2604.19400v1-015's median lines
  through their markers, inside bands of min and max).  The expectations
  of schumpeter-001, 2308.04748-008, monotonicity-025, wp_21_1036-019,
  2602.03839v2-029 and 2604.19400v1-015 gained these points, and so did
  the user's reference CSV of schumpeter-001 (at the user's request; its
  other rows unchanged).
  A corner given twice (matplotlib's stackplot repeats the right-hand
  corner where a band turns back: the user's styles page 54) adds no height;
  a band that needed this is read only when it is 1 pt thick somewhere
  (flat slivers along a plot's foot are no stack: 2602.03839v2-029).
  The lowest band may run back along a straight baseline of two corners
  (ggplot2 through cairo, gnuplot, pgfplots): a band then needs only one
  segment more than its 10 x positions.

* **Ridgeline (joy) plots** (mpl-ridgeline: five densities, each a
  filled area and a black line, over the days up a category axis). In a
  graph with a category y axis of 3 categories or more (or a y axis whose
  labels are all words without digits, read as dates: rows named Jan,
  Apr, Jul, make-test-pdfs.sh's thr-charts.ridges._RIDGE_MIN), evenly spaced
  (within 10%), and a numeric x axis, the stroked lines running left to
  right (5 corners or more, over 30% of the plot) whose lowest corner
  lies within a quarter of the spacing above a category's place are that
  category's ridges; failing lines, the tops of filled areas over a
  level bottom at a category's place.  Ridges at half the categories or
  more (three at least) make a ridgeline plot (the chart step
  `ridgelines`, before every other): each corner is a point, symbol
  `line`, its y written `"category,height"`, the height over the ridge's
  baseline in units of the baselines' spacing, to 1e-4 (a relative
  height: there is no y scale).  Turned on its side (Maj-Petr_PhD-135: a density of
  coefficients for each year, left of an upright baseline at the year,
  the values up a y scale): the x labels (3 or more, evenly spaced) are
  the categories; a ridge is a filled single contour with 5 corners or
  more on one upright side (level in x within 0.02 pt) and the rest on
  one side of it, no wider than the spacing, over 30% of the plot's
  height, its baseline within a quarter of the spacing of a label's
  place; at half the categories or more, three at least, each at its own.
  Each corner of the curve (the farthest from the baseline at each
  height) is a point whose x is written `"category,height"`.
* **Slope charts without markers** (mpl-slope-lines): on a category x
  axis, when no line series is found (a series needs 3 corners), two or
  more straight strokes of two corners each from one category's place to
  another's (within 1 pt) are the lines: each end a point.

A lone category's horizontal bar may fill the plot's height, but a filled
rectangle over 98% of the plot both ways is the plot's own background, no
bar (`bars.find_bars`, pdf-stress seed 14, 37f63b4fab11: matplotlib's
white axes background read as a second bar to the plot's right side).

SPSS draws an upright whisker and its two caps as one line, the pen going
back over itself, and a median as a closed line across its box: the first is
a whisker (`boxes._capped_whisker`), the second a median and no box of its
own (`boxes._less_medians`; zheng-phd-182).

A violin's median mark that is not filled has the colour of its stroke
(`violins._mark_ink`, apiace-msr2024-apistic-007).

Bodies that all stand on one level are bars, not candles
(`finance._ONE_FOOT_PT`, apiace-msr2024-apistic-007).

Two bands of a stack share an edge also where one of them is drawn without
the other's corners on its straight pieces: the edges are held against each
other at the corners of both (`areas._same_edge`, JSS2023_microservice_
evolution-011: matplotlib's path simplifying along 100%).

Bars with a dot before each: where a plot holds as many round markers as
filled rectangles of one width on the line of 0, each dot on the middle line
of its own rectangle, the rectangles are bars, those of no height included
(value 0), beside the dots (`marker_charts._bars_under_dots`,
green-fuzzing-011: 672 bars and 516 dots in 56 plots).

**Bars of 0 not drawn** (`bar_rules.printed_zeros`, 2017-sqj-024): in
groups of bars, each colour at its own place in them and every bar's value
printed at its end, a "0" printed where a missing bar would end is a bar
of 0.

**See-through bars** (`bars._seen_through`, Maj-Petr_PhD-154): a bar on
just the place of another, both painted at an opacity under 0.95 and in
different colours, is a second series, not the first one painted over.

**A contour is no violin** (2001.10488v4-126): an outline mirrored top to
bottom as well as left to right.  **Notched boxes** (ESEUR-227): the median
may be a quartile, its notch then past the box; a notched outline is a box
wherever its median lies.

### 12.1 Error bars (`--errbars`)

An error bar is a straight line through a marker's centre along a page
axis, reaching beyond the marker. A bar's error bar runs along it through
the middle of its end (measured as a marker of 1 pt there): vertical for
upright bars, horizontal for horizontal ones (2020.01.30.927558.full-023,
-026). The four columns `x_low, x_high, y_low,
y_high` give its ends as data values, written with the digits of `x_coord`
/ `y_coord`; both cells of a direction are empty when the point has no bar
in that direction (also for zero errors, which programs draw as nothing or
as a line hidden by the marker). A point with a bar on one side only gets
its own value for the other side.

* **Finding the bars.** Candidate pieces are the straight `l` segments of
  open stroked subpaths (closed ones are marker outlines and boxes) and
  strokes converted to thin filled rectangles, that are within 0.3 pt (or a
  tenth of their length) of vertical or horizontal. Excel rounds its
  coordinates, so its bars lean slightly: (433.14, 303.6) to (433.38,
  306.96); an exact axis-alignment test misses most of them. A piece's
  position is the mean of its two ends.
* For each marker (not bars or line vertices) and each page direction,
  take the pieces whose position is within max(0.15 x marker size, 0.3 pt)
  of the marker's centre line, skipping pieces wholly outside the plot box
  (+/- 0.5 pt: tick marks). Chain pieces that continue each other end to end
  (gap <= max(0.3 pt, 0.1 x size)): matplotlib draws a bar as one segment,
  Excel as two halves that start at the marker's centre. Overlapping pieces
  are not chained (they are the bars of different points at the same x);
  a piece drawn twice is one piece.
* **Colours.** Where the pieces on a marker's line are of several markers'
  colours, the marker takes those of its own colour (base R's five series
  at one x: pdf-stress seed 9, fede8b28941f); a piece in no marker's
  colour keeps them all (black bars on coloured markers), unless it lies
  wholly beyond the plot's edge (within 0.3 pt): seaborn's black x tick
  under each pair of coloured bars at one x kept every series' bars on
  every marker (pdf-stress seed 14, 8cf5fc0d2388).
* A bar's error bar under 1 pt long counts when its middle is at the bar's
  end, within a tenth of its length (2411.16433v1-211: 0.3 pt).
* A chain is not a bar if it spans 90% or more of the plot (grid line,
  axis, frame), does not come within 0.6 x size of the marker's centre, or
  reaches no further than 0.55 x size beyond the centre on either side
  (the strokes of a '+'). A side that reaches beyond gives that end; the
  other side ends at the point.
* **Ownership.** Points at the same x share a centre line, so a chain may
  touch several markers. It belongs to the marker at which one of its
  interior knots lies (Excel's halves meet at their marker), else to the
  marker nearest its middle (a bar drawn in one piece). Each marker takes
  at most one chain per direction.
* **Values.** Map the bar's ends through the graph's axes (a log axis gives
  asymmetric values for symmetric page lengths, as it should); low/high are
  the smaller/larger mapped value. In a graph turned by 90 degrees a
  vertical page bar gives the x range. Category axes give no values. Caps
  (the short strokes across the ends) are not needed for markers and are
  ignored.
* **Line vertices** (lines without markers, symbol `line`): a vertex has
  no size, so a vertical stroke at it could as well be a step of a step
  chart or a drop line; capped bars count, and only vertical ones
  (2204.07073-010's polarisation lines, mpl-line-errorbars). Uncapped
  bars count too when the vertex lies near the middle of the stroke
  (within a quarter of its length: a step or a drop line ends at the
  vertex) and 80% of the line's vertices, three or more, have one
  (s41586-025-09215-4-005's panel c, matplotlib's bars without caps at
  each of 44 layers; mpl-line-errorbars' second panel). Overlapping
  uncapped bars of lines close together go each to the vertex nearest its
  middle, one bar per vertex. The pieces
  within 0.3 pt of the vertex's x, not wholly outside the plot box, are
  chained end to end (gap <= 0.3 pt); a bar is the longest run of
  consecutive pieces of a chain that reaches the vertex (within 0.3 pt),
  is 0.5 pt or longer and shorter than 90% of the plot's height, and has a
  cap at each end: a horizontal stroke within 0.3 pt of the end's height,
  centred on the bar (within 0.3 pt or a tenth of its length), 0.5 pt to
  6% of the plot's width long, the two caps no more than twice each
  other's length. Runs rather than whole chains: a drop line from the
  axis ending at a bar's lower cap continues the bar end to end, and the
  chain has no cap at its foot. A bar already given to a marker at that x
  is not taken again; a bar through several vertices (lines meeting at an
  x) goes to the vertex nearest its middle. A side ending at the vertex
  has no bar (its cells take the point's own value, as for markers).
* **Lone capped bars** (BehavioralNetworkScience-121: the mean +/- standard
  error of each group drawn as a capped bar, an "H" on its side, among
  the jittered points of an R strip chart): a single vertical stroke (of
  a path not also filled: 2401.16279-023's arrows) in a graph, 0.5 pt or longer and shorter than 90% of the plot's height, with
  a cap centred on each end as above but up to 30% of the plot's width
  long (a strip chart of two groups is narrow: these caps are 15%), and
  no marker a quarter of the caps' length or bigger (or of any size
  within 0.3 pt or 0.15 x its size of the bar's middle, when it is the
  only marker on the bar: 120875-008's 2.5 pt dots with 10.2 pt caps;
  jittered dots crowd a mean's bar), line vertex, bar or stem on it (those
  bars are their points'; small jittered dots fall on it by chance, off
  its middle). Graphs with box plots are skipped (whiskers). Each is
  reported with or without `--errbars` as a point at the bar's middle,
  symbol `errorbar`, in the stroke's colour, of no marker size; with
  `--errbars` its ends give y_low and y_high.

### 12.2 Heat maps

* **Hexbin plots** (mpl-hexbin: matplotlib's `hexbin`, counts on a colour
  bar). Five or more filled hexagons (six corners, no curves, convex,
  sides equal within 15%) of one size (within 5%) centred in the plot (or
  within 5% of its size past it), half of them or more one hexagon width
  or height away from another (within 10%; or diagonally, three quarters
  of the larger extent across and half the smaller up), are the tiles of
  a heat map (when no tiles of rectangles are found): each a `tile` at
  its centre, valued by the colour bar like any tile.  The values are as
  close as the colour bar's colours allow (matplotlib's 256 colours over
  counts 1 to 50 read 1 as 1.42 and 50 as 50.18).

* **Colour bars drawn as gradients** (dm-book-596): an axial shading
  painted in a long, narrow box (three times as long as wide or more,
  showing half its axis or more) is recorded as a colour strip of 256
  colours sampled along the box, as the one-pixel images other programs
  draw: pgfplots' colour bars (each a form of one `sh`) value the heat
  maps beside them. The bottom colour reads a little under the bar's
  lowest label (half a sample: −0.0001 on 0 ... 0.04).

* **Colour bars in one picture**: a level strip with stretches of white
  between its colours is a bar for each stretch (`colourbar._parted`,
  Derex_etal_NatHumBeh_2019-004), the title over the first theirs all; a
  bar cut so starts white at its first label. Quarters of a map sharing a
  side share the bar of the one beside it, and a quarter all of one colour
  is read as the others are.
* **Dots up the bars** (the same page's graph i): where each bar of one
  width has a round marker or more on its middle line, and every round
  marker is on one, bars and markers are both written
  (`marker_charts._bars_under_dots`) - not the boxes of a box plot.
* **Framed cells with no colour bar** (rationality-handbook-244, at the
  user's request: "if there is a colour bar, extract the data; if there is
  no colour bar but the cells are framed, extract the data"): when 80% of
  a heat map's tiles or more sit in a frame of their own size (middle
  within a quarter of the tile, sides within 25%) - a ring drawn as a
  filled band (parts `rings`) or a stroked rectangle - and no colour bar
  belongs to the graph, each tile is a `filled-square` (or
  `filled-rectangle`, sides more than 15% apart) of its colour, with no
  marker-size limit. Tiles with a colour bar keep `tile` and their values;
  unframed maps with no bar keep `tile` (the user chose so). Tiles more
  than half a tile apart are two heat maps even when not clipped (the two
  tables side by side, 129 pt apart). A clip at most 1.5 tiles across
  either way is a tile's own, not a map's: base R's image() through
  cairo_pdf clips each cell to itself (stress-baser-heat-clips).

The user asked for heat maps to be read, one point per tile with the value
its colour stands for (Maj-Petr_PhD-077: four ggplot geom_bin2d panels of
grey tiles, counts on log colour bars). In a graph with fifty or more
filled upright rectangles without outline, of one size (within 5%; at most
a fifth of the plot), centred inside the plot, in three or more colours,
half of them or more beside another one tile away (the dots of dotted grid
lines stand apart: 2355585.2355594-006),
each such tile is a point at its centre, symbol `tile` (rows and columns
of the same tiles just past the plot box - within 5% of its size - that
join on to them count too, unless clipped away: the box of an axis of
labels ends at the outer labels, Energy-Efficient_GPU_AllocFreqMan-008's
GPUs 0 and 396 ... 399; gopinath2014mutations-004's edge cells, cut off by
the plot, stay out). A small heat map is one too: a full grid of tiles
(every place of 3 x 3 or more filled, tile against tile within 5%, three
colours or more) whose middles lie in the plot box or on its sides,
within 1 pt - its box runs from the first tile's middle to the last's
when the category names stand at the tiles (2602.04824v1-010's 5 x 5
maps; 2407.03385v3's 6 x 6 and 7 x 7 attention matrices, read as stacked
bars before). Tiles have no marker size (rows: a 5 x 5 map's tiles are
36 pt wide). Other marks on the
tiles' places go, and so do bars no wider than a tile with their middle
within a tile's width of the tiles' area (gopinath2014mutations-004's
smoothScatter columns, and the cut cells of its edge columns, were read
as 16 000 stacked bars). Tiles are no legend keys. Tiles and their
colour-bar values are always reported (`--heatmap`, which once switched
the values on, became the default and was removed at the user's request).

Runs of like cells drawn as one rectangle (a tile wide and a whole
number of tiles high, or the other way round, each within 5%; up to 50)
are cut into their tiles when fifty single tiles or more make the map
and the run starts on their columns (rows) a whole number of tiles from
them (not the segments of madsk-mysql-on-itanium-020's stacked bars):
460-022's 50 x 50 longitude by latitude mesh,
836 cells in 509 rectangles (`parts.split_runs`).

A colour bar may also be a stack of filled, unoutlined rectangles of
one width (or height) abutting along it (within 0.1 pt), in three
colours or more, five times as long as wide or more, with no filled
rectangle within 1 pt of its long sides (not a row or column of
3030207.3030221-007's tables of shaded cells): a stepped legend,
read as a strip of one pixel per run of one colour at the run's middle,
so a tile of a step's colour reads the step's middle value (460-022's
nine steps of log price, `colourbar.rect_strips`).

A colour bar is a gradient image one pixel wide or tall (ggplot draws it
as an inline image, with a PNG predictor; the interpreter records such
images, inline or not, with their placement and pixel colours), or a long
thin image (5:1 or more, 20 pt or longer) whose rows across it are each
one colour (matplotlib: 2308.04785-006's 47 × 945 indexed pixels; its
middle column is the gradient), or such an image painted by a pattern
(Cairo, Mohamed_Rakha_PhD-072: a clip box filled with a tiling pattern
whose content is only "q 3 0 0 21 0 0 cm /x9 Do Q"; the pattern matrix
places the image in the space of the stream using the pattern, and the
image is cut to the clip box - across to its width, along to the pixels
whose centres it shows, the padding rows at each end dropped; an image drawn plainly under a
clip smaller than itself is cut the same way: stress-gg-clipped-colour-bars), with two or
more numeric labels along one long side (within 3 label sizes, within its
length), fitted to a linear or log scale as for an axis; its title is the
text just above it ("count"), which names the value column (the meta
file's `value_name`; section 12.3). The graph's bar is the nearest one beside
the plot: outside it, an upright bar level with half the plot's height
or more, a level bar over half its width or more, within half the plot's
width, and no nearer to another graph. An image set at a slant (its
matrix not axis-aligned) is no colour bar (2308.16729-015's category
names, pictures of text turned 45 degrees under each tick). A
tile's colour is matched along the bar's pixel centres (between the two
neighbouring pixels nearest it in RGB, the image being drawn
interpolated), the gradient carried on to the bar's edges (half a pixel
past the end centres: the darkest tiles lie there), and the place found is
mapped through the bar's scale; a colour farther than 0.08 from the bar's
colours has no value. Values are as exact as the colours: Maj-Petr_PhD-077's
lightest tiles read 0.93 to 1.28 for a count of 1. The ticks ggplot draws
on both edges of the bar (two dashes of one length at one height, 2 to 8
pt apart) are no minus signs of its labels ("1e+06" read as "-1e+06").
A colour bar's scale is multiplied by a power of ten written once past
its top (right) end, matplotlib's offset text "1e7" (also with a
unicode minus), "x10^7" or "·10^7": the notes an axis's end is read for
(text.axis_notes.scale_notes), placed within 3 font sizes of the bar's end
(Energy-Efficient_GPU_AllocFreqMan-008: EDP 2 ... 6 under "1e7"). Each
colour is read once per colour bar, by colour and by brightness
(bar_value, bar_value_luma keep their readings; cleared with each page's
bars) - for tiles, coloured points and picture cells alike (its 24 400
tiles hold 255 colours: 96 s to under 1 s). No package beyond the
standard library is used for colour or geometry. Heat map tiles under a legend key do not make it a point of a
curve. A graph whose y axis is labels only (no line, no lined y axis
there) still pairs with a lined x axis whose line starts at the labels'
column (within 1 pt) and runs along their foot (within 2%): that heat
map's GPU index beside its tiles.
Marks on a tile's place (within a quarter of its size) and fitting in it
(at most 1.1 times its smaller side: Energy-Efficient_GPU_AllocFreqMan-008's
red and yellow circles, 2.9 pt across tiles 0.36 pt high, are points) go, whether or not
inside the plot box (a category axis runs from tick to tick, so corner
cells' centres lie on its edges). A tile may carry a data label (the
value printed in it), and is no note box: 2308.04785-006's correlation
matrices give 186 tiles, each with its printed coefficient as label and
a colour-bar value within 0.011 of it, in a column named
`correlation` (section 12.3).

The printed value is the cell's value when the colour-bar reading agrees
with it, within 3% of it, half a unit of its last digit, or 5% of the span
of the tiles' values (a near-white cell reads coarsely); a cell printed
with a dash holds no value (empty).  A bar's printed value (its data
label) is its height so too, within 3%, half a unit of its last digit or
0.5% of its axis's span; a bar written as a range keeps its ends, and a
number far from the measured value (a stacked segment's own size) leaves
it (the user asked for this: 2310.07991-003, 2604.07769v1-006).

More tile forms:
* Cells edged in white (seaborn's cell separators) are tiles: the white
  edge only parts them (2610.03095v1-019's 1760 cells, 0.006 pt edges).
* A heat map's tile box is a plot box ("heatmap" evidence), so maps with
  no axes of their own become panels of a grid (the panel step).
* The page's one colour bar, right of a heat map whose colours lie on it,
  serves it when no bar stands beside it (a grid of maps, one bar).
* A row of values run together over the cells is split cell by cell; a
  number centred in a tile goes to that tile, however near its
  neighbours, at any size up to half the tile; a tile is no legend swatch
  for the value right of it.
* A line whose every corner is a corner of the tiles outlines cells and
  is no series (the red staircases round 2610.03095v1-019's diagonals).
* Numbers inside a heat map are its cells' values, never tick numbers
  (2604.07769v1-006's correlations).

### 12.3 Points coloured along a colour bar

The user asked for an option (`--heatmap`, now always on) to read the colour (or grey) of ordinary
points through a colour bar beside their graph (horowitz2014-004: the
bottom two graphs colour each processor's point by its year on an
unlabelled jet bar, 1986 ... 2002, beside the right axis). Each graph without tiles that has a colour bar (found and
assigned as in 12.2: beside the right axis, above the plot ...) gives
each of its markers the value its colour stands for on the bar, matched
as for tiles; a colour not on the bar (Figure 1.1.6's grey comparison
points) has none. Lines, stems, box-plot parts and lone error bars get no
value, nor do legend keys (their colour names a series); bars do when
their colour is on the bar (2020.01.30.927558.full-048's "Average" bars,
coloured by their length up to the bar's "≥50").

**Heat maps stored as pictures** (2020.01.30.927558.
full-048: MATLAB's 12 models by 408 datasets, a 556 x 319 pixel JPEG,
read with Pillow when it is installed). A picture placed upright that
fills a graph's plot (90% of it or more, within it but for 2 pt) is a
heat map; its cells lie at a category axis's ticks, or on a linear axis
one per whole unit when the picture spans a whole number of units (2 to
its pixel count, within 5%); each cell is a tile at its centre coloured
by the pixel there. Where no colour bar stands beside the graph, a bar
level with it further right serves (over half the shorter height shared,
80% of the cells' colours on it - a quarter for a picture whose bar's
brightness reads the rest): the row's bar at its right end. A picture
cell whose colour is not on the bar (JPEG keeps colour at half
resolution, so cells under two pixels wide blend their neighbours) is
valued by brightness when the bar's brightness rises or falls all along
it (parula); where both readings exist they differ by 0.7 in median and
1.6 at the 90th percentile on that bar's 0 to 50. The values are as
good as the picture: a cell of 1.4 pixels is partly its neighbours.

A colour bar's title may also be words turned along an upright bar's
right side (within 40 pt), level with it, in one column ("Log likelihood
difference"), starting within 1.2 of their sizes past the bar's labels
(horowitz2014-004's right axis title, two sizes past its bar's years,
belongs to the axis). An axis running along a colour bar's long side (within 1.5
pt, over 80% of it) is the bar's scale, not a graph's axis (it was the
bar chart's y axis beside it); it is dropped after it has claimed its
labels, which would otherwise go to another axis (2308.04785-006). JPEG colour bars are read too.
A long thin picture is first sampled at 64 rows across it (first, last
and evenly between); one uneven by over 0.02 is no strip, and it is not
read whole - JPEGs included, decoded to bytes for the look
(3624062.3624200's page 8, its 14 400 x 1 200 screenshot took 3.4 GB read as a
colour tuple per pixel).
Only a strip drawn thin - at most a quarter as wide as it is long - is a
colour bar here: a strip stretched over a plot is its shaded background
(418878main_FSWC_Final_Report-031's 1 x 2600 image under its 293 x 156
pt plot, a yellow gradient, took the x axis along its foot with it and
no graph was found).

The value column follows `y_coord`. Its name is the value name shared by
the graphs with values (else `value`, as when they differ or none is
found, or the name is another column's):

* the bar's title (the text just above it);
* else what the graph's caption (or title) says colour shows: "colour
  indicates the year", "points coloured by temperature", "colour
  represents density" (the one or two words after the verb, trailing
  small words dropped);
* else what it calls the heat map ("heat map of latency": `latency`) or
  the matrix ("Correlation matrices for ...": `correlation`,
  2308.04785-006), in lower case - not a word for a relation
  ("Heatmap showing the relationship between ...": 2602.04824v1-010's
  column is `value`);
* else `year` when the bar's labels are all whole numbers from 1800 to
  2100 (horowitz2014-004).

The same name heads a heat map's tile values (12.2: Maj-Petr_PhD-077's
column is `count`). The meta file's `value_name` gives each graph's.
Colours are read as exactly as the bar's pixels allow: a 64-colour bar
over 16 years resolves a quarter of a year, so horowitz2014-004's years
come out as 1992.78 and the like; each lies within its legend series'
range (85-90 ... 00-05).

* Heat map tiles may be outlined in any colour (parts.Parts.tiles; once
  only unoutlined or white-edged): 2510.06844v1-039's grey-edged 7 x 7
  matrix. Framed cells without a colour bar (squares, the user's rule for
  rationality-handbook-244) take their printed number as their value.
* A heat map drawn without tiles (`heat_tiles.add_number_cells`): a graph
  with a category axis each way, no tiles, whose numbers stand on
  coloured shapes in three colours or more (`nongraphs.numbers_on_colour`):
  one point per crossing of the categories, its value the numbers within
  half the categories' spacing, clockwise from the top
  ("top,right,bottom,left"), the shape under the first its colour; the
  graph's other marks go. 2510.06844v1-039's lower matrix, each cell cut
  into four triangles (the user asked that each cell's contents be
  reported).
* Points of a line drawn without a clip keep the graph the line was found
  in (their clip is its box): 0609184v2-003's inset curve, its last vertex
  0.1 pt past the inset's box.

* **Thinly framed cells** (2016syllogisms-indvl-diffs-003): a heat map's
  cell filled and outlined in one path counts as a tile when its outline
  is at most a tenth of its smaller side wide (`heat_tiles._thin_frame`:
  0.16 pt round 6 x 5.4 pt cells); with no colour bar, the framed cells
  are written as filled squares in their greys, as rationality-handbook-
  244's.

* **Overlapping hexagons are markers** (Fuchs_PhD-062): hexbin tiles do
  not overlap; when over a tenth of the hexagons lie over another (centres
  nearer than 0.9 of a width), they are markers, not a hexbin plot.

* **Strokes outlined as ribbons** (w11093-031): a thick line drawn as
  filled outlines, each a run of the polyline (one side out, the other
  back, two caps of parallel edges with no corner between them), is read
  along its middle: each corner paired with the nearest point of the
  other side, the joints of the runs joined by colour, simplified within
  half a width (`lines.outlined._ribbon_lines`). A run with round caps and
  joins (Google-consumer-workloads-data-movement-005's Excel lines) that
  is no ribbon as drawn is tried with each run of curves taken as its
  chord (`_chorded`): its spike tips turn back as its caps do, so the
  three pairs of turns back farthest apart are tried as the caps, the
  first whose sides lie within 2 widths at the median and 5 at most
  taken (the median not held to half a width: its joins loop across to
  the other side). Runs that are no ribbons but
  touch, thin and of one colour, are sliced as one outline
  (`lines.outlined._outlined_pieces`). A chain may go past its plot by 10% when 80%
  of its points are inside (a peak over a band's rule).
* **Heat maps have no lines or bars** (2510.06844v1-047): a heat map's tiles
  are kept out of the line finder (cells of one colour down a column were
  chained into "dashed lines"), and rectangles found as bars in a plot
  half covered by tiles (a facet strip's box against its side) are not
  written; they still finish the graph, as before.
* **Traced lines on a category axis** (Ernkvist_PhD-090): when the x ticks
  part categories and the labels stand between them, a line traced from
  dashes or outlines is read at the middle of every slot it spans (within
  0.35 of a slot past its ends), as such a chart bends only there; slots
  in a dashed line's holes (gaps over three times its usual gap, less a
  usual gap at each end) give no point. Each closed contour of an
  outlined line is traced as a run of it when the path as a whole spans a
  fifth of the plot and the run a twentieth. Round-capped dashes are read
  by their two farthest points, moved in by half their thickness
  (`geometry.capsule`), in the plot and as legend samples. A line legend
  is looked for within reach of the graph with its axis labels.
* **Ternary regions** (dm-book-640): filled regions inside a ternary
  triangle are written as "area" points, one per corner, a closing corner
  on the first once; each is named by the legend patch of its fill.
* **Lines beside markers** (FSE21-010): in a panel of a facet grid with
  many markers, lines that the grid's legend names by line samples and
  that join no markers are series of their own, written beside the
  markers, as in the grid's line panels. Elsewhere a named curve among
  markers stays a fitted model and is not written (log-inset).
* **Legends of facet grids** (FSE21-010): a panel of a facet grid looks
  for its line legend within a quarter of the whole grid's size of the
  grid with its labels.
* **Bent dashes** (Ernkvist_PhD-109): a dash folded round a corner of its
  line - a closed outline of 5 to 8 edges, square-capped - is read by its
  ends along its spread and never taken for a stub (half a dashed line's
  dashes at most); filled legend dashes may be up to 2 pt thick. A line
  drawn as one outline of 30 to 39 edges is read when it has a round cap
  at each end (two runs of curves); straight-edged or capless outlines
  need 40 (a stacked area's thin band is no line).
* **Arrow charts** (technology-and-development-exploration-data-031): on
  a graph whose y axis names categories, a filled triangle with an upright
  base and its apex left or right (or an open head, two strokes meeting at
  the apex from the ends of an upright base: base R's arrows(), pdf-stress
  bundle of 2026-12-15 seed 2, stress-baser-open-arrows), on the end of a stroked level line of
  its colour drawn next to it (the apex within 0.5 pt of the line's end,
  centred on it within 0.5 pt), is an arrow: a point of symbol `arrow` at
  its tip with its tail in base_x (x_coord "tail,head"), two arrows or
  more; the marks there are dropped and the arrows named by a legend of
  line samples in their colours.
  The shaft may be a straight curve, its control points on the line
  (matplotlib's annotate(): annotate-arrows-f1697a90122f, pdf-stress). On
  such a shaft (matplotlib's FancyArrowPatch), a head stroked as well as
  filled with round joins is set back from its point by the reach of a mitre at its apex (half the line
  width over the sine of the half angle), so its point is that far beyond
  the apex; a head joined with mitres, or on a straight line (ggplot2's),
  is at its apex.
* **Letter-value (boxen) plots** (vub-tr-soft-20-08-006): over x
  categories, a stack of three filled rectangles or more centred on one x
  (within 0.3 pt), each 0.4 to 0.6 times as wide as the one under it and
  spanning it, in two categories or more: box-q1, box-q3 the widest
  box's ends, box-median a stroked level line as wide as it (within
  0.5 pt), and lv-8, lv-16, ... lower and upper the narrower boxes' ends.
  A narrower level may be drawn as two boxes of its width, one under the
  wider level and one over it, the gap between them exactly that level
  (within 0.3 pt): seaborn 0.13 (stress-seaborn-boxen). Boxes count by
  their middles inside the plot across (a plot box made by the outer
  categories' places: stress-seaborn-boxen-grid); one stack on the tick of
  a one-category axis is enough (stress-seaborn-one-boxen).
  Ends beyond the plot (boxes clipped) are reported as drawn.
* **Error bar caps over a marker** (Teaching-disciplined-softdev-009): an
  upright bar's end inside the marker (within 0.55 of its size) counts
  when level strokes there, joined end to end (a cap drawn in two halves),
  run across the bar 1.2 times the marker's size or wider and centred on
  it. A bar whose both ends lie within the marker counts when each end
  carries such a cap of the same length (within 5%), however wide (up to
  90% of the plot: ggplot2's caps are 0.9 of the points' spacing), unless
  it is a lone capped bar of its own (BehavioralNetworkScience-121); and
  strokes either side of a marker's centre, none on it, are those caps,
  no bar the other way (stress-ggplot-wide-caps).
* **Dashes beside a scale on the right** (ssrn-282172-031, w11093-031):
  the rule taking dashes beyond a y axis line for its ticks holds for an
  axis in the plot's left half only; beside an axis in the right half, a
  chain whose dashes are over 15 pt long (median) is no dashed line,
  unless its pieces run end to end (80% of the gaps 1 pt or less: a solid
  line in pieces, written as solid). A line of 3 corners or fewer within
  2 pt of the plot's left or right side, running half its height or more,
  is that side's axis, no series.
* **Bean plots** (Mohamed_Rakha_PhD-101): over a category x axis of two
  places, two filled outlines of 20 edges or more, of two colours,
  meeting on one upright line (within 0.5 pt), inside the plot across
  (they may run out of it up or down): each half's corners off the middle
  line, inside the plot, are written like a turned ridgeline (category,
  distance from the middle line over the widest such distance of the two
  halves); a level stroke from the middle line into a half is that
  category's `bean-line`; a level stroke across 90% of the plot or more is
  a line at both categories. These points are no legend keys.
* **Boxes standing on 0** (LLMisBoxChocolatesNon-determinis-05): boxes
  all ending on the line of 0 are still boxes, not bars with error bars,
  when a cap (a level stroke centred on the box, narrower than 90% of it)
  stands at a box's foot on 0. Boxes with such caps at both whisker ends
  (at the box's ends where a whisker has no length), two or more of them
  2 pt tall or more, are sure boxes though their medians lie on an end.
* **Violins as outlines** (Krueger_PhD-066): over a category x axis,
  closed stroked outlines of 20 edges or more, each centred on a category
  (within 0.5 pt) with its two sides reaching as far about its own middle
  (within 0.5 pt),
  narrower than the categories' spacing, its width varying (five reaches
  or more, to 0.1 pt), two or more - or one on the axis of one category
  (stress-mpl-violin-outline) - holding no box (a rectangle inside it: a
  box plot in a violin, left to the box plots - stress-ggplot-violin-
  boxes): box-min and box-max
  at each one's ends; the marks inside stay points. Groups of categories
  parted by dashed upright lines across 80% of the plot or more (1 pt off
  every place), each named by the lowest word centred in its span within 4
  font sizes under the plot, the names level: each point's x_group.
* **Notched boxes** (diss_finalfinal-138): a closed polygon of ten straight
  edges, from any corner either way round (ggplot2 starts at the upper
  left: stress-ggplot-one-notched) - across the first quartile, up the right side to the notch, in to
  the median and out, up to the third quartile, across, down the left
  side likewise - is a box from quartile to quartile with its median at
  the notch's waist (its notch may run past the quartiles). Shapes found
  as ridges in a graph that has boxes are no ridges.
* **Heat maps against a range key** (variability-ibm-2006-002): a key drawn
  as an upright picture three times as tall as wide or more, three labels
  or more beside its right side (within 2 font sizes), each pixel row
  taking the nearest label; a picture filling the plot (90%) read in square
  pixel blocks (50 000 at most), each block's middle pixel matching a key
  colour within 0.12 a tile with that label (a range "a to b" as "a,b"),
  other blocks none; half the blocks or more must match. Long narrow
  pictures (as colour strips) are recorded as pictures for this.
  A key whose labels are numbers on one line (within 2% of their range) gives
  each of its rows the value there, to the decimals a row resolves; pieces of
  one bar are one key, and a plot takes the key nearest it
  (1-s2.0-S0166497225000653-main-018).
* **Lines of curves and straight pieces** (variability-ibm-2006-002): a
  polyline of five pieces or more, some of them curves, its joints running
  one way along x, is read through its joints.
* **Level lines of samples**: eight corners or more on one level (within
  0.05 pt), each further along, are a data line (HasanHassan-PhDMarch2023-054).
* **Numbers as line names**: when no words name the samples of a line
  legend, numbers beside three samples or more do, each sample of its own
  colour and number (HasanHassan-PhDMarch2023-054).
* **Lines behind a legend**: a line with three vertices or more, and half of
  all, in the open plot is read whole though others lie under a box in it
  (`lines/stroked._behind_a_box`, pdf-stress seed 23).
* **Series of constant values**: level lines from side to side in colour,
  named by their samples in a legend (`expected_lines`, section 13).
* **Bars of 0** (`bar_rules.zero_bars`): a rectangle of no height at the
  middle of its category, where every bar stands at the middle of its own,
  is a bar of 0; one of a group is left out as before.
* **Log bars**: bars from the plot's side and one ending at 1 all start at
  the side (`_log_side`); bars all from the line of 1 are no ranges.
* **Constant boxes** (`boxes.constant_boxes`): also filled outlines with caps
  (seaborn), caps as wide as the box with a dot for the median (lattice),
  caps in two halves (pgfplots), and outline and median alone (librsvg).
* **Legend grounds**: white rectangles of one size, one over another, each
  with a line sample across its middle, are neither bars nor boxes.
* **Heat maps of whole numbers** (Logemann_MSc-077): a picture whose edge lies
  half a cell before the first number has one cell a whole number; cells
  masked by the picture's mask are left out.

**No data** (pdf-stress seed 24, 2026-12-27):

* A grey line across the feet of the bars and three ticks or more at the far
  side, one over another at the scale's values, are no bars
  (stress-foot-line-bars, pg2c-slow-bars); nor are a legend's white key boxes with a
  line sample in each (`bars._key_grounds`, stress-white-key).
* Grid lines all ending level near the top are no stems
  (stress-grid-only-steps).
* An arrow of three strokes, a shaft and an open head, is a note
  (`stroked._open_heads`, stress-open-arrow).
* Error bars of several markers of one colour on one spot belong to all of
  them (stress-same-spot-bars).
* A letter-value plot's categories may be numbers (stress-boxen-numbered).
