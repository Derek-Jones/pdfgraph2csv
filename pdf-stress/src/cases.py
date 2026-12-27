"""cases.py: turn one assignment of factor values into a case (SPEC.md
sections 4.3 and 6): the data the renderer draws ("data") and the truth,
in pdfgraph2csv's own output terms ("expect").

Everything is derived from the seed and the assignment, so a case id (the
SHA-1 of the canonical case) is the same on every machine.
"""
from __future__ import annotations

import calendar
import datetime
import hashlib
import json
import math
import random
from collections.abc import Sequence
from typing import Any

import dims
from compare import OUTLINING_ROUTES

Row = dict[str, Any]

WORDS = ["Ant", "Bee", "Cat", "Dog", "Eel", "Fox", "Gnu", "Hen", "Ibis", "Jay", "Kiwi", "Lynx",
         "Mole", "Newt", "Owl", "Pig", "Quail", "Rat", "Seal", "Toad", "Urial", "Vole", "Wasp",
         "Yak", "Zebu", "Asp", "Boar", "Crab", "Deer", "Emu", "Frog", "Goat", "Hare", "Ibex",
         "Kudu", "Lark", "Mink", "Nene", "Orca", "Puma"]
SERIES_WORDS = ["alpha", "beta", "gamma", "delta", "epsilon", "zeta", "eta", "theta"]
NONASCII = ["δ-shift", "naïve", "μ-ops", "Éclair", "ﬁeld", "eﬀect", "Größe", "café", "Ωmega",
            "ångström", "señal", "Zürich"]
TAB10 = ["#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd", "#8c564b", "#e377c2",
         "#7f7f7f", "#bcbd22", "#17becf"]
GREYS = ["#000000", "#555555", "#888888", "#aaaaaa", "#333333", "#777777", "#999999", "#bbbbbb"]
SAMPLES = 64          # values per box, violin or letter-value plot (k_depth tukey: lv-8, lv-16)


def _sig(v: float, digits: int) -> float:
    if v == 0 or not math.isfinite(v):
        return v
    return round(v, digits - 1 - math.floor(math.log10(abs(v))))


ZERO_SHARE = 1 / 3      # values=zeros: a third of the values are 0


class Gen:
    """Draws the numbers of one case."""

    def __init__(self, a: dict[str, str], seed: int) -> None:
        # (factors added later leave the numbers as they were at their
        # default: dims.LATER_FACTORS)
        keyed = {f: v for f, v in a.items() if not (f in dims.LATER_FACTORS and v == dims.DEFAULT[f])}
        key = json.dumps([seed, keyed], sort_keys=True).encode()
        self.r = random.Random(int(hashlib.sha1(key).hexdigest()[:15], 16))
        self.a = a
        self.x_run: tuple[float, float] | None = None

    def value(self, scale: str | None = None) -> float:
        a, r = self.a, self.r
        scale = scale or a["scale"]
        if scale == "log":
            return _sig(10 ** r.uniform(-1, 3), 3)
        if scale == "pct":
            return round(r.uniform(2, 98), 1)
        kind = a["values"]
        if kind == "int":
            v = float(r.randint(1, 100))
        elif kind == "dec4":
            v = _sig(r.uniform(1, 1000), 4)
        elif kind == "signed":
            v = round(r.uniform(-50, 50), 2)
        elif kind == "tiny":
            v = _sig(r.uniform(1, 100), 3) * 1e-6
        elif kind == "zeros":
            # (a third of them 0: 3650212.3652114-012's, I4R-DP107-120's bars)
            v = 0.0 if r.random() < ZERO_SHARE else _sig(r.uniform(1, 100), 2)
        elif kind == "huge":
            v = _sig(r.uniform(1, 100), 3) * 1e9
        else:   # dec2, const
            v = _sig(r.uniform(1, 100), 2)
        if scale == "mult":
            v = _sig(v * 1e6, 4)
        return v

    def values(self, n: int, scale: str | None = None) -> list[float]:
        if self.a["values"] == "const" and (scale or self.a["scale"]) not in ("log", "pct"):
            v = self.value(scale)
            return [v] * n
        return [self.value(scale) for _ in range(n)]

    def positive(self, n: int) -> list[float]:
        return [abs(v) if v != 0 else 1.0 for v in self.values(n)]

    def xs(self, n: int, sorted_: bool) -> list[float]:
        if sorted_:
            step = self.r.choice([1.0, 0.5, 2.0, 10.0])
            start = self.r.choice([0.0, 1.0, 1990.0])
            if self.a.get("scales") == "fixed":
                # (panels on one x scale: every panel's positions those of
                # the first)
                if self.x_run is None:
                    self.x_run = (step, start)
                step, start = self.x_run
            return [start + i * step for i in range(n)]
        span = max(10.0, n * 2.0)
        pts = sorted({round(self.r.uniform(0, span), 1) for _ in range(n * 3)})
        self.r.shuffle(pts)
        return pts[:n]


def category_names(a: dict[str, str], n: int, r: random.Random) -> list[str]:
    kind = a["names"]
    if kind == "long":
        brk = "\n" if a.get("_long_drawn") == "wrap" else " "
        return [f"Configuration {WORDS[i % len(WORDS)]}{brk}with a rather long name" for i in range(n)]
    if kind == "multi":
        return ["%s\nsetting %d" % (WORDS[i % len(WORDS)], i + 1) for i in range(n)]
    if kind == "numeric":
        start = r.choice([1990, 2005, 2013])
        return [str(start + i) for i in range(n)]
    if kind == "nonascii":
        return [NONASCII[i % len(NONASCII)] + ("" if i < len(NONASCII) else str(i)) for i in range(n)]
    if kind == "range":
        return [f"{0.5 * i:g} to {0.5 * (i + 1):g}" for i in range(n)]
    return [WORDS[i % len(WORDS)] + ("" if i < len(WORDS) else str(i)) for i in range(n)]


