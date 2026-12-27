"""run_p2c.py: run pdfgraph2csv.py under python3 -I (no script directory or
current directory on sys.path, no PYTHON* variables), with its own
directory, and only that, put back on the path.

Usage: python3 -I run_p2c.py PATH/pdfgraph2csv.py ARGS...
"""
import os
import runpy
import sys

script = os.path.abspath(sys.argv[1])
sys.path.insert(0, os.path.dirname(script))
sys.argv = [script] + sys.argv[2:]
runpy.run_path(script, run_name="__main__")
