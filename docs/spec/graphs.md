# pdfgraph2csv specification — Graphs

Part of the specification; the contents are in [../SPECIFICATION.md](../SPECIFICATION.md).

## 10. Graphs

* **Not graphs**: a "graph" is dropped when its plot area holds more words
  of running text than `--max-words` (default 20): the text items on one
  baseline are joined into lines, and the words of three letters or more
  in lines of at least three words are counted, the graph's own axis
  labels apart (names beside points, legend entries and notes are
  shorter).  Text enclosed by a border or a filled box (a note describing
  the data; the box smaller than half the plot) is not counted (the user
  asked for this).  Nor is turned or slanted text: prose is set level
  (Memory_systems_cacheDRAMdisk-051's PERL chart holds 48 names such as
  "1 x 8-bit x 100 Mhz" at 45° over its bars).  Real graphs in the test files hold at most 6 such
  words; a page of mathematics, its boxes' rules taken for axes, holds 56
  and 107.  The dashes of such a box's border drawn as small squares are
  no points (squares under a quarter of the box's shorter side: the cells
  of 2308.04785-006's correlation matrices are filled squares round their
  numbers, and their neighbours, as big, are no dashes).
* **Boxes of a ruled form**: a graph is dropped when the frame of rules
  around it (rules 13 pt long or more meeting its box, and those meeting
  them; the frame more than twice its size) holds more than three times
  `--max-words` words of running text inside boxes of those rules (a rule
  above, below and either side), counted as above: a cell of a
  filled-in form whose other boxes hold whole paragraphs
  (2000_005_001_13754-051).
