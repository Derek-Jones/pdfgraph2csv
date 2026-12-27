#!/bin/sh
# pdf-stress.sh: run pdf-stress.py, beside this script (see --help).
command -v python3 >/dev/null 2>&1 || { echo "pdf-stress.sh: python3 is needed" >&2; exit 2; }
PDF_STRESS_PROG=pdf-stress.sh exec python3 -I "$(dirname "$0")/pdf-stress.py" "$@"
