"""render_pgfplots.py: draw a pdf-stress case with pgfplots.

Usage: python3 -I render_pgfplots.py CASE.json OUT.pdf ENGINE (run in the
case's directory).  ENGINE: pdflatex, lualatex, xelatex.  Box plots are drawn
"prepared" from the statistics of the truth (type 7 quantiles).  Exit 3
(UNSUPPORTED) for a value it cannot draw.
"""
import json
import math
import shutil
import subprocess
import sys

MARK = {("circle", "filled"): "*", ("circle", "open"): "o", ("square", "filled"): "square*",
        ("square", "open"): "square", ("triangle", "filled"): "triangle*", ("triangle", "open"): "triangle",
        ("diamond", "filled"): "diamond*", ("diamond", "open"): "diamond", ("plus", "filled"): "+",
        ("plus", "open"): "+", ("cross", "filled"): "x", ("cross", "open"): "x", ("star", "filled"): "star",
        ("star", "open"): "star"}
DASH = {"solid": "solid", "dashed": "dashed", "dotted": "dotted", "dashdot": "dashdotted"}
LAYOUT = {"single": (1, 1, 4.6, 3.3), "side2": (1, 2, 7.5, 3.2), "stack2": (2, 1, 4.6, 5.2),
          "grid2x2": (2, 2, 7.0, 5.4), "grid3x3": (3, 3, 7.5, 7.0), "inset": (1, 1, 4.6, 3.3)}
DEFAULT = ["blue", "red", "brown!60!black", "black", "teal", "orange", "violet", "cyan!60!black"]


def unsupported(why):
    sys.stderr.write("UNSUPPORTED: %s\n" % why)
    sys.exit(3)


def tex(s):
    out = str(s)
    for a, b in (("\\", "\\textbackslash{}"), ("&", "\\&"), ("%", "\\%"), ("$", "\\$"), ("#", "\\#"),
                 ("_", "\\_"), ("{", "\\{"), ("}", "\\}")):
        out = out.replace(a, b)
    return out.replace("\n", "\\\\")


def n(v):
    return "nan" if v is None else ("%.10g" % float(v))


def colour_defs(cols):
    if not cols:
        return [], DEFAULT
    defs, names = [], []
    for i, c in enumerate(cols):
        defs.append("\\definecolor{s%d}{HTML}{%s}" % (i, c.lstrip("#").upper()))
        names.append("s%d" % i)
    return defs, names


def box_stats(xs):
    s = sorted(xs)

    def q(p):
        h = (len(s) - 1) * p
        lo = math.floor(h)
        hi = min(lo + 1, len(s) - 1)
        return s[lo] + (h - lo) * (s[hi] - s[lo])
    q1, med, q3 = q(0.25), q(0.5), q(0.75)
    iqr = q3 - q1
    inside = [x for x in s if q1 - 1.5 * iqr <= x <= q3 + 1.5 * iqr]
    out = [x for x in s if x < q1 - 1.5 * iqr or x > q3 + 1.5 * iqr]
    return q1, med, q3, min(inside), max(inside), out


def month_starts(dates, most=7):
    """The first days of the months within ISO `dates`' range, every k
    months for `most` at most (ISO strings)."""
    lo, hi = min(dates)[:10], max(dates)[:10]
    y, m = int(lo[:4]), int(lo[5:7])
    if lo[8:10] != "01":
        y, m = (y, m + 1) if m < 12 else (y + 1, 1)
    out = []
    while "%04d-%02d-01" % (y, m) <= hi:
        out.append("%04d-%02d-01" % (y, m))
        y, m = (y, m + 1) if m < 12 else (y + 1, 1)
    k = max(1, math.ceil(len(out) / most))
    return out[::k]


