#!/usr/bin/env bash
#
# Regression tests for pdfgraph2csv.py.
#
# Every case (listed at the end of this file) runs pdfgraph2csv.py, as a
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
#     step behind it.  --update writes these records too.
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
#                                    pages going first)
#   tests/run_tests.sh --failed      only the cases that failed when last run
#                                    (tests/.failed); the longest cases start
#                                    first, by their times last run
#                                    (tests/.times)
#   tests/run_tests.sh --generate    first re-create the synthetic test PDFs
#                                    with the Python generators, then run
#                                    the cases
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
# A case is one call of t:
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
QUICK_LIMIT=5                         # --quick: cases under 5 s when last run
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
        --run-case) shift; run_case=$1 ;;
        -h|--help) sed -n '2,/^$/s/^# \{0,1\}//p' "$0"; exit 0 ;;
        *) echo "usage: $0 [-v] [-k TEXT] [-j N] [--quick] [--failed] [--no-cache] [--update] [--generate]" >&2; exit 2 ;;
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
if [ -z "$jobs" ]; then
    jobs=$(getconf _NPROCESSORS_ONLN 2>/dev/null || nproc 2>/dev/null || echo 1)
fi
case $jobs in
    ''|*[!0-9]*|0) echo "$0: -j needs a whole number of 1 or more" >&2; exit 2 ;;
esac

# list: this run lists the selected cases and has them run (the default);
# case: this run is one of those, running case number $run_case only
if [ -n "$run_case" ]; then
    mode=case
    RESULTS=${PDFGRAPH2CSV_TEST_RESULTS:?--run-case is only for the script itself}
    exec >"$RESULTS/$run_case.out" 2>&1
else
    mode=list
fi
case_no=0

TMP=$(mktemp -d "${TMPDIR:-/tmp}/pdfgraph2csv-tests.XXXXXX") || exit 2
trap 'rm -rf "$TMP"' EXIT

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
    local cache=${PDFPOINTS_PAGE_CACHE:-}
    [ -n "$c_maxtime$c_maxmem" ] && cache=
    if [ -n "${RESULTS:-}" ] && [ -z "$c_out$c_maxtime$c_maxmem" ] && [ "$c_meta" != "-" ]; then
        shared_run "$cache"
    else
        [ -z "$c_out" ] && cmd+=(--dir "$TMP/o")
        PDFPOINTS_PAGE_CACHE="$cache" PDFPOINTS_WHY="$TMP/record" $TIMEOUT "${cmd[@]}" >"$TMP/stdout" 2>"$TMP/stderr"
    fi
    status=$?
    # (no time limit while the program checks itself: PDFPOINTS_CHECK_MODEL
    # or PDFPOINTS_TYPEGUARD make it slower)
    if [ -n "$c_maxtime" ] && [ -z "${PDFPOINTS_CHECK_MODEL}${PDFPOINTS_TYPEGUARD}" ] &&
            [ $((SECONDS - began)) -gt "$c_maxtime" ]; then
        echo "took $((SECONDS - began)) s, more than the $c_maxtime s allowed" >"$TMP/why"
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
    # points: a change there names the step behind them)
    check_record >"$TMP/why_record" || bad=1
    cat "$TMP/why_record" >>"$TMP/why"
    return $bad
}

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

