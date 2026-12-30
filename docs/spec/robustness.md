# pdfgraph2csv specification — Robustness and performance; problems met while building the current version

Part of the specification; the contents are in [../SPECIFICATION.md](../SPECIFICATION.md).

## 17. Robustness and performance

Requirements, all from real files:

| Case | Requirement |
|---|---|
| 69 MB content stream, 2.9 million operators, 200,000 markers | finishes in well under a minute, every marker found |
| 92 MB Form XObject, 2.3 million operators, 472,000 outlier circles | whole 11-page file < 60 s; peak memory < 2 GB (it was > 10 min and killed at 3.9 GB) |
| degenerate box ±1.5×10^9 pt | no hang (cap grid cells per box) |
| 230 000 square markers in six plots, 24 MB of drawing (Estimating_ANS_Acuity page 9) | 0.95 GB peak (it was 1.37 GB: a dict for each rectangle, the kinds of each path's segments a string of its own, a million pieces of axis lines, a turned copy of every path and the decoded content all kept to the page's end) |
| "10^602" in body text | no crash, no number |
| corrupt Flate / ASCII85 streams | page still read; warning |
| 3-D graphs | finish in about a second, "No vector graphics found" |
| any exception in one page | other pages still processed; warning |
| 82 000 plus markers and 164 000 strokes (ESEUR-102) | 22 s (it was 100 s: every candidate box rectangle against every stroke) |
| 400 647 rectangles in rows of thousands (discrate-023) | about 30 s (it was 263 s: every stacked segment against every rectangle, every row against every share of 0) |
| text-only pages (2407.03385v3: 14 of 28) | not drawn at all: 7.7 s to 5.2 s for the file |
| legend candidates in hundreds, line corners beside the labels (ESEUR-213) | 3 s (it was 445 s: every pair of keys against every other key) |
| 52 473 square markers, 29 130 plus markers, curves of many points (ESEUR-161) | 23 s (it was 58 s: each square marker against a list of the short bars; every polyline reduced to corners before being found no rectangle; every rectangle against every row of each group of bar feet) |
| two gnuplot lines of 164 044 corners (RAPL_in_Action_Experiences-023) | 4.6 s (it was 8.5 s: every step of the chains a tick candidate; the caption check for every shape; rows read through exceptions) |
| 150 000 open circles and 37 676 squares drawn twice, 39 MB (460-201) | 41 s (it was 72.5 s: 54 million glyph pairs looked at in word grouping; 2 650 stacking candidates for each segment top; each graph's bars found up to three times) |
| 101 000 outliers drawn as ZapfDingbats glyphs, seven operators each (TSE19-006) | 5.7 s (it was 6.5 s: the font's details looked up for every glyph; a name or a string before an operator read token by token) |
| a ternary plot of thousands of grey patches, rejected (rationality-handbook-579) | 15 s (it was 69 s: every name was checked against every frame before its distance to the line) |
| stacked area bands 1e-14 pt thick taken for outlined lines (1-s2.0-S0166497225000653-main-010) | 104 MB, 1.3 s (it was tens of gigabytes: slices half a width apart) |
| 78 052 vertices of R curves, four graphs (Eljabri-PhD-155) | 134 MB peak (it was 204 MB) and under 220 MB of address space (it needed about 250 MB) |
| ten scatter plots of 11 712 dots each, many stacked on one spot (no.ntnu_inspera_146721987_149459097-060) | 25 s (it was 60 s: data labels tested every marker against a list of thousands for every label, 31 s; the area, violin and box finders read every dot once per graph, 12 s) |
| 103 404 percentile markers stacked on 6 spots beside 8 433 open circles, each marker outlined in its own colour (16016-064) | 13 s (it was 144 s: every stacked dot against every outline in its cell, every face candidate against every ring of another colour) |

Rules that follow:

* Box plots: candidate boxes look up medians and whiskers among the
  strokes filed by sorted position (`charts.boxes._boxes_upright`), and
  the plus and cross halves of asterisks are paired within cells of their
  rounded centres, each cell in drawing order (`symbols._join_asterisks`):
  one long path among them had widened the drawing-order window for every
  marker (ESEUR-102).
* Most pages paint no path. Before a page is drawn,
  `document.has_vector_graphics` looks through its decoded content streams,
  the Form XObjects of its resources (recursively), the glyph procedures of
  its Type 3 fonts and its pattern streams for a path-painting operator
  (`S s f F f* B B* b b*` as a whole token). None found: the page is skipped
  (`--debug`: "page N: no vector graphics, skipped"). A word inside a text
  string may look like an operator; that only costs the full reading, never
  a graph. A page whose streams cannot be read is drawn as usual.
* No algorithm may be quadratic in the number of markers, paths or text
  items on a page. Use spatial grids (with a cap on cells per item and a
  list for oversized items), sorting + binary search, caches keyed by
  (colour, signature), dictionaries by colour.
* Shapes of very different sizes (0.1 pt clipped-marker fragments beside
  7 pt glyphs): one grid sized by the median makes big shapes scan
  thousands of cells, and one sized for the big ones crowds the small ones.
  File them by size class (powers of two), cells as big as the class, and
  search from each shape only its own and the bigger classes, within the
  reach of the class's biggest shape. Classes of 8× were tried: their cells
  are too coarse for small shapes in dense clusters.
* The minus-sign search for tick labels looks only at dashes that could
  stand before a number's first glyph (by a grid of the numbers), before
  testing them against axis lines and colour-bar twins
  (2305.15675v1-015: 34 000 dashes compared pair by pair took four
  minutes).
* Stacks of identical items (duplicate points: 30 strokes on one spot)
  join each other without comparison; compare one representative each.
  Legend search does the same (ThomasBockPhD-073: 153 329 markers, 49 032
  on one spot, now 30 s in all). Pairing a plus and a cross into an
  asterisk looks only at marks drawn next to each other (a window in
  drawing order), not at every mark on the same spot.
  The marker filters do the same (16016-064, a Stata scatter whose
  percentile markers are drawn again for every one of its 34 468
  points): a dot is tested against the lines of its colour only when
  some line is wide enough to hide the smallest filled circle of that
  colour, and stacked copies of a dot or of an open marker share one
  answer (`drop_hidden_dots`, `drop_highlight_boxes`; a white disc painted
  just before a ring and filling most of it - 0.6 of its size or more -
  is the ring's face, not a point it highlights, and a ring painted right
  after a white disc is the open circle seen, its white face dropped:
  1-s2.0-S2001037021003627-main's atomic and molecular media; a ring drawn
  as a filled band and not stroked is written in its paint colour); a possible marker
  face looks in each cell only at the colours it is a tint of
  (`drop_marker_faces`, its base still the first in the cell's
  largest-first order).
* A grid's cell must suit every item that searches it. Crossing strokes
  pair only when their lengths are within 20%: file them by length class
  (factors of 1.2), cells 0.15 × the class's longest stroke, and search
  the two classes either side. One grid with cells sized by the median
  stroke turned a page of 441 000 strokes of 0.01 pt (curves drawn point
  by point) into 10^8 cell visits per long stroke: it ran for hours.
* Keep what lives to the end of a page small, and make no object per
  item that a packed array or a shared default can stand for
  (Eljabri-PhD-155: 78 052 curve vertices took 204 MB): output rows are
  `rows.Row`s, read and written like dicts, the columns every row has in
  slots and the others in a dict made only for a row that has one; an
  optional column (label, confidence, x_group, value, axis, y_base,
  x_base, the label tick ranges, the error-bar ends) is left out when
  empty, and the CSV writes "" for it. The legend search keeps lists only
  for the spots with stacked copies and lets go of its table of spots
  before it searches. The error-bar segment index keeps each bucket as a
  packed array of lo, hi, pos.
* Per-graph finders see only what is near their graph
  (no.ntnu_inspera_146721987_149459097-060's ten scatter plots): the
  stacked-area, violin and box finders get the paths whose bounding box
  comes within a tenth of the plot's size and 5 pt of its box
  (`charts.assembly._NEAR_PLOT_FRAC`, `_NEAR_PLOT_PT`), as they read only pieces
  inside it; data labels test only bars for a label printed inside one,
  against the markers in reach as a set.
* Do expensive work only when its result can be used: a word that fails
  the one-line box test is not rasterised; marker discs are flattened as
  possible letters only when the page has letter-like outlines at all.
* Work out pure per-subpath results (flattening, marker classification,
  thin-stroke test) once and keep them on the subpath; a modified copy
  must not inherit them. A separate dictionary keyed by id costs more
  than it saves when a result is asked for only once.
* Cache what depends only on a clipping box (its graph), not per symbol
  (a per-symbol cache cost more than recomputing).
* Do not keep large intermediate lists of objects when a stream can be
  processed incrementally.
* Light blocks of a tiled background are taken in groups that touch
  across a thin gap (8 pt): rationality-handbook-244's white cells of two
  tables 129 pt apart made one background, its outline and gaps axis and
  grid lines across both (parts.touching_groups, shared with heat maps).
* **Memory is let go after each page** (pipeline.extract, at the end of
  every page whatever happened on it): the graph lookups, the dashes of
  patterned lines, and through `Document.forget_page` the fonts pdfminer
  cached (each with its character map), the outlines and family members
  of glyphs read by shape, the tools of form XObjects and the scratch
  pikepdf document that content streams are parsed in (qpdf keeps every
  stream made in a document until it is closed: a whole page's content a
  page). Phister_DataProcessingTechEcon_2ed_1979-265-272 (eight scanned
  pages, Acrobat Paper Capture) kept 8.6 MB a page of OCR fonts with
  65 000-code character maps to the end of the file; it now returns to
  the same size after every page.
* 460-201 (InDesign-flattened R plots, 150 000 open circles, 39 MB) took
  6 min 40 s, now under two minutes, from four steps: outlined-text words
  are grouped from the real glyphs and the marker-like shapes ('o', '.')
  within six of a real glyph's sizes only (a word of marker-like shapes
  alone is no text; grouping 85 000 circles took four minutes - dropping
  also those that overlap other shapes was tried, and freed real
  fragments in cumulative-evol-hollywood-film-crews-007's clouds to be
  read alone as "1"); fragmented-circle centres are deduplicated through
  cells of 0.12 pt, and their arcs filed in cells of the search radius;
  stacked-bar segments are looked up by their left edge; a bar's
  neighbours in drawing order by a dictionary of drawing steps. Later
  72.5 s to 41 s (1.9 GB to 1.6 GB), output unchanged: outlined glyphs of
  one colour and size class whose middles share a cell of reach x 2^k /
  1.5 are joined at once as a bucket, and buckets paired only until one
  member pair joins and not at all when joined already (54 million pairs
  looked at for 14 000 piled glyphs, 20 s, now under 2); exact copies of a
  rectangle (corners and colour) are not filed for stacking, and a
  candidate's corner is checked before the candidates are sorted (2 650
  candidates for each segment top: 16 s under the profiler); each graph's
  bars are found once, not up to three times; whole circles filed in
  cells of the search reach, not of a radius; repeated outlines compared
  only between glyphs of one colour and box; the dashes of patterned
  lines worked out once per page (asked for twice).
* The shared indexes serve the searches (spatial.py, section 5):
  `SortedIndex` (one coordinate, a range by bisection),
  `spatial.BoxGrid` (boxes filed
  in every cell they touch; `near(box, reach)`) and `spatial.PointGrid`
  (items at points; `near(x, y, rings)` yields the 3 x 3 block of cells,
  or more rings, column by column, each cell in filing order, so that a
  search that keeps the first or last match finds the same one as a scan
  in that order). New code uses them rather than its own cell
  dictionaries.
* The refactoring of November 2026 (outputs byte for byte unchanged on
  all test cases; the suite 981 s to 569 s) removed these all-pairs
  steps: the upright bars that may be letters ('I', 'l', '1') looked at
  every glyph (now a BoxGrid of the glyphs, the bars taken for letters
  added as they are found: 2204.07073-010 98 s to 20 s,
  LogicProbPragSyllogistic_Reasoning-013 110 s to 15 s); marker-like
  shapes looked at every real glyph within the biggest one's reach (now
  each real glyph's box grown by its own reach, filed once:
  cumulative-evol-hollywood-film-crews-007 92 s to 55 s, log-clipped-
  markers 53 s to 20 s); the pieces near a dotted line's run, the
  symbols inside a legend frame candidate (counted once per frame), the
  numbers beside a numeric legend key (sorted by height) and stacked bar
  segments (filed by their bottom left corner) likewise; the ticks of a
  bare line are gathered only once it has its one 10^k label; subpaths
  over 40 pt are not searched for marker arcs.
