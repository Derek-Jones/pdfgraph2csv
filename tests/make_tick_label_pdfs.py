#!/usr/bin/env python3
"""Re-create the matplotlib test PDFs of tick labels in units of their own,
log axes of base 2 and e, step lines, censor and rug ticks, forest plots,
plain violins and polar bars in tests/data (needs matplotlib and numpy).

Tick labels: clock times (08:45), dates with times (01 Mar 06:00), degrees
and map coordinates (40°, 10°W, 56°N), decibels, currencies other than the
dollar, fractions and multiples of pi.  Each used to make a category axis,
every point given its nearest label (claude/unsupported-formats.md).

The values plotted are the ground truth written to the *.truth.csv files
next to the PDFs, in the order the program writes its rows (graph by
graph, in increasing x), so these cases test true values, not snapshots.
Only needed if the files are lost; the committed PDFs are the test inputs.
"""
import csv
import datetime as dt
import math
import os
from fractions import Fraction

import matplotlib

matplotlib.use("pdf")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.ticker import FixedLocator, FuncFormatter, MultipleLocator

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


X = [1, 2, 3, 4, 5, 6, 7, 8]
Y = [3.0, 5.0, 2.0, 7.0, 4.0, 6.0, 8.0, 1.0]
rng = np.random.default_rng(7)

# clock times: points every 45 minutes from 08:00, labels HH:MM; the value
# is in hours (08:45 is 8.75)
T0 = dt.datetime(2024, 1, 1, 8)  # noqa: DTZ001 - local clock times, as plotted
TS = [T0 + dt.timedelta(minutes=45 * i) for i in range(8)]
fig, ax = plt.subplots()
ax.plot(TS, Y, "o")
ax.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))
save(fig, "mpl-tick-clock")
truth("mpl-tick-clock", [(1, 1, 8 + 0.75 * i, y) for i, y in enumerate(Y)])

# hours of the clock with am and pm (6 AM ... 6 PM): "6 PM" is 18, not 6
# picometres
HRS = [6.5, 7.25, 9.0, 10.75, 12.5, 14.0, 15.5, 17.75]
fig, ax = plt.subplots()
ax.plot(HRS, Y, "o")
ax.set_xlim(6, 18)
ax.xaxis.set_major_locator(FixedLocator([6, 9, 12, 15, 18]))
ax.xaxis.set_major_formatter(FuncFormatter(
    lambda v, p: f'{(int(v) - 1) % 12 + 1} {("AM" if v < 12 else "PM")}'))
save(fig, "mpl-tick-ampm")
truth("mpl-tick-ampm", [(1, 1, h, y) for h, y in zip(HRS, Y)])

# a linear axis labelled at powers of ten (1, 10, 100, 1000 on 0 .. 1100),
# with tick marks and with labels alone: no log axis, no categories
DEC = [143.0, 341.0, 517.0, 682.0, 968.0]
with PdfPages(os.path.join(DATA, "mpl-linear-decades.pdf"), metadata=META) as pdf:
    for length in (3.5, 0):
        fig, ax = plt.subplots()
        ax.plot(DEC, Y[:5], "o")
        ax.set_xlim(0, 1100)
        ax.xaxis.set_major_locator(FixedLocator([1, 10, 100, 1000]))
        ax.tick_params(axis="x", length=length)
        pdf.savefig(fig)
        plt.close(fig)
truth("mpl-linear-decades", [(p, 1, x, y) for p in (1, 2) for x, y in zip(DEC, Y)])

# dates with times and no year ("01 Mar 06:00"): the value is the day of
# the year plus the fraction of the day (1 March is day 60)
DAYS = [dt.datetime(2024, 3, 1) + dt.timedelta(hours=5 * i) for i in range(8)]  # noqa: DTZ001 - local times, as plotted
fig, ax = plt.subplots()
ax.plot(DAYS, Y, "s")
ax.xaxis.set_major_formatter(mdates.DateFormatter("%d %b %H:%M"))
fig.autofmt_xdate()
save(fig, "mpl-tick-datetime")
truth("mpl-tick-datetime", [(1, 1, 60 + 5 * i / 24, y) for i, y in enumerate(Y)])

