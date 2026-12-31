#!/usr/bin/env bash
#
# Regression tests for pdfgraph2csv.py.
#
# Every case (listed in tests/cases.txt, then the cases written as functions
# at the end of this file) runs pdfgraph2csv.py, as a
# separate process exactly as a user would, on a PDF in tests/data and
# checks what it does:
#
#   * the CSV files it writes, one per graph (INPUT_PAGE_GRAPH.csv), each
#     against its expected CSV in tests/data (REFERENCE_PAGE_GRAPH.csv,
#     REFERENCE the --expect name less .csv): the same files, and in each
#     the same number of rows in the same order, text columns (page, graph,
#     symbol, colour, ...) identical, numeric columns equal within a
#     tolerance (rows are in increasing x within a graph, so rows a few
#     lines apart whose values all agree within the tolerance may be in
#     either order); an expected CSV over 500 KB is kept gzipped
#     (REFERENCE_PAGE_GRAPH.csv.gz, written with gzip -n: the same bytes
#     for the same rows) and compared whole;
#   * or, for outputs too big to keep, the number of points per
#     "graph symbol";
#   * or, for a case without expected output, that no CSV file at all is
#     written;
#   * that nothing is written to stdout;
#   * its exit status and the messages it must write to stderr;
#   * with -o, that the output file (every graph's CSV one after another,
#     split into the graphs' CSVs to be compared) is created only when
#     there are points;
#   * with --meta, the per-graph meta file (written with -meta) against an
#     expected CSV, or that none is created;
#   * for a case with an expected CSV or meta file, the record of why each
#     graph exists (PDFPOINTS_WHY: per graph, the graph steps that made it
#     and the axis detectors that made its axes) against tests/data/
#     <expected file's stem>.why (<stem>.<pdf stem>.why when they differ):
#     a change there, shown after any difference in the points, names the
#     step behind it.  --update writes these records too.  When the points
#     and meta file are as expected and only the record changed, the new
#     record is accepted: written over the old one, the case passing as
#     "why" with the change shown, and listed in tests/.why-accepted
#     (--strict-why fails such a case instead).
#
# Usage
#   tests/run_tests.sh               run all cases
#   tests/run_tests.sh -v            one line per case (with its run time)
#   tests/run_tests.sh -k rofpc      only cases whose name contains "rofpc"
#   tests/run_tests.sh -j 4          run 4 cases at a time (default: one per
#                                    processor; -j 1 runs them one by one)
#   tests/run_tests.sh --update      regenerate the expected CSVs from the
#                                    current program (after an intended
#                                    change; review the differences)
#   tests/run_tests.sh --quick       only the cases that took under 5 s when
#                                    last run (tests/.times; untimed cases
#                                    included): a few minutes for most of
#                                    the suite, the slow cases left for a
#                                    full run before delivery
#   tests/run_tests.sh --no-cache    draw every page afresh (by default drawn
#                                    pages are kept in tests/.cache and read
#                                    back while the drawing code is unchanged:
#                                    pdfpoints/read/page_cache.py; cases with
#                                    a time or memory limit never use it;
#                                    compressed, and kept under
#                                    PDFPOINTS_PAGE_CACHE_MB megabytes,
#                                    default 300, the least recently used
#                                    pages going first), and read its text
#                                    and graphs afresh (by default kept in
#                                    tests/.stage-cache while the code of
#                                    those stages is the same: pdfpoints/
#                                    stages/stage_cache.py; under
#                                    PDFPOINTS_STAGE_CACHE_MB, default 500)
#   tests/run_tests.sh --no-server   start Python afresh for each run of the
#                                    program (by default the runs are forks
#                                    of one server that has imported pdfminer,
#                                    pikepdf and fontTools: tests/
#                                    forkserver.py; not for $PDFGRAPH2CSV, nor
#                                    for cases with a time or memory limit)
#   tests/run_tests.sh --strict-why  fail a case whose record of why each
#                                    graph exists changed, its points the
#                                    same (by default the record is accepted)
#   tests/run_tests.sh --take-why DIR  copy the records a run in another
#                                    checkout DIR accepted (DIR/tests/
#                                    .why-accepted) into this one, then stop
#   tests/run_tests.sh --failed      only the cases that failed when last run
#                                    (tests/.failed); the longest cases start
#                                    first, by their times last run
#                                    (tests/.times)
#   tests/run_tests.sh --generate    first re-create the synthetic test PDFs
#                                    with the Python generators, then run
#                                    the cases
#   tests/run_tests.sh --light       only the cases that took under 20 s
#                                    when last run (untimed ones included):
#                                    the 26 heavy cases, a few percent of
#                                    the cases and most of the time, left
#                                    for --heavy and a full run before a
#                                    commit
#   tests/run_tests.sh --heavy       only the cases that took 20 s or more
#   tests/run_tests.sh --failfast    stop at the first failure: the cases
#                                    running finish, the rest are not
#                                    started (reported as not run); the
#                                    likeliest to fail start first (below),
#                                    the shortest first within each tier
#   tests/run_tests.sh --index       also record, for each case run, which
#                                    functions of pdfpoints ran and which
#                                    decided something (returned something
#                                    not None, False, 0 or empty):
#                                    tests/.index.json (devtools/calls.py,
#                                    tests/case_index.py); the cases do not
#                                    share runs of the program meanwhile.
#                                    Rebuild it now and then: a full run
#                                    with --index
#   tests/run_tests.sh --changed     only the cases a change can touch: those
#                                    where a function changed since the last
#                                    commit (--since REV: since REV) ran, by
#                                    the index; those where it decided
#                                    something first.  Cases the index does
#                                    not know are run too; a change to the
#                                    program's script, or no index, runs all
#
#   tests/run_tests.sh --budget 240  the cases a change can touch (as
#                                    --changed), the best 240 seconds of
#                                    them a processor: the cases where the
#                                    changed functions decide something, few
#                                    of each kind, those that have broken
#                                    before (tests/fragile.txt) first.  After
#                                    each fix; the whole suite once, before
#                                    the commit (tests/check.sh does both)
#
#   tests/run_tests.sh --since REV --and-failed   those, and the cases that
#                                    failed when last run
#
# A case that fails only on its time limit, other cases running beside it,
# is run once more alone at the end.
#
# Whatever is selected, the likeliest to fail start first: the cases that
# failed when last run (tests/.failed), then those where a changed function
# decided something, then those where one ran, then the rest (each tier
# longest first, or shortest first with --failfast).
#
# Cases run in parallel, through xargs -P: the script first lists the
# selected cases (by number), then xargs runs this script once per case
# (--run-case N, each in its own temporary directory, its report written to
# a file), and the reports are printed in the cases' order as they finish.
#
# The test PDFs that were made by program are re-created by these Python
# scripts in tests/ (they write into tests/data):
#   make_line_plus_pdf.py    synthetic-line-plus.pdf, synthetic-rotated-*.pdf
#   make_date_axis_pdf.py    synthetic-date-axis.pdf and its reference CSV
#   make_runon_labels_pdf.py synthetic-runon-labels.pdf
#   make_square_chains_pdf.py synthetic-square-chains.pdf
#   make_random_symbols_pdf.py  random-<symbol>.pdf: 1000 uniform random
#                            points drawn with each kind of marker, and
#                            their true values
#   make_synthetic_pdfs.py   mpl-*.pdf (needs matplotlib)
#   make_tick_label_pdfs.py  mpl-tick-*, mpl-log2, mpl-loge, mpl-steps,
#                            mpl-hist-step, mpl-kaplan-meier, mpl-rug,
#                            mpl-forest, mpl-violin-*, mpl-polar-bars and
#                            their true values (needs matplotlib and numpy)
#   make_chart_kinds_pdfs.py mpl-scale-*, mpl-band*, mpl-hexbin, mpl-polar,
#                            mpl-radar*, mpl-ternary, mpl-varwidth,
#                            mpl-marimekko, mpl-parallel, mpl-slope,
#                            mpl-dumbbell*, mpl-ridgeline*, mpl-slope-lines,
#                            mpl-varwidth-horizontal
#                            and their true values, mpl-rasterised
#                            (needs matplotlib and numpy)
#   make_func_scale_pdfs.py  mpl-scale-asinh, -pseudolog, -asn, -atanh,
#                            -boxcox, -modulus, -yj, -log1p and their true
#                            values (needs matplotlib and numpy)
#   make_combination_pdfs.py mpl-combo-* (features combined: a broken axis
#                            over a log scale, an inset, outlined slanted
#                            labels, a shared grid with turned labels,
#                            facets with broken axes, slanted log labels,
#                            twin linear/log scales, a facet_wrap on a log
#                            scale, bars on a log scale, insets in a grid)
#                            and their true values (needs matplotlib)
# All but the last four need only the standard library.  make_digit_templates.py
# prints the digit templates embedded in pdfpoints/normalise/outlined_text/digits.py (needs
# Pillow and the Liberation and DejaVu fonts).
#
# The Python interpreter is taken from $PYTHON (default python3).  To test
# another build of the program, set $PDFGRAPH2CSV to its path; it is run
# instead of pdfgraph2csv.py.  Needs only bash (3.2 or later) and the
# standard tools awk, grep, sort, diff, cmp, xargs.
# Exit status is 0 when every case passes, 1 otherwise.
#
# A case is one block of tests/cases.txt (format: its header), run as one
# call of t, each key an option (key X: --key X; args: -- and the words):
#
#   t 'name' --pdf FILE [options] [-- program arguments]
#
#   --expect CSV     the reference: the CSV files the program must
#                    reproduce are tests/data/NAME_PAGE_GRAPH.csv, NAME
#                    being CSV less .csv (one per graph, as the program
#                    names its files)
#   --tol N          largest absolute difference allowed in numeric columns
#                    (default 1e-6)
#   --cols a,b,...   compare only these columns (default: all columns of CSV)
#   --keep           a hand-made reference: never overwritten by --update
#   --exit N         the exit status the program must give (default 0)
#   --stderr TEXT    a message stderr must contain (may be repeated)
#   --no-stderr TEXT a message stderr must not contain (may be repeated)
#   --out FILE       write the CSV with -o to a temporary FILE (which must
#                    not be created when no points are found), instead of
#                    a file per graph
#   --counts 'graph symbol=N|...'
#                    number of points per graph and symbol (instead of CSV)
#   --meta CSV       also write the meta file (-meta) and compare it with
#                    CSV; "--meta -": no meta file may be created
#   --max-time N     the program must finish within N seconds (not checked
#                    when PDFPOINTS_CHECK_MODEL or PDFPOINTS_TYPEGUARD is set)
#   --max-memory MB  the program may use at most MB megabytes of address
#                    space (ulimit -v; checked only where ulimit can set it)
#
# Without --expect or --counts the program must write no CSV file.

HERE=$(cd "$(dirname "$0")" && pwd)
DATA=$HERE/data
PROGRAM=$(cd "$HERE/.." && pwd)/pdfgraph2csv.py
PYTHON=${PYTHON:-python3}
MAX_REPORTED=10                      # differences listed per failing case
GZIP_BYTES=500000                    # an expected CSV over 500 KB is kept gzipped (NAME.csv.gz)
TIME_LIMIT=600                       # seconds per run (when timeout exists)

verbose=0
update=0
generate=0
filter=
only_failed=0
quick=0
use_cache=1
use_server=1                          # --no-server: each run starts Python afresh
server_pid=
strict_why=0                          # --strict-why: a changed record fails its case
take_why=                             # --take-why DIR: copy DIR's accepted records here
light=0
heavy=0
failfast=0
index=0
changed=0
budget=0
and_failed=0
since=HEAD
QUICK_LIMIT=5                         # --quick: cases under 5 s when last run
HEAVY_LIMIT=20                        # --light / --heavy: cases under / of 20 s or more
jobs=
run_case=                            # (internal) run only case number N
while [ $# -gt 0 ]; do
    case $1 in
        -v|--verbose) verbose=1 ;;
        -k) shift; filter=$1 ;;
        -j|--jobs) shift; jobs=$1 ;;
        --update) update=1 ;;
        --generate) generate=1 ;;
        --failed) only_failed=1 ;;
        --quick) quick=1 ;;
        --no-cache) use_cache=0 ;;
        --no-server) use_server=0 ;;
        --light) light=1 ;;
        --heavy) heavy=1 ;;
        --failfast) failfast=1 ;;
        --index) index=1 ;;
        --changed) changed=1 ;;
        --since) shift; since=$1; changed=1 ;;
        --and-failed) and_failed=1 ;;
        --budget) shift; budget=$1; changed=1 ;;
        --run-case) shift; run_case=$1 ;;
        --strict-why) strict_why=1 ;;
        --take-why) shift; take_why=$1 ;;
        -h|--help) sed -n '2,/^$/s/^# \{0,1\}//p' "$0"; exit 0 ;;
        *) echo "usage: $0 [-v] [-k TEXT] [-j N] [--quick] [--light] [--heavy] [--failed] [--changed] [--since REV] [--budget SECONDS] [--and-failed] [--failfast] [--index] [--no-cache] [--no-server] [--strict-why] [--take-why DIR] [--update] [--generate]" >&2; exit 2 ;;
    esac
    shift
done
# the cache of drawn pages (pdfpoints/read/page_cache.py): tests/.cache,
# unless --no-cache or PDFPOINTS_PAGE_CACHE says otherwise (set empty: none;
# the parallel case runs inherit the choice)
if [ "$use_cache" -eq 0 ]; then
    export PDFPOINTS_PAGE_CACHE=
elif [ -z "${PDFPOINTS_PAGE_CACHE+x}" ]; then
    PDFPOINTS_PAGE_CACHE=$(cd "$(dirname "$0")" && pwd)/.cache
    export PDFPOINTS_PAGE_CACHE
fi
# and of the text and graph stages (pdfpoints/stages/stage_cache.py):
# tests/.stage-cache, chosen the same way (PDFPOINTS_STAGE_CACHE)
if [ "$use_cache" -eq 0 ]; then
    export PDFPOINTS_STAGE_CACHE=
elif [ -z "${PDFPOINTS_STAGE_CACHE+x}" ]; then
    PDFPOINTS_STAGE_CACHE=$(cd "$(dirname "$0")" && pwd)/.stage-cache
    export PDFPOINTS_STAGE_CACHE
fi
if [ -z "$jobs" ]; then
    jobs=$(getconf _NPROCESSORS_ONLN 2>/dev/null || nproc 2>/dev/null || echo 1)
fi
case $jobs in
    ''|*[!0-9]*|0) echo "$0: -j needs a whole number of 1 or more" >&2; exit 2 ;;
esac

# --take-why DIR: the records another checkout's run accepted, copied into
# this one's tests/data (a suite run on a snapshot copy accepts them there)
if [ -n "$take_why" ]; then
    src=$take_why/tests
    if [ ! -f "$src/.why-accepted" ]; then
        echo "$0: no $src/.why-accepted" >&2
        exit 2
    fi
    n=0
    while IFS=$(printf '\t') read -r rec _case; do
        [ -n "$rec" ] || continue
        cp "$src/data/$rec" "$DATA/$rec" && n=$((n + 1))
        echo "accepted  $rec"
    done <"$src/.why-accepted"
    echo "$n records copied from $take_why"
    exit 0
fi

