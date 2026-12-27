"""render_gnuplot.py: draw a pdf-stress case with gnuplot.

Usage: python3 -I render_gnuplot.py CASE.json OUT.pdf TERMINAL (run in the
case's directory).  TERMINAL: pdfcairo, postscript (then Ghostscript), svg
(then rsvg-convert), cairolatex (then pdflatex).  Exit 3 (UNSUPPORTED) for a value it cannot draw.
"""
import json
import os
import subprocess
import sys

PT = {("circle", "filled"): 7, ("circle", "open"): 6, ("square", "filled"): 5, ("square", "open"): 4,
      ("triangle", "filled"): 9, ("triangle", "open"): 8, ("diamond", "filled"): 13, ("diamond", "open"): 12,
      ("plus", "filled"): 1, ("plus", "open"): 1, ("cross", "filled"): 2, ("cross", "open"): 2,
      ("star", "filled"): 3, ("star", "open"): 3}
DT = {"solid": 1, "dashed": 2, "dotted": 3, "dashdot": 4}
DEFAULT_COLOURS = ["#9400d3", "#009e73", "#56b4e9", "#e69f00", "#f0e442", "#0072b2", "#e51e10", "#000000"]
LAYOUT = {"single": (1, 1, 4.6, 3.3), "side2": (1, 2, 7.5, 3.2), "stack2": (2, 1, 4.6, 5.2),
          "grid2x2": (2, 2, 7.0, 5.4), "grid3x3": (3, 3, 7.5, 7.0), "inset": (1, 1, 4.6, 3.3)}


def unsupported(why):
    sys.stderr.write(f"UNSUPPORTED: {why}\n")
    sys.exit(3)


