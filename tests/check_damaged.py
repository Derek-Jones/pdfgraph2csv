#!/usr/bin/env python3
"""A damaged page is read as far as it goes: no crash, no hang, no page lost.

    python3 tests/check_damaged.py PDF ... [-n RUNS] [--seed N] [--limit S] [--keep DIR] [-j JOBS]

Each run takes one of the PDFs, spoils the drawing commands of its first
page (one, three or ten of them dropped, repeated, exchanged, cut short,
given an absurd number, or a stray command put in) and reads it.  A run
fails when the program prints a traceback, gives a page up or takes longer
than --limit seconds.  A run's damage depends only on the seed, its number
and the list of PDFs, so a failure comes again; the PDFs that fail are kept
in --keep.  Exit status 1 when any fails.  Needs pikepdf.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import os
import random
import shutil
import subprocess
import sys
import tempfile
from typing import Any

import pikepdf

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STRAY = ("q", "Q", "h", "n", "W", "BT", "ET", "f*", "S")
ABSURD = (0, -1, 1e9, -1e9, 1e-9, 99999)
FAILED = ("could not be analysed", "Traceback")


def command(operands: list[Any], operator: Any) -> pikepdf.ContentStreamInstruction:
    return pikepdf.ContentStreamInstruction(operands, operator)


def spoil(commands: list[Any], rand: random.Random) -> list[str]:
    """Damage a page's commands in place; what was done."""
    done = []
    for _ in range(rand.choice((1, 3, 10))):
        if not commands:
            break
        i, how = rand.randrange(len(commands)), rand.choice(("drop", "repeat", "exchange", "number", "cut", "stray"))
        if how == "drop":
            del commands[i]
        elif how == "repeat":
            commands.insert(i, commands[i])
        elif how == "exchange":
            j = rand.randrange(len(commands))
            commands[i], commands[j] = commands[j], commands[i]
        elif how == "stray":
            commands.insert(i, command([], pikepdf.Operator(rand.choice(STRAY))))
        elif isinstance(commands[i], pikepdf.ContentStreamInstruction):      # (not a picture written in place)
            operands = list(commands[i].operands)
            places = [k for k, v in enumerate(operands) if not isinstance(v, pikepdf.Object)]
            if how == "cut":
                operands = operands[:-1]
            elif places:
                operands[rand.choice(places)] = rand.choice(ABSURD)
            commands[i] = command(operands, commands[i].operator)
        done.append(how)
    return done


def run(job: tuple[int, list[str], int, float, str | None]) -> str | None:
    """One run; what went wrong, or None."""
    number, pdfs, seed, limit, keep = job
    rand = random.Random(f"{seed}/{number}")
    pdf = rand.choice(pdfs)
    with tempfile.TemporaryDirectory() as tmp:
        spoilt = f"{tmp}/spoilt.pdf"
        try:
            whole = pikepdf.open(pdf)
        except (pikepdf.PdfError, pikepdf.PasswordError):           # (damaged, or locked, already)
            return None
        with whole as doc:
            page = doc.pages[0]
            commands = list(pikepdf.parse_content_stream(page))
            done = spoil(commands, rand)
            page.Contents = doc.make_stream(pikepdf.unparse_content_stream(commands))
            doc.save(spoilt)
        try:
            told = subprocess.run([sys.executable, os.path.join(ROOT, "pdfgraph2csv.py"), spoilt, "-o", f"{tmp}/out.csv"],
                                  capture_output=True, text=True, timeout=limit, check=False).stderr
        except subprocess.TimeoutExpired:
            told = f"Traceback: none, but over {limit:g} s"
        wrong = [line for line in told.split("\n") if any(f in line for f in FAILED)]
        if not wrong:
            return None
        if keep:
            os.makedirs(keep, exist_ok=True)
            shutil.copy(spoilt, f"{keep}/{seed}-{number}-{os.path.basename(pdf)}")
        return f"run {number}: {os.path.basename(pdf)} ({', '.join(done)}): {wrong[0][:200]}"


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("pdfs", nargs="+", metavar="PDF")
    ap.add_argument("-n", type=int, default=100, help="runs (100)")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--limit", type=float, default=60.0, help="seconds a run may take (60)")
    ap.add_argument("--keep", metavar="DIR", help="where the PDFs that fail are kept")
    ap.add_argument("-j", type=int, default=os.cpu_count() or 1, help="runs at a time")
    args = ap.parse_args()
    jobs = [(i, sorted(args.pdfs), args.seed, args.limit, args.keep) for i in range(args.n)]
    failed = 0
    with concurrent.futures.ThreadPoolExecutor(args.j) as pool:
        for wrong in pool.map(run, jobs):
            if wrong:
                failed += 1
                print(wrong, flush=True)
    print(f"{args.n} runs, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
