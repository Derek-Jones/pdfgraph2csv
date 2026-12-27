#!/usr/bin/env python3
"""pdf-stress.py: start pdf-stress (SPEC.md).  pdf-stress.sh runs this.

It sets the environment every drawing tool and pdfgraph2csv run sees,
copies the programs (src/, and from-pdf-habits/: run_p2c.py and extract.py
taken from pdf-habits.sh by sync.py) to OUT/_build/src, so that a run
keeps using the code it started with however src/ changes meanwhile,
finds pdfgraph2csv, and runs stress.py there under python3 -I.  The
options are stress.py's (`--help`).
"""
from __future__ import annotations

import argparse
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROGRAMS = ("src", "from-pdf-habits")         # copied to OUT/_build/src
KINDS = (".py", ".R")
ENV = {
    "LC_ALL": "C", "LANG": "C",
    "SOURCE_DATE_EPOCH": "1767225600",        # 2026-01-01: no run dates in the PDFs
    "FORCE_SOURCE_DATE": "1",
    "PYTHONHASHSEED": "0",                    # stress.py's set order: the same cases for a seed
    "MPLBACKEND": "pdf",
}
NO_OUT_NEEDED = ("-h", "--help")


def die(msg: str, code: int = 2) -> None:
    print(f"pdf-stress.sh: {msg}", file=sys.stderr)
    sys.exit(code)


def find_p2c(given: str) -> str:
    """pdfgraph2csv: as given (a .py made absolute), else found as
    pdf-habits.sh finds it - beside this program, in pdfgraph2csv/ beside
    it, in the directory above, or on the PATH."""
    p2c = given
    if not p2c:
        for cand in (os.path.join(HERE, "pdfgraph2csv.py"), os.path.join(HERE, "pdfgraph2csv", "pdfgraph2csv.py"),
                     os.path.join(HERE, "..", "pdfgraph2csv", "pdfgraph2csv.py"),
                     os.path.join(HERE, "..", "pdfgraph2csv.py")):
            if os.path.isfile(cand):
                p2c = cand
                break
        else:
            p2c = shutil.which("pdfgraph2csv.py") or shutil.which("pdfgraph2csv") or ""
    if p2c.endswith(".py"):
        if not os.path.isfile(p2c):
            die(f"no {p2c}", 4)
        p2c = os.path.abspath(p2c)
    return p2c


def copy_programs(src: str) -> None:
    """The programs, afresh in OUT/_build/src."""
    if os.path.isdir(src):
        shutil.rmtree(src)
    os.makedirs(src)
    for d in PROGRAMS:
        base = os.path.join(HERE, d)
        for fn in sorted(os.listdir(base)):
            if fn.endswith(KINDS):
                shutil.copy2(os.path.join(base, fn), os.path.join(src, fn))


def main(argv: list[str]) -> int:
    if sys.version_info < (3, 9):  # noqa: UP036 - the message for an older python3, not a crash
        die("python3 3.9 or later is needed")
    prog = os.environ.get("PDF_STRESS_PROG", "pdf-stress.py")
    os.environ.update(ENV)
    os.environ["PDF_STRESS_CMDLINE"] = " ".join([prog] + argv)
    stress = os.path.join(HERE, "src", "stress.py")
    if any(a in NO_OUT_NEEDED for a in argv):
        os.execv(sys.executable, [sys.executable, "-I", stress, "--help"])
    pre = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    pre.add_argument("-o", "--out", default="./pdf-stress-out")
    pre.add_argument("--pdfgraph2csv", default="")
    known, rest = pre.parse_known_args(argv)
    try:
        import pikepdf  # noqa: F401 - only whether it is there
    except ImportError:
        die("pikepdf is needed (pip3 install pikepdf)")
    out = os.path.abspath(known.out)
    try:
        os.makedirs(out, exist_ok=True)
    except OSError:
        die(f"cannot create {known.out}")
    src = os.path.join(out, "_build", "src")
    copy_programs(src)
    routes = os.path.join(out, "_build", "routes.json")
    if os.path.exists(routes):
        os.remove(routes)                     # tools are looked for again on every run
    p2c = find_p2c(known.pdfgraph2csv)
    os.execv(sys.executable, [sys.executable, "-I", os.path.join(src, "stress.py"), "--src", src, "--out", out,
                              "--pdfgraph2csv", p2c] + rest)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