def series_names(a: dict[str, str], s: int) -> list[str]:
    if a["lglabels"] == "numbers":
        return [str(s + 1 - i) for i in range(1, s + 1)]
    if a["lglabels"] == "long":
        return [f"Treatment arm {SERIES_WORDS[i]} (long name)" for i in range(s)]
    return SERIES_WORDS[:s]


def colours(a: dict[str, str], s: int) -> list[str] | None:
    if a["colour"] == "default":
        return None                     # the tool's own palette
    if a["colour"] == "grey":
        return GREYS[:s] + GREYS[: max(0, s - len(GREYS))]
    if a["colour"] == "black":
        return ["#000000"] * s
    if a["colour"] == "dupes":
        # (the third series in the first's colour: WRL-98-9-098's two whites)
        return [TAB10[0 if i == 2 else i % 10] for i in range(s)]
    return [TAB10[i % 10] for i in range(s)]


def decimal_year(d: datetime.date) -> float:
    dim = calendar.monthrange(d.year, d.month)[1]
    return d.year + (d.month - 1) / 12.0 + (d.day - 1) / (dim * 12.0)


# ------------------------------------------------------------- statistics
def quantile7(xs: Sequence[float], p: float) -> float:
    """R type 7, numpy's linear percentile."""
    s = sorted(xs)
    h = (len(s) - 1) * p
    lo = math.floor(h)
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (h - lo) * (s[hi] - s[lo])


def fivenum(xs: Sequence[float]) -> tuple[float, float, float, float, float]:
    """R's fivenum (Tukey hinges), used by boxplot.stats."""
    s = sorted(xs)
    n = len(s)
    n4 = math.floor((n + 3) / 2) / 2
    d = [1, n4, (n + 1) / 2, n + 1 - n4, n]
    out = [0.5 * (s[math.floor(x) - 1] + s[math.ceil(x) - 1]) for x in d]
    return out[0], out[1], out[2], out[3], out[4]


def box_stats(xs: Sequence[float], rule: str) -> dict[str, Any]:
    """Box statistics as the tool draws them.  rule: 'r' (boxplot.stats:
    Tukey hinges), 'type7' (matplotlib, ggplot2, seaborn: linear quantiles),
    whiskers to the furthest value within 1.5 IQR of the box."""
    if rule == "r":
        _mn, q1, med, q3, _mx = fivenum(xs)
    else:
        q1, med, q3 = quantile7(xs, 0.25), quantile7(xs, 0.5), quantile7(xs, 0.75)
    iqr = q3 - q1
    lo_lim, hi_lim = q1 - 1.5 * iqr, q3 + 1.5 * iqr
    inside = [x for x in xs if lo_lim <= x <= hi_lim]
    lo = min(inside) if inside else q1
    hi = max(inside) if inside else q3
    out = [x for x in xs if x < lo_lim or x > hi_lim]
    return {"min": lo, "q1": q1, "median": med, "q3": q3, "max": hi, "outliers": out}


def letter_values(xs: Sequence[float]) -> dict[str, Any]:
    """seaborn 0.13 boxenplot, k_depth "tukey"."""
    n = len(xs)
    k = max(int(math.log2(n)) - 3, 1)
    out: dict[str, Any] = {"q1": quantile7(xs, 0.25), "median": quantile7(xs, 0.5),
                           "q3": quantile7(xs, 0.75), "levels": []}
    for j in range(3, k + 2):
        p = 0.5 ** j
        out["levels"].append((2 ** j, quantile7(xs, p), quantile7(xs, 1 - p)))
    lo = quantile7(xs, 0.5 ** (k + 1))
    hi = quantile7(xs, 1 - 0.5 ** (k + 1))
    out["outliers"] = [x for x in xs if x < lo or x > hi]
    return out


def box_rule(route: str) -> str:
    # (lattice's bwplot uses boxplot.stats, as base R does)
    return "r" if route.startswith(("base-r", "lattice")) else "type7"


# ------------------------------------------------------------------ cases
def n_graphs(layout: str) -> int:
    return {"single": 1, "side2": 2, "stack2": 2, "grid2x2": 4, "grid3x3": 9, "inset": 2,
            "grid2x6": 12, "row-headings": 6, "facet-free": 3}[layout]


# panels of their own sizes or names, with no lattice expected of them
# (pdfpoints reads row-headings per row, facet-free as a grid of free
# columns: pdf-stress compares their values and words only)
NO_LATTICE_LAYOUTS = ("inset", "row-headings", "facet-free")


def _marker_symbol(a: dict[str, str], route: str) -> str:
    shape = a["shape"]
    if shape in ("plus", "cross"):
        return shape
    if shape == "star":
        return "%s-star" % ("filled" if a["fill"] == "filled" else "open")
    return "{}-{}".format("filled" if a["fill"] == "filled" else "open", shape)


INSET_X_FRAC = 0.5    # the inset stands over the main plot's right half (from 55% to 95% in every renderer)
INSET_Y_FRAC = 0.45   # and its top half (from 50%)
TITLE_IN = (0.5, 0.75)  # a title inside the plot stands in this corner: no point just before it, like a legend's key (0d2b5f33e412)
INSET_SQUEEZE = 0.4   # a point there is brought down to 40% of its height


