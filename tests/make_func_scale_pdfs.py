#!/usr/bin/env python3
"""Re-create the matplotlib test PDFs of the function scales added after
those of make_chart_kinds_pdfs.py (needs matplotlib and numpy): asinh
(matplotlib's own), pseudo_log (ggplot2's, drawn as a function scale),
arcsine square root, atanh, Box-Cox, modulus, Yeo-Johnson and log1p.

Each PDF is one graph of markers, its y axis on the scale, x linear; the
values plotted are the ground truth written to *.truth_1_1.csv next to it.
Only needed if the files are lost; the committed PDFs are the test inputs.
"""
import csv
import math
import os

import matplotlib

matplotlib.use("pdf")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.ticker import FixedLocator, FuncFormatter, NullLocator

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
plt.rcParams["pdf.compression"] = 6
META = {"CreationDate": None, "Producer": None}


def plain(v, _pos=None):
    """A tick label written as a plain number ("0.05", "250")."""
    return f"{v:g}"


def write(name, rows):
    with open(os.path.join(DATA, name + ".truth_1_1.csv"), "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(("page", "graph", "x_coord", "y_coord"))
        for x, y in rows:
            w.writerow([1, 1, repr(float(x)), repr(float(y))])


def chart(name, ys, scale, ticks=None, ylim=None, ylabel="value"):
    """Markers at x = 1, 2, ... with values ys on y scale `scale` (a name,
    or (forward, inverse) for a function scale); ticks: the y tick values
    (None: matplotlib's own)."""
    fig, ax = plt.subplots(figsize=(5, 4))
    if isinstance(scale, tuple):
        ax.set_yscale("function", functions=scale)
    elif isinstance(scale, dict):
        ax.set_yscale(scale.pop("name"), **scale)
    else:
        ax.set_yscale(scale)
    xs = list(range(1, len(ys) + 1))
    ax.plot(xs, ys, "o", color="tab:blue")
    ax.set_xlim(0, len(ys) + 1)
    if ylim:
        ax.set_ylim(*ylim)
    if ticks is not None:
        ax.yaxis.set_major_locator(FixedLocator(ticks))
        ax.yaxis.set_major_formatter(FuncFormatter(plain))
        ax.yaxis.set_minor_locator(NullLocator())
    ax.set_xlabel("case")
    ax.set_ylabel(ylabel)
    fig.savefig(os.path.join(DATA, name + ".pdf"), metadata=META)
    plt.close(fig)
    write(name, zip(xs, ys))


def vec(f):
    return np.vectorize(f, otypes=[float])


# matplotlib's asinh scale, its own ticks (linear width 1)
chart("mpl-scale-asinh", [-700.0, -40.0, -3.0, -0.5, 0.0, 0.7, 6.0, 80.0, 900.0],
      {"name": "asinh", "linear_width": 1.0}, ylim=(-2000, 2000))

# ggplot2's pseudo_log (sigma 1, base 10): asinh(v / 2) / ln 10
_PL = (vec(lambda v: math.asinh(v / 2) / math.log(10)), vec(lambda t: 2 * math.sinh(t * math.log(10))))
chart("mpl-scale-pseudolog", [-300.0, -25.0, -2.0, 0.0, 1.5, 12.0, 150.0, 800.0], _PL,
      ticks=[-1000, -100, -10, -1, 0, 1, 10, 100, 1000], ylim=(-1200, 1200))

# arcsine square root of proportions labelled in percent
_ASN = (vec(lambda v: math.asin(math.sqrt(min(max(v / 100, 0.0), 1.0)))),
        vec(lambda t: 100 * math.sin(min(max(t, 0.0), math.pi / 2)) ** 2))
chart("mpl-scale-asn", [1.0, 4.0, 15.0, 35.0, 55.0, 80.0, 93.0, 99.5], _ASN,
      ticks=[0, 5, 10, 25, 50, 75, 90, 95, 100], ylim=(0, 100), ylabel="proportion (%)")

# atanh (Fisher's z) of correlations
_ATANH = (vec(lambda v: math.atanh(min(max(v, -0.9999), 0.9999))), vec(math.tanh))
chart("mpl-scale-atanh", [-0.97, -0.8, -0.3, 0.1, 0.6, 0.9, 0.985], _ATANH,
      ticks=[-0.99, -0.95, -0.9, -0.5, 0, 0.5, 0.9, 0.95, 0.99], ylim=(-0.995, 0.995),
      ylabel="correlation")

# Box-Cox, lambda 0.25
_BC = (vec(lambda v: (max(v, 1e-9) ** 0.25 - 1) / 0.25), vec(lambda t: max(0.25 * t + 1, 0.0) ** 4))
chart("mpl-scale-boxcox", [3.0, 40.0, 250.0, 900.0, 2500.0, 7000.0], _BC,
      ticks=[1, 10, 100, 500, 1000, 2000, 5000, 10000], ylim=(1, 10000))

# John and Draper's modulus transform, lambda 0.3, either side of 0
_MOD = (vec(lambda v: math.copysign(((abs(v) + 1) ** 0.3 - 1) / 0.3, v)),
        vec(lambda t: math.copysign((0.3 * abs(t) + 1) ** (1 / 0.3) - 1, t)))
chart("mpl-scale-modulus", [-800.0, -120.0, -9.0, 0.0, 15.0, 200.0, 2000.0], _MOD,
      ticks=[-1000, -100, -10, 0, 10, 100, 1000, 3000], ylim=(-1500, 4000))


def _yj(v, lam=0.5):
    if v >= 0:
        return ((v + 1) ** lam - 1) / lam
    return -((1 - v) ** (2 - lam) - 1) / (2 - lam)


def _yj_inv(t, lam=0.5):
    if t >= 0:
        return (lam * t + 1) ** (1 / lam) - 1
    return 1 - (1 - (2 - lam) * t) ** (1 / (2 - lam))


# Yeo and Johnson's transform, lambda 0.5
chart("mpl-scale-yj", [-9.0, -3.5, -1.0, 0.0, 6.0, 40.0, 150.0, 380.0], (vec(_yj), vec(_yj_inv)),
      ticks=[-10, -5, -2, 0, 10, 50, 100, 200, 400], ylim=(-12, 450))

# log10(1 + v): counts with 0
_L1P = (vec(lambda v: math.log10(1 + max(v, 0.0))), vec(lambda t: 10 ** t - 1))
chart("mpl-scale-log1p", [0.0, 2.0, 7.0, 45.0, 300.0, 4000.0], _L1P,
      ticks=[0, 1, 3, 10, 30, 100, 300, 1000, 3000, 10000], ylim=(0, 10000), ylabel="count")

