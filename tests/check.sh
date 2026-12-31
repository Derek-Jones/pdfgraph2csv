#!/usr/bin/env bash
#
# The checks of a change, in the order that costs least time.
#
#   tests/check.sh fix [SECONDS]   after each fix (a few minutes): the
#                                  linters, then the cases the uncommitted
#                                  change can touch, the best SECONDS of them
#                                  (default 240: run_tests.sh --budget).
#                                  Commit the fix when it passes, so that the
#                                  next one is told apart
#   tests/check.sh commit          before delivery, once: docs/THRESHOLDS.md
#                                  written, the linters and types, the
#                                  calls made on heavy PDFs (tests/ops.py)
#                                  against the last delivery, an old Python
#                                  when there is one, and the whole suite on
#                                  a copy, so that this directory may be
#                                  edited meanwhile.  Run again after a
#                                  failure, it runs only the cases that
#                                  failed and those the edits made since can
#                                  touch (by the case index)
#   tests/check.sh commit --all    the whole suite whatever ran before
#   tests/check.sh shift [N]       now and then, after a change to how axes are
#                                  found: every Nth test PDF (default 9) read
#                                  as it is, with its pages moved
#                                  (tests/check_shift.py) and 3% larger and
#                                  smaller (tests/check_enlarged.py); and
#                                  damaged pages read (tests/check_damaged.py);
#                                  all three need pikepdf
#
# "The last delivery" is $BASE (a commit), else the branch master.
# The copy, its caches and what passed are kept in $CHECK_DIR (default
# /tmp/pdfgraph2csv-check).

set -u
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(dirname "$HERE")
PYTHON=${PYTHON:-python3}
WORK=${CHECK_DIR:-/tmp/pdfgraph2csv-check}
cd "$ROOT" || exit 2
export GIT_OPTIONAL_LOCKS=0

step() { printf '== %s\n' "$*"; }

lint() {
    step "linters"
    if command -v ruff >/dev/null 2>&1; then ruff check -q . || return 1; fi
    "$PYTHON" tests/check_layers.py . && "$PYTHON" tests/check_cases.py
}

# tree: the id of this directory's files as they are (committed or not)
tree() {
    local index
    index=$(mktemp -u "${TMPDIR:-/tmp}/check-index.XXXXXX")
    cp "$(git rev-parse --git-path index)" "$index"
    GIT_INDEX_FILE=$index git add -A >/dev/null 2>&1
    GIT_INDEX_FILE=$index git rm -q --cached --ignore-unmatch tests/.times tests/fragile.txt >/dev/null 2>&1
    GIT_INDEX_FILE=$index git write-tree
    rm -f "$index"
}

case ${1:-} in
fix)
    lint || exit 1
    step "the cases this change can touch"
    tests/run_tests.sh --budget "${2:-240}"
    status=$?
    git checkout -q HEAD -- tests/.times
    exit $status
    ;;
shift)
    # (up to 3 MB: each is read twice)
    find tests/data -name '*.pdf' -size -3M | LC_ALL=C sort | awk -v n="${2:-9}" 'NR % n == 1 || n == 1' |
        xargs "$PYTHON" tests/check_shift.py
    moved=$?
    step "pages 3% larger and smaller"
    find tests/data -name '*.pdf' -size -200k | LC_ALL=C sort | awk -v n="${2:-9}" 'NR % n == 1 || n == 1' |
        xargs sh -c '"$0" tests/check_enlarged.py "$@" --by 1.03 0.97' "$PYTHON"
    scaled=$?
    # (small PDFs, a run a second; a spoiled number may ask for all memory)
    step "damaged pages"
    (ulimit -v 6000000; find tests/data -name '*.pdf' -size -60k | LC_ALL=C sort |
        xargs "$PYTHON" tests/check_damaged.py -n 200 --seed 1)
    damaged=$?
    exit $((moved || scaled || damaged))
    ;;
