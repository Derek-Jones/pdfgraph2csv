# pdf-stress

`pdf-stress.sh` draws graphs of known data in many combinations of chart kind,
styling, layout, drawing tool and PDF post-processing, runs pdfgraph2csv on
each PDF, compares its output with the data, and writes the significant
differences as a bundle to send for analysis.  The specification is
[SPEC.md](SPEC.md).

## Running it

    pdf-stress/pdf-stress.sh                      # corpus scenarios + pairwise set, every route found
    pdf-stress/pdf-stress.sh --set smoke          # one case per chart kind: a quick check
    pdf-stress/pdf-stress.sh --set ordinary --n 300 # drawings as people publish them: one to three settings changed
    pdf-stress/pdf-stress.sh --list               # routes found, factors, kinds, constraints
    pdf-stress/pdf-stress.sh --dry-run            # how many cases, per set, kind and route
    pdf-stress/pdf-stress.sh --routes ggplot2,base-r --only-dims 'kind=box,vio'
    pdf-stress/pdf-stress.sh --budget 60 --shrink # an hour of cases, then shrink each failure

The file to send is `OUT/bundle/pdf-stress-DATE-MACHINE.tar.gz`
(default `OUT` is `./pdf-stress-out`).  One case is made again, and run, by
`pdf-stress.sh --only-case ID --seed N`.  `--resume` carries on a stopped run;
`--baseline OLD_OUT` lists the cases that newly fail or are fixed.

To help find what a failure needs:

    pdf-stress/pdf-stress.sh --shrink --variants 10 --smaller   # shrink, then one-setting variants of the 10 largest error signatures
    pdf-stress/pdf-stress.sh --set onefactor                    # each setting's values alone: pass rates not confounded
    pdf-stress/pdf-stress.sh --recompare BUNDLE.tar.gz          # this comparer on a bundle's stored readings, nothing drawn

`--variants N` draws each signature's case again with each setting off its
default put back alone, and on matplotlib/pdf; findings.jsonl records the
settings it `needed` (put back, the case passed), those that `moved` it
(it failed otherwise) and those `not_needed`, and the bundle carries the
variants (`variants/ID`) with the PDFs of those that pass.  `--smaller`
draws the bundled examples whose PDFs are over 0.5 MB with fewer points
(`smaller/ID`).  `--shrink-seconds` caps each signature's shrinking.

pdfgraph2csv is found as pdf-habits.sh finds it (beside the script, or in
the directory above); `--pdfgraph2csv PATH` names it.

## Options

