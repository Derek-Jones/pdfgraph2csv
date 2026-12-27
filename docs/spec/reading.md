# pdfgraph2csv specification — Reading the PDF: opening the file, executing the drawing operators

Separation colours (BehavioralNetworkScience-303): the tint transform
into the alternate space is evaluated (exponential functions, and the
PostScript calculator's stack and arithmetic operators: `read/tint.py`);
failing that, a colorant named Black or All is grey (1 - tint).

Part of the specification; the contents are in [../SPECIFICATION.md](../SPECIFICATION.md).

## 6. Opening the file

1. Reject data that does not contain `%PDF` in its first 1024 bytes:
   "not a PDF file".
2. Open with pikepdf from memory. On a password error: if a password was
   given, retry with the empty password (the given one may be an owner
   password of a file anyone may open), else report "needs a password".
   Other qpdf errors: "damaged beyond repair (reason)", where the reason is
   qpdf's message without the in-memory stream name.
3. Decode every stream once whose filters qpdf can decode (Flate, LZW,
   ASCII85, ASCIIHex, RunLength; not image codecs). If decoding fails:
   for a plain Flate stream without DecodeParms, keep the part that does
   decompress (`zlib.decompressobj().decompress(raw)`); otherwise replace
   the stream by an empty one and warn, giving qpdf's own warning text as
   the reason.
4. Save the repaired, decrypted file to memory and parse it with
   pdfminer.six (PDFDocument, PDFPage, PDFResourceManager with caching).
   "no pages found (damaged file?)" if there are none.
5. Read the document-level tool (section 15.1) while the pikepdf object is
   open.
6. Silence pdfminer's logging; the program reports what matters itself.

Encryption to support: RC4 40/128, AES-128, AES-256 (R5, R6), user and
owner passwords.


## 7. Executing the drawing operators

Use pdfminer.six's `PDFPageInterpreter` for the matrix, q/Q stack, text
state, fonts and resources, subclassed to record what plot extraction
needs. Page coordinates are the PDF's user space (do not apply /Rotate or
the media box offset).

### 7.1 Tokenizing — critical for performance and memory

pdfminer's own parser is far too slow for big streams (a 69 MB stream of
2.9 million operators took many minutes), and qpdf's
`parse_content_stream` holds the whole stream as objects (a 92 MB stream of
2.3 million operators needed **2.5 GB** for that list alone; the process was
killed). Write a **streaming tokenizer** that yields one
`(operator, operands)` pair at a time:

* A fast path matches, with one regular expression, optional whitespace,
  numbers each followed by whitespace, and an operator (not `true`, `false`
  or `null`), ending at a delimiter or end of data. For the path operators
  `m l c v y`, convert the numbers with `map(float, ...)` and mark the list
  (e.g. a `list` subclass) so the interpreter can append the segment to the
  current path directly without per-operand checks.
* A general path handles names (with `#xx` escapes), literal strings
  (nesting, `\n \r \t \b \f \( \) \\`, octal `\ddd`, line continuations,
  CR/CRLF → LF), hex strings (odd length padded with 0), arrays,
  dictionaries, `true/false/null`, comments; stray closing brackets are
  ignored; an operator inside an unclosed array/dict ends it.
* Numbers: integers as `int`, reals as `float` (as pdfminer gives them).
* Inline images (`BI ... ID ... EI`) are read by the tokenizer too, given
  as ("BI", (dictionary with full key and filter names, raw data)): the
  data's end is known from its length when it has no filter (width x
  height x components x bits per component, rows padded to bytes), or
  where Flate data ends (zlib, fed in growing pieces), and must be
  followed by EI; otherwise it is the first EI between white space. The
  raw data runs up to EI, as qpdf gives it. A stream with an image whose
  end is not found (checked first, every BI) goes to qpdf's tokenizer; if
  qpdf rejects the content, fall back to pdfminer's parser.
  (Keynote_LuigiLavazza_EmpiricalSoftEng-003: 18 700 inline background
  tiles; qpdf's objects for them took most of the 6 s, now 2 s. Checked
  against qpdf on every stream of the test corpus with inline images:
  operators, image sizes and raw data identical.)
* Validate the tokenizer against qpdf on every content stream of the test
  corpus: operators and operands must be identical.
* Target: about 7–10 s for a 92 MB stream; memory independent of size.

### 7.2 Operators

* An operator whose handler raises is skipped; one malformed operator must
  not lose the page. Cache the handler lookup per (class, operator).
* **Paths**: on painting operators record the path (if filled or stroked)
  as subpaths in page coordinates: `{start, segs: [("l", p) | ("c", p1, p2,
  p3)], closed}` (subpaths without segments - a bare move-to, which
  Inkscape writes after every shape - are dropped: they draw nothing, and
  their zero-size box on a marker's edge passed for a hole that made the
  marker a letter), `v`/`y` expanded, a segment after `h` starting a new
  subpath at the current point; plus `fill`, `stroke`, `fill_rgb`,
  `stroke_rgb`, `opaque` (fill opacity /ca ≥ 0.99), `clip` (current clipping
  box), `idx` (drawing step), `res` (section 16), `tool` (section 15.1),
  `style` (section 15.2; share equal tuples to save memory).