* 2602.03839v2-029 (matplotlib lines with shaded bands as outlines of
  thousands of edges) took 25 minutes, now 7 s, its output unchanged: an
  outlined line's slices are cut only by the edges that span them
  (bisected), and the slice middles are chained through a PointGrid of
  the 12 widths a step may span (nearest first, ties to the earlier
  slice). gopinath2014mutations-004 (R smoothScatter, 9 000 bars) took 12
  minutes, now 20 s: shapes look only at the bars they may be centred on
  (bars sorted across), and stacked segments are filed once, those taken
  skipped by their key.
* 2407.03385v3 (28 pages, ten 15 016 x 1 252 pictures) took 3.5 minutes
  to report no graphs, now 6 s, and finds nine: a long thin picture is
  first looked at in 64 sampled rows across it (grey or RGB data; one
  row uneven and it is no colour strip) before it is read whole, and
  images with PNG or TIFF predictors are stored again without them when
  the file is opened (qpdf undoes them in C; pdfminer did it in Python).
* ESEUR-slowpages (four LuaTeX pages of R plots, 207 000 points in all,
  many lines drawn as thousands of separate two-point strokes) took 7.7
  minutes, now 1.5 minutes, its output unchanged: stroked line pieces
  join only the series of their colour and width whose ends they meet
  (the ends filed in a PointGrid of 0.05 pt; a piece outside its clip
  still tries every series of its colour, for a cut pair), the first in
  the order they were begun as before; a lone capped bar looks only at
  the symbols near its x (sorted across); a cap is sought only among the
  horizontal strokes of its bucket whose middles are near (sorted by
  middle); a legend label's neighbouring markers are found once per
  label among the symbols at its height (sorted by height); and line
  samples are joined into rows only with the open rows of their colour
  (taken left to right, a row ending 6 pt or more back is closed).
