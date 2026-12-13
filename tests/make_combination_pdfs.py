#!/usr/bin/env python3
"""Re-create the matplotlib test PDFs that combine features the graph steps
handle apart (needs matplotlib and numpy): a broken y axis over a log x
axis with turned labels, an inset with a log scale in a linear plot, x
labels drawn as outlines turned 60 degrees, a 2 x 2 grid with turned
labels; strip-named facets each with a broken y axis, plain labels turned
30 degrees on log-log axes, twin scales (linear and log) coloured as their
series, a 2 x 2 facet_wrap on a log scale, bars on a log scale with turned
names, and an inset in each panel of a grid.  Features meeting is where
the graph steps have failed (claude/restructure-proposal-2026-12-10.md).

The values plotted are the ground truth written to the *.truth.csv files
next to the PDFs (one a graph), in the order the program writes its rows (graph by
graph, in increasing x).  Only needed if the files are lost; the committed
PDFs are the test inputs.
"""
import csv
import os

import matplotlib

matplotlib.use("pdf")
import matplotlib.pyplot as plt
from matplotlib.font_manager import FontProperties
from matplotlib.patches import PathPatch
from matplotlib.textpath import TextPath
from matplotlib.ticker import NullFormatter
from matplotlib.transforms import Affine2D, IdentityTransform

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
plt.rcParams["pdf.compression"] = 6
META = {"CreationDate": None, "Producer": None}


def save(fig, name):
    fig.savefig(os.path.join(DATA, name + ".pdf"), metadata=META)
    plt.close(fig)


