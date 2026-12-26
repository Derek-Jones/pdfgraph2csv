# pdfgraph2csv specification — The program that drew a graph; number precision

Part of the specification; the contents are in [../SPECIFICATION.md](../SPECIFICATION.md).

## 15. The program that drew a graph

### 15.1 Recorded tool (`tool`)

* pdfTeX keeps an embedded PDF graphic's own document information in its
  Form XObject (`/PTEX.InfoDict`: Creator, Producer). A Form XObject may also
  carry XMP metadata (`xmp:CreatorTool`).
* Give each path and Dingbats marker the tool of the **innermost** embedded
  graphic that drew it (a knitr figure is a pdfTeX PDF wrapping an R plot:
  report R). A graph's tool is the most common tool among the paths inside
  its box (5% margin).
* Name choice: Creator, unless Producer extends it ("R" + "R 4.0.2" →
  "R 4.0.2"); Producer when Creator is empty; then CreatorTool. Tidy: drop
  surrounding parentheses, a trailing web address, backslash escapes left in
  by the writer (`\(R2017b\)`), MATLAB's "Operating System: ..." suffix;
  collapse spaces. Decode UTF-16 strings.
* Never report converters: Ghostscript, Acrobat Distiller, PScript5.dll,
  AdobePS, PDFium, Quartz PDFContext, "Print to PDF", cairo, PDF libraries,
  PDFlib, iText, ps2pdf/epstopdf/dvipdf, printer drivers. "Acrobat PDFMaker
  ... for Excel" → "Microsoft Excel".
* Fallback: the document's own Creator/Producer/XMP, **only if it names a
  plotting program** (R, matplotlib, gnuplot, MATLAB, Octave, Excel,
  Origin, Mathematica, Stata, SAS, SPSS, Prism, SigmaPlot, Igor, Grace,
  Veusz, Plotly, Bokeh, Maple, JMP, Minitab, Tableau, Julia, S-PLUS,
  Statistica, gretl, EViews, KaleidaGraph, Scilab, LabVIEW, ...). The
  Creator of a LaTeX or Word document says nothing about a chart inside it.

### 15.2 Guess from the drawing style (`tool_guess`)

Record for each path its drawing style: (line width in page units, line cap,
line join, decimals of the stream's numbers, Form XObject resource name,
ExtGState resource name). Score each program from the paths, texts and
Dingbats markers in and around the graph (10% margin horizontally, 15%
vertically):