* BehavioralNetworkScience-305 (a network diagram, no graph; names and
  edges as filled outlines, 400 000 glyph readings) took 113 s, now 36 s:
  the glyphs of specks under 1 pt are not rasterised, and the rasteriser gives each
  edge only the sample rows it spans and marks the samples between pairs
  of crossings by bisection (the same cells as testing every sample).
  The test file ESEUR-slowpages is now its third page alone (17 s).
* BehavioralNetworkScience-319 (nine grids of thousands of coloured
  squares; no tick labels, axis titles or legend, so no graph) took 8
  minutes, now 11 s (10 of them executing the page): the edges of the
  squares make hundreds of tick groups, and each tested every tick
  against every small filled box for a legend key's median. The boxes
  are now filed in 21 pt cells by their low corner, so a tick looks only
  at the boxes that may hold it, and a group is decided as soon as 60% of
  its ticks are found in boxes, or can no longer be. (Graphs are found
  from tick labels before any marker work, so a page with none stops
  there; only that search needed to be quicker.)
* Profile with a 92 MB-stream page: about 15 s to execute, about 20 s for
  all the analysis after it. Reference times of this version (one core):
  200 000 markers 32 s, 472 000 markers 35 s, 50 000 outline fragments
  19 s, 14 900 markers 3.3 s, 216 small-multiple panels 1.6 s.


