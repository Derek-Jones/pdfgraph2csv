#!/usr/bin/env bash
# pdf-habits.sh: report the habits of each PDF creation tool on this computer:
# how accurately it writes the data points of a graph, which points it drops
# or draws twice, and what identifies it.  Probe PDFs with known data are made
# by every tool found (through make-test-pdfs.sh, embedded below), measured
# by an independent extractor (pikepdf) and read by pdfgraph2csv in its habit
# mode (--habits); the known data, the measurements and pdfgraph2csv's
# reading are compared.  Runs on Linux and macOS (bash 3.2 or later).
#
# Usage: pdf-habits.sh [options] [TOOL ...]
#   TOOL ...              tools to probe, by step name (see --list), or "all"
#                         (the default): the same as --only
#   -o, --out DIR         working directory (default: ./pdf-habits-out)
#   --keep                keep the probe PDFs (default: removed after the
#                         analysis; measurements and reports are kept)
#   --format human|json   also print that report on standard output (default:
#                         none printed); both are always written to
#                         DIR/report.txt and DIR/report.json
#   --config-out FILE     the producer configuration (default:
#                         DIR/pdf-habits.json): what pdfgraph2csv reads
#                         (producers/profiles.py).  Everything else measured
#                         goes to FILE-details.json beside it (FILE without
#                         .json), which pdfgraph2csv does not read
#   --merge FILE          merge into this configuration: only the producers
#                         probed in this run are replaced, and only for this
#                         machine; entries of other machines are kept.  The
#                         result goes to --config-out, else back to FILE.  A
#                         configuration of an earlier revision (one file) is
#                         read too
#   --convert FILE        rewrite the configuration FILE (any revision) as
#                         this version writes it, with its details file, to
#                         --config-out or in place; nothing is measured
#   --pdfgraph2csv CMD    pdfgraph2csv to run (default: pdfgraph2csv.py beside
#                         this script or in its parent directory, then on
#                         PATH); its version is stored with the results.
#                         "none": measure only
#   --post                also post-process every probe PDF (pdftocairo,
#                         qpdf, pikepdf, ghostscript, mutool: those found);
#                         the default
#   --no-post             do not post-process the probe PDFs
#   --embed               also embed every probe PDF in another (pdfLaTeX
#                         \includegraphics, pikepdf form overlay)
#   --only LIST           only these steps (comma separated; see --list)
#   --skip LIST           leave these steps out
#   --jobs N              measurements run N at a time (default: half the
#                         processors, rounded up)
#   --timeout SECONDS     limit of one tool run, one measurement and one
#                         pdfgraph2csv run (default 900)
#   --analyse DIR         analyse the PDFs already in DIR (an earlier -o DIR
#                         kept with --keep, or the measurements of one); no
#                         new PDFs are made.  pdfgraph2csv is run again on
#                         the PDFs kept when its version differs from the
#                         one that made DIR/p2c (the report says when results
#                         are stale because the PDFs are gone)
#   --rerun-pdfgraph2csv  with --analyse: run pdfgraph2csv again on every PDF
#                         kept, whatever its version
#   --maker FILE          make-test-pdfs.sh to use in place of the embedded one
#   --no-nan              leave out the missing-value probe set
#   --no-kinds            leave out the line and bar probe set
#   --no-ticks            leave out the tick probe set (axes with given ticks,
#                         with and without tick marks, turned labels)
#   --palettes LIST       palettes the probes are drawn in: tab10 (always) and
#                         default (each tool's own default colours, a second
#                         set: the palette evidence of pdfgraph2csv's
#                         guess_tool is judged on it); default: tab10
#   --no-loop             do not run pdfgraph2csv again with the configuration
#                         just written (the loop check)
#   --list                list the steps, what each needs and whether it is
#                         found here
#   -h, --help
#
# Output: DIR/report.txt, DIR/report.json (with the routes grouped by the
# producer string they leave: producer_summary), the configuration, its
# details file and their JSON schemas (pdf-habits.schema.json and
# pdf-habits-details.schema.json beside them), DIR/env.json (machine, OS, tool
# versions, pdfgraph2csv version), DIR/catalog.tsv, DIR/measure/*.json,
# DIR/p2c/*.habits.json (pdfgraph2csv with --producers none),
# DIR/p2c-loop/*.habits.json (with the configuration written), DIR/probes
# (the probe data and truth.json), DIR/logs.  A missing program never stops
# the run: its step is recorded as skipped, and listed as not measured in the
# configuration.  Untrusted files are read by Python run with -I.

if [ -z "${BASH_VERSION:-}" ]; then echo "run with bash" >&2; exit 2; fi
set -o pipefail
export LC_ALL=C LANG=C
export SOURCE_DATE_EPOCH=1767225600          # 2026-01-01: no run dates in the PDFs
export FORCE_SOURCE_DATE=1
export PYTHONHASHSEED=0
export MPLBACKEND=pdf

SCRIPT_DIR=$(cd "$(dirname "$0")" && pwd)
OUT="./pdf-habits-out"; KEEP=0; FORMAT=""; CONFIG_OUT=""; MERGE=""; P2C=""
POST=1; EMBED=0; ONLY=""; SKIP=""; JOBS=""; TIMEOUT=900; ANALYSE=""; MAKER=""
NO_NAN=0; DO_LIST=0; NO_KINDS=0; NO_TICKS=0; PALETTES="tab10"; NO_LOOP=0; RERUN_P2C=0; CONVERT=""; OUT_SET=0

usage() { sed -n '2,/^$/p' "$0" | sed 's/^# \{0,1\}//'; }
die() { echo "pdf-habits.sh: $*" >&2; exit 2; }

TOOLS_ARGS=""
while [ $# -gt 0 ]; do
  case "$1" in
    -o|--out) OUT="$2"; OUT_SET=1; shift ;;
    --keep) KEEP=1 ;;
    --format) FORMAT="$2"; shift ;;
    --config-out) CONFIG_OUT="$2"; shift ;;
    --merge) MERGE="$2"; shift ;;
    --convert) CONVERT="$2"; shift ;;
    --pdfgraph2csv) P2C="$2"; shift ;;
    --post) POST=1 ;;
    --no-post) POST=0 ;;
    --embed) EMBED=1 ;;
    --only) ONLY="$2"; shift ;;
    --skip) SKIP="$2"; shift ;;
    --jobs|-j) JOBS="$2"; shift ;;
    --timeout) TIMEOUT="$2"; shift ;;
    --analyse|--analyze) ANALYSE="$2"; shift ;;
    --maker) MAKER="$2"; shift ;;
    --no-nan) NO_NAN=1 ;;
    --no-kinds) NO_KINDS=1 ;;
    --no-ticks) NO_TICKS=1 ;;
    --palettes) PALETTES="$2"; shift ;;
    --no-loop) NO_LOOP=1 ;;
    --rerun-pdfgraph2csv) RERUN_P2C=1 ;;
    --list) DO_LIST=1 ;;
    -h|--help) usage; exit 0 ;;
    -*) die "unknown option $1 (see --help)" ;;
    *) TOOLS_ARGS="$TOOLS_ARGS,$1" ;;
  esac
  shift
done
case "$FORMAT" in ""|human|json) ;; *) die "--format must be human or json" ;; esac
if [ -n "$CONVERT" ]; then
  [ -f "$CONVERT" ] || die "no configuration $CONVERT"
  # (only the helpers are written: to a scratch directory unless -o is given)
  if [ "$OUT_SET" = 0 ]; then
    OUT=$(mktemp -d "${TMPDIR:-/tmp}/pdf-habits-convert.XXXXXX") || die "no scratch directory"
    trap 'rm -rf "$OUT"' EXIT
  fi
fi
for p in $(echo "$PALETTES" | tr ',' ' '); do
  case "$p" in tab10|default) ;; *) die "--palettes: tab10 or default, not $p" ;; esac
done
case "$TIMEOUT" in ''|*[!0-9]*) die "--timeout must be a whole number of seconds" ;; esac
if [ -n "$TOOLS_ARGS" ]; then
  TOOLS_ARGS=${TOOLS_ARGS#,}
  if [ -n "$ONLY" ]; then ONLY="$ONLY,$TOOLS_ARGS"; else ONLY="$TOOLS_ARGS"; fi
fi
case ",$ONLY," in *,all,*) ONLY="" ;; esac
if [ -z "$JOBS" ]; then
  JOBS=$( (getconf _NPROCESSORS_ONLN || sysctl -n hw.ncpu || echo 2) 2>/dev/null | head -n 1)
  case "$JOBS" in ''|*[!0-9]*|0) JOBS=2 ;; esac
  JOBS=$(( (JOBS + 1) / 2 ))          # (half the processors, rounded up)
fi
case "$JOBS" in ''|*[!0-9]*|0) JOBS=2 ;; esac

PY=python3
command -v "$PY" >/dev/null 2>&1 || die "python3 is needed"

# ------------------------------------------------------------------- steps
# make-test-pdfs.sh steps that draw the sigdigits suite, and the steps of
# this script
MAKER_STEPS="matplotlib seaborn ggplot2 base-r gnuplot pgfplots metapost reportlab plotly bokeh vega excel powerpoint libreoffice iwork swiftcharts matlab octave spice raw-svg svg"
OWN_STEPS="direct mpl-scale"
ALL_STEPS="$MAKER_STEPS $OWN_STEPS"

wanted() {   # wanted STEP: in --only (or no --only) and not in --skip
  case ",$SKIP," in *",$1,"*) return 1 ;; esac
  [ -z "$ONLY" ] && return 0
  case ",$ONLY," in *",$1,"*) return 0 ;; esac
  return 1
}
for s in $(echo "$ONLY,$SKIP" | tr ',' ' '); do
  case " $ALL_STEPS " in *" $s "*) ;; *) die "unknown step $s (see --list)" ;; esac
done

have() { command -v "$1" >/dev/null 2>&1; }
pymod() { "$PY" -c "import $1" >/dev/null 2>&1; }

if [ "$DO_LIST" = 1 ]; then
  cat <<'EOF'
step         what it probes (through make-test-pdfs.sh unless marked "own")
matplotlib   pdf backend (plot and scatter), pgf with pdfLaTeX / XeLaTeX / LuaLaTeX,
             cairo, EPS, SVG (converted by the svg step)
seaborn      matplotlib through seaborn
ggplot2      cairo_pdf, pdf, svg, svglite (R)
base-r       pdf, pdf with dingbats, cairo_pdf, postscript, svg (R)
gnuplot      pdfcairo, postscript, svg, tikz, cairolatex
pgfplots     pdfLaTeX, LuaLaTeX, XeLaTeX, LaTeX + dvipdfmx, LaTeX + dvips
metapost     plain MetaPost
reportlab    direct PDF and SVG
plotly       write_image pdf and svg (kaleido or selenium)
bokeh        SVG export (selenium)
vega         Vega-Lite (vl-convert or vega-cli)
excel        Excel XY charts drawn by LibreOffice (macOS: also Microsoft Excel)
powerpoint   PowerPoint XY charts drawn by LibreOffice Impress (macOS: also PowerPoint)
libreoffice  Calc XY charts through UNO
iwork        macOS: Numbers and Keynote
swiftcharts  macOS 13+: Swift Charts
matlab       exportgraphics, print -vector, svg
octave       each graphics toolkit
spice        ngspice hardcopy
raw-svg      hand-written SVG, converted by the svg step
svg          converts the SVGs: rsvg-convert, Chrome, wkhtmltopdf, Inkscape, CairoSVG,
             LibreOffice Draw, raster
direct       (own) the direct PDF writer: known decimals 2, 3, 6 at page scales 1 and
             0.5: checks the analyser
mpl-scale    (own) matplotlib pdf at figure scales 0.5, 1, 2 (dependence on page scale)

--post: pdftocairo, qpdf (--qdf), pikepdf (object streams), ghostscript, mutool
--embed: pdfLaTeX \includegraphics, pikepdf form overlay

Probe sets drawn by every maker step: the marker probes (tab10), the missing-value
probe (unless --no-nan), the line and bar probes (unless --no-kinds; an XY chart of
Excel, PowerPoint or Calc has no bars), and with --palettes default the marker probes
again in each tool's own colours (reportlab, raw SVG, MetaPost, ngspice and Calc through
UNO have none of their own: tab10).
EOF
  echo
  echo "found here:"
  for p in python3 Rscript gnuplot pdflatex xelatex lualatex mpost soffice rsvg-convert \
           wkhtmltopdf inkscape google-chrome chromium chromium-browser matlab octave ngspice \
           pdftocairo qpdf gs mutool; do
    if have "$p"; then printf '  %-16s found\n' "$p"; else printf '  %-16s missing\n' "$p"; fi
  done
  for m in pikepdf matplotlib seaborn reportlab plotly bokeh openpyxl pptx; do
    if pymod "$m"; then printf '  %-16s found\n' "$m"; else printf '  %-16s missing\n' "$m"; fi
  done
  exit 0
fi

# ----------------------------------------------------------------- layout
if [ -n "$ANALYSE" ]; then OUT="$ANALYSE"; fi
mkdir -p "$OUT" || die "cannot create $OUT"
OUT=$(cd "$OUT" && pwd)
SRC="$OUT/_build/src"; LOGS="$OUT/logs"
mkdir -p "$SRC" "$LOGS" "$OUT/measure" "$OUT/p2c" "$OUT/probes"
pymod pikepdf || die "pikepdf is needed (pip3 install pikepdf)"

log() { echo "$*" | tee -a "$LOGS/run.log" >&2; }

# a time limit: timeout (GNU), gtimeout (macOS with coreutils), else perl
run_limited() {
  local secs="$1"; shift
  if have timeout; then timeout "$secs" "$@"
  elif have gtimeout; then gtimeout "$secs" "$@"
  else perl -e 'alarm shift @ARGV; exec @ARGV or die "exec: $!"' "$secs" "$@"
  fi
}

# --------------------------------------------------------------- helpers
# (written out from the copies embedded here)
cat > "$SRC/probes.py" <<'__END_OF_PROBES_PY__'
"""probes.py: the probe data of pdf-habits.sh and the truth it is judged by.

Writes, into the directory given:

    probes.csv       the probe graphs in the significant-digits.csv format of
                     make-test-pdfs.sh (graph, axes, series, x, y, purpose), so
                     every tool draws them through its sigdigits route
    probes-nan.csv   the missing-value probe, apart: a NaN can stop a tool,
                     and must not cost the other probes
    probes-kinds.csv the line and bar probes, apart too (a tool that cannot
                     draw a line or a bar must not cost the marker probes):
                     series named "line:..." are drawn as solid lines
                     without markers, "bar:..." as bars from 0, 0.6 x units
                     wide (make-test-pdfs.sh model.py)
    probes-ticks.csv the tick probes, with one more column, ticks: the values
                     each axis is labelled at, the kind of tick mark, the
                     x labels' rotation and the ticks' width (Probe.ticks_text)
    truth.json       per probe set and graph: the axes, the limits and every
                     point (id, series, x, y, tags, whether it lies inside
                     the limits)

The data come from fixed formulas and random.Random with fixed seeds: every
run writes the same files.  Fewer than 1000 points in all.

Probe graphs (one per page, in this order):

  1 digits     linear 0..1: x then y differs from 0.5 at significant digit
               2..13 (the decimals a tool writes, and the digits it keeps)
  2 large      linear 0..1000 x 0..1000000: 40 points of 7 digits
  3 small      linear -0.001..0.001 x -0.001..0.001: 40 points
  4 log        log 1..1000000 x log 0.001..1000: 40 points
  5 grid       linear 0..1: 300 points of 9 digits (the quantisation step)
  6 few        linear 0..1: 30 of the grid points (dependence on point count)
  7 duplicates linear 0..10: exact duplicates, shrinking near-duplicates,
               points on the limits and at the corners, points outside the
               limits, two series drawn over each other
NaN set:
  1 gaps       linear 0..10: NaN in y, NaN in x, between ordinary points
kinds set (line vertices and bar ends):
  1 lines      linear 0..1: two lines of 25 vertices of 9 significant digits
  2 bars       linear 0..10 x 0..1000: 9 bars at x = 1..9, heights of 7
               significant digits (the bar end: the middle of its top edge)
ticks set (labels given; circles only):
  1 labels     no tick marks: x 0, 200 ... 1200 (one to four digits), y -1000 ... 1000
  2 turned45   as 1, the x labels turned 45 degrees as the tool turns them
  3 turned90   as 1, turned 90 degrees
  4 years      no tick marks: x 2001 ... 2010 on 2000.5 .. 2010.5
  5 inward     tick marks into the plot
  6 crossing   tick marks 2 pt wide across the axis line
  7 grid       no tick marks, grid lines at the labels
"""
import json
import math
import os
import random
import sys

HEADER = "graph,axes,series,x,y,purpose"
TICKS_HEADER = HEADER + ",ticks"      # the tick probes (Probe.ticks), read by make-test-pdfs.sh model.py


def num(v):
    return repr(float(v))


class Probe:
    def __init__(self, no, name, axes, xlim, ylim, logx=False, logy=False):
        self.no, self.name, self.axes = no, name, axes
        self.xlim, self.ylim, self.logx, self.logy = xlim, ylim, logx, logy
        self.points = []
        self.ticks = None         # the tick probes: dict(x, y: values, marks, rotation, width)

    def ticks_text(self):
        """The tick probe's axes in one CSV cell: "x=0;200|y=0;1|marks=none|rotation=45|width=0.8"."""
        return "|".join("%s=%s" % (k, ";".join("%.10g" % v for v in t) if isinstance(t, (list, tuple)) else t)
                        for k, t in self.ticks.items())

    def add(self, series, x, y, purpose, *tags):
        self.points.append(dict(id="g%d-%d" % (self.no, len(self.points) + 1), series=series,
                                x=x, y=y, purpose=purpose, tags=list(tags)))

    def inside(self, p):
        x, y = p["x"], p["y"]
        if x != x or y != y:
            return False
        return (self.xlim[0] <= x <= self.xlim[1]) and (self.ylim[0] <= y <= self.ylim[1])

    def anchors(self):
        self.add("anchor", self.xlim[0], self.ylim[0], "fixes the lower axis limits", "anchor", "corner")
        self.add("anchor", self.xlim[1], self.ylim[1], "fixes the upper axis limits", "anchor", "corner")

    def csv_lines(self):
        out = []
        for p in self.points:
            x = "nan" if p["x"] != p["x"] else num(p["x"])
            y = "nan" if p["y"] != p["y"] else num(p["y"])
            out.append("%d,%s,%s,%s,%s,%s" % (self.no, self.axes, p["series"], x, y, p["purpose"]) +
                       ("," + self.ticks_text() if self.ticks else ""))
        return out

    def truth(self):
        pts = []
        for p in self.points:
            q = dict(p)
            q["x"] = None if p["x"] != p["x"] else p["x"]
            q["y"] = None if p["y"] != p["y"] else p["y"]
            q["inside"] = self.inside(p)
            pts.append(q)
        return dict(dict(graph=self.no, name=self.name, axes=self.axes, xlim=list(self.xlim),
                         ylim=list(self.ylim), xscale="log" if self.logx else "linear",
                         yscale="log" if self.logy else "linear", points=pts),
                    **({"ticks": self.ticks} if self.ticks else {}))


def sig(v, n):
    return float("%.*g" % (n, v))


def probes():
    P = []
    # 1 digits
    g = Probe(1, "digits", "linear 0..1 x 0..1", (0.0, 1.0), (0.0, 1.0))
    g.anchors()
    for k in range(2, 14):
        g.add("step-y", (k - 1) / 13.0, 0.5 + 10.0 ** -(k - 1),
              "y differs from 0.5 at significant digit %d" % k, "step", "axis=y", "digit=%d" % k)
    for k in range(2, 14):
        g.add("step-x", 0.5 + 10.0 ** -(k - 1), (k - 1) / 13.0,
              "x differs from 0.5 at significant digit %d" % k, "step", "axis=x", "digit=%d" % k)
    g.add("centre", 0.5, 0.5, "the value the steps differ from", "centre")
    P.append(g)
    # 2 large
    r = random.Random(2)
    g = Probe(2, "large", "linear 0..1000 x 0..1000000", (0.0, 1000.0), (0.0, 1e6))
    g.anchors()
    for i in range(40):
        g.add("spread", sig(r.uniform(0, 1000), 7), sig(r.uniform(0, 1e6), 7),
              "random point of 7 significant digits", "magnitude=large")
    P.append(g)
    # 3 small
    r = random.Random(3)
    g = Probe(3, "small", "linear -0.001..0.001 x -0.001..0.001", (-0.001, 0.001), (-0.001, 0.001))
    g.anchors()
    for i in range(40):
        g.add("spread", sig(r.uniform(-0.001, 0.001), 7), sig(r.uniform(-0.001, 0.001), 7),
              "random point of 7 significant digits", "magnitude=small")
    P.append(g)
    # 4 log
    r = random.Random(4)
    g = Probe(4, "log", "log 1..1000000 x log 0.001..1000", (1.0, 1e6), (1e-3, 1e3), True, True)
    g.anchors()
    for i in range(40):
        g.add("spread", sig(10 ** r.uniform(0, 6), 7), sig(10 ** r.uniform(-3, 3), 7),
              "log-uniform point of 7 significant digits", "magnitude=log")
    P.append(g)
    # 5 grid and 6 few
    r = random.Random(5)
    grid = [(sig(r.uniform(0.0, 1.0), 9), sig(r.uniform(0.0, 1.0), 9)) for _ in range(300)]
    g = Probe(5, "grid", "linear 0..1 x 0..1", (0.0, 1.0), (0.0, 1.0))
    g.anchors()
    for x, y in grid:
        g.add("grid", x, y, "uniform point of 9 significant digits", "magnitude=unit", "count=300")
    P.append(g)
    g = Probe(6, "few", "linear 0..1 x 0..1", (0.0, 1.0), (0.0, 1.0))
    g.anchors()
    for x, y in grid[:30]:
        g.add("grid", x, y, "the first 30 points of graph 5", "magnitude=unit", "count=30")
    P.append(g)
    # 7 duplicates
    g = Probe(7, "duplicates", "linear 0..10 x 0..10", (0.0, 10.0), (0.0, 10.0))
    g.anchors()
    for i in range(3):
        g.add("exact", 2.0, 2.0, "three copies of one point", "duplicate=exact", "copies=3")
    g.add("exact", 3.0, 2.0, "two copies of one point", "duplicate=exact", "copies=2")
    g.add("exact", 3.0, 2.0, "two copies of one point", "duplicate=exact", "copies=2")
    for k in range(0, 8):
        d = 10.0 ** -k
        y = 3.0 + 0.8 * k
        g.add("near", 5.0, y, "near-duplicate pair: the first of two points %g apart in x" % d,
              "duplicate=near", "sep=%g" % d)
        g.add("near", 5.0 + d, y, "near-duplicate pair: the second of two points %g apart in x" % d,
              "duplicate=near", "sep=%g" % d)
    for x, y, what in ((0.0, 5.0, "left"), (10.0, 5.0, "right"), (5.0, 0.0, "bottom"), (5.0, 10.0, "top")):
        g.add("limit", x, y, "on the %s limit" % what, "limit=%s" % what)
    g.add("limit", 0.0, 10.0, "at the top left corner", "corner")
    g.add("limit", 10.0, 0.0, "at the bottom right corner", "corner")
    g.add("corner", 10.0, 10.0, "at the top right corner over an anchor of another series",
          "corner", "duplicate=cross-series")
    for x, y, what in ((-0.5, 5.0, "left"), (10.5, 5.0, "right"), (5.0, -0.5, "below"),
                       (5.0, 10.5, "above"), (-5.0, -5.0, "far outside")):
        g.add("outside", x, y, "outside the limits: %s" % what, "outside=%s" % what)
    for x in (7.0, 7.5, 8.0):
        g.add("overlap-a", x, x - 5.0, "drawn under series overlap-b", "overlap")
    for x in (7.0, 7.5, 8.0):
        g.add("overlap-b", x, x - 5.0, "drawn over series overlap-a", "overlap")
    P.append(g)
    nan = []
    g = Probe(1, "gaps", "linear 0..10 x 0..10", (0.0, 10.0), (0.0, 10.0))
    g.anchors()
    nan_val = float("nan")
    for x, y, what in ((1.0, 1.0, "before the gaps"), (2.0, nan_val, "y missing"),
                       (3.0, 3.0, "between the gaps"), (nan_val, 4.0, "x missing"),
                       (5.0, 5.0, "after the gaps"), (6.0, nan_val, "y missing again"),
                       (7.0, 7.0, "last point")):
        g.add("gaps", x, y, "missing-value probe: %s" % what, "nan" if (x != x or y != y) else "ordinary")
    nan.append(g)
    return P, nan, kinds_probes()


def kinds_probes():
    """The line and bar probes: the anchors are markers (the mapping), the
    rest line vertices or bar ends."""
    K = []
    r = random.Random(8)
    g = Probe(1, "lines", "linear 0..1 x 0..1", (0.0, 1.0), (0.0, 1.0))
    g.anchors()
    for name in ("line:a", "line:b"):
        for i in range(25):
            x = sig((i + 0.15 + 0.7 * r.random()) / 25.0, 9)
            y = sig(0.05 + 0.9 * r.random(), 9) if name == "line:a" else \
                sig(0.5 + 0.35 * math.sin(7.0 * x) + 0.05 * (r.random() - 0.5), 9)
            g.add(name, x, y, "line vertex of 9 significant digits", "kind=line", "vertex")
    K.append(g)
    g = Probe(2, "bars", "linear 0..10 x 0..1000", (0.0, 10.0), (0.0, 1000.0))
    g.anchors()
    for i in range(1, 10):
        g.add("bar:a", float(i), sig(50.0 + 900.0 * r.random(), 7),
              "bar end (middle of the top edge), height of 7 significant digits", "kind=bar", "bar")
    K.append(g)
    return K


def ticks_probes():
    """The tick probes: the ticks and labels are given, with and without tick
    marks.  Every point is an anchor's circle (the shape whose centre is not
    in doubt), half of them at the ticks, half between."""
    K = []
    wide = ("0..1200 x -1000..1000", (0.0, 1200.0), (-1000.0, 1000.0), [200.0 * i for i in range(7)],
            [-1000.0, -500.0, 0.0, 500.0, 1000.0])
    years = ("2000.5..2010.5 x 0..1", (2000.5, 2010.5), (0.0, 1.0), [2001.0 + i for i in range(10)],
             [0.0, 0.2, 0.4, 0.6, 0.8, 1.0])
    for name, (axes, xlim, ylim, xt, yt), marks, rotation, width in (
            ("labels", wide, "none", 0, 0.8), ("turned45", wide, "none", 45, 0.8), ("turned90", wide, "none", 90, 0.8),
            ("years", years, "none", 0, 0.8), ("inward", wide, "in", 0, 0.8), ("crossing", wide, "both", 0, 2.0),
            ("grid", wide, "grid", 0, 0.8)):
        g = Probe(len(K) + 1, name, "linear " + axes, xlim, ylim)
        g.ticks = {"x": xt, "y": yt, "marks": marks, "rotation": rotation, "width": width}
        g.anchors()
        for i, x in enumerate(xt[1:5]):
            g.add("anchor", x, yt[1 + i % 3], "at a tick of each axis", "at-tick")
        for i, f in enumerate((0.137, 0.391, 0.644, 0.873)):
            g.add("anchor", sig(xlim[0] + f * (xlim[1] - xlim[0]), 7), sig(ylim[1] - (f - 0.05) * (ylim[1] - ylim[0]), 7),
                  "between the ticks", "between")
        K.append(g)
    return K


def main(out):
    os.makedirs(out, exist_ok=True)
    main_set, nan_set, kinds_set = probes()
    ticks_set = ticks_probes()
    total = 0
    for name, ps in (("probes", main_set), ("probes-nan", nan_set), ("probes-kinds", kinds_set),
                     ("probes-ticks", ticks_set)):
        lines = [TICKS_HEADER if name == "probes-ticks" else HEADER]
        for p in ps:
            lines += p.csv_lines()
            if name != "probes-kinds":
                total += len(p.points)
        with open(os.path.join(out, name + ".csv"), "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(lines) + "\n")
    assert total <= 1000, total
    truth = {"format": "pdf-habits-truth", "version": 1,
             "sets": {"probes": [p.truth() for p in main_set],
                      "probes-nan": [p.truth() for p in nan_set],
                      "probes-kinds": [p.truth() for p in kinds_set],
                      "probes-ticks": [p.truth() for p in ticks_set]}}
    with open(os.path.join(out, "truth.json"), "w", encoding="utf-8") as f:
        json.dump(truth, f, indent=1, sort_keys=True)
        f.write("\n")
    print("probes: %d points in %d graphs; line and bar probes: %d points in %d graphs" % (
        total, len(main_set) + len(nan_set), sum(len(p.points) for p in kinds_set), len(kinds_set)))


if __name__ == "__main__":
    main(sys.argv[1])
__END_OF_PROBES_PY__
cat > "$SRC/extract.py" <<'__END_OF_EXTRACT_PY__'
"""extract.py: the independent measurement of a PDF, for pdf-habits.sh.

A simplified extractor, apart from pdfgraph2csv: pikepdf reads each page's
content (and the forms it draws), keeping the graphics state (CTM, q/Q, cm,
colours, width, cap, join, dash, clip) and records, per page:

  paints   every painted path: its page-space bounding box (of the control
           points: the marker centre is the centre of this box, before any
           stroke width), the paint operator, colours, width, cap, join,
           dash, the shape signature, the number of segments, the operator
           index, whether it came from a form (and the form's resource name),
           the active clip box, the marked-content tags around it, and the
           content-space numbers it was built from (for the decimals and the
           quantisation step)
  strokes  the straight strokes along x or y (axis_strokes): tick marks,
           axis lines, grid lines, each with its place across the stroke
  glyphs   text shown: font, size, page position of each string, the text
           render mode (3: invisible)
  images   image placements
  numbers  per page, the decimals of every number written in the content
           (histogram), trailing zeros, numbers written without a leading 0;
           the decimals apart per kind of operator (path coordinates, the
           translation of a placing cm, text positioning, colours, other);
           and the stream decimals as pdfgraph2csv computes them
           (read/tokenizer.coordinate_decimals: the 95th percentile of the
           decimals in the raw stream, colour operands left out) for the
           page's content and for each form drawn
  vertices for a stroked open path of straight segments (a data line), its
           page-space vertices (at most MAX_VERTS); for a filled
           axis-aligned rectangle (a bar) the flag axis_rect
  features the fingerprint features of the file and the page

Usage: python3 -I extract.py IN.pdf OUT.json
"""
import json
import math
import re
import sys
from collections import Counter
from decimal import Decimal

import pikepdf

ID = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
MAX_VERTS = 600
EXTRACTOR_VERSION = 5     # 5: straight strokes along the axes (ticks, axis lines); 2: decimals per operator kind, pdfgraph2csv's stream decimals, vertices, rectangles; 3: several rectangles in one path; 4: drawing forms (glyph forms, glyphs by Tm or TJ, plus outlines, zero-length strokes, page background, control codes)

# pdfgraph2csv's read/tokenizer.coordinate_decimals, copied: the decimals a
# stream's numbers are written with, as pdfgraph2csv judges them
_P2C_DECIMALS = re.compile(rb"[0-9]\.([0-9]+)|[^0-9]\.([0-9]+)")
_P2C_COLOUR_OPERANDS = re.compile(rb"(?:[+-]?(?:\d+\.?\d*|\.\d+)[ \t\r\n\f]+){1,4}(?:rg|RG|g|G|k|K|scn|SCN|sc|SC)(?![^ \t\r\n\f\[\]<>()/%{}])")
_P2C_SAMPLE, _P2C_SHARE, _P2C_MAX = 2000000, 0.95, 12

OP_KIND = {"m": "path", "l": "path", "c": "path", "v": "path", "y": "path", "re": "path",
           "cm": "cm", "Tm": "text", "Td": "text", "TD": "text", "TL": "text", "Tc": "text",
           "Tw": "text", "Tz": "text", "Ts": "text", "Tf": "text", "TJ": "text", "'": "text", '"': "text",
           "rg": "colour", "RG": "colour", "g": "colour", "G": "colour", "k": "colour", "K": "colour",
           "sc": "colour", "SC": "colour", "scn": "colour", "SCN": "colour"}


def p2c_decimals(data):
    """pdfgraph2csv's coordinate_decimals of raw stream bytes."""
    counts = {}
    data = _P2C_COLOUR_OPERANDS.sub(b" ", data[:_P2C_SAMPLE])
    for m in _P2C_DECIMALS.finditer(data):
        n = len(m.group(1) or m.group(2))
        counts[n] = counts.get(n, 0) + 1
    total = sum(counts.values())
    if not total:
        return 0
    seen = 0
    for n in sorted(counts):
        seen += counts[n]
        if seen >= _P2C_SHARE * total:
            return min(n, _P2C_MAX)
    return min(max(counts), _P2C_MAX)


def stream_bytes(page_dict):
    """The decoded content of a page: its streams joined, as pdfgraph2csv
    joins them."""
    try:
        c = page_dict.get("/Contents")
        if c is None:
            return b""
        if isinstance(c, pikepdf.Array):
            return b"\n".join(s.read_bytes() for s in c)
        return c.read_bytes()
    except Exception:
        return b""


def mul(m, n):
    a, b, c, d, e, f = m
    A, B, C, D, E, F = n
    return (a * A + b * C, a * B + b * D, c * A + d * C, c * B + d * D,
            e * A + f * C + E, e * B + f * D + F)


def apply(m, x, y):
    a, b, c, d, e, f = m
    return (a * x + c * y + e, b * x + d * y + f)


def scale_of(m):
    a, b, c, d, _, _ = m
    return math.sqrt(abs(a * d - b * c)) or 1.0


def fnum(o):
    try:
        return float(o)
    except Exception:
        return 0.0


def decimals_of(o):
    """The decimals written for a number operand (pikepdf keeps reals as
    Decimal, digits as written)."""
    if isinstance(o, Decimal):
        t = o.as_tuple()
        return max(0, -t.exponent) if isinstance(t.exponent, int) else 0
    return 0


def hexcol(vals):
    if vals is None:
        return None
    v = [min(1.0, max(0.0, x)) for x in vals]
    if len(v) == 1:
        v = v * 3
    elif len(v) == 4:
        c, m, y, k = v
        v = [(1 - c) * (1 - k), (1 - m) * (1 - k), (1 - y) * (1 - k)]
    elif len(v) != 3:
        return None
    return "#%02x%02x%02x" % tuple(int(round(x * 255)) for x in v)


class GState:
    __slots__ = ("ctm", "fill", "stroke", "width", "cap", "join", "dash", "clip", "fill_alpha",
                 "stroke_alpha", "font", "size", "render", "fill_cs", "stroke_cs", "cm_dec", "cm_scale",
                 "place")

    def __init__(self):
        self.ctm = ID
        self.fill = [0.0]
        self.stroke = [0.0]
        self.width = 1.0
        self.cap = 0
        self.join = 0
        self.dash = ""
        self.clip = None
        self.fill_alpha = 1.0
        self.stroke_alpha = 1.0
        self.font = ""
        self.size = 0.0
        self.render = 0
        self.fill_cs = "DeviceGray"
        self.stroke_cs = "DeviceGray"
        self.cm_dec = None      # decimals of the last cm's translation, and the scale it is in
        self.cm_scale = 1.0
        self.place = None       # inside a form: (decimals, scale) of where it was placed

    def copy(self):
        g = GState()
        for k in self.__slots__:
            setattr(g, k, getattr(self, k))
        return g


PAINT = {"S": "S", "s": "s", "f": "f", "F": "f", "f*": "f*", "B": "B", "B*": "B*", "b": "b",
         "b*": "b*", "n": "n"}


class Page:
    def __init__(self, page, pno):
        self.pno = pno
        self.page = page
        self.paints = []
        self.glyphs = []
        self.images = []
        self.strokes = []           # straight strokes along the axes (axis_strokes)
        self.strokes_total = 0
        self.dec = Counter()
        self.trailing_zero = 0
        self.no_leading_zero = 0
        self.ops = Counter()
        self.bigrams = Counter()
        self.marked = Counter()
        self.forms = Counter()
        self.gs_names = Counter()
        self.font_res = Counter()
        self.clips = 0
        self.index = 0
        self.depth = 0
        self.dec_kind = {}          # kind of operator -> Counter of decimals
        self.form_p2c = {}          # form name -> pdfgraph2csv's stream decimals
        self.drawing = Counter()    # drawing forms seen (DRAWING_FORMS): name -> times
        try:
            self.mediabox = [fnum(v) for v in page.MediaBox]
        except Exception:
            self.mediabox = None


# drawing forms a producer writes, seen in its PDFs (pdf-stress bundles of
# 2026-12-17 and 2026-12-18; pdfgraph2csv reads each since): name -> what
DRAWING_FORMS = {
    "glyph_forms": "Type 3 glyphs beyond the font's 256 codes drawn as forms named F1-Font-glyph (matplotlib up to 3.6)",
    "glyph_per_tm": "text set one glyph per text matrix (Tm), each glyph placed on its own (LibreOffice's turned text)",
    "tj_single_glyphs": "TJ arrays of single glyphs with moves between (cairo's hinting at small sizes)",
    "plus_outlines": "plus and cross markers drawn as one filled outline of 12 corners (LibreOffice)",
    "zero_length_strokes": "stroked paths of no length, drawn as dots by their caps (R's ticks with tcl = 0)",
    "page_background": "a filled rectangle covering the page (ggplot2's plot background)",
    "control_codes": "text in a simple TrueType font shown with codes below 32: a subset renumbered from 1 "
                     "(LibreOffice); unreadable without its ToUnicode map (control_codes_no_tounicode counts those)",
}
GLYPH_FORM_RE = re.compile(r"^/F\d+-[^-]+-[A-Za-z0-9_.]+$")


def plus_like(vs):
    """Whether 12 corners outline a plus (four x and four y values holding
    2, 4, 4 and 2 corners, the inner two a thin arm about the middle), or
    the same turned 45 degrees (a cross)."""
    if len(vs) != 12:
        return False
    cx = sum(v[0] for v in vs) / 12.0
    cy = sum(v[1] for v in vs) / 12.0
    size = max(max(v[0] for v in vs) - min(v[0] for v in vs), max(v[1] for v in vs) - min(v[1] for v in vs)) or 1.0
    for c, s_ in ((1.0, 0.0), (math.sqrt(0.5), math.sqrt(0.5))):
        q = [((x - cx) * c + (y - cy) * s_, -(x - cx) * s_ + (y - cy) * c) for x, y in vs]
        ok = True
        for k in (0, 1):
            vals = sorted(v[k] for v in q)
            groups = []
            for v in vals:
                if groups and v - groups[-1][-1] <= 0.05 * size:
                    groups[-1].append(v)
                else:
                    groups.append([v])
            m = [sum(g) / len(g) for g in groups]
            if [len(g) for g in groups] != [2, 4, 4, 2] or not m[2] - m[1] < 0.35 * (m[3] - m[0]):
                ok = False
                break
        if ok:
            return True
    return False


TICK_MAX_PT = 15.0       # a tick mark is at most this long
LINE_MIN_PT = 20.0       # an axis line, a frame's side or a grid line: this long or more
LEVEL = 0.0087           # along an axis: within 0.5 degree
MAX_STROKES = 4000       # strokes kept per page


def axis_strokes(path, stroked):
    """The straight strokes of a painted path that run along x or y: tick
    marks, axis lines, grid lines.  Each is [orient, pos, lo, hi, kind]:
    "v" (upright: pos its x, lo..hi its y) or "h" (level: pos its y), pos
    the middle across the stroke; "0" a stroke of no length (pos its x, lo =
    hi its y).  kind "stroke", or "fill" for a thin filled rectangle.  A
    path may hold every tick of an axis (pgfplots, LibreOffice's Excel
    charts), so each subpath is looked at; the sides of an outline count
    from LINE_MIN_PT on (a marker's sides are no ticks)."""
    subs, cur = [], []
    for s, ps in path:
        if s == "re":
            if len(cur) > 1:
                subs.append(cur)
            subs.append(ps + [ps[0]])
            cur = []
        elif s == "m":
            if len(cur) > 1:
                subs.append(cur)
            cur = [ps[0]]
        elif s == "l":
            cur.append(ps[0])
        elif s == "c":
            cur = []
        elif s == "h" and len(cur) > 1:
            cur.append(cur[0])
    if len(cur) > 1:
        subs.append(cur)

    def level(a, b):
        dx, dy = abs(a[0] - b[0]), abs(a[1] - b[1])
        if dx <= LEVEL * dy:
            return ["v", (a[0] + b[0]) / 2, min(a[1], b[1]), max(a[1], b[1])]
        if dy <= LEVEL * dx:
            return ["h", (a[1] + b[1]) / 2, min(a[0], b[0]), max(a[0], b[0])]
        return None

    out = []
    for vs in subs:
        x0, y0, x1, y1 = path_bbox(vs)
        w, h = x1 - x0, y1 - y0
        if stroked:
            if max(w, h) < 1e-6:
                out.append(["0", x0, y0, y0, "stroke"])
            elif min(w, h) <= LEVEL * max(w, h):    # (one line, there and back or in pieces)
                out.append(level((x0, y0), (x1, y1)) + ["stroke"])
            else:
                for a, b in zip(vs, vs[1:]):
                    seg = level(a, b)
                    if seg and seg[3] - seg[2] >= LINE_MIN_PT:
                        out.append(seg + ["stroke"])
        elif len(vs) in (4, 5) and 0 < min(w, h) < max(w, h) / 3.0 and \
                all(level(a, b) for a, b in zip(vs, vs[1:]) if a != b):
            out.append((["v", (x0 + x1) / 2, y0, y1] if h > w else ["h", (y0 + y1) / 2, x0, x1]) + ["fill"])
    return out


def path_bbox(pts):
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return [min(xs), min(ys), max(xs), max(ys)]


def signature(segs, bbox):
    """The shape: the segment operators and the points relative to the box,
    rounded to a tenth of its size (the same marker drawn anywhere at any
    size has the same signature)."""
    w = max(bbox[2] - bbox[0], 1e-9)
    h = max(bbox[3] - bbox[1], 1e-9)
    s = max(w, h)
    out = []
    for op, pts in segs:
        out.append(op + "".join("%d,%d;" % (round((x - bbox[0]) / s * 10), round((y - bbox[1]) / s * 10))
                                for x, y in pts))
    return "|".join(out)


def walk(doc, pg, stream_owner, resources, gs, mc_stack, form_name, raw_text):
    try:
        instrs = pikepdf.parse_content_stream(stream_owner)
    except Exception as e:
        raw_text.append("error: %s" % e)
        return
    stack = []
    path = []          # (op, [page points]) segments
    content_pts = []   # content-space numbers of the path
    path_dec = []
    cur = (0.0, 0.0)
    start = (0.0, 0.0)
    pending_clip = False
    text_m = ID
    line_m = ID
    tl = 0.0
    prev = None
    tm_fresh = False   # a Tm since the last text shown: glyph_per_tm
    tm_run = 0         # single glyphs in a row in this BT, each after a Tm of its own
    for item in instrs:
        if isinstance(item, pikepdf.ContentStreamInlineImage):
            pg.images.append(dict(index=pg.index, inline=True,
                                  box=path_bbox([apply(gs.ctm, x, y) for x, y in ((0, 0), (1, 0), (0, 1), (1, 1))])))
            pg.index += 1
            continue
        operands, op = item.operands, str(item.operator)
        pg.index += 1
        pg.ops[op] += 1
        if prev is not None:
            pg.bigrams[prev + " " + op] += 1
        prev = op
        kind = OP_KIND.get(op, "other")
        kc = pg.dec_kind.setdefault(kind, Counter())
        nums = operands[4:6] if op == "cm" else (operands[0] if op == "TJ" and operands else operands)
        for o in nums:
            if isinstance(o, (Decimal, int)) and not isinstance(o, bool):
                kc[decimals_of(o)] += 1
        for o in operands:
            if isinstance(o, (Decimal, int)) and not isinstance(o, bool):
                if isinstance(o, Decimal):
                    d = decimals_of(o)
                    pg.dec[d] += 1
                    s = str(o)
                    if "." in s and s.endswith("0"):
                        pg.trailing_zero += 1
                    if s.startswith(".") or s.startswith("-."):
                        pg.no_leading_zero += 1
                else:
                    pg.dec[0] += 1
        n = [fnum(o) for o in operands]
        if op == "q":
            stack.append(gs.copy())
        elif op == "Q":
            if stack:
                gs = stack.pop()
        elif op == "cm" and len(n) == 6:
            gs.cm_dec = max(decimals_of(o) for o in operands[4:6])
            gs.cm_scale = scale_of(gs.ctm)
            gs.ctm = mul(tuple(n), gs.ctm)
        elif op == "w" and n:
            gs.width = n[0]
        elif op == "J" and n:
            gs.cap = int(n[0])
        elif op == "j" and n:
            gs.join = int(n[0])
        elif op == "d" and operands:
            try:
                arr = [fnum(v) for v in operands[0]]
            except Exception:
                arr = []
            gs.dash = " ".join("%g" % v for v in arr)
        elif op in ("rg", "g", "k"):
            gs.fill = n
        elif op in ("RG", "G", "K"):
            gs.stroke = n
        elif op in ("sc", "scn"):
            if n and all(isinstance(o, (Decimal, int)) for o in operands):
                gs.fill = n
        elif op in ("SC", "SCN"):
            if n and all(isinstance(o, (Decimal, int)) for o in operands):
                gs.stroke = n
        elif op == "cs" and operands:
            gs.fill_cs = str(operands[0])
        elif op == "CS" and operands:
            gs.stroke_cs = str(operands[0])
        elif op == "gs" and operands:
            name = str(operands[0])
            pg.gs_names[name] += 1
            try:
                eg = resources.ExtGState[name]
                if "/ca" in eg:
                    gs.fill_alpha = float(eg.ca)
                if "/CA" in eg:
                    gs.stroke_alpha = float(eg.CA)
                if "/LW" in eg:
                    gs.width = float(eg.LW)
            except Exception:
                pass
        elif op == "m" and len(n) == 2:
            cur = start = (n[0], n[1])
            path.append(("m", [apply(gs.ctm, *cur)]))
            content_pts.append(cur)
            path_dec += [decimals_of(o) for o in operands]
        elif op == "l" and len(n) == 2:
            cur = (n[0], n[1])
            path.append(("l", [apply(gs.ctm, *cur)]))
            content_pts.append(cur)
            path_dec += [decimals_of(o) for o in operands]
        elif op in ("c", "v", "y"):
            pts = [(n[i], n[i + 1]) for i in range(0, len(n) - 1, 2)]
            if pts:
                cur = pts[-1]
                path.append(("c", [apply(gs.ctm, *p) for p in pts]))
                content_pts += pts
                path_dec += [decimals_of(o) for o in operands]
        elif op == "h":
            path.append(("h", []))
            cur = start
        elif op == "re" and len(n) == 4:
            x, y, w, h = n
            corners = [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
            path.append(("re", [apply(gs.ctm, *p) for p in corners]))
            content_pts += corners
            path_dec += [decimals_of(o) for o in operands]
        elif op in ("W", "W*"):
            pending_clip = True
        elif op in PAINT:
            pts = [p for _, ps in path for p in ps]
            if pending_clip and pts:
                bb = path_bbox(pts)
                gs.clip = bb if gs.clip is None else [max(gs.clip[0], bb[0]), max(gs.clip[1], bb[1]),
                                                     min(gs.clip[2], bb[2]), min(gs.clip[3], bb[3])]
                pg.clips += 1
            if pts and op != "n":
                bb = path_bbox(pts)
                kind = PAINT[op]
                filled = kind in ("f", "f*", "B", "B*", "b", "b*")
                stroked = kind in ("S", "s", "B", "B*", "b", "b*")
                for st in axis_strokes(path, stroked):
                    pg.strokes_total += 1
                    if len(pg.strokes) < MAX_STROKES:
                        pg.strokes.append([st[0]] + [round(v, 9) for v in st[1:4]] +
                                          [round(gs.width * scale_of(gs.ctm), 4) if stroked else None, st[4]])
                segops0 = [s for s, _ in path]
                if stroked and not filled and bb[2] - bb[0] < 1e-6 and bb[3] - bb[1] < 1e-6 and "l" in segops0:
                    pg.drawing["zero_length_strokes"] += 1
                if filled and "c" not in segops0 and segops0.count("m") == 1 and segops0.count("l") in (11, 12):
                    vs = [ps[0] for s, ps in path if s in ("m", "l")]
                    if len(vs) == 13 and abs(vs[0][0] - vs[-1][0]) < 1e-6 and abs(vs[0][1] - vs[-1][1]) < 1e-6:
                        vs = vs[:-1]
                    if plus_like(vs):
                        pg.drawing["plus_outlines"] += 1
                mb = pg.mediabox
                if filled and mb and len(mb) == 4 and (bb[2] - bb[0]) >= 0.98 * abs(mb[2] - mb[0]) and \
                        (bb[3] - bb[1]) >= 0.98 * abs(mb[3] - mb[1]):
                    pg.drawing["page_background"] += 1
                cbb = path_bbox(content_pts) if content_pts else None
                # (the decimals and scale the position was written with: a
                # form's placement for a marker drawn as a form)
                if gs.place is not None:
                    pos_dec, pos_scale = gs.place
                    # (a form whose path is not drawn at its origin: the path's
                    # numbers carry the position too, and a whole-number cm is
                    # no rounding - Inkscape places each marker by
                    # "1 0 0 1 120 340 cm" and draws it at (0.123, -0.456):
                    # its decimals are the path's, not the cm's 0)
                    # (only a whole-number cm: matplotlib places its markers by a
                    # cm of 2 decimals and draws a triangle by its centroid, off
                    # its box's centre - the cm's decimals are its position's)
                    if path_dec and cbb is not None and pos_dec == 0 and max(path_dec) > 0:
                        off = max(abs(cbb[0] + cbb[2]), abs(cbb[1] + cbb[3])) / 2
                        if off > 10.0 ** -max(path_dec):
                            pos_dec, pos_scale = max(path_dec), scale_of(gs.ctm)
                else:
                    pos_dec, pos_scale = (max(path_dec) if path_dec else 0), scale_of(gs.ctm)
                cx, cy = (bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2
                clipped = bool(gs.clip) and not (gs.clip[0] - 0.01 <= cx <= gs.clip[2] + 0.01 and
                                                 gs.clip[1] - 0.01 <= cy <= gs.clip[3] + 0.01)
                segops = [s for s, _ in path]
                closed_path = "h" in segops or "re" in segops or op in ("s", "b", "b*")
                extra = {}
                # (a data line: a stroked open path of straight segments;
                # its vertices in page space)
                if stroked and not filled and not closed_path and "c" not in segops and \
                        sum(1 for s in segops if s in ("m", "l")) >= 2:
                    vs = [ps[0] for s, ps in path if s in ("m", "l")]
                    extra["verts"] = [[round(x, 9), round(y, 9)] for x, y in vs[:MAX_VERTS]]
                    extra["verts_total"] = len(vs)
                # (bars: axis-aligned rectangles, re or four straight sides;
                # a path of several (pgfplots fills all the bars of a plot as
                # one path) lists each in rects)
                if filled and "c" not in segops:
                    rects, ok_r = [], True
                    sub = []
                    for s_, ps in path + [("m", None)]:
                        if s_ in ("m", "re") and sub:
                            if sub[0][0] == "re":
                                rects.append(path_bbox(sub[0][1]))
                            else:
                                vs = [q[1][0] for q in sub if q[0] in ("m", "l")]
                                ring = vs + [vs[0]] if vs else []
                                if 4 <= len(vs) <= 5 and all(abs(a[0] - b[0]) < 1e-6 or abs(a[1] - b[1]) < 1e-6
                                                             for a, b in zip(ring, ring[1:])):
                                    rects.append(path_bbox(vs))
                                elif not (len(vs) == 1 and len(sub) == 1):   # (a lone moveto draws nothing)
                                    ok_r = False
                            sub = []
                        if ps is not None:
                            sub.append((s_, ps))
                    if ok_r and rects:
                        extra["axis_rect"] = len(rects) == 1
                        if len(rects) > 1:
                            extra["rects"] = [[round(v, 9) for v in r] for r in rects[:200]]
                pg.paints.append(dict(extra,
                    index=pg.index, op=op, filled=filled, stroked=stroked,
                    box=[round(v, 6) for v in bb],
                    centre=[(bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2],
                    content_centre=[(cbb[0] + cbb[2]) / 2, (cbb[1] + cbb[3]) / 2] if cbb else None,
                    ctm=[round(v, 9) for v in gs.ctm],
                    scale=pos_scale, clipped_away=clipped,
                    segs=sum(1 for s, _ in path if s != "h"),
                    subpaths=sum(1 for s, _ in path if s in ("m", "re")),
                    curves=sum(1 for s, _ in path if s == "c"),
                    closed=any(s in ("h", "re") for s, _ in path) or op in ("s", "b", "b*"),
                    sig=signature(path, bb),
                    fill=hexcol(gs.fill) if filled else None,
                    stroke=hexcol(gs.stroke) if stroked else None,
                    fill_alpha=gs.fill_alpha, stroke_alpha=gs.stroke_alpha,
                    width=round(gs.width * scale_of(gs.ctm), 4) if stroked else None,
                    cap=gs.cap if stroked else None, join=gs.join if stroked else None,
                    dash=gs.dash if stroked else None,
                    clip=[round(v, 3) for v in gs.clip] if gs.clip else None,
                    form=form_name, marked="/".join(mc_stack),
                    decimals=pos_dec, path_decimals=max(path_dec) if path_dec else 0))
            path, content_pts, path_dec = [], [], []
            pending_clip = False
        elif op == "BT":
            text_m = line_m = ID
            tm_run = 0
        elif op == "Tf" and len(operands) == 2:
            gs.font = str(operands[0])
            gs.size = n[1]
            pg.font_res[gs.font] += 1
        elif op == "Tr" and n:
            gs.render = int(n[0])
        elif op == "TL" and n:
            tl = n[0]
        elif op == "Tm" and len(n) == 6:
            text_m = line_m = tuple(n)
            tm_fresh = True
        elif op in ("Td", "TD") and len(n) == 2:
            if op == "TD":
                tl = -n[1]
            line_m = mul((1, 0, 0, 1, n[0], n[1]), line_m)
            text_m = line_m
        elif op == "T*":
            line_m = mul((1, 0, 0, 1, 0, -tl), line_m)
            text_m = line_m
        elif op in ("Tj", "TJ", "'", '"'):
            if op in ("'", '"'):
                line_m = mul((1, 0, 0, 1, 0, -tl), line_m)
                text_m = line_m
            m = mul(text_m, gs.ctm)
            x, y = apply(m, 0, 0)
            try:
                if op == "TJ":
                    s = b"".join(bytes(o) for o in operands[0] if isinstance(o, pikepdf.String))
                else:
                    s = bytes(operands[-1])
            except Exception:
                s = b""
            fontname = gs.font
            base = ""
            two_byte = False
            truetype = False
            simple_tu = True
            try:
                fo = resources.Font[fontname]
                base = str(fo.get("/BaseFont", ""))
                two_byte = str(fo.get("/Subtype", "")) == "/Type0"
                truetype = str(fo.get("/Subtype", "")) == "/TrueType"
                simple_tu = "/ToUnicode" in fo
            except Exception:
                pass
            nglyphs = len(s) // (2 if two_byte else 1)
            # (a run of three single glyphs or more, each placed by a Tm of
            # its own, in one BT: a label of one digit placed by its Tm is
            # no such run - base R's "4", "6")
            if tm_fresh and nglyphs == 1:
                tm_run += 1
                if tm_run == 3:
                    pg.drawing["glyph_per_tm"] += 1
            elif nglyphs:
                tm_run = 0
            tm_fresh = False
            if op == "TJ":
                try:
                    strs = [bytes(o) for o in operands[0] if isinstance(o, pikepdf.String)]
                except Exception:
                    strs = []
                # (three strings or more: two are a kerned pair)
                if len(strs) >= 3 and all(len(b) == (2 if two_byte else 1) for b in strs):
                    pg.drawing["tj_single_glyphs"] += 1
            # (a simple TrueType font: Type 3 encodings use low codes as names)
            if truetype and any(b < 32 for b in s):
                pg.drawing["control_codes"] += 1
                if not simple_tu:
                    pg.drawing["control_codes_no_tounicode"] += 1
            pg.glyphs.append(dict(index=pg.index, font=fontname, base=re.sub(r"^/([A-Z]{6}\+)?", "", base),
                                  size=round(gs.size * scale_of(m), 3), at=[x, y], bytes=len(s),
                                  text=s[:40].decode("latin-1"), render=gs.render, form=form_name,
                                  fill=hexcol(gs.fill), marked="/".join(mc_stack)))
        elif op in ("BMC", "BDC"):
            tag = str(operands[0]) if operands else "?"
            mc_stack = mc_stack + [tag]
            pg.marked[tag] += 1
        elif op == "EMC":
            mc_stack = mc_stack[:-1]
        elif op == "Do" and operands:
            name = str(operands[0])
            try:
                xo = resources.XObject[name]
            except Exception:
                continue
            sub = str(xo.get("/Subtype", ""))
            if sub == "/Form" and GLYPH_FORM_RE.match(name):
                pg.drawing["glyph_forms"] += 1
            if sub == "/Form" and pg.depth < 12:
                pg.forms[name] += 1
                if name not in pg.form_p2c:
                    try:
                        pg.form_p2c[name] = p2c_decimals(xo.read_bytes())
                    except Exception:
                        pg.form_p2c[name] = None
                g2 = gs.copy()
                if gs.place is None:
                    g2.place = (gs.cm_dec if gs.cm_dec is not None else 0, gs.cm_scale)
                if "/Matrix" in xo:
                    g2.ctm = mul(tuple(fnum(v) for v in xo.Matrix), gs.ctm)
                res2 = xo.get("/Resources", resources)
                pg.depth += 1
                walk(doc, pg, xo, res2, g2, mc_stack, name, raw_text)
                pg.depth -= 1
            elif sub == "/Image":
                pg.images.append(dict(index=pg.index, name=name, box=path_bbox(
                    [apply(gs.ctm, x, y) for x, y in ((0, 0), (1, 0), (0, 1), (1, 1))]),
                    width=int(xo.get("/Width", 0)), height=int(xo.get("/Height", 0))))


def file_features(pdf, path):
    f = {}
    info = {}
    try:
        for k, v in pdf.docinfo.items():
            try:
                info[str(k)[1:]] = str(v)
            except Exception:
                pass
    except Exception:
        pass
    f["info"] = info
    xmp = {}
    try:
        meta = pdf.open_metadata()
        for k in ("pdf:Producer", "xmp:CreatorTool", "dc:format"):
            if k in meta:
                xmp[k] = str(meta[k])
    except Exception:
        pass
    f["xmp"] = xmp
    f["pdf_version"] = pdf.pdf_version
    f["objects"] = len(pdf.objects)
    try:
        f["linearized"] = bool(pdf.is_linearized)
    except Exception:
        f["linearized"] = None
    with open(path, "rb") as fh:
        raw = fh.read()
    f["object_streams"] = b"/ObjStm" in raw
    f["xref_stream"] = b"/XRef" in raw
    f["bytes"] = len(raw)
    f["has_id"] = "/ID" in pdf.trailer
    head = raw[:64].split(b"\n")
    f["binary_comment"] = len(head) > 1 and head[1][:1] == b"%"
    fonts = set()
    for page in pdf.pages:
        try:
            for name, font in page.Resources.get("/Font", {}).items():
                fonts.add((re.sub(r"^/([A-Z]{6}\+)?", "", str(font.get("/BaseFont", ""))),
                           str(font.get("/Subtype", ""))[1:], bool(re.match(r"^/[A-Z]{6}\+", str(font.get("/BaseFont", ""))))))
        except Exception:
            pass
    f["fonts"] = sorted([dict(name=a, type=b, subset=c) for a, b, c in fonts], key=lambda d: d["name"])
    return f


def measure(path):
    pdf = pikepdf.open(path)
    out = {"file": path, "extractor_version": EXTRACTOR_VERSION, "features": file_features(pdf, path), "pages": []}
    for pno, page in enumerate(pdf.pages, 1):
        pg = Page(page, pno)
        mb = [fnum(v) for v in page.MediaBox]
        raw_text = []
        gs = GState()
        res = page.get("/Resources", pikepdf.Dictionary())
        walk(pdf, pg, page, res, gs, [], None, raw_text)
        xo_names = []
        try:
            xo_names = sorted(str(k) for k in res.get("/XObject", {}).keys())
        except Exception:
            pass
        gs_names = []
        try:
            gs_names = sorted(str(k) for k in res.get("/ExtGState", {}).keys())
        except Exception:
            pass
        out["pages"].append(dict(
            page=pno, mediabox=mb, rotate=int(page.get("/Rotate", 0)),
            paints=pg.paints, glyphs=pg.glyphs, images=pg.images, strokes=pg.strokes, strokes_total=pg.strokes_total,
            decimals=dict((str(k), v) for k, v in sorted(pg.dec.items())),
            decimals_by_kind={k: dict((str(d), n) for d, n in sorted(c.items()))
                              for k, c in sorted(pg.dec_kind.items()) if c},
            p2c_decimals=p2c_decimals(stream_bytes(page.obj)),
            form_p2c_decimals=dict(sorted(pg.form_p2c.items())),
            trailing_zero=pg.trailing_zero, no_leading_zero=pg.no_leading_zero,
            ops=dict(pg.ops.most_common()), bigrams=dict(pg.bigrams.most_common(40)),
            marked=dict(pg.marked), forms_drawn=dict(pg.forms), clips=pg.clips,
            drawing=dict(sorted(pg.drawing.items())),
            xobject_names=xo_names, extgstate_names=gs_names,
            font_resources=sorted(pg.font_res), errors=raw_text))
    return out


if __name__ == "__main__":
    data = measure(sys.argv[1])
    with open(sys.argv[2], "w", encoding="utf-8") as f:
        json.dump(data, f, separators=(",", ":"))
__END_OF_EXTRACT_PY__
cat > "$SRC/analyse.py" <<'__END_OF_ANALYSE_PY__'
"""analyse.py: what pdf-habits.sh concludes from its probe PDFs.

Reads a run directory (catalog.tsv, env.json, probes/truth.json, measure/,
p2c/) and writes:

  report.txt / report.json   the human and the JSON report (--format: one
                             of them also on standard output)
  CONFIG                     the producer configuration (--config-out),
                             merged into an earlier one with --merge

Usage: python3 -I analyse.py RUN_DIR [--format human|json] --config-out FILE
                              [--merge FILE] [--quiet]

How the true mapping is known.  Every probe graph has two anchor points at
its axis limits (the lower-left and upper-right corners), and its other
points are known exactly.  A first mapping comes from pdfgraph2csv's fitted
axes when it read the graph, or else from pairs of the first markers drawn
(the anchor series is drawn first) taken as the anchors; the one that puts
the most known points on drawn markers wins.  The mapping is then refitted
by least squares, per axis (log10 of the value on log axes), on every known
point inside the limits that matched a marker.  A tool's loss is what is
left: the measured marker centre minus the fitted position.  A constant
offset common to every point (as truncation gives) is absorbed by the fit,
so it is reported as part of the mapping, not as loss.

The marker centre is the centre of the bounding box of the path's control
points in page space (no stroke width), or for a glyph marker the glyph
origin plus (0.396, 0.347) em for ZapfDingbats and (0.5, 0.35) em
otherwise.  A shape whose drawn anchor is not its box centre (a triangle
drawn about its centroid) shows as a systematic offset per series, reported
apart and taken out before the random loss is measured.
"""
import argparse
import collections
import json
import math
import os
import re
import statistics
import sys

MARKER_MAX = 25.0      # pt: larger paths are not markers
MATCH_TOL = 1.5        # pt: a known point and a marker this close are the same
SITE_TOL = 0.05        # pt: records this close are drawn at one place

DEVICE_UNITS = [("0.01 mm (LibreOffice)", 72 / 2540.0), ("twip", 0.05), ("EMU", 72 / 914400.0),
                ("CSS px", 0.75), ("1/600 in", 72 / 600.0), ("1/1200 in", 72 / 1200.0),
                ("1/96 in", 0.75), ("TeX sp", 72 / 72.27 / 65536.0), ("1/16 pt", 1 / 16.0),
                ("1/64 pt", 1 / 64.0), ("1/256 pt", 1 / 256.0)]


# ------------------------------------------------------------------ helpers

def med(v):
    return statistics.median(v) if v else None


def rnd(v, n=6):
    if v is None or isinstance(v, str):
        return v
    if v == 0 or not math.isfinite(v):
        return v
    return float("%.*g" % (n, v))


def tr(v, log):
    if v is None:
        return None
    if log:
        return math.log10(v) if v > 0 else None
    return v


def lsq(us, ps):
    """p = A u + B, least squares."""
    n = len(us)
    if n < 2:
        return None
    mu, mp = sum(us) / n, sum(ps) / n
    suu = sum((u - mu) ** 2 for u in us)
    if suu == 0:
        return None
    A = sum((u - mu) * (p - mp) for u, p in zip(us, ps)) / suu
    return A, mp - A * mu


def read_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def norm_version(s):
    return re.sub(r"\d+", "N", s or "")


# ------------------------------------------------------------- candidates

def bar_paints(page):
    """The bars of a page, as (paint, box): filled axis-aligned rectangles
    1.5 to 60 pt wide (each of a path that holds several, as pgfplots draws
    them) whose bottoms lie on one line, three or more of them (legend keys
    and frames have bottoms of their own)."""
    rects = []
    for p in page["paints"]:
        if not p["filled"] or p.get("fill_alpha", 1) == 0:
            continue
        boxes = p.get("rects") or ([p["box"]] if p.get("axis_rect") else [])
        for b in boxes:
            if 1.5 <= b[2] - b[0] <= 60 and b[3] - b[1] > 0.2:
                rects.append((p, b))
    by = collections.defaultdict(list)
    for p, b in rects:
        by[round(b[1] / 0.05)].append((p, b))
    if not by:
        return []
    base, ps = max(by.items(), key=lambda kv: len(kv[1]))
    return ps if len(ps) >= 3 else []


def kind_candidates(page):
    """The line and bar probes' candidates: each vertex of a stroked open
    path of straight segments (3 vertices or more: ticks, axis lines and
    legend keys have 2), and the middle of each bar's top edge.  Returns
    (candidates, indices of the bar paints)."""
    out = []
    for p in page["paints"]:
        vs = p.get("verts")
        if not vs or len(vs) < 3 or p.get("stroke_alpha", 1) == 0:
            continue
        for k, (x, y) in enumerate(vs):
            out.append(dict(kind="vertex", index=p["index"] + k / 10000.0, c=[x, y], w=0.0, h=0.0,
                            sig="vertex", op=p["op"], filled=False, stroked=True, fill=None,
                            stroke=p.get("stroke"), width=p.get("width"), form=p.get("form"),
                            decimals=p.get("path_decimals", 0), path_decimals=p.get("path_decimals", 0),
                            scale=p.get("scale", 1.0), box=None, invisible=False, cap=p.get("cap"),
                            join=p.get("join"), clipped=False, clipbox=p.get("clip"), curves=0, segs=0))
    bars = bar_paints(page)
    for k, (p, b) in enumerate(bars):
        out.append(dict(kind="bartop", index=p["index"] + k / 10000.0, c=[(b[0] + b[2]) / 2, b[3]], w=0.0, h=0.0,
                        sig="bartop", op=p["op"], filled=True, stroked=p["stroked"], fill=p.get("fill"),
                        stroke=p.get("stroke"), width=p.get("width"), form=p.get("form"),
                        decimals=p.get("path_decimals", 0), path_decimals=p.get("path_decimals", 0),
                        scale=p.get("scale", 1.0), box=b, invisible=False, cap=p.get("cap"), join=p.get("join"),
                        clipped=p.get("clipped_away", False), clipbox=p.get("clip"), curves=0, segs=p.get("segs", 0),
                        bar_width=b[2] - b[0]))
    return out, {p["index"] for p, _ in bars}


def candidates(page, kinds=False):
    """Marker candidates of a measured page: small painted paths, and
    single glyphs (glyph markers).  kinds: the line and bar probe set, whose
    line vertices and bar ends are candidates too (kind_candidates)."""
    out = []
    skip = set()
    if kinds:
        extra, skip = kind_candidates(page)
        out += extra
    for p in page["paints"]:
        if p["index"] in skip:
            continue
        b = p["box"]
        w, h = b[2] - b[0], b[3] - b[1]
        if max(w, h) > MARKER_MAX or max(w, h) < 0.3:
            continue
        if min(w, h) < 0.05 and p["subpaths"] < 2:
            continue   # a tick or a line segment, not a marker
        invisible = ((not p["stroked"] and p.get("fill_alpha", 1) == 0) or
                     (not p["filled"] and p.get("stroke_alpha", 1) == 0))
        how = None
        if invisible:
            how = "alpha 0"
        out.append(dict(kind="path", index=p["index"], c=p["centre"], w=w, h=h, sig=p["sig"],
                        op=p["op"], filled=p["filled"], stroked=p["stroked"], fill=p.get("fill"),
                        stroke=p.get("stroke"), width=p.get("width"), form=p.get("form"),
                        decimals=p.get("decimals", 0), path_decimals=p.get("path_decimals", 0),
                        scale=p.get("scale", 1.0), box=b,
                        invisible=invisible, invisible_how=how, cap=p.get("cap"), join=p.get("join"),
                        clipped=p.get("clipped_away", False), clipbox=p.get("clip"),
                        curves=p.get("curves", 0), segs=p.get("segs", 0)))
    for g in page["glyphs"]:
        if g["bytes"] != 1 or g["size"] <= 0 or g["size"] > MARKER_MAX:
            continue
        ding = "dingbat" in g["base"].lower()
        if not ding and not re.search(r"symbol|marker", g["base"].lower()):
            continue
        dx, dy = (0.396, 0.347) if ding else (0.5, 0.35)
        s = g["size"]
        out.append(dict(kind="glyph", index=g["index"], c=[g["at"][0] + dx * s, g["at"][1] + dy * s],
                        w=s * 0.7, h=s * 0.7, sig="glyph:%s:%s:%.1f" % (g["base"], g["text"], s), op="Tj",
                        filled=True, stroked=False, fill=g.get("fill"), stroke=None, width=None,
                        form=g.get("form"), decimals=0, path_decimals=0, scale=1.0, box=None,
                        invisible=g.get("render") == 3, invisible_how="text render mode 3" if g.get("render") == 3 else None,
                        cap=None, join=None, curves=0, segs=0,
                        clipped=False))
    out.sort(key=lambda c: c["index"])
    return out


def sites_of(cands):
    """Records drawn at one place (within SITE_TOL), in drawing order."""
    sites = []
    grid = {}
    for c in cands:
        key = (round(c["c"][0] / 0.5), round(c["c"][1] / 0.5))
        found = None
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for s in grid.get((key[0] + dx, key[1] + dy), []):
                    if abs(s["c"][0] - c["c"][0]) <= SITE_TOL and abs(s["c"][1] - c["c"][1]) <= SITE_TOL:
                        found = s
                        break
                if found:
                    break
            if found:
                break
        if found is None:
            found = dict(c=list(c["c"]), recs=[], truth=[])
            sites.append(found)
            grid.setdefault(key, []).append(found)
        found["recs"].append(c)
    for s in sites:
        vis = [r for r in s["recs"] if not r["invisible"]] or s["recs"]
        s["c"] = [statistics.fmean(r["c"][0] for r in vis), statistics.fmean(r["c"][1] for r in vis)]
    return sites


# ------------------------------------------------------------------ mapping

def p2c_maps(p2c_graph):
    """pdfgraph2csv's fitted axes as page = A u + B (u: value, log10 on log
    axes); None when it has none."""
    try:
        out = []
        for ax in ("x", "y"):
            a = p2c_graph["axes"][ax]
            f = a["fit"]
            if "a" not in f or not f["a"]:
                return None
            out.append((1.0 / f["a"], -f["b"] / f["a"]))
        return out
    except (KeyError, TypeError):
        return None


def predict(m, t, pt):
    ux, uy = tr(pt["x"], t["xscale"] == "log"), tr(pt["y"], t["yscale"] == "log")
    if ux is None or uy is None:
        return None
    return (m[0][0] * ux + m[0][1], m[1][0] * uy + m[1][1])


class SiteIndex:
    def __init__(self, sites, cell=4.0):
        self.grid = {}
        self.cell = cell
        for s in sites:
            self.grid.setdefault((int(s["c"][0] // cell), int(s["c"][1] // cell)), []).append(s)

    def nearest(self, p, tol, skip=None):
        best, bd = None, tol
        gx, gy = int(p[0] // self.cell), int(p[1] // self.cell)
        r = int(tol // self.cell) + 1
        for dx in range(-r, r + 1):
            for dy in range(-r, r + 1):
                for s in self.grid.get((gx + dx, gy + dy), []):
                    if skip is not None and id(s) in skip:
                        continue
                    d = math.hypot(s["c"][0] - p[0], s["c"][1] - p[1])
                    if d <= bd:
                        best, bd = s, d
        return best, bd


def score_map(m, t, index, tol):
    n, dist = 0, 0.0
    for pt in t["points"]:
        if not pt["inside"]:
            continue
        p = predict(m, t, pt)
        if p is None:
            continue
        s, d = index.nearest(p, tol)
        if s is not None:
            n += 1
            dist += d
    return n, dist


def refine(m, t, index, tols=(25.0, 12.0, 6.0, 3.0), big=None):
    """A rough mapping made better: match the known points to marks within
    a shrinking distance, refitting by least squares each time."""
    for tol in tols:
        us, ps = ([], []), ([], [])
        for pt in t["points"]:
            if not pt["inside"]:
                continue
            p = predict(m, t, pt)
            if p is None:
                continue
            s, _ = (big if big is not None and tol > 8 else index).nearest(p, tol)
            if s is None:
                continue
            us[0].append(tr(pt["x"], t["xscale"] == "log"))
            us[1].append(tr(pt["y"], t["yscale"] == "log"))
            ps[0].append(s["c"][0])
            ps[1].append(s["c"][1])
        if len(us[0]) < 3:
            break
        fx, fy = lsq(us[0], ps[0]), lsq(us[1], ps[1])
        if not (fx and fy):
            break
        m = [fx, fy]
    return m


SERIES_SHARE = 0.5       # a series drawn has half of its points on drawn markers, or more


def fit_map(t, sites, cands, p2c_graph):
    index = SiteIndex(sites)
    lo = (tr(t["xlim"][0], t["xscale"] == "log"), tr(t["ylim"][0], t["yscale"] == "log"))
    hi = (tr(t["xlim"][1], t["xscale"] == "log"), tr(t["ylim"][1], t["yscale"] == "log"))
    hyps = []
    m = p2c_maps(p2c_graph) if p2c_graph else None
    if m:
        hyps.append(("pdfgraph2csv axes", m))
    first = []
    for c in cands:
        if c["invisible"]:
            continue
        if not first or math.hypot(c["c"][0] - first[-1][0], c["c"][1] - first[-1][1]) > SITE_TOL:
            first.append(c["c"])
        if len(first) >= 14:
            break
    # (and the sites nearest the lower-left and upper-right corners: the
    # anchors, whatever the drawing order; legend keys and points outside
    # the limits are why several are tried)
    vis = [st["c"] for st in sites if any(not r["invisible"] for r in st["recs"])]
    # (marks of the shapes drawn about as often as a series has points, a
    # legend key besides: markers, not the glyphs of outlined text)
    sizes = collections.Counter(p["series"] for p in t["points"] if p["x"] is not None and p["y"] is not None)
    shape_n = collections.Counter()
    shape_of = {}
    for st in sites:
        vis_r = [r for r in st["recs"] if not r["invisible"]]
        # (marker symbols are about as wide as tall; digits are not)
        if vis_r and 0.8 <= vis_r[0]["w"] / max(vis_r[0]["h"], 1e-9) <= 1.25:
            shape_of[id(st)] = vis_r[0]["sig"]
            shape_n[vis_r[0]["sig"]] += 1
    good = {sh for sh, k in shape_n.items()
            if k >= 2 and any(0.75 * n <= k <= n + 1 for n in sizes.values())}
    marked = [st["c"] for st in sites if shape_of.get(id(st)) in good]
    if len(marked) >= max(3, 0.5 * sum(sizes.values())):
        vis = marked
    # (marks inside the clip most marks are drawn with: the plot area, not
    # the tick labels and titles, when text is drawn as outlines)
    clips = collections.Counter(tuple(c["clipbox"]) for c in cands if c.get("clipbox"))
    if clips:
        box, nb = clips.most_common(1)[0]
        if nb >= 0.3 * len(cands) and box[2] - box[0] > 20 and box[3] - box[1] > 20:
            inside = [c for c in vis if box[0] - 3 <= c[0] <= box[2] + 3 and box[1] - 3 <= c[1] <= box[3] + 3]
            if len(inside) >= 3:
                vis = inside
    lows = sorted(vis, key=lambda c: c[0] + c[1])[:8]
    highs = sorted(vis, key=lambda c: -(c[0] + c[1]))[:8]
    pairs = [(first[i], first[j], "anchors %d,%d" % (i, j)) for i in range(len(first))
             for j in range(len(first)) if i != j]
    pairs += [(a, b, "corners %d,%d" % (i, j)) for i, a in enumerate(lows) for j, b in enumerate(highs)]
    for a, b, label in pairs:
        if True:
            if b[0] - a[0] < 5 or b[1] - a[1] < 5:
                continue
            Ax = (b[0] - a[0]) / (hi[0] - lo[0])
            Ay = (b[1] - a[1]) / (hi[1] - lo[1])
            hyps.append((label, [(Ax, a[0] - Ax * lo[0]), (Ay, a[1] - Ay * lo[1])]))
    inside_n = sum(1 for p in t["points"] if p["inside"])
    best = None
    for name, m in hyps:
        n, d = score_map(m, t, index, MATCH_TOL * 2)
        if best is None or (n, -d) > best[0]:
            best = ((n, -d), name, m)
    hyps = [] if best is not None and best[0][0] >= inside_n else [(best[1], best[2])] if best else []
    big = SiteIndex(sites, 25.0)
    # (and quantiles: the spread of the known values against the spread of
    # the marks, for a tool that leaves the corner points out)
    ux = sorted(tr(p["x"], t["xscale"] == "log") for p in t["points"] if p["inside"])
    uy = sorted(tr(p["y"], t["yscale"] == "log") for p in t["points"] if p["inside"])
    sx = sorted(c[0] for c in vis)
    sy = sorted(c[1] for c in vis)

    def q(v, f):
        return v[min(len(v) - 1, max(0, int(round(f * (len(v) - 1)))))]

    if hyps and len(ux) >= 4 and len(sx) >= 4:
        for f1, f2 in ((0.05, 0.95), (0.1, 0.9), (0.2, 0.8), (0.25, 0.75), (0.1, 0.8), (0.2, 0.9)):
            for drop in (0, 1, 2):     # (legend keys at the right: the last marks left out)
                sx2 = sx[:len(sx) - drop * max(1, len(sx) // 20)]
                dux, duy = q(ux, f2) - q(ux, f1), q(uy, f2) - q(uy, f1)
                if dux <= 0 or duy <= 0:
                    continue
                Ax = (q(sx2, f2) - q(sx2, f1)) / dux
                Ay = (q(sy, f2) - q(sy, f1)) / duy
                if Ax > 0 and Ay > 0:
                    m0 = [(Ax, q(sx2, f1) - Ax * q(ux, f1)), (Ay, q(sy, f1) - Ay * q(uy, f1))]
                    hyps.append(("quantiles %g-%g" % (f1, f2), refine(m0, t, index, big=big)))
    # (and the extents: the range of the known values against the range of
    # the marks, the rightmost marks (legend keys) left out one by one)
    if hyps and len(ux) >= 2 and len(sx) >= 3 and ux[-1] > ux[0] and uy[-1] > uy[0]:
        sxr = sorted(vis, key=lambda c: c[0])
        for drop in range(0, min(9, len(sxr) - 2)):
            kept = sxr[:len(sxr) - drop]
            kx = sorted(c[0] for c in kept)
            ky = sorted(c[1] for c in kept)
            if kx[-1] - kx[0] < 5 or ky[-1] - ky[0] < 5:
                continue
            Ax = (kx[-1] - kx[0]) / (ux[-1] - ux[0])
            Ay = (ky[-1] - ky[0]) / (uy[-1] - uy[0])
            m0 = [(Ax, kx[0] - Ax * ux[0]), (Ay, ky[0] - Ay * uy[0])]
            hyps.append(("extents less %d" % drop, refine(m0, t, index, big=big)))
    for name, m in hyps:
        n, d = score_map(m, t, index, MATCH_TOL * 2)
        key = (n, -d)
        if best is None or key > best[0]:
            best = (key, name, m)
    # (a mapping that finds few of the known points is no mapping: a page
    # that does not draw the probe must not be judged on its labels)
    inside_n = sum(1 for p in t["points"] if p["inside"])
    if best is None or best[0][0] < max(3, 0.3 * inside_n):
        return None, None, 0
    name, m = best[1], best[2]
    # refit on every matched inside point, twice
    for _ in range(2):
        us = ([], [])
        ps = ([], [])
        for pt in t["points"]:
            if not pt["inside"]:
                continue
            p = predict(m, t, pt)
            if p is None:
                continue
            s, d = index.nearest(p, MATCH_TOL)
            if s is None:
                continue
            us[0].append(tr(pt["x"], t["xscale"] == "log"))
            us[1].append(tr(pt["y"], t["yscale"] == "log"))
            ps[0].append(s["c"][0])
            ps[1].append(s["c"][1])
        fx, fy = lsq(us[0], ps[0]), lsq(us[1], ps[1])
        if fx and fy:
            m = [fx, fy]
    # (and what it finds must be series: a tool draws a series whole, or not
    # at all when it has no such marker - ggplot2's hexagons.  Their page
    # shows the two anchors only, and a third of the missing series' points
    # fell on the outlines of its text)
    found, total = collections.Counter(), collections.Counter()
    for pt in t["points"]:
        p = predict(m, t, pt) if pt["inside"] else None
        if p is not None:
            total[pt["series"]] += 1
            found[pt["series"]] += index.nearest(p, MATCH_TOL)[0] is not None
    whole = sum(n for k, n in found.items() if n >= SERIES_SHARE * total[k])
    if whole < 3 or whole < 0.5 * sum(found.values()):
        return None, None, 0
    return m, name, best[0][0]


# ------------------------------------------------------------- one graph

def records_per_point(sites):
    """Per shape signature, the records a single point is drawn with (the
    mode over the sites that hold one known point)."""
    per = collections.defaultdict(collections.Counter)
    for s in sites:
        if len(s["truth"]) != 1:
            continue
        c = collections.Counter(r["sig"] for r in s["recs"] if not r["invisible"])
        for sig, n in c.items():
            per[sig][n] += 1
    return {sig: c.most_common(1)[0][0] for sig, c in per.items()}


def quant_step(values):
    """The largest step that every difference of the page coordinates is a
    whole multiple of (to 2 %), from decimal steps and device units."""
    vals = sorted(set(round(v, 9) for v in values))
    if len(vals) < 4:
        return None, None
    base = vals[0]
    diffs = [v - base for v in vals[1:] if v - base > 1e-9]
    cands = []
    for k in range(-1, 9):
        for s in (5, 2.5, 2, 1):
            cands.append((s * 10.0 ** -k, "decimal"))
    cands += [(q, name) for name, q in DEVICE_UNITS]
    cands.sort(key=lambda c: -c[0])
    for q, name in cands:
        if q < 2e-8:
            continue
        ok = sum(1 for d in diffs if abs(d / q - round(d / q)) < 0.02)
        if ok >= 0.97 * len(diffs) and len(diffs) >= 3:
            # (a step this large that fits by chance with few values: the
            # values must use at least a few distinct multiples)
            if len(set(round(d / q) for d in diffs)) >= min(5, len(diffs)):
                return q, name
    return None, None


def classify_loss(res_max, q, qname, decimals, edges, written, span):
    """What the loss of an axis is: exact, float32, rounding (to the
    decimals written), truncation, device units (an internal grid coarser
    than the decimals written), grid (a pixel grid), or computation (a
    relative precision of the axis, no grid)."""
    if res_max is None:
        return "unknown"
    if res_max < 1e-8:
        return "exact"
    if q is not None and qname == "decimal":
        # (half a step, and a little for the error of the fitted mapping:
        # the direct writer's rounding is found up to 0.62 steps)
        if res_max <= 0.75 * q + 1e-9:
            return "rounding"
    mag = max((abs(c) for c in edges), default=1.0)
    if decimals >= 6 and res_max <= mag * 2.0 ** -23 * 2:
        return "float32"
    if q is not None and qname != "decimal" and res_max <= 1.2 * q:
        return "grid" if ("px" in qname or " in" in qname) else "device units"
    name, u = internal_grid(edges, written)
    if name and res_max <= 1.2 * u:
        return "device units"
    if q is not None and qname == "decimal" and res_max <= 1.1 * q:
        return "truncation"
    return "computation"


WHITE = ("#ffffff",)


def white_copy(r):
    """A record painted white only (white on a white page): drawn, but not seen."""
    if r["kind"] != "path":
        return False
    if r["filled"] and not r["stroked"]:
        return r.get("fill") in WHITE
    if r["stroked"] and not r["filled"]:
        return r.get("stroke") in WHITE
    return False


def structure_of(site):
    """How a single point's records are laid out: an unseen copy (alpha 0,
    text render mode 3, white on white, clipped away) and the visible parts
    after it; a halo (a larger copy); a fill and a stroke; a face and an
    edge of different sizes.  Returns {kind: details}."""
    recs = sorted(site["recs"], key=lambda r: r["index"])
    out = {}
    unseen = [r for r in recs if r["invisible"] or white_copy(r) or r.get("clipped")]
    seen = [r for r in recs if r not in unseen]
    if unseen and seen:
        cp = unseen[0]
        how = cp.get("invisible_how") or ("white on white" if white_copy(cp) else "clipped away")
        after = [r for r in seen if r["index"] > cp["index"]]
        w = max(r["w"] for r in seen)
        out["invisible_copies"] = dict(order="before" if cp["index"] < seen[0]["index"] else "after",
                                       visible_parts=len(after) if after else len(seen),
                                       size_ratio=rnd(w / cp["w"], 4) if cp["w"] > 0 else None, how=how)
    paths = [r for r in seen if r["kind"] == "path"]
    if len(paths) >= 2:
        big = max(paths, key=lambda r: r["w"])
        small = min(paths, key=lambda r: r["w"])
        if big["w"] > 1.3 * small["w"]:
            out["halo"] = dict(order="larger first" if big["index"] < small["index"] else "smaller first",
                               size_ratio=rnd(big["w"] / max(small["w"], 1e-9), 4),
                               colour=big.get("fill") or big.get("stroke"))
        fo = [r for r in paths if r["filled"] and not r["stroked"]]
        so = [r for r in paths if r["stroked"] and not r["filled"]]
        if fo and so:
            same = abs(fo[0]["w"] - so[0]["w"]) <= 0.05 * max(so[0]["w"], 1e-9)
            out["fill_stroke" if same else "face_edge"] = dict(
                order="fill first" if fo[0]["index"] < so[0]["index"] else "stroke first",
                size_ratio=rnd(fo[0]["w"] / max(so[0]["w"], 1e-9), 4),
                parts=len(paths))
    return out


def merge_structure(acc, s):
    """Add one point's structure_of to a per-graph summary."""
    for kind, d in s.items():
        a = acc.setdefault(kind, {"points": 0, "order": {}, "how": {}, "visible_parts": {}, "size_ratios": []})
        a["points"] += 1
        for k in ("order", "how", "visible_parts", "parts"):
            if d.get(k) is not None:
                key = str(d[k])
                tgt = a.setdefault("visible_parts" if k == "parts" else k, {})
                tgt[key] = tgt.get(key, 0) + 1
        if d.get("size_ratio") is not None and len(a["size_ratios"]) < 200:
            a["size_ratios"].append(d["size_ratio"])


def pctl(v, q):
    """The q-quantile (0..1) of v, nearest rank; None for an empty list."""
    if not v:
        return None
    s = sorted(v)
    return s[min(len(s) - 1, max(0, int(math.ceil(q * len(s))) - 1))]


def kind_p95(hist):
    """The 95th percentile of a decimals histogram {"3": n, ...}."""
    vals = []
    for k, n in (hist or {}).items():
        vals += [int(k)] * int(n)
    return pctl(vals, 0.95)


def analyse_graph(t, page, p2c_graph, nan_set, kinds=False):
    cands = candidates(page, kinds)
    sites = sites_of(cands)
    m, how, nmatched = fit_map(t, sites, cands, p2c_graph)
    out = {"graph": t["graph"], "probe": t["name"], "markers_found": len(cands), "sites": len(sites)}
    if kinds:
        out["kind_candidates"] = {"line_vertices": sum(1 for c in cands if c["kind"] == "vertex"),
                                  "bar_ends": sum(1 for c in cands if c["kind"] == "bartop")}
    if m is None:
        out["status"] = "no mapping: the known points were not found among the drawn markers"
        out["images"] = len(page.get("images", []))
        out["points"] = [dict(id=p["id"], series=p["series"], tags=p["tags"],
                              status="unknown: no mapping") for p in t["points"]]
        return out, None
    out["mapping"] = {"found_by": how, "x": {"A": m[0][0], "B": m[0][1], "space": t["xscale"]},
                      "y": {"A": m[1][0], "B": m[1][1], "space": t["yscale"]}}
    index = SiteIndex(sites)
    # known points to sites, nearest pairs first, each site taking as many
    # points as it drew marks (its records over the records a mark usually
    # has); points left over go to their nearest site (drawn once there)
    per = collections.defaultdict(collections.Counter)
    for st in sites:
        for sig, k in collections.Counter(r["sig"] for r in st["recs"] if not r["invisible"]).items():
            per[sig][k] += 1
    usual = {sig: c.most_common(1)[0][0] for sig, c in per.items()}
    cap = {}
    for st in sites:
        cnt = collections.Counter(r["sig"] for r in st["recs"] if not r["invisible"])
        cap[id(st)] = max(1, int(round(sum(k / usual.get(sig, 1) for sig, k in cnt.items())))) if cnt else 0
    pairs = []
    for k, pt in enumerate(t["points"]):
        p = predict(m, t, pt)
        if p is None:
            continue
        gx, gy = int(p[0] // index.cell), int(p[1] // index.cell)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for st in index.grid.get((gx + dx, gy + dy), []):
                    d = math.hypot(st["c"][0] - p[0], st["c"][1] - p[1])
                    if d <= MATCH_TOL:
                        pairs.append((d, k, id(st), st))
    pairs.sort(key=lambda x: (x[0], x[1]))
    placed = set()
    for d, k, sid, st in pairs:
        if k in placed or cap[sid] <= 0:
            continue
        st["truth"].append(t["points"][k])
        cap[sid] -= 1
        placed.add(k)
    for k, pt in enumerate(t["points"]):
        if k in placed:
            continue
        p = predict(m, t, pt)
        if p is not None:
            st, d = index.nearest(p, MATCH_TOL)
            if st is not None:
                st["truth"].append(pt)
    rpp = records_per_point(sites)

    def drawn_count(s):
        counts = collections.Counter(r["sig"] for r in s["recs"] if not r["invisible"])
        return int(round(sum(n / rpp.get(sig, 1) for sig, n in counts.items())))

    for s in sites:
        s["drawn"] = drawn_count(s)
    # a site holding more known points than it drew marks: the rest go to
    # a nearby site that drew a mark but holds no known point (a marker
    # whose box centre is off its data point, as a star, drawn over
    # another series)
    free = [s for s in sites if not s["truth"] and s["drawn"]]
    findex = SiteIndex(free)
    taken = set()
    for s in sites:
        while len(s["truth"]) > s["drawn"]:
            pt = s["truth"][-1]
            f, _ = findex.nearest(predict(m, t, pt), MATCH_TOL, taken)
            if f is None:
                break
            s["truth"].pop()
            f["truth"].append(pt)
            taken.add(id(f))
    plot = (m[0][0] * tr(t["xlim"][0], t["xscale"] == "log") + m[0][1],
            m[1][0] * tr(t["ylim"][0], t["yscale"] == "log") + m[1][1],
            m[0][0] * tr(t["xlim"][1], t["xscale"] == "log") + m[0][1],
            m[1][0] * tr(t["ylim"][1], t["yscale"] == "log") + m[1][1])
    plot = (min(plot[0], plot[2]), min(plot[1], plot[3]), max(plot[0], plot[2]), max(plot[1], plot[3]))
    out["plot_box"] = [rnd(v, 7) for v in plot]
    status = {}
    dupkinds = collections.Counter()
    structure = {}
    drawn_total = 0
    for s in sites:
        vis = [r for r in s["recs"] if not r["invisible"]]
        inv = len(s["recs"]) - len(vis)
        if inv:
            dupkinds["invisible copies"] += inv
        drawn = s["drawn"]
        drawn_total += drawn
        s["clipped"] = bool(vis) and all(r.get("clipped") for r in vis)
        truths = s["truth"]
        if len(truths) == 1 and len(s["recs"]) >= 2:
            merge_structure(structure, structure_of(s))
        if truths:
            for k, pt in enumerate(truths):
                if k < drawn:
                    status[pt["id"]] = "drawn" if not s["clipped"] else "drawn, clipped away"
                else:
                    status[pt["id"]] = ("dropped: coincident point drawn once" if len(truths) > 1
                                        else "dropped")
            if drawn > len(truths):
                dupkinds["extra copies at a known point"] += drawn - len(truths)
            # kinds of doubled drawing at a single point
            paths = [r for r in vis if r["kind"] == "path"]
            glyphs = [r for r in vis if r["kind"] == "glyph"]
            if paths and glyphs:
                dupkinds["marker+glyph"] += 1
            if len(truths) == 1 and len(paths) >= 2:
                fo = [r for r in paths if r["filled"] and not r["stroked"]]
                so = [r for r in paths if r["stroked"] and not r["filled"]]
                if fo and so:
                    if abs(fo[0]["w"] - so[0]["w"]) <= 0.05 * max(so[0]["w"], 1e-9):
                        dupkinds["fill+stroke"] += 1
                    else:
                        dupkinds["face+edge"] += 1
                sizes = sorted(r["w"] for r in paths)
                if sizes[-1] > 1.3 * sizes[0]:
                    dupkinds["halo"] += 1
                idx = sorted(r["index"] for r in paths)
                if len(idx) >= 2 and idx[-1] - idx[0] > max(200, 4 * len(t["points"])):
                    dupkinds["hover layer (second copy drawn later)"] += 1
        else:
            inside = plot[0] - 1 <= s["c"][0] <= plot[2] + 1 and plot[1] - 1 <= s["c"][1] <= plot[3] + 1
            if not inside:
                dupkinds["legend samples" if s["c"][0] > plot[2] else "marks outside the plot"] += 1
            else:
                near = index.nearest(s["c"], 3.0)
                dupkinds["unmatched marks inside the plot"] += 1
    # per known point
    pts = []
    res = {"x": [], "y": []}
    per_series = collections.defaultdict(lambda: {"x": [], "y": []})
    for pt in t["points"]:
        p = predict(m, t, pt)
        st = status.get(pt["id"])
        if st is None:
            if pt["x"] is None or pt["y"] is None:
                st = "not drawn: missing value"
            elif not pt["inside"]:
                st = "not drawn: outside the limits (clipped)"
            else:
                st = "not drawn"
        elif not pt["inside"]:
            st = ("drawn outside the limits, clipped away (in the content, not seen)"
                  if st == "drawn, clipped away" else "drawn outside the limits")
        rec = dict(id=pt["id"], series=pt["series"], status=st, tags=pt["tags"])
        if "corner" in pt["tags"] and pt["x"] is not None and pt["y"] is not None:
            rec["corner"] = "%s %s" % ("upper" if pt["y"] >= t["ylim"][1] else "lower",
                                       "right" if pt["x"] >= t["xlim"][1] else "left")
        if not pt["inside"] and pt["x"] is not None and pt["y"] is not None:
            far_d, far_p = 0.0, 0.0
            for i, ax in enumerate(("x", "y")):
                log = t[ax + "scale"] == "log"
                lo, hi = t[ax + "lim"]
                u, ulo, uhi = tr(pt[ax], log), tr(lo, log), tr(hi, log)
                if u is None:
                    continue
                ex_u = max(ulo - u, u - uhi, 0.0)
                far_d = max(far_d, max(lo - pt[ax], pt[ax] - hi, 0.0))
                far_p = max(far_p, ex_u * abs(m[i][0]))
            rec["outside_by"] = {"data": rnd(far_d, 6), "pt": rnd(far_p, 4)}
        site = next((x for x in sites if any(q is pt for q in x["truth"])), None)
        if st.startswith("drawn") and p is not None:
            s = site
            if s is not None:
                rec["page"] = [rnd(s["c"][0], 10), rnd(s["c"][1], 10)]
                rec["dx_pt"], rec["dy_pt"] = s["c"][0] - p[0], s["c"][1] - p[1]
                vis = [r for r in s["recs"] if not r["invisible"]] or s["recs"]
                rec["shape"] = vis[0]["sig"]
                rec["size"] = [rnd(max(r["w"] for r in vis), 4), rnd(max(r["h"] for r in vis), 4)]
                rec["single"] = bool(pt["inside"] and len(s["truth"]) == 1)
                rec["c"] = list(s["c"])
                rec["kind"] = {"path": "marker", "glyph": "marker", "vertex": "line", "bartop": "bar"}[vis[0]["kind"]]
                col = next((r.get("fill") or r.get("stroke") for r in vis if (r.get("fill") or r.get("stroke"))), None)
                if col:
                    rec["colour"] = col
        pts.append(rec)
    # (decimals written, the step after transforms and the grid: the
    # accuracy itself waits for the shape offsets of the whole file:
    # finish_graph)
    paths = [c for s in sites if s["truth"] for c in s["recs"] if c["kind"] in ("path", "vertex", "bartop")]
    decs = collections.Counter(c["decimals"] for c in paths)
    # (the most decimals written: a writer that drops trailing zeros writes
    # fewer for some numbers)
    dec = max(decs) if decs else None
    scale = med([c["scale"] for c in paths]) if paths else None
    out["decimals_written"] = dec
    out["decimals_histogram"] = {str(k): v for k, v in sorted(decs.items())}
    byrec = {}
    for c in paths:
        k = {"path": "marker", "vertex": "line", "bartop": "bar"}[c["kind"]]
        byrec[k] = max(byrec.get(k, 0), c["decimals"])
    out["decimals_by_record"] = byrec
    out["ctm_scale"] = rnd(scale, 6)
    out["step_from_decimals_pt"] = rnd(10.0 ** -dec * scale, 4) if dec is not None and scale else None
    # the decimals apart: of the markers' path coordinates, of the cm that
    # places a marker drawn as a form, and the page's own per operator kind;
    # and the stream decimals pdfgraph2csv computes for the stream the
    # markers are drawn in (read/tokenizer.coordinate_decimals)
    dk = page.get("decimals_by_kind") or {}
    placed = [c["decimals"] for c in paths if c.get("form")]
    out["decimals"] = {
        "marker_position": dec,
        "marker_path": max((c.get("path_decimals", 0) for c in paths), default=None),
        "placing_cm": max(placed) if placed else None,
        "page_path": kind_p95(dk.get("path")), "page_cm": max((int(k) for k in (dk.get("cm") or {})), default=None),
        "text": kind_p95(dk.get("text")), "colour": max((int(k) for k in (dk.get("colour") or {})), default=None)}
    fp = page.get("form_p2c_decimals") or {}
    # (the most over the marker streams: pdfgraph2csv's coordinate_resolution
    # is the finest of its points', and a route wrote every one of them.  A
    # marker drawn as a form placed by a cm, the form drawn again for other
    # markers, has the resolution of the stream that places it, as
    # pdfgraph2csv reads it: matplotlib's 10 decimals; a form drawn once (a
    # whole page placed as a form) its own stream's)
    fd = page.get("forms_drawn") or {}

    def stream_dec(c):
        if c.get("form") and fd.get(c["form"], 0) < 3:
            return fp.get(c["form"])
        return page.get("p2c_decimals")
    streams = collections.Counter(stream_dec(c) for c in paths)
    streams.pop(None, None)
    out["coordinate_decimals"] = max(streams) if streams else page.get("p2c_decimals")
    out["coordinate_decimals_streams"] = {str(k): v for k, v in sorted(streams.items())}
    out["page_coordinate_decimals"] = page.get("p2c_decimals")
    out["duplicate_structure"] = structure
    ex = [c["box"][0] for c in paths if c["box"]] + [c["box"][2] for c in paths if c["box"]] + \
        [c["c"][0] for c in paths if c["kind"] in ("vertex", "bartop")]
    ey = [c["box"][1] for c in paths if c["box"]] + [c["box"][3] for c in paths if c["box"]] + \
        [c["c"][1] for c in paths if c["kind"] in ("vertex", "bartop")]
    qx, qxn = quant_step(ex)
    qy, qyn = quant_step(ey)
    out["quantisation"] = {"x": {"step_pt": rnd(qx, 6), "kind": qxn}, "y": {"step_pt": rnd(qy, 6), "kind": qyn}}
    out["_ctx"] = dict(m=m, edges=(ex, ey), q=((qx, qxn), (qy, qyn)), dec=dec or 0,
                       span=(plot[2] - plot[0], plot[3] - plot[1]))
    out["drawn_marks"] = drawn_total
    out["duplicate_kinds"] = dict(dupkinds)
    out["records_per_point"] = dict(collections.Counter(rpp.values()))
    out["points"] = pts
    out["status"] = "measured"
    return out, (m, sites, cands)


def half_turn_shape(sig):
    """Whether a marker's outline (its signature: control points in tenths
    of its size) is the same turned half round: a circle, a square, a
    diamond, a plus.  Its box centre is its middle, so every program puts
    it on the data point; a triangle's or a star's need not be there."""
    pts = [tuple(map(int, xy)) for xy in re.findall(r"(-?\d+),(-?\d+);", sig)]
    if len(pts) < 4 or sig.startswith("glyph"):
        return False
    mx, my = max(p[0] for p in pts), max(p[1] for p in pts)
    return all(any(abs(mx - x - a) <= 1 and abs(my - y - b) <= 1 for a, b in pts) for x, y in pts)


def one_name_per_shape(records):
    """The signatures of one marker differ by a tenth here and there (its
    corners fall on either side of a rounding): each record's shape set to
    the commonest signature with the same operators and every point within a
    tenth, so that a marker drawn once is known by its siblings' offset."""
    count = collections.Counter(r["shape"] for r in records)
    split = {k: (re.sub(r"-?\d+", "", k), [int(v) for v in re.findall(r"-?\d+", k)]) for k in count}
    name = {}
    for k, _n in sorted(count.items(), key=lambda kv: (-kv[1], kv[0])):
        ops, v = split[k]
        name[k] = k if k.startswith("glyph") else next(
            (c for c in dict.fromkeys(name.values()) if split[c][0] == ops and len(split[c][1]) == len(v) and
             all(abs(a - b) <= 1 for a, b in zip(v, split[c][1]))), k)
    for r in records:
        r["shape"] = name[r["shape"]]


def fit_offsets(graphs, tset, no_shapes=False):
    """The mapping of every graph and the offset of every marker shape of
    the file, fitted together (three rounds): a shape whose box centre is
    not its data point (a triangle, a star) has an offset, which the fit
    of each graph's mapping must not absorb.  Offsets are from the shapes
    whose centre is not in doubt: the anchors' (a circle in every graph) and
    those the same turned half round (half_turn_shape).  Until 2026-12-24
    they were from the most common shape: a star's or a triangle's own
    offset then went into the mapping of its graph (0.24 pt in the grid
    probe of matplotlib), and the anchors were left out as outliers.  Each
    mapping gets its standard error at the axis limits (se_pt), and
    ref_spread_pt: the largest median residual of a reference shape (over 5
    markers), how far the references agree.  Markers cut
    by the clip (smaller than the shape's usual size) are left out and
    marked.  Each point gets rx, ry: its residual, the offset taken out."""
    pts = []
    sizes = collections.defaultdict(list)
    one_name_per_shape([r for g in graphs if "_ctx" in g for r in g["points"] if "shape" in r])
    for g in graphs:
        if "_ctx" not in g:
            continue
        t = tset[g["_t"]]
        by_id = {p["id"]: p for p in t["points"]}
        for r in g["points"]:
            if r.get("single") and "c" in r:
                sizes[r["shape"]].append(r["size"])
    usual = {k: (statistics.median(v[0] for v in vs), statistics.median(v[1] for v in vs)) for k, vs in sizes.items()}
    for g in graphs:
        if "_ctx" not in g:
            continue
        t = tset[g["_t"]]
        by_id = {p["id"]: p for p in t["points"]}
        for r in g["points"]:
            if not (r.get("single") and "c" in r):
                continue
            uw, uh = usual[r["shape"]]
            if not (0.9 * uw <= r["size"][0] <= 1.1 * uw and 0.9 * uh <= r["size"][1] <= 1.1 * uh):
                # (smaller: cut by the clip; larger: merged with a neighbour)
                r["cut_by_clip"] = True
                continue
            pt = by_id[r["id"]]
            pts.append((g, r, (tr(pt["x"], t["xscale"] == "log"), tr(pt["y"], t["yscale"] == "log"))))
    count = collections.Counter(r["shape"] for _, r, _ in pts)
    # (a shape seen once, its rounded signature apart from its siblings':
    # the usual shape of its series stands in)
    by_series = collections.defaultdict(collections.Counter)
    for _, r, _ in pts:
        by_series[r["series"]][r["shape"]] += 1
    for _, r, _ in pts:
        if count[r["shape"]] < 2:
            alt = by_series[r["series"]].most_common(1)[0][0]
            if count[alt] >= 2:
                r["shape"] = alt
    count = collections.Counter(r["shape"] for _, r, _ in pts)
    refs = {r["shape"] for _, r, _ in pts if r["series"] == "anchor"} | {k for k in count if half_turn_shape(k)}
    if not refs and count:
        refs = {count.most_common(1)[0][0]}
    if not no_shapes:
        refs = agreeing_refs(refs, count, pts, [g for g in graphs if "_ctx" in g and any(gg is g for gg, _, _ in pts)])
    # (a marker drawn once whose centre need not be on its point - the digits
    # probe's centre, a triangle of its own in pgfplots, raw SVG and
    # reportlab: its offset, 0.62 pt, cannot be told from a loss, so it is
    # not judged)
    if not no_shapes:
        for _, r, _ in pts:
            if count[r["shape"]] < 2 and r["shape"] not in refs:
                r["lone_shape"] = True
        pts = [q for q in pts if not q[1].get("lone_shape")]
    # (no_shapes: line vertices and bar ends are where they are drawn, and
    # the anchors are circles: no shape offsets to fit)
    shapes = [] if no_shapes else sorted(k for k, n in count.items() if n >= 2 and k not in refs)
    gl = [g for g in graphs if "_ctx" in g and any(gg is g for gg, _, _ in pts)]
    off = {}
    for i in (0, 1):
        keep = list(pts)
        for _round in range(2):
            sol = joint_lsq(keep, gl, shapes, i)
            if sol is None:
                break
            maps, o, _se = sol
            # (a graph whose points all share one value on this axis has no
            # mapping from the fit - one point matched, or one column of
            # points: it keeps its first mapping, and its points are not
            # judged as outliers)
            res = [abs(r["c"][i] - o.get(r["shape"], 0.0) - (maps[id(g)][0] * u[i] + maps[id(g)][1]))
                   if id(g) in maps else 0.0 for g, r, u in keep]
            # (outliers judged within their own graph)
            lims = {}
            for (g, _, _), e in zip(keep, res):
                lims.setdefault(id(g), []).append(e)
            lims = {k: max(5 * statistics.median(v), 1e-6) for k, v in lims.items()}
            # (the anchors hold the mapping where every other marker has an
            # offset of its own: left out only when plainly misplaced)
            keep2 = [k for k, e in zip(keep, res) if e <= lims[id(k[0])] or
                     (k[1]["series"] == "anchor" and e <= ANCHOR_OFF_PT)]
            if _round == 0 and len(keep2) < len(keep) and len(keep2) >= 0.8 * len(keep):
                keep = keep2
                continue
            break
        if sol is None:
            continue
        maps, o, se = sol
        by_ref = collections.defaultdict(list)
        for g, r, u in keep:
            if r["shape"] in refs and id(g) in maps:
                by_ref[r["shape"]].append(r["c"][i] - (maps[id(g)][0] * u[i] + maps[id(g)][1]))
        spread = max((abs(med(v)) for v in by_ref.values() if len(v) >= 5), default=0.0)
        for g in gl:
            if id(g) in maps:
                m = list(g["_ctx"]["m"])
                m[i] = maps[id(g)]
                g["_ctx"]["m"] = m
                t = tset[g["_t"]]
                ax = "xy"[i]
                log = t[ax + "scale"] == "log"
                g["mapping"][ax]["se_pt"] = rnd(max(se(id(g), tr(v, log)) for v in t[ax + "lim"]), 3)
                g["mapping"][ax]["ref_spread_pt"] = rnd(spread, 3)
        for k, v in o.items():
            off.setdefault(k, [0.0, 0.0])[i] = v
    off = {k: tuple(v) for k, v in off.items()}
    for g, r, u in pts:
        m = g["_ctx"]["m"]
        o = off.get(r["shape"], (0.0, 0.0))
        r["rx"] = r["c"][0] - o[0] - (m[0][0] * u[0] + m[0][1])
        r["ry"] = r["c"][1] - o[1] - (m[1][0] * u[1] + m[1][1])
    return off


REF_AGREE_PT = 0.05      # reference shapes agree within 0.05 pt (plotly through Inkscape: circles 0.42 pt off five others)
REF_SHAPES_MIN = 3       # the word of three shapes or more against the rest


def agreeing_refs(refs, count, pts, gl):
    """The reference shapes that agree with one another.  Each centre is on
    its point by the shape's symmetry, but a converter may move one shape:
    plotly's circles, drawn as arcs, stand 0.42 pt off through Inkscape
    1.2, where its squares, diamonds, crosses and ticks all agree (the
    user's Mint run of 2026-12-25; with the circles for a reference the
    route's accuracy came out as 0.125 pt, not 0.010).  Fitted with an
    offset each but the commonest: where they differ by over 0.05 pt, the
    largest group within it is the reference if it holds three shapes or
    more and more than the rest; else all are, as before."""
    known = sorted((k for k in refs if count[k] >= 2), key=lambda k: (-count[k], k))
    if len(known) <= REF_SHAPES_MIN:
        return refs
    offs = {known[0]: [0.0, 0.0]}
    free = sorted(k for k, n in count.items() if n >= 2 and k != known[0])
    some = [q for q in pts if count[q[1]["shape"]] >= 2]
    for i in (0, 1):
        sol = joint_lsq(some, gl, free, i)
        if sol is None:
            return refs
        for k in known[1:]:
            offs.setdefault(k, [0.0, 0.0])[i] = sol[1].get(k, 0.0)
    near = {k: [j for j in known if max(abs(offs[j][0] - offs[k][0]), abs(offs[j][1] - offs[k][1])) <= REF_AGREE_PT] for k in known}
    best = max(known, key=lambda k: (len(near[k]), sum(count[j] for j in near[k])))
    if len(near[best]) < len(known) and len(near[best]) >= REF_SHAPES_MIN and 2 * len(near[best]) > len(known):
        return set(near[best])
    return refs


ANCHOR_OFF_PT = 0.5      # an anchor further than this off the fit is no reference


def joint_lsq(pts, graphs, shapes, i):
    """Least squares of c = A_g u + B_g + o_s on axis i: a mapping (A, B)
    per graph and an offset per shape (the reference shapes and shapes of
    one point at 0; a tiny ridge keeps an offset no point pins down at 0).
    Returns ({id(graph): (A, B)}, {shape: offset}, se) or None; se(id(graph),
    u): the standard error of that graph's mapping at u, page points."""
    gi = {id(g): k for k, g in enumerate(graphs)}
    si = {s: k for k, s in enumerate(shapes)}
    n = 2 * len(graphs) + len(shapes)
    if not pts or n == 0:
        return None
    # (each graph's values centred and scaled: values of 1e6 beside
    # offsets of 0.1 would make the equations ill-conditioned)
    norm = {}
    for g in graphs:
        us = [u[i] for gg, _, u in pts if gg is g]
        if us:
            mu = sum(us) / len(us)
            sd = max(abs(x - mu) for x in us) or 1.0
            norm[id(g)] = (mu, sd)
    M = [[0.0] * n for _ in range(n)]
    v = [0.0] * n
    for g, r, u in pts:
        if id(g) not in gi:
            continue
        k = gi[id(g)]
        mu, sd = norm[id(g)]
        row = {2 * k: (u[i] - mu) / sd, 2 * k + 1: 1.0}
        if r["shape"] in si:
            row[2 * len(graphs) + si[r["shape"]]] = 1.0
        c = r["c"][i]
        for a, x in row.items():
            v[a] += x * c
            for b, y in row.items():
                M[a][b] += x * y
    for a in range(2 * len(graphs), n):
        M[a][a] += 1e-9 * M[a][a] + 1e-12
    empty = set()
    for a in range(0, 2 * len(graphs), 2):
        if M[a][a] == 0:            # (a graph without points: its mapping kept)
            M[a][a] = M[a + 1][a + 1] = 1.0
            empty.add(a // 2)
    # Gauss-Jordan, partial pivoting, on [M | I]: the solution and the
    # inverse (its diagonal blocks give the standard errors)
    inv = [[1.0 if a == b else 0.0 for b in range(n)] for a in range(n)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r_: abs(M[r_][col]))
        if abs(M[piv][col]) < 1e-300:
            return None
        M[col], M[piv] = M[piv], M[col]
        inv[col], inv[piv] = inv[piv], inv[col]
        d = M[col][col]
        M[col] = [q / d for q in M[col]]
        inv[col] = [q / d for q in inv[col]]
        for r_ in range(n):
            f = M[r_][col]
            if r_ != col and f:
                M[r_] = [q - f * w for q, w in zip(M[r_], M[col])]
                inv[r_] = [q - f * w for q, w in zip(inv[r_], inv[col])]
    x = [math.fsum(inv[r_][c_] * v[c_] for c_ in range(n)) for r_ in range(n)]
    maps = {}
    for g in graphs:
        k = gi[id(g)]
        if k in empty:
            continue
        mu, sd = norm.get(id(g), (0.0, 1.0))
        A = x[2 * k] / sd
        maps[id(g)] = (A, x[2 * k + 1] - A * mu)
    offs = {s: x[2 * len(graphs) + k] for s, k in si.items()}
    rss = math.fsum((r["c"][i] - offs.get(r["shape"], 0.0) - maps[id(g)][0] * u[i] - maps[id(g)][1]) ** 2
                    for g, r, u in pts if id(g) in maps)
    var = rss / max(len(pts) - n, 1)

    def se(gid, u):
        k = 2 * gi[gid]
        mu, sd = norm.get(gid, (0.0, 1.0))
        z = (u - mu) / sd
        q = z * z * inv[k][k] + 2 * z * inv[k][k + 1] + inv[k + 1][k + 1]
        return math.sqrt(max(var * q, 0.0))
    return maps, offs, se


def internal_grid(edges, written):
    """A device grid coarser than the decimals written, that the marker
    boxes lie on (LibreOffice's 0.01 mm, cairo's 1/256): its name and size."""
    if len(edges) < 8:
        return None, None
    tol = 0.6 * (written or 0.0) + 1e-9
    for name, u in DEVICE_UNITS:
        if u <= 2 * tol:
            continue
        share = sum(1 for v in edges if abs(v - round(v / u) * u) <= tol) / len(edges)
        chance = min(1.0, 2 * tol / u)
        if share >= 0.9 and share > chance + 0.5:
            return name, u
    return None, None


def finish_graph(g, t, offsets):
    """The accuracy of one graph, its shape offsets taken out."""
    ctx = g.pop("_ctx", None)
    if ctx is None:
        return
    m = ctx["m"]
    g["mapping"]["x"].update(A=m[0][0], B=m[0][1])
    g["mapping"]["y"].update(A=m[1][0], B=m[1][1])
    g["mapping"]["refitted_with_shape_offsets"] = True
    g["cut_by_clip"] = sum(1 for r in g["points"] if r.get("cut_by_clip"))
    by_id = {p["id"]: p for p in t["points"]}
    used = {}
    acc = {}
    for i, ax in enumerate(("x", "y")):
        log = t[ax + "scale"] == "log"
        A = m[i][0]
        raw = []
        for r in g["points"]:
            if "rx" not in r:
                continue
            o = offsets.get(r["shape"], (0.0, 0.0))
            if max(abs(o[0]), abs(o[1])) > 0.02:
                used[r["series"]] = o
            raw.append((by_id[r["id"]], (r["rx"], r["ry"])[i]))
        ab = [abs(d) for _, d in raw]
        if not ab or A == 0:
            continue
        unit = [(abs(d / A) * (math.log(10) * pt[ax] if log else 1.0)) for pt, d in raw]
        rel = [abs(d / A) * math.log(10) if log else (abs(d / A) / abs(pt[ax]) if pt[ax] else None)
               for pt, d in raw]
        rel = [x for x in rel if x is not None]
        a = dict(n=len(ab), max_pt=rnd(max(ab), 4), median_pt=rnd(med(ab), 4),
                 p95_pt=rnd(pctl(ab, 0.95), 4), p99_pt=rnd(pctl(ab, 0.99), 4),
                 max_data=rnd(max(unit), 4), median_data=rnd(med(unit), 4),
                 p95_data=rnd(pctl(unit, 0.95), 4), p99_data=rnd(pctl(unit, 0.99), 4),
                 pt_per_unit=rnd(A, 8), space=t[ax + "scale"],
                 max_relative=rnd(max(rel), 3) if rel else None)
        # (the largest error of each series: the outliers are named by summarise)
        ser = {}
        for (pt, d) in raw:
            ser[pt["series"]] = max(ser.get(pt["series"], 0.0), abs(d))
        a["series_max_pt"] = {k: rnd(v, 4) for k, v in sorted(ser.items())}
        q, qn = ctx["q"][i]
        written = 10.0 ** -ctx["dec"] * (g.get("ctm_scale") or 1.0)
        a["loss"] = classify_loss(a["max_pt"], q, qn, ctx["dec"], ctx["edges"][i], written, ctx["span"][i])
        # (the step a value can be resolved to: the finer of the grid found
        # and the decimals written, but no finer than the scatter measured)
        steps = [x for x in (q, g.get("step_from_decimals_pt")) if x]
        step_pt = max(min(steps) if steps else 0.0, 2 * (a["median_pt"] or 0.0), 1e-12)
        a["data_step"] = rnd(step_pt / abs(A), 4)
        a["data_step_space"] = "log10" if log else "value"
        acc[ax] = a
    g["accuracy"] = acc
    g["series_offset_pt"] = {k: [rnd(v[0], 4), rnd(v[1], 4)] for k, v in sorted(used.items())}
    # digits kept (the step probe): the step points against the centre,
    # their shape offsets taken out
    if t["name"] == "digits":
        pts = g["points"]
        cen = next((r for r in pts if "centre" in r["tags"]), None)
        kept = {}
        for ax, i in (("x", 0), ("y", 1)):
            if not cen or not cen.get("page"):
                kept[ax] = None
                continue
            oc = offsets.get(cen.get("shape"), (0.0, 0.0))[i]
            # (a centre of unknown offset: the place the mapping gives it)
            centre = m[i][0] * 0.5 + m[i][1] if cen.get("lone_shape") else cen["page"][i] - oc
            k_ok = 1
            for r in sorted((r for r in pts if "axis=" + ax in r["tags"] and r.get("page")),
                            key=lambda r: int(next(tg for tg in r["tags"] if tg.startswith("digit="))[6:])):
                k = int(next(tg for tg in r["tags"] if tg.startswith("digit="))[6:])
                pt = by_id[r["id"]]
                ok = offsets.get(r.get("shape"), (0.0, 0.0))[i]
                expect = m[i][0] * (pt[ax] - 0.5)
                got = (r["page"][i] - ok) - centre
                if abs(got - expect) < 0.5 * abs(expect) and k == k_ok + 1:
                    k_ok = k
            kept[ax] = k_ok
        g["digits_kept"] = kept


def supported_digits(v, step, log, convention="ceil"):
    """Significant digits a value v can carry when its axis resolves `step`
    (data units; log10 units on a log axis).  convention "ceil": the last
    digit's place at or above the step (pdf-habits.sh's count); "floor": at
    or under it, as pdfgraph2csv writes them (scales.value_digits), so that
    rounding adds no error - one digit more when the step is not a power of
    ten."""
    if v is None or v == 0 or step is None or step <= 0:
        return None
    if log:
        step = abs(v) * step * math.log(10)
    place = math.ceil(math.log10(step)) if convention == "ceil" else math.floor(math.log10(step))
    return max(1, math.floor(math.log10(abs(v))) - place + 1)


DIGITS_CONVENTION = ("digits_minus_supported: reported minus supported, the last supported digit's place at or "
                     "above the step the tool resolves (ceil of log10 step); digits_minus_supported_floor: the "
                     "same with the place at or under the step (floor), pdfgraph2csv's own convention "
                     "(scales.value_digits): 0 there is what pdfgraph2csv means to write")


PAIR_COLUMNS = ("x_range", "y_range", "x_err", "y_err", "x_bounds", "y_bounds")


def expand_columns(graph):
    """A graph's data columns as one value per point (schema 3 writes a
    column whose values are all the same once: a value that is no array, or
    for a [low, high] column an array holding no array; points.total is the
    count)."""
    data = graph.get("data", {}) or {}
    n = (graph.get("points") or {}).get("total")
    if n is None:
        n = max((len(v) for k, v in data.items() if isinstance(v, list)
                 and (k not in PAIR_COLUMNS or any(isinstance(x, list) for x in v))), default=0)
    out = {}
    for k, v in data.items():
        single = (not isinstance(v, list)) or (k in PAIR_COLUMNS and not any(isinstance(x, list) for x in v))
        out[k] = [v] * n if single else v
    return out


def compare_p2c(t, ga, p2c_graph):
    """pdfgraph2csv against the truth: the points it reported, its errors in
    data units, and the digits it gave against those the tool supports."""
    if p2c_graph is None:
        return {"status": "not read by pdfgraph2csv"}
    d = expand_columns(p2c_graph)
    n = len(d.get("pdf_x", []))
    out = {"status": "read", "points": n, "tool_guess": (p2c_graph.get("habit") or {}).get("tool_guess"),
           "tool_accuracy": (p2c_graph.get("habit") or {}).get("tool_accuracy"),
           "coordinate_resolution": p2c_graph.get("coordinate_resolution")}
    if not ga or "mapping" not in ga:
        return out
    m = ga["mapping"]
    A = (m["x"]["A"], m["y"]["A"])
    drawn = {r["id"]: r for r in ga["points"] if r.get("page")}
    # (pdfgraph2csv's points to the known ones: nearest first, one to one,
    # within MATCH_TOL; its marker centre may differ from the box centre)
    legend_rows = {i for i, k in enumerate(d.get("legend_key") or []) if k}
    cells = collections.defaultdict(list)
    for i in range(n):
        if i not in legend_rows:
            cells[(int(d["pdf_x"][i] // 4), int(d["pdf_y"][i] // 4))].append(i)
    pairs = []
    for pid, r in drawn.items():
        x, y = r["page"]
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for i in cells.get((int(x // 4) + dx, int(y // 4) + dy), []):
                    dd = math.hypot(d["pdf_x"][i] - x, d["pdf_y"][i] - y)
                    if dd <= MATCH_TOL:
                        pairs.append((dd, pid, i))
    pairs.sort()
    got, taken = {}, set()
    for dd, pid, i in pairs:
        if pid in got or i in taken:
            continue
        got[pid] = i
        taken.add(i)
    reported, missed, err = 0, [], {"x": [], "y": []}
    excess = {"x": 0, "y": 0}
    excess_examples = []
    dist, dist_floor = collections.Counter(), collections.Counter()
    col_ok = col_n = 0
    centre = collections.defaultdict(lambda: ([], []))
    rel = collections.defaultdict(lambda: ([], []))     # symbol read -> offsets from the true point / marker size
    for pid, r in drawn.items():
        idx = got.get(pid)
        if idx is None:
            missed.append(pid)
            continue
        reported += 1
        pt = next(p for p in t["points"] if p["id"] == pid)
        centre[pt["series"]][0].append(d["pdf_x"][idx] - r["page"][0])
        centre[pt["series"]][1].append(d["pdf_y"][idx] - r["page"][1])
        # (pdfgraph2csv's reading against the true point - the mark's centre
        # less its offset from the point - as a share of the mark's size,
        # by the symbol pdfgraph2csv read: lone markers inside the plot)
        sym = (d.get("symbol") or [None] * n)[idx]
        size = max(r.get("size") or [0.0])
        if sym and size > 0 and r.get("single") and r.get("kind") == "marker" and "dx_pt" in r:
            rel[sym][0].append((d["pdf_x"][idx] - (r["page"][0] - r["dx_pt"])) / size)
            rel[sym][1].append((d["pdf_y"][idx] - (r["page"][1] - r["dy_pt"])) / size)
        ch = (d.get("color_hex") or [None] * n)[idx]
        if r.get("colour") and ch:
            col_n += 1
            col_ok += str(ch).lower() == r["colour"].lower()
        for ax in ("x", "y"):
            try:
                v = float(d[ax + "_coord"][idx])
            except (KeyError, TypeError, ValueError):
                continue
            if pt[ax] is not None:
                e = abs(v - pt[ax])
                err[ax].append(e)
            dg = (d.get(ax + "_digits") or [None] * n)[idx]
            acc = ga["accuracy"].get(ax, {})
            sup = supported_digits(pt[ax], acc.get("data_step"), t[ax + "scale"] == "log")
            sup_f = supported_digits(pt[ax], acc.get("data_step"), t[ax + "scale"] == "log", "floor")
            if dg is not None and sup is not None:
                dist[str(dg - sup)] += 1
                dist_floor[str(dg - sup_f)] += 1
            if dg is not None and sup is not None and dg > sup:
                excess[ax] += 1
                if len(excess_examples) < 6:
                    excess_examples.append(dict(id=pid, axis=ax, value=pt[ax], reported_digits=dg,
                                                supported_digits=sup))
    out["centre_offset_pt"] = {k: [rnd(statistics.median(v[0]), 4), rnd(statistics.median(v[1]), 4)]
                               for k, v in sorted(centre.items())
                               if max(abs(statistics.median(v[0])), abs(statistics.median(v[1]))) > 0.01}
    # (as offsets from the graph's own: a reading shifted as a whole - the
    # axis mapped a quarter point off, every symbol 5% of its size low - is
    # no symbol's offset.  The graph's is the circles' (every probe graph's
    # anchors are circles, centred on their point by every program), else
    # the median over every symbol; circles moved alone by a converter are
    # found over all the graphs: marker_offsets)
    ref = rel.get("circle") or [[x for v in rel.values() for x in v[0]], [y for v in rel.values() for y in v[1]]]
    allx, ally = ref[0], ref[1]
    gx, gy = (statistics.median(allx), statistics.median(ally)) if allx else (0.0, 0.0)
    out["graph_offset"] = [rnd(gx, 4), rnd(gy, 4)] if allx else None
    out["marker_offsets"] = {k: [rnd(statistics.median(v[0]) - gx, 4), rnd(statistics.median(v[1]) - gy, 4),
                                 len(v[0])]
                             for k, v in sorted(rel.items()) if v[0]}
    legend = len(legend_rows)
    out["truth_points_reported"] = reported
    out["drawn_but_not_reported"] = missed
    out["legend_key_rows"] = legend
    out["extra_points"] = max(0, n - reported - legend)
    for ax in ("x", "y"):
        if err[ax]:
            out["error_" + ax] = {"max": rnd(max(err[ax]), 4), "median": rnd(med(err[ax]), 4)}
    out["digits_above_supported"] = excess
    out["digits_above_supported_examples"] = excess_examples
    out["digits_minus_supported"] = dict(dist)
    out["digits_minus_supported_floor"] = dict(dist_floor)
    out["colours_matched"], out["colours_compared"] = col_ok, col_n
    # pdfgraph2csv's coordinate_resolution (page points per unit of the
    # last decimal it read) against the stream decimals measured here by
    # its own rule, carried to the page by the markers' CTM scale
    cr = p2c_graph.get("coordinate_resolution")
    cd, sc = ga.get("coordinate_decimals"), ga.get("ctm_scale")
    if isinstance(cr, (int, float)) and cd is not None and sc:
        want = 10.0 ** -cd * sc
        out["resolution_check"] = {"pdfgraph2csv_pt": rnd(cr, 6), "measured_pt": rnd(want, 6),
                                   "coordinate_decimals": cd, "ctm_scale": sc,
                                   "agrees": abs(cr - want) <= 0.02 * want}
    return out


MARKER_OFFSET_MIN = 0.02      # a symbol's offset kept: 2% of the marker's size or more
MARKER_OFFSET_SPREAD = 0.02   # the same on every probe graph, within 2% of the size
MARKER_OFFSET_POINTS = 10     # over 10 markers or more


def marker_offsets(graphs):
    """The offset of pdfgraph2csv's reading from the true point, per symbol
    it read, as a share of the marker's size ([x, y]), less the offset of
    the graph's reading as a whole (its circles' offset, else the median
    over its symbols: a graph read shifted is no symbol's habit - the
    probes' first graph is read about 5% of a marker low for every
    symbol): over the probe
    graphs of one file, kept where it is the same on each (within 2% of
    the size), over 10 markers or more, and 2% of the size or more.  An
    offset that follows the marker (a triangle read by its centroid where
    the program puts the point at its box's centre, say) is pdfgraph2csv's
    to take off for this producer (producers/profiles.py)."""
    by = collections.defaultdict(list)
    for g in graphs:
        for sym, (rx, ry, n) in g.items():
            by[sym].append((rx, ry, n))
    out = {}
    # (measured from the circles; but a converter may move the circles alone
    # - plotly's through Inkscape, 0.42 pt - and then every other symbol
    # shows one offset: where three or more that are centred on their point
    # agree on it, and are most of those, it is the circles', turned round.
    # A graph holds too few symbols to tell: agreeing_refs does it for the
    # positions, over all the graphs)
    whole = {sym: (statistics.median(r[0] for r in rows), statistics.median(r[1] for r in rows))
             for sym, rows in by.items() if sym != "circle" and sum(r[2] for r in rows) >= MARKER_OFFSET_POINTS}
    near = {k: [j for j in whole if math.dist(whole[j], whole[k]) <= MARKER_OFFSET_MIN] for k in whole}
    most = max(near, key=lambda k: len(near[k]), default=None)
    if "circle" in by and most is not None and len(near[most]) >= REF_SHAPES_MIN and 2 * len(near[most]) > len(whole):
        cx, cy = (statistics.median(whole[k][i] for k in near[most]) for i in (0, 1))
        if max(abs(cx), abs(cy)) >= MARKER_OFFSET_MIN:
            by = {sym: [(rx - cx, ry - cy, n) for rx, ry, n in rows] for sym, rows in by.items()}
    for sym, rows in sorted(by.items()):
        n = sum(r[2] for r in rows)
        xs, ys = [r[0] for r in rows], [r[1] for r in rows]
        if n < MARKER_OFFSET_POINTS or max(xs) - min(xs) > MARKER_OFFSET_SPREAD or \
                max(ys) - min(ys) > MARKER_OFFSET_SPREAD:
            continue
        mx, my = statistics.median(xs), statistics.median(ys)
        if max(abs(mx), abs(my)) >= MARKER_OFFSET_MIN:
            out[sym] = [rnd(mx, 3), rnd(my, 3)]
    return out


# ----------------------------------------------------------- ticks and scale

TICK_SIDE_PT = 1.5       # a tick touches its side of the plot, or its axis line, within this
TICK_ROW_PT = 0.05       # the ticks of one row: both ends level within this
TICK_PAIR_FRAC = 0.25    # a tick belongs to a value within a quarter of the step between values
TICK_PAIR_DECADE = 0.02  # and on a log axis within this of a decade: the minor tick at 9 is 0.046 short of 10
TICK_MAX_PT = 15.0       # a tick mark is at most this long
EVEN_FRAC = 1e-6         # values step evenly: within this share of the step
TICK_FLOOR_PT = 0.01     # tick errors under this are no habit (0.003% of a 300 pt axis)
SNAP_FRAC = 0.1          # snapped ticks: the errors reach a tenth of the step they lie on


def probe_values(t, ax):
    """The values a tick probe labels this axis at, or None (the tool's own)."""
    return (t.get("ticks") or {}).get(ax)


def axis_values(a, log):
    """The numbers of an axis's labels as pdfgraph2csv's parser read them
    (its "x10^e" and "+c" notes applied: `multiplier` is the power of ten),
    or None and why not.  They are the truth for ticks a tool chose itself,
    so they must step evenly (on a log axis: be whole decades, or step
    evenly in log10): labels rounded or misread do not."""
    lab = (a or {}).get("labels") or {}
    vals = [v for v in lab.get("values") or [] if isinstance(v, (int, float))]
    if (a or {}).get("scale") == "category" or len(vals) < 2:
        return None, "no numeric labels read"
    if lab.get("multiplier"):
        vals = [v * 10.0 ** lab["multiplier"] for v in vals]
    if lab.get("offset"):
        vals = [v + lab["offset"] for v in vals]
    vals = sorted(set(vals))
    us = [tr(v, log) for v in vals]
    if None in us or len(us) < 2:
        return None, "labels of another scale"
    steps = [b - a_ for a_, b in zip(us, us[1:])]
    decades = log and all(abs(u - round(u)) < 1e-9 for u in us)
    if not decades and max(steps) - min(steps) > EVEN_FRAC * max(steps) + 1e-12:
        return None, "labels that do not step evenly (rounded, or misread)"
    return vals, None


def known_values(a, log, given):
    """(values, why not, whose): the values of an axis's ticks: those the
    probe gave the tool (given), unless its labels are others, evenly
    stepped - a tool that cannot be given ticks draws its own - and else
    the labels' (axis_values)."""
    vals, why = axis_values(a, log)
    if given is None:
        return vals, why, "labels"
    step = min(q - p for p, q in zip(given, given[1:]))
    if vals is None or all(min(abs(v - g) for g in given) <= 1e-6 * step for v in vals):
        return list(given), None, "probe"
    return vals, None, "labels"


def label_offsets(a, m, log, given):
    """Where the labels lie along their axis against the true places of their
    numbers: [(size of the label's box along the axis, its middle less the
    true place)], from pdfgraph2csv's label boxes (labels.extents_page);
    [] where they are no numbers."""
    lab = (a or {}).get("labels") or {}
    ext, vals = lab.get("extents_page") or [], lab.get("values") or []
    if given and len(vals) == len(ext) and None in vals:
        # (names, to pdfgraph2csv: the numbers as written)
        try:
            vals = [float(x.replace("\u2212", "-")) for x in lab.get("texts") or []]
        except ValueError:
            return []
    if len(ext) != len(vals):
        return []
    out = []
    for (lo, hi), v in zip(ext, vals):
        if not isinstance(v, (int, float)):
            continue
        u = tr(v * 10.0 ** (lab.get("multiplier") or 0) + (lab.get("offset") or 0), log)
        if u is not None:
            out.append((hi - lo, (lo + hi) / 2 - (m["A"] * u + m["B"])))
    return out


CENTRED_PT = 0.5         # a label centred on its place: within half a point
ANCHOR_SLOPE = 0.1       # and its offset does not grow with its size: under a tenth of it
END_SLOPE = (0.4, 0.6)   # held by an end: the middle moves by half the size


def label_class(rows):
    """How labels are set along their axis, of label_offsets' rows: centred;
    held by an end (starts_at, ends_at its place); offset (centred, but all
    shifted by over CENTRED_PT); unclear.  Labels all of one size show no
    slope: judged by their shift against half their size."""
    if len(rows) < 3:
        return None
    ws, os_ = [r[0] for r in rows], [r[1] for r in rows]
    mid, w = med(os_), med(ws)
    fit = lsq(ws, os_) if max(ws) - min(ws) > 0.2 * max(ws) else None
    d = {"n": len(rows), "median_pt": rnd(mid, 3), "slope": rnd(fit[0], 3) if fit else None}
    if fit and abs(fit[0]) > ANCHOR_SLOPE:
        k = "starts_at" if END_SLOPE[0] <= fit[0] <= END_SLOPE[1] else \
            "ends_at" if END_SLOPE[0] <= -fit[0] <= END_SLOPE[1] else "unclear"
    elif abs(mid) <= CENTRED_PT:
        k = "centred"
    elif not fit and 0.8 <= abs(mid) / (w / 2) <= 1.2:
        k = "starts_at" if mid > 0 else "ends_at"
    else:
        k = "offset"
    d["class"] = k
    return d


def grid_rows(page, i, plot):
    """The grid lines across axis i, as tick_rows gives ticks: lines over the
    whole plot, three or more besides its own sides."""
    lo, hi, base, top = plot[i], plot[i + 2], plot[1 - i], plot[3 - i]
    ps = []
    st0 = None
    for st in sorted(page.get("strokes") or [], key=lambda q: q[1]):
        if st[0] == "vh"[i] and lo - 1.0 <= st[1] <= hi + 1.0 and \
                st[2] <= base + GRID_FRAC * (top - base) and st[3] >= top - GRID_FRAC * (top - base):
            if not ps or st[1] - ps[-1] > 1e-6:
                ps.append(st[1])
                st0 = st0 or st
    inner = [p for p in ps if lo + 1.0 < p < hi - 1.0]
    return [(0.0, "grid", ps, st0)] if len(inner) >= 3 else []


GRID_FRAC = 0.02         # a grid line spans the plot to within 2% at each end


def tick_rows(page, i, plot):
    """The rows of strokes that could be the ticks of axis i (0: x), each
    (distance from the plot's low side, side, [positions], stroke): strokes
    across the axis, level with each other, that touch a side of the plot or
    an axis line drawn apart from it."""
    want = "vh"[i]
    lo, hi = plot[i], plot[i + 2]
    base, top = plot[1 - i], plot[3 - i]
    lines = [st[1] for st in page.get("strokes") or [] if st[0] == "hv"[i] and st[3] - st[2] >= 0.5 * (hi - lo)]
    rows = {}
    for st in page.get("strokes") or []:
        if st[0] == want:
            pos, a, b = st[1], st[2], st[3]
        elif st[0] == "0":
            pos, a = (st[1], st[2]) if i == 0 else (st[2], st[1])
            b = a
        else:
            continue
        if b - a > TICK_MAX_PT or not lo - 1.0 <= pos <= hi + 1.0:
            continue
        rows.setdefault((round(a / TICK_ROW_PT), round(b / TICK_ROW_PT)), []).append((pos, a, b, st))
    out = []
    for r in rows.values():
        a, b = r[0][1], r[0][2]
        at = next((name for y, name in [(base, "low"), (top, "high")] + [(y, "line") for y in lines]
                   if a - TICK_SIDE_PT <= y <= b + TICK_SIDE_PT), None)
        ps = []
        for pos in sorted(q[0] for q in r):
            if not ps or pos - ps[-1] > 1e-6:       # (one tick filled and stroked: once)
                ps.append(pos)
        if at and len(ps) >= 2:
            out.append((min(abs(a - base), abs(b - base)), at, ps, r[0][3]))
    return sorted(out, key=lambda q: q[0])


def stats_of(v):
    """n, signed median, and median, p95, p99, max of the sizes."""
    a = [abs(q) for q in v]
    return dict(n=len(v), bias=rnd(med(v), 3), median=rnd(med(a), 3), p95=rnd(pctl(a, 0.95), 3),
                p99=rnd(pctl(a, 0.99), 3), max=rnd(max(a), 3)) if v else None


def analyse_ticks(t, page, ga, p2c_graph):
    """The tick marks of one graph against its true mapping (the markers',
    fit_offsets), per axis:

      error_pt     each tick's position less its value's true position
      scale        what values read through the ticks alone are off by, at
                   the axis limits and its middle (page points, and the
                   largest as a share of the axis): the mapping fitted to
                   the ticks as pdfgraph2csv fits it
      pdfgraph2csv the same for the mapping it fitted, over the graph's
                   points too, and the ticks it missed or added

    The ticks are found in the page's strokes, not in pdfgraph2csv's axes;
    their values are its labels' (axis_values).  An axis drawn without tick
    marks (Excel's charts through LibreOffice) is measured by the centres of
    its labels, which pdfgraph2csv takes for ticks: `from` says which."""
    out = {}
    if "plot_box" not in ga or "se_pt" not in ga["mapping"]["x"]:
        return out
    plot = ga["plot_box"]
    for i, ax in enumerate("xy"):
        m = ga["mapping"][ax]
        if "se_pt" not in m:
            continue
        A, B, log = m["A"], m["B"], t[ax + "scale"] == "log"
        axis = ((p2c_graph or {}).get("axes") or {}).get(ax)
        rec = out[ax] = {"space": t[ax + "scale"]}
        rec["reference_pt"] = rnd(max(m["se_pt"], m["ref_spread_pt"]), 3)
        given = probe_values(t, ax)
        labels = label_offsets(axis, m, log, given)
        if labels:
            rec["label_size_pt"] = [rnd(w, 4) for w, _ in labels]
            rec["label_offset_pt"] = [rnd(o, 4) for _, o in labels]
            rec["labels_set"] = label_class(labels)
        lab = (axis or {}).get("labels") or {}
        if lab.get("size"):
            rec["label_em_pt"], rec["label_font"] = rnd(lab["size"], 4), lab.get("font")
        vals, why, whose = known_values(axis, log, given)
        rows = tick_rows(page, i, plot) or grid_rows(page, i, plot)
        if vals is None:
            rec["status"] = why
            continue
        rec["values_of"] = whose
        at_ticks = (axis or {}).get("ticks") or {}
        centres = sorted(at_ticks.get("positions_page") or []) if at_ticks.get("implicit") else []
        us = [tr(v, log) for v in vals]
        reach = TICK_PAIR_FRAC * abs(A) * min(b - a for a, b in zip(us, us[1:]))
        if log:
            reach = min(reach, TICK_PAIR_DECADE * abs(A))
        found = []
        for d, side, ps, st in rows:
            pairs = []
            for u in us:
                p = A * u + B
                q = min(ps, key=lambda c: abs(c - p))
                if abs(q - p) <= reach:
                    pairs.append((u, q, q - p))
            if len(pairs) >= 2:
                found.append((med([abs(q[2]) for q in pairs]), pairs, side, ps, st))
        # (of the rows with half as many ticks as the fullest or more: the
        # closest)
        most = max((len(q[1]) for q in found), default=0)
        best = min((q for q in found if 2 * len(q[1]) >= most), key=lambda q: q[0], default=None)
        if best is None and centres:
            pairs = [(u, q, q - A * u - B) for u in us for q in [min(centres, key=lambda c: abs(c - A * u - B))]
                     if abs(q - A * u - B) <= reach]
            if len(pairs) >= 2:
                best = (None, pairs, "labels", centres, None)
        if best is None:
            rec["status"] = "no tick marks at the labels' values" if rows else "no tick marks found"
            continue
        _, pairs, side, ps, st = best
        rec["from"] = "label centres" if not st else "grid lines" if side == "grid" else "tick marks"
        if st:
            rec.update(length_pt=rnd(st[3] - st[2], 4) if st[0] != "0" else 0.0, width_pt=st[4], drawn_as=st[5])
        rec.update(status="measured", side=side, labels=len(vals), ticks=len(ps), paired=len(pairs),
                   values=[rnd(10.0 ** u if log else u, 8) for u, _, _ in pairs],
                   positions=[rnd(q, 9) for _, q, _ in pairs], error_pt=[rnd(e, 4) for _, _, e in pairs])
        lims = [tr(v, log) for v in t[ax + "lim"]]
        span = abs(A * (lims[1] - lims[0]))

        def scale_error(a, b):
            """Reading a page position through u = a c + b: off by, at the
            low limit, the middle and the high limit, page points."""
            es = [(a * (A * u + B) + b - u) * abs(A) for u in (lims[0], sum(lims) / 2, lims[1])]
            w = max(abs(e) for e in es)
            return {"low_pt": rnd(es[0], 3), "middle_pt": rnd(es[1], 3), "high_pt": rnd(es[2], 3),
                    "max_pt": rnd(w, 3), "share": rnd(w / span, 3)}

        fit = lsq([q for _, q, _ in pairs], [u for u, _, _ in pairs])
        rec["scale"] = scale_error(*fit)
        f = (axis or {}).get("fit") or {}
        if f.get("a") and (axis.get("scale") == "log") == log:
            p2 = rec["pdfgraph2csv"] = {"scale": scale_error(f["a"], f["b"])}
            at = [r["page"][i] for r in ga["points"] if r.get("page")]
            es = [((f["a"] * c + f["b"]) - (c - B) / A) * abs(A) for c in at]
            p2["points_pt"] = stats_of(es)
            seen = at_ticks.get("positions_page") or []
            if seen and not at_ticks.get("implicit"):
                off = [min((q - c for q in seen), key=abs) for _, c, _ in pairs]
                p2["tick_max_pt"] = rnd(max((abs(e) for e in off if abs(e) <= reach), default=0.0), 3)
                p2["missed"] = sum(1 for e in off if abs(e) > reach)
            else:
                p2["implicit"] = True
                # (the places it took for ticks less the true ones: a value
                # read at its true place comes out that much the other way)
                e = p2["scale"]
                side = -1 if A > 0 else 1
                p2["shift_pt"] = rnd(side * e["middle_pt"], 3)
                p2["shift_varies_pt"] = rnd(max(abs(e["low_pt"] - e["middle_pt"]), abs(e["high_pt"] - e["middle_pt"])), 3)
    return out


def tick_summary(graphs, accuracy_pt):
    """analyse_ticks over a route's graphs: per axis and scale the tick
    errors; the worst error of a scale read from the ticks, with the marker
    accuracy (accuracy_pt) beside it; the step the ticks were snapped to;
    and the habits that follow (TICK_HABITS).  An axis whose reference is
    not known to a quarter of its tick error judges no habit."""
    rows = [(g, ax, r) for g in graphs for ax, r in sorted((g.get("ticks") or {}).items())]
    ok = [(g, ax, r) for g, ax, r in rows if r.get("status") == "measured"]
    out = {"axes": len(rows), "measured": len(ok),
           "not_measured": dict(collections.Counter(r["status"] for _, _, r in rows if r.get("status") != "measured"))}
    if not ok:
        return out
    for source, field, acc in (("tick marks", "error_pt", "tick_accuracy_pt"),
                               ("grid lines", "grid_error_pt", "grid_accuracy_pt"),
                               ("label centres", "label_centre_error_pt", "label_centre_accuracy_pt")):
        err = {}
        use = [(a, r) for _, a, r in ok if r["from"] == source]
        for ax in "xy":
            for sp in ("linear", "log"):
                v = [e for a, r in use if a == ax and r["space"] == sp for e in r["error_pt"]]
                if v:
                    err.setdefault(ax, {})[sp] = stats_of(v)
        if err:
            out[field] = err
            out[acc] = rnd(2 * max(pctl([abs(e) for a, r in use if a == ax for e in r["error_pt"]], 0.99) for ax in err), 3)
    out["from"] = dict(collections.Counter(r["from"] for _, _, r in ok))
    out["reference_pt"] = rnd(max(r["reference_pt"] for _, _, r in ok), 3)

    def worst(get):
        c = [(get(r), g["probe"], ax) for g, ax, r in ok if get(r)]
        if not c:
            return None
        w = max(c, key=lambda q: q[0]["max_pt"])
        return {"max_pt": w[0]["max_pt"], "share": max(q[0]["share"] for q in c), "probe": w[1], "axis": w[2]}
    out["scale"] = worst(lambda r: r["scale"])
    out["pdfgraph2csv_scale"] = worst(lambda r: (r.get("pdfgraph2csv") or {}).get("scale"))
    out["pdfgraph2csv_ticks_missed"] = sum((r.get("pdfgraph2csv") or {}).get("missed", 0) for _, _, r in ok)
    out["marker_accuracy_pt"] = accuracy_pt
    snaps = collections.Counter()
    snap = {}
    for g, ax, r in ok:
        q, _name = snap_step(r["positions"]) if r["from"] == "tick marks" else (None, None)
        if q and max(map(abs, r["error_pt"])) >= max(SNAP_FRAC * q, TICK_FLOOR_PT) and q > 2 * (accuracy_pt or 0.0):
            snaps[rnd(q, 4)] += 1
    if snaps:
        q, n = snaps.most_common(1)[0]
        if n >= 3:
            snap = {"step_pt": q, "axes": n}
            out["snapped"] = snap
    habits = set()
    sure = [(g, ax, r) for g, ax, r in ok if r["reference_pt"] <= 0.25 * max(map(abs, r["error_pt"]))]
    for ax in "xy":
        # (over every axis of the route: one odd graph is no habit)
        v = [abs(e) for _, a, r in ok if a == ax and r["from"] == "tick marks" for e in r["error_pt"]]
        if v and any(a == ax for _, a, r in sure) and med(v) >= TICK_FLOOR_PT and med(v) > 0.5 * (accuracy_pt or 0.0):
            habits.add("ticks_off_data")
    if any(r["scale"]["max_pt"] >= TICK_FLOOR_PT and r["scale"]["max_pt"] > (accuracy_pt or 0.0) for _, _, r in sure):
        habits.add("scale_from_ticks_worse")
    if snap and sure:
        habits.add("ticks_snapped")
    out["habits"] = sorted(habits)
    return out


SNAP_STEPS = ((0.75, "CSS px"), (0.375, "half a CSS px"), (0.6, "1/120 in"), (0.24, "1/300 in"), (0.12, "1/600 in"),
              (72 / 1200.0, "1/1200 in"), (0.05, "twip"), (72 / 2540.0, "0.01 mm"))


def snap_step(positions):
    """The coarsest device step that the distances between ticks are whole
    multiples of (within 2% of it), and its name; ticks evenly spaced say
    nothing (every distance a multiple of one): (None, None)."""
    ps = sorted(positions)
    gaps = [b - a for a, b in zip(ps, ps[1:])]
    if len(gaps) < 3 or max(gaps) - min(gaps) < 0.02:
        return None, None
    for q, name in SNAP_STEPS:
        if all(abs((p - ps[0]) / q - round((p - ps[0]) / q)) < 0.02 for p in ps):
            return q, name
    return None, None


def tick_probe_section(entries):
    """The tick probes, per route and graph (rep["tick_probes"]): what each
    axis was measured by (from), whose ticks they were (values_of: the
    probe's, or the tool's own labels), the errors, the scale's error read
    from them and pdfgraph2csv's, and how the labels are set."""
    out = {}
    for e in entries:
        if e["set"] != "probes-ticks" or e["stage"] != "original" or e["status"] != "measured":
            continue
        row = out.setdefault(route_label(e), {})
        for g in e["graphs"]:
            axes = {}
            for ax, r in sorted((g.get("ticks") or {}).items()):
                a = axes[ax] = {k: r[k] for k in ("status", "from", "values_of", "labels_set", "reference_pt",
                                                  "label_em_pt", "label_font") if r.get(k)}
                if r.get("status") == "measured":
                    a["error_pt"] = stats_of(r["error_pt"])
                    a["scale"] = {k: r["scale"][k] for k in ("max_pt", "share")}
                    p2 = (r.get("pdfgraph2csv") or {}).get("scale")
                    if p2:
                        a["pdfgraph2csv_scale"] = {k: p2[k] for k in ("max_pt", "share")}
                        for k in ("shift_pt", "shift_varies_pt"):
                            if k in r["pdfgraph2csv"]:
                                a[k] = r["pdfgraph2csv"][k]
            p2 = g.get("pdfgraph2csv") or {}
            row[g["probe"]] = {"status": g.get("status"), "axes": axes, "pdfgraph2csv": p2.get("status"),
                               "points_read": p2.get("truth_points_reported")}
    return out


SHIFT_VARIES_EMS = 0.02  # a row of labels all shifted alike: to within 0.02 of their size


def label_shifts(row):
    """How far pdfgraph2csv takes a route's labels off the true places of
    their numbers where an axis has no tick marks, in sizes of the text (the
    tool sets a label by its box, its capitals or its digits, always the same
    way: the shift grows with the size and with nothing else, 2026-12-25), of
    the tick probes' rows: x (level labels), x45, x90 (turned so many
    degrees; x45_by: placed by their ends or their middles), y, and the font they were measured in ("" where the text is
    drawn as shapes).  A row whose labels are not all shifted alike is left
    out; {} when none is left."""
    out, fonts = {}, set()
    for probe, ax, key in (("labels", "x", "x"), ("turned45", "x", "x45"), ("turned90", "x", "x90"), ("labels", "y", "y")):
        a = ((row.get(probe) or {}).get("axes") or {}).get(ax) or {}
        em, by = a.get("label_em_pt"), a.get("shift_pt")
        if not em or by is None or (a.get("shift_varies_pt") or 0.0) > SHIFT_VARIES_EMS * em:
            continue
        if re.fullmatch(r"[A-Z]?\d+", a.get("label_font") or ""):
            continue                    # (a font that gives no name: its resource's, "F37")
        out[key] = rnd(by / em, DETAIL_DIGITS)
        fonts.add(a.get("label_font") or "")
    if len(fonts) != 1:
        return {}
    if "x45" in out:
        a = row["turned45"]["axes"]["x"]
        out["x45_by"] = "end" if (a.get("labels_set") or {}).get("class") in ("starts_at", "ends_at") else "middle"
    return dict(out, font=fonts.pop())


def labels_not_centred(row):
    """The level x labels of the tick probes set otherwise than centred."""
    k = [(((row.get(p) or {}).get("axes") or {}).get("x") or {}).get("labels_set") or {} for p in ("labels", "inward")]
    return any(q.get("class") not in (None, "centred") for q in k)


TICK_HABITS = {
    "labels_not_centred": "level x labels not centred on their places",
    "ticks_off_data": "tick marks away from the place of their value: half of them by over half the marker accuracy, "
                      "and by 0.01 pt or more",
    "ticks_snapped": "tick marks moved to a device step coarser than the markers'",
    "scale_from_ticks_worse": "a scale read from the tick marks (from the labels' centres where an axis has none) is "
                              "off by more than the markers' accuracy: the scale, not the markers, limits the values "
                              "read",
}


# ------------------------------------------------------------- fingerprints

def tick_length(page):
    ls = []
    for p in page["paints"]:
        if p["segs"] != 2 or p["subpaths"] != 1 or not p["stroked"]:
            continue
        b = p["box"]
        w, h = b[2] - b[0], b[3] - b[1]
        L = max(w, h)
        if min(w, h) < 0.01 and 1.0 <= L <= 12.0:
            ls.append(round(L, 1))
    c = collections.Counter(ls).most_common(1)
    return c[0][0] if c else None


def pattern(names):
    return ",".join(sorted(set(re.sub(r"\d+", "#", n.lstrip("/")) for n in names))) or "-"


def fingerprint(meas, page, ga, cands):
    f = meas["features"]
    info = f.get("info", {})
    feat = {}
    feat["metadata.producer"] = norm_version(info.get("Producer") or f.get("xmp", {}).get("pdf:Producer", "")) or "-"
    feat["metadata.creator"] = norm_version(info.get("Creator") or f.get("xmp", {}).get("xmp:CreatorTool", "")) or "-"
    feat["structure.version"] = f.get("pdf_version")
    feat["structure.object_streams"] = f.get("object_streams")
    feat["structure.xref_stream"] = f.get("xref_stream")
    feat["structure.binary_comment"] = f.get("binary_comment")
    feat["structure.has_id"] = f.get("has_id")
    feat["fonts.names"] = ",".join(sorted(set(x["name"] for x in f.get("fonts", [])))) or "-"
    feat["fonts.types"] = ",".join(sorted(set(x["type"] for x in f.get("fonts", [])))) or "-"
    feat["fonts.subset"] = any(x["subset"] for x in f.get("fonts", []))
    feat["resources.xobjects"] = pattern(page["xobject_names"])
    feat["resources.extgstates"] = pattern(page["extgstate_names"])
    feat["resources.fonts"] = pattern(page["font_resources"])
    big = sorted(page["bigrams"].items(), key=lambda kv: (-kv[1], kv[0]))[:4]
    feat["operators.top_bigrams"] = ";".join(k for k, _ in big)
    feat["operators.cm_used"] = page["ops"].get("cm", 0) > 0
    feat["operators.re_used"] = page["ops"].get("re", 0) > 0
    feat["operators.forms_drawn"] = len(page["forms_drawn"]) > 0
    decs = {int(k): v for k, v in page["decimals"].items()}
    feat["numbers.max_decimals"] = max(decs) if decs else None
    mk = collections.Counter(c["decimals"] for c in cands if c["kind"] == "path")
    feat["numbers.marker_decimals"] = mk.most_common(1)[0][0] if mk else None
    feat["numbers.trailing_zeros"] = page["trailing_zero"] > 0
    feat["numbers.no_leading_zero"] = page["no_leading_zero"] > 0
    cols = []
    for c in cands:
        col = c["fill"] or c["stroke"]
        if col and col not in cols:
            cols.append(col)
    feat["palette.first_colours"] = ",".join(cols[:3]) or "-"
    widths = sorted(set(round(c["width"], 2) for c in cands if c["width"]))
    feat["widths.marker_stroke"] = ",".join("%g" % w for w in widths[:3]) or "-"
    feat["caps_joins"] = ",".join(sorted(set("%s/%s" % (c["cap"], c["join"]) for c in cands if c["stroked"]))) or "-"
    feat["dashes.any"] = any((p.get("dash") or "") not in ("", None) for p in page["paints"])
    circ = [c for c in cands if c["curves"] > 0]
    feat["marker.circle_curves"] = collections.Counter(c["curves"] for c in circ).most_common(1)[0][0] if circ else 0
    feat["marker.drawn_as"] = ",".join(sorted(set(("form" if c["form"] else c["kind"]) for c in cands))) or "-"
    feat["marker.fill_stroke_split"] = bool(ga and ga.get("duplicate_kinds", {}).get("fill+stroke"))
    feat["marked_content"] = ",".join(sorted(page["marked"])) or "-"
    feat["clips"] = "none" if not page["clips"] else ("1" if page["clips"] == 1 else "2-5" if page["clips"] <= 5 else "6+")
    feat["ticks.length_pt"] = tick_length(page)
    mb = page["mediabox"]
    feat["page.size"] = "%gx%g" % (round(mb[2] - mb[0]), round(mb[3] - mb[1]))
    if ga and "plot_box" in ga:
        pb = ga["plot_box"]
        feat["margins.left_bottom_pt"] = "%d,%d" % (round(pb[0] - mb[0]), round(pb[1] - mb[1]))
    else:
        feat["margins.left_bottom_pt"] = None
    return feat


def mutual_info(samples, feature):
    """I(feature; label) / H(label) over the samples (label, features)."""
    n = len(samples)
    if not n:
        return 0.0
    lab = collections.Counter(s[0] for s in samples)
    val = collections.Counter(json.dumps(s[1].get(feature)) for s in samples)
    joint = collections.Counter((s[0], json.dumps(s[1].get(feature))) for s in samples)
    hl = -sum(c / n * math.log2(c / n) for c in lab.values())
    if hl == 0:
        return 0.0
    mi = 0.0
    for (l, v), c in joint.items():
        mi += c / n * math.log2((c / n) / ((lab[l] / n) * (val[v] / n)))
    return mi / hl


class Bayes:
    """Naive Bayes over discrete features (add-one-half smoothing), its
    counts made once per training set."""

    def __init__(self, train, features):
        self.features = features
        self.n = len(train)
        self.labels = collections.Counter(s[0] for s in train)
        self.count = collections.Counter()
        self.vals = collections.defaultdict(set)
        for lab, feats in train:
            for f in features:
                v = json.dumps(feats.get(f))
                self.count[(f, lab, v)] += 1
                self.vals[f].add(v)

    def __call__(self, feats):
        best, bs = None, None
        for l, nl in sorted(self.labels.items()):
            sc = math.log(nl / self.n)
            for f in self.features:
                c = self.count[(f, l, json.dumps(feats.get(f)))]
                sc += math.log((c + 0.5) / (nl + 0.5 * (len(self.vals[f]) + 1)))
            if bs is None or sc > bs:
                best, bs = l, sc
        return best


def classify(train, feats, features):
    return Bayes(train, features)(feats)


CONTROLLED = ("palette.first_colours",)

P2C_NAMES = {"matplotlib": "matplotlib", "seaborn": "matplotlib", "excel": "Excel", "ggplot2": "R (ggplot2)",
             "base-r": "R", "gnuplot": "gnuplot", "matlab": "MATLAB", "octave": "MATLAB"}


# ------------------------------------------------------------------ main

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run", nargs="?")
    ap.add_argument("--convert", default=None, help="rewrite this configuration as this revision writes it "
                    "(to --config-out, else in place), with its details file")
    ap.add_argument("--format", default=None, choices=("human", "json"))
    ap.add_argument("--config-out", default=None)
    ap.add_argument("--merge", default=None)
    ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--p2c-version", default=None,
                    help="the version of the pdfgraph2csv this run would use (results of another are stale)")
    ap.add_argument("--loop", default=None, help="the loop check: pdfgraph2csv's results with the configuration")
    ap.add_argument("--config-path", default=None, help="with --loop: the configuration to add the loop check to")
    a = ap.parse_args()
    if a.convert:
        convert(a.convert, a.config_out)
        return
    run = a.run
    if not run:
        ap.error("RUN_DIR is needed")
    if a.loop:
        loop_check(run, a.loop, a.config_path)
        return
    env = read_json(os.path.join(run, "env.json")) or {}
    truth = read_json(os.path.join(run, "probes", "truth.json"))
    if truth is None:
        sys.exit("analyse: no probes/truth.json in %s" % run)
    catalog = read_catalog(run)
    results = []
    samples = []      # (producer label, features, entry) per graph
    p2c_versions = collections.Counter()
    for e in catalog:
        key = e["key"]
        r = dict(e)
        r["palette"] = e.get("palette") or "tab10"
        meas = read_json(os.path.join(run, "measure", key + ".json"))
        habits = read_json(os.path.join(run, "p2c", key + ".habits.json"))
        r["pdfgraph2csv_run"] = (open(os.path.join(run, "p2c", key + ".status")).read().strip()
                                 if os.path.exists(os.path.join(run, "p2c", key + ".status")) else "not run")
        vf = os.path.join(run, "p2c", key + ".version")
        if os.path.exists(vf):
            v = open(vf, encoding="utf-8").read().split("\t")[0].strip()
            r["pdfgraph2csv_version"] = v
            p2c_versions[v] += 1
            r["pdfgraph2csv_stale"] = bool(a.p2c_version and a.p2c_version != "none" and v != a.p2c_version)
        if meas is None:
            r["status"] = "not measured"
            results.append(r)
            continue
        info = meas["features"].get("info", {})
        r["producer_string"] = info.get("Producer") or meas["features"].get("xmp", {}).get("pdf:Producer") or ""
        r["creator_string"] = info.get("Creator") or ""
        tset = truth["sets"].get(e["set"], [])
        kinds = e["set"] == "probes-kinds"
        graphs = []
        p2c_by_page = collections.defaultdict(list)
        for g in (habits or {}).get("graphs", []):
            p2c_by_page[g["page"]].append(g)
        # (the graph on each page: from the maker's .meta when a route left a
        # graph out, else page n holds graph n)
        pg_graph = [int(x) for x in (e.get("page_graphs") or "").split(",") if x.strip()]
        # (the drawing forms of the whole file, every page: DRAWING_HABITS)
        drawing = collections.Counter()
        for page in meas["pages"]:
            drawing.update(page.get("drawing") or {})
        r["drawing"] = dict(sorted(drawing.items()))
        for page in meas["pages"]:
            gno = pg_graph[page["page"] - 1] if page["page"] <= len(pg_graph) else page["page"]
            if gno > len(tset):
                continue
            t = tset[gno - 1]
            cand_p2c = p2c_by_page.get(page["page"], [])
            # (the graph pdfgraph2csv read on this page with the most points)
            pg2 = max(cand_p2c, key=lambda g: (g.get("points") or {}).get("total", 0), default=None)
            ga, extra = analyse_graph(t, page, pg2, e["set"] == "probes-nan", kinds)
            ga["_t"] = gno - 1
            ga["page"] = page["page"]
            cands = extra[2] if extra else candidates(page)
            ga["features"] = fingerprint(meas, page, ga, cands)
            ga["_p2c"] = pg2
            ga["_page"] = page
            graphs.append(ga)
        offs = fit_offsets(graphs, tset, no_shapes=kinds)
        for ga in graphs:
            t = tset[ga.pop("_t")]
            finish_graph(ga, t, offs)
            pg2 = ga.get("_p2c")
            ga["pdfgraph2csv"] = compare_p2c(t, ga, pg2)
            page = ga.pop("_page")
            if "mapping" in ga:
                ga["ticks"] = analyse_ticks(t, page, ga, pg2)
            if pg2 is not None:
                ga["pdfgraph2csv"]["rules_fired"] = [x["step"] for x in (pg2.get("habit") or {}).get("rules_fired", [])]
            if e["set"] == "probes":
                samples.append((e["producer"], ga["features"], e, ga.pop("_p2c", None)))
        r["graphs"] = graphs
        r["status"] = "measured"
        results.append(r)

    # (the pdfgraph2csv that made the results, not the one found now: the
    # version written into the configuration is the one compared)
    env = dict(env)
    if p2c_versions:
        env["pdfgraph2csv_version_run"] = p2c_versions.most_common(1)[0][0]
    elif env.get("pdfgraph2csv_version") in (None, "", "none"):
        env["pdfgraph2csv_version_run"] = None
    report = build_report(results, samples, env, truth)
    report["pdfgraph2csv_results"] = {
        "versions": dict(p2c_versions), "current": a.p2c_version,
        "stale": sorted(r["key"] for r in results if r.get("pdfgraph2csv_stale")),
        "not_run": sorted(r["key"] for r in results if r.get("pdfgraph2csv_run") == "not run"),
        "producers_option": "none (pdfgraph2csv reads the probes as files of unknown producers)"}
    report["not_measured"] = not_measured(run, results)
    os.makedirs(run, exist_ok=True)
    cfg = build_config(report, env)
    # (the routes grouped by the producer string they leave: worked out
    # from the configuration, so kept in the report only)
    report["producer_summary"] = producer_summary(cfg, env.get("machine_id", "unknown"))
    with open(os.path.join(run, "report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, indent=1, sort_keys=True)
        f.write("\n")
    text = human(report)
    with open(os.path.join(run, "report.txt"), "w", encoding="utf-8") as f:
        f.write(text)
    if a.merge:
        old = read_config(a.merge) if os.path.exists(a.merge) else None
        cfg = merge(old, cfg, env)
    cfg_path = a.config_out or a.merge or os.path.join(run, "pdf-habits.json")
    write_config(cfg, cfg_path)
    if not a.quiet:
        if a.format == "json":
            json.dump(report, sys.stdout, indent=1, sort_keys=True)
            sys.stdout.write("\n")
        elif a.format == "human":
            sys.stdout.write(text)
    print("config: %s" % cfg_path, file=sys.stderr)


# ---------------------------------------------------------------- report

LOSS_ORDER = ["exact", "float32", "rounding", "truncation", "device units", "grid", "computation", "unknown"]


def agg_accuracy(graphs):
    out = {}
    for ax in ("x", "y"):
        rows = [g["accuracy"][ax] for g in graphs if g.get("accuracy", {}).get(ax)]
        if not rows:
            continue
        losses = sorted(set(r.get("loss", "unknown") for r in rows), key=LOSS_ORDER.index)
        out[ax] = dict(max_pt=rnd(max(r["max_pt"] for r in rows), 4),
                       median_pt=rnd(med([r["median_pt"] for r in rows]), 4),
                       loss=losses[-1], losses=losses)
    return out


def build_report(results, samples, env, truth):
    rep = {"format": "pdf-habits-report", "version": 1, "env": env, "producers": {}, "entries": []}
    for r in results:
        e = {k: r.get(k) for k in ("key", "set", "tool", "route", "producer", "stage", "parent", "scale",
                                     "path", "tool_version", "status", "producer_string", "creator_string",
                                     "pdfgraph2csv_run", "pdfgraph2csv_version", "pdfgraph2csv_stale", "palette")}
        e["palette"] = e.get("palette") or "tab10"
        graphs = r.get("graphs", [])
        e["graphs"] = graphs
        e["summary"] = summarise(r, graphs)
        rep["entries"].append(e)
    # per producer route (originals of the main probe set, in tab10)
    by = collections.defaultdict(list)
    for e in rep["entries"]:
        if e["set"] == "probes" and e["stage"] == "original" and e["status"] == "measured" and e["palette"] == "tab10":
            by[route_label(e)].append(e)
    for route, es in sorted(by.items()):
        graphs = [g for e in es for g in e["graphs"]]
        rep["producers"][route] = dict(
            tool=es[0]["tool"], producer=es[0]["producer"], tool_version=es[0]["tool_version"],
            producer_string=es[0]["producer_string"], accuracy=agg_accuracy(graphs),
            summary=es[0]["summary"])
    # the line and bar probes: each route's accuracy on line vertices and bar ends
    rep["kinds"] = {}
    for e in rep["entries"]:
        if e["set"] != "probes-kinds" or e["stage"] != "original" or e["status"] != "measured":
            continue
        row = {}
        for kind, probe in (("line", "lines"), ("bar", "bars")):
            gs = [g for g in e["graphs"] if g["probe"] == probe and g.get("accuracy")]
            drawn = sum(1 for g in gs for p in g.get("points", []) if p.get("kind") == kind and p.get("page"))
            known = sum(1 for g in e["graphs"] if g["probe"] == probe for p in g.get("points", [])
                        if "kind=" + kind in p["tags"])
            if not gs or not drawn:
                cands = sum((g.get("kind_candidates") or {}).get("line_vertices" if kind == "line" else "bar_ends", 0)
                            for g in e["graphs"] if g["probe"] == probe)
                row[kind] = {"status": "not drawn as %ss" % kind if not cands else "no mapping", "known": known}
                continue
            pts = [p for g in gs for p in g["points"] if p.get("kind") == kind]
            err, _, _, _ = error_stats([{"points": pts}])
            sc = med([g["ctm_scale"] for g in gs if g.get("ctm_scale")])
            p99 = [err[ax]["p99"] for ax in ("x", "y") if err.get(ax)]
            acc_pt = rnd(2 * max(p99), 4) if p99 else None
            row[kind] = {"status": "measured", "known": known, "drawn": drawn, "error_pt": err,
                         "accuracy_pt": acc_pt, "ctm_scale": rnd(sc, 6) if sc else None,
                         "accuracy_user": rnd(acc_pt / sc, 4) if acc_pt is not None and sc else None,
                         "decimals": max(((g.get("decimals_by_record") or {}).get(kind) or 0) for g in gs),
                         "loss": sorted(set(g["accuracy"][ax].get("loss") for g in gs for ax in ("x", "y")
                                            if g["accuracy"].get(ax)))}
        rep["kinds"][route_label(e)] = row
    rep["post_and_embed"] = post_embed(rep["entries"])
    rep["dependence"] = dependence(rep["entries"])
    rep["fingerprints"] = fingerprints_section(samples, rep["entries"])
    rep["variation_matrix"] = variation(rep["entries"])
    rep["tick_probes"] = tick_probe_section(rep["entries"])
    rep["direct_writer_check"] = direct_check(rep["entries"], truth)
    rep["nan"] = nan_section(rep["entries"])
    return rep


def route_label(e):
    """A route, with its page scale when it is not 1."""
    return e["route"] + ("" if e.get("scale") in (None, "", "1") else " scale " + e["scale"])


def error_stats(graphs):
    """Robust statistics of the residuals of every point measured (the
    shape offsets taken out): per axis max, median, 95th and 99th
    percentile; the series whose largest error stands out (outliers: over
    OUTLIER_FACTOR times the 95th percentile of the other series' points);
    and the same statistics without them."""
    res = {"x": [], "y": []}
    ser = collections.defaultdict(lambda: {"x": [], "y": []})
    for g in graphs:
        for p in g.get("points", []):
            if "rx" not in p:
                continue
            for ax, k in (("x", "rx"), ("y", "ry")):
                res[ax].append(abs(p[k]))
                ser[p["series"]][ax].append(abs(p[k]))
    out = {}
    for ax in ("x", "y"):
        v = res[ax]
        if v:
            out[ax] = dict(n=len(v), max=rnd(max(v), 4), median=rnd(med(v), 4), p95=rnd(pctl(v, 0.95), 4),
                           p99=rnd(pctl(v, 0.99), 4))
    outliers = []
    for name, d in sorted(ser.items()):
        for ax in ("x", "y"):
            rest = [e for n2, d2 in ser.items() if n2 != name for e in d2[ax]]
            if not d[ax] or len(rest) < 10:
                continue
            ref = pctl(rest, 0.95)
            if max(d[ax]) > max(OUTLIER_FACTOR * ref, OUTLIER_MIN_PT):
                outliers.append(name)
                break
    clean = {}
    for ax in ("x", "y"):
        v = [e for name, d in ser.items() if name not in outliers for e in d[ax]]
        if v:
            clean[ax] = dict(n=len(v), max=rnd(max(v), 4), median=rnd(med(v), 4), p95=rnd(pctl(v, 0.95), 4),
                             p99=rnd(pctl(v, 0.99), 4))
    series_max = {name: rnd(max(d["x"] + d["y"]), 4) for name, d in sorted(ser.items()) if d["x"] or d["y"]}
    return out, outliers, clean, series_max


OUTLIER_FACTOR = 4.0     # a series whose largest error is 4 x the others' 95th percentile
OUTLIER_MIN_PT = 0.005   # and over 0.005 pt: an outlier
FAIL_MEDIAN_PT = 0.5     # a median error over 0.5 pt: the measurement failed
FAIL_DIGITS = 2          # fewer digits kept on the digits probe: the measurement failed


def measurement_status(graphs, err, digits):
    """"ok" or "failed", and why it failed: no probe page, a raster, no
    mapping found, markers far off their places, the digits probe unread
    or keeping under FAIL_DIGITS digits."""
    why = []
    if not graphs:
        return "failed", ["no probe page measured"]
    mapped = [g for g in graphs if g.get("mapping")]
    if not mapped:
        if any(g.get("images") for g in graphs) and not any(g.get("markers_found", 0) > 3 for g in graphs):
            why.append("raster: the probe pages are pictures, no vector markers")
        else:
            why.append("no mapping found: the known points are not among the drawn markers")
    elif len(mapped) < 0.5 * len(graphs):
        why.append("no mapping found on %d of %d probe pages" % (len(graphs) - len(mapped), len(graphs)))
    meds = [err[ax]["median"] for ax in ("x", "y") if err.get(ax)]
    if meds and max(meds) > FAIL_MEDIAN_PT:
        why.append("markers %.3g pt off their places (median error)" % max(meds))
    if mapped and any(g["probe"] == "digits" for g in graphs):
        dk = [v for v in (digits or {}).values() if v is not None]
        if not dk:
            why.append("the digits probe was not read")
        elif min(dk) < FAIL_DIGITS:
            why.append("%d digit kept on the digits probe" % min(dk))
    return ("failed" if why else "ok"), why


def habit_details(graphs):
    """For each habit the probes can show: the points it touched, the points
    it could have touched, the share, and on how many probe pages it was
    seen; with what is particular to it (the separations, corners and
    distances involved, the layout of doubled drawings)."""
    out = {}
    n_graphs = len(graphs)
    pts = [(g, p) for g in graphs for p in g.get("points", [])]

    def entry(affected, eligible, seen, **kw):
        d = dict(points_affected=affected, points_eligible=eligible,
                 fraction=rnd(affected / eligible, 3) if eligible else None,
                 probes_seen=seen, probes=n_graphs)
        d.update(kw)
        return d
    # coincident points drawn once, and the separations involved
    dup = [(g, p) for g, p in pts if any(t.startswith("duplicate=") for t in p["tags"])]
    merged = [(g, p) for g, p in dup if p["status"] == "dropped: coincident point drawn once"]
    if merged:
        by_sep = collections.defaultdict(list)
        for g, p in pts:
            sep = next((t[4:] for t in p["tags"] if t.startswith("sep=")), None)
            if sep is not None:
                by_sep[(id(g), float(sep))].append((g, p))
        twice, once = [], []
        for (gid, sep), pair in by_sep.items():
            g = pair[0][0]
            A = abs(((g.get("mapping") or {}).get("x") or {}).get("A") or 0.0)
            item = (sep, sep * A)
            (twice if all(p["status"] == "drawn" for _, p in pair) else once).append(item)
        sm = min(twice) if twice else None
        lg = max(once) if once else None
        out["coincident_drawn_once"] = entry(
            len(merged), len(dup), len({id(g) for g, _ in merged}),
            smallest_separation_drawn_twice=None if sm is None else {"data": sm[0], "pt": rnd(sm[1], 4)},
            largest_separation_drawn_once=None if lg is None else {"data": lg[0], "pt": rnd(lg[1], 4)},
            exact_duplicates_merged=sum(1 for _, p in merged if "duplicate=exact" in p["tags"]),
            data_axis="x, linear 0..10 (probe 7)")
    # corners left out: which
    corner = [(g, p) for g, p in pts if "corner" in p["tags"]]
    lost = [(g, p) for g, p in corner if p["status"].startswith(("not drawn", "dropped"))
            and p["status"] != "not drawn: missing value"]
    if lost:
        out["corner_points_dropped"] = entry(
            len(lost), len(corner), len({id(g) for g, _ in lost}),
            corners=sorted(set(p.get("corner") or "?" for _, p in lost)),
            series=sorted(set(p["series"] for _, p in lost)))
    # drawn outside the limits: how far
    outside = [(g, p) for g, p in pts if any(t.startswith("outside=") for t in p["tags"])]
    drawn_out = [(g, p) for g, p in outside if p["status"] == "drawn outside the limits"]
    if drawn_out:
        far = [p.get("outside_by") or {} for _, p in drawn_out]
        out["draws_outside_limits"] = entry(
            len(drawn_out), len(outside), len({id(g) for g, _ in drawn_out}),
            furthest_drawn={"data": max((f.get("data") or 0) for f in far), "pt": rnd(max((f.get("pt") or 0) for f in far), 4)},
            nearest_not_drawn=min(((p.get("outside_by") or {}).get("data") or 0 for _, p in outside
                                   if p["status"].startswith("not drawn")), default=None))
    # doubled drawing at single points
    singles = sum(1 for _, p in pts if p.get("single"))
    struct = {}
    for g in graphs:
        for kind, a in (g.get("duplicate_structure") or {}).items():
            s = struct.setdefault(kind, {"points": 0, "graphs": 0, "order": collections.Counter(),
                                         "how": collections.Counter(), "visible_parts": collections.Counter(),
                                         "ratios": []})
            s["points"] += a["points"]
            s["graphs"] += 1
            for k in ("order", "how", "visible_parts"):
                s[k].update(a.get(k) or {})
            s["ratios"] += a.get("size_ratios") or []
    for kind, s in struct.items():
        d = entry(s["points"], singles, s["graphs"])
        d["order"] = s["order"].most_common(1)[0][0] if s["order"] else None
        d["order_counts"] = dict(s["order"])
        if s["visible_parts"]:
            d["visible_parts"] = int(s["visible_parts"].most_common(1)[0][0])
        if s["how"]:
            d["how"] = dict(s["how"])
        if s["ratios"]:
            d["size_ratio"] = rnd(med(s["ratios"]), 3)
            d["size_ratio_range"] = [rnd(min(s["ratios"]), 3), rnd(max(s["ratios"]), 3)]
        out[kind] = d
    # legend samples: every route's legend keys are drawn as markers
    leg = sum((g.get("duplicate_kinds") or {}).get("legend samples", 0) for g in graphs)
    if leg:
        out["legend_samples"] = dict(marks=leg, probes_seen=sum(1 for g in graphs if (g.get("duplicate_kinds") or {}).get("legend samples")),
                                     probes=n_graphs, universal=True,
                                     note="every probe has a legend outside the plot; its keys are drawn as markers by "
                                          "every tool: not a habit of one producer")
    return out


def summarise(r, graphs):
    s = {}
    if r.get("drawing"):
        s["drawing_forms"] = r["drawing"]
    if not graphs:
        s["measurement"] = {"status": "failed", "why": ["no probe page measured"]}
        return s
    s["accuracy"] = agg_accuracy(graphs)
    decs = [g.get("decimals_written") for g in graphs if g.get("decimals_written") is not None]
    s["decimals_written"] = max(decs) if decs else None
    steps = [g["step_from_decimals_pt"] for g in graphs if g.get("step_from_decimals_pt")]
    s["step_after_transforms_pt"] = max(steps) if steps else None
    # the decimals apart (the most over the pages), and pdfgraph2csv's
    # stream decimals of the streams the markers are drawn in
    dd = {}
    for g in graphs:
        for k, v in (g.get("decimals") or {}).items():
            if v is not None:
                dd[k] = max(dd.get(k, v), v)
    s["decimals"] = dd
    cds = [g.get("coordinate_decimals") for g in graphs if g.get("mapping") and g.get("coordinate_decimals") is not None]
    s["coordinate_decimals"] = max(cds) if cds else None
    s["coordinate_decimals_by_page"] = dict(collections.Counter(str(x) for x in cds))
    scales = [g["ctm_scale"] for g in graphs if g.get("ctm_scale")]
    s["ctm_scale"] = rnd(med(scales), 6) if scales else None
    err, outliers, clean, series_max = error_stats(graphs)
    s["error_pt"] = err
    s["outlier_series"] = outliers
    s["error_pt_without_outliers"] = clean
    s["series_max_error_pt"] = series_max
    # the step the positions are good to: twice the 99th percentile error
    # (a rounding to a step q leaves errors up to q / 2), the outlier series
    # left out; in page points and in the units of the drawing space (the
    # page step over the CTM scale the markers are placed in)
    use = clean or err
    p99 = [use[ax]["p99"] for ax in ("x", "y") if use.get(ax)]
    s["accuracy_pt"] = rnd(2 * max(p99), 4) if p99 else None
    s["accuracy_user"] = rnd(s["accuracy_pt"] / s["ctm_scale"], 4) if s["accuracy_pt"] is not None and s["ctm_scale"] else None
    s["ticks"] = tick_summary(graphs, s["accuracy_pt"])
    qs = collections.Counter()
    for g in graphs:
        for ax in ("x", "y"):
            q = g.get("quantisation", {}).get(ax, {})
            if q.get("step_pt"):
                qs["%s (%s)" % (q["step_pt"], q["kind"])] += 1
    s["quantisation"] = qs.most_common(1)[0][0] if qs else None
    dg = [g["digits_kept"] for g in graphs if g.get("digits_kept")]
    s["digits_kept"] = dg[0] if dg else None
    dk = collections.Counter()
    for g in graphs:
        dk.update(g.get("duplicate_kinds", {}))
    s["duplicate_kinds"] = dict(dk)
    st, why = measurement_status(graphs, err, s["digits_kept"])
    s["measurement"] = {"status": st, "why": why}
    status = collections.Counter()
    problems = []
    for g in graphs:
        for p in g.get("points", []):
            status[p["status"]] += 1
            if p["status"] not in ("drawn", "not drawn: outside the limits (clipped)", "not drawn: missing value",
                                   "drawn outside the limits, clipped away (in the content, not seen)"):
                problems.append("%s %s (%s): %s" % (p["id"], p["series"], ",".join(p["tags"]), p["status"]))
    s["point_status"] = dict(status)
    s["point_problems"] = problems[:40]
    s["habit_details"] = habit_details(graphs)
    offs = {}
    for g in graphs:
        for k, v in g.get("series_offset_pt", {}).items():
            offs.setdefault(k, v)
    s["series_offsets_pt"] = offs
    p = [g.get("pdfgraph2csv", {}) for g in graphs]
    dist = collections.Counter()
    dist_p2c = collections.Counter()
    for x in p:
        dist.update(x.get("digits_minus_supported") or {})
        dist_p2c.update(x.get("digits_minus_supported_floor") or {})
    res_checks = [x["resolution_check"] for x in p if x.get("resolution_check")]
    s["pdfgraph2csv"] = dict(
        graphs_read=sum(1 for x in p if x.get("status") == "read"),
        truth_points_reported=sum(x.get("truth_points_reported", 0) for x in p),
        drawn_points=sum(1 for g in graphs for q in g.get("points", []) if q.get("page")),
        missed=sum(len(x.get("drawn_but_not_reported", [])) for x in p),
        extra=sum(x.get("extra_points", 0) for x in p),
        colours_matched=sum(x.get("colours_matched", 0) for x in p),
        colours_compared=sum(x.get("colours_compared", 0) for x in p),
        digits_above_supported=sum(sum(x.get("digits_above_supported", {}).values()) for x in p),
        digits_minus_supported=dict(sorted(dist.items(), key=lambda kv: int(kv[0]))),
        digits_minus_supported_floor=dict(sorted(dist_p2c.items(), key=lambda kv: int(kv[0]))),
        digits_convention=DIGITS_CONVENTION,
        resolution_check={"pages": len(res_checks),
                          "agree": sum(1 for c in res_checks if c.get("agrees")),
                          "disagree": [c for c in res_checks if not c.get("agrees")][:4]},
        examples=[ex for x in p for ex in x.get("digits_above_supported_examples", [])][:4],
        tool_guess=sorted(set(str(x.get("tool_guess")) for x in p if x.get("status") == "read")),
        centre_offset_pt={k: v for x in p for k, v in x.get("centre_offset_pt", {}).items()},
        marker_offsets=marker_offsets([x.get("marker_offsets") or {} for x in p]),
        rules_fired=sorted(set(r for x in p for r in x.get("rules_fired", []))))
    errs = {ax: [x["error_" + ax]["max"] for x in p if x.get("error_" + ax)] for ax in ("x", "y")}
    s["pdfgraph2csv"]["max_error_by_probe"] = {
        g["probe"]: {ax: g["pdfgraph2csv"].get("error_" + ax, {}).get("max") for ax in ("x", "y")}
        for g in graphs if g.get("pdfgraph2csv", {}).get("status") == "read"}
    tols = []
    for ax in ("x", "y"):
        a = s["accuracy"].get(ax)
        if a:
            tols.append(max(1.5 * a["max_pt"], 0.5 * (s["step_after_transforms_pt"] or 0)))
    s["tolerance_pt"] = rnd(max(tols), 2) if tols else None
    return s


def post_embed(entries):
    """The loss a post-processor or an embedding adds: its marker centres
    against the original's, after the best affine fit between the two
    (a page moved or scaled is not a loss)."""
    by_key = {e["key"]: e for e in entries}
    out = []
    for e in entries:
        if e["stage"] == "original" or e["status"] != "measured":
            continue
        par = by_key.get(e["parent"])
        if not par or par["status"] != "measured":
            continue
        dev = {"x": [], "y": []}
        lost = gained = 0
        for g0, g1 in zip(par["graphs"], e["graphs"]):
            p0 = {p["id"]: p for p in g0.get("points", [])}
            p1 = {p["id"]: p for p in g1.get("points", [])}
            pairs = [(p0[i]["page"], p1[i]["page"]) for i in p0 if p0[i].get("page") and p1.get(i, {}).get("page")]
            lost += sum(1 for i in p0 if p0[i]["status"] == "drawn" and p1.get(i, {}).get("status") != "drawn")
            gained += sum(1 for i in p1 if p1[i]["status"] == "drawn" and p0.get(i, {}).get("status") != "drawn")
            if len(pairs) < 3:
                continue
            for ax in (0, 1):
                f = lsq([a[ax] for a, _ in pairs], [b[ax] for _, b in pairs])
                if not f:
                    continue
                for a, b in pairs:
                    # in the original's points
                    dev["xy"[ax]].append(abs((b[ax] - f[1]) / f[0] - a[ax]))
        out.append(dict(key=e["key"], stage=e["stage"], parent=e["parent"], route=e["route"], scale=e.get("scale"),
                        set=e["set"], producer_string=e.get("producer_string") or "",
                        creator_string=e.get("creator_string") or "",
                        parent_producer_string=par.get("producer_string") or "",
                        parent_creator_string=par.get("creator_string") or "",
                        added_max_pt={ax: rnd(max(v), 3) if v else None for ax, v in dev.items()},
                        added_median_pt={ax: rnd(med(v), 3) if v else None for ax, v in dev.items()},
                        added_p95_pt={ax: rnd(pctl(v, 0.95), 3) if v else None for ax, v in dev.items()},
                        points_lost=lost, points_gained=gained,
                        tool_max_pt={ax: (par["summary"].get("accuracy", {}).get(ax) or {}).get("max_pt")
                                     for ax in ("x", "y")},
                        total_max_pt={ax: (e["summary"].get("accuracy", {}).get(ax) or {}).get("max_pt")
                                      for ax in ("x", "y")}))
    return out


def dependence(entries):
    """Loss against page scale (the scale variants), point count (probe 5:
    300 points against probe 6: 30) and data range (probes 2-5)."""
    scale = []
    for e in entries:
        if e["status"] != "measured" or e["set"] != "probes" or not e.get("scale") or e["scale"] in ("", "1"):
            if not (e.get("scale") == "1" and any(x.get("parent_scale") for x in [])):
                pass
        if (e["status"] == "measured" and e["set"] == "probes" and e["stage"] == "original"
                and e.get("scale") not in (None, "")):
            a = e["summary"].get("accuracy", {})
            scale.append(dict(route=e["route"], scale=e["scale"], stage=e["stage"],
                              max_pt={ax: (a.get(ax) or {}).get("max_pt") for ax in ("x", "y")},
                              step_pt=e["summary"].get("step_after_transforms_pt"),
                              quantisation=e["summary"].get("quantisation")))
    count, rng = [], []
    for e in entries:
        if e["status"] != "measured" or e["set"] != "probes" or e["stage"] != "original" or \
                e.get("palette", "tab10") != "tab10":
            continue
        gs = {g["probe"]: g for g in e["graphs"]}
        row = {"route": e["route"]}
        for p in ("grid", "few"):
            g = gs.get(p)
            if g and g.get("accuracy"):
                row[p] = dict(max_pt=max((g["accuracy"].get(ax) or {}).get("max_pt") or 0 for ax in ("x", "y")),
                              drawn=sum(1 for q in g["points"] if q["status"] == "drawn"),
                              known=len(g["points"]))
        count.append(row)
        row2 = {"route": e["route"]}
        for p in ("large", "small", "log", "grid"):
            g = gs.get(p)
            if g and g.get("accuracy"):
                row2[p] = {ax: dict(max_pt=(g["accuracy"].get(ax) or {}).get("max_pt"),
                                    max_relative=(g["accuracy"].get(ax) or {}).get("max_relative"))
                           for ax in ("x", "y")}
        rng.append(row2)
    return {"page_scale": scale, "point_count": count, "data_range": rng}


SURVIVING_DEFAULT = ("fonts.names", "fonts.types", "operators.top_bigrams", "marker.circle_curves", "caps_joins",
                     "widths.marker_stroke", "ticks.length_pt", "margins.left_bottom_pt", "page.size",
                     "numbers.marker_decimals", "marker.drawn_as", "palette.first_colours")


def classifier_table(samples, features, label_of):
    """Naive Bayes counts (as Bayes uses them) of the samples: labels and,
    per feature, label and value (json.dumps of the feature value), the
    count."""
    labels = collections.Counter(label_of(s) for s in samples)
    counts = {}
    values = {}
    for f in features:
        c = collections.defaultdict(collections.Counter)
        vals = set()
        for s in samples:
            v = json.dumps(s[1].get(f))
            c[label_of(s)][v] += 1
            vals.add(v)
        counts[f] = {lab: dict(cc) for lab, cc in sorted(c.items())}
        values[f] = sorted(vals)
    return {"labels": dict(sorted(labels.items())), "counts": counts, "values": values}


def fingerprints_section(samples, entries):
    if not samples:
        return {}
    # (the main probes are drawn in tab10 by every tool: their palette tells
    # nothing and is left out of the classifier; the default-palette set,
    # when drawn, judges the palette evidence)
    tab = [s for s in samples if (s[2].get("palette") or "tab10") == "tab10"]
    dflt = [s for s in samples if s[2].get("palette") == "default"]
    if not tab:
        tab = samples
    features = sorted(f for f in tab[0][1] if f not in CONTROLLED)
    table = {}
    for f in features + list(CONTROLLED):
        vals = collections.defaultdict(set)
        for lab, feats, e, _ in (tab if f not in CONTROLLED else (dflt or tab)):
            vals[route_label(e)].add(json.dumps(feats.get(f)))
        table[f] = {r: sorted(v) for r, v in sorted(vals.items())}
    info = {f: rnd(mutual_info([(s[0], s[1]) for s in tab], f), 3) for f in features}
    if dflt:
        info["palette.first_colours"] = rnd(mutual_info([(s[0], s[1]) for s in dflt], "palette.first_colours"), 3)
    # survival through post-processing and embedding
    by_key = {e["key"]: e for e in entries}
    surv = collections.defaultdict(lambda: collections.defaultdict(lambda: [0, 0]))
    for e in entries:
        if e["stage"] == "original" or e["status"] != "measured":
            continue
        par = by_key.get(e["parent"])
        if not par or par["status"] != "measured":
            continue
        for g0, g1 in zip(par["graphs"], e["graphs"]):
            for f in features + list(CONTROLLED):
                c = surv[f][e["stage"]]
                c[1] += 1
                if g0["features"].get(f) == g1["features"].get(f):
                    c[0] += 1
    survival = {f: {st: rnd(c[0] / c[1], 3) for st, c in sorted(d.items())} for f, d in surv.items()}
    # held-out files: leave one file out, per graph
    files = sorted(set(s[2]["key"] for s in tab))
    confusion = collections.defaultdict(collections.Counter)
    for k in files:
        train = [(s[0], s[1]) for s in tab if s[2]["key"] != k]
        test = [s for s in tab if s[2]["key"] == k]
        if not train:
            continue
        model = Bayes(train, features)
        for lab, feats, e, _ in test:
            confusion[lab][model(feats)] += 1
    total = sum(sum(c.values()) for c in confusion.values())
    right = sum(c[l] for l, c in confusion.items())
    ambiguous = collections.Counter()
    for l, c in confusion.items():
        for p, n in c.items():
            if p != l:
                ambiguous[tuple(sorted((l, p)))] += n
    # the tiers: metadata alone, then resources, fonts, palettes and
    # decimals, then operator patterns
    tiers = {"1 metadata": ["metadata.producer", "metadata.creator"],
             "2 resources, fonts, palettes, decimals": ["resources.xobjects", "resources.extgstates",
                                                        "resources.fonts", "fonts.names", "fonts.types",
                                                        "palette.first_colours", "numbers.marker_decimals",
                                                        "numbers.max_decimals"],
             "3 operator patterns": ["operators.top_bigrams", "operators.cm_used", "operators.re_used",
                                     "operators.forms_drawn", "marker.circle_curves", "marker.drawn_as",
                                     "caps_joins", "widths.marker_stroke", "clips", "ticks.length_pt"]}
    tier_acc = {}
    used = []
    for name in sorted(tiers):
        used = used + [f for f in tiers[name] if f in features]
        ok = n = 0
        for k in files:
            model = Bayes([(s[0], s[1]) for s in tab if s[2]["key"] != k], used)
            for lab, feats, e, _ in [s for s in tab if s[2]["key"] == k]:
                n += 1
                ok += model(feats) == lab
        tier_acc[name] = rnd(ok / n, 3) if n else None
    # pdfgraph2csv's guess and its weights: the palette evidence judged on
    # the default-palette probes alone, the rest on the tab10 probes
    guess = collections.defaultdict(collections.Counter)
    ev = collections.defaultdict(lambda: [None, 0, 0])
    for lab, feats, e, pg in tab:
        if pg is None:
            continue
        h = pg.get("habit") or {}
        expect = P2C_NAMES.get(e["tool"], "")
        got = h.get("tool_guess") or ""
        guess[expect or "(none of its nine)"][got or "(no guess)"] += 1
    for lab, feats, e, pg in samples:
        if pg is None:
            continue
        is_dflt = e.get("palette") == "default"
        h = pg.get("habit") or {}
        expect = P2C_NAMES.get(e["tool"], "")
        for line in h.get("tool_evidence", []):
            m = re.match(r"(.+?) \+([\d.]+): (.*)", line)
            if not m:
                continue
            tool, w, why = m.group(1), float(m.group(2)), re.sub(r"\d+", "N", m.group(3))
            if ("palette" in why) != is_dflt and dflt:
                continue          # (palette evidence on default probes only; the rest on tab10)
            if is_dflt and not dflt:
                continue
            k = "%s: %s" % (tool, why)
            ev[k][0] = w
            if tool == expect:
                ev[k][1] += 1
            else:
                ev[k][2] += 1
    guess_d = collections.defaultdict(collections.Counter)
    for lab, feats, e, pg in dflt:
        if pg is None:
            continue
        expect = P2C_NAMES.get(e["tool"], "")
        guess_d[expect or "(none of its nine)"][(pg.get("habit") or {}).get("tool_guess") or "(no guess)"] += 1
    weights = {}
    for k, (w, tp, fp) in sorted(ev.items()):
        if "palette" in k and not dflt:
            weights[k] = dict(current=w, fired_right=tp, fired_wrong=fp, proposed=None,
                              note="not judged: the probes give every tool the tab10 palette "
                                   "(--palettes default draws a set to judge it on)")
            continue
        prop = max(0.5, min(3.0, 1.0 + math.log2((tp + 0.5) / (fp + 0.5))))
        weights[k] = dict(current=w, fired_right=tp, fired_wrong=fp, proposed=rnd(prop, 2))
        if "palette" in k:
            weights[k]["judged_on"] = "default-palette probes"
    g_total = sum(sum(c.values()) for c in guess.values())
    g_right = sum(c[l if l != "(none of its nine)" else "(no guess)"] for l, c in guess.items())
    gd_total = sum(sum(c.values()) for c in guess_d.values())
    gd_right = sum(c[l if l != "(none of its nine)" else "(no guess)"] for l, c in guess_d.items())
    # a classifier pdfgraph2csv can use to narrow the routes a PDF came
    # from: naive Bayes counts per route, on the features that survive the
    # converters (judged on the post-processed and embedded copies when
    # there are any, else the features known to survive), the palette from
    # the default-palette probes
    # (the features a converter keeps: fonts, operator patterns, marker
    # curve counts, caps and joins, sizes; their survival of the
    # post-processors and embeddings, when measured, is given beside them)
    surviving = sorted(f for f in SURVIVING_DEFAULT if f in features or f in CONTROLLED)
    how = ("features that survive conversion (fonts, operator bigrams, marker circle curves, caps and joins, "
           "stroke widths, tick lengths, margins, page size, marker decimals, how markers are drawn; the "
           "palette from the default-palette probes)")
    if not dflt:
        surviving = [f for f in surviving if f not in CONTROLLED]
    plain = [f for f in surviving if f not in CONTROLLED]
    clf = classifier_table(tab, plain, lambda s: route_label(s[2]))
    if dflt and "palette.first_colours" in surviving:
        pc = classifier_table(dflt, ["palette.first_colours"], lambda s: route_label(s[2]))
        clf["counts"].update(pc["counts"])
        clf["values"].update(pc["values"])
        clf["palette_labels"] = pc["labels"]
    # (held out: one probe page left out at a time - a route has one file
    # of probes, so a file left out would take its label with it; the
    # routes among which the one left out was taken for another, too)
    ok = n = 0
    mixed = collections.Counter()
    for i, s in enumerate(tab):
        train = [(route_label(x[2]), x[1]) for j, x in enumerate(tab) if j != i]
        if not train:
            continue
        got = Bayes(train, plain)(s[1])
        n += 1
        if got == route_label(s[2]):
            ok += 1
        else:
            mixed[tuple(sorted((got, route_label(s[2]))))] += 1
    clf.update({"type": "naive_bayes", "label": "route (as the producers keys)", "features": surviving,
                "features_chosen_by": how, "smoothing": 0.5,
                "survival": {f: survival.get(f) for f in surviving if survival.get(f)},
                "score": "log(labels[L] / N) + sum over features f of log((counts[f][L][v] + 0.5) / "
                         "(labels[L] + 0.5 * (len(values[f]) + 1))), v = json.dumps(value)",
                "held_out_accuracy": rnd(ok / n, 3) if n else None,
                "held_out": "leave one probe page out (palette left out)",
                "routes_not_told_apart": [dict(pair=list(p), confusions=k) for p, k in mixed.most_common(12)]})
    return {"label": "producer of record (the program that wrote the PDF)",
            "features": features, "values_by_route": table, "information_value": info,
            "survival": survival, "confusion": {l: dict(c) for l, c in sorted(confusion.items())},
            "held_out_accuracy": rnd(right / total, 3) if total else None,
            "tier_accuracy": tier_acc,
            "ambiguous_pairs": [dict(pair=list(p), confusions=n) for p, n in ambiguous.most_common(8)],
            "existing_guess": {"confusion": {l: dict(c) for l, c in sorted(guess.items())},
                               "accuracy": rnd(g_right / g_total, 3) if g_total else None,
                               "default_palette_confusion": {l: dict(c) for l, c in sorted(guess_d.items())},
                               "default_palette_accuracy": rnd(gd_right / gd_total, 3) if gd_total else None,
                               "evidence_weights": weights},
            "classifier": clf,
            "samples": len(tab), "default_palette_samples": len(dflt), "files": len(files)}


def variation(entries):
    """Route (with its page scale and probe set) against stage."""
    m = collections.defaultdict(lambda: collections.defaultdict(str))
    stages = set()
    for e in entries:
        route = e["route"] + ("" if e.get("scale") in (None, "", "1") else " scale " + e["scale"]) + \
            ("" if e["set"] == "probes" else " (" + e["set"] + ")") + \
            ("" if e.get("palette", "tab10") == "tab10" else " (default palette)")
        st = e["stage"]
        stages.add(st)
        if e["status"] != "measured":
            cell = e["status"]
        else:
            drawn = sum(1 for g in e["graphs"] for p in g.get("points", []) if p.get("page"))
            cell = "%d pts" % drawn if drawn else "no map"
        m[route][st] = cell
    order = ["original"] + sorted(s for s in stages if s != "original")
    return {"stages": [s for s in order if s in stages], "cells": {r: dict(v) for r, v in sorted(m.items())}}


DIRECT_BOX = (60.0, 50.0, 420.0, 320.0)     # variants.py BOX
DIRECT_TRIANGLES = "grid"                   # its TRIANGLES: box centre 2/3 pt above the point
DIRECT_SHIFTED = (6, 0.25)                  # its SHIFTED_TICKS: the y ticks of graph 6
DIRECT_TRIANGLE_PT = 2 / 3.0


def direct_tick_probes(graphs, step):
    """The tick probes of the direct writer: every axis measured by what it
    was drawn with, its marks exact, the x labels found as set (level:
    centred, the years 0.4 pt off; 45 degrees: by their ends; 90: centred)."""
    G = {g["probe"]: g.get("ticks") or {} for g in graphs}
    kind = {"inward": "tick marks", "crossing": "tick marks", "grid": "grid lines"}
    drawn = [(kind.get(p, "label centres"), r) for p, a in G.items() for r in a.values()]
    x = {p: (a.get("x") or {}).get("labels_set") or {} for p, a in G.items()}
    want = {"labels": "centred", "turned45": "ends_at", "turned90": "centred", "years": "centred", "inward": "centred"}
    return {
        "tick probes: every axis measured by what it shows": len(drawn) == 14 and all(r.get("from") == k for k, r in drawn),
        "tick probes: marks and grid lines exact": all(
            max(map(abs, r.get("error_pt") or [9.9])) <= 2 * step for k, r in drawn if k != "label centres"),
        "tick probes: labels found as set": all(x.get(p, {}).get("class") == c for p, c in want.items()),
        "tick probes: the years' labels 0.4 pt off, the others not": bool(x.get("years")) and
            abs(x["years"].get("median_pt", 9.9) - 0.4) <= 0.01 and abs(x.get("labels", {}).get("median_pt", 9.9)) <= 0.01}


def direct_ticks(graphs, dec, scale):
    """The ticks of the direct writer as found, against those written:
    (axes measured, largest error of a tick's place, largest difference of
    its error from the one drawn, largest scale error of the axes drawn
    right, the shifted axis's own)."""
    n, place, diff, right, off = 0, 0.0, 0.0, 0.0, None
    for g in graphs:
        for ax, r in (g.get("ticks") or {}).items():
            if r.get("status") != "measured":
                continue
            n += 1
            lo_, hi_ = (DIRECT_BOX[0], DIRECT_BOX[2]) if ax == "x" else (DIRECT_BOX[1], DIRECT_BOX[3])
            shift = DIRECT_SHIFTED[1] if (g["graph"], ax) == (DIRECT_SHIFTED[0], "y") else 0.0
            k = r["ticks"] - 1
            for pos, e in zip(r["positions"], r["error_pt"]):
                j = round((pos - shift - lo_) / (hi_ - lo_) * k)
                true = lo_ + j / k * (hi_ - lo_)
                want = float("%.*f" % (dec, (true + shift) / scale)) * scale
                place = max(place, abs(pos - want))
                diff = max(diff, abs(e - (want - true)))
            if shift:
                off = r["scale"]
            else:
                right = max(right, r["scale"]["max_pt"])
    return n, place, diff, right, off


def direct_expected(t, pt, dec, scale):
    """Where the direct writer put a point's marker (variants.direct_page):
    the page centre of its square, or of its triangle's box, as written."""
    x0, y0, x1, y1 = DIRECT_BOX
    out = []
    for ax, lo_, hi_ in (("x", x0, x1), ("y", y0, y1)):
        log = t[ax + "scale"] == "log"
        lim = t[ax + "lim"]
        u0, u1 = tr(lim[0], log), tr(lim[1], log)
        P = lo_ + (tr(pt[ax], log) - u0) / (u1 - u0) * (hi_ - lo_)
        if pt["series"] == DIRECT_TRIANGLES:
            lo2, hi2 = (2.0, 2.0) if ax == "x" else (4 / 3.0, 8 / 3.0)
            out.append((float("%.*f" % (dec, (P - lo2) / scale)) + float("%.*f" % (dec, (P + hi2) / scale))) / 2 * scale)
            continue
        a = float("%.*f" % (dec, (P - 2.0) / scale)) * scale
        w = float("%.*f" % (dec, 4.0 / scale)) * scale
        out.append((a + (a + w)) / 2 if False else a + w / 2)
    return out


def direct_check(entries, truth):
    """The analyser against the direct writer, whose output is known
    exactly: every marker found at the very position written (to 1e-7 pt),
    the decimals and the step found, the fitted mapping the writer's own,
    and the loss found no more than the writer's rounding."""
    out = []
    for e in entries:
        if e["tool"] != "direct" or e["status"] != "measured" or e["stage"] != "original":
            continue
        want = re.search(r"d(\d+)", e["route"])
        dec = int(want.group(1))
        scale = float(e.get("scale") or 1)
        tset = truth["sets"][e["set"]]
        worst_pos = 0.0
        worst_loss = 0.0
        map_err = 0.0
        missing = 0
        for g in e["graphs"]:
            t = tset[g["graph"] - 1]
            by_id = {p["id"]: p for p in t["points"]}
            for r in g.get("points", []):
                pt = by_id[r["id"]]
                if pt["x"] is None or pt["y"] is None:
                    continue
                if not r.get("page"):
                    missing += 1
                    continue
                if not r.get("single"):
                    continue     # (a site shared with a near-duplicate: its centre is their mean)
                ex = direct_expected(t, pt, dec, scale)
                worst_pos = max(worst_pos, abs(r["page"][0] - ex[0]), abs(r["page"][1] - ex[1]))
            m = g.get("mapping")
            if m:
                for ax, (lo_, hi_) in (("x", (DIRECT_BOX[0], DIRECT_BOX[2])), ("y", (DIRECT_BOX[1], DIRECT_BOX[3]))):
                    log = t[ax + "scale"] == "log"
                    u0, u1 = tr(t[ax + "lim"][0], log), tr(t[ax + "lim"][1], log)
                    A = (hi_ - lo_) / (u1 - u0)
                    B = lo_ - A * u0
                    for u in (u0, u1):
                        map_err = max(map_err, abs((m[ax]["A"] * u + m[ax]["B"]) - (A * u + B)))
                    for r in g.get("points", []):
                        pt = by_id[r["id"]]
                        if r.get("page") and pt["inside"] and pt[ax] is not None:
                            i = 0 if ax == "x" else 1
                            o = DIRECT_TRIANGLE_PT if ax == "y" and pt["series"] == DIRECT_TRIANGLES else 0.0
                            worst_loss = max(worst_loss, abs(direct_expected(t, pt, dec, scale)[i] - o -
                                                             (A * tr(pt[ax], log) + B)))
        s = e["summary"]
        acc = s.get("accuracy", {})
        found = max((acc.get(ax) or {}).get("max_pt") or 0 for ax in ("x", "y"))
        step = 10.0 ** -dec * scale
        checks = {
            "every marker found": missing == 0,
            "positions exact (1e-7 pt, points alone at their place)": worst_pos <= 1e-7,
            "decimals found": s.get("decimals_written") == dec,
            "step found": s.get("step_after_transforms_pt") is not None
                          and abs(s["step_after_transforms_pt"] - step) <= 1e-6 * step,
            "mapping within one step": map_err <= step,
            "loss found within the writer's rounding": found <= worst_loss + map_err + 1e-9,
        }
        if e["set"] == "probes-ticks" and e.get("pdfgraph2csv_run") == "ok":
            checks.update(direct_tick_probes(e["graphs"], step))
        if e["set"] == "probes":
            o = (s.get("series_offsets_pt") or {}).get(DIRECT_TRIANGLES)
            checks["the triangles' offset found"] = bool(o) and max(abs(o[0]), abs(o[1] - DIRECT_TRIANGLE_PT)) <= step + 5e-5
            if e.get("pdfgraph2csv_run") == "ok":       # (the labels' numbers are pdfgraph2csv's)
                nt, place, diff, right, off = direct_ticks(e["graphs"], dec, scale)
                checks["the ticks of every axis found"] = nt == 2 * len(e["graphs"])
                checks["ticks exact (1e-6 pt)"] = place <= 1e-6
                checks["tick errors found within one step"] = diff <= step
                checks["the shifted ticks found, on their axis only"] = (
                    off is not None and abs(off["max_pt"] - DIRECT_SHIFTED[1]) <= 2 * step and right <= 2 * step)
        out.append(dict(route=e["route"], set=e["set"], scale=e.get("scale"), decimals_written=s.get("decimals_written"),
                        expected_decimals=dec, step_pt=s.get("step_after_transforms_pt"), expected_step_pt=rnd(step, 6),
                        position_error_pt=rnd(worst_pos, 3), mapping_error_pt=rnd(map_err, 3),
                        writer_loss_pt=rnd(worst_loss, 4), found_loss_pt=found, missing=missing,
                        checks=checks, passed=all(checks.values())))
    return out


def nan_section(entries):
    out = []
    for e in entries:
        if e["set"] != "probes-nan" or e["stage"] != "original":
            continue
        row = dict(route=e["route"], status=e["status"])
        if e["status"] == "measured" and e["graphs"]:
            pts = e["graphs"][0].get("points", [])
            row["points"] = {p["id"]: p["status"] for p in pts}
            row["ordinary_after_gap_drawn"] = all(p["status"] == "drawn" for p in pts if "ordinary" in p["tags"])
        out.append(row)
    return out


# ------------------------------------------------------------------ human

def human(rep):
    L = []
    env = rep.get("env", {})
    L.append("pdf-habits report")
    L.append("=================")
    L.append("machine: %s; %s" % (env.get("os", "?"), env.get("machine", "?")))
    L.append("date: %s; pdfgraph2csv: %s (%s)" % (env.get("date", "?"), env.get("pdfgraph2csv_version", "?"),
                                                 env.get("pdfgraph2csv", "?")))
    L.append("")
    L.append("Accuracy per producer route (the main probe set, as each tool wrote it)")
    L.append("  route                                    decimals step(pt)  quantisation          max|res| x/y (pt)    loss                     tolerance(pt) digits kept x/y")
    for e in rep["entries"]:
        if e["set"] != "probes" or e["stage"] != "original" or e["status"] != "measured":
            continue
        if e.get("scale") not in (None, "", "1") or e.get("palette", "tab10") != "tab10":
            continue
        s = e["summary"]
        a = s.get("accuracy", {})
        mx = "/".join("%s" % ((a.get(ax) or {}).get("max_pt")) for ax in ("x", "y"))
        lx, ly = ((a.get(ax) or {}).get("loss", "-") for ax in ("x", "y"))
        loss = lx if lx == ly else lx + "/" + ly
        dk = s.get("digits_kept") or {}
        if not a:
            L.append("  %-40s no vector markers found (a raster, or no probe drawn)" % e["route"][:40])
            continue
        L.append("  %-40s %-8s %-9s %-21s %-20s %-24s %-13s %s" % (
            e["route"][:40], s.get("decimals_written"), s.get("step_after_transforms_pt"),
            (s.get("quantisation") or "-")[:21], mx, loss[:24], s.get("tolerance_pt"),
            "%s/%s" % (dk.get("x") or "-", dk.get("y") or "-") if dk else "-"))
    L.append("")
    L.append("Accuracy in drawing-space units, robust errors and measurement status")
    L.append("  route                                    ctm scale  acc(pt)   acc(user)  p95 x/y (pt)        p99 x/y (pt)        "
             "decimals path/cm/stream  status")
    for e in rep["entries"]:
        if e["set"] != "probes" or e["stage"] != "original" or e["status"] != "measured" or \
                e.get("scale") not in (None, "", "1") or e.get("palette", "tab10") != "tab10":
            continue
        s = e["summary"]
        er = s.get("error_pt") or {}
        dd = s.get("decimals") or {}
        ms = s.get("measurement") or {}
        L.append("  %-40s %-10s %-9s %-10s %-19s %-19s %-24s %s" % (
            e["route"][:40], s.get("ctm_scale"), s.get("accuracy_pt"), s.get("accuracy_user"),
            "/".join(str((er.get(ax) or {}).get("p95")) for ax in ("x", "y")),
            "/".join(str((er.get(ax) or {}).get("p99")) for ax in ("x", "y")),
            "%s/%s/%s" % (dd.get("marker_path"), dd.get("placing_cm"), s.get("coordinate_decimals")),
            ms.get("status", "?") + ("" if not ms.get("why") else ": " + "; ".join(ms["why"]))))
        if s.get("outlier_series"):
            L.append("    outlier series: %s (without them max x/y %s)" % (
                ", ".join(s["outlier_series"]),
                "/".join(str(((s.get("error_pt_without_outliers") or {}).get(ax) or {}).get("max")) for ax in ("x", "y"))))
    L.append("")
    L.append("Ticks and scale per route: tick marks against the scale the markers give, and what values read through the "
             "ticks are off by")
    L.append("  route                                    tick error median/p95/max (pt)   scale error (pt, of the axis)   "
             "pdfgraph2csv's (pt)  markers (pt)  axes   reference")
    for e in rep["entries"]:
        if e["set"] != "probes" or e["stage"] != "original" or e["status"] != "measured" or \
                e.get("palette", "tab10") != "tab10":
            continue
        k = e["summary"].get("ticks") or {}
        if not k.get("measured"):
            L.append("  %-40s no tick marks measured%s" % (route_label(e)[:40], "".join(
                "; %s (%d)" % kv for kv in sorted((k.get("not_measured") or {}).items()))))
            continue
        v = [abs(q) for g in e["graphs"] for r in (g.get("ticks") or {}).values() for q in r.get("error_pt") or []]
        nl = k["from"].get("label centres", 0)
        L.append("  %-40s %-32s %-31s %-20s %-13s %-6s %s%s" % (
            route_label(e)[:40], "%.2g/%.2g/%.2g" % (med(v), pctl(v, 0.95), max(v)),
            "%.2g, %.2g%% (%s %s)" % (k["scale"]["max_pt"], 100 * k["scale"]["share"], k["scale"]["probe"], k["scale"]["axis"]),
            "%.2g" % k["pdfgraph2csv_scale"]["max_pt"] if k.get("pdfgraph2csv_scale") else "-",
            k.get("marker_accuracy_pt"), "%d/%d" % (k["measured"], k["axes"]), k.get("reference_pt"),
            "".join("; " + h for h in k.get("habits") or [])))
        if nl:
            L.append("    %d axes have no tick marks: the centres of their labels, as pdfgraph2csv takes them" % nl)
        if k.get("snapped"):
            L.append("    ticks on a step of %s pt (%d axes)" % (k["snapped"]["step_pt"], k["snapped"]["axes"]))
        for why, n in sorted((k.get("not_measured") or {}).items()):
            L.append("    %d not measured: %s" % (n, why))
        if k.get("pdfgraph2csv_ticks_missed"):
            L.append("    pdfgraph2csv missed %d labelled ticks" % k["pdfgraph2csv_ticks_missed"])
    L.append("  (reference: how well the markers fix the true scale, pt; a tick error under four times it is not judged)")
    if rep.get("tick_probes"):
        names = ("labels", "turned45", "turned90", "years", "inward", "crossing", "grid")
        L.append("")
        L.append("Tick probes: what a scale read as pdfgraph2csv reads it is off by at most (pt, the worse axis), and how the x "
                 "labels are set")
        L.append("  route                                    " + " ".join("%-19s" % n for n in names))
        for route, row in sorted(rep["tick_probes"].items()):
            cells = []
            for n in names:
                g = row.get(n)
                ax = (g or {}).get("axes") or {}
                v = [a["pdfgraph2csv_scale"]["max_pt"] for a in ax.values() if a.get("pdfgraph2csv_scale")]
                cls = ((ax.get("x") or {}).get("labels_set") or {}).get("class")
                own = any(a.get("values_of") == "labels" for a in ax.values())
                cells.append("not drawn" if g is None else "not read" if g.get("pdfgraph2csv") != "read" else
                             "%s%s %s" % ("%.2g" % max(v) if v else "-", "*" if own else "", cls or "-"))
            L.append("  %-40s %s" % (route[:40], " ".join("%-19s" % c for c in cells)))
        L.append("  (*: the tool drew ticks of its own on an axis; labels, turned45, turned90, years: no tick marks; "
                 "starts_at, ends_at: a label held by its end)")
    if rep.get("kinds"):
        L.append("")
        L.append("Lines and bars (the line and bar probes): accuracy of line vertices and bar ends")
        for route, row in sorted(rep["kinds"].items()):
            parts = []
            for k in ("line", "bar"):
                r = row.get(k) or {}
                if r.get("status") == "measured":
                    parts.append("%s: %s pt (%s user), %s decimals, %d/%d drawn" % (
                        k, r.get("accuracy_pt"), r.get("accuracy_user"), r.get("decimals"), r.get("drawn", 0), r.get("known", 0)))
                else:
                    parts.append("%s: %s" % (k, r.get("status", "-")))
            L.append("  %-40s %s" % (route[:40], "; ".join(parts)))
    # (the drawing forms each route writes: DRAWING_HABITS)
    forms = collections.defaultdict(lambda: [collections.Counter(), collections.Counter(), 0])
    for e in rep["entries"]:
        if e["stage"] == "original" and e["status"] == "measured":
            acc = forms[route_label(e)]
            acc[2] += 1
            for h, n in (e.get("summary", {}).get("drawing_forms") or {}).items():
                if h in DRAWING_HABITS:
                    acc[0][h] += n
                    acc[1][h] += 1
    if any(a[0] for a in forms.values()):
        L.append("")
        L.append("Drawing forms per route (times seen; in how many of its PDFs) - habits of the route")
        for route in sorted(forms):
            cnt, files, n = forms[route]
            if cnt:
                L.append("  %-40s %s" % (route[:40], ", ".join("%s %d (%d/%d)" % (h, cnt[h], files[h], n)
                                                               for h in sorted(cnt))))
        L.append("  " + "; ".join("%s: %s" % (h, w.split(";")[0]) for h, w in DRAWING_HABITS.items()))
    if rep.get("not_measured"):
        L.append("")
        L.append("Not measured (no probe PDF, or not readable): absent routes are not 'no habits'")
        for r in rep["not_measured"]:
            L.append("  %-14s %-34s %-22s %s" % (r["set"][:14], r["route"][:34], r["status"][:22], (r.get("reason") or "")[:110]))
    pr = rep.get("pdfgraph2csv_results") or {}
    if pr.get("stale"):
        L.append("")
        L.append("Warning: %d pdfgraph2csv results are of another version (their PDFs are gone): %s" % (
            len(pr["stale"]), ", ".join(pr["stale"][:6])))
    lc = rep.get("loop_check")
    if lc:
        L.append("")
        L.append("Loop check: pdfgraph2csv with --producers none, then with the configuration written")
        L.append("  total change: %s" % ", ".join("%s %+d" % kv for kv in sorted(lc["total_change"].items())))
        for route, row in sorted(lc["routes"].items()):
            if "change" not in row:
                L.append("  %-40s %s" % (route[:40], row.get("status")))
                continue
            L.append("  %-40s points %d -> %d, extras %d -> %d, colours right %d -> %d, digits above supported %d -> %d" % (
                route[:40], row["none"]["points"], row["config"]["points"], row["none"]["extras"],
                row["config"]["extras"], row["none"]["colours_right"], row["config"]["colours_right"],
                row["none"]["digits_above_supported"], row["config"]["digits_above_supported"]))
    L.append("")
    L.append("Points per route: drawn, dropped and doubled (every original point, coincident ones included)")
    for e in rep["entries"]:
        if e["set"] != "probes" or e["stage"] != "original" or e["status"] != "measured" or e.get("scale") not in (None, "", "1") \
                or e.get("palette", "tab10") != "tab10":
            continue
        s = e["summary"]
        L.append("  %s" % e["route"])
        L.append("    status: %s" % ", ".join("%s %d" % kv for kv in sorted(s.get("point_status", {}).items())))
        if s.get("duplicate_kinds"):
            L.append("    duplicated drawing: %s" % ", ".join("%s %d" % kv for kv in sorted(s["duplicate_kinds"].items())))
        for p in s.get("point_problems", [])[:8]:
            L.append("    ! %s" % p)
        if s.get("series_offsets_pt"):
            L.append("    marker centre offsets (pt, series: dx,dy): %s" % ", ".join(
                "%s %s" % (k, v) for k, v in sorted(s["series_offsets_pt"].items())))
        p = s.get("pdfgraph2csv", {})
        L.append("    pdfgraph2csv: graphs read %s, known points reported %s of %s drawn, extra %s, "
                 "digits above supported %s, guess %s" % (p.get("graphs_read"), p.get("truth_points_reported"),
                                                          p.get("drawn_points"), p.get("extra"),
                                                          p.get("digits_above_supported"), ",".join(p.get("tool_guess", []))))
        if p.get("centre_offset_pt"):
            L.append("    pdfgraph2csv marker centre against the box centre (pt, series: dx,dy): %s" % ", ".join(
                "%s %s" % kv for kv in sorted(p["centre_offset_pt"].items())))
        if p.get("digits_minus_supported"):
            L.append("    digits reported minus supported (ceil / floor convention): %s / %s" % (
                ", ".join("%s: %d" % kv for kv in p["digits_minus_supported"].items()),
                ", ".join("%s: %d" % kv for kv in (p.get("digits_minus_supported_floor") or {}).items())))
        rc = p.get("resolution_check") or {}
        if rc.get("disagree"):
            d0 = rc["disagree"][0]
            L.append("    ! coordinate_resolution: pdfgraph2csv %s pt, measured %s pt (%s decimals x scale %s) on %d of %d pages" % (
                d0["pdfgraph2csv_pt"], d0["measured_pt"], d0["coordinate_decimals"], d0["ctm_scale"],
                rc["pages"] - rc["agree"], rc["pages"]))
        if p.get("colours_compared"):
            L.append("    colours: %d of %d reported as drawn" % (p["colours_matched"], p["colours_compared"]))
    L.append("")
    L.append("Missing values (the NaN probe)")
    for r in rep.get("nan", []):
        L.append("  %-40s %s" % (r["route"][:40], "ordinary points after the gaps drawn: %s" % r.get("ordinary_after_gap_drawn")
                                if r["status"] == "measured" else r["status"]))
    L.append("")
    L.append("Post-processing and embedding: the loss they add (pt, against the original)")
    for r in rep.get("post_and_embed", []):
        L.append("  %-56s added max x/y %s/%s  (tool alone %s/%s)  points lost %d gained %d" % (
            (r["route"] + ("" if r.get("scale") in (None, "", "1") else " scale " + r["scale"]) + " " + r["stage"])[:56], r["added_max_pt"]["x"], r["added_max_pt"]["y"],
            r["tool_max_pt"]["x"], r["tool_max_pt"]["y"], r["points_lost"], r["points_gained"]))
    L.append("")
    L.append("Dependence on page scale")
    for r in rep["dependence"]["page_scale"]:
        if r["scale"] in ("", None):
            continue
        L.append("  %-40s scale %-5s step %s  max x/y %s/%s  %s" % (r["route"][:40], r["scale"], r["step_pt"],
                                                                   r["max_pt"]["x"], r["max_pt"]["y"], r["quantisation"]))
    L.append("Dependence on point count (probe 5: 300 points; probe 6: 30 of them)")
    for r in rep["dependence"]["point_count"]:
        if "grid" in r and "few" in r:
            L.append("  %-40s 300: max %s pt, drawn %d/%d   30: max %s pt, drawn %d/%d" % (
                r["route"][:40], r["grid"]["max_pt"], r["grid"]["drawn"], r["grid"]["known"],
                r["few"]["max_pt"], r["few"]["drawn"], r["few"]["known"]))
    L.append("Dependence on data range (max relative error x/y: large 1e3/1e6, small 1e-3, log, unit)")
    for r in rep["dependence"]["data_range"]:
        parts = []
        for p in ("large", "small", "log", "grid"):
            if p in r:
                parts.append("%s %s/%s" % (p, r[p]["x"]["max_relative"], r[p]["y"]["max_relative"]))
        L.append("  %-40s %s" % (r["route"][:40], "  ".join(parts)))
    L.append("")
    fp = rep.get("fingerprints", {})
    if fp:
        L.append("Fingerprints (%d graphs in %d files; label: %s)" % (fp["samples"], fp["files"], fp["label"]))
        L.append("  held-out accuracy (leave one file out, per graph): %s" % fp["held_out_accuracy"])
        for k, v in fp["tier_accuracy"].items():
            L.append("    tiers up to %s: %s" % (k, v))
        L.append("  information value (share of the producer uncertainty a feature removes):")
        for f, v in sorted(fp["information_value"].items(), key=lambda kv: -kv[1]):
            sv = fp["survival"].get(f, {})
            L.append("    %-28s %5s   survives: %s" % (f, v, ", ".join("%s %s" % kv for kv in sv.items()) or "-"))
        L.append("  confusion (true producer: guessed counts):")
        for l, c in fp["confusion"].items():
            L.append("    %-22s %s" % (l, ", ".join("%s %d" % kv for kv in sorted(c.items()))))
        if fp["ambiguous_pairs"]:
            L.append("  ambiguous pairs: %s" % "; ".join("%s / %s (%d)" % (p["pair"][0], p["pair"][1], p["confusions"])
                                                        for p in fp["ambiguous_pairs"]))
        eg = fp["existing_guess"]
        L.append("  pdfgraph2csv guess_tool: accuracy %s" % eg["accuracy"])
        for l, c in eg["confusion"].items():
            L.append("    %-22s %s" % (l, ", ".join("%s %d" % kv for kv in sorted(c.items()))))
        if eg["evidence_weights"]:
            L.append("    evidence                                              weight  right wrong proposed")
            for k, w in eg["evidence_weights"].items():
                L.append("    %-52s %6s %6d %5d %8s%s" % (k[:52], w["current"], w["fired_right"], w["fired_wrong"],
                                                     w["proposed"], ("  (" + w["note"] + ")") if w.get("note") else ""))
    L.append("")
    L.append("Analyser check against the direct PDF writer")
    for r in rep.get("direct_writer_check", []):
        L.append("  %-10s %-10s scale %-4s decimals %s/%s  step %s/%s  position error %s  mapping error %s  "
                 "loss found %s (writer %s)  %s" % (
                     r["route"], r["set"], r["scale"], r["decimals_written"], r["expected_decimals"], r["step_pt"],
                     r["expected_step_pt"], r["position_error_pt"], r["mapping_error_pt"], r["found_loss_pt"],
                     r["writer_loss_pt"], "PASS" if r["passed"] else
                     "FAIL (" + ", ".join(k for k, v in r["checks"].items() if not v) + ")"))
    L.append("")
    vm = rep["variation_matrix"]
    L.append("Variation matrix (route x stage)")
    L.append("  %-46s %s" % ("route", " ".join("%-15s" % s[:15] for s in vm["stages"])))
    for r, cells in vm["cells"].items():
        L.append("  %-46s %s" % (r[:46], " ".join("%-15s" % cells.get(s, "-")[:15] for s in vm["stages"])))
    L.append("")
    return "\n".join(L) + "\n"


# ------------------------------------------------------------------ config

CONFIG_VERSION = 1      # pdfgraph2csv refuses a version above the one it reads: bumped only when a
                        # field's meaning changes (none has: every field of version 1 is kept as it was)
CONFIG_REVISION = 7     # fields added or moved (3: the details file; 4: what pdfgraph2csv reads for rules, kinds, colours, offsets;
#                         5: marker offsets less the graph's own, rules of every probe set;
#                         6: no rule:NAME habits, measured.pdfgraph2csv_version in the details: pdfgraph2csv skips no rule;
#                         7: tick_accuracy_pt, label_shifts)
RULES_REVISION = 6      # rule:NAME habits of an earlier revision are taken out of the habits when read (into rules_by_set)
OFFSETS_REVISION = 5    # marker offsets of an earlier revision are dropped when read: they held the graph's shift
SCHEMA_FILE = "pdf-habits.schema.json"


def read_catalog(run):
    rows = []
    with open(os.path.join(run, "catalog.tsv"), encoding="utf-8") as f:
        head = f.readline().rstrip("\n").split("\t")
        for line in f:
            rows.append(dict(zip(head, line.rstrip("\n").split("\t"))))
    return rows


# -- regular expressions for producer strings

_HASH = re.compile(r"\b(?=[0-9a-f]*[0-9])(?=[0-9a-f]*[a-f])[0-9a-f]{7,40}\b")


def regex_of(s):
    """A regular expression for a producer string, general enough for other
    versions of the same program: numbers as \\d+, a dotted version as
    \\d+(?:\\.\\d+)* (any number of parts), a hexadecimal build hash (7 to 40
    digits and letters a-f, as Inkscape writes) as [0-9a-f]+, and a final
    "/" optional (matplotlib's EPS Creator ends in "/", its PDF one not)."""
    if not s:
        return None
    parts = _HASH.split(s)
    hashes = len(parts) - 1
    out = []
    for i, p in enumerate(parts):
        q = re.escape(p)
        q = re.sub(r"\d+(?:\\\.\d+)+", r"\\d+(?:\\.\\d+)*", q)
        q = re.sub(r"(?<![\\+])\d+", r"\\d+", q)
        out.append(q)
        if i < hashes:
            out.append("[0-9a-f]+")
    r = "".join(out)
    if r.endswith("/"):
        r = r[:-1] + "/?"
    return "^" + r + "$"


def regex_for(strings):
    """One regular expression matching every string seen: the general form of
    each (regex_of), joined by | when they differ."""
    rs = sorted(set(regex_of(s) for s in strings if s))
    if not rs:
        return None
    for r in rs:          # (one general enough for all)
        if all(re.search(r, s) for s in strings if s):
            return r
    return "^(?:" + "|".join(r[1:-1] for r in rs) + ")$"


def regex_check(rx, strings):
    """Does rx match every string seen?  (pdfgraph2csv uses re.search.)"""
    if rx is None:
        return {"ok": not any(strings), "failures": sorted(s for s in strings if s)}
    try:
        c = re.compile(rx)
    except re.error as e:
        return {"ok": False, "error": str(e), "failures": sorted(strings)}
    bad = sorted(s for s in strings if s and not c.search(s))
    return {"ok": not bad, "failures": bad}


def creator_spec(strings):
    """The Creator a route leaves: "absent" (never one), "any" (sometimes one,
    sometimes none, or no pattern), or a regular expression."""
    have = [s for s in strings if s]
    if not have:
        return "absent"
    if len(have) < len(strings):
        return "any"
    return regex_for(have) or "any"


def match_block(prod_strings, creator_strings, old=None):
    """The match of a route on one machine: the strings seen in this run and
    (with --merge) those of earlier runs on the same machine, a regular
    expression for each, and a check that each regex matches them all."""
    ps = sorted(set(prod_strings) | set((old or {}).get("producer_strings_seen") or []))
    cs = sorted(set(creator_strings) | set((old or {}).get("creator_strings_seen") or []))
    prx = regex_for(ps)
    cspec = creator_spec(cs if cs else [""])
    crx = cspec if cspec not in ("absent", "any") else None
    return {"producer_regex": prx, "creator_regex": crx, "creator": cspec,
            "producer_strings_seen": ps, "creator_strings_seen": [c for c in cs if c],
            "regex_check": {"producer": regex_check(prx, ps),
                            "creator": regex_check(crx, [c for c in cs if c]) if crx else {"ok": True, "failures": []}}}


def natural_key(s):
    return [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", s or "")]


def p2c_name(tool):
    """The name pdfgraph2csv's guess_tool gives the program (one of its
    nine), or None."""
    return P2C_NAMES.get(tool)


# -- one route on one machine

# drawing forms the extractor counts (extract.py's DRAWING_FORMS): habits of
# the route when any of its PDFs shows them (pdf-stress bundles of
# 2026-12-17 and 2026-12-18 found them; pdfgraph2csv reads each since)
DRAWING_HABITS = {
    "glyph_forms": "Type 3 glyphs beyond the font's 256 codes drawn as forms named F1-Font-glyph (matplotlib up to "
                   "3.6); pdfgraph2csv reads them as letters (read.interpreter._glyph_form)",
    "glyph_per_tm": "runs of single glyphs, each placed by a Tm of its own (LibreOffice's turned text); pdfgraph2csv "
                    "joins them (read.interpreter._join_turned)",
    "tj_single_glyphs": "TJ arrays of three single glyphs or more, moved apart (cairo's hinting, kerned labels); "
                        "pdfgraph2csv does not split such a run into numbers (read.interpreter.show)",
    "plus_outlines": "plus and cross markers drawn as one filled outline of 12 corners (LibreOffice); pdfgraph2csv "
                     "reads them as plus and cross (shapes._plus_outline)",
    "zero_length_strokes": "stroked paths of no length, drawn as dots by their caps (R's ticks with tcl = 0)",
    "page_background": "a filled rectangle covering the page; pdfgraph2csv takes no axis line along the page's edge "
                       "(axes.labelled._page_border)",
    "control_codes": "text in a simple TrueType font shown with codes below 32: a subset renumbered from 1 "
                     "(LibreOffice); without its ToUnicode map read by glyph shape (read.font_shapes.simple_tt_outlines)",
}


def route_entry(route, p, es, rep, env, machine, base, old_entry=None):
    e = es[0]
    s = e["summary"]
    acc = s.get("accuracy", {})
    habits = set()
    dk = s.get("duplicate_kinds", {})
    for k, h in (("fill+stroke", "fill_stroke"), ("face+edge", "face_edge"), ("halo", "halo"),
                 ("marker+glyph", "marker_glyph"), ("legend samples", "legend_samples"),
                 ("invisible copies", "invisible_copies"), ("hover layer (second copy drawn later)", "second_copy")):
        if dk.get(k):
            habits.add(h)
    st = s.get("point_status", {})
    if st.get("dropped: coincident point drawn once"):
        habits.add("coincident_drawn_once")
    if any("corner" in x and "not drawn" in x for x in s.get("point_problems", [])):
        habits.add("corner_points_dropped")
    if st.get("drawn outside the limits"):
        habits.add("draws_outside_limits")
    # (drawing forms: seen in any original PDF of the route, every probe set)
    drawing_files = [x for x in rep["entries"] if route_label(x) == route and x["stage"] == "original"
                     and x["status"] == "measured"]
    drawing_details = {}
    for h, what in DRAWING_HABITS.items():
        seen = [x for x in drawing_files if (x.get("summary", {}).get("drawing_forms") or {}).get(h)]
        if seen:
            habits.add(h)
            d = {"files_seen": len(seen), "files": len(drawing_files),
                 "count": sum(x["summary"]["drawing_forms"][h] for x in seen), "what": what}
            if h == "control_codes":
                d["without_tounicode"] = sum((x["summary"]["drawing_forms"] or {}).get("control_codes_no_tounicode", 0)
                                             for x in seen)
            drawing_details[h] = d
    # (the tick habits: of the marker probes)
    ticks = s.get("ticks") or {}
    tick_probes = (rep.get("tick_probes") or {}).get(route) or {}
    for h in (ticks.get("habits") or []) + (["labels_not_centred"] if labels_not_centred(tick_probes) else []):
        habits.add(h)
        drawing_details[h] = {"what": TICK_HABITS[h]}
    # (the rules pdfgraph2csv ran on the route's PDFs of every probe set:
    # the scatter probes, the line and bar probes, the missing-value probes;
    # in the details only, as information - pdfgraph2csv no longer skips
    # the rules a known producer did not need, so they are no habits)
    by_set = collections.defaultdict(set)
    for x in rep["entries"]:
        if route_label(x) == route and x["stage"] == "original" and x["status"] == "measured":
            by_set[x["set"]] |= set(x.get("summary", {}).get("pdfgraph2csv", {}).get("rules_fired", [])) - base
    for r in set(s.get("pdfgraph2csv", {}).get("rules_fired", [])) - base:
        by_set["probes"].add(r)
    prod = e.get("producer_string") or ""
    # (every file of the route, in every probe set: the strings it writes)
    same = [x for x in rep["entries"] if route_label(x) == route and x["stage"] == "original"
            and x["status"] == "measured"]
    match = match_block([x.get("producer_string") or "" for x in same],
                        [x.get("creator_string") or "" for x in same], (old_entry or {}).get("match"))
    kinds_row = rep.get("kinds", {}).get(route, {})
    marker = {"status": s.get("measurement", {}).get("status"), "accuracy_pt": s.get("accuracy_pt"),
              "accuracy_user": s.get("accuracy_user"), "ctm_scale": s.get("ctm_scale"),
              "decimals": s.get("decimals_written"), "error_pt": s.get("error_pt")}
    hd = s.get("habit_details", {})
    entry = {
        "tool": p["tool"], "route": route, "producer_of_record": p["producer"], "p2c_name": p2c_name(p["tool"]),
        "match": match,
        "habits": sorted(habits),
        "habit_details": dict({h: hd[h] for h in sorted(hd) if h in habits or h == "legend_samples"},
                              **drawing_details),
        "rules_by_set": {k: sorted(v) for k, v in sorted(by_set.items()) if v},
        "measurement": s.get("measurement"),
        "ticks": {k: v for k, v in ticks.items() if k not in ("habits", "marker_accuracy_pt")},
        "tick_probes": tick_probes,
        "accuracy": {
            # (version 1 fields, as they were)
            "decimals_written": s.get("decimals_written"),
            "step_after_transforms_pt": s.get("step_after_transforms_pt"),
            "quantisation": s.get("quantisation"),
            "max_error_pt": {ax: (acc.get(ax) or {}).get("max_pt") for ax in ("x", "y")},
            "median_error_pt": {ax: (acc.get(ax) or {}).get("median_pt") for ax in ("x", "y")},
            "loss": sorted(set(l for ax in ("x", "y") for l in (acc.get(ax) or {}).get("losses", []))),
            "tolerance_pt": s.get("tolerance_pt"),
            "digits_kept_unit_axis": s.get("digits_kept"),
            "marker_centre_offsets_pt": s.get("series_offsets_pt"),
            # (revision 2)
            "ctm_scale": s.get("ctm_scale"),
            "accuracy_pt": s.get("accuracy_pt"),
            "accuracy_user": s.get("accuracy_user"),
            "error_pt": s.get("error_pt"),
            "error_pt_without_outliers": s.get("error_pt_without_outliers"),
            "outlier_series": s.get("outlier_series"),
            "series_max_error_pt": s.get("series_max_error_pt"),
            "decimals": s.get("decimals"),
            "coordinate_decimals": s.get("coordinate_decimals"),
            "coordinate_decimals_by_page": s.get("coordinate_decimals_by_page"),
            "accuracy_by_kind": dict({"marker": marker}, **kinds_row),
            # (revision 4)
            "marker_offsets": s.get("pdfgraph2csv", {}).get("marker_offsets") or {}},
        "measured": {"machine": machine, "os": env.get("os"), "tool_version": e.get("tool_version"),
                     "producer_string": prod, "pdfgraph2csv_version": env.get("pdfgraph2csv_version_run"),
                     "date": env.get("date")}}
    return entry


# -- per producer: the converter's own loss and habits apart from upstream ones

def group_key(match):
    return "%s ; creator %s" % (match.get("producer_regex"), match.get("creator") or "absent")


def producer_summary(cfg, machine):
    """Routes grouped by the producer they leave (producer regex and Creator):
    what pdfgraph2csv can say of a PDF of that producer.  own_accuracy: the
    converter's own loss, measured on the raw-svg routes (an SVG of 10
    decimals: all but lossless) when the group has any, else on the routes
    of the one tool when only one tool writes this producer; worst_accuracy
    and its route; each route's accuracy and its loss beyond the
    converter's own (upstream_routes); own_habits (those of the lossless
    routes, else those every route shows) and inherited_habits (the rest,
    with the routes showing them)."""
    groups = collections.defaultdict(list)
    for route, p in cfg["producers"].items():
        e = (p.get("by_machine") or {}).get(machine)
        if not e or not e["match"].get("producer_regex"):
            continue
        groups[group_key(e["match"])].append((route, e))
    out = {}
    for key, rs in sorted(groups.items()):
        ok = [(r, e) for r, e in rs if (e.get("measurement") or {}).get("status") == "ok"
              and e["accuracy"].get("accuracy_pt") is not None]
        lossless = [(r, e) for r, e in ok if e["tool"] == "raw-svg"]
        tools = sorted(set(e["tool"] for _, e in rs))
        own, own_from, own_habits = None, [], None
        if lossless:
            r0, e0 = max(lossless, key=lambda re_: re_[1]["accuracy"]["accuracy_pt"])
            own = {"accuracy_pt": e0["accuracy"]["accuracy_pt"], "accuracy_user": e0["accuracy"]["accuracy_user"],
                   "ctm_scale": e0["accuracy"].get("ctm_scale")}
            own_from = [r for r, _ in lossless]
            own_habits = set.intersection(*(set(e["habits"]) for _, e in lossless))
            how = "measured from a lossless input: hand-written SVG of 10 decimals (raw-svg routes)"
        elif len(tools) == 1 and ok:
            r0, e0 = max(ok, key=lambda re_: re_[1]["accuracy"]["accuracy_pt"])
            own = {"accuracy_pt": e0["accuracy"]["accuracy_pt"], "accuracy_user": e0["accuracy"]["accuracy_user"],
                   "ctm_scale": e0["accuracy"].get("ctm_scale")}
            own_from = [r for r, _ in ok]
            own_habits = set.intersection(*(set(e["habits"]) for _, e in ok))
            how = "one tool writes this producer: its routes' loss is its own"
        else:
            how = "not known: several tools write this producer and no lossless (raw-svg) route went through it"
        all_h = set.intersection(*(set(e["habits"]) for _, e in rs)) if rs else set()
        any_h = set.union(*(set(e["habits"]) for _, e in rs)) if rs else set()
        if own_habits is None:
            own_habits = all_h
        inherited = {h: sorted(r for r, e in rs if h in e["habits"]) for h in sorted(any_h - own_habits)}
        worst = max(ok, key=lambda re_: re_[1]["accuracy"]["accuracy_pt"]) if ok else None
        up = {}
        for r, e in rs:
            a = e["accuracy"]
            up[r] = {"tool": e["tool"], "measurement": (e.get("measurement") or {}).get("status"),
                     "accuracy_pt": a.get("accuracy_pt"), "accuracy_user": a.get("accuracy_user"),
                     "beyond_own_pt": (rnd(max(0.0, a["accuracy_pt"] - own["accuracy_pt"]), 4)
                                       if own and a.get("accuracy_pt") is not None else None),
                     "habits": e["habits"]}
            # (each route told which of its habits are the producer's own)
            e["habits_own"] = sorted(h for h in e["habits"] if h in own_habits)
            e["habits_inherited"] = sorted(h for h in e["habits"] if h not in own_habits)
        m0 = rs[0][1]["match"]
        out[key] = {"match": {k: m0.get(k) for k in ("producer_regex", "creator_regex", "creator")},
                    "tools": tools, "routes": sorted(r for r, _ in rs),
                    "own_accuracy": own, "own_accuracy_from": own_from, "own_accuracy_how": how,
                    "worst_accuracy": ({"accuracy_pt": worst[1]["accuracy"]["accuracy_pt"],
                                        "accuracy_user": worst[1]["accuracy"]["accuracy_user"], "route": worst[0]}
                                       if worst else None),
                    "upstream_routes": up,
                    "own_habits": sorted(own_habits), "inherited_habits": inherited,
                    "habits_every_route": sorted(all_h)}
    return out


def post_processors(rep):
    """The loss a post-processor or an embedding adds, keyed by its stage and
    the producer string it leaves (and the original Creator where it
    survives), so that pdfgraph2csv can add it to the original route's."""
    groups = collections.defaultdict(list)
    for r in rep.get("post_and_embed", []):
        groups[(r["stage"], regex_of(r["producer_string"]) or "(no producer)")].append(r)
    out = {}
    for (stage, prx), rows in sorted(groups.items()):
        kept = [r for r in rows if r["creator_string"] and r["creator_string"] == r["parent_creator_string"]]
        own = [r for r in rows if r["creator_string"] and r["creator_string"] != r["parent_creator_string"]]
        mx = [v for r in rows for v in r["added_max_pt"].values() if v is not None]
        md = [v for r in rows for v in r["added_median_pt"].values() if v is not None]
        p95 = [v for r in rows for v in (r.get("added_p95_pt") or {}).values() if v is not None]
        out["%s ; %s" % (stage, prx)] = {
            "stage": stage, "producer_regex": prx,
            "creator": ("original kept" if kept and not own and len(kept) == len(rows) else
                        regex_for([r["creator_string"] for r in own]) if own and not kept else
                        "absent" if not kept and not own else "any"),
            "original_creators_kept": sorted(set(regex_of(r["creator_string"]) for r in kept)),
            "added_max_pt": rnd(max(mx), 4) if mx else None,
            "added_median_pt": rnd(med(md), 4) if md else None,
            "added_p95_pt": rnd(max(p95), 4) if p95 else None,
            "points_lost": sum(r["points_lost"] for r in rows), "points_gained": sum(r["points_gained"] for r in rows),
            "files": len(rows), "routes": sorted(set(route_label(r) for r in rows))}
    return out


def not_measured(run, results):
    """The routes that made no probe PDF, or whose PDF could not be measured,
    with why: an absent route is then not read as "no habits"."""
    sets = {"made": "probes", "made-nan": "probes-nan", "made-kinds": "probes-kinds", "made-ticks": "probes-ticks", "made-default": "probes (default palette)"}
    rows = []
    logs = os.path.join(run, "logs")
    for d, st in sets.items():
        path = os.path.join(logs, "maker-%s.summary.tsv" % d)
        if not os.path.exists(path):
            continue
        seen = collections.OrderedDict()
        for line in open(path, encoding="utf-8", errors="replace"):
            f = line.rstrip("\n").split("\t")
            if len(f) < 3:
                continue
            status, tool, what = f[0], f[1], f[2]
            detail = f[3] if len(f) > 3 else ""
            if tool in ("data", "svg") and status == "made":
                continue
            k = (tool, what)
            if status == "made":
                seen[k] = None
            elif seen.get(k, "") is not None or k not in seen:
                if k in seen and seen[k] is None:
                    continue
                seen[k] = (status, detail)
        for (tool, what), v in seen.items():
            if v is None:
                continue
            status, detail = v
            m = re.match(r"(?:[^/]+/)?%s-(.+?)-sigdigits\.pdf$" % re.escape(tool), what)
            if m:
                route = "%s %s" % (tool, m.group(1))
            else:
                m = re.match(r"sigdigits (.+)$", what)
                route = "%s %s" % (tool, m.group(1)) if m else "%s (%s)" % (tool, what)
            reason = detail
            lm = re.search(r"_logs/([\w.-]+\.log)", detail)
            if lm:
                lf = os.path.join(logs, "maker-%s-logs" % d, lm.group(1))
                if os.path.exists(lf):
                    errs = [l.strip() for l in open(lf, encoding="utf-8", errors="replace")
                            if re.search(r"error|failed|Traceback|exception", l, re.I)]
                    if errs:
                        reason = "%s: %s" % (detail, errs[-1][:240])
            if "missing" in detail:
                status = "skipped: tool missing"
            rows.append({"set": st, "tool": tool, "route": route, "status": status, "reason": reason})
    for r in results:
        if r.get("status") == "not measured":
            err = os.path.join(run, "measure", r["key"] + ".err")
            why = ""
            if os.path.exists(err):
                ls = [l.strip() for l in open(err, encoding="utf-8", errors="replace") if l.strip()]
                why = ls[-1][:240] if ls else ""
            rows.append({"set": r["set"], "tool": r["tool"], "route": r["route"], "status": "measurement failed",
                         "reason": why or "the independent extractor read nothing", "stage": r.get("stage")})
    return rows


def build_config(rep, env):
    machine = env.get("machine_id", "unknown")
    cfg = {"format": "pdf-habits-config", "version": CONFIG_VERSION, "revision": CONFIG_REVISION,
           "schema": SCHEMA_FILE,
           "about": "pdf producer habits measured by pdf-habits.sh; read by pdfgraph2csv producers.py "
                    "(habit names follow pdfgraph2csv's rule and normaliser names); the fields are "
                    "described in %s" % SCHEMA_FILE,
           "producers": {}, "guess_weights": {}}
    # (pdfgraph2csv rules that act on the direct writer's plain PDF act on
    # every file: not habits of a producer)
    base = set()
    for x in rep["entries"]:
        if x["tool"] == "direct" and x["stage"] == "original" and x["set"] == "probes":
            base |= set(x["summary"].get("pdfgraph2csv", {}).get("rules_fired", []))
    for route, p in rep["producers"].items():
        es = [x for x in rep["entries"] if route_label(x) == route and x["stage"] == "original"
              and x["set"] == "probes" and x.get("palette", "tab10") == "tab10"]
        entry = route_entry(route, p, es, rep, env, machine, base)
        cfg["producers"].setdefault(route, {"by_machine": {}})["by_machine"][machine] = entry
    fp = rep.get("fingerprints", {})
    for k, w in fp.get("existing_guess", {}).get("evidence_weights", {}).items():
        cfg["guess_weights"][k] = {"current": w["current"], "proposed": w["proposed"]}
        if w.get("note"):
            cfg["guess_weights"][k]["note"] = w["note"]
    cfg["fingerprint_information"] = fp.get("information_value", {})
    cfg["post_processors"] = {k: {"by_machine": {machine: v}} for k, v in post_processors(rep).items()}
    cfg["not_measured"] = {machine: rep.get("not_measured", [])}
    if fp.get("classifier"):
        cfg["fingerprints"] = {"by_machine": {machine: fp["classifier"]}}
    cfg["pdfgraph2csv"] = {machine: {
        "version": env.get("pdfgraph2csv_version_run"),
        "producers_option": "none",
        "note": None if env.get("pdfgraph2csv_version_run") else
        "pdfgraph2csv was not run: no guess_weights, no comparison and no loop check"}}
    finish_config(cfg)
    return cfg


def finish_config(cfg):
    """What is worked out over every machine: each route's p2c_name and
    the tool versions it was measured with (fingerprints are kept per
    machine: sum their counts for every machine's)."""
    for route, p in cfg.get("producers", {}).items():
        bm = p.get("by_machine") or {}
        vers = {m: (e.get("measured") or {}).get("tool_version") for m, e in bm.items()}
        vs = sorted(set(v for v in vers.values() if v), key=natural_key)
        p["versions"] = {"by_machine": vers, "tool_versions": vs, "range": [vs[0], vs[-1]] if vs else None}
        tool = next((e.get("tool") for e in bm.values() if e.get("tool")), None)
        p["p2c_name"] = p2c_name(tool) if tool else None


def merge(old, new, env):
    """--merge: the producers probed in this run replace their entries for
    this machine (the strings seen by earlier runs on this machine kept,
    and the regexes made to match them all); every other entry (other
    producers, other machines) is kept."""
    if not old or old.get("format") != "pdf-habits-config":
        return new
    machine = env.get("machine_id", "unknown")
    out = json.loads(json.dumps(old))
    out.setdefault("producers", {})
    for route, p in new["producers"].items():
        dst = out["producers"].setdefault(route, {"by_machine": {}})
        dst.setdefault("by_machine", {})
        for m, e in p["by_machine"].items():
            prev = dst["by_machine"].get(m)
            if prev and prev.get("match"):
                ms = e["match"]
                e["match"] = match_block(ms.get("producer_strings_seen") or [], ms.get("creator_strings_seen") or [],
                                         prev["match"] if "producer_strings_seen" in prev["match"] else
                                         {"producer_strings_seen": [(prev.get("measured") or {}).get("producer_string") or ""]})
            dst["by_machine"][m] = e
    for sect in ("post_processors",):
        o = out.setdefault(sect, {})
        for k in list(o):
            (o[k].get("by_machine") or {}).pop(machine, None)
            if not o[k].get("by_machine"):
                del o[k]
        for k, v in (new.get(sect) or {}).items():
            o.setdefault(k, {"by_machine": {}})["by_machine"].update(v["by_machine"])
    for sect in ("not_measured", "pdfgraph2csv", "loop_check"):
        if sect in new:
            out.setdefault(sect, {}).update(new[sect])
    if new.get("fingerprints"):
        out.setdefault("fingerprints", {}).setdefault("by_machine", {}).update(new["fingerprints"]["by_machine"])
    out["guess_weights"] = new.get("guess_weights") or out.get("guess_weights", {})
    out["fingerprint_information"] = new.get("fingerprint_information") or out.get("fingerprint_information", {})
    out["version"] = max(out.get("version") or 1, CONFIG_VERSION) if (out.get("version") or 1) <= CONFIG_VERSION else out["version"]
    out["revision"] = CONFIG_REVISION
    out["schema"] = SCHEMA_FILE
    out["about"] = new["about"]
    finish_config(out)
    return out


def write_config(cfg, path):
    """Write the configuration in two files: PATH, what pdfgraph2csv reads
    (CONFIG_READ), and PATH-details.json beside it, everything else
    measured (split_config), each with its JSON schema."""
    conf, det = split_config(cfg)
    base = os.path.basename(path)
    det_name = (base[:-5] if base.endswith(".json") else base) + "-details.json"
    conf["details"] = det_name
    det["config"] = base
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    for name, doc in ((path, conf), (os.path.join(folder, det_name), det),
                      (os.path.join(folder, SCHEMA_FILE), CONFIG_SCHEMA),
                      (os.path.join(folder, DETAILS_SCHEMA_FILE), DETAILS_SCHEMA)):
        with open(name, "w", encoding="utf-8") as f:
            f.write(dumps_compact(doc, sort_keys=doc is not CONFIG_SCHEMA and doc is not DETAILS_SCHEMA))
            f.write("\n")


def read_config(path):
    """A configuration as one record (the form build_config makes): PATH
    joined with the details file it names; a configuration of revision 2
    or earlier (one file) as it is, less what is now worked out when it is
    read.  None if PATH is no configuration."""
    data = read_json(path)
    if not data or data.get("format") != "pdf-habits-config":
        return None
    if data.get("details"):
        det = read_json(os.path.join(os.path.dirname(os.path.abspath(path)), data["details"])) or {}
        if det and det.get("format") != DETAILS_FORMAT:
            det = {}
        full = join_config(data, det)
    else:
        full = data
        full.pop("producer_summary", None)
        (full.get("fingerprints") or {}).pop("combined", None)
    if (data.get("revision") or 1) < OFFSETS_REVISION:
        # (offsets measured before revision 5 were the whole graph's reading
        # as well as the symbol's: pdfgraph2csv read the probes' first graph
        # about 5% of a marker low for every symbol, and triangles drawn
        # there were taken for a triangle habit)
        for p in (full.get("producers") or {}).values():
            for e in (p.get("by_machine") or {}).values():
                for blk in (e.get("accuracy") or {}, (e.get("accuracy") or {}).get("accuracy_by_kind", {}).get("marker") or {}):
                    blk.pop("marker_offsets", None)
    if (data.get("revision") or 1) < RULES_REVISION:
        # (rule:NAME habits were the pdfgraph2csv rules a route's probes
        # needed, for pdfgraph2csv to skip the others on a page of a known
        # producer; it skips none now: kept as information in rules_by_set)
        for p in (full.get("producers") or {}).values():
            for e in (p.get("by_machine") or {}).values():
                rules = sorted(h[len("rule:"):] for h in e.get("habits") or [] if h.startswith("rule:"))
                e["habits"] = [h for h in e.get("habits") or [] if not h.startswith("rule:")]
                if rules and not e.get("rules_by_set"):
                    e["rules_by_set"] = {"probes": rules}
    finish_config(full)
    return full


# -- the two files

CONFIG_MATCH = ("producer_regex", "creator_regex", "creator")
CONFIG_ACCURACY = ("decimals_written", "digits_kept_unit_axis", "loss", "max_error_pt", "median_error_pt",
                   "step_after_transforms_pt", "tolerance_pt", "ctm_scale", "marker_offsets")
CONFIG_MEASURED = ("os", "tool_version", "date")
# (worked out from the details for pdfgraph2csv, written in the configuration
# only: _config_extras; left out again when the two are joined)
CONFIG_DERIVED_ACCURACY = ("by_kind", "colour_decimals", "tick_accuracy_pt", "label_shifts")
DETAILS_FORMAT = "pdf-habits-details"
DETAILS_SCHEMA_FILE = "pdf-habits-details.schema.json"
DETAIL_DIGITS = 3              # significant digits of the measured numbers in the details file
_FULL_DIGITS = {"ctm_scale": 6, "smoothing": 6}     # (not measurements: kept as they are)
_VARIANT = re.compile(r"^(.+) scale [0-9.]+$")      # a route drawn at another page scale


def _round_floats(x, key=None):
    if isinstance(x, float):
        return rnd(x, _FULL_DIGITS.get(key, DETAIL_DIGITS))
    if isinstance(x, dict):
        return {k: _round_floats(v, k) for k, v in x.items()}
    if isinstance(x, list):
        return [_round_floats(v, key) for v in x]
    return x


def _prune(x):
    """Without empty values (None, [], {}): absent means none."""
    if isinstance(x, dict):
        out = {}
        for k, v in x.items():
            v = _prune(v)
            if v is not None and v != [] and v != {}:
                out[k] = v
        return out
    if isinstance(x, list):
        return [_prune(v) for v in x]
    return x


def _diff(base, x):
    """What x changes in base (dicts compared key by key, deeply); None
    when x lacks a key of base (it cannot be written as changes)."""
    out = {}
    for k in base:
        if k not in x:
            return None
    for k, v in x.items():
        b = base.get(k)
        if isinstance(v, dict) and isinstance(b, dict):
            d = _diff(b, v)
            if d is None:
                return None
            if d:
                out[k] = d
        elif k not in base or v != b:
            out[k] = v
    return out


def _overlay(base, d):
    out = json.loads(json.dumps(base))
    for k, v in d.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _overlay(out[k], v)
        else:
            out[k] = v
    return out


def _hoist_n(stats):
    """error_pt {x: {n, ...}, y: {n, ...}}: n once, beside x and y, when
    both have the same."""
    if not isinstance(stats, dict):
        return stats
    ns = {(stats.get(ax) or {}).get("n") for ax in ("x", "y") if isinstance(stats.get(ax), dict)}
    if len(ns) != 1 or None in ns:
        return stats
    out = {ax: {k: v for k, v in s.items() if k != "n"} if isinstance(s, dict) else s for ax, s in stats.items()}
    out["n"] = ns.pop()
    return out


def _lower_n(stats):
    if not isinstance(stats, dict) or "n" not in stats:
        return stats
    n = stats["n"]
    return {ax: dict(s, n=n) for ax, s in stats.items() if ax != "n" and isinstance(s, dict)}


def _marker_kind(e):
    a = e.get("accuracy") or {}
    return {"status": (e.get("measurement") or {}).get("status"), "accuracy_pt": a.get("accuracy_pt"),
            "accuracy_user": a.get("accuracy_user"), "ctm_scale": a.get("ctm_scale"),
            "decimals": a.get("decimals_written"), "error_pt": a.get("error_pt")}


def _user(pt, scale):
    return rnd(pt / scale, 4) if isinstance(pt, (int, float)) and isinstance(scale, (int, float)) and scale else None


def _split_entry(e):
    """One route on one machine: (what pdfgraph2csv reads, the rest).  Left
    out of the rest, as join_entry works them out again: route, machine,
    p2c_name; accuracy_user (accuracy_pt / ctm_scale); error_pt's max
    (max_error_pt); error_pt_without_outliers when no outlier series was
    left out (it equals error_pt); accuracy_by_kind.marker (the route's own
    accuracy fields); habits_own and habits_inherited (producer_summary)."""
    m = e.get("match") or {}
    a = e.get("accuracy") or {}
    meas = e.get("measured") or {}
    conf = {"tool": e.get("tool"), "match": {k: m.get(k) for k in CONFIG_MATCH}, "habits": e.get("habits") or [],
            "accuracy": {k: a.get(k) for k in CONFIG_ACCURACY}, "measured": {k: meas.get(k) for k in CONFIG_MEASURED}}
    _config_extras(e, conf)
    # (the fields of revision 4 left out when empty: absent means none;
    # those of earlier revisions kept as they were - a null creator_regex
    # says the route writes no Creator)
    for k in ("ctm_scale", "marker_offsets", "by_kind", "colour_decimals", "tick_accuracy_pt", "label_shifts"):
        if conf["accuracy"].get(k) in (None, {}, []):
            conf["accuracy"].pop(k, None)
    if not conf.get("habit_limits"):
        conf.pop("habit_limits", None)
    det = {k: v for k, v in e.items() if k not in ("tool", "route", "p2c_name", "habits", "habits_own",
                                                     "habits_inherited", "match", "accuracy", "measured")}
    det["match"] = {k: v for k, v in m.items() if k not in CONFIG_MATCH}
    det["measured"] = {k: v for k, v in meas.items() if k not in CONFIG_MEASURED and k != "machine"}
    da = {k: v for k, v in a.items() if k not in CONFIG_ACCURACY and k != "accuracy_user"}
    ep = a.get("error_pt")
    if isinstance(ep, dict):
        mx = a.get("max_error_pt") or {}
        ep2 = {ax: ({k: v for k, v in s.items() if not (k == "max" and v == mx.get(ax))} if isinstance(s, dict) else s)
               for ax, s in ep.items()}
        da["error_pt"] = _hoist_n(ep2)
    if a.get("error_pt_without_outliers") == ep:
        da.pop("error_pt_without_outliers", None)
    else:
        da["error_pt_without_outliers"] = _hoist_n(a.get("error_pt_without_outliers"))
    kinds = dict(a.get("accuracy_by_kind") or {})
    if kinds.get("marker") == _marker_kind(e):
        kinds.pop("marker")
    for k, v in list(kinds.items()):
        if isinstance(v, dict):
            v = {kk: vv for kk, vv in v.items() if kk != "accuracy_user"}
            v["error_pt"] = _hoist_n(v.get("error_pt"))
            kinds[k] = v
    da["accuracy_by_kind"] = kinds
    det["accuracy"] = da
    return conf, _prune(det)


def _config_extras(e, conf):
    """What pdfgraph2csv reads that is worked out from the details: the
    accuracy of line vertices and bar ends (accuracy.by_kind: accuracy_pt
    and ctm_scale of each kind measured), the decimals of the colours
    (accuracy.colour_decimals), how good the tick marks are and the shifts of
    labels standing in for them (accuracy.tick_accuracy_pt, label_shifts) and
    the distance under which the route may
    draw coincident points once (habit_limits.coincident_drawn_once_pt:
    the smallest separation it drew twice); with DETAIL_DIGITS digits, as
    in the details they come from, so that a configuration written again
    from the two files is the same."""
    a = e.get("accuracy") or {}
    kinds = {}
    for k, v in (a.get("accuracy_by_kind") or {}).items():
        if k != "marker" and isinstance(v, dict) and v.get("status") == "measured" and v.get("accuracy_pt"):
            kinds[k] = {"accuracy_pt": rnd(v["accuracy_pt"], DETAIL_DIGITS), "ctm_scale": v.get("ctm_scale")}
    conf["accuracy"]["by_kind"] = kinds
    conf["accuracy"]["colour_decimals"] = (a.get("decimals") or {}).get("colour")
    # (not the direct writer's: it draws one axis's ticks 0.25 pt off, for this script's own check)
    ticks = {} if e.get("tool") == "direct" else e.get("ticks") or {}
    conf["accuracy"]["tick_accuracy_pt"] = rnd(ticks.get("tick_accuracy_pt"), DETAIL_DIGITS)
    conf["accuracy"]["label_shifts"] = label_shifts(e.get("tick_probes") or {})
    hd = (e.get("habit_details") or {}).get("coincident_drawn_once") or {}
    d2 = (hd.get("smallest_separation_drawn_twice") or {}).get("pt")
    conf["habit_limits"] = {"coincident_drawn_once_pt": rnd(d2, DETAIL_DIGITS)} if d2 and "coincident_drawn_once" in (e.get("habits") or []) else {}


def join_entry(route, machine, conf, det):
    e = json.loads(json.dumps(det))
    e["tool"], e["route"], e["habits"] = conf.get("tool"), route, list(conf.get("habits") or [])
    e["p2c_name"] = p2c_name(conf["tool"]) if conf.get("tool") else None
    e["match"] = dict(conf.get("match") or {}, **(det.get("match") or {}))
    e["measured"] = dict({"machine": machine}, **(conf.get("measured") or {}), **(det.get("measured") or {}))
    a = dict(conf.get("accuracy") or {}, **(det.get("accuracy") or {}))
    for k in CONFIG_DERIVED_ACCURACY:
        a.pop(k, None)
    e.pop("habit_limits", None)
    a["accuracy_user"] = _user(a.get("accuracy_pt"), a.get("ctm_scale"))
    ep = _lower_n(a.get("error_pt"))
    if isinstance(ep, dict):
        mx = a.get("max_error_pt") or {}
        ep = {ax: (dict({"max": mx.get(ax)}, **s) if isinstance(s, dict) and "max" not in s else s) for ax, s in ep.items()}
    a["error_pt"] = ep
    a["error_pt_without_outliers"] = _lower_n(a["error_pt_without_outliers"]) if "error_pt_without_outliers" in a else ep
    kinds = {}
    for k, v in (a.get("accuracy_by_kind") or {}).items():
        if isinstance(v, dict):
            v = dict(v, error_pt=_lower_n(v.get("error_pt")), accuracy_user=_user(v.get("accuracy_pt"), v.get("ctm_scale")))
        kinds[k] = v
    e["accuracy"] = a
    a["accuracy_by_kind"] = dict({"marker": _marker_kind(e)}, **kinds)
    return e


def _pack_classifier(c):
    """The naive Bayes record of one machine, smaller: values left out (the
    keys of counts); the value keys of a feature whose values are all
    strings written as the strings (string_valued), not JSON; and per
    feature the counts most routes share written once as "default", with
    only the routes that differ (a route of labels with no counts: {})."""
    c = json.loads(json.dumps(c))
    vals = c.pop("values", {}) or {}

    def is_str(v):
        try:
            return isinstance(json.loads(v), str)
        except ValueError:
            return False
    strv = sorted(f for f, vs in vals.items() if vs and all(is_str(v) for v in vs))
    labels = list((c.get("labels") or {}).keys())
    if "default" in labels:
        return dict(c, values=vals)                 # (a route called "default": left as it was)
    counts = {}
    for f, by in (c.get("counts") or {}).items():
        conv = {r: {(json.loads(k) if f in strv else k): n for k, n in d.items()} for r, d in by.items()}
        shared = collections.Counter(json.dumps(d, sort_keys=True) for r, d in conv.items() if r in labels)
        top = shared.most_common(1)
        if top and top[0][1] >= 2:
            dflt = json.loads(top[0][0])
            out = {"default": dflt}
            out.update({r: d for r, d in conv.items() if r not in labels or d != dflt})
            out.update({r: {} for r in labels if r not in conv})
        else:
            out = conv
        counts[f] = out
    c["counts"] = counts
    c["string_valued"] = strv
    c["score"] = ("log(labels[L] / N) + sum over features f of log((count(f, L, v) + 0.5) / (labels[L] + 0.5 * "
                  "(V(f) + 1))); count(f, L, v): counts[f][L][v], else counts[f][\"default\"][v] when counts[f] has "
                  "no key L; v: the value as a string (a feature of string_valued) or as JSON (json.dumps); V(f): "
                  "the number of values of f in counts[f]")
    return c


def _unpack_classifier(c):
    c = json.loads(json.dumps(c))
    if "values" in c:
        return c
    strv = set(c.pop("string_valued", []) or [])
    labels = list((c.get("labels") or {}).keys())
    counts, values = {}, {}
    for f, by in (c.get("counts") or {}).items():
        by = dict(by)
        dflt = by.pop("default", None)
        full = {}
        for r in labels:
            d = by.get(r, dflt)
            if d:
                full[r] = d
        for r, d in by.items():
            if r not in labels and d:
                full[r] = d
        full = {r: {(json.dumps(k) if f in strv else k): n for k, n in d.items()} for r, d in full.items()}
        counts[f] = full
        values[f] = sorted(set(k for d in full.values() for k in d))
    c["counts"], c["values"] = counts, values
    return c


def split_config(full):
    """(the configuration pdfgraph2csv reads, the details file).  Nothing
    in the details file is read by pdfgraph2csv; what can be worked out
    from the rest is left out of it (_split_entry, _pack_classifier; the
    producer summary is in report.json), a route drawn at another page
    scale ("... scale 0.5") is written as its changes to the route at
    scale 1 (variant_of), and its measured numbers have DETAIL_DIGITS
    significant digits."""
    head = {k: full.get(k) for k in ("version", "revision")}
    conf = dict(format="pdf-habits-config", schema=SCHEMA_FILE, about=full.get("about"),
                guess_weights=full.get("guess_weights") or {}, producers={}, **head)
    det = dict(format=DETAILS_FORMAT, schema=DETAILS_SCHEMA_FILE, producers={},
               about="what pdf-habits.sh measured beyond what pdfgraph2csv reads (that is in the configuration "
                     "this file names); the fields are described in %s" % DETAILS_SCHEMA_FILE, **head)
    for route, p in sorted((full.get("producers") or {}).items()):
        for machine, e in sorted(((p or {}).get("by_machine") or {}).items()):
            c, d = _split_entry(e)
            conf["producers"].setdefault(route, {"by_machine": {}})["by_machine"][machine] = c
            det["producers"].setdefault(route, {"by_machine": {}})["by_machine"][machine] = _round_floats(d)
    for route, p in det["producers"].items():
        mv = _VARIANT.match(route)
        if not mv or mv.group(1) not in det["producers"]:
            continue
        for machine, d in p["by_machine"].items():
            b = det["producers"][mv.group(1)]["by_machine"].get(machine)
            ch = _diff(b, d) if b is not None else None
            if ch is not None:
                p["by_machine"][machine] = dict({"variant_of": mv.group(1)}, **ch)
    for k in ("fingerprint_information", "post_processors", "not_measured", "pdfgraph2csv", "loop_check"):
        if full.get(k):
            det[k] = _round_floats(full[k])
    fpm = (full.get("fingerprints") or {}).get("by_machine") or {}
    if fpm:
        det["fingerprints"] = {"by_machine": {m: _round_floats(_pack_classifier(c)) for m, c in fpm.items()}}
    return conf, det


def join_config(conf, det):
    full = {k: v for k, v in conf.items() if k not in ("details", "schema", "producers")}
    full["schema"] = SCHEMA_FILE
    dp = det.get("producers") or {}
    full["producers"] = {}
    for route, p in (conf.get("producers") or {}).items():
        for machine, c in ((p or {}).get("by_machine") or {}).items():
            d = (dp.get(route) or {}).get("by_machine", {}).get(machine) or {}
            if d.get("variant_of"):
                b = (dp.get(d["variant_of"]) or {}).get("by_machine", {}).get(machine) or {}
                d = _overlay(b, {k: v for k, v in d.items() if k != "variant_of"})
            full["producers"].setdefault(route, {"by_machine": {}})["by_machine"][machine] = join_entry(route, machine, c, d)
    for k in ("fingerprint_information", "post_processors", "not_measured", "pdfgraph2csv", "loop_check"):
        if det.get(k):
            full[k] = det[k]
    fpm = (det.get("fingerprints") or {}).get("by_machine") or {}
    if fpm:
        full["fingerprints"] = {"by_machine": {m: _unpack_classifier(c) for m, c in fpm.items()}}
    return full


def convert(path, out=None):
    """--convert: rewrite a configuration (any revision) as this revision
    writes it: the configuration and its details file."""
    full = read_config(path)
    if full is None:
        sys.exit("convert: %s is no pdf-habits configuration" % path)
    before = os.path.getsize(path)
    full["revision"] = CONFIG_REVISION
    full["schema"] = SCHEMA_FILE
    out = out or path
    write_config(full, out)
    det = os.path.join(os.path.dirname(os.path.abspath(out)), read_json(out)["details"])
    print("convert: %s (%d bytes) -> %s (%d bytes) and %s (%d bytes)" % (
        path, before, out, os.path.getsize(out), det, os.path.getsize(det)), file=sys.stderr)


def dumps_compact(x, sort_keys=True, indent=1, level=0):
    """JSON indented by `indent`, with a list or object of three values or
    fewer, none of them a list or object, on one line:
    "max_error_pt": {"x": 1.455, "y": 149.2}."""
    if isinstance(x, dict):
        if not x:
            return "{}"
        items = sorted(x.items()) if sort_keys else list(x.items())
        if len(items) <= 3 and not any(isinstance(v, (dict, list)) for _, v in items):
            return "{" + ", ".join("%s: %s" % (json.dumps(k), json.dumps(v)) for k, v in items) + "}"
        pad = " " * (indent * (level + 1))
        return "{\n" + ",\n".join("%s%s: %s" % (pad, json.dumps(k), dumps_compact(v, sort_keys, indent, level + 1))
                                  for k, v in items) + "\n" + " " * (indent * level) + "}"
    if isinstance(x, list):
        if not x:
            return "[]"
        if len(x) <= 3 and not any(isinstance(v, (dict, list)) for v in x):
            return "[" + ", ".join(json.dumps(v) for v in x) + "]"
        pad = " " * (indent * (level + 1))
        return "[\n" + ",\n".join(pad + dumps_compact(v, sort_keys, indent, level + 1) for v in x) + \
            "\n" + " " * (indent * level) + "]"
    return json.dumps(x)


# -- the loop check: pdfgraph2csv with the configuration just written

def loop_check(run, loopdir, cfg_path):
    """pdfgraph2csv read every probe twice: with --producers none (p2c/) and
    with the configuration just written (LOOPDIR).  Per route: the known
    points reported, extra points, colours right, digits above those
    supported; and the difference.  Written into report.json, report.txt and
    the configuration (loop_check, per machine)."""
    rep = read_json(os.path.join(run, "report.json"))
    truth = read_json(os.path.join(run, "probes", "truth.json"))
    if not rep or not truth:
        sys.exit("loop: no report.json or truth.json in %s" % run)
    env = rep.get("env", {})
    machine = env.get("machine_id", "unknown")
    rows = {}
    version = None
    for e in rep["entries"]:
        if e["set"] != "probes" or e["stage"] != "original" or e["status"] != "measured" or \
                e.get("palette", "tab10") != "tab10":
            continue
        hab = read_json(os.path.join(run, loopdir, e["key"] + ".habits.json"))
        vf = os.path.join(run, loopdir, e["key"] + ".version")
        if os.path.exists(vf):
            version = open(vf, encoding="utf-8").read().split("\t")[0].strip()
        by_page = collections.defaultdict(list)
        for g in (hab or {}).get("graphs", []):
            by_page[g["page"]].append(g)
        tset = truth["sets"]["probes"]
        acc = {"none": collections.Counter(), "config": collections.Counter()}
        for ga in e["graphs"]:
            if "mapping" not in ga or "page" not in ga:
                continue
            t = tset[ga["graph"] - 1]
            pg2 = max(by_page.get(ga["page"], []), key=lambda g: (g.get("points") or {}).get("total", 0), default=None)
            for mode, c in (("none", ga.get("pdfgraph2csv") or {}), ("config", compare_p2c(t, ga, pg2))):
                a = acc[mode]
                a["graphs_read"] += c.get("status") == "read"
                a["points"] += c.get("truth_points_reported", 0)
                a["extras"] += c.get("extra_points", 0)
                a["colours_right"] += c.get("colours_matched", 0)
                a["colours_compared"] += c.get("colours_compared", 0)
                a["digits_above_supported"] += sum((c.get("digits_above_supported") or {}).values())
                for k, n in (c.get("digits_minus_supported_floor") or {}).items():
                    a["digits_floor_" + k] += n
        if hab is None:
            rows[route_label(e)] = {"status": "pdfgraph2csv gave no result with the configuration"}
            continue
        row = {}
        for mode in ("none", "config"):
            a = acc[mode]
            row[mode] = {"graphs_read": a["graphs_read"], "points": a["points"], "extras": a["extras"],
                         "colours_right": a["colours_right"], "colours_compared": a["colours_compared"],
                         "digits_above_supported": a["digits_above_supported"],
                         "digits_minus_supported_floor": {k[len("digits_floor_"):]: n for k, n in sorted(a.items())
                                                          if k.startswith("digits_floor_")}}
        row["change"] = {k: row["config"][k] - row["none"][k]
                         for k in ("points", "extras", "colours_right", "digits_above_supported")}
        rows[route_label(e)] = row
    tot = {k: sum(r.get("change", {}).get(k, 0) for r in rows.values())
           for k in ("points", "extras", "colours_right", "digits_above_supported")}
    lc = {"pdfgraph2csv_version": version, "configuration": os.path.abspath(cfg_path) if cfg_path else None,
          "date": env.get("date"), "routes": rows, "total_change": tot,
          "about": "pdfgraph2csv on the main probes (tab10 originals): with --producers none and with the "
                   "configuration just written; change = config - none (points: known points reported; "
                   "extras: points reported beside them; colours_right: reported colour equal to the drawn "
                   "one; digits_above_supported: digits written beyond the step the producer resolves)"}
    rep["loop_check"] = lc
    with open(os.path.join(run, "report.json"), "w", encoding="utf-8") as f:
        json.dump(rep, f, indent=1, sort_keys=True)
        f.write("\n")
    with open(os.path.join(run, "report.txt"), "w", encoding="utf-8") as f:
        f.write(human(rep))
    if cfg_path and os.path.exists(cfg_path):
        cfg = read_config(cfg_path)
        if cfg:
            cfg.setdefault("loop_check", {})[machine] = {
                "pdfgraph2csv_version": version, "date": env.get("date"), "total_change": tot,
                "routes": {r: v.get("change") or v for r, v in rows.items()}}
            write_config(cfg, cfg_path)
    print("loop check: change with the configuration: %s" % ", ".join("%s %+d" % kv for kv in tot.items()),
          file=sys.stderr)


# -- the schemas of the configuration and its details file (written beside them)

_NUM = {"type": ["number", "null"]}
_AXES = {"type": ["object", "null"], "properties": {"x": _NUM, "y": _NUM}}
_STATS = {"type": "object", "description": "n (points per axis, once), and per axis x, y: median, p95, p99 (page "
          "points); max per axis is the configuration's max_error_pt",
          "properties": {"n": {"type": "integer"}},
          "additionalProperties": {"type": "object", "properties": {"max": _NUM, "median": _NUM, "p95": _NUM, "p99": _NUM}}}
_HABITS = ["coincident_drawn_once", "corner_points_dropped", "invisible_copies", "fill_stroke", "face_edge", "halo",
           "marker_glyph", "legend_samples", "draws_outside_limits", "second_copy",
           "glyph_forms", "glyph_per_tm", "tj_single_glyphs", "plus_outlines", "zero_length_strokes", "page_background",
           "control_codes", "labels_not_centred", "ticks_off_data", "ticks_snapped", "scale_from_ticks_worse"]
_HEAD = {
    "version": {"type": "integer", "minimum": 1, "description": "bumped when a field's meaning changes (pdfgraph2csv "
                "refuses a version above the one it reads); 1: unchanged meanings since the first file"},
    "revision": {"type": "integer", "description": "bumped when fields are added or moved within the version"},
    "schema": {"type": "string"}, "about": {"type": "string"}}
CONFIG_SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "$id": "https://pdfgraph2csv/pdf-habits.schema.json",
    "title": "pdf-habits.json: producer habits measured by pdf-habits.sh, read by pdfgraph2csv",
    "description": "Only what pdfgraph2csv reads; everything else pdf-habits.sh measured is in the details file this "
                   "one names (%s).  A field of an older version is kept for one version after its replacement "
                   "is added.  Revision 2 (2026-12-08) added route match (creator, strings seen, regex_check), "
                   "p2c_name, measurement, habit details, habits_own/habits_inherited, accuracy (ctm_scale, "
                   "accuracy_pt, accuracy_user, error_pt, ...), versions, producer_summary, post_processors, "
                   "not_measured, fingerprints, pdfgraph2csv and loop_check.  Revision 3 (2026-12-09) moved every "
                   "field pdfgraph2csv does not read into the details file, and left out what can be worked out "
                   "(producer_summary: in report.json; versions, p2c_name, habits_own/habits_inherited, "
                   "accuracy_user, fingerprints.combined: see the details schema).  Revision 4 (2026-12-09) "
                   "added what pdfgraph2csv reads for its rules, line and bar accuracy, colours and marker "
                   "offsets: measured.pdfgraph2csv_version, accuracy ctm_scale, by_kind, colour_decimals and "
                   "marker_offsets, habit_limits.  pdfgraph2csv also reads the details file's post_processors and "
                   "fingerprints when the file is there.  Revision 6 (2026-12-09) took the rule:NAME habits out "
                   "of habits (into the details' rules_by_set) and measured.pdfgraph2csv_version into the details: "
                   "pdfgraph2csv no longer skips the rules a known producer did not need.  Revision 7 (2026-12-25) "
                   "added accuracy tick_accuracy_pt and label_shifts." % DETAILS_SCHEMA_FILE,
    "type": "object",
    "required": ["format", "version", "producers"],
    "properties": dict(_HEAD, **{
        "format": {"const": "pdf-habits-config"},
        "details": {"type": "string", "description": "the details file, beside this one"},
        "producers": {
            "type": "object", "description": "one key per route: the tool, its backend or device, any converter",
            "additionalProperties": {
                "type": "object",
                "properties": {"by_machine": {"type": "object", "additionalProperties": {"$ref": "#/$defs/route"}}}}},
        "guess_weights": {"type": "object", "description": "\"PROGRAM: evidence\" (numbers as N): current and "
                          "proposed weight for styles.score_tool; proposed null: not judged (with note)"}}),
    "$defs": {
        "route": {
            "type": "object",
            "properties": {
                "tool": {"type": "string"},
                "match": {
                    "type": "object",
                    "properties": {
                        "producer_regex": {"type": ["string", "null"], "description": "re.search on /Producer; null: "
                                           "none written (a raster): the route cannot be matched"},
                        "creator_regex": {"type": ["string", "null"], "description": "version 1: null means the route "
                                          "writes no /Creator (\"creator\" says so explicitly)"},
                        "creator": {"type": "string", "description": "\"absent\" (no /Creator), \"any\" (sometimes one, "
                                    "or no pattern) or a regular expression"}}},
                "habits": {"type": "array", "items": {"type": "string"},
                           "description": "habit names (%s); until revision 6 also rule:NAME for the pdfgraph2csv "
                                          "rules that acted (now in the details' rules_by_set)" % ", ".join(_HABITS)},
                "accuracy": {
                    "type": "object",
                    "properties": {
                        "decimals_written": {"type": ["integer", "null"], "description": "version 1: the most decimals "
                                             "of the marker positions (a form's placing cm, else the path)"},
                        "step_after_transforms_pt": _NUM, "max_error_pt": _AXES, "median_error_pt": _AXES,
                        "loss": {"type": "array"}, "tolerance_pt": {"type": ["number", "null"], "description": "1.5 x "
                                                                    "the largest position error, or half the step if larger: "
                                                                    "positions of this route within it are one place"},
                        "digits_kept_unit_axis": _AXES,
                        "ctm_scale": {"type": ["number", "null"], "description": "page points per unit of the space the "
                                      "marker positions are written in (the CTM before a placing cm, or of the path): "
                                      "the probe's scale, so that the accuracy holds at any scale"},
                        "by_kind": {"type": "object", "description": "line (line vertices), bar (bar ends): accuracy_pt "
                                    "(2 x the 99th percentile error, page points) and ctm_scale, for each kind measured"},
                        "colour_decimals": {"type": ["integer", "null"], "description": "the decimals of the colour "
                                            "operands (95th percentile)"},
                        "tick_accuracy_pt": {"type": ["number", "null"], "description": "2 x the 99th percentile "
                                             "distance of the tick marks from the places of their values, page points; "
                                             "revision 7 on"},
                        "label_shifts": {"type": "object", "description": "where an axis has no tick marks: the places "
                                         "pdfgraph2csv takes from the labels less the true ones, along the axis, in sizes "
                                         "of the text: x (level labels), x45, x90 (turned so many degrees; x45_by: placed by "
                                         "their end or their middle), y; font: the "
                                         "font they were measured in, \"\" for text drawn as shapes; a row is left out "
                                         "whose labels are not all shifted alike; revision 7 on"},
                        "marker_offsets": {"type": "object", "description": "symbol (as pdfgraph2csv names it): [x, y], "
                                           "pdfgraph2csv's reading of the marker less the true point, as a share of the "
                                           "marker's size, less the same for the graph's circles (the graph's own "
                                           "offset), where it was the same on every probe graph (2% of the size "
                                           "or more, 10 markers or more); revision 5 on (earlier offsets are dropped "
                                           "when a configuration is read)"}}},
                "habit_limits": {"type": "object", "description": "coincident_drawn_once_pt: points of this route "
                                 "closer than this (page points; the smallest separation it drew twice) may have been "
                                 "drawn once"},
                "measured": {"type": "object", "properties": {
                    "os": {"type": ["string", "null"]}, "tool_version": {"type": ["string", "null"]},
                    "date": {"type": ["string", "null"]}}}}}}}

DETAILS_SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "$id": "https://pdfgraph2csv/pdf-habits-details.schema.json",
    "title": "pdf-habits-details.json: what pdf-habits.sh measured beyond the configuration pdfgraph2csv reads",
    "description": "Written beside the configuration (\"config\" names it; its \"details\" names this file).  A route "
                   "on a machine is the configuration's entry joined with this file's.  Left out, as they can be "
                   "worked out: a route's p2c_name (from its tool) and versions (the tool_version of each machine); "
                   "accuracy_user (accuracy_pt / ctm_scale, here and in accuracy_by_kind); error_pt's max per axis "
                   "(the configuration's max_error_pt); error_pt_without_outliers when no outlier series was left "
                   "out (it equals error_pt); accuracy_by_kind.marker (status, accuracy_pt, ctm_scale, "
                   "decimals_written and error_pt of the route); habits_own, habits_inherited and the producer "
                   "summary (report.json's producer_summary); fingerprints combined over machines (the sum of "
                   "each machine's counts).  An absent field, or one left out of an object, means none (null, [] "
                   "or {}).  Measured numbers have %d significant digits.  pdfgraph2csv reads post_processors and "
                   "fingerprints from this file when it is beside the configuration; the rest it does not read." % DETAIL_DIGITS,
    "type": "object",
    "required": ["format", "version"],
    "properties": dict(_HEAD, **{
        "format": {"const": DETAILS_FORMAT},
        "config": {"type": "string", "description": "the configuration, beside this file"},
        "producers": {
            "type": "object", "description": "one key per route, as in the configuration",
            "additionalProperties": {
                "type": "object",
                "properties": {"by_machine": {"type": "object", "additionalProperties": {"$ref": "#/$defs/route"}}}}},
        "fingerprint_information": {"type": "object", "description": "version 1: the information value of each "
                                    "feature (share of the producer uncertainty it removes)"},
        "fingerprints": {"type": "object", "description": "by_machine: naive Bayes counts per route on the features "
                         "that survive conversion.  counts[f]: per route {value: n}; \"default\": the counts most "
                         "routes share, used for a route of labels that has no key of its own ({}: a route with no "
                         "counts); values are the strings themselves for the features of string_valued, else JSON "
                         "(json.dumps); score as in the field \"score\""},
        "post_processors": {"type": "object", "description": "key \"STAGE ; PRODUCER_REGEX\": by_machine: the loss "
                            "the post-processor or embedding adds (added_max_pt, added_median_pt, added_p95_pt, "
                            "points_lost, points_gained), its creator (\"original kept\", \"absent\", \"any\" or a "
                            "regex) and the original Creators it keeps"},
        "not_measured": {"type": "object", "description": "per machine: the routes that made no probe PDF or could "
                         "not be measured, with set, tool, route, status and reason"},
        "pdfgraph2csv": {"type": "object", "description": "per machine: the pdfgraph2csv version that read the "
                         "probes (null: not run), with --producers none"},
        "loop_check": {"type": "object", "description": "per machine: the change in pdfgraph2csv's reading of the "
                       "probes between --producers none and the configuration (points, extras, colours_right, "
                       "digits_above_supported)"}}),
    "$defs": {
        "route": {
            "type": "object",
            "properties": {
                "variant_of": {"type": "string", "description": "a route drawn at another page scale (\"... scale "
                               "0.5\"): only what differs from this route (same machine) is written; read it as "
                               "that route's entry with these fields put over it, object by object"},
                "producer_of_record": {"type": "string"},
                "match": {
                    "type": "object",
                    "properties": {
                        "producer_strings_seen": {"type": "array", "items": {"type": "string"}},
                        "creator_strings_seen": {"type": "array", "items": {"type": "string"}},
                        "regex_check": {"type": "object", "description": "producer, creator: ok (the regex matches "
                                        "every string seen) and failures"}}},
                "rules_by_set": {"type": "object", "description": "the pdfgraph2csv rules (not those acting on "
                                 "every file) that acted on the route's PDFs of each probe set: probes (scatter), "
                                 "probes-kinds (line and bar), probes-nan (missing values); information only (until "
                                 "revision 6 their union was in the configuration's habits as rule:NAME, for pdfgraph2csv "
                                 "to skip the rules a known producer did not need; it skips none now)",
                                 "additionalProperties": {"type": "array", "items": {"type": "string"}}},
                "habit_details": {"type": "object", "description": "per habit: points_affected, points_eligible, "
                                  "fraction, probes_seen, probes; coincident_drawn_once: smallest_separation_drawn_twice, "
                                  "largest_separation_drawn_once ({data, pt}); corner_points_dropped: corners; "
                                  "draws_outside_limits: furthest_drawn ({data, pt}); invisible_copies, halo, "
                                  "fill_stroke, face_edge: order (before/after; larger/smaller first; fill/stroke "
                                  "first), visible_parts, size_ratio (visible over copy; larger over smaller; fill "
                                  "over stroke), how (alpha 0, text render mode 3, white on white, clipped away); "
                                  "legend_samples: universal"},
                "ticks": {"type": "object", "description": "the tick marks of the marker probes against the scale "
                          "the markers give (2026-12-24): axes, measured, not_measured (why: number of axes); "
                          "from (tick marks, or label centres where an axis has none: number of axes); error_pt "
                          "per axis and scale (linear, log; grid_error_pt: grid lines): n, bias (the signed median), median, p95, p99, max; "
                          "tick_accuracy_pt (2 x the larger 99th percentile, as accuracy_pt for markers); "
                          "label_centre_error_pt, label_centre_accuracy_pt: the same for label centres; scale, "
                          "pdfgraph2csv_scale: the largest error of a value read through the ticks, or through the "
                          "scale pdfgraph2csv fitted (max_pt; share of the axis; the probe and axis); snapped: the "
                          "device step the ticks lie on; reference_pt: how well the markers fix the true scale; "
                          "pdfgraph2csv_ticks_missed"},
                "tick_probes": {"type": "object", "description": "per graph of the tick probes (labels, turned45, "
                                "turned90, years: no tick marks; inward, crossing: the kind of tick; grid: grid lines "
                                "at the labels) and axis: from (what was measured: tick marks, grid lines or label "
                                "centres), values_of (probe: the ticks given; labels: the tool drew its own), "
                                "error_pt, scale and pdfgraph2csv_scale (as in ticks), labels_set: class (centred, "
                                "starts_at, ends_at, offset, unclear) with the median offset of the labels' middles "
                                "and its slope against their size; label_em_pt, label_font: the labels' text; shift_pt: "
                                "the places pdfgraph2csv took from the labels less the true ones, shift_varies_pt: how "
                                "much that changes along the axis"},
                "measurement": {"type": "object", "properties": {
                    "status": {"enum": ["ok", "failed"]}, "why": {"type": "array", "items": {"type": "string"}}}},
                "accuracy": {
                    "type": "object",
                    "properties": {
                        "quantisation": {"type": ["string", "null"]},
                        "marker_centre_offsets_pt": {"type": ["object", "null"], "description": "per probe series: the "
                                                     "offset of the marks from the true points found by the joint fit"},
                        "accuracy_pt": {"type": ["number", "null"], "description": "the step the marker positions are "
                                        "good to, page points: 2 x the larger 99th percentile error, outlier series "
                                        "left out (accuracy_user, in the units of the drawing space: accuracy_pt / "
                                        "ctm_scale)"},
                        "error_pt": _STATS, "error_pt_without_outliers": _STATS,
                        "outlier_series": {"type": ["array", "null"], "description": "series whose largest error is "
                                           "over 4 x the other series' 95th percentile (and 0.005 pt)"},
                        "series_max_error_pt": {"type": ["object", "null"]},
                        "decimals": {"type": ["object", "null"], "description": "marker_position, marker_path, "
                                     "placing_cm (decimals of the cm placing a form-drawn marker), page_path (95th "
                                     "percentile), page_cm, text (95th percentile), colour"},
                        "coordinate_decimals": {"type": ["integer", "null"], "description": "pdfgraph2csv's own "
                                                "read/tokenizer.coordinate_decimals (95th percentile, colours left out) of "
                                                "the streams the markers are drawn in, the most over the probe pages"},
                        "coordinate_decimals_by_page": {"type": ["object", "null"]},
                        "accuracy_by_kind": {"type": "object", "description": "line (line vertices), bar (bar ends): "
                                             "status, accuracy_pt, ctm_scale, decimals, error_pt (marker: the route's "
                                             "own fields)"}}},
                "measured": {"type": "object", "properties": {
                    "producer_string": {"type": "string"},
                    "pdfgraph2csv_version": {"type": ["string", "null"], "description": "the pdfgraph2csv that read "
                                             "the probes (\"none\" or null: not run); in the configuration until "
                                             "revision 6"}}}}}}}


if __name__ == "__main__":
    main()
__END_OF_ANALYSE_PY__
cat > "$SRC/variants.py" <<'__END_OF_VARIANTS_PY__'
"""variants.py: the PDFs pdf-habits.sh makes itself, and its catalog.

  variants.py direct OUT_DIR TRUTH_JSON
      the direct PDF writer: every probe graph drawn by hand-written PDF
      with known decimals (2, 3, 6) and page scales (1, 0.5: content in
      units of 2 pt under "0.5 0 0 0.5 0 0 cm"); what it writes is known
      exactly, so it checks the analyser
  variants.py mplscale OUT_DIR TRUTH_JSON
      matplotlib's pdf backend drawing the probes at figure scales 0.5, 1
      and 2 (the dependence on page scale)
  variants.py overlay IN.pdf OUT.pdf
      embedding by pikepdf: every page placed as a form on a larger page,
      scaled by 0.9 and moved
  variants.py catalog RUN_DIR
      catalog.tsv: every PDF of the run with its set, tool, route, producer
      of record, stage, parent, page scale and tool version
"""
import glob
import hashlib
import json
import math
import os
import re
import sys

W, H = 504.0, 360.0          # 7 x 5 in, as make-test-pdfs.sh
BOX = (60.0, 50.0, 420.0, 320.0)
# what the direct writer draws off its place, for analyse.py to find: the
# "grid" series as triangles about their centroids (box centre 2/3 pt above
# the point), and the y ticks of graph 6 a quarter point high
TRIANGLES = "grid"
SHIFTED_TICKS = (6, 0.25)
# and in the tick probes the years' labels 0.4 pt right of their places
DIRECT_LABEL_SHIFT = 0.4
HELVETICA = dict({c: 556 for c in "0123456789"}, **{"-": 333, ".": 278})      # AFM widths
DIGIT_MIDDLE = 0.35                                                            # half a digit's height (0.703)


def load_truth(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def tr(v, log):
    return math.log10(v) if log else v


# ------------------------------------------------------------------ direct

def direct_page(t, dec, scale):
    """The content stream of one probe graph, numbers with `dec` decimals,
    in content units of 1/scale... (page = scale x content)."""
    x0, y0, x1, y1 = BOX
    lx, ly = t["xscale"] == "log", t["yscale"] == "log"
    ux0, ux1 = tr(t["xlim"][0], lx), tr(t["xlim"][1], lx)
    uy0, uy1 = tr(t["ylim"][0], ly), tr(t["ylim"][1], ly)

    def px(v):
        return x0 + (tr(v, lx) - ux0) / (ux1 - ux0) * (x1 - x0)

    def py(v):
        return y0 + (tr(v, ly) - uy0) / (uy1 - uy0) * (y1 - y0)

    def n(v):
        # content units, `dec` decimals, fixed
        return "%.*f" % (dec, v / scale)

    out = []
    out.append("%g 0 0 %g 0 0 cm" % (scale, scale))
    out.append("0 G 1 w %s %s %s %s re S" % (n(x0), n(y0), n(x1 - x0), n(y1 - y0)))
    # ticks and labels at the limits and the middle
    labels = []

    def ticks(lo, hi, log):
        # every decade on a log axis, else five equal steps
        if log:
            return [(10.0 ** k, (k - lo) / (hi - lo)) for k in range(int(round(lo)), int(round(hi)) + 1)]
        return [(lo + (hi - lo) * k / 5.0, k / 5.0) for k in range(6)]

    tk = t.get("ticks")
    if tk:
        # the tick probes: Helvetica's own widths place each x label - level:
        # centred on its tick (the years 0.4 pt right of theirs); at 45
        # degrees: ending at it; at 90: centred on it
        size, L = 8.0, {"in": (4, 0), "both": (4, -4), "grid": (y1 - y0, 0)}.get(tk["marks"])
        out.append("%s w" % n(tk["width"]))
        for vx in tk["x"]:
            X, txt = px(vx), "%.10g" % vx
            w = size * sum(HELVETICA[c] for c in txt) / 1000.0
            if L:
                out.append("%s %s m %s %s l S" % (n(X), n(y0 + L[0]), n(X), n(y0 + L[1])))
            a = math.radians(tk["rotation"])
            back = {0: w / 2, 45: w, 90: w}[tk["rotation"]]
            at = (X - back * math.cos(a) + (DIRECT_LABEL_SHIFT if t["name"] == "years" else 0.0), y0 - 12 - back * math.sin(a))
            if tk["rotation"] == 90:       # (the digits' middle over the tick)
                at = (X + size * DIGIT_MIDDLE, at[1])
            out.append("BT /F1 %s Tf %.6f %.6f %.6f %.6f %s %s Tm (%s) Tj ET" % (
                n(size), math.cos(a), math.sin(a), -math.sin(a), math.cos(a), n(at[0]), n(at[1]), txt))
        G = (x1 - x0, 0) if tk["marks"] == "grid" else L
        for vy in tk["y"]:
            Y, txt = py(vy), "%.10g" % vy
            if G:
                out.append("%s %s m %s %s l S" % (n(x0 + G[0]), n(Y), n(x0 + G[1]), n(Y)))
            w = size * sum(HELVETICA[c] for c in txt) / 1000.0
            labels.append((x0 - 8 - w, Y - 3, txt))
        out.append("1 w")
    for vx, fx in ([] if tk else ticks(ux0, ux1, lx)):
        X = x0 + fx * (x1 - x0)
        out.append("%s %s m %s %s l S" % (n(X), n(y0), n(X), n(y0 - 4)))
        labels.append((X - 8, y0 - 16, "%.6g" % vx))
    for vy, fy in ([] if tk else ticks(uy0, uy1, ly)):
        Y = y0 + fy * (y1 - y0)
        Y += SHIFTED_TICKS[1] if t["name"] == "few" and t["graph"] == SHIFTED_TICKS[0] else 0.0
        out.append("%s %s m %s %s l S" % (n(x0), n(Y), n(x0 - 4), n(Y)))
        labels.append((x0 - 44, Y - 3, "%.6g" % vy))
    for X, Y, s in labels:
        out.append("BT /F1 %s Tf 1 0 0 1 %s %s Tm (%s) Tj ET" % (n(8), n(X), n(Y), s))
    out.append("BT /F1 %s Tf 1 0 0 1 %s %s Tm (Graph %d: %s) Tj ET" % (n(10), n(x0), n(y1 + 12), t["graph"], t["axes"]))
    # markers: squares of side 4 pt (TRIANGLES: triangles), the clip the plot box
    out.append("q %s %s %s %s re W n" % (n(x0 - 0.01), n(y0 - 0.01), n(x1 - x0 + 0.02), n(y1 - y0 + 0.02)))
    colours = {}
    pal = ["0.122 0.467 0.706", "1 0.498 0.055", "0.173 0.627 0.173", "0.839 0.153 0.157",
           "0.58 0.404 0.741", "0.549 0.337 0.294", "0.89 0.467 0.761", "0.498 0.498 0.498"]
    half = 2.0
    for p in t["points"]:
        if p["x"] is None or p["y"] is None:
            continue
        c = colours.setdefault(p["series"], pal[len(colours) % len(pal)])
        X, Y = px(p["x"]), py(p["y"])
        if p["series"] == TRIANGLES:
            out.append("%s rg %s %s m %s %s l %s %s l h f" % (
                c, n(X - half), n(Y - half * 2 / 3), n(X + half), n(Y - half * 2 / 3), n(X), n(Y + half * 4 / 3)))
            continue
        out.append("%s rg %s %s %s %s re f" % (c, n(X - half), n(Y - half), n(2 * half), n(2 * half)))
    out.append("Q")
    return "\n".join(out) + "\n"


def write_pdf(path, streams, producer):
    objs = []
    objs.append("<< /Type /Catalog /Pages 2 0 R >>")
    kids = " ".join("%d 0 R" % (4 + 2 * i) for i in range(len(streams)))
    objs.append("<< /Type /Pages /Kids [%s] /Count %d >>" % (kids, len(streams)))
    objs.append("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    for i, s in enumerate(streams):
        objs.append("<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %g %g] /Resources << /Font << /F1 3 0 R >> >> "
                    "/Contents %d 0 R >>" % (W, H, 5 + 2 * i))
        b = s.encode("latin-1")
        objs.append(("<< /Length %d >>\nstream\n" % len(b)) + s + "endstream")
    objs.append("<< /Producer (%s) /Creator (pdf-habits.sh direct writer) >>" % producer)
    info = len(objs)
    out = b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n"
    offs = []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += ("%d 0 obj\n" % i).encode() + o.encode("latin-1") + b"\nendobj\n"
    xref = len(out)
    out += ("xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)).encode()
    for o in offs:
        out += ("%010d 00000 n \n" % o).encode()
    out += ("trailer\n<< /Size %d /Root 1 0 R /Info %d 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, info, xref)).encode()
    with open(path, "wb") as f:
        f.write(out)


def direct(out, truth_path):
    truth = load_truth(truth_path)
    os.makedirs(out, exist_ok=True)
    for st, ts in (("probes", truth["sets"]["probes"]), ("probes-nan", truth["sets"]["probes-nan"]),
                   ("probes-ticks", truth["sets"].get("probes-ticks") or [])):
        for dec in (2, 3, 6):
            for scale in (1.0, 0.5):
                if not ts or (st != "probes" and (dec != 3 or scale != 1.0)):
                    continue
                name = "direct-d%d-s%g-%s.pdf" % (dec, scale, st)
                write_pdf(os.path.join(out, name), [direct_page(t, dec, scale) for t in ts],
                          "pdf-habits direct writer d%d s%g" % (dec, scale))
                side = dict(tool="direct", route="direct d%d" % dec, set=st, scale="%g" % scale,
                            producer="direct", tool_version="pdf-habits direct writer 2")
                with open(os.path.join(out, name[:-4] + ".side.json"), "w") as f:
                    json.dump(side, f)
    print("direct: written")


# ---------------------------------------------------------------- mplscale

MARKERS = ["o", "s", "^", "v", "D", "+", "x", "*", "1", "p", "h"]


def mplscale(out, truth_path):
    import matplotlib
    matplotlib.use("pdf")
    import matplotlib.pyplot as plt
    from matplotlib.backends.backend_pdf import PdfPages
    truth = load_truth(truth_path)
    os.makedirs(out, exist_ok=True)
    for scale in (0.5, 1.0, 2.0):
        name = "matplotlib-scale-s%g-probes.pdf" % scale
        k = 0       # (the marker kinds go round over the graphs, as in make-test-pdfs.sh)
        with PdfPages(os.path.join(out, name), metadata={"CreationDate": None}) as pdf:
            for t in truth["sets"]["probes"]:
                fig = plt.figure(figsize=(7 * scale, 5 * scale))
                ax = fig.add_axes([0.12, 0.12, 0.6, 0.78])
                order = []
                for p in t["points"]:
                    if p["series"] not in order:
                        order.append(p["series"])
                for i, s in enumerate(order):
                    xs = [p["x"] for p in t["points"] if p["series"] == s and p["x"] is not None and p["y"] is not None]
                    ys = [p["y"] for p in t["points"] if p["series"] == s and p["x"] is not None and p["y"] is not None]
                    if s == "anchor":
                        mk = MARKERS[0]
                    else:
                        mk = MARKERS[1 + k % (len(MARKERS) - 1)]
                        k += 1
                    ax.plot(xs, ys, linestyle="none", marker=mk, markersize=5 * scale,
                            markerfacecolor="none" if mk not in "+x1" else None, label=s)
                ax.set_xscale(t["xscale"])
                ax.set_yscale(t["yscale"])
                ax.set_xlim(*t["xlim"])
                ax.set_ylim(*t["ylim"])
                ax.set_title("Graph %d: %s" % (t["graph"], t["axes"]), fontsize=10 * scale)
                ax.tick_params(labelsize=8 * scale)
                ax.legend(loc="upper left", bbox_to_anchor=(1.02, 1.0), fontsize=7 * scale)
                pdf.savefig(fig)
                plt.close(fig)
        side = dict(tool="matplotlib", route="matplotlib pdf (figure scale)", set="probes",
                    scale="%g" % scale, producer="matplotlib", tool_version="matplotlib " + matplotlib.__version__)
        with open(os.path.join(out, name[:-4] + ".side.json"), "w") as f:
            json.dump(side, f)
    print("mplscale: written")


# ----------------------------------------------------------------- overlay

def overlay(src, dst):
    import pikepdf
    with pikepdf.open(src) as a, pikepdf.new() as b:
        for page in a.pages:
            mb = [float(v) for v in page.MediaBox]
            w, h = mb[2] - mb[0], mb[3] - mb[1]
            blank = b.add_blank_page(page_size=(w + 72, h + 72))
            blank.add_overlay(b.copy_foreign(page.as_form_xobject()),
                              pikepdf.Rectangle(30, 40, 30 + 0.9 * w, 40 + 0.9 * h))
        b.docinfo["/Producer"] = "pikepdf overlay (pdf-habits.sh)"
        b.save(dst, deterministic_id=True)


# ----------------------------------------------------------------- catalog

def producer_family(prod, tool, route):
    p = (prod or "").lower()
    rules = [("libreoffice", "libreoffice"), ("skia", "chrome (skia)"), ("chrom", "chrome (skia)"),
             ("qt ", "wkhtmltopdf (qt)"), ("wkhtmltopdf", "wkhtmltopdf (qt)"), ("cairo", "cairo"),
             ("pdftex", "pdftex"), ("xetex", "xetex"), ("xdvipdfmx", "xetex"), ("luatex", "luatex"),
             ("dvipdfm", "dvipdfmx"), ("reportlab", "reportlab"), ("matplotlib", "matplotlib"),
             ("ghostscript", "ghostscript"), ("pikepdf", "pikepdf"), ("qpdf", "qpdf"),
             ("direct writer", "direct"), ("pil", "pil (raster)"), ("img2pdf", "raster"),
             ("quartz", "quartz"), ("microsoft", "microsoft office")]
    for k, v in rules:
        if k in p:
            return v
    if "raster" in route:
        return "raster"
    return tool or "unknown"


def meta_of(path):
    m = {}
    if not os.path.exists(path):
        return m
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            if line.startswith("[page"):
                break
            k, _, v = line.partition(":")
            m[k.strip()] = v.strip()
    return m


def page_graphs(meta_path):
    """The graph each page holds ("1,2,3,4,6,7"), from a .meta file: a
    route that could not draw a graph leaves its page out."""
    out = []
    page = None
    if not os.path.exists(meta_path):
        return ""
    with open(meta_path, encoding="utf-8", errors="replace") as f:
        for line in f:
            m = re.match(r"\[page (\d+)\]", line)
            if m:
                page = int(m.group(1))
                continue
            m = re.match(r"graph: (\d+)", line)
            if m and page is not None:
                out.append(m.group(1))
                page = None
    return ",".join(out)


def catalog(run):
    import pikepdf
    versions = {}
    try:
        with open(os.path.join(run, "env.json")) as f:
            versions = json.load(f).get("tool_versions", {})
    except (OSError, ValueError):
        pass
    rows = []

    def producer_of(pdf):
        try:
            with pikepdf.open(pdf) as p:
                return str(p.docinfo.get("/Producer", "")), len(p.pages)
        except Exception:
            return "", 0

    def key_of(path):
        rel = os.path.relpath(path, run)
        return re.sub(r"[^A-Za-z0-9._-]+", "_", rel[:-4])

    originals = {}
    for st, d, pal in (("probes", "made", "tab10"), ("probes-nan", "made-nan", "tab10"),
                       ("probes-kinds", "made-kinds", "tab10"), ("probes-ticks", "made-ticks", "tab10"), ("probes", "made-default", "default")):
        for pdf in sorted(glob.glob(os.path.join(run, d, "*", "*-sigdigits.pdf"))):
            if "/_" in pdf.replace(os.sep, "/").split(run, 1)[-1]:
                continue
            m = meta_of(pdf[:-4] + ".meta")
            tool = m.get("tool") or os.path.basename(os.path.dirname(pdf))
            if tool in ("fonts",):
                continue
            route = "%s %s" % (tool, m.get("variant", ""))
            prod, n = producer_of(pdf)
            r = dict(key=key_of(pdf), path=os.path.relpath(pdf, run), set=st, tool=tool, route=route.strip(),
                     producer=producer_family(prod, tool, route), stage="original", parent="", scale="",
                     tool_version=versions.get(tool, ""), pages=str(n), page_graphs=page_graphs(pdf[:-4] + ".meta"),
                     palette=pal)
            rows.append(r)
            originals[r["path"]] = r
    for side in sorted(glob.glob(os.path.join(run, "extra", "*.side.json"))):
        with open(side) as f:
            s = json.load(f)
        pdf = side[:-len(".side.json")] + ".pdf"
        prod, n = producer_of(pdf)
        r = dict(key=key_of(pdf), path=os.path.relpath(pdf, run), set=s["set"], tool=s["tool"],
                 route=s["route"], producer=s.get("producer") or producer_family(prod, s["tool"], s["route"]),
                 stage="original", parent="", scale=s.get("scale", ""), tool_version=s.get("tool_version", ""),
                 pages=str(n), palette="tab10")
        rows.append(r)
        originals[r["path"]] = r
    for d, stage in (("post", "post"), ("embed", "embed")):
        for side in sorted(glob.glob(os.path.join(run, d, "*.side.json"))):
            with open(side) as f:
                s = json.load(f)
            pdf = side[:-len(".side.json")] + ".pdf"
            par = originals.get(s["parent_path"])
            if not par or not os.path.exists(pdf):
                continue
            prod, n = producer_of(pdf)
            r = dict(par)
            r.update(key=key_of(pdf), path=os.path.relpath(pdf, run), stage="%s:%s" % (stage, s["how"]),
                     parent=par["key"], producer=producer_family(prod, par["tool"], par["route"]), pages=str(n))
            rows.append(r)
    if not rows and os.path.exists(os.path.join(run, "catalog.tsv")):
        print("catalog: no PDFs (removed without --keep): the earlier catalog.tsv is kept")
        return
    cols = ["key", "path", "set", "tool", "route", "producer", "stage", "parent", "scale", "tool_version", "pages",
            "page_graphs", "palette"]
    with open(os.path.join(run, "catalog.tsv"), "w", encoding="utf-8") as f:
        f.write("\t".join(cols) + "\n")
        for r in rows:
            f.write("\t".join(str(r.get(c, "")).replace("\t", " ") for c in cols) + "\n")
    print("catalog: %d PDFs" % len(rows))


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "direct":
        direct(sys.argv[2], sys.argv[3])
    elif cmd == "mplscale":
        mplscale(sys.argv[2], sys.argv[3])
    elif cmd == "overlay":
        overlay(sys.argv[2], sys.argv[3])
    elif cmd == "catalog":
        catalog(sys.argv[2])
    else:
        sys.exit("variants.py: unknown command %s" % cmd)
__END_OF_VARIANTS_PY__
cat > "$SRC/run_p2c.py" <<'__END_OF_RUN_P2C_PY__'
"""run_p2c.py: run pdfgraph2csv.py under python3 -I (no script directory or
current directory on sys.path, no PYTHON* variables), with its own
directory, and only that, put back on the path.

Usage: python3 -I run_p2c.py PATH/pdfgraph2csv.py ARGS...
"""
import os
import runpy
import sys

script = os.path.abspath(sys.argv[1])
sys.path.insert(0, os.path.dirname(script))
sys.argv = [script] + sys.argv[2:]
runpy.run_path(script, run_name="__main__")
__END_OF_RUN_P2C_PY__
cat > "$SRC/make-test-pdfs.sh" <<'__END_OF_MAKE_TEST_PDFS_SH__'
#!/usr/bin/env bash
# make-test-pdfs.sh: build test PDFs of graphs for pdfgraph2csv, one graph per
# page, with every plotting tool found on this computer.  Runs on Linux
# (written for Linux Mint) and macOS (its own /bin/bash 3.2 is enough).
#
# Usage: make-test-pdfs.sh [options]
#   -c, --csv FILE        the data (default: ./significant-digits.csv)
#   -k, --kinds-csv FILE  data of the less used kinds of graph (default:
#                         chart-kinds.csv beside the CSV; written when missing)
#   -t, --thresholds FILE pdfgraph2csv's THRESHOLDS.md (default: beside the CSV;
#                         built-in values when missing)
#   -o, --out DIR         where the PDFs go (default: ./test-pdfs)
#   --only LIST           run only these steps (comma separated; see --list)
#   --skip LIST           leave these steps out
#   --suites LIST         suites the producers draw (default:
#                         sigdigits,styles,scatter,kinds)
#   --no-styles           leave out the styles suite
#   --no-scatter          leave out the scatter suite (10/1000/100000 points)
#   --no-kinds            leave out the chart-kinds suite
#   --no-thresholds       leave out the threshold boundary tests
#   --no-scales           leave out the scales suite
#   --scales-props LIST   scales properties (default: figure,plot,font,marker,
#                         line,tick,page,decimals,random)
#   --scales-levels LIST  scales levels (default: 0.35,0.5,0.71,1,1.41,2,2.83)
#   --no-post             do not run the post-processors
#   --post-all            post-process every PDF, not only *-sigdigits and fonts/
#   --timeout SECONDS     time limit of one producer run (default 3600)
#   --office-all-scatter  LibreOffice-drawn routes draw every 100,000-point
#                         scatter page (about 76 MB each), not only the circle ones
#   --list                list the steps and what each needs
#   -h, --help
#
# Output: OUT/<tool>/<tool>-<variant>-<suite>.pdf with NAME.meta beside each
# PDF; OUT/fonts, OUT/thresholds, OUT/scales, OUT/_post, OUT/_external;
# OUT/TOOLS.txt (tools found and missing), OUT/SUMMARY.txt, OUT/_logs.
# A missing program never stops the run: its step is recorded as skipped.
# The helper programs are embedded below and written to OUT/_build/src.

if [ -z "${BASH_VERSION:-}" ]; then echo "run with bash" >&2; exit 2; fi
set -o pipefail
# set -u only where an empty array is not "unset" (bash 4.4 and later)
if [ "${BASH_VERSINFO[0]}" -gt 4 ] || { [ "${BASH_VERSINFO[0]}" -eq 4 ] && [ "${BASH_VERSINFO[1]}" -ge 4 ]; }; then
  set -u
fi
export LC_ALL=C LANG=C
export SOURCE_DATE_EPOCH=1767225600          # 2026-01-01: no run dates in the PDFs
export FORCE_SOURCE_DATE=1
export PYTHONHASHSEED=0
export MPLBACKEND=pdf

SCRIPT_DIR=$(cd "$(dirname "$0")" && pwd)
CSV="./significant-digits.csv"; KINDS=""; THRESH=""; OUT="./test-pdfs"
ONLY=""; SKIP=""; SUITES="sigdigits,styles,scatter,kinds"
NO_THRESH=0; NO_SCALES=0; NO_POST=0; POST_ALL=0; STEP_TIMEOUT=3600
SCALES_PROPS=""; SCALES_LEVELS=""; DO_LIST=0

usage() { sed -n '2,/^$/p' "$0" | sed 's/^# \{0,1\}//'; }
drop_suite() { SUITES=$(echo ",$SUITES," | sed "s/,$1,/,/; s/^,//; s/,\$//"); }

while [ $# -gt 0 ]; do
  case "$1" in
    -c|--csv) CSV="$2"; shift ;;
    -k|--kinds-csv) KINDS="$2"; shift ;;
    -t|--thresholds) THRESH="$2"; shift ;;
    -o|--out) OUT="$2"; shift ;;
    --only) ONLY="$2"; shift ;;
    --skip) SKIP="$2"; shift ;;
    --suites) SUITES="$2"; shift ;;
    --no-styles) drop_suite styles ;;
    --no-scatter) drop_suite scatter ;;
    --no-kinds) drop_suite kinds ;;
    --no-thresholds) NO_THRESH=1 ;;
    --no-scales) NO_SCALES=1 ;;
    --scales-props) SCALES_PROPS="$2"; shift ;;
    --scales-levels) SCALES_LEVELS="$2"; shift ;;
    --no-post) NO_POST=1 ;;
    --office-all-scatter) export TP_OFFICE_ALL=1 ;;
    --post-all) POST_ALL=1 ;;
    --timeout) STEP_TIMEOUT="$2"; shift ;;
    --list) DO_LIST=1 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "unknown option: $1 (see --help)" >&2; exit 2 ;;
  esac
  shift
done

STEPS="matplotlib seaborn ggplot2 base-r gnuplot pgfplots metapost reportlab plotly bokeh vega
excel powerpoint libreoffice iwork swiftcharts matlab octave spice origin raw-svg fonts svg
post thresholds scales external"

if [ "$DO_LIST" = 1 ]; then
  cat <<'EOF'
step         what it makes, and what it needs
matplotlib   all four suites: pdf backend (plot() and scatter()), pgf backend with
             pdfLaTeX / XeLaTeX / LuaLaTeX, cairo (pycairo), EPS (+ ghostscript),
             svg (converted by the svg step).  python3 + matplotlib
seaborn      sigdigits, scatter.  python3 + seaborn
ggplot2      all four suites: cairo_pdf(), pdf(), svg(), svglite.  Rscript + ggplot2
             (svglite, ggpattern, hexbin optional)
base-r       sigdigits, scatter: pdf(), pdf() with dingbats, cairo_pdf(),
             postscript() + ghostscript, svg().  Rscript
gnuplot      all four suites: pdfcairo, postscript (+ ghostscript); sigdigits also svg,
             tikz and cairolatex (+ pdflatex).  gnuplot 5.2+
pgfplots     sigdigits, styles, scatter: pdfLaTeX, LuaLaTeX, XeLaTeX; sigdigits also
             LaTeX + dvipdfmx and LaTeX + dvips + ghostscript.  TeX with pgfplots
metapost     sigdigits, scatter: plain MetaPost (no graph package needed).  mpost
reportlab    sigdigits, scatter: direct PDF and SVG.  python3 + reportlab
plotly       sigdigits, scatter, kinds: write_image pdf and svg.  plotly + kaleido (1.x
             needs Chrome: plotly_get_chrome); else plotly.js in a selenium Firefox/Chrome
bokeh        sigdigits, scatter: SVG backend by export_svg.  bokeh + selenium with
             Firefox or Chrome (Selenium 4.6+ fetches the driver), or Chrome alone
vega         sigdigits, scatter: Vega-Lite by vl-convert or vega-cli
excel        sigdigits, scatter: native Excel XY charts (.xlsx by openpyxl) drawn by
             LibreOffice; on macOS also exported by Microsoft Excel
powerpoint   sigdigits, scatter: PowerPoint XY charts (python-pptx) drawn by
             LibreOffice Impress; on macOS also exported by Microsoft PowerPoint
libreoffice  sigdigits, scatter: native Calc XY charts through UNO.  soffice + uno
iwork        macOS: Numbers (the .xlsx) and Keynote (the .pptx) export PDF
swiftcharts  macOS 13+: Swift Charts through ImageRenderer.  swiftc
matlab       sigdigits, scatter: exportgraphics and print -vector, svg.  matlab
octave       sigdigits, scatter: each graphics toolkit (fltk with visible figures;
             xvfb-run when there is no display).  octave
spice        sigdigits, scatter: ngspice raw files, hardcopy + ghostscript.  ngspice
origin       Windows only: originpro script written to _external
raw-svg      sigdigits, scatter: hand-written SVG, plain elements and <use> symbols
fonts        graph 1 with fonts subset, embedded whole, as outlines, as SVG paths;
             pgfplots Type 1 subset and whole.  matplotlib, pdflatex, ghostscript
             or pdftocairo
svg          converts every SVG made above: rsvg-convert, Chrome, wkhtmltopdf, Inkscape,
             CairoSVG, LibreOffice Draw, 150 dpi raster; and EPS by ghostscript
post         ghostscript (3 routes), pdftocairo (and outlines through cairo SVG),
             mutool, CUPS-PDF; macOS: PDFKit, Quartz filter, cupsfilter, Acrobat,
             Illustrator, InDesign
thresholds   threshold boundary pages from THRESHOLDS.md.  python3
scales       the scales suite (A13).  python3 + pikepdf, matplotlib, pdflatex
             (pgfplots), Rscript (ggplot2), gnuplot
external     scripts for tools this computer cannot drive (Windows, Adobe, Office)

Always done, whatever --only and --skip say: chart-kinds.csv check, the tool check
(TOOLS.txt), and the meta files (NAME.meta beside every NAME.pdf).
EOF
  exit 0
fi

# ------------------------------------------------------------------ setup
[ -f "$CSV" ] || { echo "CSV not found: $CSV (use -c)" >&2; exit 2; }
CSV=$(cd "$(dirname "$CSV")" && pwd)/$(basename "$CSV")
CSV_DIR=$(dirname "$CSV")
[ -n "$KINDS" ] || KINDS="$CSV_DIR/chart-kinds.csv"
[ -n "$THRESH" ] || THRESH="$CSV_DIR/THRESHOLDS.md"
mkdir -p "$OUT" || exit 2
OUT=$(cd "$OUT" && pwd)
BUILD="$OUT/_build"; SRC="$BUILD/src"; LOGS="$OUT/_logs"; BIN="$BUILD/bin"
mkdir -p "$SRC" "$LOGS" "$BIN" "$BUILD/registry"
SUMMARY_LINES="$BUILD/summary.lines"; : > "$SUMMARY_LINES"
export TP_OUT="$OUT" TP_BUILD="$BUILD" TP_CSV="$CSV"
OS=$(uname -s 2>/dev/null || echo unknown)
IS_MAC=0; [ "$OS" = "Darwin" ] && IS_MAC=1

# macOS: Homebrew, MacTeX and the R framework on PATH; app bundles linked into BIN
if [ "$IS_MAC" = 1 ]; then
  for d in /opt/homebrew/bin /opt/homebrew/sbin /usr/local/bin /Library/TeX/texbin \
           /Library/Frameworks/R.framework/Resources/bin; do
    [ -d "$d" ] && case ":$PATH:" in *":$d:"*) ;; *) PATH="$d:$PATH" ;; esac
  done
  link_app() {   # link_app NAME "App Name.app/Contents/..." [more candidates]
    local name="$1"; shift
    command -v "$name" >/dev/null 2>&1 && return 0
    local c base
    for c in "$@"; do
      for base in /Applications "$HOME/Applications"; do
        if [ -x "$base/$c" ]; then ln -sf "$base/$c" "$BIN/$name"; return 0; fi
      done
    done
  }
  link_app soffice "LibreOffice.app/Contents/MacOS/soffice"
  link_app google-chrome "Google Chrome.app/Contents/MacOS/Google Chrome"
  link_app chromium "Chromium.app/Contents/MacOS/Chromium"
  link_app microsoft-edge "Microsoft Edge.app/Contents/MacOS/Microsoft Edge"
  link_app inkscape "Inkscape.app/Contents/MacOS/inkscape"
  link_app octave "Octave.app/Contents/Resources/usr/bin/octave"
  if ! command -v matlab >/dev/null 2>&1; then
    m=$(ls -d /Applications/MATLAB_R20*.app 2>/dev/null | sort | tail -1)
    [ -n "$m" ] && [ -x "$m/bin/matlab" ] && ln -sf "$m/bin/matlab" "$BIN/matlab"
  fi
fi
PATH="$BIN:$PATH"; export PATH

# timeout: GNU timeout, Homebrew gtimeout, or none
if command -v timeout >/dev/null 2>&1; then TIMEOUT="timeout"
elif command -v gtimeout >/dev/null 2>&1; then TIMEOUT="gtimeout"
else TIMEOUT=""; fi

# --------------------------------------------------------------- helpers
have() { command -v "$1" >/dev/null 2>&1; }
pymod() { python3 -c "import $1" >/dev/null 2>&1; }
texpkg() { have kpsewhich && [ -n "$(kpsewhich "$1" 2>/dev/null)" ]; }
rpkg() { have Rscript && Rscript -e "quit(status = !requireNamespace('$1', quietly = TRUE))" >/dev/null 2>&1; }
in_list() { case ",$2," in *",$1,"*) return 0 ;; esac; return 1; }
suite_on() { in_list "$1" "$SUITES"; }
want() {   # want STEP: is the step selected by --only/--skip and the --no options?
  if [ -n "$ONLY" ] && ! in_list "$1" "$ONLY"; then return 1; fi
  if [ -n "$SKIP" ] && in_list "$1" "$SKIP"; then return 1; fi
  case "$1" in
    thresholds) [ "$NO_THRESH" = 0 ] || return 1 ;;
    scales) [ "$NO_SCALES" = 0 ] || return 1 ;;
    post) [ "$NO_POST" = 0 ] || return 1 ;;
  esac
  return 0
}
record() {  # record STATUS TOOL WHAT DETAIL
  printf '%s\t%s\t%s\t%s\n' "$1" "$2" "$3" "$4" >> "$SUMMARY_LINES"
  case "$1" in
    made) printf '  made    %-12s %s\n' "$2" "$3${4:+ ($4)}" ;;
    skipped) printf '  skipped %-12s %s\n' "$2" "$3${4:+ ($4)}" ;;
    failed) printf '  FAILED  %-12s %s\n' "$2" "$3${4:+ ($4)}" ;;
  esac
}
made_pdf() {  # made_pdf TOOL PATH DESC: record a PDF if it exists, else a failure
  local p="$2" rel
  rel=${p#"$OUT"/}
  if [ -s "$p" ]; then
    record made "$1" "$rel" "$(python3 "$SRC/util.py" pages "$p" 2>/dev/null) pages, $3"
  else
    record failed "$1" "$rel" "see _logs/$4"
  fi
}
run() {   # run LOGNAME CMD...: run with the time limit, output appended to the log
  local log="$LOGS/$1.log"; shift
  if [ "$1" = PY ]; then shift; set -- python3 "$SRC/$1" "${@:2}"; fi
  echo "+ $*" >> "$log"
  if [ -n "$TIMEOUT" ]; then "$TIMEOUT" "$STEP_TIMEOUT" "$@" >> "$log" 2>&1
  else "$@" >> "$log" 2>&1; fi
}
run_quiet_long() {   # no time limit (scales)
  local log="$LOGS/$1.log"; shift
  if [ "$1" = PY ]; then shift; set -- python3 "$SRC/$1" "${@:2}"; fi
  echo "+ $*" >> "$log"; "$@" >> "$log" 2>&1
}
PY() { python3 "$SRC/$1" "${@:2}"; }
COMMON=(--out "$OUT" --build "$BUILD" --csv "$CSV" --kinds "$KINDS")
note_missing() { record skipped "$1" "$2" "$3 missing: see TOOLS.txt"; }

# ------------------------------------------------- embedded helper programs
write_sources() {
cat > "$SRC/model.py" <<'__END_OF_MODEL_PY__'
"""model.py: the pages of every suite, defined once for all tools.

Every producer draws the same pages in the same order.  This module defines
them (titles, data, axes, markers, options) and writes them to files that the
producers that are not written in Python read:

    BUILD/model/<suite>/manifest.tsv      n, id, title, kind, variant
    BUILD/model/<suite>/pNN.kv            key<TAB>value lines for page NN
    BUILD/model/<suite>/pNN.series.tsv    one line per series
    BUILD/model/<suite>/pNN.csv           the data, one row per drawn point
    BUILD/model/scatter/points-N.csv      shared data of the scatter suite

Suites: sigdigits (significant-digits.csv), styles (generated), scatter
(generated, 10 / 1000 / 100000 clustered points) and kinds (chart-kinds.csv).
All generated data come from fixed formulas and random.Random with fixed seeds,
so every run writes the same files.  No numpy: the R, gnuplot and TeX routes
need only python3.
"""
import csv
import datetime as dt
import math
import os
import random

PALETTE = ["#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd",
           "#8c564b", "#e377c2", "#7f7f7f", "#bcbd22", "#17becf"]

# marker kinds in the order of the specification
MARKERS = ["circle", "square", "triangle-up", "triangle-down", "diamond", "plus",
           "cross", "star", "asterisk", "pentagon", "hexagon"]
STROKE_ONLY = {"plus", "cross", "asterisk"}

W_IN, H_IN = 7.0, 5.0          # page size of every suite, inches

SCATTER_COUNTS = (10, 1000, 100000)
SCATTER_ALPHAS = (1.0, 0.3)
SCATTER_SYMBOLS = ("circle", "square", "triangle-up", "plus", "cross")
SCATTER_LIMITS = (-5.0, 5.0)
SCATTER_MARKER_PT = 4.0

CSV_COLS = ["series", "label", "x", "y", "z", "size", "open", "high", "low",
            "close", "err", "extra"]


def num(v):
    """Shortest round-trip text of a float (at most 17 significant digits)."""
    return repr(float(v))


class Page:
    """One page of a suite."""

    def __init__(self, suite, title, kind, variant="", **opts):
        self.suite = suite
        self.title = title
        self.kind = kind
        self.variant = variant
        self.opts = opts
        self.series = []          # dicts: name, marker, line, fill, width, size, alpha, color, rows
        self.xlim = opts.pop("xlim", None)
        self.ylim = opts.pop("ylim", None)
        self.xscale = opts.pop("xscale", "linear")
        self.yscale = opts.pop("yscale", "linear")
        self.xlabel = opts.pop("xlabel", "x")
        self.ylabel = opts.pop("ylabel", "y")
        self.describe = opts.pop("describe", "")
        self.generator = opts.pop("generator", "")
        self.data_rows = opts.pop("data_rows", None)   # exact source CSV lines (sigdigits, kinds)
        self.shared_data = opts.pop("shared_data", None)
        self.n = 0
        self.id = ""

    def add(self, name, rows, marker="none", line="none", fill="filled", width=1.0,
            size=6.0, alpha=1.0, color=None, **extra):
        """rows: list of dicts with keys from CSV_COLS (x, y, ...)."""
        if color is None:
            color = PALETTE[len(self.series) % len(PALETTE)]
        s = dict(name=name, marker=marker, line=line, fill=fill, width=width,
                 size=size, alpha=alpha, color=color, rows=rows)
        s.update(extra)
        if os.environ.get("TP_PALETTE") == "default" and self.suite == "sigdigits":
            s["palette"] = "default"
        self.series.append(s)
        return s

    def points(self):
        return sum(len(s["rows"]) for s in self.series)

    def xy(self, s):
        return [r["x"] for r in s["rows"]], [r["y"] for r in s["rows"]]


def xyrows(xs, ys, **const):
    out = []
    for x, y in zip(xs, ys):
        r = {"x": x, "y": y}
        r.update(const)
        out.append(r)
    return out


# --------------------------------------------------------------------- sigdigits

def sigdigits_pages(csv_path):
    with open(csv_path, newline="", encoding="utf-8") as f:
        text = f.read()
    lines = text.splitlines()
    header = lines[0]
    reader = csv.DictReader(lines)
    graphs = {}
    raw = {}
    for line, row in zip(lines[1:], reader):
        g = int(row["graph"])
        graphs.setdefault(g, []).append(row)
        raw.setdefault(g, []).append(line)
    pages = []
    # (the marker kinds go round over the graphs, not within each: the
    # anchors are circles, the other series take the next kind of the
    # rest, so that every kind is drawn - most with a hundred markers or
    # more - and its offset can be measured, not only the first few kinds)
    k = 0
    for g in sorted(graphs):
        rows = graphs[g]
        axes = rows[0]["axes"]
        logx = axes.split(" x ")[0].startswith("log")
        logy = axes.split(" x ")[-1].strip().startswith("log")
        anchors = [r for r in rows if r["series"] == "anchor"]
        ax_ = [float(r["x"]) for r in anchors] or [float(r["x"]) for r in rows]
        ay_ = [float(r["y"]) for r in anchors] or [float(r["y"]) for r in rows]
        p = Page("sigdigits", f"Graph {g}: {axes}", "sigdigits", f"graph{g}",
                 xlim=(min(ax_), max(ax_)), ylim=(min(ay_), max(ay_)),
                 xscale="log" if logx else "linear", yscale="log" if logy else "linear",
                 describe=f"significant-digits.csv graph {g}: markers only, one marker kind per "
                          "series, legend outside right, axis limits from the anchor points",
                 data_rows=[header] + raw[g], graph=g)
        if rows[0].get("ticks"):
            # (pdf-habits.sh's tick probes: Probe.ticks_text)
            tk = dict(c.split("=", 1) for c in rows[0]["ticks"].split("|"))
            p.opts.update(xticks=[float(v) for v in tk["x"].split(";")], yticks=[float(v) for v in tk["y"].split(";")],
                          tickmarks=tk["marks"], tickrotation=int(tk["rotation"]), tickwidth=float(tk["width"]))
        order = []
        for r in rows:
            if r["series"] not in order:
                order.append(r["series"])
        for i, name in enumerate(order):
            sr = [{"x": float(r["x"]), "y": float(r["y"])} for r in rows if r["series"] == name]
            # (a series named "line:..." is drawn as a solid line without
            # markers, one named "bar:..." as vertical bars from 0, BAR_WIDTH
            # wide in x units: pdf-habits.sh's line and bar probes)
            if name.startswith(LINE_PREFIX):
                p.add(name, sr, line="solid", width=1.0)
                continue
            if name.startswith(BAR_PREFIX):
                p.add(name, sr, kindof="bar", size=BAR_WIDTH)
                continue
            if name == "anchor":
                mk = MARKERS[0]
            else:
                mk = MARKERS[1 + k % (len(MARKERS) - 1)]
                k += 1
            p.add(name, sr, marker=mk, size=5.0, fill="open" if mk not in STROKE_ONLY else "filled")
        pages.append(p)
    return pages


class Ticks:
    """The axes of a tick probe page: x and y [(value, label)], marks (out,
    in, both, none, or grid: grid lines and no marks), rotation of the x
    labels (degrees), width of the ticks (pt)."""

    def __init__(self, o):
        self.x = [(v, f"{v:.10g}") for v in o["xticks"]]
        self.y = [(v, f"{v:.10g}") for v in o["yticks"]]
        self.marks, self.rotation, self.width = o["tickmarks"], o["tickrotation"], o["tickwidth"]
        self.grid = self.marks == "grid"
        self.bare = self.marks in ("none", "grid")      # (no tick marks)


def ticks(p):
    """The page's Ticks, or None: the tool's own ticks."""
    return Ticks(p.opts) if "xticks" in p.opts else None


LINE_PREFIX, BAR_PREFIX, BAR_WIDTH = "line:", "bar:", 0.6


def line_series(s):
    """A series drawn as a line only (no markers)."""
    return s.get("marker") == "none" and s.get("line", "none") != "none" and s.get("kindof", "") != "bar"


def bar_series(s):
    """A series drawn as vertical bars from 0, s["size"] x units wide."""
    return s.get("kindof", "") == "bar"


def default_palette(s):
    """Draw this series in the tool's own default colours (TP_PALETTE=default:
    pdf-habits.sh --palettes default), not in s["color"]?  Producers that have
    no default palette of their own ignore it and draw s["color"]."""
    return s.get("palette") == "default"


# ------------------------------------------------------------------------ styles

def linspace(a, b, n):
    return [a + (b - a) * i / (n - 1) for i in range(n)]


SX = [1.0, 2, 3, 4, 5, 6, 7, 8]
SY = [2.0, 4, 3, 6, 5, 8, 7, 9]
CATS = ["A", "B", "C", "D", "E"]
V1 = [3.0, 7, 2, 5, 4]
V2 = [4.0, 2, 6, 3, 5]
FLOAT_LO = [1.0, 2.5, 0.5, 3, 2]
HATCHES = [("hatched", "///"), ("dotted", ".."), ("cross-hatched", "xx"),
           ("back-hatched", "\\\\"), ("grid", "++")]
LINE_STYLES = ["solid", "dashed", "dotted", "dash-dot"]


def styles_pages():
    P = []

    def page(title, kind, variant="", **kw):
        p = Page("styles", title, kind, variant, **kw)
        P.append(p)
        return p

    # markers: 11 kinds x (filled, open, filled-with-edge) x (3, 6, 12 pt)
    for fill in ("filled", "open", "filled-with-edge"):
        for size in (3, 6, 12):
            p = page(f"Markers: {fill}, {size} pt", "markers", f"{fill}-{size}",
                     xlim=(0, 9), ylim=(0, len(MARKERS) + 1), fill=fill, size_pt=size,
                     generator="x = 1..8, y = row number (11 for the first kind, 1 for the last)",
                     describe="one series per marker kind, 8 points each")
            for i, m in enumerate(MARKERS):
                p.add(m, xyrows(SX, [float(len(MARKERS) - i)] * 8), marker=m,
                      fill="filled" if m in STROKE_ONLY else fill, size=size,
                      width=1.0 if m in STROKE_ONLY else 0.8)

    # lines: 4 styles x 3 widths x with and without markers, and a step page
    x = linspace(0, 10, 21)
    for markers in (False, True):
        for lw in (0.5, 1.5, 3.0):
            p = page(f"Lines: width {lw} pt, {'with' if markers else 'no'} markers", "lines",
                     f"w{lw}-{'m' if markers else 'n'}", xlim=(0, 10), ylim=(-1.5, 10),
                     width=lw, markers=markers,
                     generator="x = 0..10 in 21 steps, y = sin(x / 2) + 2.5 i for style i")
            for i, ls in enumerate(LINE_STYLES):
                p.add(ls, xyrows(x, [math.sin(v / 2) + 2.5 * i for v in x]), line=ls, width=lw,
                      marker="circle" if markers else "none", size=4.0)
    p = page("Step lines: pre, mid, post", "step", xlim=(0, 10), ylim=(0, 26),
             generator="x = 0..10, y = 1 3 2 5 4 6 3 7 5 8 6, + 8 per series")
    ys = [1.0, 3, 2, 5, 4, 6, 3, 7, 5, 8, 6]
    for i, w in enumerate(("pre", "mid", "post")):
        p.add(f"step {w}", xyrows(list(map(float, range(11))), [v + 8 * i for v in ys]),
              line="solid", width=1.5, where=w)

    # bars
    ci = [float(i) for i in range(5)]

    def bars(title, variant, **kw):
        return page(title, "bars", variant, generator="categories A..E, v1 = 3 7 2 5 4, "
                    "v2 = 4 2 6 3 5", **kw)
    p = bars("Bars: vertical", "vertical", ylim=(0, 8), cats=CATS)
    p.add("v1", [{"x": c, "y": v, "label": k} for c, v, k in zip(ci, V1, CATS)])
    p = bars("Bars: horizontal", "horizontal", xlim=(0, 8), cats=CATS)
    p.add("v1", [{"x": c, "y": v, "label": k} for c, v, k in zip(ci, V1, CATS)])
    p = bars("Bars: grouped", "grouped", ylim=(0, 8), cats=CATS)
    p.add("v1", [{"x": c - 0.2, "y": v, "label": k, "size": 0.4} for c, v, k in zip(ci, V1, CATS)])
    p.add("v2", [{"x": c + 0.2, "y": v, "label": k, "size": 0.4} for c, v, k in zip(ci, V2, CATS)])
    p = bars("Bars: stacked", "stacked", ylim=(0, 12), cats=CATS)
    p.add("v1", [{"x": c, "y": v, "label": k, "low": 0.0} for c, v, k in zip(ci, V1, CATS)])
    p.add("v2", [{"x": c, "y": v + b, "label": k, "low": b} for c, v, b, k in zip(ci, V2, V1, CATS)])
    p = bars("Bars: diverging around 0", "diverging", xlim=(-8, 8), cats=CATS)
    p.add("agree", [{"x": c, "y": v, "label": k} for c, v, k in zip(ci, V1, CATS)])
    p.add("disagree", [{"x": c, "y": -v, "label": k} for c, v, k in zip(ci, V2, CATS)])
    p = bars("Bars: floating ranges", "floating", ylim=(0, 10), cats=CATS)
    p.add("range", [{"x": c, "y": lo + v, "low": lo, "label": k}
                    for c, v, lo, k in zip(ci, V2, FLOAT_LO, CATS)])
    p = bars("Bars: rounded corners", "rounded", ylim=(0, 8), cats=CATS, radius=0.15)
    p.add("v1", [{"x": c, "y": v, "label": k} for c, v, k in zip(ci, V1, CATS)])
    for caps in (True, False):
        p = bars(f"Bars: error bars {'with' if caps else 'without'} caps",
                 "errcaps" if caps else "errnocaps", ylim=(0, 10), cats=CATS, caps=caps)
        p.add("v1", [{"x": c, "y": v, "err": 0.2 * v + 0.3, "label": k}
                     for c, v, k in zip(ci, V1, CATS)])
    p = bars("Bars: hatched, dotted and cross-hatched patterns", "patterns", ylim=(0, 8),
             cats=[h[0] for h in HATCHES])
    for i, (name, h) in enumerate(HATCHES):
        p.add(name, [{"x": float(i), "y": V1[i], "label": name}], hatch=h, fill="white")

    # axis variants, each on a small scatter
    def axis(title, variant, **kw):
        kw.setdefault("generator", "x = 1..8, y = 2 4 3 6 5 8 7 9")
        return page(title, "axis", variant, **kw)
    p = axis("Axis: linear", "linear", xlim=(0, 9), ylim=(0, 10))
    p.add("points", xyrows(SX, SY), marker="circle")
    p = axis("Axis: log", "log", xlim=(1, 1e9), ylim=(1, 1e4), xscale="log", yscale="log",
             generator="x = 10^(1..8), y = 10^(y / 3) for y = 2 4 3 6 5 8 7 9")
    p.add("points", xyrows([10.0 ** v for v in SX], [10 ** (v / 3) for v in SY]), marker="circle")
    p = axis("Axis: reversed x and y", "reversed", xlim=(9, 0), ylim=(10, 0))
    p.add("points", xyrows(SX, SY), marker="circle")
    t0 = dt.datetime(2026, 1, 1)
    times = [t0 + dt.timedelta(hours=9 * i) for i in range(8)]
    p = axis("Axis: date and time", "date", ylim=(0, 10),
             generator="x = 2026-01-01 00:00 + 9 h steps (x is hours since then), "
                       "y = 2 4 3 6 5 8 7 9", xlim=(-6.0, 69.0), t0="2026-01-01 00:00")
    p.add("points", [{"x": (t - t0).total_seconds() / 3600.0, "y": y,
                      "label": t.strftime("%Y-%m-%d %H:%M")} for t, y in zip(times, SY)],
          marker="circle")
    colours = ["red", "green", "blue", "cyan", "magenta", "yellow", "black", "white"]
    p = axis("Axis: category", "category", ylim=(0, 10), cats=colours,
             xlim=(-0.5, 7.5))
    p.add("points", [{"x": float(i), "y": y, "label": c} for i, (c, y) in
                     enumerate(zip(colours, SY))], marker="circle")
    for d, name in (("in", "in"), ("out", "out"), ("inout", "both")):
        p = axis(f"Axis: ticks {name}", f"ticks-{d}", xlim=(0, 9), ylim=(0, 10), ticks=d,
                 describe="ticks on all four sides, minor ticks on")
        p.add("points", xyrows(SX, SY), marker="circle")
    p = axis("Axis: no tick marks, labels as implicit marks", "ticks-none", xlim=(0, 9),
             ylim=(0, 10), ticks="none",
             describe="axis lines with tick labels but no tick marks: each label stands for "
                      "its tick position")
    p.add("points", xyrows(SX, SY), marker="circle")
    p = axis("Axis: grid lines as tick marks", "grid-ticks", xlim=(0, 9), ylim=(0, 10),
             ticks="grid",
             describe="no tick marks: a line drawn through the whole plot at every tick "
                      "position marks it")
    p.add("points", xyrows(SX, SY), marker="circle")
    p = axis("Axis: twin right axis", "twin", xlim=(0, 9), ylim=(0, 10), y2lim=(0, 1000),
             generator="left: y = 2 4 3 6 5 8 7 9; right: 100 x the reversed y")
    p.add("left", xyrows(SX, SY), marker="circle")
    p.add("right", xyrows(SX, [100.0 * v for v in SY[::-1]]), marker="square", axis2=True)
    p = axis("Axis: top axis", "top", xlim=(0, 9), ylim=(0, 10), xlabel="inch",
             top="cm", top_factor=2.54, describe="top axis in cm, bottom axis in inch")
    p.add("points", xyrows(SX, SY), marker="circle")
    for name, variant, scale in (("units (ms)", "units", 1.0), ("SI prefixes", "si", 1e6),
                                 ("x10^n multiplier", "pow10", 1e-6),
                                 ("percent", "percent", 0.1),
                                 ("thousands separators", "thousands", 12500.0)):
        p = axis(f"Tick labels: {name}", f"labels-{variant}", xlim=(0, 9 * scale),
                 ylim=(0, 10 * scale), labels=variant, scale=scale,
                 generator=f"x = (1..8) x {num(scale)}, y = (2 4 3 6 5 8 7 9) x {num(scale)}")
        p.add("points", xyrows([v * scale for v in SX], [v * scale for v in SY]), marker="circle")
    p = axis("Tick labels: rotated 45 and 90 degrees", "labels-rotated", xlim=(0, 9000),
             ylim=(0, 10), generator="x = 1000 x (1..8), y = 2 4 3 6 5 8 7 9")
    p.add("points", xyrows([v * 1000 for v in SX], SY), marker="circle")

    # legends
    for name, variant in (("inside upper left", "inside"), ("outside right", "outside"),
                          ("below", "below"), ("top-right", "topright"),
                          ("inside, frameless", "frameless"),
                          ("inside, three columns", "columns")):
        p = page(f"Legend: {name}", "legend", variant, xlim=(0, 9), ylim=(0, 12),
                 frame=variant != "frameless", ncol=3 if variant in ("below", "columns") else 1,
                 generator="line: y; dashed: y - 1; triangles: y - 2; bars 0.2..1.0; "
                           "area 0..0.5; y = 2 4 3 6 5 8 7 9")
        p.add("line + circle", xyrows(SX, SY), marker="circle", line="solid", width=1.5)
        p.add("dashed + square", xyrows(SX, [v - 1 for v in SY]), marker="square",
              line="dashed", width=1.5)
        p.add("triangles only", xyrows(SX, [v - 2 for v in SY]), marker="triangle-up")
        p.add("bars", [{"x": x_, "y": 1.0, "low": 0.2, "size": 0.5} for x_ in SX], kindof="bar")
        p.add("area", [{"x": x_, "y": 0.5, "low": 0.0} for x_ in SX], kindof="area", alpha=0.3)

    # special charts
    gx = linspace(-3, 3, 25)
    gy = linspace(-2, 2, 17)
    grid = [{"x": a, "y": b, "z": math.exp(-(a * a + b * b) / 2) + 0.3 * math.sin(2 * a)}
            for b in gy for a in gx]
    form = "z = exp(-(x^2 + y^2) / 2) + 0.3 sin(2x) on a 25 x 17 grid, x -3..3, y -2..2"
    for title, variant in (("Heat map (vector tiles) with colour bar", "heat-vector"),
                           ("Heat map (image) with colour bar", "heat-image"),
                           ("Filled contours with colour bar", "contour")):
        p = page(title, "special", variant, xlim=(-3, 3), ylim=(-2, 2), generator=form,
                 nx=25, ny=17)
        p.add("z", grid)
    p = page("Area chart (stacked)", "special", "area", xlim=(1, 8), ylim=(0, 25),
             generator="a = y, b = reversed y, c = y / 2, stacked; y = 2 4 3 6 5 8 7 9")
    base = [0.0] * 8
    for name, vals in (("a", SY), ("b", SY[::-1]), ("c", [v / 2 for v in SY])):
        top = [b + v for b, v in zip(base, vals)]
        p.add(name, [{"x": x_, "y": t, "low": b} for x_, t, b in zip(SX, top, base)],
              kindof="area")
        base = top
    rng = random.Random(12345)
    groups = [[rng.gauss(i, 1 + i / 3) for _ in range(200)] for i in range(4)]
    for title, variant in (("Box plot", "box"), ("Violin plot", "violin")):
        p = page(title, "special", variant, cats=["A", "B", "C", "D"], xlim=(0.5, 4.5),
                 generator="4 groups of 200 normal values, mean i, sd 1 + i / 3, "
                           "random.Random(12345).gauss")
        for i, g in enumerate(groups):
            p.add("ABCD"[i], [{"x": float(i + 1), "y": v} for v in g])
    p = page("Pie chart", "special", "pie", cats=["A", "B", "C", "D", "E"],
             generator="shares 35 25 20 12 8, starting at 90 degrees, counter-clockwise")
    p.add("shares", [{"x": float(i), "y": v, "label": c}
                     for i, (c, v) in enumerate(zip("ABCDE", [35.0, 25, 20, 12, 8]))])

    # 2 x 2 subplots
    p = page("Subplots 2 x 2, shared axes", "subplots", xlim=(0, 10), ylim=(-1.5, 1.5),
             generator="panel k (a..d): y = sin(x + k) on x = 0..10 in 41 steps, markers on panel b and d",
             describe="four panels with shared x and y axes and panel letters (a) to (d)")
    xs = linspace(0, 10, 41)
    for k in range(4):
        p.add(f"({'abcd'[k]})", xyrows(xs, [math.sin(v + k) for v in xs]), line="solid",
              width=1.0, marker="circle" if k % 2 else "none", size=3.0, panel=k)
    return P


# ----------------------------------------------------------------------- scatter

SCATTER_CENTRES = [(-3.0, -2.0, 0.25), (-1.0, 2.5, 0.15), (0.5, -0.5, 0.35),
                   (2.5, 1.5, 0.12), (3.0, -3.0, 0.2)]


def scatter_points(n):
    """n points: 75% in five tight clusters, 25% spread out, all inside -4.8..4.8.
    Every point is drawn, including any that coincide."""
    rng = random.Random(2026 + n)
    pts = []
    for i in range(n):
        if i % 4 == 3:
            pts.append((rng.uniform(-4.8, 4.8), rng.uniform(-4.8, 4.8)))
        else:
            cx, cy, sd = SCATTER_CENTRES[i % 5]
            x = min(4.8, max(-4.8, rng.gauss(cx, sd)))
            y = min(4.8, max(-4.8, rng.gauss(cy, sd)))
            pts.append((x, y))
    return pts


def scatter_pages():
    P = []
    cache = {}
    for n in SCATTER_COUNTS:
        cache[n] = [{"x": x, "y": y} for x, y in scatter_points(n)]
        for alpha in SCATTER_ALPHAS:
            for sym in SCATTER_SYMBOLS:
                a = "opaque" if alpha == 1.0 else f"alpha {alpha}"
                p = Page("scatter", f"Scatter: {n} points, {a}, {sym} markers", "scatter",
                         f"n{n}-a{alpha}-{sym}", xlim=SCATTER_LIMITS, ylim=SCATTER_LIMITS,
                         shared_data=f"points-{n}.csv", count=n,
                         generator=f"{n} points from random.Random({2026 + n}): 3 in 4 in five "
                                   "clusters (centres and sd: " +
                                   "; ".join(f"{a_} {b_} sd {c_}" for a_, b_, c_ in SCATTER_CENTRES)
                                   + "), 1 in 4 uniform in -4.8..4.8; the same points on every "
                                   "page of this count",
                         describe=f"the same scatter of {n} points, {sym} markers of "
                                  f"{SCATTER_MARKER_PT:g} pt, {a}")
                p.add(f"{n} points", cache[n], marker=sym, size=SCATTER_MARKER_PT, alpha=alpha,
                      fill="filled")
                P.append(p)
    return P


# ------------------------------------------------------------------------- kinds

def kinds_pages(csv_path):
    with open(csv_path, newline="", encoding="utf-8") as f:
        text = f.read()
    lines = text.splitlines()
    header = lines[0]
    # csv lines may contain quoted commas but never newlines inside a field
    rows = list(csv.DictReader(lines))
    by = {}
    raw = {}
    for line, r in zip(lines[1:], rows):
        g = int(r["graph"])
        by.setdefault(g, []).append(r)
        raw.setdefault(g, []).append(line)
    P = []
    for g in sorted(by):
        rs = by[g]
        kind = rs[0]["kind"]
        p = Page("kinds", f"Kinds {g}: {kind}", "kinds", kind, axes=rs[0]["axes"],
                 data_rows=[header] + raw[g], graph=g,
                 describe=rs[0]["axes"])
        order = []
        for r in rs:
            if r["series"] not in order:
                order.append(r["series"])
        for i, name in enumerate(order):
            out = []
            for j, r in enumerate(rs):
                if r["series"] != name:
                    continue
                d = {"label": r["label"], "_order": j, "extra": str(j)}
                for c in ("x", "y", "z", "size", "open", "high", "low", "close"):
                    if r[c] != "":
                        d[c] = float(r[c])
                out.append(d)
            p.add(name, out, marker=MARKERS[i % len(MARKERS)], size=5.0)
        lims = KIND_LIMITS.get(kind)
        if lims:
            p.xlim, p.ylim = lims
            widen_to_data(p)
        P.append(p)
    return P


KIND_LIMITS = {
    "symlog": ((0, 10), (-1000, 1000)), "logit": ((0, 10), (0.001, 0.999)),
    "probit": ((-4, 4), (0.001, 0.999)), "sqrt": ((0, 10), (0, 100)),
    "reciprocal": ((250, 1000), (1e-4, 1e5)), "polar": (None, (0, 10)),
    "radar": (None, (0, 100)), "bubble": ((0, 100), (0, 100)), "hexbin": ((-4, 6), (-4, 6)),
}


KIND_LOG_Y = {"reciprocal"}


def widen_to_data(p):
    """Every point is drawn: widen a kinds graph's axis limits to take in all its
    points (to whole decades on a log axis) and say so on the page."""
    if p.variant in ("polar", "radar", "logit", "probit"):
        return
    notes = []
    for axis in ("x", "y"):
        lim = p.xlim if axis == "x" else p.ylim
        if not lim:
            continue
        vals = [r[axis] for s in p.series for r in s["rows"] if axis in r]
        if not vals:
            continue
        lo, hi = min(lim), max(lim)
        dlo, dhi = min(vals), max(vals)
        if dlo >= lo and dhi <= hi:
            continue
        if axis == "y" and p.variant in KIND_LOG_Y:
            lo = min(lo, 10.0 ** math.floor(math.log10(dlo)))
            hi = max(hi, 10.0 ** math.ceil(math.log10(dhi)))
        else:
            lo, hi = min(lo, dlo), max(hi, dhi)
        new = (lo, hi)
        if axis == "x":
            p.xlim = new
        else:
            p.ylim = new
        notes.append(f"{axis} limits widened to {num(lo)}..{num(hi)} to take in every point "
                     f"(the data run from {num(dlo)} to {num(dhi)})")
    if notes:
        p.describe = (p.describe + "; " if p.describe else "") + "; ".join(notes)


# -------------------------------------------------------------------------- all

def load(sig_csv, kinds_csv=None, suites=("sigdigits", "styles", "scatter", "kinds")):
    out = {}
    for s in suites:
        if s == "sigdigits":
            out[s] = sigdigits_pages(sig_csv)
        elif s == "styles":
            out[s] = styles_pages()
        elif s == "scatter":
            out[s] = scatter_pages()
        elif s == "kinds" and kinds_csv and os.path.exists(kinds_csv):
            out[s] = kinds_pages(kinds_csv)
    for s, pages in out.items():
        for i, p in enumerate(pages, 1):
            p.n = i
            p.id = f"{s}-{i:02d}-{p.kind}" + (f"-{p.variant}" if p.variant else "")
    return out


def cap_points(page, cap):
    """Copy of a scatter page with at most `cap` points (TeX memory).  Returns
    (page, note)."""
    if cap is None or page.points() <= cap:
        return page, ""
    import copy
    q = copy.copy(page)
    q.series = []
    for s in page.series:
        t = dict(s)
        t["rows"] = s["rows"][:cap]
        q.series.append(t)
    return q, f"capped at the first {cap} of {page.points()} points (TeX memory)"


def tsv_cell(v):
    return str(v).replace("\t", " ").replace("\n", " ")


def export(pages_by_suite, build):
    """Write the model files for the producers that are not Python."""
    for suite, pages in pages_by_suite.items():
        d = os.path.join(build, "model", suite)
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "manifest.tsv"), "w", encoding="utf-8") as m:
            m.write("n\tid\ttitle\tkind\tvariant\n")
            for p in pages:
                m.write(f"{p.n}\t{p.id}\t{tsv_cell(p.title)}\t{p.kind}\t{p.variant}\n")
        shared_done = set()
        for p in pages:
            base = os.path.join(d, f"p{p.n:02d}")
            with open(base + ".kv", "w", encoding="utf-8") as f:
                kv = {"n": p.n, "id": p.id, "title": p.title, "kind": p.kind,
                      "variant": p.variant, "xscale": p.xscale, "yscale": p.yscale,
                      "xlabel": p.xlabel, "ylabel": p.ylabel}
                if p.xlim:
                    kv["xlim"] = f"{num(p.xlim[0])} {num(p.xlim[1])}"
                if p.ylim:
                    kv["ylim"] = f"{num(p.ylim[0])} {num(p.ylim[1])}"
                for k, v in p.opts.items():
                    if isinstance(v, (list, tuple)):
                        v = "|".join(num(x) if isinstance(x, (int, float)) and
                                     not isinstance(x, bool) else str(x) for x in v)
                    elif isinstance(v, bool):
                        v = "1" if v else "0"
                    elif isinstance(v, float):
                        v = num(v)
                    kv[k] = v
                if p.shared_data:
                    kv["data"] = p.shared_data
                for k, v in kv.items():
                    f.write(f"{k}\t{tsv_cell(v)}\n")
            with open(base + ".series.tsv", "w", encoding="utf-8") as f:
                f.write("i\tname\tmarker\tline\tfill\twidth\tsize\talpha\tcolor\thatch\twhere\t"
                        "kindof\taxis2\tpanel\tcount\tpalette\n")
                for i, s in enumerate(p.series, 1):
                    f.write("\t".join(tsv_cell(x) for x in (
                        i, s["name"], s["marker"], s["line"], s["fill"], num(s["width"]),
                        num(s["size"]), num(s["alpha"]), s["color"], s.get("hatch", ""),
                        s.get("where", ""), s.get("kindof", ""),
                        "1" if s.get("axis2") else "0", s.get("panel", ""),
                        len(s["rows"]), s.get("palette", ""))) + "\n")
            if p.shared_data:
                path = os.path.join(d, p.shared_data)
                if path not in shared_done:
                    write_rows(path, [(p.series[0]["name"], r) for r in p.series[0]["rows"]])
                    shared_done.add(path)
            else:
                write_rows(base + ".csv", [(s["name"], r) for s in p.series for r in s["rows"]])


def write_rows(path, named_rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(CSV_COLS)
        for name, r in named_rows:
            w.writerow([name] + [num(r[c]) if isinstance(r.get(c), float) else
                                 ("" if r.get(c) is None else r.get(c)) for c in CSV_COLS[1:]])


if __name__ == "__main__":
    import sys
    sig, kinds, build = sys.argv[1], sys.argv[2], sys.argv[3]
    pages = load(sig, kinds)
    export(pages, build)
    for s, ps in pages.items():
        print(f"{s}: {len(ps)} pages, {sum(p.points() for p in ps)} points")
__END_OF_MODEL_PY__
cat > "$SRC/util.py" <<'__END_OF_UTIL_PY__'
"""util.py: helpers shared by the Python producers.

- register(): records what a producer made (tool, route, suite, pages drawn and
  not drawn, how points are drawn) in BUILD/registry, for the meta pass.
- join_pdfs(): joins one-page PDFs into one file, deterministically.
- blank_page(): an empty page of a given size.

Command line (used by the driver for producers not written in Python):
  util.py register --out OUT --pdf PATH --tool T --variant V --route R --suite S
                   [--notdrawn FILE] [--drawing TEXT] [--note TEXT] [--pages-from-model]
  util.py join OUT.pdf IN1.pdf IN2.pdf ...
  util.py pages FILE.pdf
"""
import json
import os
import shutil
import subprocess
import sys


def out_root():
    return os.environ.get("TP_OUT", ".")


def registry_path(out, pdf_rel):
    return os.path.join(out, "_build", "registry", pdf_rel.replace(os.sep, "__") + ".json")


def register(pdf, tool, variant, route, suite, drawn=None, not_drawn=None, drawing="",
             notes=None, extra=None, out=None):
    """drawn: list of (page id, title, note) in page order.  When None, every page
    of the suite's model, minus not_drawn, is assumed drawn in model order."""
    out = out or out_root()
    rel = os.path.relpath(os.path.abspath(pdf), os.path.abspath(out))
    rec = {"pdf": rel, "tool": tool, "variant": variant, "route": route, "suite": suite,
           "drawing": drawing, "notes": notes or [], "not_drawn": not_drawn or [],
           "drawn": drawn}
    if extra:
        rec.update(extra)
    path = registry_path(out, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(rec, f, indent=1, sort_keys=True)
    return rec


def load_registry(out):
    d = os.path.join(out, "_build", "registry")
    recs = {}
    if os.path.isdir(d):
        for name in sorted(os.listdir(d)):
            if name.endswith(".json"):
                with open(os.path.join(d, name), encoding="utf-8") as f:
                    r = json.load(f)
                recs[r["pdf"]] = r
    return recs


def pdf_pages(path):
    try:
        import pikepdf
        with pikepdf.open(path) as p:
            return len(p.pages)
    except ImportError:
        pass
    try:
        import pypdf
        return len(pypdf.PdfReader(path).pages)
    except ImportError:
        pass
    r = subprocess.run(["pdfinfo", path], capture_output=True, text=True)
    for line in r.stdout.splitlines():
        if line.startswith("Pages:"):
            return int(line.split()[1])
    return 0


def save_deterministic(pdf, path):
    """pdf: an open pikepdf.Pdf."""
    pdf.save(path, deterministic_id=True, compress_streams=True)


def join_pdfs(inputs, output):
    """Join PDFs page after page.  pikepdf, then pypdf, then qpdf, then pdfunite."""
    inputs = list(inputs)
    if not inputs:
        raise ValueError("nothing to join")
    if len(inputs) == 1:
        shutil.copyfile(inputs[0], output)
        return
    try:
        import pikepdf
        out = pikepdf.new()
        srcs = [pikepdf.open(p) for p in inputs]
        for s in srcs:
            out.pages.extend(s.pages)
        if "/Info" in out.trailer:
            del out.trailer["/Info"]
        # (the program that wrote the pages, as its own file named it: the
        # first page's /Producer and /Creator; no dates)
        try:
            first = srcs[0].docinfo
            for k in ("/Producer", "/Creator"):
                if k in first:
                    out.docinfo[k] = pikepdf.String(str(first[k]))
        except Exception:
            pass
        save_deterministic(out, output)
        for s in srcs:
            s.close()
        return
    except ImportError:
        pass
    try:
        import pypdf
        w = pypdf.PdfWriter()
        for p in inputs:
            for pg in pypdf.PdfReader(p).pages:
                w.add_page(pg)
        with open(output, "wb") as f:
            w.write(f)
        return
    except ImportError:
        pass
    if shutil.which("qpdf"):
        subprocess.run(["qpdf", "--deterministic-id", "--empty", "--pages"] + inputs +
                       ["--", output], check=True)
        return
    subprocess.run(["pdfunite"] + inputs + [output], check=True)


def blank_page(path, width_pt, height_pt):
    """A one-page PDF with nothing drawn, written by hand."""
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            ("<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %s %s] /Contents 4 0 R "
             "/Resources << >> >>" % (fmt(width_pt), fmt(height_pt))).encode(),
            b"<< /Length 0 >>\nstream\n\nendstream"]
    out = bytearray(b"%PDF-1.4\n")
    offs = []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    x = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    for o in offs:
        out += b"%010d 00000 n \n" % o
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, x)
    with open(path, "wb") as f:
        f.write(out)


def fmt(v):
    s = ("%.4f" % v).rstrip("0").rstrip(".")
    return s if s not in ("", "-0") else "0"


def page_titles_drawn(model_pages, not_drawn_ids):
    return [(p.id, p.title, "") for p in model_pages if p.id not in not_drawn_ids]


def main(argv):
    import argparse
    if argv and argv[0] == "join":
        join_pdfs(argv[2:], argv[1])
        return
    if argv and argv[0] == "pages":
        print(pdf_pages(argv[1]))
        return
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd")
    ap.add_argument("--out", required=True)
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--tool", required=True)
    ap.add_argument("--variant", default="")
    ap.add_argument("--route", default="")
    ap.add_argument("--suite", required=True)
    ap.add_argument("--notdrawn", default="")
    ap.add_argument("--drawing", default="")
    ap.add_argument("--note", action="append", default=[])
    a = ap.parse_args(argv)
    nd = []
    if a.notdrawn and os.path.exists(a.notdrawn):
        with open(a.notdrawn, encoding="utf-8") as f:
            for line in f:
                line = line.rstrip("\n")
                if line:
                    pid, _, reason = line.partition("\t")
                    nd.append({"id": pid, "reason": reason})
    register(a.pdf, a.tool, a.variant, a.route, a.suite, not_drawn=nd, drawing=a.drawing,
             notes=a.note, out=a.out)


if __name__ == "__main__":
    main(sys.argv[1:])
__END_OF_UTIL_PY__
cat > "$SRC/mpl.py" <<'__END_OF_MPL_PY__'
"""mpl.py: matplotlib (and seaborn) pages for every suite.

usage: mpl.py --out OUT --build BUILD --csv SIG --kinds KINDS
              --suite SUITE --route ROUTE [--sizes k=v,...] [--target PDF]
              [--pages ID,...] [--decimals N]

routes:
  pdf          pdf backend, points drawn with plot() markers
  pdfscatter   pdf backend, points drawn with scatter()
  pgf-pdflatex, pgf-xelatex, pgf-lualatex   pgf backend, one LaTeX run per page
  cairo        cairo backend (pycairo)
  eps          PostScript backend, the EPS turned into PDF later by Ghostscript
  svg          svg with text as paths;  svgtext: svg with text as <text>
  seaborn      seaborn on the pdf backend (sigdigits, scatter)

--sizes holds the scales factors (figure, plot, font, marker, line, tick).  With
them the plot area is fixed in inches and the page is fitted to the drawing, so
large text and markers are never cut off.
"""
import argparse
import math
import os
import statistics
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import model  # noqa: E402
import util   # noqa: E402

MPL_MARKER = {"circle": "o", "square": "s", "triangle-up": "^", "triangle-down": "v",
              "diamond": "D", "plus": "+", "cross": "x", "star": "*", "asterisk": (6, 2, 0),
              "pentagon": "p", "hexagon": "h", "none": None}
MPL_LINE = {"solid": "-", "dashed": "--", "dotted": ":", "dash-dot": "-.", "none": "none"}
TEX_CAP = 3000           # points per page for pdfLaTeX and XeLaTeX (TeX memory)


class Sizes:
    """Size factors of the scales suite.  All 1 for the ordinary suites."""
    KEYS = ("figure", "plot", "font", "marker", "line", "tick")

    def __init__(self, **f):
        for k in self.KEYS:
            setattr(self, k, float(f.get(k, 1.0)))
        self.scaled = any(getattr(self, k) != 1.0 for k in self.KEYS) or f.get("fit", False)

    @classmethod
    def parse(cls, text):
        d = {}
        for part in (text or "").split(","):
            if "=" in part:
                k, v = part.split("=")
                d[k.strip()] = float(v)
        if text:
            d["fit"] = True
        return cls(**d)

    def FS(self, v): return v * self.font * self.figure
    def MS(self, v): return v * self.marker * self.figure
    def LW(self, v): return v * self.line * self.figure
    def TK(self, v): return v * self.tick * self.figure
    def PL(self, v): return v * self.plot * self.figure
    def PAD(self, v): return v * self.figure

    def nominal(self):
        """Baseline sizes in points as set here, times the factors."""
        return {"font_pt": self.FS(10.0), "marker_pt": self.MS(6.0), "line_pt": self.LW(1.5),
                "axis_line_pt": self.LW(0.8), "tick_pt": self.TK(3.5),
                "plot_width_pt": self.PL(PW_IN) * 72, "plot_height_pt": self.PL(PH_IN) * 72}


PW_IN, PH_IN = 5.0, 3.6              # plot area of a page, inches
LEFT_IN, BOTTOM_IN = 0.9, 0.7


def setup(plt, sz, route):
    import matplotlib as mpl
    rc = mpl.rcParams
    rc.update({
        "font.size": sz.FS(10), "axes.titlesize": sz.FS(10), "axes.labelsize": sz.FS(10),
        "xtick.labelsize": sz.FS(10), "ytick.labelsize": sz.FS(10),
        "legend.fontsize": sz.FS(9), "figure.titlesize": sz.FS(10),
        "lines.linewidth": sz.LW(1.5), "lines.markersize": sz.MS(6),
        "lines.markeredgewidth": sz.LW(1.0), "axes.linewidth": sz.LW(0.8),
        "xtick.major.width": sz.LW(0.8), "ytick.major.width": sz.LW(0.8),
        "xtick.minor.width": sz.LW(0.6), "ytick.minor.width": sz.LW(0.6),
        "xtick.major.size": sz.TK(3.5), "ytick.major.size": sz.TK(3.5),
        "xtick.minor.size": sz.TK(2.0), "ytick.minor.size": sz.TK(2.0),
        "xtick.major.pad": sz.PAD(3.5), "ytick.major.pad": sz.PAD(3.5),
        "grid.linewidth": sz.LW(0.8), "patch.linewidth": sz.LW(1.0),
        "hatch.linewidth": sz.LW(1.0), "boxplot.whiskerprops.linewidth": sz.LW(1.0),
        "axes.labelpad": sz.PAD(4.0), "axes.titlepad": sz.PAD(6.0),
        "legend.borderpad": 0.4,
        "svg.hashsalt": "make-test-pdfs", "pdf.compression": 6,
        "path.simplify": False,                    # every data point is drawn
        "agg.path.chunksize": 0,
    })
    # (tab10, matplotlib's own default, set anyway; with TP_PALETTE=default
    # the series give no colour and the cycle, matplotlib's default, picks)
    rc["axes.prop_cycle"] = mpl.cycler(color=model.PALETTE)
    if route == "svgtext":
        rc["svg.fonttype"] = "none"
    elif route == "svg":
        rc["svg.fonttype"] = "path"
    if route.startswith("pgf-"):
        engine = route.split("-", 1)[1]
        rc["pgf.texsystem"] = engine
        rc["pgf.rcfonts"] = False
        rc["font.family"] = "serif"
        if engine == "pdflatex":
            rc["pgf.preamble"] = "\\usepackage[T1]{fontenc}\\usepackage{lmodern}"
        else:
            rc["pgf.preamble"] = "\\usepackage{fontspec}"


def new_fig(plt, sz, page_w=model.W_IN, page_h=model.H_IN, legend_out=False, polar=False,
            plot_w=PW_IN, plot_h=PH_IN):
    """A page with its plot area at a fixed size in inches."""
    pw = sz.PL(plot_w - (0.8 if legend_out else 0.0))
    ph = sz.PL(plot_h)
    if sz.scaled:
        W = sz.PAD(LEFT_IN) + pw + sz.PAD(0.4) + (sz.PL(1.6) if legend_out else 0)
        H = sz.PAD(BOTTOM_IN) + ph + sz.PAD(0.6)
        left, bottom = sz.PAD(LEFT_IN), sz.PAD(BOTTOM_IN)
    else:
        W, H = page_w, page_h
        left, bottom = LEFT_IN, BOTTOM_IN
    fig = plt.figure(figsize=(W, H))
    ax = fig.add_axes([left / W, bottom / H, pw / W, ph / H],
                      projection="polar" if polar else None)
    return fig, ax


def mk(s):
    return MPL_MARKER.get(s["marker"])


def colour_of(s):
    """The series' colour; None for the default palette (matplotlib's own
    colour cycle then picks it)."""
    return None if model.default_palette(s) else s["color"]


def marker_kw(s, sz, size=None):
    m = s["marker"]
    size = s["size"] if size is None else size
    kw = dict(marker=mk(s), markersize=sz.MS(size), linestyle="none")
    c = colour_of(s)
    if m in model.STROKE_ONLY:
        kw.update(color=c, markeredgewidth=sz.LW(s.get("width", 1.0)))
    elif s["fill"] == "open":
        kw.update(markerfacecolor="none", markeredgewidth=sz.LW(1.0))
        if c is not None:
            kw["markeredgecolor"] = c
    elif s["fill"] == "filled-with-edge":
        kw.update(markerfacecolor=c, markeredgecolor="black",
                  markeredgewidth=sz.LW(s.get("width", 0.8)))
    else:
        kw.update(markerfacecolor=c, markeredgecolor="none", color=c)
    return {k: v for k, v in kw.items() if v is not None or k == "marker"}


def line_or_bars(ax, s, sz, label=None):
    """A line series (pdf-habits.sh's line probe) or a bar series."""
    xs, ys = [r["x"] for r in s["rows"]], [r["y"] for r in s["rows"]]
    label = s["name"] if label is None else label
    kw = {} if colour_of(s) is None else {"color": colour_of(s)}
    if model.bar_series(s):
        return ax.bar(xs, ys, s["size"], label=label, linewidth=0, **kw)
    return ax.plot(xs, ys, linestyle=MPL_LINE.get(s["line"], "-"), linewidth=sz.LW(s["width"]),
                   marker="none", label=label, clip_on=False, **kw)


def points(ax, s, sz, use_scatter, label=None, size=None, clip=True, alpha=None):
    """Every point of the series as a marker."""
    xs = [r["x"] for r in s["rows"]]
    ys = [r["y"] for r in s["rows"]]
    alpha = s["alpha"] if alpha is None else alpha
    label = s["name"] if label is None else label
    kw = marker_kw(s, sz, size)
    if use_scatter:
        sk = dict(marker=kw["marker"], s=kw["markersize"] ** 2, label=label, alpha=alpha,
                  clip_on=clip)
        c = colour_of(s)
        if c is None:      # (the default palette: the axes' colour cycle)
            c = ax._get_lines.get_next_color()
        if s["marker"] in model.STROKE_ONLY:
            sk.update(c=c, linewidths=kw["markeredgewidth"])
        elif s["fill"] == "open":
            sk.update(facecolors="none", edgecolors=c, linewidths=kw["markeredgewidth"])
        elif s["fill"] == "filled-with-edge":
            sk.update(c=c, edgecolors="black", linewidths=kw["markeredgewidth"])
        else:
            sk.update(c=c, edgecolors="none")
        return ax.scatter(xs, ys, **sk)
    return ax.plot(xs, ys, label=label, alpha=alpha, clip_on=clip, **kw)


def legend(ax, sz, **kw):
    kw.setdefault("fontsize", sz.FS(9))
    return ax.legend(**kw)


# ------------------------------------------------------------------ sigdigits

def set_ticks(ax, page, sz):
    """The axes of pdf-habits.sh's tick probes (model.Ticks), the x labels
    turned as tick_params(labelrotation) turns them."""
    t = model.ticks(page)
    if t is None:
        return
    ax.set_xticks([v for v, _ in t.x], [s for _, s in t.x])
    ax.set_yticks([v for v, _ in t.y], [s for _, s in t.y])
    ax.tick_params(axis="both", which="major", width=sz.LW(t.width), length=0 if t.bare else 3.5,
                   direction={"in": "in", "both": "inout"}.get(t.marks, "out"))
    if t.rotation:
        ax.tick_params(axis="x", labelrotation=t.rotation)
    if t.grid:
        ax.grid(True, linewidth=sz.LW(0.5), color="#b0b0b0")


def draw_sigdigits(plt, page, sz, use_scatter):
    fig, ax = new_fig(plt, sz, legend_out=True)
    for s in page.series:
        if model.line_series(s) or model.bar_series(s):
            line_or_bars(ax, s, sz)
        else:
            points(ax, s, sz, use_scatter, clip=False)
    ax.set_xscale(page.xscale)
    ax.set_yscale(page.yscale)
    ax.set_xlim(*page.xlim)
    ax.set_ylim(*page.ylim)
    ax.margins(0)
    set_ticks(ax, page, sz)
    ax.set_title(page.title)
    ax.set_xlabel("x")
    ax.set_ylabel("y")
    legend(ax, sz, loc="upper left", bbox_to_anchor=(1.02, 1.0), borderaxespad=0)
    return fig, "plot() markers" if not use_scatter else "scatter()"


# --------------------------------------------------------------------- scatter

def draw_scatter(plt, page, sz, use_scatter):
    fig, ax = new_fig(plt, sz)
    s = page.series[0]
    points(ax, s, sz, use_scatter)
    ax.set_xlim(*page.xlim)
    ax.set_ylim(*page.ylim)
    ax.set_title(page.title)
    legend(ax, sz, loc="upper left")
    return fig, ""


# ---------------------------------------------------------------------- styles

def draw_styles(plt, page, sz, use_scatter):
    import matplotlib.ticker as mt
    k, v, o = page.kind, page.variant, page.opts
    legend_out = (k == "legend" and v == "outside")
    fig, ax = new_fig(plt, sz, legend_out=legend_out) if k not in ("subplots",) else (None, None)
    if fig is not None:
        ax.set_title(page.title)
    note = ""
    if k == "markers":
        for s in page.series:
            points(ax, s, sz, use_scatter)
        ax.set_yticks(range(len(model.MARKERS), 0, -1), model.MARKERS)
    elif k == "lines":
        for s in page.series:
            xs, ys = page.xy(s)
            ax.plot(xs, ys, linestyle=MPL_LINE[s["line"]], linewidth=sz.LW(s["width"]),
                    marker=mk(s), markersize=sz.MS(s["size"]), color=s["color"], label=s["name"])
        legend(ax, sz, loc="upper right")
    elif k == "step":
        for s in page.series:
            xs, ys = page.xy(s)
            ax.step(xs, ys, where=s["where"], linewidth=sz.LW(s["width"]), color=s["color"],
                    label=s["name"])
        legend(ax, sz, loc="upper left")
    elif k == "bars":
        draw_bars(ax, page, sz)
    elif k == "axis":
        note = draw_axis(fig, ax, page, sz, use_scatter, mt)
    elif k == "legend":
        draw_legend_page(fig, ax, page, sz)
    elif k == "special":
        draw_special(fig, ax, page, sz)
    elif k == "subplots":
        fig = draw_subplots(plt, page, sz)
    if ax is not None and not (k == "special" and v == "pie") and not (k == "axis" and v == "date"):
        if page.xlim:
            ax.set_xlim(*page.xlim)
        if page.ylim:
            ax.set_ylim(*page.ylim)
    return fig, note


def draw_bars(ax, page, sz):
    v, o = page.variant, page.opts
    cats = o.get("cats", model.CATS)
    pos = list(range(len(cats)))
    s0 = page.series[0]
    if v == "vertical":
        ax.bar(pos, [r["y"] for r in s0["rows"]], 0.8, color=s0["color"], label=s0["name"])
    elif v == "horizontal":
        ax.barh(pos, [r["y"] for r in s0["rows"]], 0.8, color=s0["color"], label=s0["name"])
        ax.set_yticks(pos, cats)
        return
    elif v == "grouped":
        for s in page.series:
            ax.bar([r["x"] for r in s["rows"]], [r["y"] for r in s["rows"]], 0.4,
                   color=s["color"], label=s["name"])
        legend(ax, sz)
    elif v == "stacked":
        for s in page.series:
            ax.bar(pos, [r["y"] - r["low"] for r in s["rows"]], 0.8,
                   bottom=[r["low"] for r in s["rows"]], color=s["color"], label=s["name"])
        legend(ax, sz)
    elif v == "diverging":
        for s in page.series:
            ax.barh(pos, [r["y"] for r in s["rows"]], 0.8, color=s["color"], label=s["name"])
        ax.axvline(0, color="black", linewidth=sz.LW(0.8))
        ax.set_yticks(pos, cats)
        legend(ax, sz)
        return
    elif v == "floating":
        ax.bar(pos, [r["y"] - r["low"] for r in s0["rows"]], 0.8,
               bottom=[r["low"] for r in s0["rows"]], color=s0["color"], label=s0["name"])
    elif v == "rounded":
        from matplotlib.patches import FancyBboxPatch
        for i, r in enumerate(s0["rows"]):
            ax.add_patch(FancyBboxPatch((i - 0.35, 0), 0.7, r["y"],
                                        boxstyle="round,pad=0,rounding_size=0.15",
                                        mutation_aspect=4, facecolor=s0["color"],
                                        edgecolor="none"))
        ax.set_xlim(-0.6, len(cats) - 0.4)
    elif v in ("errcaps", "errnocaps"):
        ax.bar(pos, [r["y"] for r in s0["rows"]], 0.8, color=s0["color"], label=s0["name"],
               yerr=[r["err"] for r in s0["rows"]], capsize=sz.PAD(5) if o.get("caps") else 0,
               error_kw=dict(elinewidth=sz.LW(1.0), capthick=sz.LW(1.0)))
    elif v == "patterns":
        for i, s in enumerate(page.series):
            ax.bar([i], [s["rows"][0]["y"]], 0.8, hatch=s["hatch"], facecolor="white",
                   edgecolor=model.PALETTE[0], label=s["name"])
        legend(ax, sz)
    ax.set_xticks(pos, cats)
    if v in ("vertical", "floating", "rounded", "errcaps", "errnocaps", "patterns",
             "grouped", "stacked"):
        ax.set_xlim(-0.6, len(cats) - 0.4)


def draw_axis(fig, ax, page, sz, use_scatter, mt):
    v, o = page.variant, page.opts
    s0 = page.series[0]
    note = ""
    if v == "date":
        import datetime as dt
        import matplotlib.dates as md
        t0 = dt.datetime(2026, 1, 1)
        xs = [t0 + dt.timedelta(hours=r["x"]) for r in s0["rows"]]
        ax.plot(xs, [r["y"] for r in s0["rows"]], **marker_kw(s0, sz))
        ax.xaxis.set_major_formatter(md.DateFormatter("%Y-%m-%d\n%H:%M"))
        page_xlim = (t0 + dt.timedelta(hours=page.xlim[0]), t0 + dt.timedelta(hours=page.xlim[1]))
        ax.set_xlim(*page_xlim)
        page.xlim_set = True
        return "x axis of dates (matplotlib date units)"
    if v == "category":
        cats = o["cats"]
        ax.plot(cats, [r["y"] for r in s0["rows"]], **marker_kw(s0, sz))
        return ""
    for s in page.series:
        if s.get("axis2"):
            continue
        points(ax, s, sz, use_scatter)
    ax.set_xscale(page.xscale)
    ax.set_yscale(page.yscale)
    if v.startswith("ticks-") and v not in ("ticks-none",):
        ax.tick_params(direction=o["ticks"], which="both", top=True, right=True)
        ax.minorticks_on()
    elif v == "ticks-none":
        ax.tick_params(which="both", length=0)
        note = "tick length 0: the labels stand for the ticks"
    elif v == "grid-ticks":
        ax.tick_params(which="both", length=0)
        ax.grid(True, which="major", color="0.6", linewidth=sz.LW(0.8))
        ax.set_axisbelow(True)
        note = "tick length 0, major grid lines through the plot"
    elif v == "twin":
        ax2 = ax.twinx()
        s = page.series[1]
        ax2.plot([r["x"] for r in s["rows"]], [r["y"] for r in s["rows"]], **marker_kw(s, sz))
        ax2.set_ylim(*o["y2lim"])
        ax.set_ylabel("left scale")
        ax2.set_ylabel("right scale")
    elif v == "top":
        f = o["top_factor"]
        sec = ax.secondary_xaxis("top", functions=(lambda x: x * f, lambda x: x / f))
        sec.set_xlabel(o["top"])
        ax.set_xlabel(page.xlabel)
    elif v.startswith("labels-"):
        lab = o.get("labels", v[7:])
        fm = {"units": mt.FuncFormatter(lambda x, p: f"{x:g} ms"),
              "si": mt.EngFormatter(unit="Hz"),
              "percent": mt.PercentFormatter(xmax=1.0),
              "thousands": mt.StrMethodFormatter("{x:,.0f}")}.get(lab)
        if lab == "pow10":
            ax.ticklabel_format(style="sci", scilimits=(0, 0), useMathText=True)
        elif lab == "rotated":
            ax.tick_params(axis="x", labelrotation=45)
            ax.tick_params(axis="y", labelrotation=90)
        elif fm is not None:
            ax.xaxis.set_major_formatter(fm)
            ax.yaxis.set_major_formatter(fm)
    return note


def draw_legend_page(fig, ax, page, sz):
    v, o = page.variant, page.opts
    for s in page.series:
        xs, ys = page.xy(s)
        if s.get("kindof") == "bar":
            ax.bar(xs, [r["y"] - r["low"] for r in s["rows"]], 0.5,
                   bottom=[r["low"] for r in s["rows"]], color=s["color"], label=s["name"])
        elif s.get("kindof") == "area":
            ax.fill_between(xs, [r["low"] for r in s["rows"]], ys, alpha=s["alpha"],
                            color=s["color"], label=s["name"], linewidth=0)
        else:
            ax.plot(xs, ys, linestyle=MPL_LINE[s["line"]], linewidth=sz.LW(s["width"]),
                    marker=mk(s), markersize=sz.MS(s["size"]), color=s["color"], label=s["name"])
    kw = {"inside": dict(loc="upper left"),
          "outside": dict(loc="upper left", bbox_to_anchor=(1.02, 1.0), borderaxespad=0),
          "below": dict(loc="upper center", bbox_to_anchor=(0.5, -0.1)),
          "topright": dict(loc="upper right"), "frameless": dict(loc="upper left"),
          "columns": dict(loc="upper center")}[v]
    legend(ax, sz, frameon=o["frame"], ncol=o["ncol"], **kw)


def draw_special(fig, ax, page, sz):
    v, o = page.variant, page.opts
    if v in ("heat-vector", "heat-image", "contour"):
        nx, ny = o["nx"], o["ny"]
        rows = page.series[0]["rows"]
        xs = [rows[i]["x"] for i in range(nx)]
        ys = [rows[j * nx]["y"] for j in range(ny)]
        z = [[rows[j * nx + i]["z"] for i in range(nx)] for j in range(ny)]
        if v == "heat-vector":
            m = ax.pcolormesh(xs, ys, z, shading="nearest", cmap="viridis")
        elif v == "heat-image":
            m = ax.imshow(z, extent=(-3, 3, -2, 2), origin="lower", aspect="auto",
                          cmap="magma", interpolation="nearest")
        else:
            m = ax.contourf(xs, ys, z, levels=8, cmap="viridis")
        cb = fig.colorbar(m, ax=ax, label="value")
        cb.ax.tick_params(labelsize=sz.FS(10))
    elif v == "area":
        for s in page.series:
            xs, ys = page.xy(s)
            ax.fill_between(xs, [r["low"] for r in s["rows"]], ys, color=s["color"],
                            label=s["name"], linewidth=0)
        legend(ax, sz, loc="upper left")
    elif v in ("box", "violin"):
        data = [[r["y"] for r in s["rows"]] for s in page.series]
        if v == "box":
            ax.boxplot(data, tick_labels=o["cats"])
        else:
            ax.violinplot(data, showmedians=True)
            ax.set_xticks([1, 2, 3, 4], o["cats"])
    elif v == "pie":
        rows = page.series[0]["rows"]
        ax.pie([r["y"] for r in rows], labels=[r["label"] for r in rows], autopct="%1.0f%%",
               startangle=90, colors=model.PALETTE[:len(rows)],
               textprops=dict(fontsize=sz.FS(10)))
        ax.set_aspect("equal")


def draw_subplots(plt, page, sz):
    W, H = (model.W_IN, model.H_IN)
    if sz.scaled:
        W = sz.PAD(LEFT_IN) + sz.PL(PW_IN) + sz.PAD(0.5)
        H = sz.PAD(BOTTOM_IN) + sz.PL(PH_IN) + sz.PAD(0.8)
    fig = plt.figure(figsize=(W, H))
    left, bottom = sz.PAD(LEFT_IN) / W, sz.PAD(BOTTOM_IN) / H
    pw, ph = sz.PL(PW_IN) / W, sz.PL(PH_IN) / H
    gap = 0.04
    axs = []
    for k in range(4):
        r, c = divmod(k, 2)
        rect = [left + c * (pw / 2 + gap / 2), bottom + (1 - r) * (ph / 2 + gap / 2),
                pw / 2 - gap / 2, ph / 2 - gap / 2]
        share = axs[0] if axs else None
        ax = fig.add_axes(rect, sharex=share, sharey=share)
        axs.append(ax)
    for k, s in enumerate(page.series):
        ax = axs[s["panel"]]
        xs, ys = page.xy(s)
        ax.plot(xs, ys, linestyle="-", linewidth=sz.LW(1.0), marker=mk(s),
                markersize=sz.MS(s["size"]), color=s["color"])
        ax.text(0.03, 0.92, s["name"], transform=ax.transAxes, fontsize=sz.FS(10),
                va="top", fontweight="bold")
    axs[0].set_xlim(*page.xlim)
    axs[0].set_ylim(*page.ylim)
    for k, ax in enumerate(axs):
        if k < 2:
            ax.tick_params(labelbottom=False)
        if k % 2:
            ax.tick_params(labelleft=False)
    fig.suptitle(page.title, fontsize=sz.FS(10), y=1 - sz.PAD(0.3) / H)
    return fig


# ----------------------------------------------------------------------- kinds

def norm_ppf(p):
    return statistics.NormalDist().inv_cdf(min(max(p, 1e-12), 1 - 1e-12))


def norm_cdf(z):
    return statistics.NormalDist().cdf(z)


def vectorize(f):
    def g(a):
        try:
            import numpy as np
            return np.vectorize(f, otypes=[float])(a)
        except ImportError:
            return [f(x) for x in a]
    return g


def draw_kinds(plt, page, sz, use_scatter):
    kind = page.variant
    polar = kind in ("polar", "radar")
    fig, ax = new_fig(plt, sz, polar=polar, legend_out=kind in ("bubble", "slope"))
    ax.set_title(page.title, pad=sz.PAD(14) if polar else None)
    S = page.series
    note = ""
    simple = kind in ("symlog", "logit", "probit", "sqrt", "reciprocal")
    if simple:
        for s in S:
            points(ax, s, sz, use_scatter, clip=False)
        if kind == "symlog":
            ax.set_yscale("symlog", linthresh=1.0)
        elif kind == "logit":
            ax.set_yscale("logit")
        elif kind == "probit":
            ax.set_yscale("function", functions=(vectorize(norm_ppf), vectorize(norm_cdf)))
            ax.set_yticks([0.001, 0.01, 0.1, 0.5, 0.9, 0.99, 0.999])
            note = "probit axis as a function scale (inverse normal CDF)"
        elif kind == "sqrt":
            ax.set_yscale("function", functions=(vectorize(lambda v: math.sqrt(max(v, 0))),
                                                 vectorize(lambda v: v * v)))
            note = "square-root axis as a function scale"
        elif kind == "reciprocal":
            rec = vectorize(lambda v: -1000.0 / v if v else -1e300)
            ax.set_xscale("function", functions=(rec, rec))
            ax.set_yscale("log")
            ax.set_xticks([250, 300, 400, 500, 700, 1000])
            inv = vectorize(lambda v: 1000.0 / v if v else 1e300)
            sec = ax.secondary_xaxis("top", functions=(inv, inv))
            sec.set_xlabel("1000 / T")
            ax.set_xlabel("T (K)")
            note = "x axis linear in -1/T, labelled in K; 1000/T on the top axis"
        ax.set_xlim(*page.xlim)
        ax.set_ylim(*page.ylim)
        legend(ax, sz, loc="best")
    elif kind == "polar":
        for s in S:
            th = [math.radians(r["x"]) for r in s["rows"]]
            rr = [r["y"] for r in s["rows"]]
            if s["name"] == "rose":
                ax.plot(th + th[:1], rr + rr[:1], "-", color=s["color"], linewidth=sz.LW(1.5),
                        label=s["name"])
                ax.plot(th, rr, linestyle="none", **{k: v for k, v in marker_kw(s, sz).items()
                                                     if k != "linestyle"})
            else:
                points(ax, s, sz, use_scatter, clip=False)
        ax.set_ylim(0, 10)
        legend(ax, sz, loc="upper left", bbox_to_anchor=(1.05, 1.0))
    elif kind == "radar":
        labels = [r["label"] for r in S[0]["rows"]]
        n = len(labels)
        th = [2 * math.pi * i / n for i in range(n)]
        ax.set_theta_offset(math.pi / 2)
        ax.set_theta_direction(-1)
        for s in S:
            rr = [r["y"] for r in s["rows"]]
            ax.plot(th + th[:1], rr + rr[:1], "-", color=s["color"], linewidth=sz.LW(1.5),
                    marker=mk(s), markersize=sz.MS(5), label=s["name"])
            ax.fill(th + th[:1], rr + rr[:1], color=s["color"], alpha=0.15)
        ax.set_xticks(th, labels)
        ax.set_ylim(0, 100)
        legend(ax, sz, loc="upper left", bbox_to_anchor=(1.08, 1.0))
    elif kind == "ridgeline":
        step = 1.0
        peak = max(r["y"] for s in S for r in s["rows"])
        for i, s in enumerate(S):
            xs = [r["x"] for r in s["rows"]]
            ys = [i * step + r["y"] / peak * 1.6 * step for r in s["rows"]]
            ax.fill_between(xs, [i * step] * len(xs), ys, color=s["color"], alpha=0.6,
                            linewidth=0)
            ax.plot(xs, ys, color="black", linewidth=sz.LW(1.0))
        ax.set_yticks([i * step for i in range(len(S))], [s["name"] for s in S])
        ax.set_xlim(0, 10)
        note = f"ridge height = density / {peak:.6g} x 1.6 baselines"
    elif kind == "marimekko":
        cols = []
        for r in S[0]["rows"]:
            cols.append((r["label"], r["size"]))
        x0 = 0.0
        for ci, (lab, w) in enumerate(cols):
            bottom = 0.0
            for s in S:
                h = s["rows"][ci]["y"]
                ax.bar(x0, h, w, bottom=bottom, align="edge", color=s["color"],
                       edgecolor="white", linewidth=sz.LW(1.0),
                       label=s["name"] if ci == 0 else None)
                bottom += h
            ax.text(x0 + w / 2, -0.04, lab, ha="center", va="top", fontsize=sz.FS(9),
                    transform=ax.get_xaxis_transform())
            x0 += w
        ax.set_xlim(0, x0)
        ax.set_ylim(0, 1)
        ax.set_xticks([])
        legend(ax, sz, loc="upper right", fontsize=sz.FS(8))
    elif kind == "variable-width":
        x0 = 0.0
        for r in S[0]["rows"]:
            ax.bar(x0, r["y"], r["size"], align="edge", color=S[0]["color"], edgecolor="white",
                   linewidth=sz.LW(1.0))
            ax.text(x0 + r["size"] / 2, -0.03, r["label"], ha="center", va="top",
                    transform=ax.get_xaxis_transform(), fontsize=sz.FS(9))
            x0 += r["size"]
        ax.set_xlim(0, x0)
        ax.set_xticks([])
    elif kind == "bubble":
        k = 1500.0 / 12500.0 * sz.marker ** 2 * sz.figure ** 2
        for s in S:
            ax.scatter([r["x"] for r in s["rows"]], [r["y"] for r in s["rows"]],
                       s=[r["size"] * k for r in s["rows"]], color=s["color"], alpha=0.6,
                       edgecolors="black", linewidths=sz.LW(0.5), label=s["name"], clip_on=False)
        for v in (10, 100, 1000, 10000):
            ax.scatter([], [], s=v * k, color="0.7", edgecolors="black",
                       linewidths=sz.LW(0.5), label=f"size {v}")
        ax.set_xlim(0, 100)
        ax.set_ylim(0, 100)
        legend(ax, sz, loc="upper left", bbox_to_anchor=(1.02, 1.0), labelspacing=1.6,
               borderaxespad=0)
        note = "marker area in pt^2 = size x 0.12 (baseline)"
    elif kind in ("candlestick", "ohlc"):
        rows = S[0]["rows"]
        for r in rows:
            up = r["close"] >= r["open"]
            col = "#2ca02c" if up else "#d62728"
            if kind == "candlestick":
                ax.vlines(r["x"], r["low"], r["high"], color="black", linewidth=sz.LW(1.0))
                lo, hi = sorted((r["open"], r["close"]))
                if hi - lo == 0:
                    ax.hlines(lo, r["x"] - 0.3, r["x"] + 0.3, color="black", linewidth=sz.LW(1.5))
                else:
                    ax.bar(r["x"], hi - lo, 0.6, bottom=lo, color=col, edgecolor="black",
                           linewidth=sz.LW(0.8))
            else:
                ax.vlines(r["x"], r["low"], r["high"], color=col, linewidth=sz.LW(1.2))
                ax.hlines(r["open"], r["x"] - 0.3, r["x"], color=col, linewidth=sz.LW(1.2))
                ax.hlines(r["close"], r["x"], r["x"] + 0.3, color=col, linewidth=sz.LW(1.2))
        ax.set_xticks([r["x"] for r in rows][::4], [r["label"] for r in rows][::4])
        ax.set_xlim(0, len(rows) + 1)
    elif kind == "waterfall":
        run = 0.0
        labels = []
        for i, s_row in enumerate(waterfall_rows(S)):
            name, kindw, y = s_row
            labels.append(name)
            if kindw == "total":
                ax.bar(i, y, 0.7, color="#7f7f7f", edgecolor="black", linewidth=sz.LW(0.6))
                run = y
            else:
                ax.bar(i, y, 0.7, bottom=run, color="#2ca02c" if y >= 0 else "#d62728",
                       edgecolor="black", linewidth=sz.LW(0.6))
                run += y
        ax.set_xticks(range(len(labels)), labels)
    elif kind == "parallel":
        axes_names = [r["label"] for r in S[0]["rows"]]
        n = len(axes_names)
        lo = [min(s["rows"][i]["y"] for s in S) for i in range(n)]
        hi = [max(s["rows"][i]["y"] for s in S) for i in range(n)]
        for s in S:
            ys = [(s["rows"][i]["y"] - lo[i]) / ((hi[i] - lo[i]) or 1) for i in range(n)]
            ax.plot(range(n), ys, "-", color=s["color"], linewidth=sz.LW(1.2), label=s["name"],
                    marker="o", markersize=sz.MS(3))
        for i in range(n):
            ax.axvline(i, color="black", linewidth=sz.LW(0.8))
            ax.text(i, -0.05, f"{lo[i]:g}", ha="center", va="top", fontsize=sz.FS(8))
            ax.text(i, 1.05, f"{hi[i]:g}", ha="center", va="bottom", fontsize=sz.FS(8))
        ax.set_xticks(range(n), axes_names)
        ax.tick_params(axis="x", pad=sz.PAD(14))
        ax.set_yticks([])
        ax.set_ylim(-0.1, 1.1)
        note = "each axis scaled to its own min..max"
    elif kind == "slope":
        for s in S:
            xs, ys = page.xy(s)
            ax.plot(xs, ys, "-o", color=s["color"], linewidth=sz.LW(1.5), markersize=sz.MS(5),
                    label=s["name"])
        ax.set_xticks([0, 1], [S[0]["rows"][0]["label"], S[0]["rows"][1]["label"]])
        ax.set_xlim(-0.2, 1.2)
        legend(ax, sz, loc="upper left", bbox_to_anchor=(1.02, 1.0), borderaxespad=0)
    elif kind == "dumbbell":
        for s in S:
            xs, ys = page.xy(s)
            ax.plot(xs, ys, "-", color="0.6", linewidth=sz.LW(2.0))
            ax.plot(xs[:1], ys[:1], "o", color=model.PALETTE[0], markersize=sz.MS(7))
            ax.plot(xs[1:], ys[1:], "o", color=model.PALETTE[3], markersize=sz.MS(7))
        ax.set_yticks([s["rows"][0]["y"] for s in S], [s["name"] for s in S])
        ax.invert_yaxis()
    elif kind == "hexbin":
        xs = [r["x"] for s in S if s["name"] != "anchor" for r in s["rows"]]
        ys = [r["y"] for s in S if s["name"] != "anchor" for r in s["rows"]]
        hb = ax.hexbin(xs, ys, gridsize=20, extent=(-4, 6, -4, 6), cmap="viridis", mincnt=1,
                       linewidths=sz.LW(0.2))
        fig.colorbar(hb, ax=ax, label="count")
        for s in S:
            if s["name"] == "anchor":
                points(ax, s, sz, False, clip=False)
        ax.set_xlim(-4, 6)
        ax.set_ylim(-4, 6)
    elif kind == "ternary":
        draw_ternary(ax, S, sz, use_scatter)
    return fig, note


def waterfall_rows(S):
    """Rows of the waterfall in file order: (label, 'total'|'relative', y)."""
    rows = sorted(((r["_order"], r["label"], s["name"], r["y"]) for s in S for r in s["rows"]))
    return [(lab, "total" if name == "total" else "relative", y) for _, lab, name, y in rows]


SQ3 = math.sqrt(3) / 2


def tern(a, b, c):
    return b + c / 2, c * SQ3


def draw_ternary(ax, S, sz, use_scatter):
    ax.plot([0, 1, 0.5, 0], [0, 0, SQ3, 0], "-", color="black", linewidth=sz.LW(1.0))
    for i in range(1, 5):
        t = i / 5
        for p, q in ((tern(1 - t, t, 0), tern(0, t, 1 - t)), (tern(1 - t, 0, t), tern(0, 1 - t, t)),
                     (tern(t, 1 - t, 0), tern(t, 0, 1 - t))):
            ax.plot([p[0], q[0]], [p[1], q[1]], "-", color="0.8", linewidth=sz.LW(0.5))
        bx, by = tern(1 - t, t, 0)
        ax.text(bx, by - 0.03, f"{t:g}", ha="center", va="top", fontsize=sz.FS(8))
        cx, cy = tern(0, 1 - t, t)
        ax.text(cx + 0.03, cy, f"{t:g}", ha="left", va="center", fontsize=sz.FS(8))
        ax_, ay_ = tern(t, 0, 1 - t)
        ax.text(ax_ - 0.03, ay_, f"{t:g}", ha="right", va="center", fontsize=sz.FS(8))
    ax.text(0.5, -0.1, "b", ha="center", va="top", fontsize=sz.FS(10))
    ax.text(0.8, SQ3 / 2 + 0.05, "c", ha="left", fontsize=sz.FS(10))
    ax.text(0.2, SQ3 / 2 + 0.05, "a", ha="right", fontsize=sz.FS(10))
    ax.text(-0.03, -0.03, "a", ha="right", va="top", fontsize=sz.FS(10), fontweight="bold")
    ax.text(1.03, -0.03, "b", ha="left", va="top", fontsize=sz.FS(10), fontweight="bold")
    ax.text(0.5, SQ3 + 0.03, "c", ha="center", va="bottom", fontsize=sz.FS(10),
            fontweight="bold")
    for s in S:
        pts = [tern(r["x"], r["y"], r["z"]) for r in s["rows"]]
        t = dict(s)
        t["rows"] = [{"x": p[0], "y": p[1]} for p in pts]
        points(ax, t, sz, use_scatter, clip=False)
    ax.set_xlim(-0.12, 1.12)
    ax.set_ylim(-0.15, SQ3 + 0.1)
    ax.set_aspect("equal")
    ax.axis("off")
    legend(ax, sz, loc="upper left")


# ------------------------------------------------------------------------ main

DRAW = {"sigdigits": draw_sigdigits, "scatter": draw_scatter, "styles": draw_styles,
        "kinds": draw_kinds}


def target_name(tool, route, suite):
    v = {"pdf": "pdf", "pdfscatter": "pdf-scatter", "pgf-pdflatex": "pgf-pdflatex",
         "pgf-xelatex": "pgf-xelatex", "pgf-lualatex": "pgf-lualatex", "cairo": "cairo",
         "eps": "eps", "svg": "svg", "svgtext": "svgtext", "seaborn": "pdf"}[route]
    return f"{tool}-{v}-{suite}"


ROUTE_TEXT = {"pdf": "matplotlib pdf backend", "pdfscatter": "matplotlib pdf backend",
              "pgf-pdflatex": "matplotlib pgf backend, pdfLaTeX",
              "pgf-xelatex": "matplotlib pgf backend, XeLaTeX",
              "pgf-lualatex": "matplotlib pgf backend, LuaLaTeX",
              "cairo": "matplotlib cairo backend", "eps": "matplotlib PostScript backend (EPS)",
              "svg": "matplotlib svg backend, text as paths",
              "svgtext": "matplotlib svg backend, text as text",
              "seaborn": "seaborn on the matplotlib pdf backend"}


def render(pages, route, out_path, sz, log=print, seaborn=False, workdir=None, decimals=None):
    """Draw pages; returns (drawn [(id, title, note)], not_drawn [{id, title, reason}]).
    For the pdf-type routes out_path is a PDF; for eps and svg routes out_path is a
    directory of pNN files."""
    import matplotlib
    matplotlib.use("pgf" if route.startswith("pgf-") else
                   ("cairo" if route == "cairo" else "pdf"))
    import matplotlib.pyplot as plt
    setup(plt, sz, route)
    if decimals is not None and route.startswith("pgf-"):
        prim = "\\pdfdecimaldigits" if route == "pgf-pdflatex" else "\\pdfvariable decimaldigits"
        matplotlib.rcParams["pgf.preamble"] += f"{prim}={decimals}"
    if seaborn:
        import seaborn as sns
        rc = dict(matplotlib.rcParams)
        if os.environ.get("TP_PALETTE") == "default":
            rc.pop("axes.prop_cycle", None)      # (seaborn's own palette)
        sns.set_theme(style="ticks", rc=rc)
    use_scatter = route == "pdfscatter"
    drawn, not_drawn = [], []
    work = workdir or tempfile.mkdtemp(prefix="mpl-")
    os.makedirs(work, exist_ok=True)
    pieces = []
    tex = route in ("pgf-pdflatex", "pgf-xelatex")
    bbox = dict(bbox_inches="tight", pad_inches=sz.PAD(0.1)) if sz.scaled else {}
    for p in pages:
        note = ""
        q = p
        if tex and p.suite == "scatter":
            q, note = model.cap_points(p, TEX_CAP)
        try:
            if seaborn:
                fig, n2 = draw_seaborn(plt, q, sz)
            else:
                fig, n2 = DRAW[p.suite](plt, q, sz, use_scatter)
            note = "; ".join(x for x in (note, n2) if x)
        except Exception as e:      # a page the route cannot draw is left out
            not_drawn.append({"id": p.id, "title": p.title, "reason": f"{type(e).__name__}: {e}"[:300]})
            log(f"page {p.n} ({p.title}) not drawn: {e}")
            plt.close("all")
            continue
        # (no date, for the same bytes every run; the Creator and Producer
        # matplotlib writes are kept: they identify the tool)
        md = {"CreationDate": None} if not route.startswith(("svg", "eps")) else None
        try:
            if route in ("svg", "svgtext", "eps"):
                ext = "svg" if route.startswith("svg") else "eps"
                f = os.path.join(out_path, f"p{p.n:02d}.{ext}")
                os.makedirs(out_path, exist_ok=True)
                fig.savefig(f, metadata={"Date": None} if ext == "svg" else None, **bbox)
                pieces.append(f)
            else:
                f = os.path.join(work, f"p{p.n:03d}.pdf")
                if route.startswith("pgf-"):
                    fig.savefig(f, backend="pgf", metadata=md, **bbox)
                elif route == "cairo":      # (takes no metadata, not even None: FigureCanvasCairo._save)
                    fig.savefig(f, **bbox)
                else:
                    fig.savefig(f, metadata=md, **bbox)
                pieces.append(f)
            drawn.append((p.id, p.title, note))
        except Exception as e:
            not_drawn.append({"id": p.id, "title": p.title, "reason": f"{type(e).__name__}: {str(e)[-300:]}"})
            log(f"page {p.n} ({p.title}) failed: {str(e)[-500:]}")
        plt.close(fig)
    if route not in ("svg", "svgtext", "eps") and pieces:
        util.join_pdfs(pieces, out_path)
    return drawn, not_drawn


def draw_seaborn(plt, page, sz):
    import seaborn as sns
    fig, ax = new_fig(plt, sz, legend_out=page.suite == "sigdigits")
    pal = sns.color_palette()           # (seaborn's own default: "deep")
    for i, s in enumerate(page.series):
        xs, ys = page.xy(s)
        col = pal[i % len(pal)] if model.default_palette(s) else s["color"]
        if model.bar_series(s):
            ax.bar(xs, ys, s["size"], color=col, label=s["name"], linewidth=0)
            continue
        if model.line_series(s):
            sns.lineplot(x=xs, y=ys, sort=False, estimator=None, color=col, linewidth=sz.LW(s["width"]),
                         label=s["name"], ax=ax)
            continue
        kw = marker_kw(s, sz)
        if s["fill"] == "open" and s["marker"] not in model.STROKE_ONLY:
            sk = dict(facecolor="none", edgecolor=col, linewidth=kw["markeredgewidth"])
        else:
            sk = dict(color=col, linewidth=sz.LW(1.0) if s["marker"] in model.STROKE_ONLY else 0)
        sns.scatterplot(x=xs, y=ys, marker=kw["marker"], s=kw["markersize"] ** 2,
                        alpha=s["alpha"], label=s["name"], ax=ax, clip_on=False, **sk)
    ax.set_xscale(page.xscale)
    ax.set_yscale(page.yscale)
    ax.set_xlim(*page.xlim)
    ax.set_ylim(*page.ylim)
    set_ticks(ax, page, sz)
    ax.set_title(page.title)
    if page.suite == "sigdigits":
        legend(ax, sz, loc="upper left", bbox_to_anchor=(1.02, 1.0), borderaxespad=0)
    else:
        legend(ax, sz, loc="upper left")
    return fig, "seaborn scatterplot()"


def drawing_text(route, suite):
    if route == "pdfscatter":
        how = "scatter(): markers as one PathCollection (reused marker drawing)"
    elif route == "seaborn":
        how = "seaborn scatterplot() (matplotlib PathCollection)"
    else:
        how = "plot() with markers and no line (Line2D markers)"
    return (f"points: {how}; marker size {6 if suite != 'scatter' else model.SCATTER_MARKER_PT:g} pt "
            f"(page sets per series); colours: tab10 palette; legend: matplotlib legend; "
            f"page {model.W_IN:g} x {model.H_IN:g} in")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--build", required=True)
    ap.add_argument("--csv", required=True)
    ap.add_argument("--kinds", default="")
    ap.add_argument("--suite", required=True)
    ap.add_argument("--route", required=True)
    ap.add_argument("--tool", default="matplotlib")
    ap.add_argument("--sizes", default="")
    ap.add_argument("--target", default="")
    ap.add_argument("--pages", default="")
    ap.add_argument("--no-register", action="store_true")
    a = ap.parse_args()
    pages = model.load(a.csv, a.kinds, suites=(a.suite,)).get(a.suite, [])
    if a.pages:
        want = set(a.pages.split(","))
        pages = [p for p in pages if p.id in want or str(p.n) in want]
    if not pages:
        print(f"no pages for suite {a.suite}", file=sys.stderr)
        sys.exit(3)
    sz = Sizes.parse(a.sizes)
    tool = "seaborn" if a.route == "seaborn" else a.tool
    name = target_name(tool, a.route, a.suite)
    target = a.target or os.path.join(a.out, tool, name + (".pdf" if a.route not in ("svg", "svgtext", "eps") else ""))
    if a.route in ("svg", "svgtext", "eps") and not a.target:
        target = os.path.join(a.build, "pieces", tool, name)
    os.makedirs(os.path.dirname(target) or ".", exist_ok=True)
    work = os.path.join(a.build, "work", f"{tool}-{a.route}-{a.suite}")
    drawn, nd = render(pages, a.route, target, sz, log=lambda m: print(m, file=sys.stderr),
                       seaborn=a.route == "seaborn", workdir=work)
    print(f"{len(drawn)} pages drawn, {len(nd)} not drawn -> {target}")
    if a.route in ("svg", "svgtext", "eps"):
        # the svg and eps step converts them; record what was drawn beside the pieces
        import json
        with open(target + ".drawn.json", "w", encoding="utf-8") as f:
            json.dump({"drawn": drawn, "not_drawn": nd, "suite": a.suite, "tool": tool,
                       "route": ROUTE_TEXT[a.route], "drawing": drawing_text(a.route, a.suite)},
                      f, indent=1)
    elif not a.no_register and drawn:
        util.register(target, tool, a.route, ROUTE_TEXT[a.route], a.suite, drawn=drawn,
                      not_drawn=nd, drawing=drawing_text(a.route, a.suite), out=a.out)
    if not drawn:
        sys.exit(2)


if __name__ == "__main__":
    main()
__END_OF_MPL_PY__
cat > "$SRC/meta.py" <<'__END_OF_META_PY__'
"""meta.py: write NAME.meta beside every NAME.pdf under OUT.

Runs at the end of every run, whatever --only and --skip say.  The producers
record what they drew in OUT/_build/registry; this pass turns that and the suite
model into the .meta files:

  header   pdf, pages, tool, variant, route, suite, source_csv and its SHA-256,
           page_size, plot_type, drawing (how points are drawn, marker size,
           legend, colours), not_drawn, notes; for post-processed copies
           post_processing and post_processed_from
  [page N] one section per page, matched to its graph by the title: the
           title, axes, limits, series with point counts and markers, and the
           data (CSV rows copied exactly for sigdigits and kinds; generated
           values with their formula and seed for styles and scatter)

The thresholds and scales suites write their own .meta files; post-processed
copies of their PDFs get the source's .meta with the post-processing lines added.
A .meta whose PDF is gone is removed.
"""
import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import model  # noqa: E402
import util   # noqa: E402

POST = {
    "gs-pdfwrite": "Ghostscript pdfwrite",
    "gs-outlines": "Ghostscript pdfwrite -dNoOutputFonts (text converted to outlines)",
    "gs-ps2write": "Ghostscript ps2write, then pdfwrite",
    "pdftocairo": "pdftocairo -pdf (poppler + cairo)",
    "cairo-outlines": "pdftocairo -svg, then rsvg-convert (text as outlines)",
    "mutool-clean": "mutool clean -gg",
    "mutool-convert": "mutool convert -F pdf",
    "cups-pdf": "CUPS-PDF print queue",
    "cupsfilter": "macOS print system (cupsfilter)",
    "pdfkit": "PDFKit re-save (what Preview does on Save)",
    "quartz-reduce": "Quartz filter Reduce File Size",
    "acrobat": "Adobe Acrobat Pro: open and Save As",
    "illustrator": "Adobe Illustrator: each page opened and saved, pages joined",
    "indesign": "Adobe InDesign: pages placed, exported with [High Quality Print]",
}
SELF_META = ("thresholds" + os.sep, "scales" + os.sep)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def page_sizes(path):
    try:
        import pikepdf
        with pikepdf.open(path) as p:
            out = []
            for pg in p.pages:
                mb = [float(v) for v in pg.mediabox]
                out.append((round(mb[2] - mb[0], 2), round(mb[3] - mb[1], 2)))
            return out
    except Exception:
        pass
    try:
        r = subprocess.run(["pdfinfo", "-f", "1", "-l", "9999", path], capture_output=True,
                           text=True, timeout=60)
        return [tuple(float(x) for x in m.groups()) for m in
                re.finditer(r"Page\s+\d+ size:\s+([\d.]+) x ([\d.]+)", r.stdout)]
    except Exception:
        return []


def page_texts(path, n):
    if not shutil.which("pdftotext"):
        return None
    try:
        r = subprocess.run(["pdftotext", "-enc", "UTF-8", path, "-"],
                           capture_output=True, timeout=300)
        pages = r.stdout.decode("utf-8", "replace").split("\f")
        return [norm(t) for t in pages[:n]]
    except Exception:
        return None


def norm(t):
    t = t.replace("−", "-").replace("×", "x")
    return re.sub(r"\s+", "", t).lower()


def fmt_lim(lim):
    if not lim:
        return "automatic"
    return f"{model.num(lim[0])} .. {model.num(lim[1])}"


def series_lines(p):
    out = []
    for s in p.series:
        extra = []
        if s["marker"] != "none":
            extra.append(f"marker {s['marker']} {model.num(s['size'])} pt {s['fill']}")
        if s["line"] != "none":
            extra.append(f"line {s['line']} {model.num(s['width'])} pt")
        if s.get("alpha", 1.0) != 1.0:
            extra.append(f"alpha {model.num(s['alpha'])}")
        if s.get("hatch"):
            extra.append(f"hatch {s['hatch']}")
        out.append(f"  {s['name']}: {len(s['rows'])} points" + (f"; {', '.join(extra)}" if extra else ""))
    return out


def data_lines(p, scatter_files):
    if p.data_rows:
        return ["data (source CSV rows, copied exactly):"] + ["  " + r for r in p.data_rows]
    if p.shared_data:
        path, digest = scatter_files[p.shared_data]
        lines = [f"data_file: {path}", f"data_file_sha256: {digest}"]
        if p.points() <= 300:
            lines.append("data (series,x,y):")
            lines += [f"  {s['name']},{model.num(r['x'])},{model.num(r['y'])}"
                      for s in p.series for r in s["rows"]]
        return lines
    lines = ["data (generated; series," + ",".join(c for c in model.CSV_COLS[1:]) + "):"]
    for s in p.series:
        for r in s["rows"]:
            vals = [model.num(r[c]) if isinstance(r.get(c), float) else
                    ("" if r.get(c) is None else str(r.get(c))) for c in model.CSV_COLS[1:]]
            lines.append("  " + ",".join([s["name"]] + vals).rstrip(","))
    return lines


def section(i, p, note, title_ok, scatter_files):
    L = [f"[page {i}]", f"title: {p.title}", f"page_id: {p.id}", f"kind: {p.kind}"]
    if p.variant:
        L.append(f"variant: {p.variant}")
    if title_ok is not None:
        L.append("title_in_page_text: " + ("yes" if title_ok else
                 "no (text outlined, split or re-encoded by the tool)"))
    if p.suite == "sigdigits":
        L.append(f"graph: {p.opts.get('graph')}")
    if p.suite == "kinds":
        L.append(f"graph: {p.opts.get('graph')}")
        L.append(f"axes: {p.opts.get('axes')}")
    else:
        L.append(f"x_axis: {p.xscale}, limits {fmt_lim(p.xlim)}")
        L.append(f"y_axis: {p.yscale}, limits {fmt_lim(p.ylim)}")
    if p.describe:
        L.append(f"characteristics: {p.describe}")
    for k, v in sorted(p.opts.items()):
        if k in ("graph", "axes"):
            continue
        if isinstance(v, (list, tuple)):
            v = " ".join(model.num(x) if isinstance(x, float) else str(x) for x in v)
        L.append(f"option_{k}: {v}")
    if p.generator:
        L.append(f"generator: {p.generator}")
    if note:
        L.append(f"drawn: {note}")
    L.append(f"points: {p.points()}")
    L.append("series:")
    L += series_lines(p)
    L += data_lines(p, scatter_files)
    return L


def write_meta(out, rel, rec, pages_by_suite, sources, scatter_files, post=None):
    pdf = os.path.join(out, rel)
    n = util.pdf_pages(pdf)
    sizes = page_sizes(pdf)
    suite = rec.get("suite", "")
    model_pages = {p.id: p for p in pages_by_suite.get(suite, [])}
    drawn = rec.get("drawn")
    nd_ids = {d["id"] for d in rec.get("not_drawn", [])}
    if drawn is None:
        drawn = [(p.id, p.title, "") for p in pages_by_suite.get(suite, []) if p.id not in nd_ids]
    texts = page_texts(pdf, n)
    # match pages to graphs by title: in order, but resynchronise on the title text
    order = list(drawn)
    if texts and len(order) != n:
        found = []
        for t in texts:
            hit = next((d for d in order if norm(d[1]) in t), None)
            found.append(hit)
        if all(found):
            order = found
    H = [f"pdf: {os.path.basename(rel)}", f"path: {rel}", f"pages: {n}",
         f"tool: {rec.get('tool', '')}", f"variant: {rec.get('variant', '')}",
         f"route: {rec.get('route', '')}" + (f", then {post[1]}" if post else ""),
         f"suite: {suite}"]
    src = sources.get(suite)
    if src:
        H += [f"source_csv: {os.path.basename(src[0])}", f"source_csv_sha256: {src[1]}"]
    else:
        H.append("source_csv: none (values generated by model.py; formula and seed per page)")
    if sizes:
        uniq = sorted(set(sizes))
        H.append("page_size: " + "; ".join(f"{w:g} x {h:g} pt" for w, h in uniq))
    H.append("plot_type: " + {"sigdigits": "scatter, markers only, no lines or smoothing",
                              "scatter": "scatter of clustered points, markers only",
                              "styles": "one drawing style per page (see each page)",
                              "kinds": "less used kinds of graph (see each page)"}.get(suite, suite))
    if rec.get("drawing"):
        H.append(f"drawing: {rec['drawing']}")
    for k in ("decimals",):
        if k in rec:
            H.append(f"{k}: {rec[k]}")
    if post:
        H += [f"post_processing: {post[1]}", f"post_processed_from: {post[0]}"]
    for nd in rec.get("not_drawn", []):
        p = model_pages.get(nd["id"])
        title = nd.get("title") or (p.title if p else nd["id"])
        H.append(f"not_drawn: {title} ({nd.get('reason', '')})")
    for note in rec.get("notes", []):
        H.append(f"note: {note}")
    body = []
    for i in range(1, n + 1):
        if i - 1 < len(order):
            pid, title, note = order[i - 1]
            p = model_pages.get(pid)
            ok = None if texts is None or i - 1 >= len(texts) else norm(title) in texts[i - 1]
            if p is not None:
                body += [""] + section(i, p, note, ok, scatter_files)
                continue
            body += ["", f"[page {i}]", f"title: {title}"]
        else:
            body += ["", f"[page {i}]", "title: (not in the record of this PDF)"]
    with open(os.path.splitext(pdf)[0] + ".meta", "w", encoding="utf-8") as f:
        f.write("\n".join(H + body) + "\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--build", required=True)
    ap.add_argument("--csv", required=True)
    ap.add_argument("--kinds", default="")
    a = ap.parse_args()
    out = a.out
    pages = model.load(a.csv, a.kinds)
    sources = {"sigdigits": (a.csv, sha256(a.csv))}
    if a.kinds and os.path.exists(a.kinds):
        sources["kinds"] = (a.kinds, sha256(a.kinds))
    # scatter data, written once for the .meta files to point to
    scatter_files = {}
    sd = os.path.join(out, "scatter-data")
    for n in model.SCATTER_COUNTS:
        name = f"points-{n}.csv"
        path = os.path.join(sd, name)
        os.makedirs(sd, exist_ok=True)
        model.write_rows(path, [(f"{n} points", {"x": x, "y": y}) for x, y in model.scatter_points(n)])
        scatter_files[name] = (os.path.relpath(path, out), sha256(path))
    reg = util.load_registry(out)
    pdfs = []
    for root, dirs, files in os.walk(out):
        rr = os.path.relpath(root, out)
        if rr.split(os.sep)[0] in ("_build", "_logs", "_external"):
            dirs[:] = []
            continue
        dirs.sort()
        for f in sorted(files):
            if f.endswith(".pdf"):
                pdfs.append(os.path.normpath(os.path.join(rr, f)))
    written = 0
    for rel in pdfs:
        post = None
        src_rel = rel
        parts = rel.split(os.sep)
        if parts[0] == "_post" and len(parts) > 2:
            src_rel = os.sep.join(parts[2:])
            post = (src_rel, POST.get(parts[1], parts[1]))
        if src_rel.startswith(SELF_META):
            if post:
                sm = os.path.join(out, os.path.splitext(src_rel)[0] + ".meta")
                if os.path.exists(sm):
                    with open(sm, encoding="utf-8") as f:
                        text = f.read()
                    with open(os.path.join(out, os.path.splitext(rel)[0] + ".meta"), "w",
                              encoding="utf-8") as f:
                        f.write(f"post_processing: {post[1]}\npost_processed_from: {src_rel}\n" + text)
                    written += 1
            continue
        rec = reg.get(src_rel)
        if rec is None:
            rec = {"tool": parts[0], "suite": guess_suite(rel), "route": "unknown (no record)",
                   "drawn": None}
        try:
            write_meta(out, rel, rec, pages, sources, scatter_files, post)
            written += 1
        except Exception as e:
            print(f"{rel}: {type(e).__name__}: {e}", file=sys.stderr)
    # remove .meta files whose PDF is gone
    removed = 0
    for root, dirs, files in os.walk(out):
        if os.path.relpath(root, out).split(os.sep)[0] in ("_build", "_logs", "_external"):
            dirs[:] = []
            continue
        for f in files:
            if f.endswith(".meta") and not os.path.exists(os.path.join(root, f[:-5] + ".pdf")):
                os.remove(os.path.join(root, f))
                removed += 1
    total = len(pdfs)
    print(f"{written} .meta files written for {total} PDFs; {removed} stale .meta removed")


def guess_suite(rel):
    for s in ("sigdigits", "styles", "scatter", "kinds"):
        if rel.endswith(f"-{s}.pdf"):
            return s
    if rel.startswith("fonts" + os.sep):
        return "sigdigits"
    return ""


if __name__ == "__main__":
    main()
__END_OF_META_PY__
cat > "$SRC/pgf.py" <<'__END_OF_PGF_PY__'
"""pgf.py: pgfplots/TikZ pages (sigdigits, styles, scatter).

usage: pgf.py --out OUT --build BUILD --csv SIG [--kinds K] --suite S --engine E
              [--sizes k=v,...] [--decimals N] [--target PDF] [--fonts whole|subset]

engines: pdflatex, lualatex, xelatex, latex-dvipdfmx, latex-dvips (+ Ghostscript).
Not drawn by pgfplots: the image heat map, the violin plot and the pie chart;
the hexagon marker is left out of the marker pages.  Scatter pages over 3,000
points are cut to their first 3,000 with pdfLaTeX and XeLaTeX (TeX memory).
"""
import argparse
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import model  # noqa: E402
import util   # noqa: E402

TEX_CAP = 3000
PW_IN, PH_IN = 5.0, 3.6
MARK = {"circle": ("*", "o"), "square": ("square*", "square"),
        "triangle-up": ("triangle*", "triangle"), "triangle-down": ("triangle*", "triangle"),
        "diamond": ("diamond*", "diamond"), "plus": ("+", "+"), "cross": ("x", "x"),
        "star": ("star", "star"), "asterisk": ("asterisk", "asterisk"),
        "pentagon": ("pentagon*", "pentagon"), "hexagon": (None, None)}
DASH = {"solid": "solid", "dashed": "dashed", "dotted": "dotted", "dash-dot": "dashdotted"}
PATTERN = {"///": "north east lines", "..": "dots", "xx": "crosshatch",
           "\\\\": "north west lines", "++": "grid"}
NOT_DRAWN = {"heat-image": "pgfplots draws no image heat map here",
             "violin": "pgfplots has no violin plot", "pie": "pgfplots has no pie chart"}


class Sizes:
    def __init__(self, text=""):
        self.f = {k: 1.0 for k in ("figure", "plot", "font", "marker", "line", "tick")}
        for part in (text or "").split(","):
            if "=" in part:
                k, v = part.split("=")
                self.f[k.strip()] = float(v)
        self.scaled = bool(text)

    def g(self, k, v):
        return v * self.f[k] * self.f["figure"]


def n(v):
    return model.num(v)


def colour_defs():
    return "\n".join(f"\\definecolor{{C{i}}}{{HTML}}{{{c[1:].upper()}}}"
                     for i, c in enumerate(model.PALETTE))


def cname(s):
    return f"C{model.PALETTE.index(s['color'])}" if s["color"] in model.PALETTE else "black"


def tex(s):
    rep = {"\\": "\\textbackslash{}", "&": "\\&", "%": "\\%", "$": "\\$", "#": "\\#",
           "_": "\\_", "{": "\\{", "}": "\\}", "~": "\\textasciitilde{}",
           "^": "\\textasciicircum{}"}
    return "".join(rep.get(c, c) for c in s)


def mark_opts(s, sz):
    """pgfplots mark and mark options for a series, or None (marker not available)."""
    filled, open_ = MARK.get(s["marker"], (None, None))
    if filled is None:
        return None
    m = open_ if s["fill"] == "open" else filled
    ms = sz.g("marker", s["size"]) / 2           # pgfplots mark size is a radius
    if model.default_palette(s):
        # (the cycle list's colour: "\addplot+" keeps it, mark options without colours)
        return f"mark={m}, mark options={{solid, mark size={ms:.4f}pt}}"
    c = cname(s)
    o = [f"mark size={ms:.4f}pt"]
    if s["marker"] in model.STROKE_ONLY or s["marker"] == "star":
        o.append(f"draw={c}, line width={sz.g('line', 1.0):.4f}pt")
    elif s["fill"] == "open":
        o.append(f"draw={c}, fill=none, line width={sz.g('line', 1.0):.4f}pt")
    elif s["fill"] == "filled-with-edge":
        o.append(f"draw=black, fill={c}, line width={sz.g('line', 0.8):.4f}pt")
    else:
        o.append(f"draw=none, fill={c}")
    if s["marker"] == "triangle-down":
        o.append("rotate=180")
    if s.get("alpha", 1.0) != 1.0:
        o.append(f"opacity={n(s['alpha'])}")
    # the plot needs its own colour, or pgfplots ignores draw=none and outlines the marks in black
    return f"color={c}, mark={m}, mark options={{solid, {', '.join(o)}}}"


def coords(rows, xk="x", yk="y"):
    return " ".join(f"({n(r[xk])},{n(r[yk])})" for r in rows)


def table(rows, xk="x", yk="y"):
    """Inline data table: faster than coordinates for many points."""
    return "table[row sep=\\\\] {x y\\\\ " + " ".join(
        f"{n(r[xk])} {n(r[yk])}\\\\" for r in rows) + "}"


def axis_common(p, sz, legend_out=False, extra=()):
    w = sz.g("plot", PW_IN - (0.8 if legend_out else 0))
    h = sz.g("plot", PH_IN)
    o = [f"title={{{tex(p.title)}}}", "scale only axis", f"width={w:.4f}in", f"height={h:.4f}in",
         f"major tick length={sz.g('tick', 3.5):.4f}pt",
         f"minor tick length={sz.g('tick', 2.0):.4f}pt",
         f"every axis/.append style={{line width={sz.g('line', 0.8):.4f}pt}}",
         f"every tick/.append style={{line width={sz.g('line', 0.8):.4f}pt}}"]
    if p.xlim and p.kind not in ("bars",) or (p.kind == "bars" and p.variant in ("horizontal", "diverging")):
        if p.xlim:
            o += [f"xmin={n(min(p.xlim))}", f"xmax={n(max(p.xlim))}"]
    if p.ylim:
        o += [f"ymin={n(min(p.ylim))}", f"ymax={n(max(p.ylim))}"]
    if p.xscale == "log":
        o.append("xmode=log")
    if p.yscale == "log":
        o.append("ymode=log")
    o += list(extra)
    return o


def font_setup(sz):
    f = sz.g("font", 10.0)
    return (f"\\pgfplotsset{{every axis/.append style={{font=\\fontsize{{{f:.4f}}}{{{f * 1.2:.4f}}}"
            f"\\selectfont}}}}")


def env(opts, body, name="axis"):
    return f"\\begin{{{name}}}[\n  " + ",\n  ".join(opts) + f"]\n{body}\\end{{{name}}}\n"


# --------------------------------------------------------------- page drawers

def scatter_plot(s, sz, legend=True, cap=None):
    mo = mark_opts(s, sz)
    if mo is None:
        return "", f"no {s['marker']} marker in pgfplots: series {s['name']} left out"
    rows = s["rows"]
    plus = "+" if model.default_palette(s) else ""
    body = (f"\\addplot{plus}[only marks, {mo}, clip mode=individual] {table(rows)};\n")
    if legend:
        body += f"\\addlegendentry{{{tex(s['name'])}}}\n"
    else:
        body = body.replace("only marks,", "only marks, forget plot,")
    return body, ""


def line_bar_plot(s, sz):
    """pdf-habits.sh's line and bar probes: a solid line without marks, or
    vertical bars from 0 (bar width in x units, as compat 1.18 reads it)."""
    col = "" if model.default_palette(s) else f"color={cname(s)}, "
    if model.bar_series(s):
        fill = "fill" if not col else f"fill={cname(s)}"
        body = (f"\\addplot{'+' if not col else ''}[ybar, bar width={n(s['size'])}, {fill}, draw=none, area legend] "
                f"{table(s['rows'])};\n")
    else:
        body = (f"\\addplot{'+' if not col else ''}[{col}solid, no marks, line width={sz.g('line', s['width']):.4f}pt] "
                f"{table(s['rows'])};\n")
    return body + f"\\addlegendentry{{{tex(s['name'])}}}\n", ""


def tick_options(p, sz):
    """The axes of pdf-habits.sh's tick probes (model.Ticks)."""
    t = model.ticks(p)
    if t is None:
        return []
    o = ["scaled ticks=false"]
    for ax, ts in (("x", t.x), ("y", t.y)):
        o += [f"{ax}tick={{" + ",".join(n(v) for v, _ in ts) + "}", f"{ax}ticklabels={{" + ",".join(f"${s}$" for _, s in ts) + "}"]
    o.append("tick align=" + {"in": "inside", "both": "center"}.get(t.marks, "outside"))
    if t.bare:
        o.append("major tick length=0pt")
    o.append(f"every tick/.append style={{line width={sz.g('line', t.width):.4f}pt}}")
    if t.rotation:
        o.append(f"xticklabel style={{rotate={t.rotation}}}")
    if t.grid:
        o.append("grid=major")
    return o


def page_sigdigits(p, sz):
    body, notes = "", []
    for s in p.series:
        if model.line_series(s) or model.bar_series(s):
            b, nt = line_bar_plot(s, sz)
        else:
            b, nt = scatter_plot(s, sz)
        body += b
        if nt:
            notes.append(nt)
    o = axis_common(p, sz, legend_out=True, extra=[
        "clip=false", "enlargelimits=false", "xlabel={x}", "ylabel={y}",
        "legend style={at={(1.03,1)}, anchor=north west, font=\\footnotesize}"] + tick_options(p, sz))
    return env(o, body), "; ".join(notes)


def page_scatter(p, sz):
    s = p.series[0]
    b, nt = scatter_plot(s, sz)
    o = axis_common(p, sz, extra=["legend pos=north west"])
    return env(o, b), nt


def page_styles(p, sz):
    k, v, o = p.kind, p.variant, p.opts
    if v in NOT_DRAWN:
        return None, NOT_DRAWN[v]
    notes = []
    extra = []
    body = ""
    name = "axis"
    if k == "markers":
        for s in p.series:
            b, nt = scatter_plot(s, sz, legend=False)
            body += b
            if nt:
                notes.append(nt)
        names = model.MARKERS
        extra += ["ytick={" + ",".join(str(len(names) - i) for i in range(len(names))) + "}",
                  "yticklabels={" + ",".join(names) + "}"]
    elif k in ("lines", "step"):
        for s in p.series:
            st = [DASH.get(s["line"], "solid"), f"line width={sz.g('line', s['width']):.4f}pt",
                  f"color={cname(s)}"]
            if k == "step":
                st.append({"pre": "const plot mark right", "mid": "const plot mark mid",
                           "post": "const plot mark left"}[s["where"]])
            if s["marker"] != "none":
                st.append(f"mark=*, mark options={{solid, fill={cname(s)}, draw=none, "
                          f"mark size={sz.g('marker', s['size']) / 2:.4f}pt}}")
            else:
                st.append("no marks")
            body += f"\\addplot[{', '.join(st)}] coordinates {{{coords(s['rows'])}}};\n"
            body += f"\\addlegendentry{{{tex(s['name'])}}}\n"
        extra.append("legend pos=north east" if k == "lines" else "legend pos=north west")
    elif k == "bars":
        b2, e2 = bars(p, sz)
        body += b2
        extra += e2
    elif k == "axis":
        r = axis_page(p, sz)
        if r is None:
            return None, "not available in pgfplots"
        return r
    elif k == "legend":
        for s in p.series:
            kind = s.get("kindof", "")
            if kind == "bar":
                body += (f"\\addplot[ybar, bar width=0.5, fill={cname(s)}, draw=none, "
                         f"area legend] coordinates {{{coords(s['rows'])}}};\n")
            elif kind == "area":
                body += (f"\\addplot[fill={cname(s)}, fill opacity={n(s['alpha'])}, draw=none, "
                         f"area legend] coordinates {{{coords(s['rows'])}}} \\closedcycle;\n")
            else:
                mo = mark_opts(s, sz) or "no marks"
                ls = DASH.get(s["line"], "solid") if s["line"] != "none" else "only marks"
                body += (f"\\addplot[{ls}, color={cname(s)}, line width={sz.g('line', s['width']):.4f}pt, "
                         f"{mo}] coordinates {{{coords(s['rows'])}}};\n")
            body += f"\\addlegendentry{{{tex(s['name'])}}}\n"
        pos = {"inside": "legend pos=north west",
               "outside": "legend style={at={(1.03,1)}, anchor=north west}",
               "below": "legend style={at={(0.5,-0.12)}, anchor=north}",
               "topright": "legend pos=north east", "frameless": "legend pos=north west",
               "columns": "legend style={at={(0.5,0.98)}, anchor=north}"}[v]
        extra.append(pos)
        if v == "frameless":
            extra.append("legend style={draw=none}")
        if o.get("ncol", 1) > 1:
            extra.append(f"legend columns={o['ncol']}")
    elif k == "special":
        b2, e2 = special(p, sz)
        body += b2
        extra += e2
    elif k == "subplots":
        return subplots(p, sz), ""
    opts = axis_common(p, sz, legend_out=(k == "legend" and v == "outside"), extra=extra)
    return env(opts, body, name), "; ".join(notes)


def bars(p, sz):
    v, o = p.variant, p.opts
    cats = o.get("cats", model.CATS)
    s0 = p.series[0]
    lw = f"line width={sz.g('line', 1.0):.4f}pt"
    xt = ["xtick={" + ",".join(str(i) for i in range(len(cats))) + "}",
          "xticklabels={" + ",".join(tex(c) for c in cats) + "}", "xmin=-0.6",
          f"xmax={len(cats) - 0.4}"]
    yt = ["ytick={" + ",".join(str(i) for i in range(len(cats))) + "}",
          "yticklabels={" + ",".join(tex(c) for c in cats) + "}", "ymin=-0.6",
          f"ymax={len(cats) - 0.4}"]
    bw = "bar width=0.8"                 # in axis units, so it follows the plot size
    body = ""
    if v == "vertical":
        body = f"\\addplot[ybar, {bw}, fill=C0, draw=none] coordinates {{{coords(s0['rows'])}}};\n"
        return body, xt
    if v == "horizontal":
        body = f"\\addplot[xbar, {bw}, fill=C0, draw=none] coordinates {{{coords(s0['rows'], 'y', 'x')}}};\n"
        return body, yt
    if v == "grouped":
        half = "bar width=0.4"
        for s in p.series:
            body += (f"\\addplot[ybar, {half}, fill={cname(s)}, draw=none, area legend] "
                     f"coordinates {{{coords(s['rows'])}}};\n\\addlegendentry{{{s['name']}}}\n")
        return body, xt + ["legend pos=north east"]
    if v == "stacked":
        for s in p.series:
            body += (f"\\addplot[fill={cname(s)}, draw=none, area legend] coordinates "
                     f"{{{' '.join(f'({n(r['x'])},{n(r['y'] - r['low'])})' for r in s['rows'])}}};\n"
                     f"\\addlegendentry{{{s['name']}}}\n")
        return body, xt + ["ybar stacked", bw, "legend pos=north east"]
    if v == "diverging":
        for s in p.series:
            body += (f"\\addplot[xbar, {bw}, fill={cname(s)}, draw=none, area legend] "
                     f"coordinates {{{coords(s['rows'], 'y', 'x')}}};\n\\addlegendentry{{{s['name']}}}\n")
        body += f"\\draw[black, {lw}] (axis cs:0,-0.6) -- (axis cs:0,{len(cats) - 0.4});\n"
        return body, yt + ["legend pos=north east"]
    if v == "floating":
        body = (f"\\addplot[draw=none, fill=none, forget plot] coordinates "
                f"{{{' '.join(f'({n(r['x'])},{n(r['low'])})' for r in s0['rows'])}}};\n"
                f"\\addplot[fill=C0, draw=none] coordinates "
                f"{{{' '.join(f'({n(r['x'])},{n(r['y'] - r['low'])})' for r in s0['rows'])}}};\n")
        return body, xt + ["ybar stacked", bw]
    if v == "rounded":
        body = (f"\\addplot[ybar, {bw}, fill=C0, draw=none, rounded corners={sz.g('plot', 4):.4f}pt] "
                f"coordinates {{{coords(s0['rows'])}}};\n")
        return body, xt
    if v in ("errcaps", "errnocaps"):
        caps = "" if o.get("caps") else "error mark=none,"
        pts = " ".join(f"({n(r['x'])},{n(r['y'])}) +- (0,{n(r['err'])})" for r in s0["rows"])
        body = (f"\\addplot[ybar, {bw}, fill=C0, draw=none, error bars/.cd, y dir=both, "
                f"y explicit, {caps} error bar style={{black, {lw}}}, "
                f"error mark options={{black, {lw}, mark size={sz.g('plot', 4):.4f}pt, rotate=90}}] "
                f"coordinates {{{pts}}};\n")
        return body, xt
    if v == "patterns":
        for i, s in enumerate(p.series):
            r = s["rows"][0]
            body += (f"\\addplot[ybar, {bw}, draw=C0, {lw}, fill=white, "
                     f"postaction={{pattern={PATTERN[s['hatch']]}, pattern color=C0}}, area legend] "
                     f"coordinates {{({i},{n(r['y'])})}};\n\\addlegendentry{{{s['name']}}}\n")
        return body, xt + ["legend pos=north east"]
    return body, xt


def si(v, unit):
    for f, pre in ((1e9, "G"), (1e6, "M"), (1e3, "k"), (1, "")):
        if abs(v) >= f or f == 1:
            return f"{v / f:g} {pre}{unit}"


def axis_page(p, sz):
    v, o = p.variant, p.opts
    s0 = p.series[0]
    mo = mark_opts(s0, sz)
    pts = f"\\addplot[only marks, {mo}] coordinates {{{coords(s0['rows'])}}};\n"
    extra = []
    note = ""
    if v == "reversed":
        extra += ["x dir=reverse", "y dir=reverse"]
    elif v == "date":
        rows = [{"x": r["label"], "y": r["y"]} for r in s0["rows"]]
        pts = (f"\\addplot[only marks, {mo}] coordinates {{" +
               " ".join(f"({r['x']},{n(r['y'])})" for r in rows) + "};\n")
        ticks = ["2026-01-01 00:00", "2026-01-01 12:00", "2026-01-02 00:00", "2026-01-02 12:00",
                 "2026-01-03 00:00", "2026-01-03 12:00"]
        extra = ["date coordinates in=x", "xmin={2025-12-31 18:00}", "xmax={2026-01-03 21:00}",
                 "xtick={" + ",".join("{%s}" % t for t in ticks) + "}",
                 "xticklabel={\\year-\\month-\\day\\\\\\hour:\\minute}",
                 "xticklabel style={align=center}"]
        p2 = model.Page(p.suite, p.title, p.kind, p.variant, ylim=p.ylim)
        opts = axis_common(p2, sz, extra=extra)
        return env(opts, pts), "dateplot library"
    elif v == "category":
        cats = o["cats"]
        pts = (f"\\addplot[only marks, {mo}] coordinates {{" +
               " ".join(f"({c},{n(r['y'])})" for c, r in zip(cats, s0["rows"])) + "};\n")
        extra = ["symbolic x coords={" + ",".join(cats) + "}", "xtick=data",
                 "enlarge x limits=0.08"]
        p2 = model.Page(p.suite, p.title, p.kind, p.variant, ylim=p.ylim)
        return env(axis_common(p2, sz, extra=extra), pts), ""
    elif v.startswith("ticks-") and v != "ticks-none":
        extra += [{"in": "tick align=inside", "out": "tick align=outside",
                   "inout": "tick align=center"}[o["ticks"]], "minor tick num=1",
                  "xtick pos=both", "ytick pos=both"]
    elif v == "ticks-none":
        extra += ["major tick length=0pt", "minor tick length=0pt"]
        note = "tick length 0: the labels stand for the ticks"
    elif v == "grid-ticks":
        extra += ["major tick length=0pt", "grid=major",
                  f"major grid style={{gray!60, line width={sz.g('line', 0.8):.4f}pt}}"]
        note = "tick length 0, major grid lines through the plot"
    elif v == "twin":
        s1 = p.series[1]
        a1 = axis_common(p, sz, extra=["axis y line*=left", "ylabel={left scale}"])
        p2 = model.Page(p.suite, "", p.kind, p.variant, xlim=p.xlim, ylim=o["y2lim"])
        a2 = axis_common(p2, sz, extra=["axis y line*=right", "axis x line=none",
                                        "ylabel={right scale}"])
        a2 = [x for x in a2 if not x.startswith("title=")]
        return (env(a1, pts) + env(a2, f"\\addplot[only marks, {mark_opts(s1, sz)}] "
                                       f"coordinates {{{coords(s1['rows'])}}};\n"), "")
    elif v == "top":
        a1 = axis_common(p, sz, extra=["axis x line*=bottom", "xlabel={inch}"])
        p2 = model.Page(p.suite, "", p.kind, p.variant,
                        xlim=(p.xlim[0] * o["top_factor"], p.xlim[1] * o["top_factor"]), ylim=p.ylim)
        a2 = [x for x in axis_common(p2, sz, extra=["axis x line*=top", "axis y line=none",
                                                     "xlabel={cm}"]) if not x.startswith("title=")]
        return env(a1, pts) + env(a2, ""), ""
    elif v.startswith("labels-"):
        lab = o.get("labels", v[7:])
        sc = o.get("scale", 1.0)
        if lab == "units":
            extra += ["xticklabel={\\pgfmathprintnumber{\\tick}\\,ms}",
                      "yticklabel={\\pgfmathprintnumber{\\tick}\\,ms}"]
        elif lab == "si":
            xt = [i * 1e6 for i in range(0, 10)]
            yt = [i * 2e6 for i in range(0, 6)]
            extra += ["scaled ticks=false", "xtick={" + ",".join(n(x) for x in xt) + "}",
                      "xticklabels={" + ",".join(si(x, "Hz") for x in xt) + "}",
                      "ytick={" + ",".join(n(x) for x in yt) + "}",
                      "yticklabels={" + ",".join(si(x, "Hz") for x in yt) + "}"]
        elif lab == "pow10":
            extra += ["scaled ticks=base 10:6"]
        elif lab == "percent":
            extra += ["xticklabel={\\pgfmathparse{100*\\tick}\\pgfmathprintnumber{\\pgfmathresult}\\%}",
                      "yticklabel={\\pgfmathparse{100*\\tick}\\pgfmathprintnumber{\\pgfmathresult}\\%}"]
        elif lab == "thousands":
            extra += ["scaled ticks=false", "/pgf/number format/1000 sep={,}"]
        elif lab == "rotated":
            extra += ["xticklabel style={rotate=45, anchor=north east}",
                      "yticklabel style={rotate=90, anchor=south}", "scaled x ticks=false"]
        del sc
    opts = axis_common(p, sz, extra=extra)
    return env(opts, pts), note


def special(p, sz):
    v, o = p.variant, p.opts
    if v in ("heat-vector", "contour"):
        rows = p.series[0]["rows"]
        data = " ".join(f"{n(r['x'])} {n(r['y'])} {n(r['z'])}\\\\" for r in rows)
        if v == "heat-vector":
            body = (f"\\addplot[matrix plot*, mesh/cols={o['nx']}, mesh/rows={o['ny']}, "
                    f"point meta=explicit] table[row sep=\\\\, meta=z] {{x y z\\\\ {data}}};\n")
        else:
            body = (f"\\addplot[contour filled={{number=8}}, mesh/cols={o['nx']}, "
                    f"mesh/rows={o['ny']}, point meta=explicit] table[row sep=\\\\, meta=z] "
                    f"{{x y z\\\\ {data}}};\n")
        return body, ["colorbar", "colormap/viridis", "view={0}{90}"]
    if v == "area":
        body = ""
        for s in p.series:
            vals = " ".join(f"({n(r['x'])},{n(r['y'] - r['low'])})" for r in s["rows"])
            body += (f"\\addplot[fill={cname(s)}, draw=none, area legend] coordinates {{{vals}}} "
                     f"\\closedcycle;\n\\addlegendentry{{{s['name']}}}\n")
        return body, ["stack plots=y", "legend pos=north west"]
    if v == "box":
        body = ""
        for i, s in enumerate(p.series, 1):
            ys = " ".join(f"{n(r['y'])}\\\\" for r in s["rows"])
            body += (f"\\addplot[boxplot={{draw position={i}}}, black] table[row sep=\\\\, y index=0] "
                     f"{{{ys}}};\n")
        return body, ["xtick={1,2,3,4}", "xticklabels={A,B,C,D}", "boxplot/draw direction=y",
                      "xmin=0.5", "xmax=4.5"]
    return "", []


def subplots(p, sz):
    w = sz.g("plot", PW_IN / 2 - 0.15)
    h = sz.g("plot", PH_IN / 2 - 0.15)
    gp = [f"group style={{group size=2 by 2, horizontal sep={sz.g('figure', 0.3):.4f}in, "
          f"vertical sep={sz.g('figure', 0.3):.4f}in, xlabels at=edge bottom, "
          f"ylabels at=edge left, xticklabels at=edge bottom, yticklabels at=edge left}}",
          "scale only axis", f"width={w:.4f}in", f"height={h:.4f}in",
          f"xmin={n(p.xlim[0])}", f"xmax={n(p.xlim[1])}", f"ymin={n(p.ylim[0])}",
          f"ymax={n(p.ylim[1])}", f"major tick length={sz.g('tick', 3.5):.4f}pt"]
    body = ""
    for s in p.series:
        mk = (f"mark=*, mark options={{fill={cname(s)}, draw=none, "
              f"mark size={sz.g('marker', s['size']) / 2:.4f}pt}}") if s["marker"] != "none" else "no marks"
        body += (f"\\nextgroupplot\n\\addplot[{cname(s)}, line width={sz.g('line', 1.0):.4f}pt, {mk}] "
                 f"coordinates {{{coords(s['rows'])}}};\n"
                 f"\\node[anchor=north west, font=\\bfseries] at (rel axis cs:0.02,0.98) {{{s['name']}}};\n")
    pic = env(gp, body, "groupplot")
    title = (f"\\node[anchor=south] at ($(group c1r1.north east)!0.5!(group c2r1.north west)$) "
             f"[yshift={sz.g('figure', 6):.4f}pt] {{{tex(p.title)}}};\n")
    return pic + title


DRAW = {"sigdigits": page_sigdigits, "scatter": page_scatter, "styles": page_styles}


def document(pages, suite, engine, sz, decimals=None, fonts=None, cap=None):
    """TeX source with one page per graph.  Returns (tex, drawn, not_drawn)."""
    # (latex-dvipdfmx: the dvipdfmx driver named for pgf and xcolor, else
    # pgf writes dvips specials in the DVI, which dvipdfmx drops: a page of
    # misplaced labels and no drawing)
    pre = ["\\documentclass[dvipdfmx]{article}", "\\def\\pgfsysdriver{pgfsys-dvipdfmx.def}"] \
        if engine == "latex-dvipdfmx" else ["\\documentclass{article}"]
    if engine in ("pdflatex", "latex-dvipdfmx", "latex-dvips"):
        pre += ["\\usepackage[T1]{fontenc}", "\\usepackage{lmodern}"]
    else:
        pre += ["\\usepackage{fontspec}"]
    pre += ["\\usepackage{xcolor}", "\\usepackage{pgfplots}", "\\pgfplotsset{compat=1.18}",
            "\\usepgfplotslibrary{dateplot,groupplots,statistics,fillbetween}",
            "\\usetikzlibrary{patterns,calc}", "\\pagestyle{empty}",
            "\\setlength{\\parindent}{0pt}", colour_defs()]
    if sz.scaled:      # the page is fitted to the drawing
        pre += ["\\usepackage[active,tightpage]{preview}",
                "\\setlength\\PreviewBorder{%.4fpt}" % sz.g("figure", 7)]
    else:
        pre.append("\\usepackage[paperwidth=%sin,paperheight=%sin,margin=0pt]{geometry}"
                   % (n(model.W_IN), n(model.H_IN)))
    if decimals is not None:
        pre.append(f"\\pdfdecimaldigits={decimals}" if engine == "pdflatex"
                   else f"\\pdfvariable decimaldigits={decimals}")
    if fonts == "whole":
        pre.append("\\pdfmapfile{=lm-whole.map}")
    pre.append(font_setup(sz))
    body, drawn, nd = [], [], []
    for p in pages:
        q, note = (model.cap_points(p, cap) if (cap and p.suite == "scatter") else (p, ""))
        try:
            pic, n2 = DRAW[suite](q, sz)
        except Exception as e:
            pic, n2 = None, f"{type(e).__name__}: {e}"
        if pic is None:
            nd.append({"id": p.id, "title": p.title, "reason": n2})
            continue
        note = "; ".join(x for x in (note, n2) if x)
        tikz = "\\begin{tikzpicture}\n" + pic + "\\end{tikzpicture}"
        if sz.scaled:
            body.append("\\begin{preview}" + tikz + "\\end{preview}\n\\newpage")
        else:
            body.append("\\vbox to %sin{\\vfil\\hbox to %sin{\\hfil%s\\hfil}\\vfil}\n\\newpage"
                        % (n(model.H_IN), n(model.W_IN), tikz))
        drawn.append((p.id, p.title, note))
    src = "\n".join(x for x in pre if x) + "\n\\begin{document}\n" + "\n".join(body) + \
        "\n\\end{document}\n"
    return src, drawn, nd


def whole_font_map(work):
    """lm.map with every font embedded whole (<< instead of <)."""
    try:
        path = subprocess.run(["kpsewhich", "lm.map"], capture_output=True, text=True).stdout.strip()
        with open(path, encoding="utf-8") as f:
            text = f.read()
        with open(os.path.join(work, "lm-whole.map"), "w", encoding="utf-8") as f:
            f.write(text.replace(" <lm", " <<lm").replace("<<<", "<<"))
        return True
    except Exception:
        return False


def compile_tex(src, engine, work, name, timeout=3600, halt=True):
    """Run TeX on src in work; returns the PDF path or raises."""
    os.makedirs(work, exist_ok=True)
    texf = os.path.join(work, name + ".tex")
    with open(texf, "w", encoding="utf-8") as f:
        f.write(src)
    env_ = dict(os.environ, SOURCE_DATE_EPOCH=os.environ.get("SOURCE_DATE_EPOCH", "1767225600"),
                FORCE_SOURCE_DATE="1")
    args = ["-interaction=nonstopmode"] + (["-halt-on-error"] if halt else []) + [name + ".tex"]

    def tex_run(prog):
        r = subprocess.run([prog] + args, cwd=work, capture_output=True, timeout=timeout, env=env_)
        if r.returncode and (halt or not os.path.exists(os.path.join(work, name + ".pdf"))):
            log = r.stdout.decode("utf-8", "replace")[-3000:]
            raise RuntimeError(f"{prog} failed:\n{log}")
    if engine in ("pdflatex", "lualatex", "xelatex"):
        tex_run(engine)
        return os.path.join(work, name + ".pdf")
    tex_run("latex")
    dvi = os.path.join(work, name + ".dvi")
    pdf = os.path.join(work, name + ".pdf")
    if engine == "latex-dvipdfmx":
        subprocess.run(["dvipdfmx", "-q", "-o", pdf, dvi], cwd=work, check=True, timeout=timeout,
                       env=env_)
    else:
        ps = os.path.join(work, name + ".ps")
        subprocess.run(["dvips", "-q", "-o", ps, dvi], cwd=work, check=True, timeout=timeout)
        subprocess.run(["gs", "-q", "-dNOPAUSE", "-dBATCH", "-dSAFER", "-sDEVICE=pdfwrite",
                        "-dAutoRotatePages=/None", f"-sOutputFile={pdf}", ps], check=True,
                       timeout=timeout)
    return pdf


def tex_error(text):
    for line in text.splitlines():
        if line.startswith("!"):
            return line[1:].strip()[:200]
    return "TeX failed"


ROUTE = {"pdflatex": "pgfplots, pdfLaTeX", "lualatex": "pgfplots, LuaLaTeX",
         "xelatex": "pgfplots, XeLaTeX", "latex-dvipdfmx": "pgfplots, LaTeX then dvipdfmx",
         "latex-dvips": "pgfplots, LaTeX then dvips then Ghostscript"}


def render(pages, suite, engine, target, work, sz, decimals=None, fonts=None):
    """Draw pages; one TeX run per page (TeX memory, and a failing page does not
    lose the others).  Returns (drawn, not_drawn)."""
    cap = None if engine == "lualatex" else TEX_CAP
    if fonts == "whole":
        whole_font_map(work)
    pieces, drawn, nd = [], [], []
    for p in pages:
        src, d, x = document([p], suite, engine, sz, decimals, fonts, cap)
        nd += x
        if not d:
            continue
        try:
            try:
                pdf = compile_tex(src, engine, work, f"p{p.n:03d}")
            except Exception as e0:
                if p.suite != "scatter" or p.points() <= TEX_CAP or cap:
                    raise
                # a big scatter page TeX could not hold: draw its first TEX_CAP points
                src, d, _ = document([p], suite, engine, sz, decimals, fonts, TEX_CAP)
                d = [(i, t, f"{note}; {engine} failed on all points ({tex_error(str(e0))})") for i, t, note in d]
                pdf = compile_tex(src, engine, work, f"p{p.n:03d}")
            pieces.append(pdf)
            drawn += d
        except Exception as e:
            err = tex_error(str(e))
            known = (" (a pgfplots limit: pgfplots cannot place a 1-unit range near 1,000,000)"
                     if "Dimension too large" in err else "")
            log = os.path.join(work, f"p{p.n:03d}.log")
            try:      # keep the page as TeX left it, if TeX wrote one
                pdf = compile_tex(src, engine, work, f"p{p.n:03d}", halt=False)
                pieces.append(pdf)
                drawn.append((p.id, p.title, f"TeX error ({err}){known}: the page is as TeX left it"))
                what = "kept as TeX left it"
            except Exception:
                nd.append({"id": p.id, "title": p.title, "reason": err + known})
                what = "TeX wrote no page: left out (listed under not_drawn)"
            print(f"page {p.n} ({p.title}): TeX error: {err}{known}; {what}. TeX log: {log}", file=sys.stderr)
    if pieces:
        util.join_pdfs(pieces, target)
    return drawn, nd


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--build", required=True)
    ap.add_argument("--csv", required=True)
    ap.add_argument("--kinds", default="")
    ap.add_argument("--suite", required=True)
    ap.add_argument("--engine", required=True)
    ap.add_argument("--sizes", default="")
    ap.add_argument("--decimals", type=int)
    ap.add_argument("--target", default="")
    ap.add_argument("--pages", default="")
    a = ap.parse_args()
    pages = model.load(a.csv, a.kinds, suites=(a.suite,))[a.suite]
    if a.pages:
        want = set(a.pages.split(","))
        pages = [p for p in pages if p.id in want or str(p.n) in want]
    sz = Sizes(a.sizes)
    target = a.target or os.path.join(a.out, "pgfplots", f"pgfplots-{a.engine}-{a.suite}.pdf")
    os.makedirs(os.path.dirname(target), exist_ok=True)
    work = os.path.join(a.build, "work", f"pgfplots-{a.engine}-{a.suite}")
    shutil.rmtree(work, ignore_errors=True)
    drawn, nd = render(pages, a.suite, a.engine, target, work, sz, a.decimals)
    print(f"{len(drawn)} pages drawn, {len(nd)} not drawn -> {target}")
    if drawn and not a.target:
        util.register(target, "pgfplots", a.engine, ROUTE[a.engine], a.suite, drawn=drawn,
                      not_drawn=nd, out=a.out,
                      drawing="points: \\addplot only marks (pgf marks drawn as paths per point); "
                              "mark size = half the marker size; colours: tab10 palette; "
                              "legend: pgfplots legend")
    if not drawn:
        sys.exit(2)


if __name__ == "__main__":
    main()
__END_OF_PGF_PY__
cat > "$SRC/render.R" <<'__END_OF_RENDER_R__'
# render.R: ggplot2 and base R pages, read from the suite model files.
#
# Rscript render.R TOOL DEVICE SUITE MODELDIR TARGET NOTDRAWN [SIZES]
#   TOOL     ggplot2 | base-r
#   DEVICE   cairo_pdf | pdf | pdf-dingbats | postscript | svg | svglite
#   SUITE    sigdigits | styles | scatter | kinds
#   TARGET   the PDF (postscript: TARGET.ps; svg: a directory of pNN.svg)
#   NOTDRAWN file to which pages left out are written: id<TAB>reason
#   SIZES    scales factors "figure=1,plot=1,font=1,marker=1,line=1,tick=1"; with
#            them each page is its own PDF (TARGET.pNNN.pdf) with the panel at a
#            fixed size and the page fitted to the drawing.
#
# Units: ggplot2 point sizes and line widths are in mm; .pt = 72.27 / 25.4 turns
# mm into the "points" of grid, and R draws line width 1 as 1/96 in (0.75 pt).

args <- commandArgs(trailingOnly = TRUE)
TOOL <- args[1]; DEV <- args[2]; SUITE <- args[3]; MODEL <- args[4]
TARGET <- args[5]; NOTDRAWN <- args[6]
SIZES <- if (length(args) >= 7) args[7] else ""

fac <- c(figure = 1, plot = 1, font = 1, marker = 1, line = 1, tick = 1)
if (nzchar(SIZES)) {
  for (kv in strsplit(SIZES, ",")[[1]]) {
    p <- strsplit(kv, "=")[[1]]
    fac[[trimws(p[1])]] <- as.numeric(p[2])
  }
}
SCALED <- nzchar(SIZES)
G <- function(k, v) v * fac[[k]] * fac[["figure"]]
PT <- 72.27 / 25.4
mm_pt <- function(pt) pt / PT                 # point size in mm for a size in pt
lw_pt <- function(pt) pt / 0.75 / PT          # linewidth in mm for a width in pt

W_IN <- 7; H_IN <- 5; PW_IN <- 5; PH_IN <- 3.6
nd_lines <- character(0)
not_drawn <- function(id, why) nd_lines <<- c(nd_lines, paste(id, why, sep = "\t"))

read_kv <- function(path) {
  x <- read.delim(path, header = FALSE, quote = "", stringsAsFactors = FALSE,
                  colClasses = "character", col.names = c("k", "v"))
  setNames(as.list(x$v), x$k)
}
num2 <- function(s) as.numeric(strsplit(s, " ")[[1]])
manifest <- read.delim(file.path(MODEL, "manifest.tsv"), quote = "", stringsAsFactors = FALSE,
                       colClasses = "character")

load_page <- function(n) {
  base <- file.path(MODEL, sprintf("p%02d", as.integer(n)))
  kv <- read_kv(paste0(base, ".kv"))
  ser <- read.delim(paste0(base, ".series.tsv"), quote = "", stringsAsFactors = FALSE,
                    colClasses = "character")
  dfile <- if (!is.null(kv$data)) file.path(MODEL, kv$data) else paste0(base, ".csv")
  d <- read.csv(dfile, stringsAsFactors = FALSE, colClasses = "character")
  for (c in c("x", "y", "z", "size", "open", "high", "low", "close", "err"))
    d[[c]] <- suppressWarnings(as.numeric(d[[c]]))
  list(kv = kv, ser = ser, d = d)
}

# the axes of pdf-habits.sh's tick probes (model.py Ticks), or NULL
tick_spec <- function(kv) {
  if (is.null(kv$xticks)) return(NULL)
  v <- function(s) as.numeric(strsplit(s, "|", fixed = TRUE)[[1]])
  lab <- function(x) sprintf("%.10g", x)
  x <- v(kv$xticks); y <- v(kv$yticks)
  list(x = x, y = y, xl = lab(x), yl = lab(y), marks = kv$tickmarks, rotation = as.numeric(kv$tickrotation),
       width = as.numeric(kv$tickwidth), grid = kv$tickmarks == "grid", bare = kv$tickmarks %in% c("none", "grid"))
}

PCH <- list(circle = c(16, 1, 21), square = c(15, 0, 22), "triangle-up" = c(17, 2, 24),
            "triangle-down" = c(25, 6, 25), diamond = c(18, 5, 23), plus = c(3, 3, 3),
            cross = c(4, 4, 4), star = c(11, 11, 11), asterisk = c(8, 8, 8))
pch_of <- function(marker, fill) {
  p <- PCH[[marker]]
  if (is.null(p)) return(NA)
  if (fill == "open") p[2] else if (fill == "filled-with-edge") p[3] else p[1]
}
MISSING_MARK <- c("pentagon", "hexagon")
LTY <- c(solid = "solid", dashed = "dashed", dotted = "dotted", "dash-dot" = "dotdash")

# ----------------------------------------------------------------- devices
page_files <- character(0)
open_device <- function(n) {
  if (DEV %in% c("svg", "svglite")) {
    f <- file.path(TARGET, sprintf("p%02d.svg", as.integer(n)))
    if (DEV == "svg") svg(f, width = W_IN, height = H_IN) else svglite::svglite(f, width = W_IN, height = H_IN)
  }
}
close_page_device <- function() if (DEV %in% c("svg", "svglite")) dev.off()
open_main <- function() {
  if (SCALED) return(invisible())
  if (DEV == "cairo_pdf") cairo_pdf(TARGET, width = W_IN, height = H_IN, onefile = TRUE)
  else if (DEV == "pdf") pdf(TARGET, width = W_IN, height = H_IN, useDingbats = FALSE)
  else if (DEV == "pdf-dingbats") pdf(TARGET, width = W_IN, height = H_IN, useDingbats = TRUE)
  else if (DEV == "postscript") postscript(paste0(TARGET, ".ps"), width = W_IN, height = H_IN,
                                           horizontal = FALSE, paper = "special", onefile = TRUE)
  else dir.create(TARGET, showWarnings = FALSE, recursive = TRUE)
}

# ================================================================= ggplot2
if (TOOL == "ggplot2") {
  suppressPackageStartupMessages(library(ggplot2))
  HAS_PATTERN <- requireNamespace("ggpattern", quietly = TRUE)
  # a legend inside the panel: ggplot2 3.5.0 replaced the numeric legend.position
  NEW_LEGEND <- utils::packageVersion("ggplot2") >= "3.5.0"
  inside <- function(pos, just, ...) {
    if (NEW_LEGEND) theme(legend.position = "inside", legend.position.inside = pos,
                          legend.justification.inside = just, ...)
    else theme(legend.position = pos, legend.justification = just, ...)
  }
  HAS_HEXBIN <- requireNamespace("hexbin", quietly = TRUE)
  PAL <- c("#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd", "#8c564b", "#e377c2",
           "#7f7f7f", "#bcbd22", "#17becf")

  base_theme <- function() {
    theme_bw(base_size = G("font", 11)) +
      theme(panel.grid = element_blank(),
            plot.title = element_text(hjust = 0.5, size = G("font", 10)),
            axis.ticks.length = unit(G("tick", 2.75), "pt"),
            axis.ticks = element_line(linewidth = lw_pt(G("line", 0.5))),
            panel.border = element_rect(fill = NA, linewidth = lw_pt(G("line", 0.8))),
            legend.key.size = unit(G("font", 12), "pt"))
  }
  lims <- function(kv, p) {
    if (!is.null(kv$xlim)) p <- p + coord_cartesian(xlim = num2(kv$xlim), ylim = if (!is.null(kv$ylim)) num2(kv$ylim), expand = FALSE, clip = "off")
    p
  }
  ser_df <- function(pg, i) {
    s <- pg$ser[i, ]
    pg$d[pg$d$series == s$name, , drop = FALSE]
  }
  is_default <- function(s) !is.null(s$palette) && !is.na(s$palette) && s$palette == "default"
  is_line <- function(s) s$marker == "none" && s$line != "none" && s$kindof != "bar"
  is_bar <- function(s) s$kindof == "bar"
  pts_layer <- function(pg, i, alpha = NULL) {
    s <- pg$ser[i, ]
    df <- ser_df(pg, i)
    df$series <- factor(s$name, levels = pg$ser$name)
    sh <- pch_of(s$marker, s$fill)
    col <- s$color
    a <- if (is.null(alpha)) as.numeric(s$alpha) else alpha
    sz <- mm_pt(G("marker", as.numeric(s$size)))
    if (is_default(s)) {
      # ggplot2's own palette: the colour (fill) mapped to the series, no colours given
      if (sh %in% 21:25) return(geom_point(data = df, aes(x, y, shape = series, fill = series), size = sz,
                                           colour = "black", stroke = lw_pt(G("line", 0.8)), alpha = a))
      return(geom_point(data = df, aes(x, y, shape = series, colour = series), size = sz,
                        stroke = lw_pt(G("line", 1.0)), alpha = a))
    }
    if (sh %in% 21:25) geom_point(data = df, aes(x, y, shape = series), size = sz, fill = col,
                                  colour = "black", stroke = lw_pt(G("line", 0.8)) / 1.0, alpha = a)
    else geom_point(data = df, aes(x, y, shape = series), size = sz, colour = col,
                    stroke = lw_pt(G("line", 1.0)), alpha = a)
  }
  # pdf-habits.sh's line and bar probes: a solid line in data order, bars from 0
  line_bar_layer <- function(pg, i) {
    s <- pg$ser[i, ]
    df <- ser_df(pg, i)
    df$series <- factor(s$name, levels = pg$ser$name)
    if (is_bar(s)) {
      w <- as.numeric(s$size)
      if (is_default(s)) return(geom_rect(data = df, aes(xmin = x - w / 2, xmax = x + w / 2, ymin = 0, ymax = y, fill = series)))
      return(geom_rect(data = df, aes(xmin = x - w / 2, xmax = x + w / 2, ymin = 0, ymax = y), fill = s$color))
    }
    if (is_default(s)) return(geom_path(data = df, aes(x, y, colour = series), linewidth = lw_pt(G("line", as.numeric(s$width)))))
    geom_path(data = df, aes(x, y), colour = s$color, linewidth = lw_pt(G("line", as.numeric(s$width))))
  }
  shapes_of <- function(pg) {
    v <- sapply(seq_len(nrow(pg$ser)), function(i) pch_of(pg$ser$marker[i], pg$ser$fill[i]))
    setNames(v, pg$ser$name)
  }

  scatter_plot <- function(pg) {
    kv <- pg$kv
    lb <- which(sapply(seq_len(nrow(pg$ser)), function(i) is_line(pg$ser[i, ]) || is_bar(pg$ser[i, ])))
    keep <- setdiff(which(!(pg$ser$marker %in% c(MISSING_MARK, "none"))), lb)
    p <- ggplot() + base_theme() + ggtitle(kv$title) + labs(x = "x", y = "y")
    for (i in lb) p <- p + line_bar_layer(pg, i)
    for (i in keep) p <- p + pts_layer(pg, i)
    dflt <- nrow(pg$ser) > 0 && is_default(pg$ser[1, ])
    if (length(keep)) {
      if (dflt) p <- p + scale_shape_manual(values = shapes_of(pg)[keep], name = NULL)
      else p <- p + scale_shape_manual(values = shapes_of(pg)[keep], name = NULL,
                                       guide = guide_legend(override.aes = list(colour = pg$ser$color[keep])))
    }
    xl <- num2(kv$xlim); yl <- num2(kv$ylim)
    if (kv$xscale == "log") p <- p + scale_x_log10(limits = xl, expand = c(0, 0)) else p <- p + scale_x_continuous(limits = xl, expand = c(0, 0))
    if (kv$yscale == "log") p <- p + scale_y_log10(limits = yl, expand = c(0, 0)) else p <- p + scale_y_continuous(limits = yl, expand = c(0, 0))
    p <- p + coord_cartesian(clip = "off")
    tk <- tick_spec(kv)
    if (!is.null(tk)) {
      # pdf-habits.sh's tick probes (model.py Ticks); ggplot2 has no crossing ticks: outward
      p <- suppressMessages(p + scale_x_continuous(limits = xl, expand = c(0, 0), breaks = tk$x, labels = tk$xl) +
                              scale_y_continuous(limits = yl, expand = c(0, 0), breaks = tk$y, labels = tk$yl))
      p <- p + theme(axis.ticks = element_line(linewidth = lw_pt(G("line", tk$width))),
                     axis.ticks.length = unit(if (tk$bare) 0 else if (tk$marks == "in") -2.75 else 2.75, "pt"))
      if (tk$rotation != 0) p <- p + theme(axis.text.x = element_text(angle = tk$rotation))
      if (tk$grid) p <- p + theme(panel.grid.major = element_line(colour = "grey80", linewidth = lw_pt(0.5)))
    }
    if (kv$kind == "scatter") p <- p + inside(c(0.02, 0.98), c(0, 1))
    note <- if (any(pg$ser$marker %in% MISSING_MARK)) "no pentagon or hexagon shape in ggplot2: those series left out" else ""
    list(p, note)
  }

  styles_plot <- function(pg) {
    kv <- pg$kv; k <- kv$kind; v <- kv$variant; d <- pg$d; S <- pg$ser
    note <- ""
    p <- ggplot() + base_theme() + ggtitle(kv$title)
    xl <- if (!is.null(kv$xlim)) num2(kv$xlim) else NULL
    yl <- if (!is.null(kv$ylim)) num2(kv$ylim) else NULL
    cats <- if (!is.null(kv$cats)) strsplit(kv$cats, "|", fixed = TRUE)[[1]] else NULL
    cols <- setNames(S$color, S$name)
    if (k == "markers") {
      keep <- which(!(S$marker %in% MISSING_MARK))
      for (i in keep) p <- p + pts_layer(pg, i)
      p <- p + scale_shape_manual(values = shapes_of(pg)[keep], guide = "none") +
        scale_y_continuous(breaks = 11:1, labels = S$name, limits = yl, expand = c(0, 0)) +
        scale_x_continuous(limits = xl, expand = c(0, 0))
      if (length(keep) < nrow(S)) note <- "no pentagon or hexagon shape in ggplot2: those rows left empty"
      return(list(p, note))
    }
    if (k %in% c("lines", "step")) {
      d$series <- factor(d$series, levels = S$name)
      lw <- lw_pt(G("line", as.numeric(S$width[1])))
      if (k == "lines") {
        p <- p + geom_line(data = d, aes(x, y, colour = series, linetype = series), linewidth = lw) +
          scale_linetype_manual(values = LTY[S$line], name = NULL)
        if (S$marker[1] != "none") p <- p + geom_point(data = d, aes(x, y, colour = series), size = mm_pt(G("marker", 4)))
      } else {
        for (i in seq_len(nrow(S))) {
          dir <- c(pre = "vh", mid = "mid", post = "hv")[[S$where[i]]]
          p <- p + geom_step(data = d[d$series == S$name[i], ], aes(x, y, colour = series), direction = dir, linewidth = lw)
        }
      }
      p <- p + scale_colour_manual(values = cols, name = NULL) +
        scale_x_continuous(limits = xl, expand = c(0, 0)) + scale_y_continuous(limits = yl, expand = c(0, 0)) +
        inside(c(0.98, 0.98), c(1, 1))
      return(list(p, note))
    }
    if (k == "bars") return(list(bars_plot(pg, p, cats, xl, yl), note))
    if (k == "axis") return(axis_plot(pg, p, cats, xl, yl))
    if (k == "legend") {
      d$series <- factor(d$series, levels = S$name)
      ln <- d[d$series %in% S$name[S$kindof == ""], ]
      p <- p + geom_rect(data = d[d$series == "bars", ], aes(xmin = x - 0.25, xmax = x + 0.25, ymin = low, ymax = y, fill = series)) +
        geom_ribbon(data = d[d$series == "area", ], aes(x = x, ymin = low, ymax = y, fill = series), alpha = 0.3) +
        geom_line(data = ln[ln$series != "triangles only", ], aes(x, y, colour = series, linetype = series), linewidth = lw_pt(G("line", 1.5))) +
        geom_point(data = ln, aes(x, y, colour = series, shape = series), size = mm_pt(G("marker", 6))) +
        scale_colour_manual(values = cols, name = NULL) + scale_fill_manual(values = cols, name = NULL) +
        scale_linetype_manual(values = c("line + circle" = "solid", "dashed + square" = "dashed", "triangles only" = "blank"), name = NULL) +
        scale_shape_manual(values = c("line + circle" = 16, "dashed + square" = 15, "triangles only" = 17), name = NULL) +
        scale_x_continuous(limits = xl, expand = c(0, 0)) + scale_y_continuous(limits = yl, expand = c(0, 0))
      pos <- switch(v,
        inside = inside(c(0.02, 0.98), c(0, 1)),
        outside = theme(legend.position = "right"),
        below = theme(legend.position = "bottom"),
        topright = inside(c(0.98, 0.98), c(1, 1)),
        frameless = inside(c(0.02, 0.98), c(0, 1), legend.background = element_blank()),
        columns = inside(c(0.5, 0.98), c(0.5, 1)))
      p <- p + pos
      if (v != "frameless") p <- p + theme(legend.background = element_rect(colour = "grey50"))
      if (v %in% c("below", "columns")) p <- p + guides(colour = guide_legend(ncol = 3), fill = guide_legend(ncol = 3))
      return(list(p, note))
    }
    if (k == "special") return(special_plot(pg, p, cats, xl, yl))
    if (k == "subplots") {
      d$panel <- factor(d$series, levels = S$name)
      p <- p + geom_line(data = d, aes(x, y, colour = panel), linewidth = lw_pt(G("line", 1.0))) +
        geom_point(data = d[d$panel %in% S$name[S$marker != "none"], ], aes(x, y, colour = panel), size = mm_pt(G("marker", 3))) +
        facet_wrap(~panel, ncol = 2) + scale_colour_manual(values = cols, guide = "none") +
        coord_cartesian(xlim = xl, ylim = yl, expand = FALSE) +
        theme(strip.background = element_blank(), strip.text = element_text(hjust = 0, face = "bold"))
      return(list(p, "panel letters as facet strips"))
    }
    list(NULL, "unknown page kind")
  }

  bars_plot <- function(pg, p, cats, xl, yl) {
    v <- pg$kv$variant; d <- pg$d; S <- pg$ser
    cols <- setNames(S$color, S$name)
    d$series <- factor(d$series, levels = S$name)
    xs <- scale_x_continuous(breaks = seq_along(cats) - 1, labels = cats, limits = c(-0.6, length(cats) - 0.4), expand = c(0, 0))
    ys <- scale_y_continuous(limits = yl, expand = c(0, 0))
    hor <- v %in% c("horizontal", "diverging")
    if (v %in% c("vertical", "horizontal", "diverging", "rounded", "errcaps", "errnocaps")) {
      d$low <- 0
    }
    if (v == "grouped") d$w <- 0.4 else d$w <- 0.8
    if (is.na(d$low[1])) d$low <- 0
    d$low[is.na(d$low)] <- 0
    if (v == "rounded") {
      for (i in seq_len(nrow(d))) {
        p <- p + annotation_custom(grid::roundrectGrob(r = unit(0.15, "snpc"), gp = grid::gpar(fill = S$color[1], col = NA)),
                                   xmin = d$x[i] - 0.35, xmax = d$x[i] + 0.35, ymin = 0, ymax = d$y[i])
      }
      return(p + geom_blank(data = d, aes(x, y)) + xs + ys)
    }
    if (v == "patterns") {
      if (!HAS_PATTERN) stop("ggpattern not installed")
      pat <- c("///" = "stripe", ".." = "circle", "xx" = "crosshatch", "\\\\" = "stripe", "++" = "crosshatch")
      ang <- c("///" = 45, ".." = 0, "xx" = 45, "\\\\" = -45, "++" = 0)
      d$pat <- pat[S$hatch[match(d$series, S$name)]]
      d$ang <- ang[S$hatch[match(d$series, S$name)]]
      return(p + ggpattern::geom_rect_pattern(data = d, aes(xmin = x - 0.4, xmax = x + 0.4, ymin = 0, ymax = y,
                                                             pattern = series, pattern_angle = series),
                                              fill = "white", colour = PAL[1], pattern_colour = PAL[1], pattern_fill = PAL[1]) +
               ggpattern::scale_pattern_manual(values = setNames(d$pat, d$series), name = NULL) +
               ggpattern::scale_pattern_angle_manual(values = setNames(d$ang, d$series), name = NULL) + xs + ys)
    }
    if (hor) {
      p <- p + geom_rect(data = d, aes(ymin = x - 0.4, ymax = x + 0.4, xmin = 0, xmax = y, fill = series)) +
        scale_y_continuous(breaks = seq_along(cats) - 1, labels = cats, limits = c(-0.6, length(cats) - 0.4), expand = c(0, 0)) +
        scale_x_continuous(limits = xl, expand = c(0, 0)) + scale_fill_manual(values = cols, name = NULL)
      if (v == "diverging") p <- p + geom_vline(xintercept = 0, linewidth = lw_pt(G("line", 0.8)))
      else p <- p + theme(legend.position = "none")
      return(p)
    }
    p <- p + geom_rect(data = d, aes(xmin = x - w / 2, xmax = x + w / 2, ymin = low, ymax = y, fill = series)) +
      scale_fill_manual(values = cols, name = NULL) + xs + ys
    if (v %in% c("errcaps", "errnocaps")) {
      p <- p + geom_errorbar(data = d, aes(x = x, ymin = y - err, ymax = y + err), width = if (v == "errcaps") 0.25 else 0,
                             linewidth = lw_pt(G("line", 1.0)))
    }
    if (v %in% c("vertical", "floating", "errcaps", "errnocaps")) p <- p + theme(legend.position = "none")
    p
  }

  axis_plot <- function(pg, p, cats, xl, yl) {
    kv <- pg$kv; v <- kv$variant; d <- pg$d; S <- pg$ser
    note <- ""
    d1 <- d[d$series == S$name[1], ]
    pt <- function(df, col = S$color[1], sh = 16) geom_point(data = df, aes(x, y), colour = col, shape = sh, size = mm_pt(G("marker", 6)))
    xs <- scale_x_continuous(limits = xl, expand = c(0, 0))
    ys <- scale_y_continuous(limits = yl, expand = c(0, 0))
    mir <- function(p) p + scale_x_continuous(limits = xl, expand = c(0, 0), sec.axis = dup_axis(labels = NULL, name = NULL)) +
      scale_y_continuous(limits = yl, expand = c(0, 0), sec.axis = dup_axis(labels = NULL, name = NULL))
    if (v == "linear") p <- p + pt(d1) + xs + ys
    else if (v == "log") p <- p + pt(d1) + scale_x_log10(limits = xl, expand = c(0, 0)) + scale_y_log10(limits = yl, expand = c(0, 0))
    else if (v == "reversed") p <- p + pt(d1) + scale_x_reverse(limits = sort(xl, decreasing = TRUE), expand = c(0, 0)) +
      scale_y_reverse(limits = sort(yl, decreasing = TRUE), expand = c(0, 0))
    else if (v == "date") {
      t0 <- as.POSIXct("2026-01-01 00:00", tz = "UTC")
      d1$t <- t0 + d1$x * 3600
      p <- p + geom_point(data = d1, aes(t, y), colour = S$color[1], size = mm_pt(G("marker", 6))) +
        scale_x_datetime(limits = t0 + xl * 3600, expand = c(0, 0), date_labels = "%Y-%m-%d\n%H:%M") + ys
    } else if (v == "category") {
      d1$c <- factor(d1$label, levels = cats)
      p <- p + geom_point(data = d1, aes(c, y), colour = S$color[1], size = mm_pt(G("marker", 6))) + ys
    } else if (v == "ticks-in") {
      p <- mir(p + pt(d1)) + theme(axis.ticks.length = unit(-G("tick", 2.75), "pt"))
    } else if (v == "ticks-out") {
      p <- mir(p + pt(d1))
    } else if (v == "ticks-inout") {
      # ggplot2 draws ticks on one side: the inner half is added as segments
      len <- G("tick", 2.75) / 72 / (PW_IN * fac[["plot"]] * fac[["figure"]]) * diff(xl)
      leny <- G("tick", 2.75) / 72 / (PH_IN * fac[["plot"]] * fac[["figure"]]) * diff(yl)
      bx <- scales::extended_breaks()(xl); bx <- bx[bx >= xl[1] & bx <= xl[2]]
      by <- scales::extended_breaks()(yl); by <- by[by >= yl[1] & by <= yl[2]]
      p <- mir(p + pt(d1)) +
        annotate("segment", x = bx, xend = bx, y = yl[1], yend = yl[1] + leny, linewidth = lw_pt(G("line", 0.5))) +
        annotate("segment", y = by, yend = by, x = xl[1], xend = xl[1] + len, linewidth = lw_pt(G("line", 0.5)))
      note <- "ticks outside by the theme, inner halves drawn as segments"
    } else if (v == "ticks-none") {
      p <- p + pt(d1) + xs + ys + theme(axis.ticks = element_blank())
      note <- "no tick marks: the labels stand for the ticks"
    } else if (v == "grid-ticks") {
      p <- p + pt(d1) + xs + ys + theme(axis.ticks = element_blank(),
                                         panel.grid.major = element_line(colour = "grey60", linewidth = lw_pt(G("line", 0.8))))
      note <- "no tick marks, major grid lines through the plot"
    } else if (v == "twin") {
      d2 <- d[d$series == S$name[2], ]
      d2$y <- d2$y / 100
      p <- p + pt(d1) + pt(d2, S$color[2], 15) + xs +
        scale_y_continuous(limits = yl, expand = c(0, 0), name = "left scale", sec.axis = sec_axis(~ . * 100, name = "right scale"))
    } else if (v == "top") {
      p <- p + pt(d1) + scale_x_continuous(limits = xl, expand = c(0, 0), name = "inch", sec.axis = sec_axis(~ . * 2.54, name = "cm")) + ys
    } else if (startsWith(v, "labels-")) {
      lab <- sub("labels-", "", v)
      f <- switch(lab,
        units = scales::label_number(suffix = " ms"),
        si = scales::label_number(scale_cut = scales::cut_si("Hz")),
        pow10 = function(b) format(b / 1e-6, trim = TRUE),
        percent = scales::label_percent(),
        thousands = scales::label_comma(),
        rotated = waiver())
      p <- p + pt(d1) + scale_x_continuous(limits = xl, expand = c(0, 0), labels = f) +
        scale_y_continuous(limits = yl, expand = c(0, 0), labels = f)
      if (lab == "pow10") p <- p + labs(x = expression(x ~ (10^-6)), y = expression(y ~ (10^-6)))
      if (lab == "rotated") p <- p + theme(axis.text.x = element_text(angle = 45, hjust = 1), axis.text.y = element_text(angle = 90, hjust = 0.5))
    }
    list(p, note)
  }

  special_plot <- function(pg, p, cats, xl, yl) {
    v <- pg$kv$variant; d <- pg$d; S <- pg$ser
    if (v == "heat-vector") return(list(p + geom_tile(data = d, aes(x, y, fill = z)) + scale_fill_viridis_c(name = "value") +
                                          coord_cartesian(xlim = xl, ylim = yl, expand = FALSE), "geom_tile"))
    if (v == "heat-image") return(list(p + geom_raster(data = d, aes(x, y, fill = z)) + scale_fill_viridis_c(option = "magma", name = "value") +
                                         coord_cartesian(xlim = xl, ylim = yl, expand = FALSE), "geom_raster (an image)"))
    if (v == "contour") return(list(p + geom_contour_filled(data = d, aes(x, y, z = z), bins = 8) +
                                      coord_cartesian(xlim = xl, ylim = yl, expand = FALSE), ""))
    if (v == "area") {
      d$series <- factor(d$series, levels = S$name)
      return(list(p + geom_ribbon(data = d, aes(x = x, ymin = low, ymax = y, fill = series)) +
                    scale_fill_manual(values = setNames(S$color, S$name), name = NULL) +
                    coord_cartesian(xlim = xl, ylim = yl, expand = FALSE), ""))
    }
    if (v %in% c("box", "violin")) {
      d$g <- factor(d$series, levels = S$name)
      g <- if (v == "box") geom_boxplot(data = d, aes(g, y)) else geom_violin(data = d, aes(g, y), draw_quantiles = 0.5)
      return(list(p + g + labs(x = NULL), ""))
    }
    if (v == "pie") {
      d$label <- factor(d$label, levels = d$label)
      return(list(p + geom_col(data = d, aes(x = 1, y = y, fill = label), width = 1, colour = "white") +
                    coord_polar(theta = "y", start = 0, direction = -1) + theme_void() + ggtitle(pg$kv$title) +
                    scale_fill_manual(values = PAL[1:5], name = NULL), "coord_polar"))
    }
    list(NULL, "unknown")
  }

  kinds_plot <- function(pg) {
    kv <- pg$kv; k <- kv$variant; d <- pg$d; S <- pg$ser
    p <- ggplot() + base_theme() + ggtitle(kv$title)
    note <- ""
    cols <- setNames(S$color, S$name)
    d$series <- factor(d$series, levels = S$name)
    xl <- if (!is.null(kv$xlim)) num2(kv$xlim) else NULL
    yl <- if (!is.null(kv$ylim)) num2(kv$ylim) else NULL
    ptl <- geom_point(data = d, aes(x, y, colour = series, shape = series), size = mm_pt(G("marker", 5)))
    shp <- scale_shape_manual(values = setNames(c(16, 15, 17, 25, 18, 3, 4, 11, 8)[seq_len(nrow(S))], S$name), name = NULL)
    cl <- scale_colour_manual(values = cols, name = NULL)
    if (k %in% c("symlog", "logit", "probit", "sqrt", "reciprocal")) {
      tr <- switch(k, symlog = scales::pseudo_log_trans(sigma = 1), logit = scales::logit_trans(),
                   probit = scales::probit_trans(), sqrt = scales::sqrt_trans(), reciprocal = "log10")
      p <- p + ptl + shp + cl + scale_y_continuous(trans = tr, limits = yl, expand = c(0, 0))
      # 1/x decreases, so its limits go high to low, as for a reversed axis
      if (k == "reciprocal") p <- p + scale_x_continuous(trans = scales::reciprocal_trans(), limits = sort(xl, decreasing = TRUE), expand = c(0, 0), name = "T (K)")
      else p <- p + scale_x_continuous(limits = xl, expand = c(0, 0))
      p <- p + coord_cartesian(clip = "off")
      if (k == "symlog") note <- "symlog drawn on a pseudo-log axis (asinh-like)"
      return(list(p, note))
    }
    if (k == "polar") {
      rose <- d[d$series == "rose", ]
      rose <- rbind(rose, rose[1, ])
      p <- p + geom_path(data = rose, aes(x, y, colour = series)) + ptl + shp + cl +
        coord_polar(theta = "x", start = pi / 2, direction = -1, clip = "off") +
        scale_x_continuous(limits = c(0, 360), breaks = seq(0, 315, 45)) + scale_y_continuous(limits = c(0, 10))
      return(list(p, "coord_polar: 0 degrees at the right, counter-clockwise"))
    }
    if (k == "radar") {
      lv <- unique(d$label)
      d$a <- match(d$label, lv)
      dd <- do.call(rbind, lapply(split(d, d$series), function(s) rbind(s, s[1, ])))
      p <- p + geom_path(data = dd, aes(a, y, colour = series)) + geom_point(data = d, aes(a, y, colour = series)) + cl +
        coord_polar(start = -pi / length(lv) * 0) + scale_x_continuous(breaks = seq_along(lv), labels = lv, limits = c(0.5, length(lv) + 0.5)) +
        scale_y_continuous(limits = c(0, 100))
      return(list(p, "coord_polar, axes clockwise from the top"))
    }
    if (k == "ridgeline") {
      peak <- max(d$y)
      d$i <- as.integer(d$series) - 1
      p <- p + geom_ribbon(data = d, aes(x = x, ymin = i, ymax = i + y / peak * 1.6, fill = series, group = series), colour = "black", alpha = 0.6) +
        scale_fill_manual(values = cols, guide = "none") + scale_y_continuous(breaks = seq_len(nrow(S)) - 1, labels = S$name)
      return(list(p, sprintf("ridge height = density / %g x 1.6 baselines", peak)))
    }
    if (k %in% c("marimekko", "variable-width")) {
      cols_lab <- unique(d$label)
      w <- sapply(cols_lab, function(l) d$size[d$label == l][1])
      left <- c(0, cumsum(w))[seq_along(w)]
      d$xmin <- left[match(d$label, cols_lab)]
      d$xmax <- d$xmin + d$size
      if (k == "marimekko") {
        d$ymax <- ave(d$y, d$label, FUN = cumsum)
        d$ymin <- d$ymax - d$y
      } else { d$ymin <- 0; d$ymax <- d$y }
      p <- p + geom_rect(data = d, aes(xmin = xmin, xmax = xmax, ymin = ymin, ymax = ymax, fill = series), colour = "white") +
        scale_fill_manual(values = cols, name = NULL) +
        scale_x_continuous(breaks = left + w / 2, labels = cols_lab, expand = c(0, 0))
      return(list(p, ""))
    }
    if (k == "bubble") {
      dd <- d[d$series != "anchor", ]
      p <- p + geom_point(data = dd, aes(x, y, size = size, fill = series), shape = 21, alpha = 0.6) +
        geom_point(data = d[d$series == "anchor", ], aes(x, y), size = 0.5) +
        scale_size_area(max_size = mm_pt(G("marker", 40)), breaks = c(10, 100, 1000, 10000), name = "size") +
        scale_fill_manual(values = cols, name = NULL) + coord_cartesian(xlim = xl, ylim = yl, expand = FALSE, clip = "off")
      return(list(p, "scale_size_area: area proportional to size"))
    }
    if (k %in% c("candlestick", "ohlc")) {
      d$up <- d$close >= d$open
      p <- p + geom_segment(data = d, aes(x = x, xend = x, y = low, yend = high, colour = up))
      if (k == "candlestick") p <- p + geom_rect(data = d, aes(xmin = x - 0.3, xmax = x + 0.3, ymin = pmin(open, close), ymax = pmax(open, close) + (open == close) * 1e-9 * abs(open), fill = up), colour = "black")
      else p <- p + geom_segment(data = d, aes(x = x - 0.3, xend = x, y = open, yend = open, colour = up)) +
        geom_segment(data = d, aes(x = x, xend = x + 0.3, y = close, yend = close, colour = up))
      p <- p + scale_colour_manual(values = c("TRUE" = "#2ca02c", "FALSE" = "#d62728"), guide = "none") +
        scale_fill_manual(values = c("TRUE" = "#2ca02c", "FALSE" = "#d62728"), guide = "none") +
        scale_x_continuous(breaks = d$x[seq(1, nrow(d), 4)], labels = d$label[seq(1, nrow(d), 4)])
      return(list(p, ""))
    }
    if (k == "waterfall") {
      ord <- d[order(as.numeric(d$extra)), ]      # file order: extra holds the row number
      run <- 0; rows <- list()
      for (i in seq_len(nrow(ord))) {
        if (ord$series[i] == "total") { lo <- 0; hi <- ord$y[i]; run <- hi }
        else { lo <- run; hi <- run + ord$y[i]; run <- hi }
        rows[[i]] <- data.frame(i = i, lo = min(lo, hi), hi = max(lo, hi), kind = ifelse(ord$series[i] == "total", "total", ifelse(ord$y[i] >= 0, "up", "down")))
      }
      w <- do.call(rbind, rows)
      p <- p + geom_rect(data = w, aes(xmin = i - 0.35, xmax = i + 0.35, ymin = lo, ymax = hi, fill = kind), colour = "black") +
        scale_fill_manual(values = c(total = "grey50", up = "#2ca02c", down = "#d62728"), guide = "none") +
        scale_x_continuous(breaks = w$i, labels = as.character(ord$label))
      return(list(p, "rows read in file order"))
    }
    if (k == "parallel") {
      ax <- unique(d$label)
      lo <- tapply(d$y, d$label, min)[ax]; hi <- tapply(d$y, d$label, max)[ax]
      d$a <- match(d$label, ax) - 1
      d$yn <- (d$y - lo[d$label]) / ifelse(hi[d$label] - lo[d$label] == 0, 1, hi[d$label] - lo[d$label])
      p <- p + geom_vline(xintercept = seq_along(ax) - 1) + geom_line(data = d, aes(a, yn, colour = series)) + cl +
        annotate("text", x = seq_along(ax) - 1, y = -0.05, label = format(lo), size = mm_pt(G("font", 8))) +
        annotate("text", x = seq_along(ax) - 1, y = 1.05, label = format(hi), size = mm_pt(G("font", 8))) +
        scale_x_continuous(breaks = seq_along(ax) - 1, labels = ax) + scale_y_continuous(breaks = NULL, name = NULL)
      return(list(p, "each axis scaled to its own min..max"))
    }
    if (k %in% c("slope", "dumbbell")) {
      if (k == "slope") p <- p + geom_line(data = d, aes(x, y, colour = series)) + geom_point(data = d, aes(x, y, colour = series)) + cl +
        scale_x_continuous(breaks = c(0, 1), labels = unique(d$label))
      else p <- p + geom_line(data = d, aes(x, y, group = series), colour = "grey60", linewidth = lw_pt(G("line", 2))) +
        geom_point(data = d, aes(x, y, colour = label), size = mm_pt(G("marker", 7))) +
        scale_colour_manual(values = c(low = PAL[1], high = PAL[4]), name = NULL) +
        scale_y_reverse(breaks = unique(d$y), labels = S$name)
      return(list(p, ""))
    }
    if (k == "hexbin") {
      dd <- d[d$series != "anchor", ]
      if (HAS_HEXBIN) { p <- p + geom_hex(data = dd, aes(x, y), bins = 20); note <- "geom_hex" }
      else { p <- p + geom_bin2d(data = dd, aes(x, y), bins = 20); note <- "rectangular bins: the R package hexbin is missing" }
      p <- p + geom_point(data = d[d$series == "anchor", ], aes(x, y)) + scale_fill_viridis_c(name = "count") +
        coord_cartesian(xlim = xl, ylim = yl, expand = FALSE)
      return(list(p, note))
    }
    if (k == "ternary") {
      tx <- function(a, b, c) b + c / 2; ty <- function(a, b, c) c * sqrt(3) / 2
      tri <- data.frame(x = c(0, 1, 0.5, 0), y = c(0, 0, sqrt(3) / 2, 0))
      p <- ggplot() + theme_void(base_size = G("font", 11)) + ggtitle(kv$title) + theme(plot.title = element_text(hjust = 0.5)) +
        geom_path(data = tri, aes(x, y))
      for (t in c(0.2, 0.4, 0.6, 0.8)) {
        g <- data.frame(x = c(tx(1 - t, t, 0), tx(0, t, 1 - t)), y = c(ty(1 - t, t, 0), ty(0, t, 1 - t)))
        g2 <- data.frame(x = c(tx(1 - t, 0, t), tx(0, 1 - t, t)), y = c(ty(1 - t, 0, t), ty(0, 1 - t, t)))
        g3 <- data.frame(x = c(tx(t, 1 - t, 0), tx(t, 0, 1 - t)), y = c(ty(t, 1 - t, 0), ty(t, 0, 1 - t)))
        p <- p + geom_path(data = g, aes(x, y), colour = "grey80") + geom_path(data = g2, aes(x, y), colour = "grey80") +
          geom_path(data = g3, aes(x, y), colour = "grey80") +
          annotate("text", x = tx(1 - t, t, 0), y = -0.04, label = t, size = mm_pt(G("font", 8))) +
          annotate("text", x = tx(0, 1 - t, t) + 0.04, y = ty(0, 1 - t, t), label = t, size = mm_pt(G("font", 8))) +
          annotate("text", x = tx(t, 0, 1 - t) - 0.04, y = ty(t, 0, 1 - t), label = t, size = mm_pt(G("font", 8)))
      }
      d$px <- tx(d$x, d$y, d$z); d$py <- ty(d$x, d$y, d$z)
      p <- p + annotate("text", x = c(-0.03, 1.03, 0.5, 0.5, 0.8, 0.2), y = c(-0.03, -0.03, sqrt(3) / 2 + 0.04, -0.1, sqrt(3) / 4 + 0.05, sqrt(3) / 4 + 0.05),
                        label = c("a", "b", "c", "b", "c", "a"), fontface = c(2, 2, 2, 1, 1, 1)) +
        geom_point(data = d, aes(px, py, colour = series, shape = series), size = mm_pt(G("marker", 5))) + cl + shp +
        coord_equal(clip = "off")
      return(list(p, "triangle drawn by hand: a at bottom left, b at bottom right, c at the top"))
    }
    list(NULL, "unknown kind")
  }

  draw_page <- function(pg) {
    s <- pg$kv$kind
    r <- if (SUITE %in% c("sigdigits", "scatter")) scatter_plot(pg) else if (SUITE == "styles") styles_plot(pg) else kinds_plot(pg)
    r
  }
}

# ================================================================= base R
if (TOOL == "base-r") {
  draw_page <- function(pg) {
    kv <- pg$kv; S <- pg$ser; d <- pg$d
    xl <- num2(kv$xlim); yl <- num2(kv$ylim)
    lg <- paste0(if (kv$xscale == "log") "x" else "", if (kv$yscale == "log") "y" else "")
    sig <- SUITE == "sigdigits"
    function() {
      op <- par(mar = c(4, 4.5, 2.5, if (sig) 9 else 1), xaxs = "i", yaxs = "i", cex = fac[["font"]] * fac[["figure"]])
      tk <- tick_spec(kv)
      plot(NA, xlim = xl, ylim = yl, log = lg, xlab = "x", ylab = "y", main = kv$title, cex.main = 1,
           xaxt = if (is.null(tk)) "s" else "n", yaxt = if (is.null(tk)) "s" else "n")
      if (!is.null(tk)) {
        # pdf-habits.sh's tick probes: tcl = 0 for no tick marks (strokes of no
        # length); no crossing ticks: outward; labels at 45 degrees by text()
        tcl <- if (tk$bare) 0 else if (tk$marks == "in") 0.5 else -0.5
        if (tk$grid) abline(v = tk$x, h = tk$y, col = "grey80", lwd = 0.5 / 0.75)
        lwd <- G("line", tk$width) / 0.75
        axis(1, at = tk$x, labels = if (tk$rotation == 45) FALSE else tk$xl, tcl = tcl, lwd = 0, lwd.ticks = lwd,
             las = if (tk$rotation == 90) 2 else 0)
        if (tk$rotation == 45) text(tk$x, par("usr")[3] - 0.04 * diff(par("usr")[3:4]), tk$xl, srt = 45, adj = 1, xpd = TRUE)
        axis(2, at = tk$y, labels = tk$yl, tcl = tcl, lwd = 0, lwd.ticks = lwd)
      }
      # (TP_PALETTE=default: base R's own palette(), series i in colour i)
      dflt <- !is.null(S$palette) && any(!is.na(S$palette) & S$palette == "default")
      if (dflt) S$color <- palette()[(seq_len(nrow(S)) - 1) %% length(palette()) + 1]
      # pdf-habits.sh's line and bar probes: lines() in data order, rect() bars from 0
      for (i in seq_len(nrow(S))) {
        df <- d[d$series == S$name[i], ]
        if (S$kindof[i] == "bar") {
          w <- as.numeric(S$size[i])
          rect(df$x - w / 2, 0, df$x + w / 2, df$y, col = S$color[i], border = NA)
        } else if (S$marker[i] == "none" && S$line[i] != "none") {
          lines(df$x, df$y, col = S$color[i], lwd = G("line", as.numeric(S$width[i])) / 0.75, lty = "solid")
        }
      }
      keep <- which(!(S$marker %in% c(MISSING_MARK, "none")) & S$kindof != "bar")
      for (i in keep) {
        df <- d[d$series == S$name[i], ]
        sh <- pch_of(S$marker[i], S$fill[i])
        col <- adjustcolor(S$color[i], alpha.f = as.numeric(S$alpha[i]))
        points(df$x, df$y, pch = sh, col = if (sh %in% 21:25) "black" else col, bg = col,
               cex = G("marker", as.numeric(S$size[i])) / 5.4 / (fac[["font"]] * fac[["figure"]]), xpd = TRUE,
               lwd = G("line", 1))
      }
      if (sig) legend(par("usr")[2], par("usr")[4], legend = S$name[keep], xpd = TRUE, bty = "n",
                      x.intersp = 0.8, pch = sapply(keep, function(i) pch_of(S$marker[i], S$fill[i])),
                      col = ifelse(sapply(keep, function(i) pch_of(S$marker[i], S$fill[i])) %in% 21:25, "black", S$color[keep]),
                      pt.bg = S$color[keep], inset = c(-0.02, 0))
      else legend("topleft", legend = S$name, pch = pch_of(S$marker[1], S$fill[1]), col = S$color, bg = "white")
      if (sig && length(keep) < nrow(S)) {
        lb <- setdiff(seq_len(nrow(S)), c(keep, which(S$marker %in% MISSING_MARK)))
        if (length(lb)) legend(par("usr")[2], par("usr")[3] + 0.3 * diff(par("usr")[3:4]), legend = S$name[lb],
                               xpd = TRUE, bty = "n", col = S$color[lb], lty = ifelse(S$kindof[lb] == "bar", 0, 1),
                               fill = ifelse(S$kindof[lb] == "bar", S$color[lb], NA), border = NA)
      }
      par(op)
    }
  }
}

# ================================================================= main loop
open_main()
for (r in seq_len(nrow(manifest))) {
  n <- manifest$n[r]; id <- manifest$id[r]
  pg <- tryCatch(load_page(n), error = function(e) { not_drawn(id, conditionMessage(e)); NULL })
  if (is.null(pg)) next
  res <- tryCatch(draw_page(pg), error = function(e) { not_drawn(id, gsub("[\t\n]", " ", conditionMessage(e))); NULL })
  if (is.null(res)) next
  if (SCALED) {
    f <- sprintf("%s.p%03d.pdf", TARGET, as.integer(n))
  }
  ok <- tryCatch({
    if (TOOL == "ggplot2") {
      p <- res[[1]]
      if (is.null(p)) stop(res[[2]])
      if (SCALED) {
        g <- ggplotGrob(p)
        panels <- grep("^panel", g$layout$name)
        pc <- unique(g$layout$l[panels]); pr <- unique(g$layout$t[panels])
        g$widths[pc] <- unit(G("plot", PW_IN) / length(pc), "in")
        g$heights[pr] <- unit(G("plot", PH_IN) / length(pr), "in")
        cairo_pdf(f, width = 1, height = 1)
        w <- grid::convertWidth(sum(g$widths), "in", valueOnly = TRUE)
        h <- grid::convertHeight(sum(g$heights), "in", valueOnly = TRUE)
        dev.off()
        cairo_pdf(f, width = w + 0.2, height = h + 0.2)
        grid::grid.draw(g)
        dev.off()
      } else {
        open_device(n)
        print(p)
        close_page_device()
      }
    } else {
      if (SCALED) cairo_pdf(f, width = W_IN * fac[["plot"]] * fac[["figure"]], height = H_IN * fac[["plot"]] * fac[["figure"]])
      open_device(n)
      res()
      close_page_device()
      if (SCALED) dev.off()
    }
    TRUE
  }, error = function(e) { not_drawn(id, gsub("[\t\n]", " ", conditionMessage(e))); FALSE })
  if (ok && TOOL == "ggplot2" && nzchar(res[[2]])) cat(sprintf("note\t%s\t%s\n", id, res[[2]]))
}
if (!SCALED && !(DEV %in% c("svg", "svglite"))) invisible(dev.off())
writeLines(nd_lines, NOTDRAWN)
__END_OF_RENDER_R__
cat > "$SRC/gnuplot_gen.py" <<'__END_OF_GNUPLOT_GEN_PY__'
"""gnuplot_gen.py: gnuplot pages for every suite, written from the suite model
and run by gnuplot (5.2 or later).

usage: gnuplot_gen.py --out OUT --build BUILD --csv SIG --kinds K --suite S --term T
                      [--sizes k=v,...] [--target PDF]

terms: pdfcairo, postscript (then Ghostscript), svg (one file per page), tikz and
cairolatex (one LaTeX run per page).  Not drawn: the hexbin graph (gnuplot has
no hexagonal bins).  No star or hexagon point type: those series are left out.
filled-with-edge markers are a filled point with an open black point on top;
rounded bars are polygons; symlog is drawn on an asinh axis.
"""
import argparse
import json
import math
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import model  # noqa: E402
import util   # noqa: E402

PT = {"plus": (1, 1), "cross": (2, 2), "asterisk": (3, 3), "square": (5, 4), "circle": (7, 6),
      "triangle-up": (9, 8), "triangle-down": (11, 10), "diamond": (13, 12), "pentagon": (15, 14)}
DT = {"solid": 1, "dashed": 2, "dotted": 3, "dash-dot": 4}
PS_PT = 6.0          # gnuplot pointsize 1 is drawn about 6 pt across (pdfcairo)


class Sizes:
    def __init__(self, text=""):
        self.f = {k: 1.0 for k in ("figure", "plot", "font", "marker", "line", "tick")}
        for part in (text or "").split(","):
            if "=" in part:
                k, v = part.split("=")
                self.f[k.strip()] = float(v)
        self.scaled = bool(text)

    def g(self, k, v):
        return v * self.f[k] * self.f["figure"]


def n(v):
    return model.num(v)


def q(s):
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def colour(s, alpha=None):
    if model.default_palette(s) and "_lt" in s:
        return str(s["_lt"])          # (lc N: gnuplot's own colour of line type N)
    a = s.get("alpha", 1.0) if alpha is None else alpha
    if a != 1.0:
        return f'rgb "#{round((1 - a) * 255):02X}{s["color"][1:]}"'
    return f'rgb "{s["color"]}"'


class Script:
    def __init__(self, sz):
        self.sz = sz
        self.blocks = []
        self.lines = []
        self.k = 0

    def data(self, rows):
        """A datablock; rows are lists of values."""
        self.k += 1
        name = f"$d{self.k}"
        self.blocks.append(f"{name} << EOD\n" + "\n".join(" ".join(
            (n(v) if isinstance(v, float) else (q(v) if isinstance(v, str) and " " in v else str(v)))
            for v in r) for r in rows) + "\nEOD")
        return name

    def add(self, *ls):
        self.lines += ls

    def text(self):
        return "\n".join(self.blocks + self.lines)


def margins(sc, sz, legend_out=False):
    """Fixed plot area: margins at screen positions on a page sized to fit."""
    pw, ph = sz.g("plot", 5.0 - (0.8 if legend_out else 0)), sz.g("plot", 3.6)
    W = sz.g("figure", 0.9) + pw + sz.g("figure", 0.4) + (sz.g("plot", 1.6) if legend_out else 0) if sz.scaled else model.W_IN
    H = sz.g("figure", 0.7) + ph + sz.g("figure", 0.6) if sz.scaled else model.H_IN
    l, b = sz.g("figure", 0.9) / W, sz.g("figure", 0.7) / H
    sc.add(f"set lmargin at screen {l:.5f}", f"set rmargin at screen {l + pw / W:.5f}",
           f"set bmargin at screen {b:.5f}", f"set tmargin at screen {b + ph / H:.5f}")
    return W, H


def common(sc, p, sz):
    sc.add("reset", "unset grid", "set tics nomirror out", "set border lw %.4f" % (sz.g("line", 0.8) / 0.5),
           f"set tics scale {sz.g('tick', 3.5) / 3.5 * 1.0:.4f}",
           f"set title {q(p.title)}", "set key noautotitle", "set encoding utf8")


def ranges(sc, p):
    if p.xlim:
        sc.add(f"set xrange [{n(p.xlim[0])}:{n(p.xlim[1])}]")
    if p.ylim:
        sc.add(f"set yrange [{n(p.ylim[0])}:{n(p.ylim[1])}]")
    if p.xscale == "log":
        sc.add("set logscale x", "set format x '10^{%L}'")
    if p.yscale == "log":
        sc.add("set logscale y", "set format y '10^{%L}'")


def point_plots(sc, s, sz, title=True):
    """Plot clauses for one series of markers."""
    if s["marker"] not in PT:
        return [], f"no {s['marker']} point type in gnuplot: series {s['name']} left out"
    d = sc.data([[r["x"], r["y"]] for r in s["rows"]])
    filled, open_ = PT[s["marker"]]
    ps = sz.g("marker", s["size"]) / PS_PT
    lw = sz.g("line", 1.0) / 0.5
    t = f"title {q(s['name'])}" if title else "notitle"
    if s["fill"] == "open":
        return [f"{d} using 1:2 with points pt {open_} ps {ps:.4f} lw {lw:.4f} lc {colour(s)} {t}"], ""
    if s["fill"] == "filled-with-edge" and filled != open_:
        return [f"{d} using 1:2 with points pt {filled} ps {ps:.4f} lc {colour(s)} {t}",
                f"{d} using 1:2 with points pt {open_} ps {ps:.4f} lw {sz.g('line', 0.8) / 0.5:.4f} lc rgb 'black' notitle"], \
            "filled-with-edge: a filled point with an open black point on top"
    return [f"{d} using 1:2 with points pt {filled} ps {ps:.4f} lw {lw:.4f} lc {colour(s)} {t}"], ""


def page_scatterlike(sc, p, sz):
    legend_out = p.suite == "sigdigits"
    common(sc, p, sz)
    margins(sc, sz, legend_out)
    ranges(sc, p)
    sc.add("set key outside right top" if legend_out else "set key top left box opaque",
           "set xlabel 'x'", "set ylabel 'y'", "set clip one", "unset clip points")
    t = model.ticks(p)
    if t is not None:
        # pdf-habits.sh's tick probes (no crossing ticks, and the ticks as
        # wide as the border: "both" is drawn outward with a wide border)
        for ax, ts in (("x", t.x), ("y", t.y)):
            sc.add(f"set {ax}tics (" + ", ".join(f"{q(s_)} {n(v)}" for v, s_ in ts) + ")")
        sc.add("set tics " + ("in" if t.marks == "in" else "out"), "set tics scale " + ("0" if t.bare else "1"))
        if t.width != 0.8:
            sc.add(f"set border lw {sz.g('line', t.width) / 0.5:.4f}")
        if t.rotation:
            sc.add(f"set xtics rotate by {t.rotation} right")
        if t.grid:
            sc.add("set grid xtics ytics lt 1 lw 1 lc rgb '#b0b0b0'")
    plots, notes = [], []
    for i, s in enumerate(p.series, 1):
        if model.default_palette(s):
            s = dict(s, _lt=i)
        if model.bar_series(s):
            # pdf-habits.sh's bar probe: boxes from 0, s["size"] x units wide
            d = sc.data([[r["x"], r["y"]] for r in s["rows"]])
            fc = f"lt {s['_lt']}" if "_lt" in s else colour(s)
            plots.append(f"{d} using 1:($2/2):({n(s['size'] / 2)}):($2/2) with boxxyerror fs solid noborder "
                         f"fc {fc} title {q(s['name'])}")
            continue
        if model.line_series(s):
            d = sc.data([[r["x"], r["y"]] for r in s["rows"]])
            plots.append(f"{d} using 1:2 with lines dt 1 lw {sz.g('line', s['width']) / 0.5:.4f} "
                         f"lc {colour(s)} title {q(s['name'])}")
            continue
        pl, nt = point_plots(sc, s, sz)
        plots += pl
        if nt:
            notes.append(nt)
    sc.add("plot " + ", \\\n     ".join(plots))
    return "; ".join(sorted(set(notes)))


def rounded_rect(x0, x1, y0, y1, r, ry):
    pts = []
    for cx, cy, a0 in ((x1 - r, y1 - ry, 0), (x0 + r, y1 - ry, 90), (x0 + r, y0 + ry, 180), (x1 - r, y0 + ry, 270)):
        for k in range(7):
            a = math.radians(a0 + 15 * k)
            pts.append((cx + r * math.cos(a), cy + ry * math.sin(a)))
    return pts


def kde(vals, lo, hi, steps=60):
    m = sum(vals) / len(vals)
    sd = (sum((v - m) ** 2 for v in vals) / (len(vals) - 1)) ** 0.5
    h = 1.06 * sd * len(vals) ** -0.2
    out = []
    for i in range(steps + 1):
        y = lo + (hi - lo) * i / steps
        out.append((y, sum(math.exp(-0.5 * ((y - v) / h) ** 2) for v in vals) / (len(vals) * h * math.sqrt(2 * math.pi))))
    return out


def page_styles(sc, p, sz):
    k, v, o = p.kind, p.variant, p.opts
    common(sc, p, sz)
    margins(sc, sz, k == "legend" and v == "outside")
    notes = []
    plots = []
    lw = lambda w: f"lw {sz.g('line', w) / 0.5:.4f}"  # noqa: E731
    if k == "markers":
        ranges(sc, p)
        sc.add("set ytics (" + ", ".join(f"{q(m)} {len(model.MARKERS) - i}" for i, m in enumerate(model.MARKERS)) + ")")
        for s in p.series:
            pl, nt = point_plots(sc, s, sz, title=False)
            plots += pl
            if nt:
                notes.append(nt)
    elif k in ("lines", "step"):
        ranges(sc, p)
        sc.add("set key top right" if k == "lines" else "set key top left")
        for s in p.series:
            d = sc.data([[r["x"], r["y"]] for r in s["rows"]])
            if k == "step":
                w = {"pre": "fsteps", "mid": "histeps", "post": "steps"}[s["where"]]
                plots.append(f"{d} using 1:2 with {w} {lw(s['width'])} lc {colour(s)} title {q(s['name'])}")
            else:
                pts = f" pt 7 ps {sz.g('marker', s['size']) / PS_PT:.4f}" if s["marker"] != "none" else ""
                plots.append(f"{d} using 1:2 with {'linespoints' if pts else 'lines'} dt {DT[s['line']]} "
                             f"{lw(s['width'])}{pts} lc {colour(s)} title {q(s['name'])}")
    elif k == "bars":
        plots, nt = bars(sc, p, sz, lw)
        notes += nt
    elif k == "axis":
        plots, nt = axis(sc, p, sz)
        notes += nt
    elif k == "legend":
        ranges(sc, p)
        pos = {"inside": "set key top left box", "outside": "set key outside right top box",
               "below": "set key below box horizontal maxcols 3", "topright": "set key top right box",
               "frameless": "set key top left nobox", "columns": "set key top center box horizontal maxcols 3"}[v]
        sc.add(pos, "set style fill solid")
        for s in p.series:
            kind = s.get("kindof", "")
            if kind == "bar":
                d = sc.data([[r["x"], r["y"], r["low"]] for r in s["rows"]])
                plots.append(f"{d} using 1:(($2+$3)/2):(0.25):(($2-$3)/2) with boxxyerror fc {colour(s)} fs solid noborder title {q(s['name'])}")
            elif kind == "area":
                d = sc.data([[r["x"], r["low"], r["y"]] for r in s["rows"]])
                plots.append(f"{d} using 1:2:3 with filledcurves fc {colour(s)} fs transparent solid {n(s['alpha'])} title {q(s['name'])}")
            elif s["line"] != "none":
                d = sc.data([[r["x"], r["y"]] for r in s["rows"]])
                plots.append(f"{d} using 1:2 with linespoints dt {DT[s['line']]} {lw(s['width'])} pt {PT[s['marker']][0]} "
                             f"ps {sz.g('marker', s['size']) / PS_PT:.4f} lc {colour(s)} title {q(s['name'])}")
            else:
                pl, _ = point_plots(sc, s, sz)
                plots += pl
    elif k == "special":
        plots, nt = special(sc, p, sz)
        notes += nt
        if plots is None:
            return None
    elif k == "subplots":
        return subplots(sc, p, sz)
    if plots:
        sc.add("plot " + ", \\\n     ".join(plots))
    return "; ".join(notes)


def bars(sc, p, sz, lw):
    v, o = p.variant, p.opts
    cats = o.get("cats", model.CATS)
    s0 = p.series[0]
    notes = []
    sc.add("set style fill solid noborder")
    xt = "set xtics (" + ", ".join(f"{q(c)} {i}" for i, c in enumerate(cats)) + ")"
    yt = "set ytics (" + ", ".join(f"{q(c)} {i}" for i, c in enumerate(cats)) + ")"
    hor = v in ("horizontal", "diverging")
    if hor:
        sc.add(yt, f"set yrange [-0.6:{len(cats) - 0.4}]", f"set xrange [{n(p.xlim[0])}:{n(p.xlim[1])}]")
    else:
        sc.add(xt, f"set xrange [-0.6:{len(cats) - 0.4}]", f"set yrange [{n(p.ylim[0])}:{n(p.ylim[1])}]")
    plots = []
    for s in p.series:
        rows = s["rows"]
        if hor:
            d = sc.data([[r["x"], r["y"]] for r in rows])
            plots.append(f"{d} using ($2/2):1:(abs($2)/2):(0.4) with boxxyerror fc {colour(s)} title {q(s['name'])}")
        elif v == "rounded":
            for i, r in enumerate(rows):
                pts = rounded_rect(i - 0.35, i + 0.35, 0, r["y"], 0.12, 0.12 * 8 / 4.6)
                sc.add(f"set object {i + 1} polygon from " + " to ".join(f"{n(x)},{n(y)}" for x, y in pts + pts[:1])
                       + f" fc {colour(s)} fs solid noborder")
            plots.append(f"{sc.data([[0, 0]])} using 1:2 with points pt -1 notitle")
            notes.append("rounded bars drawn as polygons")
        elif v == "patterns":
            for i, s2 in enumerate(p.series):
                d = sc.data([[i, s2["rows"][0]["y"]]])
                plots.append(f"{d} using 1:2:(0.8) with boxes fs pattern {i + 1} border lc {colour(s2)} lc {colour(s2)} title {q(s2['name'])}")
            sc.add("set key top right")
            break
        else:
            lowk = lambda r: r.get("low") if r.get("low") is not None else 0.0  # noqa: E731
            w = 0.4 if v == "grouped" else 0.8
            d = sc.data([[r["x"], lowk(r), r["y"], r.get("err") or 0.0] for r in rows])
            plots.append(f"{d} using 1:(($2+$3)/2):({w / 2}):(($3-$2)/2) with boxxyerror fc {colour(s)} title {q(s['name'])}")
            if v in ("errcaps", "errnocaps"):
                sc.add(f"set errorbars {'0.5' if o.get('caps') else '0'}")
                plots.append(f"{d} using 1:3:4 with yerrorbars pt -1 {lw(1.0)} lc rgb 'black' notitle")
    if v == "diverging":
        sc.add("set arrow from 0,graph 0 to 0,graph 1 nohead lw %.4f" % (sz.g("line", 0.8) / 0.5))
    if v in ("grouped", "stacked", "diverging", "patterns"):
        sc.add("set key top right")
    return plots, notes


def axis(sc, p, sz):
    v, o = p.variant, p.opts
    s0 = p.series[0]
    notes = []
    ranges(sc, p)
    pl, _ = point_plots(sc, s0, sz, title=False)
    if v == "date":
        d = sc.data([[r["label"].replace(" ", "T"), r["y"]] for r in s0["rows"]])
        sc.add("set xdata time", 'set timefmt "%Y-%m-%dT%H:%M"', 'set format x "%Y-%m-%d\\n%H:%M"',
               'set xrange ["2025-12-31T18:00":"2026-01-03T21:00"]')
        return [f"{d} using 1:2 with points pt 7 ps {sz.g('marker', 6) / PS_PT:.4f} lc {colour(s0)} notitle"], notes
    if v == "category":
        d = sc.data([[r["x"], r["y"], r["label"]] for r in s0["rows"]])
        sc.add("set xrange [-0.5:7.5]")
        return [f"{d} using 1:2:xtic(3) with points pt 7 ps {sz.g('marker', 6) / PS_PT:.4f} lc {colour(s0)} notitle"], notes
    if v.startswith("ticks-") and v != "ticks-none":
        d = {"in": "in", "out": "out", "inout": "in"}[o["ticks"]]
        sc.add(f"set tics {d} mirror", "set mxtics 2", "set mytics 2")
        if o["ticks"] == "inout":
            sc.add("set xtics scale 1,0.5", "set x2tics in mirror format ''", "set y2tics in mirror format ''")
            notes.append("gnuplot has no centred ticks: inside ticks on all four sides")
    elif v == "ticks-none":
        sc.add("set tics scale 0")
        notes.append("tick scale 0: the labels stand for the ticks")
    elif v == "grid-ticks":
        sc.add("set tics scale 0", "set grid xtics ytics lc rgb '#999999' lw %.4f" % (sz.g("line", 0.8) / 0.5))
        notes.append("tick scale 0, grid lines through the plot")
    elif v == "twin":
        s1 = p.series[1]
        sc.add(f"set y2range [{n(o['y2lim'][0])}:{n(o['y2lim'][1])}]", "set y2tics", "set ylabel 'left scale'",
               "set y2label 'right scale'")
        d = sc.data([[r["x"], r["y"]] for r in s1["rows"]])
        pl.append(f"{d} using 1:2 axes x1y2 with points pt 5 ps {sz.g('marker', 6) / PS_PT:.4f} lc {colour(s1)} notitle")
    elif v == "top":
        sc.add("set link x2 via x*2.54 inverse x/2.54", "set x2tics", "set x2label 'cm'", "set xlabel 'inch'")
    elif v.startswith("labels-"):
        lab = o.get("labels", v[7:])
        if lab == "units":
            sc.add("set format x '%g ms'", "set format y '%g ms'")
        elif lab == "si":
            sc.add("set format x '%.0s %cHz'", "set format y '%.0s %cHz'")
        elif lab == "pow10":
            sc.add("set format x '%.1t{/Symbol \\264}10^{%T}'", "set format y '%.1t{/Symbol \\264}10^{%T}'")
        elif lab == "percent":
            sc.add("set xtics (" + ", ".join(f"'{i * 10}%%' {i / 10}" for i in range(10)) + ")",
                   "set ytics (" + ", ".join(f"'{i * 10}%%' {i / 10}" for i in range(11)) + ")")
        elif lab == "thousands":
            sc.add("set xtics (" + ", ".join(f"'{v_:,.0f}' {v_}" for v_ in range(0, 112501, 25000)) + ")",
                   "set ytics (" + ", ".join(f"'{v_:,.0f}' {v_}" for v_ in range(0, 125001, 25000)) + ")")
        elif lab == "rotated":
            sc.add("set xtics rotate by 45 right", "set ytics rotate by 90")
    return pl, notes


def special(sc, p, sz):
    v, o = p.variant, p.opts
    notes = []
    if v in ("heat-vector", "heat-image", "contour"):
        rows = p.series[0]["rows"]
        ranges(sc, p)
        sc.add("set palette defined (0 '#440154', 0.25 '#3b528b', 0.5 '#21918c', 0.75 '#5ec962', 1 '#fde725')",
               "set colorbox", "set cblabel 'value'")
        if v == "heat-vector":
            d = sc.data([[r["x"], r["y"], r["z"]] for r in rows])
            return [f"{d} using 1:2:(0.125):(0.125):3 with boxxyerror fc palette fs solid noborder notitle"], ["one rectangle per tile"]
        if v == "heat-image":
            blk = []
            for j in range(o["ny"]):
                for i in range(o["nx"]):
                    r = rows[j * o["nx"] + i]
                    blk.append([r["x"], r["y"], r["z"]])
            d = sc.data(blk)
            return [f"{d} using 1:2:3 with image notitle"], ["with image"]
        sc.add("set view map", "set palette maxcolors 8", "set pm3d map interpolate 4,4")
        blk = []
        sc.k += 1
        name = f"$d{sc.k}"
        lines = []
        for j in range(o["ny"]):
            for i in range(o["nx"]):
                r = rows[j * o["nx"] + i]
                lines.append(f"{n(r['x'])} {n(r['y'])} {n(r['z'])}")
            lines.append("")
        sc.blocks.append(f"{name} << EOD\n" + "\n".join(lines) + "\nEOD")
        sc.add(f"splot {name} using 1:2:3 with pm3d notitle")
        return [], ["filled contours as a pm3d map with 8 colour steps"]
    if v == "area":
        ranges(sc, p)
        sc.add("set key top left")
        pl = []
        for s in p.series:
            d = sc.data([[r["x"], r["low"], r["y"]] for r in s["rows"]])
            pl.append(f"{d} using 1:2:3 with filledcurves fc {colour(s)} fs solid title {q(s['name'])}")
        return pl, notes
    if v in ("box", "violin"):
        sc.add("set xtics (" + ", ".join(f"{q(c)} {i + 1}" for i, c in enumerate(o["cats"])) + ")",
               "set xrange [0.5:4.5]", "set style fill empty")
        pl = []
        for i, s in enumerate(p.series):
            vals = [r["y"] for r in s["rows"]]
            if v == "box":
                d = sc.data([[x] for x in vals])
                pl.append(f"{d} using ({i + 1}):1 with boxplot lc rgb 'black' notitle")
            else:
                dens = kde(vals, min(vals), max(vals))
                peak = max(dd for _, dd in dens)
                poly = [[i + 1 + dd / peak * 0.4, y] for y, dd in dens] + [[i + 1 - dd / peak * 0.4, y] for y, dd in reversed(dens)]
                d = sc.data(poly)
                pl.append(f"{d} using 1:2 with filledcurves closed fc rgb '#1f77b4' fs transparent solid 0.4 notitle")
        if v == "violin":
            notes.append("violins from a Gaussian kernel density (bandwidth 1.06 sd n^-1/5), filled polygons")
        return pl, notes
    if v == "pie":
        rows = p.series[0]["rows"]
        tot = sum(r["y"] for r in rows)
        a = 90.0
        sc.add("set size ratio -1", "unset border", "unset tics", "set xrange [-1.4:1.4]", "set yrange [-1.1:1.1]")
        for i, r in enumerate(rows):
            b = a + r["y"] / tot * 360
            sc.add(f"set object {i + 1} circle at 0,0 size 1 arc [{a:.4f}:{b:.4f}] fc rgb '{model.PALETTE[i]}' fs solid border lc rgb 'white'")
            m = math.radians((a + b) / 2)
            sc.add(f"set label {i + 1} {q(r['label'])} at {1.15 * math.cos(m):.4f},{1.15 * math.sin(m):.4f} center")
            a = b
        return [f"{sc.data([[0, 0]])} using 1:2 with points pt -1 notitle"], ["wedges as circle objects with arcs"]
    return None, ["not drawn"]


def subplots(sc, p, sz):
    sc.add("set multiplot layout 2,2 title " + q(p.title))
    for s in p.series:
        sc.add("unset title", f"set xrange [{n(p.xlim[0])}:{n(p.xlim[1])}]", f"set yrange [{n(p.ylim[0])}:{n(p.ylim[1])}]",
               "set tics nomirror out")
        d = sc.data([[r["x"], r["y"]] for r in s["rows"]])
        w = "linespoints pt 7 ps 0.5" if s["marker"] != "none" else "lines"
        sc.add(f"set label 1 {q(s['name'])} at graph 0.03, graph 0.92 front",
               f"plot {d} using 1:2 with {w} lw {sz.g('line', 1.0) / 0.5:.4f} lc {colour(s)} notitle", "unset label 1")
    sc.add("unset multiplot")
    return "multiplot layout 2,2: axes shared by equal ranges"


SQ3 = math.sqrt(3) / 2


def page_kinds(sc, p, sz):
    k = p.variant
    S = p.series
    common(sc, p, sz)
    margins(sc, sz, legend_out(p))
    notes = []
    pl = []
    if k == "hexbin":
        return None
    simple = {"symlog": "asinh(y) inverse sinh(y)", "logit": "log(y/(1-y)) inverse 1/(1+exp(-y))",
              "probit": "invnorm(y) inverse norm(y)", "sqrt": "sqrt(y) inverse y**2"}
    if k in simple or k == "reciprocal":
        ranges(sc, p)
        if k in simple:
            sc.add(f"set nonlinear y via {simple[k]}")
            if k == "symlog":
                notes.append("symlog drawn on an asinh axis")
        else:
            sc.add("unset logscale x", "set nonlinear x via -1000/x inverse -1000/x", "set logscale y",
                   "set xtics (250, 300, 400, 500, 700, 1000)", "set xlabel 'T (K)'")
        sc.add("set key top left box opaque")
        for s in S:
            ss = dict(s)
            ss["marker"] = s["marker"] if s["marker"] in PT else "circle"
            p2, _ = point_plots(sc, ss, sz)
            pl += p2
    elif k == "polar":
        sc.add("set polar", "set angles degrees", "set size square", "set grid polar 45", "unset border",
               "set rrange [0:10]", "set xrange [-10:10]", "set yrange [-10:10]", "unset xtics", "unset ytics",
               "set rtics 2", "set ttics 0,45", "set key outside right top")
        for s in S:
            rows = s["rows"] + (s["rows"][:1] if s["name"] == "rose" else [])
            d = sc.data([[r["x"], r["y"]] for r in rows])
            w = "linespoints pt 7 ps 0.5" if s["name"] == "rose" else "points pt 7"
            pl.append(f"{d} using 1:2 with {w} lc {colour(s)} title {q(s['name'])}")
    elif k == "radar":
        labels = [r["label"] for r in S[0]["rows"]]
        m = len(labels)
        sc.add("set polar", "set angles degrees", "set size square", "unset border", "unset xtics", "unset ytics",
               "set rrange [0:100]", "set xrange [-110:110]", "set yrange [-110:110]", "set grid polar 60",
               "set rtics 20", "set key outside right top")
        for i, lab in enumerate(labels):
            a = math.radians(90 - 360 * i / m)
            sc.add(f"set label {i + 1} {q(lab)} at {108 * math.cos(a):.3f},{108 * math.sin(a):.3f} center")
        for s in S:
            rows = s["rows"] + s["rows"][:1]
            d = sc.data([[90 - 360 * (j % m) / m, r["y"]] for j, r in enumerate(rows)])
            pl.append(f"{d} using 1:2 with linespoints pt 7 ps 0.6 lc {colour(s)} title {q(s['name'])}")
        notes.append("axes clockwise from the top")
    elif k == "ridgeline":
        peak = max(r["y"] for s in S for r in s["rows"])
        sc.add("set xrange [0:10]", "set yrange [-0.2:%s]" % n(len(S) + 1.0),
               "set ytics (" + ", ".join(f"{q(s['name'])} {i}" for i, s in enumerate(S)) + ")")
        for i, s in enumerate(S):
            d = sc.data([[r["x"], i, i + r["y"] / peak * 1.6] for r in s["rows"]])
            pl.append(f"{d} using 1:2:3 with filledcurves fc {colour(s)} fs transparent solid 0.6 border lc rgb 'black' notitle")
    elif k in ("marimekko", "variable-width"):
        labels, widths = [], []
        for r in S[0]["rows"]:
            labels.append(r["label"])
            widths.append(r["size"])
        lefts = [sum(widths[:i]) for i in range(len(widths))]
        sc.add(f"set xrange [0:{n(sum(widths))}]", "set style fill solid border lc rgb 'white'",
               "set xtics (" + ", ".join(f"{q(lab)} {n(l + w / 2)}" for lab, l, w in zip(labels, lefts, widths)) + ")",
               "set key top right")
        base = [0.0] * len(widths)
        for s in S:
            rows = []
            for c, r in enumerate(s["rows"]):
                lo = base[c] if k == "marimekko" else 0.0
                rows.append([lefts[c] + widths[c] / 2, lo + r["y"] / 2, widths[c] / 2, r["y"] / 2])
                base[c] += r["y"]
            d = sc.data(rows)
            pl.append(f"{d} using 1:2:3:4 with boxxyerror fc {colour(s)} title {q(s['name'])}")
    elif k == "bubble":
        ranges(sc, p)
        sc.add("set style fill transparent solid 0.6 border lc rgb 'black'", "set key outside right top")
        for s in S:
            d = sc.data([[r["x"], r["y"], math.sqrt(r["size"] / 12500.0) * 8] for r in s["rows"]])
            pl.append(f"{d} using 1:2:3 with circles fc {colour(s)} title {q(s['name'])}")
        for i, v_ in enumerate((10, 100, 1000, 10000)):
            sc.add(f"set object {i + 1} circle at graph 1.12, graph {0.5 - i * 0.12} size {math.sqrt(v_ / 12500.0) * 8:.4f} fc rgb '#aaaaaa' fs solid",
                   f"set label {i + 1} 'size {v_}' at graph 1.2, graph {0.5 - i * 0.12}")
        notes.append("circle radius = sqrt(size / 12500) x 8 x units")
    elif k in ("candlestick", "ohlc"):
        rows = S[0]["rows"]
        d = sc.data([[r["x"], r["open"], r["low"], r["high"], r["close"]] for r in rows])
        sc.add(f"set xrange [0:{len(rows) + 1}]",
               "set xtics (" + ", ".join(f"{q(r['label'])} {n(r['x'])}" for r in rows[::4]) + ")")
        if k == "candlestick":
            sc.add("set style fill solid border lc rgb 'black'")
            pl.append(f"{d} using 1:2:3:4:5:($5>=$2?0x2ca02c:0xd62728) with candlesticks lc rgb variable notitle")
        else:
            pl.append(f"{d} using 1:2:3:4:5:($5>=$2?0x2ca02c:0xd62728) with financebars lc rgb variable notitle")
    elif k == "waterfall":
        rows = sorted(((r["_order"], r["label"], s["name"], r["y"]) for s in S for r in s["rows"]))
        run = 0.0
        blk = []
        for i, (_, lab, kind, y) in enumerate(rows):
            if kind == "total":
                lo, hi, c = 0.0, y, 0x7f7f7f
                run = y
            else:
                lo, hi = run, run + y
                c = 0x2ca02c if y >= 0 else 0xd62728
                run = hi
            blk.append([i, (lo + hi) / 2, abs(hi - lo) / 2, c])
        d = sc.data(blk)
        sc.add("set style fill solid border lc rgb 'black'", f"set xrange [-0.6:{len(rows) - 0.4}]",
               "set xtics (" + ", ".join(f"{q(r[1])} {i}" for i, r in enumerate(rows)) + ")")
        pl.append(f"{d} using 1:2:(0.35):3:4 with boxxyerror lc rgb variable notitle")
    elif k == "parallel":
        names = [r["label"] for r in S[0]["rows"]]
        blk = [[s["rows"][i]["y"] for i in range(len(names))] for s in S]
        d = sc.data(blk)
        sc.add("set xtics (" + ", ".join(f"{q(nm)} {i + 1}" for i, nm in enumerate(names)) + ")",
               "unset ytics", "set border 0")
        for i in range(len(names)):
            sc.add(f"set paxis {i + 1} tics")
        pl.append(f"{d} using " + ":".join(str(i + 1) for i in range(len(names))) +
                  " with parallelaxes lw 1.2 lc rgb '#1f77b4' notitle")
        notes.append("with parallelaxes: each axis on its own range")
    elif k in ("slope", "dumbbell"):
        sc.add("set key outside right top")
        for s in S:
            d = sc.data([[r["x"], r["y"]] for r in s["rows"]])
            pl.append(f"{d} using 1:2 with linespoints pt 7 lc {colour(s)} title {q(s['name'])}")
        if k == "slope":
            sc.add("set xrange [-0.2:1.2]", f"set xtics ({q(S[0]['rows'][0]['label'])} 0, {q(S[0]['rows'][1]['label'])} 1)")
        else:
            sc.add("set yrange [7.5:0.5]", "set ytics (" + ", ".join(f"{q(s['name'])} {n(s['rows'][0]['y'])}" for s in S) + ")",
                   "unset key")
    elif k == "ternary":
        sc.add("set size ratio -1", "unset border", "unset tics", "set xrange [-0.15:1.15]", f"set yrange [-0.15:{SQ3 + 0.1}]",
               "set key top left")
        lines = [[0, 0], [1, 0], [0.5, SQ3], [0, 0]]
        d = sc.data(lines)
        pl.append(f"{d} using 1:2 with lines lc rgb 'black' notitle")
        tern = lambda a, b, c: (b + c / 2, c * SQ3)  # noqa: E731
        lab = 0
        for i in range(1, 5):
            t = i / 5
            for p1, p2 in ((tern(1 - t, t, 0), tern(0, t, 1 - t)), (tern(1 - t, 0, t), tern(0, 1 - t, t)),
                           (tern(t, 1 - t, 0), tern(t, 0, 1 - t))):
                sc.add(f"set arrow from {p1[0]:.5f},{p1[1]:.5f} to {p2[0]:.5f},{p2[1]:.5f} nohead lc rgb '#cccccc'")
            for (x, y), al, dx in ((tern(1 - t, t, 0), "center", 0), (tern(0, 1 - t, t), "left", 0.03),
                                   (tern(t, 0, 1 - t), "right", -0.03)):
                lab += 1
                sc.add(f"set label {lab} '{t:g}' at {x + dx:.4f},{y - (0.04 if al == 'center' else 0):.4f} {al}")
        for txt, x, y in (("a", -0.03, -0.03), ("b", 1.03, -0.03), ("c", 0.5, SQ3 + 0.04), ("b", 0.5, -0.1),
                          ("c", 0.8, SQ3 / 2 + 0.05), ("a", 0.2, SQ3 / 2 + 0.05)):
            lab += 1
            sc.add(f"set label {lab} '{txt}' at {x},{y} center")
        for s in S:
            d = sc.data([list(tern(r["x"], r["y"], r["z"])) for r in s["rows"]])
            pl.append(f"{d} using 1:2 with points pt {PT.get(s['marker'], (7, 6))[0]} ps 0.8 lc {colour(s)} title {q(s['name'])}")
        notes.append("triangle drawn by hand")
    sc.add("plot " + ", \\\n     ".join(pl))
    return "; ".join(notes)


def legend_out(p):
    return (p.suite == "sigdigits" or (p.kind == "legend" and p.variant == "outside") or
            (p.suite == "kinds" and p.variant in ("bubble", "slope", "polar", "radar")))


def page_script(p, sz):
    sc = Script(sz)
    if p.suite in ("sigdigits", "scatter"):
        note = page_scatterlike(sc, p, sz)
    elif p.suite == "styles":
        note = page_styles(sc, p, sz)
    else:
        note = page_kinds(sc, p, sz)
    return sc, note


TERM = {"pdfcairo": 'pdfcairo enhanced color size {W}in,{H}in font "Helvetica,{F}" linewidth 1',
        "postscript": 'postscript enhanced color eps size {W}in,{H}in font "Helvetica,{F}"',
        "svg": 'svg enhanced size {Wp},{Hp} dynamic font "Helvetica,{F}"',
        "tikz": 'tikz standalone color size {W}in,{H}in',
        "cairolatex": 'cairolatex pdf standalone color size {W}in,{H}in'}
ROUTE = {"pdfcairo": "gnuplot pdfcairo terminal", "postscript": "gnuplot postscript terminal, then Ghostscript",
         "svg": "gnuplot svg terminal", "tikz": "gnuplot tikz terminal, then pdfLaTeX",
         "cairolatex": "gnuplot cairolatex terminal, then pdfLaTeX"}


def render(pages, term, target, work, sz, log=print):
    """One gnuplot run per page (a failing page does not lose the others)."""
    os.makedirs(work, exist_ok=True)
    pieces, drawn, nd = [], [], []
    for p in pages:
        try:
            sc, note = page_script(p, sz)
        except Exception as e:
            nd.append({"id": p.id, "title": p.title, "reason": f"{type(e).__name__}: {e}"})
            continue
        if note is None:
            nd.append({"id": p.id, "title": p.title, "reason": "gnuplot 5 has no hexagonal bins"})
            continue
        W, H = margins(Script(sz), sz, legend_out(p)) if sz.scaled else (model.W_IN, model.H_IN)
        t = TERM[term].format(W=f"{W:.4f}", H=f"{H:.4f}", Wp=int(W * 72), Hp=int(H * 72),
                              F=f"{sz.g('font', 10):.3f}")
        base = os.path.join(work, f"p{p.n:03d}")
        ext = {"pdfcairo": ".pdf", "postscript": ".eps", "svg": ".svg", "tikz": ".tex", "cairolatex": ".tex"}[term]
        script = f"set terminal {t}\nset output {q(base + ext)}\n" + sc.text() + "\nunset output\n"
        with open(base + ".gp", "w", encoding="utf-8") as f:
            f.write(script)
        r = subprocess.run(["gnuplot", base + ".gp"], capture_output=True, text=True, timeout=1800)
        if r.returncode or not os.path.exists(base + ext):
            nd.append({"id": p.id, "title": p.title, "reason": "gnuplot: " + (r.stderr.strip().splitlines() or ["failed"])[-1][:200]})
            log(r.stderr[-1500:])
            continue
        if term == "postscript":
            subprocess.run(["gs", "-q", "-dNOPAUSE", "-dBATCH", "-dSAFER", "-sDEVICE=pdfwrite", "-dEPSCrop",
                            f"-sOutputFile={base}.pdf", base + ext], check=True, timeout=900)
        elif term in ("tikz", "cairolatex"):
            subprocess.run(["pdflatex", "-interaction=nonstopmode", os.path.basename(base) + ".tex"], cwd=work,
                           capture_output=True, timeout=1800)
        if term == "svg":
            pieces.append(base + ext)
        elif os.path.exists(base + ".pdf"):
            pieces.append(base + ".pdf")
        else:
            nd.append({"id": p.id, "title": p.title, "reason": "no PDF after conversion"})
            continue
        drawn.append((p.id, p.title, note))
    if term != "svg" and pieces:
        util.join_pdfs(pieces, target)
    elif term == "svg":
        os.makedirs(target, exist_ok=True)
        for f_ in pieces:
            shutil.copyfile(f_, os.path.join(target, os.path.basename(f_)))
    return drawn, nd


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--build", required=True)
    ap.add_argument("--csv", required=True)
    ap.add_argument("--kinds", default="")
    ap.add_argument("--suite", required=True)
    ap.add_argument("--term", required=True)
    ap.add_argument("--sizes", default="")
    ap.add_argument("--target", default="")
    ap.add_argument("--pages", default="")
    a = ap.parse_args()
    pages = model.load(a.csv, a.kinds, suites=(a.suite,))[a.suite]
    if a.pages:
        want = set(a.pages.split(","))
        pages = [p for p in pages if p.id in want or str(p.n) in want]
    sz = Sizes(a.sizes)
    name = f"gnuplot-{a.term}-{a.suite}"
    if a.term == "svg":
        target = a.target or os.path.join(a.build, "pieces", "gnuplot", name)
    else:
        target = a.target or os.path.join(a.out, "gnuplot", name + ".pdf")
    os.makedirs(os.path.dirname(target), exist_ok=True)
    work = os.path.join(a.build, "work", name)
    shutil.rmtree(work, ignore_errors=True)
    drawn, nd = render(pages, a.term, target, work, sz, log=lambda m: print(m, file=sys.stderr))
    drawing = (f"points: gnuplot point types (pdfcairo: paths per point); pointsize = marker pt / {PS_PT:g}; "
               "line width 1 = 0.5 pt; colours: tab10 palette; legend: gnuplot key")
    if a.term == "svg":
        with open(target + ".drawn.json", "w", encoding="utf-8") as f:
            json.dump({"drawn": drawn, "not_drawn": nd, "suite": a.suite, "tool": "gnuplot",
                       "route": ROUTE["svg"], "drawing": drawing}, f, indent=1)
    elif drawn and not a.target:
        util.register(target, "gnuplot", a.term, ROUTE[a.term], a.suite, drawn=drawn, not_drawn=nd,
                      drawing=drawing, out=a.out)
    print(f"{len(drawn)} pages drawn, {len(nd)} not drawn -> {target}")


if __name__ == "__main__":
    main()
__END_OF_GNUPLOT_GEN_PY__
cat > "$SRC/others.py" <<'__END_OF_OTHERS_PY__'
"""others.py: the producers that draw the sigdigits and scatter suites (and, for
Plotly, the kinds suite): MetaPost, reportlab, raw SVG, Plotly, Bokeh, Vega-Lite,
MATLAB, GNU Octave, ngspice and Origin (script only).

usage: others.py --out OUT --build BUILD --csv SIG --kinds K --tool T --route R --suite S

Hand-drawn producers (MetaPost, reportlab, raw SVG) share one layout: a 7 x 5 in
page, the plot area at a fixed place, ticks from nice_ticks(), and marker shapes
from shape().  Tools without transparency (MetaPost, ngspice) leave the alpha
pages of the scatter suite out and list them under not_drawn.
"""
import argparse
import atexit
import base64
import json
import math
import os
import shutil
import subprocess
import sys
import time
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import model  # noqa: E402
import util   # noqa: E402


class MissingTool(Exception):
    """A program this route needs is missing: the driver records the step as skipped."""


# ------------------------------------------------------- a browser for selenium

_DRIVER = {}
BROWSER_HINT = ("install Firefox (Selenium 4.6 or later fetches geckodriver itself, or put geckodriver "
                "on PATH) or Chrome/Chromium with chromedriver")


def find_chrome():
    c = os.environ.get("CHROME", "")
    if c and os.path.exists(c):
        return c
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge"):
        if shutil.which(name):
            return shutil.which(name)
    return ""


def selenium_driver():
    """A headless Firefox, or else Chrome, driven by selenium: (driver, name)."""
    if "d" in _DRIVER:
        return _DRIVER["d"]
    try:
        from selenium import webdriver
    except ImportError:
        raise MissingTool("selenium is not installed (pip install selenium), and " + BROWSER_HINT)
    errs = []
    if shutil.which("firefox") or shutil.which("firefox-esr"):
        try:
            o = webdriver.FirefoxOptions()
            o.add_argument("-headless")
            d = webdriver.Firefox(options=o)
            _DRIVER["d"] = (d, "firefox")
        except Exception as e:
            errs.append("Firefox: " + (str(e).strip().splitlines() or ["failed"])[0][:200])
    else:
        errs.append("Firefox not found")
    if "d" not in _DRIVER:
        ch = find_chrome()
        if ch:
            try:
                o = webdriver.ChromeOptions()
                for arg in ("--headless=new", "--no-sandbox", "--disable-gpu"):
                    o.add_argument(arg)
                o.binary_location = ch
                d = webdriver.Chrome(options=o)
                _DRIVER["d"] = (d, "chrome")
            except Exception as e:
                errs.append("Chrome: " + (str(e).strip().splitlines() or ["failed"])[0][:200])
        else:
            errs.append("Chrome/Chromium not found")
    if "d" not in _DRIVER:
        raise MissingTool("no browser selenium can drive (" + "; ".join(errs) + "): " + BROWSER_HINT)
    atexit.register(_DRIVER["d"][0].quit)
    return _DRIVER["d"]


def page_style(w_pt, h_pt):
    return (f"<style>@page {{ size: {w_pt:g}pt {h_pt:g}pt; margin: 0 }} html, body {{ margin: 0; padding: 0; "
            f"width: {w_pt:g}pt; height: {h_pt:g}pt; overflow: hidden }}</style>")


def wait_for(d, js, timeout=60):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            if d.execute_script(js):
                return True
        except Exception:
            pass
        time.sleep(0.25)
    return False


def browser_pdf(html_path, pdf_path, w_pt, h_pt, ready_js="return document.readyState == 'complete'"):
    """Print an HTML file to a one-page PDF of w_pt x h_pt with the selenium browser."""
    from selenium.webdriver.common.print_page_options import PrintOptions
    d, _ = selenium_driver()
    d.get("file://" + os.path.abspath(html_path))
    wait_for(d, ready_js)
    po = PrintOptions()
    po.page_width = w_pt * 2.54 / 72
    po.page_height = h_pt * 2.54 / 72
    po.margin_top = po.margin_bottom = po.margin_left = po.margin_right = 0
    po.background = True
    po.shrink_to_fit = False
    with open(pdf_path, "wb") as f:
        f.write(base64.b64decode(d.print_page(po)))
    if util.pdf_pages(pdf_path) > 1:          # keep the first page only
        import pikepdf
        with pikepdf.open(pdf_path, allow_overwriting_input=True) as p:
            del p.pages[1:]
            p.save(pdf_path)

PAGE_W, PAGE_H = model.W_IN * 72, model.H_IN * 72      # 504 x 360 pt
X0, Y0, PH = 70.0, 50.0, 260.0
PW_LEGEND, PW_PLAIN = 300.0, 400.0


def n(v):
    return model.num(v)


# ------------------------------------------------------------- shared geometry

def nice_ticks(lo, hi, scale="linear", count=6):
    """Tick values and labels for an axis."""
    if scale == "log":
        a, b = math.floor(math.log10(lo) + 1e-9), math.ceil(math.log10(hi) - 1e-9)
        step = max(1, int(math.ceil((b - a) / count)))
        vals = [10.0 ** e for e in range(a, b + 1, step)]
        return [(v, f"1e{int(round(math.log10(v)))}") for v in vals if lo <= v * (1 + 1e-12) and v <= hi * (1 + 1e-12)]
    span = hi - lo
    raw = span / count
    mag = 10 ** math.floor(math.log10(raw))
    step = min((m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw), default=raw)
    first = math.ceil(lo / step - 1e-9) * step
    out = []
    v = first
    while v <= hi + step * 1e-9:
        txt = f"{v:.12g}"
        if abs(v) < step * 1e-9:
            txt = "0"
        out.append((v, txt))
        v = first + len(out) * step
    # an offset label when the numbers are long (graph 3)
    if out and max(len(t) for _, t in out) > 9 and abs(lo) > 1e3 * span:
        off = math.floor(lo)
        out = [(v, f"{v - off:.6g}") for v, _ in out]
        out.append((None, f"+{off:g}"))
    return out


def axis_ticks(p, ax):
    """The ticks of one axis: a tick probe's own (model.Ticks), else nice_ticks."""
    t = model.ticks(p)
    if t is not None:
        return t.x if ax == "x" else t.y
    return nice_ticks(*(p.xlim if ax == "x" else p.ylim), p.xscale if ax == "x" else p.yscale)


def tick_mark(p, across):
    """(from, to, width) of the tick marks, pt outward from the axis line; None:
    no marks.  across: the plot's size across the axis (a grid line's length)."""
    t = model.ticks(p)
    if t is None:
        return 0.0, 3.5, 0.8
    return {"none": None, "in": (-3.5, 0.0, t.width), "both": (-3.5, 3.5, t.width),
            "grid": (-across, 0.0, 0.4)}.get(t.marks, (0.0, 3.5, t.width))


def x_rotation(p):
    t = model.ticks(p)
    return t.rotation if t else 0


class Frame:
    """Maps data to page points for one page (y up)."""

    def __init__(self, p, legend):
        self.p = p
        self.pw = PW_LEGEND if legend else PW_PLAIN
        self.x0, self.y0, self.ph = X0, Y0, PH

    def tx(self, v):
        lo, hi = self.p.xlim
        if self.p.xscale == "log":
            return self.x0 + (math.log10(v) - math.log10(lo)) / (math.log10(hi) - math.log10(lo)) * self.pw
        return self.x0 + (v - lo) / (hi - lo) * self.pw

    def ty(self, v):
        lo, hi = self.p.ylim
        if self.p.yscale == "log":
            return self.y0 + (math.log10(v) - math.log10(lo)) / (math.log10(hi) - math.log10(lo)) * self.ph
        return self.y0 + (v - lo) / (hi - lo) * self.ph


def shape(kind, size):
    """Marker outline as ('circle', r) or ('poly'|'lines', [(dx, dy), ...]) in pt,
    centred on the point.  size is the marker's overall size."""
    r = size / 2
    if kind == "circle":
        return ("circle", r)
    if kind == "square":
        return ("poly", [(-r, -r), (r, -r), (r, r), (-r, r)])
    if kind in ("triangle-up", "triangle-down"):
        s = 1 if kind == "triangle-up" else -1
        return ("poly", [(0, s * r), (-r * 0.866, -s * r / 2), (r * 0.866, -s * r / 2)])
    if kind == "diamond":
        return ("poly", [(0, r), (r * 0.7, 0), (0, -r), (-r * 0.7, 0)])
    if kind == "plus":
        return ("lines", [((-r, 0), (r, 0)), ((0, -r), (0, r))])
    if kind == "cross":
        a = r * 0.7071
        return ("lines", [((-a, -a), (a, a)), ((-a, a), (a, -a))])
    if kind == "asterisk":
        return ("lines", [((r * math.cos(t), r * math.sin(t)), (-r * math.cos(t), -r * math.sin(t)))
                          for t in (math.pi / 2, math.pi / 2 + math.pi / 3, math.pi / 2 + 2 * math.pi / 3)])
    if kind in ("pentagon", "hexagon"):
        k = 5 if kind == "pentagon" else 6
        return ("poly", [(r * math.cos(math.pi / 2 + 2 * math.pi * i / k),
                          r * math.sin(math.pi / 2 + 2 * math.pi * i / k)) for i in range(k)])
    if kind == "star":
        pts = []
        for i in range(10):
            rr = r if i % 2 == 0 else r * 0.4
            t = math.pi / 2 + math.pi * i / 5
            pts.append((rr * math.cos(t), rr * math.sin(t)))
        return ("poly", pts)
    return ("circle", r)


def legend_entries(p):
    return [s for s in p.series]


def alpha_pages(pages):
    return [p for p in pages if any(s.get("alpha", 1.0) != 1.0 for s in p.series)]


def scatter_like(pages):
    return [p for p in pages if p.suite in ("sigdigits", "scatter")]


# ------------------------------------------------------------------ reportlab

def reportlab_drawing(p):
    from reportlab.graphics.shapes import Drawing, Line, Rect, String, Circle, Polygon, Group
    from reportlab.lib.colors import HexColor, black
    legend = p.suite == "sigdigits"
    F = Frame(p, legend)
    d = Drawing(PAGE_W, PAGE_H)
    d.add(Rect(F.x0, F.y0, F.pw, F.ph, strokeColor=black, fillColor=None, strokeWidth=0.8))
    d.add(String(F.x0 + F.pw / 2, F.y0 + F.ph + 12, p.title, fontName="Helvetica", fontSize=10,
                 textAnchor="middle"))
    for v, t in axis_ticks(p, "x"):
        if v is None:
            d.add(String(F.x0 + F.pw, F.y0 - 30, t, fontName="Helvetica", fontSize=9, textAnchor="end"))
            continue
        x = F.tx(v)
        tm = tick_mark(p, F.ph)
        if tm:
            d.add(Line(x, F.y0 - tm[0], x, F.y0 - tm[1], strokeWidth=tm[2]))
        if x_rotation(p):
            # (turned labels end at the tick, as ReportLab's own charts set them)
            d.add(Group(String(0, -3, t, fontName="Helvetica", fontSize=9, textAnchor="end"),
                        transform=rl_turned(x, F.y0 - 6, x_rotation(p))))
        else:
            d.add(String(x, F.y0 - 14, t, fontName="Helvetica", fontSize=9, textAnchor="middle"))
    for v, t in axis_ticks(p, "y"):
        if v is None:
            d.add(String(F.x0, F.y0 + F.ph + 3, t, fontName="Helvetica", fontSize=9))
            continue
        y = F.ty(v)
        tm = tick_mark(p, F.pw)
        if tm:
            d.add(Line(F.x0 - tm[0], y, F.x0 - tm[1], y, strokeWidth=tm[2]))
        d.add(String(F.x0 - 6, y - 3, t, fontName="Helvetica", fontSize=9, textAnchor="end"))
    from reportlab.graphics.shapes import PolyLine
    for s in p.series:
        g = Group()
        col = HexColor(s["color"])
        if model.bar_series(s):
            w = s["size"]
            for r in s["rows"]:
                xa, xb = F.tx(r["x"] - w / 2), F.tx(r["x"] + w / 2)
                g.add(Rect(xa, F.ty(0.0), xb - xa, F.ty(r["y"]) - F.ty(0.0), fillColor=col, strokeColor=None,
                           strokeWidth=0))
        elif model.line_series(s):
            pts = []
            for r in s["rows"]:
                pts += [F.tx(r["x"]), F.ty(r["y"])]
            g.add(PolyLine(pts, strokeColor=col, strokeWidth=s["width"]))
        else:
            for r in s["rows"]:
                g.add(rl_marker(s, F.tx(r["x"]), F.ty(r["y"]), col))
        d.add(g)
    if legend or True:
        lx = F.x0 + F.pw + 12 if legend else F.x0 + 10
        ly = F.y0 + F.ph - 12
        for s in p.series:
            if model.bar_series(s):
                d.add(Rect(lx + 1, ly, 8, 6, fillColor=HexColor(s["color"]), strokeColor=None, strokeWidth=0))
            elif model.line_series(s):
                d.add(Line(lx, ly + 3, lx + 10, ly + 3, strokeColor=HexColor(s["color"]), strokeWidth=s["width"]))
            else:
                d.add(rl_marker(s, lx + 5, ly + 3, HexColor(s["color"])))
            d.add(String(lx + 14, ly, s["name"], fontName="Helvetica", fontSize=8))
            ly -= 13
    return d


def rl_turned(x, y, deg):
    c, s_ = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return (c, s_, -s_, c, x, y)


def rl_marker(s, x, y, col):
    from reportlab.graphics.shapes import Circle, Polygon, Group, Line
    kind, geo = shape(s["marker"], s["size"])
    filled = s["fill"] != "open" and s["marker"] not in model.STROKE_ONLY
    edge = "black" if s["fill"] == "filled-with-edge" else None
    kw = dict(fillColor=col if filled else None, strokeColor=col if not filled else None,
              strokeWidth=0.8 if not filled or edge else 0)
    if edge:
        from reportlab.lib.colors import black
        kw["strokeColor"] = black
    if s.get("alpha", 1.0) != 1.0:
        kw["fillOpacity"] = s["alpha"]
        kw["strokeOpacity"] = s["alpha"]
    if kind == "circle":
        return Circle(x, y, geo, **kw)
    if kind == "poly":
        pts = []
        for dx, dy in geo:
            pts += [x + dx, y + dy]
        return Polygon(pts, **kw)
    g = Group()
    for (a, b), (c, d) in geo:
        g.add(Line(x + a, y + b, x + c, y + d, strokeColor=col, strokeWidth=1.0,
                   strokeOpacity=s.get("alpha", 1.0)))
    return g


def do_reportlab(pages, route, target, work):
    from reportlab.graphics import renderPDF, renderSVG
    drawn, pieces = [], []
    os.makedirs(work, exist_ok=True)
    for p in pages:
        d = reportlab_drawing(p)
        if route == "svg":
            os.makedirs(target, exist_ok=True)
            renderSVG.drawToFile(d, os.path.join(target, f"p{p.n:02d}.svg"))
        else:
            f = os.path.join(work, f"p{p.n:03d}.pdf")
            renderPDF.drawToFile(d, f)
            pieces.append(f)
        drawn.append((p.id, p.title, ""))
    if pieces:
        util.join_pdfs(pieces, target)
    return drawn, []


# -------------------------------------------------------------------- raw SVG

SVG_DEC = 10        # decimals of the raw SVG's marker positions and shapes


def svg_page(p, use_symbols):
    legend = p.suite == "sigdigits"
    F = Frame(p, legend)
    H = PAGE_H
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
           f'width="{n(PAGE_W)}pt" height="{n(PAGE_H)}pt" viewBox="0 0 {n(PAGE_W)} {n(PAGE_H)}">',
           '<rect width="100%" height="100%" fill="white"/>']
    defs = {}

    # (positions and shapes written with SVG_DEC decimals: the SVG is all but
    # lossless, so a converter's own loss shows apart from any upstream one)
    D = SVG_DEC

    def mpath(s):
        kind, geo = shape(s["marker"], s["size"])
        if kind == "circle":
            return f'<circle r="{geo:.{D}f}"/>'
        if kind == "poly":
            return '<polygon points="' + " ".join(f"{dx:.{D}f},{-dy:.{D}f}" for dx, dy in geo) + '"/>'
        return "".join(f'<line x1="{a:.{D}f}" y1="{-b:.{D}f}" x2="{c:.{D}f}" y2="{-d:.{D}f}"/>'
                       for (a, b), (c, d) in geo)

    def style(s):
        filled = s["fill"] != "open" and s["marker"] not in model.STROKE_ONLY
        st = (f'fill="{s["color"]}" stroke="{"black" if s["fill"] == "filled-with-edge" else "none"}"'
              if filled else f'fill="none" stroke="{s["color"]}"')
        st += ' stroke-width="0.8"'
        if s.get("alpha", 1.0) != 1.0:
            st += f' opacity="{n(s["alpha"])}"'
        return st
    if use_symbols:
        out.append("<defs>")
        for i, s in enumerate(p.series):
            defs[i] = f"m{i}"
            out.append(f'<symbol id="m{i}" overflow="visible"><g {style(s)}>{mpath(s)}</g></symbol>')
        out.append("</defs>")
    out.append(f'<rect x="{F.x0}" y="{H - F.y0 - F.ph}" width="{F.pw}" height="{F.ph}" '
               f'fill="none" stroke="black" stroke-width="0.8"/>')
    out.append(f'<text x="{F.x0 + F.pw / 2}" y="{H - F.y0 - F.ph - 10}" font-family="Helvetica" '
               f'font-size="10" text-anchor="middle">{esc(p.title)}</text>')
    for v, t in axis_ticks(p, "x"):
        if v is None:
            out.append(f'<text x="{F.x0 + F.pw}" y="{H - F.y0 + 30}" font-family="Helvetica" '
                       f'font-size="9" text-anchor="end">{esc(t)}</text>')
            continue
        x = F.tx(v)
        tm = tick_mark(p, F.ph)
        if tm:
            out.append(f'<line x1="{x:.4f}" y1="{H - F.y0 + tm[0]}" x2="{x:.4f}" y2="{H - F.y0 + tm[1]}" '
                       f'stroke="black" stroke-width="{tm[2]}"/>')
        if x_rotation(p):
            out.append(f'<text transform="translate({x:.4f},{H - F.y0 + 6}) rotate({-x_rotation(p)})" y="3" '
                       f'font-family="Helvetica" font-size="9" text-anchor="end">{esc(t)}</text>')
        else:
            out.append(f'<text x="{x:.4f}" y="{H - F.y0 + 14}" font-family="Helvetica" font-size="9" '
                       f'text-anchor="middle">{esc(t)}</text>')
    for v, t in axis_ticks(p, "y"):
        if v is None:
            out.append(f'<text x="{F.x0}" y="{H - F.y0 - F.ph - 3}" font-family="Helvetica" '
                       f'font-size="9">{esc(t)}</text>')
            continue
        y = H - F.ty(v)
        tm = tick_mark(p, F.pw)
        if tm:
            out.append(f'<line x1="{F.x0 - tm[0]}" y1="{y:.4f}" x2="{F.x0 - tm[1]}" y2="{y:.4f}" stroke="black" '
                       f'stroke-width="{tm[2]}"/>')
        out.append(f'<text x="{F.x0 - 6}" y="{y + 3:.4f}" font-family="Helvetica" font-size="9" '
                   f'text-anchor="end">{esc(t)}</text>')
    for i, s in enumerate(p.series):
        if model.bar_series(s):
            w = s["size"]
            for r in s["rows"]:
                xa, xb, ya, yb = F.tx(r["x"] - w / 2), F.tx(r["x"] + w / 2), H - F.ty(r["y"]), H - F.ty(0.0)
                out.append(f'<rect x="{xa:.{D}f}" y="{ya:.{D}f}" width="{xb - xa:.{D}f}" height="{yb - ya:.{D}f}" '
                           f'fill="{s["color"]}" stroke="none"/>')
        elif model.line_series(s):
            out.append('<polyline fill="none" stroke="%s" stroke-width="%s" points="%s"/>' % (
                s["color"], n(s["width"]),
                " ".join(f'{F.tx(r["x"]):.{D}f},{H - F.ty(r["y"]):.{D}f}' for r in s["rows"])))
        elif use_symbols:
            for r in s["rows"]:
                out.append(f'<use xlink:href="#m{i}" x="{F.tx(r["x"]):.{D}f}" y="{H - F.ty(r["y"]):.{D}f}"/>')
        else:
            out.append(f"<g {style(s)}>")
            for r in s["rows"]:
                out.append(f'<g transform="translate({F.tx(r["x"]):.{D}f},{H - F.ty(r["y"]):.{D}f})">'
                           f"{mpath(s)}</g>")
            out.append("</g>")
    lx = F.x0 + F.pw + 12 if legend else F.x0 + 10
    ly = H - (F.y0 + F.ph - 12)
    for i, s in enumerate(p.series):
        if model.bar_series(s) or model.line_series(s):
            out.append(f'<rect x="{lx + 1}" y="{ly - 6}" width="8" height="6" fill="{s["color"]}"/>'
                       if model.bar_series(s) else
                       f'<line x1="{lx}" y1="{ly - 3}" x2="{lx + 10}" y2="{ly - 3}" stroke="{s["color"]}"/>')
        elif use_symbols:
            out.append(f'<use xlink:href="#m{i}" x="{lx + 5}" y="{ly - 3}"/>')
        else:
            out.append(f'<g {style(s)} transform="translate({lx + 5},{ly - 3})">{mpath(s)}</g>')
        out.append(f'<text x="{lx + 14}" y="{ly}" font-family="Helvetica" font-size="8">'
                   f'{esc(s["name"])}</text>')
        ly += 13
    out.append("</svg>")
    return "\n".join(out) + "\n"


def esc(t):
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def do_raw_svg(pages, route, target):
    os.makedirs(target, exist_ok=True)
    drawn = []
    for p in pages:
        with open(os.path.join(target, f"p{p.n:02d}.svg"), "w", encoding="utf-8") as f:
            f.write(svg_page(p, route == "use-svg"))
        drawn.append((p.id, p.title, ""))
    return drawn, []


# ------------------------------------------------------------------- MetaPost

def mp_name(i):
    """The macro drawing series i's marker: letters only (MetaPost reads "m0"
    as m with the subscript 0, and no macro can be called that)."""
    return "mark" + chr(97 + i // 26) + chr(97 + i % 26)


def mp_page(p, fig):
    legend = p.suite == "sigdigits"
    F = Frame(p, legend)
    L = [f"beginfig({fig});",
         f"draw (0,0)--({n(PAGE_W)},0)--({n(PAGE_W)},{n(PAGE_H)})--(0,{n(PAGE_H)})--cycle "
         "withcolor white;",
         f"draw ({F.x0},{F.y0})--({F.x0 + F.pw},{F.y0})--({F.x0 + F.pw},{F.y0 + F.ph})--"
         f"({F.x0},{F.y0 + F.ph})--cycle withpen pencircle scaled 0.8;",
         f'label(btex {mptex(p.title)} etex, ({F.x0 + F.pw / 2},{F.y0 + F.ph + 12}));']
    for v, t in axis_ticks(p, "x"):
        if v is None:
            L.append(f'label.llft(btex {mptex(t)} etex, ({F.x0 + F.pw},{F.y0 - 22}));')
            continue
        x = F.tx(v)
        tm = tick_mark(p, F.ph)
        if tm:
            L.append(f"draw ({x:.4f},{F.y0 - tm[0]})--({x:.4f},{F.y0 - tm[1]}) withpen pencircle scaled {tm[2]};")
        if x_rotation(p):
            L.append(f'label.bot((btex {mptex(t)} etex) rotated {x_rotation(p)}, ({x:.4f},{F.y0 - 4}));')
        else:
            L.append(f'label.bot(btex {mptex(t)} etex, ({x:.4f},{F.y0 - 4}));')
    for v, t in axis_ticks(p, "y"):
        if v is None:
            L.append(f'label.urt(btex {mptex(t)} etex, ({F.x0},{F.y0 + F.ph}));')
            continue
        y = F.ty(v)
        tm = tick_mark(p, F.pw)
        if tm:
            L.append(f"draw ({F.x0 - tm[0]},{y:.4f})--({F.x0 - tm[1]},{y:.4f}) withpen pencircle scaled {tm[2]};")
        L.append(f'label.lft(btex {mptex(t)} etex, ({F.x0 - 4},{y:.4f}));')
    for i, s in enumerate(p.series):
        rr, gg, bb = (int(s["color"][k:k + 2], 16) / 255 for k in (1, 3, 5))
        col = f"({rr:.4f},{gg:.4f},{bb:.4f})"
        if model.bar_series(s):
            w = s["size"]
            for r in s["rows"]:
                xa, xb, ya, yb = F.tx(r["x"] - w / 2), F.tx(r["x"] + w / 2), F.ty(0.0), F.ty(r["y"])
                L.append(f"fill ({xa:.4f},{ya:.4f})--({xb:.4f},{ya:.4f})--({xb:.4f},{yb:.4f})--({xa:.4f},{yb:.4f})--cycle "
                         f"withcolor {col};")
            L.append(f"def {mp_name(i)}(expr x, y) = fill ((x,y)+(-4,-3))--((x,y)+(4,-3))--((x,y)+(4,3))--((x,y)+(-4,3))--cycle "
                     f"withcolor {col}; enddef;")
            continue
        if model.line_series(s):
            L.append("draw " + "--".join(f"({F.tx(r['x']):.4f},{F.ty(r['y']):.4f})" for r in s["rows"]) +
                     f" withcolor {col} withpen pencircle scaled {n(s['width'])};")
            L.append(f"def {mp_name(i)}(expr x, y) = draw ((x,y)+(-5,0))--((x,y)+(5,0)) withcolor {col} "
                     f"withpen pencircle scaled {n(s['width'])}; enddef;")
            continue
        L.append(mp_marker_def(s, i))
        for r in s["rows"]:
            L.append(f"{mp_name(i)}({F.tx(r['x']):.4f},{F.ty(r['y']):.4f});")
    lx = F.x0 + F.pw + 12 if legend else F.x0 + 10
    ly = F.y0 + F.ph - 12
    for i, s in enumerate(p.series):
        L.append(f"{mp_name(i)}({lx + 5},{ly + 3});")
        L.append(f'label.rt(btex {mptex(s["name"])} etex, ({lx + 11},{ly + 3}));')
        ly -= 13
    # (the page's box exactly: the white frame's pen made each figure half a
    # point larger than the paper, and TeX put a blank page before the first)
    L.append(f"setbounds currentpicture to (0,0)--({n(PAGE_W)},0)--({n(PAGE_W)},{n(PAGE_H)})--(0,{n(PAGE_H)})--cycle;")
    L.append("endfig;")
    return "\n".join(L)


def mptex(t):
    rep = {"\\": "\\textbackslash{}", "&": "\\&", "%": "\\%", "$": "\\$", "#": "\\#", "_": "\\_",
           "{": "\\{", "}": "\\}", "^": "\\^{}", "~": "\\~{}"}
    return "\\sevenrm " * 0 + "".join(rep.get(c, c) for c in t)


def mp_marker_def(s, i):
    kind, geo = shape(s["marker"], s["size"])
    r, g, b = (int(s["color"][k:k + 2], 16) / 255 for k in (1, 3, 5))
    col = f"({r:.4f},{g:.4f},{b:.4f})"
    filled = s["fill"] != "open" and s["marker"] not in model.STROKE_ONLY
    edge = s["fill"] == "filled-with-edge"
    if kind == "circle":
        path = f"fullcircle scaled {2 * geo:.4f} shifted (x,y)"
    elif kind == "poly":
        path = "--".join(f"((x,y)+({dx:.4f},{dy:.4f}))" for dx, dy in geo) + "--cycle"
    else:
        segs = " ".join(f"draw ((x,y)+({a:.4f},{b_:.4f}))--((x,y)+({c:.4f},{d:.4f})) withcolor {col} "
                        "withpen pencircle scaled 1;" for (a, b_), (c, d) in geo)
        return f"def {mp_name(i)}(expr x, y) = {segs} enddef;"
    if filled:
        body = f"fill {path} withcolor {col};"
        if edge:
            body += f" draw {path} withcolor black withpen pencircle scaled 0.8;"
    else:
        body = f"draw {path} withcolor {col} withpen pencircle scaled 0.8;"
    return f"def {mp_name(i)}(expr x, y) = {body} enddef;"


def do_metapost(pages, target, work):
    os.makedirs(work, exist_ok=True)
    nd = [{"id": p.id, "title": p.title, "reason": "MetaPost has no transparency"}
          for p in alpha_pages(pages)]
    skip = {d["id"] for d in nd}
    use = [p for p in pages if p.id not in skip]
    src = ["prologues := 3;", 'outputtemplate := "fig-%c.mps";',
           "verbatimtex \\documentclass{article}\\usepackage[T1]{fontenc}\\usepackage{lmodern}"
           "\\begin{document}\\footnotesize etex"]
    for i, p in enumerate(use, 1):
        src.append(mp_page(p, i))
    src.append("end.")
    with open(os.path.join(work, "graphs.mp"), "w", encoding="utf-8") as f:
        f.write("\n".join(src) + "\n")
    env_ = dict(os.environ, TEX="latex")
    subprocess.run(["mpost", "-interaction=nonstopmode", "-tex=latex", "graphs.mp"], cwd=work,
                   check=True, capture_output=True, timeout=3600, env=env_)
    tex = ["\\documentclass{article}", "\\usepackage{graphicx}",
           f"\\usepackage[paperwidth={n(model.W_IN)}in,paperheight={n(model.H_IN)}in,margin=0pt]{{geometry}}",
           "\\pagestyle{empty}\\setlength{\\parindent}{0pt}\\begin{document}"]
    for i in range(1, len(use) + 1):
        tex.append(f"\\includegraphics{{fig-{i}.mps}}\\newpage")
    tex.append("\\end{document}")
    with open(os.path.join(work, "pages.tex"), "w") as f:
        f.write("\n".join(tex) + "\n")
    subprocess.run(["pdflatex", "-interaction=nonstopmode", "pages.tex"], cwd=work, check=True,
                   capture_output=True, timeout=3600)
    shutil.copyfile(os.path.join(work, "pages.pdf"), target)
    return [(p.id, p.title, "") for p in use], nd


# --------------------------------------------------------------------- Plotly

PLOTLY_SYMBOL = {"circle": "circle", "square": "square", "triangle-up": "triangle-up",
                 "triangle-down": "triangle-down", "diamond": "diamond", "plus": "cross-thin",
                 "cross": "x-thin", "star": "star", "asterisk": "asterisk", "pentagon": "pentagon",
                 "hexagon": "hexagon"}
PX = 96 / 72                      # plotly sizes are px at 96 per inch


def plotly_marker(s):
    sym = PLOTLY_SYMBOL[s["marker"]]
    m = dict(symbol=sym + ("-open" if s["fill"] == "open" and s["marker"] not in model.STROKE_ONLY
                           and not sym.endswith("-thin") and sym != "asterisk" else ""),
             size=s["size"] * PX, color=s["color"], opacity=s.get("alpha", 1.0))
    if s["fill"] == "filled-with-edge":
        m["line"] = dict(color="black", width=0.8 * PX)
    if s["marker"] in model.STROKE_ONLY:
        m["line"] = dict(color=s["color"], width=1.0 * PX)
    if model.default_palette(s):       # (Plotly's colorway picks)
        m.pop("color", None)
        if "line" in m and m["line"].get("color") != "black":
            m["line"].pop("color", None)
    return m


def plotly_scatter_fig(p):
    import plotly.graph_objects as go
    fig = go.Figure()
    for s in p.series:
        xs, ys = [r["x"] for r in s["rows"]], [r["y"] for r in s["rows"]]
        col = {} if model.default_palette(s) else {"color": s["color"]}
        if model.bar_series(s):
            fig.add_trace(go.Bar(x=xs, y=ys, width=[s["size"]] * len(xs), name=s["name"], marker=dict(line=dict(width=0), **col)))
            continue
        if model.line_series(s):
            fig.add_trace(go.Scatter(x=xs, y=ys, mode="lines", name=s["name"], cliponaxis=False,
                                     line=dict(width=s["width"] * PX, **col)))
            continue
        fig.add_trace(go.Scatter(x=xs, y=ys,
                                 mode="markers", name=s["name"], marker=plotly_marker(s),
                                 cliponaxis=False))
    ax = {}
    for k, lim, sc in (("xaxis", p.xlim, p.xscale), ("yaxis", p.ylim, p.yscale)):
        if sc == "log":
            ax[k] = dict(type="log", range=[math.log10(lim[0]), math.log10(lim[1])],
                         exponentformat="e")
        else:
            ax[k] = dict(range=list(lim), exponentformat="e")
        ax[k].update(showline=True, linecolor="black", ticks="outside", mirror=True,
                     zeroline=False, showgrid=False)
    t = model.ticks(p)
    if t is not None:
        # pdf-habits.sh's tick probes (no crossing ticks: outside)
        for k, ts in (("xaxis", t.x), ("yaxis", t.y)):
            ax[k].update(tickmode="array", tickvals=[v for v, _ in ts], ticktext=[s for _, s in ts],
                         ticks="" if t.bare else "inside" if t.marks == "in" else "outside",
                         tickwidth=t.width * PX, showgrid=t.grid, gridcolor="#b0b0b0")
        if t.rotation:
            ax["xaxis"]["tickangle"] = -t.rotation
    fig.update_layout(title=dict(text=p.title, x=0.5), showlegend=True, **ax)
    return fig


def plotly_kinds_fig(p):
    import plotly.graph_objects as go
    k = p.variant
    S = p.series
    fig = go.Figure()
    if k in ("symlog", "logit", "probit", "sqrt", "reciprocal"):
        return None, "Plotly has no such axis"
    if k == "polar":
        for s in S:
            fig.add_trace(go.Scatterpolar(theta=[r["x"] for r in s["rows"]], r=[r["y"] for r in s["rows"]],
                                          mode="lines+markers" if s["name"] == "rose" else "markers",
                                          name=s["name"]))
        fig.update_layout(polar=dict(radialaxis=dict(range=[0, 10])))
    elif k == "radar":
        for s in S:
            th = [r["label"] for r in s["rows"]]
            rr = [r["y"] for r in s["rows"]]
            fig.add_trace(go.Scatterpolar(theta=th + th[:1], r=rr + rr[:1], fill="toself", name=s["name"]))
        fig.update_layout(polar=dict(radialaxis=dict(range=[0, 100]), angularaxis=dict(direction="clockwise", rotation=90)))
    elif k == "ridgeline":
        peak = max(r["y"] for s in S for r in s["rows"])
        for i, s in enumerate(S):
            xs = [r["x"] for r in s["rows"]]
            fig.add_trace(go.Scatter(x=xs, y=[i] * len(xs), mode="lines", line=dict(width=0), showlegend=False))
            fig.add_trace(go.Scatter(x=xs, y=[i + r["y"] / peak * 1.6 for r in s["rows"]], fill="tonexty",
                                     mode="lines", name=s["name"], line=dict(color="black", width=1)))
        fig.update_yaxes(tickvals=list(range(len(S))), ticktext=[s["name"] for s in S])
    elif k == "marimekko":
        widths = [r["size"] for r in S[0]["rows"]]
        lefts = [sum(widths[:i]) for i in range(len(widths))]
        for s in S:
            fig.add_trace(go.Bar(x=[l + w / 2 for l, w in zip(lefts, widths)], y=[r["y"] for r in s["rows"]],
                                 width=widths, name=s["name"]))
        fig.update_layout(barmode="stack")
        fig.update_xaxes(tickvals=[l + w / 2 for l, w in zip(lefts, widths)], ticktext=[r["label"] for r in S[0]["rows"]])
    elif k == "variable-width":
        rows = S[0]["rows"]
        widths = [r["size"] for r in rows]
        lefts = [sum(widths[:i]) for i in range(len(widths))]
        fig.add_trace(go.Bar(x=[l + w / 2 for l, w in zip(lefts, widths)], y=[r["y"] for r in rows], width=widths))
        fig.update_xaxes(tickvals=[l + w / 2 for l, w in zip(lefts, widths)], ticktext=[r["label"] for r in rows])
    elif k == "bubble":
        for s in S:
            fig.add_trace(go.Scatter(x=[r["x"] for r in s["rows"]], y=[r["y"] for r in s["rows"]], mode="markers",
                                     name=s["name"], marker=dict(size=[r["size"] for r in s["rows"]], sizemode="area",
                                                                 sizeref=12500 / 40 ** 2, opacity=0.6)))
        fig.update_xaxes(range=[0, 100])
        fig.update_yaxes(range=[0, 100])
    elif k in ("candlestick", "ohlc"):
        rows = S[0]["rows"]
        cls = go.Candlestick if k == "candlestick" else go.Ohlc
        fig.add_trace(cls(x=[r["label"] for r in rows], open=[r["open"] for r in rows], high=[r["high"] for r in rows],
                          low=[r["low"] for r in rows], close=[r["close"] for r in rows]))
        fig.update_layout(xaxis_rangeslider_visible=False)
    elif k == "waterfall":
        rows = sorted(((r["_order"], r["label"], s["name"], r["y"]) for s in S for r in s["rows"]))
        fig.add_trace(go.Waterfall(x=[r[1] for r in rows], y=[r[3] for r in rows],
                                   measure=["absolute" if r[2] == "total" else "relative" for r in rows]))
    elif k == "parallel":
        names = [r["label"] for r in S[0]["rows"]]
        dims = [dict(label=nm, values=[s["rows"][i]["y"] for s in S]) for i, nm in enumerate(names)]
        fig.add_trace(go.Parcoords(dimensions=dims))
    elif k in ("slope", "dumbbell"):
        for s in S:
            fig.add_trace(go.Scatter(x=[r["x"] for r in s["rows"]], y=[r["y"] for r in s["rows"]],
                                     mode="lines+markers", name=s["name"]))
        if k == "dumbbell":
            fig.update_yaxes(autorange="reversed")
    elif k == "hexbin":
        xs = [r["x"] for s in S if s["name"] != "anchor" for r in s["rows"]]
        ys = [r["y"] for s in S if s["name"] != "anchor" for r in s["rows"]]
        fig.add_trace(go.Histogram2d(x=xs, y=ys, nbinsx=20, nbinsy=20, colorscale="Viridis"))
        return fig, "rectangular bins (Plotly has no hexagonal bins)"
    elif k == "ternary":
        for s in S:
            fig.add_trace(go.Scatterternary(a=[r["x"] for r in s["rows"]], b=[r["y"] for r in s["rows"]],
                                            c=[r["z"] for r in s["rows"]], mode="markers", name=s["name"]))
    fig.update_layout(title=dict(text=p.title, x=0.5))
    return fig, "parallel-coordinate lines may be a picture" if k == "parallel" else ""


PLOTLY_READY = "return !!document.querySelector('.plotly-graph-div .main-svg')"
PLOTLY_SVG_JS = ("var cb = arguments[arguments.length - 1];"
                 "var gd = document.querySelector('.plotly-graph-div');"
                 "Plotly.toImage(gd, {format: 'svg', width: %d, height: %d})"
                 ".then(cb).catch(function (e) { cb('ERROR ' + e); });")


def plotly_browser(fig, route, out_file, work, n_):
    """Draw a figure without Kaleido: plotly.js in the selenium browser.  pdf: the page
    printed by the browser; svg: Plotly.toImage, as Kaleido does it."""
    w, h = int(PAGE_W * PX), int(PAGE_H * PX)
    html = os.path.join(work, f"p{n_:03d}.html")
    text = fig.to_html(full_html=True, include_plotlyjs=True, config={"staticPlot": True})
    text = text.replace("<head>", "<head>" + page_style(PAGE_W, PAGE_H), 1)
    with open(html, "w", encoding="utf-8") as f:
        f.write(text)
    if route == "svg":
        d, _ = selenium_driver()
        d.get("file://" + os.path.abspath(html))
        wait_for(d, PLOTLY_READY)
        d.set_script_timeout(600)
        url = d.execute_async_script(PLOTLY_SVG_JS % (w, h))
        if not isinstance(url, str) or not url.startswith("data:"):
            raise RuntimeError(f"Plotly.toImage failed: {str(url)[:200]}")
        head, body = url.split(",", 1)
        svg = base64.b64decode(body).decode("utf-8") if ";base64" in head else urllib.parse.unquote(body)
        with open(out_file, "w", encoding="utf-8") as f:
            f.write(svg)
    else:
        browser_pdf(html, out_file, PAGE_W, PAGE_H, PLOTLY_READY)


def kaleido_missing(e):
    t = f"{type(e).__name__} {e}".lower()
    return "chrome" in t or "kaleido" in t or "browser" in t


def do_plotly(pages, route, target, work):
    """Kaleido first; when it cannot run (Kaleido 1.x needs Chrome), plotly.js in a
    browser driven by selenium.  Returns (drawn, nd, how) with how = 'kaleido' or the
    browser's name."""
    drawn, nd, pieces = [], [], []
    os.makedirs(work, exist_ok=True)
    how = "kaleido"
    try:
        import kaleido  # noqa: F401
    except ImportError:
        how = None
    for p in pages:
        note = ""
        if p.suite == "kinds":
            fig, note = plotly_kinds_fig(p)
            if fig is None:
                nd.append({"id": p.id, "title": p.title, "reason": note})
                continue
        else:
            fig = plotly_scatter_fig(p)
        dflt = any(model.default_palette(s) for s in p.series)
        fig.update_layout(width=PAGE_W * PX, height=PAGE_H * PX, template="plotly" if dflt else "simple_white",
                          font=dict(size=10 * PX))
        if route == "svg":
            os.makedirs(target, exist_ok=True)
            out_file = os.path.join(target, f"p{p.n:02d}.svg")
        else:
            out_file = os.path.join(work, f"p{p.n:03d}.pdf")
        if how == "kaleido":
            try:
                fig.write_image(out_file, format=route)
            except Exception as e:
                if not kaleido_missing(e):
                    raise
                print(f"Kaleido cannot run ({str(e).strip().splitlines()[0][:200]}): plotly.js in a browser instead",
                      file=sys.stderr)
                how = None
        if how != "kaleido":
            if how is None:
                try:
                    how = selenium_driver()[1]
                except MissingTool as e:
                    raise MissingTool(f"Kaleido cannot run without Chrome (run plotly_get_chrome), and {e}")
            plotly_browser(fig, route, out_file, work, p.n)
        if route != "svg":
            pieces.append(out_file)
        drawn.append((p.id, p.title, note))
    if pieces:
        util.join_pdfs(pieces, target)
    return drawn, nd, how or "kaleido"


# ---------------------------------------------------------------------- Bokeh

BOKEH_MARKER = {"circle": "circle", "square": "square", "triangle-up": "triangle",
                "triangle-down": "inverted_triangle", "diamond": "diamond", "plus": "cross",
                "cross": "x", "star": "star", "asterisk": "asterisk", "hexagon": "hex",
                "pentagon": None}


def do_bokeh(pages, target, work):
    from bokeh.plotting import figure
    from bokeh.models import Range1d, Legend
    from bokeh.io import export_svg
    from bokeh.embed import file_html
    from bokeh.resources import INLINE
    os.makedirs(target, exist_ok=True)
    os.makedirs(work, exist_ok=True)
    drawn = []
    chrome = find_chrome()
    state = {}
    for p in pages:
        f = figure(width=int(PAGE_W * PX), height=int(PAGE_H * PX), output_backend="svg",
                   title=p.title, x_axis_type=p.xscale, y_axis_type=p.yscale,
                   x_range=Range1d(*p.xlim), y_range=Range1d(*p.ylim), toolbar_location=None)
        t = model.ticks(p)
        if t is not None:
            # pdf-habits.sh's tick probes
            for axis, grid, ts in ((f.xaxis, f.xgrid, t.x), (f.yaxis, f.ygrid, t.y)):
                axis.ticker = [v for v, _ in ts]
                axis.major_label_overrides = dict(ts)
                axis.major_tick_out = 0 if t.bare or t.marks == "in" else 6
                axis.major_tick_in = 6 if t.marks in ("in", "both") else 0
                axis.major_tick_line_width = t.width * PX
                axis.minor_tick_line_color = None
                if not t.grid:
                    grid.grid_line_color = None
            if t.rotation:
                f.xaxis.major_label_orientation = math.radians(t.rotation)
        notes = []
        items = []
        for s in p.series:
            xs_, ys_ = [r_["x"] for r_ in s["rows"]], [r_["y"] for r_ in s["rows"]]
            # (TP_PALETTE=default: Bokeh's own colour, #1f77b4 for every glyph)
            col = "#1f77b4" if model.default_palette(s) else s["color"]
            if model.bar_series(s):
                r = f.vbar(x=xs_, top=ys_, bottom=0, width=s["size"], fill_color=col, line_color=None)
                items.append((s["name"], [r]))
                continue
            if model.line_series(s):
                r = f.line(xs_, ys_, line_color=col, line_width=s["width"] * PX)
                items.append((s["name"], [r]))
                continue
            mk = BOKEH_MARKER.get(s["marker"])
            if mk is None:
                mk = "circle"
                notes.append(f"no {s['marker']} marker in Bokeh: drawn as circles")
            filled = s["fill"] != "open" and s["marker"] not in model.STROKE_ONLY
            r = f.scatter(xs_, ys_, marker=mk,
                          size=s["size"] * PX, fill_color=col if filled else None,
                          line_color="black" if s["fill"] == "filled-with-edge" else col,
                          alpha=s.get("alpha", 1.0))
            items.append((s["name"], [r]))
        f.add_layout(Legend(items=items), "right" if p.suite == "sigdigits" else "center")
        svg = os.path.join(target, f"p{p.n:02d}.svg")
        try:
            try:
                if "driver" in state:
                    export_svg(f, filename=svg, webdriver=state["driver"])
                else:
                    export_svg(f, filename=svg)
                route = state.get("route", "Bokeh SVG backend, export_svg (selenium)")
            except Exception as e:
                # Bokeh looks only for geckodriver or chromedriver on PATH: give it our own driver
                if "driver" in state or not ("driver" in str(e).lower() or "browser" in str(e).lower()
                                             or "firefox" in str(e).lower()):
                    raise
                d, name = selenium_driver()
                state["driver"] = d
                state["route"] = f"Bokeh SVG backend, export_svg with a headless {name.title()} (selenium)"
                export_svg(f, filename=svg, webdriver=d)
                route = state["route"]
        except MissingTool:
            if not chrome:
                raise
            html = os.path.join(work, f"p{p.n:02d}.html")
            with open(html, "w", encoding="utf-8") as h:
                h.write(file_html(f, INLINE, p.title))
            pdf = os.path.join(work, f"p{p.n:02d}.pdf")
            subprocess.run([chrome, "--headless=new", "--no-sandbox", "--disable-gpu",
                            "--no-pdf-header-footer", f"--print-to-pdf={pdf}", html], check=True,
                           capture_output=True, timeout=600)
            route = "Bokeh SVG backend in HTML, printed by headless Chrome"
        drawn.append((p.id, p.title, "; ".join(notes + [route])))
    return drawn, []


# ----------------------------------------------------------------------- Vega

VEGA_SHAPE = {"circle": "circle", "square": "square", "triangle-up": "triangle-up",
              "triangle-down": "triangle-down", "diamond": "diamond", "plus": "cross",
              "cross": "M-1,-1L1,1M-1,1L1,-1", "star": "M0,-1L0.24,-0.31L0.95,-0.31L0.38,0.12L0.59,0.81L0,0.38L-0.59,0.81L-0.38,0.12L-0.95,-0.31L-0.24,-0.31Z",
              "asterisk": "M0,-1L0,1M-0.87,-0.5L0.87,0.5M-0.87,0.5L0.87,-0.5",
              "pentagon": "M0,-1L0.95,-0.31L0.59,0.81L-0.59,0.81L-0.95,-0.31Z",
              "hexagon": "M0,-1L0.87,-0.5L0.87,0.5L0,1L-0.87,0.5L-0.87,-0.5Z"}


def vega_spec(p):
    layers = []
    for s in p.series:
        filled = s["fill"] != "open" and s["marker"] not in model.STROKE_ONLY
        xsc = {"type": p.xscale, "domain": list(p.xlim), "nice": False, "zero": False}
        ysc = {"type": p.yscale, "domain": list(p.ylim), "nice": False, "zero": False}
        dflt = model.default_palette(s)
        # (TP_PALETTE=default: colour by series, Vega-Lite's own scheme)
        colour_enc = {"color": {"field": "series", "type": "nominal"}} if dflt else {}
        if model.bar_series(s) or model.line_series(s):
            w = s.get("size", 0.6)
            vals = [{"x": r["x"], "y": r["y"], "x0": r["x"] - w / 2, "x1": r["x"] + w / 2, "y0": 0.0,
                     "series": s["name"]} for r in s["rows"]]
            if model.bar_series(s):
                mark = {"type": "rect", "clip": False, "strokeWidth": 0}
                enc = {"x": {"field": "x0", "type": "quantitative", "scale": xsc}, "x2": {"field": "x1"},
                       "y": {"field": "y0", "type": "quantitative", "scale": ysc}, "y2": {"field": "y"}}
            else:
                mark = {"type": "line", "clip": False, "strokeWidth": s["width"]}
                enc = {"x": {"field": "x", "type": "quantitative", "scale": xsc},
                       "y": {"field": "y", "type": "quantitative", "scale": ysc},
                       "order": {"field": "i", "type": "quantitative"}}
                for i, v in enumerate(vals):
                    v["i"] = i
            if not dflt:
                mark["color"] = s["color"]
            layers.append({"data": {"values": vals}, "mark": mark, "encoding": dict(enc, **colour_enc)})
            continue
        layers.append({
            "data": {"values": [{"x": r["x"], "y": r["y"], "series": s["name"]} for r in s["rows"]]},
            "mark": dict({"type": "point", "shape": VEGA_SHAPE[s["marker"]], "filled": filled,
                          "size": (s["size"]) ** 2, "opacity": s.get("alpha", 1.0),
                          "clip": False, "strokeWidth": 1}, **({} if dflt else {"color": s["color"]})),
            "encoding": dict({
                "x": {"field": "x", "type": "quantitative", "scale": xsc},
                "y": {"field": "y", "type": "quantitative", "scale": ysc},
                "shape": {"field": "series", "type": "nominal",
                          "legend": {"orient": "right" if p.suite == "sigdigits" else "top-left"}}}, **colour_enc)})
    t = model.ticks(p)
    if t is not None:
        # pdf-habits.sh's tick probes (no crossing ticks: outward)
        for ly in layers:
            for k, ts in (("x", t.x), ("y", t.y)):
                a = {"values": [v for v, _ in ts], "format": ".10~g", "ticks": not t.bare, "tickWidth": t.width, "grid": t.grid,
                     "tickSize": -5 if t.marks == "in" else 5}
                if k == "x" and t.rotation:
                    a["labelAngle"] = -t.rotation
                ly["encoding"][k]["axis"] = a
    return {"$schema": "https://vega.github.io/schema/vega-lite/v5.json", "title": p.title,
            "width": 330 if p.suite == "sigdigits" else 400, "height": 260, "layer": layers,
            "config": {"font": "Helvetica"}}


def do_vega(pages, route, target, work):
    os.makedirs(work, exist_ok=True)
    drawn, pieces = [], []
    for p in pages:
        spec = vega_spec(p)
        if route in ("pdf", "svg"):
            import vl_convert as vlc
            if route == "svg":
                os.makedirs(target, exist_ok=True)
                with open(os.path.join(target, f"p{p.n:02d}.svg"), "w", encoding="utf-8") as f:
                    f.write(vlc.vegalite_to_svg(spec))
            else:
                f = os.path.join(work, f"p{p.n:03d}.pdf")
                with open(f, "wb") as h:
                    h.write(vlc.vegalite_to_pdf(spec))
                pieces.append(f)
        else:     # vega-cli
            js = os.path.join(work, f"p{p.n:03d}.vl.json")
            with open(js, "w") as h:
                json.dump(spec, h)
            vg = js.replace(".vl.json", ".vg.json")
            with open(vg, "w") as h:
                subprocess.run(["vl2vg", js], stdout=h, check=True, timeout=600)
            f = os.path.join(work, f"p{p.n:03d}.pdf")
            subprocess.run(["vg2pdf", vg, f], check=True, timeout=600)
            pieces.append(f)
        drawn.append((p.id, p.title, ""))
    if pieces:
        util.join_pdfs(pieces, target)
    return drawn, []


# ------------------------------------------------------------ MATLAB / Octave

M_MARK = {"circle": "o", "square": "s", "triangle-up": "^", "triangle-down": "v", "diamond": "d",
          "plus": "+", "cross": "x", "star": "p", "asterisk": "*", "pentagon": "p", "hexagon": "h"}


def m_script(pages, outdir, tool, suite, visible=False):
    """One .m script that draws every page and exports it each way.

    Each page is drawn inside try/catch, so one page a toolkit cannot draw does not
    stop the others: a failure is written to failed-pNNN.txt.  Transparency is set
    after the scatter is made, and a toolkit without MarkerFaceAlpha (gnuplot)
    draws the page opaque and writes noalpha-pNNN.txt.  fltk prints only visible
    figures, so visible=True is used for it."""
    vis = "on" if visible else "off"
    L = ["function draw_pages()", f"set(0, 'DefaultFigureVisible', '{vis}');",
         f"outdir = '{outdir}';"]
    for p in pages:
        L.append(f"% page {p.n}: {p.title}")
        L.append("try")
        L.append(f"  f = figure('Visible', '{vis}', 'Units', 'inches', 'Position', [0 0 {n(model.W_IN)} {n(model.H_IN)}], "
                 "'PaperUnits', 'inches', 'PaperSize', [7 5], 'PaperPosition', [0 0 7 5]);")
        L.append("  ax = axes('Position', [0.12 0.12 0.6 0.76]); hold(ax, 'on'); box(ax, 'on');")
        for i, s_ in enumerate(p.series):
            xs = " ".join(n(r["x"]) for r in s_["rows"])
            ys = " ".join(n(r["y"]) for r in s_["rows"])
            c = s_["color"]
            rgb = "[" + " ".join(f"{int(c[k:k + 2], 16) / 255:.4f}" for k in (1, 3, 5)) + "]"
            if model.default_palette(s_):
                # (the axes' own ColorOrder: MATLAB's or Octave's default colours)
                L.append(f"  co = get(ax, 'ColorOrder'); c{i} = co(mod({i}, size(co, 1)) + 1, :);")
                rgb = f"c{i}"
            if model.bar_series(s_):
                L.append(f"  bar(ax, [{xs}], [{ys}], {n(s_['size'])}, 'FaceColor', {rgb}, 'EdgeColor', 'none', "
                         f"'DisplayName', '{s_['name']}');")
                continue
            if model.line_series(s_):
                L.append(f"  plot(ax, [{xs}], [{ys}], 'LineStyle', '-', 'Marker', 'none', 'Color', {rgb}, "
                         f"'LineWidth', {n(s_['width'])}, 'DisplayName', '{s_['name']}', 'Clipping', 'off');")
                continue
            filled = s_["fill"] != "open" and s_["marker"] not in model.STROKE_ONLY
            face = rgb if filled else "'none'"
            edge = "'k'" if s_["fill"] == "filled-with-edge" else rgb
            if s_.get("alpha", 1.0) != 1.0:
                L.append(f"  h = scatter(ax, [{xs}], [{ys}], {(s_['size']) ** 2:.4f}, 'Marker', '{M_MARK[s_['marker']]}', "
                         f"'MarkerFaceColor', {face if filled else rgb}, 'MarkerEdgeColor', 'none', "
                         f"'DisplayName', '{s_['name']}');")
                L.append(f"  try; set(h, 'MarkerFaceAlpha', {n(s_['alpha'])}); "
                         f"catch; note_page(outdir, 'noalpha', {p.n}, 'MarkerFaceAlpha not supported'); end")
            else:
                L.append(f"  plot(ax, [{xs}], [{ys}], 'LineStyle', 'none', 'Marker', '{M_MARK[s_['marker']]}', "
                         f"'MarkerSize', {n(s_['size'])}, 'MarkerFaceColor', {face}, "
                         f"'MarkerEdgeColor', {edge}, 'DisplayName', '{s_['name']}', 'Clipping', 'off');")
        L.append(f"  xlim(ax, [{n(p.xlim[0])} {n(p.xlim[1])}]); ylim(ax, [{n(p.ylim[0])} {n(p.ylim[1])}]);")
        if p.xscale == "log":
            L.append("  set(ax, 'XScale', 'log');")
        if p.yscale == "log":
            L.append("  set(ax, 'YScale', 'log');")
        t = model.ticks(p)
        if t is not None:
            # pdf-habits.sh's tick probes (the ticks are as wide as the axes)
            for k, ts in (("X", t.x), ("Y", t.y)):
                L.append(f"  set(ax, '{k}Tick', [{' '.join(n(v) for v, _ in ts)}], '{k}TickLabel', "
                         "{" + ", ".join(f"'{s_}'" for _, s_ in ts) + "});")
            if t.bare:
                L.append("  set(ax, 'TickLength', [0 0]);")
            L.append(f"  set(ax, 'TickDir', '{'in' if t.marks == 'in' else 'out'}');")
            if t.marks == "both":
                L.append("  try; set(ax, 'TickDir', 'both'); catch; end")
            if t.width != 0.8:
                L.append(f"  set(ax, 'LineWidth', {n(t.width)});")
            if t.rotation:
                L.append(f"  try; set(ax, 'XTickLabelRotation', {t.rotation}); catch; end")
            if t.grid:
                L.append("  grid(ax, 'on');")
        L.append(f"  title(ax, '{p.title.replace(chr(39), '')}');")
        L.append("  legend(ax, 'Location', 'northeastoutside');" if p.suite == "sigdigits"
                 else "  legend(ax, 'Location', 'northwest');")
        L.append(f"  export_page(f, outdir, {p.n});")
        L.append("catch err")
        L.append(f"  note_page(outdir, 'failed', {p.n}, err.message);")
        L.append("end")
        L.append("close all;")
    L.append("end")
    L += ["function note_page(outdir, what, n, msg)",
          "  fid = fopen(fullfile(outdir, sprintf('%s-p%03d.txt', what, n)), 'w');",
          "  fprintf(fid, '%s', msg); fclose(fid);",
          "end"]
    if tool == "matlab":
        L += ["function export_page(f, outdir, n)",
              "  print(f, fullfile(outdir, sprintf('printvector-p%03d', n)), '-dpdf', '-vector');",
              "  exportgraphics(f, fullfile(outdir, sprintf('exportgraphics-p%03d.pdf', n)), 'ContentType', 'vector');",
              "  print(f, fullfile(outdir, sprintf('svg-p%02d', n)), '-dsvg');",
              "end"]
    else:
        L += ["function export_page(f, outdir, n)",
              "  print(f, fullfile(outdir, sprintf('print-p%03d.pdf', n)), '-dpdf');",
              "  print(f, fullfile(outdir, sprintf('svg-p%02d.svg', n)), '-dsvg');",
              "end"]
    return "\n".join(L) + "\n"


def collect_pages(pages, d, prefix):
    """The pages a MATLAB or Octave run printed: (files, drawn, not_drawn)."""
    files, drawn, nd = [], [], []
    for p in pages:
        f = os.path.join(d, f"{prefix}-p{p.n:03d}.pdf")
        why = ""
        fp = os.path.join(d, f"failed-p{p.n:03d}.txt")
        if os.path.exists(fp):
            why = open(fp, encoding="utf-8", errors="replace").read().strip()
        if os.path.exists(f) and os.path.getsize(f) and not why:
            note = ""
            if os.path.exists(os.path.join(d, f"noalpha-p{p.n:03d}.txt")):
                note = "drawn opaque: this toolkit has no MarkerFaceAlpha"
            files.append(f)
            drawn.append((p.id, p.title, note))
        else:
            nd.append({"id": p.id, "title": p.title, "reason": why or "not printed"})
    return files, drawn, nd


def octave_env():
    """gnuplot (Octave's gnuplot toolkit) needs a UTF-8 locale for the degree sign."""
    env = dict(os.environ)
    loc = subprocess.run(["locale", "-a"], capture_output=True, text=True).stdout.split()
    for cand in ("C.UTF-8", "C.utf8", "en_US.UTF-8", "en_US.utf8", "en_GB.UTF-8", "en_GB.utf8"):
        if cand in loc:
            env["LC_ALL"] = env["LANG"] = cand
            break
    return env


def copy_svgs(pages, drawn, src_dir, svgdir, tool, suite, route):
    """SVG pieces of the drawn pages, for the svg step."""
    ids = {d[0] for d in drawn}
    os.makedirs(svgdir, exist_ok=True)
    got = []
    for p in pages:
        f = os.path.join(src_dir, f"svg-p{p.n:02d}.svg")
        if p.id in ids and os.path.exists(f):
            shutil.copyfile(f, os.path.join(svgdir, f"p{p.n:02d}.svg"))
            got.append(next(d for d in drawn if d[0] == p.id))
    with open(svgdir + ".drawn.json", "w") as fh:
        json.dump({"drawn": got, "not_drawn": [], "suite": suite, "tool": tool,
                   "route": route, "drawing": ""}, fh)


def do_matlab_octave(tool, pages, suite, out, work):
    os.makedirs(work, exist_ok=True)
    build = os.environ.get("TP_BUILD", work)
    drawing = "points: plot() markers (scatter() for transparency); colours: tab10"
    made = 0
    if tool == "matlab":
        with open(os.path.join(work, "draw_pages.m"), "w") as f:
            f.write(m_script(pages, work, tool, suite))
        subprocess.run(["matlab", "-batch", f"cd('{work}'); draw_pages"], timeout=7200)
        for prefix, variant, route in (("printvector", "printvector", "MATLAB print -dpdf -vector"),
                                       ("exportgraphics", "exportgraphics", "MATLAB exportgraphics (vector)")):
            files, drawn, nd = collect_pages(pages, work, prefix)
            if files:
                tgt = os.path.join(out, "matlab", f"matlab-{variant}-{suite}.pdf")
                os.makedirs(os.path.dirname(tgt), exist_ok=True)
                util.join_pdfs(files, tgt)
                util.register(tgt, tool, variant, route, suite, drawn=drawn, not_drawn=nd, drawing=drawing, out=out)
                made += 1
                if variant == "printvector":
                    copy_svgs(pages, drawn, work, os.path.join(build, "pieces", "matlab", f"matlab-svg-{suite}"),
                              tool, suite, "MATLAB print -dsvg")
    else:
        toolkits = subprocess.run(["octave", "--no-gui", "--quiet", "--eval",
                                   "disp(strjoin(available_graphics_toolkits(), ' '))"],
                                  capture_output=True, text=True, timeout=300, env=octave_env()).stdout.split()
        svg_done = False
        for tk in toolkits or ["qt"]:
            d = os.path.join(work, tk)
            os.makedirs(d, exist_ok=True)
            visible = tk == "fltk"          # fltk prints only visible figures
            cmd = ["octave", "--no-gui", "--quiet", "--eval", f"graphics_toolkit('{tk}'); cd('{d}'); draw_pages"]
            if not os.environ.get("DISPLAY"):
                if shutil.which("xvfb-run"):
                    cmd = ["xvfb-run", "-a"] + cmd
                elif tk in ("fltk", "qt"):
                    print(f"SKIP octave {tk}: no display and no xvfb-run", flush=True)
                    continue
            with open(os.path.join(d, "draw_pages.m"), "w") as f:
                f.write(m_script(pages, d, tool, suite, visible=visible))
            subprocess.run(cmd, timeout=7200, env=octave_env())
            files, drawn, nd = collect_pages(pages, d, "print")
            print(f"octave {tk}: {len(drawn)} pages printed, {len(nd)} not", flush=True)
            if not files:
                continue
            tgt = os.path.join(out, "octave", f"octave-{tk}-{suite}.pdf")
            os.makedirs(os.path.dirname(tgt), exist_ok=True)
            util.join_pdfs(files, tgt)
            util.register(tgt, tool, tk, f"GNU Octave, {tk} toolkit, print -dpdf" +
                          (" (figures visible: fltk prints no hidden figure)" if visible else ""),
                          suite, drawn=drawn, not_drawn=nd, drawing=drawing, out=out)
            made += 1
            if not svg_done:
                copy_svgs(pages, drawn, d, os.path.join(build, "pieces", "octave", f"octave-svg-{suite}"),
                          tool, suite, f"GNU Octave, {tk} toolkit, print -dsvg")
                svg_done = True
    if not made:
        raise MissingTool(f"{tool} printed no page: see the failed-pNNN.txt files in {work}")


# --------------------------------------------------------------------- ngspice

def do_spice(pages, target, work):
    os.makedirs(work, exist_ok=True)
    nd = [{"id": p.id, "title": p.title, "reason": "ngspice has no transparency"} for p in alpha_pages(pages)]
    skip = {d["id"] for d in nd}
    pieces, drawn = [], []
    for p in pages:
        if p.id in skip:
            continue
        pts = sorted((r["x"], r["y"]) for s in p.series for r in s["rows"])
        raw = os.path.join(work, f"p{p.n:03d}.raw")
        with open(raw, "w") as f:
            f.write(f"Title: {p.title}\nDate: 2026-01-01\nPlotname: page{p.n}\nFlags: real\n"
                    f"No. Variables: 2\nNo. Points: {len(pts)}\nVariables:\n\t0\tx\tvoltage\n"
                    "\t1\ty\tvoltage\nValues:\n")
            for i, (x, y) in enumerate(pts):
                f.write(f" {i}\t{x!r}\n\t{y!r}\n")
        ps = os.path.join(work, f"p{p.n:03d}.ps")
        cmds = (f"load {raw}\nset hcopydevtype=postscript\nset hcopypscolor=1\n"
                f"set pointchars='o'\nset hcopywidth=504\nset hcopyheight=360\n"
                f"hardcopy {ps} y vs x pointplot"
                f"{' xlog' if p.xscale == 'log' else ''}{' ylog' if p.yscale == 'log' else ''} "
                f"xlimit {n(p.xlim[0])} {n(p.xlim[1])} ylimit {n(p.ylim[0])} {n(p.ylim[1])} "
                f"title '{p.title}'\nquit\n")
        cf = os.path.join(work, f"p{p.n:03d}.cmd")
        with open(cf, "w") as f:
            f.write(cmds)
        subprocess.run(["ngspice", "-b", "-p"], stdin=open(cf), cwd=work, capture_output=True, timeout=600)
        if os.path.exists(ps):
            pdf = ps[:-3] + ".pdf"
            subprocess.run(["gs", "-q", "-dNOPAUSE", "-dBATCH", "-dSAFER", "-sDEVICE=pdfwrite",
                            f"-sOutputFile={pdf}", ps], check=True, timeout=600)
            pieces.append(pdf)
            drawn.append((p.id, p.title, "one vector pair: the series are not told apart"))
        else:
            nd.append({"id": p.id, "title": p.title, "reason": "ngspice wrote no hardcopy"})
    if pieces:
        util.join_pdfs(pieces, target)
    return drawn, nd


# ---------------------------------------------------------------------- Origin

def do_origin(pages, out, suite):
    d = os.path.join(out, "_external", "origin")
    os.makedirs(d, exist_ok=True)
    L = ["# Origin (Windows): run in Origin's Python console or with originpro installed.",
         "# Draws every page as an XY scatter and exports one PDF per page.",
         "import originpro as op", "pages = ["]
    for p in pages:
        L.append(f"  ({p.title!r}, {list(p.xlim)!r}, {list(p.ylim)!r}, {p.xscale!r}, {p.yscale!r}, [")
        for s in p.series:
            L.append(f"    ({s['name']!r}, {[r['x'] for r in s['rows']]!r}, {[r['y'] for r in s['rows']]!r}),")
        L.append("  ]),")
    L += ["]", "for i, (title, xl, yl, xs, ys, series) in enumerate(pages, 1):",
          "    wks = op.new_sheet('w', lname=f'page{i}')",
          "    g = op.new_graph(template='scatter', lname=f'page{i}')",
          "    lay = g[0]",
          "    for k, (name, x, y) in enumerate(series):",
          "        wks.from_list(2 * k, x, lname=name + ' x')",
          "        wks.from_list(2 * k + 1, y, lname=name)",
          "        lay.add_plot(wks, coly=2 * k + 1, colx=2 * k, type='s')",
          "    lay.set_xlim(*xl); lay.set_ylim(*yl)",
          "    if xs == 'log': lay.xscale = 2",
          "    if ys == 'log': lay.yscale = 2",
          "    g.save_fig(f'origin-{i:02d}.pdf', type='pdf')"]
    with open(os.path.join(d, f"{suite}_origin.py"), "w") as f:
        f.write("\n".join(L) + "\n")


# ------------------------------------------------------------------------ main

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--build", required=True)
    ap.add_argument("--csv", required=True)
    ap.add_argument("--kinds", default="")
    ap.add_argument("--tool", required=True)
    ap.add_argument("--route", required=True)
    ap.add_argument("--suite", required=True)
    a = ap.parse_args()
    name = f"{a.tool}-{a.route}-{a.suite}"
    note = os.path.join(a.build, "work", name)
    for ext in (".skip", ".target"):
        if os.path.exists(note + ext):
            os.remove(note + ext)
    try:
        run(a)
    except MissingTool as e:
        os.makedirs(os.path.dirname(note), exist_ok=True)
        with open(note + ".skip", "w", encoding="utf-8") as f:
            f.write(str(e) + "\n")
        print(f"SKIP {name}: {e}", file=sys.stderr)
        sys.exit(3)


def run(a):
    pages = model.load(a.csv, a.kinds, suites=(a.suite,))[a.suite]
    tool, route, suite = a.tool, a.route, a.suite
    name = f"{tool}-{route}-{suite}"
    target = os.path.join(a.out, tool, name + ".pdf")
    pieces = os.path.join(a.build, "pieces", tool, name)
    work = os.path.join(a.build, "work", name)
    shutil.rmtree(work, ignore_errors=True)
    if tool == "origin":
        do_origin(pages, a.out, suite)
        return
    os.makedirs(os.path.dirname(target), exist_ok=True)
    svg_out = route.endswith("svg")
    if tool in ("matlab", "octave"):
        do_matlab_octave(tool, pages, suite, a.out, work)
        return
    routes = {"reportlab": "reportlab " + ("renderSVG" if svg_out else "renderPDF (direct PDF)"),
              "raw-svg": "hand-written SVG, " + ("<use> of <symbol> markers" if route == "use-svg"
                                                 else "one element per marker"),
              "metapost": "plain MetaPost (mpost), figures placed by pdfLaTeX",
              "plotly": f"Plotly write_image {route} (Kaleido)",
              "bokeh": "Bokeh SVG backend", "vega": f"Vega-Lite by {'vega-cli' if route == 'cli' else 'vl-convert'} {route}",
              "spice": "ngspice hardcopy (PostScript), then Ghostscript"}
    if tool == "reportlab":
        drawn, nd = do_reportlab(pages, route, pieces if svg_out else target, work)
    elif tool == "raw-svg":
        drawn, nd = do_raw_svg(pages, route, pieces)
    elif tool == "metapost":
        drawn, nd = do_metapost(pages, target, work)
    elif tool == "plotly":
        drawn, nd, how = do_plotly(pages, route, pieces if svg_out else target, work)
        if how != "kaleido":
            # a different producer: its own file name, and the route says what drew it
            routes["plotly"] = (f"Plotly figure as HTML (plotly.js) in a headless {how.title()} (selenium): "
                                + ("SVG by Plotly.toImage" if svg_out else "page printed by the browser")
                                + "; Kaleido could not run")
            new_name = f"{tool}-{how}{'-svg' if svg_out else ''}-{suite}"
            if svg_out:
                newp = os.path.join(a.build, "pieces", tool, new_name)
                shutil.rmtree(newp, ignore_errors=True)
                os.replace(pieces, newp)
                pieces = newp
            else:
                newt = os.path.join(a.out, tool, new_name + ".pdf")
                os.replace(target, newt)
                target = newt
            name = new_name
    elif tool == "bokeh":
        drawn, nd = do_bokeh(pages, pieces, work)
        # pages printed by Chrome are PDFs already
        pdfs = sorted(x for x in os.listdir(work) if x.endswith(".pdf"))
        if pdfs:
            tgt = os.path.join(a.out, "bokeh", f"bokeh-chrome-{suite}.pdf")
            util.join_pdfs([os.path.join(work, x) for x in pdfs], tgt)
            util.register(tgt, "bokeh", "chrome", "Bokeh SVG backend in HTML, printed by headless Chrome",
                          suite, drawn=drawn, drawing="points: Bokeh scatter glyphs", out=a.out)
            with open(os.path.join(a.build, "work", f"{tool}-{route}-{suite}.target"), "w") as f:
                f.write(tgt + "\n")
    elif tool == "vega":
        drawn, nd = do_vega(pages, route, pieces if svg_out else target, work)
    elif tool == "spice":
        drawn, nd = do_spice(pages, target, work)
    else:
        sys.exit(f"unknown tool {tool}")
    drawing = {"reportlab": "points: reportlab.graphics shapes (Circle, Polygon) per point",
               "raw-svg": "points: " + ("one <symbol> per series placed with <use>" if route == "use-svg"
                                        else "one SVG element per point"),
               "metapost": "points: MetaPost paths filled or drawn per point; text by LaTeX (btex)",
               "plotly": "points: Plotly scatter markers (sizes in px, 96 per inch)",
               "bokeh": "points: Bokeh scatter glyphs (sizes in px)",
               "vega": "points: Vega-Lite point marks (size = area in px^2)",
               "spice": "points: ngspice pointplot characters, one vector pair per graph"}[tool]
    if (svg_out or tool == "bokeh") and not (os.path.isdir(pieces) and any(
            x.endswith(".svg") for x in os.listdir(pieces))):
        pass                    # no SVG pages (Bokeh printed by Chrome): nothing for the svg step
    elif svg_out or tool == "bokeh":
        os.makedirs(pieces, exist_ok=True)
        with open(pieces + ".drawn.json", "w", encoding="utf-8") as f:
            json.dump({"drawn": drawn, "not_drawn": nd, "suite": suite, "tool": tool,
                       "route": routes[tool], "drawing": drawing}, f, indent=1)
    elif drawn:
        util.register(target, tool, name[len(tool) + 1:-(len(suite) + 1)], routes[tool], suite, drawn=drawn,
                      not_drawn=nd, drawing=drawing, out=a.out)
        # tell the driver which file was made (Plotly's name depends on what drew it)
        with open(os.path.join(a.build, "work", f"{tool}-{route}-{suite}.target"), "w") as f:
            f.write(target + "\n")
    print(f"{len(drawn)} pages drawn, {len(nd)} not drawn ({name})")


if __name__ == "__main__":
    main()
__END_OF_OTHERS_PY__
cat > "$SRC/office.py" <<'__END_OF_OFFICE_PY__'
"""office.py: native Excel (.xlsx, openpyxl) and PowerPoint (.pptx, python-pptx) XY
charts, one chart per page, drawn to PDF by LibreOffice (and on macOS by
Excel, PowerPoint, Numbers and Keynote through mac.sh).

usage: office.py --out OUT --build BUILD --csv SIG --kinds K --app excel|powerpoint --suite S
       office.py ... --register-only PDF [--tool T] [--variant V] [--route R]

Every number is written with all its digits.  Excel has no pentagon or hexagon
marker and no downward triangle: those series use the nearest marker, noted in
the .meta.  Transparency is written into the chart XML (<a:alpha>).
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import model  # noqa: E402
import util   # noqa: E402

XL_SYMBOL = {"circle": "circle", "square": "square", "triangle-up": "triangle",
             "triangle-down": "triangle", "diamond": "diamond", "plus": "plus", "cross": "x",
             "star": "star", "asterisk": "star", "pentagon": "circle", "hexagon": "circle"}
NEAREST = {"triangle-down": "triangle", "asterisk": "star (Excel's star is an asterisk)",
           "pentagon": "circle", "hexagon": "circle"}


def sentinel(i):
    """A colour that stands in for a transparent series until the XML is patched."""
    return f"0{i:05X}"


def notes_for(p):
    out = []
    if any(s.get("alpha", 1.0) != 1.0 for s in p.series):
        out.append("alpha written in the chart XML (<a:alpha>); LibreOffice draws chart symbols opaque")
    for s in p.series:
        if s["marker"] in NEAREST:
            out.append(f"no {s['marker']} marker: series {s['name']} drawn as {NEAREST[s['marker']]}")
    return "; ".join(out)


def patch_alpha(path, alphas):
    """alphas: {sentinel hex: (real hex, alpha)}.  Rewrites the chart XML."""
    if not alphas:
        return
    tmp = path + ".tmp"
    with zipfile.ZipFile(path) as zi, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zo:
        for item in zi.infolist():
            data = zi.read(item.filename)
            if "chart" in item.filename and item.filename.endswith(".xml"):
                text = data.decode("utf-8")
                for sen, (real, a) in alphas.items():
                    text = re.sub(r'<a:srgbClr val="%s"\s*/>' % sen,
                                  '<a:srgbClr val="%s"><a:alpha val="%d"/></a:srgbClr>'
                                  % (real, round(a * 100000)), text)
                data = text.encode("utf-8")
            zo.writestr(item, data)
    os.replace(tmp, path)


# ---------------------------------------------------------------------- Excel

def build_xlsx(pages, path):
    from openpyxl import Workbook
    from openpyxl.chart import ScatterChart, Reference, Series
    from openpyxl.chart.marker import Marker
    from openpyxl.chart.shapes import GraphicalProperties
    from openpyxl.chart.layout import Layout, ManualLayout
    from openpyxl.drawing.line import LineProperties
    wb = Workbook()
    wb.remove(wb.active)
    alphas = {}
    shared = {}
    k = 0
    for p in pages:
        if p.shared_data and p.shared_data in shared:
            ds, ranges = shared[p.shared_data]
        else:
            ds = wb.create_sheet(f"data{p.n}")
            ds.sheet_state = "hidden"
            col = 1
            ranges = []
            for s in p.series:
                ds.cell(row=1, column=col, value=s["name"] + " x")
                ds.cell(row=1, column=col + 1, value=s["name"])
                for i, r in enumerate(s["rows"], 2):
                    ds.cell(row=i, column=col, value=r["x"])
                    ds.cell(row=i, column=col + 1, value=r["y"])
                ranges.append((col, len(s["rows"])))
                col += 2
            if p.shared_data:
                shared[p.shared_data] = (ds, ranges)
        ch = ScatterChart()
        ch.title = p.title
        # (style 1 is grey: the default palette is style 2, Excel's own)
        ch.style = 2 if any(model.default_palette(s) for s in p.series) else 1
        ch.legend.position = "r" if p.suite == "sigdigits" else "t"
        ch.width, ch.height = 17.78, 12.7        # cm: 7 x 5 in
        for s, (col, cnt) in zip(p.series, ranges):
            xs = Reference(ds, min_col=col, min_row=2, max_row=cnt + 1)
            ys = Reference(ds, min_col=col + 1, min_row=1, max_row=cnt + 1)
            se = Series(ys, xs, title_from_data=True)
            dflt = model.default_palette(s)
            if model.bar_series(s):
                continue          # (an XY chart has no bars: the bar probe is left out)
            if model.line_series(s):
                # pdf-habits.sh's line probe: the series' line, no markers
                se.marker = Marker(symbol="none")
                se.graphicalProperties = GraphicalProperties(
                    ln=LineProperties(w=int(s["width"] * 12700)) if dflt else
                    LineProperties(solidFill=s["color"][1:].upper(), w=int(s["width"] * 12700)))
                se.smooth = False
                ch.series.append(se)
                continue
            se.marker = Marker(symbol=XL_SYMBOL[s["marker"]], size=max(2, min(72, round(s["size"]))))
            if dflt:
                # (Office's own colours: the theme's accents in turn, as Excel
                # writes an automatic series colour - schemeClr accentN)
                from openpyxl.drawing.colors import ColorChoice, SchemeColor
                acc = "accent%d" % (len(ch.series) % 6 + 1)
                gp = GraphicalProperties(solidFill=ColorChoice(schemeClr=SchemeColor(val=acc)))
                gp.line = LineProperties(solidFill=ColorChoice(schemeClr=SchemeColor(val=acc)), w=int(0.75 * 12700))
                se.marker.graphicalProperties = gp
                se.graphicalProperties = GraphicalProperties(ln=LineProperties(noFill=True))
                se.smooth = False
                ch.series.append(se)
                continue
            colour = s["color"][1:].upper()
            if s.get("alpha", 1.0) != 1.0:
                k += 1
                sen = sentinel(k)
                alphas[sen] = (colour, s["alpha"])
                colour = sen
            filled = s["fill"] != "open" and s["marker"] not in model.STROKE_ONLY
            gp = GraphicalProperties()
            if filled:
                gp.solidFill = colour
            else:
                gp.noFill = True
            edge = "000000" if s["fill"] == "filled-with-edge" else colour
            gp.line = LineProperties(solidFill=edge, w=int(0.75 * 12700))
            se.marker.graphicalProperties = gp
            se.graphicalProperties = GraphicalProperties(ln=LineProperties(noFill=True))
            se.smooth = False
            ch.series.append(se)
        ch.x_axis.scaling.min, ch.x_axis.scaling.max = p.xlim
        ch.y_axis.scaling.min, ch.y_axis.scaling.max = p.ylim
        if p.xscale == "log":
            ch.x_axis.scaling.logBase = 10
        if p.yscale == "log":
            ch.y_axis.scaling.logBase = 10
        ch.x_axis.delete = False
        ch.y_axis.delete = False
        ch.x_axis.majorGridlines = None
        ch.y_axis.majorGridlines = None
        ch.x_axis.number_format = "General"
        ch.y_axis.number_format = "General"
        t = model.ticks(p)
        if t is not None:
            # pdf-habits.sh's tick probes: an XY axis has a step from its
            # lower limit and no list of ticks, so the years' are its own
            from openpyxl.chart.axis import ChartLines
            from openpyxl.chart.text import RichText
            from openpyxl.drawing.text import Paragraph, ParagraphProperties, CharacterProperties, RichTextProperties
            for axis, ts in ((ch.x_axis, t.x), (ch.y_axis, t.y)):
                axis.majorUnit = ts[1][0] - ts[0][0]
                axis.majorTickMark = "none" if t.bare else {"in": "in", "both": "cross"}.get(t.marks, "out")
                axis.minorTickMark = "none"
                axis.tickLblPos = "low"
                line = GraphicalProperties(ln=LineProperties(solidFill="000000", w=int(t.width * 12700)))
                axis.graphicalProperties = line
                if t.grid:
                    axis.majorGridlines = ChartLines()
            if t.rotation:
                ch.x_axis.txPr = RichText(bodyPr=RichTextProperties(rot=-t.rotation * 60000, vert="horz"),
                                          p=[Paragraph(pPr=ParagraphProperties(defRPr=CharacterProperties()),
                                                       endParaRPr=CharacterProperties())])
        # an ordinary sheet holding only the chart: LibreOffice prints it as one page
        cs = wb.create_sheet(f"page{p.n:02d}")
        ch.anchor = "A1"
        cs.add_chart(ch, "A1")
        cs.page_setup.orientation = "landscape"
        cs.page_setup.fitToWidth = 1
        cs.page_setup.fitToHeight = 1
        cs.sheet_properties.pageSetUpPr.fitToPage = True
        cs.page_margins.left = cs.page_margins.right = 0.3
        cs.page_margins.top = cs.page_margins.bottom = 0.3
    # chart sheets first, data sheets after
    wb._sheets.sort(key=lambda ws: 0 if ws.title.startswith("page") else 1)
    wb.active = 0
    wb.save(path)
    patch_alpha(path, alphas)


# ----------------------------------------------------------------- PowerPoint

def build_pptx(pages, path):
    from pptx import Presentation
    from pptx.chart.data import XyChartData
    from pptx.enum.chart import XL_CHART_TYPE, XL_MARKER_STYLE, XL_LEGEND_POSITION
    from pptx.util import Inches, Pt
    from pptx.dml.color import RGBColor
    from lxml import etree
    STY = {"circle": XL_MARKER_STYLE.CIRCLE, "square": XL_MARKER_STYLE.SQUARE,
           "triangle": XL_MARKER_STYLE.TRIANGLE, "diamond": XL_MARKER_STYLE.DIAMOND,
           "plus": XL_MARKER_STYLE.PLUS, "x": XL_MARKER_STYLE.X, "star": XL_MARKER_STYLE.STAR}
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(model.W_IN), Inches(model.H_IN)
    alphas = {}
    k = 0
    for p in pages:
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        cd = XyChartData()
        S = [s for s in p.series if not model.bar_series(s)]     # (an XY chart has no bars)
        for s in S:
            se = cd.add_series(s["name"], number_format=None)
            for r in s["rows"]:
                se.add_data_point(r["x"], r["y"])
        gf = slide.shapes.add_chart(XL_CHART_TYPE.XY_SCATTER, 0, 0, prs.slide_width,
                                    prs.slide_height, cd)
        ch = gf.chart
        ch.has_title = True
        ch.chart_title.text_frame.text = p.title
        ch.has_legend = True
        ch.legend.position = XL_LEGEND_POSITION.RIGHT if p.suite == "sigdigits" else XL_LEGEND_POSITION.TOP
        ch.legend.include_in_layout = False
        for s, plot_se in zip(S, ch.plots[0].series):
            if model.line_series(s):
                # pdf-habits.sh's line probe: the line, no markers
                plot_se.marker.style = XL_MARKER_STYLE.NONE
                plot_se.smooth = False
                plot_se.format.line.width = Pt(s["width"])
                if not model.default_palette(s):
                    plot_se.format.line.color.rgb = RGBColor.from_string(s["color"][1:].upper())
                continue
            plot_se.format.line.fill.background()
            plot_se.marker.style = STY[XL_SYMBOL[s["marker"]]]
            if model.default_palette(s):
                # (the theme's own colours: accent 1 to 6 in turn, as PowerPoint
                # gives an automatic series)
                from pptx.enum.dml import MSO_THEME_COLOR
                accent = getattr(MSO_THEME_COLOR, "ACCENT_%d" % (S.index(s) % 6 + 1))
                plot_se.marker.size = max(2, min(72, round(s["size"])))
                mf = plot_se.marker.format
                mf.fill.solid()
                mf.fill.fore_color.theme_color = accent
                mf.line.color.theme_color = accent
                mf.line.width = Pt(0.75)
                continue
            plot_se.marker.size = max(2, min(72, round(s["size"])))
            colour = s["color"][1:].upper()
            if s.get("alpha", 1.0) != 1.0:
                k += 1
                sen = sentinel(k)
                alphas[sen] = (colour, s["alpha"])
                colour = sen
            filled = s["fill"] != "open" and s["marker"] not in model.STROKE_ONLY
            mf = plot_se.marker.format
            if filled:
                mf.fill.solid()
                mf.fill.fore_color.rgb = RGBColor.from_string(colour)
            else:
                mf.fill.background()
            mf.line.color.rgb = RGBColor.from_string("000000" if s["fill"] == "filled-with-edge" else colour)
            mf.line.width = Pt(0.75)
        for ax, lim, sc in ((ch.category_axis, p.xlim, p.xscale), (ch.value_axis, p.ylim, p.yscale)):
            ax.minimum_scale, ax.maximum_scale = lim
            ax.has_major_gridlines = False
            t = model.ticks(p)
            if t is not None:
                # pdf-habits.sh's tick probes, as in build_xlsx
                from pptx.enum.chart import XL_TICK_MARK, XL_TICK_LABEL_POSITION
                ts = t.x if lim is p.xlim else t.y
                ax.major_unit = ts[1][0] - ts[0][0]
                ax.major_tick_mark = XL_TICK_MARK.NONE if t.bare else \
                    {"in": XL_TICK_MARK.INSIDE, "both": XL_TICK_MARK.CROSS}.get(t.marks, XL_TICK_MARK.OUTSIDE)
                ax.minor_tick_mark = XL_TICK_MARK.NONE
                ax.tick_label_position = XL_TICK_LABEL_POSITION.LOW
                ax.has_major_gridlines = t.grid
                ax.format.line.width = Pt(t.width)
                ax.format.line.color.rgb = RGBColor(0, 0, 0)
                if t.rotation and lim is p.xlim:
                    ax.tick_labels.font.size = Pt(10)
                    body = ax._element.find(".//{http://schemas.openxmlformats.org/drawingml/2006/chart}txPr/"
                                            "{http://schemas.openxmlformats.org/drawingml/2006/main}bodyPr")
                    body.set("rot", str(-t.rotation * 60000))
                    body.set("vert", "horz")
            if sc == "log":
                scaling = ax._element.find("{http://schemas.openxmlformats.org/drawingml/2006/chart}scaling")
                lb = etree.SubElement(scaling, "{http://schemas.openxmlformats.org/drawingml/2006/chart}logBase")
                lb.set("val", "10")
                scaling.insert(0, lb)
    prs.save(path)
    patch_alpha(path, alphas)


# ------------------------------------------------------------------ rendering

def lo_convert(src, outdir):
    """LibreOffice headless conversion to PDF, with a private profile."""
    prof = tempfile.mkdtemp(prefix="lo-profile-")
    try:
        r = subprocess.run(["soffice", f"-env:UserInstallation=file://{prof}", "--headless",
                            "--norestore", "--convert-to", "pdf", "--outdir", outdir, src],
                           capture_output=True, text=True, timeout=7200)
        print(r.stdout, r.stderr, file=sys.stderr)
    finally:
        shutil.rmtree(prof, ignore_errors=True)
    pdf = os.path.join(outdir, os.path.splitext(os.path.basename(src))[0] + ".pdf")
    if not os.path.exists(pdf):
        raise RuntimeError("LibreOffice wrote no PDF")
    return pdf


BIG = 1000          # pages with more points are converted one document at a time


def office_pages(pages):
    """The pages the LibreOffice-drawn routes draw, and those left out.  LibreOffice
    writes each marker as its own path (about 76 MB for a 100,000-point page), so by
    default only the circle pages of the 100,000-point scatter are drawn;
    TP_OFFICE_ALL=1 (--office-all-scatter) draws them all."""
    if os.environ.get("TP_OFFICE_ALL") == "1":
        return pages, []
    keep, nd = [], []
    for p in pages:
        if p.suite == "scatter" and p.points() > 10000 and p.series[0]["marker"] != "circle":
            nd.append({"id": p.id, "title": p.title, "reason": "left out by default: LibreOffice writes about "
                       "76 MB per 100,000-point page (circle pages drawn; --office-all-scatter draws all)"})
        else:
            keep.append(p)
    return keep, nd


def groups(pages):
    small = [p for p in pages if p.points() <= BIG]
    out = [small] if small else []
    out += [[p] for p in pages if p.points() > BIG]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--build", required=True)
    ap.add_argument("--csv", required=True)
    ap.add_argument("--kinds", default="")
    ap.add_argument("--app", required=True)
    ap.add_argument("--suite", required=True)
    ap.add_argument("--register-only", default="")
    ap.add_argument("--tool", default="")
    ap.add_argument("--variant", default="")
    ap.add_argument("--route", default="")
    a = ap.parse_args()
    pages, left_out = office_pages(model.load(a.csv, a.kinds, suites=(a.suite,))[a.suite])
    drawn = [(p.id, p.title, notes_for(p)) for p in pages]
    tool = a.tool or a.app
    kind = "Excel XY scatter charts (.xlsx by openpyxl)" if a.app == "excel" else \
        "PowerPoint XY scatter charts (.pptx by python-pptx)"
    drawing = f"points: {kind}; markers chosen per series; one chart sheet or slide per page"
    if a.register_only:
        if os.path.exists(a.register_only):
            util.register(a.register_only, tool, a.variant or "mac", a.route, a.suite, drawn=drawn,
                          not_drawn=left_out, drawing=drawing, out=a.out)
        return
    od = os.path.join(a.build, "office")
    os.makedirs(od, exist_ok=True)
    ext = "xlsx" if a.app == "excel" else "pptx"
    build = build_xlsx if a.app == "excel" else build_pptx
    src = os.path.join(od, f"{a.app}-{a.suite}.{ext}")
    build(pages, src)
    # keep a copy of the document beside the PDFs: it is a test input in its own right
    os.makedirs(os.path.join(a.out, a.app), exist_ok=True)
    shutil.copyfile(src, os.path.join(a.out, a.app, os.path.basename(src)))
    if not shutil.which("soffice"):
        print("soffice missing: document written, no PDF", file=sys.stderr)
        return
    work = os.path.join(a.build, "work", f"{a.app}-lo-{a.suite}")
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    pieces, ok, nd = [], [], list(left_out)
    # one document per big page, so that LibreOffice failing on one loses only that page
    for gi, grp in enumerate(groups(pages)):
        gsrc = os.path.join(work, f"g{gi:03d}.{ext}")
        build(grp, gsrc)
        try:
            pdf = lo_convert(gsrc, work)
            if util.pdf_pages(pdf) != len(grp):
                raise RuntimeError(f"{util.pdf_pages(pdf)} pages for {len(grp)} charts")
            pieces.append(pdf)
            ok += [p.id for p in grp]
        except Exception as e:
            nd += [{"id": p.id, "title": p.title, "reason": f"LibreOffice: {e}"} for p in grp]
    by = {p.id: p for p in pages}
    order = [p.id for p in pages if p.id in ok]
    # pieces are in group order: small pages first, then each big page
    seq = [p.id for grp in groups(pages) for p in grp if p.id in ok]
    target = os.path.join(a.out, a.app, f"{a.app}-libreoffice-{a.suite}.pdf")
    if pieces:
        tmp = os.path.join(work, "joined.pdf")
        util.join_pdfs(pieces, tmp)
        reorder(tmp, seq, order, target)
    route = ("LibreOffice Calc opens the .xlsx and exports PDF" if a.app == "excel"
             else "LibreOffice Impress opens the .pptx and exports PDF")
    if pieces:
        util.register(target, a.app, "libreoffice", route, a.suite,
                      drawn=[(i, by[i].title, notes_for(by[i])) for i in order], not_drawn=nd,
                      drawing=drawing, out=a.out)
        print(f"{util.pdf_pages(target)} pages -> {target}")
    else:
        sys.exit("no page drawn")


def reorder(src, seq, order, target):
    """Pages of src are in seq order; write them in model order."""
    import pikepdf
    with pikepdf.open(src) as pdf:
        out = pikepdf.new()
        for pid in order:
            out.pages.append(pdf.pages[seq.index(pid)])
        # (the office program's /Producer and /Creator kept; no dates)
        for k in ("/Producer", "/Creator"):
            if k in pdf.docinfo:
                out.docinfo[k] = pikepdf.String(str(pdf.docinfo[k]))
        util.save_deterministic(out, target)


if __name__ == "__main__":
    main()
__END_OF_OFFICE_PY__
cat > "$SRC/lo_uno.py" <<'__END_OF_LO_UNO_PY__'
"""lo_uno.py: native LibreOffice Calc XY charts through UNO (chart2 API), one
chart per page, exported to PDF by Calc.

usage: lo_uno.py --out OUT --build BUILD --csv SIG --kinds K --suite S

Runs with a Python that can import uno (on macOS the one inside
LibreOffice.app).  Starts its own headless soffice with a private profile.
Each series has its own x and y data sequences, so series of different lengths
keep their own x values.  Calc has no pentagon or hexagon symbol: those series
use the circle, noted in the .meta.
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import model  # noqa: E402
import util   # noqa: E402

import uno  # noqa: E402
from com.sun.star.beans import PropertyValue  # noqa: E402


SYMBOL = {"square": 0, "diamond": 1, "triangle-down": 2, "triangle-up": 3, "circle": 8,
          "star": 9, "cross": 10, "plus": 11, "asterisk": 12, "pentagon": 8, "hexagon": 8}
PAGE_W, PAGE_H = 17780, 12700          # 1/100 mm: 7 x 5 in
MARGIN = 300


def prop(name, value):
    p = PropertyValue()
    p.Name, p.Value = name, value
    return p


def rgb(hexcol):
    return int(hexcol[1:], 16)


def start_office(prof):
    pipe = f"tp_{os.getpid()}"
    proc = subprocess.Popen(["soffice", f"-env:UserInstallation=file://{prof}", "--headless",
                             "--invisible", "--nologo", "--norestore",
                             f"--accept=pipe,name={pipe};urp;"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    local = uno.getComponentContext()
    resolver = local.ServiceManager.createInstanceWithContext(
        "com.sun.star.bridge.UnoUrlResolver", local)
    for _ in range(120):
        try:
            ctx = resolver.resolve(f"uno:pipe,name={pipe};urp;StarOffice.ComponentContext")
            return proc, ctx
        except Exception:
            time.sleep(0.5)
    proc.kill()
    raise RuntimeError("could not connect to soffice")


def col_name(i):
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def build(ctx, pages, pdf_path):
    smgr = ctx.ServiceManager
    desktop = smgr.createInstanceWithContext("com.sun.star.frame.Desktop", ctx)
    doc = desktop.loadComponentFromURL("private:factory/scalc", "_blank", 0, (prop("Hidden", True),))
    sheets = doc.Sheets
    # page style: 7 x 5 in, small margins, no header or footer
    ps = doc.StyleFamilies.getByName("PageStyles").getByName("Default")
    ps.IsLandscape = True
    ps.Width, ps.Height = PAGE_W, PAGE_H
    for k in ("LeftMargin", "RightMargin", "TopMargin", "BottomMargin"):
        setattr(ps, k, MARGIN)
    ps.HeaderIsOn = False
    ps.FooterIsOn = False
    ps.ScaleToPages = 1          # each page sheet (its chart) on one page
    first = sheets.getByIndex(0)
    shared = {}
    notes = {}
    for idx, p in enumerate(pages):
        name = f"page{p.n:02d}"
        sheets.insertNewByName(name, idx)
        page_sheet = sheets.getByName(name)
        if p.shared_data and p.shared_data in shared:
            dname, ranges = shared[p.shared_data]
        else:
            dname = f"data{p.n:02d}"
            sheets.insertNewByName(dname, sheets.getCount())
            ds = sheets.getByName(dname)
            ranges = []
            col = 0
            for s in p.series:
                rows = [(s["name"] + " x", s["name"])] + [(r["x"], r["y"]) for r in s["rows"]]
                rng = ds.getCellRangeByName(f"{col_name(col)}1:{col_name(col + 1)}{len(rows)}")
                rng.setDataArray(tuple(tuple(r) for r in rows))
                ranges.append((col, len(s["rows"])))
                col += 2
            ds.IsVisible = False
            if p.shared_data:
                shared[p.shared_data] = (dname, ranges)
        rect = uno.createUnoStruct("com.sun.star.awt.Rectangle")
        rect.X, rect.Y = 0, 0
        rect.Width, rect.Height = PAGE_W - 2 * MARGIN - 100, PAGE_H - 2 * MARGIN - 100
        first_rng = uno.createUnoStruct("com.sun.star.table.CellRangeAddress")
        first_rng.Sheet = sheets.getCount() - 1
        page_sheet.Charts.addNewByName(name, rect, (first_rng,), False, False)
        chart = page_sheet.Charts.getByName(name).getEmbeddedObject()
        chart.setDiagram(chart.createInstance("com.sun.star.chart.XYDiagram"))
        chart.HasMainTitle = True
        chart.Title.String = p.title
        chart.HasLegend = True
        chart.Legend.Alignment = uno.Enum("com.sun.star.chart.ChartLegendPosition",
                                          "RIGHT" if p.suite == "sigdigits" else "TOP")
        dia2 = chart.getFirstDiagram()
        ctype = dia2.getCoordinateSystems()[0].getChartTypes()[0]
        dp = chart.getDataProvider()
        series = []
        nt = []
        for s, (col, cnt) in zip(p.series, ranges):
            if model.bar_series(s):
                nt.append(f"no bars in an XY chart: series {s['name']} left out")
                continue
            cx, cy = col_name(col), col_name(col + 1)
            sx = dp.createDataSequenceByRangeRepresentation(f"${dname}.${cx}$2:${cx}${cnt + 1}")
            sx.Role = "values-x"
            sy = dp.createDataSequenceByRangeRepresentation(f"${dname}.${cy}$2:${cy}${cnt + 1}")
            sy.Role = "values-y"
            lab = dp.createDataSequenceByRangeRepresentation(f"${dname}.${cy}$1")
            lx = smgr.createInstanceWithContext("com.sun.star.chart2.data.LabeledDataSequence", ctx)
            lx.setValues(sx)
            ly = smgr.createInstanceWithContext("com.sun.star.chart2.data.LabeledDataSequence", ctx)
            ly.setValues(sy)
            ly.setLabel(lab)
            se = smgr.createInstanceWithContext("com.sun.star.chart2.DataSeries", ctx)
            se.setData((lx, ly))
            if model.line_series(s):
                # pdf-habits.sh's line probe: the series' line, no symbols
                se.LineStyle = uno.Enum("com.sun.star.drawing.LineStyle", "SOLID")
                se.LineWidth = int(round(s["width"] * 2540 / 72))
                sym = uno.createUnoStruct("com.sun.star.chart2.Symbol")
                sym.Style = uno.Enum("com.sun.star.chart2.SymbolStyle", "NONE")
                se.Symbol = sym
                se.Color = rgb(s["color"])
                series.append(se)
                continue
            se.LineStyle = uno.Enum("com.sun.star.drawing.LineStyle", "NONE")
            sym = uno.createUnoStruct("com.sun.star.chart2.Symbol")
            sym.Style = uno.Enum("com.sun.star.chart2.SymbolStyle", "STANDARD")
            sym.StandardSymbol = SYMBOL[s["marker"]]
            size = uno.createUnoStruct("com.sun.star.awt.Size")
            size.Width = size.Height = int(round(s["size"] * 2540 / 72))
            sym.Size = size
            filled = s["fill"] != "open" and s["marker"] not in model.STROKE_ONLY
            sym.FillColor = rgb(s["color"]) if filled else 0xFFFFFF
            sym.BorderColor = 0 if s["fill"] == "filled-with-edge" else rgb(s["color"])
            se.Symbol = sym
            se.Color = rgb(s["color"])
            if s.get("alpha", 1.0) != 1.0:
                se.Transparency = int(round((1 - s["alpha"]) * 100))
                nt.append("series Transparency set; Calc draws chart symbols opaque")
            if s["marker"] in ("pentagon", "hexagon"):
                nt.append(f"no {s['marker']} symbol in Calc: series {s['name']} drawn as circles")
            if not filled and s["marker"] not in model.STROKE_ONLY:
                nt.append(f"open markers drawn as white-filled symbols ({s['name']})")
            series.append(se)
        ctype.setDataSeries(tuple(series))
        d = chart.getDiagram()
        for ax, lim, sc in ((d.getXAxis(), p.xlim, p.xscale), (d.getYAxis(), p.ylim, p.yscale)):
            ax.AutoMin = False
            ax.AutoMax = False
            ax.Min, ax.Max = float(lim[0]), float(lim[1])
            ax.Logarithmic = sc == "log"
        d.Wall.FillColor = 0xFFFFFF
        d.HasXAxisGrid = False
        d.HasYAxisGrid = False
        t = model.ticks(p)
        if t is not None:
            # pdf-habits.sh's tick probes: a step from the axis's origin
            # (com.sun.star.chart.ChartAxisMarks: INNER 1, OUTER 2)
            for ax, ts in ((d.getXAxis(), t.x), (d.getYAxis(), t.y)):
                ax.AutoStepMain = False
                ax.StepMain = float(ts[1][0] - ts[0][0])
                ax.Marks = 0 if t.bare else {"in": 1, "both": 3}.get(t.marks, 2)
                ax.HelpMarks = 0
                ax.LineWidth = int(round(t.width * 2540 / 72))
                ax.LabelPosition = uno.Enum("com.sun.star.chart.ChartAxisLabelPosition", "OUTSIDE_START")
            if t.rotation:
                d.getXAxis().TextRotation = t.rotation * 100
            d.HasXAxisGrid = d.HasYAxisGrid = t.grid
        if nt:
            notes[p.id] = "; ".join(sorted(set(nt)))
    sheets.removeByName(first.Name)
    url = uno.systemPathToFileUrl(os.path.abspath(pdf_path))
    doc.storeToURL(url, (prop("FilterName", "calc_pdf_Export"),))
    doc.close(True)
    return notes


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--build", required=True)
    ap.add_argument("--csv", required=True)
    ap.add_argument("--kinds", default="")
    ap.add_argument("--suite", required=True)
    a = ap.parse_args()
    import office
    pages, nd = office.office_pages(model.load(a.csv, a.kinds, suites=(a.suite,))[a.suite])
    target = os.path.join(a.out, "libreoffice", f"libreoffice-calc-{a.suite}.pdf")
    os.makedirs(os.path.dirname(target), exist_ok=True)
    work = os.path.join(a.build, "work", f"libreoffice-calc-{a.suite}")
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    notes, pieces, ok = {}, [], []
    # one soffice per group: small pages together, each big page alone
    for gi, grp in enumerate(office.groups(pages)):
        prof = tempfile.mkdtemp(prefix="lo-uno-")
        proc, ctx = start_office(prof)
        gpdf = os.path.join(work, f"g{gi:03d}.pdf")
        try:
            notes.update(build(ctx, grp, gpdf))
            if util.pdf_pages(gpdf) != len(grp):
                raise RuntimeError(f"{util.pdf_pages(gpdf)} pages for {len(grp)} charts")
            pieces.append(gpdf)
            ok += [p.id for p in grp]
        except Exception as e:
            nd += [{"id": p.id, "title": p.title, "reason": f"LibreOffice: {str(e)[:200]}"} for p in grp]
        finally:
            try:
                ctx.ServiceManager.createInstanceWithContext("com.sun.star.frame.Desktop", ctx).terminate()
            except Exception:
                pass
            time.sleep(1)
            proc.kill()
            shutil.rmtree(prof, ignore_errors=True)
    if not pieces:
        sys.exit("no page drawn")
    seq = [p.id for grp in office.groups(pages) for p in grp if p.id in ok]
    order = [p.id for p in pages if p.id in ok]
    util.join_pdfs(pieces, os.path.join(work, "joined.pdf"))
    office.reorder(os.path.join(work, "joined.pdf"), seq, order, target)
    by = {p.id: p for p in pages}
    util.register(target, "libreoffice", "calc", "LibreOffice Calc native XY chart (UNO chart2), "
                  "calc_pdf_Export", a.suite, drawn=[(i, by[i].title, notes.get(i, "")) for i in order],
                  not_drawn=nd, out=a.out,
                  drawing="points: Calc chart symbols (StandardSymbol per series); sizes in 1/100 mm")
    print(f"{util.pdf_pages(target)} pages -> {target}")


if __name__ == "__main__":
    main()
__END_OF_LO_UNO_PY__
cat > "$SRC/fonts.py" <<'__END_OF_FONTS_PY__'
"""fonts.py: graph 1 of the CSV with its text written in different ways.

  fonts/fonts-matplotlib-type3subset.pdf   Type 3 fonts, subset (pdf.fonttype 3)
  fonts/fonts-matplotlib-truetype.pdf      TrueType embedded, subset (pdf.fonttype 42)
  fonts/fonts-gs-truetypewhole.pdf         TrueType embedded whole (Ghostscript, no subsetting)
  fonts/fonts-gs-outlines.pdf              text as outlines (Ghostscript -dNoOutputFonts), or
  fonts/fonts-cairo-outlines.pdf           when Ghostscript is missing: pdftocairo -svg, rsvg-convert
  fonts/fonts-matplotlib-svgpaths.pdf      glyphs written as SVG paths by matplotlib, PDF by rsvg-convert
  fonts/fonts-pgfplots-type1subset.pdf     pgfplots, Type 1 fonts subset (pdfLaTeX)
  fonts/fonts-pgfplots-type1whole.pdf      pgfplots, Type 1 fonts embedded whole

Prints "SKIP<TAB>what<TAB>why" for routes it cannot make.
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import model  # noqa: E402
import util   # noqa: E402


def skip(what, why):
    print(f"SKIP\t{what}\t{why}")


def mpl_page(page, path, fonttype=None, svg=False):
    import matplotlib
    matplotlib.use("pdf")
    import matplotlib.pyplot as plt
    import mpl
    sz = mpl.Sizes()
    mpl.setup(plt, sz, "svg" if svg else "pdf")
    if fonttype:
        matplotlib.rcParams["pdf.fonttype"] = fonttype
    fig, _ = mpl.draw_sigdigits(plt, page, sz, False)
    fig.savefig(path, metadata={"Date": None} if svg else
                {"Creator": None, "Producer": None, "CreationDate": None})
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--build", required=True)
    ap.add_argument("--csv", required=True)
    ap.add_argument("--kinds", default="")
    a = ap.parse_args()
    page = model.load(a.csv, suites=("sigdigits",))["sigdigits"][0]
    od = os.path.join(a.out, "fonts")
    os.makedirs(od, exist_ok=True)
    work = tempfile.mkdtemp(prefix="fonts-")
    drawn = [(page.id, page.title, "")]

    def reg(name, variant, route, how):
        path = os.path.join(od, name)
        if os.path.exists(path) and os.path.getsize(path):
            util.register(path, "fonts", variant, route, "sigdigits", drawn=drawn, out=a.out,
                          drawing=f"text: {how}; points: matplotlib plot() markers")
            print(f"made {name}")
        else:
            skip(name, "not written")

    mpl_page(page, os.path.join(od, "fonts-matplotlib-type3subset.pdf"), fonttype=3)
    reg("fonts-matplotlib-type3subset.pdf", "type3subset", "matplotlib pdf backend, pdf.fonttype 3",
        "Type 3 fonts, subset")
    tt = os.path.join(od, "fonts-matplotlib-truetype.pdf")
    mpl_page(page, tt, fonttype=42)
    reg("fonts-matplotlib-truetype.pdf", "truetype", "matplotlib pdf backend, pdf.fonttype 42",
        "TrueType (Type 42) fonts embedded, subset")
    gs = shutil.which("gs")
    if gs:
        subprocess.run([gs, "-q", "-dNOPAUSE", "-dBATCH", "-dSAFER", "-sDEVICE=pdfwrite",
                        "-dSubsetFonts=false", "-dEmbedAllFonts=true",
                        f"-sOutputFile={os.path.join(od, 'fonts-gs-truetypewhole.pdf')}", tt], check=False)
        reg("fonts-gs-truetypewhole.pdf", "truetypewhole", "matplotlib fonttype 42, then Ghostscript "
            "pdfwrite -dSubsetFonts=false", "TrueType fonts embedded whole")
        subprocess.run([gs, "-q", "-dNOPAUSE", "-dBATCH", "-dSAFER", "-sDEVICE=pdfwrite", "-dNoOutputFonts",
                        f"-sOutputFile={os.path.join(od, 'fonts-gs-outlines.pdf')}", tt], check=False)
        reg("fonts-gs-outlines.pdf", "outlines", "matplotlib, then Ghostscript pdfwrite -dNoOutputFonts",
            "glyphs converted to outlines (filled paths)")
    else:
        skip("fonts-gs-truetypewhole.pdf", "ghostscript missing")
        if shutil.which("pdftocairo") and shutil.which("rsvg-convert"):
            sv = os.path.join(work, "o.svg")
            subprocess.run(["pdftocairo", "-svg", tt, sv], check=False)
            subprocess.run(["rsvg-convert", "-f", "pdf", "-o", os.path.join(od, "fonts-cairo-outlines.pdf"), sv],
                           check=False)
            reg("fonts-cairo-outlines.pdf", "outlines", "matplotlib, then pdftocairo -svg, then rsvg-convert",
                "glyphs as outlines (cairo writes glyphs as paths in SVG)")
        else:
            skip("fonts outlines", "ghostscript, or pdftocairo and rsvg-convert, missing")
    sv = os.path.join(work, "p.svg")
    mpl_page(page, sv, svg=True)
    if shutil.which("rsvg-convert"):
        subprocess.run(["rsvg-convert", "-f", "pdf", "-o", os.path.join(od, "fonts-matplotlib-svgpaths.pdf"), sv],
                       check=False)
        reg("fonts-matplotlib-svgpaths.pdf", "svgpaths", "matplotlib svg (svg.fonttype path), then rsvg-convert",
            "glyphs written as SVG paths")
    else:
        skip("fonts-matplotlib-svgpaths.pdf", "rsvg-convert missing")
    if shutil.which("pdflatex") and shutil.which("kpsewhich"):
        import pgf
        for variant, fonts in (("type1subset", None), ("type1whole", "whole")):
            name = f"fonts-pgfplots-{variant}.pdf"
            w = os.path.join(work, variant)
            os.makedirs(w, exist_ok=True)
            pgf.render([page], "sigdigits", "pdflatex", os.path.join(od, name), w, pgf.Sizes(), fonts=fonts)
            reg(name, variant, "pgfplots, pdfLaTeX" + (", lm.map with << (fonts whole)" if fonts else ""),
                "Type 1 fonts " + ("embedded whole" if fonts else "subset"))
    else:
        skip("fonts-pgfplots-*.pdf", "pdflatex missing")
    shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
__END_OF_FONTS_PY__
cat > "$SRC/svgconv.py" <<'__END_OF_SVGCONV_PY__'
"""svgconv.py: turn the SVG and EPS pages made by the producers into PDFs.

usage: svgconv.py convert --out OUT --build BUILD
       svgconv.py drawn-from-model --model DIR --dir PIECES --tool T --suite S
                  --route R [--notdrawn FILE]

The producers write BUILD/pieces/<tool>/<name>/pNN.svg (or .eps) and
<name>.drawn.json.  Each SVG set is converted by every converter found:
rsvg-convert, Chrome (headless print), wkhtmltopdf, Inkscape, CairoSVG,
LibreOffice Draw and a 150 dpi raster route.  The scatter suite (up to 100,000
markers per page) is converted by rsvg-convert only, to keep the run short.
EPS sets are converted by Ghostscript.  Output:
OUT/<tool>/<tool>-<variant>-<converter>-<suite>.pdf.
Prints MADE / SKIP / FAIL lines for the driver.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import util   # noqa: E402

CONVERTERS = [
    ("rsvg", "rsvg-convert (librsvg/cairo)"),
    ("chrome", "Chrome headless print (Skia)"),
    ("wkhtmltopdf", "wkhtmltopdf (QtWebKit; it draws SVG pt as px, so graphs come out at 75% size)"),
    ("inkscape", "Inkscape"),
    ("cairosvg", "CairoSVG"),
    ("libreoffice", "LibreOffice Draw"),
    ("raster", "150 dpi picture: no vector data to read"),
]


MAX_OBJECTS = 100000


def object_count(path):
    """Number of objects in a PDF, from its cross-reference size (cheap)."""
    try:
        import pikepdf
        with pikepdf.open(path) as p:
            return int(p.trailer.get("/Size", 0)) or len(p.objects)
    except Exception:
        return 0


def say(st, tool, what, why=""):
    print(f"{st}\t{tool}\t{what}\t{why}", flush=True)


def svg_size(path):
    """(width, height) as CSS lengths from the svg element."""
    with open(path, encoding="utf-8", errors="replace") as f:
        head = f.read(4000)
    m = re.search(r"<svg[^>]*>", head, re.S)
    tag = m.group(0) if m else ""

    def attr(name):
        mm = re.search(r'\s%s="([\d.]+)\s*([a-z%%]*)"' % name, tag)
        if not mm:
            return None
        unit = mm.group(2) or "px"
        return mm.group(1) + unit, float(mm.group(1)) * {"pt": 1, "px": 0.75, "in": 72,
                                                           "mm": 72 / 25.4, "cm": 72 / 2.54}.get(unit, 0.75)
    w, h = attr("width"), attr("height")
    if not w or not h:
        vb = re.search(r'viewBox="[\d.\-]+ [\d.\-]+ ([\d.]+) ([\d.]+)"', tag)
        if vb:
            return (vb.group(1) + "px", float(vb.group(1)) * 0.75), (vb.group(2) + "px", float(vb.group(2)) * 0.75)
        return ("504pt", 504.0), ("360pt", 360.0)
    return w, h


def find_chrome():
    c = os.environ.get("CHROME")
    if c and os.path.exists(c):
        return c
    for n in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge"):
        if shutil.which(n):
            return shutil.which(n)
    return None


def available(conv):
    if conv == "rsvg":
        return shutil.which("rsvg-convert")
    if conv == "chrome":
        return find_chrome()
    if conv == "wkhtmltopdf":
        return shutil.which("wkhtmltopdf")
    if conv == "inkscape":
        return shutil.which("inkscape")
    if conv == "cairosvg":
        try:
            import cairosvg  # noqa: F401
            return True
        except Exception:
            return None
    if conv == "libreoffice":
        return shutil.which("soffice")
    if conv == "raster":
        try:
            import PIL  # noqa: F401
        except Exception:
            return None
        return shutil.which("rsvg-convert") or shutil.which("convert")
    return None


def convert_one(conv, svg, pdf, work):
    (w, wpt), (h, hpt) = svg_size(svg)
    to = 900
    if conv == "rsvg":
        subprocess.run(["rsvg-convert", "-f", "pdf", "-o", pdf, svg], check=True, timeout=to)
    elif conv == "chrome":
        html = os.path.join(work, os.path.basename(svg) + ".html")
        with open(html, "w") as f:
            f.write(f"<!DOCTYPE html><html><head><style>@page {{ size: {w} {h}; margin: 0 }}"
                    f"html, body {{ margin: 0; padding: 0 }} img {{ display: block; width: {w}; "
                    f"height: {h} }}</style></head><body><img src=\"{os.path.abspath(svg)}\"></body></html>")
        subprocess.run([find_chrome(), "--headless=new", "--no-sandbox", "--disable-gpu",
                        "--no-pdf-header-footer", "--allow-file-access-from-files",
                        f"--print-to-pdf={pdf}", "file://" + html], check=True, timeout=to,
                       capture_output=True)
    elif conv == "wkhtmltopdf":
        subprocess.run(["wkhtmltopdf", "-q", "--page-width", f"{wpt * 25.4 / 72:.2f}mm",
                        "--page-height", f"{hpt * 25.4 / 72:.2f}mm", "-T", "0", "-B", "0", "-L", "0",
                        "-R", "0", "--enable-local-file-access", svg, pdf], timeout=to,
                       capture_output=True)
    elif conv == "inkscape":
        subprocess.run(["inkscape", "--export-type=pdf", f"--export-filename={pdf}", svg], check=True,
                       timeout=to, capture_output=True)
    elif conv == "cairosvg":
        import cairosvg
        cairosvg.svg2pdf(url=svg, write_to=pdf)
    elif conv == "raster":
        from PIL import Image
        png = os.path.join(work, os.path.basename(svg) + ".png")
        if shutil.which("rsvg-convert"):
            subprocess.run(["rsvg-convert", "-f", "png", "-d", "150", "-p", "150", "-b", "white", "-o", png, svg],
                           check=True, timeout=to)
        else:
            subprocess.run(["convert", "-density", "150", svg, png], check=True, timeout=to)
        Image.open(png).convert("RGB").save(pdf, "PDF", resolution=150.0)
    if not os.path.exists(pdf) or os.path.getsize(pdf) == 0:
        raise RuntimeError("no PDF written")


def lo_batch(svgs, work):
    prof = tempfile.mkdtemp(prefix="lo-svg-")
    try:
        subprocess.run(["soffice", f"-env:UserInstallation=file://{prof}", "--headless", "--norestore",
                        "--convert-to", "pdf:draw_pdf_Export", "--outdir", work] + svgs,
                       capture_output=True, timeout=3600)
    finally:
        shutil.rmtree(prof, ignore_errors=True)
    return [os.path.join(work, os.path.splitext(os.path.basename(s))[0] + ".pdf") for s in svgs]


def convert_all(out, build):
    root = os.path.join(build, "pieces")
    if not os.path.isdir(root):
        say("SKIP", "svg", "all", "no SVG or EPS pages were made")
        return
    for tool in sorted(os.listdir(root)):
        td = os.path.join(root, tool)
        for name in sorted(os.listdir(td)):
            d = os.path.join(td, name)
            info_path = d + ".drawn.json"
            if not os.path.isdir(d) or not os.path.exists(info_path):
                continue
            with open(info_path, encoding="utf-8") as f:
                info = json.load(f)
            suite = info["suite"]
            variant = name[len(tool) + 1:-(len(suite) + 1)]
            files = sorted(x for x in os.listdir(d) if x.endswith((".svg", ".eps")))
            if not files:
                say("FAIL", tool, f"_build/pieces/{tool}/{name}", "no pages")
                continue
            drawn = [tuple(x) for x in info["drawn"]]
            if files[0].endswith(".eps"):
                convert_eps(out, tool, name, d, files, info, drawn, suite)
                continue
            vbase = variant[:-4] if variant.endswith("-svg") else variant
            for conv, desc in CONVERTERS:
                tgt_name = f"{tool}-{vbase}-{conv}-{suite}.pdf"
                if suite == "scatter" and conv != "rsvg":
                    say("SKIP", tool, tgt_name, "scatter suite: converted by rsvg-convert only")
                    continue
                if not available(conv):
                    say("SKIP", tool, tgt_name, f"{conv} missing: see TOOLS.txt")
                    continue
                work = tempfile.mkdtemp(prefix=f"svg-{conv}-")
                try:
                    svgs = [os.path.join(d, x) for x in files]
                    if conv == "libreoffice":
                        pdfs = lo_batch(svgs, work)
                    else:
                        pdfs = []
                        for s in svgs:
                            pp = os.path.join(work, os.path.basename(s)[:-4] + ".pdf")
                            convert_one(conv, s, pp, work)
                            pdfs.append(pp)
                    pdfs = [p for p in pdfs if os.path.exists(p) and os.path.getsize(p)]
                    if len(pdfs) != len(svgs):
                        raise RuntimeError(f"{len(pdfs)} of {len(svgs)} pages converted")
                    # a page with very many objects cannot be joined in memory: leave it out
                    keep, d2, nd2 = [], [], list(info.get("not_drawn", []))
                    for pp, dd in zip(pdfs, drawn):
                        k = object_count(pp)
                        if k > MAX_OBJECTS:
                            nd2.append({"id": dd[0], "title": dd[1], "reason":
                                        f"{conv} wrote {k} objects ({os.path.getsize(pp) // 1000000} MB) for "
                                        f"this page (for example a transparency group per marker): too many "
                                        f"to join with the other pages"})
                        else:
                            keep.append(pp)
                            d2.append(dd)
                    if not keep:
                        raise RuntimeError("every page has too many objects to join")
                    tgt = os.path.join(out, tool, tgt_name)
                    os.makedirs(os.path.dirname(tgt), exist_ok=True)
                    util.join_pdfs(keep, tgt)
                    util.register(tgt, tool, f"{vbase}-{conv}", f"{info['route']}, then PDF by {desc}",
                                  suite, drawn=d2, not_drawn=nd2,
                                  drawing=info.get("drawing", ""), out=out)
                    pdfs = keep
                    say("MADE", tool, f"{tool}/{tgt_name}", f"{len(pdfs)} pages, {desc}")
                except Exception as e:
                    say("FAIL", tool, f"{tool}/{tgt_name}", f"{conv}: {str(e)[:200]}")
                finally:
                    shutil.rmtree(work, ignore_errors=True)


def convert_eps(out, tool, name, d, files, info, drawn, suite):
    tgt_name = name.replace("-eps-", "-eps-gs-") + ".pdf"
    if not shutil.which("gs"):
        say("SKIP", tool, tgt_name, "ghostscript missing")
        return
    work = tempfile.mkdtemp(prefix="eps-")
    pdfs = []
    try:
        for x in files:
            pp = os.path.join(work, x[:-4] + ".pdf")
            subprocess.run(["gs", "-q", "-dNOPAUSE", "-dBATCH", "-dSAFER", "-sDEVICE=pdfwrite", "-dEPSCrop",
                            f"-sOutputFile={pp}", os.path.join(d, x)], check=True, timeout=900)
            pdfs.append(pp)
        tgt = os.path.join(out, tool, tgt_name)
        util.join_pdfs(pdfs, tgt)
        util.register(tgt, tool, "eps-gs", f"{info['route']}, then Ghostscript pdfwrite -dEPSCrop", suite,
                      drawn=drawn, not_drawn=info.get("not_drawn", []), drawing=info.get("drawing", ""), out=out)
        say("MADE", tool, f"{tool}/{tgt_name}", f"{len(pdfs)} pages, EPS by Ghostscript")
    except Exception as e:
        say("FAIL", tool, f"{tool}/{tgt_name}", str(e)[:200])
    finally:
        shutil.rmtree(work, ignore_errors=True)


def drawn_from_model(a):
    nd_ids = {}
    if a.notdrawn and os.path.exists(a.notdrawn):
        for line in open(a.notdrawn, encoding="utf-8"):
            pid, _, why = line.rstrip("\n").partition("\t")
            if pid:
                nd_ids[pid] = why
    drawn, nd = [], []
    with open(os.path.join(a.model, "manifest.tsv"), encoding="utf-8") as f:
        next(f)
        for line in f:
            n, pid, title, kind, variant = line.rstrip("\n").split("\t")
            if pid in nd_ids:
                nd.append({"id": pid, "title": title, "reason": nd_ids[pid]})
            else:
                drawn.append((pid, title, ""))
    with open(a.dir.rstrip("/") + ".drawn.json", "w", encoding="utf-8") as f:
        json.dump({"drawn": drawn, "not_drawn": nd, "suite": a.suite, "tool": a.tool,
                   "route": a.route, "drawing": ""}, f, indent=1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd")
    ap.add_argument("--out")
    ap.add_argument("--build")
    ap.add_argument("--model")
    ap.add_argument("--dir")
    ap.add_argument("--tool")
    ap.add_argument("--suite")
    ap.add_argument("--route")
    ap.add_argument("--notdrawn", default="")
    a = ap.parse_args()
    if a.cmd == "convert":
        convert_all(a.out, a.build)
    else:
        drawn_from_model(a)


if __name__ == "__main__":
    main()
__END_OF_SVGCONV_PY__
cat > "$SRC/kinds_csv.py" <<'__END_OF_KINDS_CSV_PY__'
"""kinds_csv.py: write chart-kinds.csv, the data of the less used kinds of graph,
when none is given.  Fixed formulas and random.Random(2026): every run writes
the same file.

usage: kinds_csv.py OUT.csv

Columns: graph, kind, axes, series, label, x, y, z, size, open, high, low, close,
purpose.  Numbers in Python's shortest round-trip form (up to 17 significant
digits); empty cells are not used by that graph.
"""
import csv
import math
import random
import sys

COLS = ["graph", "kind", "axes", "series", "label", "x", "y", "z", "size", "open", "high",
        "low", "close", "purpose"]


def num(v):
    return "" if v is None else repr(float(v))


def main(path):
    rng = random.Random(2026)
    rows = []

    def add(g, kind, axes, series, purpose, label="", **v):
        r = {"graph": g, "kind": kind, "axes": axes, "series": series, "label": label,
             "purpose": purpose}
        for c in ("x", "y", "z", "size", "open", "high", "low", "close"):
            r[c] = num(v.get(c))
        rows.append(r)

    def anchors(g, kind, axes, lo, hi, what="axis limits"):
        add(g, kind, axes, "anchor", f"fixes the lower {what}", x=lo[0], y=lo[1])
        add(g, kind, axes, "anchor", f"fixes the upper {what}", x=hi[0], y=hi[1])

    A = "linear x 0..10, symlog y -1000..1000 (linear for |y| < 1)"
    anchors(1, "symlog", A, (0, -1000), (10, 1000))
    for i, y in enumerate([-999, -500, -100, -50, -10, -5, -1, -0.5, -0.1, 0, 0, 0.1, 0.5, 1, 5, 10,
                           50, 100, 500, 999]):
        add(1, "symlog", A, "values", "spans zero and both signs across six decades", x=0.5 + i * 0.4575, y=y)
    A = "linear x 0..10, logit y 0.001..0.999"
    anchors(2, "logit", A, (0, 0.001), (10, 0.999))
    for i, y in enumerate([0.0015, 0.005, 0.01, 0.05, 0.1, 0.25, 1 / 3, 0.5, 0.5, 2 / 3, 0.75, 0.9, 0.95,
                           0.99, 0.995, 0.9985]):
        add(2, "logit", A, "probability", "probabilities close to 0, 1/2 and 1", x=0.5 + i * 0.6, y=y)
    A = "linear x -4..4, normal-probability (probit) y 0.001..0.999"
    anchors(3, "probit", A, (-4, 0.001), (4, 0.999))
    sample = sorted(rng.gauss(0, 1) for _ in range(30))
    for i, x in enumerate(sample, 1):
        add(3, "probit", A, "sample", "sorted normal sample at plotting position (i - 0.5) / n: a straight line",
            x=x, y=(i - 0.5) / 30)
    A = "linear x 0..10, square-root y 0..100"
    anchors(4, "sqrt", A, (0, 0), (10, 100))
    for i in range(1, 20):
        x = i * 0.5
        add(4, "sqrt", A, "square", "y = x^2: a straight line on a square-root axis", x=x, y=x * x)
    for x in (1.1, 3.3, 7.7, 9.9):
        add(4, "sqrt", A, "near", "points on or next to the line", x=x, y=x * x * (1.0 if x != 3.3 else 1.05))
    A = "reciprocal x (1/T) 250..1000 K, log y 1e-4..1e5 (Arrhenius plot)"
    anchors(5, "reciprocal", A, (250, 1e-4), (1000, 1e5))
    for ea, a in ((50, 1e7), (75, 1e10)):
        for i in range(14):
            t = 260 + i * (950 - 260) / 13
            add(5, "reciprocal", A, f"Ea {ea} kJ/mol", "k = A exp(-Ea / (R T)): straight on a 1/T axis",
                x=t, y=a * math.exp(-ea * 1000 / (8.314462618 * t)))
    A = "polar: x = angle in degrees (0 at the right, counter-clockwise), y = radius 0..10"
    add(6, "polar", A, "anchor", "fixes the radius range (centre)", x=0, y=0)
    add(6, "polar", A, "anchor", "fixes the radius range (rim)", x=0, y=10)
    for i in range(24):
        th = i * 15
        add(6, "polar", A, "rose", "rose r = 5 + 4 cos 3 theta", x=th, y=5 + 4 * math.cos(math.radians(3 * th)))
    for th, r in ((1, 9.5), (89, 2), (91, 7.25), (179.5, 4), (181, 1), (269, 6), (271, 8.5), (359, 3),
                  (45, 5.5), (330, 9)):
        add(6, "polar", A, "points", "single points at awkward angles and radii", x=th, y=r)
    A = "radar: label = axis name (6 axes, clockwise from the top), y = value 0..100"
    axes = ["speed", "power", "range", "cost", "comfort", "safety"]
    for m in ("model A", "model B", "model C"):
        for i, ax in enumerate(axes):
            add(7, "radar", A, m, "one value per axis", label=ax, x=i, y=round(rng.uniform(20, 100) * 4) / 4)
    A = ("ridgeline: series = category (one baseline each, bottom to top in file order), x 0..10, "
         "y = density (the curve, not samples)")
    for name, mu, sd in (("January", 2.0, 0.8), ("April", 4.5, 1.2), ("July", 7.5, 0.6),
                         ("October", 5.0, 1.6), ("December", 3.0, 0.45)):
        for i in range(41):
            x = i * 0.25
            add(8, "ridgeline", A, name, f"normal density, mean {mu}, sd {sd}", x=x,
                y=math.exp(-0.5 * ((x - mu) / sd) ** 2) / (sd * math.sqrt(2 * math.pi)))
    A = ("marimekko: label = column, size = column width (its total), series = segment, y = segment "
         "share of the column (0..1); columns left to right in file order")
    for col, w, shares in (("North", 40.0, (0.5, 0.3, 0.2)), ("South", 25.25, (0.125, 0.5, 0.375)),
                           ("East", 20.0, (0.3333, 0.3333, 0.3334)), ("West", 14.5, (0.7, 0.05, 0.25))):
        for s, sh in zip(("product A", "product B", "product C"), shares):
            add(9, "marimekko", A, s, "segment of a column whose width is a value", label=col, y=sh, size=w)
    A = "variable-width bars: label = bar, size = bar width (a value), y = bar height; left to right"
    for lab, w, h in (("a", 1.5, 3.25), ("b", 0.75, 7), ("c", 3, 1.1), ("d", 1.25, 4.5), ("e", 0.5, 9.9), ("f", 1, 2)):
        add(10, "variable-width", A, "bars", "the width carries a value too", label=lab, y=h, size=w)
    A = "bubble: x 0..100, y 0..100, size = bubble area value (legend sizes 10, 100, 1000, 10000)"
    add(11, "bubble", A, "anchor", "fixes the lower axis limits", x=0, y=0, size=1)
    add(11, "bubble", A, "anchor", "fixes the upper axis limits", x=100, y=100, size=1)
    for g in ("group B", "group A"):
        for _ in range(12):
            add(11, "bubble", A, g, "size spans more than three decades", x=rng.uniform(5, 95), y=rng.uniform(5, 95),
                size=10 ** rng.uniform(0.5, 4.1))
    for g, kind, base in ((12, "candlestick", 101.25), (13, "ohlc", 0.0123)):
        A = (f"{kind}: x = trading day number, label = date, open/high/low/close prices (around {base})")
        o = base
        for d in range(1, 21):
            c = o * (1 + rng.gauss(0, 0.012)) if d != 10 else o
            hi = max(o, c) * (1 + abs(rng.gauss(0, 0.006)))
            lo = min(o, c) * (1 - abs(rng.gauss(0, 0.006)))
            r6 = (lambda v: round(v, 6)) if g == 12 else (lambda v: round(v, 12))
            add(g, kind, A, "price", "doji: open equals close" if d == 10 else ("up day" if c >= o else "down day"),
                label=f"2026-0{3 if g == 12 else 4}-{d:02d}", x=d, open=r6(o), high=r6(hi), low=r6(lo), close=r6(c))
            o = r6(c)
    A = "waterfall: label = step, y = change (series relative) or running total (series total); steps left to right"
    add(14, "waterfall", A, "total", "a step up or down, or a total bar from zero", label="start", y=1000)
    tot = 1000.0
    for lab, v in (("sales", 250.5), ("returns", -80.25), ("services", 60), ("costs", -240), ("interest", -35.5),
                   ("tax", -14)):
        add(14, "waterfall", A, "relative", "a step up or down, or a total bar from zero", label=lab, y=v)
        tot += v
    add(14, "waterfall", A, "total", "a step up or down, or a total bar from zero", label="end", y=tot)
    A = ("parallel coordinates: series = item, label = axis (left to right), x = axis number, y = value on that "
         "axis's own scale")
    names = ["mpg", "cylinders", "displacement", "horsepower", "weight", "margin %"]
    for c in range(1, 9):
        vals = [rng.uniform(10, 40), rng.choice([4, 6, 8]), rng.uniform(70, 455), rng.uniform(46, 230),
                rng.uniform(1613, 4951), rng.uniform(-12.5, 25)]
        for i, (nm, v) in enumerate(zip(names, vals)):
            add(15, "parallel", A, f"car {c}", "axes have different ranges, one has negatives", label=nm, x=i,
                y=round(v * 4) / 4)
    A = "slope chart: series = item, label = time point, x = 0 (2020) or 1 (2025), y = value"
    for cty in ("Austria", "Belgium", "Chile", "Denmark", "Estonia", "France"):
        a = round(rng.uniform(20, 60) * 4) / 4
        add(16, "slope", A, cty, "start value", label="2020", x=0, y=a)
        add(16, "slope", A, cty, "end value", label="2025", x=1, y=round((a + rng.uniform(-15, 15)) * 4) / 4)
    A = ("dumbbell: series = category (row, top to bottom in file order), label = low or high, x = value, "
         "y = row number")
    for i in range(1, 8):
        lo = round(rng.uniform(0, 60) * 4) / 4
        hi = lo if i == 5 else round(rng.uniform(lo, 100) * 4) / 4
        add(17, "dumbbell", A, f"group {i}", "low end", label="low", x=lo, y=i)
        add(17, "dumbbell", A, f"group {i}", "high end" if i != 5 else "high end equal to the low end",
            label="high", x=hi, y=i)
    A = "hexbin: x -4..6, y -4..6, 2000 points binned into hexagons (counts on a colour bar)"
    anchors(18, "hexbin", A, (-4, -4), (6, 6))
    for i in range(2000):
        if i < 500:
            add(18, "hexbin", A, "cluster", "point to be binned", x=rng.gauss(3, 0.5), y=rng.gauss(3, 0.5))
        else:
            x = rng.gauss(0, 1)
            add(18, "hexbin", A, "cloud", "point to be binned", x=x, y=0.6 * x + rng.gauss(0, 0.8))
    A = ("ternary: x = a, y = b, z = c, fractions with a + b + c = 1 (a at the bottom left corner, b at the "
         "bottom right, c at the top)")
    for (a, b, c), what in (((1, 0, 0), "corner a"), ((0, 1, 0), "corner b"), ((0, 0, 1), "corner c"),
                            ((1 / 3, 1 / 3, 1 / 3), "centre"), ((0.5, 0.5, 0), "edge a-b middle"),
                            ((0, 0.25, 0.75), "edge b-c"), ((0.125, 0, 0.875), "edge a-c"),
                            ((0.123456789012345, 0.234567890123456, 0.641975320864199), "many digits")):
        add(19, "ternary", A, "reference", what, x=a, y=b, z=c)
    for _ in range(25):
        u, v = sorted((rng.random(), rng.random()))
        add(19, "ternary", A, "sample", "random composition", x=u, y=v - u, z=1 - v)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, COLS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} rows, 19 graphs -> {path}")


if __name__ == "__main__":
    main(sys.argv[1])
__END_OF_KINDS_CSV_PY__
cat > "$SRC/thresholds.py" <<'__END_OF_THRESHOLDS_PY__'
"""thresholds.py: pages that sit just either side of pdfgraph2csv's thresholds.

usage: thresholds.py --out DIR --thresholds THRESHOLDS.md
                     [--scale F] [--ratios 0.9,1.1] [--names KEY,...] [--no-meta]

Each page is one plain graph written directly as PDF (no plotting library), so
every coordinate is exactly the one meant: a frame, ticks, numeric labels, a
heading naming the threshold, and one feature set to the page's test value.

  distances, fractions, angles: 0.9, 0.98, 1.02 and 1.1 x the threshold
  counts:                       threshold - 1, threshold, threshold + 1

Thresholds are keyed module.name (names repeat across modules) and read from
THRESHOLDS.md; built-in values (the table of 2026-12-04) are used when it is
missing.  Output: thr-<module>.<name>.pdf with a .meta each,
thresholds-tests.csv, and a copy of THRESHOLDS.md.

--scale F redraws every coordinate, width and font size x F, the test value
included (the scales suite uses this for its figure property).  --ratios picks
the ratios to draw (counts: "-1,+1" style offsets are mapped from 0.9 and 1.1).
"""
import argparse
import csv
import hashlib
import math
import os
import re
import shutil
import sys
import zlib

BUILTIN = {
    "charts.bar_rules.BAR_BASE_PT": 0.75, "charts.bar_shapes.ABUT_PT": 0.75, "charts.bar_shapes.BAR_MIN_PT": 0.3,
    "charts.bars._CATEGORY_WIDTH_FRAC": 0.9, "charts.bar_shapes.BAR_WIDTH_SAME": 0.05,
    "output.rows._MARKER_MAX_PT": 3.5, "marks.symbols._DOT_MAX_PT": 1.0,
    "marks.symbols._SQUARE_ASPECT": 0.85, "marks.symbols._ELONGATED": 1.8,
    "marks.symbols._EQUILATERAL_LO": 0.8, "marks.symbols._EQUILATERAL_HI": 0.93,
    "charts.lines.SAME_POINT_PT": 0.05, "charts.lines._JOIN_PT": 0.01,
    "charts.lines._DASH_GAP_MIN_PT": 0.05, "charts.lines._DASHES_MIN": 6, "charts.lines._SERIES_MIN": 3,
    "axes.group_tools.TICK_SAME_PT": 0.05, "axes.segments._TICK_MAX_PT": 12, "axes.group_tools.FRAME_MIN_PT": 30,
    "axes.group_tools._EVEN_GAPS_FRAC": 0.05, "axes.checks._CORNER_MEET_PT": 1.0,
    "axes.checks._MIRROR_TICK_PT": 0.1, "charts.errbars._CAP_MIN_PT": 0.5, "charts.errbars.BAR_MIN_PT": 0.5,
    "charts.stems._STEM_FOOT_PT": 0.25, "read.interpreter._SPACE_EMS": 0.15,
    "read.interpreter._TJ_SPLIT_EMS": 0.1, "read.interpreter._NUMBER_GAP_EMS": 0.6,
    "text.items._UPRIGHT_DEG": 10, "axes.group_tools._SLANT_MIN_DEG": 5, "text.shared_labels._SNAP_DEG": 15,
    "axes.category_labels.CATS_MIN": 3, "parts._TILES_MIN": 50, "stages.symbols._HATCH_MIN": 20,
    "marks.filters.placed._CROWD_MIN": 100, "charts.heat_tiles._HEX_MIN": 5, "charts.ridges._RIDGE_MIN": 3,
    "read.tokenizer._DECIMALS_MAX": 12, "read.interpreter._PICTURE_MIN_PT": 30.0,
    "naming.legend.keys.LABEL_LEVEL_EMS": 0.6, "naming.legend.keys._LABEL_AFTER_EMS": 3,
}
RATIOS = (0.9, 0.98, 1.02, 1.1)


def parse_thresholds(path):
    """{module.name: dict(value, section, meaning, tests, fixed)}"""
    out = {}
    if not path or not os.path.exists(path):
        return out
    sec = ""
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.startswith("## "):
                sec = re.sub(r"\s*\(\d+\)\s*$", "", line[3:].strip())
                continue
            if not line.startswith("| ") or line.startswith("| name") or line.startswith("|---"):
                continue
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cells) < 4:
                continue
            name, module, value, meaning = cells[:4]
            tests = cells[4] if len(cells) > 4 else ""
            fixed = "*fixed*" in name
            name = name.replace("*fixed*", "").strip()
            try:
                v = float(value)
            except ValueError:
                continue
            out[f"{module}.{name}"] = dict(value=v, section=sec, meaning=meaning, tests=tests,
                                           fixed=fixed, text=value)
    return out


# ------------------------------------------------------------------ PDF writer

def f6(v, dec=6):
    s = f"{v:.{dec}f}".rstrip("0").rstrip(".")
    return "0" if s in ("", "-0") else s


class Page:
    """Content of one page in design points; everything is multiplied by s."""
    X0, Y0, PW, PH = 70.0, 50.0, 380.0, 260.0

    def __init__(self, s=1.0, dec=6):
        self.s = s
        self.dec = dec
        self.ops = []
        self.images = []
        self.W, self.H = 504.0 * s, 360.0 * s

    def n(self, v, dec=None):
        return f6(v * self.s, self.dec if dec is None else dec)

    def X(self, x, lo=0.0, hi=10.0):
        return self.X0 + (x - lo) / (hi - lo) * self.PW

    def Y(self, y, lo=0.0, hi=10.0):
        return self.Y0 + (y - lo) / (hi - lo) * self.PH

    def op(self, s):
        self.ops.append(s)

    def width(self, w):
        self.op(f"{self.n(w)} w")

    def color(self, rgb, stroke=False):
        r, g, b = rgb
        self.op(f"{f6(r, 4)} {f6(g, 4)} {f6(b, 4)} {'RG' if stroke else 'rg'}")

    def line(self, pts, w=0.8, rgb=(0, 0, 0), dec=None):
        self.color(rgb, True)
        self.width(w)
        self.op(f"{self.n(pts[0][0], dec)} {self.n(pts[0][1], dec)} m " +
                " ".join(f"{self.n(x, dec)} {self.n(y, dec)} l" for x, y in pts[1:]) + " S")

    def rect(self, x, y, w, h, rgb=(0.12, 0.47, 0.71), stroke=False):
        self.color(rgb, stroke)
        self.op(f"{self.n(x)} {self.n(y)} {self.n(w)} {self.n(h)} re {'S' if stroke else 'f'}")

    def poly(self, pts, rgb=(0.12, 0.47, 0.71), dec=None):
        self.color(rgb)
        self.op(f"{self.n(pts[0][0], dec)} {self.n(pts[0][1], dec)} m " +
                " ".join(f"{self.n(x, dec)} {self.n(y, dec)} l" for x, y in pts[1:]) + " h f")

    def circle(self, cx, cy, r, rgb=(0.12, 0.47, 0.71), dec=None):
        k = 0.5522847498 * r
        n = lambda v: self.n(v, dec)  # noqa: E731
        self.color(rgb)
        self.op(f"{n(cx + r)} {n(cy)} m {n(cx + r)} {n(cy + k)} {n(cx + k)} {n(cy + r)} {n(cx)} {n(cy + r)} c "
                f"{n(cx - k)} {n(cy + r)} {n(cx - r)} {n(cy + k)} {n(cx - r)} {n(cy)} c "
                f"{n(cx - r)} {n(cy - k)} {n(cx - k)} {n(cy - r)} {n(cx)} {n(cy - r)} c "
                f"{n(cx + k)} {n(cy - r)} {n(cx + r)} {n(cy - k)} {n(cx + r)} {n(cy)} c f")

    def text(self, x, y, s, size=8.0, angle=0.0, anchor="left", rgb=(0, 0, 0)):
        wid = len(s) * size * 0.55
        dx = {"left": 0, "center": -wid / 2, "right": -wid}[anchor]
        a = math.radians(angle)
        c, sn = math.cos(a), math.sin(a)
        tx, ty = x + dx * c, y + dx * sn
        self.color(rgb)
        self.op(f"BT /F1 {self.n(size)} Tf {f6(c, 6)} {f6(sn, 6)} {f6(-sn, 6)} {f6(c, 6)} "
                f"{self.n(tx)} {self.n(ty)} Tm ({esc(s)}) Tj ET")

    def tj(self, x, y, parts, size=8.0):
        """parts: list of strings and numbers (TJ moves in 1/1000 em)."""
        arr = " ".join(f"({esc(p)})" if isinstance(p, str) else f6(p, 3) for p in parts)
        self.color((0, 0, 0))
        self.op(f"BT /F1 {self.n(size)} Tf 1 0 0 1 {self.n(x)} {self.n(y)} Tm [{arr}] TJ ET")

    def image(self, x, y, w, h, px, py, rgb_bytes):
        name = f"Im{len(self.images) + 1}"
        self.images.append((name, px, py, rgb_bytes))
        self.op(f"q {self.n(w)} 0 0 {self.n(h)} {self.n(x)} {self.n(y)} cm /{name} Do Q")

    def frame(self, xlab=True, ylab=True, ticks=True, tick_len=4.0, x_ticks=None):
        """Axis lines, ticks and labels for 0..10 both ways."""
        self.line([(self.X0, self.Y0), (self.X0 + self.PW, self.Y0)])
        self.line([(self.X0, self.Y0), (self.X0, self.Y0 + self.PH)])
        xs = x_ticks if x_ticks is not None else [0, 2, 4, 6, 8, 10]
        for v in xs:
            if ticks:
                self.line([(self.X(v), self.Y0), (self.X(v), self.Y0 - tick_len)])
            if xlab:
                self.text(self.X(v), self.Y0 - tick_len - 9, f"{v:g}", anchor="center")
        for v in (0, 2, 4, 6, 8, 10):
            if ticks:
                self.line([(self.X0, self.Y(v)), (self.X0 - tick_len, self.Y(v))])
            if ylab:
                self.text(self.X0 - tick_len - 3, self.Y(v) - 3, f"{v:g}", anchor="right")

    def heading(self, s):
        self.text(self.X0 + self.PW / 2, self.Y0 + self.PH + 22, s, size=9, anchor="center")


def esc(s):
    return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def write_pdf(pages, path):
    """pages: list of Page.  A small, deterministic PDF 1.4 file."""
    objs = [None, None]                      # 1 catalog, 2 pages
    font = len(objs) + 1
    objs.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    kids = []
    for pg in pages:
        content = "\n".join(pg.ops).encode("latin-1")
        comp = zlib.compress(content, 9)
        cnum = len(objs) + 1
        objs.append(b"<< /Length %d /Filter /FlateDecode >>\nstream\n" % len(comp) + comp + b"\nendstream")
        xo = []
        for name, px, py, data in pg.images:
            inum = len(objs) + 1
            d = zlib.compress(data, 9)
            objs.append(b"<< /Type /XObject /Subtype /Image /Width %d /Height %d /ColorSpace /DeviceRGB "
                        b"/BitsPerComponent 8 /Filter /FlateDecode /Length %d >>\nstream\n" % (px, py, len(d))
                        + d + b"\nendstream")
            xo.append(f"/{name} {inum} 0 R")
        res = f"<< /Font << /F1 {font} 0 R >>" + (f" /XObject << {' '.join(xo)} >>" if xo else "") + " >>"
        pnum = len(objs) + 1
        objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {f6(pg.W, 4)} {f6(pg.H, 4)}] "
                    f"/Resources {res} /Contents {cnum} 0 R >>".encode())
        kids.append(pnum)
    objs[0] = b"<< /Type /Catalog /Pages 2 0 R >>"
    objs[1] = f"<< /Type /Pages /Kids [{' '.join(f'{k} 0 R' for k in kids)}] /Count {len(kids)} >>".encode()
    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offs = []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    x = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    for o in offs:
        out += b"%010d 00000 n \n" % o
    ident = hashlib.md5(bytes(out)).hexdigest().encode()
    out += (b"trailer\n<< /Size %d /Root 1 0 R /ID [<%s> <%s>] >>\nstartxref\n%d\n%%%%EOF\n"
            % (len(objs) + 1, ident, ident, x))
    with open(path, "wb") as f:
        f.write(out)


# ------------------------------------------------------------------ scenarios

SCEN = {}
BLUE, ORANGE, GREEN, RED = (0.12, 0.47, 0.71), (1.0, 0.5, 0.05), (0.17, 0.63, 0.17), (0.84, 0.15, 0.16)


def scenario(key, kind="distance"):
    def deco(fn):
        SCEN[key] = (fn, kind)
        return fn
    return deco


def bars_at(pg, v_rise=0.0, widths=None, gaps=None, xs=None, heights=(3, 7, 2, 5, 4)):
    rows = []
    for i, h in enumerate(heights):
        x = xs[i] if xs else 1 + i * 2
        w = widths[i] if widths else 24.0
        x0 = pg.X(x) - w / 2
        pg.rect(x0, pg.Y0 + v_rise, w, pg.Y(h) - pg.Y0 - v_rise)
        rows.append(f"bar {i + 1}: x {x:g}, height {h:g}, width {w:g} pt, foot {v_rise:g} pt above the axis")
    return rows


@scenario("charts.bar_rules.BAR_BASE_PT")
def _(pg, v):
    pg.frame()
    return "bar feet raised above the x axis line", bars_at(pg, v_rise=v)


@scenario("charts.bar_shapes.ABUT_PT")
def _(pg, v):
    pg.frame()
    widths = [40.0, 20, 60, 30, 50, 25]
    heights = [3.25, 7, 1.1, 4.5, 9.9, 2]
    x = pg.X0 + 20
    rows = []
    for i, (w, h) in enumerate(zip(widths, heights)):
        pg.rect(x, pg.Y0, w, pg.Y(h) - pg.Y0)
        rows.append(f"bar {i + 1}: left {x - pg.X0:g} pt, width {w:g} pt, height {h:g}")
        x += w + v
    return f"variable-width bars with a gap between neighbours", rows


@scenario("charts.bar_shapes.BAR_MIN_PT")
def _(pg, v):
    pg.frame()
    return "bar width in points", bars_at(pg, widths=[v] * 5)


@scenario("charts.bars._CATEGORY_WIDTH_FRAC", "fraction")
def _(pg, v):
    pg.frame(xlab=False, x_ticks=[1, 3, 5, 7, 9])
    for i, c in enumerate("ABCDE"):
        pg.text(pg.X(1 + 2 * i), pg.Y0 - 13, c, anchor="center")
    w = v * (pg.X(3) - pg.X(1))
    return "bar width as a share of the category spacing", bars_at(pg, widths=[w] * 5)


@scenario("charts.bar_shapes.BAR_WIDTH_SAME", "fraction")
def _(pg, v):
    pg.frame()
    return "relative difference between bar widths", bars_at(pg, widths=[24, 24 * (1 + v)] * 2 + [24])


def scatter_points():
    return [(1 + 0.7 * i, 2 + (i * 37 % 11) * 0.65) for i in range(12)]


@scenario("output.rows._MARKER_MAX_PT")
def _(pg, v):
    pg.frame()
    rows = []
    for x, y in scatter_points():
        pg.circle(pg.X(x), pg.Y(y), v / 2)
        rows.append(f"circle at ({x:g}, {y:g}), diameter {v:g} pt")
    return "circle marker diameter", rows


def reg_poly(cx, cy, k, rx, ry, rot=0.0):
    return [(cx + rx * math.cos(rot + 2 * math.pi * i / k), cy + ry * math.sin(rot + 2 * math.pi * i / k))
            for i in range(k)]


@scenario("marks.symbols._DOT_MAX_PT")
def _(pg, v):
    pg.frame()
    rows = []
    for x, y in scatter_points():
        pg.poly(reg_poly(pg.X(x), pg.Y(y), 8, v / 2, v / 2, math.pi / 8))
        rows.append(f"8-corner polygon at ({x:g}, {y:g}), size {v:g} pt")
    return "size of round 8-corner polygons", rows


def marker_scatter(pg, make, what):
    pg.frame()
    rows = []
    for x, y in scatter_points():
        pg.poly(make(pg.X(x), pg.Y(y)))
        rows.append(f"{what} at ({x:g}, {y:g})")
    return rows


@scenario("marks.symbols._SQUARE_ASPECT", "fraction")
def _(pg, v):
    w = 6.0
    return "aspect of rectangle markers (height / width)", marker_scatter(
        pg, lambda cx, cy: [(cx - w / 2, cy - w * v / 2), (cx + w / 2, cy - w * v / 2), (cx + w / 2, cy + w * v / 2),
                            (cx - w / 2, cy + w * v / 2)], f"rectangle 6 x {6 * v:g} pt")


@scenario("marks.symbols._ELONGATED", "fraction")
def _(pg, v):
    w = 5.0
    return "elongation of diamond markers (height / width)", marker_scatter(
        pg, lambda cx, cy: [(cx, cy + w * v / 2), (cx + w / 2, cy), (cx, cy - w * v / 2), (cx - w / 2, cy)],
        f"diamond 5 x {5 * v:g} pt")


def tri(v):
    w = 6.0
    return lambda cx, cy: [(cx - w / 2, cy - w * v / 2), (cx + w / 2, cy - w * v / 2), (cx, cy + w * v / 2)]


@scenario("marks.symbols._EQUILATERAL_LO", "fraction")
def _(pg, v):
    return "box aspect of triangle markers (height / width)", marker_scatter(pg, tri(v), f"triangle 6 x {6 * v:g} pt")


@scenario("marks.symbols._EQUILATERAL_HI", "fraction")
def _(pg, v):
    return "box aspect of triangle markers (height / width)", marker_scatter(pg, tri(v), f"triangle 6 x {6 * v:g} pt")


def series(n_=10):
    return [(0.5 + i * 9.0 / (n_ - 1), 5 + 3 * math.sin(i * 0.8)) for i in range(n_)]


@scenario("charts.lines.SAME_POINT_PT")
def _(pg, v):
    pg.frame()
    pts = []
    for x, y in series():
        pts += [(pg.X(x), pg.Y(y)), (pg.X(x) + v, pg.Y(y))]
    pg.line(pts, 1.5, BLUE)
    return "a repeated vertex after each vertex of a line", [f"vertex ({x:g}, {y:.6g}) and a copy {v:g} pt to the right" for x, y in series()]


@scenario("charts.lines._JOIN_PT")
def _(pg, v):
    pg.frame()
    pts = [(pg.X(x), pg.Y(y)) for x, y in series()]
    rows = []
    for (a, b), (c, d) in zip(pts, pts[1:]):
        L = math.hypot(c - a, d - b)
        ux, uy = (c - a) / L, (d - b) / L
        pg.line([(a, b), (c - ux * v, d - uy * v)], 1.5, BLUE)
        rows.append(f"piece from ({a:.4f}, {b:.4f}) stopping {v:g} pt short of the next vertex")
    return "gap between separately stroked pieces of a line", rows


@scenario("charts.lines._DASH_GAP_MIN_PT")
def _(pg, v):
    pg.frame()
    y = pg.Y(5)
    x = pg.X(0.5)
    rows = []
    for i in range(30):
        pg.line([(x, y), (x + 8, y)], 1.5, BLUE)
        rows.append(f"dash {i + 1}: {x - pg.X0:.4f} to {x + 8 - pg.X0:.4f} pt")
        x += 8 + v
    return "gap between dashes drawn as separate pieces", rows


@scenario("charts.lines._DASHES_MIN", "count")
def _(pg, v):
    pg.frame()
    y = pg.Y(5)
    x = pg.X(1)
    for i in range(int(v)):
        pg.line([(x, y), (x + 8, y)], 1.5, BLUE)
        x += 12
    return "number of dashes", [f"{int(v)} dashes of 8 pt with 4 pt gaps at y = 5"]


@scenario("charts.lines._SERIES_MIN", "count")
def _(pg, v):
    pg.frame()
    pts = series(max(int(v), 1))
    if len(pts) >= 2:
        pg.line([(pg.X(x), pg.Y(y)) for x, y in pts], 1.5, BLUE)
    for x, y in pts:
        pg.circle(pg.X(x), pg.Y(y), 2)
    return "points in a line series", [f"point ({x:.6g}, {y:.6g})" for x, y in pts]


@scenario("axes.group_tools.TICK_SAME_PT")
def _(pg, v):
    pg.frame()
    for t in (0, 2, 4, 6, 8, 10):
        pg.line([(pg.X(t) + v, pg.Y0), (pg.X(t) + v, pg.Y0 - 4)])
        pg.line([(pg.X0, pg.Y(t) + v), (pg.X0 - 4, pg.Y(t) + v)])
    return "offset of a second copy of every tick", [f"every tick drawn again {v:g} pt along its axis"]


@scenario("axes.segments._TICK_MAX_PT")
def _(pg, v):
    pg.frame(tick_len=v)
    return "tick length", [f"ticks {v:g} pt long"]


@scenario("axes.group_tools.FRAME_MIN_PT")
def _(pg, v):
    x0, y0 = pg.X0 + 150, pg.Y0 + 100
    pg.line([(x0, y0), (x0 + v, y0), (x0 + v, y0 + v), (x0, y0 + v), (x0, y0)])
    for i in range(3):
        t = i / 2
        pg.line([(x0 + t * v, y0), (x0 + t * v, y0 - 3)])
        pg.text(x0 + t * v, y0 - 11, f"{i}", size=6, anchor="center")
        pg.line([(x0, y0 + t * v), (x0 - 3, y0 + t * v)])
        pg.text(x0 - 5, y0 + t * v - 2, f"{i}", size=6, anchor="right")
    pg.circle(x0 + v / 2, y0 + v / 2, 1.5)
    return "side of a small square plot frame", [f"frame {v:g} x {v:g} pt, axes 0..2, one point at (1, 1)"]


@scenario("axes.group_tools._EVEN_GAPS_FRAC", "fraction")
def _(pg, v):
    xs = [0, 2, 4, 6, 8, 10]
    pg.line([(pg.X0, pg.Y0), (pg.X0 + pg.PW, pg.Y0)])
    pg.line([(pg.X0, pg.Y0), (pg.X0, pg.Y0 + pg.PH)])
    gap = pg.X(2) - pg.X(0)
    pos = [pg.X0 + i * gap for i in range(6)]
    pos[3] = pos[2] + gap * (1 + v)
    for p, t in zip(pos, xs):
        pg.line([(p, pg.Y0), (p, pg.Y0 - 4)])
        pg.text(p, pg.Y0 - 13, f"{t}", anchor="center")
    for t in (0, 2, 4, 6, 8, 10):
        pg.line([(pg.X0, pg.Y(t)), (pg.X0 - 4, pg.Y(t))])
        pg.text(pg.X0 - 7, pg.Y(t) - 3, f"{t}", anchor="right")
    return "error of one tick gap", [f"the gap from tick 4 to tick 6 is {1 + v:g} x the others"]


@scenario("axes.checks._CORNER_MEET_PT")
def _(pg, v):
    pg.line([(pg.X0 + v, pg.Y0), (pg.X0 + pg.PW, pg.Y0)])
    pg.line([(pg.X0, pg.Y0 + v), (pg.X0, pg.Y0 + pg.PH)])
    for t in (0, 2, 4, 6, 8, 10):
        pg.line([(pg.X(t), pg.Y0), (pg.X(t), pg.Y0 - 4)])
        pg.text(pg.X(t), pg.Y0 - 13, f"{t}", anchor="center")
        pg.line([(pg.X0, pg.Y(t)), (pg.X0 - 4, pg.Y(t))])
        pg.text(pg.X0 - 7, pg.Y(t) - 3, f"{t}", anchor="right")
    return "gap where the axis lines meet", [f"both axis lines stop {v:g} pt short of the corner"]


@scenario("axes.checks._MIRROR_TICK_PT")
def _(pg, v):
    pg.frame()
    top = pg.Y0 + pg.PH
    pg.line([(pg.X0, top), (pg.X0 + pg.PW, top)])
    for t in (0, 2, 4, 6, 8, 10):
        pg.line([(pg.X(t) + v, top), (pg.X(t) + v, top - 4)])
    return "offset of mirrored top ticks", [f"top ticks {v:g} pt right of the bottom ones"]


@scenario("charts.errbars._CAP_MIN_PT")
def _(pg, v):
    pg.frame()
    rows = bars_at(pg)
    for i, h in enumerate((3, 7, 2, 5, 4)):
        x = pg.X(1 + 2 * i)
        lo, hi = pg.Y(h - 0.8), pg.Y(h + 0.8)
        pg.line([(x, lo), (x, hi)])
        pg.line([(x - v / 2, lo), (x + v / 2, lo)])
        pg.line([(x - v / 2, hi), (x + v / 2, hi)])
    return "error-bar cap length", rows + [f"error bars +- 0.8 with caps {v:g} pt long"]


@scenario("charts.errbars.BAR_MIN_PT")
def _(pg, v):
    pg.frame()
    rows = []
    for x, y in scatter_points()[:8]:
        cx, cy = pg.X(x), pg.Y(y)
        pg.circle(cx, cy, 2)
        pg.line([(cx, cy - v / 2), (cx, cy + v / 2)])
        pg.line([(cx - 3, cy - v / 2), (cx + 3, cy - v / 2)])
        pg.line([(cx - 3, cy + v / 2), (cx + 3, cy + v / 2)])
        rows.append(f"point ({x:g}, {y:g}) with an error bar {v:g} pt long")
    return "error-bar length", rows


@scenario("charts.stems._STEM_FOOT_PT")
def _(pg, v):
    pg.frame()
    z = pg.Y(5)
    pg.line([(pg.X0, z), (pg.X0 + pg.PW, z)], 0.8, (0.5, 0.5, 0.5))
    rows = []
    for i in range(9):
        x = pg.X(1 + i)
        y = 5 + 3.5 * math.sin(i * 1.3)
        foot = z + v if y > 5 else z - v
        pg.line([(x, foot), (x, pg.Y(y))], 1.0, BLUE)
        pg.circle(x, pg.Y(y), 2.5)
        rows.append(f"stem at x {1 + i}, top {y:.6g}, foot {v:g} pt off the zero line")
    return "stem feet off the zero line", rows


def digit_labels(pg, gap_ems, size=8.0, how="strings"):
    """x tick labels with more than one digit, each written as asked."""
    for t in (0, 20, 40, 60, 80, 100):
        x = pg.X(t / 10)
        s = str(t)
        pg.line([(x, pg.Y0), (x, pg.Y0 - 4)])
        cw = size * 0.556
        tot = len(s) * cw + (len(s) - 1) * gap_ems * size
        x0 = x - tot / 2
        if how == "strings":
            for k, ch in enumerate(s):
                pg.tj(x0 + k * (cw + gap_ems * size), pg.Y0 - 13, [ch], size)
        else:
            parts = []
            for k, ch in enumerate(s):
                if k:
                    parts.append(-gap_ems * 1000)
                parts.append(ch)
            pg.tj(x0, pg.Y0 - 13, parts, size)


def base_y(pg):
    pg.line([(pg.X0, pg.Y0), (pg.X0 + pg.PW, pg.Y0)])
    pg.line([(pg.X0, pg.Y0), (pg.X0, pg.Y0 + pg.PH)])
    for t in (0, 2, 4, 6, 8, 10):
        pg.line([(pg.X0, pg.Y(t)), (pg.X0 - 4, pg.Y(t))])
        pg.text(pg.X0 - 7, pg.Y(t) - 3, f"{t}", anchor="right")


@scenario("read.interpreter._SPACE_EMS")
def _(pg, v):
    base_y(pg)
    digit_labels(pg, v, how="strings")
    return "gap between the digits of a label, one string per digit", [f"x labels 0..100, digits {v:g} em apart"]


@scenario("read.interpreter._TJ_SPLIT_EMS")
def _(pg, v):
    base_y(pg)
    digit_labels(pg, v, how="tj")
    return "TJ move between the digits of a label", [f"x labels 0..100, TJ move {-v * 1000:g} between digits"]


@scenario("read.interpreter._NUMBER_GAP_EMS")
def _(pg, v):
    pg.frame()
    pg.tj(pg.X(1), pg.Y(8), ["1.5", -v * 1000, "2.5"], 8)
    pg.tj(pg.X(1), pg.Y(6), ["10", -v * 1000, "20"], 8)
    return "gap between two numbers in one string", [f"strings [(1.5) {-v * 1000:g} (2.5)] and [(10) {-v * 1000:g} (20)]"]


def rotated_x(pg, angle):
    base_y(pg)
    for t in (0, 2, 4, 6, 8, 10):
        x = pg.X(t)
        pg.line([(x, pg.Y0), (x, pg.Y0 - 4)])
        pg.text(x, pg.Y0 - 12, f"{t * 1000}", angle=angle, anchor="right" if angle else "center")


@scenario("text.items._UPRIGHT_DEG", "angle")
def _(pg, v):
    rotated_x(pg, v)
    return "rotation of x labels", [f"x labels rotated {v:g} degrees"]


@scenario("axes.group_tools._SLANT_MIN_DEG", "angle")
def _(pg, v):
    rotated_x(pg, v)
    return "slant of x labels", [f"x labels slanted {v:g} degrees"]


@scenario("text.shared_labels._SNAP_DEG", "angle")
def _(pg, v):
    pg.line([(pg.X0, pg.Y0), (pg.X0 + pg.PW, pg.Y0)])
    pg.line([(pg.X0, pg.Y0), (pg.X0, pg.Y0 + pg.PH)])
    for t in (0, 2, 4, 6, 8, 10):
        pg.line([(pg.X(t), pg.Y0), (pg.X(t), pg.Y0 - 4)])
        pg.text(pg.X(t), pg.Y0 - 13, f"{t}", anchor="center")
        pg.line([(pg.X0, pg.Y(t)), (pg.X0 - 4, pg.Y(t))])
        pg.text(pg.X0 - 8, pg.Y(t), f"{t * 100}", angle=90 - v, anchor="center")
    return "y labels turned away from 90 degrees", [f"y labels at {90 - v:g} degrees"]


@scenario("axes.category_labels.CATS_MIN", "count")
def _(pg, v):
    k = int(v)
    base_y(pg)
    rows = []
    for i in range(k):
        x = pg.X0 + (i + 0.5) * pg.PW / max(k, 1)
        h = [3, 7, 2, 5, 4, 6][i % 6]
        pg.rect(x - 15, pg.Y0, 30, pg.Y(h) - pg.Y0)
        pg.text(x, pg.Y0 - 12, f"cat {chr(65 + i)}", anchor="center")
        rows.append(f"category {chr(65 + i)}: height {h}")
    return "number of category labels", rows


def viridis(t):
    stops = [(0, (0.267, 0.005, 0.329)), (0.25, (0.229, 0.322, 0.546)), (0.5, (0.128, 0.567, 0.551)),
             (0.75, (0.369, 0.789, 0.383)), (1, (0.993, 0.906, 0.144))]
    for (a, ca), (b, cb) in zip(stops, stops[1:]):
        if t <= b:
            u = (t - a) / (b - a)
            return tuple(x + (y - x) * u for x, y in zip(ca, cb))
    return stops[-1][1]


@scenario("parts._TILES_MIN", "count")
def _(pg, v):
    k = int(v)
    pg.frame()
    cols = max(1, int(math.ceil(math.sqrt(k * 1.5))))
    rows_ = int(math.ceil(k / cols))
    w, h = pg.PW / cols, pg.PH / rows_
    for i in range(k):
        r, c = divmod(i, cols)
        pg.rect(pg.X0 + c * w, pg.Y0 + r * h, w, h, viridis((math.sin(i * 0.7) + 1) / 2))
    return "tiles in a heat map", [f"{k} tiles in {rows_} rows of {cols}"]


@scenario("stages.symbols._HATCH_MIN", "count")
def _(pg, v):
    k = int(v)
    pg.frame()
    x0, y0, w, h = pg.X(1), pg.Y0, pg.X(3) - pg.X(1), pg.Y(6) - pg.Y0
    pg.rect(x0, y0, w, h, (0, 0, 0), stroke=True)
    pg.op(f"q {pg.n(x0)} {pg.n(y0)} {pg.n(w)} {pg.n(h)} re W n")
    cols = max(1, int(math.ceil(math.sqrt(k * w / h))))
    for i in range(k):
        r, c = divmod(i, cols)
        pg.circle(x0 + (c + 0.5) * w / cols, y0 + (r + 0.5) * w / cols, 1.2)
    pg.op("Q")
    return "dots in one clipped hatch", [f"one bar filled with {k} dots inside a clipping path"]


@scenario("marks.filters.placed._CROWD_MIN", "count")
def _(pg, v):
    k = int(v)
    pg.frame()
    for i in range(k):
        x = 0.5 + (i * 0.618034 % 1) * 9
        y = 0.5 + (i * 0.414214 % 1) * 9
        pg.circle(pg.X(x), pg.Y(y), 1.5)
    return "symbols on the page", [f"{k} circles of 3 pt at golden-ratio positions"]


@scenario("charts.heat_tiles._HEX_MIN", "count")
def _(pg, v):
    k = int(v)
    pg.frame()
    r = 14
    for i in range(k):
        cx = pg.X(2) + (i % 6) * r * 1.732 + (r * 0.866 if (i // 6) % 2 else 0)
        cy = pg.Y(3) + (i // 6) * r * 1.5
        pg.poly(reg_poly(cx, cy, 6, r, r, math.pi / 6), viridis(i / max(k - 1, 1)))
    for j in range(10):
        pg.rect(pg.X0 + pg.PW + 10, pg.Y0 + j * pg.PH / 10, 12, pg.PH / 10, viridis(j / 9))
    return "hexagons in a hexbin plot", [f"{k} hexagons of radius {r} pt and a 10-step colour bar"]


@scenario("charts.ridges._RIDGE_MIN", "count")
def _(pg, v):
    k = int(v)
    pg.line([(pg.X0, pg.Y0), (pg.X0 + pg.PW, pg.Y0)])
    rows = []
    for i in range(k):
        base = pg.Y0 + 10 + i * 40
        mu = 2 + (i * 1.7) % 6
        pts = [(pg.X(x / 4), base + 35 * math.exp(-0.5 * ((x / 4 - mu) / 0.8) ** 2)) for x in range(41)]
        pg.poly(pts + [(pg.X(10), base), (pg.X(0), base)], (0.5 + 0.1 * (i % 4), 0.6, 0.8))
        pg.line(pts, 0.8)
        pg.text(pg.X0 - 5, base, f"ridge {i + 1}", anchor="right")
        rows.append(f"ridge {i + 1}: normal curve, mean {mu:.4g}, sd 0.8, baseline {base - pg.Y0:g} pt")
    return "ridges in a ridgeline plot", rows


@scenario("read.tokenizer._DECIMALS_MAX", "count")
def _(pg, v):
    pg.frame()
    k = int(v)
    rows = []
    for x, y in scatter_points():
        pg.circle(pg.X(x) + 1 / 3, pg.Y(y) + 1 / 7, 2.0, dec=k)
        rows.append(f"circle at ({x:g}, {y:g}) + (1/3, 1/7) pt, coordinates with {k} decimals")
    return "decimals in marker coordinates", rows


@scenario("read.interpreter._PICTURE_MIN_PT")
def _(pg, v):
    pg.frame()
    px, py = 16, 12
    data = bytearray()
    for j in range(py):
        for i in range(px):
            data += bytes(int(255 * c) for c in viridis((i + j) / (px + py - 2)))
    pg.image(pg.X(2), pg.Y(2), v, v * 0.75, px, py, bytes(data))
    return "size of a heat-map picture", [f"16 x 12 pixel picture drawn {v:g} x {v * 0.75:g} pt"]


def legend(pg, level_ems=0.0, after_ems=0.5, size=8.0):
    x, y = pg.X(6.5), pg.Y(9)
    rows = []
    for i, (name, c) in enumerate((("series one", BLUE), ("series two", ORANGE), ("series three", GREEN))):
        yy = y - i * 14
        pg.line([(x, yy), (x + 18, yy)], 1.5, c)
        pg.text(x + 18 + after_ems * size, yy - size * 0.35 + level_ems * size, name, size=size)
        rows.append(f"legend key {i + 1}: line 18 pt, label {after_ems:g} em after it, raised {level_ems:g} em")
    for k, c in enumerate((BLUE, ORANGE, GREEN)):
        pg.line([(pg.X(0.5), pg.Y(2 + 2 * k)), (pg.X(6), pg.Y(3 + 2 * k))], 1.5, c)
    return rows


@scenario("naming.legend.keys.LABEL_LEVEL_EMS")
def _(pg, v):
    pg.frame()
    return "legend label raised from its key's middle", legend(pg, level_ems=v)


@scenario("naming.legend.keys._LABEL_AFTER_EMS")
def _(pg, v):
    pg.frame()
    return "gap between a legend key and its label", legend(pg, after_ems=v)


# ----------------------------------------------------------------------- driver

def test_values(T, kind, ratios=RATIOS):
    if kind == "count":
        out = []
        for r in ratios:
            off = -1 if r < 0.95 else (0 if r < 1.0 else (0 if r < 1.05 else 1))
            if r in (0.98,):
                off = 0
            if r in (1.02,):
                continue
            out.append((T + off, off))
        seen, res = set(), []
        for v, off in out:
            if v not in seen:
                seen.add(v)
                res.append((v, off))
        return res
    return [(T * r, r) for r in ratios]


def side(v, T):
    return "below" if v < T else ("at" if v == T else "above")


def make(key, info, out_dir, scale=1.0, ratios=RATIOS, meta=True, builtin=False):
    fn, kind = SCEN[key]
    T = info["value"]
    vals = test_values(T, kind, ratios)
    pages, sect = [], []
    for v, r in vals:
        pg = Page(scale, dec=int(v) if key.endswith("_DECIMALS_MAX") else 6)
        if key.endswith("_DECIMALS_MAX"):
            pg.dec = 6
            desc, rows = fn(pg, v)
        else:
            desc, rows = fn(pg, v)
        rl = f"threshold {r:+d}" if kind == "count" else f"{r:g} x threshold"
        pg.heading(f"{key} = {v:.6g} ({rl}, {side(v, T)})")
        pages.append(pg)
        sect.append((v, r, rl, desc, rows))
    name = f"thr-{key}.pdf"
    path = os.path.join(out_dir, name)
    write_pdf(pages, path)
    if meta:
        mod, _, nm = key.rpartition(".")
        L = [f"pdf: {name}", f"pages: {len(pages)}", "tool: thresholds", "variant: direct",
             "route: thresholds.py, PDF written directly (no plotting library)", "suite: thresholds",
             f"threshold: {key}", f"threshold_value: {T:g}", f"section: {info.get('section', '')}",
             f"meaning: {info.get('meaning', '')}", f"named_tests: {info.get('tests', '') or 'none'}",
             f"fixed: {'yes (worked out when the module is loaded, not changed by PDFPOINTS_SET)' if info.get('fixed') else 'no'}",
             f"values_from: {'built-in table (THRESHOLDS.md missing)' if builtin else 'THRESHOLDS.md'}",
             f"page_size: {f6(504 * scale, 4)} x {f6(360 * scale, 4)} pt",
             f"scale: {scale:g}" if scale != 1.0 else "scale: 1",
             f"varied: {sect[0][3]}"]
        for i, (v, r, rl, desc, rows) in enumerate(sect, 1):
            L += ["", f"[page {i}]", f"title: {key} = {v:.6g} ({rl}, {side(v, T)})",
                  f"test_value: {v:.10g}", f"ratio: {rl}", f"side: {side(v, T)} the threshold ({T:g})",
                  f"pdfpoints_set: PDFPOINTS_SET=\"{key}={v:.10g}\"",
                  f"characteristics: {desc}"]
            if scale != 1.0:
                L.append(f"scaled: every coordinate, width and font size x {scale:g}, the test value included "
                         f"(drawn value {v * scale:.6g} pt where the value is in points)")
            L.append("data:")
            L += [f"  {x}" for x in rows]
        with open(path[:-4] + ".meta", "w", encoding="utf-8") as f:
            f.write("\n".join(L) + "\n")
    return path, [(key, i, v, r, side(v, T)) for i, (v, r, *_ ) in enumerate(sect, 1)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--thresholds", default="")
    ap.add_argument("--scale", type=float, default=1.0)
    ap.add_argument("--ratios", default="")
    ap.add_argument("--names", default="")
    ap.add_argument("--no-meta", action="store_true")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    table = parse_thresholds(a.thresholds)
    builtin = not table
    ratios = tuple(float(x) for x in a.ratios.split(",")) if a.ratios else RATIOS
    keys = a.names.split(",") if a.names else list(SCEN)
    tests = []
    for key in keys:
        info = table.get(key)
        if info is None:
            if key not in BUILTIN:
                print(f"{key}: not in THRESHOLDS.md and no built-in value: left out", file=sys.stderr)
                continue
            info = dict(value=float(BUILTIN[key]), section="", meaning="", tests="", fixed=False)
            if table:
                print(f"{key}: not in THRESHOLDS.md: built-in value {BUILTIN[key]} used", file=sys.stderr)
        _, rows = make(key, info, a.out, a.scale, ratios, not a.no_meta, builtin or key not in table)
        tests += rows
    if not a.no_meta:
        with open(os.path.join(a.out, "thresholds-tests.csv"), "w", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(["file", "page", "threshold", "test_value", "ratio", "side"])
            for key, i, v, r, s in tests:
                w.writerow([f"thr-{key}.pdf", i, key, f"{v:.10g}", r, s])
        if a.thresholds and os.path.exists(a.thresholds):
            shutil.copyfile(a.thresholds, os.path.join(a.out, "THRESHOLDS.md"))
    print(f"{len(set(t[0] for t in tests))} thresholds, {len(tests)} pages -> {a.out}")


if __name__ == "__main__":
    main()
__END_OF_THRESHOLDS_PY__
cat > "$SRC/scales.py" <<'__END_OF_SCALES_PY__'
"""scales.py: the scales suite (A13, test-gen-req-scales.md R1-R7).

Copies of the same charts, with the same data, drawn at different sizes: one
size property at a time, and in 24 random mixes, so that pdfgraph2csv can tell
which thresholds should grow with the drawing size.

usage: scales.py --out OUT --build BUILD --csv SIG --kinds K [--thresholds T]
                 [--props LIST] [--levels LIST] [--tools LIST] [--count-only] [--resume]

Layout (R4):
  OUT/scales/base/<tool>/<name>.pdf               the baseline copy (f = 1)
  OUT/scales/<property>-<level>/<tool>/<name>.pdf one property changed
  OUT/scales/random-NN/<tool>/<name>.pdf          five properties at once
Every copy of a chart has the same file name; page N is the same chart in every
copy; a page a tool cannot draw at some level is an empty page, listed under
not_drawn.

Tools: matplotlib-pdf, matplotlib-pgf (pdfLaTeX), pgfplots (pdfLaTeX), ggplot2
(cairo_pdf), gnuplot (pdfcairo), each drawing the subset pages it can, and
thresholds (boundary pages, figure and page only).
"""
import argparse
import csv
import json
from decimal import Decimal
import math
import os
import random
import shutil
import statistics
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import model   # noqa: E402
import util    # noqa: E402
import meta as metamod  # noqa: E402

LADDER = (0.35, 0.5, 0.71, 1.0, 1.41, 2.0, 2.83)
PROPS = ("figure", "plot", "font", "marker", "line", "tick", "page", "decimals", "random")
DECIMALS = (1, 2, 3, 4, 6)
RANDOM_N = 24
RANDOM_KEYS = ("font", "marker", "line", "tick", "plot")
STYLE_AXES = ("log", "date", "category", "ticks-in", "ticks-out", "ticks-inout", "twin", "labels-pow10")


def lvl(f):
    return model.num(f).rstrip("0").rstrip(".") if f != int(f) else str(int(f))


def random_factors():
    """random-NN's five factors: the same for every chart (the generator is
    seeded afresh, with 2027, for each chart)."""
    rng = random.Random(2027)
    lo, hi = math.log(0.35), math.log(2.83)
    out = []
    for _ in range(RANDOM_N):
        out.append({k: round(math.exp(rng.uniform(lo, hi)), 6) for k in RANDOM_KEYS})
    return out


def subset(pages_by_suite):
    """The charts of R3: kinds under 1000 points, the styles subset, sigdigits 1 and 5."""
    out = {}
    out["kinds"] = [p for p in pages_by_suite.get("kinds", []) if p.points() < 1000]
    st = []
    for p in pages_by_suite.get("styles", []):
        if p.kind in ("markers", "lines", "step", "bars", "legend", "subplots"):
            st.append(p)
        elif p.kind == "axis" and p.variant in STYLE_AXES:
            st.append(p)
    out["styles"] = st
    out["sigdigits"] = [p for p in pages_by_suite.get("sigdigits", []) if p.opts.get("graph") in (1, 5)]
    return out


TOOL_SUITES = {"matplotlib-pdf": ("kinds", "styles", "sigdigits"),
               "matplotlib-pgf": ("kinds", "styles", "sigdigits"),
               "pgfplots": ("styles", "sigdigits"),
               "ggplot2": ("kinds", "styles", "sigdigits"),
               "gnuplot": ("kinds", "styles", "sigdigits")}

# baseline sizes in PDF points as each tool is told to draw them, and how
NOMINAL = {
    "matplotlib-pdf": ({"font_pt": 10.0, "marker_pt": 6.0, "line_pt": 1.5, "axis_line_pt": 0.8, "tick_pt": 3.5},
                       "matplotlib sizes are in points (1/72 in): taken as they are"),
    "matplotlib-pgf": ({"font_pt": 10.0, "marker_pt": 6.0, "line_pt": 1.5, "axis_line_pt": 0.8, "tick_pt": 3.5},
                       "matplotlib sizes are in points; LaTeX draws them at exactly that size (lmodern)"),
    "pgfplots": ({"font_pt": 10.0, "marker_pt": 6.0, "line_pt": 1.5, "axis_line_pt": 0.8, "tick_pt": 3.5},
                 "TeX points (1/72.27 in) x 72 / 72.27 = PDF points; mark size is a radius: x 2"),
    "ggplot2": ({"font_pt": 8.8, "marker_pt": 6.0, "line_pt": 1.5, "axis_line_pt": 0.8, "tick_pt": 2.75},
                "ggplot2 sizes are mm: size in mm x .pt (72.27 / 25.4) = grid points; line width in mm "
                "x .pt = R lwd, and R draws lwd 1 as 1/96 in (0.75 pt); tick labels 0.8 x base_size 11"),
    "gnuplot": ({"font_pt": 10.0, "marker_pt": 6.0, "line_pt": 1.5, "axis_line_pt": 0.8, "tick_pt": 3.5},
                "gnuplot pdfcairo: font in points; pointsize 1 is about 6 pt; line width 1 = 0.5 pt (approximate)"),
    "thresholds": ({"font_pt": 8.0, "marker_pt": 3.5, "line_pt": 1.5, "axis_line_pt": 0.8, "tick_pt": 4.0},
                   "written directly in PDF points"),
}
PLOT_IN = {"matplotlib-pdf": (5.0, 3.6), "matplotlib-pgf": (5.0, 3.6), "pgfplots": (5.0, 3.6),
           "ggplot2": (5.0, 3.6), "gnuplot": (5.0, 3.6), "thresholds": (380 / 72, 260 / 72)}


def copies(props, levels):
    """[(dirname, property, level or None, factors dict, decimals or None)]"""
    out = [("base", "base", 1.0, {}, None)]
    for prop in props:
        if prop == "random":
            for i, f in enumerate(random_factors(), 1):
                out.append((f"random-{i:02d}", "random", None, dict(f), None))
        elif prop == "decimals":
            for d in DECIMALS:
                out.append((f"decimals-{d}", "decimals", d, {}, d))
        else:
            for f in levels:
                if f == 1.0:
                    continue
                out.append((f"{prop}-{lvl(f)}", prop, f, {prop: f} if prop != "page" else {}, None))
    return out


def sizes_text(fac):
    return ",".join(f"{k}={model.num(v)}" for k, v in sorted(fac.items())) or "figure=1"


def expected(prop, level, fac):
    """Expected ratio copy / base of each measured size."""
    e = {"font": 1.0, "marker": 1.0, "line": 1.0, "tick": 1.0, "plot": 1.0}
    if prop in ("figure", "page"):
        e = {k: level for k in e}
    elif prop in e:
        e[prop] = level
    elif prop == "random":
        e.update(fac)
    return e


# ------------------------------------------------------------- drawing copies

def model_subset_dir(build, suite, pages, work):
    """A model directory holding only the given pages (for render.R)."""
    src = os.path.join(build, "model", suite)
    d = os.path.join(work, f"model-{suite}")
    if os.path.isdir(d):
        return d
    os.makedirs(d)
    with open(os.path.join(d, "manifest.tsv"), "w", encoding="utf-8") as f:
        f.write("n\tid\ttitle\tkind\tvariant\n")
        for p in pages:
            f.write(f"{p.n}\t{p.id}\t{p.title}\t{p.kind}\t{p.variant}\n")
    for name in os.listdir(src):
        if name != "manifest.tsv":
            os.symlink(os.path.join(src, name), os.path.join(d, name))
    return d


def draw(tool, suite, pages, fac, decimals, target, a, work):
    """Draw the pages; returns (drawn [(id, title, note)], not_drawn [...])."""
    os.makedirs(work, exist_ok=True)
    tmp = os.path.join(work, "out.pdf")
    if tool.startswith("matplotlib"):
        import mpl
        route = "pdf" if tool == "matplotlib-pdf" else "pgf-pdflatex"
        sz = mpl.Sizes(**fac, fit=True)
        drawn, nd = mpl.render(pages, route, tmp, sz, log=lambda m: print(m, file=sys.stderr),
                               workdir=os.path.join(work, "mpl"), decimals=decimals if route != "pdf" else None)
    elif tool == "pgfplots":
        import pgf
        drawn, nd = pgf.render(pages, suite, "pdflatex", tmp, os.path.join(work, "tex"),
                               pgf.Sizes(sizes_text(fac)), decimals)
    elif tool == "gnuplot":
        import gnuplot_gen
        drawn, nd = gnuplot_gen.render(pages, "pdfcairo", tmp, os.path.join(work, "gp"),
                                       gnuplot_gen.Sizes(sizes_text(fac)))
    elif tool == "ggplot2":
        md = model_subset_dir(a.build, suite, pages, os.path.join(a.build, "work", "scales-models"))
        ndf = os.path.join(work, "notdrawn.tsv")
        base = os.path.join(work, "r")
        subprocess.run(["Rscript", os.path.join(os.path.dirname(os.path.abspath(__file__)), "render.R"),
                        "ggplot2", "cairo_pdf", suite, md, base, ndf, sizes_text(fac)],
                       timeout=3600, capture_output=True)
        nd_ids = {}
        if os.path.exists(ndf):
            for line in open(ndf, encoding="utf-8"):
                pid, _, why = line.rstrip("\n").partition("\t")
                if pid:
                    nd_ids[pid] = why
        pieces, drawn, nd = [], [], []
        for p in pages:
            f = f"{base}.p{p.n:03d}.pdf"
            if os.path.exists(f) and p.id not in nd_ids:
                pieces.append(f)
                drawn.append((p.id, p.title, ""))
            else:
                nd.append({"id": p.id, "title": p.title, "reason": nd_ids.get(p.id, "not drawn")})
        if pieces:
            util.join_pdfs(pieces, tmp)
    else:
        raise ValueError(tool)
    return drawn, nd, tmp


def assemble(base_ids, drawn, tmp, target, blank_size):
    """Put the drawn pages in base order, an empty page for each one missing."""
    import pikepdf
    have = [d[0] for d in drawn]
    out = pikepdf.new()
    src = pikepdf.open(tmp) if have and os.path.exists(tmp) else None
    blanks = []
    for pid in base_ids:
        if pid in have:
            out.pages.append(src.pages[have.index(pid)])
        else:
            bp = tempfile.mktemp(suffix=".pdf")
            util.blank_page(bp, *blank_size)
            b = pikepdf.open(bp)
            out.pages.append(b.pages[0])
            blanks.append(b)
    if "/Info" in out.trailer:
        del out.trailer["/Info"]
    os.makedirs(os.path.dirname(target), exist_ok=True)
    util.save_deterministic(out, target)
    if src:
        src.close()


def page_transform(src, target, f):
    """The finished page scaled as a whole: f 0 0 f 0 0 cm, MediaBox x f; nothing redrawn."""
    import pikepdf
    pdf = pikepdf.open(src)
    for pg in pdf.pages:
        mb = [float(v) for v in pg.mediabox]
        pg.contents_coalesce()
        pg.contents_add(pikepdf.Stream(pdf, f"q {model.num(f)} 0 0 {model.num(f)} 0 0 cm\n".encode()), prepend=True)
        pg.contents_add(pikepdf.Stream(pdf, b"\nQ\n"))
        pg.contents_coalesce()
        pg.mediabox = pikepdf.Array([mb[0] * f, mb[1] * f, mb[2] * f, mb[3] * f])
        for box in ("/CropBox", "/TrimBox", "/BleedBox", "/ArtBox"):
            if box in pg.obj:
                del pg.obj[box]
    os.makedirs(os.path.dirname(target), exist_ok=True)
    util.save_deterministic(pdf, target)
    pdf.close()


def round_streams(src, target, dec):
    """Every number in the content streams and form XObjects written with dec decimals."""
    import pikepdf

    def fix(stream_owner, pdf):
        ops = pikepdf.parse_content_stream(stream_owner)
        new = []
        for operands, op in ops:
            if str(op) == "INLINE IMAGE":
                new.append((operands, op))
                continue
            out = []
            for v in operands:
                if isinstance(v, (int, float, Decimal)) and not isinstance(v, bool):
                    out.append(Decimal(f"{float(v):.{dec}f}"))
                elif isinstance(v, pikepdf.Array):
                    out.append(pikepdf.Array([Decimal(f"{float(e):.{dec}f}") if isinstance(e, (int, float, Decimal))
                                              and not isinstance(e, bool) else e for e in v]))
                else:
                    out.append(v)
            new.append((out, op))
        return pikepdf.unparse_content_stream(new)
    pdf = pikepdf.open(src)
    seen = set()
    for pg in pdf.pages:
        pg.contents_coalesce()
        pg.obj.Contents = pikepdf.Stream(pdf, fix(pg, pdf))
        res = pg.obj.get("/Resources", {})
        for name, xo in dict(res.get("/XObject", {})).items():
            if xo.get("/Subtype") == "/Form" and xo.objgen not in seen:
                seen.add(xo.objgen)
                xo.write(fix(xo, pdf))
    os.makedirs(os.path.dirname(target), exist_ok=True)
    util.save_deterministic(pdf, target)
    pdf.close()


# ------------------------------------------------------------------ measuring

def mat_mul(a, b):
    return [a[0] * b[0] + a[1] * b[2], a[0] * b[1] + a[1] * b[3], a[2] * b[0] + a[3] * b[2],
            a[2] * b[1] + a[3] * b[3], a[4] * b[0] + a[5] * b[2] + b[4], a[4] * b[1] + a[5] * b[3] + b[5]]


def mscale(m):
    return math.sqrt(abs(m[0] * m[3] - m[1] * m[2]))


def apply(m, x, y):
    return m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5]


def measure(path, ov=1.0):
    """Per page: font sizes, line widths, marker sizes, tick lengths, long axis-aligned
    strokes, and text origins / small paths outside the media box."""
    import pikepdf
    res = []
    with pikepdf.open(path) as pdf:
        for pg in pdf.pages:
            mb = [float(v) for v in pg.mediabox]
            M = {"font": [], "line": [], "marker": [], "tick": [], "hseg": [], "vseg": [],
                 "text_out": 0, "marks_out": 0}
            segs = []

            def walk(owner, ctm, lw, resources, depth=0):
                stack = []
                path_pts, subpaths, cur = [], [], []
                tm = [1, 0, 0, 1, 0, 0]
                tfs = 0.0
                for operands, op in pikepdf.parse_content_stream(owner):
                    o = str(op)
                    try:
                        vals = [float(v) for v in operands] if o not in ("Tj", "TJ", "Tf", "Do", "'", '"', "BI", "INLINE IMAGE", "gs", "cs", "CS", "scn", "SCN", "sh", "BDC", "BMC", "DP", "MP", "ri", "d") else []
                    except (TypeError, ValueError):
                        vals = []
                    if o == "q":
                        stack.append((ctm[:], lw))
                    elif o == "Q" and stack:
                        ctm, lw = stack.pop()
                    elif o == "cm":
                        ctm = mat_mul(vals, ctm)
                    elif o == "w":
                        lw = vals[0]
                    elif o == "m":
                        if cur:
                            subpaths.append(cur)
                        cur = [apply(ctm, vals[0], vals[1])]
                    elif o == "l":
                        cur.append(apply(ctm, vals[0], vals[1]))
                    elif o in ("c", "v", "y"):
                        for k in range(0, len(vals), 2):
                            cur.append(apply(ctm, vals[k], vals[k + 1]))
                        cur.append(None)            # mark: curve
                    elif o == "re":
                        x, y, w, h = vals
                        if cur:
                            subpaths.append(cur)
                        subpaths.append([apply(ctm, x, y), apply(ctm, x + w, y), apply(ctm, x + w, y + h),
                                         apply(ctm, x, y + h), "closed"])
                        cur = []
                    elif o == "h":
                        if cur:
                            cur.append("closed")
                    elif o in ("S", "s", "f", "F", "f*", "B", "B*", "b", "b*", "n"):
                        if cur:
                            subpaths.append(cur)
                        stroke = o in ("S", "s", "B", "B*", "b", "b*")
                        if stroke:
                            M["line"].append(lw * mscale(ctm))
                        for sp in subpaths:
                            pts = [p for p in sp if isinstance(p, tuple)]
                            if not pts:
                                continue
                            closed = "closed" in sp or o in ("f", "F", "f*", "b", "b*", "s")
                            xs = [p[0] for p in pts]
                            ys = [p[1] for p in pts]
                            bw, bh = max(xs) - min(xs), max(ys) - min(ys)
                            if o != "n" and closed and len(pts) >= 3 and 0.3 * ov < max(bw, bh) < 60 * ov:
                                M["marker"].append(max(bw, bh))
                                if max(xs) < mb[0] or min(xs) > mb[2] or max(ys) < mb[1] or min(ys) > mb[3]:
                                    M["marks_out"] += 1
                            if stroke and None not in sp:
                                for p1, p2 in zip(pts, pts[1:]):
                                    dx, dy = abs(p2[0] - p1[0]), abs(p2[1] - p1[1])
                                    if dy < 1e-6 and dx > 0:
                                        segs.append(("h", p1, p2, dx))
                                    elif dx < 1e-6 and dy > 0:
                                        segs.append(("v", p1, p2, dy))
                        subpaths, cur = [], []
                    elif o == "BT":
                        tm = [1, 0, 0, 1, 0, 0]
                    elif o == "Tf":
                        tfs = float(operands[1])
                    elif o == "Tm":
                        tm = vals
                    elif o == "Td" or o == "TD":
                        tm = mat_mul([1, 0, 0, 1, vals[0], vals[1]], tm)
                    elif o in ("Tj", "TJ", "'", '"'):
                        full = mat_mul(tm, ctm)
                        M["font"].append(abs(tfs) * mscale(full))
                        x, y = full[4], full[5]
                        if x < mb[0] - 0.5 or x > mb[2] + 0.5 or y < mb[1] - 0.5 or y > mb[3] + 0.5:
                            M["text_out"] += 1
                    elif o == "Do" and depth < 8:
                        name = operands[0]
                        xo = resources.get("/XObject", {}).get(name) if resources is not None else None
                        if xo is not None and xo.get("/Subtype") == "/Form":
                            fm = [float(v) for v in xo.get("/Matrix", [1, 0, 0, 1, 0, 0])]
                            walk(xo, mat_mul(fm, ctm), lw, xo.get("/Resources", resources), depth + 1)
            walk(pg, [1, 0, 0, 1, 0, 0], 1.0, pg.obj.get("/Resources"))
            ticks_from(segs, M, ov)
            res.append(M)
    return res


def ticks_from(segs, M, ov):
    """Long axis-aligned strokes are axis and frame lines; a tick is a short stroke
    at right angles to one of them with one end on it (within 0.6 pt x ov)."""
    tol = 0.6 * ov
    longs = {"h": [], "v": []}
    for kind, p1, p2, L in segs:
        if L >= 20 * ov:
            M["hseg" if kind == "h" else "vseg"].append(L)
            if kind == "h":
                longs["h"].append((p1[1], min(p1[0], p2[0]), max(p1[0], p2[0])))
            else:
                longs["v"].append((p1[0], min(p1[1], p2[1]), max(p1[1], p2[1])))
    for kind, p1, p2, L in segs:
        if L >= 20 * ov:
            continue
        if kind == "v":          # vertical tick on a horizontal axis line
            x = p1[0]
            if any((abs(y - p1[1]) < tol or abs(y - p2[1]) < tol) and a - tol <= x <= b + tol
                   for y, a, b in longs["h"]):
                M["tick"].append(L)
        else:                    # horizontal tick on a vertical axis line
            y = p1[1]
            if any((abs(x - p1[0]) < tol or abs(x - p2[0]) < tol) and a - tol <= y <= b + tol
                   for x, a, b in longs["v"]):
                M["tick"].append(L)


def med(v):
    return statistics.median(v) if v else None


def summarise(m):
    return {"font": med(m["font"]), "line": med(m["line"]), "marker": med(m["marker"]),
            "tick": med(m["tick"]), "plot_w": max(m["hseg"]) if m["hseg"] else None,
            "plot_h": max(m["vseg"]) if m["vseg"] else None,
            "text_out": m["text_out"], "marks_out": m["marks_out"]}


# ---------------------------------------------------------------------- .meta

def plot_size(tool, p, sizes_pt):
    """Plot area of one page in points (the legend sits outside on some pages)."""
    w, h = sizes_pt["plot_width_pt"], sizes_pt["plot_height_pt"]
    out = (p.suite == "sigdigits" or (p.kind == "legend" and p.variant == "outside") or
           (p.suite == "kinds" and p.variant in ("bubble", "slope")))
    if out and tool in ("matplotlib-pdf", "matplotlib-pgf", "pgfplots", "gnuplot"):
        w = w * (5.0 - 0.8) / 5.0
    return w, h


def write_meta(target, rel, tool, suite, pages_by_id, drawn, nd, base_ids, info, sizes_pt, scales_lines,
               measured, scatter_files):
    import io
    L = [f"pdf: {os.path.basename(target)}", f"path: {rel}", f"pages: {len(base_ids)}", f"tool: {tool}",
         f"variant: {info['variant']}", f"route: {info['route']}", f"suite: {suite} (scales subset)"]
    L += scales_lines
    for k in ("font_pt", "marker_pt", "line_pt", "axis_line_pt", "tick_pt", "plot_width_pt", "plot_height_pt"):
        L.append(f"{k}: {sizes_pt[k]:.6g}")
    L.append(f"size_units: {info['units']}")
    for d in nd:
        L.append(f"not_drawn: {d.get('title', d['id'])} ({d.get('reason', '')})")
    full = info.get("full_titles", [])
    if full:
        L.append("not_in_scales_subset: " + "; ".join(full))
    drawn_map = {d[0]: d for d in drawn}
    for i, pid in enumerate(base_ids, 1):
        p = pages_by_id[pid]
        L.append("")
        if pid in drawn_map:
            L += metamod.section(i, p, drawn_map[pid][2], None, scatter_files)
        else:
            L += [f"[page {i}]", f"title: {p.title}", f"page_id: {p.id}", "drawn: no (empty page)"]
            L += metamod.data_lines(p, scatter_files)
        pw_, ph_ = plot_size(tool, p, sizes_pt)
        L.append(f"plot_width_pt: {pw_:.6g}")
        L.append(f"plot_height_pt: {ph_:.6g}")
        ms = measured[i - 1] if i - 1 < len(measured) else {}
        for k in ("font", "line", "marker", "tick"):
            if ms.get(k) is not None:
                L.append(f"measured_{k}_pt: {ms[k]:.6g}")
    with open(os.path.splitext(target)[0] + ".meta", "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")


def data_rows_of(meta_path):
    rows, on = [], False
    with open(meta_path, encoding="utf-8") as f:
        for line in f:
            if line.startswith("data"):
                on = True
                continue
            if on and line.startswith("  "):
                rows.append(line)
            else:
                on = False
    return rows


# ----------------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--build", required=True)
    ap.add_argument("--csv", required=True)
    ap.add_argument("--kinds", default="")
    ap.add_argument("--thresholds", default="")
    ap.add_argument("--props", default=",".join(PROPS))
    ap.add_argument("--levels", default=",".join(lvl(f) for f in LADDER))
    ap.add_argument("--tools", default="")
    ap.add_argument("--count-only", action="store_true")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--jobs", type=int, default=1)
    ap.add_argument("--recheck", action="store_true",
                    help="measure the copies already made again and rewrite the checks, the "
                         "summary and the measured_* lines of the .meta files")
    a = ap.parse_args()
    props = [p for p in a.props.split(",") if p]
    levels = [float(x) for x in a.levels.split(",") if x]
    for p in props:
        if p not in PROPS:
            sys.exit(f"unknown property {p}")
    root = os.path.join(a.out, "scales")
    if a.recheck:
        recheck(a, root, props)
        return
    allpages = model.load(a.csv, a.kinds, suites=("sigdigits", "styles", "kinds"))
    sub = subset(allpages)
    by_id = {p.id: p for ps in allpages.values() for p in ps}
    # which tools can run here
    have = {"matplotlib-pdf": True, "matplotlib-pgf": bool(shutil.which("pdflatex")),
            "pgfplots": bool(shutil.which("pdflatex")) and bool(subprocess.run(["kpsewhich", "pgfplots.sty"],
                                                                             capture_output=True, text=True).stdout.strip()) if shutil.which("kpsewhich") else False,
            "ggplot2": bool(shutil.which("Rscript")) and subprocess.run(
                ["Rscript", "-e", "quit(status=!requireNamespace('ggplot2', quietly=TRUE))"],
                capture_output=True).returncode == 0 if shutil.which("Rscript") else False,
            "gnuplot": bool(shutil.which("gnuplot"))}
    tools = [t for t in (a.tools.split(",") if a.tools else list(TOOL_SUITES) + ["thresholds"])]
    skipped_tools = [t for t in tools if t != "thresholds" and not have.get(t)]
    tools = [t for t in tools if t == "thresholds" or have.get(t)]
    cps = copies(props, levels)
    thr = None
    if "thresholds" in tools:
        import thresholds as thrmod
        table = thrmod.parse_thresholds(a.thresholds)
        thr = (thrmod, table)
    # expected page count
    total = 0
    for dname, prop, level, fac, dec in cps:
        for t in tools:
            if t == "thresholds":
                if prop in ("base", "figure", "page"):
                    total += 2 * len(thr[0].SCEN)
                continue
            if prop == "decimals" and t in ("ggplot2", "gnuplot"):
                continue
            for s in TOOL_SUITES[t]:
                total += len(sub.get(s, []))
    print(f"scales suite: {len(cps)} copies (base, {', '.join(props)}), tools {', '.join(tools)}; "
          f"about {total} pages expected")
    if skipped_tools:
        print(f"tools not available here, left out: {', '.join(skipped_tools)}")
    if a.count_only:
        return
    os.makedirs(root, exist_ok=True)
    scatter_files = {}
    sd = os.path.join(a.out, "scatter-data")
    index_rows, checks, summary = [], [], {}
    notes_skip = []
    base_info = {}                  # (tool, name) -> (base_ids, measured, drawn)
    work_root = os.path.join(a.build, "work", "scales")
    def run_one(dname, prop, level, fac, dec, t, name, suite, key):
        """Draw one copy; returns (index rows, checks, summary items, notes)."""
        index_rows, checks, summary, notes_skip, base_upd = [], [], {}, [], {}
        R = (index_rows, checks, summary, notes_skip, base_upd)
        target = os.path.join(root, dname, t, name)
        rel = os.path.relpath(target, a.out)
        if a.resume and os.path.exists(target) and os.path.exists(target[:-4] + ".meta") and dname != "base":
            return R
        work = os.path.join(work_root, dname, t, name[:-4])
        shutil.rmtree(work, ignore_errors=True)
        os.makedirs(work, exist_ok=True)
        f_all = level if prop in ("figure", "page") else 1.0
        lines = []
        if prop == "random":
            lines.append("scales_random: " + ", ".join(f"{k}={model.num(v)}" for k, v in fac.items()))
        elif prop != "base":
            lines += [f"scales_property: {prop}", f"scales_level: {lvl(level) if prop != 'decimals' else level}"]
        else:
            lines += ["scales_property: base", "scales_level: 1"]
        lines.append(f"scales_source: {os.path.relpath(os.path.join(root, 'base', t, name), a.out)}")
        if dec is not None:
            lines.append(f"decimals: {dec}")
        nom, units = NOMINAL[t]
        pw, ph = PLOT_IN[t]
        e = expected(prop, f_all if prop in ("figure", "page") else level, fac)
        sizes_pt = {"font_pt": nom["font_pt"] * e["font"], "marker_pt": nom["marker_pt"] * e["marker"],
                    "line_pt": nom["line_pt"] * e["line"], "axis_line_pt": nom["axis_line_pt"] * e["line"],
                    "tick_pt": nom["tick_pt"] * e["tick"], "plot_width_pt": pw * 72 * e["plot"],
                    "plot_height_pt": ph * 72 * e["plot"]}
        try:
            if t == "thresholds":
                thrmod, table = thr
                info = table.get(key) or dict(value=float(thrmod.BUILTIN[key]), section="", meaning="",
                                              tests="", fixed=False)
                if prop == "page":
                    page_transform(os.path.join(root, "base", t, name), target, level)
                else:
                    os.makedirs(os.path.dirname(target), exist_ok=True)
                    p_, _ = thrmod.make(key, info, os.path.dirname(target), f_all, (0.9, 1.1), meta=True)
                # thresholds.make wrote its own .meta; add the scales lines
                mp = target[:-4] + ".meta"
                if prop == "page":
                    shutil.copyfile(os.path.join(root, "base", t, name[:-4] + ".meta"), mp)
                txt = open(mp, encoding="utf-8").read()
                extra = lines + [f"{k}: {v:.6g}" for k, v in sizes_pt.items()] + [f"size_units: {units}"]
                if prop == "page":
                    extra.append(f"page_transform: {model.num(level)} 0 0 {model.num(level)} 0 0 cm, MediaBox x {model.num(level)}; nothing redrawn")
                with open(mp, "w", encoding="utf-8") as f:
                    f.write("\n".join(extra) + "\n" + txt)
                meas = [summarise(m) for m in measure(target, f_all)]
                base_ids = ["p1", "p2"]
                drawn = [("p1", "", ""), ("p2", "", "")]
                nd = []
                for i in range(len(meas)):
                    index_rows.append([rel, os.path.relpath(os.path.join(root, "base", t, name), a.out), t, prop,
                                       "" if prop in ("base", "random") else lvl(level), "", i + 1, key,
                                       f"{sizes_pt['font_pt']:.6g}", f"{sizes_pt['marker_pt']:.6g}",
                                       f"{sizes_pt['line_pt']:.6g}", f"{sizes_pt['tick_pt']:.6g}",
                                       f"{sizes_pt['plot_width_pt']:.6g}", f"{sizes_pt['plot_height_pt']:.6g}"])
            else:
                pages = sub[suite]
                info = {"variant": {"matplotlib-pdf": "pdf", "matplotlib-pgf": "pgf-pdflatex",
                                    "pgfplots": "pdflatex", "ggplot2": "cairo_pdf", "gnuplot": "pdfcairo"}[t],
                        "route": {"matplotlib-pdf": "matplotlib pdf backend",
                                  "matplotlib-pgf": "matplotlib pgf backend, pdfLaTeX, one run per page",
                                  "pgfplots": "pgfplots, pdfLaTeX", "ggplot2": "ggplot2 cairo_pdf()",
                                  "gnuplot": "gnuplot pdfcairo"}[t],
                        "units": units,
                        "full_titles": [p.title for p in allpages[suite] if p.id not in {q.id for q in pages}]}
                if prop == "base":
                    drawn, nd, tmp = draw(t, suite, pages, {}, None, target, a, work)
                    base_ids = [d[0] for d in drawn]
                    if not base_ids:
                        raise RuntimeError("nothing drawn at base: " + "; ".join(d["reason"] for d in nd[:3]))
                    assemble(base_ids, drawn, tmp, target, (504, 360))
                else:
                    bids, _, bdrawn = base_info[(t, name)]
                    base_ids = bids
                    bpath = os.path.join(root, "base", t, name)
                    if prop == "page":
                        page_transform(bpath, target, level)
                        drawn, nd = bdrawn, []
                    elif prop == "decimals" and t == "matplotlib-pdf":
                        round_streams(bpath, target, dec)
                        drawn, nd = bdrawn, []
                    elif prop == "decimals" and dec > 4:
                        notes_skip.append(f"{dname}/{t}/{name}: pdfTeX writes at most 4 decimals "
                                          "(\\pdfdecimaldigits): copy not made")
                        return R
                    else:
                        bpages = [by_id[i] for i in base_ids]
                        drawn, nd, tmp = draw(t, suite, bpages, fac if prop != "figure" else {"figure": level},
                                              dec, target, a, work)
                        assemble(base_ids, drawn, tmp, target, (504 * f_all, 360 * f_all))
                meas = [summarise(m) for m in measure(target, f_all)]
                if prop == "page":
                    lines.append(f"page_transform: {model.num(level)} 0 0 {model.num(level)} 0 0 cm, MediaBox x "
                                 f"{model.num(level)}; nothing redrawn")
                write_meta(target, rel, t, suite, by_id, drawn, nd, base_ids, info, sizes_pt, lines, meas,
                           scatter_files)
                for i, pid in enumerate(base_ids, 1):
                    index_rows.append([rel, os.path.relpath(os.path.join(root, "base", t, name), a.out), t, prop,
                                       "" if prop in ("base", "random") else (lvl(level) if prop != "decimals" else str(level)),
                                       "; ".join(f"{k}={model.num(v)}" for k, v in fac.items()) if prop == "random" else "",
                                       i, by_id[pid].title, f"{sizes_pt['font_pt']:.6g}",
                                       f"{sizes_pt['marker_pt']:.6g}", f"{sizes_pt['line_pt']:.6g}",
                                       f"{sizes_pt['tick_pt']:.6g}",
                                       f"{plot_size(t, by_id[pid], sizes_pt)[0]:.6g}",
                                       f"{plot_size(t, by_id[pid], sizes_pt)[1]:.6g}"])
            if prop == "base":
                base_info[(t, name)] = (base_ids, meas, drawn)
                base_upd[(t, name)] = (base_ids, meas, drawn)
            else:
                _, bmeas, _ = base_info[(t, name)]
                comp(checks, summary, dname, prop, rel, t, name, meas, bmeas, e,
                     None if t == "thresholds" else [by_id.get(i) for i in base_ids])
                # data unchanged
                bm = os.path.join(root, "base", t, name[:-4] + ".meta")
                if os.path.exists(bm) and data_rows_of(bm) != data_rows_of(target[:-4] + ".meta"):
                    summary.setdefault(prop, []).append(f"{rel}: data rows differ from the baseline")
            print(f"{dname}/{t}/{name}: {len(meas)} pages", flush=True)
        except Exception as ex:
            summary.setdefault(prop if prop != "base" else "base", []).append(
                f"{rel}: not made: {type(ex).__name__}: {str(ex)[:300]}")
            print(f"{dname}/{t}/{name}: FAILED {type(ex).__name__}: {str(ex)[:500]}", file=sys.stderr, flush=True)
        return R

    G["run"] = run_one
    jobs_base, jobs_rest = [], []
    for dname, prop, level, fac, dec in cps:
        for t in tools:
            if t == "thresholds":
                if prop not in ("base", "figure", "page"):
                    continue
                todo = [(f"thr-{key}.pdf", "thresholds", key) for key in thr[0].SCEN]
            else:
                if prop == "decimals" and t in ("ggplot2", "gnuplot"):
                    notes_skip.append(f"{dname}/{t}: the number of decimals cannot be set in {t}")
                    continue
                todo = [(f"{t}-{s}.pdf", s, None) for s in TOOL_SUITES[t] if sub.get(s)]
            for name, suite, key in todo:
                (jobs_base if prop == "base" else jobs_rest).append((dname, prop, level, fac, dec, t, name, suite, key))

    def merge(r):
        ir, ch, sm, ns, bu = r
        base_info.update(bu)
        index_rows.extend(ir)
        checks.extend(ch)
        for k, v in sm.items():
            summary.setdefault(k, []).extend(v)
        notes_skip.extend(ns)
    # Baselines first: every copy is compared with one.  With --jobs, every copy,
    # baselines included, is drawn in a worker process, so that this process never
    # starts LaTeX (matplotlib's pgf backend keeps a LaTeX process open, and forked
    # children must not share it).
    if a.jobs > 1:
        import multiprocessing as mp
        for batch in (jobs_base, jobs_rest):
            if not batch:
                continue
            with mp.get_context("fork").Pool(a.jobs, initializer=_init_worker) as pool:
                for r in pool.imap(_job, batch, chunksize=1):
                    merge(r)
    else:
        for j in jobs_base + jobs_rest:
            merge(run_one(*j))

    # index, checks, summary
    if not a.resume or not os.path.exists(os.path.join(root, "scales-index.csv")):
        mode = "w"
    else:
        mode = "w"
    with open(os.path.join(root, "scales-index.csv"), mode, newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["file", "source", "tool", "property", "level", "random_factors", "page", "chart", "font_pt",
                    "marker_pt", "line_pt", "tick_pt", "plot_width_pt", "plot_height_pt"])
        w.writerows(index_rows)
    with open(os.path.join(root, "scales-checks.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["file", "tool", "property", "copy", "page", "quantity", "base", "copy_value", "ratio",
                    "expected", "mismatch_over_2pct"])
        w.writerows(checks)
    write_summary(root, checks, summary, notes_skip, skipped_tools, props)


MARKER_KINDS = ("symlog", "logit", "probit", "sqrt", "reciprocal", "polar", "bubble", "ternary")


def marker_page(p):
    """Pages whose small closed paths are data markers."""
    return p is None or p.suite == "sigdigits" or p.kind == "markers" or (p.suite == "kinds" and p.variant in MARKER_KINDS)


G = {}


def _init_worker():
    """A forked worker must not share the parent's LaTeX process (matplotlib's pgf
    backend keeps one open for text metrics): start afresh."""
    try:
        from matplotlib.backends.backend_pgf import LatexManager
        getattr(LatexManager, "_get_cached_or_new_impl", LatexManager._get_cached_or_new).cache_clear()
    except Exception:
        pass


def _job(args):
    """Worker of the process pool: G["run"] is inherited through fork."""
    return G["run"](*args)


def comp(checks, summary, dname, prop, rel, t, name, meas, bmeas, e, pages=None):
    for i, (m, b) in enumerate(zip(meas, bmeas), 1):
        pg = pages[i - 1] if pages and i - 1 < len(pages) else None
        for q in ("font", "line", "marker", "tick"):
            if q == "marker" and not marker_page(pg):
                continue
            if m.get(q) is None or b.get(q) is None or b[q] == 0:
                continue
            r = m[q] / b[q]
            bad = abs(r / e[q] - 1) > 0.02
            checks.append([rel, t, prop, dname, i, q, f"{b[q]:.6g}", f"{m[q]:.6g}", f"{r:.6g}", f"{e[q]:.6g}",
                           "yes" if bad else "no"])
            if bad:
                summary.setdefault(prop, []).append(f"{rel} page {i}: {q} x{r:.4g}, expected x{e[q]:.4g}")
        if m["text_out"] > b["text_out"] or m["marks_out"] > b["marks_out"]:
            summary.setdefault(prop, []).append(
                f"{rel} page {i}: outside the media box: {m['text_out']} text origins (base {b['text_out']}), "
                f"{m['marks_out']} markers (base {b['marks_out']})")


def _measure_job(args):
    path, ov = args
    return path, [summarise(m) for m in measure(path, ov)]


def read_meta_header(path):
    h, ids = {}, []
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.startswith("page_id: "):
                ids.append(line[9:].strip())
            elif ": " in line and not line.startswith(" ") and "[page" not in line:
                k, v = line.rstrip("\n").split(": ", 1)
                h.setdefault(k, v)
    return h, ids


def recheck(a, root, props):
    """Measure every copy again and redo the R7 size and clipping checks."""
    allpages = model.load(a.csv, a.kinds, suites=("sigdigits", "styles", "kinds"))
    by_id = {p.id: p for ps in allpages.values() for p in ps}
    copies_ = []
    for dname in sorted(os.listdir(root)):
        d = os.path.join(root, dname)
        if not os.path.isdir(d):
            continue
        for t in sorted(os.listdir(d)):
            for name in sorted(os.listdir(os.path.join(d, t))):
                if name.endswith(".pdf"):
                    copies_.append((dname, t, name))
    jobs = []
    info = {}
    for dname, t, name in copies_:
        path = os.path.join(root, dname, t, name)
        h, ids = read_meta_header(path[:-4] + ".meta")
        prop = h.get("scales_property", "random" if "scales_random" in h else "base")
        fac = {}
        if "scales_random" in h:
            fac = {k: float(v) for k, v in (x.split("=") for x in h["scales_random"].split(", "))}
        level = float(h.get("scales_level", "1")) if prop not in ("random", "decimals") else 1.0
        ov = level if prop in ("figure", "page") else 1.0
        info[path] = (dname, t, name, prop, level, fac, ids)
        jobs.append((path, ov))
    meas = {}
    if a.jobs > 1:
        import multiprocessing as mp
        with mp.get_context("fork").Pool(a.jobs) as pool:
            for path, m in pool.imap(_measure_job, jobs, chunksize=4):
                meas[path] = m
    else:
        for j in jobs:
            path, m = _measure_job(j)
            meas[path] = m
    checks, summary = [], {}
    for path, (dname, t, name, prop, level, fac, ids) in info.items():
        rel = os.path.relpath(path, a.out)
        # rewrite the measured_* lines of the .meta
        mp_ = path[:-4] + ".meta"
        with open(mp_, encoding="utf-8") as f:
            lines = [l for l in f.read().split("\n") if not l.startswith("measured_")]
        out, page, in_pages = [], 0, False
        for l in lines:
            out.append(l)
            in_pages = in_pages or l.startswith("[page ")
            if in_pages and l.startswith("plot_height_pt: ") and page < len(meas[path]):
                m = meas[path][page]
                for k in ("font", "line", "marker", "tick"):
                    if m.get(k) is not None:
                        out.append(f"measured_{k}_pt: {m[k]:.6g}")
                page += 1
        if t != "thresholds":
            with open(mp_, "w", encoding="utf-8") as f:
                f.write("\n".join(out))
        if dname == "base":
            continue
        bpath = os.path.join(root, "base", t, name)
        if bpath not in meas:
            continue
        e = expected(prop, level, fac)
        comp(checks, summary, dname, prop, rel, t, name, meas[path], meas[bpath], e,
             None if t == "thresholds" else [by_id.get(i) for i in ids])
    with open(os.path.join(root, "scales-checks.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["file", "tool", "property", "copy", "page", "quantity", "base", "copy_value", "ratio",
                    "expected", "mismatch_over_2pct"])
        w.writerows(checks)
    # keep the list of copies not made from the previous summary
    notes, skipped_tools = [], []
    old = os.path.join(root, "SUMMARY.txt")
    if os.path.exists(old):
        on = False
        for line in open(old, encoding="utf-8"):
            if line.startswith("tools not available: "):
                skipped_tools = line.split(": ", 1)[1].strip().split(", ")
            if line.startswith("== copies not made"):
                on = True
                continue
            if on and line.startswith("  "):
                notes.append(line.strip())
    write_summary(root, checks, summary, notes, skipped_tools, PROPS)
    bad = sum(1 for c in checks if c[-1] == "yes")
    print(f"rechecked {len(info)} copies: {len(checks)} comparisons, {bad} mismatches")


def write_summary(root, checks, summary, notes_skip, skipped_tools, props):
    L = ["scales suite summary", "", "Size checks: measured copy / baseline medians against the expected factor;",
         "a mismatch is over 2%.  A mismatch means 'look at this page', not necessarily a wrong factor:",
         "legend samples, tick-count changes and grid lines move the medians.", ""]
    tot = len(checks)
    bad = sum(1 for c in checks if c[-1] == "yes")
    L.append(f"comparisons: {tot}, mismatches: {bad}" + (f" ({100 * bad / tot:.1f}%)" if tot else ""))
    if skipped_tools:
        L.append(f"tools not available: {', '.join(skipped_tools)}")
    for prop in ["base"] + list(props):
        items = summary.get(prop, [])
        n_c = sum(1 for c in checks if c[2] == prop)
        n_b = sum(1 for c in checks if c[2] == prop and c[-1] == "yes")
        L += ["", f"== {prop}: {n_c} comparisons, {n_b} mismatches"]
        L += [f"  {x}" for x in items[:400]]
        if len(items) > 400:
            L.append(f"  ... {len(items) - 400} more (see scales-checks.csv)")
    if notes_skip:
        L += ["", "== copies not made (a level a tool cannot reach)"] + [f"  {x}" for x in sorted(set(notes_skip))]
    with open(os.path.join(root, "SUMMARY.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")


if __name__ == "__main__":
    main()
__END_OF_SCALES_PY__
cat > "$SRC/mac.sh" <<'__END_OF_MAC_SH__'
#!/usr/bin/env bash
# mac.sh: drive macOS applications and print systems for make-test-pdfs.sh.
#
#   mac.sh has APP                 exit 0 if the application is installed
#   mac.sh excel SRC.xlsx OUT.pdf  Microsoft Excel for Mac: open, save as PDF
#   mac.sh powerpoint SRC OUT      Microsoft PowerPoint for Mac: save as PDF
#   mac.sh numbers SRC OUT         Apple Numbers: open the .xlsx, export PDF
#   mac.sh keynote SRC OUT         Apple Keynote: open the .pptx, export PDF
#   mac.sh acrobat IN OUT          Adobe Acrobat Pro: open and save
#   mac.sh illustrator IN OUT      Illustrator: open and save each page, join them
#   mac.sh indesign IN OUT         InDesign: place every page, export [High Quality Print]
#   mac.sh cupsfilter IN OUT       the macOS print system
#   mac.sh pdfkit IN OUT           PDFKit re-save (what Preview does)
#   mac.sh quartz IN OUT           Quartz filter "Reduce File Size"
#   mac.sh cups-pdf IN OUT         Linux: print to a CUPS-PDF queue and collect the file
#
# Applications are found by bundle id (Spotlight, then AppleScript), so names
# with years do not matter.  Office apps run sandboxed: files go through their
# container, so no file-access prompt appears.  The first run asks once for
# permission to control each application (Privacy & Security > Automation).
set -u
BUILD="${TP_BUILD:-.}"
cmd="$1"; shift

bundle_of() {
  case "$1" in
    excel) echo com.microsoft.Excel ;; powerpoint) echo com.microsoft.Powerpoint ;;
    numbers) echo com.apple.iWork.Numbers ;; keynote) echo com.apple.iWork.Keynote ;;
    acrobat) echo com.adobe.Acrobat.Pro ;; illustrator) echo com.adobe.illustrator ;;
    indesign) echo com.adobe.InDesign ;;
  esac
}
app_path() {
  local id; id=$(bundle_of "$1")
  local p
  p=$(mdfind "kMDItemCFBundleIdentifier == '$id'" 2>/dev/null | head -1)
  [ -n "$p" ] || p=$(osascript -e "POSIX path of (path to application id \"$id\")" 2>/dev/null)
  [ -n "$p" ] && echo "$p"
}
abspath() { (cd "$(dirname "$1")" && echo "$(pwd)/$(basename "$1")"); }

case "$cmd" in
  has)
    [ -n "$(app_path "$1")" ] ;;

  excel|powerpoint)
    src=$(abspath "$1"); out="$2"
    [ -n "$(app_path "$cmd")" ] || { echo "$cmd not installed"; exit 3; }
    id=$(bundle_of "$cmd")
    box="$HOME/Library/Containers/$id/Data/tmp-make-test-pdfs"
    mkdir -p "$box"; cp "$src" "$box/"; b="$box/$(basename "$src")"; pdf="${b%.*}.pdf"; rm -f "$pdf"
    if [ "$cmd" = excel ]; then
      osascript <<EOF
tell application id "$id"
  open POSIX file "$b"
  set wb to active workbook
  save workbook as wb filename (POSIX file "$pdf" as string) file format PDF file format
  close wb saving no
end tell
EOF
    else
      osascript <<EOF
tell application id "$id"
  open POSIX file "$b"
  set pr to active presentation
  save pr in (POSIX file "$pdf") as save as PDF
  close pr saving no
end tell
EOF
    fi
    [ -s "$pdf" ] && mkdir -p "$(dirname "$out")" && mv "$pdf" "$out"
    rm -rf "$box"; [ -s "$out" ] ;;

  numbers|keynote)
    src=$(abspath "$1"); out=$(abspath "$2")
    [ -n "$(app_path "$cmd")" ] || { echo "$cmd not installed"; exit 3; }
    id=$(bundle_of "$cmd")
    osascript <<EOF
tell application id "$id"
  set d to open POSIX file "$src"
  delay 2
  export d to POSIX file "$out" as PDF
  close d saving no
end tell
EOF
    [ -s "$out" ] ;;

  acrobat)
    in=$(abspath "$1"); out=$(abspath "$2")
    id=$(bundle_of acrobat)
    osascript <<EOF
tell application id "$id"
  open POSIX file "$in"
  save front document to file (POSIX file "$out" as string)
  close front document saving no
end tell
EOF
    [ -s "$out" ] ;;

  illustrator)
    in=$(abspath "$1"); out=$(abspath "$2")
    n=$(python3 "$BUILD/src/util.py" pages "$in")
    tmp=$(mktemp -d)
    id=$(bundle_of illustrator)
    js="var f = File('$in'); var n = $n; for (var i = 1; i <= n; i++) {
  app.preferences.PDFFileOptions.pageToOpen = i;
  var d = app.open(f);
  var o = new PDFSaveOptions(); o.preserveEditability = false;
  d.saveAs(File('$tmp/p' + ('000' + i).slice(-3) + '.pdf'), o);
  d.close(SaveOptions.DONOTSAVECHANGES); }"
    osascript -e "tell application id \"$id\" to do javascript \"$(printf '%s' "$js" | sed 's/"/\\"/g')\""
    python3 "$BUILD/src/util.py" join "$out" "$tmp"/p*.pdf
    rm -rf "$tmp"; [ -s "$out" ] ;;

  indesign)
    in=$(abspath "$1"); out=$(abspath "$2")
    n=$(python3 "$BUILD/src/util.py" pages "$in")
    id=$(bundle_of indesign)
    js="var f = File('$in'); var n = $n; var d = app.documents.add();
d.documentPreferences.facingPages = false;
for (var i = 1; i <= n; i++) {
  app.pdfPlacePreferences.pageNumber = i; app.pdfPlacePreferences.pdfCrop = PDFCrop.CROP_MEDIA;
  var pg = (i == 1) ? d.pages[0] : d.pages.add();
  var g = pg.place(f)[0];
  var b = g.geometricBounds;
  pg.resize(CoordinateSpaces.INNER_COORDINATES, AnchorPoint.TOP_LEFT_ANCHOR, ResizeMethods.REPLACING_CURRENT_DIMENSIONS_WITH, [b[3] - b[1], b[2] - b[0]]);
  g.move([0, 0]); }
d.exportFile(ExportFormat.PDF_TYPE, File('$out'), false, app.pdfExportPresets.itemByName('[High Quality Print]'));
d.close(SaveOptions.NO);"
    osascript -e "tell application id \"$id\" to do script \"$(printf '%s' "$js" | sed 's/"/\\"/g')\" language javascript"
    [ -s "$out" ] ;;

  cupsfilter)
    cupsfilter -m application/pdf "$1" > "$2" 2>/dev/null; [ -s "$2" ] ;;

  pdfkit)
    "$BUILD/bin-swift/pdfkit_tool" save "$1" "$2"; [ -s "$2" ] ;;

  quartz)
    "$BUILD/bin-swift/pdfkit_tool" quartz "$1" "$2"; [ -s "$2" ] ;;

  cups-pdf)
    q=$(lpstat -p 2>/dev/null | awk 'tolower($2) ~ /pdf/ { print $2; exit }')
    [ -n "$q" ] || exit 3
    marker=$(mktemp); sleep 1
    lp -d "$q" -t "make-test-pdfs" "$1" >/dev/null || exit 1
    for _ in $(seq 1 120); do
      f=$(find "$HOME/PDF" /var/spool/cups-pdf/"$USER" -maxdepth 1 -name '*.pdf' -newer "$marker" 2>/dev/null | head -1)
      if [ -n "$f" ]; then sleep 1; mv "$f" "$2"; rm -f "$marker"; exit 0; fi
      sleep 1
    done
    rm -f "$marker"; exit 1 ;;

  *) echo "unknown command $cmd" >&2; exit 2 ;;
esac
__END_OF_MAC_SH__
cat > "$SRC/external.sh" <<'__END_OF_EXTERNAL_SH__'
#!/usr/bin/env bash
# external.sh: scripts for tools this computer cannot drive (Windows tools, and
# on Linux the Mac and Adobe applications).  Each script lists the PDFs it
# expects with their page counts, so its output can be checked.
#   external.sh OUTDIR BUILD
set -u
X="$1"; BUILD="$2"; OUT=$(dirname "$X")
mkdir -p "$X"

list_pdfs() {   # path<TAB>pages for every PDF made
  (cd "$OUT" && find . -name '*.pdf' -not -path './_*' -not -path './scales/*' | sed 's|^\./||' | sort) |
  while IFS= read -r f; do printf '%s\t%s\n' "$f" "$(python3 "$BUILD/src/util.py" pages "$OUT/$f" 2>/dev/null)"; done
}
list_pdfs > "$X/pdf-list.tsv"

cat > "$X/README.txt" <<'EOF'
Scripts for tools make-test-pdfs.sh could not run here.

  excel-export.ps1          Windows: Excel opens excel/excel-*.xlsx and exports PDF
  powerpoint-export.ps1     Windows: PowerPoint opens powerpoint/powerpoint-*.pptx and exports PDF
  acrobat-saveas.js         Acrobat (JavaScript console or Action Wizard): open each PDF and Save As
  illustrator-resave.jsx    Illustrator (File > Scripts): open each page of each PDF and save, join afterwards
  indesign-place-export.jsx InDesign (Scripts panel): place every page and export [High Quality Print]
  origin/                   Origin (originpro): XY scatter graphs of the sigdigits suite
  matlab/                   MATLAB: draw_pages.m for the sigdigits and scatter suites
  pdf-list.tsv              every PDF made here with its page count (the inputs of the Adobe scripts)

Set ROOT to the folder that holds the test PDFs before running a script.  Each
script writes its copies under _post/<tool>/ with the same relative paths, so
the meta pass of the next make-test-pdfs.sh run describes them.
EOF

cat > "$X/excel-export.ps1" <<'EOF'
# Excel (Windows): export every excel-*.xlsx to PDF, beside it as excel-excel-<suite>.pdf
param([string]$Root = (Split-Path -Parent $PSScriptRoot))
$xl = New-Object -ComObject Excel.Application
$xl.Visible = $false; $xl.DisplayAlerts = $false
Get-ChildItem -Path (Join-Path $Root 'excel') -Filter 'excel-*.xlsx' | ForEach-Object {
  $wb = $xl.Workbooks.Open($_.FullName)
  $out = Join-Path $_.DirectoryName ($_.BaseName -replace '^excel-', 'excel-excel-') + '.pdf'
  $wb.ExportAsFixedFormat(0, $out)
  $wb.Close($false)
  Write-Output "made $out"
}
$xl.Quit()
EOF

cat > "$X/powerpoint-export.ps1" <<'EOF'
# PowerPoint (Windows): export every powerpoint-*.pptx to PDF
param([string]$Root = (Split-Path -Parent $PSScriptRoot))
$pp = New-Object -ComObject PowerPoint.Application
Get-ChildItem -Path (Join-Path $Root 'powerpoint') -Filter 'powerpoint-*.pptx' | ForEach-Object {
  $pr = $pp.Presentations.Open($_.FullName, $true, $false, $false)
  $out = Join-Path $_.DirectoryName ($_.BaseName -replace '^powerpoint-', 'powerpoint-powerpoint-') + '.pdf'
  $pr.SaveAs($out, 32)
  $pr.Close()
  Write-Output "made $out"
}
$pp.Quit()
EOF

{
  echo "// Acrobat: open each PDF and Save As into _post/acrobat (run from the JavaScript console)."
  echo "var ROOT = \"/C/test-pdfs/\";   // change to the folder of the test PDFs"
  echo "var files = ["
  awk -F'\t' '{ printf "  [\"%s\", %s],\n", $1, ($2 == "" ? 0 : $2) }' "$X/pdf-list.tsv"
  echo "];"
  cat <<'EOF'
for (var i = 0; i < files.length; i++) {
  var d = app.openDoc(ROOT + files[i][0]);
  if (d.numPages != files[i][1]) console.println("page count differs: " + files[i][0]);
  d.saveAs(ROOT + "_post/acrobat/" + files[i][0]);
  d.closeDoc(true);
}
EOF
} > "$X/acrobat-saveas.js"

{
  echo "// Illustrator: open every page of each PDF and save it as PDF; join the pages afterwards"
  echo "// (python3 util.py join OUT.pdf p001.pdf ...).  Set ROOT_PATH first."
  echo "var ROOT_PATH = (typeof ROOT_PATH != 'undefined') ? ROOT_PATH : Folder.selectDialog('Folder of the test PDFs').fsName;"
  echo "var files = ["
  awk -F'\t' '{ printf "  [\"%s\", %s],\n", $1, ($2 == "" ? 0 : $2) }' "$X/pdf-list.tsv"
  echo "];"
  cat <<'EOF'
for (var i = 0; i < files.length; i++) {
  for (var p = 1; p <= files[i][1]; p++) {
    app.preferences.PDFFileOptions.pageToOpen = p;
    var d = app.open(File(ROOT_PATH + "/" + files[i][0]));
    var o = new PDFSaveOptions(); o.preserveEditability = false;
    var dst = File(ROOT_PATH + "/_post/illustrator/" + files[i][0].replace(/\.pdf$/, "") + "-p" + ("000" + p).slice(-3) + ".pdf");
    dst.parent.create();
    d.saveAs(dst, o);
    d.close(SaveOptions.DONOTSAVECHANGES);
  }
}
EOF
} > "$X/illustrator-resave.jsx"

{
  echo "// InDesign: place every page of each PDF and export with [High Quality Print]."
  echo "var ROOT_PATH = (typeof ROOT_PATH != 'undefined') ? ROOT_PATH : Folder.selectDialog('Folder of the test PDFs').fsName;"
  echo "var files = ["
  awk -F'\t' '{ printf "  [\"%s\", %s],\n", $1, ($2 == "" ? 0 : $2) }' "$X/pdf-list.tsv"
  echo "];"
  cat <<'EOF'
for (var i = 0; i < files.length; i++) {
  var d = app.documents.add(); d.documentPreferences.facingPages = false;
  for (var p = 1; p <= files[i][1]; p++) {
    app.pdfPlacePreferences.pageNumber = p; app.pdfPlacePreferences.pdfCrop = PDFCrop.CROP_MEDIA;
    var pg = (p == 1) ? d.pages[0] : d.pages.add();
    var g = pg.place(File(ROOT_PATH + "/" + files[i][0]))[0];
    var b = g.geometricBounds;
    pg.resize(CoordinateSpaces.INNER_COORDINATES, AnchorPoint.TOP_LEFT_ANCHOR,
              ResizeMethods.REPLACING_CURRENT_DIMENSIONS_WITH, [b[3] - b[1], b[2] - b[0]]);
    g.move([0, 0]);
  }
  var dst = File(ROOT_PATH + "/_post/indesign/" + files[i][0]); dst.parent.create();
  d.exportFile(ExportFormat.PDF_TYPE, dst, false, app.pdfExportPresets.itemByName("[High Quality Print]"));
  d.close(SaveOptions.NO);
}
EOF
} > "$X/indesign-place-export.jsx"

# MATLAB script for the sigdigits and scatter suites (also run here when MATLAB is installed)
mkdir -p "$X/matlab"
python3 - "$BUILD" "$X/matlab" <<'EOF'
import os, sys
sys.path.insert(0, os.path.join(sys.argv[1], "src"))
import model, others
pages = model.load(os.environ["TP_CSV"], suites=("sigdigits", "scatter"))
for suite, ps in pages.items():
    if suite == "scatter":            # keep the file small: pages up to 1000 points
        ps = [p for p in ps if p.points() <= 1000]
    d = os.path.join(sys.argv[2], suite)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "draw_pages.m"), "w") as f:
        f.write(others.m_script(ps, ".", "matlab", suite))
EOF
echo "external scripts written to $X"
__END_OF_EXTERNAL_SH__
cat > "$SRC/swiftcharts.swift" <<'__END_OF_SWIFTCHARTS_SWIFT__'
// swiftcharts.swift: Swift Charts pages (macOS 13+), one chart per page, from the
// suite model files.  PointMarks are rendered by ImageRenderer into a Core
// Graphics PDF context.
//   swiftcharts MODELDIR OUT.pdf NOTDRAWN.tsv
import Foundation
import SwiftUI
import Charts

struct Pt: Identifiable { let id: Int; let series: String; let x: Double; let y: Double }
struct Ser { let name: String; let marker: String; let fill: String; let size: Double; let alpha: Double; let color: String
             let line: String; let kindof: String; let palette: String
             var isBar: Bool { kindof == "bar" }
             var isLine: Bool { marker == "none" && line != "none" && kindof != "bar" } }
struct PageData { let n: Int; let id: String; let title: String; let xlim: (Double, Double); let ylim: (Double, Double)
                  let logx: Bool; let logy: Bool; let series: [Ser]; let points: [Pt] }

func readTSV(_ path: String) -> [[String]] {
    guard let s = try? String(contentsOfFile: path, encoding: .utf8) else { return [] }
    return s.split(separator: "\n", omittingEmptySubsequences: true).map { $0.components(separatedBy: "\t") }
}

func color(_ hex: String) -> Color {
    let v = Int(hex.dropFirst(), radix: 16) ?? 0
    return Color(red: Double((v >> 16) & 255) / 255, green: Double((v >> 8) & 255) / 255, blue: Double(v & 255) / 255)
}

func symbol(_ m: String) -> BasicChartSymbolShape {
    switch m {
    case "square": return .square
    case "triangle-up", "triangle-down": return .triangle
    case "diamond": return .diamond
    case "pentagon": return .pentagon
    case "plus": return .plus
    case "cross": return .cross
    case "asterisk", "star": return .asterisk
    default: return .circle
    }
}

func loadPage(_ dir: String, _ n: Int) -> PageData? {
    let base = String(format: "%@/p%02d", dir, n)
    var kv: [String: String] = [:]
    for r in readTSV(base + ".kv") where r.count >= 2 { kv[r[0]] = r[1] }
    let sr = readTSV(base + ".series.tsv").dropFirst()
    let series = sr.map { Ser(name: $0[1], marker: $0[2], fill: $0[4], size: Double($0[6]) ?? 6,
                              alpha: Double($0[7]) ?? 1, color: $0[8], line: $0.count > 3 ? $0[3] : "none",
                              kindof: $0.count > 11 ? $0[11] : "", palette: $0.count > 15 ? $0[15] : "") }
    let dataPath = kv["data"].map { dir + "/" + $0 } ?? base + ".csv"
    guard let text = try? String(contentsOfFile: dataPath, encoding: .utf8) else { return nil }
    var pts: [Pt] = []
    var k = 0
    for line in text.split(separator: "\n").dropFirst() {
        let c = line.components(separatedBy: ",")      // series names here have no commas
        guard c.count >= 4, let x = Double(c[2]), let y = Double(c[3]) else { continue }
        pts.append(Pt(id: k, series: c[0], x: x, y: y)); k += 1
    }
    func lim(_ s: String?) -> (Double, Double) {
        let p = (s ?? "0 1").split(separator: " ").compactMap { Double($0) }
        return p.count == 2 ? (p[0], p[1]) : (0, 1)
    }
    return PageData(n: n, id: kv["id"] ?? "", title: kv["title"] ?? "", xlim: lim(kv["xlim"]), ylim: lim(kv["ylim"]),
                    logx: kv["xscale"] == "log", logy: kv["yscale"] == "log", series: Array(series), points: pts)
}

struct PageView: View {
    let p: PageData
    var body: some View {
        VStack {
            Text(p.title).font(.system(size: 10))
            Chart {
                ForEach(p.series, id: \.name) { s in
                    // pdf-habits.sh's bar and line probes: BarMark from 0, LineMark without symbols;
                    // TP_PALETTE=default: the colours Swift Charts picks by series
                    ForEach(p.points.filter { $0.series == s.name }) { pt in
                        if s.isBar {
                            if s.palette == "default" {
                                BarMark(xStart: .value("x", pt.x - s.size / 2), xEnd: .value("x", pt.x + s.size / 2),
                                        yStart: .value("y", 0.0), yEnd: .value("y", pt.y))
                                    .foregroundStyle(by: .value("series", s.name))
                            } else {
                                BarMark(xStart: .value("x", pt.x - s.size / 2), xEnd: .value("x", pt.x + s.size / 2),
                                        yStart: .value("y", 0.0), yEnd: .value("y", pt.y))
                                    .foregroundStyle(color(s.color))
                            }
                        } else if s.isLine {
                            if s.palette == "default" {
                                LineMark(x: .value("x", pt.x), y: .value("y", pt.y), series: .value("series", s.name))
                                    .foregroundStyle(by: .value("series", s.name))
                            } else {
                                LineMark(x: .value("x", pt.x), y: .value("y", pt.y), series: .value("series", s.name))
                                    .foregroundStyle(color(s.color))
                            }
                        } else if s.palette == "default" {
                            PointMark(x: .value("x", pt.x), y: .value("y", pt.y))
                                .symbol(symbol(s.marker))
                                .symbolSize(s.size * s.size)
                                .foregroundStyle(by: .value("series", s.name))
                        } else {
                            PointMark(x: .value("x", pt.x), y: .value("y", pt.y))
                                .symbol(symbol(s.marker))
                                .symbolSize(s.size * s.size)
                                .foregroundStyle(color(s.color).opacity(s.alpha))
                        }
                    }
                    .foregroundStyle(by: .value("series", s.name))
                }
            }
            .chartXScale(domain: p.xlim.0...p.xlim.1, type: p.logx ? .log : .linear)
            .chartYScale(domain: p.ylim.0...p.ylim.1, type: p.logy ? .log : .linear)
            .chartLegend(position: .trailing)
        }
        .padding(20)
        .frame(width: 504, height: 360)
    }
}

let args = CommandLine.arguments
guard args.count >= 4 else { print("usage: swiftcharts MODELDIR OUT.pdf NOTDRAWN.tsv"); exit(2) }
let dir = args[1], outPath = args[2], ndPath = args[3]
let manifest = readTSV(dir + "/manifest.tsv").dropFirst()
var box = CGRect(x: 0, y: 0, width: 504, height: 360)
guard let ctx = CGContext(URL(fileURLWithPath: outPath) as CFURL, mediaBox: &box, nil) else { exit(1) }
var notDrawn = ""
for row in manifest {
    guard let n = Int(row[0]), let page = loadPage(dir, n) else { notDrawn += "\(row[1])\tdata not read\n"; continue }
    // top-level code runs on the main actor, as ImageRenderer needs
    let r = ImageRenderer(content: PageView(p: page))
    var done = false
    r.render { _, draw in
        ctx.beginPDFPage(nil)
        draw(ctx)
        ctx.endPDFPage()
        done = true
    }
    if !done { notDrawn += "\(page.id)\tImageRenderer drew nothing\n" }
}
ctx.closePDF()
try? notDrawn.write(toFile: ndPath, atomically: true, encoding: .utf8)
__END_OF_SWIFTCHARTS_SWIFT__
cat > "$SRC/pdfkit_tool.swift" <<'__END_OF_PDFKIT_TOOL_SWIFT__'
// pdfkit_tool.swift: re-save a PDF the way macOS does (macOS only).
//   pdfkit_tool save IN OUT     PDFKit open and write (what Preview does on Save)
//   pdfkit_tool quartz IN OUT   the same with the Quartz filter "Reduce File Size"
import Foundation
import PDFKit
import Quartz

let a = CommandLine.arguments
guard a.count == 4, let doc = PDFDocument(url: URL(fileURLWithPath: a[2])) else {
    print("usage: pdfkit_tool save|quartz IN OUT"); exit(2)
}
var options: [PDFDocumentWriteOption: Any] = [:]
if a[1] == "quartz" {
    let path = "/System/Library/Filters/Reduce File Size.qfilter"
    guard let filter = QuartzFilter(url: URL(fileURLWithPath: path)) else { print("no Quartz filter at \(path)"); exit(3) }
    options[PDFDocumentWriteOption(rawValue: "QuartzFilter")] = filter
}
exit(doc.write(to: URL(fileURLWithPath: a[3]), withOptions: options) ? 0 : 1)
__END_OF_PDFKIT_TOOL_SWIFT__
:
}
write_sources

have python3 || { echo "python3 is needed for every step (install python3)" >&2; exit 2; }

# ------------------------------------------------------------ tool check
# name|purpose|Linux Mint install|macOS install
TOOL_TABLE='python3|every step|apt install python3|brew install python
matplotlib|matplotlib, fonts, scales|apt install python3-matplotlib|pip3 install matplotlib
numpy|matplotlib heat maps and hexbin|apt install python3-numpy|pip3 install numpy
pikepdf|joining pages, scales, page transforms|apt install python3-pikepdf|pip3 install pikepdf
seaborn|seaborn step|apt install python3-seaborn|pip3 install seaborn
pycairo|matplotlib cairo backend|apt install python3-cairo|pip3 install pycairo
reportlab|reportlab step|apt install python3-reportlab|pip3 install reportlab
plotly|plotly step|pip3 install plotly kaleido|pip3 install plotly kaleido
kaleido|plotly image export (1.x also needs Chrome: run plotly_get_chrome)|pip3 install kaleido, then plotly_get_chrome|pip3 install kaleido, then plotly_get_chrome
bokeh|bokeh step|pip3 install bokeh|pip3 install bokeh
selenium|bokeh export_svg; plotly without Chrome|pip3 install selenium|pip3 install selenium
firefox|selenium browser (bokeh; plotly without Chrome)|apt install firefox|brew install --cask firefox
geckodriver|selenium Firefox (Selenium 4.6+ fetches it itself)|https://github.com/mozilla/geckodriver/releases|brew install geckodriver
vl_convert|vega step|pip3 install vl-convert-python|pip3 install vl-convert-python
openpyxl|excel step|apt install python3-openpyxl|pip3 install openpyxl
pptx|powerpoint step|pip3 install python-pptx|pip3 install python-pptx
cairosvg|svg step (CairoSVG)|apt install python3-cairosvg|pip3 install cairosvg
PIL|svg raster route|apt install python3-pil|pip3 install pillow
pdfminer|scales checks (pikepdf used first)|apt install python3-pdfminer|pip3 install pdfminer.six
Rscript|ggplot2, base-r|apt install r-base|brew install --cask r
ggplot2|ggplot2 step|apt install r-cran-ggplot2|R: install.packages("ggplot2")
svglite|ggplot2 svglite route|apt install r-cran-svglite|R: install.packages("svglite")
ggpattern|ggplot2 bar patterns|R: install.packages("ggpattern")|R: install.packages("ggpattern")
hexbin|ggplot2 hexagonal bins|apt install r-cran-hexbin|R: install.packages("hexbin")
gnuplot|gnuplot step|apt install gnuplot|brew install gnuplot
pdflatex|pgfplots, matplotlib pgf, fonts|apt install texlive-latex-extra|brew install --cask mactex
xelatex|pgfplots, matplotlib pgf|apt install texlive-xetex|brew install --cask mactex
lualatex|pgfplots, matplotlib pgf|apt install texlive-luatex|brew install --cask mactex
pgfplots.sty|pgfplots step|apt install texlive-pictures|brew install --cask mactex
lmodern.sty|matplotlib pgf (exact font sizes)|apt install lmodern|brew install --cask mactex
dvipdfmx|pgfplots LaTeX + dvipdfmx|apt install texlive-base|brew install --cask mactex
dvips|pgfplots LaTeX + dvips|apt install texlive-base|brew install --cask mactex
mpost|metapost step|apt install texlive-metapost|brew install --cask mactex
plain.mp|metapost step (MetaPost base files)|apt install texlive-metapost|brew install --cask mactex
gs|PostScript routes, post, fonts|apt install ghostscript|brew install ghostscript
pdftocairo|post, fonts|apt install poppler-utils|brew install poppler
pdftotext|meta pass: page titles checked|apt install poppler-utils|brew install poppler
mutool|post (mutool)|apt install mupdf-tools|brew install mupdf-tools
qpdf|joining pages (fallback)|apt install qpdf|brew install qpdf
rsvg-convert|svg step|apt install librsvg2-bin|brew install librsvg
inkscape|svg step|apt install inkscape|brew install --cask inkscape
wkhtmltopdf|svg step|apt install wkhtmltopdf|(no longer packaged)
chrome|svg step, bokeh, kaleido 1.x|install Google Chrome or apt install chromium|brew install --cask google-chrome
soffice|excel, powerpoint, libreoffice, svg step|apt install libreoffice|brew install --cask libreoffice
uno|libreoffice step|apt install python3-uno|(inside LibreOffice.app)
matlab|matlab step|MathWorks installer|MathWorks installer
octave|octave step|apt install octave|brew install octave
ngspice|spice step|apt install ngspice|brew install ngspice
lp|post: CUPS-PDF queue|apt install printer-driver-cups-pdf|(macOS: cupsfilter)
convert|svg raster route (fallback)|apt install imagemagick|brew install imagemagick
swiftc|swiftcharts, PDFKit post|(macOS only)|xcode-select --install
osascript|macOS applications|(macOS only)|(part of macOS)'

find_chrome() {
  local c
  for c in google-chrome google-chrome-stable chromium chromium-browser microsoft-edge; do
    have "$c" && { command -v "$c"; return 0; }
  done
  return 1
}
CHROME=$(find_chrome || true); export CHROME

tool_ok() {
  case "$1" in
    matplotlib|numpy|pikepdf|seaborn|reportlab|plotly|kaleido|bokeh|selenium|vl_convert|\
    openpyxl|pptx|cairosvg|PIL|pdfminer|uno) pymod "$1" ;;
    pycairo) pymod cairo ;;
    ggplot2|svglite|ggpattern|hexbin) rpkg "$1" ;;
    *.sty|*.mp) texpkg "$1" ;;
    chrome) [ -n "$CHROME" ] ;;
    firefox) have firefox || have firefox-esr ;;
    uno) pymod uno ;;
    *) have "$1" ;;
  esac
}

echo "== tool check"
{
  echo "Tools used by make-test-pdfs.sh on $OS"
  echo
  printf '%-14s %-8s %s\n' tool status "used for / install"
} > "$OUT/TOOLS.txt"
MISSING=0
while IFS='|' read -r name purpose lin mac; do
  [ -n "$name" ] || continue
  if tool_ok "$name"; then
    printf '%-14s %-8s %s\n' "$name" found "$purpose" >> "$OUT/TOOLS.txt"
  else
    MISSING=$((MISSING + 1))
    hint="$lin"; [ "$IS_MAC" = 1 ] && hint="$mac"
    printf '%-14s %-8s %s; install: %s\n' "$name" MISSING "$purpose" "$hint" >> "$OUT/TOOLS.txt"
    printf '  missing %-14s %s (install: %s)\n' "$name" "$purpose" "$hint"
  fi
done <<EOF
$TOOL_TABLE
EOF
echo "  $MISSING tools missing; list in $OUT/TOOLS.txt"

# ------------------------------------------------------------ data files
echo "== data"
if [ ! -s "$KINDS" ]; then
  KINDS="$OUT/chart-kinds.csv"
  PY kinds_csv.py "$KINDS" >> "$LOGS/data.log" 2>&1 && record made data "chart-kinds.csv" "written by the built-in generator"
else
  record made data "$(basename "$KINDS")" "given: $(($(wc -l < "$KINDS") - 1)) rows"
fi
COMMON=(--out "$OUT" --build "$BUILD" --csv "$CSV" --kinds "$KINDS")
if ! PY model.py "$CSV" "$KINDS" "$BUILD" > "$LOGS/model.log" 2>&1; then
  echo "the suite model failed: see $LOGS/model.log" >&2; exit 2
fi
sed 's/^/  /' "$LOGS/model.log"
echo "  suites drawn: $SUITES"

# ------------------------------------------------------------ the steps

step_matplotlib() {
  pymod matplotlib || { note_missing matplotlib "all routes" matplotlib; return; }
  local s r
  for s in sigdigits styles scatter kinds; do
    suite_on "$s" || continue
    for r in pdf pdfscatter pgf-pdflatex pgf-xelatex pgf-lualatex cairo eps svg svgtext; do
      case "$s:$r" in
        styles:pdfscatter|styles:cairo|styles:eps|styles:svg*|kinds:pgf-*|kinds:pdfscatter|kinds:cairo|kinds:eps|kinds:svg*|scatter:svg*) continue ;;
      esac
      case "$r" in
        pgf-*) have "${r#pgf-}" || { note_missing matplotlib "$s $r" "${r#pgf-}"; continue; } ;;
        cairo) pymod cairo || { note_missing matplotlib "$s cairo" pycairo; continue; } ;;
        eps) have gs || { note_missing matplotlib "$s eps" gs; continue; } ;;
      esac
      local name; name=$(python3 -c "import sys; sys.path.insert(0,'$SRC'); import mpl; print(mpl.target_name('matplotlib','$r','$s'))")
      run matplotlib-$s PY mpl.py "${COMMON[@]}" --suite "$s" --route "$r"
      case "$r" in
        svg|svgtext) record made matplotlib "_build/pieces/matplotlib/$name" "SVG pages, converted by the svg step" ;;
        eps) record made matplotlib "_build/pieces/matplotlib/$name" "EPS pages, converted by the svg step" ;;
        *) made_pdf matplotlib "$OUT/matplotlib/$name.pdf" "$r" "matplotlib-$s.log" ;;
      esac
    done
  done
}

step_seaborn() {
  pymod seaborn || { note_missing seaborn "all routes" seaborn; return; }
  local s
  for s in sigdigits scatter; do
    suite_on "$s" || continue
    run seaborn PY mpl.py "${COMMON[@]}" --suite "$s" --route seaborn
    made_pdf seaborn "$OUT/seaborn/seaborn-pdf-$s.pdf" "seaborn scatterplot" seaborn.log
  done
}

r_render() {  # r_render TOOL DEVICE SUITE NAME [DESC]
  local tool="$1" dev="$2" s="$3" name="$4" pdf="$OUT/$1/$4.pdf" nd="$BUILD/work/$4.notdrawn"
  mkdir -p "$OUT/$tool" "$BUILD/work"
  case "$dev" in svg|svglite)
    pdf="$BUILD/pieces/$tool/$name"; mkdir -p "$pdf" ;; esac
  rm -f "$nd"
  run "$tool" Rscript "$SRC/render.R" "$tool" "$dev" "$s" "$BUILD/model/$s" "$pdf" "$nd"
  case "$dev" in
    svg|svglite)
      [ -n "$(ls "$pdf" 2>/dev/null)" ] && PY svgconv.py drawn-from-model --model "$BUILD/model/$s" \
        --dir "$pdf" --tool "$tool" --suite "$s" --route "R $dev() device" --notdrawn "$nd" \
        >> "$LOGS/$tool.log" 2>&1
      record made "$tool" "_build/pieces/$tool/$name" "SVG pages, converted by the svg step"
      return ;;
    postscript)
      if [ -s "$pdf.ps" ]; then
        run "$tool" gs -q -dNOPAUSE -dBATCH -dSAFER -sDEVICE=pdfwrite -dAutoRotatePages=/None \
          -sOutputFile="$pdf" "$pdf.ps"; rm -f "$pdf.ps"
      fi ;;
  esac
  if [ -s "$pdf" ]; then
    python3 "$SRC/util.py" register --out "$OUT" --pdf "$pdf" --tool "$tool" --variant "$dev" \
      --route "${5:-R $dev() device}" --suite "$s" --notdrawn "$nd" \
      --drawing "$(r_drawing "$tool" "$dev")"
  fi
  made_pdf "$tool" "$pdf" "$dev" "$tool.log"
}
r_drawing() {
  case "$1:$2" in
    ggplot2:*) echo "points: geom_point() (grid points); sizes in mm (x 72.27 / 25.4 = pt; line widths x 0.75 more, since R line width 1 = 1/96 in); colours: tab10 palette; legend: ggplot2 guides" ;;
    base-r:pdf-dingbats) echo "points: points() with useDingbats = TRUE (circles as ZapfDingbats glyphs); cex sizes; colours: tab10 palette; legend: legend()" ;;
    *) echo "points: points() / plot(); cex sizes (cex 1 about 0.075 in); colours: tab10 palette; legend: legend()" ;;
  esac
}

step_ggplot2() {
  have Rscript || { note_missing ggplot2 "all routes" Rscript; return; }
  rpkg ggplot2 || { note_missing ggplot2 "all routes" "R package ggplot2"; return; }
  local s d
  for s in sigdigits styles scatter kinds; do
    suite_on "$s" || continue
    for d in cairo_pdf pdf svg svglite; do
      case "$s:$d" in sigdigits:*) ;; *:svg|*:svglite) continue ;; esac
      [ "$d" = svglite ] && ! rpkg svglite && { note_missing ggplot2 "$s svglite" svglite; continue; }
      r_render ggplot2 "$d" "$s" "ggplot2-${d//_/}-$s"
    done
  done
}

step_base_r() {
  have Rscript || { note_missing base-r "all routes" Rscript; return; }
  local s d
  for s in sigdigits scatter; do
    suite_on "$s" || continue
    for d in pdf pdf-dingbats cairo_pdf postscript svg; do
      [ "$d" = postscript ] && ! have gs && { note_missing base-r "$s postscript" gs; continue; }
      [ "$d" = svg ] && [ "$s" != sigdigits ] && continue
      r_render base-r "$d" "$s" "base-r-${d//_/}-$s"
    done
  done
}

step_gnuplot() {
  have gnuplot || { note_missing gnuplot "all routes" gnuplot; return; }
  local s t
  for s in sigdigits styles scatter kinds; do
    suite_on "$s" || continue
    for t in pdfcairo postscript svg tikz cairolatex; do
      case "$s:$t" in sigdigits:*) ;; *:pdfcairo|*:postscript) ;; *) continue ;; esac
      case "$t" in
        postscript) have gs || { note_missing gnuplot "$s postscript" gs; continue; } ;;
        tikz|cairolatex) have pdflatex || { note_missing gnuplot "$s $t" pdflatex; continue; } ;;
      esac
      run gnuplot PY gnuplot_gen.py "${COMMON[@]}" --suite "$s" --term "$t"
      case "$t" in
        svg) record made gnuplot "_build/pieces/gnuplot/gnuplot-svg-$s" "SVG pages, converted by the svg step" ;;
        *) made_pdf gnuplot "$OUT/gnuplot/gnuplot-$t-$s.pdf" "$t" gnuplot.log ;;
      esac
    done
  done
}

step_pgfplots() {
  have pdflatex || have lualatex || have xelatex || { note_missing pgfplots "all routes" "a TeX engine"; return; }
  texpkg pgfplots.sty || { note_missing pgfplots "all routes" "pgfplots.sty"; return; }
  local s e
  for s in sigdigits styles scatter; do
    suite_on "$s" || continue
    for e in pdflatex lualatex xelatex latex-dvipdfmx latex-dvips; do
      case "$s:$e" in sigdigits:*) ;; *:latex-*) continue ;; esac
      case "$e" in
        latex-dvipdfmx) { have latex && have dvipdfmx; } || { note_missing pgfplots "$s $e" "latex/dvipdfmx"; continue; } ;;
        latex-dvips) { have latex && have dvips && have gs; } || { note_missing pgfplots "$s $e" "latex/dvips/gs"; continue; } ;;
        *) have "$e" || { note_missing pgfplots "$s $e" "$e"; continue; } ;;
      esac
      run pgfplots PY pgf.py "${COMMON[@]}" --suite "$s" --engine "$e"
      made_pdf pgfplots "$OUT/pgfplots/pgfplots-$e-$s.pdf" "$e" pgfplots.log
    done
  done
}

others() {  # others TOOL ROUTE: run others.py for sigdigits and scatter (and kinds for Plotly)
  local tool="$1" route="$2" s note tgt
  for s in sigdigits scatter kinds; do
    suite_on "$s" || continue
    [ "$s" = kinds ] && [ "$tool" != plotly ] && continue
    note="$BUILD/work/$tool-$route-$s"
    run "$tool" PY others.py "${COMMON[@]}" --tool "$tool" --route "$route" --suite "$s"
    if [ -s "$note.skip" ]; then        # a program the route needs is missing
      record skipped "$tool" "$s $route" "$(head -c 300 "$note.skip")"
      continue
    fi
    if [ -s "$note.target" ]; then       # a PDF made directly (Bokeh printed by Chrome, Plotly by a browser)
      made_pdf "$tool" "$(head -1 "$note.target")" "$route" "$tool.log"
      continue
    fi
    case "$route" in
      *svg*) record made "$tool" "_build/pieces/$tool/" "$s: SVG pages, converted by the svg step" ;;
      *) tgt="$OUT/$tool/$tool-$route-$s.pdf"
         [ -s "$note.target" ] && tgt=$(head -1 "$note.target")
         made_pdf "$tool" "$tgt" "$route" "$tool.log" ;;
    esac
  done
}

step_metapost() {
  have mpost || { note_missing metapost "all routes" mpost; return; }
  texpkg plain.mp || { note_missing metapost "all routes" "MetaPost base files (plain.mp)"; return; }
  others metapost mpost
}
step_reportlab() {
  pymod reportlab || { note_missing reportlab "all routes" reportlab; return; }
  others reportlab pdf; others reportlab svg
}
step_plotly() {
  # Kaleido 1.x needs Chrome; without it plotly.js runs in a browser driven by selenium
  pymod plotly || { note_missing plotly "all routes" plotly; return; }
  others plotly pdf; others plotly svg
}
step_bokeh() {
  # export_svg needs a browser: Bokeh's own lookup, then a selenium Firefox or Chrome
  pymod bokeh || { note_missing bokeh "all routes" bokeh; return; }
  others bokeh svg
}
step_vega() {
  if pymod vl_convert; then others vega pdf; others vega svg
  elif have vg2pdf && have vl2vg; then others vega cli
  else note_missing vega "all routes" "vl-convert-python or vega-cli"; fi
}
step_raw_svg() { others raw-svg elements-svg; others raw-svg use-svg; }

step_excel() {
  pymod openpyxl || { note_missing excel "all routes" openpyxl; return; }
  local s
  for s in sigdigits scatter; do
    suite_on "$s" || continue
    run excel PY office.py "${COMMON[@]}" --app excel --suite "$s"
    if have soffice; then made_pdf excel "$OUT/excel/excel-libreoffice-$s.pdf" "drawn by LibreOffice" excel.log
    else note_missing excel "$s (LibreOffice rendering)" soffice; fi
    if [ "$IS_MAC" = 1 ]; then
      run excel bash "$SRC/mac.sh" excel "$BUILD/office/excel-$s.xlsx" "$OUT/excel/excel-macexcel-$s.pdf" \
        && run excel PY office.py "${COMMON[@]}" --app excel --suite "$s" --register-only "$OUT/excel/excel-macexcel-$s.pdf" --route "Microsoft Excel for Mac (AppleScript)"
      [ -s "$OUT/excel/excel-macexcel-$s.pdf" ] && made_pdf excel "$OUT/excel/excel-macexcel-$s.pdf" "Excel for Mac" excel.log \
        || record skipped excel "$s Excel for Mac" "Excel not found or not scriptable: see _logs/excel.log"
    fi
  done
}

step_powerpoint() {
  pymod pptx || { note_missing powerpoint "all routes" python-pptx; return; }
  local s
  for s in sigdigits scatter; do
    suite_on "$s" || continue
    run powerpoint PY office.py "${COMMON[@]}" --app powerpoint --suite "$s"
    if have soffice; then made_pdf powerpoint "$OUT/powerpoint/powerpoint-libreoffice-$s.pdf" "drawn by LibreOffice Impress" powerpoint.log
    else note_missing powerpoint "$s (LibreOffice rendering)" soffice; fi
    if [ "$IS_MAC" = 1 ]; then
      run powerpoint bash "$SRC/mac.sh" powerpoint "$BUILD/office/powerpoint-$s.pptx" "$OUT/powerpoint/powerpoint-macpowerpoint-$s.pdf" \
        && run powerpoint PY office.py "${COMMON[@]}" --app powerpoint --suite "$s" --register-only "$OUT/powerpoint/powerpoint-macpowerpoint-$s.pdf" --route "Microsoft PowerPoint for Mac (AppleScript)"
      [ -s "$OUT/powerpoint/powerpoint-macpowerpoint-$s.pdf" ] && made_pdf powerpoint "$OUT/powerpoint/powerpoint-macpowerpoint-$s.pdf" "PowerPoint for Mac" powerpoint.log \
        || record skipped powerpoint "$s PowerPoint for Mac" "not found or not scriptable: see _logs/powerpoint.log"
    fi
  done
}

step_libreoffice() {
  have soffice || { note_missing libreoffice "all routes" soffice; return; }
  local s py=python3
  if [ "$IS_MAC" = 1 ] && [ -x /Applications/LibreOffice.app/Contents/Resources/python ]; then
    py=/Applications/LibreOffice.app/Contents/Resources/python
  fi
  "$py" -c "import uno" >/dev/null 2>&1 || { note_missing libreoffice "all routes" "python3-uno"; return; }
  for s in sigdigits scatter; do
    suite_on "$s" || continue
    run libreoffice "$py" "$SRC/lo_uno.py" "${COMMON[@]}" --suite "$s"
    made_pdf libreoffice "$OUT/libreoffice/libreoffice-calc-$s.pdf" "native Calc XY charts (UNO)" libreoffice.log
  done
}

step_iwork() {
  [ "$IS_MAC" = 1 ] || { record skipped iwork "Numbers, Keynote" "macOS only"; return; }
  local s app src ext
  for s in sigdigits scatter; do
    suite_on "$s" || continue
    for app in numbers keynote; do
      if [ "$app" = numbers ]; then src="$BUILD/office/excel-$s.xlsx"; else src="$BUILD/office/powerpoint-$s.pptx"; fi
      [ -s "$src" ] || { record skipped iwork "$app $s" "no $(basename "$src") (excel/powerpoint step)"; continue; }
      mkdir -p "$OUT/iwork"
      if run iwork bash "$SRC/mac.sh" "$app" "$src" "$OUT/iwork/iwork-$app-$s.pdf"; then
        run iwork PY office.py "${COMMON[@]}" --app "$([ $app = numbers ] && echo excel || echo powerpoint)" \
          --suite "$s" --register-only "$OUT/iwork/iwork-$app-$s.pdf" --tool iwork --variant "$app" \
          --route "$( [ $app = numbers ] && echo 'Apple Numbers export of the .xlsx' || echo 'Apple Keynote export of the .pptx')"
        made_pdf iwork "$OUT/iwork/iwork-$app-$s.pdf" "$app" iwork.log
      else record skipped iwork "$app $s" "application not found or not scriptable: see _logs/iwork.log"; fi
    done
  done
}

step_swiftcharts() {
  [ "$IS_MAC" = 1 ] || { record skipped swiftcharts "Swift Charts" "macOS only"; return; }
  have swiftc || { note_missing swiftcharts "Swift Charts" swiftc; return; }
  local s exe="$BUILD/bin-swift/swiftcharts"
  mkdir -p "$BUILD/bin-swift" "$OUT/swiftcharts"
  run swiftcharts swiftc -O -o "$exe" "$SRC/swiftcharts.swift" -framework SwiftUI -framework Charts \
    || { record failed swiftcharts "swiftcharts.swift" "build failed (macOS 13+): see _logs/swiftcharts.log"; return; }
  for s in sigdigits scatter; do
    suite_on "$s" || continue
    run swiftcharts "$exe" "$BUILD/model/$s" "$OUT/swiftcharts/swiftcharts-imagerenderer-$s.pdf" "$BUILD/work/swift-$s.notdrawn"
    [ -s "$OUT/swiftcharts/swiftcharts-imagerenderer-$s.pdf" ] && python3 "$SRC/util.py" register --out "$OUT" \
      --pdf "$OUT/swiftcharts/swiftcharts-imagerenderer-$s.pdf" --tool swiftcharts --variant imagerenderer \
      --route "Swift Charts PointMark, ImageRenderer into a Core Graphics PDF" --suite "$s" \
      --notdrawn "$BUILD/work/swift-$s.notdrawn" --drawing "points: PointMark symbols (Core Graphics paths)"
    made_pdf swiftcharts "$OUT/swiftcharts/swiftcharts-imagerenderer-$s.pdf" "ImageRenderer" swiftcharts.log
  done
}

step_matlab() {
  have matlab || { note_missing matlab "all routes" matlab; return; }
  local s
  for s in sigdigits scatter; do
    suite_on "$s" || continue
    run matlab PY others.py "${COMMON[@]}" --tool matlab --route all --suite "$s"
    [ -s "$BUILD/work/matlab-all-$s.skip" ] && record failed matlab "$s" "$(head -c 300 "$BUILD/work/matlab-all-$s.skip")"
  done
  local f; for f in "$OUT"/matlab/*.pdf; do [ -e "$f" ] && made_pdf matlab "$f" "MATLAB" matlab.log; done
}

step_octave() {
  # one PDF per graphics toolkit; a page a toolkit cannot draw is listed under not_drawn
  have octave || { note_missing octave "all routes" octave; return; }
  local s
  for s in sigdigits scatter; do
    suite_on "$s" || continue
    run octave PY others.py "${COMMON[@]}" --tool octave --route all --suite "$s"
    [ -s "$BUILD/work/octave-all-$s.skip" ] && record failed octave "$s" "$(head -c 300 "$BUILD/work/octave-all-$s.skip")"
  done
  local f; for f in "$OUT"/octave/*.pdf; do [ -e "$f" ] && made_pdf octave "$f" "GNU Octave" octave.log; done
}

step_spice() {
  have ngspice || { note_missing spice "all routes" ngspice; return; }
  have gs || { note_missing spice "all routes" gs; return; }
  others spice hardcopy
}

step_origin() {
  mkdir -p "$OUT/_external/origin"
  PY others.py "${COMMON[@]}" --tool origin --route script --suite sigdigits >> "$LOGS/origin.log" 2>&1
  record skipped origin "Origin" "Windows only: script in _external/origin"
}

step_fonts() {
  pymod matplotlib || { note_missing fonts "all routes" matplotlib; return; }
  run fonts PY fonts.py "${COMMON[@]}"
  local f; for f in "$OUT"/fonts/*.pdf; do [ -e "$f" ] && made_pdf fonts "$f" "fonts" fonts.log; done
  grep '^SKIP' "$LOGS/fonts.log" 2>/dev/null | while IFS=$'\t' read -r _ what why; do record skipped fonts "$what" "$why"; done
}

step_svg() {
  run svg PY svgconv.py convert --out "$OUT" --build "$BUILD"
  grep -E '^(MADE|SKIP|FAIL)' "$LOGS/svg.log" | while IFS=$'\t' read -r st tool what why; do
    case "$st" in MADE) record made "$tool" "$what" "$why" ;; SKIP) record skipped "$tool" "$what" "$why" ;;
      FAIL) record failed "$tool" "$what" "$why" ;; esac
  done
}

step_post() {
  local inputs=() f
  if [ "$POST_ALL" = 1 ]; then
    while IFS= read -r f; do inputs+=("$f"); done < <(cd "$OUT" && find . -name '*.pdf' \
      -not -path './_*' -not -path './scales/*' | sed 's|^\./||' | sort)
  else
    while IFS= read -r f; do inputs+=("$f"); done < <(cd "$OUT" && find . \( -name '*-sigdigits.pdf' \
      -o -path './fonts/*.pdf' \) -not -path './_*' | sed 's|^\./||' | sort)
  fi
  [ "${#inputs[@]}" -gt 0 ] || { record skipped post "all" "no input PDFs"; return; }
  echo "  ${#inputs[@]} input PDFs"
  post_one() {  # post_one NAME DESC CMD-with-IN-and-OUT
    local name="$1" desc="$2" fn="$3" rel o n=0 bad=0
    for rel in "${inputs[@]}"; do
      o="$OUT/_post/$name/$rel"; mkdir -p "$(dirname "$o")"
      if "$fn" "$OUT/$rel" "$o" >> "$LOGS/post-$name.log" 2>&1 && [ -s "$o" ]; then n=$((n + 1))
      else bad=$((bad + 1)); rm -f "$o"; fi
    done
    if [ "$bad" -gt 0 ]; then desc="$desc; $bad failed (see _logs/post-$name.log)"; fi
    if [ "$n" -gt 0 ]; then record made post "_post/$name/" "$n PDFs, $desc"
    else record failed post "_post/$name/" "$desc"; fi
  }
  gs_pdfwrite() { $TIMEOUT ${TIMEOUT:+600} gs -q -dNOPAUSE -dBATCH -dSAFER -sDEVICE=pdfwrite -dAutoRotatePages=/None -sOutputFile="$2" "$1"; }
  gs_outlines() { $TIMEOUT ${TIMEOUT:+600} gs -q -dNOPAUSE -dBATCH -dSAFER -sDEVICE=pdfwrite -dNoOutputFonts -dAutoRotatePages=/None -sOutputFile="$2" "$1"; }
  gs_ps() { $TIMEOUT ${TIMEOUT:+600} gs -q -dNOPAUSE -dBATCH -dSAFER -sDEVICE=ps2write -sOutputFile="$2.ps" "$1" && \
            gs -q -dNOPAUSE -dBATCH -dSAFER -sDEVICE=pdfwrite -dAutoRotatePages=/None -sOutputFile="$2" "$2.ps"; local r=$?; rm -f "$2.ps"; return $r; }
  cairo_pdf() { $TIMEOUT ${TIMEOUT:+600} pdftocairo -pdf "$1" "$2"; }
  cairo_outlines() {  # pdftocairo to SVG (text as glyph paths), back to PDF by rsvg-convert
    local t; t=$(mktemp -d); local n; n=$(python3 "$SRC/util.py" pages "$1"); local i parts=()
    for i in $(seq 1 "$n"); do
      pdftocairo -svg -f "$i" -l "$i" "$1" "$t/p$i.svg" && rsvg-convert -f pdf -o "$t/p$i.pdf" "$t/p$i.svg" || return 1
      parts+=("$t/p$i.pdf")
    done
    python3 "$SRC/util.py" join "$2" "${parts[@]}"; local r=$?; rm -rf "$t"; return $r; }
  mutool_clean() { mutool clean -gg "$1" "$2"; }
  mutool_convert() { mutool convert -F pdf -o "$2" "$1"; }
  cups_pdf() { bash "$SRC/mac.sh" cups-pdf "$1" "$2"; }
  if have gs; then
    post_one gs-pdfwrite "Ghostscript pdfwrite" gs_pdfwrite
    post_one gs-outlines "Ghostscript pdfwrite -dNoOutputFonts (text as outlines)" gs_outlines
    post_one gs-ps2write "Ghostscript ps2write then pdfwrite" gs_ps
  else note_missing post "Ghostscript routes" gs; fi
  if have pdftocairo; then
    post_one pdftocairo "pdftocairo -pdf (poppler + cairo)" cairo_pdf
    if ! have gs && have rsvg-convert; then
      post_one cairo-outlines "pdftocairo -svg then rsvg-convert (text as outlines)" cairo_outlines
    fi
  else note_missing post "pdftocairo" pdftocairo; fi
  if have mutool; then
    post_one mutool-clean "mutool clean -gg" mutool_clean
    post_one mutool-convert "mutool convert -F pdf (redrawn)" mutool_convert
  else note_missing post "mutool" mutool; fi
  if have lp && have lpstat && lpstat -p 2>/dev/null | grep -qi pdf; then
    post_one cups-pdf "CUPS-PDF print queue" cups_pdf
  elif [ "$IS_MAC" != 1 ]; then note_missing post "CUPS-PDF" "a CUPS-PDF queue (lp)"; fi
  if [ "$IS_MAC" = 1 ]; then
    mac_post() { bash "$SRC/mac.sh" "$MAC_KIND" "$1" "$2"; }
    have cupsfilter && { MAC_KIND=cupsfilter; post_one cupsfilter "macOS print system (cupsfilter)" mac_post; }
    if have swiftc && run post swiftc -O -o "$BUILD/bin-swift/pdfkit_tool" "$SRC/pdfkit_tool.swift" 2>/dev/null; then
      MAC_KIND=pdfkit; post_one pdfkit "PDFKit re-save (as Preview saves)" mac_post
      MAC_KIND=quartz; post_one quartz-reduce "Quartz filter Reduce File Size" mac_post
    else note_missing post "PDFKit, Quartz filter" swiftc; fi
    for MAC_KIND in acrobat illustrator indesign; do
      if bash "$SRC/mac.sh" has "$MAC_KIND"; then post_one "$MAC_KIND" "Adobe $MAC_KIND (AppleScript)" mac_post
      else record skipped post "$MAC_KIND" "application not installed"; fi
    done
  else
    record skipped post "Acrobat, Illustrator, InDesign" "macOS or Windows only: scripts in _external"
  fi
}

step_thresholds() {
  run thresholds PY thresholds.py --out "$OUT/thresholds" --thresholds "$THRESH"
  local n; n=$(ls "$OUT"/thresholds/thr-*.pdf 2>/dev/null | wc -l | tr -d ' ')
  if [ "$n" -gt 0 ]; then record made thresholds "thresholds/" "$n threshold PDFs, thresholds-tests.csv"
  else record failed thresholds "thresholds/" "see _logs/thresholds.log"; fi
}

step_scales() {
  pymod pikepdf || { note_missing scales "all" pikepdf; return; }
  pymod matplotlib || { note_missing scales "all" matplotlib; return; }
  local ncpu
  ncpu=$(getconf _NPROCESSORS_ONLN 2>/dev/null || sysctl -n hw.ncpu 2>/dev/null || echo 1)
  local args=("${COMMON[@]}" --thresholds "$THRESH" --jobs "$ncpu")
  [ -n "$SCALES_PROPS" ] && args+=(--props "$SCALES_PROPS")
  [ -n "$SCALES_LEVELS" ] && args+=(--levels "$SCALES_LEVELS")
  PY scales.py "${args[@]}" --count-only
  run_quiet_long scales PY scales.py "${args[@]}"
  if [ -s "$OUT/scales/scales-index.csv" ]; then
    record made scales "scales/" "$(($(wc -l < "$OUT/scales/scales-index.csv") - 1)) pages; checks in scales/SUMMARY.txt"
  else record failed scales "scales/" "see _logs/scales.log"; fi
}

step_external() {
  bash "$SRC/external.sh" "$OUT/_external" "$BUILD" >> "$LOGS/external.log" 2>&1
  record made external "_external/" "scripts for Excel, PowerPoint, Origin, MATLAB, Acrobat, Illustrator, InDesign"
}

# ---------------------------------------------------------------- run
for step in $STEPS; do
  want "$step" || continue
  echo "== $step"
  fn="step_${step//-/_}"
  "$fn"
done

echo "== meta files"
PY meta.py --out "$OUT" --build "$BUILD" --csv "$CSV" --kinds "$KINDS" > "$LOGS/meta.log" 2>&1
tail -1 "$LOGS/meta.log" | sed 's/^/  /'

# ------------------------------------------------------------ summary
{
  echo "make-test-pdfs.sh summary"
  echo "suites: $SUITES"
  echo
  awk -F'\t' '{ printf "%-8s %-12s %-62s %s\n", toupper($1), $2, $3, $4 }' "$SUMMARY_LINES"
  echo
  for s in made skipped failed; do
    printf '%s: %s\n' "$(echo "$s" | tr a-z A-Z)" "$(awk -F'\t' -v s="$s" '$1 == s' "$SUMMARY_LINES" | wc -l | tr -d ' ')"
  done
  echo
  echo "Tools not available on this computer:"
  grep ' MISSING ' "$OUT/TOOLS.txt" || echo "  (none)"
} > "$OUT/SUMMARY.txt"
M=$(awk -F'\t' '$1 == "made"' "$SUMMARY_LINES" | wc -l | tr -d ' ')
S=$(awk -F'\t' '$1 == "skipped"' "$SUMMARY_LINES" | wc -l | tr -d ' ')
F=$(awk -F'\t' '$1 == "failed"' "$SUMMARY_LINES" | wc -l | tr -d ' ')
echo
echo "Done. $M made, $S skipped, $F failed."
echo "Tools not available: $MISSING (see $OUT/TOOLS.txt)"
echo "Summary: $OUT/SUMMARY.txt"
exit 0
__END_OF_MAKE_TEST_PDFS_SH__

if [ -n "$CONVERT" ]; then
  set -- --convert "$CONVERT"
  [ -n "$CONFIG_OUT" ] && set -- "$@" --config-out "$CONFIG_OUT"
  "$PY" -I "$SRC/analyse.py" "$@"
  exit $?
fi

if [ -n "$MAKER" ]; then
  [ -f "$MAKER" ] || die "no maker $MAKER"
  MAKER_SH=$(cd "$(dirname "$MAKER")" && pwd)/$(basename "$MAKER")
else
  MAKER_SH="$SRC/make-test-pdfs.sh"
fi

# ------------------------------------------------------------ pdfgraph2csv
P2C_KIND=none; P2C_PRODUCERS=0
if [ -z "$P2C" ]; then
  if [ -f "$SCRIPT_DIR/pdfgraph2csv.py" ]; then P2C="$SCRIPT_DIR/pdfgraph2csv.py"
  elif [ -f "$SCRIPT_DIR/pdfgraph2csv/pdfgraph2csv.py" ]; then P2C="$SCRIPT_DIR/pdfgraph2csv/pdfgraph2csv.py"
  elif [ -f "$SCRIPT_DIR/../pdfgraph2csv/pdfgraph2csv.py" ]; then P2C="$SCRIPT_DIR/../pdfgraph2csv/pdfgraph2csv.py"
  elif [ -f "$SCRIPT_DIR/../pdfgraph2csv.py" ]; then P2C="$SCRIPT_DIR/../pdfgraph2csv.py"
  elif have pdfgraph2csv.py; then P2C=$(command -v pdfgraph2csv.py)
  elif have pdfgraph2csv; then P2C=$(command -v pdfgraph2csv)
  else P2C=none
  fi
fi
case "$P2C" in
  none) P2C_KIND=none ;;
  *.py) [ -f "$P2C" ] || die "no $P2C"; P2C=$(cd "$(dirname "$P2C")" && pwd)/$(basename "$P2C"); P2C_KIND=py ;;
  *) P2C_KIND=cmd ;;
esac
p2c() {   # p2c ARGS...: pdfgraph2csv, Python run with -I
  if [ "$P2C_KIND" = py ]; then "$PY" -I "$SRC/run_p2c.py" "$P2C" "$@"
  else $P2C "$@"
  fi
}
P2C_VERSION="none"
if [ "$P2C_KIND" != none ]; then
  if [ "$P2C_KIND" = py ]; then
    P2C_VERSION=$("$PY" -I - "$(dirname "$P2C")" <<'EOF'
import hashlib, os, re, sys
d = sys.argv[1]
v = ""
try:
    v = re.search(r'VERSION = "([^"]+)"', open(os.path.join(d, "pdfpoints", "output", "jsonout.py")).read()).group(1)
except Exception:
    pass
h = hashlib.sha256()
for root, dirs, files in sorted(os.walk(d)):
    dirs[:] = sorted(x for x in dirs if x not in ("tests", "__pycache__", ".git"))
    for f in sorted(files):
        if f.endswith(".py"):
            h.update(open(os.path.join(root, f), "rb").read())
print("%s (sources %s)" % (v or "?", h.hexdigest()[:12]))
EOF
)
  else
    P2C_VERSION=$($P2C --version 2>/dev/null | head -n 1); [ -n "$P2C_VERSION" ] || P2C_VERSION="unknown"
  fi
  if ! p2c --help 2>/dev/null | grep -q -- "--habits"; then
    log "warning: $P2C has no --habits mode: pdfgraph2csv results are left out"
    P2C_KIND=none; P2C_VERSION="none"
  fi
  P2C_PRODUCERS=0
  p2c --help 2>/dev/null | grep -q -- "--producers" && P2C_PRODUCERS=1
fi
if [ "$P2C_KIND" = none ]; then
  log "warning: pdfgraph2csv not found or not usable (see --pdfgraph2csv): no comparison with it, no"
  log "  guess_weights and no loop check in the configuration; pdfgraph2csv_version is written as null"
fi

# ------------------------------------------------------------- environment
os_name() {
  if [ "$(uname -s)" = Darwin ]; then
    echo "macOS $(sw_vers -productVersion 2>/dev/null) ($(uname -m))"
  elif [ -r /etc/os-release ]; then
    ( . /etc/os-release; echo "${PRETTY_NAME:-Linux} ($(uname -r), $(uname -m))" )
  else
    echo "$(uname -s) $(uname -r) ($(uname -m))"
  fi
}
first_line() { "$@" 2>&1 | grep -v '^[[:space:]]*$' | head -n 1; }
pyver() { "$PY" -c "import $1 as m; print('$1 ' + getattr(m, '__version__', '?'))" 2>/dev/null; }
tool_versions() {   # step<TAB>version
  printf 'matplotlib\t%s\n' "$(pyver matplotlib)"
  printf 'seaborn\t%s; %s\n' "$(pyver seaborn)" "$(pyver matplotlib)"
  printf 'reportlab\t%s\n' "$(pyver reportlab)"
  have pdflatex && printf 'pgfplots\t%s; pgfplots %s\n' "$(first_line pdflatex --version)" \
    "$(sed -n 's/.*\\def\\pgfplotsversion{\([^}]*\)}.*/\1/p' "$(kpsewhich pgfplots.revision.tex 2>/dev/null)" 2>/dev/null | head -n 1)"
  local so=""
  have soffice && so=$(first_line soffice --version)
  [ -n "$so" ] && printf 'excel\topenpyxl %s; %s\n' "$("$PY" -c 'import openpyxl;print(openpyxl.__version__)' 2>/dev/null)" "$so"
  [ -n "$so" ] && printf 'powerpoint\tpython-pptx %s; %s\n' "$("$PY" -c 'import pptx;print(pptx.__version__)' 2>/dev/null)" "$so"
  [ -n "$so" ] && printf 'libreoffice\t%s\n' "$so"
  local svg="" c
  have rsvg-convert && svg="$svg$(first_line rsvg-convert --version); "
  have wkhtmltopdf && svg="$svg$(first_line wkhtmltopdf --version); "
  for c in google-chrome chromium chromium-browser; do have "$c" && { svg="$svg$(first_line "$c" --version); "; break; }; done
  have inkscape && svg="$svg$(first_line inkscape --version); "
  printf 'raw-svg\t%s\n' "$svg"
  printf 'svg\t%s\n' "$svg"
  have Rscript && printf 'ggplot2\t%s\n' "$(first_line Rscript -e 'cat(R.version.string, "ggplot2", as.character(packageVersion("ggplot2")))')"
  have Rscript && printf 'base-r\t%s\n' "$(first_line Rscript -e 'cat(R.version.string)')"
  have gnuplot && printf 'gnuplot\t%s\n' "$(first_line gnuplot --version)"
  have mpost && printf 'metapost\t%s\n' "$(first_line mpost --version)"
  have octave && printf 'octave\t%s\n' "$(first_line octave --version)"
  have ngspice && printf 'spice\t%s\n' "$(first_line ngspice --version)"
  pymod plotly && printf 'plotly\t%s\n' "$(pyver plotly)"
  pymod bokeh && printf 'bokeh\t%s\n' "$(pyver bokeh)"
  have pdftocairo && printf 'post:pdftocairo\t%s\n' "$(first_line pdftocairo -v)"
  have qpdf && printf 'post:qpdf\t%s\n' "$(first_line qpdf --version)"
  have gs && printf 'post:ghostscript\tghostscript %s\n' "$(gs --version 2>/dev/null)"
  have mutool && printf 'post:mutool\t%s\n' "$(first_line mutool -v)"
  printf 'post:pikepdf\t%s\n' "$(pyver pikepdf)"
  return 0
}

write_env() {
  local host_hash
  host_hash=$( (hostname 2>/dev/null || uname -n) | "$PY" -c 'import hashlib,sys; print(hashlib.sha256(sys.stdin.read().strip().encode()).hexdigest()[:10])')
  tool_versions > "$OUT/_build/versions.tsv"
  "$PY" - "$OUT" "$(os_name)" "$host_hash" "$P2C" "$P2C_VERSION" <<'EOF'
import json, os, sys, datetime, platform
out, osn, hh, p2c, p2cv = sys.argv[1:6]
tv = {}
for line in open(os.path.join(out, "_build", "versions.tsv"), encoding="utf-8", errors="replace"):
    k, _, v = line.rstrip("\n").partition("\t")
    tv[k] = v.strip().rstrip(";").strip()
env = {"os": osn, "machine": platform.machine(), "machine_id": "%s/%s" % (osn.split(" (")[0], hh),
       "python": platform.python_version(),
       "date": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d"),
       "pdfgraph2csv": p2c, "pdfgraph2csv_version": p2cv, "tool_versions": tv}
json.dump(env, open(os.path.join(out, "env.json"), "w"), indent=1, sort_keys=True)
EOF
}

# --------------------------------------------------------------- making
make_probes() {
  "$PY" -I "$SRC/probes.py" "$OUT/probes" | tee -a "$LOGS/run.log" >&2
}

maker_only() {   # the maker steps wanted, comma separated
  local s list=""
  for s in $MAKER_STEPS; do
    if wanted "$s"; then list="$list,$s"; fi
  done
  # (the SVG producers need the svg step to become PDFs)
  case "$list" in *matplotlib*|*raw-svg*|*reportlab*|*ggplot2*|*base-r*|*gnuplot*|*plotly*|*bokeh*|*vega*)
    case ",$SKIP," in *,svg,*) ;; *) case "$list" in *,svg*) ;; *) list="$list,svg" ;; esac ;; esac ;;
  esac
  echo "${list#,}"
}

run_maker() {   # run_maker CSV OUTDIR [PALETTE]: PALETTE default draws in each tool's own colours
  local only pal="${3:-tab10}" b
  only=$(maker_only)
  [ -n "$only" ] || return 0
  b=$(basename "$2")
  log "== make-test-pdfs.sh ($only) on $(basename "$1"), palette $pal"
  if [ "$pal" = default ]; then
    TP_PALETTE=default run_limited $((TIMEOUT * 8)) bash "$MAKER_SH" -c "$1" -o "$2" --suites sigdigits --no-thresholds \
      --no-scales --no-post --timeout "$TIMEOUT" --only "$only" > "$LOGS/maker-$b.log" 2>&1
  else
    run_limited $((TIMEOUT * 8)) bash "$MAKER_SH" -c "$1" -o "$2" --suites sigdigits --no-thresholds \
      --no-scales --no-post --timeout "$TIMEOUT" --only "$only" > "$LOGS/maker-$b.log" 2>&1
  fi
  local rc=$?
  # (what each maker step made, skipped or failed, kept after the PDFs are
  # removed: the configuration lists the routes not measured, with why)
  [ -f "$2/_build/summary.lines" ] && cp "$2/_build/summary.lines" "$LOGS/maker-$b.summary.tsv"
  [ -f "$2/TOOLS.txt" ] && cp "$2/TOOLS.txt" "$LOGS/maker-$b.tools.txt"
  rm -rf "$LOGS/maker-$b-logs"; [ -d "$2/_logs" ] && cp -r "$2/_logs" "$LOGS/maker-$b-logs"
  grep -E '^  (made|skipped|failed|FAILED)' "$LOGS/maker-$b.log" | sed 's/^/  /' >> "$LOGS/run.log"
  grep -cE '^  made' "$LOGS/maker-$b.log" | sed 's/^/  PDFs made: /' >&2
  grep -E '^  skipped' "$LOGS/maker-$b.log" | sed 's/^/  /' >&2
  [ $rc = 0 ] || log "  make-test-pdfs.sh ended with status $rc (see logs/maker-$b.log)"
  return 0
}

make_own() {
  mkdir -p "$OUT/extra"
  if wanted direct; then
    log "== direct writer"
    "$PY" -I "$SRC/variants.py" direct "$OUT/extra" "$OUT/probes/truth.json" >> "$LOGS/run.log" 2>&1 \
      || log "  failed direct (see logs/run.log)"
  fi
  if wanted mpl-scale; then
    if pymod matplotlib; then
      log "== matplotlib at figure scales 0.5, 1, 2"
      run_limited "$TIMEOUT" "$PY" -I "$SRC/variants.py" mplscale "$OUT/extra" "$OUT/probes/truth.json" \
        >> "$LOGS/run.log" 2>&1 || log "  failed mpl-scale (see logs/run.log)"
    else
      log "  skipped mpl-scale (matplotlib missing)"
    fi
  fi
}

originals() {   # the probe PDFs made: path relative to OUT
  ( cd "$OUT" && { ls made/*/*-sigdigits.pdf made-nan/*/*-sigdigits.pdf made-kinds/*/*-sigdigits.pdf made-ticks/*/*-sigdigits.pdf \
                      made-default/*/*-sigdigits.pdf extra/*.pdf 2>/dev/null || true; } ) \
    | grep -v '^made[^/]*/fonts/' | sort
}

side() {   # side OUT.side.json PARENT_PATH HOW
  printf '{"parent_path": "%s", "how": "%s"}\n' "$2" "$3" > "$1"
}

post_process() {
  log "== post-processing"
  mkdir -p "$OUT/post"
  local rel src base n=0
  for rel in $(originals | grep -Ev "^made-default/|^made-ticks/|-probes-ticks"); do   # (the default-palette copies: the same drawing; the tick probes: axes only)
    src="$OUT/$rel"; base=$(echo "${rel%.pdf}" | tr '/' '_')
    if have pdftocairo; then
      run_limited "$TIMEOUT" pdftocairo -pdf "$src" "$OUT/post/$base~pdftocairo.pdf" 2>>"$LOGS/post.log" \
        && side "$OUT/post/$base~pdftocairo.side.json" "$rel" pdftocairo && n=$((n + 1))
    fi
    if have qpdf; then
      run_limited "$TIMEOUT" qpdf --qdf --object-streams=disable --deterministic-id "$src" "$OUT/post/$base~qpdf.pdf" \
        2>>"$LOGS/post.log"; [ -s "$OUT/post/$base~qpdf.pdf" ] \
        && side "$OUT/post/$base~qpdf.side.json" "$rel" qpdf && n=$((n + 1))
    fi
    if have gs; then
      run_limited "$TIMEOUT" gs -q -dNOPAUSE -dBATCH -dSAFER -sDEVICE=pdfwrite -sOutputFile="$OUT/post/$base~ghostscript.pdf" \
        "$src" 2>>"$LOGS/post.log" && side "$OUT/post/$base~ghostscript.side.json" "$rel" ghostscript && n=$((n + 1))
    fi
    if have mutool; then
      run_limited "$TIMEOUT" mutool clean -gg "$src" "$OUT/post/$base~mutool.pdf" 2>>"$LOGS/post.log" \
        && side "$OUT/post/$base~mutool.side.json" "$rel" mutool && n=$((n + 1))
    fi
    "$PY" -I - "$src" "$OUT/post/$base~pikepdf.pdf" <<'EOF' 2>>"$LOGS/post.log" && side "$OUT/post/$base~pikepdf.side.json" "$rel" pikepdf && n=$((n + 1))
import sys, pikepdf
with pikepdf.open(sys.argv[1]) as p:
    p.save(sys.argv[2], object_stream_mode=pikepdf.ObjectStreamMode.generate, compress_streams=True,
           recompress_flate=True, deterministic_id=True)
EOF
  done
  for p in pdftocairo qpdf gs mutool; do have "$p" || log "  skipped post $p (missing)"; done
  log "  post-processed PDFs: $n"
}

embed() {
  log "== embedding"
  mkdir -p "$OUT/embed" "$OUT/_build/tex"
  local rel src base n=0 pages i
  for rel in $(originals | grep -Ev "^made-default/|^made-ticks/|-probes-ticks"); do   # (the default-palette copies: the same drawing; the tick probes: axes only)
    src="$OUT/$rel"; base=$(echo "${rel%.pdf}" | tr '/' '_')
    "$PY" -I "$SRC/variants.py" overlay "$src" "$OUT/embed/$base~overlay.pdf" 2>>"$LOGS/embed.log" \
      && side "$OUT/embed/$base~overlay.side.json" "$rel" overlay && n=$((n + 1))
    if have pdflatex; then
      # (pages, and a paper 0.8 times the first page plus a margin: every
      # page placed whole on its own page)
      set -- $("$PY" -I -c 'import sys,pikepdf
p = pikepdf.open(sys.argv[1]); b = [float(v) for v in p.pages[0].MediaBox]
print(len(p.pages), 0.8 * (b[2] - b[0]) + 72, 0.8 * (b[3] - b[1]) + 72)' "$src" 2>/dev/null || echo 0 0 0)
      pages=$1
      cp "$src" "$OUT/_build/tex/in.pdf"
      {
        echo "\\documentclass{article}\\usepackage[paperwidth=$2bp,paperheight=$3bp,margin=30bp]{geometry}"
        echo '\usepackage{graphicx}\pagestyle{empty}\pdfinfoomitdate=1\pdftrailerid{}\pdfsuppressptexinfo=-1'
        echo '\begin{document}\centering'
        i=1
        while [ "$i" -le "$pages" ]; do
          echo "\\includegraphics[page=$i,scale=0.8]{in.pdf}\\newpage"; i=$((i + 1))
        done
        echo '\end{document}'
      } > "$OUT/_build/tex/embed.tex"
      if ( cd "$OUT/_build/tex" && run_limited "$TIMEOUT" pdflatex -interaction=nonstopmode -halt-on-error embed.tex ) \
           >> "$LOGS/embed.log" 2>&1; then
        mv "$OUT/_build/tex/embed.pdf" "$OUT/embed/$base~pdflatex.pdf"
        side "$OUT/embed/$base~pdflatex.side.json" "$rel" pdflatex; n=$((n + 1))
      fi
    fi
  done
  have pdflatex || log "  skipped embed pdflatex (missing)"
  log "  embedded PDFs: $n"
}

# ------------------------------------------------------------- measuring
measure_all() {   # measure_all [P2C_DIR PRODUCERS JOBS_FILTER]: the measurements, and pdfgraph2csv into P2C_DIR
  local p2cdir="${1:-p2c}" prod="${2:-none}" filter="${3:-all}"
  mkdir -p "$OUT/$p2cdir"
  # (one job a line: KEY<TAB>PATH; the loop check reads only the main
  # probe set's originals in tab10)
  if [ "$filter" = all ]; then
    log "== measuring ($JOBS at a time)"
    tail -n +2 "$OUT/catalog.tsv" | cut -f1,2 > "$OUT/_build/jobs.tsv"
  else
    log "== pdfgraph2csv with the configuration just written ($JOBS at a time)"
    tail -n +2 "$OUT/catalog.tsv" | awk -F'\t' '$3 == "probes" && $7 == "original" && ($13 == "" || $13 == "tab10")' \
      | cut -f1,2 > "$OUT/_build/jobs.tsv"
  fi
  cat > "$OUT/_build/job.sh" <<'EOF'
#!/usr/bin/env bash
# job.sh OUT KEY PATH: the independent measurement and pdfgraph2csv's habit record of one PDF
OUT="$1"; KEY="$2"; REL="$3"
. "$OUT/_build/job.env"
pdf="$OUT/$REL"
if [ "$P2C_DIR" = p2c ] && [ ! -s "$OUT/measure/$KEY.json" ] && [ -s "$pdf" ]; then
  run_limited "$TIMEOUT" "$PY" -I "$SRC/extract.py" "$pdf" "$OUT/measure/$KEY.json" 2>"$OUT/measure/$KEY.err" \
    || { echo "measure failed: $KEY" >&2; rm -f "$OUT/measure/$KEY.json"; }
fi
if [ "$P2C_KIND" != none ] && [ ! -s "$OUT/$P2C_DIR/$KEY.status" ] && [ -s "$pdf" ]; then
  # (timeout runs programs, not shell functions: the command itself)
  if [ "$P2C_KIND" = py ]; then set -- "$PY" -I "$SRC/run_p2c.py" "$P2C"; else set -- $P2C; fi
  # (--producers none: pdfgraph2csv as it reads a file of an unknown
  # producer; the loop check gives it the configuration just written)
  [ "$P2C_PRODUCERS" = 1 ] && set -- "$@" --producers "$P2C_PROD"
  run_limited "$TIMEOUT" "$@" --habits "$OUT/$P2C_DIR/$KEY.habits.json" -o "$OUT/$P2C_DIR/$KEY.csv" "$pdf" \
    2>"$OUT/$P2C_DIR/$KEY.err"
  rc=$?
  case $rc in 0) st=ok ;; 124|142) st="timed out" ;; *) st="exit $rc" ;; esac
  echo "$st" > "$OUT/$P2C_DIR/$KEY.status"
  printf '%s\t%s\n' "$P2C_VERSION" "$P2C_PROD" > "$OUT/$P2C_DIR/$KEY.version"
fi
EOF
  {
    echo "PY='$PY'; SRC='$SRC'; TIMEOUT='$TIMEOUT'; P2C='$P2C'; P2C_KIND='$P2C_KIND'"
    echo "P2C_PRODUCERS='$P2C_PRODUCERS'; P2C_DIR='$p2cdir'; P2C_PROD='$prod'; P2C_VERSION='$P2C_VERSION'"
    declare -f have run_limited
  } > "$OUT/_build/job.env"
  tr '\t' '\n' < "$OUT/_build/jobs.tsv" | xargs -n 2 -P "$JOBS" bash "$OUT/_build/job.sh" "$OUT" 2>>"$LOGS/measure.log"
  [ "$filter" = all ] && log "  measured $(ls "$OUT/measure"/*.json 2>/dev/null | wc -l | tr -d ' ') PDFs"
  return 0
}

stale_p2c() {   # --analyse: pdfgraph2csv results of another version (or all, with --rerun-pdfgraph2csv) run again
  local f key rel v n=0 kept=0 m=0 ev
  ev=$(sed -n 's/^EXTRACTOR_VERSION = \([0-9]*\).*/\1/p' "$SRC/extract.py")
  # (measurements by an older extractor, whose PDF is kept: measured again)
  while IFS=$'\t' read -r key rel _; do
    f="$OUT/measure/$key.json"
    if [ -s "$f" ] && [ -s "$OUT/$rel" ] && ! grep -q "\"extractor_version\":$ev," "$f"; then rm -f "$f"; m=$((m + 1)); fi
  done < <(tail -n +2 "$OUT/catalog.tsv")
  [ "$m" -gt 0 ] && log "  $m PDFs measured again (older extractor)"
  [ "$P2C_KIND" != none ] || return 0
  : > "$OUT/p2c/_stale.tsv"
  while IFS=$'\t' read -r key rel _; do
    f="$OUT/p2c/$key.version"
    v=""; [ -f "$f" ] && v=$(cut -f1 "$f")
    if [ "$RERUN_P2C" = 1 ] || [ "$v" != "$P2C_VERSION" ]; then
      if [ -s "$OUT/$rel" ]; then
        rm -f "$OUT/p2c/$key.status" "$OUT/p2c/$key.habits.json" "$OUT/p2c/$key.csv" "$f"; n=$((n + 1))
      elif [ -f "$OUT/p2c/$key.status" ]; then
        printf '%s\t%s\n' "$key" "${v:-unknown}" >> "$OUT/p2c/_stale.tsv"; kept=$((kept + 1))
      fi
    fi
  done < <(tail -n +2 "$OUT/catalog.tsv")
  [ "$n" -gt 0 ] && log "  pdfgraph2csv run again on $n PDFs (version $P2C_VERSION)"
  [ "$kept" -gt 0 ] && log "  warning: $kept pdfgraph2csv results are of another version and their PDFs are gone (kept, marked stale in the report)"
  return 0
}

# ------------------------------------------------------------------- run
if [ -z "$ANALYSE" ]; then
  : > "$LOGS/run.log"
  write_env
  make_probes
  rm -rf "$OUT/made" "$OUT/made-nan" "$OUT/made-kinds" "$OUT/made-ticks" "$OUT/made-default" "$OUT/extra" "$OUT/post" \
    "$OUT/embed" "$OUT/measure" "$OUT/p2c" "$OUT/p2c-loop"
  rm -f "$LOGS"/maker-*.summary.tsv "$LOGS"/maker-*.tools.txt
  mkdir -p "$OUT/measure" "$OUT/p2c"
  run_maker "$OUT/probes/probes.csv" "$OUT/made"
  [ "$NO_NAN" = 1 ] || run_maker "$OUT/probes/probes-nan.csv" "$OUT/made-nan"
  [ "$NO_KINDS" = 1 ] || run_maker "$OUT/probes/probes-kinds.csv" "$OUT/made-kinds"
  [ "$NO_TICKS" = 1 ] || run_maker "$OUT/probes/probes-ticks.csv" "$OUT/made-ticks"
  case ",$PALETTES," in *,default,*) run_maker "$OUT/probes/probes.csv" "$OUT/made-default" default ;; esac
  make_own
  [ "$POST" = 1 ] && post_process
  [ "$EMBED" = 1 ] && embed
else
  log "== analysing $OUT"
  [ -f "$OUT/probes/truth.json" ] && grep -q probes-ticks "$OUT/probes/truth.json" || make_probes
  [ -f "$OUT/env.json" ] || write_env
fi
"$PY" -I "$SRC/variants.py" catalog "$OUT" | tee -a "$LOGS/run.log" >&2
[ -n "$ANALYSE" ] && stale_p2c
measure_all p2c none all
log "== analysis"
CFG_PATH="${CONFIG_OUT:-${MERGE:-$OUT/pdf-habits.json}}"
set -- "$OUT" --p2c-version "$P2C_VERSION"
[ -n "$FORMAT" ] && set -- "$@" --format "$FORMAT"
[ -n "$CONFIG_OUT" ] && set -- "$@" --config-out "$CONFIG_OUT"
[ -n "$MERGE" ] && set -- "$@" --merge "$MERGE"
"$PY" -I "$SRC/analyse.py" "$@"
rc=$?
# the loop check: pdfgraph2csv again, with the configuration just written
if [ "$rc" = 0 ] && [ "$NO_LOOP" = 0 ] && [ "$P2C_KIND" != none ] && [ "$P2C_PRODUCERS" = 1 ] && [ -s "$CFG_PATH" ]; then
  rm -rf "$OUT/p2c-loop"
  measure_all p2c-loop "$CFG_PATH" loop
  "$PY" -I "$SRC/analyse.py" "$OUT" --loop p2c-loop --config-path "$CFG_PATH" --quiet || log "  loop check failed"
elif [ "$NO_LOOP" = 0 ] && [ "$P2C_KIND" != none ] && [ "$P2C_PRODUCERS" = 0 ]; then
  log "  no loop check: $P2C has no --producers option"
fi
# (the probe PDFs kept when the analysis failed: --analyse DIR runs it again)
if [ "$KEEP" = 0 ] && [ -z "$ANALYSE" ] && [ "$rc" = 0 ]; then
  rm -rf "$OUT/made" "$OUT/made-nan" "$OUT/made-kinds" "$OUT/made-ticks" "$OUT/made-default" "$OUT/extra"/*.pdf \
    "$OUT/post"/*.pdf "$OUT/embed"/*.pdf "$OUT/_build/tex"
fi
exit $rc
