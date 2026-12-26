#!/usr/bin/env bash
#
# Which commit broke each failing case: the cases that fail now are run at
# the commits since BASE, each in a worktree of its own (git worktree, in a
# temporary directory: the working copy is not touched), bisecting each
# case's commits for the first at which it fails.  Work not yet committed
# counts as one more step after HEAD.
#
# Usage
#   tests/attribute.sh --since BASE [-k NAME]...  [-j N]
#
#   --since BASE   the last commit known good (a hash, a tag, HEAD~3, ...)
#   -k NAME        a case (as tests/run_tests.sh -k takes it: part of its
#                  name); repeatable; default: the cases that failed when the
#                  tests were last run (tests/.failed)
#   -j N           cases run at a time by each tests/run_tests.sh (default 1)
#
# A case missing at a commit (added later) counts as passing there.  The
# page and stage caches are shared with the working copy's (tests/.cache,
# tests/.stage-cache: keyed by code, so commits do not mix).  Prints, for
# each case, the first commit at which it fails ("work" for the work not
# yet committed), with that commit's subject.
#
# Committing each fix on its own, with a quick run of the cases it touches
# (tests/run_tests.sh --changed), keeps this short: a failure in the full
# run names its fix at once.

set -u
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(dirname "$HERE")
base=
jobs=1
names=()
while [ $# -gt 0 ]; do
    case $1 in
        --since) shift; base=$1 ;;
        -k) shift; names+=("$1") ;;
        -j) shift; jobs=$1 ;;
        -h|--help) sed -n '2,/^$/s/^# \{0,1\}//p' "$0"; exit 0 ;;
        *) echo "usage: $0 --since BASE [-k NAME]... [-j N]" >&2; exit 2 ;;
    esac
    shift
done
[ -n "$base" ] || { echo "$0: --since BASE is needed" >&2; exit 2; }
if [ ${#names[@]} -eq 0 ]; then
    [ -s "$HERE/.failed" ] || { echo "$0: no failed cases (tests/.failed) and no -k" >&2; exit 2; }
    mapfile -t names <"$HERE/.failed"
fi
cd "$ROOT" || exit 2
mapfile -t commits < <(git rev-list --reverse "$base..HEAD")
dirty=0
git diff --quiet HEAD -- . 2>/dev/null || dirty=1
steps=("${commits[@]}")
[ "$dirty" -eq 1 ] && steps+=(work)
if [ ${#steps[@]} -eq 0 ]; then
    echo "no commits since $base, and no work uncommitted"
    exit 0
fi
TMP=$(mktemp -d "${TMPDIR:-/tmp}/pdfgraph2csv-attribute.XXXXXX") || exit 2
cleanup() {
    for d in "$TMP"/wt-*; do
        [ -d "$d" ] && git worktree remove --force "$d" >/dev/null 2>&1
    done
    rm -rf "$TMP"
}
trap cleanup EXIT
export PDFPOINTS_PAGE_CACHE=${PDFPOINTS_PAGE_CACHE-$HERE/.cache}
export PDFPOINTS_STAGE_CACHE=${PDFPOINTS_STAGE_CACHE-$HERE/.stage-cache}

# tree STEP: the directory of STEP's code (a worktree made once; "work":
# the working copy itself)
tree() {
    if [ "$1" = work ]; then echo "$ROOT"; return; fi
    local d=$TMP/wt-$1
    [ -d "$d" ] || git worktree add --detach "$d" "$1" >/dev/null 2>&1
    echo "$d"
}

# passes STEP NAME: true when case NAME passes at STEP (or is not there)
passes() {
    local d out
    d=$(tree "$1")
    out=$(cd "$d" && TMPDIR=$TMP bash tests/run_tests.sh -j "$jobs" -k "$2" 2>&1 | tail -1)
    case $out in
        "no cases selected") return 0 ;;
        *", 0 failed"*) return 0 ;;
        *) return 1 ;;
    esac
}

subject() {
    if [ "$1" = work ]; then echo "(not committed)"; else git log -1 --format='%h %s' "$1" | cut -c1-100; fi
}

for name in "${names[@]}"; do
    # (bisect: steps[lo-1] passes - BASE - and steps[hi] fails)
    lo=0 hi=$((${#steps[@]} - 1))
    if passes "${steps[$hi]}" "$name"; then
        echo "passes now      $name"
        continue
    fi
    while [ "$lo" -lt "$hi" ]; do
        mid=$(( (lo + hi) / 2 ))
        if passes "${steps[$mid]}" "$name"; then lo=$((mid + 1)); else hi=$mid; fi
    done
    printf 'broken at %-7s %s\n      by %s\n' "${steps[$hi]:0:7}" "$name" "$(subject "${steps[$hi]}")"
done