commit)
    all=0
    [ "${2:-}" = --all ] && all=1
    step "docs/THRESHOLDS.md"
    "$PYTHON" -m pdfpoints.thresholds --markdown >docs/THRESHOLDS.md || exit 1
    lint || exit 1
    if "$PYTHON" -m mypy --version >/dev/null 2>&1; then
        step "types"
        "$PYTHON" -m mypy --config-file mypy.ini pdfpoints || exit 1
        "$PYTHON" tests/check_fallbacks.py || exit 1
    fi
    step "units"
    "$PYTHON" tests/check_units.py || exit 1
    if "$PYTHON" -c 'import hypothesis' 2>/dev/null; then
        step "rules of small functions, on random input"
        "$PYTHON" tests/check_rules.py || exit 1
    fi
    # (redraw/ needs what pdfgraph2csv does not)
    if "$PYTHON" -c 'import matplotlib, pikepdf' 2>/dev/null; then
        step "redraw.py finds a pdf's output"
        "$PYTHON" tests/check_redraw.py pdfgraph2csv.py || exit 1
    fi
    # (the oldest Python here that has the libraries: OLD_PYTHON)
    if [ -n "${OLD_PYTHON:-}" ]; then
        step "$("$OLD_PYTHON" --version)"
        PYTHON=$OLD_PYTHON tests/run_tests.sh -k mpl-scale || exit 1
        git checkout -q HEAD -- tests/.times
    fi
    base=${BASE:-master}
    if git rev-parse -q --verify "$base^{commit}" >/dev/null; then
        step "calls made on heavy PDFs, against $base"
        "$PYTHON" tests/ops.py "$base" || exit 1
    fi

    now=$(tree)
    mkdir -p "$WORK"
    before=$(cat "$WORK/tree" 2>/dev/null)
    if [ "$now" = "$before" ] && [ ! -s "$WORK/failed" ]; then
        echo "these very files have passed the suite: nothing to run"
        exit 0
    fi
    # the copy: this directory's files, the caches of the last one
    snap=$WORK/copy
    rm -rf "$snap.new"
    mkdir -p "$snap.new/tests"
    git ls-files -co --exclude-standard -z | while IFS= read -r -d '' f; do [ -e "$f" ] && printf '%s\0' "$f"; done |
        tar --null -T - -cf - | tar -xf - -C "$snap.new"
    for c in .cache .stage-cache; do
        [ -d "$snap/tests/$c" ] && mv "$snap/tests/$c" "$snap.new/tests/$c"
    done
    rm -rf "$snap"
    mv "$snap.new" "$snap"
    echo "gitdir: $(git rev-parse --absolute-git-dir)" >"$snap/.git"
    flags=()
    if [ "$all" -eq 0 ] && [ -n "$before" ] && git cat-file -e "$before" 2>/dev/null; then
        # (the suite has run on $before: again only what failed there and
        # what the difference can touch)
        cp "$WORK/failed" "$snap/tests/.failed"
        flags=(--since "$before" --and-failed)
        step "the suite ran on tree ${before:0:9}: the cases that failed and those changed since"
    else
        # (recording the case index: no slower, 2085 s against 2134)
        flags=(--index)
        step "the whole suite"
    fi
    "$snap/tests/run_tests.sh" ${flags[@]+"${flags[@]}"} >"$WORK/log" 2>&1
    status=$?
    grep -E '^(FAIL|#)|cases:|^      ' "$WORK/log" | cut -c1-200
    if ! grep -q 'cases:' "$WORK/log"; then
        # (nothing selected: nothing the edits touch)
        grep -q 'no cases selected' "$WORK/log" || exit 1
        status=0
        : >"$snap/tests/.failed"
    fi
    # (one case needs more memory than a cloud sandbox gives, which stops
    # Python instead of raising MemoryError: no fault of the change)
    cp "$snap/tests/.failed" "$WORK/failed"
    if grep -q "couldn't allocate memory" "$WORK/log"; then
        grep -vE '^out-of-memory-two-pages:' "$snap/tests/.failed" >"$WORK/failed"
        echo "(not counted: the cases stopped by the sandbox's memory limit)"
        [ -s "$WORK/failed" ] || status=0
    fi
    echo "$now" >"$WORK/tree"
    [ -s "$WORK/failed" ] && "$PYTHON" tests/case_index.py broke "$WORK/failed" tests/fragile.txt
    [ -s "$snap/tests/.why-accepted" ] && tests/run_tests.sh --take-why "$snap"
    # (the times of cases not timed before: --budget goes by them)
    awk -F'\t' 'NR == FNR { known[$2] = 1; next } !($2 in known)' tests/.times "$snap/tests/.times" >"$WORK/times" &&
        cat "$WORK/times" >>tests/.times
    [ "${flags[0]}" = --index ] && cp "$snap/tests/.index.json" "$snap/tests/case-index.json.gz" tests/
    echo "(the whole report: $WORK/log)"
    exit $status
    ;;
*)
    sed -n '2,/^$/s/^# \{0,1\}//p' "$0"
    exit 2
    ;;
esac