# degrees: angles 0 to 360 with points between the ticks
ANG = [15.0, 40.0, 95.0, 130.0, 200.0, 250.0, 305.0, 350.0]
fig, ax = plt.subplots()
ax.plot(ANG, Y, "^")
ax.set_xlim(0, 360)
ax.xaxis.set_major_locator(MultipleLocator(60))
ax.xaxis.set_major_formatter(FuncFormatter(lambda v, p: f"{int(v)}°"))
save(fig, "mpl-tick-degrees")
truth("mpl-tick-degrees", [(1, 1, a, y) for a, y in zip(ANG, Y)])

# map coordinates: longitude 10°W ... 10°E (west negative), latitude °N
LON = sorted(round(float(v), 3) for v in rng.uniform(-9.5, 9.5, 8))
LAT = [round(float(v), 3) for v in rng.uniform(41, 59, 8)]
fig, ax = plt.subplots()
ax.plot(LON, LAT, "o")
ax.set_xlim(-10, 10)
ax.set_ylim(40, 60)
ax.xaxis.set_major_locator(MultipleLocator(5))
ax.yaxis.set_major_locator(MultipleLocator(5))
ax.xaxis.set_major_formatter(FuncFormatter(
    lambda v, p: f'{int(abs(v))}°{("W" if v < 0 else "E" if v > 0 else "")}'))
ax.yaxis.set_major_formatter(FuncFormatter(lambda v, p: f"{int(v)}°N"))
save(fig, "mpl-tick-latlon")
truth("mpl-tick-latlon", [(1, 1, a, b) for a, b in zip(LON, LAT)])

# decibels: -42 to -3 dB, labels "-40 dB"
DB = [-12.5, -27.0, -3.5, -41.0, -18.25, -33.0, -8.0, -22.75]
fig, ax = plt.subplots()
ax.plot(X, DB, "D")
ax.yaxis.set_major_formatter(FuncFormatter(lambda v, p: f"{int(v)} dB"))
save(fig, "mpl-tick-decibels")
truth("mpl-tick-decibels", [(1, 1, float(x), y) for x, y in zip(X, DB)])

# currencies: euros on y, pounds on x (two graphs on one page)
EUR = [130.0, 455.0, 210.0, 725.0, 380.0, 615.0, 840.0, 95.0]
GBP = [1250.0, 2400.0, 3100.0, 4750.0, 5200.0, 6900.0, 7350.0, 8800.0]
fig, (a1, a2) = plt.subplots(1, 2, figsize=(9, 4))
a1.plot(X, EUR, "o")
a1.yaxis.set_major_formatter(FuncFormatter(lambda v, p: f"€{int(v)}"))
a2.plot(GBP, Y, "s")
a2.xaxis.set_major_formatter(FuncFormatter(lambda v, p: f"£{int(v)}"))
a2.tick_params(axis="x", labelrotation=45)
fig.tight_layout()
save(fig, "mpl-tick-currency")
truth("mpl-tick-currency", [(1, 1, float(x), y) for x, y in zip(X, EUR)] +
      [(1, 2, x, y) for x, y in zip(GBP, Y)])

# fractions: probabilities labelled 1/10, 1/5, 3/10 ...
PR = [0.15, 0.32, 0.47, 0.08, 0.66, 0.73, 0.28, 0.55]
fig, ax = plt.subplots()
ax.plot(X, PR, "o")
ax.set_ylim(0, 0.8)
ax.yaxis.set_major_locator(MultipleLocator(0.1))
ax.yaxis.set_major_formatter(FuncFormatter(lambda v, p: str(Fraction(v).limit_denominator(10))))
save(fig, "mpl-tick-fractions")
truth("mpl-tick-fractions", [(1, 1, float(x), y) for x, y in zip(X, PR)])

