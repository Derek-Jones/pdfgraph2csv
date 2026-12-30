"""render_mpl.py: draw a pdf-stress case with matplotlib (and seaborn).

Usage: python3 -I render_mpl.py CASE.json OUT FORMAT
FORMAT: pdf, pgf-pdflatex, pgf-lualatex, pgf-xelatex, cairo, svg.
Exit 3 (UNSUPPORTED) for a value it cannot draw.
"""
import datetime
import json
import math
import os
import sys

import matplotlib

matplotlib.use("pdf")
import matplotlib.pyplot as plt
from matplotlib import ticker


class Unsupported(Exception):
    pass


MARKERS = {"circle": "o", "square": "s", "triangle": "^", "diamond": "D", "plus": "+",
           "cross": "x", "star": "*"}
DASHES = {"solid": "-", "dashed": "--", "dotted": ":", "dashdot": "-."}
LAYOUT = {"single": (1, 1, 4.6, 3.3), "side2": (1, 2, 7.5, 3.2), "stack2": (2, 1, 4.6, 5.2),
          "grid2x2": (2, 2, 7.0, 5.4), "grid3x3": (3, 3, 7.5, 7.0), "inset": (1, 1, 4.6, 3.3),
          "grid2x6": (2, 6, 10.0, 4.2), "row-headings": (2, 3, 7.5, 5.8)}


class CommaFormatter(ticker.ScalarFormatter):
    def __call__(self, x, pos=None):
        return super().__call__(x, pos).replace(".", ",")


def colour(st, i):
    cs = st.get("colours")
    if not cs:
        return None
    return cs[i % len(cs)]


def value_axis(ax, kind):
    return ax.xaxis if kind in ("hbar", "arrow", "dumbbell") else ax.yaxis


def set_scale(ax, gd, st, kind):
    vax = "x" if kind in ("hbar", "arrow", "dumbbell") else "y"
    scale = gd["yscale"]
    if scale == "log":
        (ax.set_xscale if vax == "x" else ax.set_yscale)("log")
        if gd.get("vlim"):
            # (a label at 10 and at 100, the minor ticks bare)
            (ax.set_xlim if vax == "x" else ax.set_ylim)(*gd["vlim"])
            value_axis(ax, kind).set_minor_formatter(ticker.NullFormatter())
    elif scale == "symlog":
        # (from 0 up, one side of it: linear to 1, then powers of ten)
        ax.set_yscale("symlog", linthresh=1)
        ax.set_ylim(bottom=0)
    axis = value_axis(ax, kind)
    if scale == "pct":
        axis.set_major_formatter(ticker.PercentFormatter(100))
    elif scale == "sci":
        axis.set_major_formatter(ticker.FuncFormatter(lambda v, p: f"{v:.2e}"))
    elif st["decimal"] == "comma" and scale != "log":
        axis.set_major_formatter(CommaFormatter())
        if kind not in ("bar", "gbar", "sbar", "fbar", "hbar") and gd["xscale"] != "date":
            other = ax.xaxis if axis is ax.yaxis else ax.yaxis
            # (not over the names of a category axis: arrows' and dumbbells'
            # y names came out 0, 1, 2 - bundles of 2026-12-15, seed 3,
            # 41533506c005, and seed 4, 21b28cf7846b)
            if kind not in ("box", "nbox", "vio", "viob", "vioo", "boxen", "heat", "heatp", "arrow", "dumbbell"):
                other.set_major_formatter(CommaFormatter())