## 18. Problems met while building the current version

Each of these cost time; a new implementation should avoid them from the
start.

1. **Slow tokenizing**: pdfminer's parser took many minutes on a 69 MB
   stream. Then qpdf's tokenizer was fast but its object list took 2.5 GB.
   Solution: the streaming tokenizer (7.1).
2. **Quadratic steps on huge plots**: highlight-box search (stacked
   markers in one grid cell), legend line samples (every marker × every
   line), hole detection (all contour pairs), category mapping (min over
   all ticks per point), figure-legend matching, re-classifying every
   subpath twice. Each was fixed with an index or cache.
3. **Grid indexes and degenerate boxes**: a 3×10^9-pt box made a cover
   index loop for ever. Cap cells per box everywhere a grid is used.
4. **Overflow**: "2^2000 ≈ 10^602" raised OverflowError; parse such
   strings as non-numbers.
5. **Exponent minus dashes** of outlined "10^-2" labels were taken for tick
   marks; exclude them from tick detection.
6. **In-graph legend false positives**: require ≥ 3 keys, distinct
   signatures, similar sizes and regular spacing in a column.
7. **Markers beyond the axis ranges** (clipped out of view) were first
   dropped; the user requires them reported. Assign them to the graph they
   were clipped to.
8. **Empty output**: with no points, print no header and create no `-o`
   file; the "no graph" warning text is "No vector graphics found".
