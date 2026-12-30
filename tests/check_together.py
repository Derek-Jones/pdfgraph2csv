#!/usr/bin/env python3
"""Pages of different kinds read together give what each gives alone.

    python3 tests/check_together.py PROGRAM PDF ...

The first page of each PDF is copied to a document of its own and to one
document of them all, in the order given and in the reverse one; each
graph's CSV (header and rows) and its JSON points, columns and value name
must be the same alone and together, and the same again when the stages
kept by the first run are read back (stages/stage_cache.py).  A column
chosen from all of a document's rows had the values of two heat maps
missing from the JSON beside a page of three y scales (independent review
of 2026-12-28).  Prints what differs; the exit status is 1 if anything
does.
"""

from __future__ import annotations

import csv
import json
import os
import subprocess
import sys
import tempfile
from typing import Any

import pikepdf

Read = dict[tuple[int, int], tuple[Any, Any]]     # (page, graph on it) -> its CSV's rows, its JSON points


def copied(pdfs: list[str], out: str) -> None:
    with pikepdf.new() as doc:
        for f in pdfs:
            with pikepdf.open(f) as one:
                doc.pages.append(one.pages[0])
        doc.save(out)


def read(program: str, pdf: str, folder: str, cache: str) -> Read:
    """What the program writes for each graph of the document."""
    env = {**os.environ, "PDFPOINTS_PAGE_CACHE": "", "PDFPOINTS_STAGE_CACHE": cache}
    os.makedirs(folder)
    for more in ([], ["--json"]):
        subprocess.run([sys.executable, "-I", program, pdf, "--dir", folder, *more], env=env, capture_output=True, check=True)
    stem = os.path.join(folder, os.path.basename(pdf)[:-len(".pdf")])
    with open(stem + ".json", encoding="utf-8") as f:
        graphs = json.load(f)["graphs"]
    out: Read = {}
    for g in graphs:
        # (a record for each panel of a lattice, one graph)
        p, n = g["page"], g["graph"]
        with open(f"{stem}_{p}_{n}.csv", newline="", encoding="utf-8") as f:
            head, *rows = csv.reader(f)
        # (less the page number)
        out[p, n] = ([r[1:] for r in [head, *rows]], (g["columns"], g["data"], g.get("value_name"), g.get("legend_parts")))
    return out


def main() -> int:
    program, *pdfs = sys.argv[1:]
    bad = 0
    with tempfile.TemporaryDirectory() as tmp:
        cache = os.path.join(tmp, "stages")
        alone: list[Read] = []
        for k, f in enumerate(pdfs):
            one = os.path.join(tmp, f"one{k}.pdf")
            copied([f], one)
            alone.append(read(program, one, os.path.join(tmp, f"o{k}"), ""))
            if not alone[-1]:
                print(f"{f}: no graph")
                bad += 1
        for name, order in (("in order", list(range(len(pdfs)))), ("reversed", list(range(len(pdfs)))[::-1])):
            every = os.path.join(tmp, "all.pdf")
            copied([pdfs[k] for k in order], every)
            want = {(p, n): got for p, k in enumerate(order, 1) for (_p, n), got in alone[k].items()}
            for run in ("read", "read back"):
                got = read(program, every, os.path.join(tmp, name + run), cache)
                for key in sorted(want.keys() | got.keys()):
                    for what, a, b in zip(("CSV", "JSON"), want.get(key, (None, None)), got.get(key, (None, None))):
                        if a != b:
                            print(f"{os.path.basename(pdfs[order[key[0] - 1]])}, graph {key[1]}, {name}, {run}: its {what} differs from that of the page alone")
                            bad += 1
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