* **Smooth shadings** (`sh`): painted inside a clip box (and not over
  half the page: a backdrop), an axial or radial shading is recorded as a
  filled rectangle, the clip box cut to the shading's BBox, coloured as
  the shading's function gives at the middle of the stretch of its axis
  the box shows (functions: sampled, exponential, stitching; DeviceRGB,
  Gray, CMYK) - read.shading. A Separation colour space over one of
  those is read through its tint transform, and a fill with a shading
  pattern (PatternType 2) takes the shading's middle colour
  A tiling pattern whose tile (or the one form it draws) is first filled
  all over with one colour, then hatched, takes that ground colour
  (diss_finalfinal-067's hatched bars).
  (experimental_psychology-book-450's shiny balls, radial gradients, the
  grey ones in /Black). Office draws gradient bars so
  (argumentative_theory-predictions_evidence-007: a clip rectangle and an
  axial shading per bar, shadow pictures round it); before, the bars were
  not seen at all.
* **Clipping** (pdfminer ignores it): `W`/`W*` makes the next painted (or
  `n`) path a clip; intersect its bounding box with the current clip; save
  and restore with q/Q.
* **Colour**: colour operators take all operands given (not a fixed count).
  Convert gray, RGB, CMYK, ICCBased (by /N), CalRGB, Lab, CalGray and
  Indexed (base space + lookup table) to RGB; patterns, Separation, DeviceN
  are unknown (None).
* **ExtGState**: record /ca (fill opacity) and the resource name used.
* **Text**: position every glyph (Tc, Tw, Tz, rise, TJ adjustments, the
  text and line matrices). Split a string into separate text items wherever
  the visible gap between consecutive glyphs exceeds the font size, so that
  several labels packed into one TJ with wide spacing come apart (e.g.
  Distiller's `[(-)6404(1)83(13)-55(57)]TJ`). Inside a piece, a space
  character or a gap wider than 0.15 em becomes one space. Two strings of
  digits in one TJ moved apart by 0.1 em or more (but under a space) are
  two numbers, kept apart when words are joined - unless the second is a
  group of three digits (a thin-space thousands separator): cairo's copy
  of reportlab's touching log labels, `[(1000000) -125 (1000000000)]TJ`
  (the user's reportlab-svg-rsvg-sigdigits). Each text item:
  `text`, `p0`/`p1` (baseline ends), `up` (vector to the top of the glyphs),
  `size`, `font` (name without subset prefix; Type 3 fonts from /BaseFont
  or /Name), `glyphs` [(char, start, end)], `idx`. An undefined font shows no
  text.
* **ZapfDingbats markers**: glyph codes 59 `;` (a27 cross), 108 `l` (a71
  circle), 110 `n` (a73 square), 115/116 (a76/a77 triangles), 117 (a78
  diamond) are recorded as marker symbols, not text: centre at (0.396,
  0.347) em from the glyph origin (R's pdf() convention; `--glyph-centre
  bbox` uses the glyph box centre), size from the AFM box, filled for render
  modes 0/2/4/6, open for 1/5; invisible modes 3/7 ignored. A glyph is
  known by its character first (U+271B, U+25CF, U+25A0, U+25B2, U+25BC,
  U+25C6), then by its code: an embedded subset may re-encode the font
  (pdfTeX gives sarroRE15-008's ZapfDingbatsITC circle code 33, still
  decoding to U+25CF), and no outlier of its eight box plots was found.
  Adobe Pi Std, which Acrobat puts in the place of ZapfDingbats (same
  metrics), counts as ZapfDingbats (ArianeWuerbach-Phd-083's R circles).
* **Fonts**: Unicode from ToUnicode, else /Differences glyph names via the
  Adobe Glyph List (fontTools), else fixes for TeX symbol fonts and dashes,
  else the base encoding; ligatures spelt out (fi, fl, ffi, ...). Standard-14
  fonts used without /Widths (and aliases such as Arial, TimesNewRoman) are
  measured with the Adobe metrics.
* **Glyph names that are no character names**: Type 3 copies of TrueType
  fonts (matplotlib 3.3) name each glyph after its glyph number,
  "uni00000013", which the Adobe Glyph List reads as U+0000 U+0013. A name
  (or a base-encoding entry) that gives control characters is ignored, and
  the code keeps its standard meaning (printable ASCII 32-126: code 48 is
  "0") - unless such names stand at codes below 32: then the codes were
  given out afresh from 0 (2407.03385v3's matplotlib Type 3 fonts, code 0
  "uni00000011") and every glyph number from 3 to 97 is read in the
  Macintosh standard glyph order, which TrueType fonts keep for printable
  ASCII (glyph 3 the space, 19 "0", 36 "A": the character 29 on). A glyph
  number beyond those whose glyph is a single filled bar (one rectangle,
  its box at least 3 times as wide as tall, 0.15 to 0.6 em above the
  baseline) is the minus sign (no.ntnu_inspera_146721987_149459097-037's
  glyph 0xED: y labels "-30" ... "-10" were "?30" ... and the axis had no
  negative labels).
* **The em of a Type 3 font** whose glyphs are all named by glyph number
  or by Adobe Glyph List names (zero, one, A, parenleft ...) and whose
  /FontMatrix does not scale by 0.001 is its /FontBBox height through the
  matrix, taken for 1.3 em: text sizes, word gaps and label heights use it
  (2407.03385v3: 2 048 units to the em, a matrix of 0.004883, labels at
  /Tf 0.82 that are 8 pt; no.ntnu_inspera_146721987_149459097-040, glyph
  names zero, one ..., the same matrix: labels at /Tf 1 were 0.6 pt and
  no label was read). Other Type 3 fonts (marker glyphs: short-years's
  a0, a1 ...) keep the font size.
* **Fonts without a map to Unicode**: for a two-byte (CID) font whose code
  neither ToUnicode nor pdfminer explains, read the embedded font program
  (FontFile2, FontFile3/OpenType, bare CFF; the descendant's for Type 0):
  code → glyph through /CIDToGIDMap (identity when absent) → character from
  the program's Unicode cmap tables (reversed, smallest code point) or its
  glyph names through the Adobe Glyph List ("zero", "uni0036"; a suffix
  such as ".numr" dropped). A Type 0 font that was taken for a one-byte
  font (no /Subtype) shows its strings as byte pairs 00 xx: when all the
  high bytes are zero and the font program is a CID one, read them as
  two-byte codes, with widths from the descendant's /W and /DW. Control
  characters left over are dropped, never output: an unreadable label is
  no label - but a ToUnicode entry of white space by a control code (a
  tab, newline or return) is a space (wkhtmltopdf: QtWebKit sets the tabs
  round matplotlib's superscript in a fallback font whose only glyph maps
  to U+0009; dropped, they were empty labels between "10", "−" and "8").
* **Private-use codes**: a ToUnicode entry in the private-use area
  (U+E000 ... U+F8FF) is replaced by the font program's own character
  when that is printable and not private-use, else by the glyph's shape:
  one closed outline of 12 corners, every edge level or upright, the same
  turned a quarter (within 5% of its size) is "+", one rectangle 2.5
  times as wide as tall or more is "-". Read from a CID-keyed CFF
  descendant (XeTeX's Inter subset, glyphs named cid00141 ...) or from a
  Type 3 glyph procedure (Chrome's and cairo's copies: m/l/h or re,
  filled, cairo's q ... Q and stray move allowed) - matplotlib's offset
  "+1e6" in the user's pgf/XeLaTeX and Chrome sigdigits PDFs.
* **A map of spaces** (1-s2.0-S1877050923012188-main-002): a ToUnicode map
  that calls every glyph a space, those with an outline too, is passed over:
  a one-byte font's characters are its encoding's, a CID font's its
  program's or known by their shapes.
* **Cmsy10**: matplotlib's TrueType copy of TeX's symbol font keeps TeX's
  codes 0 to 15 at 0xA1 on, mapped to Latin-1: read as TeX's (220222_2-166's
  "(°C)" was "(± C)").
* **Glyphs nothing names** (no ToUnicode entry or one of U+FFFD, no cmap,
  no glyph names) are drawn as their filled outlines and read by shape as
  outlined text: a CID font's from its TrueType or CFF program, a Type 3
  font's from its glyph procedure (m, l, c, v, y, re, h and a fill; curves
  in 8 steps) through its font matrix - pdftocairo's Type 3 copies of
  matplotlib's fonts map every glyph to U+FFFD (pdf-stress seed 14,
  f53a29eb9b63: nothing was read; now the digits, the name numbered #1).
* **Form XObjects**: run with their own matrix and resources, **inheriting
  the caller's graphics state** (pdfminer starts them afresh, which loses
  colours). Guard against a form drawing itself (track stream ids) and limit
  nesting depth (25). A form whose recorded program (pdfTeX's
  /PTEX.InfoDict or its XMP metadata) draws only node-and-edge diagrams
  (Graphviz) is not run at all: it cannot hold a chart, and its paths
  only cost memory and time (langdon_2022_complex_systems-011: eight
  Graphviz trees of 25 001 nodes, 400 000 paths, took 18 s and 1 GB to
  find no graph; 0.4 s and 110 MB now). `--debug` names the forms left
  unread.
* **Images**: record their page box and drawing step (they may hide text
  drawn earlier).
