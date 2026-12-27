# pdfgraph2csv specification — Legends and series names

Part of the specification; the contents are in [../SPECIFICATION.md](../SPECIFICATION.md).

## 13. Legends and series names

* Line samples drawn through their marker's place (pgfplots: three points
  on one level, start, middle and end, up to three segments running one
  way) are samples like single strokes, so a key's label is measured from
  the sample's end (Bach-PhD-132).
* Labels centred in a legend's column (pgfplots centres them): a key with
  no label within 3 font sizes takes the text level with it that starts
  within 12 font sizes after it and is centred (within 1.5 pt) on the
  label found for another key of its column, in its graph
  (Bach-PhD-132's "ratio=OAG/SG", 24 pt past its sample). Legend patches
  (swatches) take such centred labels too.
* Two scales: when the series an axis title names exactly all lie on one
  scale, the series left unplaced, and those placed only by a word they
  share with that title, read against the other scale (Bach-PhD-132:
  "ratio=OAG/SG" on "Ratio OAG/SG"; "Overlap-Aware Greedy (OAG)" on the
  left though it shares "OAG").
* A row of patches up to 8 pt tall within a plot's height of a plot, each
  in the colour of some marker or bar, is a legend whatever its frame
  (`swatches.heading_patches`: ipdps25-1-010, a frame with round corners).
  Where the legends of two figures give one colour two names, a graph
  takes its own figure's (`namer._figure_series_uncached`). A key outside
  every plot goes to the plot nearest with its tick labels, also when it is
  written as a row (electronics-11-03827-017).
* A legend row of grey keys, each of a shape of its own, names shapes
  (`legend.grey_keys`): with coloured line samples beside them a point takes
  both names; alone, every coloured point takes its shape's name (of a key
  with a coloured outline, only the points with that outline:
  2609.37725v1-026's gold-ringed "final Pareto frontier"), and the one
  line of a plot, with its band, the one grey line sample's
  (2612.14811v1-010).
* A line's corner taken for a legend key names that line only (its
  drawing step), not every line of its look (cbook1_2-1507's 53 black
  pieces); a single marker glyph ("×") is no label.
