# pdfgraph2csv specification — Text: words, numbers and labels; titles and figure captions

Part of the specification; the contents are in [../SPECIFICATION.md](../SPECIFICATION.md).

## 8. Text

### 8.1 Hidden text

Labels are sometimes "edited" by painting a white box over them and writing
new text on top (e.g. the values beyond an axis break). Remove glyphs (and
glyph outlines) that a later opaque rectangle or image covers. Use a grid
index of cover boxes — but **cap the number of cells per box** (e.g. 10,000)
and test bigger boxes one by one: a degenerate box 3×10^9 points across once
made the index try to create 6×10^15 cells (an apparent infinite loop).
A box covers only what lies within its clipping box (2305.15675v1-015: the
bars of a log histogram, drawn down to y = -13 826 and clipped to the
plot, hid the x tick labels and axis title under it; jordan-teh-026's
last x labels, "5", come back the same way).
A picture that shows the glyph again hides nothing: where the glyph's box
(sampled 5 x 5) holds a pixel within 0.25 of the text's colour among
pixels differing by 0.3 or more in brightness (the flattened transparency
of an Acrobat or Illustrator export redraws a region as pixels, its
labels included: Flexible-learning-002's "0" and "5" of "500").

A drawing placed several times through windows - forms of the same
content (the same stream bytes) with different boxes, each showing a part
of it - keeps of each placing only the paths that reach into its form's
box (within 0.5 pt). 3832783.3834484-004 places one drawing of three
Excel charts in three forms, each form's box showing one chart: read
whole, each chart came three times, shifted, and no graph was found.
Other paths outside their form's box stay: marks clipped out of view are
reported (plus-symbols-log-axes, ESEUR-intro). A cover hides text only
within its own clip and its form's box.

A Form XObject's /BBox clips what the form draws, as the PDF specification
says: text whose middle lies outside its clipping box or its form's box is
not seen (Sovinsky-paper-017: the included Stata graph is a whole A4 page
in a form whose box holds just the graph; the page's old caption "Figure
4: ..." lies outside it, and the paper's caption reads "Figure 5: ...").
A text's middle is that of its run of glyphs, from its start to its end
and half its height up (boxer 45: each label in a form whose box, in
whole points, starts up to 0.6 pt after the text does - its start point
outside, every glyph seen; seven labels were lost).
The form's box is not made the clip of the paths and markers it draws:
every mark of a figure then carried the figure's box, and the markers of
log-inset's insets went to the main graph.

Invisible text (render mode 3) with no letter or digit is dropped: it is
no label, only a mark (SoftwareCostEstMetricsManualDefenseSystems-103:
TikZ writes an invisible "." at every picture, which ended the caption and
named a series). Invisible words stay: OCR text laid over a scan, or over
glyphs drawn as outlines.

### 8.1a Broken ToUnicode entries

Office for Mac (via Quartz) maps codes of Calibri subset glyphs it cannot
name to themselves: the space (code 0x24) to "$", the "ti" ligature (code
0x38) to "8".  In a subset font (ABCDEF+ prefix) whose codes are given out
afresh (at most a quarter of its ToUnicode entries map a code to itself),
an entry mapping a code to itself is repaired when the embedded TrueType
program shows it wrong: a glyph with no outline and a positive advance is
a space; a glyph whose character another code of a different width
already has is a lost ligature, identified among the standard Latin
ligatures (ff, fi, fl, ffi, ffl, ft, tt, ti, tf, ...) as the one whose
letters (glyphs of the same font) start where it starts, span its height
and are within 3% of its width together; "\ufffd" if none or several fit.
A glyph of a made-up name (no character name, no ToUnicode entry) that
no glyph of the font draws alike is tested the same way on the outlines
of the embedded CFF or TrueType program (argumentative_theory-
predictions_evidence-007: Calibri's /g415, the "ti" of "Lie detection").

A ToUnicode entry mapping a two-byte font's code to a space is repaired
when the embedded TrueType program's own cmap gives that glyph a visible
character that is not a private-use code (Word's Arial subsets in
2020.01.30.927558.full-023 and -026 map glyph 0xEE, "multiply", to U+0020
as well as glyph 3; 61676858-74's program calls its space U+F007, which
stays a space).

* The standard Symbol font with no `/Encoding` is read in its own
  encoding: Greek letters for the Latin ones, and the mathematical signs of
  its upper half ("×" at 0xB4, "−" at 0x2D, "±", "°", "≤" ...). R's pdf()
  writes "2.5 × 10^-5" so (the user's ggplot2-pdf styles page axis-sci,
  whose "×" had read "´" and the labels "10^-5" as categories).

A simple font whose dictionary names no /Encoding and whose embedded
program is CFF (FontFile3/Type1C) uses the encoding built into that
program: its codes are read as the program's glyph names (Adobe Glyph
List) before pdfminer's standard-encoding guess. pgfplots sets tick
numbers in TeX's math italic CMMI, where code 58 is "period" (the standard
encoding's ":"): "0.5" was read "0:5" (SoftwareCostEstMetricsManualDefenseSystems-103).

### 8.1b Glyphs known by their outlines

Some producers rename the glyphs of a subset ("s0" ... "s9" in PostScript
copies of TrueType fonts, "Helvetica+T42"), leaving names that are no
character names.  Such a glyph is read through its outline in the
embedded CFF or TrueType program: a blank glyph with an advance is a
space; otherwise the character of the one named glyph drawn with the same
operations at coordinates within 2 units, in the same font or else in a
sibling subset of the same font on the page (the interpreter notes the
fonts of every resource dictionary it meets).  A CID-keyed CFF program
converted from TrueType keeps the TrueType glyph numbers as CIDs, with
no glyph names ("cid00019") and often no ToUnicode map (R's embedded
Arial, ArianeWuerbach-Phd-219): when every name is a CID and the shapes
agree with the Macintosh standard order of the first 258 TrueType glyphs
(CID 3 blank; three or more of the digits 19 ... 28, all of one height
within 6% and taller than wide; a period at 17 small and on the
baseline), the CIDs are read in that order (3 space, 17 period, 19 ...
28 digits, 36 A, 68 a, ...).  Codes of a two-byte font
with Identity ordering that is not embedded and has no ToUnicode map are
unknown ("\ufffd"); in a legend name, one between two numbers is a range
dash ("85–90").

### 8.1c Repeated text

Copies of a text drawn again on (nearly) the same spot - same string,
font, size and colour, the start within a tenth of the size - are read
once, before anything else is done with the page's text
(Mohamed_Rakha_PhD-072: ggplot drew each of four quadrant labels 25 776
times, once per data row, 0.01 to 0.04 pt apart; the 103 133 texts made
the page take 88 s, now 3 s). Joining text into lines keeps a running
largest size per line (a maximum over all its items made a long line
quadratic).

### 8.2 Words and numbers

* Merge text pieces that continue each other on the same baseline (same
  size within 5%, gap < 0.15 em; < 0.45 em either side of a "×", which
  mathtext spaces: matplotlib's log-axis labels "3×10^1" come as "3", "×",
  "10" and a raised "1"; and either side of a ":" or "=" after or before a
  letter or digit, which R's plotmath spaces: Seongmin-PhD-036's slanted
  "VSM(γ : 0.6)", gaps of 1.2 pt at 6.6 pt).  Within one text run, digits
  more than 0.6 em after a number (a space is about 0.28 em) start a new
  label: that page's tick labels 1000 ... 3500, one run 0.84 em apart.
  So do digits more than 0.6 em after a short label of a number and a
  unit (8 characters or fewer, holding a digit): boxer 31's "2 d" and
  "8 w" in one run, 0.87 em apart.  Texts drawn in forms whose boxes do
  not overlap are never merged (boxer 45: Excel's labels, one form each,
  "75-106 um" ending where "106-250 um" starts).
  A text ending in a comma joins the next on its line across a word
  space, with a space: "M-Avg," and "ε=|Δ|" in two fonts
  (2020.01.30.927558.full-026).  A lone "1" joins a "−" (or a "−1", the
  minus already joined to the 1 of "10") 0.45 em away, and "1−" the
  "1" of "10": matplotlib's logit labels "1 − 10^−2" are read as 1 −
  10^−2 = 0.99 (`1-10^k` in parse_number; mpl-scale-logit-labels)
* **The range of a float** (asked for by the user): a number written as a
  power of ten ("10^308", "1.7976931348623157×10^308", "−10^5") or in
  e-notation is read over a float's whole range, down to its smallest
  subnormal (10^−323): "10^n" is read as the text "1en", exactly.  A
  number beyond it - overflowing to infinity ("10^602" in body text,
  dm-book-433's 10^338) or to 0 from a mantissa that is not ("1e-400") -
  is no number.
* **Stacked fractions**: a whole number over another (same size,
  centred within 0.25 em, baselines 0.7 to 1.4 em apart) with a filled
  level bar in the gap between them (under 0.12 em thick, as wide as
  either number or up to three times) is a fraction, one text "1⁄2" of
  value 0.5: mathtext's `\frac`, the label ½ of matplotlib's logit axes.
  The bar must be filled: the strokes of '+' markers between stacked
  legend numbers are none (plus-symbols-log-axes)
  (VaskeBeaman2006-Lessonslearned-003's equal values over neighbouring
  bars, "4 4", now label both bars: 22 more of its bars labelled). A
  Two plain numbers on one baseline, of one size, touching but each a
  text of its own, stay apart when joined they would be no number
  ("1990.00" and "1990.25" crowded under their ticks:
  stress-mpl-crowded-years).  A small raised number directly after
  "10" is a superscript exponent: "10" + "3" → "10^3".  A raised sign
  drawn on its own (TeX sets the minus of 10^{-3} from a symbol font) is
  first joined to the digits that follow it at its size, within 0.3 of
  its size: "10" + "−" + "3" → "10^−3".
  Digits of the exponent's size drawn one after another, each touching the
  last (within 0.05 of its size), are one exponent: "10" + "1" + "2" →
  "10^12" (2403.05812v1-008).
* Text set last letter first (Memory_systems_cacheDRAMdisk-051, InDesign:
  every slanted label and turned axis title): a piece whose glyphs each
  end where the one drawn before them begins (word gaps of up to 0.45 em
  where its text has a space) is put in reading order ("ety" → "yte"), and
  a piece that ends where the previous one begins on its baseline goes in
  front of it, with a space for a gap of 0.15 to 0.45 em (the spaces are
  moves, not glyphs): "1 chan x 1 byte", "Cycles per Instruction (CPI)".
* A slanted or turned piece that begins on the baseline of the one drawn
  before it (within 0.1 of a font size, running the same way, as large)
  0.15 to 0.5 em beyond its end is its next word, joined with a space,
  when a letter stands on each side of the gap (s10664-022-10192-9-032:
  Distiller kept R's slanted names "typo fixing", "task adding" as words
  1.47 pt apart at 5.3 pt, no space; 2610.03095v1-019's cell values,
  turned in a column of small cells, stay apart).
* Quantities with SI units are read in the base unit: a number, an
  optional space, an optional prefix (p n u µ m k K M G T) and a unit (W,
  Hz, V, A, J, F, Ω), or a prefixed metre (22 nm, 0.18 um).  300 mW → 0.3.
* An axis whose labels fit no scale but grow along it and fall back by
  about 1000 times what their steps lead to expect (10 ... 500, 1, 2, 5:
  MHz then GHz, the units drawn as outlines) is read with the labels after
  each fall multiplied by 1000 (values in the unit of the lowest labels),
  if a log scale then fits all of them.
* A log axis whose ticks are evenly spaced (within 2%) with labels
  between its powers of ten that are rounded names (1x, 2x, 5x, 10x: really
  1, 2.15, 4.64, 10) is fitted to its powers of ten alone (2+ needed, the
  others within 10% of the values they give).
  Small capitals ("FULL" set as "F" + smaller "ULL"): an all-capital piece
  of 0.6-0.85 of the size touching (< 0.15 em) a capital joins it; the
  item keeps the bigger size.
* Each merged item gets `bbox`, `center`, `angle`, `rotated`, `value`.
* Commas in numbers (the user asked for this): by default a comma
  separates thousands - "2,000" is 2000, "1,000,000" is 1000000, "4,0"
  is 40 - whatever else the page writes. With `--decimal-comma` a comma
  is the decimal point and dots separate thousands: "4,0" is 4, "1,500"
  is 1.5, "1.234,5" is 1234.5 (Korotayev_Doomsday_preprint-005: x axis
  4,0 … 0,0, y axis 1,E-10 … 1,E-01, read with the option).
* A label of two numbers, the second in brackets (`50% (71)`), takes the
  first as its value and keeps the second as `pair` (2604.19400v1-015's x
  labels: a share of the samples and their total amount); see section 16
  for how points on such an axis are written.
* `parse_number`: plain numbers, `1,000`, `$5`, `25%`, `10^3`, `2x10^3`,
  fractional exponents (`10^+0.2`, `10^-1.0`: 2355585.2355594-006),
  `2×10^3`, Unicode minus (U+2212) and the soft hyphen (U+00AD, drawn as
  the minus by Microsoft Print to PDF: prob-book-171), '95-style years, dates (decimal year),
  and numbers with a unit or scale suffix: byte sizes in SI units (`B`,
  `kB`, `MB`, `GB`, `TB`, `PB` = 10^3n; the value is in bytes) and binary
  units (`KiB`, `MiB`, `GiB`, `TiB` = 1024^n), thousands and millions
  (`10k`, `10K`, `2M`: ggplot2's label_number(scale_cut)), billions (`B`
  after a number with a decimal point, `2.00B`, `18.0B`: d3's number
  format - no fraction of a byte is a size; 978-3-031-36060-2_2-006's y
  labels, `500M` beside them; and after a whole number, `5B`, on a page
  that names no byte unit - KB, MiB, bytes - at the user's request: K
  thousands, M millions, B billions, PsychologyToPhylogeny-AnalysisCultEvo-170),
  amounts of money, a currency sign beside k, m or b (`70 b€` = 7e10:
  embeddedsystems-study-181105_en-136),
  factors (`1.5x`,
  `1.5×` = 1.5), and durations - a number and a unit of time, the value
  in seconds (`ns`, `µs`, `ms`, `s`/`sec`/`second`, `min`/`minute`,
  `h`/`hr`/`hour`, `d`/`day`, `w`/`wk`/`week`, `mo`/`month` = 365.25/12
  days, `y`/`yr`/`year` = 365.25 days, plurals too, lower case; a bare `m`
  is not taken): a log time axis labelled 1 s, 15 s, 1 min ... 64 h (the
  user asked for these). Not other letters ("5G", "3D" stay words).
  On an axis whose labels are all durations, the values are given in the
  smallest unit among its labels (user's rule: labels in min, hour and day
  give minutes; 1 s ... 64 h gives seconds), `label_values.duration_axis`.  When
  a label is in days or longer and the calendar values do not fit the
  ticks, working time is tried as well: a day of 8 hours, a week of 40, a
  month of 167 and a year of 2000 hours (charts of task length place
  "1 day" at 8 hours: 2610.30307v1-003); the reading that fits more labels
  is kept.
  Labels in units of their own are numbers too (`unit_number`; once read
  as categories, each point given its nearest label): clock times
  (`08:45` = 8.75, the first field plus the others in sixtieths; `6pm` =
  18, 1 to 12 only, so `50pm` stays picometres), degrees (`50°`, `20°C`,
  `10°W` = -10: south and west negative), decibels (`-20 dB`, `dBm`),
  currencies besides the dollar (`€`, `£`, `¥`, `₹`, `₩`, `₽`, `₺`, `₪`,
  before or after the number), fractions (`3/10`, numerator and
  denominator of up to three digits, so `2020/21` stays a word; `½`) and
  multiples of pi (`π/2`, `3π/4`, in radians); powers of 2 and e (`2^3`,
  `e^-1`, e also written `2.718281828459045`: log axes of base 2 and e,
  their raised exponents joined to the base as to 10); and dates with a
  clock time (`2024-03-01 06:00` as a decimal year, a day a twelfth of
  its month's share; with no year, `01 Mar 06:00`, the day of the year
  plus the fraction of the day).
  Return None for values a float cannot hold or exponents above 300 (body
  text "2^2000 ≈ 10^602" once raised OverflowError) and for non-finite
  values.
* Dates: only unambiguous forms — a month name with a year ("Mar 2010",
  "15 March 2010", "Jan-10") or a full ISO date; value year + month/12 (+
  fraction of the month). "2010-11" stays unparsed (a range).
* `month_index`: "Jan", "January", "Sept", "jan.", "Janu" → 0..11 (python-
  dateutil's month names).
* Numbers set in a row with a drawn dash (a filled bar under 0.8 font
  sizes long, at their mid-height) in each gap between them (each gap
  under 0.8 font sizes, the numbers level within 20% of their height) are
  one date when the joined text reads as one: "2019" "05" "13" →
  "2019-05-13" (2101.10789-008's date labels, their digits outlined and
  read by shape, their hyphens separate bars the digit reader does not
  take). Normaliser `dashed_dates`, after `vector_minus`.
* A thin horizontal filled bar just left of a numeric label is a minus sign
  drawn as a path (matplotlib with Type 3 fonts): make the label negative.
  Not a bar of a path holding two curved contours or more, an outlined
  word (s10664-023-10339-2-027: the hyphen of a turned "Characteristic-1"
  beside "0.75").
  Not a bar that touches a vertical line 20 pt or longer (including the
  closing edge of a rectangle), or that such a line crosses: that is a
  tick on its axis or frame, with the label beside it (Memory
  systems_cacheDRAMdisk-062's right axis ticks cross its line: 50 ... 250
  were read negative). Only the part of a line inside its clipping box
  counts: the error bars of 2401.16279-023's log bar chart run off the
  page, clipped, and passed the ends of a minus sign in another graph.
  When the label so made negative is a smaller exponent raised 0.15 to
  0.8 of the base's size above a "10" whose end the bar starts at (within
  0.4 of its size), the two are one label, 10^-n: matplotlib's mathtext
  draws the minus of "10^{-2}" as a bar, and the gap it takes kept the
  exponent from being joined to the 10 (2401.16279-023: 10^-2 and 10^-1
  both read 10).
  Nor are the bars of a column (one left and right edge, to 0.1 pt), one
  of which stands before a 0: no axis labels a value -0, so they are the
  ticks of a colour bar with no outline (2602.04824v1-010: seaborn's
  0 ... 7 read as -0 ... -7).

`Jan 01`, `Jan 15`, `Feb 01` with no year (base R's axis of dates over a month
or two) are days of their months when, as years, they would go back along the
axis, or are the weeks of one month: months from 0, each day its share, read
between the ticks (`label_values._named_month_days`, stress-r-days-no-year).

### 8.3 Text drawn as outlines

Read besides: a letter, "=" and a number of three glyphs or more, two such on
the page ("k=0.02": 1707.08356v2-018); ratios, digits either side of two dots,
three on the page ("1:7": n9qCEP9fd2QoJRYZr-010, `outlined_text/ratios.py`).
Five or more lone "1"s in a colour nothing else is written in are the dashes of
a curve, no text (1-s2.0-S0166497225000653-main-018).

Some PDF writers convert every character into a filled path. Then:

* The slivers of a drawing whose transparency was flattened (a page of
  1000 or more filled pieces 0.3 pt thin or less, among them 1000 or more
  specks in 10 colours or more; and paths of 50 pieces or more, half of
  them slivers) are no glyphs (Flexible-learning-002: bars cut into
  strips, shaded bands cut round them, read as hundreds of unread words).

* An unread word turned a quarter turn (glyph middles within 0.6 of the
  widest glyph across, spread further along) is offered glyph by glyph
  with its thin glyphs drawn as dashes ("-", "I") that continue its column
  within a glyph of either end: heuristics-improve-precision-erroneous-010's
  "C,CV-I" and "C++,CV-I" otherwise ended 5 pt short of the axis, and two
  of six names fell out of the label row.
* A lone marker-like glyph ("C" of "C Arrays", taken for a filled circle)
  is a word of its own when a horizontal word of three glyphs or more
  starts less than its height after it, as tall as that word's tallest
  glyph and on its baseline (the median glyph bottom) within a tenth of
  its height, and no other lone shape of its size stands within three
  heights (markers come in sets: cumulative-evol-hollywood-film-crews-007).
  The "C" in heuristics-improve-precision-erroneous-010's legend was a
  marker in the plot, and markers kept its bars unread.

* Only real glyphs and the marker-like shapes ('o', '.') within six
  of a real glyph's sizes are grouped into words (section 17).
* Glyph = an outer contour plus the contours of the same path inside it
  (holes). Word = glyphs of one colour closer than about half a glyph
  (spatial grid: pages can hold 100,000+ shapes). A filled straight line
  (one subpath of straight segments, 0.5 pt or longer, no area) paints
  nothing and is no glyph: 3576042-018 (matplotlib) fills every tick mark
  that way, and the empty contour made each x label unreadable. Tiny
  curved specks of no area stay (cumulative-evol-hollywood-film-crews-007's
  glyph fragments).
* A solid oblong (one contour filling its box) 2 pt thick or more and
  twice as long is a bar or a segment of one, never a glyph
  (2028-36058-001-007: stacked bars 5.8 pt thick, the darkest as black
  as the outlined names beside them, joined every row's name and value
  into one "word"; 2408.10327v1-008's first legend key of its second
  chart, swallowed into such a word, is now reported).
* A word that is several lines of upright text set close (lines under
  half a glyph apart) is cut into its lines, each grouped into words
  again: three rows or more of two glyphs or more, rows 1.5 pt tall or
  more, alike in height (within 40%) and apart by a fifth of it or more
  (2028-36058-001-007's 40 names and 40 values, rows 6.5 pt apart in
  4.6 pt glyphs, were two unreadable "words"; the touching halves of
  markers drawn in pieces, cheyette2024limited-008 and
  cumulative-evol-hollywood-film-crews-007, and labels set close over
  one another, horowitz2014-004, stay whole).
* An unreadable "word" made only of plain upright rectangles (contours
  filling their boxes) is bars standing side by side, not a label: it is
  no category or legend label (Memory_systems_cacheDRAMdisk-051's stacked
  bar segments, touching the x axis, took the category labels' places).
* A glyph drawn again in the same place (same colour, box and outline, to
  0.01 pt) is one glyph; its repeats count as text (never markers) but add
  no outline. cumulative-evol-hollywood-film-crews-007 draws its axes and
  tick labels up to four times over: each "1910" was eight overlapping
  glyphs, which form no line of text, so no label was read, the scales
  fell back to tick numbers (#1, #2 ...) and the third panel was lost.
* After an outlined word on its baseline, a lone shape that is a Greek
  letter in some font and no other letter in any is that letter (gnuplot's
  "Duration δ (sec)"), and a letter lower than the end of a line of eight
  letters or more is its index ("Number of left clicks cL"); panels' letters
  "(a)", "(b)", two or more of one font and size, are read
  (`outlined_text.letters`, pellegrin2021-042).
* A word under 1 pt both across and up is a speck: its glyphs are read
  only from their proportions ('1', '.', '-'), never rasterised against
  the digit templates. BehavioralNetworkScience-305's network diagram
  draws its edges as tens of thousands of filled slivers, each read four
  ways, and rasterising them took most of a minute and a half. (Reading
  specks as '1' stays: cumulative-evol-hollywood-film-crews-007's marker
  fragments read that way are text, not markers, and its points depend
  on it.)
* Read each glyph by rasterising it (even-odd fill, 3×3 supersampling) to a
  12×16 grid and comparing it with built-in digit templates (Liberation
  Sans/Serif/Mono and DejaVu Sans renderings of 0–9, each with its ink aspect
  ratio), in each of the four reading directions; keep the direction where
  the word reads as one line with the best quality. A glyph shorter than
  0.88 of the word may also be an 'e' (on the baseline, taller than 0.6 of
  the word) or a '+' (centred between 0.35 and 0.65 of the word's height,
  clear of the baseline, taller than 0.45 of it) or, placed so too, a
  '×', from Liberation Sans and DejaVu Sans templates: R's e-notation
  labels "1e+00" and "5e-04" (Statistical_Test_Coverage_for_Linux page 10,
  where no label was read and the graph was lost), matplotlib's outlined
  "1e-6" and "×10^−5" multipliers (the user's matplotlib-svg-* PDFs). A
  glyph under 0.4 of the word's height, its middle below 0.3 of it, is a
  ',' when 1.3 times as tall as wide or more (its tail below the
  baseline), else a '.' (matplotlib's outlined "12,500" read 12.5). Full-height glyphs are compared with digits
  only - and with the '+' when about square (aspect 0.8 to 1.25: no digit
  is), which is a '+' at quality 0.9 when its single contour keeps every
  corner near the horizontal or vertical centre line (within a fifth of
  its size) and reaches the middle of all four sides (2355585.2355594-006's
  exponents "+4.0": the plus as tall as the digits, its 0.19 pt bars
  thinner than a raster cell).
* **Numbers alone tell their font** (`outlined_text.letters._fonts_of_numbers`):
  numbers are read by their exact outlines in the fonts of the words read,
  and in a font of which three different digits or more stand on the page in
  one size and direction (2401.02772-027, its only words "log2(k)"). Of
  turned text 0, 1, 6, 8 and 9 do not count: they are digits upside down too,
  and the font told is told for that direction only (stress-wk-plot-over-names:
  "650" upside down is "059").
* **Which way up** (`outlined_text.close.rows_way_up`): three numbers or more
  in a row are read the way up that suits them all best, where the page's
  longer words say nothing of that direction (6 and 9).
* **Close readings** (`outlined_text.close.close_readings`): a number of six
  digits or fewer keeps the others its shapes are within 0.05 as good as,
  the same way up or upside down (at quality 0.75 or more; none starting
  "01": stress-wk-twelve-scales's "100"), for the axis to choose from.
* A trailing "%" drawn as three shapes (two small rings and a slash) is
  recognised and dropped. "10" followed by a small raised number is 10^n;
  an exponent's minus sign drawn as a separate thin dash makes it 10^-n.
  Such dashes must **not** be taken for tick marks (record them as minus
  paths and exclude them from tick detection). The raised number is the
  nearest one above the base's middle, up to half the word's height above
  its top (the base below must not take the exponent of the label above
  it). A word ending in "e" ("1e", "2.5e") followed on its line, within
  two word heights, by a number is one e-notation label, a dash between
  them its minus ("1e−6": matplotlib's outlined multipliers).
* **Slanted outlined words** (outlined_text/slanted.py): of the glyphs
  left unread (diamonds aside), runs consecutive in the drawing order -
  each drawn within two steps of the one before, of its colour, its middle
  within 1.3 glyph sizes of it - of 3 to 12 glyphs, the line through their
  middles slanted 15 to 75 degrees from level and within 4 degrees of a
  multiple of 15 (labels are turned by round angles), their shapes not
  all alike (one outline, or one size and number of outlines) and fewer
  than half of them upright rectangles (460-201's circles and squares
  drawn one after another up its Q-Q line read "000"), are read level in
  the frame turned back by the slant; a
  number read so is a text item at that angle (Gold_1-s2.0-S016764232400131X-
  main-031: matplotlib's x labels "1.0e-06" ... "5.0e-01" turned 60
  degrees, one path per glyph, crowded labels overlapping each other).
* **A drawn letter before "=" set as text** (letters.variable_values): the
  one shape within 0.6 of a size left of a text that begins with "=", on
  its line and of its size, is put before it when only one letter fits,
  within 8.5% (yang2010-002's legend: "Adolescents (", an outlined theta,
  "= 0.1)").
* **Hyphens in slanted words** (outlined_text/letters.py): the bar between
  two letters of a line set aslant is measured turned level, by its own
  points (1-s2.0-S2001037021003627-main page 4: "Mini-Disc" and five other
  names at 45 degrees; one name unread and all 27 were numbered). The
  letters of Noto Serif, near enough to those of the older Droid Serif, are
  in letter_shapes.txt.
* **Labels run into a nearby word**: big glyphs reach far (a sideways
  axis title in 8 pt letters joins a y label "0.50" 3.5 pt away; a y label
  and an x label touching at the corner, "10^-4" and "10^-4"). A word of up
  to 40 glyphs that reads as no number is regrouped with a tighter reach
  (0.25 of the bigger glyph) and its pieces of 2-12 glyphs read; the split
  is kept only if a piece reads as a number (words of letters stay whole:
  category labels), and a single glyph never becomes a label this way (a
  round marker fragment reads as "0").
* Words that cannot be read are kept as "blobs" (text items with
  `text=None` and their glyph centres): usable as category labels (numbered
  #1, #2, ... in reading order: from the left along x, from the top down
  y - 1-s2.0-S2001037021003627-main page 4's 27 storage media, down its
  timeline and along its scatter, carry the same numbers where the two
  list them in the same order) and as legend labels with an unknown name.
  Lines of names merged into one word (a legend's column of names in
  outlines) are split into a word per line when the glyphs' middles fall
  into rows over 0.8 glyph heights apart, two glyphs or more each, the
  rows starting within half a glyph height of each other; otherwise a
  word spanning over 1.5 glyph heights is offered letter by letter. Outlined words
  read as numbers are category names as they read (2518106-005's years
  between the ticks: 1990 ... 2012, not #1 ... #23).
* **Names outside, numbers inside** (issta21-004: pgfplots bars with
  inward ticks, each bar's count written over it and the ranges "1-5",
  "6-10" ... slanted under the axis line): numbers paired with the ticks
  from beyond their inner ends, inside the plot, are dropped when every
  one of three or more ticks has a word that is no number beyond the line
  on the other side (within 2 label sizes of it, crossing it by at most
  half a size, pointing at the tick within half a spacing); the category
  names are then taken from that side only, a slanted name's corner
  allowed half a size over the line.
* **Category names with no text at all** (2308.16729-015: ggplot names
  squashed into slanted pictures and slivers): a row of three or more ticks
  on an axis line, evenly spaced (within 10%), with no labels of any kind,
  each tick with a cluster of small filled shapes (none over 30 pt, at most
  40 per tick: a bitmap traced in slivers puts thousands by any tick,
  LogicProbPragSyllogistic_Reasoning-013) beyond the line or the tick ends
  on one side (within 4 tick lengths or 12 pt, within half a spacing
  along), is a category axis of unnamed categories #1, #2, ...
* Glyph outlines are never marker symbols; return the set of (path, subpath)
  that are text.
* **Letters that look like markers**: an 'o' (a circle with a round hole),
  'c', 's' or 'e' (closed round outlines), a full stop (a small square or
  disc), a capital 'N' or 'x' (symmetric polygons), and 'i'/'j' (a dot and a
  stem in one path). Paths made only of marker shapes (or of marker shapes
  and thin bars, or single round outlines in a marker colour) are offered
  to word grouping as *marker-like*; one becomes text only when it joins a
  word that has real characters, is at most 1.6 × their size (a capital
  among small letters), overlaps no other glyph (characters never overlap;
  a run of markers does) and lies within the line of the real characters
  (slack half a character; any direction when the real characters are a
  single letter). A word of marker-like shapes alone is markers. The dot of
  an 'i' or 'j' whose stem was set aside as a thin bar is text when it sits
  just beyond one end of the bar, centred on it and smaller than it.
  Marker-like shapes never count towards the word length that decides
  which words vote for the page's reading direction (a full stop must not
  let "0.5" vote where "05" would not).
* **Reading direction of short words**: a word of one or two glyphs is read
  in the page's direction (the vote of long numeric words) unless it reads
  well as a number in its own direction and that is not the page's turned
  by 180° (6 against 9): R writes y labels sideways and x labels upright.
  Words of two real glyphs that read as a number at least 0.2 better one
  way than any other vote too (3576042-018: "0.1" ... "0.8" outvote "(b)"
  of a caption read upside down as "191", which alone had turned the x
  labels' 6 and 9 over).
* **Longer words the page's way up**: a word of three glyphs or more
  whose best reading is the page's direction turned by 180° is read the
  page's way up when that reads as a number too, at least 0.75 and within
  0.1 of the best (`_PAGE_ROT_MARGIN`; 2518106-005's years, turned a
  quarter, read best as "9661" and "6661"; cumulative-evol-hollywood-film-
  crews-007's 1910 and 1990 and 2510.19281v2-013's 90000 were read
  upside down and left out of their scales' fits).
* **Upright bars between letters**: a thin upright bar (height 2.5 × its
  width or more) with a glyph of its colour and height (60-140%, sharing
  70% of it) within 0.6 of its height on each side is a letter ('I', 'l'):
  3576042-018's outlined legend name "HINDBR" fell apart at its 'I' and
  the lone 'H' was reported as a polygon marker. Tick marks have no such
  neighbours.


* Exponents split from their base ("10" and a raised number) and
  e-notation pieces ("1e" and "06") are joined in the page's reading
  direction or, failing that, in the word's own when it is a quarter turn
  from it (R writes y labels sideways and x labels upright: the user's
  base-svg-* sigdigits page 4).
* A number whose minus sign is a separate dash, not grouped with its
  digits, is negative: the dash lies just before the word (within half its
  height), level with the middle of the digits, 0.2 to 1 height long, with
  no other word just before it (else it is the minus of a split exponent:
  2355585.2355594-006's 10^-1.0). S1383762124002030's outlined "-0.5" had
  read 0.5.

## 14. Titles and figure captions

(Captions: a line after the first set more tightly below it - the next
line of its own paragraph closer than 0.8 of the step to it - starts the
page's text, not the caption's second line: 2310.07991-003's full-width
caption over two columns.  Sub-captions under a plot, "(a) RQ1: ...", are
centred as a whole line within the graph's width.  Subscripts may be a
letter or two and a number, "g1" of matplotlib's mathtext $C_{g1}$.)

### 14.1 Title (meta file, `--debug`; not in the points CSV)

* **Accents** (`normalise.accents`): an accent drawn on its own over the
  first letter of the next text is that letter's (a combining character:
  2101.10789-010's "λ̃=0.129"); a raised degree sign before C or F, the
  unit's.
* **Row labels** (`stages.titles.share_row_labels`): in a figure of two rows
  or more, as many panels in each, where the first of every row has a title
  of its own and no other panel has any, each title is its whole row's.
* A name with a number at its end ("Project P3") is a title when a plot with
  none above it has one alike but for the number ("Project P1"), though near
  the x labels above it.
* A title is not the label of a callout (Bach-PhD-132's "90 % coverage
  SG"): an elbowed leader line (an open stroke of two or three upright or
  level segments) with one end within a font size of either end of the
  candidate's line, half a size from its middle, and the other end in the
  plot. Nor is it the last line of a justified paragraph: two lines just
  above it (each within a font size of the next), in its size, starting
  where it starts and of one width with each other (Bach-PhD-132's and
  Statistical_Test_Coverage_for_Linux's body text over their figures).
* A title holds a letter or digit: stars of significance over bars are
  none (boxer 3's "***"). Bars rising past the plot's top tick (filled
  rectangles standing in the plot's lowest 5%) move its top up for the
  title's reach: boxer 16's "Mean Ozone by month" over R bars up to 60 on
  a scale labelled to 50. A panel letter before a title, one letter in a
  bigger font ("h"), does not crowd it (boxer 28).

* A plot divided into sections by lines from its foot to its top (95% of
  its height or more), each section with a title inside the top set like
  the title found (same size and baseline, one per section), is one
  graph; its title is the section titles, left to right, joined by " | "
  (ArianeWuerbach-Phd-083: "mod(100) | mod(500) | mod(1000)").
* (A title's box may dip into the plot by up to 0.15 of its size, its
  descent: 2020.01.30.927558.full-023's y axis lines end 1.2 pt into
  "IIAB"; by up to 1.2 sizes when it is centred within 5% of the width
  and no symbol under it - within its width and half a symbol - reaches
  up to it: -030's "E1" ... "E8" inside the top of their panels,
  Memory_systems_cacheDRAMdisk-051's "PERL" (now its title; ThomasBockPhD-
  073's note "Goodness of fit: ...", 6% off centre, is none). A word less
  than half a size beside a title candidate is the title's next word, not
  a crowding legend label: -048's "Individual" and "results". A word over
  another graph and not over this one does not crowd it (2411.16433v1-066:
  the end of chart A's title, 17 pt before chart B's "B."); the rest of a
  title's line may be set up to 15% smaller ("(s-PE: 1.32)" after
  "w-PE(DO)"). Words
  before the candidate on its line, a word space apart, open the title
  (ThomasBockPhD-073's "QEMU (message-based, file-based, 𝜉 = 5)"); a
  candidate is centred as the whole line it is a word of, within the
  graph's width and a tenth either side (-012's "C1: naive" and
  "participants, high effort", "Step" and "width", set as separate
  pieces); a turned word beside it (an axis title, -012's "p")
  does not crowd it; and a
  word on a line that opens a sub-caption is that caption's, no title
  (broken-axes's "a) LLVM" under the graph above).) Such a text is not the axis title of the graph
  above, and bar tops beside it do not crowd it as legend keys would. A
  graph's title is no point label.) A sub-caption below the plot must start its line and not
  continue a figure caption: "(B) Model comparison ..." in the middle of
  a line of -026's caption is part of it.)
* Text centred above the plot (within 15% of its width) - or starting at
  its left edge (within a tenth of its width) and not past its right one,
  when it starts with a figure label ("Figure 1e."; not a note such as
  Memory_systems_cacheDRAMdisk-051's "(GB/s = ...)") or a panel letter
  ("B.", "b)", "(b)" and a space: 2411.16433v1-050's "B. Lexical Overlap
  (§7.1.2)"):
  VaskeBeaman2006-Lessonslearned-003's left-aligned "Figure 1e. ..." -
  gap ≤ min(0.35 × height, 4 font sizes), at least 0.85 × the typical
  label size, not a number, alone on its line (legend headings share
  their line with keys and labels), not a sub-caption belonging to the
  graph above (unless within a font size of this graph and at least four
  times as far from the one above), not a later line
  of a caption above, not a running header or footer (the topmost /
  bottommost line of the page's text, running from the left margin to the
  right one with a wide gap - a quarter of the text block or four text
  sizes, 3832783.3834484-004's "ASE '26, ..., Germany" 56 pt before its
  authors' names: "Paper title ...   Conference '25, ..."; side-
  by-side graph titles do not reach both margins), not the axis title of
  another graph (text within that graph's width, at most 2.5 text sizes
  below its x tick labels: "Hours" under the panel above - unless another
  line, that graph's own axis title, lies between: Maj-Petr_PhD-077's
  "Python" under "# of duplicate files"; a graph above of the same width
  counts: ESEUR-intro page 16's "x" under the upper panel was the lower
  panel's title), not outside
  the box drawn round the chart (Excel's chart area: the smallest
  rectangle holding the plot box with at least 2 pt to spare, at most 1.6×
  its width and 2× its height; body text above it is no title). Prefer the
  biggest font, then the closest. Add
  continuation lines below and lines just above, words of the same line
  drawn as separate texts, and sub/superscripts (starting from 0.05 sizes
  before the title's end: ArianeWuerbach-Phd-219's "11" begins exactly
  where its turned "rho" ends, a rounding error before it).
* Failing that, a sub-caption below the plot ("(a) ...", "(b). ...",
  "Fig. 3 ..."); but not the graph's own figure caption (a title starting
  with "Fig."/"Figure" and the caption's number), which is in `caption`.
  Not a panel label standing at the top left corner of the graph below it
  (within 2 text sizes above it, ending at most 2 sizes right of its left
  edge): "(c)" above panel (c) is not the title of the panel above.

### 14.2 Figure number and caption

Shapes beyond a graph's caption are not its points: outside the plot,
below the first line of a caption that stands below the plot, within
the caption's width, and not clipped to the plot (2518106-005: the icons
of Fig. 2, under Fig. 1's caption, read as points of its bar chart at
-4.26; lines clipped to their plot are theirs however far they run,
ESEUR-intro).

A graph with no caption of its own in a row with graphs of one figure
(overlapping up the page by 80% of the smaller height) takes their figure
and caption: the caption starts under the left panels
(s41586-025-09215-4-005's panel c, over the caption's second column).

* Build text lines: items sharing a baseline joined left to right, **not**
  across a gap of more than one em (the gap between page columns). A line's
  size is the size of most of its text (a monospaced word may be set larger
  and must not change the line's size). Items over half a font size
  apart (more than a word space) whose sizes differ by over 15%, each
  longer than 4 characters (no script or footnote mark), are two columns:
  ESEUR-161's 8 pt margin caption line and the 10 pt body line 6.9 pt
  right of it, 1.3 pt off its baseline (a word in another font a space
  away stays: ESEUR-slowpages' "smoothScatter", cbook1_2-1507's
  "#include"). A caption head joined to the text after its label takes
  the size of most of its text (Employee_Retention_and_Turnover-239's
  7.5 pt "FIGURE 8.5" before 9.5 pt text). A
  gap of up to 3 font sizes is crossed when smaller items of other rows,
  one of them below the baseline, fill it leaving no hole over 0.6 of a
  font size: a stacked fraction, written "π/2" (ESEUR-161's "values close
  to π/2. Data ..."); a superscript reference alone does not
  ("release.¹⁸⁶²  Github-Local" stays apart).
* Caption head: a line starting `Fig.`/`Figure`/`FIG.`/`FIGURE` + number
  (`5`, `3.2`, `S3`, `4a`). Reject in-text references: the text after the
  number starts with `)`, `]`, `,` or `;` (e.g. "(see Fig. 2).").
* A caption across the graph's width comes first; failing one, a caption
  in the margin beside it: starting within 3 font sizes right of the
  graph, its first line level with the graph's top or lower, no graph
  between (Bach-PhD-132's "Figure 5.9: Growth of data size ..." by its
  graph's top right corner).
* When nothing follows the number ("Figure 1." in bold, a wide space, then
  the caption text), join the text further along the same baseline (within
  4 em).
* Choose the nearest caption head below the graph that overlaps its width,
  but not one standing just above another graph (within a font size, over
  half its width or more, at least four times nearer it than this graph): that is the other
  graph's title (VaskeBeaman2006-Lessonslearned-003: "Figure 1c. Number of
  Anglers ..." over Figure 1c is no caption of Figure 1a above it; the
  page's "Figure 1. Response strategy ..." captions all six).
  Other graphs of the same figure may lie in between (the caption goes below
  the whole figure): allow a gap of max(2 × graph height, 150 pt) plus 1.5 ×
  the heights of graphs across the way.
* Follow the paragraph down the column: same size (within 15%), in the same
  column, one line spacing further down — the first step sets the spacing
  (captions may be double spaced), later steps must match it within 20%; a
  line ending well short of the column's right edge ends the paragraph;
  stop at another caption head; at most 40 lines. A next line must start
  where the caption (or the line before) starts, end at the caption's right
  edge (justified text, also with a hanging indent under the text after
  "Figure 3.3:"), or be centred under it: the first line of the right-hand
  column below a short centred caption is none of these. Join a word
  hyphenated at a line end. A short last line of at most two words with
  no end punctuation, after a line ending a sentence, is a tag set under
  the caption, not its text (ESEUR's "Github–Local").
* Output the number and the text without the label.

* A title that is an earlier figure's caption, set over the graph, is
  none (Fuchs_PhD-062: "Figure 3.12: ..." over Figure 3.13's plot).
* **A month name and its year set as two words** (wkhtmltopdf sets
  glyphs one by one, "Jan" a space from "2020"): joined across the gap a
  spaced operator may have (0.45 em) into one date label (pdf-stress seed
  14, f4d52c6f2d91: the labels were read as categories "2020").
* **Type 3 fonts named by codes** (zheng-phd-143): a Type 3 font whose
  glyphs are named "s" and their code takes its em from its box, as one
  of Unicode or glyph-list names does; text is tiny (not seen) only when
  under 1 pt high and advancing under 1 pt a glyph.  Text of no height at
  all (a font size of 0, or a flattened text matrix) is not seen however
  wide it is: it makes no text, so every text's size is above 0.
* **Category labels read as one string** (zheng-phd-143): a level text
  whose words each lie on a different tick (middles within a quarter of
  the spacing) is split into its words; texts too long to be labels are
  kept for this only (`page.text_facts.joined_labels`).
