#!/usr/bin/env python3
"""Make mpl-label-shift-*.pdf in the directory given (default: tests/data):
matplotlib scatter plots without tick marks, whose scales are read from
their labels, for the shifts of labels pdf-habits.sh measured
(producers/tick_figures.py).  Drawn with matplotlib 3.10.1, the version
measured: other versions set labels on end otherwise (3.11: 0.016 of their
size)."""
import os
import sys

import matplotlib as mpl

mpl.use("pdf")
import matplotlib.pyplot as plt

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
for name, font, size, turn in (("on-end", "DejaVu Sans", 10, 90), ("slanted", "DejaVu Sans", 14, 30),
                               ("other-font", "STIXGeneral", 10, 90)):
    mpl.rcParams.update({"font.family": font, "font.size": size, "pdf.fonttype": 42})
    fig, ax = plt.subplots(figsize=(5, 4))
    ax.plot([3, 120, 260, 340, 490], [1, 7, 12, 3, 18], "o", ms=5)
    ax.set_xlim(-10, 520)
    ax.set_ylim(-1, 21)
    ax.set_xticks([0, 100, 200, 300, 400, 500])
    ax.set_yticks([0, 5, 10, 15, 20])
    ax.tick_params(length=0)
    ax.tick_params(axis="x", rotation=turn)
    fig.savefig(os.path.join(OUT, f"mpl-label-shift-{name}.pdf"))
    plt.close(fig)