* Line legend samples: a stroke with a dash pattern is a dashed sample
  with the pattern's dashes; samples written as level curves count; rows
  of four dots or more under 1 pt are dotted samples; a piece whose two
  ends are a data line's vertices is no sample; a label continues with the
  words on its baseline within 0.6 of a font size (BanditAlgorithms_book-
  102's "ETC with m in (6.5)").
* A key's label whose left end is inside the graph holding the key counts
  (a legend over the plot's corner: BayesianModelsCog_ReverseEngMind-445).

* A framed list naming each bar - lines of one frame (stroked, or an
  outline drawn as a filled band), three or more, each "<number> <name>"
  - labels the bars (`label` column) when 80% of its lines name a bar,
  each bar once: a line names the bar whose category value is its number
  and whose colour is the bar colour nearest the line's; an amount in
  brackets at the line's end ("(8.5K)", "(1.5M)") must be within a factor
  of 2 of the bar's value (418878main_FSWC_Final_Report-031: "Apollo
  (8.5K)", "Mariner-6 (30)" ... "MRO (545K)", the list in #0066ff and
  #a50021 beside bars of #0000ff and #ff0000; `naming/barlist.py`).

* A graph of marker series with no legend keys whose series each have a
  description beside one end (within 4 font sizes of the first or last
  point; lines stacked within one font size joined; two letters or more)
  takes them as series names: nearest pairs first, only when there are
  as many descriptions by the points as series, and every series is
  named (Memory systems_cacheDRAMdisk-062: "Subthreshold Leakage Power",
  "Dynamic Power", "Phy. Gate Length"; 2610.30307v1-003's panel E,
  "Postman" and "Bruno (open source)"). Labels beside many points
  (Korotayev_Doomsday_preprint-005) and marker characters set as text
  (Seongmin-PhD-044's "● ●") name nothing (`naming/endnames.py`).

* Line samples set as text: a run of three or more underscores or dashes
  is a solid sample, of full stops a dotted one (640000.640010-007:
  "_______" beside "Model Output", ". . . . . . . ." beside "Actual
  Output"); they are no labels themselves.
* A caption label set apart from its text ("Figure 5:" in bold, a wide
  space) takes the rest of its line only, never another caption beyond
  it (640000.640010-007's two columns: "Figure 6: ..." was joined to
  Figure 5's first line, and both graphs took one caption).
* A stroked line sample is a level open stroke of up to three straight
  segments (matplotlib draws each as two, through its middle:
  2406.11717v3-011's five samples were missed, its lines unnamed, and
  2602.03839v2-029's lines are now named by their legends too).
* A line sample with no label just to its right takes a label ending just
  to its left (within two ems, on its level): gnuplot sets the names flush
  right before their samples (RAPL_in_Action_Experiences-013's "Power" and
  "Temperature", RAPL_in_Action_Experiences-023's "PKG" and "DRAM"). With
  the lines named, each is read against the twin axis whose title holds its
  name ("Power (W)" left, "Temperature (°C)" right).
* A text of marker characters only ("\u25cf" and the other dingbat
  marker characters) is never a legend label (Seongmin-PhD-044's outliers
  drawn as glyphs).
* A graph with no legend keys of its own takes series names from the
  colour swatches of the page's other graphs, when the colour names one
  series on the whole page (Seongmin-PhD-044's time panels) and the graph
  shares two or more of those colours (Memory_systems_cacheDRAMdisk-051's
  GCC chart shares five; the PERL chart's one light grey, that of "CPU
  Execution", is no shared legend).
* A swatch drawn as an outline only, among filled swatches of its size, is
  white: the legend box shows through (Memory_systems_cacheDRAMdisk-051's
  "System Overhead + DRAM").
* **A chart's paper**: the smallest opaque filled rectangle holding a
  plot box (within 0.5 pt), no other graph's plot, and no more than four
  times the plot's area is that graph's paper (plotly draws each chart on
  one, with its labels and legend). A shape outside every plot and on one
  graph's paper alone belongs to that graph, for its row and its legend
  (economies-open-intelligence-005: the developer legend under the upper
  chart is nearer the lower plot; both legends use the same colours for
  different series). Frames of legends (filters.placed.mark_legend_frames) go
  first.
* A line sample may be a thin filled band (under 3 pt tall, 10 to 60 pt
  long and five times its height or more), its height the line's width in
  the legend (2020.01.30.927558.full-012's "True value", "Slider value").
* Panels joined by shared axes (the same x or y axis, borrowed, directly
  or through other panels) share a line legend: a graph whose lines found
  no legend of their own takes the names found in such a panel for lines
  of the same style and colour, when each style and colour has one name
  (-012: the legend beside the upper right panel names all four).
* A legend label may hold a number set as its own word when a word that
  is no number follows it ("Top 20 (Inclusive)"); a number at the end is
  still left out (it is a value, not part of the name).
* Bars and stems stand on the baseline and are never legend keys (the
  tallest bars of Memory_systems_cacheDRAMdisk-051 reach the subtitle
  "(2 banks/channel)" beside them).
* **Box plots dodged by series** (ggplot: one box per series at each
  category, always in the same order): a box with no name takes the one
  name of the named boxes at the same offset from the category position
  (within 0.03 of its unit); when one slot of three or more (two boxes or
  more in each) has none and one series name of the page's boxes is used
  by no other slot, the slot is that series (Seongmin-PhD-044's flat ORBS
  boxes, drawn without their fill). An unnamed point on one box's centre
  line (within 0.02; an outlier) takes the box's name (MSR23_Anisha-003's
  outliers too). Box-plot legend
  keys are reported only as their filled rectangle, not as little box
  plots.
* An open circle with a "\u25cf" character of its colour centred on it is
  filled (cairo draws ggplot's outliers as both).
* An open square and a plus of one colour and centre (within a tenth of
  its size; sizes within 15%) are one marker, `open-square-plus` (R's pch
  12: wp_21_1036-019). A box plot's box never has a stroke along its centre
  line from end to end inside it, so such a crossed square is no box.
* ggplot's key background squares are reported as legend keys of their
  series, as schumpeter-001's supplied reference lists them
  (wp_21_1036-019's grey key squares likewise).
* A legend key is a marker (or line sample) with a non-numeric label just
  to its right on the same line (gap −0.2 … 3 font sizes, measured from the
  end of the line sample the marker sits on; vertical offset ≤ 0.6 font
  size). A vertex of a line that its own legend sample names is no key of
  another label: a data line passing behind a legend (2406.11717v3-011's
  orange line through the "pos -3" entry; 640000.640010-007's curves gave
  134 such keys, their stacked copies left out, J41-010 and
  2610.30307v1-003 a few); a line named by a word beside one of its
  vertices, with no sample, keeps that key (ESEUR-intro). A key's
  neighbours along a dense curve are shapes at most twice its size: not
  the legend's own background box (2204.06531-006's 41 pt box behind its
  10 pt "links" key, which made that key a point of "projects"). Use binary search over labels and over line samples sorted by
  height (boxplots have hundreds of short horizontal lines; comparing every
  marker with every line was quadratic). Markers stacked on one spot, and
  repeated line samples, are searched once and every copy takes the
  spot's result (ThomasBockPhD-073: 49 032 plus markers on one spot, each
  with its own horizontal stroke, cost 10^9 comparisons in one grid cell).
  When stacked keys are counted for the alignment test below, every copy
  counts.
* Two numbers side by side - whole, decimal or percentages - are two
  labels, however close (s10664-022-10192-9-024's "11%" "12%" "14%" over
  neighbouring bars, nearly touching, and VaskeBeaman2006-Lessonslearned-003's
  206 210 211 over three bars were each read as one label).
* A label that ends in a colon with a number just after it ("RMSE: 2.14",
  a fit annotation beside a stray data point, ThomasBockPhD-073) reads
  out a value: it names no series.
* Subscripts/superscripts continuing the label are appended - a
  subscript and a superscript set one over the other both, the lower
  first (2411.16433v1-066's "N2PO × N2DO") - and so are
  following words set as separate pieces (same size and baseline, gap ≤
  0.4 em, not a number, no marker in between - the legend's frame box is
  no marker): "FULL" + "higher", "λ" + "=0.01".
* A key drawn several times at one place (ggplot2 draws the glyph of each
  point layer in the key box) is reported once.
* Line samples include short horizontal strokes converted to thin filled
  rectangles (Inkscape/cairo convert every stroke).
* A single key whose label cannot be read (outlined) is accepted when a
  line sample of the same legend lines up with it (left edges within one
  key size, one to three key sizes above or below), as in SPSS's "marker
  series + fitted line" legend.
* A key stands apart on its line: markers with neighbours just left and
  right of them along a dense data curve are not keys. The corners of
  lines passing a key are no such neighbours (ESEUR-213: its curves run
  through both legends, and their corners took the squares' keys away),
  nor, for a key farther than its size outside every plot, a point in a
  plot or on its edge (within half its size): the user's reportlab-svg
  sigdigits PDFs, their "anchor" key 11 pt right of the data point at
  the plot's corner (a point on a plot's edge is no key: 0307278v2-003).
* A label with a marker for its key is not named also by corners of
  lines passing beside it: those corners are no keys (ESEUR-213's
  curves through its legends; ESEUR-intro's red canals line, five of
  its corners once keys named "telegraph wire" and "railways"). A
  line's corner keys only a label with no marker beside it
  (2602.03839v2-029's "Qwen2.5 7B" on its flat line).
* Two or more percentages set as one word ("5%2%": the labels of two
  points too close to set apart, small-steps-OBHDP-ECformat-034) are
  split into their values, each its share of the word's box by its
  characters, before labels are matched to points.
* Two lines of words set one under the other as one name over the
  boundary of two segments of a stacked column, each line's middle in a
  different segment, are one label, of the segment the pair's middle lies
  in (EarlyComputerIndustry-067: Honeywell's "New" over "System", "New"
  1.2 pt above the lower range's top). Numbers are left alone.
* A bar is no legend swatch: a label starting just right of a short bar
  (no longer than twice the text's size) is still a data label
  (phd-thesis-048's "764 (2)" at the end of a bar 9.6 pt long). A
  panel's frame, as high as its graph and starting at its left side (the
  facet strip beside it in the graph), is no note box: the values at the
  bar ends inside it are labels ("180 (1)" in a panel of one bar).
* A value printed at a horizontal bar's end as a number and a second
  number in brackets, "5032 (166)" (naming step `bar_end_pairs`,
  naming/barpairs.py), is that bar's printed value and the bracketed
  number after it; the other horizontal bars of its row (centres within
  a quarter of the thickness, on the same base) take the bracketed
  number as theirs (phd-thesis-048: applications in grey, languages in
  black over them). Written as x, see output (section 16).
* A legend name that leaves a bracket open or closes one alone at its
  start or end, apart from its words, loses it: phd-thesis-048's
  "Application (" and "Language )", of the legend "Application
  (Language)" with a key before each word.
* A marker with a data label that is a word (not a number), in a graph
  with no legend keys of its own, takes no series name from other graphs'
  keys by colour (s41586-025-09215-4-005's panel a: its grey "Human" dot
  is no "Control" of panel b's legend; each of its nine dots is named by
  its label column only).
* Keys line up (stacked or side by side); when a page has an aligned
  legend, unaligned candidates are dropped. Stacked keys' labels may be
  set flush left, centred or flush right (within 1.5 pt): pgfplots
  centres them (agentic-compiler-auto-tuning-reinforcement-learning-008:
  "SFT-Qwen-1.5B" over "SFT-Qwen-3B" lost its key once the third key
  lined up). Each key is compared with the keys of its column (within
  1.5 pt across) and its row (within 1 pt) only, the rows between two
  keys counted from the column sorted up the page (ESEUR-213: every pair
  of keys against every other key took 445 s; now 3 s). Two keys stack only within 4 font sizes per row between them: the
  rows counted are the keys of that column between the two and the
  copies of the upper (not every key of the page): s41586-025-09215-4-005's
  labelled dots "Claude 2" and "Llama", 86 pt apart in one column by
  chance, are no legend. A bar-legend patch (patch_swatches) is a key
  even alone (Energy-Efficient_GPU_AllocFreqMan-008's lone "V-FORGE").
  Patches in a legend's frame starting within 10% of a graph's size past
  it count as near it, and box plots' boxes name patches as bars do
  (ISCME2019Zeinab-008's framed legends over six box plots).
* A panel with no keys of its own takes, by marker, the keys one panel of
  its figure holds, when it is the size of every keyed panel (within 10%
  each way): 2604.07769v1-006's eight panels, the legend in the first;
  not an inset or a panel of another kind.
* Text outside the graph holding the marker (body text beside a data point
  at the plot's edge) is not a label.
* In-graph legends with unreadable outlined names: keys when at least three,
  all different markers, of similar size, are stacked in a column with
  regular spacing, each within 6 sizes of the next (a point of another
  panel at the same x is no key: cheyette2024limited-008's 450 ms facet
  over panel (c)'s legend) - or two, each on a line sample (a line chart's legend:
  cheyette2024limited-011's panels (c) and (d)). Their series name is left
  blank. Keys outside a graph that line up with each other count within
  0.75 of its height, of the graph or of the graph with its axis labels,
  and within twice that when they continue a column of such keys at key
  spacing (the lower rows of 1-s2.0-S2001037021003627-main's second
  legend, under its long slanted names).
* Legends named by numbers (10.5445IR1000121285-038: V_DS 0.01, 0.1, 0.2
  | 0.4, 0.6, 0.8, 1 in two columns): three or more markers, each with a
  number just to its right on its line (within 1.5 of its size), standing
  in columns (one x each, two or more keys evenly spaced; a column runs
  on only while its keys lie within 3 label sizes of each other - panels
  one above the other share their legends' x), the columns' rows level,
  all in different colours and with different numbers, are keys named by
  the numbers as printed (two keys suffice inside a legend's frame, or
  when each stands for a series - three or more other markers of its
  shape and colour: mpl-dumbbell's "2000" and "2020" over the plot).
  Keys already found with names that are no
  numbers stand in the columns too, keeping their names (ESEUR-213's
  Python versions: "2.0", "2.2" ... read as numbers, "2.4.3", "3.3.0"
  not - the numbers alone left gaps and the column was uneven). A text in the keys' block that is no key's label
  ("V_DS", level with the longer column's top key) is the legend's heading:
  a key it names elsewhere is dropped. A key with a figure caption's first
  line between it and every graph belongs to another figure and is
  dropped (a grey square of the diagram under Figure 2.10's caption was
  keyed "ITO").
* Colour swatches labelled 1, 2, 3, ... in a column (runs of consecutive
  numbers): a numbered legend.
* Bar-legend patches up to 8 pt tall, or 0.9 of their name's font size (matplotlib's 20 x 7 pt patches at
  its default 10 pt legend font: mpl-marimekko).
* In a legend's frame (a stroked rectangle round it, at most 15 patches
  wide), a patch in the colour of some bar may be up to 30 x 8 pt
  (diss_finalfinal-067's 27.2 x 6.4 pt patches, edged black, naming
  hatched bars of their ground colours).
* **Joined points are no keys**: a key joined to another marker of its
  shape and colour by a straight stroke of its colour (from its middle,
  over three marker sizes long, both ends on the markers within 0.5 pt)
  is a data point, not a legend key (a key's line sample runs through
  its marker, short): mpl-slope's right-hand markers, each with its
  country beside it.  Its label names the line: the series of the point
  and of the markers joined to it.  So does a word printed beside a
  marker as its data label when the marker is joined so (the naming step
  `joined_labels`, after `data_labels`): the label becomes the series.
  Two or more lines so named, each by a different word: one note beside
  one line's end (2610.30307v1-003's "Actual: 986") names nothing.  A
  slope chart's line without markers takes the word just past either
  end, the same at both when both have one (mpl-slope-lines), and its
  end is no legend key.  So does any data line with a short name just
  past an end (30 characters at most, under half the plot wide, level):
  matplotlib's inline legends (stress-mpl-inline-label: "alpha" right of
  the last point, which stays a data point); a line of body text beside
  the plot names nothing (ESEUR-213).
* **Size legends** (mpl-bubble's "size" box): markers outside every
  plot, centred in one column (within 1 pt), each with a number to its
  right (starting right of its middle, within 4 of the number's sizes past
  it, level with it within 0.6 of a size) and growing with the numbers -
  three or more - are legend keys named by their numbers.
* A line named by a marker's data label that ends in the marker's own
  value, to that number's decimals ("Austria 41.2" at 41.2: mpl-slope's
  left-hand labels), is named without the value.
* Turned graphs: look for keys in the turned frame too.
* **Naming**: each point gets, in order of preference: the name of its line
  (line charts), the label of a key with the same marker (shape, filled,
  colour) in its graph, a colour swatch of its colour in its graph, or a
  figure legend outside all graphs (keys wholly outside: by more than half
  their size; Memory_systems_cacheDRAMdisk-051's top key, inside a plot,
  reaches 0.01 pt past its edge) matched by marker or by colour (within
  0.03 per channel; only if unambiguous). Cache by (colour, signature).
  Bars of a chart with no keys of its own and one bar at each of three or
  more categories, no two of one colour, take no name from another
  graph's or a figure's keys - unless those keys name three quarters of
  the bars or more, each its own (3485513-020's chart of benchmarks, its
  legend naming 6 of 7 bars): the colour stands for the category
  (1356058.1356080-007's Figure 6: four greys, two of them those of Figure
  5's legend and of a triangle key of Figure 4).

Unreadable legend names: markers stacked in a column inside a graph,
each followed by an outlined word, are keys when there are 3+ of them, all
different, no more than twice each other's size (shapes of one nominal
size differ) and a size apart.  When every legend key of a graph has its
own shape (each naming one series), a point whose colour matches no key
takes the name of the key with its shape and fill (charts that colour
their points along a colour bar, by year say, keep only the shapes).

Near colours: as a last resort, a point whose colour is close to, but not
exactly, that of one colour swatch of its graph's legend takes the
swatch's name: within 0.15 in every channel, and the nearest swatch at
least twice as near as any swatch with another name.  The 1949 network of
2204.07073-010 draws its nodes in #c90204 and #1740dc while the legend
shows #c01025 (Physical) and #143dfa (Cognitive).  A graph whose swatches
are themselves within 0.3 of each other gets no near matches: those
swatches sample a continuous colour scale (symbols-on-axes, #ff0500,
#ff0e00, ...), and its markers belong to no single key.

**Series named by callouts** (Employee_Retention_and_Turnover-239: "RJP
Nurses" and "Control Nurses" in frames, an arrow from each to its
curve): in a graph with no legend keys whose series no description at
an end named, words (lines stacked; words of one line under half a font
size apart joined) within a font size of an arrow's free end name the
series its tip touches - the nearest marker series, bar series (the
bar whose end it touches: gordon_cpu-014's "Sample" and "Predicted") or
line (measured along the line's path, steps and all) within 8 pt or
three head sizes. A graph's callouts must name two series or more (one
arrow to a series is a data label: 1356058.1356080-007's "-O1" ...
"-Os", four arrows to four markers of one series); the arrows used name
no single point.

* Box plot points are named by their box's colour, never matched as
  markers (a little box plot in a legend key has the shape of every box).
  The points of such a key take the label of its median: ICSE24_
  Extrapolation-009's red key's lowest point, on the edge between two
  keys, had the next key's label, and the red named nothing.

* A legend key outside every graph belongs to the nearest graph measured
  with its tick labels (`namer._nearest_graph`): an Excel legend under a
  chart's slanted labels stands nearer the chart below
  (electronics-11-03827-016). A key inside two plots belongs to
  the smaller, an inset (evolution-debian-linux-software-net-005: the
  inset's Bo, Etch and Stretch keys had named the main plot's circles).

* A number with a unit ("45nm") may name a series: kept as a legend name
  when three keys of different looks or more are named so (Fuchs_PhD-062).

* A line of words in a box with rounded corners that holds other words
  too is a note, no data label, arrow or not (Fuchs_PhD-062's call-outs);
  a rounded box round one value is ggplot's geom_label, its value a label.

A legend entry standing alone (no other key in its column or row, beside
aligned legends elsewhere on the page) is kept when a closed path drawn
among the three paths before its key holds the key and its label and no
other marker: a framed legend of one entry (va_Pietri_Antoine-217).

A summary drawn once for every row of the data behind it puts each marker
on the page many times over. Where every marker of one form is drawn 20
times or more at each of five places or more, no place over twice as often
as another, each is one point, and all else drawn as often (its error bars)
is drawn once too (`normalise/copies.py`, cheyette2024limited-010-12: 163 to
200 times). Points that share places in the data stand in piles of all
heights and stay a row each (ThomasBockPhD-073).

A figure with no other legend may list its series in its caption's words,
a swatch before each name ("Legend: [] CPython, [] PyPy, ..."): three
filled squares or more of different colours in one line of text outside
every plot, 0.3 to 1.2 of the words' size, each just before a name, the
names parted by commas. A bar of a swatch's colour names its whole column
(the lighter and darker bars in it are its parts); a box plot's boxes each
take the swatch nearest their colour, no two the same, and an outlier the
name of the box it stands over (2505.02346v1-006).

Markers alike in shape and colour whose legend keys differ only by the line
through them, solid or dashed, are named by the line drawn before them, a
corner of it at the marker (`naming/line_styles.py`, NameRecall22ICPC-006).

A legend may name its keys by ranges ("≤ 1", "> 1"); a key like them just
before a number alone is then named by it ("0"). A number between a key and
the next legend's heading is the key's name (`legend/keys._past_a_number`,
`legend/page._name_first_of_range`; green-fuzzing-011).

Points of one plot alike in everything, with two names or more between them
and one name before points at two places (notes in the plot, an axis's
title, the caption beside it), are no keys (`legend/page._drop_named_points`, 2001.10488v4-225).

Areas and bars with no name take the one written inside the legend's box of
their colour, where such boxes stand in a pile, of one size, each of another
colour and name, and hold every area's or bar's colour
(`naming/boxed_names.py`, JSS2023_microservice_evolution-011).

A legend in a frame of its own, one name a row, has for keys the column of
marks of one size level with its names, before them or after them, whatever
points of the data lie behind the frame (`legend/repeated.framed_legends`,
pdf-stress seed 23). Names that are whole numbers, set flush right in such a
frame with a key after each, are names (`flush_right_legend`). A single plot
with two names in its top right corner, a key after each, takes those keys
rather than a point before one name (`legend/page._take_corner_keys`).

A key may show its marker three times before its name (matplotlib's
`numpoints=3`): three marks alike and evenly set, two such keys of different
looks one under the other on the page (`legend/keys.sample_runs`,
1707.08356v2-018).

Contour lines take the values printed in their gaps, where some of the
values stand slanted along their lines (`charts/line_naming.name_contours`,
ab-testing-p-hacking-057). A number and a share in brackets beside a point,
"(31, 90%)", names nothing (`text/items.is_point_note`).

Bars side by side that their looks do not tell apart (hatchings on white) take
the legend's names in its reading order, when every group has as many bars as
the legend has keys and the bars named by their looks stand in their places
(`stack_order.group_order_names`, n9qCEP9fd2QoJRYZr-010). A mark that has the
look and name of a key in a column of three or more, but stands outside that
column in the same plot, is a point with its label, no key
(`page._drop_labelled_points`, 2507.19457v2-030). A rectangle running out of its
clipping window is no legend's frame.

**A row's one legend** (`namer._row_names`): a panel with no keys, of the
size of the one panel with keys in its row, all it draws (two series or
more) drawn there too, takes the names by shape and colour (2101.10789-010:
linear at the left, log at the right). **A lone patch** in line with a line
sample of its own width, in the colour of the bars, is a key without a frame
round it (`swatches._SAMPLE_NEAR`).