9. **Marker centres**: R's equilateral triangles were 0.21 data units off
   (box middle instead of centroid); pentagons/stars 0.06–0.07; asterisks
   with unequal rays reported twice. Measure against synthetic plots with
   known values (19.4) rather than guessing.
10. **Output precision**: 6 significant digits added up to 5e-5 error,
    4,000 times the precision of 10-digit coordinates. Choose digits from
    the coordinates' precision (16). Guard digit needed to reach the bound.
11. **Accuracy experiments can mislead**: averaging a circle's arc ends
    looked better in theory but was worse on files with known truth; the
    synthetic plots' marker radius (2.5 pt) shared the centre's rounding, so
    averaging could not help. Check every "improvement" against real files
    with known values (supplied reference, values on a known grid).
12. **Measurement precision**: true-value files written with 10 significant
    digits added 5e-9 error to the measurement; write them with full
    precision (`repr`). A hand-made reference rounded to 6 digits (2010.67 for
    2010 + 8/12) made a correct program fail.
13. **Captions**: labels set apart from their text ("Figure 1." then a wide
    space), double-spaced captions, monospaced words set larger, in-text
    references ("Fig. 2).") and figures whose caption lies below several
    stacked graphs each needed a rule (14.2).
14. **Tool metadata**: document-level Creator is usually LaTeX/Word; embedded
    graphics' info names converters as often as plotting programs; MATLAB
    strings carry escapes and an OS suffix (15.1).
15. **Style guessing**: a rainbow plot accidentally matched an Office
    palette; tolerant colour matching made R's rainbow #FFBF00 look like
    Excel's #FFC000. Hence the share threshold and exact-before-near
    matching (15.2).
16. **Version-dependent tests**: a test that read the tool of a matplotlib
    file broke when the generator re-created the file with a newer
    matplotlib. Tests must not depend on versions of tools that generators
    use.
17. **Shell quoting in the test runner**: an apostrophe ("R's") in a case
    name broke the bash script; a heredoc inside a here-document ended it
    early. Keep case names free of `'` and generate edits from files.
18. **Empty subpaths**: an Inkscape-converted SPSS plot wrote a bare
    move-to after every shape. Kept as subpaths, they made every one of its
    496 markers look like a letter with a hole, and only the legend key and
    two text glyphs were reported. Drop segment-less subpaths.
19. **Letters as markers**: with all text outlined, 'o', 'c', full stops,
    'i' dots and a capital 'N' were reported as markers (in captions, axis
    titles and legends), and a stray 'N' in a bar chart even stopped its bars
    from being looked for. Fixing it took care: including marker-like
    shapes in words also absorbed a diagonal run of overlapping diamond
    markers and changed the page's reading direction vote. Hence the
    overlap, in-line and vote rules (8.3).
20. **Pixel-snapped plots**: the SPSS plot's renderer placed markers and
    ticks on a 0.43 pt grid, so points are off by up to 0.06 x units
    (all points of one x value share the same offset). That rounding happened
    before the PDF was written and cannot be undone; the extracted points
    reproduce the legend's regression line to within 0.8% in slope and 1.2%
    in intercept.

21. **Slanted error bars**: Excel draws each error bar as two halves from
    the marker's centre to the centre of its cap, and its coordinate
    rounding moves one end by a quarter of a point, so the halves lean by
    up to 4 degrees. An exact horizontal/vertical test found bars on only a
    few of the 30 points; accept segments within 0.3 pt or a tenth of their
    length.
22. **A label taken for a multiplier**: matplotlib's log-axis minor labels
    "3×10^1" were not joined (mathtext spaces the "×"), so a lone "10^1"
    stood beside the neighbouring panel's x axis and was applied to it as a
    "×10^1" multiplier: every x value came out ten times too big, and the
    log axis itself got no labels at all.
23. **Circles of two arcs**: GraphPad Prism draws each marker with two
    half-circle Béziers; the box of their control points is 4/3 taller
    than wide, so none of the 140 markers was taken for a circle.