# multiples of pi: a phase from 0 to 2 pi, ticks every pi/2
PH = [0.3, 1.1, 1.9, 2.6, 3.5, 4.2, 5.0, 5.9]
fig, ax = plt.subplots()
ax.plot(PH, np.sin(PH), "o")
ax.set_xlim(0, 2 * math.pi)
ax.xaxis.set_major_locator(FixedLocator([k * math.pi / 2 for k in range(5)]))
ax.xaxis.set_major_formatter(FuncFormatter(
    lambda v, p: ["0", "π/2", "π", "3π/2", "2π"][int(round(v / (math.pi / 2)))]))  # noqa: RUF046 - matplotlib passes numpy floats
save(fig, "mpl-tick-pi")
truth("mpl-tick-pi", [(1, 1, x, float(math.sin(x))) for x in PH])

# log axes of base 2 (labels 2^n) and of base e (labels e^n, e written
# 2.718281828459045 by matplotlib)
L2 = [3.0, 5.0, 12.0, 20.0, 40.0, 70.0, 100.0, 1.5]
fig, ax = plt.subplots()
ax.plot(X, L2, "o")
ax.set_yscale("log", base=2)
save(fig, "mpl-log2")
truth("mpl-log2", [(1, 1, float(x), y) for x, y in zip(X, L2)])
LE = [1.5, 4.0, 9.0, 20.0, 2.5, 12.0]
fig, ax = plt.subplots()
ax.plot([1, 2, 3, 4, 5, 6], LE, "s")
ax.set_yscale("log", base=math.e)
save(fig, "mpl-loge")
truth("mpl-loge", [(1, 1, float(x), y) for x, y in zip([1, 2, 3, 4, 5, 6], LE)])

# step lines: "post" (each value held from its x) and "pre" (held up to
# it); one point per value
fig, (a1, a2) = plt.subplots(1, 2, figsize=(9, 4))
a1.step(X, Y, where="post")
a2.step(X, Y, where="pre", color="C1")
fig.tight_layout()
save(fig, "mpl-steps")
truth("mpl-steps", [(1, 1, float(x), y) for x, y in zip(X, Y)] + [(1, 2, float(x), y) for x, y in zip(X, Y)])

# a histogram drawn as its outline only: each bin's middle and count
HV = rng.normal(0, 1, 400)
counts, edges = np.histogram(HV, bins=12, range=(-3, 3))
fig, ax = plt.subplots()
ax.hist(HV, bins=12, range=(-3, 3), histtype="step")
save(fig, "mpl-hist-step")
truth("mpl-hist-step", [(1, 1, float((a + b) / 2), float(c)) for a, b, c in zip(edges, edges[1:], counts)])

# a Kaplan-Meier curve with censor ticks ("|") on its levels: the curve's
# values (one per level, and its end) and the censored times
KT = [0.0, 2.0, 4.0, 5.0, 7.0, 9.0, 12.0]
KS = [1.0, 0.9, 0.8, 0.75, 0.6, 0.5, 0.4]
CENS = [3.0, 6.0, 10.5]


def km_at(t):
    return [s for k, s in zip(KT, KS) if k <= t][-1]


fig, ax = plt.subplots()
ax.step(KT, KS, where="post")
ax.plot(CENS, [km_at(t) for t in CENS], "|", ms=10, color="C0")
ax.set_ylim(0, 1.05)
save(fig, "mpl-kaplan-meier")
truth("mpl-kaplan-meier", sorted([(1, 1, "line", k, s) for k, s in zip(KT, KS)] +
                                 [(1, 1, "tick", t, km_at(t)) for t in CENS], key=lambda r: r[3]),
      ("page", "graph", "symbol", "x_coord", "y_coord"))

# a rug (event) plot: one row of 15 ticks at uneven times
EV = sorted(round(float(v), 4) for v in rng.uniform(0.5, 9.5, 15))
fig, ax = plt.subplots()
ax.eventplot([EV], lineoffsets=1, linelengths=0.3)
ax.set_xlim(0, 10)
ax.set_ylim(0, 2)
save(fig, "mpl-rug")
truth("mpl-rug", [(1, 1, "tick", t, 1.0) for t in EV], ("page", "graph", "symbol", "x_coord", "y_coord"))

