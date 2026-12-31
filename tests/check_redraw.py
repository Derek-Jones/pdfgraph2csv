#!/usr/bin/env python3
"""Check how redraw/redraw.py finds the output of a PDF by its name (run by
check.sh where matplotlib and pikepdf are installed).

    check_redraw.py PROGRAM

Prints nothing and exits 0 when all is well; else prints what differs.
"""
import os
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Sequence

HERE = os.path.dirname(os.path.abspath(__file__))
REDRAW = os.path.join(HERE, "..", "redraw", "redraw.py")
PDF = os.path.join(HERE, "data", "2305.15675v1-p7-13.pdf")       # two pages, 5 graphs and 1


def main() -> int:
    program = os.path.abspath(sys.argv[1])
    faults = []
    clock = 1_000_000_000

    with tempfile.TemporaryDirectory() as d:
        def run(cmd: Sequence[str]) -> "subprocess.CompletedProcess[str]":
            return subprocess.run([sys.executable, *cmd], cwd=d, capture_output=True, text=True, check=False)

        def expect(what: str, ok: bool, *words: str, args: Sequence[str] = ("f_1.pdf",)) -> None:
            """The script ends well or not, saying these words, and writes
            its pdf only where it does."""
            out = os.path.join(d, "f_1-both.pdf")
            if os.path.exists(out):
                os.remove(out)
            r = run([REDRAW, *args])
            said = r.stdout + r.stderr
            if (r.returncode == 0) != ok or os.path.exists(out) != ok or not all(w in said for w in words):
                faults.append(f"{what}: exit {r.returncode}, {said.strip()[-300:]}")

        def dated(*names: str) -> None:
            nonlocal clock
            clock += 100
            for n in names:
                os.utime(os.path.join(d, n), (clock, clock))
        shutil.copy(PDF, os.path.join(d, "f_1.pdf"))
        shutil.copy(PDF, os.path.join(d, "f.pdf"))
        dated("f_1.pdf", "f.pdf")
        expect("no output", False, "no output of pdfgraph2csv")
        run([program, "--redraw", "-meta", "f_1_meta.csv", "f_1.pdf"])
        tables = sorted(n for n in os.listdir(d) if n.endswith(".csv"))
        dated(*tables)
        expect("csv files", True, "2 pages (1, 2), 6 of 6 graphs")
        expect("another pdf's csv files", False, "no output of pdfgraph2csv for f.pdf", args=("f.pdf",))
        os.rename(os.path.join(d, "f_1_meta.csv"), os.path.join(d, "m.csv"))
        expect("no meta file", False, "no meta file")
        expect("a meta file by name", True, args=("f_1.pdf", "--meta", "m.csv"))
        os.rename(os.path.join(d, "m.csv"), os.path.join(d, "f_1_meta.csv"))
        os.rename(os.path.join(d, "f_1_1_3.csv"), os.path.join(d, "x"))
        expect("a csv file missing", False, "missing: the csv file of page 1 graph 3")
        os.rename(os.path.join(d, "x"), os.path.join(d, "f_1_1_3.csv"))
        run([program, "--redraw", "-o", "f_1.json", "f_1.pdf"])
        dated("f_1.json")
        expect("the later json file", True, "the latest is used, f_1.json")
        dated(*tables)
        expect("the later csv files", True, "the latest is used, f_1_PAGE_GRAPH.csv")
        dated("f_1.pdf")
        expect("a later pdf", False, "written before f_1.pdf")
    print("\n".join(faults), end="\n" if faults else "")
    return 1 if faults else 0


if __name__ == "__main__":
    sys.exit(main())