def axis_options(g, gi, st, kind, data, cats, cnames):
    o = []
    fs = float(st["font"])
    o.append("tick label style={font=\\fontsize{%g}{%g}\\selectfont}" % (fs, fs * 1.2))
    o.append("label style={font=\\fontsize{%g}{%g}\\selectfont}" % (fs, fs * 1.2))
    o.append("legend style={font=\\fontsize{%g}{%g}\\selectfont%s}" % (max(fs, 4), max(fs, 4) * 1.2,
                                                                       "" if st["lgframe"] == "boxed" else ", draw=none"))
    titles = data.get("axis_titles")
    if titles and kind != "hbar":
        o += ["xlabel={%s}" % tex(titles[0]), "ylabel={%s}" % tex(titles[1])]
    elif titles:
        o += ["xlabel={%s}" % tex(titles[1]), "ylabel={%s}" % tex(titles[0])]
    if st["ticks"] == "in":
        o.append("tick align=inside")
    elif st["ticks"] == "out":
        o.append("tick align=outside")
    elif st["ticks"] == "none":
        o.append("major tick length=0pt")
    elif st["ticks"] == "minor":
        o.append("minor tick num=4")
    if st["axline"] == "open":
        o.append("axis lines*=left")
    elif st["axline"] == "gridonly":
        o += ["axis line style={draw=none}", "grid=major", "major tick length=0pt"]
    if st["grid"] == "major":
        o.append("grid=major")
    elif st["grid"] == "minor":
        o += ["grid=both", "minor tick num=4"]
    elif st["grid"] == "dotted":
        o += ["grid=major", "grid style={dotted, gray}"]
    if st["panel"] == "grey":
        o.append("axis background/.style={fill=gray!15}")
    ang = int(st["angle"])
    if ang:
        o.append("xticklabel style={rotate=%d, anchor=%s}" % (ang, "east"))
    vax = "x" if kind == "hbar" else "y"
    if g["yscale"] == "log":
        o.append("%smode=log" % vax)
    if g["yscale"] == "pct":
        o.append("%sticklabel={\\pgfmathprintnumber{\\tick}\\%%}" % vax)
    if g["yscale"] == "sci":
        o.append("%sticklabel style={/pgf/number format/sci}" % vax)
    if st["decimal"] == "comma":
        o.append("/pgf/number format/use comma")
    if st["side"] == "right":
        o.append("axis y line*=right")
    if st["side"] == "top":
        o.append("axis x line*=top")
    leg = st["legend"]
    if leg == "in-tr":
        o.append("legend pos=north east")
    elif leg == "in-bl":
        o.append("legend pos=south west")
    elif leg == "out-right":
        o.append("legend pos=outer north east")
    elif leg == "above":
        o.append("legend style={at={(0.5,1.03)}, anchor=south, legend columns=-1}")
    if kind == "box":
        # (upright: TeX Live 2023's pgfplots drew a prepared box along x,
        # over the category axis - bundle of 2026-12-15, seed 4, f7a2209d0c7e)
        o.append("boxplot/draw direction=y")
    if kind == "box":       # boxes of one value: an axis span round it (pgfplots cannot size a range of 0)
        if g["yscale"] == "log" and any(min(s["samples"]) == max(s["samples"]) for s in g["series"]):
            unsupported("pgfplots: a prepared box of no height on a log axis stops TeX")
        vals = [v for s in g["series"] for v in s["samples"]]
        if vals and min(vals) == max(vals):
            v = vals[0]
            o.append("ymin=%s, ymax=%s" % (n(v - (abs(v) or 1)), n(v + (abs(v) or 1))))
    if "xlim" in g:
        o.append("xmin=%s, xmax=%s" % (n(g["xlim"][0]), n(g["xlim"][1])))
    if "ylim" in g:
        o.append("ymin=%s, ymax=%s" % (n(g["ylim"][0]), n(g["ylim"][1])))
    if kind in ("bar", "gbar", "sbar", "fbar", "box"):
        o.append("xtick={%s}, xticklabels={%s}" % (",".join(str(i) for i in range(len(cats))),
                                                   ",".join("{%s}" % tex(c) for c in cats)))
        # (names of two lines in a smaller font: at the normal size the
        # second lines ran together, "setting 1setting 2" - bundle of
        # 2026-12-17, seed 15, 871e78722ae7)
        multi = any("\n" in str(c) for c in cats)
        o.append(("xticklabel style={align=center%s}" % (", font=\\scriptsize" if multi else "")) if not ang else "")
        o.append("enlarge x limits=%g" % (0.5 / max(len(cats), 1) + 0.05))
        if kind == "sbar":
            o.append("ybar stacked")
        elif kind in ("bar", "gbar"):
            o.append("ybar, bar width=%gpt" % max(1.0, 120.0 / max(len(cats), 1) / max(len(g["series"]), 1)))
    if kind == "hbar":
        o.append("ytick={%s}, yticklabels={%s}, xbar, bar width=%gpt, enlarge y limits=%g" % (
            ",".join(str(i) for i in range(len(cats))), ",".join("{%s}" % tex(c) for c in cats),
            max(1.0, 100.0 / max(len(cats), 1)), 0.5 / max(len(cats), 1) + 0.05))
    if kind == "hist":
        # (labels at the bins' edges, on their ticks: ybar interval sets
        # each in the middle of its bin, naming the bin by its left edge -
        # bundle 2026-12-15, 6583372b8822, read as bars at -2, -1.5, -1
        # for bins centred on -1.75, -1.25, -0.75)
        o.append("ybar interval, x tick label as interval=false")
    if kind == "area":
        o.append("stack plots=y, area style, enlarge x limits=false")
    if g["xscale"] == "date":
        # (ticks on the first of a month: pgfplots put its own ticks days
        # apart under year-month labels, "2020-1" written twice - seed 6,
        # 60ceb40d8a3c)
        starts = month_starts([x for s in g["series"] for x in s["x"] if x])
        if len(starts) >= 3:
            o.append("date coordinates in=x, xticklabel={\\year-\\month}, xtick={%s}" % ",".join(starts))
        else:       # (under three month starts: whole dates)
            o.append("date coordinates in=x, xticklabel={\\year-\\month-\\day}")
    return [x for x in o if x]