`pdf-stress.sh --help` prints these, in alphabetical order of the long
option names.  The block below is made from `--help` by `python3
pdf-stress/sync.py`; an option is defined once, in `src/stress.py`'s
`parser()`:

    Usage: pdf-stress.sh [options] [ROUTE ...]
      --baseline DIR           compare with an earlier run's OUT (new failures, fixed)
      --budget MINUTES         start no new case after this; report what ran
      --bundle-max MB          bundle size limit (default 25)
      --bundle-pdfs-large      put PDFs over 0.5 MB in the bundle too
      --corpus-transforms FILE read pdfgraph2csv's test PDFs (FILE: tests/run_tests.sh) as they are
                               and after each transform, and report what changed (OUT/transforms)
      --csv-every N            check the CSV files of one case in N, by its id (default 10; 0: none)
      --dry-run                generate the cases and print their counts; draw nothing
      --export-case ID[,ID]    write these cases of OUT as regression cases of pdfgraph2csv, in
                               OUT/export: the PDF, the output now and its lines of cases.txt
      -h, --help               show this help
      --invariance-every N     read one case in N again after each post-processor this machine has,
                               and three times over with -j 1 and -j 2 (default 10; 0: none)
      -j, --jobs N             cases at once (default: half the processors)
      --keep all|failed|none   files kept: all; failed (default: a passed case keeps only
                               its result.json, a failed one everything); none (as failed,
                               and no case keeps its PDF)
      --list [routes|dims|kinds|constraints|transforms]
      --match-rules RULES      draw PDFs until each of these rules of pdfgraph2csv is matched
                               (a file, one a line, or names with commas), for --budget minutes
                               (default 60): see match_rules.sh
      --max-cases N            the first N cases only
      --max-changed N          settings off their defaults in a random or pairwise case, at most
                               (default 6; 0: any number, as before 2026-12-28)
      --max-memory MB          address-space limit of pdfgraph2csv (default 2000)
      --model-every N          read one case in N again with pdfgraph2csv's own checks of its
                               records on (default 20; 0: none)
      --n N                    random (and ordinary) cases (default 500)
      --only-case ID[,ID]      run these cases (made again from the seed if not in OUT); an ID
                               may be a case.json, or a bundle's case directory, drawn as it is
      --only-dims EXPR         restrict factors, e.g. 'kind=box,vio;tx=outlined'
                               (route=... too; --list dims shows the factors)
      -o, --out DIR            working directory (default ./pdf-stress-out)
      --p2c-timeout S          limit of pdfgraph2csv on one PDF (default 120)
      --pdfgraph2csv CMD       pdfgraph2csv.py (default: found beside this script, as
                               pdf-habits.sh finds it)
      --post LIST|none|cycle   post-processors applied: pdftocairo, qpdf, objstm, gs, mutool
                               (default cycle: the cases choose)
      --producers none|shipped|both|FILE
                               producer profiles pdfgraph2csv uses (default shipped; both:
                               also run with none, to separate reading from profile effects)
      --progress               a line per case as it finishes
      --recompare DIR          compare again, with this comparer, the readings a bundle (or its
                               .tar.gz, or an OUT) holds; nothing drawn or read (DIR/recompare.tsv)
      --report-only            only remake the reports and bundle from OUT
      --rerun-failed           run only the cases that failed in OUT
      --resume                 skip cases whose result is already in OUT
      --routes LIST            routes or tool families to use (default: every route found);
                               the ROUTE arguments add to it
      --scenarios NAMES        of the corpus set, the scenarios whose names begin so (scenarios.py)
      --seed N                 generator seed (default 1)
      --selftest               check the comparer with faults injected (no plotting tools)
      --set LIST               corpus,pairwise,random,ordinary,smoke,onefactor,all (default
                               corpus,pairwise; ordinary: one to three settings changed, as
                               published graphs have them, --n of them;
                               onefactor: each setting's values alone on a few routes; all: the first three)
      --shrink                 make each failure signature's smallest example smaller
      --shrink-method M        ddmin (default: delta debugging) or linear (one setting at a time)
      --shrink-seconds S       time limit of shrinking each signature (default 300; 0: none)
      --shrink-steps N         cases drawn per signature when shrinking (default 30)
      --skip-dims EXPR         exclude values, in the form of --only-dims
      --smaller                draw again with fewer points the bundled examples whose PDFs are
                               over 0.5 MB, and bundle those
      --timeout S              limit of each drawing step (default 300)
      --tol-frac F             axis tolerance, a fraction of each axis's span (default 0.005)
      --transforms LIST        with --corpus-transforms: the transforms (default: all this
                               machine has; --list transforms)
      --variants N             after the run (and --shrink), draw the N largest error signatures'
                               one-setting variants: each setting off its default put back alone, and
                               the route swapped for matplotlib/pdf; records which settings each
                               failure needs, and bundles the variants (0: none)

Exit status: 0 no errors found; 1 errors found; 2 usage error; 3 no route
available; 4 pdfgraph2csv not found or not runnable.

These options widen the selection, in rough order of effect:

* `--set all` (or `--set corpus,pairwise,random`): adds random cases on top of the two fixed sets.
* `--max-changed N`: how many settings a random or pairwise case may have off their defaults (default 6). In seed 24, cases with 4 to 6 changes failed 2 % of the time and cases with 13 or more 77 %: drawings nobody publishes. Capped at 6, the pairwise set needs about twice as many cases for the same pairs. `--max-changed 0` lifts the cap.
* `--scenarios NAMES`: of the corpus set, only the scenarios whose names begin so (`--scenarios page-,symlog`).
* `--n N`: how many random cases (default 500). Try 2,000 or more for a long run, and raise `--budget` to suit.
* `--seed N`: each seed gives different random cases, different tie-breaks in the pairwise array, and different data and post-processor choices. Seeds 1, 2 and 3 each found different failures, so a new seed (4, 5, …) on every run is the cheapest way to see new cases.
* `--routes LIST` / ROUTE arguments: the default already uses every route whose tools are installed. Installing more tools on Mint widens it most. The 2026-12-15 routes need asymptote, plotutils, grace, python3-pyx, texlive-pstricks, veusz, grap and groff, pygal, svglite, tikzDevice and lattice; the handoff has the full list. `--list routes` shows which routes this machine has.
* `--only-dims EXPR`: aim a run at one area, for example:
   * `--only-dims 'kind=box,vio,boxen'` (box-like charts)
   * `--only-dims 'tx=outlined'` (outlined text)
   * `--only-dims 'scale=date,log;side=twin'` (date and log scales, twin axes)
With `--set random`, every case then falls inside that area. `--list dims` shows every factor and its values.
* `--skip-dims EXPR`: the reverse. Leave out values that fail for a reason already known (for example `route=pstricks/dvips`), so the budget goes on finding new problems.
* `--post cycle` (the default) already varies the post-processors (pdftocairo, qpdf, objstm, gs, mutool). `--post gs` or `--post mutool` forces one on every case.
* `--producers both`: runs every case a second time without producer profiles. This isn't new drawings, but it shows which failures come from a profile rather than from reading.

For a wide overnight run:

```
pdf-stress/pdf-stress.sh --set all --n 3000 --seed 4 --budget 480 --shrink -o ~/ps-seed4
```

Next time, `--baseline ~/ps-seed4` with a new seed marks what is new and what has been fixed. One thing to expect: the shrinker gives each distinct failure one small example, so a wider run gives a larger bundle with more distinct failures, not more copies of the same one.

## PDFs for rules nothing matches

`match_rules.sh` tries to draw PDFs that match given rules of pdfgraph2csv,
by default those `tests/rule_counts.sh` found nothing to match:

    tests/rule_counts.sh ~/pdfs                 # writes rule-counts/unmatched.txt
    pdf-stress/match_rules.sh --budget 240      # reads it; the PDFs go to matched-rules/matched/RULE/

For each rule it draws the special drawings made for it, the case of
seeds 20 and 21 known to have matched it, cases of the settings its
description suggests, then changes to the cases that ran most of the
rule's lines, and random cases. `matches.tsv` says for each PDF whether
its output needs the rule: only then can it be a test of it.

## Files

| File | What it is |
|---|---|
| `pdf-stress.sh` | the command to run: three lines of sh that run `pdf-stress.py` with python3 |
| `pdf-stress.py` | the launcher: sets the environment every tool sees, copies `src/` and `from-pdf-habits/` to `OUT/_build/src` (a run keeps the code it started with), finds pdfgraph2csv, runs `stress.py` there |
| `sync.py` | keeps the copies current: `from-pdf-habits/` from `../pdf-habits/pdf-habits.sh`, and this README's Options from `--help`; `--check` (in the test suite) says what is out of date |
| `from-pdf-habits/run_p2c.py`, `extract.py` | pdf-habits.sh's programs, copied unchanged by `sync.py` (not edited here) |
| `src/stress.py` | the run: the options and `--help` (argparse), making cases, drawing, post-processing, running pdfgraph2csv, comparing, shrinking, `--list`, `--selftest` |
| `src/envinfo.py` | `env.json` (pdf-habits.sh's format): the machine, Python, pdfgraph2csv's version, each tool's version |
| `src/dims.py` | the factors (SPEC.md section 3), the routes and what each draws, the constraints (section 4.2), finding the tools |
| `src/scenarios.py` | the corpus scenarios: about 160 settings, each named after the corpus PDF whose problem it generalises |
| `src/generate.py` | the case sets: corpus, pairwise (a greedy covering array), random, smoke, onefactor (each setting's values alone on a few routes) |
| `src/cases.py` | one case from its factors: the data drawn and the truth in pdfgraph2csv's output terms (section 6) |
| `src/post.py` | SVG and PostScript conversion, outlined text, text without ToUnicode, the LaTeX page context, rotation and scale, the post-processors |
| `src/lattice_rules.py` | which panels are one graph: the user's rules, as `../README.md` has them, each with a drawing `--selftest` tries |
| `src/compare.py` | the comparison (section 7): graphs and rows matched, tolerances, difference classes, legend keys, known limits |
| `src/outputs.py` | the other outputs (section 7.6): CSV files, meta file, graph numbering |
| `src/invariance.py` | the checks that need no truth (section 7.7): a case read again after the post-processors and with `-j 1` and `-j 2`, the readings compared |
| `src/transforms.py` | changes that keep the picture, and `--corpus-transforms` (section 7.8) |
| `src/habits.py` | producer habits put in by rewriting content streams (section 3.11, factor `habit`) |
| `src/variants.py` | `--variants` (one-setting variants of a signature's case) and `--smaller` (large examples drawn with fewer points) |
| `match_rules.sh`, `src/match_rules.py` | PDFs for rules nothing matches (`--match-rules`) |
| `src/rule_drawings.py`, `src/rule_hints.py` | the drawings made for single rules; the settings likely to match a rule |
| `src/recompare.py` | `--recompare`: the comparison run again on the readings a bundle or OUT holds |
| `src/report.py` | results.tsv, coverage.tsv, findings.jsonl (signatures by cause), route outliers, report.txt, report.json, the bundle (section 9) |
| `src/measure.py` | runs pdfgraph2csv and writes down the most memory it held (its JSON says so too, but there is none for a page with no graph) |
| `src/render_*.py`, `src/render_*.R` | one renderer per tool family (`render_tools.py`: the tools given a small source file of their own - Asymptote, plotutils, Grace, PyX, PSTricks, Veusz, grap, pygal) |

## Routes

matplotlib (pdf, pgf with pdfLaTeX, LuaLaTeX and XeLaTeX, cairo, SVG through
rsvg-convert, Inkscape and wkhtmltopdf), seaborn, ggplot2 (cairo_pdf, pdf,
svg), base R (pdf, pdf with dingbats, cairo_pdf, postscript, svg), gnuplot
(pdfcairo, postscript, svg), pgfplots (pdfLaTeX, LuaLaTeX, XeLaTeX), MetaPost
(graph.mp), reportlab, Excel and PowerPoint charts drawn by LibreOffice,
hand-written SVG (rsvg-convert, Inkscape, wkhtmltopdf), plotly, bokeh and
Octave (qt, under xvfb-run when there is no display, and gnuplot).  A route
whose program is missing is skipped; `--list routes` says which.

Added 2026-12-15 for the chart tools that Linux Mint 22 (Ubuntu 24.04)
packages: matplotlib's PostScript backend (then Ghostscript); ggplot2 and
base R through svglite (then rsvg-convert) and tikzDevice (then pdfLaTeX);
R's lattice (`render_lattice.R`); gnuplot's cairolatex terminal (then
pdfLaTeX; its font size is a LaTeX class option, so font=6 is unsupported:
no class size under 8 pt); Octave's fltk toolkit (under xvfb-run); and, one renderer each in
`src/render_tools.py`: Asymptote (asy -f pdf), GNU plotutils' graph
(PostScript, SVG), Grace (gracebat, EPS then Ghostscript), PyX, PSTricks
(pst-plot through latex and dvips), Veusz (`--export`, Qt offscreen), grap
through groff, and pygal (SVG).  These last draw the plain cases - one plot
a page, a frame, ticks out, no legend, grid or overlays, solid lines, lin
or log scales - of scatter, line, line-with-marker and (most) bar charts;
the generator keeps them to these (`dims.ROUTE_CANNOT`, which can name one
route as well as a family).  Their apt packages: `asymptote plotutils grace
python3-pyx texlive-pstricks veusz grap groff python3-pygal r-cran-svglite
r-cran-tikzdevice r-cran-lattice` (with `xvfb` for Octave's fltk).
PSTricks' dots come out as a Type 3 font after Ghostscript, as they do from
any dvips route.

## Notes

* The truth of a statistic is the tool's own: base R's boxplot.stats (Tukey
  hinges), type 7 quantiles with whiskers at the furthest value within 1.5
  IQR for the others, seaborn's letter values (k_depth "tukey").  pgfplots
  and plotly boxes are drawn from these statistics ("prepared"), since their
  own quantile methods differ.
* Multi-panel ggplot2 cases are facet grids with strips P1, P2, ...; a grid
  that pdfgraph2csv reads as one graph is split by the strip names
  (x_top_coord) before it is compared.
* A bar written as its range from its foot ("0,2.7") is taken as the bar of
  its top; a duplicate point may come back once or twice; points clipped by
  the plot, outliers of letter-value plots and line vertices with no drawn
  neighbour are optional.
* Disk space: a case that passes keeps only its `result.json` (factors,
  route, set, status, times - all the reports, `--resume` and `--baseline`
  need); its PDFs, the drawing tool's files, pdfgraph2csv's output and the
  logs are deleted, unless `--keep all`.  A failed case keeps everything
  (the bundle and `--shrink` use it); `--keep none` also deletes its PDF.
* The truth check (SPEC.md section 10) measures simple scatter plots with
  pdf-habits.sh's extract.py and fits the marker centres to the truth (a
  marker filled and stroked in two paints at one place counts once).
* A drawing with nothing to read - an empty page, painted paths all within
  2 pt, or pictures only - is a render failure ("drawn as an empty page",
  "drawn as a picture"), not a finding: LibreOffice printed Excel chart
  sheets so, and R's svg device made a heat map one image (the user's
  bundle of 2026-12-15).  Excel charts are drawn on a worksheet of their
  own, their lines straight; LibreOffice draws no open Excel markers
  (unsupported).
* Text: matplotlib's SVG keeps its text as text (svg.fonttype none); R's
  svg device writes every glyph as a path, so the base-r/svg and
  ggplot2/svg routes are compared as outlined text (names written #n
  accepted).  Hand-written SVG sets its labels on a baseline 0.35 of a
  size under their level (rsvg-convert ignores dominant-baseline).
  pgfplots histograms put their labels on the bin edges.  Multi-line
  category names are compared with their lines joined by spaces; numbers
  that name categories may come back as numbers, within 1% of the names'
  smallest gap (2013.00001 for "2013": seed 6, where names=numeric passed
  16%).  Date axes are drawn with their ticks on the first of a month
  (matplotlib's MonthLocator; pgfplots `xtick=`), or with whole dates
  when the data span under two months (three month starts for pgfplots):
  the tools' own ticks fell days apart under month labels, each month
  written several times.
* Python packages are found and their versions reported with `-I`, as the
  renderers run (a matplotlib in the user's site-packages was reported
  while Linux Mint's 3.6 drew); box plots use `labels` before matplotlib
  3.9.  Base R draws every category name (`gap.axis = -1`).  MetaPost marks
  are centred on their points (graph.mp sets a picture's origin there), and
  a failing mpost or pdflatex step says why.  A render failure names the
  script, not `-I`.
* Signatures group failures by cause (SPEC.md sections 7.5 and 9.3; they
  were grouped by class and kind before 2026-12-15).  pdfgraph2csv runs with `--json --internal`,
  `PDFPOINTS_PROVENANCE=1` and `PDFPOINTS_WHY=case.why`, which record the
  step that made each graph, axis and row, and the chart step that
  finished each graph; the output is the same as without them (the 151
  cases of the seed 5 bundle re-read both ways, about 2% slower).  Each
  difference names a `step`: the axis's detector for `AXIS_*` and
  `CATEGORY_NAME` ("axis ticks"), the step that made most of the wrong
  rows for `ROW_EXTRA` and `SYMBOL` ("rows find_symbols"), else the chart
  step that finished the graph ("chart bar_chart"); for `GRAPH_MISSING`,
  "graph none found", "graph without points" or "graph fewer found";
  for `GRAPH_EXTRA`, the step that made the extra graph.  Rows of one
  family both missing and extra are points found but placed wrong: both
  are named "rows moved in x" (the moved points still level with the
  truth in y: the x axis misread), "in y" or "in x and y", and only the
  missing half makes a signature.  A graph with an `AXIS_KIND` error makes
  no signatures of its row differences either (a date axis read as names:
  no row can match).  A signature
  is `CLASS | step | values`, whatever the kind (the values are chosen
  against all cases, `kind` among them; `kinds` counts the kinds); where
  pdfgraph2csv names no step (a crash, a timeout) it is `CLASS | kind |
  values` as before.  The 141 failing cases of the seed 5 bundle, examples of
  153 signatures, fall into 59.  Each signature also counts the
  `checks:` pdfgraph2csv noted on its graphs (numbers written N).
* `KIND_MISREAD` (a difference class, error): a graph with errors
  finished by a chart step that does not read its kind (compare.py's
  `KIND_FINISH`: a scatter plot by bar_chart, a step line by bar_chart,
  a letter-value plot by marker_chart).  That graph's other differences
  follow from it and make no signatures of their own.  Heat maps, whose
  tiles no chart step makes, are not judged.
* Route outliers (report.txt and report.json): a route whose failure rate
  with a setting is 30 points over its own overall rate and 40 points over
  the other routes' with the setting, in 3 cases or more - a drawing
  tool's habit or a drawing fault rather than the chart.  On seed 5: 9,
  pgfplots box plots first (7 of 8 failing on both LaTeX engines, 44%
  elsewhere).
* findings.jsonl lists every case of each signature (`cases`).
* Checks that need no truth (SPEC.md sections 3.11, 7.7 and 7.8): one case
  in `--invariance-every` is read again after each post-processor this
  machine has and three times over with `-j 1` and `-j 2` (`PP_CHANGED`,
  `JOBS_CHANGED`); the factor `habit` puts in a producer's habit by
  rewriting the content streams; `--corpus-transforms tests/run_tests.sh`
  reads pdfgraph2csv's own test PDFs before and after each post-processor,
  page change and habit.  First runs (2026-12-16): `-j` changed nothing;
  qpdf and object streams changed only a label font written as a PDF
  object number (fixed in pdfgraph2csv); pdftocairo lost every graph of
  two cases and changed kinds and rows of others; on the first 25 corpus
  entries the habits changed readings without changing the picture -
  outlined strokes read as other kinds (lines as scatter, a box plot as
  scatter), split paths and dashes adding or losing rows, markers in forms
  losing graphs, a redundant clip changing a legend.  Seed 9's
  post-processed cases fail 73-78% against 18% without one, which these
  checks separate from the cases' own settings.
* The comparer and truth check more than data values (SPEC.md sections 6,
  7.4 and 7.6): legend keys (`LEGEND_KEY`, counted, not named); one truth
  row per drawn point, duplicates matched exactly (a producer drawing them
  once, by pdfgraph2csv's warning, and repeated line vertices are known
  limits); `known_limits` with ids, each one relied on reported as an
  `EXPECTED_LIMIT` with its count; the CSV files of one case in
  `--csv-every` (`CSV_FILE`, `COLUMN_NAME`, `COLUMN_MISPLACED`,
  `CSV_VALUE`); the meta file (`META`); graph numbers from 1 in reading
  order (`GRAPH_NUMBERING`).  First run (60 cases here): the CSV and
  numbering checks found no fault of the CSV writer; real findings were
  data points beside a legend taken as keys (473e35ace729), a legend not
  found, a grid's top panel numbered last (acba81565a72), panel titles
  inside the frame missing from the meta file, and duplicated markers
  reported once by matplotlib routes (31 of 54 duplicated scatter points),
  against the rule that every point is output.
* Lattices (2026-12-16): the factor `scales` (family pn: `free`, `fixed`)
  draws a case's panels on scales of their own or on shared ones
  (ggplot2's facet_wrap scales, matplotlib's sharex and sharey).  The
  truth says whether the panels should be one graph, by the user's rules
  (`src/lattice_rules.py`; "neither" where they do not say),
  and the comparer reports `LATTICE_APART` (expected one
  graph, read as several) and `LATTICE_JOINED` (expected apart, read as
  one).  A lattice read as one graph is taken once, though its JSON holds
  a record a panel.  Scenarios `lattice-*`; first run here (56 cases, no
  R): 52 passed, the 4 failures not about grouping.
* Hidden error bars (seed 12): a bar is hidden under its marker when its
  longer arm ends within half the marker's size and 0.5 pt more (its
  outline), on a log axis too; one arm so hidden may read at the marker's
  centre while the other is read.
* Seed 14 (2026-12-17): the checks that need no truth compare nothing
  when neither reading gave output (a JOBS_CHANGED of "no output" against
  "no output" - the page three times over at 5000 points past the time
  limit - shrunk for 786 s); after a post-processor that draws the page
  again, a column of one value is judged within 0.2% of the value's size
  (a bar at 71 moved 0.0002 by Ghostscript was a PP_CHANGED), and a name
  that comes back numbered (#1: its text turned into outlines) is the
  same name.  matplotlib draws every vertex (`path.simplify` off: 5000
  points were drawn as 3548), and hand-written SVG leaves room left of
  horizontal bars for long names (41 characters ran off the page).
* Self-checks: every case keeps the checks pdfgraph2csv raised on its
  graphs (the why lines' `checks:`; the JSON's `checks` holds every
  graph's measures, not alarms) in result.json, passed ones too;
  report.txt gives the failing cases with no check (`SELF_CHECK_MISSED`)
  and each check's share of passing cases (`SELF_CHECK_FALSE`).  First
  run (60 cases here): 31 of 49 failing cases had no check.
* The bundle holds each signature's smallest (or shrunk) case and two
  more examples of each of the ten largest error signatures, each with
  its `case.why`.  `--only-case cases/ID` (or a case.json) draws a bundle
  case again as it is, a shrunk one too.
* Shrinking (`--shrink`, SPEC.md section 9.3): first every setting that
  differs from its default is reset at once; then only the settings the
  signature names are kept (one step: the 37 signatures of the seed 3
  Mint run that reached the step limit still had 8 settings, each step
  5 to 8 s on the LaTeX routes); then the data size goes
  down by a binary chop over 3, 7, 25, 200 to the smallest size that
  still fails; then the settings left are cut by delta debugging (halves,
  quarters, ... each part tried kept alone and reset alone; the
  slow-to-draw settings - post-processing, page context, text form,
  rotation, page scale, layout, overlay - placed so that they are reset
  first). `--shrink-method linear` resets them one at a time instead.
  A TIMEOUT is shrunk by the data size alone (the binary chop over 3, 7,
  25, 200), every setting kept: each step that still times out costs the
  whole `--p2c-timeout`, and slowness grows with the points.
  A smaller case must fail with the signature's class at its step (where
  it names one): failing at another step is another cause.
  Signatures are shrunk `--jobs` at a time; a case two of them reach is
  drawn once. `--shrink-steps` caps the cases drawn per signature
  (checked before each); each finding records `shrink_steps` and
  `shrink_s`. Measured on 40 pairwise signatures (about 16 settings off
  their defaults each): steps about the same as one at a time (failures
  hang on 3 to 5 settings), 40% less drawing time, smaller minimal cases.
* The ordinary set (2026-12-26): every setting at its default but one to
  three, the ones the corpus PDFs change most often drawn most often.  First run (seed 41, 119 cases,
  four routes): 113 passed; its failures and wrong descriptions gave three
  rules (stress-classic-facets, stress-right-axis-open-box and
  stress-title-over-y-axis in tests/cases.txt).
* `--model-every N` runs pdfgraph2csv's own check of its page model
  (PDFPOINTS_CHECK_MODEL) on one case in N (`MODEL_CHECK`); a reading
  over 10 s and 5 s more for each thousand marks is a warning (`SLOW`);
  `--export-case ID` writes a kept case's PDF, CSV, meta file and its
  lines for tests/cases.txt to OUT/export.
* Added 2026-12-28, from seed 24:
  - report.txt starts with the failures by number of settings changed, the
    fewest first, and lists the signatures by their simplest case;
    results.tsv has the number as `changed`.
  - `MEMORY_HIGH`, a warning as `SLOW` is: over 250 MB and 50 MB more for
    each thousand marks.  (The figures of earlier bundles are wrong: they
    were the peak of the program that had started pdfgraph2csv.)
  - Pages with no graph (kinds `pflow`, `pclip`, `pscan`, `pfont`, route
    `page/pdf`): a flow chart, clip art cut into slices, a scanned table,
    text in a font that names 65,536 codes.  Right is "No vector graphics
    found"; `SLOW` and `MEMORY_HIGH` are errors there.
  - The lattice rules are in one module (`src/lattice_rules.py`).
    `--recompare` judges stored cases by the rules as they are now.
  - `STALE_READING`: `--recompare` finds a post-processed copy read
    otherwise than the case, but by another version of pdfgraph2csv.  It
    is no failure; read the copy again.  Each stored reading names the
    version that made it (`extractor.made_from`).
  - New settings: `scale=symlog` (from 0 up), `ticks=two-labels` (a log axis
    with two labels and bare minor ticks), `overlay=title-same` (one title
    on every panel), `habit=split-words`; and scenarios for these, a single
    category on grid lines alone, slanted dates under two y scales, one note
    in every plot, and titles between the rows of a grid.
* ruff runs with the repository's settings except UP031: the embedded
  programs keep pdf-habits.sh's %-formatting (pdf-stress/ruff.toml).
