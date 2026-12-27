# pdfgraph2csv specification — Regression testing, acceptance criteria, appendices

Part of the specification; the contents are in [../SPECIFICATION.md](../SPECIFICATION.md).

## 19. Regression testing

### 19.1 Runner (`tests/run_tests.sh`, bash only)

The user requires the main test script to be bash (no Python runner); it
needs only bash ≥ 3.2 (macOS), awk, grep, sort, diff, cmp, xargs, and
`timeout` if available (600 s per run). Options: `-v` (one line per case
with its run time), `-k TEXT` (case-insensitive substring of the case name),
`-j N` (cases run at a time; default one per processor, `-j 1` one by one),
`--update` (rewrite expected CSVs from the program, reporting created /
unchanged / UPDATED; hand-made references are kept), `--generate`
(re-create the synthetic PDFs with the Python generators, skipping the
matplotlib one if matplotlib is missing, then run the cases), `--failed`
(only the cases that failed when last run, listed by name in
`tests/.failed`; each run replaces the entries of the cases it ran),
`--no-cache` (draw every page afresh: by default the tests keep drawn
pages in `tests/.cache`, `PDFPOINTS_PAGE_CACHE`, and read them back while
the drawing code is unchanged; cases with a time or memory limit never use
it, so the limit is the whole program's), `--quick` (only the cases that
took under 5 s when last run, by
`tests/.times`, untimed cases included: about 250 of the 299 in a minute
or so on two processors, the slow ones left for a full run before
delivery), `-h`.
`$PYTHON` chooses the interpreter (default python3). Exit status 0 when all
selected cases pass; "no cases selected" → 1. Summary: "N cases: P passed,
F failed (Ts)" and the names of failures.

Cases run in parallel through `xargs -P N`. The script is run first to
list the cases whose names pass `-k` (each case of `tests/cases.txt`, then
each `t_help`, `t_progress` ... call takes the next case number); xargs then runs the script once per
selected case, `--run-case K` (internal), which skips every case but the
K-th, works in a temporary directory of its own and writes its report
and its pass/fail counts to files in a shared results directory. The
listing run prints the reports in the cases' order as each becomes
available, so the output reads as a serial run's; only the times shrink
(the suite about 10 minutes on one core, about half on two). The cases
start longest first, by their times when last run (`tests/.times`: seconds,
a tab, the case name; cases not timed yet first of all), so that no long
case starts last and runs alone: taken in the listed order, a 200 s case
near the end kept one job busy minutes after the rest. Cases with the same
PDF and program arguments share one run of the program within a run of the
suite (the first to come runs it, always writing a meta file, which changes
nothing else; the others take its output, messages, meta file and record),
the later ones scheduled last so that they find the run done; cases with a
time or memory limit, a named output file or a check that no meta file is
written run alone. More jobs than
processors gain nothing and push the slowest cases past their time
limits. With
`--update`, an expected file is replaced in one step (copy, then rename),
since cases sharing one may be updated at the same time.

