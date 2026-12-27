# pdf-stress.sh: specification

`pdf-stress.sh` checks pdfgraph2csv end to end. It:

1. draws graphs using known data, in many combinations of chart kind, styling, layout, drawing tool and PDF post-processing;
2. runs pdfgraph2csv on these generated pdfs;
3. compares pdfgraph2csv's output with the known data;
4. writes any significant differences as a compact, deduplicated bundle that is then sent for analysis.

`pdf-habits.sh` is an existing script that measures how accurately each tool writes a point. `pdf-stress.sh` measures whether pdfgraph2csv correctly extracts data points from each kind of graph.

This is the specification. It says what the script must do, not how each renderer is written.

---

## 1. Scope and relation to existing tools

| | pdf-habits.sh | tests/make_*_pdfs.py | pdf-stress.sh |
|---|---|---|---|
| Purpose | producer habits: accuracy, dropped and doubled points, fingerprints | fixed regression PDFs for `tests/run_tests.sh` | broad combinatorial coverage of chart features × tools |
| Charts | markers, lines, bars, missing values | one feature per file | every supported chart kind and the styling that broke it in the corpus |
| Output | producer profiles (`pdf-habits.json`) | expected CSVs, checked in | a findings report and a bundle for analysis |
| Truth | `truth.json` (points) | expected CSV | `truth.json` per case, in pdfgraph2csv's own output terms (§6) |

pdf-stress.sh can reuse existing pdf-habits code in the new script.

- **Tool discovery and missing-tool handling.** A missing program skips its routes and never stops the run, as in `pdf-habits.sh --list`.
- **Post-processors and embedding.** These are pdftocairo, qpdf `--qdf`, pikepdf object streams, ghostscript, mutool, pdfLaTeX `\includegraphics` and pikepdf form overlay. Use the same commands and options as pdf-habits.sh `--post` and `--embed`.
- **env.json.** Write the same file in the same format: machine, OS, tool versions, pdfgraph2csv version. With identical inputs, a run on the user's machine and a run here must produce comparable reports.
- **The untrusted-file rules.** Python that reads produced PDFs runs with `python3 -I`, and pdfgraph2csv runs through `run_p2c.py`.

---

## 2. Requirements and conventions

- Python 3.9 or later, on Linux and macOS: pdf-stress is written in Python (bash before 2026-12-16), apart from the R renderers. `pdf-stress.sh` is a three-line sh script that runs `pdf-stress.py`. The launcher, `pdf-stress.py`, sets the environment that every tool and pdfgraph2csv run sees, the same as make-test-pdfs.sh's preamble:
  - `LC_ALL=C`;
  - `SOURCE_DATE_EPOCH=1767225600`;
  - `PYTHONHASHSEED=0` (set before `stress.py` starts, since set order decides the cases);
  - `MPLBACKEND=pdf`.
