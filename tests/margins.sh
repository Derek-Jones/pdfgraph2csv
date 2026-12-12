#!/usr/bin/env bash
#
# How far each threshold can move before a decision it takes on a page
# flips, what it is compared with, and how both follow the pages'
# properties: runs pdfgraph2csv on each PDF with PDFPOINTS_MARGINS set (see
# pdfpoints/devtools/margins.py), one margins file per PDF, then summarises them
# (pdfpoints/devtools/margins_report.py): per threshold the range of factors no
# page's decisions flip within, its scaling with the pages' properties
# (coordinate resolution, drawing scale, line width, text, marker and tick
# sizes), thresholds used together, and - for copies of one PDF drawn by
# different routes - how the route moves them.
#
# Usage
#   tests/margins.sh                      every PDF of tests/data
#   tests/margins.sh FILE.pdf ...         these PDFs (any directories)
#   tests/margins.sh -k rofpc             only tests/data PDFs whose name contains "rofpc"
#   tests/margins.sh -j 4                 four at a time (default 2)
#   tests/margins.sh -d DIR               keep the margins files in DIR
#                                         (default: a new directory under /tmp)
#   tests/margins.sh -o FILE              write the summary to FILE (default: stdout)
#   tests/margins.sh -s DIR               summarise the margins files already in DIR
#   tests/margins.sh --verify             then search, per PDF, where the output itself
#                                         changes for the thresholds nearest to flipping
#                                         (NAME.verify.csv; with -s DIR: for the PDFs
#                                         recorded in DIR)
#   tests/margins.sh -n 6 --cap 2         --verify: six thresholds per PDF (default),
#                                         searched up to 2x and down to 1/2 (default)
#   tests/margins.sh --pairs 30           pairs shown in the summary (default 30)
#
# Each file is named after its PDF's path below the PDFs' common directory,
# its parts joined by "@" (_post@pdftocairo@a.pdf -> _post@pdftocairo@a):
# PDFs of the same name in different directories are copies of one source
# drawn by different routes, which the summary compares.  DIR/pdfs.tsv
# lists name and PDF; the summary's full tables go to DIR/tables/*.tsv.
# DIR/sizes.tsv holds, for PDFs with a .meta beside them (the scales suite
# of make-test-pdfs.sh), each page's sizes as drawn; the summary's route
# section compares copies by them.
# A PDF taking more than 15 minutes is left out.  Recording runs are
# several times slower than normal ones; --verify runs are normal runs,
# about ten per threshold.

set -u
cd "$(dirname "$0")/.." || exit 1
PYTHON=${PYTHON:-python3}
jobs=2
key=""
dir=""
out=""
summary_only=""
verify=0
vn=6
cap=2
pairs=30
pdfs=()
usage="usage: tests/margins.sh [-j N] [-k TEXT] [-d DIR] [-o FILE] [-s DIR] [--verify [-n N] [--cap F]] [--pairs N] [FILE.pdf ...]"
while [ $# -gt 0 ]; do
    case "$1" in
        -j) jobs=$2; shift 2 ;;
        -k) key=$2; shift 2 ;;
        -d) dir=$2; shift 2 ;;
        -o) out=$2; shift 2 ;;
        -s) summary_only=$2; shift 2 ;;
        -n) vn=$2; shift 2 ;;
        --cap) cap=$2; shift 2 ;;
        --verify) verify=1; shift ;;
        --pairs) pairs=$2; shift 2 ;;
        -h|--help) sed -n '2,40p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        -*) echo "$usage" >&2; exit 2 ;;
        *) pdfs+=("$1"); shift ;;
    esac
done

