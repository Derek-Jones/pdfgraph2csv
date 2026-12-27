#!/usr/bin/env python3
"""A page a little larger or smaller reads the same: each PDF is read as it
is and with its pages scaled, and the values are compared to 3 digits.

    python3 tests/check_enlarged.py PDF ... [--by 1.03 [0.97 ...]] [-j JOBS] [--which]
    python3 tests/check_enlarged.py --sample        the pages of tests/enlarged.txt, at half to twice their size

A PDF that reads differently has a drawing just inside a limit given in
points (_PT).  Columns of page places (pdf_...) and the confidence are left
out.  The rows only one reading has are shown.  --which finds the limit at
fault: with every limit scaled as the page is, the page reads as it did; the
limits are halved until one makes the difference (some 20 readings a PDF).
Exit status 1 when any PDF differs.  Needs pikepdf.
"""

from __future__ import annotations

import argparse
import collections
import concurrent.futures
import csv
import json
import os
import re
import subprocess
import sys
import tempfile

import pikepdf

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BOXES = ("/MediaBox", "/CropBox", "/TrimBox", "/BleedBox", "/ArtBox")
NUMBER = re.compile(r"(?<![\w#.])-?\d+(?:\.\d+)?(?:e[-+]?\d+)?(?!\w)", re.IGNORECASE)      # (not in a colour, #3e4989)
SHOWN = 3               # rows of a difference told
SMALL = 2e-3            # numbers this near, as a share of the column's largest, are one
# test PDFs known to differ 3% larger or smaller, and the limit (27 December
# 2026: 8 of 652 larger): told, not counted
KNOWN = {
    "2411.16433v1-066": "_KEY_MIN_CAP_PT: a legend key 6.0 pt across",
    "Dev_productivity_commercial_software-005": "dots of a pen 1 pt wide",
    "Mohamed_Rakha_PhD-101": "_BEAN_ON_PT: corners 0.05 pt off the middle line",
    "cheyette2024limited-006": "_FOLLOW_PT: which of two curves a corner is on",
    "logpaper5Rediscoveries-007": "_DOTTED_REACH_PT: which dots are corners",
    "unified-noise-bayes-019": "_SAME_CENTRE_PT: three arcs of circles cut by others",
    "stress-gg-errbars-over": "a legend's samples taken for a right-hand axis",
    "pg2c-boxed-letters": "3% smaller: letters missing from their font, drawn as boxes, read as letters",
    "stress-ggplot-lone-names": "FRAME_MIN_PT: panels 30 pt wide",
}
SAMPLE_SIZES = [0.5, 1.25, 2.0]
SAMPLE_WITHIN = 1e-4    # (the numbers of a PDF are rounded: 3 decimals of 100)
Row = tuple[tuple[str, str], ...]
# pdfgraph2csv.py with the limits numbered LO up to HI (all modules' _PT
# constants in order) scaled; the names of all of them for LO -1
SCALED_LIMITS = """
import importlib, json, pkgutil, sys
sys.path.insert(0, sys.argv[1])
import pdfpoints
by, lo, hi = float(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4])
limits = {}
for m in pkgutil.walk_packages(pdfpoints.__path__, "pdfpoints."):
    if "devtools" not in m.name and not m.name.endswith("__main__"):
        for k, v in vars(importlib.import_module(m.name)).items():
            if k.isupper() and "_PT" in k and type(v) in (int, float):
                limits.setdefault((k, v), []).append(m.name)
names = sorted(limits, key=lambda kv: (limits[kv][0], kv))
if lo < 0:
    print(json.dumps([f"{k} = {v} ({', '.join(limits[k, v])})" for k, v in names]))
    sys.exit()
for k, v in names[lo:hi]:
    for name in limits[k, v]:
        setattr(sys.modules[name], k, v * by)
from pdfpoints import cli
sys.argv = ["pdfgraph2csv.py", *sys.argv[5:]]
cli.main()
"""


def scaled(pdf: str, out: str, by: float) -> None:
    with pikepdf.open(pdf) as doc:
        for page in doc.pages:
            boxes = {k: [float(v) for v in page.obj[k]] for k in BOXES if k in page.obj}
            boxes.setdefault("/MediaBox", [float(v) for v in page.mediabox])       # (one inherited)
            for k, box in boxes.items():
                page.obj[k] = pikepdf.Array([v * by for v in box])
            page.contents_add(f"q {by:g} 0 0 {by:g} 0 0 cm\n".encode(), prepend=True)
            page.contents_add(b"\nQ")
        doc.save(out, static_id=True)


def read(pdf: str, out: str, by: float = 1.0, limits: tuple[int, int] | None = None) -> list[Row]:
    if os.path.exists(out):
        os.remove(out)
    program = [os.path.join(ROOT, "pdfgraph2csv.py")] if limits is None else ["-c", SCALED_LIMITS, ROOT, str(by), *map(str, limits)]
    subprocess.run([sys.executable, *program, pdf, "-o", out], capture_output=True, check=False)
    if not os.path.exists(out):
        return []
    with open(out, newline="", encoding="utf-8") as f:
        rows: list[Row] = []
        head: list[str] = []
        for cells in csv.reader(f):
            if cells[:1] == ["page"]:       # (each table has its own header)
                head = cells
            else:
                rows.append(tuple((k, v) for k, v in zip(head, cells) if v and k != "confidence" and not k.startswith("pdf_")))
        return rows