# list: this run lists the selected cases and has them run (the default);
# case: this run is one of those, running case number $run_case only
if [ -n "$run_case" ]; then
    mode=case
    RESULTS=${PDFGRAPH2CSV_TEST_RESULTS:?--run-case is only for the script itself}
    exec >"$RESULTS/$run_case.out" 2>&1
    # (--failfast: a case not started before a failure is not run)
    if [ -e "$RESULTS/STOP" ]; then
        : >"$RESULTS/$run_case.skipped"
        echo "0 0" >"$RESULTS/$run_case.status.tmp" && mv -f "$RESULTS/$run_case.status.tmp" "$RESULTS/$run_case.status"
        exit 0
    fi
else
    mode=list
fi
case_no=0

TMP=$(mktemp -d "${TMPDIR:-/tmp}/pdfgraph2csv-tests.XXXXXX") || exit 2
trap '[ -n "$server_pid" ] && kill "$server_pid" 2>/dev/null; rm -rf "$TMP"' EXIT

# the case index (tests/.index.json, --index) and the cases a change since
# $since touches by it ($TMP/touched: "TIER<tab>name", tier 1 where a
# changed function decided something, 2 where one ran): for --changed, and
# to start the likeliest to fail first
INDEX=$HERE/.index.json
touched_all=1
FRAGILE=$HERE/fragile.txt
if [ "$mode" = list ] && { [ "$changed" -eq 1 ] || [ -z "$filter" ]; }; then
    "$PYTHON" "$HERE/case_index.py" names "$INDEX" >"$TMP/indexed" 2>/dev/null
    if "$PYTHON" "$HERE/case_index.py" select "$INDEX" "$since" >"$TMP/touched" 2>"$TMP/touched.log"; then
        grep -qx ALL "$TMP/touched" || touched_all=0
    fi
    if [ "$budget" -gt 0 ] && [ "$touched_all" -eq 0 ]; then
        "$PYTHON" "$HERE/case_index.py" rank "$INDEX" "$since" "$HERE/.times" "$FRAGILE" $((budget * jobs)) >"$TMP/ranked" 2>/dev/null
        awk -F'\t' 'NR == FNR { keep[$0] = 1; next } substr($0, length($1) + 2) in keep' "$TMP/ranked" "$TMP/touched" >"$TMP/touched.kept"
        echo "# --budget $budget: $(wc -l <"$TMP/touched.kept") of the $(wc -l <"$TMP/touched") cases touched"
        mv -f "$TMP/touched.kept" "$TMP/touched"
    fi
    if [ "$changed" -eq 1 ]; then
        cut -c1-2000 "$TMP/touched.log" | sed 's/^/# /'
        if [ "$touched_all" -eq 1 ]; then
            echo "# --changed: every case (no index, or a change not to be told apart by function)"
        else
            echo "# --changed: $(wc -l <"$TMP/touched") cases touched by the change, and the cases the index does not know"
        fi
    fi
fi
[ "$index" -eq 1 ] && export PDFGRAPH2CSV_TEST_INDEX=1

if command -v timeout >/dev/null 2>&1; then
    TIMEOUT="timeout $TIME_LIMIT"
else
    TIMEOUT=
fi

passed=0
failed=0
failed_names=

# --generate: re-create the synthetic PDFs before running the cases
if [ "$generate" -eq 1 ] && [ "$mode" = list ]; then
    for gen in make_line_plus_pdf.py make_date_axis_pdf.py make_random_symbols_pdf.py \
               make_synthetic_pdfs.py make_chart_kinds_pdfs.py make_tick_label_pdfs.py make_runon_labels_pdf.py make_square_chains_pdf.py \
               make_combination_pdfs.py make_func_scale_pdfs.py; do
        if { [ "$gen" = make_synthetic_pdfs.py ] || [ "$gen" = make_chart_kinds_pdfs.py ] ||
             [ "$gen" = make_tick_label_pdfs.py ] || [ "$gen" = make_combination_pdfs.py ] ||
             [ "$gen" = make_func_scale_pdfs.py ]; } && \
                ! "$PYTHON" -c "import matplotlib, numpy" 2>/dev/null; then
            echo "skipped   $gen (matplotlib is not installed)"
            continue
        fi
        if "$PYTHON" "$HERE/$gen" >"$TMP/gen.log" 2>&1; then
            echo "generated $gen"
        else
            echo "FAILED    $gen:"; sed 's/^/      /' "$TMP/gen.log"; exit 1
        fi
    done
    echo
fi

# -- awk helpers ---------------------------------------------------------------

# csvsplit(line, fields): split one CSV line (RFC 4180 quoting) into
# fields[1..n]; returns n.
AWK_CSV='
function csvsplit(s, f,    n, i, c, q, cur, L) {
    sub(/\r$/, "", s)
    if (index(s, "\"") == 0)
        return split(s, f, ",")
    n = 0; cur = ""; q = 0; L = length(s)
    for (i = 1; i <= L; i++) {
        c = substr(s, i, 1)
        if (q) {
            if (c == "\"") {
                if (substr(s, i + 1, 1) == "\"") { cur = cur "\""; i++ }
                else q = 0
            } else cur = cur c
        } else if (c == "\"") q = 1
        else if (c == ",") { f[++n] = cur; cur = "" }
        else cur = cur c
    }
    f[++n] = cur
    return n
}
function isnum(s) {
    return s ~ /^[ \t]*[-+]?([0-9]+\.?[0-9]*|\.[0-9]+)([eE][-+]?[0-9]+)?[ \t]*$/
}
'

# expected_csv PATH: print expected CSV PATH (tests/data/NAME.csv), read
# from PATH.gz when it is kept gzipped
expected_csv() {
    if [ -e "$1" ]; then cat "$1"; else gzip -dc "$1.gz"; fi
}

# compare_expected ACTUAL EXPECTED TOL COLS: compare_csv, the expected file
# unzipped first when it is kept gzipped
compare_expected() {
    if [ ! -e "$2" ] && [ -e "$2.gz" ]; then
        local plain=$TMP/expected.${2##*/}
        gzip -dc "$2.gz" >"$plain"
        compare_csv "$1" "$plain" "$3" "$4"
        return
    fi
    compare_csv "$1" "$2" "$3" "$4"
}

# compare_csv ACTUAL EXPECTED TOL COLS: print the differences (none = pass)
compare_csv() {
    awk -v tol="$3" -v cols="$4" -v max="$MAX_REPORTED" "$AWK_CSV"'
    FNR == 1 { file++; n = csvsplit($0, h)
               for (i = 1; i <= n; i++) {
                   if (file == 1) { ahdr[h[i]] = i } else { ecol[i] = h[i] }
               }
               if (file == 2) necol = n
               next }
    /^\r?$/ { next }                               # blank lines are no rows
    file == 1 { an = csvsplit($0, f); arows++
                for (i = 1; i <= an; i++) A[arows, i] = f[i]
                alen[arows] = an; next }
    { en = csvsplit($0, f); erows++
      for (i = 1; i <= en; i++) E[erows, ecol[i]] = f[i]
      for (i = en + 1; i <= necol; i++) E[erows, ecol[i]] = "<none>" }
    function report(msg) { nd++; if (nd <= max) print msg }
    # cells of several values (a range "16,18") agree part by part,
    # numbers within the tolerance
    function agree(av, ev,    n, m, P, Q, i, d) {
        if (index(av, ",") == 0 || index(ev, ",") == 0) return av == ev
        n = split(av, P, ","); m = split(ev, Q, ",")
        if (n != m) return 0
        for (i = 1; i <= n; i++) {
            if (isnum(P[i]) && isnum(Q[i])) { d = P[i] - Q[i]; if (d < 0) d = -d; if (d > tol) return 0 }
            else if (P[i] != Q[i]) return 0
        }
        return 1
    }
    function same(r, s,    k, c, j, av, ev, d) {     # actual row r = expected row s?
        for (k = 1; k <= nc; k++) {
            c = C[k]; j = ahdr[c]
            av = (j <= alen[r]) ? A[r, j] : "<none>"
            ev = ((s, c) in E) ? E[s, c] : "<none>"
            if (isnum(av) && isnum(ev)) { d = av - ev; if (d < 0) d = -d; if (d > tol) return 0 }
            else if (!agree(av, ev)) return 0
        }
        return 1
    }
    END {
        tol += 0
        if (cols != "") {           # (those of the graph: its file has only the columns it uses)
            m = split(cols, CC, ","); nc = 0
            for (k = 1; k <= m; k++) for (i = 1; i <= necol; i++) if (ecol[i] == CC[k]) { C[++nc] = CC[k]; break }
        } else if (erows > 0) { nc = necol; for (i = 1; i <= nc; i++) C[i] = ecol[i] }
        if (arows > 0 && erows > 0) {
            miss = ""
            for (k = 1; k <= nc; k++) if (!(C[k] in ahdr)) miss = miss (miss == "" ? "" : ", ") C[k]
            if (miss != "") { print "output lacks column(s): " miss; exit }
        }
        if (arows != erows) report("row count: got " arows ", expected " erows)
        rows = arows < erows ? arows : erows
        for (r = 1; r <= rows; r++) {
            # a row may match an expected row a few lines away when every
            # value agrees within the tolerance: rows come in increasing x,
            # and rows whose x agree within the tolerance in either order
            if (!used[r] && same(r, r)) { used[r] = 1; continue }
            found = 0
            for (s = r - 5; s <= r + 5 && !found; s++)
                if (s >= 1 && s <= erows && s != r && !used[s] && same(r, s)) { used[s] = 1; found = 1 }
            if (found) continue
            for (k = 1; k <= nc; k++) {
                c = C[k]; j = ahdr[c]
                av = (j <= alen[r]) ? A[r, j] : "<none>"
                ev = ((r, c) in E) ? E[r, c] : "<none>"
                if (isnum(av) && isnum(ev)) {
                    d = av - ev; if (d < 0) d = -d
                    if (d > tol)
                        report(sprintf("line %d, %s: got %s, expected %s (diff %.3g > %g)",
                                       r + 1, c, av, ev, d, tol))
                } else if (!agree(av, ev))
                    report(sprintf("line %d, %s: got \"%s\", expected \"%s\"", r + 1, c, av, ev))
            }
        }
        if (nd > max) print "... and " nd - max " more difference(s)"
    }' "$1" "$2"
}

# point_counts CSV...: "graph symbol=N" lines of the CSV files, sorted
point_counts() {
    awk "$AWK_CSV"'
    FNR == 1 { n = csvsplit($0, h); for (i = 1; i <= n; i++) col[h[i]] = i; next }
    /^\r?$/ { next }
    { csvsplit($0, f); count[f[col["graph"]] " " f[col["symbol"]]]++ }
    END { for (k in count) print k "=" count[k] }' "$@" | LC_ALL=C sort
}

# -- running the program ----------------------------------------------------------

# shared_run CACHE: run the case's program once for every case of this run
# with the same PDF and program arguments (and settings): the first case to
# come runs it into $RESULTS/shared/KEY - always writing a meta file, which
# changes nothing else - and the others wait for it to finish and take its
# stdout, stderr, meta file, record of why and exit status
# (LogicProbPragSyllogistic_Reasoning-013 and MSR23_Anisha-003 were each
# run twice to check two things).  Returns the exit status.
shared_run() {
    local cache=$1 key dir st waited=0
    key=$(printf '%s\n' "$c_pdf" ${c_args[@]+"${c_args[@]}"} "${PDFPOINTS_SET:-}" "${PDFPOINTS_CHECK_MODEL:-}" \
          "${PDFPOINTS_TYPEGUARD:-}" "$PDFGRAPH2CSV" | cksum | tr ' ' '-')
    dir=$RESULTS/shared/$key
    mkdir -p "$RESULTS/shared"
    if mkdir "$dir" 2>/dev/null; then
        local run=("${cmd[@]}" --dir "$dir/csv")
        [ -z "$c_meta" ] && run+=(-meta "$dir/meta.csv")
        PDFPOINTS_PAGE_CACHE="$cache" PDFPOINTS_WHY="$dir/record" $TIMEOUT "${run[@]}" >"$dir/stdout" 2>"$dir/stderr"
        st=$?
        [ -n "$c_meta" ] && [ -e "$TMP/m/meta.csv" ] && cp "$TMP/m/meta.csv" "$dir/meta.csv"
        echo "$st" >"$dir/status.tmp" && mv -f "$dir/status.tmp" "$dir/status"
    else
        # (the producer may have died: run alone after its time limit)
        while [ ! -e "$dir/status" ]; do
            sleep 0.2
            waited=$((waited + 1))
            if [ "$waited" -gt $(( (TIME_LIMIT + 60) * 5 )) ]; then
                PDFPOINTS_PAGE_CACHE="$cache" PDFPOINTS_WHY="$TMP/record" $TIMEOUT "${cmd[@]}" --dir "$TMP/o" \
                    >"$TMP/stdout" 2>"$TMP/stderr"
                return $?
            fi
        done
        read -r st <"$dir/status"
        if [ -n "$c_meta" ] && [ -e "$dir/meta.csv" ]; then
            mkdir -p "$TMP/m" && cp "$dir/meta.csv" "$TMP/m/meta.csv"
        fi
    fi
    cp "$dir/stdout" "$TMP/stdout"
    cp "$dir/stderr" "$TMP/stderr"
    [ -d "$dir/csv" ] && cp "$dir/csv/"* "$TMP/o/" 2>/dev/null
    [ -e "$dir/record" ] && cp "$dir/record" "$TMP/record"
    return "$st"
}

# split_graphs FILE DIR: the -o file (every graph's CSV one after another,
# each starting with its header, a line starting "page,") as DIR/PAGE_GRAPH.csv,
# GRAPH counting the graphs on page PAGE from 1, as the program names them
split_graphs() {
    awk -v dir="$2" "$AWK_CSV"'
    /^page,/ { head = $0; out = ""; next }
    out == "" { csvsplit($0, f); n[f[1]]++; out = dir "/" f[1] "_" n[f[1]] ".csv"; print head > out }
    { print > out }' "$1"
}

# graph_files DIR: the PAGE_GRAPH names of DIR's CSV files, one a line, in
# page and graph order
graph_files() {
    local f
    for f in "$1"/*.csv; do
        [ -e "$f" ] && f=${f##*/} && echo "${f%.csv}"
    done | LC_ALL=C sort -t_ -k1,1n -k2,2n
}

