#!/usr/bin/env python3
"""Write tests/data/synthetic-square-chains.pdf (standard library only).

One scatter plot, 450 by 400 pt, of filled 2.4 pt squares drawn with re:
20 at random places, and 40 chains of 3 to 12 squares, each chain starting
on the x axis and every square standing within 1.5 pt of the corner of the
one below it.  A plot this tall gives bars a tolerance of 2 pt, and the
chains were once read as stacked bars, each square a segment standing on
the one below (tests/perf_pdfs.py squares100k: 99 732 of its 100 000
squares, the dense scatter chaining up from the squares on the axis).
Every square is a data point.
"""
from __future__ import annotations

import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import perf_pdfs  # (the PDF writer and axes of the timing PDFs)


def chains() -> str:
    rnd = random.Random(2)
    out: list[str] = []
    x0, y0, w, h = 80, 200, 450, 400
    perf_pdfs._axes(out, x0, y0, w, h, 100, 50)
    out.append("0.12 0.47 0.71 rg")
    for _ in range(20):
        cx, cy = x0 + rnd.uniform(5, w - 5), y0 + rnd.uniform(20, h - 5)
        out.append(f"{perf_pdfs._num(cx - 1.2)} {perf_pdfs._num(cy - 1.2)} 2.4 2.4 re f")
    for k in range(40):
        x, y = x0 + 10 + k * 10.5, float(y0)
        for _ in range(rnd.randint(3, 12)):
            out.append(f"{perf_pdfs._num(x)} {perf_pdfs._num(y)} 2.4 2.4 re f")
            x += rnd.uniform(-1.5, 1.5)
            y += 2.4 + rnd.uniform(-1.5, 1.5)
    return "\n".join(out)


def main() -> int:
    data = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
    perf_pdfs._write(os.path.join(data, "synthetic-square-chains.pdf"), chains())
    return 0


if __name__ == "__main__":
    sys.exit(main())
