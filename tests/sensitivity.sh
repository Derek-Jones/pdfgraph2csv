#!/usr/bin/env bash
#
# Which regression tests depend on a threshold: runs tests/run_tests.sh
# with the threshold 10% lower and 10% higher (PDFPOINTS_SET, see
# pdfpoints/thresholds.py) and lists the cases that fail each way.  A
# threshold no test notices is free; one that fails tests both ways is
# fragile.
#
# Usage
#   tests/sensitivity.sh NAME [NAME ...]      NAME or module.NAME
#   tests/sensitivity.sh -p 20 NAME           change by 20% (default 10)
#   tests/sensitivity.sh -k rofpc NAME        only cases whose name contains
#                                             "rofpc" (passed to run_tests.sh;
#                                             -j N too)
#
# A whole number threshold (a count) is changed by one at least.  The
# thresholds are listed in docs/THRESHOLDS.md
# (python3 -m pdfpoints.thresholds prints them with their values).

set -u
cd "$(dirname "$0")/.." || exit 1
PYTHON=${PYTHON:-python3}
pct=10
pass=()
names=()
while [ $# -gt 0 ]; do
    case "$1" in
        -p) pct=$2; shift 2 ;;
        -k|-j) pass+=("$1" "$2"); shift 2 ;;
        -h|--help) sed -n '2,19p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) names+=("$1"); shift ;;
    esac
done
[ ${#names[@]} -gt 0 ] || { echo "usage: tests/sensitivity.sh [-p PCT] [-k TEXT] [-j N] NAME ..." >&2; exit 2; }

status=0
for name in "${names[@]}"; do
    # the threshold's key (module.name) and the two values to try
    vals=$($PYTHON - "$name" "$pct" <<'EOF'
import sys
sys.path.insert(0, ".")
from pdfpoints.thresholds import catalogue, _resolve
name, pct = sys.argv[1], float(sys.argv[2]) / 100
try:
    c = _resolve(name, catalogue())
except ValueError as e:
    sys.exit("error: %s" % e)
if c is None:
    sys.exit("error: no threshold %s" % name)
if c["fixed"]:
    sys.exit("error: %s.%s is worked out when its module is loaded" % (c["module"], c["name"]))
v = c["value"]
if isinstance(v, int):
    lo, hi = min(v - 1, round(v * (1 - pct))), max(v + 1, round(v * (1 + pct)))
else:
    lo, hi = float("%.10g" % (v * (1 - pct))), float("%.10g" % (v * (1 + pct)))
print("%s.%s %r %r %r" % (c["module"].replace("pdfpoints.", ""), c["name"], v, lo, hi))
EOF
) || { status=2; continue; }
    set -- $vals
    key=$1 value=$2
    echo "$key = $value"
    for try in "$3" "$4"; do
        out=$(PDFPOINTS_SET="$key=$try" tests/run_tests.sh "${pass[@]+"${pass[@]}"}" 2>&1)
        line=$(printf '%s\n' "$out" | grep -E '^[0-9]+ cases:' | tail -1)
        failed=$(printf '%s\n' "$out" | sed -n '/^failed:/,$p' | sed '1d')
        printf '  %-12s %s\n' "$try:" "${line:-no summary}"
        [ -n "$failed" ] && printf '%s\n' "$failed" | sed 's/^/      /'
    done
done
exit $status