# expected_files: the PAGE_GRAPH names of the case's expected CSV files,
# tests/data/NAME_PAGE_GRAPH.csv (NAME: the --expect name less .csv)
expected_files() {
    local f rest name=${c_expect%.csv}
    for f in "$DATA/${name}_"*.csv "$DATA/${name}_"*.csv.gz; do
        [ -e "$f" ] || continue
        rest=${f##*/}; rest=${rest#"${name}_"}; rest=${rest%.gz}; rest=${rest%.csv}
        printf '%s\n' "$rest"
    done | grep -E '^[0-9]+_[0-9]+$' | LC_ALL=C sort -t_ -k1,1n -k2,2n
}

# joined NAME: the expected CSV files NAME_PAGE_GRAPH.csv one after another,
# in page and graph order: what -o writes
joined() {
    local f rest
    for f in "$DATA/${1}_"*.csv "$DATA/${1}_"*.csv.gz; do
        [ -e "$f" ] || continue
        rest=${f##*/}; rest=${rest#"${1}_"}; rest=${rest%.gz}; rest=${rest%.csv}
        printf '%s\n' "$rest"
    done | grep -E '^[0-9]+_[0-9]+$' | LC_ALL=C sort -t_ -k1,1n -k2,2n -u | while read -r rest; do
        expected_csv "$DATA/${1}_$rest.csv"
    done
}

# run_program: run the current case; its CSV files end up in $TMP/result,
# named PAGE_GRAPH.csv (none when there are no points).  Returns 1, with the reason in $TMP/why, when
# the exit status, a message or the output file is wrong.
run_program() {
    local out= status want text
    local cmd
    rm -rf "$TMP/o" "$TMP/m" "$TMP/result" "$TMP/meta_result" "$TMP/why" "$TMP/record"
    mkdir "$TMP/o" "$TMP/result"
    if [ -n "$PDFGRAPH2CSV" ]; then
        cmd=("$PDFGRAPH2CSV" "$DATA/$c_pdf" ${c_args[@]+"${c_args[@]}"})
    elif [ -n "${PDFGRAPH2CSV_TEST_SERVER:-}" ] && [ -z "$c_maxtime$c_maxmem" ]; then
        # (a fork of the tests' server, run as `python3 pdfgraph2csv.py`
        # would be; not under a time or memory limit, which is the whole
        # program's: tests/forkserver.py)
        cmd=("$PYTHON" -I -S "$HERE/forkrun.py" "$PDFGRAPH2CSV_TEST_SERVER" "$PYTHON" "$PROGRAM"
             "$DATA/$c_pdf" ${c_args[@]+"${c_args[@]}"})
    else
        cmd=("$PYTHON" "$PROGRAM" "$DATA/$c_pdf" ${c_args[@]+"${c_args[@]}"})
    fi
    if [ -n "$c_out" ]; then
        out=$TMP/o/$c_out
        cmd+=(-o "$out")
    fi
    if [ -n "$c_meta" ]; then
        mkdir "$TMP/m"
        cmd+=(-meta "$TMP/m/meta.csv")
    fi
    local began=$SECONDS
    if [ -n "$c_maxmem" ]; then
        cmd=(bash -c 'ulimit -v "$1" 2>/dev/null; shift; exec "$@"' memory $((c_maxmem * 1024)) "${cmd[@]}")
    fi
    # (a case with a time or memory limit draws its pages afresh: the limit
    # is the whole program's - out-of-memory-two-pages runs out while
    # drawing)
    local cache=${PDFPOINTS_PAGE_CACHE:-} stages=${PDFPOINTS_STAGE_CACHE:-}
    [ -n "$c_maxtime$c_maxmem" ] && cache= && stages=
    # (--index: each case its own run, its calls recorded - case_index.py)
    local calls=
    [ -n "${PDFGRAPH2CSV_TEST_INDEX:-}" ] && [ -n "${RESULTS:-}" ] && calls=$RESULTS/calls/$run_case
    if [ -n "${RESULTS:-}" ] && [ -z "$calls" ] && [ -z "$c_out$c_maxtime$c_maxmem" ] && [ "$c_meta" != "-" ]; then
        PDFPOINTS_STAGE_CACHE="$stages" shared_run "$cache"
    else
        [ -z "$c_out" ] && cmd+=(--dir "$TMP/o")
        PDFPOINTS_CALLS="$calls" PDFPOINTS_PAGE_CACHE="$cache" PDFPOINTS_STAGE_CACHE="$stages" PDFPOINTS_WHY="$TMP/record" $TIMEOUT "${cmd[@]}" >"$TMP/stdout" 2>"$TMP/stderr"
    fi
    status=$?
    # (no time limit while the program checks itself: PDFPOINTS_CHECK_MODEL
    # or PDFPOINTS_TYPEGUARD make it slower)
    # (twice the time while the calls are recorded, --index)
    local limit=$c_maxtime
    [ -n "$limit" ] && [ -n "$calls" ] && limit=$((2 * limit))
    if [ -n "$c_maxtime" ] && [ -z "${PDFPOINTS_CHECK_MODEL}${PDFPOINTS_TYPEGUARD}" ] &&
            [ $((SECONDS - began)) -gt "$limit" ]; then
        echo "took $((SECONDS - began)) s, more than the $c_maxtime s allowed" >"$TMP/why"
        [ -n "${RESULTS:-}" ] && : >"$RESULTS/$run_case.overtime"
        return 1
    fi
    want=${c_exit:-0}
    if [ "$status" -ne "$want" ]; then
        { echo "pdfgraph2csv.py exit status $status, expected $want:"; cat "$TMP/stderr"; } >"$TMP/why"
        return 1
    fi
    while IFS= read -r text; do
        [ -z "$text" ] && continue
        if ! grep -qF -- "$text" "$TMP/stderr"; then
            { echo "message '$text' missing from stderr:"; cat "$TMP/stderr"; } >"$TMP/why"
            return 1
        fi
    done <<EOF
$c_stderr
EOF
    while IFS= read -r text; do
        [ -z "$text" ] && continue
        if grep -qF -- "$text" "$TMP/stderr"; then
            { echo "message '$text' should not be on stderr:"; cat "$TMP/stderr"; } >"$TMP/why"
            return 1
        fi
    done <<EOF
$c_nostderr
EOF
    if [ -s "$TMP/stdout" ]; then
        { echo "output on stdout:"; head -5 "$TMP/stdout"; } >"$TMP/why"
        return 1
    fi
    if [ -n "$c_out" ]; then
        if [ -e "$out" ]; then
            if [ ! -s "$out" ]; then
                echo "an empty output file was created" >"$TMP/why"
                return 1
            fi
            split_graphs "$out" "$TMP/result"
        fi
    else
        # (the files of the graphs, INPUT_PAGE_GRAPH.csv, as PAGE_GRAPH.csv)
        local f base stem=${c_pdf##*/}
        stem=${stem%.[pP][dD][fF]}
        for f in "$TMP/o/"*; do
            [ -e "$f" ] || continue
            base=${f##*/}
            case $base in
                "${stem}_"*.csv) base=${base#"${stem}_"}; base=${base%.csv} ;;
                *) base= ;;
            esac
            if ! printf '%s\n' "$base" | grep -qE '^[0-9]+_[0-9]+$'; then
                echo "unexpected output file ${f##*/}" >"$TMP/why"
                return 1
            fi
            cp "$f" "$TMP/result/$base.csv"
        done
    fi
    if [ -n "$c_meta" ]; then
        if [ -e "$TMP/m/meta.csv" ]; then
            if [ "$c_meta" = "-" ]; then
                { echo "a meta file was created:"; head -5 "$TMP/m/meta.csv"; } >"$TMP/why"
                return 1
            fi
            cp "$TMP/m/meta.csv" "$TMP/meta_result"
        else
            : >"$TMP/meta_result"
        fi
    fi
    return 0
}

# check: run the current case and compare (points, then meta file); prints
# the differences to $TMP/why and returns 1 on failure
check() {
    local bad=0
    run_program || return 1
    if check_points; then
        if [ -n "$c_meta" ] && [ "$c_meta" != "-" ]; then
            if [ ! -f "$DATA/$c_meta" ]; then
                echo "missing expected file $c_meta (run with --update)" >"$TMP/why"
                bad=1
            else
                compare_csv "$TMP/meta_result" "$DATA/$c_meta" "$c_tol" "" | sed 's/^/meta: /' >"$TMP/why"
                [ ! -s "$TMP/why" ] || bad=1
            fi
        fi
    else
        bad=1
    fi
    # (the record of why each graph exists, after the differences in the
    # points: a change there names the step behind them; with the points
    # and meta file as expected, a changed record is accepted - item 7 of
    # the speed suggestions, the user's choice of 2026-12-18)
    why_accepted=0
    if ! check_record >"$TMP/why_record"; then
        if [ "$bad" -eq 0 ] && [ "$strict_why" -eq 0 ] && [ -f "$DATA/$c_record" ]; then
            write_expected "$TMP/record" "$c_record" lines >/dev/null
            printf '%s\t%s\n' "$c_record" "$c_name" >>"$ACCEPTED"
            why_accepted=1
        else
            bad=1
        fi
    fi
    cat "$TMP/why_record" >>"$TMP/why"
    return $bad
}

# the records accepted by the latest run (check): a record file name, a tab,
# the case's name, one line each
ACCEPTED=$HERE/.why-accepted

# check_record: compare the record of why each graph exists (graph steps
# and axis detectors, pipeline.why_lines) with tests/data/<case>.why
check_record() {
    [ -n "$c_record" ] || return 0
    [ -f "$TMP/record" ] || : >"$TMP/record"
    if [ ! -f "$DATA/$c_record" ]; then
        echo "missing expected file $c_record (run with --update)"
        return 1
    fi
    if ! cmp -s "$TMP/record" "$DATA/$c_record"; then
        echo "why each graph exists changed, $c_record (< got, > expected):"
        diff "$TMP/record" "$DATA/$c_record" | grep '^[<>]' | head -20
        return 1
    fi
    return 0
}

# check_points: compare the points written (after run_program)
check_points() {
    local got want g
    got=$(graph_files "$TMP/result")
    if [ -n "$c_counts" ]; then
        if [ -n "$got" ]; then
            point_counts "$TMP/result/"*.csv >"$TMP/got"
        else
            : >"$TMP/got"
        fi
        printf '%s\n' "$c_counts" | tr '|' '\n' | LC_ALL=C sort >"$TMP/want"
        if ! cmp -s "$TMP/got" "$TMP/want"; then
            { echo "points per graph and symbol differ (< got, > expected):"
              diff "$TMP/got" "$TMP/want" | grep '^[<>]'; } >"$TMP/why"
            return 1
        fi
        return 0
    fi
    if [ -z "$c_expect" ]; then
        if [ -n "$got" ]; then
            { echo "CSV files written:"; printf '%s\n' "$got" | head -5
              head -5 "$TMP/result/$(printf '%s\n' "$got" | head -1).csv"; } >"$TMP/why"
            return 1
        fi
        return 0
    fi
    want=$(expected_files)
    if [ -z "$want" ]; then
        echo "missing expected files ${c_expect%.csv}_PAGE_GRAPH.csv (run with --update)" >"$TMP/why"
        return 1
    fi
    : >"$TMP/why"
    if [ "$got" != "$want" ]; then
        { echo "graphs written differ (< got, > expected, PAGE_GRAPH):"
          diff <(printf '%s\n' "$got") <(printf '%s\n' "$want") | grep '^[<>]'; } >>"$TMP/why"
    fi
    for g in $want; do
        [ -f "$TMP/result/$g.csv" ] || continue
        compare_expected "$TMP/result/$g.csv" "$DATA/${c_expect%.csv}_$g.csv" "$c_tol" "$c_cols" | sed "s/^/${c_expect%.csv}_$g.csv: /"
    done | head -$((MAX_REPORTED * 2)) >>"$TMP/why"
    [ ! -s "$TMP/why" ]
}

# update: rewrite the current case's expected CSV (and meta CSV) from the
# program's output
update_expected() {
    if [ -z "$c_expect" ] && { [ -z "$c_meta" ] || [ "$c_meta" = "-" ]; }; then
        return
    fi
    if ! run_program; then
        echo "FAILED    ${c_expect:-$c_meta}: $(head -1 "$TMP/why")"
        failed=$((failed + 1))
        return
    fi
    if [ -n "$c_record" ]; then
        [ -f "$TMP/record" ] || : >"$TMP/record"
        write_expected "$TMP/record" "$c_record" lines
    fi
    if [ -n "$c_keep" ]; then
        echo "kept      ${c_expect:-$c_meta} (hand-made reference)"
        return
    fi
    if [ -n "$c_expect" ]; then
        # (a file per graph; those of graphs no longer found removed)
        local g name=${c_expect%.csv}
        for g in $(expected_files); do
            [ -f "$TMP/result/$g.csv" ] || { rm -f "$DATA/${name}_$g.csv" "$DATA/${name}_$g.csv.gz"
                                              echo "REMOVED   ${name}_$g.csv"; }
        done
        for g in $(graph_files "$TMP/result"); do
            write_expected_csv "$TMP/result/$g.csv" "${name}_$g.csv"
        done
    fi
    if [ -n "$c_meta" ] && [ "$c_meta" != "-" ]; then
        write_expected "$TMP/meta_result" "$c_meta"
    fi
}

# write_expected_csv NEW NAME: write_expected, a CSV over GZIP_BYTES kept
# gzipped as NAME.gz (gzip -n: no name or time, so unchanged rows give the
# same bytes), the other form removed
write_expected_csv() {
    if [ "$(wc -c <"$1")" -le "$GZIP_BYTES" ]; then
        rm -f "$DATA/$2.gz"
        write_expected "$1" "$2"
        return
    fi
    gzip -n -9 -c "$1" >"$1.gz"
    rm -f "$DATA/$2"
    write_expected "$1.gz" "$2.gz"
}

# write_expected NEW NAME [lines]: replace tests/data/NAME, saying what
# changed (its rows less the header; with "lines", its lines)
write_expected() {
    local path=$DATA/$2 state rows
    if [ ! -e "$path" ]; then state="created  "
    elif cmp -s "$1" "$path"; then state="unchanged"
    else state="UPDATED  "
    fi
    # (replaced in one step: cases sharing an expected file may be
    # updated at the same time)
    cp "$1" "$path.$$.tmp" && mv -f "$path.$$.tmp" "$path"
    case $path in
        *.gz) rows=$(gzip -dc "$path" | awk 'NF' | wc -l) ;;
        *) rows=$(awk 'NF' "$path" | wc -l) ;;
    esac
    if [ "${3:-}" = lines ]; then
        echo "$state $2 ($((rows)) lines)"
        return
    fi
    [ "$rows" -gt 0 ] && rows=$((rows - 1))
    echo "$state $2 ($rows rows)"
}

# touched NAME: true when --changed leaves case NAME in: the change touches
# it by the index, or the index does not know it
touched() {
    [ "$changed" -eq 0 ] || [ "$touched_all" -eq 1 ] && return 0
    cut -f2- "$TMP/touched" | grep -qxF -- "$1" && return 0
    [ "$and_failed" -eq 1 ] && grep -qxF -- "$1" "$FAILED" 2>/dev/null && return 0
    # (--budget: no more than the cases chosen)
    [ "$budget" -gt 0 ] && return 1
    ! grep -qxF -- "$1" "$TMP/indexed" 2>/dev/null
}

# contains TEXT PART: true when TEXT holds PART, in either case (a grep for
# each of the 850 cases took 2 s)
contains() {
    local r=1
    shopt -s nocasematch
    [[ $1 == *"$2"* ]] && r=0
    shopt -u nocasematch
    return $r
}

# take_case NAME: number the next case; true when it is to be run now.
# Listing, a case whose name passes -k is noted (by number) and not run;
# running case N, only case N is run.
take_case() {
    case_no=$((case_no + 1))
    if [ "$mode" = list ]; then
        if { [ -z "$filter" ] || contains "$1" "$filter"; } &&
                { [ "$only_failed" -eq 0 ] || grep -qxF -- "$1" "$FAILED" 2>/dev/null; } &&
                { [ "$quick" -eq 0 ] || ! slow_case "$1"; } &&
                { [ "$light" -eq 0 ] || ! slow_case "$1" "$HEAVY_LIMIT"; } &&
                { [ "$heavy" -eq 0 ] || slow_case "$1" "$HEAVY_LIMIT"; } &&
                touched "$1"; then
            echo "$case_no" >>"$TMP/selected"
            printf '%s\t%s\n' "$case_no" "$1" >>"$TMP/names"
            # (cases that may share one run of the program: shared_run)
            if [ -n "${c_pdf:-}" ] && [ -z "${c_out:-}${c_maxtime:-}${c_maxmem:-}" ] && [ "${c_meta:-}" != "-" ]; then
                printf '%s\t%s\n' "$case_no" "$(printf '%s ' "$c_pdf" ${c_args[@]+"${c_args[@]}"})" >>"$TMP/sharekeys"
            fi
        fi
        return 1
    fi
    [ "$case_no" -eq "$run_case" ]
}

# t NAME --pdf FILE [options] [-- program arguments]: one case
t() {
    c_name=$1; shift
    c_pdf= c_expect= c_tol=1e-6 c_cols= c_keep= c_exit= c_stderr= c_nostderr= c_out= c_counts= c_meta= c_maxtime= c_maxmem=
    c_args=()
    while [ $# -gt 0 ]; do
        case $1 in
            --pdf) c_pdf=$2; shift ;;
            --expect) c_expect=$2; shift ;;
            --tol) c_tol=$2; shift ;;
            --cols) c_cols=$2; shift ;;
            --keep) c_keep=1 ;;
            --exit) c_exit=$2; shift ;;
            --stderr) c_stderr="$c_stderr$2
