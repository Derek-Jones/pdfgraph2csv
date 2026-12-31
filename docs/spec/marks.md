# pdfgraph2csv specification — Marker symbols

Part of the specification; the contents are in [../SPECIFICATION.md](../SPECIFICATION.md).

## 11. Marker symbols

### 11.1 Closed shapes

Classify each closed subpath (closed by `h`, or ending within 2% of its
size from its start; a filled subpath counts as closed):

* **Circle**: ≥ 3 Bézier curves, ≤ 1 line, box aspect > 0.85 (4, 8 or more
  arcs). Two half-circle arcs (GraphPad Prism) also make a circle: their
  control points stand 4/3 of the radius off the diameter, so the box (and
  the centre and size) come from the flattened curve, which must be round
  (every flattened point within 6% of the radius from the centre). Also an outline ring drawn as one contour (outer circle, short
  line inwards, inner circle back) — an open circle whose stroke was
  converted to a fill. A round shape (three arcs or more) begun by a line out
  from its start and ended by the line back, a spur of 0.001 pt up to a
  tenth of its size, is classified without it, curves of no length
  dropped (evolution-debian-linux-software-net-005: discs begun 0.2 pt out
  at the ring round them).
* **Polygons** (no curves): count distinct vertices (merging those closer
  than 1% of the size, dropping a closing duplicate; when that gives no
  shape, for 8 vertices or fewer in a box of aspect 0.8 or more, merging
  those closer than 5%, what is left covering 40% of the box or more:
  SensitizationDegenChanges-010's Excel triangles each repeat a corner
  0.05 pt off and turn back 0.1 pt at the apex, seven vertices at 1%,
  three at 5%; the slivers and specks of LogicProbPragSyllogistic_
  Reasoning-013's traced bitmap are thin or fill little of their box):
  3 → triangle; 4 axis-aligned edges → square (aspect > 0.85) or rectangle
  (0.5–0.85, reported only as legend keys); 4 corners at the middles of the
  box sides (within 8% of the box's width / height) → diamond (aspect >
  0.85) or thin-diamond (0.5–0.85, matplotlib's `'d'`; elongation ≤ 2.2); 4 equal
  sides and equal diagonals (within 8%) at another angle → square, its
  edge its size, reported only when 20 or more of one colour and edge
  length are on the page (the nodes of 2204.07073-010's networks, each
  network turned by its own angle; a lone one is a dash or a scrap of a
  drawing); 4 corners at the box's corners joined across it, two sides
  along it and two diagonals crossing at the middle, in a box about
  square (aspect over 0.85) → bowtie (the two sides upright:
  triangles pointing at the middle from left and right) or hourglass
  (the sides level) - LibreOffice's and PowerPoint's bow-tie markers in
  the user's sigdigits PDFs; 5–24 vertices, aspect > 0.7,
  mapping onto themselves when turned by 360/k (k = 2..8) → polygon
  (pentagons, hexagons, stars, filled plus signs, an asterisk drawn as one
  outline of 18 corners; letters such as 'v', 'A' do not); 13 vertices or
  more that are round (every one within 6% of the radius from the centre)
  are a circle drawn coarsely, as is a regular octagon with corners at the
  compass points (Memory systems_cacheDRAMdisk-062's markers).
* **Rays from a hub**: one closed subpath of straight rays out from a
  point and back ("tip, middle, tip, middle ...", matplotlib's asterisk
  marker (6, 2, 0)): every other vertex that point (within 1% of the
  size), three tips or more as far from it as each other (within 10%) →
  asterisk; four level and upright rays → plus, four diagonal → cross.
  The point is the hub.
* **Round polygons**: a polygon of 10 corners or more, its corners on one
  circle about its box's middle, is a circle (Octave's qt toolkit draws
  its circles as decagons: stress-octave-decagons; no marker has 10
  corners round - matplotlib's star has 10, not on one circle).
* **Tiny dots**: a polygon of 8 corners or more under 1 pt, about round
  (aspect > 0.85), whose corners stray from one circle by 6-30% of the
  radius (rounded to a 0.05 pt grid) is a circle (2308.16729-015's ggplot
  outliers, 0.35 pt); a true one, its corners exact, is left be
  (2355585.2355594-006's outlined decimal points, 0.52 pt 9-gons).
* Reject long thin shapes: elongation (√ of the ratio of principal second
  moments) > 1.8 for triangles, diamonds and polygons (dashes of dashed
  lines converted to outlines).
* In a filled path with several contours, a contour inside a larger one is
  a hole. A marker's hole repeats its shape around the same centre (open
  marker drawn as an outline); any other hole means a letter. A filled path
  of ≥ 3 outer contours of which fewer than half are marker shapes is a word
  of outlined letters. **Find holes with a grid index** (a containing box
  covers the contained box's centre), not by comparing all pairs. A single
  straight stroke inside a contour of a path filled and stroked is no hole
  and no '+' of its own: it is part of the marker (pgfplots' `oplus*`, a
  circle with a cross in it, filled and stroked in one colour -
  agentic-compiler-auto-tuning-reinforcement-learning-008's green
  circles, before not markers at all).

### 11.2 Where the data point is

| Shape | Data point |
|---|---|
| circle, square, diamond, rectangle, plus, cross, asterisk | middle of the bounding box |
| triangle with box aspect 0.8–0.93 (equilateral: R's pch 2, 6, 17, 24, 25) | centroid (mean of the 3 vertices): R draws the apex r above the point and the base r/2 below |
| triangle filling a square box (matplotlib "^") | middle of the box |
| regular polygon, star | mean of the vertices (centre of symmetry; for a pentagon or star not the middle of the box) |
| ZapfDingbats glyph | (0.396, 0.347) em from the glyph origin |

Tried and rejected: the mean of a circle's arc ends, and the crossing point
of a plus sign's strokes. They gave no gain on synthetic plots and made two
files with known true values slightly worse.

### 11.3 Crossing strokes (+, ×, *)

* Strokes of one symbol need not be drawn together (R draws all vertical
  bars of all '+' markers first, then all horizontal bars). Match globally:
  strokes of the same colour and similar length (within 20%) whose
  midpoints coincide (within 0.15 × the shorter length) form a group
  (spatial hash on midpoints; union-find).
* Inside a group, bucket by direction (within 10°, wrapping at 180°). Two
  directions at least 25° apart → plus (axis-aligned) or cross (diagonal);
  three or more → asterisk. Form symbols from one stroke of each direction
  in drawing order; coincident symbols give several strokes per direction
  and are all reported.
* An asterisk whose diagonal rays are longer than its straight ones comes
  out as a plus and a cross (lengths differ by √2, beyond the 20%): a plus
  and a cross of one colour around the same centre (within 5% of the size),
  drawn one right after the other, with sizes within a factor of 2, are one
  asterisk.
* A disc filled as a strip of thin triangles (prob-book-057: a run of 6
  or more small filled triangles of one colour, painted one after another
  and touching, about round, its area pi/4 of its box) is one filled
  circle. Crowded discs drawn one after another touch and would join one
  run: a piece of no width or height (a sliver, the strip's end) after
  the disc's body closes it (prob-book-171's 2 000 dots each begin and end
  with one). The disc may be oval, its sides 0.7 of each other or more
  (prob-book-171: 3.3 x 4.4 pt, printed to PDF at unequal scales).
* A stroke may be drawn in halves (1356058.1356080-007: Excel's '+' as four
  2.8 pt arms, the halves of each bar overlapping at the centre): two
  consecutive strokes (drawing order) of one colour, in line (within 2°
  and 0.05 pt), of lengths within 20%, overlapping or touching end to end
  (a gap of at most 5% of the shorter), together reaching 1.5 times the
  longer or more (a stroke drawn twice over is a duplicate point), are
  one stroke first. Dashes of a dashed line leave gaps and stay apart.
* A stroke drawn as its filled outline (the same page's 'x': four filled
  half-arms, thin hexagons) counts as its centre line: a filled, unstroked
  single closed contour of 4 to 8 straight edges, its length (along the
  line through its two farthest corners) at least 3 widths and at most
  30 pt, its ends half a width in from its farthest extent. Such contours
  are taken even when outlined-text reading grouped them as an unread
  "word" (not when it read them as text). An outlined letter (x, X, +) is
  one contour of a dozen corners and is no stroke.

* Three or more strokes of one painting operation out from one point
  (their inner ends within 0.01 pt), of lengths within 10%, at least 20
  degrees apart and 20 pt across at most, are one marker centred on that
  point: pgfplots' "star" mark draws five rays "m hub l tip" that do not
  cross at their middles (the user's pgfplots styles page 1). Four rays
  level and upright are a plus, four diagonal a cross, others an asterisk.

### 11.4 Duplicates and things that are not data points

* **Erased shapes**: a shape wholly under a later opaque white box (every
  channel 0.97 or more) at least four times its area is erased: no point
  (boxer 32: an Excel chart's old legend under a white box, its swatches
  read as two square markers that took the chart from its bars).  A
  coloured box over a plot hides points that are still data
  (ITRS_2011ExecSum-031's grey cross under its green note), and a later
  shape of about a mark's own size is its face or outline: neither is a
  cover.  Circles rebuilt from fragments have no drawing step of their own
  and are not tested.

* **Letters of outlined text**: a grey or black shape outside every plot
  with a read outlined word on its baseline on each side within half
  their font size, no taller than they are, is a one-letter word ("x" in
  matplotlib's outlined title "Graph 1: linear 0..1 x 0..1", 0.4 of a
  size from each "0..1"; a legend key is 0.8 of a size or more from its
  name).

* **Hatch dots**: twenty or more shapes of one kind, size (within 5%; 3 pt
  or less) and
  colour, each clipped to a box within a filled or outlined (stroked,
  closed) rectangle drawn inside a plot (within 0.5 pt) that is not the
  plot's box, tiled (their rows and
  columns evenly spaced within 10%: 2609.01527v1-004's IPC diamonds, one
  to a row at values of their own, are data), are a bar's hatch
  pattern, no points: matplotlib's pgf backend tiles a ".." hatch as small
  circles placed by cm, each tile clipped to the bar (the user's
  matplotlib-pgfpdflatex-styles page 32). Data markers are clipped to the
  plot. A rectangle so hatched is a bar even when outlined and alone or
  wider than a quarter of the plot (make-test-pdfs.sh's
  thr-stages.symbols._HATCH_MIN: one outlined bar filled with dots).
  A tile drawn as one path of five parallel slanted lines or more, running
  past its clip on every side, is hatching too, and no line of the data
  (`parts._hatch_tiles`, stress-pgf-hatched-tiles).

* **Fill + outline**: a filled shape directly followed by a stroke of the
  same outline (or vice versa) is one point (Excel), reported as filled.
  Only directly consecutive pairs; genuinely repeated points are kept.
  Their sizes may differ by 15% (1356058.1356080-007: 2.21 pt dots, their
  outlines' centre lines 1.97 pt).
* **Arrowheads**: a triangle that heads an arrow pointing at a point is no
  point (1356058.1356080-007: arrows from "-O1" ... "-Os" to GCC's '+'
  markers): a separate straight stroked shaft drawn within two paths of
  it, at least as long as the triangle is big, one end within 0.7 of its
  size of the triangle's centre, pointing through it to its farthest
  corner (within 25°), and no symbol at the shaft's other end (a line
  joining markers leads to another). A thin upright or level filled
  rectangle in the triangle's own path (4 times as long as wide or more;
  not slanted: ITRS_2011ExecSum-031's slanted bar ending at a triangle
  marker) is a shaft too: an
  arrow filled as one shape (pgag090_supplementary_data-003's arrows round
  its two heat-map pictures, read as 42 triangles). The text at the arrow's free end
  (within 1 em) is the label of the marker just beyond its tip (within
  8 pt or three head sizes, and 30° of its direction), even when it is a
  word of a legend name or up to twice the axis labels' size (section 7,
  `label`).
* **Every data point is output, those with the same x and y too** (the
  user's rule). A marker drawn again in the same place is reported again:
  some converters (Acrobat Distiller) write every marker outline twice in
  a row (Estimatingcomputerdepreciationauctiondata-001), and 460-201's Q-Q
  plot draws its 37 676 squares twice over - both drawings are reported.
  (Earlier versions halved even runs of identical outlines, and kept one
  of a graph's markers drawn 2 to 4 times over; both rules were removed.)
  Every vertex of a stroked data line is a point, a repeated one too; the
  corners of lines traced from dashes or outlines repeat by the tracing
  and are taken once. What is one marker drawn in parts stays one point:
  a shape filled and then stroked (joined by the normalisation stage, or
  merge_fill_outline), a ring and its body, a '+' and a 'x' making an
  asterisk, the fill and outline of one bar, a legend key drawn by several
  layers.
* **Highlight boxes**: an open square or circle drawn round a smaller marker
  of another colour is not a data point. Index candidates **by colour** so
  that stacks of thousands of same-colour markers are never compared.
  Boxes are a style of their own: drop them only when every marker of that
  style (shape, colour, size) surrounds another marker. Means drawn over
  the per-generator markers of the same row coincide with them only now
  and then, and stay.
* Symbols whose path is a hiding box (section 8.1) are dropped.
* **Outline rings**: a marker's outline stroked up to three steps before
  a filled body of its colour, size and centre is dropped (Octave's qt
  toolkit strokes each marker, draws its error bar, then fills it:
  stress-octave-ring-fill). A marker's outline drawn as a filled ring right after
  its filled body (stroke converted to an outline) comes out as an open
  circle round a filled one - same colour and centre, the body 0.5 to 1.2
  times its size, painted within two steps after it - or three, when the
  step before is a ring on the same centre: the ring is dropped
  (2020.01.30.927558.full-012 fills a disc, strokes it, fills its outline
  as a ring and strokes that too: circles 0.9 and 1.1 times the disc; an
  open circle three steps after a filled one with no ring between is a
  point of its own, horowitz2014-004).
* **Dotted outlines**: eight or more small filled squares of one size (2
  pt at most) in one path, ringing the filled shape drawn just before them
  (40 pt across at most; each square 0.6 to 1.6 of the way from its middle
  to its edge, on all four sides), are its dotted outline: neither the
  squares nor the shape are points (ITRS_2011ExecSum-031: a yellow burst
  over the plot ringed by 16 black squares, read as points of the black
  2005 series).
* **Dots hidden in a line**: a filled circle at most 1.3 × the width of a
  line of its colour that passes within a quarter of the line width of its
  centre cannot be seen (points at the vertices of a model curve): dropped,
  provided such dots are at least half the filled circles of their colour
  and size. A few dots of a scatter that happen to lie under the smooth
  drawn through it are data (monotonicity-025: 194 of 9 928 Stata dots
  under the lowess curves). The outline of a dot is no such line.
* Glyph outlines that are text are never markers.
* **Markers drawn in layers** (cheyette2024limited-011: strokes converted
  to outlines, each layer painted for every marker in turn): a smaller
  circle (at most 0.8 of the size) painted later on the centre of a
  circle, filled or open (within 0.2 of its size), in a pale tint of its
  colour (each channel the same fraction, 0.3 or more, of the way to
  white; or white), is that marker's face - as is a sliver of a face (at
  most 0.3 of the size, within one size), cut where markers overlap. A
  face lying on both a disc and its ring takes the disc. The face is no
  point; the marker keeps its colour, and a marker with a white face is
  open. Small circles of one colour beside bigger ones (a stippled
  drawing: song2025rigorous-002) are no faces.
* Translucent markers flattened into pieces (that page's panel (b): open
  rings cut into pieces of blended colours by each other and by the grey
  lines crossing them) keep no whole ring, but their opaque white faces,
  painted last, stay whole. When three or more faces of one colour and
  size lie on whole rings, every other face like them is a marker: a
  circle of the rings' usual size and kind, coloured by the fill covering
  most of the pieces painted before it within the ring (not the face's
  colour, nor a darker shade of another colour found there, nor a grey when
  a colour is there). A face of two parts (a disc and an annulus painted
  one after the other) is one marker. Circles within a face's ring that
  are small (at most 0.45 of its size, within 0.75: lenses where rings
  overlap) or painted before it and no bigger (pieces of its disc and
  ring) are no points. Panel (b): 300 rings (100 participants, 3 exposure
  times), 286 in the three series colours, 14 in blends where rings
  crowd. In a cell of thousands of stacked markers of one size, faces are
  looked for among bigger circles only (2001.10488v4-56).
* A ring painted by a fill (an annulus) has the fill's colour, not the
  stroke colour left over in the graphics state.

* Where no text in fonts stands within 5 pt of a plot (its text all
  outlines: Ghostscript `-dNoOutputFonts` copies; Gold_1-s2.0-
  S016764232400131X-main-031, its caption and running head in fonts), a
  grey or black symbol outside every plot
  whose shape, colour and size (within 25%) no marker inside a plot shares
  is a letter, not a point, when it stands right beside an unread outlined
  word on its line (within 0.3 of the word's height, or as far into it:
  the "o" of "FN of HS-method", 0.6 pt into its "f") or alone at the middle
  of a plot's side, beyond it (an axis title): the "x" of "step-x" and of
  the x axis title in the user's test copies.
* A hatch's tiles may leave gaps of whole steps (tiles that run past the
  bar, clipped, some taken out as covered: matplotlib-pgf-pdflatex-styles
  page 26), and a legend swatch outside every plot holds a hatch too.

### 11.5 Flattened markers

A converter may flatten overlapping semi-transparent markers into many
clipped fragments. Rebuild circles by fitting circles to the fragments' arcs
(circumcircle of three points on each arc), merge centres closer than 8% of
the radius, and count stacked points from the colour of overlapping layers.

* Arcs of subpaths that run far beyond their circle (more than 5 radii: the
  round joins of a thick line drawn as an outline) are no marker evidence.
* Whole markers on the same page (a graph that was not flattened) stay: a
  centre where a found circle sits whose arcs all come from that circle's
  own paths is not rebuilt, and those circles are kept. Fragment symbols
  are dropped only near a rebuilt centre.
* One ladder of shades per hue (several series in different colours; the
  rebuilt circle takes the colour of one marker of its hue alone). Its
  first rung is the shade with the most arcs (the darkest aside); lighter
  shades are other things (an error bar's own colour where it meets a
  marker). A shade counts as a stack only if it is what n layers of the
  marker colour give (one layer of alpha a over white: 1 - a(1 - m); n
  layers: 1 - (1 - m)(1 - (1 - a)^n), the darkest shade taken as m): a
  semi-transparent error bar across a marker darkens a strip of it to a
  shade no stack of markers gives, and that strip is not a stack.
* A circle rebuilt outside every plot box (by more than half its size)
  is dropped: coloured letters drawn as outlines may give their pieces to
  the rebuilder, and the round ones make circles of the markers' size
  (PhysRevResearch.3.033169-009: "0.01", "0.5" and the unread epsilon
  beside the axes; its markers are whole circles, not rebuilt).
No warning is given (the user asked for none): each rebuilt point gets a
`confidence` instead (section 4.1). Cap grid cells per fragment box
(degenerate boxes).

### 11.6 Markers drawn as images

Images no bigger than 30 pt are candidate markers (Excel for Mac draws
gradient-filled markers as small images with a soft mask, each over a
larger faint black shadow image).  8-bit grey, RGB or CMYK images with
raw data are decoded (JPEG and palette images are skipped); the soft mask
gives each pixel's opacity (no mask: white pixels are the ground).
Images with no pixel at least half opaque are shadows or glows and are
dropped.  The opaque pixels give the shape (axis-aligned images only):
square (fill >= 0.88), triangle (narrow at one end, wide at the other),
diamond or circle (narrow at both ends, widest near the middle; fill under
0.68 a diamond), else `image`.  An image with no mask read as a square
or as nothing may be an anti-aliased disc on white (every pixel but pure
white counts as opaque): weighing each pixel by its ink (1 minus its
lightest channel), empty corners (under 0.3), 65-90% coverage and no row
of the top or bottom fifth three quarters inked make a circle
(Teaching-disciplined-softdev-008's 10 x 9 pixel blue discs).  The point is the centre of the image's box;
its size the opaque part's.  Its colour is the colour of a stroked line
with a corner at its centre (within 0.15 × its size; single axis-parallel
strokes - the dots and lines of a grid - do not count:
Teaching-disciplined-softdev-008's dotted grid runs through every marker
and made them silver), else the most common
opaque colour (a gradient marker's border).  Image markers are filled; a
legend key exported as an outline names them by shape and colour.

### 11.7 Three-armed marks, strokes and marks of no known shape

Three strokes of one length meeting at a point, evenly turned, are a marker
`tripod-up`, `tripod-down`, `tripod-left` or `tripod-right`, by the way the
lone arm points.  A triangle's direction is kept likewise (`direction`, in the
json output and, with `--redraw`, in the csv).

A legend name beside which no known key is found is looked at again (rule
`add_keyed_marks`): the mark drawn beside it, and the marks in the plots drawn
just like it, become points.  A level stroke is `hline`, an upright one
`vline`, anything else `unknown`; a second and third kind on the page are
`unknown-2` and `unknown-3`.

### 11.8 Line styles

A line's style is named from its dash pattern, measured in line widths, or,
where a program draws each dash as a line or a filled outline of its own, from
the lengths of the pieces: `solid`, `dot`, `dash`, `long-dash`, `dash-dot`,
`dash-dot-dot`.  The `line_style` column is written for graphs in which some
line is not solid.

### 11.9 Which symbols are reported

For each symbol, find its graph (section 10) and:

* rectangles only as legend keys or dash markers (below);
* drop symbols farther than half the graph's larger side from it, unless
  they are legend keys or were clipped to that graph (**markers beyond the
  axis ranges, clipped out of view, are reported**, in the graph they were
  clipped to);
* drop shapes larger than max(max-frac × the graph's smaller side,
  min(3.5 pt, 0.4 × the smaller side)) — small multiples have tiny panels;
  a shape (not a legend key) with the shape and colour of a legend key is
  kept up to 0.25 × the smaller side (charts with big markers holding an
  id; ggplot's big white squares behind its keys must not qualify); a legend key up
  to 6 pt is kept whatever the plot's size, unless it is white with no
  outline (ipdps25-1-010: keys of 4.2 and 5.6 pt over plots 31 and 26.5 pt
  high; keys are about as large in small plots as in large ones);
* apply `--inside-only` and `--exclude-legend`.

**Dash markers** (logpaper5Rediscoveries-007: Excel's dash marker,
filled and outlined, 3.1 x 0.8 pt): filled axis-aligned four-sided
shapes no larger than 6 pt, sides under 0.85 : 1, of one size and colour
(to 0.2 pt), are markers when five or more of them, not touching one
another, are centred in a graph that holds no other markers and none of
them stands on its bottom edge (bars do). They are reported as
`filled-rectangle`, and lines and boxes are not drawn from them; a box is
at least 1.5 pt thick, so a dash with an error bar across it is no box.

**Stroke markers** (`marks/stroke_markers.py`, Bach-PhD-132: pgfplots'
"|" mark at each of a line's 233 vertices, 1.6 pt long): upright or level
strokes of one segment drawn alone, 6 pt long or less and at least a
tenth as wide as long and over 0.15 pt wide (hairlines are the pixel
columns of a marker drawn in strokes: 2021-GPCE, 0.14 pt), of one colour, direction and length (within 5%),
none capped by a crossing stroke of its colour at an end (error bars)
nor beside a parallel stroke of its colour (within half its length
across, overlapping along), are markers when their middles lie on the
vertices of a stroked line of their colour (within 0.5 pt) at five or
more of them and 80% of its vertices or more, by five different strokes or
more (12-BA715-028: eleven vertices by one tick mark). Every stroke of such a set
on the page is then a marker (its legend sample too), symbol `open-vline`
(upright) or `open-hline` (level), matplotlib's names for its "|" and "_"
markers. Copies on one spot are judged once (ThomasBockPhD-073's 49 000
plus markers on one spot each carry a stroke).

**Markers set as text** (`marks/text_markers.py`, cbook1_2-1507: troff's
"×" of the Symbol font at each point): a text of one marker character (×,
∗, •, ●, ○, ■, □, ▲, △, ◆, ◇ and their small forms; not the ASCII "*" and
"+", stars of significance and notes), upright, its middle inside a plot
or on its edge, three or more of one character in a graph (or any number of a
bullet, square, triangle or diamond - not × or ∗, which mathematics uses: grap's
lone "•", stress-grap-one-bullet), is a marker of
its shape at its middle (× and ∗ a quarter of the font size above the
baseline, the others a third; • and ◦ of TeX's symbol font CMSY 0.222,
the middle of their box, as MetaPost's graph.mp centres them:
stress-metapost-bullets), moved to a stroked line's vertex within
0.15 of a font size (the line joining the marks passes through the
points) - not onto another line farther off (cbook1_2-083's dashed line).
A glyph on a marker found already is that marker's dot (Seongmin-PhD-044)
- a marker at most 3 font sizes across, not the plot's frame taken for a
square.

**Far shapes**: a shape outside every graph, farther than half the
nearest graph's smaller side (and 30 pt), like no shape inside a graph,
five of its kind on the page or fewer, with no label just right of it
(within 2 font sizes; unread words count), and no square or rectangle, is
no point (BanditAlgorithms_book-102's flask icon in the margin hid the
graph's lines). Far shapes six or more of one kind in an evenly spaced row or
column (middles in line within 0.5 pt, every gap within 10% of the
median) are a diagram's dotted rule, whatever their kind and number
(Google-consumer-workloads-data-movement-004's tiny squares down a
diagram's columns, 60 pt from the bar chart they were given to). Near a plot or
far, shapes of a kind found in no plot, outside every plot, twelve or
more in such a column or row whose every gap is a whole number of the
smallest (within 10% of it), filling a quarter of its places or more, are
a dotted rule too (evolution-debian-linux-software-net-005: 130 dots 2 pt
apart down the margin, some read as no shape, 20 and 33 pt beside two
plots). A shape outside every plot with a figure caption ("Figure 5
...") just right of it on its line (within two font sizes) is the
caption's mark, no point or key (Maj-Petr_PhD-135's gold square,
LIPIcs). A filled contour drawn just after a marker shape of its colour,
enclosing it, centred on it and at most 1.5 times its size, is that
marker's edge, no glyph of outlined text: a marker drawn over it later
hides no text (evolution-debian-linux-software-net-005's triangles). A marker painted over pieces of its own
colour hides no text either (Memory_systems_cacheDRAMdisk-788's 8KB square
over two dashes of its line). Thin filled rectangles level with a marker of
their colour on both sides of it, close by, are a legend sample's dashes,
no markers (the same page's "Write cache enabled": dash, square, dash). A
lone mark no bigger than the text within two font sizes after the end of a
line of prose is an end-of-proof square, no point
(SamplingDesign_and_Analysis-318).

**Oblong box markers** (Employee_Retention_and_Turnover-239: open
boxes 4.2 x 1.9 pt, too thin for shapes, which take boxes under 1 : 2 for
none): closed upright rectangles of 6 pt or less, 0.3 to 0.85 as wide as
long, of one fill, colour and shorter side (within 0.2 pt), whose
middles lie on the vertices of a stroked line of their colour (within
0.5 pt) - five or more, at 80% of its vertices or more - are markers
(rectangles marked so; one path may draw them all).

A stroke lying along the line at that vertex (both ends on its
segments, within 0.1 pt) is a piece of the line, no marker
(langdon_2022_TELO-019's gnuplot steps).

**Plus markers as arms** (logpaper4DynamicCodecoveraage-007): rays out
from one hub count as one marker when their lengths agree within 15%
(arms 3.2 pt across and 3.5 pt up and down).

**Letters on grid points** (fmcad-2016-proceedings-140: "X" on the
inactive vertices of six tiny routing grids): a capital X set upright
with its middle on a crossing of an x and a y tick of a graph (within a
quarter of its size), three or more on the page in one size, is a cross
at the crossing. It counts as a marker however big for its plot, and
the letter is no longer text (no data label, legend name or title).

**Shafts in many-line paths** (gordon_cpu-014): a stroked path of many
lines drawn next to a head may hold its shaft (the axes, ticks and the
"Predicted" arrow in one path): its lines starting by the head count.

**Callout arrows** (the same Employee page): an arrow's shaft may be a
thin slanted bar (under 0.45 of the head's size wide, its long sides
parallel) when its free end lies on a stroked frame 10 pt across or more
(within 2.5 pt) - in the head's path, in a path drawn next to it, or with
the head in one path that made no shape; its head is no point. A filled
box with no stroke is no frame (ITRS_2011ExecSum-031's yellow notes: the
slanted bar from one to the 2005 triangle leaves that triangle a point).

**Dotted lines drawn as pieces** (logpaper5Rediscoveries-007, PScript5
and Distiller): each dot of a dotted curve is a small filled shape turned
along the curve, read as squares, diamonds and rectangles. A colour's
fill-only four-sided pieces no larger than 2 pt (or long thin dashes up
to 8 pt, 2.5 times as long as wide - logpaper5Rediscoveries-008's steep
dashes, 2.7 x 1.06 pt: ssrn-305481-031's Excel lines of
long dashes) are grouped into runs (pieces within 6 pt of one another, a
long dash reaching further by half its length beyond 2 pt; a crowd of
more than 12 in a 6 pt square is skipped). A run is a dotted line, not markers, when four or more
of it stand on one level line (a legend's line sample), or when it has
eight or more pieces of three or more shapes (sides to 0.1 pt, direction
to 10 degrees) and two in five or more are oblong (1.6 : 1; a network's
nodes, squares at all angles, are not: 2204.07073-010). Pieces within 8 pt
of a run's dashes join it. These lines are not extracted. A whole dotted
line may be one path of many pieces (cheyette2024limited-011's diagonal y
= x: 107 squares of 0.5 pt sides, 2.07 pt apart): such a path's pieces are
judged on their own, and are a dotted line when eight or more of one or
two shapes lie on one straight line of any direction (within 0.2 pt),
close together (the usual gap at most 5 sides) and evenly spaced (four in
five gaps within 25% of the usual one or of twice it: a dot hidden under
a marker). Excel draws all the markers of a series in one path, so such
paths count only as straight dotted lines.

A fill in a pattern colour (unknown) of the outline drawn just before or
after it is a texture over that marker, not a point (white fill, pattern
fill, black outline: one point).  A plus of tick size whose arms run in
from both edges of a corner of the plot box (within 0.3 pt) is mirrored
ticks crossing, not a point; tick size there is the axes' tick length or
half of it (minor ticks, when the axes are read from their major ticks:
0307278v2-003).

A filled square or rectangle spanning 90% or more of a graph's plot box
both ways, centred in it, is the plot's background and is dropped before
the graphs' bars and lines are looked for (the size limit above is applied
only when rows are written, so it came too late). matplotlib fills each
axes white; in a figure of two panels side by side the fill is nearly
square, passed for a marker, and a graph with a marker reports no line
vertices, so the page gave no points (mpl-line-errorbars).

**Rings are no letters** (zheng-phd-129): an outlined "word" not read as
text and made only of rings - filled paths of a circle and its concentric
circular hole (within 0.1 of the size), the outer contour closed for the
test - is open circle markers, and no letters of a slanted word.

**Full stops** (RankPseudo-RankIndependentObs-065): "." in type 2.5 times
the tick labels' or more is a filled circle at its ink's middle.

**Halos** (gnuplot): a white disc with a white edge under a smaller mark of
strokes (a cross, a ring) is its halo, no point. So is a white disc with no
edge under a small cross or plus (stress-cross-halo). Marks cut by the edge of
the figure's own white ground are outside the axis limits
(stress-clipped-ends); a plus on a corner of the plot is a tick only when grey
or black (stress-corner-plus).