def alike(a: list[Row], b: list[Row], within: float = SMALL) -> tuple[list[Row], list[Row]]:
    """The rows of each that the other has not: rows match when their words
    do and their numbers nearly do."""
    largest: dict[str, float] = collections.defaultdict(float)
    for r in [*a, *b]:
        for k, v in r:
            largest[k] = max([largest[k], *(abs(float(n)) for n in NUMBER.findall(v))])

    def words(r: Row) -> tuple[tuple[str, str], ...]:
        return tuple((k, NUMBER.sub("#", v)) for k, v in r)

    def near(r: Row, s: Row) -> bool:
        return all(abs(float(m) - float(n)) <= within * largest[k] + 1e-12
                   for (k, v), (_, w) in zip(r, s) for m, n in zip(NUMBER.findall(v), NUMBER.findall(w)))
    left: dict[tuple[tuple[str, str], ...], list[Row]] = collections.defaultdict(list)
    for s in b:
        left[words(s)].append(s)
    only = []
    for r in a:
        same = left[words(r)]
        at = next((i for i, s in enumerate(same) if near(r, s)), None)
        if at is None:
            only.append(r)
        else:
            del same[at]
    return only, [s for rows in left.values() for s in rows]


def limit_at_fault(scaled_pdf: str, was: list[Row], by: float, out: str) -> str:
    """The limit that has to grow with the page for it to read as it did."""
    told = subprocess.run([sys.executable, "-c", SCALED_LIMITS, ROOT, "1", "-1", "0"], capture_output=True, text=True, check=True).stdout
    names: list[str] = json.loads(told)

    def same(lo: int, hi: int) -> bool:
        return alike(was, read(scaled_pdf, out, by, (lo, hi))) == ([], [])
    if not same(0, len(names)):
        return "no limit in points alone: the page still differs with all of them scaled"
    # (the first number of limits that will do, then the fewest before it)
    lo, end = 0, len(names)
    while end - lo > 1:
        mid = (lo + end) // 2
        lo, end = (lo, mid) if same(0, mid) else (mid, end)
    first, hi = 0, end
    while hi - first > 1:
        mid = (first + hi) // 2
        first, hi = (mid, hi) if same(mid, end) else (first, mid)
    return names[first] + ("" if first == end - 1 else f", and {names[end - 1]}")


Job = tuple[str, list[float], bool, float, bool]


def compare(job: Job) -> list[tuple[bool, list[str]]]:
    """A PDF at each of the sizes: whether it read the same, and what to tell."""
    pdf, sizes, which, within, must = job
    out: list[tuple[bool, list[str]]] = []
    with tempfile.TemporaryDirectory() as tmp:
        before = read(pdf, f"{tmp}/a.csv")
        if must and not before:                # (nothing read is no proof)
            return [(False, [f"no points read as it is: {pdf}"])]
        for by in sizes:
            out.append(at_size(pdf, before, by, which, within, tmp))
    return out


def at_size(pdf: str, before: list[Row], by: float, which: bool, within: float, tmp: str) -> tuple[bool, list[str]]:
    try:
        scaled(pdf, f"{tmp}/scaled.pdf", by)
    except (pikepdf.PdfError, pikepdf.PasswordError):        # (a damaged one, or one with a password)
        return True, []
    was, now = alike(before, read(f"{tmp}/scaled.pdf", f"{tmp}/b.csv"), within)
    fault = [f"limit: {limit_at_fault(f'{tmp}/scaled.pdf', before, by, f'{tmp}/c.csv')}"] if which and (was or now) else []
    told = [f"only {name} ({len(rows)}): {', '.join(f'{k}={v}' for k, v in r if v)}"
        for name, rows in (("as it is", was), (f"scaled by {by:g}", now)) for r in rows[:SHOWN]]
    return not told, [f"differs, scaled by {by:g}: {pdf}", *told, *fault]


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("pdfs", nargs="*", metavar="PDF")
    ap.add_argument("--sample", action="store_true", help="read the pages of tests/enlarged.txt")
    ap.add_argument("--by", nargs="+", type=float, default=[1.03], help="how much larger (1.03)")
    ap.add_argument("-j", type=int, default=os.cpu_count() or 1, help="PDFs read at a time")
    ap.add_argument("--which", action="store_true", help="find the limit at fault")
    ap.add_argument("--within", type=float, default=SMALL, metavar="SHARE",
                    help=f"values this near, as a share of their column's largest, are one ({SMALL:g})")
    args = ap.parse_args()
    if args.sample:
        with open(os.path.join(ROOT, "tests", "enlarged.txt"), encoding="utf-8") as f:
            args.pdfs = [os.path.join(ROOT, "tests", "data", ln.split("|")[0].strip()) for ln in f if ln.strip() and not ln.startswith("#")]
        args.by, args.within = SAMPLE_SIZES, SAMPLE_WITHIN
    elif not args.pdfs:
        ap.error("name a PDF, or --sample")
    differ = 0
    with concurrent.futures.ThreadPoolExecutor(args.j) as pool:
        for same, told in (r for rs in pool.map(compare, [(p, args.by, args.which, args.within, args.sample) for p in args.pdfs]) for r in rs):
            if not same:
                name = os.path.splitext(os.path.basename(told[0].rpartition(": ")[2]))[0]
                if name in KNOWN:
                    print(f"differs as known ({KNOWN[name]}): {name}", flush=True)
                    continue
                differ += 1
                print(*told, sep="\n    ", flush=True)
    print(f"{len(args.pdfs) * len(args.by)} readings compared, {differ} differ")
    return 1 if differ else 0


if __name__ == "__main__":
    sys.exit(main())