24. **Shared axes by accident**: stacked graphs with one row of x labels
    worked because the pairing never checked the second gap; but that also
    let any graph whose axis was unreadable take the scale of the graph
    below it, which had put wrong category names on a two-bar chart in
    the corpus for a long time. Sharing now has to be justified by the
    graph's own ticks (section 10).
25. **Ticks as outlined boxes**: InDesign draws each tick as a 0.3 × 1.5 pt
    rectangle, filled and stroked; closed stroked subpaths were never
    ticks, and once they were, the stroked copy duplicated every position
    and the box tops joined into false axis lines.
26. **Corner labels**: in a boxed plot whose end labels (1990, 2020; 0.01,
    1) sit at the frame corners without ticks, the year labels came as one
    string "1990 1995 2000" that could not be cut at the ticks, and the
    right scale had a single tick. Trying the line ends as ticks fixed
    both — but on a lattice frame split at panel borders it turned every
    piece into a two-label axis, and on an axis starting before 0 it put
    0 at the line's start: hence the fit-quality test.
27. **A tick taken for a minus sign**: an inward tick just left of the
    right-hand label "0.1" made it −0.1. The frame's right edge was the
    rectangle's implicit closing segment, so a check of `l` segments only
    missed it.
28. **Small-caps captions** read "figure 2." in lower case.
29. **No ticks, no axis lines**: a seaborn darkgrid plot has white grid
    lines on a grey rectangle and nothing else; grid lines stand in for
    ticks only when they start on an axis line, so the grey rectangle's
    edges must serve as axis lines. Its thin diamonds ('d', aspect 0.6)
    were no shape at all, and its caption became the graph title.
30. **Speed with many points** (refactoring round): outline fragments of
    clipped markers took 68 s, mostly in grouping glyphs into words (a grid
    sized by the median glyph) and testing marker-like glyphs against all
    others of their word (words of 16 000 fragments); a per-symbol graph
    cache and a per-id subpath cache each turned out slower than the work
    they saved and were replaced (section 17).
31. **Grid lines only**: ggplot2's theme_minimal has neither ticks nor axis
    lines. Grid lines stood in for ticks only when an axis line was found
    at their ends; one panel's grid happened to start on the other
    direction's lowest minor grid line and worked, its neighbour's did not
    (2.2 pt off, the tolerance being 2.1 pt) and lost its x axis. Upright
    category labels were anchored at the end of their baseline, 2.4 pt off
    centre, so the "between ticks" layout fitted better and every bar got
    its neighbour's name. Labels "10kB" ... "1MB" and "1.26x" were words.
32. **A page that never finished**: an R plot drawing its curves as 441 000
    one-segment strokes (and 9 999 tiny circles) beside long axes; the
    crossing-stroke grid of problem 30 had cells sized by the median
    stroke (0.002 pt), so each long stroke scanned some 10^8 cells. With
    length classes the page takes 18 s.
33. **Control characters as coordinates**: the axis labels of matplotlib
    3.3.3 graphs in 2305.15675v1, in Type 3 copies of Arial without ToUnicode
    whose /Differences name glyphs by glyph number ("uni00000019" for code
    54, "6"), came out as NUL 0x19 ..., and were then used as category
    names for both axes. The codes themselves are ASCII. (A first fix,
    written without the PDF, read the embedded program of CID fonts and
    dropped control characters: it removed the labels, and with them the
    graphs of four pages.)
34. **Grid lines through three panels**: matplotlib panels with grid lines
    for ticks, three in a row with the same height: their vertical grid
    lines made one group spanning all three, 83 pt lines against a 461 pt
    span, so not "grid lines" but ticks too long for any axis line - no
    graph at all. Then the lower panels took the upper panels' axis title
    "Hours" as their title, and the centred one-line caption took on the
    first line of the right-hand column below it. A caption continues only
    with a line that starts where it (or the line before) starts, ends at
    its right edge, or is centred under it.
35. **Two panels sharing project names**: ggplot2 panels without ticks or
    axis lines, a light grey block over the positive half of each panel.
    The project names were measured from the implicit axis line and
    sometimes fell inside the grid span; the mean markers (open circles,
    larger) that happened to surround a triangle or square of the same row
    were taken for highlight boxes (pexpect, portalocker lost their means);
    "FULL higher" came as "F", "ULL" and "higher" and was named "F"; the
    open-symbol keys appeared twice, one per point layer.