| Program | Signs (score) |
|---|---|
| R | ZapfDingbats circles (+3); ≥ 80% of strokes with round cap and join and ≤ 3 decimals (+2); R 4 palette, R 3 green3/gray, rainbow(8) (#FFBF00, #80FF00, ...) |
| R (ggplot2) | R's evidence plus #EBEBEB grid and the hue palette (#F8766D, #00BFC4, #7CAE00, #C77CFF, ...) |
| R (lattice) | R's evidence plus #FFE5CC strips, #0080FF points |
| matplotlib | ≥ 80% of ExtGState names A1, A2, ... (+3); Form names M0, M1, ... (+2); DejaVu fonts (+2); tab10 palette |
| MATLAB | #262626 axes and labels (+1.5); line colours #0072BD, #D95319, #EDB120, ... |
| Excel | Calibri (+2), Arial with other Excel evidence (+1); Office palettes 2003 (#000080, #FF00FF), 2007–10 (#4F81BD, #C0504D, gridlines #868686), 2013+ (#5B9BD5, #4472C4, #ED7D31, #D9D9D9, #595959); ≥ 3 filled diamonds with Excel evidence (+1) |
| gnuplot, Mathematica, Stata | default palettes (Appendix C) |

* A palette scores 1 + the number of its distinct colours present (max 3),
  only if its colours make up ≥ 20% of the graph's non-common colours (one
  colour of a rainbow that happens to match proves nothing). Common colours
  (black, white, primaries, greys) never count.
* Match colours exactly first; only when no palette has the colour exactly,
  match within 2 units per channel (converters shift colours: #EDB120 →
  #EDB021).
* Helvetica adds 0.5 to R or MATLAB when they already score.
* Report the best program if it scores ≥ 2.5 and leads the next by ≥ 1
  (R and its packages don't compete with each other); else empty.
* Results to expect on the corpus: agreement with the recorded tool for
  every graph whose tool is recorded; fresh matplotlib plots in default,
  classic, 'ggplot' imitation and seaborn styles all → matplotlib. Validate
  the rules on plots not used to write them.


## 16. Number precision

* Read how many decimals a stream's numbers are written with: the 95th
  percentile over the numbers of the first 2 MB (one odd number must not
  count), capped at 12.
* Each path and Dingbats marker gets a resolution in page units:
  10^−decimals × √|det(CTM)| (for glyphs the text rendering matrix).
* Through the axis mapping: linear rv = |a| × res (max of both pieces when
  piecewise); log rv = |v| × ln 10 × |a| × res.
* Significant digits = floor(log10|v|) − floor(log10 rv) + 2 (the digits the
  coordinates resolve plus one guard digit, so rounding the output adds at
  most a tenth of the coordinates' own rounding), at least 6, at most 15.
  Unknown resolution, 0, non-finite → 6 (and when rv itself overflows: a
  value near the float limit, dm-book-433's 9×10^307). Category values
  are labels.
* **Exponent form** (asked for by the user): the values of an axis whose
  labels are written in exponent form - half of them or more like
  "10^154", "2×10^3", "−10^1" or "1e-05" - are written in exponent form
  too, with the same significant digits and trailing zeros of the
  mantissa dropped (`8.99243e+307`, `2e+00`, `0e+00`), in every value
  column of that axis (x_coord, y_coord, their low/high and base
  columns).  Other axes keep plain numbers (a whole number longer than
  its digits rounded, not written with an exponent).
* **The drawing program's accuracy** (asked for by the user: when the
  program that drew a graph is known and so is the accuracy of the x/y
  coordinates it writes, values carry the digits that accuracy justifies,
  unless `--digits` is given). Known programs (`tools._TOOL_ACCURACY`,
  from their PDF writers' source):
  * R's pdf() device (recorded tool `R`, `R x.y.z`): every coordinate
    `%.2f` (grDevices devPS.c: lines, polylines, polygons, paths,
    rectangles, circles' Bézier points, the Tm of text and Dingbats
    markers) - 0.01 user space units.
  * matplotlib: paths through `_path.convert_to_string` with precision 6
    (backend_pdf); markers placed with `cm` at `%.10f`, their outlines,
    which give their centres, at 6 decimals - 10^-6 units.
  Only the recorded tool counts (the graphic's own producer when pdfTeX
  kept it; the style guess is no knowledge; Adobe Illustrator and other
  programs that rewrote a graphic have their own, unknown, rounding), and
  only when the numbers as written are not finer than the program writes
  them (under half its rounding: the synthetic test plots carry R's name
  but 3 decimals). The accuracy times the CTM's scale (for Dingbats
  markers the graphics CTM, not the font size) is the resolution, carried
  through the axis mapping as above; the digits are then just those it
  resolves, `floor(log10|v|) - floor(log10 rv) + 1`, at least 1 - no
  guard digit and no floor of 6 (an R plot 0-100 over 400 pt: 42.342;
  values near 0 get few digits, -0.05). A whole number longer than its
  digits is rounded, not written with an exponent (39876 to 4 digits:
  39880). Values from other programs, or from none recorded, keep the
  rule above.
* Tick positions are kept as drawn (they were rounded to 4 decimals,
  which put matplotlib's 6-decimal ticks 5×10^-5 pt off and its values
  off by more than its accuracy: mpl-errorbars' 4.9999987 for 5, now
  4.99999999).
* `--digits N` writes every number with N significant digits instead.
* Other numbers (pdf_x, pdf_y, meta tick values) use `%g` unless `--digits`.
* Expected accuracy on synthetic plots with axes 0–100 over 400 pt
  (section 19.4): coordinates written with 3 decimals → maximum error
  1.25e-4 data units (exactly the PDF's rounding); with 10 significant
  digits → 1.25e-8. The extraction itself must add nothing measurable.

A graph whose data are a picture (the warning "a picture covers N% of its
plot") and in which nothing was read but its legend - legend keys, and
lines named by the legend's samples - writes no rows: the picture's points
are anonymous, so the legend alone says nothing (the user asked for this:
va_Pietri_Antoine-217, yang2010-003). Its warning stays, and its meta
record has no graph number.
