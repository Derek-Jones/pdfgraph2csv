#!/usr/bin/env bash
#
# How many times each rule matches, and in which PDFs: pdfgraph2csv run on
# each PDF with PDFPOINTS_RULE_MATCHES set (pdfpoints/devtools/rule_matches.py
# says what a match is), then a summary (tests/rule_report.py).  The rules are
# those listed in pdfpoints/devtools/rules.tsv.
#
# Usage
#   tests/rule_counts.sh                  every PDF of tests/data
#   tests/rule_counts.sh PDF|DIR ...      these PDFs, and every PDF under these directories
#   tests/rule_counts.sh --dir DIR        the PDFs in this directory only: none of tests/data, none in
#                                         the directories under it (may be given again for another)
#   tests/rule_counts.sh -o DIR           write the results in DIR (default ./rule-counts)
#   tests/rule_counts.sh -j N             N PDFs at a time (default: half the processors)
#   tests/rule_counts.sh -t SECONDS       limit for one PDF (default 900; the pages read by then count)
#   tests/rule_counts.sh --effect [N]     then read up to N pages each rule matched on (default 5, in
#                                         different PDFs where possible) without the rule: does the
#                                         output change?
#   tests/rule_counts.sh --rules FILE     another list of rules, in the form of rules.tsv
#
# Results, in DIR
#   rules.tsv      a line per rule: matches, calls, pages and PDFs matched, an example, what it does
#   matches.tsv    a line per rule and page it matched on: rule, matches, page, PDF
#   unmatched.txt  the rules that matched nowhere (pdf-stress/match_rules.sh reads it)
#   effect.tsv     with --effect: rule, page, PDF, whether the output changed without the rule
#   failed.tsv     PDFs that could not be read to the end (exit status; 124: the time limit)
#
# A stopped run carries on when started again with the same DIR: a PDF read
# before, by the same version of the program, is not read again.

set -u
ROOT=$(cd "$(dirname "$0")/.." && pwd)
PYTHON=${PYTHON:-python3}
out=rule-counts
jobs=$(( ($(nproc 2>/dev/null || echo 2) + 1) / 2 ))
limit=900
effect=0
args=()
dirs=()
die() { echo "rule_counts.sh: $*" >&2; exit 2; }
while [ $# -gt 0 ]; do
    case $1 in
        -o|-j|-t|--rules|--dir) [ $# -gt 1 ] || die "$1 needs a value" ;;&
        -o) out=$2; shift ;;
        -j) jobs=$2; shift ;;
        --dir) [ -d "$2" ] || die "no directory $2"; dirs+=("$2"); shift ;;
        -t) limit=$2; shift ;;
        --rules) PDFPOINTS_RULE_LIST=$(realpath -- "$2") || exit 2; export PDFPOINTS_RULE_LIST; shift ;;
        --effect) effect=5; if [[ ${2:-} =~ ^[0-9]+$ ]]; then effect=$2; shift; fi ;;
        -h|--help) sed -n '3,/^$/s/^# \{0,1\}//p' "$0"; exit 0 ;;
        -*) die "unknown option $1 (see --help)" ;;
        *) args+=("$1") ;;
    esac
    shift
done
[[ $jobs =~ ^[1-9][0-9]*$ && $limit =~ ^[1-9][0-9]*$ ]] || die "-j and -t take whole numbers over 0"
[ $(( ${#args[@]} + ${#dirs[@]} )) -gt 0 ] || args=("$ROOT/tests/data")
for a in ${args[@]+"${args[@]}"}; do [ -e "$a" ] || die "no $a"; done
version=$("$PYTHON" -I "$ROOT/pdfgraph2csv.py" --version) || die "pdfgraph2csv.py does not run with $PYTHON"
mkdir -p "$out/counts" || exit 2
out=$(cd "$out" && pwd)
export ROOT PYTHON out limit

# DIR/pdfs.tsv: a name for each PDF's counts (made of the program's version,
# the list of rules, and the PDF's path, size and date), and its path
{ [ ${#args[@]} -eq 0 ] || find "${args[@]}" -type f -iname '*.pdf' -print0
  [ ${#dirs[@]} -eq 0 ] || find -L "${dirs[@]}" -maxdepth 1 -type f -iname '*.pdf' -print0; } |
    "$PYTHON" -I "$ROOT/tests/rule_report.py" names "$version" >"$out/pdfs.tsv" || exit 2
total=$(wc -l <"$out/pdfs.tsv")
[ "$total" -gt 0 ] || die "no PDFs found"
echo "$total PDFs, $jobs at a time; results in $out" >&2

one() {
    local name=$1 pdf=$2 tmp status
    [ -f "$out/counts/$name" ] && return 0
    tmp=$(mktemp -d "${TMPDIR:-/tmp}/rule-counts.XXXXXX") || return 0
    : >"$tmp/counts"
    PDFPOINTS_RULE_MATCHES="$tmp/counts" timeout "$limit" "$PYTHON" -I "$ROOT/pdfgraph2csv.py" "$pdf" \
        -o "$tmp/out.csv" >/dev/null 2>"$tmp/stderr"
    status=$?
    # (interrupted: read again next time)
    if [ "$status" -ne 130 ] && [ "$status" -ne 143 ]; then
        printf '0\t!\t%s\t0\t0\t0\n' "$status" >>"$tmp/counts"
        mv "$tmp/counts" "$out/counts/$name"
        [ "$status" -eq 0 ] || echo "  exit status $status: $pdf" >&2
    fi
    rm -rf "$tmp"
}
export -f one
# (progress: how many are done, every 30 seconds)
( while sleep 30 2>/dev/null && kill -0 $$ 2>/dev/null; do
      echo "  $("$PYTHON" -I "$ROOT/tests/rule_report.py" done "$out") of $total read" >&2
  done ) >/dev/null &
ticker=$!
trap 'kill $ticker $work 2>/dev/null' EXIT
trap 'exit 130' INT TERM
work=
xargs -0 -n 2 -P "$jobs" bash -c 'one "$1" "$2"' bash < <(tr '\t\n' '\0\0' <"$out/pdfs.tsv") &
work=$!
wait "$work"
work=
"$PYTHON" -I "$ROOT/tests/rule_report.py" report "$out" "$effect" "$jobs" "$limit"