def style_axes(ax, st, kind):
    if st["ticks"] == "in":
        ax.tick_params(direction="in", which="both")
    elif st["ticks"] == "none":
        ax.tick_params(length=0, which="both")
    elif st["ticks"] == "minor" and kind not in ("bar", "gbar", "sbar", "fbar", "box", "nbox",
                                                 "vio", "viob", "vioo", "boxen", "hbar"):
        ax.minorticks_on()
    if st["axline"] == "open":
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
    elif st["axline"] == "gridonly":
        for sp in ax.spines.values():
            sp.set_visible(False)
        ax.grid(True, color="white" if st["panel"] == "grey" else "#cccccc")
        ax.tick_params(length=0)
    elif st["axline"] == "none":
        # (labels only: no axis line, no ticks - 2305.04309v2-013, -015)
        for sp in ax.spines.values():
            sp.set_visible(False)
        ax.tick_params(length=0, which="both")
    if st["panel"] == "grey":
        ax.set_facecolor("#ebebeb")
        ax.set_axisbelow(True)
        ax.grid(True, color="white")
    if st["grid"] == "major":
        ax.grid(True, color="white" if st["panel"] == "grey" else "#b0b0b0")
    elif st["grid"] == "minor":
        ax.minorticks_on()
        ax.grid(True, which="both", color="white" if st["panel"] == "grey" else "#d0d0d0", lw=0.5)
    elif st["grid"] == "dotted":
        ax.grid(True, ls=":", color="#808080")
    ang = int(st["angle"])
    if ang:
        ax.tick_params(axis="x", labelrotation=ang)     # turned about the middle (LLMisBox-05)
        if st.get("anchor", "auto") == "end":
            # (hung from the tick by the label's end: ha right, turned
            # about that end - SPEC 3.3; auto and middle are matplotlib's
            # own, centred)
            plt.setp(ax.get_xticklabels(), ha="right", rotation_mode="anchor")
        elif st.get("anchor", "auto") == "middle":
            plt.setp(ax.get_xticklabels(), ha="center", rotation_mode="default")
    fs = float(st["font"])
    ax.tick_params(labelsize=fs)
    if st["side"] == "right":
        ax.yaxis.tick_right()
        ax.yaxis.set_label_position("right")
    if st["side"] == "top":
        ax.xaxis.tick_top()
        ax.xaxis.set_label_position("top")


def legend(ax, st, handles=None, labels=None):
    where = st["legend"]
    if where in ("none", "inline", "inline-tag", "shared"):
        return
    kw = {"frameon": st["lgframe"] == "boxed", "fontsize": max(float(st["font"]), 4)}
    if handles is not None:
        kw["handles"], kw["labels"] = handles, labels
    if where == "in-tr":
        ax.legend(loc="upper right", **kw)
    elif where == "in-bl":
        ax.legend(loc="lower left", **kw)
    elif where == "out-right":
        ax.legend(loc="upper left", bbox_to_anchor=(1.02, 1.0), borderaxespad=0, **kw)
    elif where == "above":
        n = len(ax.get_legend_handles_labels()[0]) if handles is None else len(handles)
        ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.02), ncol=max(n, 1), **kw)


def xs_of(gd, ser):
    if gd["xscale"] == "date":
        return [datetime.date.fromisoformat(x) for x in ser["x"]]
    return ser["x"]