sizes() {
    # (DIR $1) $1/sizes.tsv: per page of each PDF in $1/pdfs.tsv with a .meta
    # beside it (the scales suite), the sizes as drawn, which the summary
    # compares copies by.  The .meta files come with the PDFs: read with -I.
    [ -f "$1/pdfs.tsv" ] || return 0
    "$PYTHON" -I -c '
import csv, os, sys
# sizes.tsv: per PDF of DIR/pdfs.tsv with a .meta beside it (the scales suite),
# per page the sizes as drawn, in points
keys = ["font_pt", "marker_pt", "line_pt", "axis_line_pt", "tick_pt", "plot_width_pt", "plot_height_pt",
        "scales_level", "ratio", "scales_property", "side", "threshold"]
def num(v):
    try:
        x = float(v.split()[0])
    except (ValueError, IndexError):
        return ""
    return repr(x) if x == x and abs(x) != float("inf") else ""
w = csv.writer(sys.stdout, delimiter="\t", lineterminator="\n")
w.writerow(["name", "page"] + keys)
for line in open(sys.argv[1], encoding="utf-8"):
    name, _, pdf = line.rstrip("\n").partition("\t")
    meta = pdf[:-4] + ".meta" if pdf.lower().endswith(".pdf") else ""
    if not meta or not os.path.isfile(meta):
        continue
    head, pages, cur = {}, {}, None
    with open(meta, encoding="utf-8", errors="replace") as f:
        for raw in f:
            s = raw.rstrip("\n")
            if s.startswith("[page ") and s.endswith("]"):
                try:
                    cur = pages.setdefault(int(s[6:-1]), {})
                except ValueError:
                    cur = None
                continue
            if not s or s[0] in " #\t" or ": " not in s:
                continue
            k, _, v = s.partition(": ")
            if k in keys or (k == "pages" and cur is None):
                (head if cur is None else cur)[k] = v.strip()
    try:
        n = int(head.get("pages", "0"))
    except ValueError:
        n = 0
    for p in sorted(set(pages) | set(range(1, n + 1))):
        d = dict(head)
        d.update(pages.get(p, {}))
        w.writerow([name, p] + [num(d.get(k, "")) if k not in ("scales_property", "side", "threshold")
                                else d.get(k, "").replace("\t", " ")[:80] for k in keys])
' "$1/pdfs.tsv" >"$1/sizes.tsv" || rm -f "$1/sizes.tsv"
}

summarise() {
    # (the margins files of directory $1)
    local files=("$1"/*.margins.csv)
    [ -e "${files[0]}" ] || { echo "error: no margins files in $1" >&2; exit 1; }
    if [ -n "$out" ]; then
        "$PYTHON" -m pdfpoints.devtools.margins_report --pairs "$pairs" --tsv "$1/tables" "${files[@]}" >"$out"
    else
        "$PYTHON" -m pdfpoints.devtools.margins_report --pairs "$pairs" --tsv "$1/tables" "${files[@]}"
    fi
}

run_verify() {
    # (the PDFs listed in $1/pdfs.tsv whose margins files are there)
    [ -f "$1/pdfs.tsv" ] || { echo "error: no $1/pdfs.tsv (made by a recording run)" >&2; exit 1; }
    echo "verifying in $1 (-n $vn, --cap $cap)" >&2
    export PYTHON vn cap
    vdir=$1
    export vdir
    tr '\t' '\n' <"$1/pdfs.tsv" | xargs -d '\n' -n 2 -P "$jobs" sh -c '
        [ -f "$vdir/$1.margins.csv" ] || exit 0
        "$PYTHON" -m pdfpoints.devtools.margins_report --verify "$2" "$vdir/$1.margins.csv" "$vdir/$1.verify.csv" \
            -n "$vn" --cap "$cap" 2>>"$vdir/$1.err" || echo "  $1: verify exit status $?" >&2
    ' sh
}

if [ -n "$summary_only" ]; then
    [ "$verify" -eq 1 ] && run_verify "$summary_only"
    [ -f "$summary_only/sizes.tsv" ] || sizes "$summary_only"
    summarise "$summary_only"
    exit 0
fi

if [ ${#pdfs[@]} -eq 0 ]; then
    for f in tests/data/*.pdf; do
        case "$(basename "$f")" in *"$key"*) pdfs+=("$f") ;; esac
    done
fi
[ ${#pdfs[@]} -gt 0 ] || { echo "error: no PDFs" >&2; exit 1; }
[ -n "$dir" ] || dir=$(mktemp -d /tmp/margins.XXXXXX)
mkdir -p "$dir"
echo "margins of ${#pdfs[@]} PDFs in $dir" >&2

# names: each PDF's path below the common directory, parts joined by "@"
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
sizes "$dir"

export PYTHON dir
tr '\t' '\n' <"$dir/pdfs.tsv" | xargs -d '\n' -n 2 -P "$jobs" sh -c '
    name=$1 f=$2
    rm -f "$dir/$name.margins.csv" "$dir/$name.verify.csv"
    PDFPOINTS_MARGINS="$dir/$name.margins.csv" timeout 900 "$PYTHON" -I pdfgraph2csv.py "$f" -o "$dir/$name.csv" \
        >/dev/null 2>"$dir/$name.err" || echo "  $name: exit status $?" >&2
' sh
[ "$verify" -eq 1 ] && run_verify "$dir"
summarise "$dir"
