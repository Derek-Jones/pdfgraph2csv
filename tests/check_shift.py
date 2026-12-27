#!/usr/bin/env python3
"""A page moved as a whole reads the same: each PDF is read as it is and
with everything on its pages moved, and the values are compared.

    python3 tests/check_shift.py PDF ... [--by DX DY] [-j JOBS] [--order]

No expected output is needed.  The rows are compared as a set, numbers to 7
digits, columns of page places (pdf_...) left out; --order also tells of
rows that come in another order.  A PDF that reads differently is listed
with the rows only one reading has.  Exit status 1 when any does.

Needs pikepdf.  What a page holds outside its contents (notes and links laid
over it) is not moved.
"""

from __future__ import annotations

import argparse
import collections
import concurrent.futures
import csv
import os
import subprocess
import sys
import tempfile

import pikepdf

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BOXES = ("/MediaBox", "/CropBox", "/TrimBox", "/BleedBox", "/ArtBox")
SHOWN = 4               # rows of a difference told
Row = tuple[str, ...]


def moved(pdf: str, out: str, dx: float, dy: float) -> None:
    """`pdf` with its pages' contents and boxes moved, written to `out`."""
    with pikepdf.open(pdf) as doc:
        for page in doc.pages:
            boxes = {k: [float(v) for v in page.obj[k]] for k in BOXES if k in page.obj}
            boxes.setdefault("/MediaBox", [float(v) for v in page.mediabox])       # (one inherited)
            for k, (x0, y0, x1, y1) in boxes.items():
                page.obj[k] = pikepdf.Array([x0 + dx, y0 + dy, x1 + dx, y1 + dy])
            page.contents_add(f"q 1 0 0 1 {dx:g} {dy:g} cm\n".encode(), prepend=True)
            page.contents_add(b"\nQ")
        doc.save(out, static_id=True)


def cell(text: str | None) -> str:
    try:
        return f"{float(text or ''):.7g}"
    except ValueError:
        return text or ""


def read(pdf: str, out: str) -> list[Row]:
    """The rows the program gives, without the columns of page places."""
    done = subprocess.run([sys.executable, os.path.join(ROOT, "pdfgraph2csv.py"), pdf, "-o", out], capture_output=True,
                          text=True, check=False)
    if "could not be analysed" in done.stderr or "Traceback" in done.stderr:
        return [("failed", done.stderr.strip()[-200:])]
    if not os.path.exists(out):
        return []
    with open(out, newline="", encoding="utf-8") as f:
        return [tuple(cell(v) for k, v in r.items() if k and not k.startswith("pdf_")) for r in csv.DictReader(f)]


def compare(job: tuple[str, float, float]) -> tuple[str, str, list[str]]:
    """The PDF, what was found ("same", "order", "differs", "error"), and the rows that differ."""
    pdf, dx, dy = job
    with tempfile.TemporaryDirectory() as tmp:
        try:
            moved(pdf, f"{tmp}/moved.pdf", dx, dy)
        except pikepdf.PdfError as e:
            return pdf, "error", [str(e)]
        a, b = read(pdf, f"{tmp}/a.csv"), read(f"{tmp}/moved.pdf", f"{tmp}/b.csv")
    if a == b:
        return pdf, "same", []
    was, now = collections.Counter(a), collections.Counter(b)
    if was == now:
        return pdf, "order", []
    return pdf, "differs", [f"only {name} ({sum(rows.values())}): {row}" for name, rows in (
        ("as it is", was - now), ("moved", now - was)) for row in list(rows)[:SHOWN]]


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("pdfs", nargs="+", metavar="PDF")
    ap.add_argument("--by", nargs=2, type=float, default=(64.0, 32.0), metavar=("DX", "DY"), help="points (64 32)")
    ap.add_argument("-j", type=int, default=os.cpu_count() or 1, help="PDFs read at a time")
    ap.add_argument("--order", action="store_true", help="tell of rows in another order too")
    args = ap.parse_args()
    counts: collections.Counter[str] = collections.Counter()
    with concurrent.futures.ThreadPoolExecutor(args.j) as pool:
        for pdf, what, rows in pool.map(compare, [(p, *args.by) for p in args.pdfs]):
            counts[what] += 1
            if what in ("differs", "error") or what == "order" and args.order:
                print(f"{what}: {pdf}", *rows, sep="\n    ", flush=True)
    print(", ".join(f"{v} {k}" for k, v in counts.items()))
    return 1 if counts["differs"] or counts["error"] else 0


if __name__ == "__main__":
    sys.exit(main())