def plots(g, st, kind, cnames):
    P = []
    m = MARK[(st["shape"], st["fill"])]
    ms = float(st["msize"]) / 2.0
    dash = DASH[st["dash"]]
    lw = float(st["lw"])
    cats = g["categories"]
    for i, s in enumerate(g.get("series", [])):
        c = cnames[i % len(cnames)]
        name = s.get("name", "")
        if kind in ("sc", "ln", "lm", "step", "eb"):
            if s.get("right"):
                continue
            opt = {"sc": "only marks, mark=%s, mark size=%gpt" % (m, ms),
                   "ln": "no marks, %s, line width=%gpt" % (dash, lw),
                   "lm": "mark=%s, mark size=%gpt, %s, line width=%gpt" % (m, ms, dash, lw),
                   "step": "no marks, const plot, %s, line width=%gpt" % (dash, lw),
                   "eb": "only marks, mark=%s, mark size=%gpt" % (m, ms)}[kind]
            pts = []
            for j, x in enumerate(s["x"]):
                y = s["y"][j]
                if y is None:
                    pts.append("")
                    continue
                xs = x if g["xscale"] == "date" else n(x)
                if kind == "eb":
                    pts.append("(%s,%s) += (0,%s) -= (0,%s)" % (xs, n(y), n(s["hi"][j] - y), n(y - s["lo"][j])))
                else:
                    pts.append("(%s,%s)" % (xs, n(y)))
            if kind == "eb":    # the error-bar keys last: after .cd every key is one of theirs
                opt += ", color=%s, unbounded coords=jump, error bars/.cd, y dir=both, y explicit%s" % (
                    c, ", error mark=none" if st["err"] == "nocaps" else "")
            else:
                opt += ", color=%s, unbounded coords=jump" % c
            P.append("\\addplot[%s] coordinates {%s};" % (opt, " ".join(pts)))
        elif kind in ("bar", "gbar", "sbar"):
            P.append("\\addplot[fill=%s, draw=none] coordinates {%s};" % (
                c, " ".join("(%d,%s)" % (j, n(v)) for j, v in enumerate(s["y"]) if v is not None)))
        elif kind == "hbar":
            P.append("\\addplot[fill=%s, draw=none] coordinates {%s};" % (
                c, " ".join("(%s,%d)" % (n(v), j) for j, v in enumerate(s["y"]) if v is not None)))
        elif kind == "area":
            P.append("\\addplot[fill=%s, draw=none] coordinates {%s} \\closedcycle;" % (
                c, " ".join("(%s,%s)" % (n(x), n(y)) for x, y in zip(s["x"], s["y"]))))
        elif kind == "box":
            q1, med, q3, lo, hi, out = box_stats(s["samples"])
            P.append("\\addplot[boxplot prepared={draw position=%d, lower whisker=%s, lower quartile=%s, "
                     "median=%s, upper quartile=%s, upper whisker=%s}, color=black, mark=*] coordinates {%s};"
                     % (i, n(lo), n(q1), n(med), n(q3), n(hi), " ".join("(0,%s)" % n(v) for v in out)))
            # (mark=*: \addplot without + draws no marks, so the outliers the
            # truth lists were not drawn - bundle of 2026-12-16, seed 11,
            # 2c00c801e5e9)
        if kind in ("sc", "ln", "lm", "step", "eb", "gbar", "sbar", "area") and st["legend"] not in ("none",) \
                and len(g["series"]) > 1:
            P.append("\\addlegendentry{%s}" % tex(name))
    if kind == "hist":
        e = g["edges"]
        P.append("\\addplot[fill=%s, draw=white] coordinates {%s};" % (
            cnames[0], " ".join("(%s,%s)" % (n(e[j]), c) for j, c in enumerate(g["counts"] + [g["counts"][-1]]))))
    _ = cats
    return P