def _clear_of_inset(xs: list[float], ys: list[float], log: bool = False,
                    corner: tuple[float, float] = (INSET_X_FRAC, INSET_Y_FRAC)) -> list[float]:
    """The main plot's values kept out from under its inset (the top right
    corner in every renderer): a point in the right half and top half is
    brought down to 40% of its height above the lowest.  An inset drawn
    over the main plot hides such a point, or, transparent (gnuplot's
    multiplot), shows it inside the inset's frame, where no reader can
    tell whose it is - pdf-stress bundle of 2026-12-18, seed 17,
    e8dfb03c3ef6's (8.4, 88) read as the inset's.  On a log scale the
    heights are those of the logs (pdf-stress bundle of 2026-12-21, seed
    20, d183bd1e2b02's 0.927 between 0.203 and 1.74, under the inset)."""
    if not xs or not ys:
        return ys
    if log:
        if any(v is not None and v <= 0 for v in ys):
            return ys
        logs = _clear_of_inset(xs, [None if v is None else math.log10(v) for v in ys], corner=corner)
        return [y if y is None or v == math.log10(y) else _sig(10 ** v, 3)
                for y, v in zip(ys, logs)]
    x0, x1 = min(xs), max(xs)
    vals = [v for v in ys if v is not None]
    if not vals or x1 <= x0:
        return ys
    y0, y1 = min(vals), max(vals)
    if y1 <= y0:
        return ys
    out = []
    for x, y in zip(xs, ys):
        if y is not None and (x - x0) > corner[0] * (x1 - x0) and (y - y0) > corner[1] * (y1 - y0):
            v = y0 + (y - y0) * INSET_SQUEEZE
            y = round(v) if isinstance(y, int) else round(v, 2)
        out.append(y)
    return out