def draw(ax, gd, st, kind, sns, rasterise=False):
    m = MARKERS[st["shape"]]
    ms = float(st["msize"])
    mfc = "none" if st["fill"] == "open" else None
    ls, lw = DASHES[st["dash"]], float(st["lw"])
    cats = gd["categories"]
    twin = None
    if kind in ("sc", "lm", "ln", "step", "eb", "rast"):
        for i, ser in enumerate(gd["series"]):
            target = ax
            if ser.get("right"):
                if twin is None:
                    twin = ax.twinx()
                target = twin
            c = colour(st, i)
            if c is None:
                c = "C%d" % i
            xs = xs_of(gd, ser)
            ys = [float("nan") if y is None else y for y in ser["y"]]
            kw = {"color": c, "label": ser["name"]}
            if kind == "sc" or kind == "rast":
                target.plot(xs, ys, m, ms=ms, mfc=mfc if m not in "+x" else None, ls="none",
                            rasterized=rasterise, **kw)
            elif kind == "lm":
                target.plot(xs, ys, m, ms=ms, mfc=mfc if m not in "+x" else None, ls=ls, lw=lw, **kw)
            elif kind == "ln":
                target.plot(xs, ys, ls=ls, lw=lw, **kw)
            elif kind == "step":
                target.step(xs, ys, where="post", ls=ls, lw=lw, **kw)
            elif kind == "eb":
                lo = [0.0 if y is None else y - v for y, v in zip(ser["y"], ser["lo"])]
                hi = [0.0 if y is None else v - y for y, v in zip(ser["y"], ser["hi"])]
                target.errorbar(xs, ys, yerr=[lo, hi], fmt=m, ms=ms, mfc=mfc if m not in "+x" else None,
                                capsize=0 if st["err"] == "nocaps" else 3, **kw)
            if st["legend"] == "inline-tag" and kind in ("ln", "lm"):
                # (a word beside the line partway along, in its colour:
                # roache_fundamentals_2009-266's one-colour curves)
                k = max(0, len(xs) // 3)
                target.annotate(ser["name"], (xs[k], ys[k]), xytext=(0, 4), textcoords="offset points",
                                ha="center", va="bottom", fontsize=float(st["font"]), color=c)
            if st["legend"] == "inline" and kind in ("ln", "lm"):
                last = max(j for j, y in enumerate(ser["y"]) if y is not None)
                target.annotate(ser["name"], (xs[last], ys[last]), xytext=(4, 0),
                                textcoords="offset points", va="center", fontsize=float(st["font"]),
                                color=c)
        if twin is not None:
            twin.tick_params(labelsize=float(st["font"]))
            if gd["yscale"] == "log":
                twin.set_yscale("log")
        if gd["xscale"] == "date":
            # (ticks on the first of a month, every k months for 7 at most:
            # the default locator put weekly ticks under "%b %Y", each month
            # written four times - seed 6 bundle, 4eb316f438d9)
            # (under two months: whole dates, each day once)
            lo, hi = ax.get_xlim()
            if hi - lo < 61:
                ax.xaxis.set_major_locator(matplotlib.dates.AutoDateLocator(maxticks=6))
                ax.xaxis.set_major_formatter(matplotlib.dates.DateFormatter("%Y-%m-%d"))
            else:
                months = max(1, math.ceil((hi - lo) / 30.44 / 7))
                ax.xaxis.set_major_locator(matplotlib.dates.MonthLocator(interval=months))
                ax.xaxis.set_major_formatter(matplotlib.dates.DateFormatter("%b %Y"))
    elif kind in ("bar", "gbar", "sbar", "fbar", "hbar"):
        n = len(cats)
        s = len(gd["series"])
        pos = list(range(n))
        bottoms = [0.0] * n
        def hatch(i):
            # (a pattern to each series: Teaching-disciplined-softdev-012)
            return {"hatch": ("//", "xx", "..", "\\\\")[i % 4], "edgecolor": "black"} if st.get("hatch") == "hatched" else {}
        for i, ser in enumerate(gd["series"]):
            c = colour(st, i) or "C%d" % i
            ys = [float("nan") if y is None else y for y in ser["y"]]
            if kind == "hbar":
                ax.barh(pos, ys, color=c, label=ser["name"], **hatch(i))
            elif kind == "gbar":
                w = 0.8 / s
                ax.bar([p - 0.4 + w * (i + 0.5) for p in pos], ys, w, color=c, label=ser["name"], **hatch(i))
            elif kind == "sbar":
                ax.bar(pos, ys, bottom=bottoms, color=c, label=ser["name"], **hatch(i))
                bottoms = [b + y for b, y in zip(bottoms, ys)]
            elif kind == "fbar":
                ax.bar(pos, ser["height"], bottom=ser["lo"], color=c)
            else:
                bars = ax.bar(pos, ys, color=c, **hatch(i))
                if st["overlay"] == "highlight":
                    for k in (n // 3, 2 * n // 3):
                        bars[k].set_facecolor("#d62728")
        if kind == "hbar":
            ax.set_yticks(pos, cats)
        else:
            ax.set_xticks(pos, cats)
    elif kind == "spike":
        # (R's type = "h": a line from 0 up to each value)
        ser = gd["series"][0]
        ax.vlines(ser["x"], 0, ser["y"], colors=colour(st, 0) or "C0", lw=2)
        ax.set_ylim(bottom=0)
    elif kind == "hist":
        c0 = colour(st, 0) or "C0"
        _n, _b, patches = ax.hist(gd["samples"], bins=gd["edges"], color=c0)
        if st["overlay"] == "highlight":
            # (two bars in another colour: diss_finalfinal-101's median and mean bins)
            for k in (len(patches) // 3, 2 * len(patches) // 3):
                patches[k].set_facecolor("#d62728")
        if st["overlay"] == "fit":
            # (a fitted normal curve in the bars' own colour: diss_finalfinal-101)
            v = gd["samples"]
            mu = sum(v) / len(v)
            sd = (sum((x - mu) ** 2 for x in v) / max(len(v) - 1, 1)) ** 0.5 or 1.0
            e = gd["edges"]
            xx = [e[0] + (e[-1] - e[0]) * i / 99 for i in range(100)]
            ax.plot(xx, [math.exp(-0.5 * ((x - mu) / sd) ** 2) / (sd * math.sqrt(2 * math.pi)) * len(v) * (e[1] - e[0])
                         for x in xx], color=c0, lw=2)
    elif kind == "area":
        xs = gd["series"][0]["x"]
        cs = [colour(st, i) or "C%d" % i for i in range(len(gd["series"]))]
        ax.stackplot(xs, *[s["y"] for s in gd["series"]], labels=[s["name"] for s in gd["series"]],
                     colors=cs)
    elif kind == "band":
        ser = gd["series"][0]
        c = colour(st, 0) or "C0"
        ax.fill_between(ser["x"], ser["lo"], ser["hi"], color=c, alpha=0.3, lw=0)
        ax.plot(ser["x"], ser["y"], color=c, ls=ls, lw=lw)
    elif kind in ("box", "nbox", "vio", "viob", "vioo", "boxen"):
        data = [s["samples"] for s in gd["series"]]
        pos = list(range(1, len(data) + 1))
        if sns is not None:
            import pandas as pd
            df = pd.DataFrame({"cat": [c for c, d in zip(cats, data) for _ in d],
                               "v": [v for d in data for v in d]})
            c = colour(st, 0) or None
            if kind in ("box", "nbox"):
                sns.boxplot(df, x="cat", y="v", notch=kind == "nbox", color=c, ax=ax)
            elif kind == "vio":
                sns.violinplot(df, x="cat", y="v", inner="box", color=c, ax=ax)
            elif kind == "boxen":
                sns.boxenplot(df, x="cat", y="v", color=c, ax=ax)
            else:
                raise Unsupported(f"seaborn draws no {kind}")
            ax.set_xlabel("")
            ax.set_ylabel("")
        elif kind in ("box", "nbox"):
            # (tick_labels from matplotlib 3.9, labels before it: Linux Mint
            # 22's python3-matplotlib is 3.6 - bundles of 2026-12-15)
            names = "tick_labels" if tuple(int(v) for v in matplotlib.__version__.split(".")[:2]) >= (3, 9) else "labels"
            ax.boxplot(data, positions=pos, notch=kind == "nbox", **{names: cats})
        else:
            parts = ax.violinplot(data, positions=pos, showextrema=kind == "viob",
                                  showmedians=kind == "viob")
            if kind == "vioo":
                for b in parts["bodies"]:
                    b.set_facecolor("none")
                    b.set_edgecolor("black")
                    b.set_alpha(1)
            if kind == "vio":
                ax.boxplot(data, positions=pos, widths=0.12, showfliers=False, patch_artist=True,
                           boxprops={"facecolor": "#404040"}, medianprops={"color": "white"})
            if kind == "boxen":
                raise Unsupported("matplotlib draws no letter-value plot")
            ax.set_xticks(pos, cats)
    elif kind in ("heat", "heatp"):
        mat = gd["matrix"]
        if sns is not None and kind == "heat":
            sns.heatmap(mat, xticklabels=cats, yticklabels=gd["rows"], vmin=0, vmax=10, ax=ax)
        elif kind == "heat":
            im = ax.pcolormesh(mat, vmin=0, vmax=10)
            ax.set_xticks([i + 0.5 for i in range(len(cats))], cats)
            ax.set_yticks([j + 0.5 for j in range(len(gd["rows"]))], gd["rows"])
            plt.colorbar(im, ax=ax)
        else:
            im = ax.imshow(mat, aspect="auto", vmin=0, vmax=10, origin="lower", interpolation="nearest")
            ax.set_xticks(range(len(cats)), cats)
            ax.set_yticks(range(len(gd["rows"])), gd["rows"])
            plt.colorbar(im, ax=ax)
    elif kind == "arrow":
        lo = min(min(s["tail"], s["head"]) for s in gd["series"])
        hi = max(max(s["tail"], s["head"]) for s in gd["series"])
        for i, s in enumerate(gd["series"]):
            ax.annotate("", xy=(s["head"], i), xytext=(s["tail"], i),
                        arrowprops={"arrowstyle": "-|>", "color": colour(st, 0) or "C0", "lw": 1.5,
                                    "shrinkA": 0, "shrinkB": 0})
        if gd["yscale"] == "log":       # annotations do not scale the axes: limits set here
            ax.set_xlim(lo / 1.3, hi * 1.3)
        else:
            pad = (hi - lo) * 0.08 or 1
            ax.set_xlim(lo - pad, hi + pad)
        ax.set_ylim(-0.6, len(cats) - 0.4)
        ax.set_yticks(range(len(cats)), cats)
    elif kind == "dumbbell":
        a, b = gd["series"][0]["x"], gd["series"][1]["x"]
        pos = list(range(len(cats)))
        for i in pos:
            ax.plot([a[i], b[i]], [i, i], color="#999999", lw=1.5, zorder=1)
        for k, ser in enumerate(gd["series"]):
            ax.plot(ser["x"], pos, m, ms=ms, mfc=mfc if m not in "+x" else None, ls="none",
                    color=colour(st, k) or "C%d" % k, zorder=2, label=ser["name"])
        ax.set_yticks(pos, cats)
    else:
        raise Unsupported(f"matplotlib renderer draws no {kind}")
    if "xlim" in gd and kind not in ("arrow",):
        ax.set_xlim(*gd["xlim"])
    if "ylim" in gd:
        ax.set_ylim(*gd["ylim"])
    return twin


def data_ticks(ax, gd, st):
    """ticks=data: a tick at every data x, labels at three of them - the
    first, the middle and the last - rounded to two decimals and set at
    their rounded values, as R's axis(at = ...) draws them
    (BehavioralNetworkScience-059)."""
    xs = sorted({float(x) for ser in gd["series"] for x in ser["x"] if x is not None})
    if not xs:
        return
    at = sorted({round(xs[i], 2) for i in (0, len(xs) // 2, len(xs) - 1)})
    ax.set_xticks(xs, minor=True)
    ax.set_xticks(at, ["%g" % v for v in at])
    length = 0 if st["axline"] == "none" else 3.5
    ax.tick_params(axis="x", which="both", length=length)


def _value_text(v):
    return "%g" % v


def overlay(ax, gd, st, kind):
    if st["overlay"] == "values":
        # (each value printed on its bar, in its segment or cell - the
        # user's PDFs of 2026-12-20: 2310.10887-017, 2401.16228v1-005,
        # 3650212.3652114-010, 2607.04614v1-022)
        fs = float(st["font"])
        if kind in ("heat", "heatp"):
            mat = gd["matrix"]
            off = 0.5 if kind == "heat" else 0.0
            turn = 45 if st["angle"] == "45" else 0
            for j, row in enumerate(mat):
                for i, v in enumerate(row):
                    ax.text(i + off, j + off, _value_text(v), ha="center", va="center", fontsize=fs,
                            rotation=turn, color="white" if v < 5 else "black")
        else:
            from matplotlib.container import BarContainer
            for c in ax.containers:
                if isinstance(c, BarContainer):
                    ax.bar_label(c, labels=[_value_text(r.get_height() if kind != "hbar" else r.get_width())
                                            for r in c.patches],
                                 label_type="center" if kind == "sbar" else "edge", fontsize=fs,
                                 rotation=90 if kind == "sbar" and st["angle"] in ("60", "90") else 0)
        return
    if st["overlay"] == "shade":
        lo, hi = ax.get_xlim()
        ax.axvspan(lo + (hi - lo) * 0.3, lo + (hi - lo) * 0.45, color="#dddddd", zorder=0, lw=0)
    elif st["overlay"] == "annot":
        lo, hi = ax.get_xlim()
        ylo, yhi = ax.get_ylim()
        ax.annotate("peak load", xy=(lo + (hi - lo) * 0.5, ylo + (yhi - ylo) * 0.5),
                    xytext=(lo + (hi - lo) * 0.62, ylo + (yhi - ylo) * 0.85),
                    arrowprops={"arrowstyle": "->", "color": "black"}, fontsize=float(st["font"]))
    elif st["overlay"] == "title-left" and gd.get("title"):
        # (flush left over the plot: matplotlib's loc="left" - 2304.10304v3-007)
        ax.set_title(gd["title"], loc="left", fontsize=float(st["font"]) + 1)
    elif st["overlay"] in ("title-above", "title-same") and gd.get("title"):
        ax.set_title(gd["title"], fontsize=float(st["font"]) + 1)
    elif st["overlay"] == "title-in" and gd.get("title"):
        ax.text(0.97, 0.95, gd["title"], transform=ax.transAxes, ha="right", va="top",
                fontsize=float(st["font"]) + 1)


def main():
    case_file, out, fmt = sys.argv[1], sys.argv[2], sys.argv[3]
    with open(case_file) as f:
        case = json.load(f)
    data = case["data"]
    st, kind = data["style"], data["kind"]
    sns = None
    if case["route"].startswith("seaborn"):
        import seaborn as sns
        if st["panel"] == "grey":
            sns.set_theme(style="darkgrid")
    fs = float(st["font"])
    plt.rcParams.update({"font.size": fs, "axes.labelsize": fs, "xtick.labelsize": fs,
                         "ytick.labelsize": fs, "legend.fontsize": max(fs, 4)})
    if st["tx"] == "type42":
        plt.rcParams["pdf.fonttype"] = 42
    # (SVG text kept as text, set in a font by the converter: matplotlib's
    # default writes each glyph as a path, which made every svg route's text
    # outlined whatever tx said; tx=outlined outlines it afterwards)
    plt.rcParams["svg.fonttype"] = "none"
    # (every vertex drawn: matplotlib's path simplification leaves out
    # vertices on nearly straight stretches - 5000 points drawn as 3548 -
    # which no reader can bring back; pdf-stress bundle of 2026-12-17,
    # seed 14, 8ed54bbbce44)
    plt.rcParams["path.simplify"] = False
    if fmt.startswith("pgf-"):
        if any(ord(ch) > 127 for g in data["graphs"] for ch in "".join(g["categories"])) \
                and fmt == "pgf-pdflatex":
            raise Unsupported("pdfLaTeX sets no non-ASCII names")
        plt.rcParams.update({"pgf.texsystem": fmt[4:], "pgf.rcfonts": False})
    nr, nc, w, h = LAYOUT[st["layout"]]
    # (scales=fixed: every panel on one x and one y scale, labelled on the
    # outer panels only, as sharex and sharey draw them)
    fixed = st.get("scales", "free") == "fixed"
    fig, axes = plt.subplots(nr, nc, figsize=(w, h), squeeze=False,
                             sharex=st["layout"] == "stack2" or fixed, sharey=fixed)
    axs = [a for row in axes for a in row]
    graphs = data["graphs"]
    if st["layout"] == "inset":
        axs.append(axs[0].inset_axes([0.6, 0.55, 0.35, 0.35]))
    titles = data.get("axis_titles")
    for gi, (ax, gd) in enumerate(zip(axs, graphs)):
        twin = draw(ax, gd, st, kind, sns, rasterise=kind == "rast")
        if kind not in ("heat", "heatp"):
            set_scale(ax, gd, st, kind)
        style_axes(ax, st, kind)
        if st["ticks"] == "data" and kind in ("sc", "ln", "lm", "step", "eb", "spike"):
            data_ticks(ax, gd, st)
        if twin is not None:
            set_scale(twin, gd, st, kind)
        if titles and not (st["layout"] == "inset" and gi == 1):
            if not (st["layout"] == "stack2" and gi == 0):
                ax.set_xlabel(titles[0])
            ax.set_ylabel(titles[1])
        overlay(ax, gd, st, kind)
        if st["layout"] == "row-headings" and gd.get("title") and st["overlay"] != "title-left":
            ax.set_title(gd["title"], fontsize=fs + 1)
        if kind in ("sc", "ln", "lm", "step", "eb", "gbar", "sbar", "area", "dumbbell") and \
                len(gd["series"]) > 1 and (gi == 0 or st["layout"] != "inset"):
            if twin is not None:
                h1, l1 = ax.get_legend_handles_labels()
                h2, l2 = twin.get_legend_handles_labels()
                legend(ax, st, h1 + h2, l1 + l2)
            else:
                legend(ax, st)
    if kind == "rast":
        fig.set_dpi(100)
    kw = {"dpi": 100} if kind == "rast" else {}
    if st["legend"] == "shared" and len(axs) > 1:
        # (one legend for the grid, over it: cellBiologyByTheNumbersJuly2015-255)
        hs, ls_ = axs[0].get_legend_handles_labels()
        if hs:
            fig.legend(hs, ls_, loc="upper center", ncol=len(hs), frameon=st["lgframe"] == "boxed",
                       fontsize=max(fs, 4))
            fig.tight_layout(rect=(0, 0, 1, 0.93))
    elif st["layout"] == "row-headings":
        # (a heading over each row of titled panels: interaction-structure-
        # constrains-emergence-conventions-004's Accuracy, Words from describer)
        fig.tight_layout(rect=(0, 0, 1, 0.95), h_pad=3.0)
        for r in range(nr):
            row_axes = axs[r * nc:(r + 1) * nc]
            top = max(a.get_position().y1 for a in row_axes)
            fig.text(0.5, min(top + 0.055, 0.99), graphs[r * nc].get("row_heading", ""), ha="center", va="bottom",
                     fontsize=fs + 2, weight="bold")
    elif st["legend"] not in ("out-right",):
        fig.tight_layout()
    if (whole := data.get("shared_titles")) and st["layout"] != "row-headings":
        # (one description each way for the grid: opeq-012, 770400a167-006)
        fig.supxlabel(whole[0], fontsize=fs + 1)
        fig.supylabel(whole[1], fontsize=fs + 1)
        if st["legend"] not in ("out-right", "shared"):
            fig.tight_layout()
    if True:
        if fmt == "pdf":
            fig.savefig(out, format="pdf", **kw)
        elif fmt.startswith("pgf-"):
            fig.savefig(out, backend="pgf", **kw)
        elif fmt == "cairo":
            fig.savefig(out, backend="cairo", format="pdf", **kw)
        elif fmt == "svg":
            fig.savefig(out, format="svg", **kw)
        elif fmt == "ps":
            # (PostScript, made a PDF by Ghostscript afterwards)
            # (a figure wider or higher than the paper as EPS, cropped to
            # its own size: on letter its outer panels were cut off - seed
            # 18's da05971e2e5b, grid2x6)
            w, h = fig.get_size_inches()
            fig.savefig(out, format="eps" if w > 8.5 or h > 11 else "ps", **kw)
        else:
            raise Unsupported("format " + fmt)
    if not os.path.exists(out):
        sys.exit("no output written")


if __name__ == "__main__":
    try:
        main()
    except Unsupported as e:
        sys.stderr.write(f"UNSUPPORTED: {e}\n")
        sys.exit(3)