* **Scanned pages** (1953-02_#03-096): a page with one picture over 90%
  of it or more and text only in invisible mode (Tr 3, OCR laid over the
  picture) is a scan; its graphs are in the picture, and its strokes, if
  any, are lines traced from the scan by the OCR program (Acrobat's Paper
  Capture: 177 pieces of grid lines, which with the garbled OCR words made
  a graph of five stems). It is set aside after drawing (`--debug`: "a
  scanned page ... no graph"). A page with any visible text is read as
  usual.
  A graph with a category axis without ticks whose names are the words
  of one heading - all of letters only, on one baseline (within 0.2 of
  a font size), each under 0.4 of a size from the next (a space) - is
  dropped too (download-documents-144: "Other Technology Needs", set in
  small capitals word by word, three categories of a table's cell).
  So is a pair of category axes, one read from words without ticks,
  with an axis line beyond the box by a quarter of its size and 10 pt
  (Memory_systems_cacheDRAMdisk-342: a circuit's "csel" taps in one
  figure paired with the words of a box in the figure above).
  A graph with a category axis each way whose cells (rows by columns)
  hold text in at least half of them is a ruled table and is dropped too,
  and so is one with a category axis each way where one axis names the
  same category at every tick: categories differ, and one word repeated
  is a heading repeated across a page's tables (roache_fundamentals_2009-
  193: Word tables ruled only under their headings and between columns;
  a column of two of them passed for a plot with x categories "R", "R"
  from "R actual" and "R theory" and y categories "actual", "actual").
  So is one with a category axis each way where 80% or more of one
  axis's names (three or more) stand inside the plot box, more than half
  their size in from the edge their axis faces: a chart's category names
  stand outside its box, a table's column of entries within the table
  (no.ntnu_inspera_146721987_149459097-031: a LaTeX table drawn cell by
  cell, white filled cells taken for bars, the second column's entries
  beside a column rule taken for y categories).
  So is any graph whose box holds a grid of numbers (apart from its axis
  labels, and ignoring text under 3 pt or 60% of the labels' size): at
  least 3 columns and 3 rows that each line up 3 or more numbers, with 9
  or more numbers in both a column and a row - unless 80% or more of the
  numbers (9 or more) are each centred in a non-white filled rectangle of
  about one size (0.5 to 1.5 times the median) at least 0.7 of their size
  tall: the cell values of an annotated heatmap or correlation matrix,
  reported as the cells' labels (2308.04785-006) - (axis labels more than half
  a font size inside the box count too: a graph's tick labels are outside
  its plot box, while a table's column can pass for an axis's labels) (a table of numbers whose
  rules and row names, such as t14 ... t28, pass for axes; the user said
  such a table holds no graph).  Point labels are scattered, a bar's value
  label stands alone above it, and stacked-bar segment labels do not line
  up across bars, so graphs do not hold such grids.  A filled square no
  wider than 1.5 pt flush against the end of a filled rule of its own
  thickness is the joint of a table's rules, not a point.
  A table ruled into cells may be open at its sides, three rules or more
  between its columns (`cell_tables._OPEN_UPS_MIN`: LaTeX's "c|c|c",
  2011.11942v1-014).
  A graph lying inside a ruled table, at most half the table's size, is
  dropped too (State_IT_Project_Management_in_UK-056: one row of a table
  was a "plot" whose cell values were categories and a second scale on
  top). A ruled table: five or more unbroken rules of one extent (ends
  within 1 pt; pieces join only where they touch, within 0.5 pt),
  parallel, closed by a border (rules across the whole box at both ends),
  whose box holds a grid of numbers not each in a coloured cell. A plot's
  own grid lines make no such table round it (half its size at most), nor
  do charts of one size side by side, whose frames and grid lines line up
  but are broken between the charts and have no border round them all
  (3276496-020). So is a graph lying 70% or more within ruled tables of
  numbers that together are twice its size or more (w21074-035: one column
  of cells running down through two regression tables, one above the
  other, its x categories two words of the note below). The numbers of a
  table's cells include regression results: significance marks after a
  number ("-.895**", "†") and standard errors in brackets ("(.177)").
  A plot under 12 pt across between scales fitted to two labels each, with
  points at fewer than three places along it, is no graph either: strokes of markers taken for ticks and a legend's
  numbers for their labels (plus-symbols-log-axes: a 60 by 8.4 pt "inset"
  from '+' markers and the legend's 7 and 5, 2 and 4). With points it is a
  thin plot (stress-thin-plot: 12 points, 10 pt high).

* Pair x and y axes whose lines meet at a corner: for each x axis the y
  axis closest to forming a corner, and vice versa, within 8% of the longer
  axis. Axes with lines are preferred to those without. An axis shared by
  side-by-side panels takes part in several graphs. Plot box = (x.lo, y.lo,
  x.hi, y.hi). Only the first gap (the axis line to the end of the other
  axis) must be within 8%; the second may be loose (an axis set off from
  the end of the other), up to half the length of the graph's own axis.
* **Crossing axes**: axes may cross inside the plot, with their ticks and
  labels in its body (spines through the origin; Excel's log axes crossing
  at 1). An x and a y axis line, both with lines, that found no corner
  pair when each runs across the other between 5% and 95% of its length
  and their lengths are within a factor of 3; the pair crossing nearest
  the middles wins. Plot box = (x.lo, y.lo, x.hi, y.hi) as for a corner.
  Other lines round the plot (grid lines at the ends of an axis, a frame
  round the chart) carry no labels and are not axes.
* **Shared axes**: graphs stacked one above the other often carry the x
  labels under the lowest graph only (side-by-side graphs: the y labels
  left of the first). A graph whose axis line has ticks but no labels then
  uses the labelled axis of its column (row) — the pairing above with a
  second gap of more than half its axis length — only if its own axis line
  lies at the end of its other axis (within the corner tolerance), overlaps
  the labelled axis, and has the same number of ticks at the same places
  (within max(0.5 pt, 0.5% of the axis length)). Rows of only two "ticks"
  are the frame's side lines and are ignored. A graph with no ticks of its
  own needs a dark axis line at that end spanning the labelled axis (a line
  of any shade when the labelled axis has no ticks either: ggplot2 facets
  in grey frames). "That end" is the end facing the labelled axis (a left
  axis serves the panels to its right through their left sides). An axis
  beyond the end of another, with its labels in the gap between them, is
  the axis of the plot on the far side and pairs with neither as a corner
  nor as a shared axis. The
  unlabelled tick rows (`bare axes`) and the merged dark lines are kept in
  the page state for this test. Without the test, a graph whose own x axis
  could not be read borrowed the x axis of whatever graph stood below it
  (an Excel bar chart of "Yes"/"No" got the categories of the chart above).
  Stacked panels whose upper panels have a labelled y axis line but no x
  axis line at all (plot d of song2025rigorous-002) are paired by their y
  axes instead (`sharing.in_line_pairs`, which joins a row of panels on its
  first y axis in the same way): a labelled y axis left
  without a graph, on the line of a graph's y axis (the same x, within
  max(1 pt, 1% of its length)) and above or below it with a gap under half
  its length, takes that graph's x axis, provided the x axis reaches it
  and no horizontal line over half the x axis long lies at an end of the
  y axis (a panel with an x axis or frame of its own, as in
  mpl-shared-axes, borrows nothing) - unless that line has the ends
  (within 2 pt) of the line the borrowed x axis lies on and no tick row
  of three or more on it but one at the borrowed axis's ticks (80% of
  them): the shared axis drawn again for the upper panel, unlabelled
  (2020.01.30.927558.full-012, its 0.7 pt ticks at the shared ones;
  mpl-shared-axes's panel ticked elsewhere borrows nothing).
* **Two scales** (section 10.1): a left and a right y axis over one x
  axis are first paired as two graphs with the same plot box.
* **One plot found twice**: graphs whose plot boxes overlap by 85% or more
  of each are one plot; the one whose axes carry more labels stays
  (ArianeWuerbach-Phd-219: a trace plot's own value axis, and the scale of
  the plot at the foot of its column borrowed along the shared iteration
  axis - a rival the panel step no longer makes, its y axis standing
  beyond the panel: grid-panel-scale-bc2e315b758b).
* **Panels that have not both scales beside them** (`graphs/sharing.py`):
  one rule for small multiples labelled along the outer panels only, rows
  on one y scale and stacks on one x scale. A place for a panel is where the
  column of an x axis meets the row of a y axis and no graph is; it holds a
  panel if the page shows one there, by any of these signs; the panel is read
  on the x axis nearest below it (above only if none is below) and the y
  axis nearest at its left (at its right side as well; further right only if
  none is at its left).
  - Framed by dark lines on all four sides (216 panels on one page in the
    corpus), or, where the axes run on along a facet strip at the top and
    one down the right side, the largest box so framed that cuts at most a
    quarter off its top and right (2510.06844v1-028). All other signs hold
    only where no graph covers half the place.
  - A plot box there, a frame of any shade or a light background (within
    4 pt).
  - Open axes: a line along its foot and one up its left side (within 2 pt
    of the column's and row's ends, more by as much as the row's y axis is
    set in from the nearest x axis below it in its column, up to 3 pt:
    2609.19924v1-0017), the left one ticked at two or more of the row's y
    ticks (2020.01.30.927558.full-012's upper right panel; a twin-scale
    plot's right axis with its own x axis, PhysRevResearch.3.033169-009, is
    none).
  - An x axis no graph has, and at its low end (within 2 pt) all the row's
    y ticks without labels, over the same stretch, the panels stepping along
    the row by at most twice the y axis's length (2411.16433v1-066: twelve
    bar charts 24 pt wide, grid lines at 0 ... 3 in each, labelled left of
    the first only, each x axis the chart's zero line above its foot).
  - An x axis no graph has, level with that of the graph at its left and as
    long, a strip as high over both (ggplot2's theme_classic:
    stress-classic-facets).
  - In the row of one graph and the column of another (plot boxes lined up
    within 1 pt), with no axis found at all: its own unlabelled ticks along
    its foot and left edge (within 5% of it across) at the two scales' ticks
    (80% of three or more within 1 pt: matplotlib's subplots(2, 2,
    sharex=True, sharey=True), the user's matplotlib-pdf-styles page 62);
    under a column of one category, one tick there; a background as the
    other panels have; or grid lines at four fifths of both scales' ticks.
  - A frame of a graph's size beside it, holding marks, where the graph's x
    axis is only numbered from its marks (BayesianModelsCog_ReverseEngMind-
    114): on the graph's y scale and its x scale moved along.

  With fewer than four places (a row of two or three) only a plot box or an
  x axis of its own is sign enough. Facet strips (light filled rectangles
  holding words, across a panel box's top or down its right side) are cut
  off the panels, so they are not read as bars; a strip's name stays the
  panel's title. The sides of small multiples - three or more lines as long
  (within 2%), level (within 0.5 pt), side by side, 10 to 30 pt long - may
  carry category axes, which are otherwise 30 pt long at least.
* **Panels stacked on one axis line, each with its own scale**
  (2355585.2355594-006: four violin panels, no space between them, the top
  of one the bottom of the next, a thick border with ticks on both sides;
  the y labels step back at each border): the tick group's labels make no
  one scale, only a category axis; then the axis line is split at the
  panel borders (dark lines ending on it away from any tick) as for small
  multiples, and the split is kept when it gives two or more numeric axes.
  Each panel is a graph over the bottom panel's x axis.
* **Insets**: a graph whose opaque background box was painted over another
  graph; a symbol belongs to the innermost graph painted before it.
* **Assigning symbols**: a symbol belongs to the graph whose box its clipping
  box matches (overlap ≥ 90% of the graph box, clip area ≤ 1.5× graph
  area); else the innermost graph containing it painted before it; else the
  nearest graph. A legend key outside every graph inside a frame (the
  smallest closed path round it, no bigger than a third of the largest
  graph, holding no graph's centre and two or more such symbols) belongs
  to the graph nearest the frame as a whole: 3576042-018 hangs a framed
  two-row legend below each x axis, and its lower row lay nearer the graph
  below. A symbol outside that graph's box whose clipping box
  overlaps the box by less than 10% of the clipping box's area was drawn
  in a plot area that is not a graph found (its axes were unreadable or
  not shared): it is not reported (legend keys excepted). A clipping box
  holding the whole graph (the page's) is no such plot area for a marker
  whose middle is within a quarter of its size of the box:
  SensitizationDegenChanges-010's triangles at 0 stand 0.04 pt below the
  x axis, the page their clip (song2025rigorous-002's stippled hare,
  clipped to the whole figure, stays out).
* **Turned graphs**: a graph is turned (90, −90, 180) when the tick labels of
  both axes read in the same non-horizontal direction - or the page-y
  axis's labels at r and the page-x axis's, not horizontal, at r + 90:
  R's default labels, the y labels along their axis, turned with the graph
  (ArianeWuerbach-Phd-219's trace plots: iteration labels at 90, values at
  180) - and the title found in
  the turned frame is at least as large as any found in the page frame. Its
  data x values come from the axis running down the page and y from the one
  running across.
* **Pages drawn turned**: when 60% or more of a page's characters (60 or
  more) read one turned way (90, −90, 180), three times as many as read
  any other way, the whole page is drawn again turned upright (an initial
  transform) and read in that frame; `rotation` reports the turn and
  `pdf_x`, `pdf_y` are mapped back to the page. Seongmin-PhD-044 (cairo, a
  thesis page set sideways, no /Rotate) turns four ggplot figures 90°
  anticlockwise: their value labels, turned in each panel's own frame as R
  draws them, read across or upside down on the page and defeated the
  turned-graph test of each graph. With fewer characters, or other ways
  mixed in, the texts of a turned page are told by what an upright one never
  has: a caption alone reading down the page; five texts or more reading
  down it (or upside down), words among them and a row of numbers, while at
  most one title and no other words but a category axis's names read any
  other way (an upright chart's x title is level); eight numbers and nothing
  else reading down it. A page turned anticlockwise reads up, as an upright
  chart's y title does: it is one when no text is level and either some are
  upside down or every one, two numbers at least, reads up
  (`stages.setup.page_turn`; pg2c-turned-names, pg2c-turned-names-up).
  Not told: a few numbers alone reading up, and numbers alone reading both
  down and level.
* **Titles over panel pairs**: a graph left without a title looks for one
  over the union of its box and a neighbour's of the same height (to 2 pt)
  a little way off (gap under a tenth of their width); both take it
  (Seongmin-PhD-044: "commons-cli criterion5" over its two panels). The
  figure's caption ("Figure 2: ...", the graphs' own figure number) is no
  such title (2401.16228v1-004). A title set flush left over a pair and
  found by the left panel alone is also the right one's (gap under half
  their width) when the pair's union finds it too (2411.16433v1-066's
  "A. Core" ... "F. Det. + Prep. Overlap" over their PO and DO charts).

An x axis of ticks only (no line) at the foot of a y axis with its line
(within 2 pt; 978-3-031-36060-2_2-006's lineless y axes do not count),
the y axis left of its first tick by at most half its length, pairs with
it, the plot starting at the y axis: ticks hanging from a frame
(2020.01.30.927558.full-048's heat map, ticked only at the experiments'
borders); such an axis is kept beside lined axes elsewhere when none
covers it.

A panel's x axis left without a y axis, on the line of a graph's x axis
(within 1 pt) and beginning within 2 pt of where that one ends - or,
when that graph's y axis is a category axis, after a gap of at most a
quarter of its own length (-048's "Average" bars beside the heat map's
rows) - takes that graph's y axis, along the row: a row of panels with the y scale drawn at
the left only (2020.01.30.927558.full-023: three and four panels).

### 10.0 Labels claimed by two axes

A label claimed by two axes goes to the nearer, but labels that one axis
reads as a numeric scale go to it rather than to an axis that takes them
for categories (a grid line of a plot beside an inset's y labels) - but
never across another claimant's axis line: a label lies on the outside of
its axis, so an axis whose line runs between the label and a second
claimant takes it (Memory_systems_cacheDRAMdisk-051: bar edges inside a
bar chart read as ticks fitted its category labels to log and linear
scales). An axis fitted to two labels gives them up to another claimant
fitting three or more whose line lies apart from its own (0.5 to 4 pt)
and along all of it, even across that line (s41586-025-09215-4-005's
panel c: stray strokes of error bars under the x axis, read as ticks on
a line of their own, fitted 10, 20 and 30, 40; the axis fits all four).
A scale fitted to three labels or more that leaves a shared label out (off
it by over 5% of its range, 0.05 decade on a log scale) yields it to a
claimant whose scale fits it (2308.04748-008: the x axis's 0 under the
plot's corner, straddling the y axis line, taken by the y axis for its
lowest tick; the x axis was left 12 of its 13 labels).

### 10.1 Graphs with a scale on both sides

An axis opposite another with the same series of tick marks (one set
within the other, the ends of the axis counting as ticks: a corner tick
may merge with the frame) repeats its scale, and the two are one scale
(the user asked for this) unless the labels differ: numeric labels that
give other values at those ticks make a second scale; labels that are
words opposite numbers (body text beside the plot) do not.
Labels of each side all of one colour, the two colours different and one
of them neither black nor grey, make a second scale too, whatever their
values (2604.20779v1-027: 0% ... 100% on both sides, the right ones
purple for its purple lines). The ends of the shared axis line may run on
by the other axes' own end ticks drawn along it (their tick length is
allowed besides the 2%).

Two graphs sharing one x axis whose y axes span the same stretch (within
2%; or that both start on the x axis line, whatever their far ends: R
draws each axis() only to its last tick, Seongmin-PhD-036) at opposite
ends of it (each within 2% of an end, more than 80% of the
x axis apart) are one graph with two y scales: the left axis stays `y`, the
right one becomes `y2` (likewise two x scales `x`, `x2` beside one y axis;
in turned graphs the second scale follows its axis). Each series (a legend
name; unnamed series by colour) is read against one scale, decided by, in
order:

1. its legend label: "left", "LHS", "(L)", "primary" → first; "right",
   "RHS", "(R)", "secondary", "axis 2", "y2" → second ("bottom"/"top" for
   x scales);
2. the axis titles: the text beside each axis beyond its tick labels
   (within 40 pt, along the axis; only the column nearest the labels and
   lines within 1.6 text sizes of it: Seongmin-PhD-036's next chart's
   "Deletions(line)" stands 11 pt beyond "Executions"), lower-cased with punctuation dropped,
   containing the series name as whole words in one title but not the
   other ("SRAM area (µm²)" / "CGP/M1 pitch (µm)" place SRAM left, CGP and
   M1 pitch right); else the title sharing more of the series name's
   words (3 letters or more; a word ending in "." abbreviates any word it
   begins: Memory systems_cacheDRAMdisk-062's "Phy. Gate Length" right,
   by "Physical Gate Length", and its two "... Power" series left);
3. colour: tick labels or title drawn in the series' colour on one side
   only (text items carry their fill colour, text read from glyph
   outlines the outlines' colour: PhysRevResearch.3.033169-009's blue
   and red outlined labels; black is ignored);
   When one scale is drawn in a colour another series uses and the other
   in black, series of other colours use the black one (2607.25333v1-
   009's bars on the left, its orange line on the orange right scale);
4. the categories: when the other axis is a category axis and every
   category's name shares a word (3 letters or more) with exactly one
   of the two titles, both titles named, each point is read against
   the scale its category names (2308.08991-009: two box plots,
   "Number" on "Number of developers" at the left, "Ratio" on "Ratio of
   developers" at the right; a point takes the nearest category);
5. otherwise the first (left/bottom) scale, with a warning naming the
   series (only series that are output).

The graph is reported once; its rows carry `axis` (section 4.1), and the
meta file the second scale's range.  A right (top) series' values are
written in the right (top) axis's column, `y_coord` (`x_coord`) empty
(Seongmin-PhD-036's bars under the column Executions).

A series none of these rules places (2605.01575v1-024: the legend
names drawn as outlines, unread) is read on both scales, the right one's
reading in its own column (`rows.unsure_pair`; `cli.column_heads` names it
after the right axis's description, else `y_right_coord`), not guessed
to be the left one; the warning names only series still guessed.
(Seongmin-PhD-036's points, whose scale nothing tells, changed so: their
right readings in a column named Executions or Time(sec).)

### 10.2 Facet grids

A facet grid (ggplot2's `facet_grid`) is a grid of panels with a strip
naming each column along the top and a strip naming each row down the
right side; the x axis is drawn under the bottom row only and the y axis
left of the first column only (Strategies of Deception UnderLies-016:
four grids of bar charts, columns all, none, number, ad_hoc, some, rows
cooperative, unstrategic, strategic). The strips are light filled
blocks (parts.py) holding words, at most 0.35 as thick as long; a
strip's words are read line by line from the top ("Pig Latin" over
"encoding": 2309.13638-013):
* Strips are known by their places too, for grids with row strips: three
  named blocks or more level side by side are column strips, three or
  more one above another in one column row strips, whatever their shape
  (phd-thesis-055: tall column strips with turned names, wide row strips);
  a strip's thickness is its smaller side.
* A cell of a grid with no axis of its own takes the categories of a
  category x axis under it that fall in its span; failing that, with
  turned names under the bottom row, one category at its middle named by
  the turned label whose end stands within a font size right of it
  (phd-thesis-055's free x scales: "getLong (Off-Heap)" under "Off-Heap
  Get").  A lone category's bar may fill 90% of its cell.

* the column strips: two or more level strips in one row (within 0.5
  pt), each within 2 strip thicknesses of the next (grids side by side
  share one line of strips, 32 pt apart);
* the row strips: upright strips in one column, likewise within 2
  thicknesses of each other, the top one meeting the column strips'
  bottom and its left side meeting the last column strip's right end
  (within half a strip's thickness, at least 1 pt).

A row of two or more column strips with no row strips (one row of
panels, as `facet_wrap` or a one-row `facet_grid` draws it;
s10664-022-10192-9-024's seven projects AS ... XD) is a grid of one row:
its cells run from the strips down to the highest x axis under them
within the grid; a strip of a short name, not thin but level with thin
ones and of their height, is one of the row ("UG"). Every cell is read
against the y axis labelled left of the first column: a cell's own "y
axis" whose labels lie right of that axis (the percentages printed in its
bars or the panel's before it) gives way to it, and a cell with no x axis
of its own takes a category axis of two labels or more on the line at its
foot (two slanted names, "Bug" and "Story"). Categories are written
"category,column" ("Bug,UG"). Such a grid takes no title of its own (the
words above the strips may be the page's running head).

A row of column strips with no row strips (a facet_wrap row) reaches
down to the highest x axis under it within its span, but no deeper than
the strips of another grid below it: an upper row whose x axis is shared
and unlabelled otherwise ran down to the lower row's axis and took its
panels (mpl-combo-facet-log: panel d read as b; the rows are then joined,
`_join_stacked_rows`, into one grid).

The last row of a `facet_wrap` may be short: a strip alone in its line,
of the width of a column strip of a row above and under it (within 0.5
pt), is a row of one panel, and the rows stacked above it join it, its
strips under their first columns (s10664-022-10192-9-033: XD alone under
AS, ME and TI; one graph of seven panels).

A column of panels each named by a strip down its right side and none
along the top (ggplot2's `facet_grid(rows ~ .)`; phd-thesis-048's
sixteen panels Alloc ... Volatile Put, the x axis under the last one
only) is a grid of one column: the strips are light filled rectangles
(0.6 to 0.95 grey, outlined or not) holding words, of one left and
right side, stacked within 2 pt, two or more, each beside a stroked
frame level with it whose right side meets the strip's left (within 1
pt), the strip under 0.6 of the frame's width (phd-thesis-048's long
names: 0.42; 16016-065's Stata panels B and D on light blue beside A and
C are panels, about as wide as them). A column whose top panel has a
column strip standing on it (within 3 pt, over half its width) is the
last column of a two-way grid, not a grid of one column: its panels are
graphs of their own (Liyanage_PhD-051's Residual Risk, Mean Bias and
Variance strips down the right of 3 x 6 panels; the user counts 18
graphs a grid). Each cell is read against the nearest numeric x axis below it
spanning it; a cell with no category axis of its own (too few names for
one: a panel of one or two methods) takes as its categories the words
ending within 8 pt left of it, each at its middle. Categories are
written "category,row" ("compareAndSwapInt,CAS").

Rows of panels each named by its own strip (R's lattice, `facet_wrap`),
stacked so that every panel of the upper row ends on a strip of the lower
one, their columns lined up (within half a strip's thickness, at least
1 pt), are one grid (460-066: four districts in 2 x 2). When neither axis
of a cell holds categories, the name in its strip is a second value of
the axis on that strip's side, as a top or right axis's is (the user's
rule, 2026-12-11): the strip over a panel is written in the top column,
`x_top_coord` (460-066's "Mokotow"; BayesianModelsCog_ReverseEngMind-505's
"1" in panel 1), one at its side in `y_right_coord`; so too when an axis
holds categories (Strategies of Deception UnderLies-016: x "win", top
"all", right "cooperative"; once joined, "win,all,cooperative", until the
user asked for a column each, 2026-12-12). Strips in groups, a word
over the first strip of each (s10664-022-10192-9-032: DM, MU, TI, XD
over three strips each), make one grid whose groups name each strip's
panel in a column of their own, `x_top_group` (the user asked for the
panels as one graph with the group names, and for each value in its own
column). Panels without strips,
numbered or titled, put their number or title in the top column when an
axis holds categories, else with the series.

A column of row strips beside a column of panels (`_side_strip_grids`)
takes in the columns of panels further left whose frames are level with
every row's (within 1 pt), each within half a panel's width of the next
(`_columns_left`): one grid. Such columns, named by no strip, are named by
the turned words left of each, between it and the column before (its y
axis title; `_column_title`), written in the top column (the user's
choice, ICSE24_Extrapolation-009's figure 7a: "Relative bias",
"Difference in Rel. bias"). The cells of a grid with no caption take the one figure
and caption the grid's other cells found (`stages/titles.
_share_grid_captions`).

Strips outlined darker (theme_bw), which the graph search does not take
for a grid, name the panels under and beside them all the same
(`strip_named_panels`, after the titles): a light strip - or a white one
outlined - holding words, outlined or not (or words drawn as outlines it
could not read: such strips are numbered in reading order), two or more in
a line or stacked in a column, on a panel's top (within 3 pt, or overlapping by 0.5 pt;
spanning 90% of it) names every panel of its column under it; one on a
panel's right side every panel of its row left of it (`strip_names`).

Lattices are then judged top down, once the titles are known
(`lattice.find_lattices`; the user's rule, 2026-12-16: a lattice is known
by more than how its strips are drawn). The page's graphs are put into
blocks: neighbours in a row (tops and feet level within 1.5 pt) or a
column (one side level, overlapping by 0.8 of the narrower: panels whose
y labels differ in width start apart), under half a panel apart where the second reads the
first one's scale and under 1.25 panels where each has labels of its own,
of one figure (a caption between them parts them: ICSE24_Extrapolation-007's
figures 4 and 5) and of one plotting style (the kinds of mark in each
plot, filled or stroked, curved or not, half of them shared); the cells of
one light-strip grid of the graph search are one block, and two such
grids stay apart. A block is one graph when

- something names its panels apart: the grid's strips, strips outlined
  darker, titles of their own over panels of one category axis that read
  the first one's y scale, in a row (`titles`: 2411.16433v1-050), or
  numbers for such panels untitled, of a value axis, on both scales at
  once, side by side or in a grid (2401.16228v1-004; matplotlib's sharex
  and sharey grids; a column alone stays apart, zheng-phd-129); strips over the columns only
  number the rows from the top (ICSE24_Extrapolation-007's figure 5), and
  strips beside the rows only number the columns; and
- its panels share their scales as a facet grid's do: along each row the
  y scale, along each column the x scale (for panels named by strips, one
  margin is enough: each column on one x scale with every panel its own y
  scale is one lattice, the user's Liyanage_PhD-075, its rows named by
  their own y titles where those differ; ICSE24_Extrapolation-009's
  figure 7a; only where the strip names repeat down the columns or
  along the rows: fuzzing-effectiveness-004's 32 panels each named apart,
  each on its own y scale, stay apart) - the same values at the panels'
  edges (within 1% of the span), or the same category names; the other
  axis may differ (free x scales by column: FSE21-010; categories of their
  own: phd-thesis-055).

A block nothing names apart is judged row by row. A lattice of described
panels (two rows and two columns or more, untitled, each with scales of
its own and a description of its own under its x axis, centred on it
within a quarter of its width; all with one y description and not all
with one x description) is one graph whatever its scales: each panel's x
description is written as its top label, in `x_top_coord`, and the graph's
columns are named x_coord and the shared y description (dpqv-049: 36 base
R density plots, "density" beside each; the user asked for one lattice).
Names set over the top left corner of every panel of a block, at one
place on each, all different, are strips with no box, for untitled panels on both
scales at once (J3-009's Android, Eclipse, Apache, Overall).

ggplot2's strips without a box (theme_minimal): a line over the middle of
every panel, in letters 0.79 to 1.02 times its tick labels' size, all
different, every panel ruled by pale grid lines (`lattice_names._bare_strips`);
in panels no rule found a title for, 0.74 or more (stress-gg-violins-minimal).

The plot box of panels with no axis lines runs as far as their grid lines
(`pairing.on_grid_lines`), also where names of categories stand on grid lines
drawn from side to side: points and violins past the last labelled line are
in the plot (stress-gg-dumbbell-minimal). Bars standing on the first grid
line keep the foot there.

Two plots side by side, each titled at its left at the same place, have each
its own title (`stages.titles._flush_pair`, stress-mpl-titles-left).

Lines of words over a row of panels name them too (`graphs/panel_headings.py`,
2411.16433v1-211, 2411.16433v1-066):

- a line over each panel from its left side, and a heading over each group
  of two panels or more from its first one's ("PO (s-PE: -0.55)" and "DO
  (s-PE: 2.16)" under "A. Core"): the line is written in `x_top_coord`, the
  heading in `x_top_group`;
- a row of untitled panels under such a row, each as wide as one group and
  under it, takes the groups' headings, in `x_top_coord`;
- a line centred over each panel, all different, for panels of one size on
  one scale both ways (heat maps of one category axis too), is their
  titles; a heading centred over the whole row is the lattice's title.
  So where every row of a grid has such lines, all different
  (460-149's strips, 2607.05188v1-008);
- a row with no such lines under a row of as many panels that has them, each
  under one of them, of one figure and on their scales, takes their names,
  in `x_top_coord` (Fuchs_PhD-046);
- four panels or more, each under a numbered figure caption of its own, the
  numbers running on and the captions the same but for the last word, are
  one graph whatever their scales, named by that word (monotonicity-026);
- two figures side by side, as wide, level over 0.95 of the taller, on the
  same y labels, with three words or more of a legend under each the same,
  whose captions differ in one word, are one graph named by it
  (3297663.3310314-007's "Speed" and "Rate" benchmarks).

Titled plots up to 40 pt high, both sides level, on one scale each way, are
neighbours in a column up to 60 pt apart (Stated Preference Methods Using R-189: seven plots 12 pt
high). Letters beside the panels' corners may stand up to 3 pt off one
place, not 1.5, where the panels of each column share an x description
(Complex networks_Principles methods apps-181). A grid of panels on one
scale each way, each described differently under its x axis, needs no y
description beside each (Teaching-disciplined-softdev-012).

Titled panels on scales of their own are one lattice (`_titled_panels`)
in rows and columns described alike, as README.md says, and also: three or
more in one row or column that are all the panels of their figure, on one x
scale or the same category names (ipdps25-1-010, 2511.00915v2-004,
SingleLetter17ICPC-004); six or more with one y description written once
(2612.14811v1-010). A panel up to a tenth wider may stand centred under
another (3624062.3624200-006). Plots are level when their x axes are, a
tick at the corner that lengthens the y axis aside (`_foot`). A legend under a
plot is no description of its x axis (electronics-11-03827-016). A word
flush with the left side of each plot, just over it, names it before a
note inside (`_flush_names`). Two or more headings, each in a colour of its
own over a panel drawn in it, group the titled panels by colour
(`panel_headings.coloured_headings`: 2612.14811v1-010), in `x_top_group`.

The panels that are the whole of one numbered figure and that no rule above
joined, or that stand beside its one lattice (ssrn-4650660-015), are one
lattice when `lattice_names.figure_names` tells them apart, as README.md says:
by titles, sub-captions, letters, a line inside each, or y descriptions (Generalized_Linear_Models_in_R-book-245,
J3-014, Liao_Large-scale_Empirical_Study-009 and -011, 1707.08356v2-018, RankPseudo-RankIndependentObs-065,
3475716.3475783-007). A panel of a full grid whose title was not read takes
the words at the place of the others' (`complete_titles`).
A figure is a lattice too when one line of words over each panel differs in
one place (`_one_wording`), when each row measures one thing
(`_one_a_row`, AER-2022-0522_app-094), and when it is set sideways: turned
upright first (`stages/turned_parts.py`, ArianeWuerbach-Phd-240). Names
under a longer tick than the others' group the names above them
(`axes/nested_names._groups_under`, embeddedsystems-study-181105_en-136).
A full grid with a heading over the middle panel of each row, each column
with its own two descriptions, is a lattice a column, the headings the
panels' names (`headed_columns`, the user's Estimating_ANS_Acuity-009). A
map whose scales run out from the middle both ways is four panels to a
letter, "a Weight 4; Weight 1" (`_letters_beside`, `axes.ticks._steps_back`,
Derex_etal_NatHumBeh_2019-004).
Panels measured in two things stay apart, up their sides, at their right
(2605.17119v1-005) or along lying bars (2612.26678v1-019), unless they are
one column over the same names (Liao_Large-scale_Empirical_Study-011); so do
panels whose title is the description of an axis (10.1515_lingvan-2022-
0035-004) or a title's second line (2408.10327v1-008).

Also one graph: panels one over another on one row of category names, each with a y
description of its own, written in `x_top_coord` (2355585.2355594-011);
untitled panels side by side of one size on one x scale of numbers, one x
description, each with its own y description and the same legend repeated in
every plot, named by the y descriptions (cheyette2024limited-010-12). Rows
named by strips whose top row's panels are titled have their columns named
by the titles (the same file's third page).
The panels of a block that is not one graph stay graphs of their own,
the cells of a light-strip grid keeping their strips' names as
`strip_names` (2510.06844v1-028: every panel on a y scale of its own, the
user's 32 graphs; ICSE24_Extrapolation-009's figure 7a). A lattice read as
one graph writes its strips' names in `x_top_coord` and `y_right_coord`,
its titles or numbers as a numbered or titled facet panel's.

Each cell (a column strip's span across, a row strip's span up) that
holds no graph becomes one (graph step `facet_graphs`, after
`same_plot_graphs`): its x axis the nearest below it within its column's
span, its y axis the nearest left of it within its row's span (so the
left y axis's scale is read afresh in every row), both marked shared.
A grid none of whose cells holds a graph is left alone. The cells of one
grid are one graph in the CSV (one number, the rows cell by cell) and
one record in the meta file (points over all cells; lowest and highest
ticks over the cells). Its title is the line of words just above the
column strips, within 3 strip thicknesses and across the grid (a panel
letter "(A)" left out), not a strip's name. Categories carry the strips'
names (section 4.1, `x_coord`); on a turned grid with categories up y,
`y_coord` carries them.

Facet panels without strips or titles (once the titles are known, after
the graph steps): two or more graphs side by side, none with a title, their plots level
(within 1 pt), each beginning within a quarter of its width after the one
before, every one with a category x axis of the same names in the same
order, the later ones on the first one's y scale (the same mapping, no
labels of their own), are one graph as a facet grid is, each panel named
by its number from the left: categories `"encoding error,2"`
(2401.16228v1-004: ggplot facets of two datasets told apart by colour
only; the user called the figure one bar graph). Graphs already in a
facet grid are left alone, and so are titled panels, which are named
(2020.01.30.927558.full-030's E1 ... E8).

Titled bar panels on one scale (after those): two or more graphs side by
side, each with a title of its own (all different), their plots level
(within 1 pt), each beginning less than half its width after the one
before, every one with a category x axis of the same names in the same
order, the first with a labelled y axis at its left side and the later
ones read on that same axis, are one graph, each panel named by its
title; a bar's category is written with its series between:
`"ACT,Core,A. Semantic Similarity (§7.1.1)"` (2411.16433v1-050: the user
called the figure one bar graph). Panels with scales of their own stay
apart (2020.01.30.927558.full-030).

Also one lattice (the user's figures of 2026-12-25):

* titled panels, all titles different, lettered subfigures too, in rows and
  columns, as tall as each other within a tenth, on number scales of their
  own, with one x description and one y description for all or for each row
  (at the row's start or beside each panel), a panel's own title and words
  in brackets left out of the comparison; all the like panels of the figure
  or none (`lattice_names._titled_panels`: opeq-012, 770400a167-006,
  GovernmentPurchasesPlant-LevelPro_preview-029, 21584_ProofOptimizer_
  Training_-007, Maj-Petr_PhD-071, JSS2023_microservice_evolution-011).
  With no descriptions at all: six or more on one x scale, or eight;
* a grid whose columns are headed by quantities ("90nm") and whose rows have
  level names at their left (`lattice_names._margin_names`,
  Memory_systems_cacheDRAMdisk-895);
* fewer panels than a row holds, titled and of one size, set in the middle
  under the full rows (`lattice._centred_rows`, NameRecall22ICPC-006: three
  over two);
* a full grid of untitled panels that repeat the same legend, named by their
  y descriptions, rows of them as well as one row
  (`lattice_names._one_legend`, Rodrigues_PhD-169: three rows of two);
* titled panels side by side on the same scales both ways with one x
  description, nothing written in any, each with a y description of its own:
  two measures of the same categories (`lattice_names._titled_panels`,
  s10664-023-10339-2-019).

**Scatter plot matrices** (`scatter_matrix.matrix_graphs`, the user's
ESEUR-227): a square of three or more frames each way, of one size and in
line (whole, or their left side and foot alone), with one text on the
middle of each panel of the diagonal, all different, and a number scale for
every row at one end of it and for every column at its top or foot.  Each
panel with anything drawn in it is read on its row's and its column's
scale, markers set as letters of a font counting as drawn (460-196: 10 000
of them); the graphs other steps made there go.  A panel of the diagonal is
read only where names stand under its own foot (box plots); its y scale is
its row's.

**More grids that are one lattice:** a full grid of number panels with one
number each on the middle of the plot, all different
(`lattice_names._inside_names`, 2001.10488v4-126); a full grid of titled
panels of one size on one y scale, their category names the same in any
order (`_names_in_any_order`, 2020.01.30.927558.full-030).  A legend's
entries under the plots describe no axis, whether a block or a whole figure
is judged (2017-sqj-024).

**No graphs:** a column of a table one of whose cells passed for a
category's name (`nongraphs._labels_in_number_column`, 16016-061); a row
of a table strung over plots it reaches only part of
(`_strung_over_panels`, WorkFragDevInteractiondata-019); a legend's words
over a plot, on that plot's own y scale (the same, 2605.17119v1-008).

**The plot's ground** (`pairing._on_ground`, Maj-Petr_PhD-154): with no
axis lines, the plot of number axes is as wide as the filled box its ticks
stand at, where bars stand past the first or last tick.

### 10.3 Polar, radar and ternary charts

Charts with no x and y axes are found apart from the other graphs, before
the page's markers are read (`graphs/radial.py`; made for the generated
mpl-polar, mpl-radar, mpl-radar-polygon and mpl-ternary). A graph of
axes lying half or more inside such a chart is a misreading of it and
goes.

* **Rings**: a stroked path of one closed subpath whose corners all lie at
  one distance from their middle (within 2%), 10 pt across or more: a
  circle (of curves, or of 24 lines or more) or a regular polygon of 3 to
  16 corners (spread evenly within 3°, a radar chart's grid).  Two rings
  or more of one kind round one centre (within 1.5 pt or 1% of the
  radius) are a chart's grid; the largest is its outer ring.  Spokes are
  straight strokes from the centre (within 5% of the outer radius) out
  to half the outer radius or more.
* **Labels**: numbers (not ending in "°") inside the outer ring, or past
  it by under a font size (the outer ring's own label), are radius
  labels; other texts from 0.9 of the outer radius to 4 font sizes past
  it stand round the ring.
* **Polar plot**: three or more labels round the ring ending in "°".
  Their directions fit value = ±direction + offset (mod 360; counter-
  clockwise or clockwise, whichever fits within 3°); where every label
  has a spoke within 5°, the spokes' directions are fitted instead (a
  label's middle stands only near its angle).  x is the angle (degrees as
  the labels count them, 0 to 360; within 10^-5 of 0 or 360, or within
  0.002 pt of that direction, written 0),
  y the radius.
* **Radar chart**: three or more word labels round the ring.  The spokes'
  directions are the polygon rings' corners, else the spokes drawn, else
  the labels' own; each spoke takes the label nearest its direction
  (within half the spacing), and the names must differ.  x is the
  category of the spoke nearest a point's direction, y the value.  Rows
  go spoke by spoke clockwise from the top, each spoke's points in
  drawing order.
* **Radial scale**: the radius labels are paired with the rings: every
  label stands off its ring by one shift (within 0.3 font size), the
  shift tried from each label and ring within a font size (or 6% of the
  outer radius) of each other, the pairing with most labels and the best
  linear fit kept - not each label's nearest ring, which may be the frame
  just past the last grid ring (matplotlib's rmax beyond the last tick).
  The values must fit `value = a·radius + b` within 2% of their range;
  without two pairs, three labels or more by their own distances.
* **Ternary plot**: an equilateral triangle (sides within 6%, 40 pt or
  more) drawn as one stroked closed polygon or as three straight strokes
  meeting at their ends (within 1 pt; looked for among 300 long strokes at
  most), every side of which has two numbers or more outside it (within 4
  font sizes or a tenth of the side, along it to 15% past its ends; a
  number near two sides goes to the nearer).  A number is placed at its
  tick mark where it has one - a straight stroke under a tenth of the
  side with one end on it (0.6 pt) and the other outside, the one whose
  outer end is nearest the number (within 3 font sizes), one number to a
  tick - since a label stands off its tick along the tick's slant; on a
  side with no tick marks, at the nearest end of a grid line on the side
  (a straight stroke from the side into the triangle or across it: a
  label set level with its line's end, mpl-ternary drawn by hand, reads
  0.026 off along a slanted side otherwise); else at its own place along
  the side.  Each side's numbers fit a linear
  scale along it (`fit_axis`, misfits dropped); the corner its values
  rise towards names its component, whose value at a point is v0 + (top
  − v0) · the point's barycentric weight of that corner (v0 and top the
  scale's values at the side's two ends).  The most level side gives x,
  of the other two the one further right y, the third z (the `z_coord`
  column).  Rows go in increasing x.
* **Parallel coordinates** (mpl-parallel): three or more upright axes
  that no graph pairs, each with an axis line, a numeric scale of 3
  labels or more and a name (a text with letters centred on it within
  2.5 font sizes past its foot or its top), of one extent (within 3% of
  their length) and evenly spaced (within 10%).  The records are the
  stroked lines whose corners all stand on the axes (within 1 pt), on
  two or more of them; each corner is a point, x the axis's name, y its
  value on that axis's scale; rows go axis by axis, left to right, each
  in drawing order.  The meta file's x ticks are the first and last
  axis names, its y ticks the first axis's.  Slope charts with one scale
  and dumbbell charts are graphs of axes: their markers are read as
  usual (see 13 for their names).
* **Points**: the marker-sized symbols inside a chart (under 15% of its
  radius or side, within 3% past its edge) are its points; in polar and
  radar charts so are the corners of the data lines and filled polygons
  inside it (spanning 5% of the radius or more; not its grid, not a white
  background, not a ring of another kind, nor an axis drawn right across
  the ring: stress-polar-axes), a polygon's closing corner
  left out, a polygon drawn filled and as its outline taken once (the
  outline), and a line with 80% of its corners on markers (within 1 pt or
  half the marker) left out: it joins them.  Series take the name of the
  text just right of a legend sample of their colour outside the chart
  (a level stroke or a patch under 40 pt; within 1.5 font sizes, level
  within 0.7), when one name is found.
* **Graph record**: the chart's box with its labels (the box of the
  title search, which leaves the chart's own labels out: the "90°" over
  a polar plot is no title), stand-in axes holding its labels for the
  meta file (polar: the angles and the radii; radar: the categories and
  the radii; ternary: the bottom and right sides, the left one as
  `axis2` "z left"), `made_by` "radial (polar)" and so on.  The charts'
  graphs are put among the page's other graphs in reading order and
  numbered with them.

### 10.3a Graphs with an axis that cannot be read

The user asked for this: in a scatter plot of more than four points whose
one axis has numeric labels and whose other axis cannot be read, the
values along the unread axis are written NA, a signal of a problem in the
drawing or in pdfgraph2csv.

* A numeric axis in no graph, fitted to three labels or more, whose line
  meets at a corner (within 1.5 pt or 2% of the shorter axis, plus a tick
  length) a bare axis line of the other direction (ticks with no labels
  read, three or more) makes a graph with an unread axis
  (`graphs/unread.py`, the step `unread_scale_graphs`, after
  `grid_cell_graphs`).  Its map has no coefficients: every place reads
  as NaN, written NA.
* Such a graph keeps its rows only when every row is a marker and there
  are five or more (legend keys aside); otherwise it is dropped whole,
  from the meta file too (mpl-combo-unread-y: eight points with y NA, the
  panel of three points beside it no graph).

### 10.4 How the graphs are kept reliable

The graph steps (10, GRAPH_STEPS) propose graphs; what follows checks,
completes and arbitrates them without changing a well-read page's output.

* **Plot boxes** (graphs/plotboxes.py), found from the drawing before any
  axis is paired: stroked rectangles of plot size (30 by 20 pt or more,
  not 90% of the page), filled light rectangles (each channel 0.7 to
  0.99), and upright clip boxes that five paths or more are drawn in; a
  box seen several ways is one box with each kind of evidence (sides
  within 2 pt). Each graph records the box its rect fits (sides within
  4 pt) as `plot_box`, its evidence; a graph whose rect fits the box it
  lies in one way and falls a quarter or more short of it the other (one
  axis read short), the box covered (80%) by no other graph, has the
  check "plot 40% short of its frame box's height". (A box fitting
  neither way - a page's clip, a frame round several plots - says
  nothing: such checks were 134 false alarms on the regression set.)
  The boxes are evidence inside pairing too. In `corner_pairs`, of rival
  partners for an axis as close as the nearest (within 1 pt each way),
  one whose plot would fit a plot box is taken over one whose plot fits
  none (no regression PDF has such rivals yet). In `panel_graphs`, a
  rectangle spanned by a column's x axis and a row's y axis that fits a
  plot box drawn as a frame (of any shade) or a light background is a
  panel, as one framed by dark lines is, when no graph covers half of it
  (2510.06844v1-028's grey facet cells, found so before the facet step
  finds them again).  A rectangle framed by dark lines is no panel either when its row's
  y axis stands right of it and a graph already covers half of it
  (grid-panel-scale-bc2e315b758b, pdf-stress:
  the top left panel of a matplotlib 2x2 grid, its y axis line run on
  below the plot by the x tick of 2, was framed again with the bottom
  x axis and the y axis of the panel to its right). A clip box alone is no panel: matplotlib clips every
  subplot (2610.30307v1-003's bar chart F paired with the y axis of
  chart E beside it).
* **Composites** (graphs/figures.py) are records of their own, read once
  from the marks the steps leave: a panel grid (the cells of one facet
  grid), a broken axis (its stretches, scales.pieces), a twin scale, an
  inset (a plot within another's, outside any panel grid). The checks and
  the record of why each graph exists ask them what is part of what.
* **Scales of broken axes** are a list of pieces (`PiecewiseMap`: `a, b`
  up to the first cut, then (cut, a, b) for each stretch beyond), any
  number of cuts.
* **Proposals and one way of choosing** (graphs/resolve.py, `settle`). A
  step converted to a proposer puts forward alternatives instead of
  editing the graphs: each proposal names the graphs it takes (its
  parts), either the graph it makes of them (a join, put in place of the
  first part) or none (a keep: a part no accepted keep takes is dropped),
  and the step's own rank. `settle` takes them in rank order, accepting
  each that shares no part with one accepted, and does not clash with it;
  every rejection is a decision against the proposal it lost to, with the
  margin of the two graphs' evidence scores (below), noted on the graph
  kept ("kept over a rival on the same plot (same_plot_graphs) by 5%
  (fragile)"; "(against the evidence)" when the step's rank beat a
  better-scored rival). Converted, with outputs unchanged on the
  regression set:
  * `same_plot_graphs`: a keep for every graph, ranked by the labels its
    axes carry, two graphs overlapping by 85% of each clashing;
  * `broken_axis_graphs`: every join of a lower plot with an upper one
    that may be its broken axis's next stretch, ranked lowest plot first,
    pass after pass (a plot broken twice);
  * `twin_graphs`: every join of two graphs on one shared axis with their
    other axes on opposite sides - a mirrored scale (one graph) or a
    second scale (y2, x2) - ranked by list order, round after round (a
    graph that took in its mirrored scale may then take a second scale;
    a join put off so is no decision).
  The facet step's join of stacked rows relabels neighbouring grids as one
  and has no alternatives to choose between; it stays as it is.
* **The resolver** (graphs/resolve.py, the last graph step
  `resolve_graphs`) makes the proposals one consistent set: no two graphs
  of the same pair of axes, no plot read twice (each over 80% of the
  other, neither a panel grid's cell, an inset or a twin's). Each
  proposal is scored on its evidence: a point a label read (ten a scale
  at most), up to 5 a scale for labels on their scale (none when the
  largest residual is a tenth of their range), 0.2 a tick (ten a scale),
  5 for a plot box fitting its rect. Of a conflicting pair the better is
  kept and the decision noted on it with its margin (the score difference
  over the larger score: "kept over a rival on the same plot by 12%",
  "(fragile)" under 10%); `--debug` reports each. On the regression set
  (1,116 graphs, 461 of them fitting a plot box) no conflict is left by
  the steps: the resolver is the
  net under them, and the place a step's proposals are to be arbitrated
  as steps are turned into proposers.
* **Strict invariants** (graphs.invariants.strict_problems) hold of every
  graph after every graph step: a plot box with area, axes of their own
  direction, finite scales, a broken scale's cuts in order inside the
  plot. With PDFPOINTS_CHECK_MODEL set a step that breaks one stops the
  run, naming the step; the whole regression set passes.
* **Soft checks** once the graphs are found (graphs.invariants): a tick
  label read by two graphs' axes (neither lending a shared scale), two
  plots over each other (over half the smaller, neither an inset nor a
  panel grid's cell; an inset lies within its host's plot, or 80% of it
  does and it is at most half the host's area - horowitz2014-004's Vdd
  inset pokes 12 pt out of its host), an axis reaching past its plot by
  over half the plot's length and 20 pt.
* **Checks once the points are mapped** (stages/validate.py): over a
  tenth of a graph's points (three or more) outside every plot box of it
  (past 5% of its width or height and 3 pt; a facet grid's cells are one
  graph's; the plot stretched over plot boxes standing on its sides,
  `plot_reach` - 2204.07073-010's grey bands rising above its spine,
  drawn 0 to 100, the network diagrams above read on its scale; points
  drawn outside their own clipping box, out of view, not counted -
  MSR23_Anisha-003's outliers above the y limit, ESEUR-intro's lines
  leaving the plot); labels off their scale (the largest gap between a
  label's value and the scale at its tick over 2% of the labels' range,
  in decades on a log scale; three labels or more, no written multiplier
  or offset; labels whose prefix steps up compared in the unit of the
  lowest - horowitz2014-004's 1, 2, 5 GHz after 500 MHz); two or more
  numbers within two font sizes outside a scale axis's line, along it,
  that no axis took. Over half the points outside, or labels off by over
  10%, is also warned of ("warning: page 1 graph 5: y labels off their
  scale by 45%: it may be misread"). What they found on the regression
  set and how each was settled: the note misreadings-2026-12-11.md of the Project.
* All of these are written at the end of the graph's line in the record
  of why each graph exists ("figure: ...", "checks: ..."); none changes
  the points.

Drawing wholly outside the page's crop box (or media box, by more than
1 pt) is dropped before anything is read (`pipeline._drop_off_page`):
electronics-11-03827-016 draws a whole figure below its page.

A heat map's block of tiles filling a graph's box lets it take column
names from the labels under another matrix below it (`nongraphs.
_axis_astray`: 2510.06844v1-039's upper matrix).

A graph with no title takes as its title the one line of words inside its
plot at the top (within 2 font sizes), not a number, with no legend key
level with it before it and no line under it (`stages.titles.
_inner_title`): 0609184v2-003's "LoveLetter" ..., 0802.2306v1-004's
"netbeans-4.1: AC" ...

A row of strips holding words, each standing on a panel's frame of its
width, is a row of column strips even when not thin; words over the row,
each starting over a strip, name groups of strips (`facets._grouped_columns`:
s10664-022-10192-9-032's DM, MU, TI, XD). That page's panels are not yet
read as one graph.

Stacked bands (w11093-031, `bands.stacked_band_graphs`): graphs on one x
axis whose y scales stand on the frame's sides, labelled over stretches
that do not overlap, in a frame cut by full-width rules into as many
bands, each scale's labels in a band of its own: a graph per band, its
plot the band, read on its own scale, in reading order. A band is titled
by the one block of lines centred in it (`stages.titles._band_title`); a
title candidate inside another graph's plot is that graph's (unless this
graph is an inset in it).

Panels on one category y axis with the same category x names, each named
by different words set under its x names, are titled by them
(`facets.under_named_rows`: 2016syllogisms-indvl-diffs-003's three tables;
their gaps over half a panel, the lattice step leaves them apart).

**One title on every panel** (`lattice_names._untitled`, pdf-stress seed 24,
2026-12-27): the same words over half of the panels of a grid or more, three
at least, and no others, name none of them: the axis title over axes numbered
at the top, or one note in each plot. Such a grid on shared scales, the outer
panels labelled only, is one lattice, numbered (stress-top-axis-titles,
stress-one-note-each).

**Panels nothing names** (`lattice_names.panels_identity`; the user,
2026-12-29): four panels or more, alike and untitled, in more than one
column, both scales the same in each, are one lattice, numbered in reading
order (stress-mpl-pgf-one-bar-grid, jordan-teh-026, stress-mpl-shared-one-stack,
stress-mpl-heat-intervals, Modern_Directional_Statistics-054).

**A line in the upper left corner** of each plot, words all different, names
the panels (`_corner_lines`: small-steps-OBHDP-ECformat-034).

**Letters over the plots** (`_panel_letters`: 2607.13438v1-007,
Derex_etal_NatHumBeh_2019-004): on scales that agree, a panel's letter may
stand up to 0.6 of the plot's height over it, all letters within 4 pt of the
same place.

**Names in the margins** (`_margin_names`): the lower rows of the grid may
repeat the titles of their columns (zheng-phd-097: "userv" to "findutils"
over every panel, "CA" to "RN" left of the rows); only level
words name the rows then, turned ones being the y axes' descriptions
(interaction-structure-constrains-emergence-conventions-004's two rows, two
measures, stay two lattices). Panels up to 4% of their
shorter side out of line are of one row or column.

**Free space** (`axes/free_space.py`; the user, 2026-12-29): three panels or
more one after another, of unlike heights (or widths), a grey strip against
the side of each (ggplot2's facet_grid with space = "free"), are one lattice
named by the strips; a panel's height says only how many names it holds
(gg-free-space-facets, gg-free-space-turned-names: 15 makes of car). A strip
cut off at the panel's height still gives its word. Pages of over 500 grey
boxes are not looked at (ESEUR-030).

**One y description, two x descriptions** (J41-010, the user's ruling,
2026-12-28): the panels of a numbered figure side by side, one y scale and
description and one legend repeated in each, the x descriptions different
("Number of Days", "Number of Changes"), are one lattice a figure.