"; shift ;;
            --no-stderr) c_nostderr="$c_nostderr$2
"; shift ;;
            --out) c_out=$2; shift ;;
            --counts) c_counts=$2; shift ;;
            --meta) c_meta=$2; shift ;;
            --max-time) c_maxtime=$2; shift ;;
            --max-memory) c_maxmem=$2; shift ;;
            --) shift; c_args=("$@"); break ;;
            *) echo "case '$c_name': unknown option $1" >&2; exit 2 ;;
        esac
        shift
    done
    # the record of why each graph exists, kept next to the expected output
    # (for cases with an expected CSV or meta file, and a normal exit)
    c_record=
    if [ -z "$c_exit" ] || [ "$c_exit" = 0 ]; then
        local stem=${c_expect%.csv}
        [ -z "$c_expect" ] && [ -n "$c_meta" ] && [ "$c_meta" != "-" ] && stem=${c_meta%.meta.csv}
        stem=${stem%.reference}
        if [ -n "$stem" ]; then
            if [ "$stem" = "${c_pdf%.pdf}" ]; then c_record=$stem.why
            else c_record=$stem.${c_pdf%.pdf}.why
            fi
        fi
    fi
    take_case "$c_name" || return
    if [ "$update" -eq 1 ]; then
        update_expected
        return
    fi
    local start=$SECONDS
    if check; then
        passed=$((passed + 1))
        if [ "$why_accepted" -eq 1 ]; then
            printf 'why   %4ds  %s\n' $((SECONDS - start)) "$c_name"
            sed 's/^/      /' "$TMP/why_record"
        elif [ "$verbose" -eq 1 ]; then
            printf 'ok    %4ds  %s\n' $((SECONDS - start)) "$c_name"
        fi
    else
        failed=$((failed + 1))
        failed_names="$failed_names  $c_name
"
        printf 'FAIL  %4ds  %s\n' $((SECONDS - start)) "$c_name"
        sed 's/^/      /' "$TMP/why"
    fi
}

# t_producers: the producer profiles (pdfpoints/producers/profiles.py) read
# from pdf-habits.json: matching, --producers none and FILE, errors
t_producers() {
    local name='producer profiles (--producers, pdf-habits.json): the shipped file matches cairo with no Creator and plotly through Firefox, not a LaTeX document; a file of another format, version or no JSON is refused with its reason; the habit record names the profile matched; --producers none gives the digits of the PDF numbers (2510.19281v2-013, Inkscape: 0.972885 with none, 0.973 with the profile); only the routes of the PDF version are used, and a version none was measured with is warned of (mpl-twin-axes: matplotlib 3.11.2); the routes of a program not measured are noted; expressions match the trimmed strings (dvipdfmx); the invisible-copy layout is read from the details file'
    take_case "$name" || return
    [ "$update" -eq 1 ] && return
    local root why=""
    root=$(dirname "$PROGRAM")
    "$PYTHON" -I -c '
import json, sys
sys.path.insert(0, sys.argv[1])
from pdfpoints.producers import profiles as P
c = P.configure(None)
assert c.routes and c.path == P.BUNDLED, "no routes in the shipped file"
p = c.profile("", "cairo 1.18.0 (https://cairographics.org)")
assert p and "ggplot2 cairo_pdf" in p.names and p.accuracy, "cairo not matched"
p = c.profile("Mozilla Firefox 115.0.2", "cairo 1.17.4 (https://cairographics.org)")
assert p and p.names == ["plotly firefox"], p and p.names
assert c.profile("LaTeX with hyperref", "pdfTeX-1.40.25") is None, "a LaTeX document matched"
assert c.profile("", "") is None
d = [r for r in c.routes if r.name == "direct d2"][0]
assert 0.005 < d.accuracy < 0.02, d.accuracy
# (versions: only the routes of the PDF version; one none was measured with is noted)
M = "Matplotlib v%s, https://matplotlib.org"
p = c.profile(M % "3.6.3", "Matplotlib pdf backend v3.6.3")
assert p and "matplotlib pdf" not in p.names and "matplotlib pdf (figure scale)" in p.names and not p.version_note, p and p.names
p = c.profile(M % "3.10.1", "Matplotlib pdf backend v3.10.1")
assert p and "matplotlib pdf" in p.names and "matplotlib pdf (figure scale)" not in p.names, p and p.names
p = c.profile(M % "2.2.5", "Matplotlib pdf backend v2.2.5")
assert p and "this PDF has 2.2.5" in p.version_note, p and p.version_note
assert P.versions_in(" TeX output 2026.01.01:0000") == [] and P.versions_in("pdfTeX-1.40.25") == [(1, 40, 25)]
# (coverage: the routes of a program not measured; strings trimmed as read)
n = c.coverage_note(M % "3.10.1", "cairo 1.18.0 (https://cairographics.org)")
assert "matplotlib pgf-xelatex (skipped: tool missing)" in n, n
assert c.profile("TeX output 2026.01.01:0000", "dvipdfmx (20220710)"), "dvipdfmx not matched"
# (the invisible copies of matplotlib through wkhtmltopdf: before, alpha 0, 1.2 x)
w = c.profile(M % "3.10.1", "Qt 5.15.13")
assert w is None or w.copy_layout() is None or "before" in w.copy_layout()[0]
lay = [r.copy_layout for r in c.routes if r.name == "matplotlib svg-wkhtmltopdf"][0]
assert lay and "before" in lay[0] and "alpha 0" in lay[0] and abs(lay[2] - 1.23) < 1e-9, lay
assert P.configure("none").routes == []
for bad, why in (({"format": "x"}, "not a pdf-habits configuration"),
                 ({"format": "pdf-habits-config", "version": 99}, "version 99")):
    try:
        P.parse(bad)
        raise SystemExit("accepted %r" % bad)
    except P.ProducersError as e:
        assert why in str(e), e
' "$root" >"$TMP/prod_why" 2>&1 || why="$why profiles: $(tail -3 "$TMP/prod_why");"
    "$PYTHON" -I "$PROGRAM" --producers /no/such/file.json -o "$TMP/p.csv" "$DATA/month-axis.pdf" 2>"$TMP/p.err" &&
        why="$why a missing file accepted;"
    grep -qF 'error: --producers: cannot read /no/such/file.json' "$TMP/p.err" || why="$why no error for a missing file;"
    echo '{"format": "pdf-habits-config", "version": 1, "producers": {}}' >"$TMP/empty.json"
    "$PYTHON" -I "$PROGRAM" --producers "$TMP/empty.json" -o "$TMP/p.csv" "$DATA/month-axis.pdf" 2>/dev/null ||
        why="$why an empty configuration refused;"
    "$PYTHON" -I "$PROGRAM" --habits "$TMP/h.json" -o "$TMP/p.csv" "$DATA/Seongmin-PhD-036.pdf" 2>/dev/null
    "$PYTHON" -I -c 'import json, sys; g = json.load(open(sys.argv[1]))["graphs"][0]["habit"]["producer_profile"]; sys.exit(0 if g and g["routes"] == ["plotly firefox"] else 1)' \
        "$TMP/h.json" || why="$why the habit record names no profile;"
    "$PYTHON" -I "$PROGRAM" -o "$TMP/p1.csv" "$DATA/2510.19281v2-013.pdf" 2>/dev/null
    "$PYTHON" -I "$PROGRAM" --producers none -o "$TMP/p0.csv" "$DATA/2510.19281v2-013.pdf" 2>/dev/null
    sed -n 2p "$TMP/p1.csv" | grep -q ',0.973,286,' || why="$why digits with the profile: $(sed -n 2p "$TMP/p1.csv");"
    sed -n 2p "$TMP/p0.csv" | grep -q ',0.972885,285.579,' || why="$why digits with none: $(sed -n 2p "$TMP/p0.csv");"
    "$PYTHON" -I "$PROGRAM" -o "$TMP/pv.csv" "$DATA/mpl-twin-axes.pdf" 2>"$TMP/pv.err"
    grep -qF 'its producer profile was measured with versions 3.6.3, 3.10.1; this PDF has 3.11.2; its accuracy and habits may differ' \
        "$TMP/pv.err" || why="$why no version warning: $(head -c 300 "$TMP/pv.err");"
    if [ -z "$why" ]; then
        passed=$((passed + 1))
        [ "$verbose" -eq 1 ] && printf 'ok    %4ds  %s\n' 0 "$name"
    else
        failed=$((failed + 1))
        failed_names="$failed_names  $name
"
        printf 'FAIL  %4ds  %s\n      %s\n' 0 "$name" "$why"
    fi
}

# t_dev_speed: the tools that shorten a fix (tests/README.md): the call
# record and the watch (devtools/calls.py), the case index's changed
# functions (case_index.py), and the stage cache (stages/stage_cache.py)
t_dev_speed() {
    local name='fix speed tools: PDFPOINTS_CALLS records the functions run and those that returned something, output unchanged; PDFPOINTS_WATCH prints a named function call and its result; case_index.py finds the def round a changed line and the functions reading a changed constant; the stage cache (PDFPOINTS_STAGE_CACHE) keeps a page and reads it back with the same output'
    take_case "$name" || return
    [ "$update" -eq 1 ] && return
    local why="" pdf=$DATA/month-axis.pdf root
    root=$(dirname "$PROGRAM")
    "$PYTHON" -I "$PROGRAM" "$pdf" -o "$TMP/dv0.csv" 2>/dev/null
    PDFPOINTS_CALLS="$TMP/calls" "$PYTHON" -I "$PROGRAM" "$pdf" -o "$TMP/dv1.csv" 2>/dev/null
    cmp -s "$TMP/dv0.csv" "$TMP/dv1.csv" || why="$why output changed by PDFPOINTS_CALLS;"
    "$PYTHON" -c '
import glob, json, sys
d = json.load(open(glob.glob(sys.argv[1] + "/*.json")[0]))
assert "pdfpoints/pipeline.py:extract_page" in d["called"], "extract_page not recorded"
assert "pdfpoints/stages/graphs.py:find_page_graphs" in d["fired"], "find_page_graphs did not fire"
' "$TMP/calls" 2>"$TMP/dv.err" || why="$why calls: $(tail -1 "$TMP/dv.err");"
    PDFPOINTS_WATCH=stages.graphs.find_page_graphs "$PYTHON" -I "$PROGRAM" "$pdf" -o "$TMP/dv2.csv" 2>"$TMP/dv2.err"
    grep -q '^\[watch\] stages.graphs.find_page_graphs(.*) -> \[graph(' "$TMP/dv2.err" || why="$why no watch line;"
    "$PYTHON" -c '
import sys
sys.path.insert(0, sys.argv[1])
import case_index as c
src = "_LIMIT = 3\n\ndef f(x):\n    return x > _LIMIT\n\ndef g(y):\n    def h():\n        return y\n    return h()\n"
assert c._changed_in(src, {4}, "m.py") == {"m.py:f"}, c._changed_in(src, {4}, "m.py")
assert c._changed_in(src, {8}, "m.py") == {"m.py:g.<locals>.h"}, c._changed_in(src, {8}, "m.py")
assert c._changed_in(src, {1}, "m.py") == {"m.py:f"}, c._changed_in(src, {1}, "m.py")
' "$HERE" 2>"$TMP/dv.err" || why="$why case_index: $(tail -1 "$TMP/dv.err");"
    PDFPOINTS_PAGE_CACHE= PDFPOINTS_STAGE_CACHE="$TMP/stages" "$PYTHON" -I "$PROGRAM" "$pdf" -o "$TMP/dv3.csv" 2>/dev/null
    ls "$TMP/stages/"*.pkl >/dev/null 2>&1 || why="$why no stage cache file;"
    PDFPOINTS_PAGE_CACHE= PDFPOINTS_STAGE_CACHE="$TMP/stages" PDFPOINTS_STAGE_CACHE_CHECK=1 "$PYTHON" -I "$PROGRAM" "$pdf" \
        -o "$TMP/dv4.csv" 2>"$TMP/dv4.err" || why="$why stage cache check: $(tail -1 "$TMP/dv4.err");"
    PDFPOINTS_PAGE_CACHE= PDFPOINTS_STAGE_CACHE="$TMP/stages" "$PYTHON" -I "$PROGRAM" "$pdf" -o "$TMP/dv5.csv" 2>/dev/null
    cmp -s "$TMP/dv0.csv" "$TMP/dv5.csv" || why="$why output changed on a stage cache hit;"
    if [ -z "$why" ]; then
        passed=$((passed + 1))
        [ "$verbose" -eq 1 ] && printf 'ok    %4ds  %s\n' 0 "$name"
    else
        failed=$((failed + 1))
        failed_names="$failed_names  $name
"
        printf 'FAIL  %4ds  %s\n' 0 "$name"
        echo "      $why"
    fi
}

# t_help: the --help text must be the usage text README.md gives
t_help() {
    local name='--help: the same text as the usage block of README.md'
    take_case "$name" || return
    [ "$update" -eq 1 ] && return
    # (the indented block from "usage:" to the first line not indented)
    awk '/^    usage:/ { on = 1 } on && !/^    / && !/^$/ { exit } on' \
        "$(dirname "$PROGRAM")/README.md" | sed 's/^    //' | sed -e :a -e '/^\n*$/{$d;N;ba' -e '}' >"$TMP/help_readme"
    "$PYTHON" -I "$PROGRAM" --help >"$TMP/help_now" 2>&1
    if diff "$TMP/help_readme" "$TMP/help_now" >"$TMP/why"; then
        passed=$((passed + 1))
        [ "$verbose" -eq 1 ] && printf 'ok    %4ds  %s\n' 0 "$name"
    else
        failed=$((failed + 1))
        failed_names="$failed_names  $name
"
        printf 'FAIL  %4ds  %s\n' 0 "$name"
        sed 's/^/      /' "$TMP/why"
    fi
}

# t_expected: labels off the scale of the others (tests/check_expected.py)
t_expected() {
    local name='labels off the scale of the others: read as the number expected where their shape allows it, dropped when of another kind, else left (tests/check_expected.py)'
    take_case "$name" || return
    [ "$update" -eq 1 ] && return
    local root
    root=$(dirname "$PROGRAM")
    if "$PYTHON" "$root/tests/check_expected.py" "$root" >"$TMP/why" 2>&1; then
        passed=$((passed + 1))
        [ "$verbose" -eq 1 ] && printf 'ok    %4ds  %s\n' 0 "$name"
    else
        failed=$((failed + 1))
        failed_names="$failed_names  $name
"
        printf 'FAIL  %4ds  %s\n' 0 "$name"
        sed 's/^/      /' "$TMP/why"
    fi
}

