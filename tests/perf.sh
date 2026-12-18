#!/bin/sh
# perf.sh [DIR]: time the program on the timing PDFs (tests/perf_pdfs.py),
# made in DIR (default /tmp/pdfgraph2csv-perf) when missing.  For each:
# wall time, rows written, and the five slowest stages, steps or rules
# (PDFPOINTS_TIMES: pdfpoints/timing.py).  Not part of run_tests.sh: the
# times depend on the machine, so they are compared by eye between two
# versions of the code, on one machine.
set -e
here=$(cd "$(dirname "$0")" && pwd)
root=$(dirname "$here")
dir=${1:-/tmp/pdfgraph2csv-perf}
[ -f "$dir/scatter100k.pdf" ] || python3 "$here/perf_pdfs.py" "$dir"
out=$(mktemp -d)
for f in scatter100k squares100k panels50 line1m errbars5k; do
    extra=""
    [ "$f" = errbars5k ] && extra="--errbars"
    start=$(python3 -c 'import time; print(time.monotonic())')
    PDFPOINTS_TIMES=1 python3 -I "$root/pdfgraph2csv.py" $extra -o "$out/$f.csv" "$dir/$f.pdf" 2> "$out/$f.err" || true
    end=$(python3 -c 'import time; print(time.monotonic())')
    rows=$(grep -cv '^page,' "$out/$f.csv" 2>/dev/null || echo 0)
    printf '%-12s %7.1f s %8s rows\n' "$f" "$(echo "$end - $start" | bc)" "$rows"
    grep -E '^ +[0-9.]+ s ' "$out/$f.err" | head -5 | sed 's/^/      /'
done
rm -rf "$out"