def truth(name, rows, cols=("page", "graph", "x_coord", "y_coord")):
    """rows: (page, graph, x, y) in the program's row order (or the
    columns `cols`), written one file a graph (NAME.truth_PAGE_GRAPH.csv),
    as the program writes them."""
    by: dict = {}
    for r in rows:
        by.setdefault((r[0], r[1]), []).append(r)
    for (p, g), rs in by.items():
        with open(os.path.join(DATA, f"{name}.truth_{p}_{g}.csv"), "w", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(cols)
            for r in rs:
                w.writerow([repr(v) if isinstance(v, float) else str(v) for v in r])


# --- a broken y axis over a log x axis, x labels turned 45 degrees ---------
BROKEN = [(0.001, 2.0), (0.003, 5.0), (0.01, 8.0), (0.03, 93.0), (0.1, 4.0), (0.3, 97.0), (1.0, 6.0)]
fig, (top, low) = plt.subplots(2, 1, sharex=True, figsize=(5, 4), gridspec_kw={"height_ratios": [1, 1], "hspace": 0.08})
for ax in (top, low):
    ax.plot([x for x, _ in BROKEN], [y for _, y in BROKEN], "o", color="tab:red")
    ax.set_xscale("log")
top.set_ylim(90, 100)
low.set_ylim(0, 10)
top.spines["bottom"].set_visible(False)
low.spines["top"].set_visible(False)
top.tick_params(bottom=False, labelbottom=False)
low.set_xticks([0.001, 0.01, 0.1, 1.0])
low.set_xticklabels(["0.001", "0.01", "0.1", "1"], rotation=45, ha="right")
low.xaxis.set_minor_formatter(NullFormatter())
d = 0.015
kw = {"transform": top.transAxes, "color": "k", "clip_on": False, "linewidth": 0.8}
top.plot((-d, +d), (-d, +d), **kw)
top.plot((1 - d, 1 + d), (-d, +d), **kw)
kw["transform"] = low.transAxes
low.plot((-d, +d), (1 - d, 1 + d), **kw)
low.plot((1 - d, 1 + d), (1 - d, 1 + d), **kw)
save(fig, "mpl-combo-broken-log")
truth("mpl-combo-broken-log", [(1, 1, x, y) for x, y in BROKEN])

# --- a linear plot with an inset of a log scale ---------------------------
MAIN = [(1.0, 3.0), (2.0, 7.0), (3.0, 4.0), (4.0, 9.0), (5.0, 6.0)]
INSET = [(0.5, 10.0), (1.0, 300.0), (1.5, 2000.0)]
fig, ax = plt.subplots(figsize=(5, 4))
ax.plot([x for x, _ in MAIN], [y for _, y in MAIN], "s", color="tab:blue")
ax.set_xlim(0, 6)
ax.set_ylim(0, 20)
ins = ax.inset_axes([0.55, 0.55, 0.4, 0.4])
ins.plot([x for x, _ in INSET], [y for _, y in INSET], "^", color="tab:green")
ins.set_yscale("log")
ins.set_xlim(0, 2)
ins.set_ylim(1, 10000)
save(fig, "mpl-combo-inset-log")
truth("mpl-combo-inset-log", [(1, 1, x, y) for x, y in MAIN] + [(1, 2, x, y) for x, y in INSET])

# --- x labels drawn as outlines turned 60 degrees, on a log scale ---------
OUTL = [(1e-5, 12.0), (1e-4, 30.0), (1e-3, 18.0), (1e-2, 45.0), (1e-1, 25.0)]
fig, ax = plt.subplots(figsize=(5, 4), dpi=72)
fig.subplots_adjust(bottom=0.25)
ax.plot([x for x, _ in OUTL], [y for _, y in OUTL], "o", color="tab:purple")
ax.set_xscale("log")
ax.set_xlim(3e-6, 0.3)
ax.set_ylim(0, 50)
ticks = [1e-5, 1e-4, 1e-3, 1e-2, 1e-1]
ax.set_xticks(ticks)
ax.xaxis.set_major_formatter(NullFormatter())
ax.xaxis.set_minor_formatter(NullFormatter())
prop = FontProperties(family="DejaVu Sans", size=9)
for t in ticks:
    tp = TextPath((0, 0), f"{t:.1e}", prop=prop)
    ext = tp.get_extents()
    # (in points, figure dpi 72: the label's end at its tick, 6 pt below the
    # axis, turned 60 degrees about that end)
    px, py = ax.transData.transform((t, 0.0))
    tr = Affine2D().translate(-ext.x1, -ext.height / 2).rotate_deg(60).translate(px, py - 6)
    fig.add_artist(PathPatch(tr.transform_path(tp), facecolor="black", lw=0, transform=IdentityTransform()))
save(fig, "mpl-combo-outlined-slanted")
truth("mpl-combo-outlined-slanted", [(1, 1, x, y) for x, y in OUTL])

# --- a 2 x 2 grid sharing its scales, x labels turned 60 degrees -----------
GRID = {(0, 0): [(10.0, 1.0), (20.0, 3.0), (30.0, 2.0)], (0, 1): [(10.0, 4.0), (20.0, 2.5), (30.0, 5.0)],
        (1, 0): [(10.0, 0.5), (20.0, 4.5), (30.0, 3.5)], (1, 1): [(10.0, 2.0), (20.0, 1.5), (30.0, 4.0)]}
fig, axs = plt.subplots(2, 2, sharex=True, sharey=True, figsize=(5, 4.5))
fig.subplots_adjust(bottom=0.2)
for (r, c), pts in GRID.items():
    axs[r][c].plot([x for x, _ in pts], [y for _, y in pts], "D", color="tab:orange")
    axs[r][c].set_xlim(5, 35)
    axs[r][c].set_ylim(0, 6)
for c in (0, 1):
    axs[1][c].set_xticks([10, 20, 30])
    axs[1][c].set_xticklabels(["10.0", "20.0", "30.0"], rotation=60, ha="right")
save(fig, "mpl-combo-grid-slanted")
truth("mpl-combo-grid-slanted", [(1, n, x, y) for n, k in enumerate(((0, 0), (0, 1), (1, 0), (1, 1)), 1) for x, y in GRID[k]])


def strip(ax, name):
    """A ggplot-like strip over a panel: a light grey box holding its name."""
    from matplotlib.patches import Rectangle
    ax.add_patch(Rectangle((0, 1.0), 1, 0.12, transform=ax.transAxes, facecolor="0.85", edgecolor="none",
                           clip_on=False))
    ax.text(0.5, 1.06, name, transform=ax.transAxes, ha="center", va="center", fontsize=8)


def broken_pair(top, low, lo, hi):
    """Two stacked axes drawn as one broken y axis (matplotlib's recipe)."""
    top.set_ylim(*hi)
    low.set_ylim(*lo)
    top.spines["bottom"].set_visible(False)
    low.spines["top"].set_visible(False)
    top.tick_params(bottom=False, labelbottom=False)
    d = 0.015
    kw = {"transform": top.transAxes, "color": "k", "clip_on": False, "linewidth": 0.8}
    top.plot((-d, +d), (-d, +d), **kw)
    top.plot((1 - d, 1 + d), (-d, +d), **kw)
    kw["transform"] = low.transAxes
    low.plot((-d, +d), (1 - d, 1 + d), **kw)
    low.plot((1 - d, 1 + d), (1 - d, 1 + d), **kw)


# --- two strip-named facet panels side by side, each y axis broken ---------
FB = {"North": [(1.0, 2.0), (2.0, 95.0), (3.0, 6.0), (4.0, 92.0)],
      "South": [(1.0, 7.0), (2.0, 3.0), (3.0, 98.0), (4.0, 5.0)]}
fig = plt.figure(figsize=(6, 4))
gs = fig.add_gridspec(2, 2, hspace=0.08, wspace=0.3)
for c, (name, pts) in enumerate(FB.items()):
    top, low = fig.add_subplot(gs[0, c]), fig.add_subplot(gs[1, c])
    for ax in (top, low):
        ax.plot([x for x, _ in pts], [y for _, y in pts], "o", color="tab:red")
        ax.set_xlim(0.5, 4.5)
    broken_pair(top, low, (0, 10), (90, 100))
    low.set_xticks([1, 2, 3, 4])
    strip(top, name)
save(fig, "mpl-combo-facet-broken")
# (each panel's strip name in the top column, as a strip over a panel is
# written: the user's rule, ICSE24_Extrapolation-009)
truth("mpl-combo-facet-broken", [(1, g, x, name, y) for g, (name, pts) in enumerate(FB.items(), 1)
                                 for x, y in pts], ("page", "graph", "x_coord", "x_top_coord", "y_coord"))

# --- a log-log scatter whose x labels (plain text) are turned 30 degrees ----
SL = [(2.0, 0.05), (20.0, 0.4), (200.0, 3.0), (2000.0, 40.0), (20000.0, 300.0)]
fig, ax = plt.subplots(figsize=(5, 4))
fig.subplots_adjust(bottom=0.2)
ax.plot([x for x, _ in SL], [y for _, y in SL], "v", color="tab:brown")
ax.set_xscale("log")
ax.set_yscale("log")
ax.set_xlim(1, 1e5)
ax.set_ylim(0.01, 1000)
ax.set_xticks([1, 10, 100, 1000, 10000, 100000])
ax.set_xticklabels(["1", "10", "100", "1000", "10000", "100000"], rotation=30, ha="right")
ax.xaxis.set_minor_formatter(NullFormatter())
save(fig, "mpl-combo-slanted-log")
truth("mpl-combo-slanted-log", [(1, 1, x, y) for x, y in SL])

# --- one x axis, a linear scale on the left and a log scale on the right,
# each scale coloured as its series ------------------------------------------
TL_LEFT = [(1.0, 10.0), (2.0, 25.0), (3.0, 15.0), (4.0, 35.0)]
TL_RIGHT = [(1.5, 3.0), (2.5, 300.0), (3.5, 30000.0)]
fig, ax = plt.subplots(figsize=(5, 4))
ax.plot([x for x, _ in TL_LEFT], [y for _, y in TL_LEFT], "o", color="tab:blue", label="count")
ax.set_xlim(0, 5)
ax.set_ylim(0, 40)
ax2 = ax.twinx()
ax2.plot([x for x, _ in TL_RIGHT], [y for _, y in TL_RIGHT], "s", color="tab:red", label="size")
ax2.set_yscale("log")
ax2.set_ylim(1, 1e5)
# (each scale's labels and title in its series' colour, as matplotlib's
# twinx example draws them: what tells which scale a series is read on)
ax.set_ylabel("count", color="tab:blue")
ax.tick_params(axis="y", labelcolor="tab:blue")
ax2.set_ylabel("size", color="tab:red")
ax2.tick_params(axis="y", labelcolor="tab:red")
save(fig, "mpl-combo-twin-log")
# (the right scale's values in its column, named by its title "size":
# the user's rule, 2026-12-12)
truth("mpl-combo-twin-log", [(1, 1, x, "", y) if (x, y) in TL_RIGHT else (1, 1, x, y, "")
                             for _, _, x, y in sorted([(1, 1, x, y) for x, y in TL_LEFT + TL_RIGHT])],
      ("page", "graph", "x_coord", "y_coord", "size"))

# --- a 2 x 2 grid of strip-named panels on one log y scale -----------------
FL = {"a": [(1.0, 2.0), (2.0, 50.0), (3.0, 700.0)], "b": [(1.0, 9.0), (2.0, 4.0), (3.0, 90.0)],
      "c": [(1.0, 300.0), (2.0, 20.0), (3.0, 5.0)], "d": [(1.0, 60.0), (2.0, 600.0), (3.0, 8.0)]}
fig, axs = plt.subplots(2, 2, sharex=True, sharey=True, figsize=(5, 4.5))
# (as ggplot's facet_wrap: each upper panel ends a few points above the
# strip of the panel under it)
fig.subplots_adjust(hspace=0.16)
for k, (name, pts) in enumerate(FL.items()):
    ax = axs[k // 2][k % 2]
    ax.plot([x for x, _ in pts], [y for _, y in pts], "o", color="tab:green")
    ax.set_yscale("log")
    ax.set_ylim(1, 1000)
    ax.set_xlim(0.5, 3.5)
    ax.yaxis.set_minor_formatter(NullFormatter())
    strip(ax, name)
save(fig, "mpl-combo-facet-log")
# (strip-named panels on shared scales are one graph, as the user counts a
# lattice: 460-066; each strip's name in the top column - the user's
# rule, BayesianModelsCog_ReverseEngMind-505)
truth("mpl-combo-facet-log", [(1, 1, x, name, y) for name, pts in FL.items() for x, y in pts],
      ("page", "graph", "x_coord", "x_top_coord", "y_coord"))

# --- bars on a log y scale, category names turned 45 degrees ---------------
BL = [("alpha", 3.0), ("beta", 40.0), ("gamma", 500.0), ("delta", 7.0), ("epsilon", 2000.0)]
fig, ax = plt.subplots(figsize=(5, 4))
fig.subplots_adjust(bottom=0.25)
ax.bar(range(len(BL)), [v for _, v in BL], color="tab:cyan", bottom=1.0)
ax.set_yscale("log")
ax.set_ylim(1, 10000)
ax.set_xticks(range(len(BL)))
ax.set_xticklabels([n for n, _ in BL], rotation=45, ha="right")
save(fig, "mpl-combo-bars-slanted-log")
truth("mpl-combo-bars-slanted-log", [(1, 1, n, v + 1.0) for n, v in BL])

# --- a 1 x 2 grid, each panel with an inset --------------------------------
GI_MAIN = [[(1.0, 2.0), (2.0, 6.0), (3.0, 4.0)], [(1.0, 8.0), (2.0, 3.0), (3.0, 7.0)]]
GI_INSET = [[(0.2, 0.5), (0.8, 0.9)], [(0.3, 0.1), (0.7, 0.6)]]
fig, axs = plt.subplots(1, 2, figsize=(6, 3.5))
for k, ax in enumerate(axs):
    ax.plot([x for x, _ in GI_MAIN[k]], [y for _, y in GI_MAIN[k]], "o", color="tab:blue")
    ax.set_xlim(0, 4)
    ax.set_ylim(0, 20)
    ins = ax.inset_axes([0.5, 0.55, 0.45, 0.4])
    ins.plot([x for x, _ in GI_INSET[k]], [y for _, y in GI_INSET[k]], "^", color="tab:green")
    ins.set_xlim(0, 1)
    ins.set_ylim(0, 1)
save(fig, "mpl-combo-grid-inset")
truth("mpl-combo-grid-inset", [(1, 1, x, y) for x, y in GI_MAIN[0]] + [(1, 2, x, y) for x, y in GI_INSET[0]] +
      [(1, 3, x, y) for x, y in GI_MAIN[1]] + [(1, 4, x, y) for x, y in GI_INSET[1]])

# --- a scatter whose y ticks carry no labels (y unknown: NA) ---------------
# (the user asked for NA where one axis of a scatter plot of more than four
# points cannot be read; the panel of three points beside it is no graph)
UY = [(1.0, 3.0), (2.0, 7.0), (3.0, 4.0), (4.0, 9.0), (5.0, 2.0), (6.0, 6.0), (7.0, 8.0), (8.0, 5.0)]
UY3 = [(1.0, 3.0), (2.0, 7.0), (3.0, 4.0)]
fig, (ax, ax3) = plt.subplots(1, 2, figsize=(7, 3.5))
fig.subplots_adjust(wspace=0.35)
for a, pts in ((ax, UY), (ax3, UY3)):
    a.plot([x for x, _ in pts], [y for _, y in pts], "o", color="tab:purple")
    a.set_xlim(0, 9)
    a.set_ylim(0, 10)
    a.yaxis.set_major_formatter(NullFormatter())
save(fig, "mpl-combo-unread-y")
truth("mpl-combo-unread-y", [(1, 1, x, "NA") for x, _ in UY])