def main():
    case_file, out, engine = sys.argv[1], sys.argv[2], sys.argv[3]
    with open(case_file, encoding="utf-8") as fh:
        case = json.load(fh)
    data = case["data"]
    st, kind = data["style"], data["kind"]
    if kind not in ("sc", "ln", "lm", "step", "bar", "hbar", "sbar", "gbar", "hist", "area", "eb", "box"):
        unsupported("pgfplots renderer draws no %s" % kind)
    names = "".join("".join(g["categories"]) + "".join(s.get("name", "") for s in g.get("series", []))
                    for g in data["graphs"])
    if engine == "pdflatex" and any(ord(ch) > 255 for ch in names):
        unsupported("pdfLaTeX sets no characters beyond Latin-1 here")
    npts = sum(len(s.get("x", s.get("y", []))) for g in data["graphs"] for s in g.get("series", []))
    if npts > 1500 and engine != "lualatex":
        unsupported("pgfplots: %d points exceed TeX's fixed main memory (%s)" % (npts, engine))
    if st["side"] == "twin":
        unsupported("pgfplots renderer draws no twin scales yet")
    defs, cnames = colour_defs(data["style"].get("colours"))
    nr, nc, w, h = LAYOUT[st["layout"]]
    body = []
    graphs = data["graphs"]
    if st["layout"] in ("side2", "stack2", "grid2x2", "grid3x3"):
        body.append("\\begin{groupplot}[group style={group size=%d by %d, horizontal sep=1.6cm, vertical sep=1.6cm}, "
                    "width=%gin, height=%gin]" % (nc, nr, w / nc * 0.85, h / nr * 0.8))
        for gi, g in enumerate(graphs):
            body.append("\\nextgroupplot[%s]" % ", ".join(axis_options(g, gi, st, kind, data, g["categories"], cnames)))
            body += decorations(g, st)
            body += plots(g, st, kind, cnames)
        body.append("\\end{groupplot}")
    else:
        for gi, g in enumerate(graphs):
            opts = axis_options(g, gi, st, kind, data, g["categories"], cnames)
            if gi == 0:
                opts += ["width=%gin" % (w * 0.85), "height=%gin" % (h * 0.85), "name=main"]
            else:       # the inset in the main plot's top right corner
                opts += ["at={(main.north east)}", "anchor=north east", "xshift=-0.25in", "yshift=-0.2in",
                         "width=%gin" % (w * 0.4), "height=%gin" % (h * 0.4), "xlabel={}", "ylabel={}",
                         "axis background/.style={fill=white}"]
            body.append("\\begin{axis}[%s]" % ", ".join(opts))
            body += decorations(g, st)
            body += plots(g, st, kind, cnames)
            body.append("\\end{axis}")
    # a page of the figure's size (standalone needs luatex85.sty under LuaLaTeX)
    pre = ["\\documentclass{article}",
           "\\usepackage[paperwidth=%gin, paperheight=%gin, margin=0.15in]{geometry}" % (
               w + 1.6 if st["legend"] == "out-right" else w + 0.4, h + 0.5),
           "\\pagestyle{empty}"]
    if engine == "pdflatex":
        pre += ["\\usepackage[utf8]{inputenc}", "\\usepackage[T1]{fontenc}"]
    pre += ["\\usepackage{pgfplots}", "\\pgfplotsset{compat=1.17}", "\\usepgfplotslibrary{groupplots,dateplot,statistics}"]
    doc = "\n".join(pre + defs + ["\\begin{document}", "\\noindent\\begin{tikzpicture}"] + body +
                    ["\\end{tikzpicture}", "\\end{document}"]) + "\n"
    with open("drawn.tex", "w", encoding="utf-8") as f:
        f.write(doc)
    r = subprocess.run([engine, "-interaction=nonstopmode", "-halt-on-error", "drawn.tex"],
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False)
    if r.returncode != 0:
        lines = r.stdout.decode("utf-8", "replace").splitlines()
        sys.stderr.write("\n".join([x for x in lines if x.startswith("!")][:3] or lines[-5:]) + "\n")
        sys.exit(1)
    shutil.move("drawn.pdf", out)


def decorations(g, st):
    D = []
    if st["overlay"] == "title-in" and g.get("title"):
        D.append("\\node[anchor=north east] at (rel axis cs:0.97,0.95) {%s};" % tex(g["title"]))
    if st["overlay"] == "annot":
        D.append("\\draw[->] (rel axis cs:0.62,0.82) -- (rel axis cs:0.5,0.5);")
        D.append("\\node at (rel axis cs:0.62,0.87) {peak load};")
    if st["overlay"] == "shade":
        D.append("\\fill[gray!20] (rel axis cs:0.3,0) rectangle (rel axis cs:0.45,1);")
    return D


if __name__ == "__main__":
    main()