def q(s):
    return '"{}"'.format(str(s).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n"))


def num(v):
    return "NaN" if v is None else repr(float(v))


def main():
    case_file, out, term = sys.argv[1], sys.argv[2], sys.argv[3]
    with open(case_file, encoding="utf-8") as fh:
        case = json.load(fh)
    data = case["data"]
    st, kind = data["style"], data["kind"]
    cols = st.get("colours") or DEFAULT_COLOURS
    fs = float(st["font"])
    nr, nc, w, h = LAYOUT[st["layout"]]
    lines = []
    if term == "pdfcairo":
        lines.append(f"set terminal pdfcairo size {w:g}in,{h:g}in font \",{fs:g}\"")
        target = out
    elif term == "postscript":
        lines.append(f"set terminal postscript eps color size {w:g}in,{h:g}in font \"Helvetica,{fs * 2:g}\"")
        target = "drawn.eps"
    elif term == "svg":
        lines.append("set terminal svg size %d,%d font \"Arial,%g\"" % (w * 96, h * 96, fs * 1.33))
        target = "drawn.svg"
    elif term == "cairolatex":
        # (the drawing a PDF, its text a LaTeX file that sets it over the
        # drawing: pdflatex makes the page; the font size is a class option,
        # and LaTeX has no size file under 8 pt, extsizes' size8.clo - seed 6
        # on Mint: "File `size6.clo' not found", 13 cases)
        if fs < 8:
            unsupported(f"cairolatex: LaTeX has no {fs:g} pt class size")
        lines.append(f"set terminal cairolatex pdf standalone size {w:g}in,{h:g}in font \",{fs:g}\"")
        target = "drawn-gp.tex"
    else:
        unsupported("terminal " + term)
    lines.append(f"set output {q(target)}")
    if st["decimal"] == "comma":
        lines.append("set decimalsign ','")
    pt = PT[(st["shape"], st["fill"])]
    ps = float(st["msize"]) / 6.0
    dt = DT[st["dash"]]
    lw = float(st["lw"])
    if st["layout"] in ("side2", "stack2", "grid2x2", "grid3x3"):
        lines.append("set multiplot layout %d,%d" % (nr, nc))
    elif st["layout"] == "inset":
        lines.append("set multiplot")
    for gi, g in enumerate(data["graphs"]):
        if st["layout"] == "inset":
            if gi == 0:
                lines.append("set origin 0,0; set size 1,1")
            else:
                lines.append("set origin 0.55,0.5; set size 0.4,0.42; unset xlabel; unset ylabel")
        lines += graph(g, gi, st, kind, cols, pt, ps, dt, lw, data)
    if st["layout"] != "single":
        lines.append("unset multiplot")
    lines.append("set output")
    with open("drawn.gp", "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    r = subprocess.run(["gnuplot", "drawn.gp"], stderr=subprocess.PIPE, check=False)
    sys.stderr.write(r.stderr.decode("utf-8", "replace"))
    if r.returncode != 0:
        sys.exit(1)
    if term == "postscript":
        # (no automatic page rotation: with its names turned 90 degrees, most
        # text upright, Ghostscript turned the page of a bar chart into
        # horizontal bars - pdf-stress seed 8, fcc9a3a22943, its truth
        # upright bars; every other gs call here says so too)
        subprocess.run(["gs", "-q", "-dNOPAUSE", "-dBATCH", "-dSAFER", "-sDEVICE=pdfwrite", "-dEPSCrop",
                        "-dAutoRotatePages=/None", "-sOutputFile=" + out, target], check=True)
    elif term == "svg":
        subprocess.run(["rsvg-convert", "-f", "pdf", "-o", out, target], check=True)
    elif term == "cairolatex":
        r = subprocess.run(["pdflatex", "-interaction=nonstopmode", "-halt-on-error", target],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False)
        if r.returncode != 0:
            sys.stderr.write("pdflatex: " + "; ".join(x for x in r.stdout.decode("utf-8", "replace").splitlines()
                                                       if x.startswith("!"))[:300] + "\n")
            sys.exit(1)
        os.replace("drawn-gp.pdf", out)


def graph(g, gi, st, kind, cols, pt, ps, dt, lw, data):
    L = ["reset session" if False else "unset object; unset label; unset arrow; unset logscale; unset xdata",
         "set xtics; set ytics; unset y2tics; set ytics mirror; set key noautotitle"]
    fs = float(st["font"])
    titles = data.get("axis_titles")
    if titles:
        L.append(f"set xlabel {q(titles[0])}; set ylabel {q(titles[1])}")
    L.append("set tics %s" % ("in" if st["ticks"] == "in" else "out"))
    if st["ticks"] == "none":
        L.append("set tics scale 0")
    if st["ticks"] == "minor":
        L.append("set mxtics 5; set mytics 5")
    if st["axline"] == "open":
        L.append("set border 3; set xtics nomirror; set ytics nomirror")
    elif st["axline"] == "gridonly":
        L.append("set border 0; set grid lc rgb '#cccccc'")
    else:
        L.append("set border 15")
    if st["grid"] == "major":
        L.append("set grid")
    elif st["grid"] == "minor":
        L.append("set grid mxtics mytics xtics ytics")
    elif st["grid"] == "dotted":
        L.append("set grid lt 0")
    elif st["axline"] != "gridonly":
        L.append("unset grid")
    if st["panel"] == "grey":
        L.append("set object 1 rectangle from graph 0,0 to graph 1,1 behind fc rgb '#ebebeb' fs solid noborder")
    ang = int(st["angle"])
    if ang:
        # (turned counterclockwise, the end of each name at its tick: the
        # name hangs down and away from the axis - by -45 it ran up into
        # the plot, pdf-stress bundle of 2026-12-18, seed 17, 9a250545db4e)
        L.append("set xtics rotate by %d right" % ang)
    vax = "y"
    if g["yscale"] == "log":
        L.append("set logscale %s" % ("x" if kind == "hbar" else "y"))
    if g["yscale"] == "pct":
        L.append("set format %s '%%g%%%%'" % ("x" if kind == "hbar" else "y"))
    if g["yscale"] == "sci":
        L.append("set format %s '%%.1e'" % ("x" if kind == "hbar" else "y"))
    if st["legend"] == "none":
        L.append("unset key")
    else:
        L.append("set key {} {}".format("top right" if st["legend"] == "in-tr" else "bottom left",
                                     "box" if st["lgframe"] == "boxed" else "nobox"))
    if st["overlay"] == "title-in" and g.get("title"):
        L.append("set label {} at graph 0.97,0.95 right".format(q(g["title"])))
    if st["overlay"] == "annot":
        L.append("set arrow from graph 0.62,0.82 to graph 0.5,0.5; set label 'peak load' at graph 0.62,0.86 center")
    if st["overlay"] == "shade":
        L.append("set object 2 rectangle from graph 0.3,0 to graph 0.45,1 behind fc rgb '#dddddd' fs solid noborder")
    if "xlim" in g:
        L.append("set xrange [{}:{}]".format(num(g["xlim"][0]), num(g["xlim"][1])))
    else:
        L.append("set xrange [*:*]")
    if "ylim" in g:
        L.append("set yrange [{}:{}]".format(num(g["ylim"][0]), num(g["ylim"][1])))
    else:
        L.append("set yrange [*:*]")
    cats = g["categories"]
    plots = []
    dfile = "g%d.dat" % gi
    rows = []
    if kind in ("sc", "ln", "lm", "step", "eb"):
        if g["xscale"] == "date":
            L.append("set xdata time; set timefmt '%Y-%m-%d'; set format x '%b %Y'")
        right_used = False
        for i, s in enumerate(g["series"]):
            block = []
            for j, x in enumerate(s["x"]):
                y = s["y"][j]
                extra = ""
                if kind == "eb":
                    extra = " {} {}".format(num(s["lo"][j]), num(s["hi"][j]))
                block.append("{} {}{}".format(x if g["xscale"] == "date" else num(x), num(y), extra))
            rows.append("\n".join(block))
            c = cols[i % len(cols)]
            axes = "axes x1y2" if s.get("right") or st["side"] == "right" else ""
            right_used = right_used or bool(axes)
            title = "title {}".format(q(s["name"])) if st["legend"] != "none" and len(g["series"]) > 1 else "notitle"
            using = "1:2" if kind != "eb" else "1:2:3:4"
            style = {"sc": "points pt %d ps %g" % (pt, ps), "ln": "lines dt %d lw %g" % (dt, lw),
                     "lm": "linespoints pt %d ps %g dt %d lw %g" % (pt, ps, dt, lw),
                     "step": "fsteps dt %d lw %g" % (dt, lw),
                     "eb": "yerrorbars pt %d ps %g" % (pt, ps)}[kind]
            plots.append("%s index %d using %s %s with %s lc rgb %s %s" % (q(dfile), i, using, axes, style, q(c), title))
        if right_used:
            L.append("set y2tics; set ytics nomirror")
            if g["yscale"] == "log":
                L.append("set logscale y2")
            if st["side"] == "right":
                L.append("unset ytics")
        with open(dfile, "w") as f:
            f.write("\n\n\n".join(rows) + "\n")
    elif kind in ("bar", "hbar", "gbar", "sbar"):
        n = len(cats)
        len(g["series"])
        with open(dfile, "w", encoding="utf-8") as f:
            for j in range(n):
                f.write("%d %s %s\n" % (j, q(cats[j]), " ".join(num(s["y"][j]) for s in g["series"])))
        L.append("set style fill solid noborder")
        if kind == "hbar":
            L.append("set ytics ({})".format(", ".join("%s %d" % (q(c), j) for j, c in enumerate(cats))))
            L.append("set yrange [-0.6:%g]" % (n - 0.4))
            if g["yscale"] == "log":
                # (the range of boxxyerror's ends is not looked at on a log
                # scale: a bar to 121 ended at 100 - seed 21's 1f0841cf7851)
                vals = [v for s in g["series"] for v in s["y"] if v]
                L.append(f"set xrange [{num(min(vals) / 2)}:{num(max(vals) * 1.2)}]")
            plots.append(f"{q(dfile)} using (($3)/2):1:(($3)/2):(0.4) with boxxyerror lc rgb {q(cols[0])} notitle")
        elif kind == "bar":
            L.append("set boxwidth 0.8; set xrange [-0.6:%g]" % (n - 0.4))
            plots.append(f"{q(dfile)} using 1:3:xtic(2) with boxes lc rgb {q(cols[0])} notitle")
        else:
            L.append("set style data histogram")
            L.append("set style histogram %s" % ("rowstacked" if kind == "sbar" else "clustered gap 1"))
            L.append("set boxwidth 0.8; set xrange [-0.6:%g]" % (n - 0.4))
            for i, s in enumerate(g["series"]):
                title = q(s["name"]) if st["legend"] != "none" else "''"
                plots.append("%s using %d%s lc rgb %s title %s" % (q(dfile) if i == 0 else "''", 3 + i,
                                                                    ":xtic(2)" if i == 0 else "",
                                                                    q(cols[i % len(cols)]), title))
            if st["legend"] == "none":
                L.append("unset key")
    elif kind == "hist":
        e = g["edges"]
        with open(dfile, "w") as f:
            for j, c in enumerate(g["counts"]):
                f.write(f"{num((e[j] + e[j + 1]) / 2)} {c}\n")
        L.append(f"set boxwidth {num(e[1] - e[0])}; set style fill solid border lc rgb 'white'")
        # (counts from 0: autoscaled, the y axis starts at the smallest count,
        # whose bar then has no height and is not drawn - bundle of
        # 2026-12-15, seed 3, d1fc3a5d1d37)
        if "ylim" not in g:
            L.append("set yrange [0:*]")
        plots.append(f"{q(dfile)} using 1:2 with boxes lc rgb {q(cols[0])} notitle")
    elif kind == "heat":
        rws = g["rows"]
        with open(dfile, "w") as f:
            for r, row in enumerate(g["matrix"]):
                for c, v in enumerate(row):
                    f.write("%d %d %s\n" % (c, r, num(v)))
                f.write("\n")
        L.append("set xtics ({})".format(", ".join("%s %d" % (q(c), j) for j, c in enumerate(cats))))
        L.append("set ytics ({})".format(", ".join("%s %d" % (q(c), j) for j, c in enumerate(rws))))
        L.append("set cbrange [0:10]; set palette viridis" if False else "set cbrange [0:10]; set palette defined (0 '#440154', 5 '#21918c', 10 '#fde725')")
        L.append(f"set xrange [-0.5:{len(cats) - 0.5:g}]; set yrange [-0.5:{len(rws) - 0.5:g}]")
        plots.append(f"{q(dfile)} using 1:2:3 with image pixels notitle")
    else:
        unsupported(f"gnuplot renderer draws no {kind}")
    L.append("plot " + ", \\\n  ".join(plots))
    _ = (vax, fs)
    return L


if __name__ == "__main__":
    main()