Cases are listed in `tests/cases.txt`, a block each (`case NAME`, then one
key and its value a line: `pdf FILE`, `expect CSV`, ..., `keep`, and
`args` with the program's arguments, last), each run as one call of `t`
with the keys as options (`tests/check_cases.py` checks the file: keys,
unique names, the files named, the cases from the user at the end):

```
t 'name' --pdf FILE [options] [-- program arguments]
  --expect CSV      the reference: the program's CSV file of each graph must
                    reproduce NAME_PAGE_GRAPH.csv (NAME: CSV less .csv)
  --tol N           largest absolute difference in numeric columns (default 1e-6)
  --cols a,b,...    compare only these columns (default: all of CSV)
  --keep            hand-made reference: never overwritten by --update
  --exit N          required exit status (default 0)
  --stderr TEXT     a message stderr must contain (repeatable)
  --no-stderr TEXT  a message stderr must not contain (repeatable)
  --out FILE        write with -o to a temporary FILE (must not be created
                    when there are no points), split into the graphs' CSVs
  --counts 'graph symbol=N|...'   points per graph and symbol (big outputs)
  --meta CSV        also write -meta and compare; "--meta -": none created
  --max-time N      the program must finish within N seconds (speed cases)
  --max-memory MB   at most MB megabytes of address space (ulimit -v)
```

Stdout must always be empty. Without `--expect` or `--counts` no CSV file
may be written. Comparison, file by file: the same graphs' files; in each,
the same rows in the same order; text columns identical; numeric columns within the
tolerance (a cell of several comma-separated values agrees part by part, its numbers
within the tolerance: "0.99999999,a" matches "1.0,a"); at most 10 differences listed, then "... and N more". The CSV
parser must handle RFC 4180 quoting (a fast path when a line has no quote).
Check that the checker catches every kind of difference by mutating
expected files in a copy.

### 19.2 Generators (Python, in `tests/`, writing into `tests/data`)

* `make_line_plus_pdf.py` (standard library): a plot of filled circles and
  plus signs drawn as R draws them (all vertical bars first), duplicates, a
  legend, exact known values; also turned clockwise and counter-clockwise
  (must give identical values); document information as R's pdf() writes it
  (Creator "R", Producer "R 4.3.1").
* `make_date_axis_pdf.py` (standard library): date tick labels ("Jan
  2010" ...), labels and title in a font with /Differences glyph names
  including the /fi ligature; full-precision reference values.
* `make_random_symbols_pdf.py` (standard library): see 19.4.
* `make_synthetic_pdfs.py` (matplotlib): two-panel log plot, multi-page
  markers.
* `make_chart_kinds_pdfs.py` (matplotlib, numpy): axes on symlog, logit,
  probit, square-root and reciprocal scales; confidence bands; a hexbin
  plot; polar, radar and ternary charts; each with its true values
  (`*.truth.csv`, compared with `--keep`); a rasterised scatter;
  variable-width and Marimekko bars, parallel coordinates, slope and
  dumbbell charts, a ridgeline plot.
* `make_combination_pdfs.py` (matplotlib, numpy): features the graph
  steps handle apart, combined in one chart, each written with its true
  values (`*.truth_P_G.csv`) and compared to 0.0001: a broken y axis over
  a log x axis with turned labels; an inset with a log scale; outlined x
  labels turned 60 degrees on a log axis; a 2 x 2 grid with turned
  labels; strip-named facets each with a broken y axis; plain labels
  turned 30 degrees on log-log axes; twin scales, linear and log,
  coloured as their series; a 2 x 2 facet_wrap on a log scale; bars on a
  log scale with turned names; an inset in each panel of a grid.
* `make_digit_templates.py` (Pillow + fonts): prints the digit templates
  embedded in the outlined-text reader, and the 'e' and '+' templates.
* Generators must be deterministic (fixed seeds); re-running the standard-
  library ones must reproduce the committed files byte for byte.

### 19.3 Corpus (real files; keep them)

The corpus - every real PDF of the regression suite and what it tests - is
listed in [../CORPUS.md](../CORPUS.md).

### 19.4 Accuracy tests with known values

`make_random_symbols_pdf.py` draws, for each marker kind, 1000 points with
x and y uniform on [0, 100] (fixed seed per kind), axes 0–100 with ticks
every 20, 4 pt per data unit; every marker drawn by its program's
convention. Two files per kind: coordinates with 3 decimals
(`random-<kind>.pdf`) and with 10 significant digits (`random10-<kind>.pdf`);
true values with full precision and the expected symbol name in
`random-<kind>.reference.csv`. Kinds: circle (4 Béziers, filled), open
circle, circle of 8 Béziers in a Form XObject placed with `cm ... Do`,
Dingbats a71 circle, diamond of four lines (`m l l l l S`), filled diamond,
diamond filled then stroked, square (`re f`), open square, R up and down
triangles (equilateral), matplotlib triangle, pentagon, hexagon, star, plus
(all verticals first), cross, R asterisk (equal rays), asterisk with longer
diagonals. Cases require every point, in order, with the right symbol name,
within 1.3e-4 (3 decimals) and 1.3e-8 (10 digits).

### 19.5 Working practice

* After any change in output, run `--update` and verify every changed
  expected file: for formatting-only changes, check each new value rounds
  to the old one; otherwise judge against known truths before accepting.
* Keep timing in mind: the whole suite runs in about 3–4 minutes.
* Static checks, for developers only (`requirements-dev.txt`):
  `ruff check --select F,E9 pdfpoints/` and `python3 -m mypy` (settings in
  `mypy.ini`: `--check-untyped-defs`; the records of `pdfpoints/model/`
  are classes of slots, or TypedDicts, `total=False`, with each kind's core keys `Required`;
  every function's parameters and return are annotated - mypy.ini sets
  `disallow_untyped_defs`, `disallow_incomplete_defs` and
  `disallow_untyped_calls` - and record literals where they are made).
  The suite runs mypy as one case, with `tests/check_fallbacks.py` (no
  `x or ""` where x is always a string) and `tests/check_units.py` (no sum
  or comparison of unlike units, read from the constants' names), and skips
  them when mypy is not installed.
  A page moved as a whole reads the same: `tests/check.sh shift` reads
  every ninth test PDF as it is and moved (`tests/check_shift.py`, needs
  pikepdf). It found two circles on a plot's corner taken for bullets in the
  line of prose beside them (fmcad-2016-proceedings-140).
  The same command reads a sample with its pages 3% larger and 3% smaller
  (`tests/check_enlarged.py`): a reading that changes rests on a limit in
  points that the drawing is just inside, and `--which` names the limit.  It
  then reads 200 damaged pages (`tests/check_damaged.py`: drawing commands
  dropped, repeated, exchanged or given absurd numbers), which must not
  crash, hang or lose the page.
  The suite itself reads 29 pages, one of each kind of axis and of graph
  (`tests/enlarged.txt`), half, 1.25 times and twice as large, and wants the
  same points to 1 part in 10,000 (`tests/check_enlarged.py --sample`).
  pyright (not required) reports reads of record keys that may be missing,
  which mypy does not: `pyright pdfpoints | grep -c NotRequiredAccess`.
  Rules that small functions keep whatever they are given are tried on
  random input by `tests/check_rules.py` (hypothesis), one case of the
  suite, skipped when it is not installed; `--random -n 5000` looks
  further.  A function that reads a PDF's text, and a helper whose answer
  can be stated in a line, gets its rule there.
  Run the suite once with `PDFPOINTS_CHECK_MODEL=1` whenever a record key
  is added: after every step of the pipeline it stops on an undeclared
  key, a missing `Required` one, a value not of its declared type or out of its range,
  naming the step.  Run-time checks of every annotated call:
  `PDFPOINTS_TYPEGUARD=1` (typeguard, in `requirements-dev.txt`; Python
  3.10 or later, which can read the annotations' `X | None`); the suite
  runs five small cases that way as one case, skipped when typeguard is
  not installed, and `PDFPOINTS_TYPEGUARD=1 tests/run_tests.sh` runs all
  of it so.  The suite's time limits are off while either check is on.
* Run the suite from a fresh unpack of the delivered archive.


## 20. Acceptance criteria

1. All regression cases pass from a fresh unpack, including `--generate`.
2. The accuracy cases of 19.4 pass with default options.
3. The performance cases of section 17 meet their limits.
4. The tokenizer reproduces qpdf's operators and operands on every content
   stream of the corpus.
5. Messages, exit codes and "no output" behaviour exactly as in section 3.
6. Meta file columns and semantics as in section 4.2; `tool_guess` agrees
   with the recorded tool on every corpus graph that records one.


## 21. Appendices

### A. ZapfDingbats marker glyphs (code: shape, AFM box)

```
59  (;)  a27  plus      (35, 0, 725, 692)
108 (l)  a71  circle    (35, -14, 757, 708)
110 (n)  a73  square    (35, 0, 726, 691)
115 (s)  a76  triangle  (35, 0, 858, 705)
116 (t)  a77  triangle  (35, -14, 858, 692)
117 (u)  a78  diamond   (35, -14, 754, 705)
data point: (0.396, 0.347) em from the glyph origin (R's pdf() device)
```

### B. Marker conventions used by the random-symbol generator

* R triangle (pch 2/17): TRC0 = √(4π/(3√3)), TRC1 = TRC0·√3/2, TRC2 =
  TRC0/2; with xc chosen for a 2r-tall triangle: apex (x, y + TRC0·xc),
  base corners (x ± TRC1·xc, y − TRC2·xc).
* matplotlib "^": (0, 1), (−1, −1), (1, −1) scaled by r about the point.
* R asterisk (pch 8): cross from (−xc, −xc) to (xc, xc), plus with arms
  √2·xc.
* Bézier circle constant 0.5522847498; 8-arc circle control length
  (4/3)·tan(π/16)·r.

### C. Default palettes (lower-case hex)

```
ggplot2   f8766d 00bfc4 7cae00 c77cff 00ba38 619cff e76bf3 a3a500 00bf7d 00b0f6 ebebeb
lattice   ffe5cc 0080ff ccffff
R         df536b 61d04f 2297e6 28e2e5 cd0bbc f5c710 00cd00 bebebe
          rainbow(8): ffbf00 80ff00 00ff40 0040ff 8000ff ff00bf
matplotlib 1f77b4 ff7f0e 2ca02c d62728 9467bd 8c564b e377c2 7f7f7f bcbd22 17becf
MATLAB    262626 0072bd d95319 edb120 7e2f8e 77ac30 4dbeee a2142f
Excel     000080 4f81bd c0504d 9bbb59 8064a2 4bacc6 f79646 5b9bd5 4472c4 ed7d31
          a5a5a5 ffc000 70ad47 868686 d9d9d9 595959 9999ff 993366 ffffcc
gnuplot   9400d3 009e73 56b4e9 e69f00 f0e442 0072b2 e51e10
Mathematica 5e81b5 e19c24 8fb032 eb6235 8778b3 c56e1a 5d9ec7
Stata     1a476f 90353b 55752f e37e00 6e8e84 c10534 938dd2 eaf2f3
common (never evidence): 000000 ffffff ff0000 00ff00 0000ff 808080 c0c0c0
```

### D. Packages that could replace hand-written parts

See docs/PACKAGES.md of the current version: e.g. Tesseract (pytesseract)
for outlined text including letters, which would recover category and
legend names now numbered or left blank.