- No packages beyond those pdf-habits.sh already uses (pikepdf) and the plotting libraries being probed.
- The programs are files: `src/` and `from-pdf-habits/` (pdf-habits.sh's `run_p2c.py` and `extract.py`, copied unchanged by `sync.py`). The launcher copies them to `OUT/_build/src` at the start of a run and runs them there, so a run keeps the code it started with.
- Each option is defined once, in `stress.py`'s argparse parser, and options are taken only by their whole names. `--help` is made from it, and README's Options are made from `--help` (`sync.py`). The test suite checks that the copies and README are current (`sync.py --check`).
- **Determinism.** Everything is driven by one seed (`--seed`, default 1). The same seed, tools and versions give the same cases, the same PDFs (`SOURCE_DATE_EPOCH`) and the same case ids.
- **Self-description.** `--help` documents every option, and `--list` shows dimensions, routes and tool availability (§8).

### Tools on the reference machine (env.json, 2026-12-09, Linux Mint 22)

| Route family | Available there | Notes |
|---|---|---|
| matplotlib 3.10.1 | yes | pdf, pgf (pdfLaTeX/XeLaTeX/LuaLaTeX), cairo, svg→svg converters |
| seaborn 0.13.2 | yes | box, violin, boxen, strip, heatmap, catplot facets |
| base R 4.3.3 | yes | pdf(), pdf(useDingbats=TRUE), cairo_pdf, postscript, svg; lattice |
| ggplot2 4.0.5 | yes | cairo_pdf, pdf, svg, svglite; facet_wrap/grid; themes |
| gnuplot 6.0 | yes | pdfcairo, postscript, svg, tikz, cairolatex (no font size under 8 pt: the size is a LaTeX class option) |
| pgfplots (TeX Live 2023) | yes | pdfLaTeX, LuaLaTeX, XeLaTeX, dvipdfmx, dvips |
| MetaPost 2.02 | yes | plain MetaPost |
| reportlab 4.1.0 | yes | direct PDF, SVG |
| plotly 7.2.0 | yes | write_image pdf, svg |
| bokeh 3.10.2 | yes | SVG export (selenium) |
| LibreOffice 24.2.7.2 | yes | Calc via UNO; Excel (openpyxl) and PowerPoint (python-pptx) files rendered by LibreOffice |
| Octave 8.4.0 | yes | each graphics toolkit |
| SVG converters | yes | rsvg-convert 2.58, wkhtmltopdf 0.12.6, Inkscape 1.2.2 |
| spice (ngspice) | version masked ("******") | treat as present but unversioned; record the masked string |
| post-processors | yes | ghostscript 10.02.1, mutool 1.23.10, pdftocairo 24.02.0, pikepdf 8.7.1, qpdf 11.9.0 |
| MATLAB, iWork, Swift Charts | no | skipped |

A route is one tool × one output path, e.g. `ggplot2/cairo_pdf`, `matplotlib/pgf-lualatex` or `excel/libreoffice`. Route names must match pdf-habits.sh's step and variant names, so that findings can be joined with producer profiles.

---

## 3. Dimensions

A **case** is one graph page (or one multi-graph page, §3.9), described by a point in the dimension space below. Every value carries a short code used in case ids and reports (shown in brackets).

Each value is marked with the corpus PDFs whose failures motivated it. The reference names the test case that guards the fix (tests/README.md, docs/CORPUS.md). pdf-stress.sh generalises each one across tools and nearby settings.

### 3.1 Chart kind (`kind`)

| Code | Kind | Truth written as (pdfgraph2csv output terms) | Corpus |
|---|---|---|---|
| `sc` | scatter, markers only | one row per point | many |
| `ln` | lines only | one row per vertex | ssrn-282172-031, HasanHassan-054 |
| `lm` | lines with markers | marker rows (vertices of lines with markers are not reported separately) | Teaching-009, C61-008 |
| `step` | step line | one row per level | — |
| `bar` | vertical bars | bar rows | many |
| `hbar` | horizontal bars | bar rows | — |
| `sbar` | stacked bars | segment rows | Google-consumer-004 |
| `gbar` | grouped (dodged) bars | bar rows with series | logpaper5-008 |
| `fbar` | floating bars (`min,max`) | `x_coord`/`y_coord` "min,max" | discrate-023 |
| `hist` | histogram, equal and unequal bins | bin rows | mpl-varwidth |
| `area` | stacked area | band tops | ssrn-1029383-026 |
| `band` | confidence band around a line | band-upper and band-lower | — |
| `eb` | markers with error bars (`--errbars`) | x_low … y_high | Teaching-009, logpaper5-007 |
| `box` | box plot | box-min, box-q1, box-median, box-q3, box-max (+ outliers) | LLMisBox-05, SamplingDesign-318 |
| `nbox` | notched box (with and without hinges) | as box | diss_finalfinal-138 |
| `vio` | violin with inner box | as box | fuzzing-004, 2355585-006 |
| `viob` | violin with bar and marks (matplotlib) | box-min, box-median, box-max | — |
| `vioo` | violin outline only (+ median dot) | box-min, box-max (+ dot) | Krueger-066 |
| `boxen` | letter-value plot | box-q1/median/q3, lv-N-lower/upper | vub-tr-soft-006 |
| `bean` | two-sided bean plot | "Name,width" outline corners, bean-line, line across | Mohamed_Rakha-101 |
| `ridge` | ridgeline (upright and turned) | "cat,height" | Maj-Petr-135 |
| `arrow` | arrow chart | `filled-arrow`, x "tail,head" | technology-031 |
| `heat` | heat map of vector tiles + colour bar | tile rows with value | — |
| `heatp` | heat map as a picture + colour bar / range key | tile rows with value or "a,b" | variability-ibm-002 |
| `rast` | scatter rasterised (picture in the plot) | **no rows**, picture warning expected | va_Pietri-217, yang2010-003, rsif-006 |
| `radial` | pie / radar / polar | as pdfgraph2csv's radial output | — |
| `timeline` | event timeline | tick rows, x decimal year | CPP-11-06-004 |
| `dumbbell`, `slope`, `parallel`, `marimekko` | as tests/make_chart_kinds_pdfs.py | as there | mpl-* |

A kind is only paired with tools that can draw it (§4). Unsupported pairs are not cases. They are listed by `--list kinds`.

### 3.2 Data (`data`)

These are generated from the seed with known values. The values are chosen so that they read back without ambiguity: within an axis, no two points closer than the tolerance (§7.2) unless the case is about overlap.

- **Size:** n of 1, 2, 3, 7, 25, 200 or 5000 points per series (5000 only for `sc`, `ln` and `rast`); 1 to 8 series.
- **Values:** integers, decimals with 1–4 significant digits, signed values crossing 0, very small (1e-6) or very large (1e9) values, and constant series (flat lines: HasanHassan-054).
- **Special values:** missing values (NaN gaps), duplicate points at one spot, points exactly on axis limits, points outside the limits (clipped).
- **Categories:** 1–40 categories. Names are:
  - short;
  - long: over 40 characters (fuzzing-004);
  - multi-line: 2–5 lines (technology-031);
  - numeric strings ("2013", "(5)");
  - non-ASCII (δ, ligatures fi/ff: HasanHassan-054's "Eect");
  - named ranges ("0.5089 to 1.00712").
- **Groups:** a second row of group names; group dividers (Krueger-066).

### 3.3 Axes (`ax`)

- **Scale:** linear, log10 (decades and 1-2-5), date (days, months, years; Bach-132; ticks on the first of a month, or whole dates when the data span under two months), category, percent ("20%"), with axis multipliers (×10⁶: va_Pietri-217) and exponent labels ("10^4", "1e-05").
- **Axis line:** drawn, absent but with a frame, absent with only grid lines (theme_minimal: C61-008), split by a missing tick (Teaching-009), broken (Gold-031).
- **Ticks:** outside, inside, none, minor ticks, tick at category centre or between categories (Excel).
- **Tick labels:**
  - angle 0, 25, 45, 60 or 90 (turned numbers: HasanHassan-054), rotated about the middle or the end (LLMisBox-05);
  - shifted off the tick (LLMisBox-05);
  - font size 1.5, 3, 6, 8 or 12 pt (C61-008);
  - every n-th tick labelled;
  - minus as hyphen, U+2212 or an outlined glyph;
  - decimal comma;
  - labels as outlines (SVG text-to-path, Inkscape: zheng-129) or as images.
- **Position:** left, right (ssrn-282172-031), both (twin axes), top x axis, axes crossing inside the plot.
- **Titles:** none; under the axis; a lone title under a single-category plot (fuzzing-004).

### 3.4 Marks (`mk`)

- **Shape:** circle, square, triangle (each direction), diamond, thin diamond, plus, cross, asterisk, star.
- **Fill:** filled, open, ring drawn as an outline (zheng-129), ZapfDingbats glyph (R pdf(useDingbats)), image marker (Excel for Mac style).
- **Size:** 0.5, 1, 2, 4 or 8 pt; one shape at several sizes (SamplingDesign-318 circles).
- **Line style:** solid, dashed, dotted, dash-dot, long and short dashes in one colour (ssrn-305481-031); lines drawn as filled outlines in pieces (w11093-031); Bézier-smoothed and mixed curve/line paths (variability-ibm-002); line width 0.1–3 pt.
- **Colour:** tab10, the tool's own default palette (as pdf-habits `--palettes`), greys only, white on a dark map (variability-ibm-002), black on black.
- **Error bars:** caps or none, caps drawn in two halves (Teaching-009), stems hidden by the marker, asymmetric.
- **Box details:** whiskers to min/max or 1.5 IQR, caps or none, medians at a box end (LLMisBox-05), boxes of zero height, boxes standing on 0, outliers, notch hinges.

### 3.5 Legend (`lg`)

- **Presence and place:** none; inside top-right or bottom-left; outside right or above (technology-031); boxed or unboxed (HasanHassan-054); one entry framed alone (va_Pietri-217).
- **Samples:** marker, line, line + marker, patch.
- **Labels:** words, numbers (HasanHassan-054: "6 5 4 3"), ranges, a legend title.
- **Layout:** one column, one row, several columns; one legend shared by several panels.
- **Names inside the plot** instead of a legend, over coloured areas (Mohamed_Rakha-101).
- **End labels:** a series named by a word at a line's end or beside a vertex.

### 3.6 Frame and background (`bg`)

- **Panel:** white; grey panel (ggplot2 default: icsme22-007); full frame, open frame (left and bottom only) or no frame.
- **Grid:** major, major + minor, dotted (Teaching-009), or none.
- **Overlays:** shaded periods behind the data; annotations (text, arrows) inside the plot (w11093-031); a plot title inside the frame (zheng-129: top-right; Mohamed_Rakha-101).

### 3.7 Panels (`pn`)

- A single plot, or 2–4 plots side by side.
- Stacked panels sharing one x axis (zheng-129, w11093-031).
- Facet grids: `facet_wrap` and `facet_grid`, strips on top or side, free or fixed scales, an empty cell (s10664-022-033).
- Lattice grids of up to 8×4 panels (fuzzing-004).
- Insets (1209.1411v2-012).

### 3.8 Text form (`tx`)

All text, or the tick labels only, set as:

- real text;
- outlined glyphs (TeX `\pdfglyphtounicode` off, Inkscape text-to-path, plotly kaleido);
- Type 3 fonts;
- text with missing ToUnicode.

### 3.9 Page context (`pg`)

- **Graphs per page:** one graph alone; 2–9 graphs on one page.
- **Surroundings:**
  - a caption under or beside the graph;
  - body text around the graph;
  - a two-column paper layout (LaTeX article / IEEEtran);
  - a table next to the graph (variability-ibm-002);
  - margin captions (Bach-132).
- **Placement:** page rotation 0/90/180/270; the graph scaled 0.35–2.83 (as `--scales-levels`); embedded as a Form XObject (`\includegraphics`, pikepdf overlay).

### 3.10 Post-processing (`pp`)

- `none`;
- `pdftocairo`;
- `qpdf --qdf`;
- `pikepdf` object streams;
- `gs -sDEVICE=pdfwrite`;
- `mutool clean -gggz`;
- chains of two (e.g. LaTeX embed then gs).

Same commands as pdf-habits.sh `--post` and `--embed`.

### 3.11 Producer habits (`habit`)

The drawing habits of producers pdf-stress cannot run (InDesign, Illustrator, Excel for Mac, Distiller, PDF-XChange, JMP, Chrome). They are put in by rewriting the content streams with pikepdf (`habits.py`), after the post-processor. Each leaves the picture as it was, to within a few hundredths of a point, so the truth stands. The page's content is rewritten, and the content of the forms it draws (`round-coords`: the page's own content only).

- `none`;
- `split-paths`: every stroked path one subpath, every straight segment one stroke;
- `split-dashes`: a dashed straight line drawn as one solid stroke a dash;
- `fill-stroke`: a path filled and stroked (`B`, `b`) drawn as a fill, then a stroke 0.02 pt to the right;
- `outline-strokes`: a straight stroke drawn as the filled outline of each segment;
- `round-coords`: path coordinates rounded to 0.2 pt on the page (PDF-XChange);
- `repeat-text`: every text object drawn twice;
- `glyph-tj`: text shown one glyph a show operator;
- `no-tounicode`: the fonts' ToUnicode maps removed;
- `marker-forms`: each path 12 pt across or smaller drawn from a form XObject, the same path from the same form.

Not done: fonts converted to Type 3, a white cover over part of a legend (it would change the truth), transparency flattened (needs Ghostscript).

---

## 4. Case generation

### 4.1 Strategy

The full product of §3 is far too large. Cases come from three generators, run in this order:

1. **Corpus scenarios (`--set corpus`).** About 120 hand-written base cases. Each is the minimal setting that reproduces one corpus problem from §3 (one per docs/CORPUS.md row that names a chart feature). Every one is drawn by every capable route, at `pp=none` and with one post-processor. These guard against regressions in a generalised form.
2. **Pairwise coverage (`--set pairwise`).** A covering array over the dimension values, with each (kind × route) compatibility table as a constraint. Every pair of values from two different dimensions appears in at least one case. Generated with a greedy IPOG-style algorithm, deterministic for the seed. A typical size is 1–3 thousand cases.
3. **Random (`--set random --n N`).** N cases drawn uniformly from the compatible space. These find combinations of three or more interacting values.

`--set all` runs all three. The sets are combined without duplicates; two cases are the same when their dimension vector is the same.

### 4.2 Constraints

Constraints live in a table in the generator, with a reason for each row, and are shown by `--list constraints`. Examples:

- `kind=heatp` needs a route that can embed an image and a colour key.
- `tx=outlined` needs a route that outlines text: Inkscape text-to-path, pgf with outlined fonts, or kaleido.
- `kind=bean` needs base R with the beanplot package, or a matplotlib emulation renderer.
- Excel/PowerPoint/Calc routes have no box, violin or ridge kinds.
- `lg=numbers` needs at least three series.

### 4.3 Case files

Each case is written to `OUT/cases/<id>/case.json`. The id is the first 12 hex digits of the SHA-1 of the canonical case JSON, so it is stable across runs and machines. The file holds:

```json
{
  "id": "3f9a0c21b7d4",
  "set": "pairwise",
  "seed": 1,
  "route": "ggplot2/cairo_pdf",
  "dims": {"kind": "box", "data": "n25-s3-cat4", "ax": "lin-out-0deg-6pt", "mk": "...", "lg": "box-inside-tr",
           "bg": "grey-grid", "pn": "facet-wrap-2x2", "tx": "text", "pg": "single", "pp": "qpdf"},
  "options": ["--exclude-legend"],
  "data": {...},
  "expect": {...}
}
```

`data` is what the renderer draws: series, categories, values and styling. `expect` is the truth (§6). The renderer reads only `data` and `dims`. The comparer reads only `expect`.

---

## 5. Rendering

- There is one renderer per tool family, each a small program in `src/`: `render_mpl.py`, `render_ggplot.R`, `render_baser.R`, `render_gnuplot.sh`, `render_pgfplots.py` (writes TeX), `render_metapost.py`, `render_reportlab.py`, `render_plotly.py`, `render_bokeh.py`, `render_office.py` (openpyxl / python-pptx / UNO), `render_octave.m` and `render_svg.py` (raw SVG for the converters).
- **Input and output.** Each renderer reads `case.json` and writes `case.pdf`, or `case.svg` / `case.tex` / `case.xlsx` for the converter step. A renderer that cannot draw some value of a dimension exits with code 3 (`UNSUPPORTED`) and a one-line reason. This is recorded, never a failure. The constraint table (§4.2) is corrected from these records.
- **Page context (§3.9)** is applied after drawing, by a LaTeX wrapper:
  - `article` or `IEEEtran` with generated body text;
  - captions;
  - several graphs per page;
  - rotation and scale.
  
  Post-processing (§3.10) comes last.
- **Time limit:** each step has `--timeout` (default 300 s). A timeout is recorded as `RENDER_TIMEOUT`.
- **Logs:** every command line, standard error and exit code go to `OUT/cases/<id>/render.log`.

---

## 6. Truth (`expect`)

The truth is written in pdfgraph2csv's output terms, so that the comparison is mechanical:

- `graphs`: the list of graphs on the page, in reading order (top to bottom, left to right). Each holds:
  - `kind`;
  - the `x` and `y` axis kind (linear, log, date, nominal) and range;
  - category names (or `"#n"` when the case sets them as outlines);
  - `x_group`, `x_top` strips, `title` and caption when set;
  - `rows`: one entry per expected output row - one per drawn point: a point drawn twice at one place is two rows, both marked `dup` - with:
    - `symbol` (e.g. `filled-circle`, `line`, `box-q1`, `lv-8-upper`, `bean-line`, `tile`, `filled-arrow`);
    - `series`;
    - `x` (a number, a category, or a "min,max" / "tail,head" / "cat,height" cell);
    - `y`;
    - `value`, error bar ends, `x_group` and `x_top` where the case has them;
    - `optional`: the known limit under which the row may be missing (`beyond_plot`, `isolated_vertex`, `letter_value_outliers`);
  - `legend_keys`: the series' names where a legend with keys is drawn (a legend other than `none` or `inline`, two series or more), `[]` where no legend is drawn.
- `warnings`: the messages that must appear on standard error, as substrings, e.g. the picture warning for `kind=rast`. Also `forbidden_warnings`, which must not appear.
- `no_rows: true` for cases whose correct output is nothing (`rast`, picture heat maps without a key, pages that are not graphs).
- `tolerance`: per axis, from §7.2.
- `unordered`: true where row order is not defined. Comparison is then by matching.
- `known_limits`: the output rules this case relies on, each with an `id`, what it says, and the README.md or spec paragraph that documents it:

  | id | rule |
  |---|---|
  | `names_numbered` | unread (outlined) category names are written `#1`, `#2`, ... |
  | `line_vertices` | a line is written at its vertices; a vertex repeated at one place is one row |
  | `isolated_vertex` | a line vertex with no neighbour is on no line and may be missing |
  | `beyond_plot` | values beyond the plot are still reported, where drawn |
  | `drawn_once` | points drawn once at one place by their producer (pdfgraph2csv's warning says so) are reported once |
  | `letter_value_outliers` | a letter-value plot's outliers may be missing |
  | `fitted_curves` | fitted curves give no rows |

  The comparer reports each rule it relied on as an `EXPECTED_LIMIT` (info, its `limit` the id, its count the rows or names concerned), so a change of rule shows as a difference, not as noise.

The truth for a drawn statistic is computed by the same code that feeds the renderer, with the tool's own definition. For box plots: R's `boxplot.stats`, matplotlib's whisker rule, and seaborn's letter values (k_depth `"tukey"`). The definition used is recorded in `expect`.

---

## 7. Running pdfgraph2csv and comparing

### 7.1 Run

```
PDFPOINTS_PROVENANCE=1 PDFPOINTS_WHY=case.why \
python3 -I run_p2c.py PDFGRAPH2CSV case.pdf --json --internal -o case.p2c.json \
        --meta case.meta.csv [--errbars] [--exclude-legend] [--producers none|FILE]
```

- The options come from `case.json`.
- `--internal`, `PDFPOINTS_PROVENANCE` and `PDFPOINTS_WHY` record the steps of pdfgraph2csv that made each graph (`made_by`, `chart_by`), each row (`made_by`) and each axis (the why lines, with the graph's `checks:`). They do not change the output. The comparer uses them to name the step behind each difference (§7.5).
- Two runs are made when `--producers both` is given: one with no profiles and one with the shipped profiles. This separates reading errors from profile effects.
- Standard error, exit code and wall time are recorded. Peak memory comes from `/usr/bin/time -v` when available.

### 7.2 Tolerances

Numeric values are compared within the larger of:

- **an axis tolerance:** 0.5% of the axis range (`--tol-frac`), or for log axes 0.5% of a decade in log10 terms;
- **a producer tolerance:** the drawing accuracy that the route's producer profile records (pdf-habits.json), with that profile's significant digits.

The tolerance is widened for:

- pictures read by pixel: half a pixel block;
- tick-less axes placed by label centres: the `x_coord_low` / `x_coord_high` range pdfgraph2csv reports.

### 7.3 Matching

1. **Graphs.** Truth graphs are matched to output graphs by minimum-cost assignment (Hungarian). The cost of a pair is the median normalised distance between their rows, plus a penalty for a different axis kind or category set. Unmatched truth graphs give `GRAPH_MISSING`; unmatched output graphs give `GRAPH_EXTRA`.
2. **Rows.** Within a matched graph, rows are grouped by `(symbol, series, category)`. Each group is matched by assignment on value distance. Rows matched outside the tolerance give `VALUE_OFF`. Unmatched rows give `ROW_MISSING` or `ROW_EXTRA`.
3. **Numbers naming categories.** Categories named by numbers may come back as numbers on a numeric axis. Such a number names the category within 1% of the smallest gap between the names (2013.00001 for "2013").

### 7.4 Difference classes

| Class | Meaning | Default severity |
|---|---|---|
| `CRASH` | non-zero exit, or "page could not be analysed" | error |
| `TIMEOUT` / `MEMORY` | over `--p2c-timeout` or `--max-memory` | error |
| `GRAPH_MISSING` / `GRAPH_EXTRA` | graph count or placement differs | error |
| `AXIS_KIND` | wrong axis kind (e.g. numeric read where categories were drawn) | error |
| `AXIS_SCALE` | axis values systematically off (all rows of an axis share one offset or factor) | error |
| `CATEGORY_NAME` | category, group or strip name differs (after Unicode NFKC and whitespace folding) | error |
| `CATEGORY_NAME_MINOR` | differs only in ligatures, dashes or quotes ("Eect") | warning |
| `SERIES_NAME` | series name differs or is missing | warning |
| `SYMBOL` | wrong symbol (`open-circle` for `filled-circle`; `line` for `box-*`) | error |
| `ROW_MISSING` / `ROW_EXTRA` | count differs within a group (summarised per group, not per row) | error if over 5% or more than 2 rows, else warning |
| `VALUE_OFF` | value outside tolerance | error; the report gives the median and maximum excess in tolerance units |
| `KIND_MISREAD` | a graph with errors was finished by a chart step that does not read its kind (a step line read by `bar_chart`); compare.py's `KIND_FINISH` names the steps of each kind, and heat maps are not judged | error |
| `WARNING_MISSING` / `WARNING_UNEXPECTED` | expected or forbidden warning text | warning |
| `EXPECTED_LIMIT` | a `known_limits` rule was relied on (`limit`: its id) | info |
| `LEGEND_KEY` | fewer legend keys than series (`missing`), or more than a set per graph (`extra`); keys are counted over all graphs, their names are `SERIES_NAME`'s | warning |
| `CSV_FILE` | the CSV files (sampled cases, §7.6) are not one per graph named NAME_PAGE_GRAPH.csv | error |
| `COLUMN_NAME` | a CSV header differs: a fixed column missing, or a right or top axis's column not named after the axis's title | error |
| `COLUMN_MISPLACED` | a value in the wrong CSV column (a right-axis value in `y_coord`) | error |
| `CSV_VALUE` | a CSV cell differs from the JSON's | error |
| `META` | the meta file differs: its graphs, the caption and figure number where drawn, the panel titles | warning |
| `GRAPH_NUMBERING` | a page's graphs are not numbered 1, 2, ... in reading order | error |
| `PP_CHANGED` | the output changed after a post-processor that keeps the picture (§7.7) | error |
| `JOBS_CHANGED` | `-j 2` gave other output than `-j 1` (§7.7) | error |
| `SELF_CHECK_MISSED` / `SELF_CHECK_FALSE` | the case fails and pdfgraph2csv noted no check on it / it noted a check and the case passes (§9.3) | info |
| `RENDER_FAILED` / `UNSUPPORTED` | the case could not be drawn | info (it goes in the coverage table, not the findings) |

A case **passes** when it has no error-severity difference.

### 7.5 The step behind a difference

Each difference of a graph names the step of pdfgraph2csv behind it (`step`, from the records of §7.1), with the graph's `checks`:

| Difference | Step |
|---|---|
| `AXIS_KIND`, `AXIS_SCALE`, `CATEGORY_NAME`, `CATEGORY_NAME_MINOR`, `EXPECTED_LIMIT` | the detector that made the axis: `axis ticks`, `axis tickless`, ... |
| `ROW_MISSING` and `ROW_EXTRA` of one group together | `rows moved in x`, `in y` or `in x and y`: points found but placed wrong, named by the axis on which most of them are off |
| `ROW_EXTRA`, `SYMBOL` | the step that made most of the wrong rows: `rows find_symbols`, `rows bar_chart`, ... |
| other row differences | the chart step that finished the graph: `chart bar_chart`; `chart -` when none did (markers) |
| `GRAPH_MISSING` | `graph none found`, `graph without points` or `graph fewer found` |
| `GRAPH_EXTRA` | the step that made the extra graph: `graph corner_pairs`, ... |
| `KIND_MISREAD` | `chart` and the step that finished the graph |

Without these records (an older pdfgraph2csv, a crash, a timeout) a difference names no step.

### 7.6 The other outputs

The JSON comparison cannot see pdfgraph2csv's other outputs, so they are checked against the JSON and the truth:

- **CSV files.** For one case in `--csv-every` (default 10, chosen by the case's id), pdfgraph2csv runs again without `--json` and without `-o`, writing one file per graph (`--dir`). The files must be NAME_PAGE_GRAPH.csv, one per JSON graph. Each must have the fixed columns. A right or top axis's column must be named after the axis's title (where the JSON gives one), else `y_right_coord` / `x_top_coord`. A right-axis row's value must be in that column with `y_coord` empty, and every cell must say what the JSON does (empty, `NA` and null alike; numbers equal).
- **The meta file.** One line per graph with points (lines without a graph number are graphs found without points). The caption ("Stress case KIND.") and figure number 1 where the page context draws one (`ctx` `caption`, `twocol`). The panel titles where drawn (`overlay=title-in` on a single graph).
- **Graph numbers.** Each page's graphs are numbered from 1, in reading order: rows top to bottom (graphs overlapping over half their height are one row), left to right within a row, by their plot boxes. On a rotated page only the numbers are checked. An inset may come before or after the graph that holds it.

### 7.7 Checks that need no truth

Some changes to a case's PDF leave the picture as it was, so pdfgraph2csv must read the changed PDF as it read the case. These checks need no truth: a difference is a finding even when both readings differ from the truth. They run for one case in `--invariance-every` (default 10, chosen by the case's id, not the cases of `--csv-every`), on cases that pdfgraph2csv read without failing.

- **Post-processing.** The case's PDF goes through each post-processor this machine has, other than the case's own `pp`. qpdf, object streams (pikepdf) and mutool rewrite the file without touching the drawing, so each graph's kind, axes, legend, columns and rows must be the same (numbers equal). pdftocairo and Ghostscript draw the page again, so only the kinds and the rows are compared, the numbers within 0.2% of their column's span. A difference is `PP_CHANGED`, its step `pp NAME`.
- **Parallel reading.** The case's page three times over in one PDF, read with `-j 1` and with `-j 2`, must give the same output. A difference is `JOBS_CHANGED`, its step `jobs`.

Both classes are errors. result.json lists the checks run (`invariance`).

### 7.8 Corpus transforms

`--corpus-transforms FILE` runs the same idea on pdfgraph2csv's own test PDFs. FILE is the test list (tests/run_tests.sh); the PDFs are in data/ beside it, each read with the options of each of its tests. Each PDF is read as it is, and after each transform (`--transforms`, default all this machine has; `--list transforms`):

- the post-processors of §7.7;
- `forms` (the page's content drawn from a form inside a form) and `clip` (a clip of the whole page first), which keep every coordinate;
- `scale` (the page and its content twice the size), `offset` (the content moved 100 pt right and 50 pt up on a page grown by as much) and `rotate` (/Rotate 90), which move the drawing on the page;
- each habit of §3.11 (`habit-NAME`).

The reading after the transform is compared with the reading before it, as in §7.7: the same after the post-processors that keep the drawing, `forms` and `clip`; the kinds and rows within 0.2% of each column's span after the others (page coordinates change). The test list's expected files are not used, since the reading of the PDF as it is stands for them.

Output, in OUT/transforms/:

- transforms.tsv: a line per PDF, options and transform, its status (`same`, `changed`, `no_output`: no reading either way, `not_made`: the transform failed), the number of differences and the first;
- diffs.jsonl: the differences;
- transforms.txt: the counts by transform, and the commonest differences;
- transforms-bundle.tar.gz: the three files, to send back.

The exit status is 1 when some reading changed.

---

## 8. Command line

```
pdf-stress.sh [options] [ROUTE ...]
  -o, --out DIR            working directory (default ./pdf-stress-out)
  --set LIST               corpus,pairwise,random,all (default corpus,pairwise)
  --n N                    random cases (default 500)
  --seed N                 generator seed (default 1)
  --only-dims EXPR         restrict dimensions, e.g. kind=box,vio;tx=outlined
  --skip-dims EXPR         exclude values
  --routes LIST            routes to use (default: every route found)
  --post LIST|none         post-processors applied (default: one per case, cycling)
  --pdfgraph2csv CMD       as pdf-habits.sh
  --producers none|shipped|both|FILE
  --jobs N                 parallel cases (default: half the processors)
  --timeout S              render step limit (default 300)
  --p2c-timeout S          pdfgraph2csv limit per PDF (default 120)
  --max-memory MB          pdfgraph2csv memory limit (default 2000)
  --tol-frac F             axis tolerance fraction (default 0.005)
  --budget MINUTES         stop starting new cases after this time; report what ran
  --resume                 skip cases whose result is already in OUT
  --rerun-failed           run only the cases that failed in OUT
  --only-case ID[,ID]      run these cases (made again from the seed if not in OUT); an ID
                           may be a case.json, or a bundle's case directory, drawn as it is
  --shrink                 minimise failing cases (§9.3)
  --keep all|failed|none   PDFs kept (default failed)
  --bundle-max MB          bundle size limit (default 25)
  --csv-every N            check the CSV files of one case in N, by its id (default 10; 0: none)
  --corpus-transforms FILE read pdfgraph2csv's test PDFs (FILE: tests/run_tests.sh) as they are
                           and after each transform, and report what changed (§7.8)
  --transforms LIST        with --corpus-transforms: the transforms (default: all this machine has)
  --invariance-every N     read one case in N again after each post-processor this machine has,
                           and three times over with -j 1 and -j 2 (default 10; 0: none)
  --list [routes|dims|kinds|constraints|transforms]
  --dry-run                generate cases and print counts, draw nothing
  -h, --help
```

Exit codes:

- 0: run complete, no errors;
- 1: run complete with error-severity findings;
- 2: usage error;
- 3: no route available;
- 4: pdfgraph2csv not found or not runnable.

---

## 9. Results, logging and the analysis bundle

### 9.1 Per-case files (`OUT/cases/<id>/`)

- `case.json`;
- `case.pdf` (kept per `--keep`);
- `render.log`;
- `case.p2c.json`;
- `case.meta.csv`;
- `case.why`, pdfgraph2csv's `PDFPOINTS_WHY` lines (§7.1);
- `csv/`, the CSV files of a case whose CSV is checked (§7.6);
- `p2c.stderr`;
- `diff.json`, a list of differences, each with class, severity, graph, group, expected, got and excess, and the step behind it and the graph's checks (§7.5);
- `result.json`, holding pass/fail, timings and memory, pdfgraph2csv's checks on its graphs (`self_checks`, kept for passed cases too) and whether its CSV was checked.

### 9.2 Run files (`OUT/`)

- **`env.json`.** Same format as pdf-habits.sh, plus `pdf_stress_version`, `seed` and the sets run.
- **`results.tsv`.** One line per case: id, route, dims (one column each), status, number of errors, number of warnings, wall time, peak memory.
- **`coverage.tsv`.** For each dimension value × route: cases run, passed, failed, unsupported. This shows untested areas at a glance.
- **`findings.jsonl`.** One line per **signature**, aggregating all cases that share it (§9.3), with every case's id (`cases`).
- **`report.txt`.** The human summary:
  - totals;
  - pass rate per dimension value, sorted by worst;
  - the top 30 signatures with an example case each;
  - pdfgraph2csv's self-checks: the failing cases none fired on, and for each check the cases it fired on and the share of them that pass anyway (§9.3);
  - the known limits relied on, with their cases and counts;
  - route outliers (§9.3);
  - routes that crashed or timed out;
  - comparison with a previous run when `--baseline DIR` is given (new failures, fixed ones).
- **`report.json`.** The same content, machine-readable.

### 9.3 Signatures and shrinking

A **signature** groups failures that probably share a cause: one class at one step of pdfgraph2csv (§7.5), whatever the chart kind:

```
class | step | the dimension values that the failing cases share and the other cases rarely have
```

Where a difference names no step, the kind takes its place: `class | kind | values`.

The values are found by contrast: the dimension values (`kind` among them, for a step) whose failure rate is at least 3 times the base rate, the base being all cases for a step and the kind's cases for a kind. At most three values, one per dimension.

Some differences follow from another and make no signature of their own:

- the other differences of a graph with `KIND_MISREAD`;
- the row differences (`ROW_MISSING`, `ROW_EXTRA`, `VALUE_OFF`, `SYMBOL`) of a graph with `AXIS_KIND`;
- the `ROW_EXTRA` half of rows moved (§7.5), which its `ROW_MISSING` half names.

Each signature records:

- its count, and its cases;
- the routes, and for a step the kinds;
- the three smallest example cases (fewest points, fewest series, single page);
- pdfgraph2csv's checks on its graphs, with their counts (numbers written N);
- the median excess for `VALUE_OFF`.

**Self-checks.** pdfgraph2csv notes on a graph what a well-read graph shows and this one does not (the `checks:` of its why lines: points outside the plot, labels off their scale, ...). For every case the checks are kept. A failing case with none is `SELF_CHECK_MISSED`; a passing case with some is `SELF_CHECK_FALSE`. The report gives the missed rate, and for each check (numbers written N) how often it fires and how often on a passing case, so that its threshold can be set from data.

**Route outliers.** A route is listed with a dimension value when, in 3 cases or more, its failure rate with the value is 30 points over its own overall rate and 40 points over the other routes' rate with the value. This points to a drawing tool's habit or a drawing fault rather than the chart.

**Shrinking.** With `--shrink`, each error signature's smallest example is made smaller. A smaller case must fail with the signature's class at its step (where it names one). The steps are:

1. every non-default value reset at once;
2. only the values the signature names kept;
3. the data size cut by a binary chop over 3, 7, 25, 200;
4. the values left cut by delta debugging (`--shrink-method linear`: one at a time).

A `TIMEOUT` is shrunk by the data size alone. Rendering and running pdfgraph2csv again is part of each step, and `--shrink-steps` caps the cases drawn per signature. The minimal case is recorded in the finding as `minimal_case`.

### 9.4 The bundle

`OUT/bundle/pdf-stress-<date>-<host>.tar.gz` is the file to send for analysis. It holds:

- `env.json`, `report.txt`, `report.json`, `findings.jsonl`, `coverage.tsv` and `results.tsv`;
- for each signature, the minimal case (or the smallest example), and two more examples of each of the ten largest error signatures, each with its `case.json`, `diff.json`, `result.json`, `case.p2c.json`, `case.why`, its CSV files where checked, `p2c.stderr` and `case.pdf`. Cases that passed (examples of warnings, which keep only `result.json`) are left out. PDFs over 0.5 MB are listed with their size but left out unless `--bundle-pdfs-large` is given;
- `--debug` output of pdfgraph2csv for each included case (`p2c.debug.txt`, first 2000 lines);
- `README.txt`, giving the command line that made the run and how to reproduce one case:

  ```
  pdf-stress.sh --only-case ID --seed N
  pdf-stress.sh --only-case cases/ID      # from its files in the bundle, a shrunk case too
  ```

The bundle stays under `--bundle-max`. Cases are dropped from the end of that order, and the report records how many were left out.

Nothing in the bundle may identify the user beyond what env.json already records. Paths are rewritten relative to `OUT`, and the host name is replaced by `machine_id`.

---

## 10. Self-checks

- **Dry run.** `--dry-run` prints the case counts per set, kind and route. It must finish in seconds.
- **Truth check.** For every route, a set of `sc` cases is also measured by pikepdf with pdf-habits.sh's `extract.py`, independently of pdfgraph2csv. If that measurement disagrees with the truth beyond the producer tolerance, the case is marked `TRUTH_SUSPECT`, which is excluded from findings. This catches renderer bugs, such as a renderer that drew the wrong data.
- **Determinism.** Running the same case twice must produce byte-identical PDFs for routes that support `SOURCE_DATE_EPOCH`. Any difference is recorded in `report.txt`.
- **Smoke set.** `--set smoke` runs one case per kind on the first available route and must pass on a correct installation. It is suitable for running after every change to pdfgraph2csv.

---

## 11. Out of scope

- Measuring producer accuracy. pdf-habits.sh does that, and pdf-stress.sh only consumes its tolerances.
- Raster graph extraction. Pictures count as data only as pdfgraph2csv defines it: small images as markers, a picture filling a plot as a heat map read by pixel.
- Hand-made corpus PDFs. Those stay in tests/data with their expected files. A pdf-stress finding that is confirmed and fixed should be turned into such a test (with `--keep` and the minimal case) through the usual per-PDF workflow.

---

## 12. Implementation notes

- Size (2026-12-16): about 10,000 lines of Python and R in `src/`, and a launcher of about 100 lines. Until 2026-12-16 the programs were embedded in a generated `pdf-stress.sh` by pdf-habits.sh's here-document pattern (`__END_OF_<NAME>__`, made by `assemble.sh`); they are now plain files.
- The generator, comparer and reporter are pure Python. They are testable without any plotting tool, using a fake route that writes `case.p2c.json` from the truth with injected faults. That self-test belongs in `tests/run_tests.sh` as a quick case.
- Start with the corpus scenarios on matplotlib, ggplot2 and base R; add pairwise coverage and the remaining routes after that. The coverage table shows what is still untested.