# t_thresholds: docs/THRESHOLDS.md is the catalogue of thresholds as the
# program has it now, and PDFPOINTS_SET changes one for a run
t_thresholds() {
    local name='thresholds as data: docs/THRESHOLDS.md is current (python3 -m pdfpoints.thresholds --markdown); the constants keep every ordering; PDFPOINTS_SET changes a threshold for one run (noted on stderr), clamps one that would break an ordering to its partner, and refuses an unknown or ambiguous name'
    take_case "$name" || return
    [ "$update" -eq 1 ] && return
    local root ok=1
    root=$(dirname "$PROGRAM")
    : >"$TMP/why"
    "$PYTHON" -I -c 'import sys; sys.path.insert(0, sys.argv[1]); from pdfpoints.thresholds import markdown; sys.stdout.write(markdown())' \
        "$root" >"$TMP/thresholds_now" 2>&1
    diff "$root/docs/THRESHOLDS.md" "$TMP/thresholds_now" >>"$TMP/why" || ok=0
    PDFPOINTS_SET="normalise.words._SUB_MAX=0.4" "$PYTHON" -I "$PROGRAM" -o "$TMP/set.csv" "$DATA/2411.16433v1-066.pdf" 2>"$TMP/set_err"
    grep -qF 'note: pdfpoints.normalise.words._SUB_MAX = 0.4 (was 0.8)' "$TMP/set_err" ||
        { echo "no note of the change:"; cat "$TMP/set_err"; } >>"$TMP/why"
    grep -qF 'note: pdfpoints.normalise.words._SUB_MAX' "$TMP/set_err" || ok=0
    "$PYTHON" -I -c 'import sys; sys.path.insert(0, sys.argv[1]); from pdfpoints.thresholds import broken_orderings; b = broken_orderings(); print(b) if b else None; sys.exit(1 if b else 0)' \
        "$root" >>"$TMP/why" 2>&1 || { ok=0; echo "the constants break an ordering"; } >>"$TMP/why"
    PDFPOINTS_SET="shapes._RECT_ASPECT=0.9" "$PYTHON" -I "$PROGRAM" -o "$TMP/set4.csv" "$DATA/month-axis.pdf" 2>"$TMP/set_err4"
    grep -qF 'note: pdfpoints.shapes._RECT_ASPECT = 0.85 (was 0.9) (kept at or below shapes._SQUARE_ASPECT)' "$TMP/set_err4" ||
        { ok=0; echo "ordering not kept:"; cat "$TMP/set_err4"; } >>"$TMP/why"
    PDFPOINTS_SET="_NO_SUCH_PT=1" "$PYTHON" -I "$PROGRAM" -o "$TMP/set2.csv" "$DATA/2411.16433v1-066.pdf" 2>"$TMP/set_err2"
    grep -qF 'error: PDFPOINTS_SET: no threshold _NO_SUCH_PT' "$TMP/set_err2" ||
        { ok=0; echo "unknown name not refused:"; cat "$TMP/set_err2"; } >>"$TMP/why"
    PDFPOINTS_SET="_PAIR_GAP_FRAC=0.1" "$PYTHON" -I "$PROGRAM" -o "$TMP/set3.csv" "$DATA/2411.16433v1-066.pdf" 2>"$TMP/set_err3"
    grep -qF 'give the module' "$TMP/set_err3" ||
        { ok=0; echo "ambiguous name not refused:"; cat "$TMP/set_err3"; } >>"$TMP/why"
    if [ "$ok" -eq 1 ]; then
        passed=$((passed + 1))
        [ "$verbose" -eq 1 ] && printf 'ok    %4ds  %s\n' 0 "$name"
    else
        failed=$((failed + 1))
        failed_names="$failed_names  $name
"
        printf 'FAIL  %4ds  %s\n' 0 "$name"
        sed 's/^/      /' "$TMP/why"
    fi
}


# t_records: the record of why each graph exists names the step behind a
# change: the small bar charts sharing one y scale gone, their lines (made
# by shared_panels) are what the record misses
t_records() {
    local name='the record of why each graph exists (PDFPOINTS_WHY): with the row of small bar charts no longer sharing a scale (graphs.sharing._ROW_STEP=0), the difference from 2411.16433v1-066.why names the step that made them, shared_panels'
    take_case "$name" || return
    [ "$update" -eq 1 ] && return
    PDFPOINTS_SET="graphs.sharing._ROW_STEP=0" PDFPOINTS_WHY="$TMP/record_set" "$PYTHON" -I "$PROGRAM" \
        -o "$TMP/records.csv" "$DATA/2411.16433v1-066.pdf" 2>/dev/null
    diff "$TMP/record_set" "$DATA/2411.16433v1-066.why" >"$TMP/record_diff"
    if grep -qF '> page 1 graph 1: shared_panels; x: tickless, nominal, 4 labels; y: ticks, linear, 0 labels, shared' \
            "$TMP/record_diff" && ! grep -q '^<.*shared_panels' "$TMP/record_diff"; then
        passed=$((passed + 1))
        [ "$verbose" -eq 1 ] && printf 'ok    %4ds  %s\n' 0 "$name"
    else
        failed=$((failed + 1))
        failed_names="$failed_names  $name
"
        printf 'FAIL  %4ds  %s\n' 0 "$name"
        sed 's/^/      /' "$TMP/record_diff"
    fi
}

# t_output_options: a csv file per graph, -o, --dir and --namecol
# (2610.25798v1-013, two graphs on page 1, axes titled Transmit Power of BS
# (dBm) and CRLB)
t_output_options() {
    local name='a csv file per graph, INPUT_PAGE_GRAPH.csv, in the current directory or --dir, nothing on stdout; -o FILE holds those files one after another and no file per graph is written; --dir also takes -o and -meta files; --individual is no longer an option; --namecol names x_coord and y_coord after the axis titles (small words such as of and per left out, four words at most) in each graph header'
    take_case "$name" || return
    [ "$update" -eq 1 ] && return
    local pdf="$DATA/2610.25798v1-013.pdf" ref=2610.25798v1-013
    local d="$TMP/outdir" why="" g
    rm -rf "$d" "$TMP/cwd"
    mkdir "$TMP/cwd"
    (cd "$TMP/cwd" && "$PYTHON" -I "$PROGRAM" "$pdf" >"$TMP/stdout_files" 2>/dev/null)
    [ -s "$TMP/stdout_files" ] && why="$why output on stdout;"
    for g in 1_1 1_2; do
        cmp -s "$TMP/cwd/${ref}_$g.csv" "$DATA/${ref}_$g.csv" || why="$why ${ref}_$g.csv in the current directory;"
    done
    [ "$(ls "$TMP/cwd" | wc -l)" -eq 2 ] || why="$why files other than the two graphs: $(ls "$TMP/cwd" | tr '\n' ' ');"
    "$PYTHON" -I "$PROGRAM" --dir "$d" -meta m.csv "$pdf" 2>/dev/null
    [ -f "$d/m.csv" ] || why="$why -meta not in --dir;"
    for g in 1_1 1_2; do
        cmp -s "$d/${ref}_$g.csv" "$DATA/${ref}_$g.csv" || why="$why --dir ${ref}_$g.csv;"
    done
    rm -rf "$d"
    "$PYTHON" -I "$PROGRAM" --dir "$d" -o all.csv "$pdf" 2>/dev/null
    cmp -s "$d/all.csv" <(joined "$ref") || why="$why -o file not the graph files one after another;"
    [ "$(ls "$d" | wc -l)" -eq 1 ] || why="$why files beside the -o file: $(ls "$d" | tr '\n' ' ');"
    "$PYTHON" -I "$PROGRAM" --individual --dir "$d" "$pdf" >/dev/null 2>&1 && why="$why --individual accepted;"
    "$PYTHON" -I "$PROGRAM" --namecol -o "$TMP/named.csv" "$pdf" 2>/dev/null
    [ "$(grep -c '^page,graph,symbol,series,legend_key,Transmit Power BS (dBm),CRLB,' "$TMP/named.csv")" = 2 ] ||
        why="$why --namecol headers;"
    grep -v '^page,' "$TMP/named.csv" | cmp -s - <(joined "$ref" | grep -v '^page,') || why="$why --namecol rows;"
    "$PYTHON" -I "$PROGRAM" --namecol -o "$TMP/named2.csv" "$DATA/2610.30307v1-003.pdf" 2>/dev/null
    grep '^page,' "$TMP/named2.csv" >"$TMP/named2"
    grep -q '^page,graph,symbol,series,legend_key,x_coord,Installs year (thousands),' "$TMP/named2" &&
        grep -q ',New questions month (thousands),' "$TMP/named2" || why="$why --namecol small words not left out;"
    if [ -z "$why" ]; then
        passed=$((passed + 1))
        [ "$verbose" -eq 1 ] && printf 'ok    %4ds  %s\n' 0 "$name"
    else
        failed=$((failed + 1))
        failed_names="$failed_names  $name
"
        printf 'FAIL  %4ds  %s\n' 0 "$name"
        printf '      %s\n' "$why"
    fi
}

# t_layers: the package's imports go down its layers (tests/check_layers.py)
# t_cases: tests/cases.txt is well formed (tests/check_cases.py)
t_cases() {
    local name='case list: tests/cases.txt well formed, its names unique, the files it names in tests/data, the cases from the user one run at the end and in the docs (tests/check_cases.py)'
    take_case "$name" || return
    [ "$update" -eq 1 ] && return
    if "$PYTHON" -I "$HERE/check_cases.py" "$HERE/cases.txt" >"$TMP/why" 2>&1; then
        passed=$((passed + 1))
        [ "$verbose" -eq 1 ] && printf 'ok    %4ds  %s\n' 0 "$name"
    else
        failed=$((failed + 1))
        failed_names="$failed_names  $name
"
        printf 'FAIL  %4ds  %s\n' 0 "$name"
        sed 's/^/      /' "$TMP/why"
    fi
}

# t_together: pages of different kinds in one document (tests/check_together.py)
t_together() {
    local name='pages read together: eight pages (three y scales, heat maps, a legend of two parts, a ternary plot ...) in one document, in both orders and from the kept stages, give the CSV and JSON each gives alone' f
    take_case "$name" || return
    [ "$update" -eq 1 ] && return
    set --
    for f in 770400a167-006 2308.04785-006 2411.16433v1-211 month-axis mpl-ternary mpl-errorbars mpl-varwidth mpl-twin-axes; do
        set -- "$@" "$DATA/$f.pdf"
    done
    if "$PYTHON" -I "$HERE/check_together.py" "$PROGRAM" "$@" >"$TMP/why" 2>&1; then
        passed=$((passed + 1))
        [ "$verbose" -eq 1 ] && printf 'ok    %4ds  %s\n' 0 "$name"
    else
        failed=$((failed + 1))
        failed_names="$failed_names  $name
"
        printf 'FAIL  %4ds  %s\n' 0 "$name"
        sed 's/^/      /' "$TMP/why" | head -20
    fi
}

t_layers() {
    local name='package layering: every run-time import of pdfpoints goes down its layers (tests/check_layers.py), none up'
    take_case "$name" || return
    [ "$update" -eq 1 ] && return
    if "$PYTHON" -I "$HERE/check_layers.py" "$(dirname "$PROGRAM")" >"$TMP/why" 2>&1; then
        passed=$((passed + 1))
        [ "$verbose" -eq 1 ] && printf 'ok    %4ds  %s\n' 0 "$name"
    else
        failed=$((failed + 1))
        failed_names="$failed_names  $name
"
        printf 'FAIL  %4ds  %s\n' 0 "$name"
        sed 's/^/      /' "$TMP/why"
    fi
}

# t_enlarged: one page of each kind of axis and graph (tests/enlarged.txt)
# reads the same half, 1.25 times and twice as large (tests/check_enlarged.py).
# pikepdf, which scales the pages, is a developer tool: skipped without it.
t_enlarged() {
    local name='pages enlarged and shrunk: 29 kinds of axis and graph (tests/enlarged.txt) give the same points at half, 1.25 times and twice their size (tests/check_enlarged.py; skipped when pikepdf is not installed)'
    take_case "$name" || return
    [ "$update" -eq 1 ] && return
    local t0
    if ! "$PYTHON" -c 'import pikepdf' >/dev/null 2>&1; then
        passed=$((passed + 1))
        printf 'skip  %4ds  %s\n' 0 "$name: pikepdf is not installed"
        return
    fi
    t0=$(date +%s)
    if "$PYTHON" "$HERE/check_enlarged.py" --sample >"$TMP/why" 2>&1; then
        passed=$((passed + 1))
        [ "$verbose" -eq 1 ] && printf 'ok    %4ds  %s\n' $(($(date +%s) - t0)) "$name"
    else
        failed=$((failed + 1))
        failed_names="$failed_names  $name
"
        printf 'FAIL  %4ds  %s\n' $(($(date +%s) - t0)) "$name"
        sed 's/^/      /' "$TMP/why"
    fi
}

# t_rule_counts: how often each rule matches (tests/rule_counts.sh,
# devtools/rule_matches.py), and the drawings and settings pdf-stress makes
# to match one (pdf-stress/match_rules.sh)
t_rule_counts() {
    local name='rule counts: tests/rule_counts.sh finds the rule that reads frame panels in 3650212.3652114-010, needed there, its CSV unchanged by the counting; every rule listed is a function of the package, every hint of pdf-stress names one; a candlestick chart and a plot with two left scales drawn for their rules are matched'
    take_case "$name" || return
    [ "$update" -eq 1 ] && return
    local why="" pdf=$DATA/3650212.3652114-010.pdf root
    root=$(dirname "$PROGRAM")
    "$PYTHON" -I "$PROGRAM" "$pdf" -o "$TMP/rc0.csv" 2>/dev/null
    PDFPOINTS_RULE_MATCHES="$TMP/rc.counts" PDFPOINTS_RULE_LINES=1 "$PYTHON" -I "$PROGRAM" "$pdf" -o "$TMP/rc1.csv" 2>/dev/null
    cmp -s "$TMP/rc0.csv" "$TMP/rc1.csv" || why="$why output changed by the counting;"
    PYTHON="$PYTHON" bash "$root/tests/rule_counts.sh" -j 1 -o "$TMP/rc" --effect 1 "$pdf" >"$TMP/rc.out" 2>&1 ||
        why="$why rule_counts.sh: $(tail -1 "$TMP/rc.out");"
    mkdir -p "$TMP/rc.dir/under"
    cp "$pdf" "$TMP/rc.dir/under/"
    ! PYTHON="$PYTHON" bash "$root/tests/rule_counts.sh" --dir "$TMP/rc.dir" -o "$TMP/rc2" >"$TMP/rc.out" 2>&1 &&
        grep -q 'no PDFs found' "$TMP/rc.out" || why="$why --dir looked under its directory;"
    grep -q 'detect_frame_panel_axes.1.*changed$' "$TMP/rc/effect.tsv" || why="$why detect_frame_panel_axes not needed;"
    grep -q '_price_days$' "$TMP/rc/unmatched.txt" || why="$why _price_days not listed as unmatched;"
    ! grep -m 1 '(no such' "$TMP/rc/rules.tsv" >"$TMP/rc.err" || why="$why rules.tsv: $(cut -f2 "$TMP/rc.err") is gone;"
    "$PYTHON" -c '
import sys
sys.path.insert(0, sys.argv[1] + "/pdf-stress/src")
import dims, rule_drawings, rule_hints, stress
known = {ln.split("\t")[1].split(":")[1] for ln in open(sys.argv[1] + "/pdfpoints/devtools/rules.tsv") if ln[0] != "#"}
named = set(rule_hints.KNOWN) | set(rule_hints.HINTS) | {r for rs, _ in rule_drawings.DRAWINGS.values() for r in rs}
assert named <= known, f"no rules: {sorted(named - known)}"
for e in [e for es in rule_hints.HINTS.values() for e in es] + [e for _, e in rule_hints.KNOWN.values()]:
    for r in stress.parse_dims(e).get("route", []):
        assert any(q == r or q.startswith(r + "/") for q in dims.ROUTES), f"no route {r}"
rule_drawings.draw("candles", 0, sys.argv[2])
rule_drawings.draw("two-left-scales", 0, sys.argv[3])
' "$root" "$TMP/candles.pdf" "$TMP/two-scales.pdf" 2>"$TMP/rc.err" || why="$why hints: $(tail -1 "$TMP/rc.err");"
    rm -f "$TMP/rc.counts"
    PDFPOINTS_RULE_MATCHES="$TMP/rc.counts" "$PYTHON" -I "$PROGRAM" "$TMP/candles.pdf" -o "$TMP/rc2.csv" 2>/dev/null
    grep -q ':_price_days.1.1.' "$TMP/rc.counts" || why="$why the candlestick chart matched no _price_days;"
    # (a rule that changes only the graphs held in the decisions it is given)
    rm -f "$TMP/rc.counts"
    PDFPOINTS_RULE_MATCHES="$TMP/rc.counts" "$PYTHON" -I "$PROGRAM" "$TMP/two-scales.pdf" -o "$TMP/rc3.csv" 2>/dev/null
    grep -q ':note_decisions.[0-9]*.1.' "$TMP/rc.counts" || why="$why the plot with two left scales matched no note_decisions;"
    if [ -z "$why" ]; then
        passed=$((passed + 1))
        [ "$verbose" -eq 1 ] && printf 'ok    %4ds  %s\n' 0 "$name"
    else
        failed=$((failed + 1))
        failed_names="$failed_names  $name
"
        printf 'FAIL  %4ds  %s\n' 0 "$name"
        printf '      %s\n' "$why"
    fi
}