# take_case NAME: number the next case; true when it is to be run now.
# Listing, a case whose name passes -k is noted (by number) and not run;
# running case N, only case N is run.
take_case() {
    case_no=$((case_no + 1))
    if [ "$mode" = list ]; then
        if { [ -z "$filter" ] || printf '%s\n' "$1" | grep -qiF -- "$filter"; } &&
                { [ "$only_failed" -eq 0 ] || grep -qxF -- "$1" "$FAILED" 2>/dev/null; } &&
                { [ "$quick" -eq 0 ] || ! slow_case "$1"; }; then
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
        [ "$verbose" -eq 1 ] && printf 'ok    %4ds  %s\n' $((SECONDS - start)) "$c_name"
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
assert "matplotlib cairo (failed)" in n, n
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

# t_habits: the habits of single programs are plugged into the analysis's
# step lists, each tagged with its program, and PDFPOINTS_HABITS leaves
# them out (claude/restructure-2026-12-11.md)
t_habits() {
    local name='habits of single programs (producers/habits): each plugged into its step list just after its anchor and tagged with its program (spice milli_labels after billions, r panel_graphs after twin_graphs, matplotlib symlog, gnuplot without_mirrored, excel low_category_labels); PDFPOINTS_HABITS=-spice leaves the milli labels of 640000.640010-007 unread, and -r.panel_graphs takes one habit out'
    take_case "$name" || return
    [ "$update" -eq 1 ] && return
    local root ok=1
    root=$(dirname "$PROGRAM")
    : >"$TMP/why"
    "$PYTHON" -I -c '
import sys
sys.path.insert(0, sys.argv[1])
from pdfpoints import pipeline  # noqa: F401  (installs the habits)
from pdfpoints.axes.build import CATEGORY_LABELS
from pdfpoints.axes.ticks import TICK_REREADS
from pdfpoints.graphs import GRAPH_STEPS
from pdfpoints.normalise.stage import NORMALISERS
from pdfpoints.rules import HABITS
from pdfpoints.funcscales import FUNC_SCALES
want = {("spice", "milli_labels"), ("r", "panel_graphs"), ("matplotlib", "symlog"),
        ("gnuplot", "without_mirrored"), ("excel", "low_category_labels")}
got = {(h.tool, h.name) for h in HABITS}
bad = []
if not want <= got:
    bad.append(f"habits missing: {sorted(want - got)}")
names = [s.name for s in NORMALISERS]
if names[names.index("billions") + 1] != "milli_labels":
    bad.append(f"normalisers: {names}")
names = [s.name for s in GRAPH_STEPS]
if names[names.index("twin_graphs") + 1] != "panel_graphs":
    bad.append(f"graph steps: {names}")
for steps in (NORMALISERS, GRAPH_STEPS, FUNC_SCALES, TICK_REREADS, CATEGORY_LABELS):
    for s in steps:
        if (s.tool, s.name) in want and not s.tool:
            bad.append(f"{s.name} not tagged")
print("\n".join(bad))
sys.exit(1 if bad else 0)' "$root" >>"$TMP/why" 2>&1 || ok=0
    PDFPOINTS_HABITS="-r.panel_graphs" "$PYTHON" -I -c '
import sys
sys.path.insert(0, sys.argv[1])
from pdfpoints import pipeline  # noqa: F401
from pdfpoints.graphs import GRAPH_STEPS
from pdfpoints.normalise.stage import NORMALISERS
sys.exit(1 if "panel_graphs" in [s.name for s in GRAPH_STEPS] or
         "milli_labels" not in [s.name for s in NORMALISERS] else 0)' "$root" >>"$TMP/why" 2>&1 ||
        { ok=0; echo "-r.panel_graphs did not take out that habit alone"; } >>"$TMP/why"
    PDFPOINTS_HABITS="-spice" "$PYTHON" -I "$PROGRAM" -o "$TMP/habits_off.csv" "$DATA/640000.640010-007.pdf" 2>/dev/null
    "$PYTHON" -I "$PROGRAM" -o "$TMP/habits_on.csv" "$DATA/640000.640010-007.pdf" 2>/dev/null
    if cmp -s "$TMP/habits_on.csv" "$TMP/habits_off.csv"; then
        ok=0; echo "-spice changed nothing" >>"$TMP/why"
    fi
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
# by row_scale_graphs) are what the record misses
t_records() {
    local name='the record of why each graph exists (PDFPOINTS_WHY): with the row of small bar charts no longer sharing a scale (graphs.sharing._ROW_STEP=0), the difference from 2411.16433v1-066.why names the step that made them, row_scale_graphs'
    take_case "$name" || return
    [ "$update" -eq 1 ] && return
    PDFPOINTS_SET="graphs.sharing._ROW_STEP=0" PDFPOINTS_WHY="$TMP/record_set" "$PYTHON" -I "$PROGRAM" \
        -o "$TMP/records.csv" "$DATA/2411.16433v1-066.pdf" 2>/dev/null
    diff "$TMP/record_set" "$DATA/2411.16433v1-066.why" >"$TMP/record_diff"
    if grep -qF '> page 1 graph 2: row_scale_graphs; x: tickless, nominal, 4 labels; y: ticks, linear, 0 labels, shared' \
            "$TMP/record_diff" && ! grep -q '^<.*row_scale_graphs' "$TMP/record_diff"; then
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
# (RAPL_in_Action_Experiences-013, two graphs on page 1, axes titled Time (s)
# and Power (W))
t_output_options() {
    local name='a csv file per graph, INPUT_PAGE_GRAPH.csv, in the current directory or --dir, nothing on stdout; -o FILE holds those files one after another and no file per graph is written; --dir also takes -o and -meta files; --individual is no longer an option; --namecol names x_coord and y_coord after the axis titles (small words such as of and per left out, four words at most) in each graph header'
    take_case "$name" || return
    [ "$update" -eq 1 ] && return
    local pdf="$DATA/RAPL_in_Action_Experiences-013.pdf" ref=RAPL_in_Action_Experiences-013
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
    [ "$(grep -c '^page,graph,symbol,series,legend_key,Time (s),Power (W),' "$TMP/named.csv")" = 2 ] ||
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
    local name='json output (--json): documents valid against docs/output.schema.json, their points those of the CSV, the same as their snapshots (a step line with censor ticks, a forest plot with --errbars --internal, two graphs with legends, a twin scale, polar bars, euro and pound labels, a month axis, hexbins valued by their colour bar); one document, DIR/INPUT.json with --dir (no csv), else on stdout'
    take_case "$name" || return
    local t0 why="" spec f opts got d
    t0=$(date +%s)
    for spec in "mpl-kaplan-meier" "mpl-forest --errbars --internal" "RAPL_in_Action_Experiences-013" \
                "mpl-twin-axes" "mpl-polar-bars" "mpl-tick-currency" "month-axis" "mpl-hexbin"; do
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
    "$PYTHON" -I "$PROGRAM" --json --dir "$d" "$DATA/RAPL_in_Action_Experiences-013.pdf" 2>/dev/null
    [ -f "$d/RAPL_in_Action_Experiences-013.json" ] || why="$why --dir without INPUT.json;"
    ls "$d"/*.csv >/dev/null 2>&1 && why="$why --json wrote a csv;"
    "$PYTHON" -I "$PROGRAM" --json "$DATA/RAPL_in_Action_Experiences-013.pdf" 2>/dev/null >"$TMP/json_stdout"
    grep -q '"format"' "$TMP/json_stdout" || why="$why no document on stdout without -o or --dir;"
    "$PYTHON" -I "$PROGRAM" --json --meta-only -meta m.csv "$DATA/month-axis.pdf" >/dev/null 2>&1 &&
        why="$why --meta-only with --json accepted;"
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
# against pdfpoints/model.py, --check-untyped-defs).  mypy is a developer
# tool (requirements-dev.txt): without it the case is skipped and counted
# as passed, so the suite needs nothing beyond requirements.txt.
t_types() {
    local name='static types: mypy finds no error in pdfpoints, record keys included (skipped when mypy is not installed)'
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
    if (cd "$root" && "$PYTHON" -m mypy --config-file mypy.ini --cache-dir "$TMP/mypy_cache") >"$TMP/mypy.out" 2>&1; then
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

# t_model_checks: PDFPOINTS_CHECK_MODEL checks the records after every step
# against pdfpoints/model.py: bad records are refused with the step named,
# and two small cases run with the checks on give their usual output
t_model_checks() {
    local name='record checks (PDFPOINTS_CHECK_MODEL): a box held as a list, an undeclared key and a missing core key are refused with the step named; two small cases checked after every step give their usual output'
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
' 2>&1)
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
    local name='run-time types: typeguard finds no call against its annotations in 29 small cases, the first six and one for each program whose test PDFs are quick to check that way, whose output is unchanged (skipped when typeguard is not installed)'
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
             synthetic-line-plus w11093-031 w21074-042 zheng-phd-143; do
        if ! PDFPOINTS_TYPEGUARD=1 "$PYTHON" -I "$PROGRAM" -o "$TMP/tg.csv" "$DATA/$f.pdf" 2>"$TMP/tg.err"; then
            why="$why $f: exit status $?;"
        elif grep -q "TypeCheckError\|could not be analysed" "$TMP/tg.err"; then
            why="$why $f: $(grep -m1 "TypeCheckError\|could not be analysed" "$TMP/tg.err");"
        elif ! cmp -s "$TMP/tg.csv" <(joined "$f"); then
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
    print(x_cell(Row({"x_base": lo, "x_coord": hi, "x_digits": 4}), "%g", None))' "$(dirname "$PROGRAM")" 2>&1 | tr '\n' ' ')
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

# run_selected: run the listed cases, $jobs at a time (xargs -P), and print
# their reports in order as they finish, counting passes and failures
run_selected() {
    local n flags=() res=$TMP/results got
    mkdir "$res"
    [ "$verbose" -eq 1 ] && flags+=(-v)
    [ "$update" -eq 1 ] && flags+=(--update)
    schedule
    PDFGRAPH2CSV_TEST_RESULTS=$res xargs -P "$jobs" -n 1 \
        "${BASH:-bash}" "$0" ${flags[@]+"${flags[@]}"} --run-case <"$TMP/schedule" &
    local pid=$!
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
        cat "$res/$n.out"
        read -r got <"$res/$n.status"
        passed=$((passed + ${got%% *}))
        failed=$((failed + ${got##* }))
        [ -s "$res/$n.names" ] && failed_names="$failed_names$(cat "$res/$n.names")
"
    done <"$TMP/selected"
    wait "$pid"
    record_times "$res"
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
    awk -F'\t' -v times="$TIMES" '
        FILENAME == times { t[$2] = $1; next }
        { printf "%s\t%s\n", ($2 in t ? t[$2] : 1e9), $1 }' \
        "$TIMES" "$TMP/names" 2>/dev/null |
        sort -t "$(printf '\t')" -k1,1gr -k2,2n | cut -f2 >"$TMP/schedule"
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
    awk -F'\t' -v n="$1" -v lim="$QUICK_LIMIT" '$2 == n { found = 1; slow = ($1 >= lim) }
        END { exit !(found && slow) }' "$TIMES" 2>/dev/null
}

# record_failed: tests/.failed, the names of the cases that failed: those
# run now replace their earlier entries (for --failed)
FAILED=$(cd "$(dirname "$0")" && pwd)/.failed
record_failed() {
    printf '%s' "$failed_names" | sed 's/^  //' >"$TMP/failed.now"
    { cut -f2- "$TMP/names" | grep -vxF -f - "$FAILED" 2>/dev/null; cat "$TMP/failed.now"; } |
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
    run_selected
    record_failed
    if [ "$update" -eq 1 ]; then
        [ "$failed" -eq 0 ]
        exit $?
    fi
    echo
    echo "$((passed + failed)) cases: $passed passed, $failed failed  (${SECONDS}s)"
    if [ "$failed" -gt 0 ]; then
        echo "failed:"
        printf '%s' "$failed_names"
        exit 1
    fi
    exit 0
}

# -- the cases (PDFs and expected CSVs are in tests/data) ---------------------------

t 'schumpeter-001 matches the supplied reference CSV (with the confidence bands and the curves inside them added at the user request)' \
  --pdf schumpeter-001.pdf \
  --expect schumpeter-001.reference.csv \
  --tol 0.001 \
  --cols page,graph,symbol,x_coord,y_coord,color,color_hex \
  --keep

t 'schumpeter-001 default output' \
  --pdf schumpeter-001.pdf \
  --expect schumpeter-001.csv

t 'schumpeter-001 inside the axes only (legend keys dropped)' \
  --pdf schumpeter-001.pdf \
  --expect schumpeter-001.inside-only.csv \
  -- --inside-only

t 'rofpc-19: four log-log graphs in one stream, ZapfDingbats circles; titled two by two over one description each (Function points) on shared scales: one lattice named by its titles, read top down (as RAPL_in_Action_Experiences-022)' \
  --pdf rofpc-19.pdf \
  --expect rofpc-19.csv

t 'matplotlib: two panels, log y axis, marker XObjects' \
  --pdf mpl-two-panels-log.pdf \
  --expect mpl-two-panels-log.csv

t 'matplotlib: multi-page, open circles, diamonds, x, vector minus signs' \
  --pdf mpl-multipage-markers.pdf \
  --expect mpl-multipage-markers.csv

t 'matplotlib error bars (--errbars): asymmetric x/y errors, caps, stacked bars, log y; known values' \
  --pdf mpl-errorbars.pdf \
  --expect mpl-errorbars.truth.csv \
  --keep \
  --tol 0.000001 \
  --cols page,graph,x_coord,y_coord,x_low,x_high,y_low,y_high \
  -- --errbars

t 'matplotlib error bars: full output with --errbars' \
  --pdf mpl-errorbars.pdf \
  --expect mpl-errorbars.csv \
  -- --errbars

t 'matplotlib error bars: without --errbars no low/high columns; "3x10^1" log labels' \
  --pdf mpl-errorbars.pdf \
  --expect mpl-errorbars.noerrbars.csv

t 'matplotlib line error bars (--errbars): capped bars on the vertices of two lines without markers, one zero, drop lines ending at the caps (no bars); uncapped bars in a second panel, centred on every vertex, are reported; known values' \
  --pdf mpl-line-errorbars.pdf \
  --expect mpl-line-errorbars.truth.csv \
  --keep \
  --tol 0.000001 \
  --cols page,graph,x_coord,y_coord,y_low,y_high \
  -- --errbars

t 'matplotlib line error bars: full output with --errbars; two side-by-side panels whose white backgrounds are nearly square are no markers' \
  --pdf mpl-line-errorbars.pdf \
  --expect mpl-line-errorbars.csv \
  -- --errbars

t '2204.07073-010 with --errbars: capped bars on the vertices of both polarisation lines' \
  --pdf 2204.07073-010.pdf \
  --expect 2204.07073-010.errbars.csv \
  -- --errbars

t 'shared x axis: two stacked GraphPad Prism graphs, x labels under the lower one only; circles of two Bezier arcs' \
  --pdf number-sense-across-the-lifespan-004.pdf \
  --expect number-sense-across-the-lifespan-004.csv

t 'shared x axis with --errbars: interdecile bars of both stacked graphs' \
  --pdf number-sense-across-the-lifespan-004.pdf \
  --expect number-sense-across-the-lifespan-004.errbars.csv \
  -- --errbars

t 'matplotlib shared axes: stacked (sharex), side by side (sharey); a panel with other unlabelled ticks takes no scale' \
  --pdf mpl-shared-axes.pdf \
  --expect mpl-shared-axes.csv

t 'two y scales: SRAM on the left, CGP and M1 pitch on the right (named by the axis titles); InDesign ticks as tiny outlined boxes, end labels at the frame corners, small-caps caption' \
  --pdf 2017_End-of-Moores-Law-004.pdf \
  --expect 2017_End-of-Moores-Law-004.csv \
  --meta 2017_End-of-Moores-Law-004.meta.csv

t 'matplotlib twinx: scale chosen by axis title, by legend "(right axis)", by tick label colour' \
  --pdf mpl-twin-axes.pdf \
  --expect mpl-twin-axes.csv \
  --meta mpl-twin-axes.meta.csv

t 'no tick marks or axis lines: white grid lines on a grey background (seaborn darkgrid) give the ticks; thin diamonds; caption not a title; five lines of 49 points with markers on a few of their vertices only, named by legend samples of line and marker: the vertices of the lines are the data (legend read first)' \
  --pdf 2205.01842-004.pdf \
  --expect 2205.01842-004.csv \
  --meta 2205.01842-004.meta.csv

t 'background grids: seaborn darkgrid with thin diamonds; grey blocks tiled with white gaps and nothing else; known values' \
  --pdf mpl-background-grid.pdf \
  --expect mpl-background-grid.csv \
  --tol 0.000001

t 'ggplot2 theme_minimal: only major and minor grid lines (no ticks, no axis lines); log axes; kB/MB and 1.5x labels; bars from 1x, some below; upright category labels; running header not a title' \
  --pdf 3759548.3763370-007.pdf \
  --expect 3759548.3763370-007.csv \
  --meta 3759548.3763370-007.meta.csv

t 'R curves drawn as 441 000 one-segment strokes of 0.01 pt beside long axes (the stroke grid once scanned 10^8 cells per long stroke: hours); 9 999 tiny circles per graph' \
  --pdf 61676858-74.pdf \
  --expect 61676858-74.csv \
  --meta 61676858-74.meta.csv

t 'TrueType (Type 42) text: the reference for the two damaged copies below' \
  --pdf mpl-font-type42.pdf \
  --expect mpl-font-type42.csv

t 'font without any map to Unicode (no ToUnicode, no cmap; glyph numbers as codes): read from glyph names' \
  --pdf mpl-font-no-unicode.pdf \
  --expect mpl-font-type42.csv

t 'the same, Type 0 font without /Subtype: strings read as byte pairs (once gave control characters as coordinates)' \
  --pdf mpl-font-no-subtype.pdf \
  --expect mpl-font-type42.csv

t 'Type 3 copies of Arial (matplotlib 3.3.3 output, pages 7 and 13 of 2305.15675v1) whose glyph names spell glyph numbers (uni00000013 for code 48, "0"): read by code, not as control characters' \
  --pdf 2305.15675v1-p7-13.pdf \
  --expect 2305.15675v1-p7-13.csv \
  --meta 2305.15675v1-p7-13.meta.csv

t 'six matplotlib panels on light blue backgrounds, grid lines for ticks running through three panels in a row; panel titles below ("(a) GCC"), not the x-axis title of the panel above; a centred one-line caption above two-column text' \
  --pdf 2308.04748-008.pdf \
  --expect 2308.04748-008.csv \
  --meta 2308.04748-008.meta.csv

t 'two ggplot2 panels side by side sharing project-name categories, a light grey block for the positive side (a background, not ticks), grid lines only; means drawn over the per-generator markers (open circles not highlight boxes); legend labels in small capitals with two words ("FULL higher"); keys drawn once per layer' \
  --pdf 2610.20068v1-009.pdf \
  --expect 2610.20068v1-009.csv \
  --meta 2610.20068v1-009.meta.csv

t 'MSR23_Anisha-003: two R box plots inside Form XObjects (PDFTron): text in Type 0 fonts with an embedded one-byte Identity CMap, y labels written vertically (0e+00 ... 1e+05); every outlier circle is output, those clipped far above the plot included; 20 boxes per graph (five rows each), a whisker clipped above the plot included' \
  --pdf MSR23_Anisha-003.pdf \
  --expect MSR23_Anisha-003.csv

t 'MSR23_Anisha-003: all 22463 + 11288 ZapfDingbats outliers, two legend boxes per graph, no circle hidden off the plot taken for a legend key' \
  --pdf MSR23_Anisha-003.pdf \
  --counts '1 box-max=20|1 box-median=20|1 box-min=20|1 box-q1=20|1 box-q3=20|1 filled-rectangle=2|1 open-circle=22463|2 box-max=20|2 box-median=20|2 box-min=20|2 box-q1=20|2 box-q3=20|2 filled-rectangle=2|2 open-circle=11288'

t 'matplotlib axes crossing inside the plot, tick labels in its body: spines through the origin (four quadrants), log axes crossing at 1 with grid lines at the y ends and a frame round the figure; known values (tolerance 1e-6)' \
  --pdf mpl-crossing-axes.pdf \
  --expect mpl-crossing-axes.csv \
  --tol 0.000001

t 'three Excel scatter plots with log axes (0.1, 1, 10) crossing at 1 in the middle of the plot, grid lines at 0.1 and 10, a frame round each chart' \
  --pdf 3276496-020.pdf \
  --expect 3276496-020.csv \
  --meta 3276496-020.meta.csv

t 'no tick marks: the x labels 1, 101, ... 1001 alone mark their positions; log y axis with grid lines at 1 and 10 only; a box round the chart with body text above it (no title); known values within the precision of label positions' \
  --pdf mpl-label-ticks.pdf \
  --expect mpl-label-ticks.csv

t 'Excel line chart: category x axis without ticks labelled 1, 101, ... 1001 (1061 loops); log y axis from two grid lines (1 and 10); markers every 20 points; body text above the chart box is no title' \
  --pdf 3276496-014.pdf \
  --expect 3276496-014.csv \
  --meta 3276496-014.meta.csv

t 'no tick marks on any axis: label centres give the positions (0.00 ... 1.00; 4, 8, 12 on a 1..15 axis); a facet without labels shares the y axis of its left neighbour, not of the panel to its right whose labels stand between them; dots hidden in a line as wide as they are dropped; known values (y within 0.001: the labels are the only scale)' \
  --pdf mpl-no-ticks.pdf \
  --expect mpl-no-ticks.csv

t 'five ggplot2 panels without tick marks (labels at the positions, 0.00 ... 1.00, 4 / 8 / 12); three facets sharing one y axis inside grey frames; markers flattened with semi-transparent error bars into pieces of blended colours (one marker each, not stacks); y label "0.50" set close to the sideways axis title; outline rings and dots hidden in model curves dropped; panel label "(c)" is no title' \
  --pdf cheyette2024limited-008.pdf \
  --expect cheyette2024limited-008.csv \
  --meta cheyette2024limited-008.meta.csv \
  --no-stderr 'flattened into fragments'

t 'Excel error bars (--errbars): halves from the marker centre, slightly slanted, dense stacks, log-log' \
  --pdf Rescaling_reliability_bounds_new_opprof-002.pdf \
  --expect Rescaling_reliability_bounds_new_opprof-002.errbars.csv \
  -- --errbars

t 'MollickMooresLawIEEE-009: two Excel scatter plots (x 1978-1996 and 1965-2000), filled diamonds with corners on a coarse grid, outlines stroked as separate edges, a fitted curve of filled slivers through some diamonds, a wrong y label (0.4 for 0.2), ticks crossing at the axes corner' \
  --pdf MollickMooresLawIEEE-009.pdf \
  --expect MollickMooresLawIEEE-009.csv

t 'MollickMooresLawIEEE-009: every diamond (47 and 13, duplicates included), no + or x from crossing outline edges or corner ticks' \
  --pdf MollickMooresLawIEEE-009.pdf \
  --counts '1 filled-diamond=47|2 filled-diamond=13'

t 'LogicProbPragSyllogistic_Reasoning-013: three ggplot2 facets traced from a bitmap (31 000 staircase slivers of error bars and dotted lines, all labels drawn as outlines); x axes 0 and 1 under each facet, y axis 0 and 1 on the left only; panel borders as filled outlines; points drawn as a coloured disc and a black ring' \
  --pdf LogicProbPragSyllogistic_Reasoning-013.pdf \
  --expect LogicProbPragSyllogistic_Reasoning-013.csv

t '0307278v2-003: two log-log panels whose left y ticks are repeated on the right axis (one scale, not two: the body text beside panel B is no label); each circle drawn as a white fill, a pattern fill and a black outline (one point); top-right corner where the mirrored minor ticks cross is no plus; panel B = L/(N(N-1)) of panel A' \
  --pdf 0307278v2-003.pdf \
  --expect 0307278v2-003.csv

t '3368089.3409714-004: ggplot2 scatter of 14 subjects drawn as big discs, squares and pentagons (13 pt, over the usual size limit; accepted as their shapes and colours are the legend keys), each with its subject id inside: ids of touching markers run together into one line and are split; the points match the paper table (years of programming)' \
  --pdf 3368089.3409714-004.pdf \
  --expect 3368089.3409714-004.csv

t '2609.00744v2-025: log y axis labelled 10^-9, 10^-7 ... 10^3 (exponents in steps of 2) whose TeX minus signs come from a symbol font, apart from their digits; three marked points with data labels (two-line "FlashAttention, paged KV"); straight lines tagged by a word beside them (recompute, full-SRAM residency, rent per step) read as series' \
  --pdf 2609.00744v2-025.pdf \
  --expect 2609.00744v2-025.csv

t '2014_JPL-State_of_SW_Jun-29-031: Excel for Mac line chart whose markers are images (gradient-filled diamond, square, triangle with soft masks, each over a faint black shadow image): shapes read from the masks, series from the colour of the line through each marker; data labels 55% ... 26% in the label column; Calibri subset whose ToUnicode maps the space to "$" and the "ti" ligature to "8"; figure "3-6"' \
  --pdf 2014_JPL-State_of_SW_Jun-29-031.pdf \
  --expect 2014_JPL-State_of_SW_Jun-29-031.csv \
  --meta 2014_JPL-State_of_SW_Jun-29-031.meta.csv

t '120875-008: R line chart without tick marks under a translucent watermark image (it hides no labels): the y label centres (50 ... 200, drawn as outlines) stand in for ticks, with y_coord_low/y_coord_high; three categories (outlined, unreadable, one on two lines) numbered #1 ... #3 at their centres; the ranges hold the paper table means 60, 43, 39, 146' \
  --pdf 120875-008.pdf \
  --expect 120875-008.csv

t 'ITRS_2011ExecSum-028: Excel chart with notes in bordered boxes (three yellow, two blue) inside and beside the plot: the boxed text is not counted as running text; DRAM, Flash and MPU 17 points each' \
  --pdf ITRS_2011ExecSum-028.pdf \
  --expect ITRS_2011ExecSum-028.csv

t 'ITRS_2011ExecSum-031: log-scale frequency chart crowded with notes in yellow boxes with dashed borders: the boxed text is not counted (the graph is kept), and the dashes of the borders, drawn as small squares, are no points; nor is a yellow burst above the plot ringed by a dotted outline of 16 small black squares' \
  --pdf ITRS_2011ExecSum-031.pdf \
  --expect ITRS_2011ExecSum-031.csv

t 'prob-book-057: two binomial probability functions on a page of text: open circles drawn as stroked 20-gons, filled circles as fans of thin triangles; the sample markers in the caption, the dots of "X1 + ... + Xn" and a full stop drawn as a shape are no points; the values are Binomial(20, 1/2) and Binomial(20, 1/5) to 0.0005' \
  --pdf prob-book-057.pdf \
  --expect prob-book-057.csv

t '2206.11102v2-018: beeswarm plot, categories journal / conference / workshop on y (points spread around each line to be seen), circles squashed into ellipses by unequal x and y scaling, --integer x (participant counts drawn with jitter); the paper gives the workshop median 26 and mean 33.1, and the shares of student-only samples (19/41, 25/45, 7/9)' \
  --pdf 2206.11102v2-018.pdf \
  --expect 2206.11102v2-018.csv \
  -- --integer x

t '2610.30307v1-011: log y axis of durations labelled 1 s, 15 s, 1 min ... 64 h (values in seconds), vertical error bars not given (points read the same), a blue dot highlighted by a white circle with a blue outline (one point, its own series); a category y axis of model names with horizontal error bars' \
  --pdf 2610.30307v1-011.pdf \
  --expect 2610.30307v1-011.csv

t '2204.07073-010: x axis 1939, 1949, 1965, 1977, 1991; stacked bars (cognitive under physical, labelled 87% ... 77% inside the bars) under node-link diagrams of tens of thousands of tiny markers (reported, read through the axes of the bars: squares turned by the angle of each network; the 1949 nodes, a little off the legend colours, named by the nearest swatch); two line graphs over grey bands (not bars), one with an inset of density curves whose coloured legend samples are no axis' \
  --pdf 2204.07073-010.pdf \
  --expect 2204.07073-010.csv

t '2610.30307v1-003: a log y axis labelled 1 min, 1 hour, 1 day (values in minutes, the smallest unit; "1 day" stands at 8 hours, a day of work), six small multiples and a line chart' \
  --pdf 2610.30307v1-003.pdf \
  --expect 2610.30307v1-003.csv

t '2610.30307v1-011: with --errbars, the bars in seconds and in index units' \
  --pdf 2610.30307v1-011.pdf \
  --expect 2610.30307v1-011.errbars.csv \
  -- --errbars

t 'song2025rigorous-002: with --sizesymbol, the marker sizes (circles 1.36 and 1.43 pt across, triangles 1.8 pt); stippled drawings of a hare and a lynx (hundreds of dots of all sizes, clipped to the whole figure) over plot a are no data; plot d stacks two panels with y axis lines of their own over one x axis; the phase plot (c, observed pattern) gives the 21 corners of its path, not its arrowheads, and the drawings of panel e beside it do not count as its markers' \
  --pdf song2025rigorous-002.pdf \
  --expect song2025rigorous-002.sizesymbol.csv \
  -- --sizesymbol

t '2017_End-of-Moores-Law-002: log y axis labelled 1E-21 ... 1E-03 (programming notation) without tick marks, the label centres standing in for them, with x_coord_low ... y_coord_high giving the range of each value; legend keys filled white with coloured outlines name open and outlined markers' \
  --pdf 2017_End-of-Moores-Law-002.pdf \
  --expect 2017_End-of-Moores-Law-002.csv

t 'mpl-no-ticks: x_coord_low ... y_coord_high where label centres stand in for ticks (checked once to hold the known values)' \
  --pdf mpl-no-ticks.pdf \
  --expect mpl-no-ticks.ranges.csv \
  --cols x_coord_low,x_coord_high,y_coord_low,y_coord_high

t 'LogicProbPragSyllogistic_Reasoning-013: 576 points per facet (no slivers read as "1" or as markers, no disc taken for the dot of an i), five legend keys' \
  --pdf LogicProbPragSyllogistic_Reasoning-013.pdf \
  --counts '1 filled-circle=576|2 filled-circle=576|3 filled-circle=581'

t 'matplotlib: multi-page with page selection' \
  --pdf mpl-multipage-markers.pdf \
  --expect mpl-multipage-markers.page2-internal.csv \
  -- --pages 2 --internal

t 'effort-fig2: three Excel scatter plots, diamonds from four lines, inward ticks, packed TJ labels, sub-caption titles' \
  --pdf effort-fig2-excel-diamonds.pdf \
  --expect effort-fig2-excel-diamonds.csv

t 'swed-bank: 9-page paper, 4 Excel scatter plots on page 6 (fill+outline diamonds) and bar charts with category axes (High/Medium/Low) on page 4' \
  --pdf swed-bank.pdf \
  --expect swed-bank.csv

t 'swed-bank: page selection (--pages 6) gives the page-6 scatter plots only' \
  --pdf swed-bank.pdf \
  --expect swed-bank-p6.csv \
  -- --pages 6

t 'Schalken p57: two R graphs, mixed markers (Dingbats circle a71 + cross a27), legend series' \
  --pdf Schalken_PhD-057.pdf \
  --expect Schalken_PhD-057.csv

t 'Schalken p57: --exclude-legend drops the legend keys' \
  --pdf Schalken_PhD-057.pdf \
  --expect Schalken_PhD-057.no-legend.csv \
  -- --exclude-legend

t 'synthetic: line-drawn pluses (all verticals first), duplicates, legend - exact known values' \
  --pdf synthetic-line-plus.pdf \
  --expect synthetic-line-plus.csv

t 'King p214: graph turned 90 deg clockwise, no tick marks (grid lines), Times-Roman labels in one TJ' \
  --pdf King_PhD-214.pdf \
  --expect King_PhD-214.csv \
  -- --rotation

t 'synthetic: same graph turned clockwise gives identical values' \
  --pdf synthetic-rotated-cw.pdf \
  --expect synthetic-line-plus.csv \
  --keep

t 'synthetic: same graph turned counter-clockwise gives identical values' \
  --pdf synthetic-rotated-ccw.pdf \
  --expect synthetic-line-plus.csv \
  --keep

t 'ssrn-4204819 p16: filled grey circles, graph turned 90 deg anticlockwise, log-log, all text and strokes outlined' \
  --pdf ssrn-4204819-016.pdf \
  --expect ssrn-4204819-016.csv \
  -- --rotation

t 'arXiv 2304.10304 p5: matplotlib markers as Form XObject /M0 (8-Bezier filled circle), log-log, 10^n labels, minor ticks' \
  --pdf 2304_10304v3-005.pdf \
  --expect 2304_10304v3-005.csv

t 'computer depreciation p189: two scatter plots, every marker outline written twice (Distiller), each drawing reported (all points are output, those at the same place too), clipped markers' \
  --pdf Estimatingcomputerdepreciationauctiondata-001.pdf \
  --expect Estimatingcomputerdepreciationauctiondata-001.csv

t 'broken-axes: four Excel graphs with axis breaks (wiggle lines) on x and y; labels edited by white boxes; all points mapped piecewise' \
  --pdf broken-axes.pdf \
  --expect broken-axes.csv

t 'grid-line-axes: six graphs, axes from grid lines, all labels drawn as outlines (incl. '"'"'%'"'"'), x-axis breaks with one label beyond the wiggle, figure legend with unreadable names' \
  --pdf grid-line-axes.pdf \
  --expect grid-line-axes.csv

t 'symbols-on-axes: three graphs, '"'"'+'"'"' markers sitting on the axes, colour-swatch legend' \
  --pdf symbols-on-axes.pdf \
  --expect symbols-on-axes.csv

t 'log-inset: two graphs, log y axis with unlabelled minor ticks and a x10^-9 multiplier, two inset graphs; the model line named by the legend reported beside the measurements (legend read first)' \
  --pdf log-inset.pdf \
  --expect log-inset.csv

t 'nominal-axis: category x axis (outlined, unreadable names numbered #1..#35)' \
  --pdf nominal-axis.pdf \
  --expect nominal-axis.csv

t 'short-years: '"'"'95-style year labels, log axis, nominal feature-size axis' \
  --pdf short-years.pdf \
  --expect short-years.csv

t 'lattice-panels: 216 panels on one page, merged tick labels '"'"'510 20'"'"', figure legend' \
  --pdf lattice-panels.pdf \
  --expect lattice-panels.csv

t 'month-axis: month names at ticks with years below (year + month/12), dashed line series' \
  --pdf month-axis.pdf \
  --expect month-axis.csv

t 'histogram: 16 small histograms, short bars that look like squares' \
  --pdf histogram.pdf \
  --expect histogram.csv

t 'frame-corner-axes: two graphs, '"'"'+'"'"' markers, body text beside the plot is no legend' \
  --pdf frame-corner-axes.pdf \
  --expect frame-corner-axes.csv

t 'plus-symbols-log-axes: six panels of '"'"'+'"'"' markers, log y axis, numbered colour legend (1..8); markers beyond the axis ranges (clipped out of view) are reported, assigned to the graph they were clipped to' \
  --pdf plus-symbols-log-axes.pdf \
  --expect plus-symbols-log-axes.csv

t 'State_IT_Project_Management_in_UK-056: no graph, one large ruled table of numbers (24 rules across its width, column rules cut cell by cell); no row of it is taken for a plot, no meta file' \
  --pdf State_IT_Project_Management_in_UK-056.pdf \
  --meta - \
  --stderr 'No vector graphics found'

t 'ThomasBockPhD-073, with meta file: four pdfLaTeX scatter plots of plus markers (26 MB of drawing instructions, 153 329 markers, 49 032 of them on one spot, each with its own horizontal stroke); the stacked copies are looked at once for legend keys (it took many minutes); a stray point beside the annotation "RMSE: 2.14" is no legend key' \
  --pdf ThomasBockPhD-073.pdf \
  --meta ThomasBockPhD-073.meta.csv \
  --counts '1 plus=134915|2 plus=12848|3 plus=2783|4 plus=2783'

t 'Memory_systems_cacheDRAMdisk-051, with meta file: InDesign page of three bar charts whose x ticks are labelled twice: bandwidths 0.8 ... 25.6 (numbers that fit no scale: categories) and, for each group of bars, its channel configuration in the x_group column (slanted under the GCC and BZIP charts, set last letter first; slanted above the PERL bars, whose axis has no ticks and whose 12.8 and 25.6 come as one string); stacked bars of five segments, the black ones thick strokes, the grey ones 0.17 pt thin; BZIP legend inside its plot with a white swatch drawn as an outline only; GCC named by the page colours, PERL (one colour) not' \
  --pdf Memory_systems_cacheDRAMdisk-051.pdf \
  --expect Memory_systems_cacheDRAMdisk-051.csv \
  --meta Memory_systems_cacheDRAMdisk-051.meta.csv

t 'cheyette2024limited-011, with meta file: four ggplot panels, all text outlined, no tick marks anywhere: axis positions from the labels (the y axis of panel (a) from two labels at the plot corner; the minus signs in panel (c) are no ticks; the labels of panel (d) not kept by error-bar caps read as ticks); markers of (c) and (d) drawn in layers, their pale faces dropped; the translucent rings of panel (b), flattened into pieces, rebuilt from their white faces (300 rings), its dotted diagonal (one path of 107 dots) no markers; two-key line legends with unreadable names flagged as keys' \
  --pdf cheyette2024limited-011.pdf \
  --expect cheyette2024limited-011.csv \
  --meta cheyette2024limited-011.meta.csv

t 'ArianeWuerbach-Phd-064, with meta file: two R lattice panels side by side (Female, Male) sharing one frame; the x axis of the left panel at the bottom and of the right panel at the top, each line across both panels, cut at the panel border; the right panel borrows the y scale of the left (its unlabelled ticks on the right edge); about ten open circles per observation; one lattice on shared scales named by its strips, one graph' \
  --pdf ArianeWuerbach-Phd-064.pdf \
  --meta ArianeWuerbach-Phd-064.meta.csv \
  --counts '1 open-circle=86513'

t 'Maj-Petr_PhD-077, with meta file: four ggplot heat maps (geom_bin2d): a point per tile, its value read off the log colour bar (an inline image) beside it, the bar ticks no minus signs; titles under the axis title of the graph above; a two-label log x axis (10, 1000)' \
  --pdf Maj-Petr_PhD-077.pdf \
  --meta Maj-Petr_PhD-077.meta.csv \
  --counts '1 tile=3017|2 tile=3705|3 tile=3137|4 tile=4526'

t '10.5445IR1000121285-038, with meta file: six matplotlib panels of transfer curves (log y axes from 10^-11 to 10^-3), each with a legend of seven V_DS values in two columns: the numbers name the series (0.01 ... 1) and are no right y axis (no scale on both sides), the heading V_DS names no key, panel (f) is not split by its 10^-11 grid line; a grey square of the next figure under the caption is no legend key' \
  --pdf 10.5445IR1000121285-038.pdf \
  --expect 10.5445IR1000121285-038.csv \
  --meta 10.5445IR1000121285-038.meta.csv \
  --no-stderr 'scale on both sides'

t '2305.15675v1-015, with meta file: 85 MB of drawing (34 000 dashes no longer compared pair by pair for minus signs: 30 s, was over 5 minutes); a horizontal box plot of 10 features, boxes as short as 0.25 pt; three histograms, the middle one log-log (labels 10^1, 10^3 and 10^2, 10^4 alone make log axes; its bars, clipped at the plot bottom, stand there and no longer hide the x labels under the plot)' \
  --pdf 2305.15675v1-015.pdf \
  --expect 2305.15675v1-015.csv \
  --meta 2305.15675v1-015.meta.csv

t 'BehavioralNetworkScience-121 (--errbars), with meta file: seven R strip charts, x jittered about two nominal tick labels (early, late) that sit on the only two ticks; each group mean and standard error drawn as a capped bar with no marker (an H on its side) is a point, symbol errorbar, with y_low and y_high' \
  --pdf BehavioralNetworkScience-121.pdf \
  --expect BehavioralNetworkScience-121.csv \
  --meta BehavioralNetworkScience-121.meta.csv \
  -- --errbars

t 'monotonicity-025, with meta file: six Stata scatter plots of 1 628 to 1 729 dots (9 928 in all, many at the same place) under a lowess curve and confidence band; dots that happen to lie under the curve of their colour are data, no longer taken for its vertices' \
  --pdf monotonicity-025.pdf \
  --meta monotonicity-025.meta.csv \
  --counts '1 band-lower=50|1 band-upper=50|1 filled-circle=1638|1 line=50|2 band-lower=50|2 band-upper=50|2 filled-circle=1729|2 line=50|3 band-lower=50|3 band-upper=50|3 filled-circle=1630|3 line=50|4 band-lower=50|4 band-upper=50|4 filled-circle=1637|4 line=50|5 band-lower=50|5 band-upper=50|5 filled-circle=1666|5 line=50|6 band-lower=50|6 band-upper=50|6 filled-circle=1628|6 line=50'

t 'horowitz2014-004, with meta file: eight graphs on a page: y labels with SI units (10 mW ... 1 W, 22 nm ... 1.5 um, 10 MHz ... 5 GHz with the units drawn as outlines: the prefix step read from the fall 500 -> 1), an inset (Vdd 1-5 V over 1985-2015) inside a plot whose grid line must not take its labels, Helvetica+T42 glyphs named s0..s9 read by their outlines, 1x 2x 5x ... at equal spacing (a log axis fitted to its decades), legend keys of distinct shapes naming points coloured along a colour bar, a range dash in an unembedded Identity font; the bottom two graphs colour their points along unlabelled jet colour bars (1986 ... 2002) beside the right axis; each point gets the year its colour stands for in a column named year (the bar labels are all whole years); the grey comparison points and the legend keys get none; the middle row is not given the bars below it' \
  --pdf horowitz2014-004.pdf \
  --expect horowitz2014-004-heatmap.csv \
  --meta horowitz2014-004-heatmap.meta.csv

t '978-3-031-36060-2_2-006, with meta file: three d3 line charts with the y axis on the right and dates (01 Jan 2015 ...) on the x axis drawn nearly upright; each curve converted to one filled outline (overlapping short strokes) is traced along its centre line and simplified to its corners; y labels 2.00B ... 18.0B read as billions (a fraction of a byte is no size), 500M beside them' \
  --pdf 978-3-031-36060-2_2-006.pdf \
  --expect 978-3-031-36060-2_2-006.csv \
  --meta 978-3-031-36060-2_2-006.meta.csv

t 'Mohamed_Rakha_PhD-072, with meta file: a ggplot hexbin plot (Cairo) of 268 grey hexagons, each valued by the log colour bar (count, 1 ... 8103.08) that Cairo paints as a clip box filled with a tiling pattern holding a 3 x 21 image; the four quadrant labels drawn 25 776 times each are read once (the page took 88 s, now about 3 s)' \
  --pdf Mohamed_Rakha_PhD-072.pdf \
  --expect Mohamed_Rakha_PhD-072.csv \
  --meta Mohamed_Rakha_PhD-072.meta.csv

t 'ArianeWuerbach-Phd-219, with meta file: 19 R trace plots turned a quarter turn on the page (iteration labels at 90 degrees, value labels at 180); Arial tick labels with no ToUnicode map read through the Mac standard glyph order of the CID font; each trace a stroked polyline of 5 254 segments, some written as straight curves, every vertex reported (repeated ones too); no second graph framed over a plot with the scale of the plot beside it; titles rho1 ... rho19 with two-digit subscripts; the page took 56 s, now about 10 s' \
  --pdf ArianeWuerbach-Phd-219.pdf \
  --meta ArianeWuerbach-Phd-219.meta.csv \
  --counts '1 line=5254|2 line=5263|3 line=5255|4 line=5268|5 line=5256|6 line=5255|7 line=5260|8 line=5263|9 line=5265|10 line=5264|11 line=5269|12 line=5261|13 line=5255|14 line=5269|15 line=5252|16 line=5247|17 line=5255|18 line=5270|19 line=5261'

t '1356058.1356080-007, with meta file: an Excel scatter plot whose four + markers (GCC -O1, -O2, -O3, -Os) are drawn as four half-arm strokes and the x reference point as four filled half-arms; arrows from the labels -O1 ... -Os point at the + markers, their heads (open triangles) no points and their labels in the label column; small dots drawn as a fill and a slightly smaller outline are one point; the bars of Figure 6, one per category in four greys, take no names from other legends' \
  --pdf 1356058.1356080-007.pdf \
  --expect 1356058.1356080-007.csv \
  --meta 1356058.1356080-007.meta.csv

t '2355585.2355594-006, with meta file: four matplotlib violin panels stacked on one x axis, each its own log scale (outlined labels 10^+4.0 ... 10^-2.0, the plus as tall as the digits, fractional exponents); the shared y axis line split at the panel borders; 32 violins per panel, every stroke a filled outline, each giving box-min, box-q1, box-q3, box-max; the level marks at 10^0 in every violin a reference, not medians; categories numbered at the ticks (slanted outlined names, two run together); grid-line dots no heat-map tiles; round letters of the names no markers' \
  --pdf 2355585.2355594-006.pdf \
  --expect 2355585.2355594-006.csv \
  --meta 2355585.2355594-006.meta.csv

t 'PsychologyToPhylogeny-AnalysisCultEvo-170, with meta file: two ggplot scatter plots of 782 artists side by side sharing the y axis (the right one has no axis line, only grid lines and a small gap), the right x labels 0, 5M ... 20M in millions; the caption Figure B.3 (an appendix letter) found for both' \
  --pdf PsychologyToPhylogeny-AnalysisCultEvo-170.pdf \
  --expect PsychologyToPhylogeny-AnalysisCultEvo-170.csv \
  --meta PsychologyToPhylogeny-AnalysisCultEvo-170.meta.csv

t 'VaskeBeaman2006-Lessonslearned-003, with meta file: six bar charts without tick marks; the right-hand x axes labelled with nominal day counts in two alternating rows (1 3 5 ... over 2 4 6 ...) merged into one category per bar, 2.8 pt apart; the frame sides pairing the first and last labels are no scale; bars of 1, as tall as wide, are bars; the right frame of 1e takes none of 1f y labels; left-aligned titles Figure 1a ... 1f, each above its own graph and no caption of the one above' \
  --pdf VaskeBeaman2006-Lessonslearned-003.pdf \
  --expect VaskeBeaman2006-Lessonslearned-003.csv \
  --meta VaskeBeaman2006-Lessonslearned-003.meta.csv

t 'ESEUR-intro, with meta file: R line charts whose lines run outside the plot box they are clipped to; GSR lower regions below the y range (and their first ten months, broken off by missing values, wholly out of view) and Wang counts left of xlim kept with every vertex; E-Commerce cut by R where it leaves the device, the cut ends dropped and the pieces joined; fitted lines over markers and two-point chords not reported; the x axis title of the upper of two same-width panels is no title of the lower' \
  --pdf ESEUR-intro.pdf \
  --expect ESEUR-intro.csv \
  --meta ESEUR-intro.meta.csv \
  -- --pages 2,6,7,9,10,11,16

t 'roache_fundamentals_2009-193: no graph, three Word tables (header rule and column rules only); one column of two tables taken for a plot whose category axes repeat one heading word (R R, actual actual) is a table, no meta file' \
  --pdf roache_fundamentals_2009-193.pdf \
  --meta - \
  --stderr 'No vector graphics found'

t 'Sovinsky-paper-017, with meta file: Stata line chart printed by PDF-XChange, two y scales; each line a two-point stroke per piece, with extra vertices and pieces of at most 12 pt, read back at the quarters (27 points each); the dashed line stroked dash by dash, chained (corners in gaps restored); level pieces kept; legend keys of stroked dashes below the plot name the series, left axis and right axis; the form BBox clips the old caption Figure 4' \
  --pdf Sovinsky-paper-017.pdf \
  --expect Sovinsky-paper-017.csv \
  --meta Sovinsky-paper-017.meta.csv

t 'PhysRevResearch.3.033169-009, with meta file: two graphs with a log scale on the left and a linear one on the right, tick labels drawn as outlines in the colour of the series they carry (blue left, red right), so each series takes its scale from the label colour; circles rebuilt from the round letters of those labels and of the unread epsilon title, outside the plots, are no points (10 points per series)' \
  --pdf PhysRevResearch.3.033169-009.pdf \
  --expect PhysRevResearch.3.033169-009.csv \
  --meta PhysRevResearch.3.033169-009.meta.csv

t 'Seongmin-PhD-036, with meta file: four R barplot charts with a y scale on each side and no x axis line, the bar groups named by slanted labels (VSM(γ : 0.6) joined across the spaced colon) between the facing axes; axis lines of different heights still one graph with two scales; each axis title names a legend entry (Compilations left, Executions right; Deletions(line) left, Time(sec) right), the title search stopping at the nearest column; bars reported beside the labelled CPD EPD TPD points, whose values go to the points, not the bars; tick labels 1000 ... 3500 set in one run split' \
  --pdf Seongmin-PhD-036.pdf \
  --expect Seongmin-PhD-036.csv \
  --meta Seongmin-PhD-036.meta.csv

t '2020.01.30.927558.full-023 (--errbars), with meta file: seven bar charts in two rows, each row on one x axis line with a y scale at its left end only, each panel ticked 1 to 8 (the line shared out between the panels, which borrow the row y scale); bars hanging from 0 with error bars, not box plots; a cross where an error bar crosses a bar of almost 0 is that bar; the zero line with the panel titles above the plot is no category axis; titles dipping into the plot; asterisks are no labels' \
  --pdf 2020.01.30.927558.full-023.pdf \
  --expect 2020.01.30.927558.full-023.csv \
  --meta 2020.01.30.927558.full-023.meta.csv \
  -- --errbars

t '2020.01.30.927558.full-026 (--errbars), with meta file: four horizontal bar charts with error bars, model names set flush left up the y axes (no ticks), names in two fonts joined at the comma; a short bar outline taken for a square is the bar; a caption line starting mid-line with (B) is no sub-caption' \
  --pdf 2020.01.30.927558.full-026.pdf \
  --expect 2020.01.30.927558.full-026.csv \
  --meta 2020.01.30.927558.full-026.meta.csv \
  -- --errbars

t '2020.01.30.927558.full-030 (--errbars), with meta file: nine bar charts with error bars; panel A beside two rows of four (E1 ... E8), its three bars wider than a quarter of its narrow plot (90% of the category spacing allowed); panel titles inside the top of their plots, beside bar tops, and below the slanted labels of the panels above, are titles and not labels' \
  --pdf 2020.01.30.927558.full-030.pdf \
  --expect 2020.01.30.927558.full-030.csv \
  --meta 2020.01.30.927558.full-030.meta.csv \
  -- --errbars

t '2020.01.30.927558.full-048, with meta file: a MATLAB heat map stored as a JPEG picture (12 models by 408 datasets, 556 x 319 pixels) read cell by cell (one per dataset, the x axis ticked only at the experiment borders and hanging from the frame), each cell valued on the JPEG colour bar at the right of the row (by brightness where the colour is lost); the Average bars beside it take its rows and their values from their colours; model names flush left beside ticks; the colour bar scale is no axis; its title turned beside it; titles of words set apart; short-bar outlines dropped; seven bar charts below' \
  --pdf 2020.01.30.927558.full-048.pdf \
  --expect 2020.01.30.927558.full-048.csv \
  --meta 2020.01.30.927558.full-048.meta.csv

t 'economies-open-intelligence-005, with meta file: two plotly stacked area charts (svg2pdf), 16 and 13 translucent bands, each one polygon along its top and back along its bottom at the same 265 x positions; each top vertex a point (area) with the band bottom in y_base; bands named by the legend circles of their colour; each legend on its own chart paper (the developer legend is nearer the lower plot); a number inside a legend label (Top 20 (Inclusive)); the bands were read as outlined lines (8 minutes)' \
  --pdf economies-open-intelligence-005.pdf \
  --expect economies-open-intelligence-005.csv \
  --meta economies-open-intelligence-005.meta.csv

t '3832783.3834484-004, with meta file: three Excel bar charts (Foxit printer) placed as three forms each showing one chart of the same three-chart drawing, the rest outside its box or under a white page box; the x axis ticked on the 0.00% line with its category names below the plot at -5.00%, between the ticks; bar values moved off their columns (14.31%, 2.88%) matched by the value they state; running header in two parts 56 pt apart' \
  --pdf 3832783.3834484-004.pdf \
  --expect 3832783.3834484-004.csv \
  --meta 3832783.3834484-004.meta.csv

t '460-201, with meta file: four R plots flattened by InDesign, 39 MB of drawing (was 6 min 40 s, then 72 s, 41 s now; words grouped by buckets of glyphs, copies left out of bar stacking): 150 000 open circles in two scatter plots (outlined text grouped only near real glyphs; fragment centres, bar stacking and short-bar checks indexed); a Q-Q plot of 37 676 squares drawn twice over in the same order (both drawings reported: all points are output, those at the same place too); a histogram of outlined rectangles (bars); outlined titles unread' \
  --pdf 460-201.pdf \
  --expect 460-201.csv \
  --meta 460-201.meta.csv \
  --max-time 90

t '2020.01.30.927558.full-012 (--errbars), with meta file: twelve MATLAB panels; four line panels in a lattice, the upper ones redrawing the lower x axis line without labels (x borrowed down the column), the upper right one of open axes taking the column x and row y scales; the legend of filled band line samples beside one panel names the lines of all four; titles set as separate word pieces centred as a line; a turned axis title beside a title no legend label; markers filled, stroked and outlined twice kept once; four scatter panels and four low/high panels with error bars' \
  --pdf 2020.01.30.927558.full-012.pdf \
  --expect 2020.01.30.927558.full-012.csv \
  --meta 2020.01.30.927558.full-012.meta.csv \
  -- --errbars

t '2602.03839v2-029, with meta file: six matplotlib line charts in two rows of three, lines with shaded bands drawn as outlines of thousands of edges (was 25 minutes: each slice against every edge, each slice middle against every other; now 7 s)' \
  --pdf 2602.03839v2-029.pdf \
  --expect 2602.03839v2-029.csv \
  --meta 2602.03839v2-029.meta.csv

t 'gopinath2014mutations-004, with meta file: four R smoothScatter density plots, 15 876 tiles each, titled (a) ... (d) two by two over one description each: one lattice named by its titles, read top down; read as heat tiles only (the columns of tiles and the cut edge cells were also read as 16 000 stacked bars; 12 minutes, each mark against every bar; now 20 s)' \
  --pdf gopinath2014mutations-004.pdf \
  --expect gopinath2014mutations-004.csv \
  --meta gopinath2014mutations-004.meta.csv

t '2407.03385v3, with meta file: a 28-page paper (was 3.5 minutes and no vector graphics found): ten 15 016 x 1 252 pictures checked for colour strips by sampled rows, their PNG predictors undone by qpdf; matplotlib Type 3 fonts with codes renumbered from 0 and glyph-number names (uni00000013) read in the Macintosh glyph order, their em taken from the font box (labels at Tf 0.82 are 8 pt); nine graphs on pages 2, 8, 16, 21, 22 and 23' \
  --pdf 2407.03385v3.pdf \
  --expect 2407.03385v3.csv \
  --meta 2407.03385v3.meta.csv

t 'no.ntnu_inspera_146721987_149459097-031: no graph, two LaTeX tables drawn cell by cell (white filled cells, rules in pieces); the second column of the first, beside a column rule, was a category axis whose names stand inside the box, its headings x categories, the cells bars' \
  --pdf no.ntnu_inspera_146721987_149459097-031.pdf \
  --meta - \
  --stderr 'No vector graphics found'

t 'ESEUR-102, with meta file: a network diagram over an R scatter of 81 942 pluses on a log y axis with fitted quantile lines; the box finder looks strokes up by sorted index and asterisk parts are filed by centre (100 s, now 22 s), every plus reported' \
  --pdf ESEUR-102.pdf \
  --expect ESEUR-102.csv \
  --meta ESEUR-102.meta.csv

t 'ESEUR-slowpages, with meta file: one page of R plots of thousands of points, lines drawn as thousands of separate strokes; the pieces join series through indexed end points, and lone capped bars, caps, legend neighbours and line sample rows are looked up by sorted index' \
  --pdf ESEUR-slowpages.pdf \
  --expect ESEUR-slowpages.csv \
  --meta ESEUR-slowpages.meta.csv

t 'prob-book-171, with meta file: two scatter plots of 1000 filled black circles each, every dot a strip of thin triangles that begins and ends with a sliver of no width, the dots 3.3 x 4.4 pt (printed to PDF at unequal scales) and crowded; minus signs written as soft hyphens; the samples have means near 0, standard deviations near 1 and correlations 0.0 and 0.49' \
  --pdf prob-book-171.pdf \
  --expect prob-book-171.csv \
  --meta prob-book-171.meta.csv

t 'no.ntnu_inspera_146721987_149459097-037, with meta file: a matplotlib scatter plot of 11 714 markers in two colours, each filled and then stroked as separate paths (joined into one path by the normalisation stage); the minus of the y labels is glyph 0xED of a Type 3 font renumbered from 0, a lone bar about the middle, read as a minus sign (-30 to 40)' \
  --pdf no.ntnu_inspera_146721987_149459097-037.pdf \
  --expect no.ntnu_inspera_146721987_149459097-037.csv \
  --meta no.ntnu_inspera_146721987_149459097-037.meta.csv

t 'no.ntnu_inspera_146721987_149459097-040, with meta file: a matplotlib scatter plot of 11 712 points coloured by library on a colour bar; its labels are a Type 3 font (glyphs zero, one, A ... in 2048 units to the em, a matrix of 0.004883) whose size was taken for 0.6 pt, so no label was read and no graph found; each point valued on the colour bar, in a column named Library after its title; the 30 colours read 0.97 to 29.84 (libraries 1 to 30)' \
  --pdf no.ntnu_inspera_146721987_149459097-040.pdf \
  --expect no.ntnu_inspera_146721987_149459097-040-heatmap.csv \
  --meta no.ntnu_inspera_146721987_149459097-040-heatmap.meta.csv

t 'Keynote_LuigiLavazza_EmpiricalSoftEng-003: no graph, a slide whose background of fine horizontal and vertical lines is 18 700 inline image tiles, printed turned; the inline images are read by the tokenizer, not qpdf (6 s, now 2 s)' \
  --pdf Keynote_LuigiLavazza_EmpiricalSoftEng-003.pdf \
  --meta - \
  --stderr 'No vector graphics found'

t 'prob-book-171 with --debug: the normalisation stage and the filter chain name the steps that changed the drawing and the symbols (the 36000 triangles of the strip discs redrawn as 2000 circles by the normaliser strip_discs, the caption dot dropped by drop_symbols_in_prose)' \
  --pdf prob-book-171.pdf \
  --counts '1 filled-circle=1000|2 filled-circle=1000' \
  --stderr 'normaliser strip_discs: paths -36000 +2000, texts -0 +0, words -0 +0' \
  --stderr 'rule drop_symbols_in_prose: dropped 1, added 0, changed 0' \
  -- --debug

t 'BehavioralNetworkScience-319: no graph, nine grids of thousands of coloured squares (no tick labels, axis titles or legend); the tick groups made by the squares edges are checked against the squares through a grid, each decided as soon as its count is reached (8 minutes, now 11 s)' \
  --pdf BehavioralNetworkScience-319.pdf \
  --meta - \
  --stderr 'No vector graphics found'

t 'BehavioralNetworkScience-305: no graph, a network diagram whose names and edges are filled outlines (tens of thousands of slivers under 1 pt, read only by their proportions; outlined glyphs rasterised span by span)' \
  --pdf BehavioralNetworkScience-305.pdf \
  --meta - \
  --stderr 'No vector graphics found'

t 'w21074-035: no graph, two ruled regression tables one above another (coefficients with significance stars, standard errors in brackets); one column running through both is no plot, no meta file' \
  --pdf w21074-035.pdf \
  --meta - \
  --stderr 'No vector graphics found'

t 'unified-noise-bayes-019, with meta file: six MATLAB scatter panels whose markers are flattened into fragments, 510 circles rebuilt (each with a confidence) and no warning about it; log axes 0 (at the place of 1), 10, 100, 250' \
  --pdf unified-noise-bayes-019.pdf \
  --expect unified-noise-bayes-019.csv \
  --meta unified-noise-bayes-019.meta.csv \
  --no-stderr 'flattened into fragments'

t 'log-clipped-markers: circles flattened into fragments and clipped; rebuilt with stacking counts and a confidence for each, no warning about it' \
  --pdf log-clipped-markers.pdf \
  --expect log-clipped-markers.csv \
  --no-stderr 'flattened into fragments'

t 'encrypted: AES-128, empty user password' \
  --pdf encrypted.pdf \
  --expect schumpeter-001.csv \
  --keep

t 'encrypted-password: needs --password secret' \
  --pdf encrypted-password.pdf \
  --expect schumpeter-001.csv \
  --keep \
  -- --password secret

t 'encrypted-password: without the password the file is refused' \
  --pdf encrypted-password.pdf \
  --exit 1 \
  --stderr 'needs a password'

t 'synthetic encryption rc4-40 gives the unencrypted output' \
  --pdf enc-rc4-40.pdf \
  --expect enc-plain.csv

t 'synthetic encryption aes256 gives the unencrypted output' \
  --pdf enc-aes256.pdf \
  --expect enc-plain.csv \
  --keep

t 'synthetic encryption aes256-r5 gives the unencrypted output' \
  --pdf enc-aes256-r5.pdf \
  --expect enc-plain.csv \
  --keep

t 'synthetic encryption rc4-user gives the unencrypted output' \
  --pdf enc-rc4-user.pdf \
  --expect enc-plain.csv \
  --keep \
  -- --password secret

t 'bad-stream: a corrupt Ascii85 stream is skipped with a warning' \
  --pdf bad-stream.pdf \
  --expect schumpeter-001.csv \
  --keep \
  --stderr 'corrupt ASCII85Decode stream was skipped'

t 'damaged: rejected with an error' \
  --pdf damaged.pdf \
  --exit 1 \
  --stderr 'damaged beyond repair'

t 'not-a-pdf: rejected with an error' \
  --pdf not-a-pdf.pdf \
  --exit 1 \
  --stderr 'not a PDF file'

t 'no-graph: no graph with numbered axes' \
  --pdf no-graph.pdf \
  --stderr 'No vector graphics found'

t '3297663.3310314-005: four ruled tables (column headings, row names, shaded cells, a number in each cell) are no graphs' \
  --pdf 3297663.3310314-005.pdf \
  --stderr 'No vector graphics found'

t 'Main_causes_of_missing_errors_testing-006: a 3 x 3 table of percentages whose rules pass for axes, a column of it for y labels and words of its caption for categories; a grid of numbers is no graph' \
  --pdf Main_causes_of_missing_errors_testing-006.pdf \
  --stderr 'No vector graphics found'

t '564-010: a table of numbers ruled with thin filled rectangles (0.5 pt squares at the joints, row names t14 ... t28, numbers split by thin spaces) is no graph' \
  --pdf 564-010.pdf \
  --stderr 'No vector graphics found'

t 'prob-book-038: a page of mathematics (shaded definition boxes ruled above and below, bracket glyphs drawn as outlines, numbers in the prose) is no graph' \
  --pdf prob-book-038.pdf \
  --stderr 'No vector graphics found'

t 'many-shapes: no graph with numbered axes' \
  --pdf many-shapes.pdf \
  --stderr 'No vector graphics found'

t 'zero-width-glyph: no graph with numbered axes' \
  --pdf zero-width-glyph.pdf \
  --stderr 'No vector graphics found'

t '1953-02_#03-096 with --debug: a scanned page (one JBIG2 picture over the page, four graphs in it) with invisible OCR text and 177 strokes traced from its grid lines by Acrobat Paper Capture is no graph: the page is set aside as a scan' \
  --pdf '1953-02_#03-096.pdf' \
  --stderr 'a scanned page' \
  -- --debug

t '2000_005_001_13754-051: a filled-in report documentation form (Standard Form 298), ruled into numbered cells, is no graph: two cell headings off the ends of two rules (security, UNCLASSIFIED) make no category axis' \
  --pdf 2000_005_001_13754-051.pdf \
  --stderr 'No vector graphics found'

t 'doubtful-axes: no graph with numbered axes' \
  --pdf doubtful-axes.pdf \
  --stderr 'No vector graphics found'

t 'synthetic-date-axis: date tick labels ('"'"'Jan 2010'"'"', python-dateutil) and glyph names in /Differences incl. the /fi ligature (fontTools); exact known values' \
  --pdf synthetic-date-axis.pdf \
  --expect synthetic-date-axis.reference.csv \
  --tol 0.001 \
  --keep

t 'synthetic-date-axis: the title, read through glyph names with the /fi ligature (fontTools), is found (--debug; titles are not output)' \
  --pdf synthetic-date-axis.pdf \
  --expect synthetic-date-axis.reference.csv \
  --tol 0.001 \
  --keep \
  --stderr 'graph 1 title: '"'"'Profits by month'"'"'' \
  -- --debug

t 'no-graph with -o: no output file is created' \
  --pdf no-graph.pdf \
  --stderr 'No vector graphics found' \
  --out points.csv

t 'histogram with -o: the output file holds the points' \
  --pdf histogram.pdf \
  --expect histogram.csv \
  --keep \
  --out points.csv

t '1209.1411v2-013: four log-log graphs, outlined labels whose exponent minus signs are separate dashes, points beyond the axis values (clipped out of view) reported, in-graph legend with unreadable names' \
  --pdf 1209.1411v2-013.pdf \
  --expect 1209.1411v2-013.csv

t '2001.10488v4-56: a 69 MB content stream drawing 200 000 circle markers (2.9 million operators) must finish (about a minute) with every marker' \
  --pdf 2001.10488v4-56.pdf \
  --stderr 'MB of drawing instructions' \
  --counts '2 filled-circle=100000|3 filled-circle=99989|1 line=335'

t 'overflow-exponent: body text '"'"'10^602'"'"' (a superscript) is no number - no crash, no graph' \
  --pdf overflow-exponent.pdf \
  --stderr 'No vector graphics found'

t '2001.10488v4-121: two 3-D cube plots (not processed) and a degenerate box 3x10^9 points across - must finish quickly with no graph' \
  --pdf 2001.10488v4-121.pdf \
  --stderr 'No vector graphics found'

t 'S1383762124002030 page 9: box plots with 472 000 outlier circles in a 92 MB Form XObject (2.3 million operators) - must finish in well under a minute without exhausting memory; only the point counts are checked; 21 boxes in graphs 2 and 3 (a box filled and outlined across a rounding edge is one box), none in graph 1 where they are squashed flat; within 1300 MB of address space (it needed 1380 MB: a corner table built for picture markers on a page of none, and a marker classification kept on each subpath as a dict)' \
  --pdf S1383762124002030.pdf \
  --stderr 'MB of drawing instructions' \
  --counts '1 open-circle=240613|2 box-max=21|2 box-median=21|2 box-min=21|2 box-q1=21|2 box-q3=21|2 open-circle=218658|3 box-max=21|3 box-median=21|3 box-min=21|3 box-q1=21|3 box-q3=21|3 open-circle=13121' \
  --max-memory 1300 \
  -- --pages 9

t 'ESEUR-013: book page with two R graphs in the margin: plus markers under a fitted curve, and six coloured line series named by a legend of filled squares; also run under typeguard (the run-time types case), where the line legend once failed the page' \
  --pdf ESEUR-013.pdf \
  --expect ESEUR-013.csv

t 'meta file: figure numbers and captions set apart from their label ("Figure 1."), category and numeric axes, several pages' \
  --pdf swed-bank.pdf \
  --expect swed-bank.csv \
  --meta swed-bank.meta.csv

t 'meta file: four graphs stacked two by two, one lattice, share the caption below the figure' \
  --pdf rofpc-19.pdf \
  --expect rofpc-19.csv \
  --meta rofpc-19.meta.csv

t 'meta file: a double-spaced caption, untitled graphs, log axes' \
  --pdf 1209.1411v2-013.pdf \
  --expect 1209.1411v2-013.csv \
  --meta 1209.1411v2-013.meta.csv

t 'meta file: x10^-9 axis multiplier applied to the tick values, inset graphs, numbered section figure (3.2)' \
  --pdf log-inset.pdf \
  --expect log-inset.csv \
  --meta log-inset.meta.csv

t 'meta file: date axis ticks, title and no caption' \
  --pdf synthetic-date-axis.pdf \
  --counts '1 filled-square=8' \
  --meta synthetic-date-axis.meta.csv

t 'cumulative-evol-hollywood-film-crews-007, with meta file: three log-scale panels whose outlined axes and tick labels are drawn up to four times over in the same place (repeated glyphs are one glyph); 1910 to 2010 and 3 to 3000 read in all three' \
  --pdf cumulative-evol-hollywood-film-crews-007.pdf \
  --expect cumulative-evol-hollywood-film-crews-007.csv \
  --meta cumulative-evol-hollywood-film-crews-007.meta.csv

t '2401.16279-023, with meta file: two log y axes labelled only 10^2, scaled by their minor ticks (2 to 9 times each power of ten); x labels 10^-2 and 10^-1 whose minus signs are drawn bars; error bars of a log bar chart clipped off the page do not hide those bars' \
  --pdf 2401.16279-023.pdf \
  --expect 2401.16279-023.csv \
  --meta 2401.16279-023.meta.csv

t 'sarroRE15-008, with meta file: eight R box plots (pdfTeX): boxes filled and outlined, dashed whiskers with caps, boxes of no height (just a median line), boxes without whiskers; outliers in a re-encoded ZapfDingbats subset (the circle as code 33), drawn as outlines' \
  --pdf sarroRE15-008.pdf \
  --expect sarroRE15-008.csv \
  --meta sarroRE15-008.meta.csv

t '2308.04785-006, with meta file: two seaborn correlation matrices with category axes both ways; each cell a coloured square with its coefficient printed in it (a label per square, values in neighbouring cells run together are split, a value just after a y label is not lost with it); the grid of numbers is no table; the colour bar is an image (indexed colours): each cell a heat-map tile whose colour-bar value agrees with its printed coefficient, in a column named correlation (Correlation matrices in the caption)' \
  --pdf 2308.04785-006.pdf \
  --expect 2308.04785-006.csv \
  --meta 2308.04785-006.meta.csv

t '3485513-020, with meta file: three Google Sheets charts without frames or x ticks; a dot chart of 30 benchmarks whose names, slanted 60 degrees, mark the categories with their ends (2mm read as a word, not a length); two bar charts with rounded bars and soft shadows, the tallest rising above the top grid line, whose bar edges must not split the grid; the right chart averages the middle one' \
  --pdf 3485513-020.pdf \
  --expect 3485513-020.csv \
  --meta 3485513-020.meta.csv

t 'Korotayev_Doomsday_preprint-005 (--decimal-comma), with meta file: Excel scatter plot with decimal commas (x axis 4,0 ... 0,0 falling to the right, log y axis 1,E-10 ... 1,E-01 on the right)' \
  --pdf Korotayev_Doomsday_preprint-005.pdf \
  --expect Korotayev_Doomsday_preprint-005.csv \
  --meta Korotayev_Doomsday_preprint-005.meta.csv \
  -- --decimal-comma

t 'Korotayev_Doomsday_preprint-005 without --decimal-comma: by default a comma separates thousands, so the x labels 4,0 ... 0,0 read 40 ... 0 and the y labels 1,E-10 ... 1,E-01 as 1E-10 ... 1E-01' \
  --pdf Korotayev_Doomsday_preprint-005.pdf \
  --expect Korotayev_Doomsday_preprint-005-thousands.csv

t 'Statistical_Test_Coverage_for_Linux, with meta file: 14-page IEEE paper; page 10 left: outlined R labels in e-notation (1e+00 ... 1e+06, 5e-04 ... 5e-01) on log axes, 238 open circles; pages 6 and 11: line charts whose curves are no longer hidden by circles of a diagram in the other column; page 8: horizontal interval boxes without whiskers (estimate and 95 percent interval per estimator)' \
  --pdf Statistical_Test_Coverage_for_Linux.pdf \
  --expect Statistical_Test_Coverage_for_Linux.csv \
  --meta Statistical_Test_Coverage_for_Linux.meta.csv

t 'w21074-042, with meta file: Excel line chart whose y labels 0% to 100% are repeated on the right side, 0.2 pt higher, with no tick marks of their own: one scale, no warning' \
  --pdf w21074-042.pdf \
  --expect w21074-042.csv \
  --meta w21074-042.meta.csv

t 'wp_21_1036-019, with meta file: ggplot2 scatter of three series, each of 17 points drawn 175 to 525 times over (duplicates reported); squares with a plus (pch 12) are one marker, not box plots; the line samples on the grey legend key squares and the names beside them are no second scale' \
  --pdf wp_21_1036-019.pdf \
  --meta wp_21_1036-019.meta.csv \
  --counts '1 band-lower=240|1 band-upper=240|1 filled-square=4029|1 line=240|1 open-square-plus=3851|1 open-triangle=3676'

t 'Seongmin-PhD-044, with --rotation and meta file: a thesis page set sideways (content turned 90 degrees anticlockwise, page not rotated) holding four ggplot figures of two box-plot panels each; the page is read turned; panel ticks with no axis lines run together across panels and are split into even runs; turned y labels end at their ticks; a two-label time axis (1000, 2000) running past zero is log; legend key medians are no ticks; panels without a legend named by the page colours; flat ORBS boxes named by their dodge slot; outliers named by their box and filled by a dot glyph' \
  --pdf Seongmin-PhD-044.pdf \
  --expect Seongmin-PhD-044.rotation.csv \
  --meta Seongmin-PhD-044.meta.csv \
  -- --rotation

t 'Teaching-disciplined-softdev-008, with --errbars and meta file: three Statistica plots of means with 0.95 confidence bars; Fig. 4 category labels Exercise 2 ... 10 staggered over two rows, alternate ticks on each (Exercice 3 is spelt so in the PDF); markers are 10 x 9 pixel images of blue discs on white, no mask, with the dotted grid through them' \
  --pdf Teaching-disciplined-softdev-008.pdf \
  --expect Teaching-disciplined-softdev-008.errbars.csv \
  --meta Teaching-disciplined-softdev-008.meta.csv \
  -- --errbars

t '3576042-018, with meta file: six matplotlib line charts, all text outlined; tick marks filled as single segments (no glyphs); x labels 1 to 10 read upright though 6 and 9 read as well upside down; each framed legend below its x axis goes whole to the graph above; the I of HINDBR bridges its word, so the H is no marker' \
  --pdf 3576042-018.pdf \
  --expect 3576042-018.csv \
  --meta 3576042-018.meta.csv

t 'logpaper5Rediscoveries-007, with --errbars and meta file: Excel via PScript5 and Distiller; left, 37 dash markers (thin filled rectangles, a set of one size) with error bars on a log y axis, dotted fitted curve drawn as small turned pieces (no markers), and the D-Lognormal and D-Pareto curves its legend names reported beside the markers (legend read first); right, line chart named by its own legend (Year 1, Year 2, and the dotted Year 3 from x of 10 on, its steep start lost among the other lines), not the left one' \
  --pdf logpaper5Rediscoveries-007.pdf \
  --expect logpaper5Rediscoveries-007.errbars.csv \
  --meta logpaper5Rediscoveries-007.meta.csv \
  -- --errbars

t 'jordan-teh-026: four stem plots of Dirichlet process draws (one point per atom at the top of its stem; atoms of no mass drawn as strokes of no length or as dots on the axis); stems standing on the x axis like tick marks do not make axes' \
  --pdf jordan-teh-026.pdf \
  --expect jordan-teh-026.csv

t 'S1383762124002030 pages 6-7, with meta file: two-column journal pages, captions with monospaced words, category axes; autocorrelation stem plots (stems up and down from the 0 line, every lag)' \
  --pdf S1383762124002030.pdf \
  --expect S1383762124002030-p6-7.csv \
  --meta S1383762124002030-p6-7.meta.csv \
  -- --pages 6,7

t 'meta file: tool from the document information of a PDF that is itself a plot (as R writes it)' \
  --pdf synthetic-line-plus.pdf \
  --counts '1 filled-circle=7|1 plus=7' \
  --meta synthetic-line-plus.meta.csv

t 'meta file: no tool when the embedded graphic names only a printer driver and Distiller' \
  --pdf broken-axes.pdf \
  --expect broken-axes.csv \
  --meta broken-axes.meta.csv

t 'meta file: tool guessed from the drawing style - matplotlib 2.2.2 histograms (graphics states A1.., tab10 blue)' \
  --pdf histogram.pdf \
  --expect histogram.csv \
  --meta histogram.meta.csv

t 'meta file: tool guessed from the drawing style - Excel 2003 charts (navy diamonds), no tool recorded' \
  --pdf effort-fig2-excel-diamonds.pdf \
  --expect effort-fig2-excel-diamonds.csv \
  --meta effort-fig2-excel-diamonds.meta.csv

t '2510.19281v2-013: SPSS scatter plot converted by Inkscape - every shape followed by an empty subpath, all text outlined (labels with Bezier 0s, letters o and full stops that look like markers), legend key beside a line sample converted to a thin filled rectangle' \
  --pdf 2510.19281v2-013.pdf \
  --expect 2510.19281v2-013.csv \
  --meta 2510.19281v2-013.meta.csv

t 'meta file only: --meta-only writes the meta file and no data points (nothing on stdout)' \
  --pdf 3576042-018.pdf \
  --meta 3576042-018.meta.csv \
  -- --meta-only

t 'meta file: not created when no graph is found' \
  --pdf no-graph.pdf \
  --meta - \
  --stderr 'No vector graphics found'

t 'random circle: 1000 uniform points, filled circles of four Bezier curves; coordinates with 3 decimals, every point within their precision' \
  --pdf random-circle.pdf \
  --expect random-circle.reference.csv \
  --cols symbol,x_coord,y_coord \
  --tol 1.3e-4 \
  --keep

t 'random open-circle: 1000 uniform points, stroked circles of four Bezier curves; coordinates with 3 decimals, every point within their precision' \
  --pdf random-open-circle.pdf \
  --expect random-open-circle.reference.csv \
  --cols symbol,x_coord,y_coord \
  --tol 1.3e-4 \
  --keep

t 'random circle8: 1000 uniform points, circles of eight Bezier curves in a Form XObject (matplotlib); coordinates with 3 decimals, every point within their precision' \
  --pdf random-circle8.pdf \
  --expect random-circle8.reference.csv \
  --cols symbol,x_coord,y_coord \
  --tol 1.3e-4 \
  --keep

t 'random dingbat-circle: 1000 uniform points, ZapfDingbats a71 circles (R pdf()); coordinates with 3 decimals, every point within their precision' \
  --pdf random-dingbat-circle.pdf \
  --expect random-dingbat-circle.reference.csv \
  --cols symbol,x_coord,y_coord \
  --tol 1.3e-4 \
  --keep

t 'random diamond: 1000 uniform points, stroked diamonds of four lines; coordinates with 3 decimals, every point within their precision' \
  --pdf random-diamond.pdf \
  --expect random-diamond.reference.csv \
  --cols symbol,x_coord,y_coord \
  --tol 1.3e-4 \
  --keep

t 'random filled-diamond: 1000 uniform points, filled diamonds; coordinates with 3 decimals, every point within their precision' \
  --pdf random-filled-diamond.pdf \
  --expect random-filled-diamond.reference.csv \
  --cols symbol,x_coord,y_coord \
  --tol 1.3e-4 \
  --keep

t 'random fill-outline-diamond: 1000 uniform points, diamonds filled then stroked (Excel); coordinates with 3 decimals, every point within their precision' \
  --pdf random-fill-outline-diamond.pdf \
  --expect random-fill-outline-diamond.reference.csv \
  --cols symbol,x_coord,y_coord \
  --tol 1.3e-4 \
  --keep

t 'random square: 1000 uniform points, filled squares (re); coordinates with 3 decimals, every point within their precision' \
  --pdf random-square.pdf \
  --expect random-square.reference.csv \
  --cols symbol,x_coord,y_coord \
  --tol 1.3e-4 \
  --keep

t 'random open-square: 1000 uniform points, stroked squares (re); coordinates with 3 decimals, every point within their precision' \
  --pdf random-open-square.pdf \
  --expect random-open-square.reference.csv \
  --cols symbol,x_coord,y_coord \
  --tol 1.3e-4 \
  --keep

t 'random triangle: 1000 uniform points, R equilateral triangles, point at the centroid; coordinates with 3 decimals, every point within their precision' \
  --pdf random-triangle.pdf \
  --expect random-triangle.reference.csv \
  --cols symbol,x_coord,y_coord \
  --tol 1.3e-4 \
  --keep

t 'random down-triangle: 1000 uniform points, R downward equilateral triangles; coordinates with 3 decimals, every point within their precision' \
  --pdf random-down-triangle.pdf \
  --expect random-down-triangle.reference.csv \
  --cols symbol,x_coord,y_coord \
  --tol 1.3e-4 \
  --keep

t 'random mpl-triangle: 1000 uniform points, matplotlib triangles filling a square box, point at the box centre; coordinates with 3 decimals, every point within their precision' \
  --pdf random-mpl-triangle.pdf \
  --expect random-mpl-triangle.reference.csv \
  --cols symbol,x_coord,y_coord \
  --tol 1.3e-4 \
  --keep

t 'random pentagon: 1000 uniform points, regular pentagons, point at the centre (not the box middle); coordinates with 3 decimals, every point within their precision' \
  --pdf random-pentagon.pdf \
  --expect random-pentagon.reference.csv \
  --cols symbol,x_coord,y_coord \
  --tol 1.3e-4 \
  --keep

t 'random hexagon: 1000 uniform points, regular hexagons; coordinates with 3 decimals, every point within their precision' \
  --pdf random-hexagon.pdf \
  --expect random-hexagon.reference.csv \
  --cols symbol,x_coord,y_coord \
  --tol 1.3e-4 \
  --keep

t 'random star: 1000 uniform points, five-pointed stars, point at the centre; coordinates with 3 decimals, every point within their precision' \
  --pdf random-star.pdf \
  --expect random-star.reference.csv \
  --cols symbol,x_coord,y_coord \
  --tol 1.3e-4 \
  --keep

t 'random plus: 1000 uniform points, plus signs, all vertical strokes first (R); coordinates with 3 decimals, every point within their precision' \
  --pdf random-plus.pdf \
  --expect random-plus.reference.csv \
  --cols symbol,x_coord,y_coord \
  --tol 1.3e-4 \
  --keep

t 'random cross: 1000 uniform points, x crosses of two strokes; coordinates with 3 decimals, every point within their precision' \
  --pdf random-cross.pdf \
  --expect random-cross.reference.csv \
  --cols symbol,x_coord,y_coord \
  --tol 1.3e-4 \
  --keep

t 'random asterisk: 1000 uniform points, R asterisks: four separate strokes of equal length; coordinates with 3 decimals, every point within their precision' \
  --pdf random-asterisk.pdf \
  --expect random-asterisk.reference.csv \
  --cols symbol,x_coord,y_coord \
  --tol 1.3e-4 \
  --keep

t 'random asterisk-unequal: 1000 uniform points, asterisks whose diagonal rays are longer (a plus and a cross joined); coordinates with 3 decimals, every point within their precision' \
  --pdf random-asterisk-unequal.pdf \
  --expect random-asterisk-unequal.reference.csv \
  --cols symbol,x_coord,y_coord \
  --tol 1.3e-4 \
  --keep

t 'random10 circle: the same points with 10-digit coordinates (filled circles of four Bezier curves); every point within their precision (1.25e-8)' \
  --pdf random10-circle.pdf \
  --expect random-circle.reference.csv \
  --cols symbol,x_coord,y_coord \
  --tol 1.3e-8 \
  --keep

t 'random10 open-circle: the same points with 10-digit coordinates (stroked circles of four Bezier curves); every point within their precision (1.25e-8)' \
  --pdf random10-open-circle.pdf \
  --expect random-open-circle.reference.csv \
  --cols symbol,x_coord,y_coord \
  --tol 1.3e-8 \
  --keep

t 'random10 circle8: the same points with 10-digit coordinates (circles of eight Bezier curves in a Form XObject (matplotlib)); every point within their precision (1.25e-8)' \
  --pdf random10-circle8.pdf \
  --expect random-circle8.reference.csv \
  --cols symbol,x_coord,y_coord \
  --tol 1.3e-8 \
  --keep

t 'random10 dingbat-circle: the same points with 10-digit coordinates (ZapfDingbats a71 circles (R pdf())); every point within their precision (1.25e-8)' \
  --pdf random10-dingbat-circle.pdf \
  --expect random-dingbat-circle.reference.csv \
  --cols symbol,x_coord,y_coord \
  --tol 1.3e-8 \
  --keep

t 'random10 diamond: the same points with 10-digit coordinates (stroked diamonds of four lines); every point within their precision (1.25e-8)' \
  --pdf random10-diamond.pdf \
  --expect random-diamond.reference.csv \
  --cols symbol,x_coord,y_coord \
  --tol 1.3e-8 \
  --keep

t 'random10 filled-diamond: the same points with 10-digit coordinates (filled diamonds); every point within their precision (1.25e-8)' \
  --pdf random10-filled-diamond.pdf \
  --expect random-filled-diamond.reference.csv \
  --cols symbol,x_coord,y_coord \
  --tol 1.3e-8 \
  --keep

t 'random10 fill-outline-diamond: the same points with 10-digit coordinates (diamonds filled then stroked (Excel)); every point within their precision (1.25e-8)' \
  --pdf random10-fill-outline-diamond.pdf \
  --expect random-fill-outline-diamond.reference.csv \
  --cols symbol,x_coord,y_coord \
  --tol 1.3e-8 \
  --keep

t 'random10 square: the same points with 10-digit coordinates (filled squares (re)); every point within their precision (1.25e-8)' \
  --pdf random10-square.pdf \
  --expect random-square.reference.csv \
  --cols symbol,x_coord,y_coord \
  --tol 1.3e-8 \
  --keep

t 'random10 open-square: the same points with 10-digit coordinates (stroked squares (re)); every point within their precision (1.25e-8)' \
  --pdf random10-open-square.pdf \
  --expect random-open-square.reference.csv \
  --cols symbol,x_coord,y_coord \
  --tol 1.3e-8 \
  --keep

t 'random10 triangle: the same points with 10-digit coordinates (R equilateral triangles, point at the centroid); every point within their precision (1.25e-8)' \
  --pdf random10-triangle.pdf \
  --expect random-triangle.reference.csv \
  --cols symbol,x_coord,y_coord \
  --tol 1.3e-8 \
  --keep

t 'random10 down-triangle: the same points with 10-digit coordinates (R downward equilateral triangles); every point within their precision (1.25e-8)' \
  --pdf random10-down-triangle.pdf \
  --expect random-down-triangle.reference.csv \
  --cols symbol,x_coord,y_coord \
  --tol 1.3e-8 \
  --keep

t 'random10 mpl-triangle: the same points with 10-digit coordinates (matplotlib triangles filling a square box, point at the box centre); every point within their precision (1.25e-8)' \
  --pdf random10-mpl-triangle.pdf \
  --expect random-mpl-triangle.reference.csv \
  --cols symbol,x_coord,y_coord \
  --tol 1.3e-8 \
  --keep

t 'random10 pentagon: the same points with 10-digit coordinates (regular pentagons, point at the centre (not the box middle)); every point within their precision (1.25e-8)' \
  --pdf random10-pentagon.pdf \
  --expect random-pentagon.reference.csv \
  --cols symbol,x_coord,y_coord \
  --tol 1.3e-8 \
  --keep

t 'random10 hexagon: the same points with 10-digit coordinates (regular hexagons); every point within their precision (1.25e-8)' \
  --pdf random10-hexagon.pdf \
  --expect random-hexagon.reference.csv \
  --cols symbol,x_coord,y_coord \
  --tol 1.3e-8 \
  --keep

t 'random10 star: the same points with 10-digit coordinates (five-pointed stars, point at the centre); every point within their precision (1.25e-8)' \
  --pdf random10-star.pdf \
  --expect random-star.reference.csv \
  --cols symbol,x_coord,y_coord \
  --tol 1.3e-8 \
  --keep

t 'random10 plus: the same points with 10-digit coordinates (plus signs, all vertical strokes first (R)); every point within their precision (1.25e-8)' \
  --pdf random10-plus.pdf \
  --expect random-plus.reference.csv \
  --cols symbol,x_coord,y_coord \
  --tol 1.3e-8 \
  --keep

t 'random10 cross: the same points with 10-digit coordinates (x crosses of two strokes); every point within their precision (1.25e-8)' \
  --pdf random10-cross.pdf \
  --expect random-cross.reference.csv \
  --cols symbol,x_coord,y_coord \
  --tol 1.3e-8 \
  --keep

t 'random10 asterisk: the same points with 10-digit coordinates (R asterisks: four separate strokes of equal length); every point within their precision (1.25e-8)' \
  --pdf random10-asterisk.pdf \
  --expect random-asterisk.reference.csv \
  --cols symbol,x_coord,y_coord \
  --tol 1.3e-8 \
  --keep

t 'random10 asterisk-unequal: the same points with 10-digit coordinates (asterisks whose diagonal rays are longer (a plus and a cross joined)); every point within their precision (1.25e-8)' \
  --pdf random10-asterisk-unequal.pdf \
  --expect random-asterisk-unequal.reference.csv \
  --cols symbol,x_coord,y_coord \
  --tol 1.3e-8 \
  --keep

t '2411.16433v1-066, with meta file: 20 graphs; twelve small bar charts 24 pt wide in a row, category names with subscripts (N2, P1, DT3, N3), the y scale written beside the first only, each x axis a zero line above the plot foot; six scatter plots side by side on grey backgrounds clipped to each (no tiled grid), their y labels in the gaps between them belonging to the plot on their right; two bar charts whose last categories are under a shaded band; legend names with a subscript under a superscript' \
  --pdf 2411.16433v1-066.pdf \
  --expect 2411.16433v1-066.csv \
  --meta 2411.16433v1-066.meta.csv

t 'ArianeWuerbach-Phd-083 (--errbars), with meta file: one R plot in three sections divided by grey lines, titled mod(100), mod(500), mod(1000) inside its top (one graph, the titles joined); two points per category (True, Estimated) drawn as circle glyphs of Adobe Pi Std, put by Acrobat in the place of ZapfDingbats; error bars on the estimates (95% confidence intervals of the table below)' \
  --pdf ArianeWuerbach-Phd-083.pdf \
  --expect ArianeWuerbach-Phd-083.csv \
  --meta ArianeWuerbach-Phd-083.meta.csv \
  -- --errbars

t 'Energy-Efficient_GPU_AllocFreqMan-008, with meta file: a matplotlib heat map of 400 GPUs by 61 frequencies (24 400 tiles, those past the labelled range joined on, GPU labels only, read against the colour bar scaled by its 1e7), with a red and a yellow point over it named by its legend; a row of 61 box plots under labels slanted 74 degrees, each label put on its box (every fifth), boxes of no length drawn as strokes only; three Excel bar charts with outlined legend patches side by side, their bars standing on the axis line above the plot foot' \
  --pdf Energy-Efficient_GPU_AllocFreqMan-008.pdf \
  --expect Energy-Efficient_GPU_AllocFreqMan-008.csv \
  --meta Energy-Efficient_GPU_AllocFreqMan-008.meta.csv

t 'Energy-Efficient_GPU_AllocFreqMan-002, with meta file: two rows of 61 box plots stacked 9 pt apart, wide and flat, their y labels in one column (each plot a scale of its own, its frame side shorter than its grid lines), the lower row under labels 500MHz ... 1700MHz slanted 74 degrees (read in hertz), shared by the upper row; each label put on its box among whiskers and box sides drawn twice; whiskers of one extent inside the lower plot make no axis with the labels beyond its foot; two scatter plots beside them' \
  --pdf Energy-Efficient_GPU_AllocFreqMan-002.pdf \
  --meta Energy-Efficient_GPU_AllocFreqMan-002.meta.csv \
  --expect Energy-Efficient_GPU_AllocFreqMan-002.csv

t 'emse-20-perf-bugs-033 (--errbars), with meta file: three plots of survival times, the x axis above each plot; the y categories marked by brackets (an upright stroke with a tick into the plot at each end, no axis line, no tick marks), named by the lines of text beside each, one bracket round two names giving two categories; one column of brackets parted into an axis per plot; each estimate a square with its 95% interval as x_low and x_high' \
  --pdf emse-20-perf-bugs-033.pdf \
  --expect emse-20-perf-bugs-033.csv \
  --meta emse-20-perf-bugs-033.meta.csv \
  -- --errbars

t '2408.10327v1-008, with meta file: four survey bar charts with no axis lines (grid lines and numbers up the side only), each bar a colour of its own named by the legend entry of that colour under its chart (the nearest such entry: neighbouring charts share colours), a count over each bar; the zero line made a category x axis of those names, the bars read by height, squares of a bar or of its legend keys no markers (24 bars)' \
  --pdf 2408.10327v1-008.pdf \
  --expect 2408.10327v1-008.csv \
  --meta 2408.10327v1-008.meta.csv

t '2308.00088v1-005, with meta file: an optical spectrum drawn as stroked polylines, one with 3 true curves among its 468 segments (read too: the line from 600 to 1300 nm); two diagrams below it give no points (the triangle of a photodetector icon in its rounded box is no marker, so the curve is read)' \
  --pdf 2308.00088v1-005.pdf \
  --expect 2308.00088v1-005.csv \
  --meta 2308.00088v1-005.meta.csv

t 'ssrn-305481-031, with meta file: an Excel line chart of three black dashed series drawn as filled dashes (short, long, long-and-short), years between their ticks; the dashes parted into lines by drawing order, each read at the 23 years and named by the legend sample with the most similar dashes; the pieces at the bends no markers, the flat dashes at 0 no bars (69 points)' \
  --pdf ssrn-305481-031.pdf \
  --expect ssrn-305481-031.csv \
  --meta ssrn-305481-031.meta.csv

t 'discrate-023, with meta file: a model inclusion chart of Bayesian model averaging (22 variables up a category axis, thousands of models along the cumulative posterior probability), 24 488 red and blue cells read as floating stacks of horizontal bars, each with its x range; segments looked up by left end and shares of 0 by row (263 s, now about 30 s); each share of 0 (a cell drawn with no width, packed at the right end) joins one segment chain, not every chain within reach (400 647 points before)' \
  --pdf discrate-023.pdf \
  --counts '1 bar=24488' \
  --meta discrate-023.meta.csv

t '3368089.3417046-009, with meta file: a diverging stacked bar chart of Likert answers (six questions, five answers each named by the legend above it), the stacks standing on nothing, the neutral share centred on 0; every segment a point whose x_coord is its range min,max, shares of 0 drawn as lines of no width reported too (30 segments)' \
  --pdf 3368089.3417046-009.pdf \
  --expect 3368089.3417046-009.csv \
  --meta 3368089.3417046-009.meta.csv

t 'Peruma_PhD-096, with meta file: two Google Sheets bar charts stacked, their grid lines of one width (two grids, not one); Fig. 6.1 drawn wholly as outlines, each bar a form of its own, its category names unreadable (numbered #1 ... #57, joined along their turned lines, the lone N no marker, the bar tops above the axis no names); every third bar named in Fig. 6.1 and every second in Fig. 6.2, the bars between with an empty x' \
  --pdf Peruma_PhD-096.pdf \
  --expect Peruma_PhD-096.csv \
  --meta Peruma_PhD-096.meta.csv

t '2308.16729-015, with meta file: four ggplot box plots of energy and load time (two figures, two facets each) whose category names are squashed slanted outlines that cannot be read; the evenly spaced ticks with a cluster of small shapes under each made categories #1 to #4, the slanted label images no colour bars, the light grey grid line through each category no whisker, outliers of 0.35 pt octagons with rounded corners read as circles (305 points)' \
  --pdf 2308.16729-015.pdf \
  --expect 2308.16729-015.csv \
  --meta 2308.16729-015.meta.csv

t 'J41-010, with meta file: four matplotlib survival plots on log x axes (days and changes, two figures), 11 and 15 Kaplan-Meier curves each drawn as steps only (level and upright pieces), named by two-column legends; the black dot where the overall curve crosses 0.5 is no reason to leave the curves out, and a staircase line is no grid line; a curve drawn as one polyline gives one point per step (its value where each level starts, and its end), a curve drawn in separate pieces its corners (11380 points)' \
  --pdf J41-010.pdf \
  --expect J41-010.csv \
  --meta J41-010.meta.csv

t 'issta21-004, with meta file: two pgfplots bar charts of builds by number of dependencies, ticks pointing in, the counts written over the bars inside the plot and the ranges 1-5, 6-10 ... >100 slanted under the axis line; the ranges taken as category names, written min,max (the counts no tick labels, though they are numbers at the ticks), each bar read by its height with its count as label (15 bars)' \
  --pdf issta21-004.pdf \
  --expect issta21-004.csv \
  --meta issta21-004.meta.csv

t '2503.15021v1-004, with meta file: two matplotlib charts of horizontal bars, ten SBOM filenames on a linear axis and ten forges on a log axis (10^2 to 10^4), the log bars reaching past the left side of the plot, clipped there; each bar a point at its far end (20 bars)' \
  --pdf 2503.15021v1-004.pdf \
  --expect 2503.15021v1-004.csv \
  --meta 2503.15021v1-004.meta.csv

t '2028-36058-001-007 with --value-name, with meta file: a ggplot chart of 40 stacked horizontal bars of stereotype valence with no axis lines, ticks or grid, all text outlined; the bars no glyphs, the 40 names and values (rows set close) cut into lines, the x axis from the percentages under the bars and the y axis from the bars feet, names unread (#1 ... #40); the mean valence printed beside each bar a point named mean_stereo_valence (40 values, 188 segments, 5 legend keys)' \
  --pdf 2028-36058-001-007.pdf \
  --expect 2028-36058-001-007.csv \
  --meta 2028-36058-001-007.meta.csv \
  -- --value-name mean_stereo_valence

t 'agentic-compiler-auto-tuning-reinforcement-learning-008, with meta file: a pgfplots chart of three series of six markers joined by lines (blue squares, red triangles, green circles drawn as oplus marks, a cross stroked inside each filled circle) and three dashed reference lines across the plot, all named by one legend whose labels are centred; the circles found, the crosses no plus markers, every key named, each dashed line two points named by its sample (27 points)' \
  --pdf agentic-compiler-auto-tuning-reinforcement-learning-008.pdf \
  --expect agentic-compiler-auto-tuning-reinforcement-learning-008.csv \
  --meta agentic-compiler-auto-tuning-reinforcement-learning-008.meta.csv

t 's41586-025-09215-4-005, with meta file: a row of three panels; nine dots each with its name beside it (label column, no series: two that line up by chance are no legend, the names of the other panels keys are labels here, and no dot is named by their colours); three lines over the layers, their legend keys over the plot no reason to skip them, layer 0 just outside it; three lines of 44 layers starting below the y range, their error bars no stems, stray strokes under the x axis no axis of their own; the dashed lines named by the words along them (Cognitive model, Noise ceiling, Ref. 38); panel c takes the figure caption of the row' \
  --pdf s41586-025-09215-4-005.pdf \
  --expect s41586-025-09215-4-005.csv \
  --meta s41586-025-09215-4-005.meta.csv

t 's41586-025-09215-4-005 with --errbars: uncapped error bars centred on the vertices of the lines (40 of the 44 layers of each line of panel c), overlapping bars of lines close together one to each vertex' \
  --pdf s41586-025-09215-4-005.pdf \
  --expect s41586-025-09215-4-005.errbars.csv \
  -- --errbars

t 'gopinath2014mutations-004 with --debug: the catalogue of graph parts, built once per page, names the heat maps tiles (four maps, one lattice, the edge cells cut off by each plot left out), which are then no markers, no bars, no dash markers, no ticks and no lines (20 s, now 15 s)' \
  --pdf gopinath2014mutations-004.pdf \
  --counts '1 tile=63504' \
  --stderr 'parts: 65544 rectangles, 63504 tiles in 4 heat map(s), 0 light blocks, 8 frames' \
  -- --debug

t '2411.16433v1-066 with --debug: the axes package runs its ways of finding axes in order behind one interface (tick groups, panels, lines without ticks, log axes) and reports the axes after each; the twelve small bar charts category axes and the scatter plots label-placed axes come from the lines without ticks' \
  --pdf 2411.16433v1-066.pdf \
  --expect 2411.16433v1-066.csv \
  --stderr 'page 1 axes ticks: 0 -> 3' \
  --stderr 'page 1 axes panels: 3 -> 3' \
  --stderr 'page 1 axes tickless: 3 -> 31' \
  --stderr 'page 1 axes logs: 31 -> 31' \
  -- --debug

t '2411.16433v1-066 with --debug: the graphs package builds graphs by named steps run in order and reports those that change the pairs or graphs; nine graphs from axes meeting at corners, then the eleven small bar charts sharing the first one y scale' \
  --pdf 2411.16433v1-066.pdf \
  --expect 2411.16433v1-066.csv \
  --stderr 'page 1 graphs corner_pairs: axes 20+9 -> 20+9, pairs 0 -> 9, graphs 0 -> 0' \
  --stderr 'page 1 graphs pair_graphs: axes 20+9 -> 20+9, pairs 9 -> 9, graphs 0 -> 9' \
  --stderr 'page 1 graphs row_scale_graphs: axes 20+9 -> 20+9, pairs 9 -> 9, graphs 9 -> 20' \
  --no-stderr 'graphs no_table_graphs:' \
  -- --debug

t '16016-064, with meta file: a Stata scatter of 8 433 open circles with three percentile lines whose markers are drawn again for every point, 34 468 copies of each stacked on 6 spots (each outlined in its own colour); every copy is reported; must finish within a minute (it took 144 s: the marker filters compared every stacked copy with every other)' \
  --pdf 16016-064.pdf \
  --stderr 'MB of drawing instructions' \
  --counts '1 cross=34468|1 filled-circle=34468|1 filled-diamond=34468|1 open-circle=8433' \
  --meta 16016-064.meta.csv \
  --max-time 60

t '1-s2.0-S0166497225000653-main-010, with meta file: two ggplot stacked area charts of 41 fields (a streamgraph of complexity and shares of patents); bands where a field is about 0 have almost no area and must not be sliced as outlined lines (widths of 1e-14 pt asked for 10^16 slices: tens of gigabytes); must stay within 2 GB' \
  --pdf 1-s2.0-S0166497225000653-main-010.pdf \
  --no-stderr 'could not be analysed' \
  --counts '1 filled-square=25|1 line=321|2 filled-square=42|2 line=628' \
  --meta 1-s2.0-S0166497225000653-main-010.meta.csv \
  --max-memory 2000 \
  --max-time 60

t 'Eljabri-PhD-155, with meta file: four R graphs of four hazard rate curves each, drawn point by point (78 052 vertices); the output rows of slots with no empty optional columns, the legend search keeping lists only for stacked spots, the error-bar segments packed: must run within 220 MB of address space (it needed about 250 MB)' \
  --pdf Eljabri-PhD-155.pdf \
  --no-stderr 'could not be analysed' \
  --counts '1 line=7237|2 line=15348|3 line=27764|4 line=27703' \
  --meta Eljabri-PhD-155.meta.csv \
  --max-memory 220

t '2602.04824v1-008 (--errbars), with meta file: two seaborn point plots with lines, four categories named under x axes with no tick marks, each mean with an error bar without caps; two error bars of one length hanging from a grid line are no ticks of an axis there, and the subfigure captions under the axes are no category names' \
  --pdf 2602.04824v1-008.pdf \
  --expect 2602.04824v1-008.csv \
  --meta 2602.04824v1-008.meta.csv \
  -- --errbars

t 'no.ntnu_inspera_146721987_149459097-060, with meta file: ten seaborn scatter plots of keyword counts, 11 712 dots each, many stacked on one spot (97 MB of drawing instructions); data labels test only bars against a label and keep the markers in reach as a set, and the area, violin and box finders see only the paths near each plot; must finish within 50 s (it took 60 s alone)' \
  --pdf no.ntnu_inspera_146721987_149459097-060.pdf \
  --stderr 'MB of drawing instructions' \
  --counts '1 filled-circle=11712|2 filled-circle=11712|3 filled-circle=11712|4 filled-circle=11712|5 filled-circle=11712|6 filled-circle=11712|7 filled-circle=11712|8 filled-circle=11712|9 filled-circle=11712|10 filled-circle=11712' \
  --meta no.ntnu_inspera_146721987_149459097-060.meta.csv \
  --max-time 50

t '2308.08991-009, with meta file: two matplotlib box plots side by side in one graph, each over a third of the plot wide, with outliers and a mean triangle; a scale on each side, and each category read against the scale whose title shares its word (Number on the left, Ratio on the right)' \
  --pdf 2308.08991-009.pdf \
  --expect 2308.08991-009.csv \
  --meta 2308.08991-009.meta.csv \
  --no-stderr 'not known which one'

t '2602.04824v1-010, with meta file: two seaborn 5 x 5 heat maps of survey answers, category names of two lines (Strongly Disagree) above the map and beside it, ticks only, no axis lines; a full grid of tiles under fifty is a heat map, each tile valued by the colour bar, whose tick marks are no minus signs' \
  --pdf 2602.04824v1-010.pdf \
  --expect 2602.04824v1-010.csv \
  --meta 2602.04824v1-010.meta.csv

t '2518106-005, with meta file: a bar chart of papers per year, all text drawn as outlines, the years turned a quarter between the ticks (read the page way up, not upside down: 1996, not 9661) and read as category names, years with no bar; the icons of the next figure under the caption are no points' \
  --pdf 2518106-005.pdf \
  --expect 2518106-005.csv \
  --meta 2518106-005.meta.csv

t 'ESEUR-213, with meta file: two R line charts, each with a legend of coloured squares over its lines (Python versions 2.0 ... 3.6.0 against the y axis, some names read as numbers; 17 Java features in the middle), the curves running through the legends: every square a key, no corner of a line a key beside a label that has one, the version names that are numbers placed in the column by the others; must finish within 60 s (it took 445 s: every pair of keys against every other key)' \
  --pdf ESEUR-213.pdf \
  --expect ESEUR-213.csv \
  --meta ESEUR-213.meta.csv \
  --max-time 60

t 'madsk-mysql-on-itanium-020, with meta file: two stacked bar charts of eleven workloads (all text outlined: names with letters unread, #1 ... #11), each segment an outline started halfway along its bottom (five straight pieces), the last workload between the last tick and the frame; nine legend boxes, some hatched, under both charts, their names unread' \
  --pdf madsk-mysql-on-itanium-020.pdf \
  --expect madsk-mysql-on-itanium-020.csv \
  --meta madsk-mysql-on-itanium-020.meta.csv

t 'ESEUR-161, with meta file: an R plot of cos errors drawn as small squares on a log axis (52 473 reported; the caption counts 52 521 values) and two scatter plots of 14 565 plus markers each with fitted lines; square markers tested against the short bars as a set of ids, rectangles that are no rectangle (curves of many points off their box) dropped at once, the bare-bars detector looking only at rectangles level with its rows; must finish within 50 s (it took 58 s)' \
  --pdf ESEUR-161.pdf \
  --counts '1 filled-square=52473|2 plus=14565|3 plus=14565' \
  --meta ESEUR-161.meta.csv \
  --max-time 70

t 'RAPL_in_Action_Experiences-023, with meta file: a gnuplot line chart of power readings, two lines of 164 044 corners in all (the steps of a long chain no tick candidates), a table under it; rows built with slot fast paths, the caption check only for shapes under a caption; must finish within 12 s (it took 8.5 s alone, 4.6 s now)' \
  --pdf RAPL_in_Action_Experiences-023.pdf \
  --counts '1 line=164044' \
  --meta RAPL_in_Action_Experiences-023.meta.csv \
  --max-time 12

t 'RAPL_in_Action_Experiences-013, with meta file: two gnuplot panels with power on the left axis and temperature on the right; legend names set flush right before their line samples, each line read against the axis whose title holds its name; the right axis of panel a found among the left axis ticks mirrored on its side' \
  --pdf RAPL_in_Action_Experiences-013.pdf \
  --expect RAPL_in_Action_Experiences-013.csv \
  --meta RAPL_in_Action_Experiences-013.meta.csv \
  --no-stderr 'not known which one'

t 'heuristics-improve-precision-erroneous-010, with meta file: a pgfplots stacked bar chart under a table, all text outlined (names turned a quarter turn, unread, #1 ... #6; the thin dash glyphs of C,CV-I kept in their column); grid and cross-hatch patterns drawn tile by tile (thousands of 3 pt crosses, no ticks and no markers), the dotted key swatch no markers, the legend box over the bars (their feet at 0) no category labels; 0.05 pt segments reported' \
  --pdf heuristics-improve-precision-erroneous-010.pdf \
  --expect heuristics-improve-precision-erroneous-010.csv \
  --meta heuristics-improve-precision-erroneous-010.meta.csv \
  --counts '1 bar=39'

t 'out-of-memory-two-pages: ESEUR-161 (over 500 MB) then RAPL_in_Action_Experiences-013 under a 300 MB limit; the first page runs out of memory, is reported at once by its number and skipped, and the second is read in full (the interpreter lets running out pass instead of failing operator after operator)' \
  --pdf out-of-memory-two-pages.pdf \
  --counts '1 line=1190|2 line=1107' \
  --stderr 'page 1 ran out of memory and was skipped' \
  --max-time 30 \
  -- --max-memory 300

t 'Phister_DataProcessingTechEcon_2ed_1979-265-272: eight pages of scans (Acrobat Paper Capture: a picture and invisible OCR text, or nothing drawn); no graph and no output, the fonts of each page (character maps of 65 000 codes) and its content let go once it is read' \
  --pdf Phister_DataProcessingTechEcon_2ed_1979-265-272.pdf \
  --stderr 'No vector graphics found' \
  --max-memory 400

t '640000.640010-007, with meta file: two HSPICE waveform plots, x labels 0, 1n, 2n, 3n (bare SI prefixes, in seconds) and y labels 0, 200m ... 800m, 1 ... 1.6 (milli where the page writes other bare prefixes, in volts); the curve start markers piled at 0, 0 leave the lines to be read; solid and dotted (dash pattern) curves named by a legend whose samples are set as text (underscores, full stops); captions of the two columns kept apart' \
  --pdf 640000.640010-007.pdf \
  --counts '1 line=56207|1 cross=2|1 open-circle=2|1 open-triangle=2|1 open-square=2|1 asterisk=2|1 open-diamond=1|2 line=56279|2 cross=2|2 open-circle=2|2 open-triangle=2|2 open-square=2|2 asterisk=2|2 open-diamond=1' \
  --meta 640000.640010-007.meta.csv

t 'workload-icse-2023-007, with meta file: three matplotlib panels of horizontal bars drawn as thick level strokes, red ranges of negative and green ranges of positive influences either side of 0 (x_coord min,max; the zero end left out), black ticks across the rows for each workload (one tick point each)' \
  --pdf workload-icse-2023-007.pdf \
  --expect workload-icse-2023-007.csv \
  --meta workload-icse-2023-007.meta.csv

t 'rationality-handbook-579: a ternary plot shaded in thousands of grey patches with a grey scale bar and no tick labels, no graph; rejected in seconds (legend boxes checked last among the names near a line, 905 million comparisons before, 69 s)' \
  --pdf rationality-handbook-579.pdf \
  --stderr 'No vector graphics found' \
  --max-time 33

t 'rationality-handbook-244, with meta file: two grey tables of 27 and 37 rows side by side, no colour bar; framed cells written as filled squares in their greys (two per cell: InDesign fills each twice), the cell frames drawn as filled bands neither tiles nor words, the two tables two heat maps and two graphs' \
  --pdf rationality-handbook-244.pdf \
  --expect rationality-handbook-244.csv \
  --meta rationality-handbook-244.meta.csv \
  --counts '1 filled-square=486|2 filled-square=666' \
  --no-stderr 'scale on both sides'

t 'TSE19-006, with meta file: six R box plots with 101 000 outliers drawn as ZapfDingbats glyphs, seven operators each; font details found once per resource and name, names and plain strings before an operator read in one match each' \
  --pdf TSE19-006.pdf \
  --expect TSE19-006.csv \
  --meta TSE19-006.meta.csv \
  --max-time 30

t 'Memory_systems_cacheDRAMdisk-062, with meta file: three marker series on two y axes (power on the left, gate length on the right), each named by a description beside one end and set against the axis whose title shares more of its words (Phy. matches Physical); octagons with corners at the compass points are circles, dashes crossed by the right axis line are ticks not minus signs' \
  --pdf Memory_systems_cacheDRAMdisk-062.pdf \
  --expect Memory_systems_cacheDRAMdisk-062.csv \
  --meta Memory_systems_cacheDRAMdisk-062.meta.csv \
  --no-stderr 'not known which one'

t 'Memory_systems_cacheDRAMdisk-602, with meta file: one y axis; three lines of a note beside the right side of the plot (60 ns, 8B wide channel, Burst Length 8), no tick marks, level with the legend lines just inside the plot, so they are no category axis and the graph has no second scale' \
  --pdf Memory_systems_cacheDRAMdisk-602.pdf \
  --expect Memory_systems_cacheDRAMdisk-602.csv \
  --meta Memory_systems_cacheDRAMdisk-602.meta.csv \
  --no-stderr 'scale on both sides'

t 'Strategies_of_Deception_UnderLies-016, with meta file: four ggplot facet grids of bar charts (columns named by strips along the top, rows by strips down the right, x axis under the bottom row and y axis left of the first column only); every cell read against its column and row axes, each grid one graph, its categories written as bar,column,row (win,all,cooperative); bars exactly 90 percent of the category spacing wide all kept' \
  --pdf Strategies_of_Deception_UnderLies-016.pdf \
  --expect Strategies_of_Deception_UnderLies-016.csv \
  --meta Strategies_of_Deception_UnderLies-016.meta.csv \
  --counts '1 bar=34|2 bar=43|3 bar=30|4 bar=30'

t '418878main_FSWC_Final_Report-031, with meta file: an Excel bar chart on a log scale over a gradient background (an image stretched over the plot, no colour bar, so its x axis stays); the years are centred between the ticks, so each bar takes its year (1968 Apollo ... 2005 MRO); the top legend names the series Robotic and Human (21.8 pt patches), the boxed list of missions is no axis and labels each bar' \
  --pdf 418878main_FSWC_Final_Report-031.pdf \
  --expect 418878main_FSWC_Final_Report-031.csv \
  --meta 418878main_FSWC_Final_Report-031.meta.csv \
  --counts '1 bar=13|1 filled-square=2' \
  --no-stderr 'scale on both sides'

t '3674805.3686691-005, with meta file: two bar charts with rounded bar tops and slanted category names; each count printed in white over its bar is also outlined in grey (a halo), no markers; the tallest bar of the second chart (51) crosses the grid lines, which stay the y axis up to 60; the figure frame round that chart is no note box, so its counts label the bars' \
  --pdf 3674805.3686691-005.pdf \
  --expect 3674805.3686691-005.csv \
  --meta 3674805.3686691-005.meta.csv \
  --counts '1 bar=18|2 bar=3'

t '1-s2.0-S2001037021003627-main page 4, with meta file: a timeline of 27 storage media (bars spanning the years each was used, written start,end; white bars framed in grey or black take the frame colour) and a log scatter of their capacities; every name and legend label drawn as outlines (unread: numbered from the top and from the left alike); the legends under both charts are keys, the lower rows too, a column of names in outlines split line by line; rings over white faces are open circles' \
  --pdf 1-s2.0-S2001037021003627-main.pdf \
  --expect 1-s2.0-S2001037021003627-main.csv \
  --meta 1-s2.0-S2001037021003627-main.meta.csv \
  --counts '1 bar=27|1 filled-circle=6|1 open-circle=1|2 filled-circle=28|2 open-circle=6' \
  -- --pages 4

t '1408.3821v2-005: coloured drawings of wire stacks and transistors, no graphs; the stacks of layers over node labels (130nm, 90nm ...) are no bar chart, two labels fitting a scale' \
  --pdf 1408.3821v2-005.pdf \
  --stderr 'No vector graphics found'

t 'pgag090_supplementary_data-003: two heat maps that are pictures, framed by arrows filled as one shape each (a thin bar and a triangle): the arrowheads are no points' \
  --pdf pgag090_supplementary_data-003.pdf \
  --stderr 'no data points'

t '0307278v2-004, with meta file: two log-log scatter panels of 29 circles each, tick marks mirrored on the right and top edges; A has a linear y axis (0 to 10), B a log one (10^-3 to 10^-1) whose minor ticks also reach two of its labels a tick off (the major ticks fitting all three take them); the bottom row of a table above A (1488, 3526) is no top axis on the mirrored log ticks' \
  --pdf 0307278v2-004.pdf \
  --expect 0307278v2-004.csv \
  --meta 0307278v2-004.meta.csv \
  --counts '1 filled-circle=29|2 filled-circle=29' \
  --no-stderr 'scale on both sides'

t 'SensitizationDegenChanges-010, with meta file: an Excel scatter of 21 bins in three series (filled circles, open squares, open triangles), legend on the right; each triangle repeats a corner 0.05 pt off and turns back 0.1 pt at its apex (one triangle); the triangles at 0, their middles 0.04 pt under the x axis with the page as their clip, are points; x axis without tick marks (label positions give each x a range)' \
  --pdf SensitizationDegenChanges-010.pdf \
  --expect SensitizationDegenChanges-010.csv \
  --meta SensitizationDegenChanges-010.meta.csv \
  --counts '1 filled-circle=22|1 open-square=22|1 open-triangle=22'

t '2604.19400v1-015, with meta file: two matplotlib line charts of four series, 9 points each; x labels on every other tick pair a share and a total amount, 50% (71) ... 90% (639): x read on the share scale and written percentage,total_amount, the totals between labelled ticks interpolated' \
  --pdf 2604.19400v1-015.pdf \
  --expect 2604.19400v1-015.csv \
  --meta 2604.19400v1-015.meta.csv \
  --counts '1 band-lower=36|1 band-upper=36|1 filled-circle=10|1 filled-square=10|1 filled-thin-diamond=10|1 filled-triangle=10|2 band-lower=36|2 band-upper=36|2 filled-circle=10|2 filled-square=10|2 filled-thin-diamond=10|2 filled-triangle=10'

t '2003.04755v1-024, with meta file: an R box plot of five languages at four dates, legend close on the right; the legend names beside the plot (each after its key swatch) are no category scale on the right' \
  --pdf 2003.04755v1-024.pdf \
  --expect 2003.04755v1-024.csv \
  --meta 2003.04755v1-024.meta.csv \
  --no-stderr 'scale on both sides'

t '2401.16228v1-004, with meta file: two ggplot facets of stacked bars without strips, the y scale beside the first only (one graph, the panel number in x_top_coord); bars 98 percent of the category spacing wide; words in the bars of the left panel are no category axis of the right one; the caption is no title' \
  --pdf 2401.16228v1-004.pdf \
  --expect 2401.16228v1-004.csv \
  --meta 2401.16228v1-004.meta.csv \
  --counts '1 bar=27'

t 'pgag090_supplementary_data-003: the warning for graphs without points names the page' \
  --pdf pgag090_supplementary_data-003.pdf \
  --stderr 'warning: page 1: graphs found, but no data points in them'

t '2204.06531-006, with meta file: an R line chart of two series and four ggplot histograms; the legend background box does not unmake the links key (no stray point)' \
  --pdf 2204.06531-006.pdf \
  --expect 2204.06531-006.csv \
  --meta 2204.06531-006.meta.csv \
  --counts '1 line=20|2 bar=12|3 bar=5|4 bar=15|5 bar=9'

t '2406.11717v3-011, with meta file: two matplotlib line charts of five series with legends inside; legend samples of two segments name the lines; the table cells above the left plot, beyond its title, are no top axis; the dashed line under the legend takes no legend label for a name, and the line passing behind the legend gives no keys' \
  --pdf 2406.11717v3-011.pdf \
  --expect 2406.11717v3-011.csv \
  --meta 2406.11717v3-011.meta.csv \
  --counts '1 line=160|2 line=160' \
  --no-stderr 'scale on both sides'

t '2403.16218v4-016, with meta file: two matplotlib grouped bar charts of five series with legends inside and titles above (a zero bar not drawn)' \
  --pdf 2403.16218v4-016.pdf \
  --expect 2403.16218v4-016.csv \
  --meta 2403.16218v4-016.meta.csv

t '2605.17119v1-005, with meta file: a matplotlib bar chart on a log scale whose x labels, turned a quarter, are size bins 8, 16 ... 4096 (numbers fitting no scale: categories), two line charts with a second scale each, and two diagrams' \
  --pdf 2605.17119v1-005.pdf \
  --expect 2605.17119v1-005.csv \
  --meta 2605.17119v1-005.meta.csv \
  --counts '1 bar=29|2 filled-circle=11|2 filled-square=11|3 filled-circle=11|3 filled-square=11'

t 's10664-022-10192-9-024, with meta file: a ggplot facet row of seven bar panels named by strips above them only, one y scale left of the first; each strip name in x_top_coord; the percentages in the bars are labels, no scales; a panel of two categories (UG) is read too' \
  --pdf s10664-022-10192-9-024.pdf \
  --expect s10664-022-10192-9-024.csv \
  --meta s10664-022-10192-9-024.meta.csv \
  --counts '1 bar=24'

t '2604.20779v1-029, with meta file: four seaborn box plots side by side with no x axis labels, each box a colour of its own named by the one legend under the row (x Human-only, Collaborative, Vibe coding); the y axis lines of equal height are no grid of an x axis along the tops named by the titles' \
  --pdf 2604.20779v1-029.pdf \
  --expect 2604.20779v1-029.csv \
  --meta 2604.20779v1-029.meta.csv

t '2607.25333v1-009, with meta file: a matplotlib histogram of two series on the left scale with an orange cumulative line read against the orange right scale; words inside the plot (median 9, the legend) name no groups of bars' \
  --pdf 2607.25333v1-009.pdf \
  --expect 2607.25333v1-009.csv \
  --meta 2607.25333v1-009.meta.csv

t '2609.01527v1-004, with meta file: two stacked horizontal bar charts of 26 benchmarks with a percent scale below and an IPC scale above, every point read on both, the IPC reading in a column named IPC; the two legends on one baseline name all seven series, SMT included' \
  --pdf 2609.01527v1-004.pdf \
  --expect 2609.01527v1-004.csv \
  --meta 2609.01527v1-004.meta.csv

t '2411.16433v1-050, with meta file: three titled bar panels on one y scale labelled beside the first only, one graph, each panel title in x_top_coord; upright legend patches under each panel, one hatched, some names on two lines; the x axes are the frames feet, not the legend boxes tops under the labels' \
  --pdf 2411.16433v1-050.pdf \
  --expect 2411.16433v1-050.csv \
  --meta 2411.16433v1-050.meta.csv

t 'mpl-scale-symlog: a matplotlib symlog y axis (0 and decades either side, linear within 1) is fitted as symlog, not log; known values' \
  --pdf mpl-scale-symlog.pdf \
  --expect mpl-scale-symlog.truth.csv \
  --keep \
  --keep \
  --tol 0.0001 \
  --cols page,graph,x_coord,y_coord

t 'mpl-scale-symlog, with meta file: full output' \
  --pdf mpl-scale-symlog.pdf \
  --expect mpl-scale-symlog.csv \
  --meta mpl-scale-symlog.meta.csv

t 'mpl-scale-logit: a logit y axis labelled 0.01 to 0.99; known values' \
  --pdf mpl-scale-logit.pdf \
  --expect mpl-scale-logit.truth.csv \
  --keep \
  --keep \
  --tol 0.000001 \
  --cols page,graph,x_coord,y_coord

t 'mpl-scale-logit-labels: the default matplotlib logit labels 10^-1, 1/2 (a stacked fraction), 1-10^-1 and 1-10^-2 are read; known values' \
  --pdf mpl-scale-logit-labels.pdf \
  --expect mpl-scale-logit-labels.truth.csv \
  --keep \
  --keep \
  --tol 0.000001 \
  --cols page,graph,x_coord,y_coord

t 'mpl-scale-probit: a normal probability x axis labelled in percent (1 to 99); known values' \
  --pdf mpl-scale-probit.pdf \
  --expect mpl-scale-probit.truth.csv \
  --keep \
  --keep \
  --tol 0.000001 \
  --cols page,graph,x_coord,y_coord

t 'mpl-scale-sqrt: a square-root y axis with ticks every 100; known values' \
  --pdf mpl-scale-sqrt.pdf \
  --expect mpl-scale-sqrt.truth.csv \
  --keep \
  --keep \
  --tol 0.000001 \
  --cols page,graph,x_coord,y_coord

t 'mpl-scale-reciprocal: an Arrhenius plot, temperatures on a reciprocal x axis, log y axis; known values' \
  --pdf mpl-scale-reciprocal.pdf \
  --expect mpl-scale-reciprocal.truth.csv \
  --keep \
  --keep \
  --tol 0.00001 \
  --cols page,graph,x_coord,y_coord

t 'mpl-scale-asinh: a matplotlib asinh y axis (linear width 1) with its own ticks, fitted as asinh with width 1; known values' \
  --pdf mpl-scale-asinh.pdf \
  --expect mpl-scale-asinh.truth.csv \
  --keep \
  --keep \
  --tol 0.00001 \
  --cols page,graph,x_coord,y_coord

t 'mpl-scale-pseudolog: a ggplot2 pseudo_log y axis (sigma 1), read as asinh with width 2; known values' \
  --pdf mpl-scale-pseudolog.pdf \
  --expect mpl-scale-pseudolog.truth.csv \
  --keep \
  --keep \
  --tol 0.001 \
  --cols page,graph,x_coord,y_coord

t 'mpl-scale-asn: a arcsine square root y axis labelled in percent; known values' \
  --pdf mpl-scale-asn.pdf \
  --expect mpl-scale-asn.truth.csv \
  --keep \
  --keep \
  --tol 0.00001 \
  --cols page,graph,x_coord,y_coord

t 'mpl-scale-atanh: a inverse hyperbolic tangent (Fisher z) y axis of correlations; known values' \
  --pdf mpl-scale-atanh.pdf \
  --expect mpl-scale-atanh.truth.csv \
  --keep \
  --keep \
  --tol 0.00001 \
  --cols page,graph,x_coord,y_coord

t 'mpl-scale-boxcox: a Box-Cox y axis with lambda 0.25, the lambda fitted; known values' \
  --pdf mpl-scale-boxcox.pdf \
  --expect mpl-scale-boxcox.truth.csv \
  --keep \
  --keep \
  --tol 0.001 \
  --cols page,graph,x_coord,y_coord

t 'mpl-scale-modulus: a modulus (John and Draper) y axis with lambda 0.3 either side of 0; known values' \
  --pdf mpl-scale-modulus.pdf \
  --expect mpl-scale-modulus.truth.csv \
  --keep \
  --keep \
  --tol 0.00001 \
  --cols page,graph,x_coord,y_coord

t 'mpl-scale-yj: a Yeo-Johnson y axis with lambda 0.5 either side of 0; known values' \
  --pdf mpl-scale-yj.pdf \
  --expect mpl-scale-yj.truth.csv \
  --keep \
  --keep \
  --tol 0.00001 \
  --cols page,graph,x_coord,y_coord

t 'mpl-scale-log1p: a log10(1 + v) y axis whose labels include 0; known values' \
  --pdf mpl-scale-log1p.pdf \
  --expect mpl-scale-log1p.truth.csv \
  --keep \
  --keep \
  --tol 0.00001 \
  --cols page,graph,x_coord,y_coord

t 'mpl-bands: two lines each inside a translucent confidence band of its colour, both edges of each band reported; known values' \
  --pdf mpl-bands.pdf \
  --expect mpl-bands.truth.csv \
  --keep \
  --keep \
  --tol 0.000001 \
  --cols page,graph,symbol,x_coord,y_coord

t 'mpl-bands, with meta file: full output, band edges named by the line legend' \
  --pdf mpl-bands.pdf \
  --expect mpl-bands.csv \
  --meta mpl-bands.meta.csv

t 'mpl-band-scatter, with meta file: markers, a fitted line of their colour and its confidence band; the line inside the band is reported with the markers' \
  --pdf mpl-band-scatter.pdf \
  --expect mpl-band-scatter.csv \
  --meta mpl-band-scatter.meta.csv

t 'mpl-hexbin: the hexagons of a hexbin plot are tiles at their centres; known positions' \
  --pdf mpl-hexbin.pdf \
  --expect mpl-hexbin.truth.csv \
  --keep \
  --keep \
  --tol 0.000001 \
  --cols page,graph,x_coord,y_coord

t 'mpl-hexbin, with meta file: full output, each hexagon valued by the colour bar (count)' \
  --pdf mpl-hexbin.pdf \
  --expect mpl-hexbin.csv \
  --meta mpl-hexbin.meta.csv

t 'mpl-polar: a polar plot of markers and a line, angles in degrees round the ring, radii along a spoke; x is the angle, y the radius; known values' \
  --pdf mpl-polar.pdf \
  --expect mpl-polar.truth.csv \
  --keep \
  --keep \
  --tol 0.000001 \
  --cols page,graph,symbol,x_coord,y_coord

t 'mpl-polar, with meta file: full output' \
  --pdf mpl-polar.pdf \
  --expect mpl-polar.csv \
  --meta mpl-polar.meta.csv

t 'mpl-radar: a matplotlib radar chart of five categories, two series drawn as closed lines and fills, named by the legend; rows spoke by spoke clockwise from the top; known values' \
  --pdf mpl-radar.pdf \
  --expect mpl-radar.truth.csv \
  --keep \
  --keep \
  --tol 0.000001 \
  --cols page,graph,series,x_coord,y_coord

t 'mpl-radar, with meta file: full output' \
  --pdf mpl-radar.pdf \
  --expect mpl-radar.csv \
  --meta mpl-radar.meta.csv

t 'mpl-radar-polygon: a radar chart drawn as Excel draws one (polygon grid, spokes, values up the top spoke), markers on a closed line; known values' \
  --pdf mpl-radar-polygon.pdf \
  --expect mpl-radar-polygon.truth.csv \
  --keep \
  --keep \
  --tol 0.01 \
  --cols page,graph,x_coord,y_coord

t 'mpl-ternary: a ternary plot with ticks and labels on all three sides; x, y and z are the bottom, right and left components; known values' \
  --pdf mpl-ternary.pdf \
  --expect mpl-ternary.truth.csv \
  --keep \
  --keep \
  --tol 0.000001 \
  --cols page,graph,x_coord,y_coord,z_coord

t 'mpl-ternary, with meta file: full output, the left side as axis2 z' \
  --pdf mpl-ternary.pdf \
  --expect mpl-ternary.csv \
  --meta mpl-ternary.meta.csv

t 'dm-book-433, with meta file: a log y axis labelled 10^0, 10^154 and 10^338 (beyond a float: that label is left out); points up to 9x10^307, whose step at the coordinates resolution overflows, are written with the least digits instead of failing the page, in exponent form as the labels are' \
  --pdf dm-book-433.pdf \
  --expect dm-book-433.csv \
  --meta dm-book-433.meta.csv

t '2605.01575v1-024, with meta file: 13 perf plots in two columns, each an IPC scale on the left and a percent scale on the right; the legend names are outlines (unread), so no series has a known scale: every y is read on both, the percentage in y_right_coord; a plot title read as a top x axis (809. and an outlined s taken for 5) and the spikes of a jagged line up into its legend read as category axes are no axes' \
  --pdf 2605.01575v1-024.pdf \
  --expect 2605.01575v1-024.csv \
  --meta 2605.01575v1-024.meta.csv

t 'ssrn-1029383-026, with meta file: an Excel stacked area chart of two series on a grey plot background; the lower band runs back along a straight baseline drawn as a curve, from its last corner to its first, so both bands are a stack (area, y_base), not a confidence band' \
  --pdf ssrn-1029383-026.pdf \
  --expect ssrn-1029383-026.csv \
  --meta ssrn-1029383-026.meta.csv

t 'mpl-rasterised: markers drawn as shapes beside a dense scatter drawn rasterised (one picture in the plot); the picture is warned of, the markers read' \
  --pdf mpl-rasterised.pdf \
  --expect mpl-rasterised.csv \
  --stderr 'warning: page 1, a graph with no points: a picture covers 78% of its plot, most likely many data points drawn as one image (rasterised); they are not read'

t 'mpl-varwidth: a histogram of unequal bins on a numeric x axis, the widest bar over a quarter of the plot; each bar written x min,max (its bin) with its foot in y_base; known values' \
  --pdf mpl-varwidth.pdf \
  --expect mpl-varwidth.truth.csv \
  --keep \
  --keep \
  --tol 0.000001 \
  --cols page,graph,x_coord,y_coord

t 'mpl-varwidth, with meta file: full output' \
  --pdf mpl-varwidth.pdf \
  --expect mpl-varwidth.csv \
  --meta mpl-varwidth.meta.csv

t 'mpl-varwidth-horizontal: the unequal bins turned on their side, bars along x from the left side with the bins up a numeric y axis (the widest 40% of the height); each bar written y its top with its bottom in y_base; known values' \
  --pdf mpl-varwidth-horizontal.pdf \
  --expect mpl-varwidth-horizontal.truth.csv \
  --keep \
  --keep \
  --tol 0.000001 \
  --cols page,graph,x_coord,y_coord,y_base

t 'mpl-varwidth-horizontal, with meta file: full output' \
  --pdf mpl-varwidth-horizontal.pdf \
  --expect mpl-varwidth-horizontal.csv \
  --meta mpl-varwidth-horizontal.meta.csv

t 'mpl-marimekko: a Marimekko chart, columns as wide as their market share (the widest 40%) stacked to 100%; each segment x min,max, its top and its foot (y_base), named by the legend patches (20 x 7 pt); known values' \
  --pdf mpl-marimekko.pdf \
  --expect mpl-marimekko.truth.csv \
  --keep \
  --keep \
  --tol 0.000001 \
  --cols page,graph,series,x_coord,y_coord,y_base \
  -- --exclude-legend

t 'mpl-marimekko, with meta file: full output, the column names over the plot as labels of the top segments' \
  --pdf mpl-marimekko.pdf \
  --expect mpl-marimekko.csv \
  --meta mpl-marimekko.meta.csv

t 'mpl-parallel: parallel coordinates, four upright axes each with a scale and a name under it, four records drawn as lines named by a legend; x the axis name, y the value on its scale; known values' \
  --pdf mpl-parallel.pdf \
  --expect mpl-parallel.truth.csv \
  --keep \
  --keep \
  --tol 0.000001 \
  --cols page,graph,series,x_coord,y_coord

t 'mpl-parallel, with meta file: full output' \
  --pdf mpl-parallel.pdf \
  --expect mpl-parallel.csv \
  --meta mpl-parallel.meta.csv

t 'mpl-slope: a slope chart, two years and one scale, each country a line between two markers with its name beside the right one: the markers are data (no legend keys) and the name is the series of both; known values' \
  --pdf mpl-slope.pdf \
  --expect mpl-slope.truth.csv \
  --keep \
  --keep \
  --tol 0.000001 \
  --cols page,graph,series,x_coord,y_coord

t 'mpl-dumbbell: a dumbbell chart, two markers per category row joined by a grey line, named by a legend of two years (numbers as names, two keys); known values' \
  --pdf mpl-dumbbell.pdf \
  --expect mpl-dumbbell.truth.csv \
  --keep \
  --keep \
  --tol 0.000001 \
  --cols page,graph,series,x_coord,y_coord \
  -- --exclude-legend

t 'mpl-dumbbell, with meta file: full output, legend keys included' \
  --pdf mpl-dumbbell.pdf \
  --expect mpl-dumbbell.csv \
  --meta mpl-dumbbell.meta.csv

t 'mpl-dumbbell-upright: a dumbbell chart standing up, categories along x, two markers per column joined by a grey line, a legend of two names; known values' \
  --pdf mpl-dumbbell-upright.pdf \
  --expect mpl-dumbbell-upright.truth.csv \
  --keep \
  --keep \
  --tol 0.000001 \
  --cols page,graph,series,x_coord,y_coord \
  -- --exclude-legend

t 'mpl-dumbbell-upright, with meta file: full output, legend keys included' \
  --pdf mpl-dumbbell-upright.pdf \
  --expect mpl-dumbbell-upright.csv \
  --meta mpl-dumbbell-upright.meta.csv

t 'mpl-ridgeline: a ridgeline plot of five densities over the days up a category axis; each corner y written day,height (the height over its baseline in units of the spacing); known values' \
  --pdf mpl-ridgeline.pdf \
  --expect mpl-ridgeline.truth.csv \
  --keep \
  --keep \
  --tol 0.000001 \
  --cols page,graph,x_coord,y_coord

t 'mpl-ridgeline, with meta file: full output' \
  --pdf mpl-ridgeline.pdf \
  --expect mpl-ridgeline.csv \
  --meta mpl-ridgeline.meta.csv

t 'mpl-slope-lines: a slope chart of lines only (two corners each, no markers) between two categories, each named by the word at either end; the line ends are no legend keys; known values' \
  --pdf mpl-slope-lines.pdf \
  --expect mpl-slope-lines.truth.csv \
  --keep \
  --keep \
  --tol 0.000001 \
  --cols page,graph,series,x_coord,y_coord

t 'mpl-ridgeline-polygons: a ridgeline plot whose ridges are each one polygon, filled and outlined; y written category,height; known values' \
  --pdf mpl-ridgeline-polygons.pdf \
  --expect mpl-ridgeline-polygons.truth.csv \
  --keep \
  --keep \
  --tol 0.000001 \
  --cols page,graph,x_coord,y_coord

t 'boxer-1, with meta file: an R-like bar chart of two groups, two bars each, no y axis line; the two category names (outlines, numbered) stand under the groups' \
  --pdf boxer-1.pdf \
  --expect boxer-1.csv \
  --meta boxer-1.meta.csv \
  -- --errbars

t 'boxer-3, with meta file: a tiny bar chart, two slanted names 6.9 pt apart, each bar drawn as a fill and a frame a little bigger (one bar each); large error bars with a bracket and stars above them' \
  --pdf boxer-3.pdf \
  --expect boxer-3.csv \
  --meta boxer-3.meta.csv \
  -- --errbars

t 'boxer-15, with meta file: a bar chart on a grid whose lines stand for the ticks of both axes; the axis title Colour, a line below the names, is no category' \
  --pdf boxer-15.pdf \
  --expect boxer-15.csv \
  --meta boxer-15.meta.csv

t 'boxer-16, with meta file: an R barplot with no x axis line, the months 5 to 9 under the bars' \
  --pdf boxer-16.pdf \
  --expect boxer-16.csv \
  --meta boxer-16.meta.csv

t 'boxer-22, with meta file: a LibreOffice bar chart, the slanted species names drawn as outlines in a form each and no tick marks; one numbered category under each bar' \
  --pdf boxer-22.pdf \
  --expect boxer-22.csv \
  --meta boxer-22.meta.csv

t 'boxer-25, with meta file: an R barplot of pairs of bars with no x axis line, the numbers 10 to 100 under the pairs name them (both bars of a pair in one category)' \
  --pdf boxer-25.pdf \
  --expect boxer-25.csv \
  --meta boxer-25.meta.csv

t 'boxer-28, with meta file: two bars named by a legend left of the y axis title, its names of two lines left of the swatches; no x labels' \
  --pdf boxer-28.pdf \
  --expect boxer-28.csv \
  --meta boxer-28.meta.csv

t 'boxer-29, with meta file: an R barplot of pairs of bars with no x axis line, ranges under every second pair; x written min,max, the pairs between named by the bins between' \
  --pdf boxer-29.pdf \
  --expect boxer-29.csv \
  --meta boxer-29.meta.csv

t 'mpl-tick-clock: x labels as clock times 08:00 .. 13:00, points every 45 minutes between them; x is the time in hours (08:45 is 8.75), not the nearest label; known values' \
  --pdf mpl-tick-clock.pdf \
  --expect mpl-tick-clock.truth.csv \
  --keep \
  --keep \
  --tol 0.00001 \
  --cols page,graph,x_coord,y_coord

t 'mpl-tick-ampm: x labels as hours of the clock 6 AM .. 6 PM (12 PM is noon, 6 PM is 18, not 6 picometres); x in hours; known values' \
  --pdf mpl-tick-ampm.pdf \
  --expect mpl-tick-ampm.truth.csv \
  --keep \
  --keep \
  --tol 0.00001 \
  --cols page,graph,x_coord,y_coord

t 'mpl-tick-datetime: x labels as dates with times and no year (01 Mar 06:00, rotated); x is the day of the year plus the fraction of the day (1 March is day 60); known values' \
  --pdf mpl-tick-datetime.pdf \
  --expect mpl-tick-datetime.truth.csv \
  --keep \
  --keep \
  --tol 0.00001 \
  --cols page,graph,x_coord,y_coord

t 'mpl-tick-degrees: x labels in degrees 0 .. 360 with points between the ticks; read as numbers, not categories; known values' \
  --pdf mpl-tick-degrees.pdf \
  --expect mpl-tick-degrees.truth.csv \
  --keep \
  --keep \
  --tol 0.00001 \
  --cols page,graph,x_coord,y_coord

t 'mpl-tick-latlon: map coordinates: longitude 10W .. 10E (west negative) and latitude in degrees north, written with the degree sign; known values' \
  --pdf mpl-tick-latlon.pdf \
  --expect mpl-tick-latlon.truth.csv \
  --keep \
  --keep \
  --tol 0.00001 \
  --cols page,graph,x_coord,y_coord

t 'mpl-tick-decibels: y labels in decibels (-40 dB); read as numbers; known values' \
  --pdf mpl-tick-decibels.pdf \
  --expect mpl-tick-decibels.truth.csv \
  --keep \
  --keep \
  --tol 0.00001 \
  --cols page,graph,x_coord,y_coord

t 'mpl-tick-currency: two graphs: y labels in euros, x labels in pounds (rotated); read as numbers; known values' \
  --pdf mpl-tick-currency.pdf \
  --expect mpl-tick-currency.truth.csv \
  --keep \
  --keep \
  --tol 0.00001 \
  --cols page,graph,x_coord,y_coord

t 'mpl-tick-fractions: y labels as fractions 1/10, 1/5, 3/10 ..; read as numbers; known values' \
  --pdf mpl-tick-fractions.pdf \
  --expect mpl-tick-fractions.truth.csv \
  --keep \
  --keep \
  --tol 0.00001 \
  --cols page,graph,x_coord,y_coord

t 'mpl-tick-pi: x labels as multiples of pi (0, pi/2, pi, 3pi/2, 2pi); x in radians; known values' \
  --pdf mpl-tick-pi.pdf \
  --expect mpl-tick-pi.truth.csv \
  --keep \
  --keep \
  --tol 0.00001 \
  --cols page,graph,x_coord,y_coord

t 'mpl-log2: a log y axis of base 2 labelled 2^0 .. 2^7 (exponents raised); read as powers of 2; known values' \
  --pdf mpl-log2.pdf \
  --expect mpl-log2.truth.csv \
  --keep \
  --keep \
  --tol 0.00001 \
  --cols page,graph,x_coord,y_coord

t 'mpl-loge: a log y axis of base e, labels e^n with e written out as 2.718281828459045; read as powers of e; known values' \
  --pdf mpl-loge.pdf \
  --expect mpl-loge.truth.csv \
  --keep \
  --keep \
  --tol 0.00001 \
  --cols page,graph,x_coord,y_coord

t 'mpl-steps: two step lines without markers, drawn post (value held from its x) and pre (held up to it); one point per value, not both corners of every step; known values' \
  --pdf mpl-steps.pdf \
  --expect mpl-steps.truth.csv \
  --keep \
  --keep \
  --tol 0.00001 \
  --cols page,graph,x_coord,y_coord

t 'mpl-hist-step: a histogram drawn as its outline only (histtype step), the last bin empty; each bin middle and count; known values' \
  --pdf mpl-hist-step.pdf \
  --expect mpl-hist-step.truth.csv \
  --keep \
  --keep \
  --tol 0.00001 \
  --cols page,graph,x_coord,y_coord

t 'mpl-kaplan-meier: a Kaplan-Meier step curve with three censor ticks on its levels; one point per level and the curve end, and each censor tick (symbol tick) at its time; known values' \
  --pdf mpl-kaplan-meier.pdf \
  --expect mpl-kaplan-meier.truth.csv \
  --keep \
  --keep \
  --tol 0.00001 \
  --cols page,graph,symbol,x_coord,y_coord

t 'mpl-rug: a rug (event) plot of 15 short upright ticks at uneven times, no axis tick among them; each tick a point; known values' \
  --pdf mpl-rug.pdf \
  --expect mpl-rug.truth.csv \
  --keep \
  --keep \
  --tol 0.00001 \
  --cols page,graph,symbol,x_coord,y_coord

t 'mpl-forest: a forest plot: squares with horizontal intervals, study names on y, odds ratios on a narrow log x axis labelled only 6x10^-1 and 10^0 (minor ticks between: a log scale by their pattern); known values' \
  --pdf mpl-forest.pdf \
  --expect mpl-forest.truth.csv \
  --keep \
  --keep \
  --tol 0.00001 \
  --cols page,graph,x_coord,y_coord

t 'mpl-violin-upright: three violins drawn as a body, a bar and marks across it (matplotlib violinplot with medians); each the minimum, median and maximum; known values' \
  --pdf mpl-violin-upright.pdf \
  --expect mpl-violin-upright.truth.csv \
  --keep \
  --keep \
  --tol 0.00001 \
  --cols page,graph,symbol,x_coord,y_coord

t 'mpl-violin-lying: the same violins lying down (no confidence bands); each the minimum, median and maximum along x; known values' \
  --pdf mpl-violin-lying.pdf \
  --expect mpl-violin-lying.truth.csv \
  --keep \
  --keep \
  --tol 0.00001 \
  --cols page,graph,symbol,x_coord,y_coord

t 'mpl-polar-bars: a rose of eight polar bars, the smallest the size of a marker; each bar one point, its angle in degrees and its value; known values' \
  --pdf mpl-polar-bars.pdf \
  --expect mpl-polar-bars.truth.csv \
  --keep \
  --keep \
  --tol 0.00001 \
  --cols page,graph,symbol,x_coord,y_coord

t 'boxer-31, with meta file: two groups of bars named 2 d and 8 w in one string, 0.87 em apart; two durations in different units are categories, not a scale' \
  --pdf boxer-31.pdf \
  --expect boxer-31.csv \
  --meta boxer-31.meta.csv

t 'boxer-32, with meta file: an Excel clustered bar chart whose old legend lies under a white box (no markers), ranges such as 30-39 and open ends below 29 and above 60 written min,max' \
  --pdf boxer-32.pdf \
  --expect boxer-32.csv \
  --meta boxer-32.meta.csv

t 'boxer-45, with meta file: an Excel bar chart with no x axis line, each label in a form of its own (start just outside its box, labels touching kept apart), ranges in um written min,max as printed (in um), the unit of a label on a line of its own taken from the others; a plain black picture under the plot is no rasterised data' \
  --pdf boxer-45.pdf \
  --expect boxer-45.csv \
  --meta boxer-45.meta.csv


t 'swed-bank, rows written page by page: the rows of pages 4 and 6 kept in a spill file until the end (all but the last page), with a header per graph (--namecol) and y rounded (--integer y); the same file as when every row was held' \
  --pdf swed-bank.pdf \
  --expect swed-bank-namecol.csv \
  -- --namecol --integer y

t 'habits-wkhtmltopdf: matplotlib SVG made into PDF by wkhtmltopdf (Qt), every marker painted twice, first its whole shape fully transparent, then a face and an edge ring on it: each transparent copy and the face drawn on it read as one marker of the shape drawn, in the face colour (pdf-habits.json lists invisible_copies for this producer: 31 points, not 44 with 13 black copies); digits as the measured accuracy of the producer allows' \
  --pdf habits-wkhtmltopdf.pdf \
  --expect habits-wkhtmltopdf.csv

t 'habits-direct-d2: the pdf-habits.sh direct writer, coordinates with 2 decimals and colours with 3 (the colours are not counted: a resolution of 0.01 pt), its producer profile measured: no more digits than 2 decimals carry (0.07692 for 1/13, not 0.0769167)' \
  --pdf habits-direct-d2.pdf \
  --expect habits-direct-d2.csv

t '1209.1411v2-012, with meta file: three panels and an inset; (a) a log y axis labelled 0, 1, 100 whose 0 stands for 0.1 (minor ticks at m x 10^j), 10 marker series; (b) four lines, the inset drawn inside it not taken as its lines and the plot frame drawn as a line not a series; (c) four marker series named from their own legend; tick labels in a vertical column of single outlined digits; the inset translucent full-height band, drawn in a transparency group, is not a bar' \
  --pdf 1209.1411v2-012.pdf \
  --expect 1209.1411v2-012.csv \
  --meta 1209.1411v2-012.meta.csv

t '2021-GPCE_Gabriela-010, with meta file: eight line charts in two rows of four, each with its own legend; markers drawn as pixel rows (stacked hairline strokes) read as discs, half discs at the plot edge joined to their other half; evenly spaced commit-number labels not split into runs, and points between them given x estimated from the label centres taken as ticks; the running header is no graph title' \
  --pdf 2021-GPCE_Gabriela-010.pdf \
  --expect 2021-GPCE_Gabriela-010.csv \
  --meta 2021-GPCE_Gabriela-010.meta.csv

t '2355585.2355594-027, with meta file: two violin plots stacked, the upper sharing the categories of the lower; the lower has two violins with whiskers (one standing on each category tick) and one flat against the plot top, read as violins not lines; outlined y labels drawn as one word read row by row' \
  --pdf 2355585.2355594-027.pdf \
  --expect 2355585.2355594-027.csv \
  --meta 2355585.2355594-027.meta.csv

t '2510.06844v1-028, with meta file: two ggplot facet grids one above the other, 32 line panels each with its own y axis, one lattice (the user: strips on number scales, their ranges no matter) and the x labels under each grid bottom row only; every panel read against the x axis of its own column in its own grid and its own y axis; the top right panel of each grid, its axes running on along both strips, found inside its frame lines; facet strips inside the axes not read as bars; unlabelled gridlines with markers below are no category axis' \
  --pdf 2510.06844v1-028.pdf \
  --expect 2510.06844v1-028.csv \
  --meta 2510.06844v1-028.meta.csv

t '2609.07542v1-011, with meta file: a matplotlib bar chart of three bars, two rising past the top grid line (100) to 137 and 131, kept because they stay inside the axes box they are clipped to; their two-line value labels over them read' \
  --pdf 2609.07542v1-011.pdf \
  --expect 2609.07542v1-011.csv \
  --meta 2609.07542v1-011.meta.csv

t '2609.19924v1-0017, with meta file: twelve matplotlib panels in three rows of two pairs, spines set 2 pt apart; the right panel of each pair has no y labels and the upper rows no x labels, open panels taking the row y scale and the column x scale; stems all of one height on the zero line read; dotted grid lines and the set-apart y axis line are no stems; the bottom row holds one point' \
  --pdf 2609.19924v1-0017.pdf \
  --expect 2609.19924v1-0017.csv \
  --meta 2609.19924v1-0017.meta.csv

t '460-066, with meta file: an R scatter of four districts with a legend, and an R lattice of four panels (2 x 2) with labels on alternate sides (x under the left column and over the right one, y left of the top row and right of the bottom one), one graph whose points carry the panel names in x_top_coord; the top labels over the right column are not cut into pieces at the panels grid lines' \
  --pdf 460-066.pdf \
  --expect 460-066.csv \
  --meta 460-066.meta.csv

t '3626717-019, with meta file: two matplotlib plots with a broken y axis (0 to 2 and 8.5 to 9.5), each drawn as two subplots with slanted break marks, read as one graph each on a piecewise scale; the left x axis ticked but unlabelled, its ticks numbered from 1; markers clipped to each half are no hatch pattern' \
  --pdf 3626717-019.pdf \
  --expect 3626717-019.csv \
  --meta 3626717-019.meta.csv

t 'synthetic-runon-labels, with meta file: tick labels run together with other words into one text, read top-down once the axes are found: a last x label with its unit (100 req), a row of numbers one space apart followed by the axis title, and whole label rows after, before and between words; the row before a word is otherwise no axis at all; every graph exact (made by tests/make_runon_labels_pdf.py)' \
  --pdf synthetic-runon-labels.pdf \
  --expect synthetic-runon-labels.csv \
  --meta synthetic-runon-labels.meta.csv

t 'Bach-PhD-132, with meta file: two pgfplots charts in a thesis with margin captions; the top one has two coverage areas filled down to the axis one over the other (their tops read, named by outlined swatches), three marker series on lines (crosses, circles, and vertical bar marks at each vertex read as markers), a legend whose labels are centred in their cells and whose line samples run through the markers, a right scale 1 to 1.5 named by the ratio series (the other series on the left) whose 1.1 has its tick hidden, and callout labels with leader lines that are no title; the lower chart has no x ticks, its x range read from the description from 2015-06-04 to 2016-11-26, the body text above it is no title and its caption stands in the margin' \
  --pdf Bach-PhD-132.pdf \
  --expect Bach-PhD-132.csv \
  --meta Bach-PhD-132.meta.csv

t 'BanditAlgorithms_book-102, with meta file: a pgfplots chart of two smooth curves (cubic pieces through their points), one dotted by a dash pattern, named by a legend outside the plot whose samples are written as curves and whose second label continues past an italic letter; a flask icon in the margin, 100 pt above the plot, is no point' \
  --pdf BanditAlgorithms_book-102.pdf \
  --expect BanditAlgorithms_book-102.csv \
  --meta BanditAlgorithms_book-102.meta.csv

t 'BassModelWithExplanatoryParameters-003, with meta file: two Excel line charts with x labels Ts-5, Ts, Ts+5 ... Ts+25 read as offsets from Ts (-5 ... 25), y in percent; a solid curve drawn in pieces and a dotted one drawn as 101 small slanted parallelograms traced through their middles, both named by the legend (the dotted sample a row of dots); the y axis line is no stem' \
  --pdf BassModelWithExplanatoryParameters-003.pdf \
  --expect BassModelWithExplanatoryParameters-003.csv \
  --meta BassModelWithExplanatoryParameters-003.meta.csv

t 'BayesianModelsCog_ReverseEngMind-445, with meta file: six small bar charts whose x categories are three-digit figure codes in any order (turned labels, no ticks), black Human bars beside white Model bars drawn as open outlines back to their start (their sides no ticks), named by the legend of the first chart (the open key white) and shared by the others; the column of codes left of each chart is no axis' \
  --pdf BayesianModelsCog_ReverseEngMind-445.pdf \
  --expect BayesianModelsCog_ReverseEngMind-445.csv \
  --meta BayesianModelsCog_ReverseEngMind-445.meta.csv

t 'BehavioralNetworkScience-303, with meta file: an R bar chart of two categories with no x axis line, its axis title under the names no third category, and a scatter plot whose dots are filled in a Separation colour (Black, tint transform {0 0 0 4 -1 roll}) read as black' \
  --pdf BehavioralNetworkScience-303.pdf \
  --expect BehavioralNetworkScience-303.csv \
  --meta BehavioralNetworkScience-303.meta.csv

t 'cbook1_2-1507, with meta file: a troff graph whose markers are the Symbol font character x set at each point (read as crosses, on the line joining them), and a graph of four lines drawn in short pieces (solid and dashed) whose crossing pieces are no marker' \
  --pdf cbook1_2-1507.pdf \
  --expect cbook1_2-1507.csv \
  --meta cbook1_2-1507.meta.csv

t 'cbook1_2-083, with meta file: a troff graph with five crosses set as text and one open circle over a curve and a dashed line (the curves over markers not reported); the crosses kept where they are set, not moved onto the dashed line' \
  --pdf cbook1_2-083.pdf \
  --expect cbook1_2-083.csv \
  --meta cbook1_2-083.meta.csv

t 'Google-consumer-workloads-data-movement-004, with meta file: an Office stacked bar chart whose segments are outlined by filled bands (one path of seven outlines per colour, no bars), axis lines and ticks drawn as thin filled rectangles (no bars), two category names run together by the reader parted at their wide gap and second lines joined across a hyphen (WordPress, Animation), the hatched Other segments coloured by their pattern picture and named by the legend; two charts drawn as pictures warned of, nothing written for them (the first has only its legend drawn as shapes), their dashed grid lines and tick dashes no lines; a dotted rule of squares in a diagram 60 pt away no points' \
  --pdf Google-consumer-workloads-data-movement-004.pdf \
  --expect Google-consumer-workloads-data-movement-004.csv \
  --meta Google-consumer-workloads-data-movement-004.meta.csv \
  --stderr 'warning: page 1, a graph with no points: a picture covers 81% of its plot, most likely many data points drawn as one image (rasterised); they are not read'

t 'CPP-11-06-004, with meta file: an event timeline (a line ending in an arrowhead, six ticks with dates under them and event names over them, not in proportion to the dates): one tick point per event, x the date as a decimal year, the event name its series, y empty; the dates read as a scale and the names as a category axis give way' \
  --pdf CPP-11-06-004.pdf \
  --expect CPP-11-06-004.csv \
  --meta CPP-11-06-004.meta.csv

t 'download-documents-144: a ruled table of four cells, one heading set word by word in small capitals; the words of one heading are no category axis, so no graph' \
  --pdf download-documents-144.pdf \
  --stderr 'No vector graphics found'

t 'EarlyComputerIndustry-065, with meta file: a bar chart of floating stacks (no bar on the baseline, up to four segments stacked in a column, no legend), each segment written min,max with the name printed inside it as its label' \
  --pdf EarlyComputerIndustry-065.pdf \
  --expect EarlyComputerIndustry-065.csv \
  --meta EarlyComputerIndustry-065.meta.csv

t 'Employee_Retention_and_Turnover-239, with meta file: two series of open boxes 4.2 x 1.9 pt (too thin for shapes) on the vertices of their lines, and two stepped lines, each series named by a framed callout whose slanted filled arrow points at it (the arrowheads no points; an arrow drawn as one path of shaft and head); callout words set apart joined' \
  --pdf Employee_Retention_and_Turnover-239.pdf \
  --expect Employee_Retention_and_Turnover-239.csv \
  --meta Employee_Retention_and_Turnover-239.meta.csv

t 'fmcad-2016-proceedings-140, with meta file: six tiny routing grids (ticks 0 to 3 and 0 to 2, labels large for the axes), the letter X set on grid points read as cross markers though bigger than a marker of so small a plot (and no label or legend name), red dots at the ends; the red edges over the markers not reported' \
  --pdf fmcad-2016-proceedings-140.pdf \
  --expect fmcad-2016-proceedings-140.csv \
  --meta fmcad-2016-proceedings-140.meta.csv

t 'gordon_cpu-014, with meta file: two bar charts of paired bars, each kind named by a word with an arrow pointing at its first bar (Sample, Predicted), the words then no labels; an arrow shaft drawn in the path of the axes and ticks; the x axis title and the next chart title under the axis are no group names; range categories in years written as printed, in years (the last one open, 4,inf)' \
  --pdf gordon_cpu-014.pdf \
  --expect gordon_cpu-014.csv \
  --meta gordon_cpu-014.meta.csv

t 'langdon_2022_TELO-019, with meta file: two gnuplot charts, many red step traces and a blue fit line on a log scale labelled 0 at its foot, and a red step histogram with a dotted fit on log-log scales; the level pieces of the steps are no stroke markers, the minor ticks of the log scale and the major ticks standing on the foot no stems' \
  --pdf langdon_2022_TELO-019.pdf \
  --expect langdon_2022_TELO-019.csv \
  --meta langdon_2022_TELO-019.meta.csv

t '1217935.1217942-011, with meta file: eleven bar charts, histograms labelled every tenth bar (each bar its own number between the labels, not the nearest label), labels run together, the axis title n under a label no second line of it; a bar chart on a log scale whose axis line runs on below its x axis, its slanted category names kept' \
  --pdf 1217935.1217942-011.pdf \
  --expect 1217935.1217942-011.csv \
  --meta 1217935.1217942-011.meta.csv

t 'logpaper4DynamicCodecoveraage-007, with meta file: an Excel chart of plus markers each drawn as four arms from its middle (3.2 pt across, 3.5 pt up and down) and three fitted curves (solid, dashed, dotted) over them: the solid one, named EXP by its legend sample, reported beside the markers (legend read first); the other two not' \
  --pdf logpaper4DynamicCodecoveraage-007.pdf \
  --expect logpaper4DynamicCodecoveraage-007.csv \
  --meta logpaper4DynamicCodecoveraage-007.meta.csv

t 'Memory_systems_cacheDRAMdisk-342: two diagrams (a block diagram and a circuit), no graph; the words of a box paired with a circuit taps far below are no graph' \
  --pdf Memory_systems_cacheDRAMdisk-342.pdf \
  --stderr 'No vector graphics found'

t 'phd-thesis-048, with meta file: a ggplot column of sixteen panels of horizontal bars, each named by a shaded strip on its right, one x scale under the last; each strip name in y_right_coord; a grey bar and a black bar drawn over it per method (two series, the legend names without their brackets); x the value printed at the bar end and the bracketed number in x_coord_2 (5032 and 166), the black bar its bracketed number; empty methods bars of 0; the printed values under each panel no x scales and the grid lines no ticks' \
  --pdf phd-thesis-048.pdf \
  --expect phd-thesis-048.csv \
  --meta phd-thesis-048.meta.csv

t 'Gold_1-s2.0-S016764232400131X-main-031, with meta file: two matplotlib line charts drawn as outlines on a log x scale, the x labels outlined and turned 60 degrees, crowded so that they overlap, read and paired with their ticks at their common offset; the lower chart y axis broken twice (0 to 120, 290 to 300, 525 to 550) read as one graph; letters of the outlined notes beside the plot no markers' \
  --pdf Gold_1-s2.0-S016764232400131X-main-031.pdf \
  --expect Gold_1-s2.0-S016764232400131X-main-031.csv \
  --meta Gold_1-s2.0-S016764232400131X-main-031.meta.csv

t 'mpl-combo-broken-log: features combined - a y axis broken in two (matplotlib break marks 10 pt long) over a log x axis whose labels are turned 45 degrees: one graph; known values' \
  --pdf mpl-combo-broken-log.pdf \
  --expect mpl-combo-broken-log.truth.csv \
  --keep \
  --tol 0.0001 \
  --cols page,graph,x_coord,y_coord

t 'mpl-combo-inset-log: features combined - an inset with a log y scale inside a linear plot: two graphs, the inset its own; known values' \
  --pdf mpl-combo-inset-log.pdf \
  --expect mpl-combo-inset-log.truth.csv \
  --keep \
  --tol 0.0001 \
  --cols page,graph,x_coord,y_coord

t 'mpl-combo-outlined-slanted: features combined - x labels drawn as outlines turned 60 degrees under a log axis: read and paired; known values' \
  --pdf mpl-combo-outlined-slanted.pdf \
  --expect mpl-combo-outlined-slanted.truth.csv \
  --keep \
  --tol 0.0001 \
  --cols page,graph,x_coord,y_coord

t 'mpl-combo-grid-slanted: features combined - a 2 x 2 grid sharing its scales, the x labels of the lower row turned 60 degrees: four graphs; known values' \
  --pdf mpl-combo-grid-slanted.pdf \
  --expect mpl-combo-grid-slanted.truth.csv \
  --keep \
  --tol 0.0001 \
  --cols page,graph,x_coord,y_coord

t 'mpl-combo-facet-broken: features combined - two strip-named facet panels side by side, the y axis of each broken in two (matplotlib break marks): one lattice, each panel one broken axis; known values' \
  --pdf mpl-combo-facet-broken.pdf \
  --expect mpl-combo-facet-broken.truth.csv \
  --keep \
  --tol 0.0001 \
  --cols page,graph,x_coord,x_top_coord,y_coord

t 'mpl-combo-slanted-log: features combined - a log-log scatter whose x labels, plain text, are turned 30 degrees: paired with their ticks; known values; known values' \
  --pdf mpl-combo-slanted-log.pdf \
  --expect mpl-combo-slanted-log.truth.csv \
  --keep \
  --tol 0.0001 \
  --cols page,graph,x_coord,y_coord

t 'mpl-combo-twin-log: features combined - one x axis, a linear scale on the left and a log scale on the right, each scale and its title in its series colour: each series read on its own scale; known values' \
  --pdf mpl-combo-twin-log.pdf \
  --expect mpl-combo-twin-log.truth.csv \
  --keep \
  --tol 0.0001 \
  --cols page,graph,x_coord,y_coord,size

t 'mpl-combo-facet-log: features combined - a 2 x 2 facet_wrap of strip-named panels on one log y scale, labels only along the left and the bottom: one graph, each panel named by its strip (the upper strip row ends at the lower one); known values' \
  --pdf mpl-combo-facet-log.pdf \
  --expect mpl-combo-facet-log.truth.csv \
  --keep \
  --tol 0.0001 \
  --cols page,graph,x_coord,x_top_coord,y_coord

t 'mpl-combo-bars-slanted-log: features combined - bars on a log y scale standing on 1, category names turned 45 degrees: each bar read at its top; known values' \
  --pdf mpl-combo-bars-slanted-log.pdf \
  --expect mpl-combo-bars-slanted-log.truth.csv \
  --keep \
  --tol 0.0001 \
  --cols page,graph,x_coord,y_coord

t 'mpl-combo-grid-inset: features combined - a 1 x 2 grid, an inset in each panel: four graphs, each inset its own; known values' \
  --pdf mpl-combo-grid-inset.pdf \
  --expect mpl-combo-grid-inset.truth.csv \
  --keep \
  --tol 0.0001 \
  --cols page,graph,x_coord,y_coord

t 'argumentative_theory-predictions_evidence-007, with meta file: three Office bar charts whose bars are gradients (a clip rectangle and an axial shading each) with shadow pictures round them; a bar read from its shading, coloured as the stretch of the gradient it shows; the Calibri ti ligature with no ToUnicode entry read from its outline (Lie detection); the second line of 10 year olds' \
  --pdf argumentative_theory-predictions_evidence-007.pdf \
  --expect argumentative_theory-predictions_evidence-007.csv \
  --meta argumentative_theory-predictions_evidence-007.meta.csv

t '16016-065, with meta file: four Stata panels from Word on light blue, two by two; the panels of the right column are no side strips naming the left ones (each graph its own, titled A. to D.); 46 red filled circles each' \
  --pdf 16016-065.pdf \
  --expect 16016-065.csv \
  --meta 16016-065.meta.csv

t '16016-065 with --errbars: the confidence band of each red circle as its error bar' \
  --pdf 16016-065.pdf \
  --expect 16016-065.errbars.csv \
  -- --errbars

t 'small-steps-OBHDP-ECformat-034, with meta file: four ggplot calibration plots, a thick line through 11 filled circles and a thin diagonal; each point labelled with its share, two labels set as one word (5%2%) split between their points' \
  --pdf small-steps-OBHDP-ECformat-034.pdf \
  --expect small-steps-OBHDP-ECformat-034.csv \
  --meta small-steps-OBHDP-ECformat-034.meta.csv

t 'multiparty-tangrams-005, with meta file: a ggplot lattice of two rows of five panels, jittered coloured circles and black means joined by a line; one lattice on shared scales (lattice step): one graph, each strip in x_top_coord and the row numbered in y_right_coord' \
  --pdf multiparty-tangrams-005.pdf \
  --expect multiparty-tangrams-005.csv \
  --meta multiparty-tangrams-005.meta.csv

t 'Liyanage_PhD-051, with meta file: two ggplot facet grids of three rows by six panels, row strips down the right and column strips on top, outlined; each grid one graph, as FSE21-010 (each row on one y scale, each column on one x scale: lattice step), the last column no one-column grid of side strips' \
  --pdf Liyanage_PhD-051.pdf \
  --expect Liyanage_PhD-051.csv \
  --meta Liyanage_PhD-051.meta.csv

t 'mpl-combo-unread-y: a scatter plot of eight points whose y ticks carry no labels: y written NA (the user asked for NA where one axis of a scatter plot of more than four points cannot be read); the panel of three points beside it gives no graph; known values' \
  --pdf mpl-combo-unread-y.pdf \
  --expect mpl-combo-unread-y.truth.csv \
  --keep \
  --tol 0.0001 \
  --cols page,graph,x_coord,y_coord

t '2310.07991-003, with meta file: four matplotlib bar charts whose y labels stand close to the chart on their left; three axis lines 0.017 pt apart in height across a rounding edge kept apart; category names with two-piece subscripts (Sg1: g oblique, 1 upright); the counts printed over the bars used as their values; sub-captions (a) to (d) as titles' \
  --pdf 2310.07991-003.pdf \
  --expect 2310.07991-003.csv \
  --meta 2310.07991-003.meta.csv

t '2355585.2355594-022, with meta file: seven violins lying down, each with a box inside (thick bar, grey whiskers running past the tip, a median stroke); the row names drawn as outlines with digits in them numbered #1 to #7; a dotted grid row through each violin and a dashed red line at 1.00 no part of them; a violin pointed as a diamond' \
  --pdf 2355585.2355594-022.pdf \
  --expect 2355585.2355594-022.csv \
  --meta 2355585.2355594-022.meta.csv

t '2604.07769v1-006, with meta file: eight line charts with shaded bands sharing the legend in the first panel; a ruled table above them no graph; a seaborn heat map of correlations whose printed cell values are used, its row names along the y axis centred on their rows' \
  --pdf 2604.07769v1-006.pdf \
  --expect 2604.07769v1-006.csv \
  --meta 2604.07769v1-006.meta.csv

t '2610.03095v1-019, with meta file: sixteen seaborn heat maps in a four by four grid, cells edged in white, the inner maps with no axes of their own; one colour bar for all; printed cell values used, a dash an empty cell; red outlines along each diagonal no series' \
  --pdf 2610.03095v1-019.pdf \
  --expect 2610.03095v1-019.csv \
  --meta 2610.03095v1-019.meta.csv

t 'BEHROOZI_PhD-107, with meta file: a seaborn box plot on a grey panel, two boxes dodged off their category names (drawn as outlines: #1, #2), no x ticks: two names under the foot of the y axis make the category axis' \
  --pdf BEHROOZI_PhD-107.pdf \
  --expect BEHROOZI_PhD-107.csv \
  --meta BEHROOZI_PhD-107.meta.csv

t 'experimental_psychology-book-450, with meta file: two lines of shiny balls (radial shadings, one in a Separation colour) over two categories with no ticks, the y axis from its labels alone; the series named by the legend' \
  --pdf experimental_psychology-book-450.pdf \
  --expect experimental_psychology-book-450.csv \
  --meta experimental_psychology-book-450.meta.csv

t 'ISCME2019Zeinab-008, with meta file: six seaborn box plots on log scales, a framed legend over each; quartiles and medians of 0 drawn far below the plot and clipped (median lines left out) read as 0; the table beside them no graph' \
  --pdf ISCME2019Zeinab-008.pdf \
  --expect ISCME2019Zeinab-008.csv \
  --meta ISCME2019Zeinab-008.meta.csv

t 'Thesis_SJ_Final2020-147, with meta file: a Word bar chart of three series in two groups with error bars and a legend on the right' \
  --pdf Thesis_SJ_Final2020-147.pdf \
  --expect Thesis_SJ_Final2020-147.csv \
  --meta Thesis_SJ_Final2020-147.meta.csv

t 'RankPseudo-RankIndependentObs-282, with meta file: ten Statistica box plots by dose and sex with no x ticks, named in two rows (M F over the axis line inside the plot, P D1 D2 D3 D4 under it) x the inner name (M, F) and x_group the outer one (P ... D4); medians drawn as small squares, whiskers one stroke under each box; the axis arrowheads no points' \
  --pdf RankPseudo-RankIndependentObs-282.pdf \
  --expect RankPseudo-RankIndependentObs-282.csv \
  --meta RankPseudo-RankIndependentObs-282.meta.csv

t 'BayesianModelsCog_ReverseEngMind-505, with meta file: a five by five ggplot facet_wrap of MCMC traces, the x and y scales shared by each column and row; each panel number in the strip over it in x_top_coord, the chains told apart by colour' \
  --pdf BayesianModelsCog_ReverseEngMind-505.pdf \
  --expect BayesianModelsCog_ReverseEngMind-505.csv \
  --meta BayesianModelsCog_ReverseEngMind-505.meta.csv

t 'ICSE24_Extrapolation-009, with meta file: two ggplot lattices; figure 7a five rows named by strips down the right of the second of two columns of box plots, each column on one x scale, one graph (a lattice sharing one margin: lattice step), the y title of its column in x_top_coord (Relative bias), its row in y_right_coord (freetype2), the dodged red and teal boxes named by the legend of little box plots in the top left panel; figure 8 ten panels on one x scale and a y scale for each row, one graph, the strip over the column in x_top_coord (alpha), the strip right of the row in y_right_coord' \
  --pdf ICSE24_Extrapolation-009.pdf \
  --expect ICSE24_Extrapolation-009.csv \
  --meta ICSE24_Extrapolation-009.meta.csv

t '2510.06844v1-039, with meta file: two correlation matrices without colour bars: the upper of 7 x 7 cells outlined in grey (tiles may have any outline), its column names under the lower one only; the lower cells cut into four triangles, each cell written with its four printed values top,right,bottom,left as the caption orders them' \
  --pdf 2510.06844v1-039.pdf \
  --expect 2510.06844v1-039.csv \
  --meta 2510.06844v1-039.meta.csv

t 'electronics-11-03827-016, with meta file: twelve Excel stacked area charts in two figures, each with its title over it and its legend under it; a third figure drawn below the page and never seen is left out; the y labels of charts one above another on one line split at the gaps; month labels 2014-02 drawn as slanted outlines read and made a time scale; each legend named the chart above it; Project P2 in both figures has two values in some months, drawn as steps at one x, read as two points there (both edges of each band paired vertex by vertex)' \
  --pdf electronics-11-03827-016.pdf \
  --expect electronics-11-03827-016.csv \
  --meta electronics-11-03827-016.meta.csv

t '011315f5f112ab2d754ce2d45a6d3e13585f-012, with meta file: an Excel line chart of four series joined by solid lines, its legend inside the plot, each key a marker on a line; the table under it no graph' \
  --pdf 011315f5f112ab2d754ce2d45a6d3e13585f-012.pdf \
  --expect 011315f5f112ab2d754ce2d45a6d3e13585f-012.csv \
  --meta 011315f5f112ab2d754ce2d45a6d3e13585f-012.meta.csv

t '0307278v2-007, with meta file: two scatter plots of open circles, a fitted diagonal and a slope triangle numbered 0.92 and 1.15 in each, none of them points' \
  --pdf 0307278v2-007.pdf \
  --expect 0307278v2-007.csv \
  --meta 0307278v2-007.meta.csv

t '0609184v2-003, with meta file: a line chart with an inset, the last vertex of the inset curve just past its box kept in the inset; six panels of markers with fitted lines, each titled inside its top right corner (LoveLetter ... W32/Ska)' \
  --pdf 0609184v2-003.pdf \
  --expect 0609184v2-003.csv \
  --meta 0609184v2-003.meta.csv

t '0905.3296v1-006, with meta file: two log-log CCDF plots of stars and crosses on dotted grids, a small line over each read as its title' \
  --pdf 0905.3296v1-006.pdf \
  --expect 0905.3296v1-006.csv \
  --meta 0905.3296v1-006.meta.csv

t '0802.2306v1-004, with meta file: fourteen panels of dots with fitted solid and dashed curves (not points), each titled inside its top right corner (netbeans-4.1: AC ...), x labelled degree on a log scale' \
  --pdf 0802.2306v1-004.pdf \
  --expect 0802.2306v1-004.csv \
  --meta 0802.2306v1-004.meta.csv

t 'ESEUR-intro, --jobs 2, with meta file: the seven pages of the ESEUR-intro case read in two processes give the same files, meta records and record of why each graph exists as one process' \
  --pdf ESEUR-intro.pdf \
  --expect ESEUR-intro.csv \
  --meta ESEUR-intro.meta.csv \
  -- --pages 2,6,7,9,10,11,16 --jobs 2

t 'ESEUR-intro, -j 0 (as --jobs 0) and -o: the seven pages of the ESEUR-intro case read in one process per processor, the graphs written one after another to one file, as by one process' \
  --pdf ESEUR-intro.pdf \
  --expect ESEUR-intro.csv \
  --out all.csv \
  -- --pages 2,6,7,9,10,11,16 -j 0

t 's10664-022-10192-9-032, with meta file: twelve ggplot bar panels in four groups (DM, MU, TI, XD) of three strips (Changing scope, Clarification, Other), one y scale left of the first; turned bar values by the bars feet are no x scale, the slanted names under the outward ticks are; one graph, each strip name in x_top_coord and its group in x_top_group; bars of 0 drawn as level lines read; slanted names set as words without spaces joined (task adding, typo fixing)' \
  --pdf s10664-022-10192-9-032.pdf \
  --expect s10664-022-10192-9-032.csv \
  --meta s10664-022-10192-9-032.meta.csv \
  --counts '1 bar=66'

t '2612.13254v1-029, with meta file: six matplotlib stacked area panels in two rows sharing their axes, the numbers under the bottom row only; the top row panels white plot boxes are no bars, so their bare ticks take the shared x axis; seven series, one legend above' \
  --pdf 2612.13254v1-029.pdf \
  --expect 2612.13254v1-029.csv \
  --meta 2612.13254v1-029.meta.csv

t 'SoftwareCostEstMetricsManualDefenseSystems-103, with meta file: pgfplots bar chart with counts over the bars and two-line names set flush left, a residual scatter and a log scatter with a fitted line named by its legend (PM = 13.20 KESLOC, reported beside the markers) and bounds (two lines of one name, not output); math italic decimal points read from the font program built-in encoding; invisible TikZ marks dropped' \
  --pdf SoftwareCostEstMetricsManualDefenseSystems-103.pdf \
  --expect SoftwareCostEstMetricsManualDefenseSystems-103.csv \
  --meta SoftwareCostEstMetricsManualDefenseSystems-103.meta.csv

t 'dm-book-596, with meta file: pgfplots Beta densities (one flat at 1, kept as a sampled line), three Gaussian heat maps of vector tiles valued by a colour bar drawn as an axial shading, three ternary plots (pictures and a flat triangle, not read)' \
  --pdf dm-book-596.pdf \
  --expect dm-book-596.csv \
  --meta dm-book-596.meta.csv

t 'AnalAppTypeDomainProductivity-133, with meta file: JMP report of tables drawn as outlines and one plot of four standard deviations; its category ticks stand between the categories, the axis line ends bounding the outer two; the outlined names numbered #1 to #4' \
  --pdf AnalAppTypeDomainProductivity-133.pdf \
  --expect AnalAppTypeDomainProductivity-133.csv \
  --meta AnalAppTypeDomainProductivity-133.meta.csv

t '2016syllogisms-indvl-diffs-003, with meta file: three grey tables of 64 syllogisms by 9 responses, no colour bar; each cell filled and outlined in one path, written as a filled square in its grey; the response names turned 55 degrees about their middles, on the cell centres; each map titled by the name set under it' \
  --pdf 2016syllogisms-indvl-diffs-003.pdf \
  --expect 2016syllogisms-indvl-diffs-003.csv \
  --meta 2016syllogisms-indvl-diffs-003.meta.csv

t 'w11093-031, with meta file: three series stacked in one frame divided by two rules, one x axis of years under it (1890, then 00 for 1900), scales right, left and right; a graph per band titled by the words centred in it; thick lines drawn as filled outlines in pieces, read along their middles; shaded periods and arrowed notes no data' \
  --pdf w11093-031.pdf \
  --expect w11093-031.csv \
  --meta w11093-031.meta.csv

t 'Fuchs_PhD-062, with meta file: a stencil diagram of green grids over a matplotlib log-log scatter; the grids no graphs and their cells no points of the plot; the turned y labels set off their decades, the log scale from the minor ticks; seven series named by a legend of process sizes (45nm ... 5nm), overlapping hexagon markers no hexbin; the call-out boxes and arrows no labels' \
  --pdf Fuchs_PhD-062.pdf \
  --expect Fuchs_PhD-062.csv \
  --meta Fuchs_PhD-062.meta.csv

t '2510.06844v1-047, with meta file: a ggplot grid of 25 heat maps, five tools across by five projects down, no colour bar; each project row ticked but not named on the left, its modules numbered #1 up; the seven metric names turned under each column; tool strips on top, project strips at the right, one graph (lattice step); one colour per cell, no dashed lines read from cells of one colour, no bar from a strip box' \
  --pdf 2510.06844v1-047.pdf \
  --expect 2510.06844v1-047.csv \
  --meta 2510.06844v1-047.meta.csv

t '3030207.3030221-007, with meta file: four Excel tables of shaded cells, two over two, hidden copies drawn outside their windows dropped; scenario names over groups of columns; printed cell values used, the rest valued by colour; four bar charts of dodged series with error bars and a legend' \
  --pdf 3030207.3030221-007.pdf \
  --expect 3030207.3030221-007.csv \
  --meta 3030207.3030221-007.meta.csv

t 'dm-book-640, with meta file: pgfplots ternary plot of four filled regions parted by white lines; each region by its corners, named by the legend patch of its colour; the ticks of the slanted right side no minus signs' \
  --pdf dm-book-640.pdf \
  --expect dm-book-640.csv \
  --meta dm-book-640.meta.csv

t '10.1515_lingvan-2022-0035-004, with meta file: two TikZ heat maps of 7 by 9 cells, all text drawn as outlines; the colour bar a JPEG picture 58 pixels wide; its percent labels read with a slash holding one ring; cell numbers used as values, none taken for names; the outlined names numbered #1 down and across' \
  --pdf 10.1515_lingvan-2022-0035-004.pdf \
  --expect 10.1515_lingvan-2022-0035-004.csv \
  --meta 10.1515_lingvan-2022-0035-004.meta.csv

t 'Ernkvist_PhD-090, with meta file: Excel line chart of three series, every line a filled outline with round caps, one dashed; years turned 45 degrees between the ticks; each line read at every year it spans, none across a missing year; legend under the axis labels' \
  --pdf Ernkvist_PhD-090.pdf \
  --expect Ernkvist_PhD-090.csv \
  --meta Ernkvist_PhD-090.meta.csv

t 'zheng-phd-143, with meta file: two Origin line charts of two series each, in forms; labels in Type 3 fonts whose glyphs are named by their codes and whose em is 10 text units; program names set close together, read as one string and split at the ticks; each chart named by its own legend' \
  --pdf zheng-phd-143.pdf \
  --expect zheng-phd-143.csv \
  --meta zheng-phd-143.meta.csv

t 'Ernkvist_PhD-109, with meta file: Excel line chart of three series drawn as filled outlines, a solid line of 13 segments round-capped, a dashed one with dashes bent round its corners; years turned between the ticks, each line read at every year; legend under the axis labels, its dashes 1.5 pt thick' \
  --pdf Ernkvist_PhD-109.pdf \
  --expect Ernkvist_PhD-109.csv \
  --meta Ernkvist_PhD-109.meta.csv

t '3688844-018, with meta file: six Origin scatter plots in two rows of three, in a form, each with a legend inside naming the fitted line (Linear Fit of Data, reported beside the markers); Type 3 labels named by their codes' \
  --pdf 3688844-018.pdf \
  --expect 3688844-018.csv \
  --meta 3688844-018.meta.csv

t 'FSE21-010, with meta file: two ggplot facet grids of three rows by six panels, subjects in strips on top and measures in strips at the right; estimator lines named by the legend under each grid, beside the campaigns markers; the top right panels cut free of both strips' \
  --pdf FSE21-010.pdf \
  --expect FSE21-010.csv \
  --meta FSE21-010.meta.csv

t 's10664-022-10192-9-033, with meta file: ggplot facet_wrap of seven box plot panels in four rows, XD alone in the last row; boxes named by the two line labels of the legend under the panels, one box missing from each AUC group' \
  --pdf s10664-022-10192-9-033.pdf \
  --expect s10664-022-10192-9-033.csv \
  --meta s10664-022-10192-9-033.meta.csv

t '2309.13638-013, with meta file: ggplot facet grid of two rows by seven bar charts with error bars, outlined strips; one graph on shared scales (lattice step), the two line task strips over the columns in x_top_coord, GPT strips at the right in y_right_coord; zero bars drawn as outlined boxes of no height' \
  --pdf 2309.13638-013.pdf \
  --expect 2309.13638-013.csv \
  --meta 2309.13638-013.meta.csv

t 'dpqv-022, with meta file: ggplot facet grid of two rows by two panels, outlined strips on top and at the right; one graph on shared scales (lattice step), its strips in x_top_coord and y_right_coord; tiny markers where lines meet error bars, named by the legend at the right' \
  --pdf dpqv-022.pdf \
  --expect dpqv-022.csv \
  --meta dpqv-022.meta.csv

t 'Google-consumer-workloads-data-movement-005, with meta file: two Excel line charts in a figure turned on the page, x labels turned; each line a filled outline with round caps and joins in two runs, its spikes turning back' \
  --pdf Google-consumer-workloads-data-movement-005.pdf \
  --expect Google-consumer-workloads-data-movement-005.csv \
  --meta Google-consumer-workloads-data-movement-005.meta.csv

t 'synthetic-square-chains: a scatter of filled squares, forty chains of them rising from the x axis, each square within 1.5 pt of the corner of the one below; every square a point, none a segment of a stacked bar' \
  --pdf synthetic-square-chains.pdf \
  --expect synthetic-square-chains.csv

t 'EarlyComputerIndustry-067, with meta file: floating stacks of rental ranges with no legend, one column (GE) standing on the baseline among them; every segment written min,max with the name printed inside it, a two-line name over the boundary of two segments given to the lower' \
  --pdf EarlyComputerIndustry-067.pdf \
  --expect EarlyComputerIndustry-067.csv \
  --meta EarlyComputerIndustry-067.meta.csv

t 'evolution-debian-linux-software-net-005, with meta file: six matplotlib scatter plots, one an inset in the corner of another with its own legend (naming the inset, not the plot round it); markers converted to outlines (discs begun with a short spur, rings and triangle edges as filled bands, the squares drawn over them hiding no text); a dotted rule of 130 dots down the margin beside two plots no points; guide lines over the markers not reported' \
  --pdf evolution-debian-linux-software-net-005.pdf \
  --expect evolution-debian-linux-software-net-005.csv \
  --meta evolution-debian-linux-software-net-005.meta.csv

t 'icsme22-007, with meta file: ggplot2 on grey panels; a single violin with an inner box (whiskers of no length) and an outlier, its one category named by the title centred under it, the subfigure caption below no category; horizontal stacked bars in rows numbered 1 to 8 up a numeric y axis, named by the legend above' \
  --pdf icsme22-007.pdf \
  --expect icsme22-007.csv \
  --meta icsme22-007.meta.csv

t 'Maj-Petr_PhD-135, with meta file: a matplotlib ridgeline turned on its side, eight densities each left of an upright baseline at its year (slanted year labels), the coefficient up the y axis; each corner x written year,height; the zero and reference lines across the plot not reported; the square before the caption no legend key' \
  --pdf Maj-Petr_PhD-135.pdf \
  --expect Maj-Petr_PhD-135.csv \
  --meta Maj-Petr_PhD-135.meta.csv

t 'logpaper5Rediscoveries-008, with meta file: two Excel line charts through PScript5, each three lines named by a boxed legend: solid strokes, dashes drawn as filled pieces turned along the curve (steep ones 2.7 x 1.06 pt), dotted lines of small rectangles and rhombi chained through their middles' \
  --pdf logpaper5Rediscoveries-008.pdf \
  --expect logpaper5Rediscoveries-008.csv \
  --meta logpaper5Rediscoveries-008.meta.csv

t 'Memory_systems_cacheDRAMdisk-788, with meta file: a category line chart of squares on a dashed line and diamonds on a solid one, the 8KB square drawn over its own dashes (hiding no text), the legend line sample a dash, the key and a short dash; two histogram line plots, a dashed upright average line whose lowest dash stands on the axis no bar' \
  --pdf Memory_systems_cacheDRAMdisk-788.pdf \
  --expect Memory_systems_cacheDRAMdisk-788.csv \
  --meta Memory_systems_cacheDRAMdisk-788.meta.csv

t 'Modern_Directional_Statistics-054, with meta file: four Mathematica contour plots drawn mostly as JPEG 2000 tiles with a few vector pieces: each plot warned of as covered by pictures' \
  --pdf Modern_Directional_Statistics-054.pdf \
  --expect Modern_Directional_Statistics-054.csv \
  --meta Modern_Directional_Statistics-054.meta.csv

t 'paper2-011, with meta file: a matplotlib plot of eight curves named by a legend in a white rounded box (the box no bar), the last name, its arrow and infinity drawn as glyph forms, read as r → ∞ (as r before the glyph forms were read)' \
  --pdf paper2-011.pdf \
  --expect paper2-011.csv \
  --meta paper2-011.meta.csv

t 'phd-thesis-055, with meta file: a ggplot2 facet grid of 11 rows by 4 columns under a dendrogram, column strips tall with turned names, row strips wide; free x scales, three columns of one category each named by turned labels under the bottom row; bars written with x_top_coord and y_right_coord' \
  --pdf phd-thesis-055.pdf \
  --expect phd-thesis-055.csv \
  --meta phd-thesis-055.meta.csv

t 'prob-book-232, with meta file: three histograms of open stroked bars (five segments, the last of no length) on a zero line above the x axis; each bin written min,max' \
  --pdf prob-book-232.pdf \
  --expect prob-book-232.csv \
  --meta prob-book-232.meta.csv

t 's10664-023-10339-2-027, with meta file: five ggplot2 bar charts of two categories named in outlined words (numbered #1 and #2, a letter stem among the ticks no category), the turned y title no minus sign for 0.75, two bars of tiny values still bars' \
  --pdf s10664-023-10339-2-027.pdf \
  --expect s10664-023-10339-2-027.csv \
  --meta s10664-023-10339-2-027.meta.csv

t 'SamplingDesign_and_Analysis-318, with meta file: an S-PLUS box plot of seven boxes of different widths, medians drawn as white bands (some at the box end), dashed whiskers through the boxes capped by brackets; a scatter of circles of different sizes; the end of proof square after the text no point' \
  --pdf SamplingDesign_and_Analysis-318.pdf \
  --expect SamplingDesign_and_Analysis-318.csv \
  --meta SamplingDesign_and_Analysis-318.meta.csv

t 'ssrn-282172-031, with meta file: two Excel line charts of years: solid, long-dashed and short-dashed series named by a legend under each, the dashed lines read from their dashes, the short dashes squares where the line runs level no markers; the y axis on the right' \
  --pdf ssrn-282172-031.pdf \
  --expect ssrn-282172-031.csv \
  --meta ssrn-282172-031.meta.csv

t 'Teaching-disciplined-softdev-009, with meta file: three STATISTICA plots of four means with 95 percent error bars joined by a line, each y axis read in two halves at a missing tick joined into one; caps drawn in two halves over dots that hide the short stems' \
  --pdf Teaching-disciplined-softdev-009.pdf \
  --expect Teaching-disciplined-softdev-009.csv \
  --meta Teaching-disciplined-softdev-009.meta.csv

t 'technology-and-development-exploration-data-031, with meta file: two ggplot2 arrow charts: each category an arrow from its first value to its last on a log x axis, written tail,head; names of three to five lines centred on their ticks; arrows named by colour from the line legend above' \
  --pdf technology-and-development-exploration-data-031.pdf \
  --expect technology-and-development-exploration-data-031.csv \
  --meta technology-and-development-exploration-data-031.meta.csv

t 'va_Pietri_Antoine-217, with meta file: four matplotlib scatter plots drawn as pictures (warned, not read); their legends and two reference lines are all that is drawn as shapes, so nothing is written' \
  --pdf va_Pietri_Antoine-217.pdf \
  --meta va_Pietri_Antoine-217.meta.csv \
  --stderr 'warning: page 1, a graph with no points: a picture covers 87% of its plot' \
  --stderr 'warning: page 1: graphs found, but no data points in them'

t 'vub-tr-soft-20-08-006, with meta file: two seaborn letter-value (boxen) plots: each stack of boxes halving in width written as box-q1, box-median, box-q3 and lv-8 to lv-2048 lower and upper ends; outliers as thin diamonds' \
  --pdf vub-tr-soft-20-08-006.pdf \
  --expect vub-tr-soft-20-08-006.csv \
  --meta vub-tr-soft-20-08-006.meta.csv

t 'yang2010-003, with meta file: a bar chart with error bars and a line drawn as one picture (warned, not read); only its legend is drawn as shapes, so nothing is written' \
  --pdf yang2010-003.pdf \
  --meta yang2010-003.meta.csv \
  --stderr 'warning: page 1, a graph with no points: a picture covers 88% of its plot' \
  --stderr 'warning: page 1: graphs found, but no data points in them'

t 'zheng-phd-129, with meta file: three stacked R panels sharing the bottom x axis of ten categories whose outlined names are unread (#1 to #10), open circles drawn as outlined rings no letters, stubby filled ticks on the axis line; panel titles inside the plots no categories' \
  --pdf zheng-phd-129.pdf \
  --expect zheng-phd-129.csv \
  --meta zheng-phd-129.meta.csv

t 'Mohamed_Rakha_PhD-101, with meta file: nine R bean plots of two halves (beanplot side both), no x scale: the names inside each frame, Classical and Realistic, over the grey and yellow halves, are its categories; each half outline written category,width; a line in each half (bean-line); the dotted line across at both categories; the axis description under the plot no category' \
  --pdf Mohamed_Rakha_PhD-101.pdf \
  --expect Mohamed_Rakha_PhD-101.csv \
  --meta Mohamed_Rakha_PhD-101.meta.csv

t 'LLMisBoxChocolatesNon-determinis-05, with meta file: five seaborn box plots, names slanted 25 degrees about their middles (the short APPS hanging lower), boxes standing on 0 with a cap at their foot (no bars), medians on 0 with caps at both whisker ends; outliers as thin diamonds' \
  --pdf LLMisBoxChocolatesNon-determinis-05.pdf \
  --expect LLMisBoxChocolatesNon-determinis-05.csv \
  --meta LLMisBoxChocolatesNon-determinis-05.meta.csv

t 'rsif.2022.0570-006, with meta file: a heat-map scatter, a time series and two line graphs, every plot a picture inside vector axes: warned of, nothing written' \
  --pdf rsif.2022.0570-006.pdf \
  --meta rsif.2022.0570-006.meta.csv \
  --stderr 'warning: page 1, a graph with no points: a picture covers 100% of its plot' \
  --stderr 'warning: page 1: graphs found, but no data points in them'

t 'fuzzing-effectiveness-004, with meta file: an R lattice of 32 line panels named by strips (x_top_coord) on a log time axis, one graph whatever the y range of each panel; two ggplot2 violins with inner boxes, each with one category named only by the title centred under it (one 41 characters long), outliers' \
  --pdf fuzzing-effectiveness-004.pdf \
  --expect fuzzing-effectiveness-004.csv \
  --meta fuzzing-effectiveness-004.meta.csv

t 'Krueger_PhD-066, with meta file: seven ggplot2 violins drawn as white outlines with a median dot each, written box-min and box-max at their ends; dotted lines part them into three groups named under the names (activities, benefits, costs) in x_group' \
  --pdf Krueger_PhD-066.pdf \
  --expect Krueger_PhD-066.csv \
  --meta Krueger_PhD-066.meta.csv

t 'HasanHassan-PhDMarch2023-054, with meta file: three Excel line charts, refresh intervals turned a quarter under the x axes (no ticks), four lines each named by the numbers 6 5 4 3 in a boxed legend; a level line of eight corners at the top of plot c is data; the descriptions under the plots their titles' \
  --pdf HasanHassan-PhDMarch2023-054.pdf \
  --expect HasanHassan-PhDMarch2023-054.csv \
  --meta HasanHassan-PhDMarch2023-054.meta.csv

t 'variability-ibm-2006-002, with meta file: a JPEG heat map read against a colour key drawn as a picture whose stretches are labelled with ranges (value a,b or 3+), with the two trajectories A (black) and B (white, curves and lines) over it; a table beside it no graph' \
  --pdf variability-ibm-2006-002.pdf \
  --expect variability-ibm-2006-002.csv \
  --meta variability-ibm-2006-002.meta.csv

t 'C61-008, with meta file: nine ggplot2 theme_minimal plots of points joined by a line, no axis lines or ticks: the grid lines of each panel are its ticks and its corner; labels in a 1.75 pt font' \
  --pdf C61-008.pdf \
  --expect C61-008.csv \
  --meta C61-008.meta.csv

t 'diss_finalfinal-138, with meta file: two matplotlib plots of notched boxes, the median drawn across the notch only; in the left plot the notches run past the quartiles (hinges), and its boxes are no ridgelines' \
  --pdf diss_finalfinal-138.pdf \
  --expect diss_finalfinal-138.csv \
  --meta diss_finalfinal-138.meta.csv

t 'pdf-stress (ggplot-title-joined-de3c9fa27f81): ggplot2 bars of seven categories through cairo_pdf; the axis title Time (s) centred under the middle name Dog is the title, not its second line' \
  --pdf stress-ggplot-title-joined.pdf \
  --expect stress-ggplot-title-joined.csv \
  --meta stress-ggplot-title-joined.meta.csv

t 'pdf-stress (negative-bars-zero-5c238b0bc6d9): base R barplot with two bars below zero, the lowest reaching the foot of the plot; each read at its bottom end, not at 0' \
  --pdf stress-negative-bars.pdf \
  --expect stress-negative-bars.csv \
  --meta stress-negative-bars.meta.csv

t 'pdf-stress (grid-panel-scale-bc2e315b758b): a matplotlib 2x2 grid of scatter plots; the x tick at the left end of the top left panel carries its y axis line below the plot, and that panel keeps its own y scale (no framed panel paired with the y axis of the panel to its right)' \
  --pdf stress-grid-panel-scale.pdf \
  --expect stress-grid-panel-scale.csv \
  --meta stress-grid-panel-scale.meta.csv

t 'pdf-stress (annotate-arrows-f1697a90122f): seven matplotlib annotate arrows on a category y axis, shafts drawn as straight curves and heads filled and stroked with round joins; an arrow chart written tail,head, each head at the point the stroke reaches' \
  --pdf stress-annotate-arrows.pdf \
  --expect stress-annotate-arrows.csv \
  --meta stress-annotate-arrows.meta.csv

t 'pdf-stress (stacked-area-mpl-a36e909a5038): a matplotlib stackplot of three series at seven years, the bands sharing their edges; one point per top vertex with y_base' \
  --pdf stress-stacked-area-mpl.pdf \
  --expect stress-stacked-area-mpl.csv \
  --meta stress-stacked-area-mpl.meta.csv

t 'pdf-stress (stacked-area-octave-e8716aac8668): an Octave area chart of two series at seven places through the qt toolkit; one point per top vertex with y_base' \
  --pdf stress-stacked-area-octave.pdf \
  --expect stress-stacked-area-octave.csv \
  --meta stress-stacked-area-octave.meta.csv

t 'pdf-stress (seaborn-violin-396006cfc931): seven seaborn 0.13 violins with inner boxes, the violins polygons of straight edges (some narrower than their boxes) and the medians white lines narrower than the boxes; five box points each' \
  --pdf stress-seaborn-violin.pdf \
  --expect stress-seaborn-violin.csv \
  --meta stress-seaborn-violin.meta.csv

t 'pdf-stress (hbar-ticks-as-bars-82d907f64160): ggplot2 horizontal bars of seven categories through cairo_pdf; the ticks of the category axis, stroked lines as long as ticks, are no bars' \
  --pdf stress-hbar-ticks.pdf \
  --expect stress-hbar-ticks.csv \
  --meta stress-hbar-ticks.meta.csv

t 'pdf-stress (one-box-966e9c5ccca6): a matplotlib box plot of one category; the lone box on the one tick gives its five points' \
  --pdf stress-one-box.pdf \
  --expect stress-one-box.csv \
  --meta stress-one-box.meta.csv

t 'pdf-stress (one-bar-134656f72cc6): a matplotlib bar chart of one category, the tick of 0 carrying the x axis line left of the y axis; the bar read, the white plot background no bar' \
  --pdf stress-one-bar.pdf \
  --expect stress-one-bar.csv \
  --meta stress-one-bar.meta.csv

t 'pdf-stress (flat-lines-7f82b6fce9ca): three matplotlib lines of constant values through seven points each, named by a legend; level lines sampled at the same places are data, not grid lines' \
  --pdf stress-flat-lines.pdf \
  --expect stress-flat-lines.csv \
  --meta stress-flat-lines.meta.csv

t 'pdf-stress (bundle 2026-12-15, 931e5c4609e7) (--errbars): ggplot2 error bars of three points, caps 0.9 of the spacing wide; the first bar shorter than its dot, its two caps 0.8 pt apart, is the y range of that point, not an x range' \
  --pdf stress-ggplot-wide-caps.pdf \
  --expect stress-ggplot-wide-caps.csv \
  --meta stress-ggplot-wide-caps.meta.csv \
  -- --errbars

t 'pdf-stress (bundle 2026-12-15, c947a69e6ca5): an Octave bar chart of one category through gnuplot; the white plot background, its corners 0.1 pt off those of the frame, is no bar' \
  --pdf stress-octave-one-bar.pdf \
  --expect stress-octave-one-bar.csv \
  --meta stress-octave-one-bar.meta.csv

t 'pdf-stress (bundle 2026-12-15, b6a0eb3501f6): a ggplot2 4.0 box plot of one category through cairo_pdf; the axis title 0.55 of a size under the lone name is no second line of it, and the box, 0.63 of the plot wide on the one tick, gives its five points' \
  --pdf stress-ggplot-one-box.pdf \
  --expect stress-ggplot-one-box.csv \
  --meta stress-ggplot-one-box.meta.csv

t 'pdf-stress (bundle 2026-12-15, 0b4bda53522d): seaborn 0.13 letter-value plots of three categories, each narrower level drawn as two boxes under and over the wider one; box points and lv-8, lv-16 ends, the outliers points' \
  --pdf stress-seaborn-boxen.pdf \
  --expect stress-seaborn-boxen.csv \
  --meta stress-seaborn-boxen.meta.csv

t 'pdf-stress (bundle 2026-12-15, 32638aae217e): a base R image() heat map of 3 x 3 cells through cairo_pdf, each cell clipped to itself; nine tiles, no bars' \
  --pdf stress-baser-heat-clips.pdf \
  --expect stress-baser-heat-clips.csv \
  --meta stress-baser-heat-clips.meta.csv

t 'pdf-stress (bundle 2026-12-15, ea5a2e23ea0f): an Octave line with markers through the qt toolkit, its circles drawn as filled decagons; filled-circle points' \
  --pdf stress-octave-decagons.pdf \
  --expect stress-octave-decagons.csv \
  --meta stress-octave-decagons.meta.csv

t 'pdf-stress (bundle 2026-12-15, 1e83bc6dc7dd): a ggplot2 notched box plot of one category, the notched outline starting at the upper left corner; five box points' \
  --pdf stress-ggplot-one-notched.pdf \
  --expect stress-ggplot-one-notched.csv \
  --meta stress-ggplot-one-notched.meta.csv

t 'pdf-stress (bundle 2026-12-15, e504017ba97c): a seaborn 0.13 violin of one category with its inner box of two strokes and a white median; five box points' \
  --pdf stress-seaborn-one-violin.pdf \
  --expect stress-seaborn-one-violin.csv \
  --meta stress-seaborn-one-violin.meta.csv

t 'pdf-stress (bundle 2026-12-15, d409beafe707): a matplotlib violin of one category with a box plot over it; the box gives five points, the outline round it no band' \
  --pdf stress-mpl-one-violin.pdf \
  --expect stress-mpl-one-violin.csv \
  --meta stress-mpl-one-violin.meta.csv

t 'pdf-stress (bundle 2026-12-15, c085315c2adf): a matplotlib violin of one category drawn as an outline alone; box-min and box-max at its ends' \
  --pdf stress-mpl-violin-outline.pdf \
  --expect stress-mpl-violin-outline.csv \
  --meta stress-mpl-violin-outline.meta.csv

t 'pdf-stress (bundle 2026-12-15 redrawn, 787c29bea4c8): an Excel horizontal bar chart of seven categories printed by LibreOffice 24.2; the x axis line, a stroke 0.74 pt thick across the plot, is no bar' \
  --pdf stress-excel-hbar-axis.pdf \
  --expect stress-excel-hbar-axis.csv \
  --meta stress-excel-hbar-axis.meta.csv

t 'pdf-stress (bundle 2026-12-15 seed 2, a7540437e368): base R arrows() of three categories, each head an open V of two strokes; an arrow chart written tail,head' \
  --pdf stress-baser-open-arrows.pdf \
  --expect stress-baser-open-arrows.csv \
  --meta stress-baser-open-arrows.meta.csv

t 'pdf-stress (bundle 2026-12-15 seed 2, 5763139c15a4): a base R box plot of one category, its name 2.5 font sizes under the box; five box points and the outlier' \
  --pdf stress-baser-one-box.pdf \
  --expect stress-baser-one-box.csv \
  --meta stress-baser-one-box.meta.csv

t 'pdf-stress (bundle 2026-12-15 seed 2, 303edd45e93f): a base R horizontal bar of one category filling the plot height, its name beside the one level tick, the x axis title on a farther row' \
  --pdf stress-baser-one-hbar.pdf \
  --expect stress-baser-one-hbar.csv \
  --meta stress-baser-one-hbar.meta.csv

t 'pdf-stress (bundle 2026-12-15 seed 2, 752f198a6fff): a matplotlib bar of one category through SVG and wkhtmltopdf; the name under its tick, the axis title read as two words on the row below' \
  --pdf stress-mpl-svg-one-bar.pdf \
  --expect stress-mpl-svg-one-bar.csv \
  --meta stress-mpl-svg-one-bar.meta.csv

t 'pdf-stress (bundle 2026-12-15 seed 2, ccd7235919f9) (--errbars): Octave error bars through the qt toolkit, each marker stroked as a ring, then its bar, then filled; one filled circle per point with y_low and y_high' \
  --pdf stress-octave-ring-fill.pdf \
  --expect stress-octave-ring-fill.csv \
  --meta stress-octave-ring-fill.meta.csv \
  -- --errbars

t 'pdf-stress (bundle 2026-12-15 seed 2, 2d72549bc375): a matplotlib step line of three values (where post) through SVG and rsvg-convert, four alternating level and upright pieces; three line points' \
  --pdf stress-mpl-short-step.pdf \
  --expect stress-mpl-short-step.csv \
  --meta stress-mpl-short-step.meta.csv

t 'pdf-stress (bundle 2026-12-15 seed 2, ac85e26876a5): three ggplot2 violin outlines each holding a box plot; five box points each, not the violin ends' \
  --pdf stress-ggplot-violin-boxes.pdf \
  --expect stress-ggplot-violin-boxes.csv \
  --meta stress-ggplot-violin-boxes.meta.csv

t 'pdf-stress (bundle 2026-12-15 seed 2, 8c0cded1ae33): a seaborn 0.13 letter-value plot of one category in the first cell of a 3 by 3 grid; box points and lv ends' \
  --pdf stress-seaborn-one-boxen.pdf \
  --expect stress-seaborn-one-boxen.csv \
  --meta stress-seaborn-one-boxen.meta.csv

t 'pdf-stress (bundle 2026-12-15 seed 2, 578cabdf8a20): a seaborn 0.13 letter-value plot of one category named 2013 under its tick; the name is the number, the title under it no name' \
  --pdf stress-seaborn-boxen-year.pdf \
  --expect stress-seaborn-boxen-year.csv \
  --meta stress-seaborn-boxen-year.meta.csv

t 'pdf-stress (bundle 2026-12-15 seed 2, ac1a6fe42488): seaborn 0.13 letter-value plots of three categories with grid lines and no frame; the outer boxes run past the box made by the outer category places' \
  --pdf stress-seaborn-boxen-grid.pdf \
  --expect stress-seaborn-boxen-grid.csv \
  --meta stress-seaborn-boxen-grid.meta.csv

t 'pdf-stress (metapost/mps, redrawn here): a MetaPost graph.mp scatter plot of seven points marked with TeX bullet glyphs (CMSY), each centred on its point; markers set as text at the middle of their box' \
  --pdf stress-metapost-bullets.pdf \
  --expect stress-metapost-bullets.csv \
  --meta stress-metapost-bullets.meta.csv

t '2604.20779v1-027, with meta file: a seaborn bar chart whose four names are turned 30 degrees about their middles (their ends uneven, the short Other higher), with value labels; a stacked area chart of three bands on a date axis (2026-02-15 ... written with minus signs) clipped to the plot, two purple lines over it read on the purple right scale (0 to 100 percent on both sides), the areas on the left' \
  --pdf 2604.20779v1-027.pdf \
  --expect 2604.20779v1-027.csv \
  --meta 2604.20779v1-027.meta.csv

t 'Flexible-learning-002, with meta file: two ggplot panels whose transparency was flattened into 9000 slivers and seven pictures (range bars, dots and translucent circles over shaded bands); the axes are read (0 and 500 under panel A shown again by a picture over them), no points, a warning for each' \
  --pdf Flexible-learning-002.pdf \
  --meta Flexible-learning-002.meta.csv \
  --stderr 'warning: page 1, a graph with no points: its plot is a drawing whose transparency was flattened into' \
  --stderr 'warning: page 1: graphs found, but no data points in them'

t 'diss_finalfinal-067, with meta file: four bar charts of 20 quarters, x labels Q1 14 ... Q1 18 read as dates (the top right panel shows only 14 ... 18, the rest hidden by the panel below); bars hatched over a ground colour named by a framed legend of patches 27 pt wide; the right panels y titles CWE-664 and N/A nearer the left panels' \
  --pdf diss_finalfinal-067.pdf \
  --expect diss_finalfinal-067.csv \
  --meta diss_finalfinal-067.meta.csv

t 'dpqv-049, with meta file: 36 base R density plots in six rows of six, each with its own scales, density beside each and its own x description under it; one lattice graph, each description in x_top_coord; three uniform densities drawn as level curves are read' \
  --pdf dpqv-049.pdf \
  --expect dpqv-049.csv \
  --meta dpqv-049.meta.csv

t '460-314, with meta file: a line with its 95 percent credible band, the band outline smoothed (3 curves among 178 edges, the two edges at different x positions), read across at every corner; the table of MCMC panels below has no y references and is not read' \
  --pdf 460-314.pdf \
  --expect 460-314.csv \
  --meta 460-314.meta.csv

t '460-022, with meta file: heat map of 836 cells, runs of like cells in a column drawn as one rectangle cut into tiles; the stepped colour legend of nine rectangles values each tile at its step middle' \
  --pdf 460-022.pdf \
  --expect 460-022.csv \
  --meta 460-022.meta.csv

t 'pdf-stress (bundle 2026-12-15 seed 3, c0dddf66fc59): ggplot2 horizontal bars through svglite, three categories, each bar 90 percent of its row thick (over a quarter of the plot); three bars' \
  --pdf stress-ggplot-svglite-hbar.pdf \
  --expect stress-ggplot-svglite-hbar.csv \
  --meta stress-ggplot-svglite-hbar.meta.csv

t 'pdf-stress (bundle 2026-12-15 seed 3, f14fe5c0ec9e): a base R image() heat map of 3 by 3 cells through cairo_pdf, one pixel a cell; nine tiles' \
  --pdf stress-baser-heat-pixels.pdf \
  --expect stress-baser-heat-pixels.csv \
  --meta stress-baser-heat-pixels.meta.csv

t 'pdf-stress (bundle 2026-12-15 seed 3, 80a6c49b7f2f): a pgfplots histogram of three bins, each over a quarter of the plot wide, edge to edge; three bars' \
  --pdf stress-pgfplots-wide-bins.pdf \
  --expect stress-pgfplots-wide-bins.csv \
  --meta stress-pgfplots-wide-bins.meta.csv

t 'pdf-stress (bundle 2026-12-15 seed 3, 1b5bc16f8c65): a gnuplot bar of one category through SVG, its tick and the mirror tick one path of two pieces; the name under the tick' \
  --pdf stress-gnuplot-svg-one-bar.pdf \
  --expect stress-gnuplot-svg-one-bar.csv \
  --meta stress-gnuplot-svg-one-bar.meta.csv

t 'pdf-stress (bundle 2026-12-15 seed 3, 91b42968a2b2): lattice bwplot boxes of three categories, each box a polygon of ten segments and its median a dot; five box points each, the dots no markers' \
  --pdf stress-lattice-bwplot.pdf \
  --expect stress-lattice-bwplot.csv \
  --meta stress-lattice-bwplot.meta.csv

t 'pdf-stress (bundle 2026-12-15 seed 3, b9fa46601116): a ggplot2 heat map of 25 columns whose names run together into two strings (AntBeeCat ...); cut at the capitals, 150 tiles named' \
  --pdf stress-ggplot-heat-runon.pdf \
  --expect stress-ggplot-heat-runon.csv \
  --meta stress-ggplot-heat-runon.meta.csv

t 'pdf-stress (bundle 2026-12-15 seed 3, c1f7db509401): a matplotlib band of three points through SVG and Inkscape, a hexagon of five drawn edges, its line through it; band points at each x' \
  --pdf stress-mpl-inkscape-band.pdf \
  --expect stress-mpl-inkscape-band.csv \
  --meta stress-mpl-inkscape-band.meta.csv

t 'pdf-stress (bundle 2026-12-15 seed 4, b9bd858f38df): a matplotlib band of three points through the pgf backend, its start given again twice at the end; band points at each x' \
  --pdf stress-mpl-pgf-band.pdf \
  --expect stress-mpl-pgf-band.csv \
  --meta stress-mpl-pgf-band.meta.csv

t 'pdf-stress (bundle 2026-12-15 seed 4, 650cc9906531): three matplotlib floating bars through pgf and lualatex, the lowest starting at 0.63 on a scale from 0 (read as standing); three ranges' \
  --pdf stress-mpl-pgf-floating.pdf \
  --expect stress-mpl-pgf-floating.csv \
  --meta stress-mpl-pgf-floating.meta.csv

t 'pdf-stress (bundle 2026-12-15 seed 4, 3dc5ac8fab7e): ggplot2 horizontal bars through SVG, the category names outlined, their thin strokes left of the plot no bars; three bars' \
  --pdf stress-ggplot-svg-hbar-outlined.pdf \
  --expect stress-ggplot-svg-hbar-outlined.csv \
  --meta stress-ggplot-svg-hbar-outlined.meta.csv

t 'pdf-stress (bundle 2026-12-15 seed 4, e9edae50b369): a grap scatter of one point drawn as a bullet character at the plot corner; one marker' \
  --pdf stress-grap-one-bullet.pdf \
  --expect stress-grap-one-bullet.csv \
  --meta stress-grap-one-bullet.meta.csv

t 'pdf-stress (bundle 2026-12-15 seed 4, 1897c3b50559): 25000 ggplot2 square markers of five series through svglite, crowded so that they touch; markers, not heat map tiles, read in seconds (was a timeout)' \
  --pdf stress-ggplot-dense-squares.pdf \
  --expect stress-ggplot-dense-squares.csv \
  --meta stress-ggplot-dense-squares.meta.csv

t 'stress-mpl-inline-label: pdf-stress (bundle 2026-12-15 seed 5, 86f82f45f443): a matplotlib line through Inkscape named by the word alpha just past its last point; that point is data, not a legend key, and the line is named alpha' \
  --pdf stress-mpl-inline-label.pdf \
  --expect stress-mpl-inline-label.csv \
  --meta stress-mpl-inline-label.meta.csv

t 'stress-mpl-crowded-years: pdf-stress (bundle 2026-12-15 seed 5, b7dbb40d9aa9): nine x labels 1990.00 ... 1992.00, each a text of its own, running into each other; kept apart, the x axis is read and the six markers at the axis limits get their years' \
  --pdf stress-mpl-crowded-years.pdf \
  --expect stress-mpl-crowded-years.csv \
  --meta stress-mpl-crowded-years.meta.csv

t 'stress-mpl-annotate-arrow: pdf-stress (bundle 2026-12-15 seed 5, 2b07bf6f1caa): a matplotlib annotation arrow, its shaft a curve, its head two black strokes; the head is no line, three points' \
  --pdf stress-mpl-annotate-arrow.pdf \
  --expect stress-mpl-annotate-arrow.csv \
  --meta stress-mpl-annotate-arrow.meta.csv

t 'stress-baser-tikz-plus-errbars: pdf-stress (bundle 2026-12-15 seed 5, ca92f7664465) (--errbars): base R plus markers on capped error bars through tikz, two graphs; plus markers with y_low and y_high, no OHLC days' \
  --pdf stress-baser-tikz-plus-errbars.pdf \
  --expect stress-baser-tikz-plus-errbars.csv \
  --meta stress-baser-tikz-plus-errbars.meta.csv \
  -- --errbars

t 'stress-gnuplot-cairolatex-joined-names: pdf-stress (bundle 2026-12-15 seed 5, d96c9f635a0d): 25 bar names run together in one LaTeX text, AntBeeCat ... Zebu, each word 0.5 pt left of its tick; cut at the capitals, a category axis of 25 names' \
  --pdf stress-gnuplot-cairolatex-joined-names.pdf \
  --expect stress-gnuplot-cairolatex-joined-names.csv \
  --meta stress-gnuplot-cairolatex-joined-names.meta.csv

t 'stress-gnuplot-ps-marker-halos: pdf-stress (bundle 2026-12-15 seed 6, 0925ca372d63): gnuplot PostScript error bars, each blue dot of 1.05 pt drawn over a white disc of 1.6 pt on its centre, with an inset; the white discs are halos, each point reported once' \
  --pdf stress-gnuplot-ps-marker-halos.pdf \
  --expect stress-gnuplot-ps-marker-halos.csv \
  --meta stress-gnuplot-ps-marker-halos.meta.csv \
  -- --errbars

t 'stress-mpl-centred-slanted-dates: pdf-stress (seed 6, 99b6a9d72b73, drawn here): matplotlib month labels Jan 2020 ... Nov 2020 turned 25 degrees and centred on their ticks, their ends half a step past them; paired by their middles, not each with the next month' \
  --pdf stress-mpl-centred-slanted-dates.pdf \
  --expect stress-mpl-centred-slanted-dates.csv \
  --meta stress-mpl-centred-slanted-dates.meta.csv

t 'stress-ggplot-svg-slanted-points: pdf-stress (bundle 2026-12-15 seed 6, dbc098367e39): ggplot2 through R svg, every glyph outlined, x labels 8.650 ... 8.750 turned 45 degrees; each decimal point a small diamond inside its word, read as the point, not as a marker' \
  --pdf stress-ggplot-svg-slanted-points.pdf \
  --expect stress-ggplot-svg-slanted-points.csv \
  --meta stress-ggplot-svg-slanted-points.meta.csv

t 'stress-reportlab-one-bar: pdf-stress (bundle 2026-12-15 seed 6, 1fc75b2d70f7): a reportlab bar chart of one bar, its name Ant between ticks at the x line ends, the y line run on below the corner by one of them; a category axis of one name' \
  --pdf stress-reportlab-one-bar.pdf \
  --expect stress-reportlab-one-bar.csv \
  --meta stress-reportlab-one-bar.meta.csv

t 'stress-pgfplots-cdot-labels: pdf-stress (bundle 2026-12-15 seed 6, da580a822ef5): pgfplots y labels 2 · 10 with a raised 1, the times sign a centred dot; read as 20, 30, 40 (--errbars)' \
  --pdf stress-pgfplots-cdot-labels.pdf \
  --expect stress-pgfplots-cdot-labels.csv \
  --meta stress-pgfplots-cdot-labels.meta.csv \
  -- --errbars

t 'stress-ggplot-svglite-one-box: pdf-stress (bundle 2026-12-16 seed 8, dc4e96dc5cb4): a ggplot2 box of one category through svglite, its y axis of two labels 5 and 10; the name Ant under the middle tick names the box' \
  --pdf stress-ggplot-svglite-one-box.pdf \
  --expect stress-ggplot-svglite-one-box.csv \
  --meta stress-ggplot-svglite-one-box.meta.csv

t 'stress-mpl-numbered-legend: pdf-stress (bundle 2026-12-16 seed 8, dbf8840a727e): matplotlib lines with markers, the legend 3, 2, 1 in the top right corner by the frame, each marker in the middle of its line sample; a legend, not a right y axis, its keys no data' \
  --pdf stress-mpl-numbered-legend.pdf \
  --expect stress-mpl-numbered-legend.csv \
  --meta stress-mpl-numbered-legend.meta.csv

t 'stress-mpl-pgf-cross-errbars: pdf-stress (bundle 2026-12-16 seed 8, e5f8b9d86f2d): matplotlib cross markers on error bars, the bars as long as their arms; crosses with a bar through them, not asterisks (--errbars)' \
  --pdf stress-mpl-pgf-cross-errbars.pdf \
  --expect stress-mpl-pgf-cross-errbars.csv \
  --meta stress-mpl-pgf-cross-errbars.meta.csv \
  -- --errbars

t 'stress-mpl-pgf-numbered-legend-out: pdf-stress (bundle 2026-12-16 seed 9, 0d8dd9ef2fd5): a matplotlib pgf legend outside on the right, its series named 1, 2, 3; each number two ems or less from its marker names it, not a point' \
  --pdf stress-mpl-pgf-numbered-legend-out.pdf \
  --expect stress-mpl-pgf-numbered-legend-out.csv \
  --meta stress-mpl-pgf-numbered-legend-out.meta.csv

t 'stress-base-r-five-series-errbars: pdf-stress (bundle 2026-12-16 seed 9, fede8b28941f): base R error bars of five series at one x, overlapping; each marker takes the bars of its own colour (--errbars)' \
  --pdf stress-base-r-five-series-errbars.pdf \
  --expect stress-base-r-five-series-errbars.csv \
  --meta stress-base-r-five-series-errbars.meta.csv \
  -- --errbars

t 'stress-seaborn-boxen-one-slanted: pdf-stress (bundle 2026-12-16 seed 10, 10f7eb63e8df): a seaborn letter-value plot of one category, its name Ant turned 25 degrees about its middle; the lone name centred on its tick by its middle, not its end, names the x axis' \
  --pdf stress-seaborn-boxen-one-slanted.pdf \
  --expect stress-seaborn-boxen-one-slanted.csv \
  --meta stress-seaborn-boxen-one-slanted.meta.csv

t 'apiace-jwe-2024-033, with meta file: a pgfplots bar chart of ten series in four groups, each value printed turned at its bar top, small ones in powers of ten (7·10^-2 written 0.07), the tallest reaching the plot top (its 92.02 kept); each legend key two little bars of its colour (filled, not letters of a word)' \
  --pdf apiace-jwe-2024-033.pdf \
  --expect apiace-jwe-2024-033.csv \
  --meta apiace-jwe-2024-033.meta.csv

t 'UCL_PhD_LusineTarkhanyan_2015-162, with meta file: an SPSS box plot of three categories, its ticks and whiskers stopping a line width or two short of the axis line and the boxes, the first box against the y axis; outliers as dots and asterisks (a plus and a cross off centre by 0.28 pt, one asterisk each); the caption over the plot (Figure 7), not the one under it heading three maps a), b), c), whose b) is no title' \
  --pdf UCL_PhD_LusineTarkhanyan_2015-162.pdf \
  --expect UCL_PhD_LusineTarkhanyan_2015-162.csv \
  --meta UCL_PhD_LusineTarkhanyan_2015-162.meta.csv

t 'Fine_grainedDataSetAndAnalysi-033, with meta file: three matplotlib line panels of translucent lines flattened into slivers of hundreds of blended colours (the left one, 2800 slivers, dropped with a warning; the other two still read as bands and circles), date labels slanted under each, the middle panel found (outline specks read as 1 no labels, unread words inside the plot no names); a horizontal bar chart whose outlined names are numbered' \
  --pdf Fine_grainedDataSetAndAnalysi-033.pdf \
  --expect Fine_grainedDataSetAndAnalysi-033.csv \
  --meta Fine_grainedDataSetAndAnalysi-033.meta.csv

t 'tsai2013-002, with meta file: a line chart of four series with filled and white markers on solid, dotted, dashed and dash-dot lines, the dotted lines drawn as dots 0.04 pt wide (no markers); legend names the series; an inset with outlined labels (1x10^3) not read, its points among the main plot' \
  --pdf tsai2013-002.pdf \
  --expect tsai2013-002.csv \
  --meta tsai2013-002.meta.csv

t 'stress-ggplot-log-bar-on-one, with meta file: pdf-stress (bundle 2026-12-16 seed 11, e1cf193c7616): a ggplot2 bar of one category on a log y axis, standing on the line of value 1 (10^0), read 633' \
  --pdf stress-ggplot-log-bar-on-one.pdf \
  --expect stress-ggplot-log-bar-on-one.csv \
  --meta stress-ggplot-log-bar-on-one.meta.csv

t 'stress-svg-numbered-legend-dots, with meta file: pdf-stress (bundle 2026-12-16 seed 11, e1d8a896c31c): a scatter plot whose legend names three dots 16 pt across 3, 2, 1, counting down the column; keys as big as their 16 pt labels, the names not tick labels' \
  --pdf stress-svg-numbered-legend-dots.pdf \
  --expect stress-svg-numbered-legend-dots.csv \
  --meta stress-svg-numbered-legend-dots.meta.csv

t 'stress-mpl-long-slanted-names, with meta file: pdf-stress (seed 11, 60cecee87129): matplotlib bars whose names of 41 characters are turned 45 degrees (turned names up to 80 characters are category names)' \
  --pdf stress-mpl-long-slanted-names.pdf \
  --expect stress-mpl-long-slanted-names.csv \
  --meta stress-mpl-long-slanted-names.meta.csv

t 'stress-pgfplots-log-hbars, with meta file: pdf-stress (seed 11, 84e7805b1d8d): pgfplots horizontal bars on a log x axis, drawn from 1, two of them going left of it' \
  --pdf stress-pgfplots-log-hbars.pdf \
  --expect stress-pgfplots-log-hbars.csv \
  --meta stress-pgfplots-log-hbars.meta.csv

t 'stress-mpl-turned-names-25, with meta file: pdf-stress (seed 11, 62fbfcb22d7c): matplotlib bars of 25 categories whose short names are turned 90 degrees; no line of text turned, so the page is not read turned' \
  --pdf stress-mpl-turned-names-25.pdf \
  --expect stress-mpl-turned-names-25.csv \
  --meta stress-mpl-turned-names-25.meta.csv

t 'stress-reportlab-two-x-labels, with meta file: pdf-stress (seed 11, c4440a9efcd0): a reportlab scatter plot with no ticks, two x labels 5 and 10 under the frame, read once the y axis of its labels is found' \
  --pdf stress-reportlab-two-x-labels.pdf \
  --expect stress-reportlab-two-x-labels.csv \
  --meta stress-reportlab-two-x-labels.meta.csv

t 'stress-pgfplots-ligature-names, with meta file: pdf-stress (seed 11, 55e5155da0cc): pgfplots bars with turned names set in a dvips bitmap (Type 3) font, the fi ligature at code 28 read as its letters' \
  --pdf stress-pgfplots-ligature-names.pdf \
  --expect stress-pgfplots-ligature-names.csv \
  --meta stress-pgfplots-ligature-names.meta.csv

t 'ARTEAGA_PhD-056, with meta file: three Vega-Lite stacked bar charts sharing one legend (Passed, Failed) under the middle chart, its swatches 23 pt under the plot below the slanted names; each segment count printed over its top on a white backing box (no note), the narrow first panel box no note' \
  --pdf ARTEAGA_PhD-056.pdf \
  --expect ARTEAGA_PhD-056.csv \
  --meta ARTEAGA_PhD-056.meta.csv

t 'dasilva2016-007: no graph, a ruled table of decimal-comma numbers (0,2946) is no graph and the line graph is a picture, no meta file' \
  --pdf dasilva2016-007.pdf \
  --meta - \
  --stderr 'No vector graphics found'

t 'ICSE24_Extrapolation-007, with meta file: three ggplot2 lattices, each one graph (outlined strips, shared scales: lattice step; figures 4 and 5 apart, a caption between them): five box plot panels, five rows of nine box plot panels (strips over the columns, the rows numbered), and five triangular heat maps of 33 white-edged cells (staircase grids half filled or more), each cell valued by its printed number after its stars; each map keeps its last column 3, which the y scale of the next map misfits' \
  --pdf ICSE24_Extrapolation-007.pdf \
  --expect ICSE24_Extrapolation-007.csv \
  --meta ICSE24_Extrapolation-007.meta.csv

t 'stress-reportlab-line-swatches, with meta file: pdf-stress (seed 12, a4437185a6e8): reportlab lines of three series named by a legend of square swatches inside the plot; the swatches are keys, the lines the data' \
  --pdf stress-reportlab-line-swatches.pdf \
  --expect stress-reportlab-line-swatches.csv \
  --meta stress-reportlab-line-swatches.meta.csv

t 'stress-mpl-wkhtml-no-tounicode, with meta file: pdf-stress (seed 12, 0a974017c9aa): matplotlib through wkhtmltopdf, its Inter subset with no ToUnicode map, no cmap and no glyph names; the glyphs drawn as their outlines and the tick labels read by shape' \
  --pdf stress-mpl-wkhtml-no-tounicode.pdf \
  --expect stress-mpl-wkhtml-no-tounicode.csv \
  --meta stress-mpl-wkhtml-no-tounicode.meta.csv

t 'stress-mpl-pgf-open-errbars, with meta file: pdf-stress (seed 12, 388b07253ecd): matplotlib pgf open circles filled black at alpha 0 and stroked (B): open circles in their stroke colour, two series named by the legend' \
  --pdf stress-mpl-pgf-open-errbars.pdf \
  --expect stress-mpl-pgf-open-errbars.csv \
  --meta stress-mpl-pgf-open-errbars.meta.csv

t 'stress-ggplot-column-strips, with meta file: pdf-stress (seed 13, 3c73b68ee051): ggplot2 facet_wrap of one column on fixed scales, an outlined strip over each panel (strips stacked in a column, not in a line): one graph, the strips in x_top_coord' \
  --pdf stress-ggplot-column-strips.pdf \
  --expect stress-ggplot-column-strips.csv \
  --meta stress-ggplot-column-strips.meta.csv

t 'stress-ggplot-white-strips, with meta file: pdf-stress (seed 13, 9962afe7b0c4): ggplot2 stacked areas in two panels on fixed scales under white strips outlined in black: one graph (ggplot2 3.4 stat_align padding left out: 7 places a band)' \
  --pdf stress-ggplot-white-strips.pdf \
  --expect stress-ggplot-white-strips.csv \
  --meta stress-ggplot-white-strips.meta.csv

t 'stress-ggplot-svg-unread-strips, with meta file: pdf-stress (seed 13, 2f61290195ef): ggplot2 through svg, a 3 x 3 grid on fixed scales whose strip names P1 ... P9 are glyph outlines not read: one graph, the strips numbered 1 ... 9 in reading order' \
  --pdf stress-ggplot-svg-unread-strips.pdf \
  --expect stress-ggplot-svg-unread-strips.csv \
  --meta stress-ggplot-svg-unread-strips.meta.csv

t 'Liyanage_PhD-075, with meta file: one ggplot lattice of three rows of six line graphs, strips over every panel naming the six programs, each panel its own y scale, each column one log x scale: one graph, the program in x_top_coord, each row named by its own y title in y_right_coord (Discovered BBs, f1 - f2, mean relative bias), the bottom row panels 5 pt wider; its lines named by the legend of seven tiny keys (0.87 pt) inside the last panel' \
  --pdf Liyanage_PhD-075.pdf \
  --expect Liyanage_PhD-075.csv \
  --meta Liyanage_PhD-075.meta.csv

t 'J3-009, with meta file: four R box plot panels in a 2 x 2 grid, each named Android, Eclipse, Apache, Overall over its top left corner (strips with no box), on one category axis and one y scale, each its own labels: one lattice, one graph, the names in x_top_coord; the FD boxes of constant data, drawn flat, are no lines named by the running text beside the lattice' \
  --pdf J3-009.pdf \
  --expect J3-009.csv \
  --meta J3-009.meta.csv

t 'stress-mpl-hbar-long-names, with meta file: pdf-stress (seed 14, 9a8250f2c416): matplotlib horizontal bars named "Configuration Ant with a rather long name" (41 characters, level): category labels up to 48 characters when they read as names' \
  --pdf stress-mpl-hbar-long-names.pdf \
  --expect stress-mpl-hbar-long-names.csv \
  --meta stress-mpl-hbar-long-names.meta.csv

t 'stress-mpl-date-days, with meta file: pdf-stress (seed 14, 86ea5ee5c901): a matplotlib line on a date axis labelled Jan ... Apr 2020, drawn in days: read in days, each day written as a decimal year of twelfths (exact, where a straight line through the month labels was 0.0016 off)' \
  --pdf stress-mpl-date-days.pdf \
  --expect stress-mpl-date-days.csv \
  --meta stress-mpl-date-days.meta.csv

t 'stress-mpl-one-hbar-background, with meta file: pdf-stress (seed 14, 37f63b4fab11): one matplotlib horizontal bar; the white axes background over the whole plot is no second bar' \
  --pdf stress-mpl-one-hbar-background.pdf \
  --expect stress-mpl-one-hbar-background.csv \
  --meta stress-mpl-one-hbar-background.meta.csv

t 'stress-seaborn-errbars-ticks, with meta file: pdf-stress (seed 14, 8cf5fc0d2388): two seaborn series with open markers and error bars at the same x, black x ticks under them: each marker takes the bars of its own colour (the ticks below the plot take no part)' \
  --pdf stress-seaborn-errbars-ticks.pdf \
  --expect stress-seaborn-errbars-ticks.csv \
  --meta stress-seaborn-errbars-ticks.meta.csv \
  -- --errbars

t 'stress-wkhtml-month-year, with meta file: pdf-stress (seed 14, f4d52c6f2d91): matplotlib SVG through wkhtmltopdf, its glyphs set one by one: "Jan" and "2020" a space apart joined into one date label (not categories "2020")' \
  --pdf stress-wkhtml-month-year.pdf \
  --expect stress-wkhtml-month-year.csv \
  --meta stress-wkhtml-month-year.meta.csv

t 'stress-seaborn-pdftocairo-type3, with meta file: pdf-stress (seed 14, f53a29eb9b63, pdftocairo output): a seaborn bar of one category after pdftocairo, whose Type 3 fonts map every glyph to U+FFFD: glyphs drawn from their procedures as outlines and read by shape (digits read, the name numbered #1), where nothing was read' \
  --pdf stress-seaborn-pdftocairo-type3.pdf \
  --expect stress-seaborn-pdftocairo-type3.csv \
  --meta stress-seaborn-pdftocairo-type3.meta.csv

t 'mpltest-boxplot-one, with meta file: mpl-tests (matplotlib test boxplot_masked): one matplotlib box plot, its box at 1 with only "1" under it and no scale to fit: the number names the one category (no graph was found)' \
  --pdf mpltest-boxplot-one.pdf \
  --expect mpltest-boxplot-one.csv \
  --meta mpltest-boxplot-one.meta.csv

t 'mpltest-bar-three, with meta file: mpl-tests (matplotlib test data_kwarg[bar]): three matplotlib bars of 4, 5 and 6 at width 0.8, each 27% of the plot wide on a number scale: a row of wide bars, evenly spaced, is read (no points were)' \
  --pdf mpltest-bar-three.pdf \
  --expect mpltest-bar-three.csv \
  --meta mpltest-bar-three.meta.csv

t 'mpltest-barh-three, with meta file: made like the mpl-tests case data_kwarg[bar], turned: three matplotlib horizontal bars of 4, 5 and 6 up a numeric y axis, each 27% of the plot thick: rows numbered up the scale are read (no points were)' \
  --pdf mpltest-barh-three.pdf \
  --expect mpltest-barh-three.csv \
  --meta mpltest-barh-three.meta.csv

t 'mpltest-two-point-line, with meta file: mpl-tests (matplotlib test tight_layout1): ax.plot([1, 2]) alone in its plot, a straight line of two corners: its two ends read (no points were)' \
  --pdf mpltest-two-point-line.pdf \
  --expect mpltest-two-point-line.csv \
  --meta mpltest-two-point-line.meta.csv

t 'mpltest-hist-log-outlines, with meta file: mpl-tests (matplotlib test hist_log): hist(fill=False, log=True), ten bar outlines whose feet, at 0, lie beyond the page, the outlines left open: the bars read (no points were)' \
  --pdf mpltest-hist-log-outlines.pdf \
  --expect mpltest-hist-log-outlines.csv \
  --meta mpltest-hist-log-outlines.meta.csv

t 'mpltest-line-and-dot, with meta file: mpl-tests (matplotlib test test_not_covering_scatter_transform): a line of 1000 points and one scatter point of its colour, the legend naming foo by a line sample and bar by a dot: the legend read first, the line is a series beside the marker (the line was lost)' \
  --pdf mpltest-line-and-dot.pdf \
  --expect mpltest-line-and-dot.csv \
  --meta mpltest-line-and-dot.meta.csv

t 'RAPL_in_Action_Experiences-022, with meta file: four dot plots two by two, each titled (a) t2.xlarge ... (d) c4.xlrage over its plot and described RAPL update # under it: once the common description is set aside, one lattice named by the titles read top down (the lower titles, between the rows, were the upper panels descriptions)' \
  --pdf RAPL_in_Action_Experiences-022.pdf \
  --expect RAPL_in_Action_Experiences-022.csv \
  --meta RAPL_in_Action_Experiences-022.meta.csv

t 'SciCompMATLAB-Octave-379, with meta file: eight MATLAB line graphs in four rows of two, each titled over its plot (Lax-Friedrichs CFL=0.8, phi_k = pi/10, t=1 ..., the subscript set lower) and described x under it: one lattice named by the titles' \
  --pdf SciCompMATLAB-Octave-379.pdf \
  --expect SciCompMATLAB-Octave-379.csv \
  --meta SciCompMATLAB-Octave-379.meta.csv

t 'EAST_2017_paper_4-006, with meta file: fifteen histograms in three rows of five (one row per project length), each titled The 1st month ...: bars drawn as open outlines read, not candlesticks (the 0.06 pt squares patching the lines joins no candle bodies nor markers); each row one lattice named by its titles, the titles of the row below no common description' \
  --pdf EAST_2017_paper_4-006.pdf \
  --expect EAST_2017_paper_4-006.csv \
  --meta EAST_2017_paper_4-006.meta.csv

t '0609184v2-002, with meta file: six scatter plots in two columns of three, a legend in the top plot of each column, its keys two markers joined by a line (one legend sample, not a data line): each column named by its own legend, read top down; the straight lines tagged 1/tau read as series' \
  --pdf 0609184v2-002.pdf \
  --expect 0609184v2-002.csv \
  --meta 0609184v2-002.meta.csv

t '0802.2306v1-003, with meta file: six gnuplot scatter plots each titled inside its top right corner; a piece of the frame between two ticks at the foot of two panels no lone error bar' \
  --pdf 0802.2306v1-003.pdf \
  --expect 0802.2306v1-003.csv \
  --meta 0802.2306v1-003.meta.csv

t 'stress-mpl-nan-gap, with meta file: pdf-stress (seed 15, 4d314a34e4fd): a matplotlib line broken by a missing value, its last two values a straight piece of two corners beyond the first part: a piece of that line (it was lost)' \
  --pdf stress-mpl-nan-gap.pdf \
  --expect stress-mpl-nan-gap.csv \
  --meta stress-mpl-nan-gap.meta.csv

t 'stress-seaborn-stack2-squeezed, with meta file: pdf-stress (seed 15, 6301677ee58e): two stacked seaborn panels on one x scale, the upper line of seven values at x 0 to 6 squeezed 0.76 pt wide against x of 2000: a line turning up and down is no grid line' \
  --pdf stress-seaborn-stack2-squeezed.pdf \
  --expect stress-seaborn-stack2-squeezed.csv \
  --meta stress-seaborn-stack2-squeezed.meta.csv

t 'stress-pgf-two-line-names, with meta file: pdf-stress (seed 15, 871e78722ae7, redrawn): pgfplots bar names of two lines, the second lines 1.5 pt apart side by side: each joined to its own name' \
  --pdf stress-pgf-two-line-names.pdf \
  --expect stress-pgf-two-line-names.csv \
  --meta stress-pgf-two-line-names.meta.csv

t 'stress-mpl-rot90-pdftocairo, with meta file: pdf-stress (seed 15, ad2f9736d84e): a matplotlib scatter on a page turned by /Rotate 90, through pdftocairo (the turn baked into the drawing): the former y title over the turned top labels is no page title, so the graph is read turned' \
  --pdf stress-mpl-rot90-pdftocairo.pdf \
  --expect stress-mpl-rot90-pdftocairo.csv \
  --meta stress-mpl-rot90-pdftocairo.meta.csv

t 'stress-wkhtml-hbar-word-names, with meta file: pdf-stress (seed 15, d56514736765): matplotlib SVG through wkhtmltopdf, hbar names of seven words set word by word: the words of a name joined (each name was read as name)' \
  --pdf stress-wkhtml-hbar-word-names.pdf \
  --expect stress-wkhtml-hbar-word-names.csv \
  --meta stress-wkhtml-hbar-word-names.meta.csv

t 'FSE20.EmpiricalLaw-004, with meta file: four ggplot facet_wrap lattices of 2, 2, 12 and 12 panels under strips, every panel its own y scale (the first two their own x too): each one graph, as the user asked (numeric tick labels, their ranges no matter); the 12-panel ones found as grids of 3, 6 and 3 and of 3 and 9, stacked one row gap apart; the two libxml2 panels told apart by their y descriptions' \
  --pdf FSE20.EmpiricalLaw-004.pdf \
  --expect FSE20.EmpiricalLaw-004.csv \
  --meta FSE20.EmpiricalLaw-004.meta.csv

t 'mpltest-power-offset, with meta file: made like the mpl-tests case autoscale_tiny_range, its third panel: a line from 1 to 1 + 1e-13 labelled -1.0 to 1.0, the axis note 1e-12+10e-1 a power and an offset in one text: value = label x 1e-12 + 1 (the note was a column of names)' \
  --pdf mpltest-power-offset.pdf \
  --expect mpltest-power-offset.csv \
  --meta mpltest-power-offset.meta.csv

t 'stress-mpl36-glyph-form-names, with meta file: pdf-stress (seed 16, 375cbdd41def): matplotlib 3.6.3 Type 3 bar names, the letters beyond its 256 codes (delta, mu, fi, ff) drawn as forms named F1-DejaVuSans-delta: each read as its letter and joined to the text it touches (the names were numbered)' \
  --pdf stress-mpl36-glyph-form-names.pdf \
  --expect stress-mpl36-glyph-form-names.csv \
  --meta stress-mpl36-glyph-form-names.meta.csv

t 'stress-base-r-no-ticks, with meta file: pdf-stress (seed 16, 00a61cb14ae1, redrawn): a base R scatter drawn with tcl 0, its axis lines bare, the x labels 20 pt under the line at 8 pt (R sets them by margin lines): the labels mark the places (no graph was found)' \
  --pdf stress-base-r-no-ticks.pdf \
  --expect stress-base-r-no-ticks.csv \
  --meta stress-base-r-no-ticks.meta.csv

t 'stress-base-r-font3, with meta file: pdf-stress (seed 16, 4c450e81b3ef, redrawn): a base R scatter with 3 pt text, its x labels 16.6 pt beyond the tick ends (5.5 font sizes; R sets them by margin lines): paired with their ticks (the x scale was unread)' \
  --pdf stress-base-r-font3.pdf \
  --expect stress-base-r-font3.csv \
  --meta stress-base-r-font3.meta.csv

t 'stress-ggplot-font3, with meta file: pdf-stress (seed 16, ea2cbfc5b7ad, redrawn): a ggplot2 cairo scatter with 3 pt text, its y labels set glyph by glyph with hinting moves of 0.111 em, [(7)-111(5)]: one number each (read 7 5 and taken for categories)' \
  --pdf stress-ggplot-font3.pdf \
  --expect stress-ggplot-font3.csv \
  --meta stress-ggplot-font3.meta.csv

t 'stress-ggplot-area-padding, with meta file: pdf-stress (seed 16, 77ed31ccaa6d, redrawn): two ggplot2 stacked areas (3.4, stat_align), a padding vertex 0.6% of a step before and after each x on the straight pieces, and an end of no thickness at each side: 7 places a band (read as 21)' \
  --pdf stress-ggplot-area-padding.pdf \
  --expect stress-ggplot-area-padding.csv \
  --meta stress-ggplot-area-padding.meta.csv

t 'stress-ggplot-month-names, with meta file: pdf-stress (seed 16, 8608486c40bc, redrawn): a ggplot2 date scatter labelled Jan Feb Mar Apr, no year: read as months from January, each month between its own ticks (one line through them put a point on the Mar tick at 1.98)' \
  --pdf stress-ggplot-month-names.pdf \
  --expect stress-ggplot-month-names.csv \
  --meta stress-ggplot-month-names.meta.csv

t_help
t_progress
t_producers
t_thresholds
t_habits
t_records
t_no_vectors
t_ruled_form
t_range_zero
t_output_options
t_json
t_layers
t_pdf_stress
t_types
t_model_checks
t_typeguard
t_margins
t_roles
t_scaled

summary
