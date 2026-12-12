#!/usr/bin/env bash
#
# The role the steps give each drawn item (pdfpoints/devtools/roles.py): runs
# pdfgraph2csv on each PDF with PDFPOINTS_ROLES set, one role file per
# PDF, then summarises them (python3 -m pdfpoints.devtools.roles_report): items by role
# and level, items claimed for two roles, points written to the output on
# items firmly claimed as furniture, and items nothing claims.
#
# Usage
#   tests/roles.sh                      every PDF of tests/data
#   tests/roles.sh FILE.pdf ...         these PDFs (any directories)
#   tests/roles.sh -k rofpc             only tests/data PDFs whose name contains "rofpc"
#   tests/roles.sh -j 4                 four at a time (default 2)
#   tests/roles.sh -d DIR               keep the role files in DIR
#                                       (default: a new directory under /tmp)
#   tests/roles.sh -o FILE              write the summary to FILE (default: stdout)
#   tests/roles.sh -s DIR               summarise the role files already in DIR
#
# Each file is named after its PDF's path below the PDFs' common directory,
# its parts joined by "@" (as tests/margins.sh names them).  A PDF taking
# more than 15 minutes is left out.

set -u
cd "$(dirname "$0")/.." || exit 1
PYTHON=${PYTHON:-python3}
jobs=2
key=""
dir=""
out=""
summary_only=""
pdfs=()
while [ $# -gt 0 ]; do
    case "$1" in
        -j) jobs=$2; shift 2 ;;
        -k) key=$2; shift 2 ;;
        -d) dir=$2; shift 2 ;;
        -o) out=$2; shift 2 ;;
        -s) summary_only=$2; shift 2 ;;
        -h|--help) sed -n '2,21p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        -*) echo "usage: tests/roles.sh [-j N] [-k TEXT] [-d DIR] [-o FILE] [-s DIR] [FILE.pdf ...]" >&2; exit 2 ;;
        *) pdfs+=("$1"); shift ;;
    esac
done

summarise() {
    local files=("$1"/*.roles.csv)
    [ -e "${files[0]}" ] || { echo "error: no role files in $1" >&2; exit 1; }
    if [ -n "$out" ]; then
        "$PYTHON" -m pdfpoints.devtools.roles_report "${files[@]}" >"$out"
    else
        "$PYTHON" -m pdfpoints.devtools.roles_report "${files[@]}"
    fi
}

if [ -n "$summary_only" ]; then
    summarise "$summary_only"
    exit 0
fi
if [ ${#pdfs[@]} -eq 0 ]; then
    for f in tests/data/*.pdf; do
        case "$(basename "$f")" in *"$key"*) pdfs+=("$f") ;; esac
    done
fi
[ ${#pdfs[@]} -gt 0 ] || { echo "error: no PDFs" >&2; exit 1; }
[ -n "$dir" ] || dir=$(mktemp -d /tmp/roles.XXXXXX)
mkdir -p "$dir"
echo "roles of ${#pdfs[@]} PDFs in $dir" >&2

printf '%s\0' "${pdfs[@]}" | "$PYTHON" -I -c '
import os, sys
paths = [p for p in sys.stdin.buffer.read().decode().split("\0") if p]
dirs = [os.path.dirname(os.path.abspath(p)) for p in paths]
root = os.path.commonpath(dirs) if dirs else ""
for p in paths:
    rel = os.path.relpath(os.path.abspath(p), root)
    name = (rel[:-4] if rel.lower().endswith(".pdf") else rel).replace(os.sep, "@")
    print(name + "\t" + p)
' >"$dir/pdfs.tsv"

export PYTHON dir
tr '\t' '\n' <"$dir/pdfs.tsv" | xargs -d '\n' -n 2 -P "$jobs" sh -c '
    name=$1 f=$2
    rm -f "$dir/$name.roles.csv"
    PDFPOINTS_ROLES="$dir/$name.roles.csv" timeout 900 "$PYTHON" -I pdfgraph2csv.py "$f" -o "$dir/$name.csv" \
        >/dev/null 2>"$dir/$name.err" || echo "  $name: exit status $?" >&2
' sh
summarise "$dir"