# t_pdf_stress: pdf-stress (pdf-stress/SPEC.md) - its comparer and
# reporter with faults injected into a fake pdfgraph2csv output, every fault
# found as its difference class (--selftest: no plotting tool needed), and
# its copies current: pdf-habits.sh's run_p2c.py and extract.py, and
# README's Options made from --help (sync.py --check)
t_pdf_stress() {
    local name='pdf-stress: the comparer finds each injected fault (--selftest); its copies of pdf-habits programs and its README Options are current'
    take_case "$name" || return
    [ "$update" -eq 1 ] && return
    local root
    root=$(cd "$HERE/.." && pwd)
    if "$PYTHON" -I "$root/pdf-stress/src/stress.py" --selftest >"$TMP/why" 2>&1 &&
       "$PYTHON" -I "$root/pdf-stress/sync.py" --check >>"$TMP/why" 2>&1; then
        passed=$((passed + 1))
        [ "$verbose" -eq 1 ] && printf 'ok    %4ds  %s\n' 0 "$name"
    else
        failed=$((failed + 1))
        failed_names="$failed_names  $name
"
        printf 'FAIL  %4ds  %s\n' 0 "$name"
        grep -v ' ok$' "$TMP/why" | sed 's/^/      /'
    fi
}

# t_json: --json on a few cases (tests/check_json.py): each document valid
# against docs/output.schema.json, its points the same as the CSV of the
# same run, and the document the same as its snapshot in tests/data/json/
# (run time, memory and the command line left out); --update rewrites the
# snapshots.  Also --dir writes one document, INPUT.json, and no csv.
t_json() {
    local name='json output (--json): documents valid against docs/output.schema.json, their points those of the CSV, the same as their snapshots (a step line with censor ticks, a forest plot with --errbars --internal, two graphs with legends, a twin scale, polar bars, euro and pound labels, a month axis, hexbins valued by their colour bar, a lattice of three panels, a record each); one document, DIR/INPUT.json with --dir (no csv), else on stdout; --redraw writes all that a redrawing needs'
    take_case "$name" || return
    local t0 why="" spec f opts got d
    t0=$(date +%s)
    for spec in "mpl-kaplan-meier" "mpl-forest --errbars --internal" "2610.25798v1-013" \
                "mpl-twin-axes" "mpl-polar-bars" "mpl-tick-currency" "month-axis" "mpl-hexbin" \
                "Teaching-disciplined-softdev-009"; do
        f=${spec%% *}
        opts=""
        [ "$f" != "$spec" ] && opts=${spec#* }
        # shellcheck disable=SC2086
        if [ "$update" -eq 1 ]; then
            "$PYTHON" -I "$HERE/check_json.py" "$PROGRAM" "$DATA/$f.pdf" "$DATA/json/$f.json" --update -- $opts >/dev/null
        elif ! got=$("$PYTHON" -I "$HERE/check_json.py" "$PROGRAM" "$DATA/$f.pdf" "$DATA/json/$f.json" -- $opts); then
            why="$why $f: $got;"
        fi
    done
    [ "$update" -eq 1 ] && return
    d="$TMP/jsondir"
    rm -rf "$d"
    "$PYTHON" -I "$PROGRAM" --json --dir "$d" "$DATA/2610.25798v1-013.pdf" 2>/dev/null
    [ -f "$d/2610.25798v1-013.json" ] || why="$why --dir without INPUT.json;"
    ls "$d"/*.csv >/dev/null 2>&1 && why="$why --json wrote a csv;"
    "$PYTHON" -I "$PROGRAM" --json "$DATA/2610.25798v1-013.pdf" 2>/dev/null >"$TMP/json_stdout"
    grep -q '"format"' "$TMP/json_stdout" || why="$why no document on stdout without -o or --dir;"
    "$PYTHON" -I "$PROGRAM" --json --meta-only -meta m.csv "$DATA/month-axis.pdf" >/dev/null 2>&1 &&
        why="$why --meta-only with --json accepted;"
    # --redraw: json by itself, csv files and meta data with -meta
    f="$DATA/2304_10304v3-005.pdf"
    "$PYTHON" -I "$PROGRAM" --redraw -o "$d/r.json" "$f" 2>/dev/null
    for got in '"line_style"' '"dash"' '"line_width"' '"pdf_x"' '"symbol_size"' '"plot_box"'; do
        grep -q -- "$got" "$d/r.json" || why="$why --redraw without $got;"
    done
    grep -q 'dash-dot' "$d/r.json" || why="$why --redraw without a dash-dot line;"
    "$PYTHON" -I "$PROGRAM" --redraw --dir "$d" -meta "$d/r-meta.csv" "$f" 2>/dev/null
    head -1 "$d/2304_10304v3-005_1_1.csv" 2>/dev/null | grep -q 'line_style.*pdf_x' || why="$why --redraw -meta without its csv columns;"
    if [ -z "$why" ]; then
        passed=$((passed + 1))
        [ "$verbose" -eq 1 ] && printf 'ok    %4ds  %s\n' $(( $(date +%s) - t0 )) "$name"
    else
        failed=$((failed + 1))
        failed_names="$failed_names  $name
"
        printf 'FAIL  %4ds  %s\n      %s\n' $(( $(date +%s) - t0 )) "$name" "$why"
    fi
}

# t_types: mypy over pdfpoints/ with the settings in mypy.ini (record keys
# against pdfpoints/model/, --check-untyped-defs).  mypy is a developer
# tool (requirements-dev.txt): without it the case is skipped and counted
# as passed, so the suite needs nothing beyond requirements.txt.
t_types() {
    local name='static types: mypy finds no error in pdfpoints, record keys included, and reports five broken facts (a needless test of a size, a misspelt shape ...); no fallback that does nothing (skipped when mypy is not installed)'
    take_case "$name" || return
    [ "$update" -eq 1 ] && return
    local root t0
    root=$(dirname "$PROGRAM")
    if ! "$PYTHON" -m mypy --version >/dev/null 2>&1; then
        passed=$((passed + 1))
        printf 'skip  %4ds  %s\n' 0 "$name: mypy is not installed"
        return
    fi
    t0=$(date +%s)
    # (and the facts the types hold do their work: a needless test of a text
    # size, a misspelt shape and direction, a size not made by above_0, a
    # turn of 45, a copy (of a text, path, mark or axis) given a field there is not
    # or a point for a box, an empty dict that says not what it holds and a
    # side of 2 are each reported; then the fallbacks mypy says nothing of)
    cat >"$TMP/facts.py" <<'EOF'
from pdfpoints.geometry import frame_rect
from pdfpoints.model import Axis, Orient, Path, Side, Symbol, Text, axis_copy, text_copy


def needless(t: Text, s: Symbol, p: Path, a: Axis) -> float:
    if s.shape == "sqare":
        return 0.0
    k: Orient = "z"
    frame_rect((0.0, 0.0, 1.0, 1.0), 45)
    Text(text=k, idx=0, p0=(0.0, 0.0), p1=(1.0, 0.0), size=9.5)
    t.replace(sise=t.size)
    text_copy(t, bbox=t.p0)
    p.replace(fil=True)
    s.replace(floor_y=1.0)
    axis_copy(a, low=1.0)
    seen = {}
    side: Side = 2
    return t.size or 1.0
EOF
    if (cd "$root" && "$PYTHON" -m mypy --config-file mypy.ini --cache-dir "$TMP/mypy_cache" &&
        MYPYPATH=$root "$PYTHON" -m mypy --config-file mypy.ini --cache-dir "$TMP/mypy_cache" "$TMP/facts.py" >"$TMP/facts.out" 2>&1
        [ "$(grep -c '/facts.py:[0-9]*: error' "$TMP/facts.out")" -eq 14 ] || { echo "the facts of the types not all checked:"; cat "$TMP/facts.out"; exit 1; }
        "$PYTHON" tests/check_fallbacks.py && "$PYTHON" tests/check_units.py) >"$TMP/mypy.out" 2>&1; then
        passed=$((passed + 1))
        [ "$verbose" -eq 1 ] && printf 'ok    %4ds  %s\n' $(( $(date +%s) - t0 )) "$name"
    else
        failed=$((failed + 1))
        failed_names="$failed_names  $name
"
        printf 'FAIL  %4ds  %s\n' $(( $(date +%s) - t0 )) "$name"
        sed 's/^/      /' "$TMP/mypy.out"
    fi
}

# t_rules: tests/check_rules.py, the rules small functions keep whatever
# they are given, on random input (the same each time).  hypothesis is a
# developer tool (requirements-dev.txt): without it the case is skipped.
t_rules() {
    local name='rules on random input: the readers of text never fail, boxes and points keep to their meaning, each scale undoes itself, a copy takes the fields of its record (skipped when hypothesis is not installed)'
    take_case "$name" || return
    [ "$update" -eq 1 ] && return
    local t0
    if ! "$PYTHON" -c 'import hypothesis' 2>/dev/null; then
        passed=$((passed + 1))
        printf 'skip  %4ds  %s\n' 0 "$name: hypothesis is not installed"
        return
    fi
    t0=$(date +%s)
    if (cd "$(dirname "$PROGRAM")" && "$PYTHON" tests/check_rules.py) >"$TMP/rules.out" 2>&1; then
        passed=$((passed + 1))
        [ "$verbose" -eq 1 ] && printf 'ok    %4ds  %s\n' $(( $(date +%s) - t0 )) "$name"
    else
        failed=$((failed + 1))
        failed_names="$failed_names  $name
"
        printf 'FAIL  %4ds  %s\n' $(( $(date +%s) - t0 )) "$name"
        sed 's/^/      /' "$TMP/rules.out"
    fi
}

# t_model_checks: PDFPOINTS_CHECK_MODEL checks the records after every step
# against pdfpoints/model/: bad records are refused with the step named,
# and two small cases run with the checks on give their usual output
t_model_checks() {
    local name='record checks (PDFPOINTS_CHECK_MODEL): a box held as a list, an undeclared key, a missing core key, a size of 0, a misspelt shape, a colour over 1 and an axis running backwards are refused with the step named; two small cases checked after every step give their usual output'
    take_case "$name" || return
    [ "$update" -eq 1 ] && return
    local t0 why="" f got
    t0=$(date +%s)
    got=$(cd "$(dirname "$PROGRAM")" && PDFPOINTS_CHECK_MODEL=1 "$PYTHON" -I -c '
import sys
sys.path.insert(0, ".")
from pdfpoints.model import check_step
base = {"text": "a", "idx": 1, "p0": (0, 0), "p1": (1, 0), "size": 9}
for bad in (dict(base, bbox=[0, 0, 1, 1]), dict(base, colour=1), {k: v for k, v in base.items() if k != "p1"}):
    try:
        check_step("normaliser demo", texts=[bad])
        print("accepted")
    except (TypeError, KeyError) as e:
        print(type(e).__name__, e)
from pdfpoints.model import LabelPairs, Symbol, above_0, check_records
ok = {"orient": "x", "ticks": LabelPairs.of([]), "labels": [], "has_line": True, "tick_pos": [], "tick_len": 0.0, "pos": 0.0, "lo": 0.0, "hi": 9.0, "map": {"kind": "linear", "a": 1.0, "b": 0.0, "n": 2, "resid": 0.0, "range": 1.0}}
for try_ in (lambda: above_0(0.0), lambda: check_step("demo", texts=[dict(base, size=0.0)]),
             lambda: check_step("demo", symbols=[Symbol(shape="sqare", cx=0.0, cy=0.0)]),
             lambda: check_step("demo", symbols=[Symbol(shape="circle", cx=0.0, cy=0.0, rgb=(2.0, 0.0, 0.0))]),
             lambda: check_records("axis", [ok], "demo"), lambda: check_records("axis", [dict(ok, lo=99.0)], "demo"),
             *(lambda bad=bad: check_records("axis", [dict(ok, **bad)], "demo") for bad in (
                 {"tick_pos": [3.0, 2.0]}, {"pos": float("nan")}, {"map": dict(ok["map"], a=0.0)},
                 {"map": dict(ok["map"], kind="piecewise", pieces=[(5.0, 1.0, 0.0), (4.0, 1.0, 1.0)])}))):
    try:
        try_()
        print("fact accepted")
    except (TypeError, ValueError) as e:
        print("fact", type(e).__name__)
' 2>&1)
    [ "$(grep '^fact' <<<"$got" | tr '\n' ' ')" = "fact ValueError fact TypeError fact TypeError fact TypeError fact accepted fact ValueError fact ValueError fact ValueError fact ValueError fact ValueError " ] ||
        why="$why facts: $(grep '^fact' <<<"$got" | tr '\n' ' ');"
    case "$got" in *"TypeError normaliser demo: text record key 'bbox' holds list"*) ;; *) why="$why bbox list not refused;" ;; esac
    case "$got" in *"undeclared keys ['colour']"*) ;; *) why="$why undeclared key not refused;" ;; esac
    case "$got" in *"without its keys ['p1']"*) ;; *) why="$why missing p1 not refused;" ;; esac
    for f in month-axis mpl-twin-axes; do
        if ! PDFPOINTS_CHECK_MODEL=1 "$PYTHON" -I "$PROGRAM" -o "$TMP/ck.csv" "$DATA/$f.pdf" 2>"$TMP/ck.err"; then
            why="$why $f: $(tail -1 "$TMP/ck.err");"
        elif ! cmp -s "$TMP/ck.csv" <(joined "$f"); then
            why="$why $f: output differs;"
        fi
    done
    if [ -z "$why" ]; then
        passed=$((passed + 1))
        [ "$verbose" -eq 1 ] && printf 'ok    %4ds  %s\n' $(( $(date +%s) - t0 )) "$name"
    else
        failed=$((failed + 1))
        failed_names="$failed_names  $name
"
        printf 'FAIL  %4ds  %s\n      %s\n' $(( $(date +%s) - t0 )) "$name" "$why"
    fi
}

# t_typeguard: a few small cases run with every annotated call checked as it
# runs (PDFPOINTS_TYPEGUARD: typeguard's import hook on pdfpoints).  typeguard
# is a developer tool (requirements-dev.txt): without it the case is
# skipped and counted as passed.  (The whole suite can be run that way:
# PDFPOINTS_TYPEGUARD=1 tests/run_tests.sh.)
t_typeguard() {
    local name='run-time types: typeguard finds no call against its annotations in 30 small cases, the first six, one for each program whose test PDFs are quick to check that way, AD1200437-035 (a form naming no Producer) and BayesianModelsCog_ReverseEngMind-114 (an axis moved to a twin frame keeps its kind of ticks), whose output is unchanged (skipped when typeguard is not installed)'
    take_case "$name" || return
    [ "$update" -eq 1 ] && return
    local t0 why="" f
    if ! "$PYTHON" -c "import typeguard" >/dev/null 2>&1; then
        passed=$((passed + 1))
        printf 'skip  %4ds  %s\n' 0 "$name: typeguard is not installed"
        return
    fi
    t0=$(date +%s)
    # (the first six, then one PDF of each program that wrote the test PDFs,
    # the fastest under typeguard that gives points and is run with no
    # options: 2026-12-14)
    for f in month-axis mpl-twin-axes 418878main_FSWC_Final_Report-031 Sovinsky-paper-017 \
             jordan-teh-026 ESEUR-013 2014_JPL-State_of_SW_Jun-29-031 2355585.2355594-027 \
             BEHROOZI_PhD-107 BanditAlgorithms_book-102 EarlyComputerIndustry-065 Employee_Retention_and_Turnover-239 \
             Ernkvist_PhD-109 PhysRevResearch.3.033169-009 Schalken_PhD-057 \
             boxer-15 dm-book-640 experimental_psychology-book-450 gordon_cpu-014 \
             habits-direct-d2 habits-wkhtmltopdf issta21-004 \
             prob-book-057 ssrn-1029383-026 ssrn-305481-031 \
             synthetic-line-plus w11093-031 w21074-042 zheng-phd-143 AD1200437-035 \
             BayesianModelsCog_ReverseEngMind-114; do
        # (no file is written for a page with no graph, AD1200437-035: none
        # left from the PDF before, and none compared as no output)
        rm -f "$TMP/tg.csv"
        if ! PDFPOINTS_TYPEGUARD=1 "$PYTHON" -I "$PROGRAM" -o "$TMP/tg.csv" "$DATA/$f.pdf" 2>"$TMP/tg.err"; then
            why="$why $f: exit status $?;"
        elif grep -q "TypeCheckError\|could not be analysed" "$TMP/tg.err"; then
            why="$why $f: $(grep -m1 "TypeCheckError\|could not be analysed" "$TMP/tg.err");"
        elif ! cmp -s <(cat "$TMP/tg.csv" 2>/dev/null) <(joined "$f"); then
            why="$why $f: output differs;"
        fi
    done
    if [ -z "$why" ]; then
        passed=$((passed + 1))
        [ "$verbose" -eq 1 ] && printf 'ok    %4ds  %s\n' $(( $(date +%s) - t0 )) "$name"
    else
        failed=$((failed + 1))
        failed_names="$failed_names  $name
"
        printf 'FAIL  %4ds  %s\n      %s\n' $(( $(date +%s) - t0 )) "$name" "$why"
    fi
}

# t_margins: the margin recorder (PDFPOINTS_MARGINS, tests/margins.sh), a
# developer tool: two copies of one PDF in different directories get
# names of their own and are matched as routes of one source; recording
# leaves the output unchanged; the margins file holds pages, page
# properties, histograms and a threshold followed into a function it is
# passed to; --verify and the summary write their files
t_margins() {
    local name='margin recorder: tests/margins.sh on two copies of month-axis records pages, page properties, measured values and thresholds passed as arguments, leaves the output unchanged, and writes the verify file and the summary tables'
    take_case "$name" || return
    [ "$update" -eq 1 ] && return
    local t0 why="" d="$TMP/mg" m
    t0=$(date +%s)
    mkdir -p "$TMP/mgpdf/a" "$TMP/mgpdf/b"
    cp "$DATA/month-axis.pdf" "$TMP/mgpdf/a/"
    cp "$DATA/month-axis.pdf" "$TMP/mgpdf/b/"
    PYTHON="$PYTHON" "$HERE/margins.sh" -j 1 -d "$d" -o "$TMP/mg.md" --verify -n 1 \
        "$TMP/mgpdf/a/month-axis.pdf" "$TMP/mgpdf/b/month-axis.pdf" 2>"$TMP/mg.err" || why="$why exit status $?;"
    for m in a@month-axis b@month-axis; do
        [ -f "$d/$m.margins.csv" ] || { why="$why no $m.margins.csv;"; continue; }
        cmp -s "$d/$m.csv" <(joined month-axis) || why="$why $m: output differs;"
        grep -q '^feature,1,res,' "$d/$m.margins.csv" || why="$why $m: no page resolution;"
        grep -q '^feature,1,tick,' "$d/$m.margins.csv" || why="$why $m: no tick length;"
        grep -q '^margin,1,.*,argument,' "$d/$m.margins.csv" || why="$why $m: no threshold passed as an argument;"
        grep -q '^margin,1,.*,-*[0-9]*:[0-9]*$' "$d/$m.margins.csv" || why="$why $m: no histogram;"
        [ "$(wc -l <"$d/$m.verify.csv" 2>/dev/null || echo 0)" -ge 2 ] || why="$why $m: no verify rows;"
    done
    grep -q '^## 4. Routes of one source' "$TMP/mg.md" || why="$why no summary;"
    grep -q '1 of them drawn by more than one route' "$TMP/mg.md" || why="$why copies not matched;"
    [ -f "$d/tables/scaling.tsv" ] || why="$why no tables;"
    if [ -z "$why" ]; then
        passed=$((passed + 1))
        [ "$verbose" -eq 1 ] && printf 'ok    %4ds  %s\n' $(( $(date +%s) - t0 )) "$name"
    else
        failed=$((failed + 1))
        failed_names="$failed_names  $name
"
        printf 'FAIL  %4ds  %s\n      %s\n' $(( $(date +%s) - t0 )) "$name" "$why"
    fi
}

# t_roles: the role record (PDFPOINTS_ROLES, pdfpoints/devtools/roles.py), a
# developer tool: recording leaves the output unchanged, the axes stage
# claims its axis lines, ticks and tick labels, the title is claimed, the
# line legend labels are matched, and the summary is written
# t_scaled: thresholds worked out page by page (PDFPOINTS_SCALED,
# pdfpoints/devtools/scaled.py), a developer tool: a form that gives each threshold
# its own value, an ordering already kept and a derived count already equal
# leave the output unchanged; the log holds the page values and the
# thresholds set; a form scaling a tolerance with the page's line width
# sets it to that width; an unknown threshold or an expression that is not
# allowed is an error.
t_scaled() {
    local name='scaled thresholds: PDFPOINTS_SCALED on month-axis leaves the output unchanged when the forms give the constants, logs page values and thresholds, scales a tolerance with the line width, and refuses unknown names and calls'
    take_case "$name" || return
    [ "$update" -eq 1 ] && return
    local t0 why="" log="$TMP/scaled.log"
    t0=$(date +%s)
    rm -f "$TMP/sc.csv" "$log"
    PDFPOINTS_SCALED_LOG="$log" PDFPOINTS_SCALED='charts.bar_shapes._THICK_STROKE_PT=base,charts.lines.stroked._DASH_GAPS_MIN=charts.lines.stroked._DASHES_MIN-1,read.interpreter._TJ_SPLIT_EMS<read.interpreter._SPACE_EMS' \
        "$PYTHON" -I "$PROGRAM" "$DATA/month-axis.pdf" -o "$TMP/sc.csv" >/dev/null 2>&1 || why="$why exit status $?;"
    cmp -s "$TMP/sc.csv" <(joined month-axis) || why="$why output differs;"
    grep -q '^1,read,width,' "$log" 2>/dev/null || why="$why no line width logged;"
    grep -q '^1,graphs,tick,' "$log" 2>/dev/null || why="$why no tick length logged;"
    grep -q '^1,start,charts.lines.stroked._DASH_GAPS_MIN,5$' "$log" 2>/dev/null || why="$why derived count not set at the start;"
    rm -f "$log"
    PDFPOINTS_SCALED_LOG="$log" PDFPOINTS_SCALED='charts.bar_shapes._THICK_STROKE_PT=width' \
        "$PYTHON" -I "$PROGRAM" "$DATA/month-axis.pdf" -o "$TMP/sc.csv" >/dev/null 2>&1
    [ "$(grep '^1,read,width,' "$log" | head -1 | cut -d, -f4)" = "$(grep '^1,read,charts.bar_shapes._THICK_STROKE_PT,' "$log" | head -1 | cut -d, -f4)" ] \
        || why="$why tolerance not set to the line width;"
    PDFPOINTS_SCALED='_NO_SUCH_PT=1' "$PYTHON" -I "$PROGRAM" "$DATA/month-axis.pdf" -o "$TMP/sc.csv" >/dev/null 2>&1 \
        && why="$why unknown name accepted;"
    PDFPOINTS_SCALED='charts.bar_shapes._THICK_STROKE_PT=open(1)' "$PYTHON" -I "$PROGRAM" "$DATA/month-axis.pdf" -o "$TMP/sc.csv" \
        >/dev/null 2>&1 && why="$why call accepted;"
    if [ -z "$why" ]; then
        passed=$((passed + 1))
        [ "$verbose" -eq 1 ] && printf 'ok    %4ds  %s\n' $(( $(date +%s) - t0 )) "$name"
    else
        failed=$((failed + 1))
        failed_names="$failed_names  $name
"
        printf 'FAIL  %4ds  %s\n      %s\n' $(( $(date +%s) - t0 )) "$name" "$why"
    fi
}

t_roles() {
    local name='role record: PDFPOINTS_ROLES on month-axis leaves the output unchanged, claims axis lines, ticks, tick labels, the title and the line legend labels, logs the data line pieces also taken for outlined text, and summarises'
    take_case "$name" || return
    [ "$update" -eq 1 ] && return
    local t0 why="" f="$TMP/roles.csv"
    t0=$(date +%s)
    PDFPOINTS_ROLES="$f" "$PYTHON" -I "$PROGRAM" -o "$TMP/roles.out.csv" "$DATA/month-axis.pdf" 2>"$TMP/roles.err" ||
        why="$why exit status $?;"
    cmp -s "$TMP/roles.out.csv" <(joined month-axis) || why="$why output differs;"
    grep -q '^item,1,6,0,path,axis line,certain,axes,' "$f" || why="$why no axis line;"
    grep -q '^item,1,6,1-11,path,tick,certain,axes,' "$f" || why="$why no ticks;"
    grep -q '^item,1,67-101,,text,tick label,certain,axes,' "$f" || why="$why no tick labels;"
    grep -q ',text,title,firm,find_title,' "$f" || why="$why no title;"
    grep -q ',text,legend label,likely,legend_for_lines (label matched),' "$f" || why="$why no legend labels;"
    grep -q '^conflict,1,.*,text,likely,outlined_text (unread),.*,data,' "$f" || why="$why no conflict;"
    (cd "$HERE/.." && "$PYTHON" -m pdfpoints.devtools.roles_report "$f" >"$TMP/roles.md" 2>/dev/null) || why="$why no summary;"
    grep -q '^| data / text |' "$TMP/roles.md" || why="$why summary without the conflict;"
    if [ -z "$why" ]; then
        passed=$((passed + 1))
        [ "$verbose" -eq 1 ] && printf 'ok    %4ds  %s\n' $(( $(date +%s) - t0 )) "$name"
    else
        failed=$((failed + 1))
        failed_names="$failed_names  $name
"
        printf 'FAIL  %4ds  %s\n      %s\n' $(( $(date +%s) - t0 )) "$name" "$why"
    fi
}

# t_no_vectors: a page painting no path is not drawn; the fast look at its
# streams finds no path-painting operator (2407.03385v3: 14 of 28 pages)
t_no_vectors() {
    local name='pages without vector graphics skipped before drawing (2407.03385v3): --debug names pages 1, 3, 4, 5, 9, 11, 15, 17, 18 and 24 to 28 as skipped, and no page holding a graph'
    take_case "$name" || return
    [ "$update" -eq 1 ] && return
    "$PYTHON" -I "$PROGRAM" --debug -o "$TMP/novec.csv" "$DATA/2407.03385v3.pdf" 2>&1 >/dev/null |
        sed -n 's/^\[debug\] page \([0-9]*\): no vector graphics, skipped$/\1/p' | tr '\n' ' ' >"$TMP/novec"
    if [ "$(cat "$TMP/novec")" = '1 3 4 5 9 11 15 17 18 24 25 26 27 28 ' ] && cmp -s "$TMP/novec.csv" <(joined 2407.03385v3); then
        passed=$((passed + 1))
        [ "$verbose" -eq 1 ] && printf 'ok    %4ds  %s\n' 0 "$name"
    else
        failed=$((failed + 1))
        failed_names="$failed_names  $name
"
        printf 'FAIL  %4ds  %s\n' 0 "$name"
        sed 's/^/      skipped: /' "$TMP/novec"
    fi
}

# t_ruled_form: with the two-names rule switched off, the form is still no
# graph: the frame of rules around the cell taken for a plot holds the
# form's boxes, some of very many words
t_ruled_form() {
    local name='a box of a ruled form full of text is no graph (2000_005_001_13754-051): with text.labels._NOM_TWO_CENTRE=100 and text.labels._NOM_TWO_GRID=1 the cell of fields 17 and 18 still makes a graph, dropped as a box of a ruled form full of text'
    take_case "$name" || return
    [ "$update" -eq 1 ] && return
    PDFPOINTS_SET="text.labels._NOM_TWO_CENTRE=100,text.labels._NOM_TWO_GRID=1" "$PYTHON" -I "$PROGRAM" --debug -o "$TMP/form.csv" \
        "$DATA/2000_005_001_13754-051.pdf" >/dev/null 2>"$TMP/form_err"
    if grep -q 'is a box of a ruled form full of text' "$TMP/form_err" && grep -q 'No vector graphics found' "$TMP/form_err" \
            && [ ! -e "$TMP/form.csv" ]; then
        passed=$((passed + 1))
        [ "$verbose" -eq 1 ] && printf 'ok    %4ds  %s\n' 0 "$name"
    else
        failed=$((failed + 1))
        failed_names="$failed_names  $name
"
        printf 'FAIL  %4ds  %s\n' 0 "$name"
        grep -v candidate "$TMP/form_err" | tail -5 | sed 's/^/      /'
    fi
}

# t_range_zero: a floating bar segment's range "min,max" with one end at
# zero is written as the other end alone (the user asked for this)
t_range_zero() {
    local name='a floating bar range with one end at zero: x_coord written as the other end alone (0 to 12.5 is 12.5, -3.25 to 0 is -3.25, 1.5 to 4 stays 1.5,4)'
    take_case "$name" || return
    [ "$update" -eq 1 ] && return
    local got
    got=$("$PYTHON" -I -c 'import sys; sys.path.insert(0, sys.argv[1])
from pdfpoints.cli import x_cell
from pdfpoints.output.rows import Row
for lo, hi in ((0.0, 12.5), (-3.25, 0.0), (1.5, 4.0)):
    row = Row(1, 1, "bar", hi, None, 0.0, None, 4, 4, "", "", "", 0.0, 0.0, "", 0.0, 0.0, x_base=lo)
    print(x_cell(row, "%g", None))' "$(dirname "$PROGRAM")" 2>&1 | tr '\n' ' ')
    if [ "$got" = '12.5 -3.25 1.5,4 ' ]; then
        passed=$((passed + 1))
        [ "$verbose" -eq 1 ] && printf 'ok    %4ds  %s\n' 0 "$name"
    else
        failed=$((failed + 1))
        failed_names="$failed_names  $name
"
        printf 'FAIL  %4ds  %s\n' 0 "$name"
        printf '      got: %s\n' "$got"
    fi
}

# t_progress: --progress prints each page processed and the seconds so far
t_progress() {
    local name='--progress: one line per page processed (pages 2 and 8 of 2407.03385v3), page number and seconds since the start to one decimal, on standard output'
    take_case "$name" || return
    [ "$update" -eq 1 ] && return
    "$PYTHON" -I "$PROGRAM" --progress --pages 2,8 -o "$TMP/progress.csv" "$DATA/2407.03385v3.pdf" \
        >"$TMP/progress_out" 2>/dev/null
    if awk 'NR == 1 && /^page 2: [0-9]+\.[0-9] s$/ { a = 1 } NR == 2 && /^page 8: [0-9]+\.[0-9] s$/ { b = 1 }
            END { exit !(a && b && NR == 2) }' "$TMP/progress_out"; then
        passed=$((passed + 1))
        [ "$verbose" -eq 1 ] && printf 'ok    %4ds  %s\n' 0 "$name"
    else
        failed=$((failed + 1))
        failed_names="$failed_names  $name
"
        printf 'FAIL  %4ds  %s\n' 0 "$name"
        sed 's/^/      got: /' "$TMP/progress_out"
    fi
}

# t_inspect: tests/inspect.sh (pdfpoints/devtools/inspect.py) on Thesis_SJ_Final2020-101
t_inspect() {
    local name='tests/inspect.sh (speed suggestion 9): on Thesis_SJ_Final2020-101 each axis found, the detector that made it and its graph, the graph made by corner_pairs and finished by line_chart, its rows by series (Verbal 11 ...), and with --near the bin labels and the x axis line in a box'
    take_case "$name" || return
    [ "$update" -eq 1 ] && return
    PYTHON=$PYTHON "$HERE/inspect.sh" "$DATA/Thesis_SJ_Final2020-101.pdf" --near 180,500,420,520 >"$TMP/inspect_out" 2>&1
    if grep -q '^  x linear .*11 labels 1 \.\.\. 11 .*tickless *-> graph 1$' "$TMP/inspect_out" &&
            grep -q 'made by corner_pairs; .*finished by line_chart' "$TMP/inspect_out" &&
            grep -q 'rows 44: Verbal 11, V-N 11, N-V 11, Numerical 11' "$TMP/inspect_out" &&
            grep -q "^  text '11' " "$TMP/inspect_out" &&
            grep -q '^  path [0-9]*: 1 segments (185.2, 516.1, 411.5, 516.1)' "$TMP/inspect_out"; then
        passed=$((passed + 1))
        [ "$verbose" -eq 1 ] && printf 'ok    %4ds  %s\n' 0 "$name"
    else
        failed=$((failed + 1))
        failed_names="$failed_names  $name
"
        printf 'FAIL  %4ds  %s\n' 0 "$name"
        sed 's/^/      got: /' "$TMP/inspect_out" | head -20
    fi
}

# run_selected: run the listed cases, $jobs at a time (xargs -P), and print
# their reports in order as they finish, counting passes and failures
run_selected() {
    local n flags=() res=$TMP/results got
    mkdir "$res"
    [ "$verbose" -eq 1 ] && flags+=(-v)
    [ "$update" -eq 1 ] && flags+=(--update)
    [ "$strict_why" -eq 1 ] && flags+=(--strict-why)
    schedule
    # (the fork server: Python and the libraries started once, each run a
    # fork of it - tests/forkserver.py; not for another build of the
    # program, $PDFGRAPH2CSV)
    local sock=
    if [ "$use_server" -eq 1 ] && [ -z "$PDFGRAPH2CSV" ] && [ -f "$HERE/forkserver.py" ]; then
        sock=$res/fork.sock
        "$PYTHON" "$HERE/forkserver.py" "$sock" "$PROGRAM" </dev/null >/dev/null 2>&1 &
        server_pid=$!
        local w=0
        while [ ! -S "$sock" ] && [ "$w" -lt 100 ] && kill -0 "$server_pid" 2>/dev/null; do
            sleep 0.1
            w=$((w + 1))
        done
        [ -S "$sock" ] || sock=
    fi
    PDFGRAPH2CSV_TEST_SERVER=$sock PDFGRAPH2CSV_TEST_RESULTS=$res xargs -P "$jobs" -n 1 \
        "${BASH:-bash}" "$0" ${flags[@]+"${flags[@]}"} --run-case <"$TMP/schedule" &
    local pid=$!
    # (reports in the cases' order; with --failfast in the order they
    # start, so that the first failure stops the rest at once)
    local order=$TMP/selected
    [ "$failfast" -eq 1 ] && order=$TMP/schedule
    : >"$TMP/skipped"
    while read -r n; do
        # wait for this case's report (or for xargs to have given up)
        while [ ! -e "$res/$n.status" ]; do
            if ! kill -0 "$pid" 2>/dev/null && [ ! -e "$res/$n.status" ]; then
                echo "FAIL  case $n did not report"
                failed=$((failed + 1))
                failed_names="$failed_names  case number $n (no report)
"
                continue 2
            fi
            sleep 0.2
        done
        if [ -e "$res/$n.skipped" ]; then
            awk -F'\t' -v n="$n" '$1 == n { print substr($0, length($1) + 2) }' "$TMP/names" >>"$TMP/skipped"
            continue
        fi
        # (over its time beside other cases: once more, alone, at the end)
        if [ "$jobs" -gt 1 ] && [ -e "$res/$n.overtime" ] && [ ! -e "$res/$n.alone" ]; then
            : >"$res/$n.alone"
            echo "$n" >>"$res/overtime"
            continue
        fi
        cat "$res/$n.out"
        read -r got <"$res/$n.status"
        passed=$((passed + ${got%% *}))
        failed=$((failed + ${got##* }))
        [ -s "$res/$n.names" ] && failed_names="$failed_names$(cat "$res/$n.names")
"
        [ "$failfast" -eq 1 ] && [ "${got##* }" -gt 0 ] && : >"$res/STOP"
    done <"$order"
    wait "$pid"
    if [ -s "$res/overtime" ]; then
        while read -r n; do
            rm -f "$res/$n.status"
            PDFGRAPH2CSV_TEST_INDEX= PDFGRAPH2CSV_TEST_SERVER= PDFGRAPH2CSV_TEST_RESULTS=$res \
                "${BASH:-bash}" "$0" ${flags[@]+"${flags[@]}"} --run-case "$n" </dev/null
            cat "$res/$n.out"
            read -r got <"$res/$n.status"
            passed=$((passed + ${got%% *}))
            failed=$((failed + ${got##* }))
            [ -s "$res/$n.names" ] && failed_names="$failed_names$(cat "$res/$n.names")
"
        done <"$res/overtime"
    fi
    if [ -n "$server_pid" ]; then
        kill "$server_pid" 2>/dev/null
        server_pid=
    fi
    record_times "$res"
    if [ -n "${PDFGRAPH2CSV_TEST_INDEX:-}" ]; then
        "$PYTHON" "$HERE/case_index.py" merge "$res" "$TMP/names" "$INDEX"
    fi
}

# Case times from earlier runs (tests/.times: seconds, a tab, the case's
# name), so that the longest cases start first: run in the order listed,
# a long case near the end kept the last job running alone for minutes.
# Reports still come in the listed order.
TIMES=$(cd "$(dirname "$0")" && pwd)/.times

# schedule: $TMP/schedule, the selected cases longest first (cases not
# timed yet first of all: they may be long)
schedule() {
    [ -e "$TIMES" ] || : >"$TIMES" 2>/dev/null
    [ -e "$TMP/touched" ] || : >"$TMP/touched"
    [ -e "$FAILED" ] || : >"$FAILED" 2>/dev/null
    # (tiers: 0 failed when last run, 1 a changed function decided
    # something, 2 one ran, 3 the rest; within a tier longest first, or
    # shortest first with --failfast; untimed cases count as long)
    local order=-k3,3gr
    [ "$failfast" -eq 1 ] && order=-k3,3g
    awk -F'\t' -v times="$TIMES" -v failed="$FAILED" -v touched="$TMP/touched" '
        FILENAME == times { t[$2] = $1; next }
        FILENAME == failed { f[$0] = 1; next }
        FILENAME == touched { if ($1 != "ALL") tier[substr($0, length($1) + 2)] = $1; next }
        { name = substr($0, length($1) + 2)
          k = (name in f) ? 0 : ((name in tier) ? tier[name] : 3)
          printf "%s\t%s\t%s\n", k, $1, (name in t ? t[name] : 1e9) }' \
        "$TIMES" "${FAILED}" "$TMP/touched" "$TMP/names" 2>/dev/null |
        sort -t "$(printf '\t')" -k1,1n $order -k2,2n | cut -f2 >"$TMP/schedule"
    [ -s "$TMP/schedule" ] || cp "$TMP/selected" "$TMP/schedule"
    # (a case sharing its run with one before it goes last: the run is done
    # by then, and its job slot is not spent waiting for it - shared_run)
    if [ -s "$TMP/sharekeys" ]; then
        awk -F'\t' -v keys="$TMP/sharekeys" '
            FILENAME == keys { key[$1] = $2; next }
            { if (($1 in key) && (key[$1] in seen)) later[++n] = $1
              else { if ($1 in key) seen[key[$1]] = 1; print $1 } }
            END { for (i = 1; i <= n; i++) print later[i] }' "$TMP/sharekeys" "$TMP/schedule" >"$TMP/schedule.new" &&
            mv -f "$TMP/schedule.new" "$TMP/schedule"
    fi
}

# slow_case NAME: true when the case took QUICK_LIMIT seconds or more when
# last run (for --quick)
slow_case() {
    awk -F'\t' -v n="$1" -v lim="${2:-$QUICK_LIMIT}" '$2 == n { found = 1; slow = ($1 >= lim) }
        END { exit !(found && slow) }' "$TIMES" 2>/dev/null
}

# record_failed: tests/.failed, the names of the cases that failed: those
# run now replace their earlier entries (for --failed)
FAILED=$(cd "$(dirname "$0")" && pwd)/.failed
record_failed() {
    printf '%s' "$failed_names" | sed 's/^  //' >"$TMP/failed.now"
    { cut -f2- "$TMP/names" | grep -vxF -f "$TMP/skipped" 2>/dev/null | grep -vxF -f - "$FAILED" 2>/dev/null
      cat "$TMP/failed.now"; } |
        awk 'NF' >"$TMP/failed.new"
    mv -f "$TMP/failed.new" "$FAILED" 2>/dev/null || true
}

# record_times DIR: the cases run now replace their times in tests/.times
record_times() {
    local res=$1
    [ -e "$TIMES" ] || return 0
    awk -F'\t' -v res="$res" -v names="$TMP/names" '
        FILENAME == names { f = res "/" $1 ".secs"; if ((getline s < f) > 0) now[$2] = s; close(f); next }
        !($2 in now) { print }
        END { for (n in now) printf "%s\t%s\n", now[n], n }' \
        "$TMP/names" "$TIMES" >"$TMP/times.new" &&
        mv -f "$TMP/times.new" "$TIMES" 2>/dev/null || true
}

# summary: called after the last case
summary() {
    if [ "$mode" = case ]; then
        # one case of a parallel run: its counts for the listing run
        printf '%s' "$failed_names" >"$RESULTS/$run_case.names"
        echo "$SECONDS" >"$RESULTS/$run_case.secs"
        echo "$passed $failed" >"$RESULTS/$run_case.status.tmp"
        mv -f "$RESULTS/$run_case.status.tmp" "$RESULTS/$run_case.status"
        exit 0
    fi
    if [ ! -s "$TMP/selected" ]; then
        echo "no cases selected"
        exit 1
    fi
    [ "$update" -eq 1 ] || : >"$ACCEPTED"
    run_selected
    record_failed
    if [ "$update" -eq 1 ]; then
        [ "$failed" -eq 0 ]
        exit $?
    fi
    echo
    local skipped
    skipped=$(awk 'NF' "$TMP/skipped" 2>/dev/null | wc -l)
    if [ "$skipped" -gt 0 ]; then
        echo "$((passed + failed)) cases: $passed passed, $failed failed, $skipped not run (--failfast)  (${SECONDS}s)"
    else
        echo "$((passed + failed)) cases: $passed passed, $failed failed  (${SECONDS}s)"
    fi
    if [ -s "$ACCEPTED" ]; then
        echo "$(wc -l <"$ACCEPTED") records of why each graph exists accepted, the points unchanged (tests/.why-accepted; --strict-why to fail them)"
    fi
    if [ "$failed" -gt 0 ]; then
        echo "failed:"
        printf '%s' "$failed_names"
        exit 1
    fi
    exit 0
}

# -- the cases: tests/cases.txt (its header gives the format; PDFs and
# expected CSVs in tests/data), then the cases written as functions above --

# cases_from FILE: `t` for each case of FILE, in order; a run of one case
# (--run-case) reads only that case's block, found by awk (reading all 826
# blocks here took 0.2 s of each case's run)
cases_from() {
    local line key val name= words n=0
    local -a opts=() args=()
    if [ "$mode" = case ]; then
        n=$(grep -c '^[[:space:]]*case ' "$1")
        [ "$run_case" -gt "$n" ] || case_no=$((run_case - 1))
        awk -v want="$run_case" '$1 == "case" { k++ } k == want' "$1" >"$TMP/block"
        set -- "$TMP/block"
    fi
    while IFS= read -r line || [ -n "$line" ]; do
        line=${line#"${line%%[![:space:]]*}"}
        case $line in ''|'#'*) continue ;; esac
        key=${line%% *}
        val=
        [ "$key" != "$line" ] && val=${line#* }
        case $key in
            case)
                [ -n "$name" ] && t "$name" ${opts[@]+"${opts[@]}"} ${args[@]+-- "${args[@]}"}
                name=$val opts=() args=() ;;
            keep) opts+=(--keep) ;;
            args) read -ra words <<<"$val"; args=(${words[@]+"${words[@]}"}) ;;
            pdf|expect|tol|cols|exit|stderr|no-stderr|out|counts|meta|max-time|max-memory)
                opts+=("--$key" "$val") ;;
            *) echo "$1: unknown key '$key' (case '$name')" >&2; exit 2 ;;
        esac
    done <"$1"
    [ -n "$name" ] && t "$name" ${opts[@]+"${opts[@]}"} ${args[@]+-- "${args[@]}"}
    # (the cases written as functions number on from here)
    [ "$mode" = case ] && case_no=$n
    return 0
}

cases_from "$HERE/cases.txt"

t_help
t_progress
t_inspect
t_producers
t_expected
t_thresholds
t_records
t_together
t_no_vectors
t_ruled_form
t_range_zero
t_output_options
t_json
t_layers
t_enlarged
t_cases
t_pdf_stress
t_rule_counts
t_types
t_rules
t_model_checks
t_typeguard
t_margins
t_roles
t_scaled
t_dev_speed

summary
