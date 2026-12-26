#!/usr/bin/env bash
# What pdfgraph2csv made of one PDF, and why: every axis found and what
# became of it (its graph, or the check that dropped it), each graph's box,
# title, steps, axes, lattice and rows by series, and the lattice step's
# decisions; with --near X0,Y0,X1,Y1 the words and paths in that box.
# A developer tool (pdfpoints/devtools/inspect.py); it writes no CSV.
#
#   tests/inspect.sh PDF [--pages 1,3] [--near X0,Y0,X1,Y1]
HERE=$(cd "$(dirname "$0")/.." && pwd)
PYTHONPATH="$HERE${PYTHONPATH:+:$PYTHONPATH}" exec "${PYTHON:-python3}" -m pdfpoints.devtools.inspect "$@"
