"""measure.py: run a Python program and write down the most memory it held.

Usage: python3 -I measure.py FILE PROGRAM.py ARGS...
FILE gets the peak in MB (VmHWM of /proc/self/status: Linux only; no FILE
elsewhere).  pdfgraph2csv gives its own peak in its JSON, but writes no
JSON for a page with no graph.  (The peak that wait4 gives of a child
process starts at that of the program that started it.)
"""
import atexit
import runpy
import sys


def peak(path):
    try:
        with open("/proc/self/status") as f:
            kb = next((int(ln.split()[1]) for ln in f if ln.startswith("VmHWM:")), None)
    except OSError:
        return
    if kb is not None:
        with open(path, "w") as f:
            f.write(f"{kb / 1024:.1f}\n")


atexit.register(peak, sys.argv[1])
sys.argv = sys.argv[2:]
runpy.run_path(sys.argv[0], run_name="__main__")
