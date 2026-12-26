"""ops.py [REV] [--pdf PDF ...]: how many calls the program makes on heavy
PDFs, against the commit REV (default HEAD).

A count, unlike a time, is the same on a busy machine and an idle one: one
run of each version is enough, and other work may go on beside it.  A rule
that compares every pair of items calls something for each pair, and shows
as one function called millions of times more often.  (What it does not
see: a loop that calls nothing, and a call that got slower.)

Each PDF is read once by the work in this directory and once by REV
(exported to a temporary directory; its counts are kept in tests/.ops and
not measured again), under cProfile, no caches.  Prints the calls of both
and, for a PDF more than LIMIT above REV, the functions that grew most.
Exit status 1 when a PDF is above.
"""

from __future__ import annotations

import argparse
import cProfile
import hashlib
import json
import os
import pstats
import runpy
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
LIMIT = 0.10        # calls above REV's: the slow rules of 21 and 22 December added 25 % or more
SHOWN = 5           # functions listed for a PDF above the limit
# slowed by one rule or another in December 2026, 1 to 25 s each
PDFS = ["LogicProbPragSyllogistic_Reasoning-013", "technology-and-development-exploration-data-035", "FSE21-010",
        "ArianeWuerbach-Phd-219", "Liyanage_PhD-051", "ICSE24_Extrapolation-007", "2510.06844v1-028", "phd-thesis-048"]


def count(root: str, pdf: str, out: str) -> None:
    """(In a process of its own:) read `pdf` with the program in `root`;
    {function: calls} to `out`."""
    sys.path.insert(0, root)
    sys.argv = ["pdfgraph2csv.py", "-o", out + ".csv", pdf]
    prof = cProfile.Profile()
    prof.enable()
    try:
        runpy.run_path(os.path.join(root, "pdfgraph2csv.py"), run_name="__main__")
    except SystemExit:
        pass
    prof.disable()
    calls: dict[str, int] = {}
    stats = pstats.Stats(prof).stats  # type: ignore[attr-defined]

    def key(func: tuple[str, int, str]) -> str:
        path, _line, name = func
        return f"{os.path.relpath(path, root) if path.startswith(root + os.sep) else os.path.basename(path)}:{name}"
    for func, rec in stats.items():
        # (a built-in by who calls it: "abs" alone tells nothing)
        parts = [(f"{key(by)} calls {func[2]}", n[1]) for by, n in rec[4].items()] if func[0] == "~" and rec[4] else [(key(func), rec[1])]
        for k, n in parts:
            calls[k] = calls.get(k, 0) + n
    with open(out, "w", encoding="utf-8") as f:
        json.dump(calls, f)


def measured(root: str, pdf: str, tmp: str) -> dict[str, int]:
    out = os.path.join(tmp, hashlib.sha1((root + pdf).encode()).hexdigest()[:12])
    env = dict(os.environ, PDFPOINTS_PAGE_CACHE="", PDFPOINTS_STAGE_CACHE="", PYTHONHASHSEED="0")
    subprocess.run([sys.executable, os.path.abspath(__file__), "--count", root, pdf, out], env=env, check=False,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    with open(out, encoding="utf-8") as f:
        got: dict[str, int] = json.load(f)
    return got


def main() -> int:
    if sys.argv[1:2] == ["--count"]:
        count(*sys.argv[2:5])
        return 0
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("rev", nargs="?", default="HEAD")
    ap.add_argument("--pdf", nargs="+", default=[os.path.join(HERE, "data", p + ".pdf") for p in PDFS])
    args = ap.parse_args()
    rev = subprocess.run(["git", "-C", ROOT, "rev-parse", "--short=12", args.rev + "^{tree}"], capture_output=True, text=True,
                         check=True).stdout.strip()
    kept_dir = os.path.join(HERE, ".ops")
    os.makedirs(kept_dir, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="pdfgraph2csv-ops.") as tmp:
        base_root = os.path.join(tmp, "base")

        def kept(pdf: str) -> str:
            return os.path.join(kept_dir, f"{rev}-{sys.version_info[0]}.{sys.version_info[1]}-{os.path.basename(pdf)}.json")

        missing = [p for p in args.pdf if not os.path.exists(kept(p))]
        if missing:
            os.makedirs(base_root)
            tar = subprocess.run(["git", "-C", ROOT, "archive", rev, "pdfpoints", "pdfgraph2csv.py", "README.md"], capture_output=True, check=True)
            subprocess.run(["tar", "-xf", "-", "-C", base_root], input=tar.stdout, check=True)
        with ThreadPoolExecutor(os.cpu_count() or 1) as pool:
            now = {p: pool.submit(measured, ROOT, os.path.abspath(p), tmp) for p in args.pdf}
            old = {p: pool.submit(measured, base_root, os.path.abspath(p), tmp) for p in missing}
            for p, job in old.items():
                with open(kept(p), "w", encoding="utf-8") as f:
                    json.dump(job.result(), f)
            above = 0
            for p in args.pdf:
                with open(kept(p), encoding="utf-8") as f:
                    before: dict[str, int] = json.load(f)
                after = now[p].result()
                a, b = sum(before.values()), sum(after.values())
                slow = b > a * (1 + LIMIT)
                above += slow
                print(f"{'SLOWER' if slow else 'ok':6} {100 * (b - a) / a:+6.1f} %  {a / 1e6:7.1f} -> {b / 1e6:7.1f} million calls  {os.path.basename(p)}")
                if slow:
                    grew = sorted(((n - before.get(k, 0), k) for k, n in after.items()), reverse=True)
                    for n, k in grew[:SHOWN]:
                        print(f"           {n:+12,}  {k}")
    return 1 if above else 0


if __name__ == "__main__":
    sys.exit(main())
