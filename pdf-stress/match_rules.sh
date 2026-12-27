#!/usr/bin/env bash
#
# Try to make PDFs that match the rules of pdfgraph2csv nothing has matched:
# pdf-stress draws graphs, and special drawings made for single rules, and
# goes on from those that come nearest (pdf-stress/src/match_rules.py).
#
# Usage
#   pdf-stress/match_rules.sh [RULES] [options]
#
#   RULES   the rules wanted: the unmatched.txt that tests/rule_counts.sh wrote
#           (default ./rule-counts/unmatched.txt), or names with commas
#           (e.g. _joins,turned_parts)
#
# Options are pdf-stress.sh's; the most useful here:
#   --budget MINUTES   stop after this (default 60)
#   -o DIR             where the results go (default ./matched-rules)
#   -j N               PDFs at a time (default: half the processors)
#   --seed N           another seed, other drawings
#   --routes LIST      only these drawing tools
#
# Results, in DIR
#   matched/RULE/*.pdf   PDFs that match the rule, with how each was drawn (.json)
#   matches.tsv          a line for each: does its output need the rule (then it
#                        can be a test of it), and was it read right (pass, fail)
#   unmatched.tsv        the rules still without a match, and the nearest PDF
#   tried.tsv            every PDF drawn

set -u
HERE=$(cd "$(dirname "$0")" && pwd)
rules=
case ${1:-} in
    -h|--help) sed -n '3,/^$/s/^# \{0,1\}//p' "$0"; exit 0 ;;
    ''|-*) ;;
    *) rules=$1; shift ;;
esac
if [ -z "$rules" ]; then
    rules=rule-counts/unmatched.txt
    [ -f "$rules" ] || { echo "match_rules.sh: no $rules: run tests/rule_counts.sh first, or name the rules (see --help)" >&2; exit 2; }
fi
[ -f "$rules" ] && rules=$(realpath -- "$rules")
exec "$HERE/pdf-stress.sh" -o ./matched-rules --match-rules "$rules" "$@"