36. **Axes crossing in the middle**: three Excel scatter plots with log
    axes (0.1, 1, 10) crossing at 1; the axis lines meet halfway along each
    other, not at a corner, so no graph was found ("No vector graphics
    found").
37. **Labels without ticks**: an Excel line chart of 1061 loops, the x axis
    labelled 1, 101, ... 1001 with no tick marks, the y axis a log scale
    whose only "ticks" are the axis line at 1 and a grid line at 10. Only
    the y axis was found; then the body text above the chart's box became
    its title.
38. **No ticks anywhere**: ggplot2 panels with axis.ticks blank - five
    graphs, labels at the four corners and between, no tick marks. Nothing
    was found. Then: the y label "0.50" ran into the sideways axis title
    (a 14-glyph word, unread); the markers, flattened with semi-transparent
    error bars into pieces of blended colours, were counted as stacks of
    up to four (all colours of all three series on one ladder; the strip
    under each error bar read as a second layer), and the whole markers of
    the two lower graphs were counted four times as the darkest shade; each
    lower marker was found twice (body and outline ring) and the model
    curves' vertex dots counted as points; the facets without labels took
    the scale of the panel to their right; "(c)" became the title of the
    facet above it.
39. **Stacked charts with grids of one width, half of them outlines**
    (Peruma_PhD-096): two Google Sheets bar charts, one above the other,
    their grid lines exactly as wide. Taken as one grid, the upper chart's
    tallest bar became its axis line and the lower chart's lines, left with
    the upper chart's top line, made no axis; so the upper chart took the
    lower chart's names and the lower chart was lost. Grid lines of one
    width now split into evenly spaced runs of three or more where the gap
    between runs is over twice the step of each (`axes.ticks._stacked_grids`).
    The upper chart is all outlines: its turned category names were joined
    sideways to the next name (`category_labels._turned_upright`: words join
    along their own line); its lone letter N, symmetric under a half turn,
    was taken for a marker (a half-turn-only polygon must also have a
    mirror line across or along the page, as a squashed regular polygon
    does: `symbols._rotationally_symmetric`); the rounded tops of its
    lowest bars, just above the axis line, joined the row of names (labels
    are kept on the side of the line where most of them stand). Both charts
    name only every k-th bar (k = 3 and 2): the bars between take an empty
    x, not the nearest name (`grouplabels.unlabelled_categories`).
40. **A filled-in form** (2000_005_001_13754-051, Standard Form 298):
    the rules of its numbered cells passed for axes. Two cell headings,
    "security" and "UNCLASSIFIED", one each side of a cell, level, were
    taken for an R strip chart's two categories on the only two ticks of
    a line. Two names on two ticks must now each be centred on its tick
    within half a font size (`labels._NOM_TWO_CENTRE`); these stood 0.6 of
    a font size off, towards each other. And whatever passes for a plot
    there: all the form's text lies within its frame, and some of its boxes
    hold very many words. A graph is dropped when the frame of rules around
    it - the box spanned by the rules 13 pt long or more that meet its box,
    the rules meeting those, and so on - is more than twice its size and
    holds more than three times --max-words of running text within boxes
    of those rules, a rule above, below and either side of each line
    (`nongraphs.ruled_form_words`; 2305.15675v1-015's three histograms,
    chained by their bars, spanned the body text under them). A chart's frame and grid lines span
    little more than the chart; ticks and marker strokes are shorter.

**Shapes tried as letters** (`normalise.outlined_text.letters`, the user's
Fuchs_PhD-121, 3368089.3417046-005 and 2000_005_001_13754-022, 2026-12-28:
drawings, no graphs, each over a gigabyte and two minutes). A bar or a dot is
tried as a letter of a font only on the baseline of another letter of that
font, about as large (`_on_line`). A slant is tried only when half as many
shapes again are letters at it as at the middle one of the 34 slants
(`_slants`): arrowheads are letters at every slant alike. They now take 100
to 185 MB and 3 to 11 seconds.

**Fonts naming every code** (`read.code_map`, BYTE-Printers-1993-11-018): a
ToUnicode map of more than 4096 codes is kept as two bytes a code (130 KB in
place of 10 MB).