# a forest plot: odds ratios on a narrow log axis labelled "6 x 10^-1" and
# "10^0" (minor ticks between), study names on y, horizontal intervals
OR = [0.82, 1.21, 0.95, 1.48, 0.71]
STUDIES = ["Study A", "Study B", "Study C", "Study D", "Pooled"]
fig, ax = plt.subplots()
ax.errorbar(OR, range(5), xerr=[[0.15] * 5, [0.25] * 5], fmt="s", capsize=3)
ax.axvline(1, ls="--", c="grey")
ax.set_yticks(range(5))
ax.set_yticklabels(STUDIES)
ax.set_xscale("log")
save(fig, "mpl-forest")
truth("mpl-forest", sorted([(1, 1, o, s) for o, s in zip(OR, STUDIES)]))

# violins with a bar, caps and a median (matplotlib's violinplot), upright
# and lying: each violin's minimum, median and maximum
VD = [rng.normal(m, 1, 60) for m in (1.0, 3.0, 2.0)]
fig, ax = plt.subplots()
ax.violinplot(VD, showmedians=True)
save(fig, "mpl-violin-upright")
truth("mpl-violin-upright", [r for k, d in enumerate(VD, 1) for r in
                             ((1, 1, "box-min", float(k), float(d.min())),
                              (1, 1, "box-median", float(k), float(np.median(d))),
                              (1, 1, "box-max", float(k), float(d.max())))],
      ("page", "graph", "symbol", "x_coord", "y_coord"))
fig, ax = plt.subplots()
ax.violinplot(VD, showmedians=True, orientation="horizontal")
save(fig, "mpl-violin-lying")
truth("mpl-violin-lying", sorted([r for k, d in enumerate(VD, 1) for r in
                                  ((1, 1, "box-min", float(d.min()), float(k)),
                                   (1, 1, "box-median", float(np.median(d)), float(k)),
                                   (1, 1, "box-max", float(d.max()), float(k)))], key=lambda r: r[3]),
      ("page", "graph", "symbol", "x_coord", "y_coord"))

# polar bars (a rose): each sector's angle (degrees) and value
PA = [0, 45, 90, 135, 180, 225, 270, 315]
PV = [3.0, 5.0, 2.0, 7.0, 4.0, 6.0, 8.0, 1.0]
fig = plt.figure()
ax = fig.add_subplot(projection="polar")
ax.bar(np.radians(PA), PV, width=0.6)
save(fig, "mpl-polar-bars")
truth("mpl-polar-bars", [(1, 1, "bar", float(a), v) for a, v in zip(PA, PV)],
      ("page", "graph", "symbol", "x_coord", "y_coord"))

# labels turned about their middles (matplotlib's own way, ha = "center"),
# no tick marks: their middles mark the places, not their ends (these up to
# 2.5% of the axis off); the names on a plot so narrow that the last one's
# end stands past the axis
TX, TY = [156.0, 372.0, 564.0, 744.0, 1056.0], [2.0, 5.0, 3.0, 7.0, 6.0]
fig, ax = plt.subplots()
ax.plot(TX, TY, "o")
ax.set_xlim(0, 1200)
ax.set_xticks(range(0, 1201, 200))
ax.tick_params(axis="x", length=0, rotation=45)
save(fig, "mpl-middle-turned-numbers")
truth("mpl-middle-turned-numbers", [(1, 1, x, y) for x, y in zip(TX, TY)])
TN = ["Go", "Kotlin", "C", "JavaScript", "R", "TypeScript", "Ada", "Objective-C"]
fig, ax = plt.subplots(figsize=(2.2, 4.8), layout="tight")
ax.plot(TN, Y, "o")
ax.tick_params(axis="x", length=0, rotation=45, labelsize=8)
save(fig, "mpl-middle-turned-names")
truth("mpl-middle-turned-names", [(1, 1, n, y) for n, y in zip(TN, Y)])