def _graph(g: Gen, a: dict[str, str], route: str, gi: int) -> tuple[dict[str, Any], dict[str, Any]]:
    """The data of one graph, and its truth."""
    kind, r = a["kind"], g.r
    n = int(a["n"])
    if a["layout"] == "facet-free":
        n = max(1, n - 2 * gi)          # (each column narrower than the last: space = "free")
    s = int(a["series"]) if dims.relevant(kind, "series") else 1
    lay = dims.KINDS[kind][1]
    names = series_names(a, s)
    cats = category_names(a, n, r) if lay in ("cat", "hcat", "grid") else []
    gd: dict[str, Any] = {"series": [], "categories": cats}
    rows: list[Row] = []
    yscale = a["scale"] if dims.relevant(kind, "scale") else "lin"
    gd["yscale"] = yscale
    gd["xscale"] = "date" if yscale == "date" else "lin"
    if yscale == "date":
        gd["yscale"] = "lin"
    x_axis = "category" if lay in ("cat", "grid") else ("date" if gd["xscale"] == "date" else "numeric")
    y_axis = "category" if lay in ("hcat", "grid") else ("log" if yscale == "log" else "numeric")
    if kind in ("hbar", "arrow", "dumbbell"):
        x_axis, y_axis = ("log" if yscale == "log" else "numeric"), "category"
    sym = _marker_symbol(a, route)
    special = a["special"] if dims.relevant(kind, "special") else "none"

    def put(row: Row) -> None:
        rows.append(row)

    if kind in ("sc", "ln", "lm", "step", "eb", "rast"):
        sorted_x = kind != "sc"
        shared_x = g.xs(n, True) if sorted_x else None     # lines of one graph share their x positions
        for si in range(s):
            xs = list(shared_x) if shared_x is not None else g.xs(n, False)
            ys = g.values(n, yscale if yscale != "date" else "lin")
            if a["layout"] == "inset" and gi == 0 and yscale in ("lin", "log") and gd["xscale"] != "date":
                ys = _clear_of_inset(xs, ys, log=yscale == "log")
            elif a["overlay"] == "title-in" and yscale in ("lin", "log") and gd["xscale"] != "date":
                ys = _clear_of_inset(xs, ys, log=yscale == "log", corner=TITLE_IN)
            right = a["side"] == "twin" and si % 2 == 1
            if right:      # a second scale: values ten times those on the left
                ys = [_sig(v * 10, 4) for v in ys]
            if gd["xscale"] == "date":
                base = datetime.date(2020, 1, 1)
                step = r.choice([15, 30, 61])
                dates = [base + datetime.timedelta(days=int(i * step)) for i in range(n)]
                xs_true = [decimal_year(d) for d in dates]
                xs_draw: list[Any] = [d.isoformat() for d in dates]
            else:
                xs_true = list(xs)
                xs_draw = list(xs)
            ser: dict[str, Any] = {"name": names[si], "x": xs_draw, "y": list(ys), "right": right}
            optional = [False] * n
            if special == "nan" and n >= 3:
                for i in r.sample(range(n), max(1, n // 6)):
                    ser["y"][i] = None
                if kind in ("ln", "step"):
                    # a vertex with no neighbour drawn is on no line: it is not drawn at all
                    for i in range(n):
                        left = i > 0 and ser["y"][i - 1] is not None
                        right_ = i < n - 1 and ser["y"][i + 1] is not None
                        if not left and not right_:
                            optional[i] = True
            if special == "dup" and n >= 3:
                for i in r.sample(range(1, n), min(3, n - 1)):
                    ser["x"][i], ser["y"][i] = ser["x"][i - 1], ser["y"][i - 1]
                    xs_true[i] = xs_true[i - 1]
            if kind == "eb":
                lo, hi = [], []
                for y in ser["y"]:          # after duplicates and gaps are made
                    if y is None:
                        lo.append(None)
                        hi.append(None)
                        continue
                    e1 = abs(y) * r.uniform(0.05, 0.2) or 0.5
                    e2 = e1 if a["err"] != "asym" else abs(y) * r.uniform(0.05, 0.3) or 0.7
                    lo.append(y - e1)
                    hi.append(y + e2)
                ser["lo"], ser["hi"] = lo, hi
            gd["series"].append(ser)
            if kind == "rast":
                continue
            # (a line whose vertices are all one point draws nothing: seed
            # 20's d45c70a1be3c)
            if kind in ("ln", "step") and len({(x, y) for x, y in zip(xs_true, ser["y"]) if y is not None}) == 1:
                optional = [True] * n
            seen = set()
            for i in range(n):
                y = ser["y"][i]
                if y is None:
                    continue
                k = (xs_true[i], y)
                row: Row = {"symbol": "line" if kind in ("ln", "step") else sym,
                            "series": names[si], "x": xs_true[i], "y": y}
                if kind == "eb":
                    row["y_low"], row["y_high"] = ser["lo"][i], ser["hi"][i]
                if right:
                    row["axis"] = "right"
                # (one row per drawn point: a point drawn twice at one place
                # is two rows, both marked "dup" - the comparer wants each,
                # unless the producer draws them once: compare, drawn_once)
                if k in seen or any(xs_true[j] == xs_true[i] and ser["y"][j] == y for j in range(n) if j != i):
                    row["dup"] = True
                seen.add(k)
                if optional[i]:
                    row["optional"] = "isolated_vertex"
                put(row)
        if special in ("onlim", "clip") and kind != "rast":
            ally = [v for ser in gd["series"] for v in ser["y"] if v is not None]
            allx = [row["x"] for row in rows]
            if ally:
                ylo, yhi = min(ally), max(ally)
                if special == "onlim" and ylo < yhi:
                    gd["ylim"] = [ylo, yhi]
                    if gd["xscale"] != "date" and min(allx) < max(allx):
                        gd["xlim"] = [min(allx), max(allx)]
                elif special == "clip" and ylo < yhi:
                    cut = ylo + (yhi - ylo) * 0.8
                    gd["ylim"] = [ylo / 1.2 if yscale == "log" else ylo - (yhi - ylo) * 0.05, cut]
                    for row in rows:
                        if row["y"] > cut:
                            row["optional"] = "beyond_plot"
                        # (an error bar is clipped with the plot: its ends
                        # read where the plot stops them - pdf-stress bundle
                        # of 2026-12-16, seed 10, 5f52fb3c5df7's matplotlib
                        # bars at the top edge, 68.944 for 69.56 and 78.05)
                        # (or where they would end, both kept: TikZ and R
                        # clip with the path whole in the file - seed 20's
                        # 388453fc61be)
                        for end in ("y_high", "y_low"):
                            if row.get(end) is not None:
                                row[end + "_whole"] = row[end]
                        if row.get("y_high") is not None:
                            row["y_high"] = min(row["y_high"], gd["ylim"][1])
                        if row.get("y_low") is not None:
                            row["y_low"] = max(row["y_low"], gd["ylim"][0])
    elif kind in ("bar", "hbar", "gbar", "sbar", "fbar"):
        tops = [0.0] * n
        for si in range(s):
            ys = g.values(n) if kind not in ("sbar", "fbar") else g.positive(n)
            ser = {"name": names[si], "y": list(ys)}
            if kind == "fbar":
                lo = [_sig(v * r.uniform(0.1, 0.6), 2) for v in ys]
                ser["lo"] = lo
            if special == "nan" and n >= 3 and kind == "bar":
                for i in r.sample(range(n), 1):
                    ser["y"][i] = None
            gd["series"].append(ser)
            for i in range(n):
                y = ser["y"][i]
                if y is None:
                    continue
                base_y = None
                if kind == "sbar":
                    base_y = tops[i]
                    tops[i] += y
                    yv: Any = tops[i]
                elif kind == "fbar":
                    yv = [ser["lo"][i], y]
                else:
                    yv = y
                row = {"symbol": "bar", "series": names[si] if s > 1 else None}
                if base_y is not None:
                    row["y_base"] = base_y
                if kind == "hbar":
                    row.update({"x": yv, "y": cats[i]})
                else:
                    row.update({"x": cats[i], "y": yv})
                put(row)
        if kind == "fbar":
            for ser in gd["series"]:
                ser["height"] = [hi - lo for lo, hi in zip(ser["lo"], ser["y"])]
    elif kind == "hist":
        start, width = r.choice([(0.0, 1.0), (10.0, 5.0), (-2.0, 0.5)])
        edges = [start + i * width for i in range(n + 1)]
        counts = [r.randint(1, 30) for _ in range(n)]
        samples = []
        for i, c in enumerate(counts):
            samples += [edges[i] + width * (0.2 + 0.6 * (j + 0.5) / c) for j in range(c)]
        gd["edges"], gd["counts"], gd["samples"] = edges, counts, samples
        for i, c in enumerate(counts):
            put({"symbol": "bar", "x": edges[i] + width / 2, "y": float(c)})
    elif kind == "spike":
        xs = g.xs(n, True)
        counts = [float(r.randint(1, 30)) for _ in range(n)]
        gd["series"].append({"name": SERIES_WORDS[0], "x": xs, "y": counts})
        for x, c in zip(xs, counts):
            put({"symbol": "bar", "x": x, "y": c, "also": ["stem"]})   # (a thin bar read as a stem too)
    elif kind == "area":
        xs = g.xs(n, True)
        tops = [0.0] * n
        for si in range(s):
            ys = g.positive(n)
            gd["series"].append({"name": names[si], "x": xs, "y": ys})
            for i in range(n):
                foot = tops[i]
                tops[i] += ys[i]
                put({"symbol": "area", "series": names[si], "x": xs[i], "y": tops[i], "y_base": foot})
    elif kind == "band":
        xs = g.xs(n, True)
        ys = g.values(n)
        lo = [y - abs(y) * r.uniform(0.1, 0.3) - 0.5 for y in ys]
        hi = [y + abs(y) * r.uniform(0.1, 0.3) + 0.5 for y in ys]
        gd["series"].append({"name": names[0], "x": xs, "y": ys, "lo": lo, "hi": hi})
        for i in range(n):
            put({"symbol": "line", "x": xs[i], "y": ys[i]})
            put({"symbol": "band-upper", "x": xs[i], "y": hi[i]})
            put({"symbol": "band-lower", "x": xs[i], "y": lo[i]})
    elif kind in dims.BOX_KINDS:
        rule = box_rule(route)
        for i in range(n):
            centre = g.value()
            spread = max(abs(centre) * r.uniform(0.1, 0.4), 1e-12 if a["values"] == "tiny" else 0.5)
            if a["values"] == "tiny":
                spread = abs(centre) * 0.3
            xs = [_sig(r.gauss(centre, spread), 4) for _ in range(SAMPLES)]
            if a["scale"] == "log":
                xs = [abs(x) if x != 0 else centre for x in xs]
            if a["values"] == "const":
                xs = [centre] * SAMPLES
            gd["series"].append({"name": cats[i], "samples": xs})
            if kind == "boxen":
                lv = letter_values(xs)
                for nm in ("q1", "median", "q3"):
                    put({"symbol": "box-" + nm, "x": cats[i], "y": lv[nm]})
                for depth, lo, hi in lv["levels"]:
                    put({"symbol": "lv-%d-lower" % depth, "x": cats[i], "y": lo})
                    put({"symbol": "lv-%d-upper" % depth, "x": cats[i], "y": hi})
                for o in lv["outliers"]:
                    put({"symbol": "marker", "x": cats[i], "y": o, "optional": "letter_value_outliers"})
                continue
            if kind == "vioo":
                put({"symbol": "box-min", "x": cats[i], "y": min(xs)})
                put({"symbol": "box-max", "x": cats[i], "y": max(xs)})
                continue
            if kind == "viob":
                put({"symbol": "box-min", "x": cats[i], "y": min(xs)})
                put({"symbol": "box-median", "x": cats[i], "y": quantile7(xs, 0.5)})
                put({"symbol": "box-max", "x": cats[i], "y": max(xs)})
                continue
            # (ggplot2's and lattice's log scales transform the data before
            # the statistics: the box of the logs, drawn back on the log
            # scale - seed 18's c40071ba65f2, Bee's lower whisker at 0.98,
            # 0.59 an outlier)
            if a["scale"] == "log" and dims.ROUTES[a["route"]][0] in ("ggplot2", "lattice") and min(xs) > 0:
                st = box_stats([math.log10(x) for x in xs], rule)
                st = {k: ([10 ** v for v in w] if k == "outliers" else 10 ** w) for k, w in st.items()}
            else:
                st = box_stats(xs, rule)
            for nm in ("min", "q1", "median", "q3", "max"):
                put({"symbol": "box-" + nm, "x": cats[i], "y": st[nm]})
            if kind in ("box", "nbox"):
                for o in sorted(set(st["outliers"])):
                    put({"symbol": "marker", "x": cats[i], "y": o})
        if special == "onlim" and kind in ("box", "nbox"):
            # (the value scale starting at the lowest sample: the lowest
            # whisker or outlier on the axis - 2305.04309v2-015)
            allv = [v for ser in gd["series"] for v in ser["samples"]]
            lo, hi = min(allv), max(allv)
            if lo < hi and a["scale"] != "log":
                gd["ylim"] = [lo, hi + 0.05 * (hi - lo)]
    elif kind == "arrow":
        for i in range(n):
            t, h = g.value(), g.value()
            if t == h:
                h = t * 1.5 + 1
            gd["series"].append({"name": cats[i], "tail": t, "head": h})
            put({"symbol": "filled-arrow", "x": [t, h], "y": cats[i]})
    elif kind == "dumbbell":
        for si in range(2):
            ys = g.values(n)
            gd["series"].append({"name": SERIES_WORDS[si], "x": ys})
            for i in range(n):
                put({"symbol": sym, "x": ys[i], "y": cats[i]})
    elif kind in ("heat", "heatp"):
        rows_n = min(max(n, 2), 6)
        rnames = category_names(dict(a, names="short"), rows_n + n, r)[n:] if a["names"] != "short" \
            else ["R%d" % (i + 1) for i in range(rows_n)]
        mat = [[_sig(r.uniform(0, 10), 3) for _ in range(n)] for _ in range(rows_n)]
        gd["matrix"], gd["rows"] = mat, rnames
        for j in range(rows_n):
            for i in range(n):
                put({"symbol": "tile", "x": cats[i], "y": rnames[j], "value": mat[j][i]})
        gd["vrange"] = [0.0, 10.0]
    gd["names"] = names
    gd["x_axis"], gd["y_axis"] = x_axis, y_axis
    truth: dict[str, Any] = {"kind": kind, "rows": rows,
                             "axes": {"x": x_axis, "y": y_axis},
                             "categories": [c.replace("\n", " ") for c in cats]}
    if kind in ("heat", "heatp"):
        truth["y_categories"] = gd["rows"]
        truth["value_range"] = gd["vrange"]
    if dims.relevant(kind, "legend") and a["legend"] != "none" and s > 1:
        truth["series"] = names
    # the legend's keys: one per series where a legend with keys is drawn,
    # none where no legend is (an inline legend names its lines at their
    # ends, with no keys; one series is drawn with or without a legend)
    if dims.relevant(kind, "legend"):
        if a["legend"] == "none":
            truth["legend_keys"] = []
        elif a["legend"] not in ("inline", "inline-tag") and s > 1:
            truth["legend_keys"] = list(names)
    if a["overlay"] in TITLES:
        gd["title"] = truth["title"] = "Panel {}".format("ABCDEFGHIJKL"[gi])
    if a["layout"] == "row-headings":
        # (each row under a heading, each panel titled by its column)
        gd["title"] = truth["title"] = f"Experiment {gi % 3 + 1}"
        gd["row_heading"] = f"Group {gi // 3 + 1}"
    if n_graphs(a["layout"]) > 1 and a["layout"] != "inset":
        gd["strip"] = truth["strip"] = "P%d" % (gi + 1)     # facet strip name (where drawn)
    return gd, truth


def tolerances(truth: dict[str, Any], tol_frac: float) -> dict[str, float]:
    """Section 7.2: a fraction of each axis's span (of decades on a log axis)."""
    out: dict[str, float] = {}
    for ax in ("x", "y", "y_right"):
        vals: list[float] = []
        for row in truth["rows"]:
            if ax == "y_right" and row.get("axis") != "right" or ax == "y" and row.get("axis") == "right":
                continue
            if ax == "y_right":
                v = row.get("y")
                if isinstance(v, (int, float)):
                    vals.append(float(v))
                continue
            for k in (ax, ax + "_low", ax + "_high", ax + "_base"):
                v = row.get(k)
                if isinstance(v, (int, float)):
                    vals.append(float(v))
                elif isinstance(v, list):
                    vals += [float(x) for x in v if isinstance(x, (int, float))]
        if not vals:
            continue
        if truth["axes"].get(ax[0]) == "log":
            lv = [math.log10(v) for v in vals if v > 0]
            span = (max(lv) - min(lv)) if lv else 1.0
            out[ax] = tol_frac * max(span, 1.0)
            out[ax + "_log"] = 1.0
        else:
            lo, hi = min(vals + [0.0]) if truth["kind"] in ("bar", "hbar", "gbar", "hist", "spike") else min(vals), max(vals)
            span = hi - lo
            if span == 0:
                span = abs(hi) or 1.0
            out[ax] = tol_frac * span * 1.1
    if "value_range" in truth:
        lo, hi = truth["value_range"]
        out["value"] = max(tol_frac, 1.0 / 64) * (hi - lo)
    return out


def options_for(a: dict[str, str]) -> list[str]:
    opts: list[str] = []
    if a["kind"] == "eb":
        opts.append("--errbars")
    if a["decimal"] == "comma" and dims.relevant(a["kind"], "decimal"):
        opts.append("--decimal-comma")
    return opts


def normalise(a: dict[str, str]) -> dict[str, str]:
    """Irrelevant factors back to their defaults (section 4.1)."""
    kind = a["kind"]
    out = dict(a)
    for f in dims.FACTOR_NAMES:
        if f in ("kind",):
            continue
        if not dims.relevant(kind, f):
            out[f] = dims.DEFAULT[f]
    if kind in dims.MULTI_SERIES_KINDS and out["series"] == "1":
        out["series"] = "2"
    return out


# how long names under vertical bars set level are drawn: slanted, wrapped
# in two lines, or left level and overlapping (the user, 2026-12-18: long
# names on bars are rare, likely slanted or wrapped, but sloppy overlapping
# names happen)
LONG_NAME_DRAWINGS = (("slant", 45), ("wrap", 40), ("level", 15))


def _long_names(a: dict[str, str], seed: int) -> tuple[dict[str, str], str | None]:
    """names=long on a vertical category axis at angle 0: drawn slanted
    (angle 45), wrapped (two lines, as names=multi) or level (overlapping)
    by a choice seeded by the case; a route that cannot slant names wraps
    them, one that cannot wrap them leaves them level; base R always
    slants them (level or wrapped, it drops most of them).  The assignment as
    drawn, and the drawing (None when the names are not such)."""
    if a.get("names") != "long" or a.get("angle") != "0" or dims.KINDS[a["kind"]][1] != "cat":
        return a, None
    r = random.Random("{}:long:{}:{}:{}".format(seed, a["route"], a["kind"], a.get("layout")))
    pick = r.choices([d for d, _ in LONG_NAME_DRAWINGS], weights=[w for _, w in LONG_NAME_DRAWINGS])[0]
    if pick == "slant" and dims.conflict(dict(a, angle="45")) is not None:
        pick = "wrap"
    # (base R does not overlap names: axis() drops those that would
    # collide, level 2 of 7 drawn, wrapped 3 - pdf-stress bundle of
    # 2026-12-18, seed 17, bc0dd1c0ca6a; slanted it keeps them all)
    if dims.ROUTES[a["route"]][0] == "base-r":
        pick = "slant"
    if pick == "wrap" and dims.conflict(dict(a, names="multi")) is not None:
        pick = "level"
    out = dict(a, angle="45") if pick == "slant" else dict(a)
    out["_long_drawn"] = pick
    return out, pick


def _share_limits(graphs: list[dict[str, Any]], truths: list[dict[str, Any]], of: int = -1) -> None:
    """Panels that share their y axis (matplotlib's sharey) have the limits
    set last: each panel's points beyond those are not seen, and its error
    bars end there (special=clip; seed 20's 8d73333f296c, a point at 563.6
    in a panel cut at 795, the last one's limit 518).  `of`: the panel
    whose limits are used (the first's for ggplot2's facets, which take one
    coord_cartesian)."""
    lims = [g["ylim"] for g in graphs if "ylim" in g]
    if len(lims) < 2 or not any(r.get("optional") == "beyond_plot" or "y_high_whole" in r for t in truths for r in t["rows"]):
        return
    lo, hi = lims[of]
    for g in graphs:
        g["ylim"] = [lo, hi]
    for t in truths:
        for r in t["rows"]:
            if r.get("optional") in (None, "beyond_plot") and isinstance(r["y"], (int, float)):
                r.pop("optional", None)
                if not lo <= r["y"] <= hi:
                    r["optional"] = "beyond_plot"
            if "y_low" in r and "y_high" in r:
                # (the bars are even: an end cut before is the other's mirror)
                y, y_lo, y_hi = r["y"], r["y_low"], r["y_high"]
                r.setdefault("y_low_whole", min(y_lo, 2 * y - y_hi))
                r.setdefault("y_high_whole", max(y_hi, 2 * y - y_lo))
                r["y_low"], r["y_high"] = (min(max(r[end], lo), hi) for end in ("y_low_whole", "y_high_whole"))


TITLES = ("title-in", "title-left", "title-above")     # overlay: a title to each panel
GRID_LAYOUTS = ("grid2x2", "grid3x3", "grid2x6")
UNDESCRIBED_MIN = 6     # titled panels with no axis descriptions: six or more (pdfpoints' _FREE_TITLED_MIN)


def lattice_joined(a: dict[str, str], route: str, truths: list[dict[str, Any]]) -> bool | None:
    """Are the panels one lattice by the user's rules, as README.md and
    pdfpoints' graphs/lattice.py have them (None: neither reading is
    wrong)?  Each rule has a case in stress.selftest_lattice: a rule changed
    there is changed here.

    - ggplot2's strips name the panels: on number scales whatever their
      ranges (2026-12-17), on shared category axes, a row sharing its y
      scale, a column its x scale.
    - matplotlib's sharex and sharey: panels labelled on the outer ones
      only are numbered, on category axes side by side, on number scales in
      any layout (2026-12-19).
    - Titled panels on the same scales, two or more (2026-12-19).
    - Titled panels on scales of their own in rows and columns, one x and
      one y description for them all (2026-12-26), or with none six panels
      or more on one x scale.  (Two side by side, or one over the other,
      stay apart: three or more in one row or column are one.)"""
    fam, lay = dims.ROUTES[route][0], dims.KINDS[a["kind"]][1]
    mpl = fam in ("matplotlib", "seaborn")
    fixed = a.get("scales", "free") == "fixed"
    grid = a["layout"] in GRID_LAYOUTS
    rows, cols = grid or a["layout"] == "side2", grid or a["layout"] == "stack2"
    # (names that are numbers are drawn for each panel: often other numbers,
    # but the same 25 years in both panels of seed 13's fcbc757cadd6 - and
    # a heat map's rows are names of one set always)
    one_set = all(t.get("categories") == truths[0].get("categories") for t in truths)
    alike = lay == "grid" and not cols or a.get("names") != "numeric" or one_set
    shared = fixed or alike and (not rows or lay in ("hcat", "grid")) and (not cols or lay in ("cat", "grid"))
    if fam == "ggplot2":
        return shared or lay in ("xy", "cat", "hcat")
    numbered = fixed and mpl and lay == "xy"
    # (titles that can be read: outlined ones are not - seed 18's 7f2275d17e80)
    titled = a.get("overlay") in TITLES and a.get("tx") != "outlined" and route not in OUTLINING_ROUTES
    if titled and not numbered and a.get("legend") == "above" and mpl:
        # (the legend printed over the title: named or not as the letters
        # can be told - seed 21's 9bf9a4d1506e)
        return None
    if numbered or fixed and (titled or mpl and lay == "cat" and int(a["n"]) >= 2 and rows):
        return True
    described = a["titles"] != "none"
    return titled and grid and (lay == "xy" or lay in ("cat", "hcat") and one_set) and \
        (described or lay == "xy" and len(truths) >= UNDESCRIBED_MIN and _one_x_scale(truths))


def _one_x_scale(truths: list[dict[str, Any]]) -> bool:
    """Do the panels' points run over the same x values, end to end?"""
    ends = {(min(xs), max(xs)) for t in truths if (xs := [r["x"] for r in t["rows"] if isinstance(r["x"], (int, float))])}
    return len(ends) == 1


def build(a: dict[str, str], seed: int, set_name: str, tol_frac: float = 0.005,
          scenario: dict[str, str] | None = None) -> dict[str, Any]:
    """The case (case.json) for assignment A (every factor and "route")."""
    a = normalise(a)
    if a.get("ticks") == "data" and int(a["n"]) == 1 and dims.KINDS[a["kind"]][1] == "xy":
        # (ticks at the data: one x value, one label, which makes no scale -
        # seed 20's 4fc94900538e)
        a = dict(a, ticks="out")
    route = a["route"]
    a, long_drawn = _long_names(a, seed)
    g = Gen(a, seed)
    graphs, truths = [], []
    for gi in range(n_graphs(a["layout"])):
        gd, tr = _graph(g, a, route, gi)
        graphs.append(gd)
        truths.append(tr)
    if a.get("scales", "free") == "fixed" and dims.ROUTES[route][0] in ("matplotlib", "seaborn"):
        _share_limits(graphs, truths)
    elif a.get("special") == "clip" and dims.ROUTES[route][0] == "ggplot2":
        _share_limits(graphs, truths, 0)
    if n_graphs(a["layout"]) > 1 and a["layout"] not in NO_LATTICE_LAYOUTS:
        joined = lattice_joined(a, route, truths)
        for t in truths:
            if joined is not None:
                t["lattice"] = {"set": 0, "joined": joined}
    # (strips are drawn by ggplot2 only: their names are expected there -
    # compare.names)
    if dims.ROUTES[route][0] == "ggplot2":
        for t in truths:
            if t.get("strip"):
                t["strip_drawn"] = True
    if a["ctx"] == "two":
        more = [json.loads(json.dumps(t)) for t in truths]
        for t in more:
            if "lattice" in t:
                t["lattice"]["set"] = 1
        truths = truths + more
    # (the axis titles of a single graph, where drawn: compare.names)
    if a["titles"] == "under" and a["layout"] == "single" and a["kind"] not in ("radial", "rast", "timeline"):
        for t in truths:
            t["axis_titles"] = ["Time (s)", "Response"]
    for t in truths:
        t["tolerance"] = tolerances(t, tol_frac)
        # (the marker's size as drawn, about: an error bar shorter than its
        # half is hidden under it - compare.HIDDEN_BAR)
        t["marker_pt"] = float(a["msize"]) * float(a["pscale"])
    # (panels on one scale: the axis's span is all the panels', not one
    # panel's - seed 18's 2662ba303294, a flat violin 0.3 pt high judged
    # to 0.002 pt, ggplot2 writing 0.01)
    # (and ggplot2's x when every panel is given all the data's ticks, the
    # rug running over every panel: seed 13's 4938a025720d, 2000 wide, one
    # panel's points 2 apart, 0.1 pt)
    rug = route.startswith("ggplot2") and a.get("ticks") == "data" and a["kind"] in ("sc", "ln", "lm", "step", "eb")
    if a["layout"] != "single" and (a.get("scales", "free") == "fixed" or rug):
        for ax in ("x", "y") if a.get("scales", "free") == "fixed" else ("x",):
            tols = [t["tolerance"][ax] for t in truths if ax in t["tolerance"]]
            for t in truths:
                if ax in t["tolerance"]:
                    t["tolerance"][ax] = max(tols)
    s = int(a["series"])
    style: dict[str, Any] = {f: a[f] for f in dims.FACTOR_NAMES if f not in ("kind", "route")}
    style["colours"] = colours(a, max(s, 2))
    style["marker_symbol"] = _marker_symbol(a, route)
    if long_drawn:
        style["long_names"] = long_drawn
    data = {"kind": a["kind"], "route": route, "graphs": graphs, "style": style,
            "axis_titles": ["Time (s)", "Response"] if a["titles"] == "under" else None,
            "shared_titles": ["Time (s)", "Response"] if a["titles"] == "shared" else None,
            "caption": "Figure 1: Stress case {}.".format(a["kind"])}
    warnings: list[str] = []
    no_rows = a["kind"] == "rast"
    if no_rows:
        warnings.append("picture covers")
    # (the output rules this case relies on: the comparer reports each one
    # it uses as an EXPECTED_LIMIT, so that a change of rule shows as a
    # difference, not noise - SPEC.md section 6)
    known: list[dict[str, str]] = []
    if a["tx"] == "outlined" or route in OUTLINING_ROUTES:
        known.append({"id": "names_numbered", "what": "unread category names are written #1, #2, ...",
                      "ref": "README.md: outlined names are written #n when unread"})
    if a["kind"] in ("ln", "step", "band", "area"):
        known.append({"id": "line_vertices", "what": "a line is written at its vertices",
                      "ref": "docs/spec/charts.md"})
    if a["kind"] in ("ln", "step") and a["special"] == "nan":
        known.append({"id": "isolated_vertex", "what": "a vertex with no neighbour is on no line and may be missing",
                      "ref": "docs/spec/charts.md"})
    if a["special"] == "clip":
        known.append({"id": "beyond_plot", "what": "values beyond the plot are still reported (where drawn)",
                      "ref": "README.md: points outside the plot"})
    if a["special"] == "dup":
        known.append({"id": "drawn_once", "what": "points drawn once at one place by their producer are reported once",
                      "ref": "producer profiles: 'points at the same position drawn once'"})
    if a["kind"] == "boxen":
        known.append({"id": "letter_value_outliers", "what": "the outliers of a letter-value plot may be missing",
                      "ref": "README.md: letter-value outliers are optional"})
    if a["kind"] == "eb":
        known.append({"id": "hidden_bar", "what": "an error bar hidden under its marker may be missing",
                      "ref": "pdf-stress SPEC.md section 6: hidden_bar"})
    if a["kind"] == "lm":
        known.append({"id": "fitted_curves", "what": "fitted curves give no rows",
                      "ref": "docs/spec/charts.md: model lines are not data"})
    expect = {"graphs": truths, "warnings": warnings, "forbidden_warnings": [],
              "no_rows": no_rows, "unordered": True, "known_limits": known,
              "box_rule": box_rule(route) if a["kind"] in dims.BOX_KINDS else None}
    case: dict[str, Any] = {"set": set_name, "seed": seed, "route": route,
                            "factors": {f: a[f] for f in dims.FACTOR_NAMES},
                            "dims": dims.family_codes(a), "options": options_for(a),
                            "data": data, "expect": expect}
    if scenario:
        case["scenario"] = scenario
    # (factors added later count in the id only away from their default:
    # ids of cases made before them stay as they were)
    keyed = {**case, "factors": {f: v for f, v in case["factors"].items()
                                 if not (f in dims.LATER_FACTORS and v == dims.DEFAULT[f])}}
    canon = json.dumps({k: keyed[k] for k in ("seed", "route", "factors", "options")}, sort_keys=True)
    case["id"] = hashlib.sha1(canon.encode()).hexdigest()[:12]
    return case
