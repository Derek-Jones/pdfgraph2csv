#!/usr/bin/env python3
"""Re-create the matplotlib test PDFs of less common chart kinds in
tests/data (needs matplotlib and numpy): axis scales other than linear and
log (symlog, logit, normal probability, square root, reciprocal),
confidence bands round lines, hexbin plots, polar and radar charts and
ternary plots.

The values plotted are the ground truth written to the *.truth.csv files
next to the PDFs, in the order the program writes its rows (graph by
graph, in increasing x), so these cases test true values, not snapshots.
Only needed if the files are lost; the committed PDFs are the test inputs.
"""
import csv
import math
import os
from statistics import NormalDist

import matplotlib

matplotlib.use("pdf")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.ticker import FixedLocator, FuncFormatter, NullLocator

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
plt.rcParams["pdf.compression"] = 6
META = {"CreationDate": None, "Producer": None}


def save(fig, name):
    fig.savefig(os.path.join(DATA, name + ".pdf"), metadata=META)
    plt.close(fig)


def truth(name, rows, cols=("page", "graph", "x_coord", "y_coord")):
    """rows: tuples of the columns' values, in the program's row order."""
    with open(os.path.join(DATA, name + ".truth.csv"), "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(cols)
        for r in rows:
            w.writerow([repr(v) if isinstance(v, float) else str(v) for v in r])


def plain(v, _pos=None):
    """A tick label written as a plain number ("0.05", "250")."""
    return f"{v:g}"


# --- axis scales -----------------------------------------------------------

# symlog y (linthresh 1, matplotlib's own labels: 0, +-10^k), linear x
SYM = [(0.5, -300.0), (1.0, -20.0), (2.0, -0.5), (3.0, 0.0), (4.0, 0.25), (5.0, 3.0),
       (6.0, 40.0), (7.0, 500.0), (8.0, 1000.0), (9.0, -2.0)]
fig, ax = plt.subplots(figsize=(5, 4))
ax.plot([x for x, _ in SYM], [y for _, y in SYM], "o", color="tab:blue")
ax.set_yscale("symlog", linthresh=1.0)
ax.set_xlim(0, 10)
ax.set_xlabel("time")
ax.set_ylabel("change")
save(fig, "mpl-scale-symlog")
truth("mpl-scale-symlog", [(1, 1, x, y) for x, y in sorted(SYM)])

# logit y with plain decimal labels, linear x
LOGIT = [(1.0, 0.02), (2.0, 0.1), (3.0, 0.3), (4.0, 0.5), (5.0, 0.8), (6.0, 0.97), (7.0, 0.995)]
fig, ax = plt.subplots(figsize=(5, 4))
ax.plot([x for x, _ in LOGIT], [y for _, y in LOGIT], "s", color="tab:red")
ax.set_yscale("logit")
ax.set_ylim(0.005, 0.998)
ax.yaxis.set_major_locator(FixedLocator([0.01, 0.05, 0.1, 0.25, 0.5, 0.75, 0.9, 0.95, 0.99]))
ax.yaxis.set_major_formatter(FuncFormatter(plain))
ax.yaxis.set_minor_locator(NullLocator())
ax.set_xlim(0, 8)
ax.set_ylabel("probability")
save(fig, "mpl-scale-logit")
truth("mpl-scale-logit", [(1, 1, x, y) for x, y in LOGIT])

# a normal probability plot: x on a probit scale labelled in percent
_N = NormalDist()
_ppf = np.vectorize(lambda p: _N.inv_cdf(min(max(p / 100.0, 1e-9), 1 - 1e-9)))
_cdf = np.vectorize(lambda z: 100.0 * _N.cdf(z))
PROBIT = [(2.0, 3.1), (8.0, 4.0), (20.0, 4.6), (40.0, 5.1), (60.0, 5.5), (85.0, 6.3), (97.0, 7.4)]
fig, ax = plt.subplots(figsize=(5, 4))
ax.set_xscale("function", functions=(_ppf, _cdf))
ax.plot([x for x, _ in PROBIT], [y for _, y in PROBIT], "^", color="tab:green")
ax.set_xlim(0.5, 99.5)
ax.xaxis.set_major_locator(FixedLocator([1, 5, 10, 25, 50, 75, 90, 95, 99]))
ax.xaxis.set_major_formatter(FuncFormatter(plain))
ax.xaxis.set_minor_locator(NullLocator())
ax.set_xlabel("cumulative probability (%)")
ax.set_ylabel("strength")
save(fig, "mpl-scale-probit")
truth("mpl-scale-probit", [(1, 1, x, y) for x, y in PROBIT])

# square-root y (as ggplot2's scale_y_sqrt), matplotlib's own ticks
SQRT = [(1.0, 2.0), (2.0, 30.0), (3.0, 90.0), (4.0, 150.0), (5.0, 260.0), (6.0, 410.0)]
fig, ax = plt.subplots(figsize=(5, 4))
ax.set_yscale("function", functions=(lambda v: np.sqrt(np.maximum(v, 0)), lambda v: np.square(v)))
ax.plot([x for x, _ in SQRT], [y for _, y in SQRT], "D", color="tab:purple")
ax.set_ylim(0, 450)
ax.set_xlim(0, 7)
ax.yaxis.set_minor_locator(NullLocator())
ax.set_ylabel("count")
save(fig, "mpl-scale-sqrt")
truth("mpl-scale-sqrt", [(1, 1, x, y) for x, y in SQRT])

# an Arrhenius plot: x reciprocal (temperature in K, 1/T spacing), log y
RECIP = [(260.0, 0.004), (300.0, 0.03), (350.0, 0.2), (420.0, 1.5), (520.0, 9.0), (700.0, 60.0)]
fig, ax = plt.subplots(figsize=(5, 4))
ax.set_xscale("function", functions=(lambda t: -1.0 / t, lambda u: -1.0 / u))
ax.plot([x for x, _ in RECIP], [y for _, y in RECIP], "o", mfc="none", color="tab:orange")
ax.set_yscale("log")
ax.set_xlim(240, 800)
ax.xaxis.set_major_locator(FixedLocator([250, 300, 400, 500, 600, 800]))
ax.xaxis.set_major_formatter(FuncFormatter(plain))
ax.xaxis.set_minor_locator(NullLocator())
ax.set_xlabel("temperature (K)")
ax.set_ylabel("rate")
save(fig, "mpl-scale-reciprocal")
truth("mpl-scale-reciprocal", [(1, 1, x, y) for x, y in RECIP])

# matplotlib's default logit labels: 10^-1, 1/2 (a stacked fraction),
# 1-10^-1, 1-10^-2
LOGIT2 = [(1.0, 0.03), (2.0, 0.4), (3.0, 0.9), (4.0, 0.99)]
fig, ax = plt.subplots(figsize=(5, 4))
ax.plot([x for x, _ in LOGIT2], [y for _, y in LOGIT2], "o", color="tab:brown")
ax.set_yscale("logit")
save(fig, "mpl-scale-logit-labels")
truth("mpl-scale-logit-labels", [(1, 1, x, y) for x, y in LOGIT2])


# --- confidence bands ------------------------------------------------------

# two lines, each with a translucent band of its colour (fill_between),
# and a legend naming the lines; a third series is a band alone
BX = [0.5 * i for i in range(21)]
B1 = [(x, 2.0 + 0.8 * x, 1.4 + 0.7 * x, 2.6 + 0.9 * x) for x in BX]          # x, y, low, high
B2 = [(x, 8.0 - 0.5 * x + 0.05 * x * x, 7.0 - 0.6 * x + 0.05 * x * x, 9.0 - 0.4 * x + 0.05 * x * x) for x in BX]
fig, ax = plt.subplots(figsize=(6, 4))
for rows, colour, name in ((B1, "tab:blue", "growth"), (B2, "tab:red", "decay")):
    ax.fill_between([r[0] for r in rows], [r[2] for r in rows], [r[3] for r in rows], color=colour, alpha=0.25,
                    linewidth=0)
    ax.plot([r[0] for r in rows], [r[1] for r in rows], "-", color=colour, label=name)
ax.legend(loc="upper center")
ax.set_xlim(0, 10)
ax.set_ylim(0, 14)
save(fig, "mpl-bands")
# (rows of a graph in increasing x; at one x a line's vertex, then its
# band's upper and lower edges, the series in drawing order)
# (rows of a graph in increasing x; at one x the bands' edges, upper then
# lower, then the lines' vertices, the series in drawing order)
rows = []
for x_i in range(len(BX)):
    for r in (B1[x_i], B2[x_i]):
        rows += [(1, 1, "band-upper", r[0], r[3]), (1, 1, "band-lower", r[0], r[2])]
    for r in (B1[x_i], B2[x_i]):
        rows.append((1, 1, "line", r[0], r[1]))
truth("mpl-bands", rows, ("page", "graph", "symbol", "x_coord", "y_coord"))

# a scatter of markers, a fitted line and its confidence band (seaborn's
# regplot draws so)
SX = [1.0, 1.5, 2.2, 3.1, 3.8, 4.4, 5.0, 5.9, 6.5, 7.3, 8.0, 8.8]
SY = [2.1, 2.9, 3.0, 4.4, 4.1, 5.6, 5.2, 6.8, 6.4, 7.9, 8.1, 9.3]
fx = np.linspace(1.0, 8.8, 30)
fig, ax = plt.subplots(figsize=(5, 4))
ax.fill_between(fx, 1.2 + 0.9 * fx - 0.3 - 0.02 * (fx - 5) ** 2, 1.2 + 0.9 * fx + 0.3 + 0.02 * (fx - 5) ** 2,
                color="tab:green", alpha=0.2, linewidth=0)
ax.plot(fx, 1.2 + 0.9 * fx, "-", color="tab:green")
ax.plot(SX, SY, "o", color="tab:green")
save(fig, "mpl-band-scatter")


# --- hexbin ----------------------------------------------------------------

# a hexbin plot of counts with a colour bar (matplotlib's hexbin, gridsize
# 8): each hexagon's centre and count are the truth
rng = np.random.default_rng(7)
hx = rng.normal(5.0, 1.5, 400)
hy = rng.normal(3.0, 1.0, 400)
fig, ax = plt.subplots(figsize=(5.5, 4))
hb = ax.hexbin(hx, hy, gridsize=8, cmap="viridis", mincnt=1, extent=(0, 10, 0, 6))
fig.colorbar(hb, ax=ax, label="count")
ax.set_xlim(0, 10)
ax.set_ylim(0, 6)
save(fig, "mpl-hexbin")
centres = hb.get_offsets()
counts = hb.get_array()
truth("mpl-hexbin", sorted(((1, 1, float(cx), float(cy), float(v)) for (cx, cy), v in zip(centres, counts)),
                           key=lambda r: (r[2], r[3])),
      ("page", "graph", "x_coord", "y_coord", "count"))


# --- polar and radar charts --------------------------------------------------

# a polar plot: markers and a line, angles labelled in degrees round the
# outside, radii along a spoke at 22.5 degrees
POL_M = [(30.0, 2.0), (100.0, 3.5), (200.0, 1.25), (300.0, 2.75)]          # theta (deg), r
POL_L = [(0.0, 1.0), (45.0, 1.5), (90.0, 2.0), (135.0, 2.5), (180.0, 3.0)]
fig = plt.figure(figsize=(5, 5))
ax = fig.add_subplot(projection="polar")
ax.plot([math.radians(t) for t, _ in POL_M], [r for _, r in POL_M], "o", color="tab:blue")
ax.plot([math.radians(t) for t, _ in POL_L], [r for _, r in POL_L], "-", color="tab:red")
ax.set_rmax(4)
ax.set_rticks([1, 2, 3, 4])
save(fig, "mpl-polar")
truth("mpl-polar", sorted([(1, 1, "filled-circle", t, r) for t, r in POL_M] +
                          [(1, 1, "line", t, r) for t, r in POL_L], key=lambda r: r[3]),
      ("page", "graph", "symbol", "x_coord", "y_coord"))

# a radar chart (matplotlib's polar axes): five categories, two series
# drawn as a closed line and a translucent fill, a legend
CATS = ["Speed", "Power", "Range", "Comfort", "Price"]
RAD = {"Model A": [4.0, 3.0, 2.0, 5.0, 3.5], "Model B": [2.5, 4.5, 4.0, 2.0, 1.5]}
ang = [2 * math.pi * k / len(CATS) for k in range(len(CATS))]
fig = plt.figure(figsize=(5.5, 5))
ax = fig.add_subplot(projection="polar")
for (name, vals), colour in zip(RAD.items(), ("tab:blue", "tab:orange")):
    ax.plot(ang + ang[:1], vals + vals[:1], "-", color=colour, label=name)
    ax.fill(ang + ang[:1], vals + vals[:1], color=colour, alpha=0.2)
ax.set_xticks(ang)
ax.set_xticklabels(CATS)
ax.set_rlim(0, 5)
ax.set_rticks([1, 2, 3, 4, 5])
ax.legend(loc="upper left", bbox_to_anchor=(-0.12, 1.12))
save(fig, "mpl-radar")
# (rows spoke by spoke clockwise from the top, the series in drawing order)
spoke_order = sorted(range(len(CATS)), key=lambda k: (90.0 - math.degrees(ang[k])) % 360)
truth("mpl-radar", [(1, 1, name, CATS[k], RAD[name][k]) for k in spoke_order for name in RAD],
      ("page", "graph", "series", "x_coord", "y_coord"))

# a radar chart drawn as Excel draws one: polygon grid lines, spokes,
# category names at the spokes' ends, values up the top spoke, a series
# of markers joined by a closed line
CATS2 = ["North", "East", "South", "West", "Up", "Down"]
VALS2 = [80.0, 40.0, 60.0, 20.0, 100.0, 50.0]
fig, ax = plt.subplots(figsize=(5, 5))
ax.set_aspect("equal")
ax.axis("off")
n2 = len(CATS2)
a2 = [math.pi / 2 - 2 * math.pi * k / n2 for k in range(n2)]                 # clockwise from the top
for level in (20, 40, 60, 80, 100):
    ax.plot([level * math.cos(a) for a in a2 + a2[:1]], [level * math.sin(a) for a in a2 + a2[:1]],
            "-", color="#d0d0d0", lw=0.8)
    ax.text(-3, level, f"{level}", ha="right", va="center", fontsize=8)
for a, name in zip(a2, CATS2):
    ax.plot([0, 100 * math.cos(a)], [0, 100 * math.sin(a)], "-", color="#d0d0d0", lw=0.8)
    ax.text(112 * math.cos(a), 112 * math.sin(a), name, ha="center", va="center", fontsize=9)
px = [v * math.cos(a) for v, a in zip(VALS2, a2)]
py = [v * math.sin(a) for v, a in zip(VALS2, a2)]
ax.plot(px + px[:1], py + py[:1], "-", color="tab:green")
ax.plot(px, py, "s", color="tab:green")
ax.set_xlim(-130, 130)
ax.set_ylim(-130, 130)
save(fig, "mpl-radar-polygon")
truth("mpl-radar-polygon", [(1, 1, c, v) for c, v in zip(CATS2, VALS2)])


# --- ternary plots -------------------------------------------------------------

def tern_xy(a, b, c):
    """Page position of composition (a, b, c), a + b + c = 100: a at the
    bottom right corner, b at the top, c at the bottom left."""
    s = a + b + c
    return (a / s + 0.5 * b / s), (math.sqrt(3) / 2 * b / s)


TERN = [(20.0, 30.0, 50.0), (60.0, 20.0, 20.0), (10.0, 70.0, 20.0), (33.0, 33.0, 34.0), (45.0, 5.0, 50.0)]
fig, ax = plt.subplots(figsize=(5.5, 5))
ax.set_aspect("equal")
ax.axis("off")
h3 = math.sqrt(3) / 2
ax.plot([0, 1, 0.5, 0], [0, 0, h3, 0], "-", color="k", lw=1)
for k in range(1, 10):
    f = k / 10.0
    for p0, p1 in ((tern_xy(f, 0, 1 - f), tern_xy(f, 1 - f, 0)), (tern_xy(0, f, 1 - f), tern_xy(1 - f, f, 0)),
                   (tern_xy(1 - f, 0, f), tern_xy(0, 1 - f, f))):
        ax.plot([p0[0], p1[0]], [p0[1], p1[1]], "-", color="#dddddd", lw=0.5)
for k in range(0, 11, 2):
    f = k / 10.0
    # bottom side: component a, rising to the right
    ax.plot([f, f - 0.02], [0, -0.035], "-", color="k", lw=0.8)
    ax.text(f - 0.03, -0.06, f"{10 * k}", ha="center", va="top", fontsize=8)
    # right side: component b, rising to the top
    x, y = 1 - 0.5 * f, h3 * f
    ax.plot([x, x + 0.04], [y, y], "-", color="k", lw=0.8)
    ax.text(x + 0.05, y, f"{10 * k}", ha="left", va="center", fontsize=8)
    # left side: component c, rising to the bottom left
    x, y = 0.5 * (1 - f), h3 * (1 - f)
    ax.plot([x, x - 0.02], [y, y + 0.035], "-", color="k", lw=0.8)
    ax.text(x - 0.03, y + 0.05, f"{10 * k}", ha="right", va="bottom", fontsize=8)
ax.text(0.5, -0.16, "Sand (%)", ha="center", fontsize=10)
ax.text(0.9, 0.5, "Silt (%)", ha="left", fontsize=10, rotation=-60)
ax.text(0.1, 0.5, "Clay (%)", ha="right", fontsize=10, rotation=60)
ax.plot([tern_xy(*t)[0] for t in TERN], [tern_xy(*t)[1] for t in TERN], "o", color="tab:purple")
ax.set_xlim(-0.2, 1.25)
ax.set_ylim(-0.25, 1.0)
save(fig, "mpl-ternary")
# (in increasing x, the bottom side's component; x, y, z = bottom, right, left)
truth("mpl-ternary", sorted([(1, 1, a, b, c) for a, b, c in TERN], key=lambda r: r[2]),
      ("page", "graph", "x_coord", "y_coord", "z_coord"))


# --- a rasterised scatter ------------------------------------------------------

# two panels: markers drawn as vector shapes (read), and a dense scatter
# drawn rasterised (matplotlib's rasterized=True: one picture in the plot,
# warned of, not read)
rng = np.random.default_rng(11)
fig, axs = plt.subplots(1, 2, figsize=(8, 3.5))
axs[0].plot([1, 2, 3, 4], [2.0, 3.5, 3.0, 4.5], "o", color="tab:blue")
axs[0].set_xlim(0, 5)
axs[0].set_ylim(0, 5)
axs[1].scatter(rng.normal(0, 1, 5000), rng.normal(0, 1, 5000), s=4, color="tab:red", rasterized=True)
axs[1].set_xlim(-4, 4)
axs[1].set_ylim(-4, 4)
fig.savefig(os.path.join(DATA, "mpl-rasterised.pdf"), metadata=META, dpi=100)
plt.close(fig)


# --- bars whose width carries a value -------------------------------------------

# a histogram of unequal bins (each bar spans its bin on a numeric x axis)
BINS = [(0.0, 10.0, 4.0), (10.0, 15.0, 9.0), (15.0, 20.0, 12.0), (20.0, 30.0, 7.5), (30.0, 50.0, 2.5)]
fig, ax = plt.subplots(figsize=(5, 4))
ax.bar([a for a, _, _ in BINS], [h for _, _, h in BINS], width=[b - a for a, b, _ in BINS], align="edge",
       color="tab:blue", edgecolor="white")
ax.set_xlim(0, 50)
ax.set_ylim(0, 14)
ax.set_xlabel("age")
ax.set_ylabel("density")
save(fig, "mpl-varwidth")
truth("mpl-varwidth", [(1, 1, f"{a:g},{b:g}" if a else f"{b:g}", h) for a, b, h in BINS])

# the same bins turned on their side: bars along x from the left side, the
# bins up a numeric y axis
fig, ax = plt.subplots(figsize=(5, 4))
ax.barh([a for a, _, _ in BINS], [h for _, _, h in BINS], height=[b - a for a, b, _ in BINS], align="edge",
        color="tab:green", edgecolor="white")
ax.set_ylim(0, 50)
ax.set_xlim(0, 14)
ax.set_ylabel("age")
ax.set_xlabel("density")
save(fig, "mpl-varwidth-horizontal")
truth("mpl-varwidth-horizontal", sorted([(1, 1, h, b, a) for a, b, h in BINS]),
      ("page", "graph", "x_coord", "y_coord", "y_base"))

# a Marimekko chart: columns as wide as their market's share (x 0-100%),
# each stacked to 100% of its segments' shares
MEKKO = [("North", 40.0, [50.0, 30.0, 20.0]), ("South", 25.0, [20.0, 50.0, 30.0]),
         ("East", 20.0, [35.0, 35.0, 30.0]), ("West", 15.0, [60.0, 25.0, 15.0])]
SEGS = ["Alpha", "Beta", "Gamma"]
SEG_COLOURS = ["tab:blue", "tab:orange", "tab:green"]
fig, ax = plt.subplots(figsize=(6, 4))
left = 0.0
rows = []
for name, width, shares in MEKKO:
    bottom = 0.0
    for seg, colour, share in zip(SEGS, SEG_COLOURS, shares):
        ax.bar(left, share, width=width, bottom=bottom, align="edge", color=colour, edgecolor="white",
               label=seg if name == "North" else None)
        rows.append((left, left + width, bottom + share, bottom, seg))
        bottom += share
    ax.text(left + width / 2, 102, name, ha="center", fontsize=8)
    left += width
ax.set_xlim(0, 100)
ax.set_ylim(0, 100)
ax.set_xlabel("share of market (%)")
ax.set_ylabel("share of segment (%)")
ax.legend(loc="upper left", bbox_to_anchor=(1.01, 1.0))
fig.subplots_adjust(right=0.78)
save(fig, "mpl-marimekko")
truth("mpl-marimekko", [(1, 1, s, f"{a:g},{b:g}" if a else f"{b:g}", top, base) for a, b, top, base, s in rows],
      ("page", "graph", "series", "x_coord", "y_coord", "y_base"))


# --- parallel coordinates, slope and dumbbell charts -------------------------------

# parallel coordinates: four upright axes, each with a scale of its own,
# named under it; five records drawn as lines across them, a legend
PAR_AXES = [("speed", 0.0, 200.0), ("weight", 500.0, 2500.0), ("price", 10.0, 60.0), ("range", 100.0, 600.0)]
PAR_ROWS = {"car A": [120.0, 1500.0, 25.0, 400.0], "car B": [180.0, 1200.0, 55.0, 300.0],
            "car C": [90.0, 2200.0, 15.0, 550.0], "car D": [150.0, 900.0, 40.0, 200.0]}
PAR_COLOURS = ["tab:blue", "tab:orange", "tab:green", "tab:red"]
fig, ax = plt.subplots(figsize=(6.5, 4))
ax.axis("off")
for k, (name, lo, hi) in enumerate(PAR_AXES):
    ax.plot([k, k], [0, 1], "-", color="k", lw=1)
    for j in range(5):
        v = lo + (hi - lo) * j / 4
        ax.plot([k - 0.03, k], [j / 4, j / 4], "-", color="k", lw=0.8)
        ax.text(k - 0.05, j / 4, f"{v:g}", ha="right", va="center", fontsize=8)
    ax.text(k, -0.08, name, ha="center", va="top", fontsize=9)
for (row, vals), colour in zip(PAR_ROWS.items(), PAR_COLOURS):
    ys = [(v - lo) / (hi - lo) for v, (_, lo, hi) in zip(vals, PAR_AXES)]
    ax.plot(range(len(PAR_AXES)), ys, "-", color=colour, lw=1.5, label=row)
ax.legend(loc="upper left", bbox_to_anchor=(1.0, 1.0), fontsize=8)
ax.set_xlim(-0.4, 3.3)
ax.set_ylim(-0.2, 1.05)
fig.subplots_adjust(right=0.82)
save(fig, "mpl-parallel")
truth("mpl-parallel", [(1, 1, row, name, v) for name_k, (name, _, _) in enumerate(PAR_AXES)
                       for row, vals in PAR_ROWS.items() for v in [vals[name_k]]],
      ("page", "graph", "series", "x_coord", "y_coord"))

# a slope chart: two years on a category x axis, one y scale, a line per
# country from its first year's value to its second's, markers at the ends
SLOPE = {"Austria": (62.0, 71.0), "Belgium": (55.0, 49.0), "Chile": (40.0, 58.0), "Denmark": (75.0, 77.0)}
fig, ax = plt.subplots(figsize=(4, 4.5))
for (name, (a, b)), colour in zip(SLOPE.items(), PAR_COLOURS):
    ax.plot([0, 1], [a, b], "o-", color=colour)
    ax.text(1.05, b, name, va="center", fontsize=8)
ax.set_xticks([0, 1])
ax.set_xticklabels(["2010", "2020"])
ax.set_xlim(-0.3, 1.4)
ax.set_ylim(30, 85)
ax.set_ylabel("score")
save(fig, "mpl-slope")
truth("mpl-slope", [(1, 1, n, "2010", a) for n, (a, _) in SLOPE.items()] +
      [(1, 1, n, "2020", b) for n, (_, b) in SLOPE.items()], ("page", "graph", "series", "x_coord", "y_coord"))

# a dumbbell chart: a category y axis, two markers per row joined by a
# grey line
DUMB = [("Ghana", 3.0, 7.5), ("Kenya", 4.5, 6.0), ("Peru", 2.0, 8.0), ("Spain", 6.5, 9.0)]
fig, ax = plt.subplots(figsize=(5, 3.5))
for k, (name, a, b) in enumerate(DUMB):
    ax.plot([a, b], [k, k], "-", color="#bbbbbb", lw=2, zorder=1)
ax.scatter([a for _, a, _ in DUMB], range(len(DUMB)), color="tab:blue", zorder=2, label="2000")
ax.scatter([b for _, _, b in DUMB], range(len(DUMB)), color="tab:red", zorder=2, label="2020")
ax.set_yticks(range(len(DUMB)))
ax.set_yticklabels([n for n, _, _ in DUMB])
ax.set_xlim(0, 10)
ax.legend(loc="lower right")
save(fig, "mpl-dumbbell")
truth("mpl-dumbbell", sorted([(1, 1, "2000", a, n) for n, a, _ in DUMB] + [(1, 1, "2020", b, n) for n, _, b in DUMB],
                             key=lambda r: r[3]), ("page", "graph", "series", "x_coord", "y_coord"))

# a dumbbell chart standing up: categories along x, two markers per column
# joined by a grey line, a legend of two names
fig, ax = plt.subplots(figsize=(5, 3.5))
for k, (name, a, b) in enumerate(DUMB):
    ax.plot([k, k], [a, b], "-", color="#bbbbbb", lw=2, zorder=1)
ax.scatter(range(len(DUMB)), [a for _, a, _ in DUMB], color="tab:blue", zorder=2, label="before")
ax.scatter(range(len(DUMB)), [b for _, _, b in DUMB], color="tab:red", zorder=2, label="after")
ax.set_xticks(range(len(DUMB)))
ax.set_xticklabels([n for n, _, _ in DUMB])
ax.set_ylim(0, 10)
ax.legend(loc="lower right")
save(fig, "mpl-dumbbell-upright")
truth("mpl-dumbbell-upright", [r for n, a, b in DUMB for r in ((1, 1, "before", n, a), (1, 1, "after", n, b))],
      ("page", "graph", "series", "x_coord", "y_coord"))


# --- a ridgeline (joy) plot ----------------------------------------------------------

# five density curves, each filled over its own baseline at a category
# up the y axis (no y scale), overlapping the one above; heights in units
# of the baselines' spacing
RIDGE = ["Mon", "Tue", "Wed", "Thu", "Fri"]
RX = [0.5 * i for i in range(41)]                 # 0 ... 20


def ridge_h(k, x):
    """Height of ridge k at x, in units of the baselines' spacing."""
    mu = 6.0 + 2.0 * k
    return round(1.4 * math.exp(-0.5 * ((x - mu) / 1.8) ** 2), 6)


fig, ax = plt.subplots(figsize=(5, 4.5))
for k, name in enumerate(RIDGE):
    base = len(RIDGE) - 1 - k                     # Mon at the top
    hs = [ridge_h(k, x) for x in RX]
    ax.fill_between(RX, base, [base + h for h in hs], color="tab:purple", alpha=0.6, lw=0, zorder=2 * k)
    ax.plot(RX, [base + h for h in hs], "-", color="k", lw=0.8, zorder=2 * k + 1)
ax.set_yticks(range(len(RIDGE)))
ax.set_yticklabels(list(reversed(RIDGE)))
ax.set_xlim(0, 20)
ax.set_ylim(-0.1, len(RIDGE) + 0.6)
ax.set_xlabel("hour")
save(fig, "mpl-ridgeline")
def ridge_text(h):
    """A height as the program writes it: to 1e-4, trailing zeros dropped."""
    t = (f"{h:.4f}").rstrip("0").rstrip(".")
    return "0" if t in ("", "-0") else t


truth("mpl-ridgeline", [(1, 1, x, f"{name},{ridge_text(ridge_h(k, x))}")
                        for x in RX for k, name in enumerate(RIDGE)],
      ("page", "graph", "x_coord", "y_coord"))

# a slope chart of lines only (no markers), each named at both ends
SLOPE2 = {"X": (10.0, 20.0), "Y": (25.0, 15.0), "Z": (18.0, 24.0)}
fig, ax = plt.subplots(figsize=(4, 4))
for name, (a, b) in SLOPE2.items():
    ax.plot([0, 1], [a, b], "-", color="gray")
    ax.text(-0.05, a, name, ha="right", va="center")
    ax.text(1.05, b, name, va="center")
ax.set_xticks([0, 1])
ax.set_xticklabels(["before", "after"])
ax.set_xlim(-0.3, 1.3)
save(fig, "mpl-slope-lines")
truth("mpl-slope-lines", [(1, 1, n, "before", a) for n, (a, _) in SLOPE2.items()] +
      [(1, 1, n, "after", b) for n, (_, b) in SLOPE2.items()], ("page", "graph", "series", "x_coord", "y_coord"))

# a ridgeline plot of ridges each drawn as one polygon, filled and
# outlined (ggridges' way)
RX2 = [10.0 * i / 29 for i in range(30)]
RIDGE2 = ["A", "B", "C", "D"]


def ridge2_h(k, x):
    return round(0.9 * math.exp(-0.5 * ((x - 3.0 - 1.5 * k) / 1.2) ** 2), 6)


fig, ax = plt.subplots(figsize=(5, 4))
for k, name in enumerate(RIDGE2):
    base = len(RIDGE2) - 1 - k
    poly = [(x, base + ridge2_h(k, x)) for x in RX2] + [(x, base) for x in reversed(RX2)]
    ax.add_patch(plt.Polygon(poly, closed=True, facecolor="#88aadd", edgecolor="k", zorder=k))
ax.set_yticks(range(len(RIDGE2)))
ax.set_yticklabels(list(reversed(RIDGE2)))
ax.set_xlim(0, 10)
ax.set_ylim(-0.2, len(RIDGE2) + 0.2)
save(fig, "mpl-ridgeline-polygons")
truth("mpl-ridgeline-polygons", [(1, 1, x, f"{name},{ridge_text(ridge2_h(k, x))}")
                                 for x in RX2 for k, name in enumerate(RIDGE2)],
      ("page", "graph", "x_coord", "y_coord"))

# two panels, the legend in the first of its filled squares; the second's open
# triangles are in the same colours, and another thing (naming.legend.homes.by_colour)
KEYED = {"alpha": "tab:blue", "beta": "tab:orange", "gamma": "tab:green"}
fig, (left, right) = plt.subplots(1, 2, figsize=(7, 3))
for k, (name, colour) in enumerate(KEYED.items()):
    xs = [float(x) for x in range(1, 9)]
    left.plot(xs, [2.0 * k + 0.5 * x + (x * (k + 3)) % 0.7 for x in xs], "s", color=colour, label=name)
    right.plot(xs, [3.0 * k + 0.7 * x + (x * (k + 2)) % 0.6 for x in xs], "^", color=colour, mfc="none")
left.legend(loc="upper left")
left.set(xlabel="Size (kB)", ylabel="Time (s)")
right.set(xlabel="Depth (m)", ylabel="Rate (1/s)")
fig.tight_layout()
save(fig, "mpl-legend-of-next-panel")
