"""render_tools.py: draw a pdf-stress case with a tool that is given a small
source file of its own: Asymptote, GNU plotutils' graph, Grace, PyX,
PSTricks (pst-plot), Veusz, grap with groff, pygal.

Usage: python3 -I render_tools.py CASE.json OUT.pdf ROUTE (run in the
case's directory).  Exit 3 (UNSUPPORTED) for a value it cannot draw.

These routes draw the plain cases: one plot a page, a frame, ticks out, no
legend; dims.ROUTE_CANNOT keeps the generator to what they draw, and a value
reaching here anyway is UNSUPPORTED.
"""
import json
import math
import os
import subprocess
import sys

PALETTE = ["#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd", "#8c564b", "#e377c2", "#7f7f7f"]
W_IN, H_IN = 4.6, 3.3


def unsupported(why):
    sys.stderr.write(f"UNSUPPORTED: {why}\n")
    sys.exit(3)


def run(cmd, out_name=None, env=None, stdin=None, stdout=None):
    """Run CMD; on failure write its last error lines to stderr and exit 1."""
    r = subprocess.run(cmd, stdin=stdin, stdout=stdout or subprocess.PIPE, stderr=subprocess.PIPE,
                       env=env, check=False, timeout=240)
    err = (r.stderr or b"").decode("utf-8", "replace")
    if stdout is None:
        err = (r.stdout or b"").decode("utf-8", "replace") + err
    if r.returncode != 0 or (out_name and not os.path.exists(out_name)):
        lines = [x for x in err.splitlines() if x.strip()]
        bad = [x for x in lines if x.startswith("!") or "rror" in x] or lines[-2:]
        sys.stderr.write("%s: %s\n" % (os.path.basename(cmd[0]), "; ".join(bad)[:400]))
        sys.exit(1)
    return r


def ps_to_pdf(ps, out, eps=True):
    run(["gs", "-q", "-dNOPAUSE", "-dBATCH", "-dSAFER", "-sDEVICE=pdfwrite", "-dAutoRotatePages=/None"]
        + (["-dEPSCrop"] if eps else []) + ["-sOutputFile=" + out, ps], out)


def nice_ticks(lo, hi, n=5):
    """Round tick values spanning lo..hi (about n of them) and the step."""
    if hi <= lo:
        hi = lo + 1
    raw = (hi - lo) / n
    mag = 10 ** math.floor(math.log10(raw))
    step = next(m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw)
    a = math.floor(lo / step) * step
    b = math.ceil(hi / step) * step
    return a, b, step


def tex_escape(s):
    rep = {"\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#", "_": r"\_",
           "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}"}
    return "".join(rep.get(c, c) for c in str(s))


class Plot:
    """What every renderer here needs from the case."""

    def __init__(self, case, route):
        data = case["data"]
        self.route = route
        self.fam, self.how = route.split("/", 1)
        self.st, self.kind = data["style"], data["kind"]
        st = self.st
        if st["layout"] != "single" or len(data["graphs"]) != 1:
            unsupported(f"{self.fam} draws one plot a page")
        self.g = data["graphs"][0]
        self.titles = data.get("axis_titles") or ["", ""]
        self.fs = float(st["font"])
        self.cols = st.get("colours") or PALETTE
        self.log = self.g["yscale"] == "log"
        if self.g["yscale"] not in ("lin", "log") or self.g.get("xscale", "lin") != "lin":
            unsupported("scale " + self.g["yscale"])
        if "xlim" in self.g or "ylim" in self.g:
            unsupported("set axis limits")
        self.series = self.g["series"]
        self.cats = [c.replace("\n", " ") for c in self.g["categories"]]

    def col(self, i):
        return self.cols[i % len(self.cols)]

    def rgb(self, i):
        h = self.col(i).lstrip("#")
        return tuple(int(h[k:k + 2], 16) for k in (0, 2, 4))

    def xy(self, s):
        """The (x, y) points of series s, missing values left out."""
        return [(x, y) for x, y in zip(s["x"], s["y"]) if x is not None and y is not None]

    def pieces(self, s):
        """Runs of points between missing values (a line breaks there)."""
        out, cur = [], []
        for x, y in zip(s["x"], s["y"]):
            if x is None or y is None:
                if cur:
                    out.append(cur)
                cur = []
            else:
                cur.append((x, y))
        if cur:
            out.append(cur)
        return out

    def yrange(self):
        """The value range the plot shows."""
        if self.kind in ("bar", "hbar"):
            vs = [v for s in self.series for v in s["y"] if v is not None]
            return min(0.0, min(vs)), max(0.0, max(vs))
        vs = [y for s in self.series for _, y in self.xy(s)]
        return min(vs), max(vs)

    def xrange(self):
        vs = [x for s in self.series for x, _ in self.xy(s)]
        return min(vs), max(vs)

    def markers(self):
        return self.kind in ("sc", "lm")

    def lines(self):
        return self.kind in ("ln", "lm")


# ------------------------------------------------------------- Asymptote
def asymptote(p, out):
    st = p.st
    L = ["import graph;", "size(%g,%g,IgnoreAspect);" % (W_IN * 72 - 70, H_IN * 72 - 50),
         "defaultpen(fontsize(%gpt));" % p.fs]
    if p.log:
        L.append("scale(Linear, Log);" if p.kind != "hbar" else "scale(Log, Linear);")
    r = float(st["msize"]) / 2
    shape = {"circle": "scale(%g)*unitcircle" % r, "square": "scale(%g)*rotate(45)*polygon(4)" % (r * 1.2),
             "triangle": "scale(%g)*polygon(3)" % (r * 1.2), "diamond": "scale(%g)*polygon(4)" % (r * 1.2)}
    lw = float(st["lw"])
    if p.kind in ("sc", "ln", "lm"):
        for i, s in enumerate(p.series):
            c = 'rgb("%s")' % p.col(i).lstrip("#")
            for k, run_ in enumerate(p.pieces(s)):
                xs = ",".join(repr(float(x)) for x, _ in run_)
                ys = ",".join(repr(float(y)) for _, y in run_)
                mk = "marker(%s, %s(%s))" % (shape[st["shape"]], "Fill" if st["fill"] == "filled" else "Draw", c) \
                    if p.markers() else "nomarker"
                pen = "%s+linewidth(%g)" % (c, lw) if p.lines() else "invisible"
                L.append("draw(graph(new real[]{%s}, new real[]{%s}), %s, %s);" % (xs, ys, pen, mk))
        L.append('xaxis("%s", Bottom, LeftTicks); xaxis(Top, NoTicks);' % tex_escape(p.titles[0]))
        L.append('yaxis(Label(rotate(90)*"%s"), Left, RightTicks); yaxis(Right, NoTicks);' % tex_escape(p.titles[1]))
    else:
        if p.log:
            unsupported("Asymptote bars on a log scale")
        vals = p.series[0]["y"]
        n = len(vals)
        lo, hi = p.yrange()
        c = 'rgb("%s")' % p.col(0).lstrip("#")
        for k, v in enumerate(vals):
            if v is None:
                continue
            a, b = (k + 1 - 0.4, 0.0), (k + 1 + 0.4, v)
            if p.kind == "hbar":
                a, b = (0.0, k + 1 - 0.4), (v, k + 1 + 0.4)
            L.append("filldraw(box(Scale(%r),Scale(%r)), %s, nullpen);" % (a, b, c))
        names = ",".join('"%s"' % tex_escape(x).replace('"', "''") for x in p.cats)
        L.append("string[] nm={%s};" % names)
        if p.kind == "bar":
            L.append("xlimits(0.5,%g); ylimits(%r,%r);" % (n + 0.5, lo, hi * 1.05))
            L.append("yaxis(LeftRight, RightTicks); xaxis(BottomTop, NoTicks);")
            L.append("for (int i=0;i<%d;++i) {xtick(i+1, S, 3); labelx(nm[i], i+1, S);}" % n)
            L.append('label("%s", Scale((%g,%r)), 5S);' % (tex_escape(p.titles[0]), (n + 1) / 2, lo))
            L.append('label(rotate(90)*"%s", Scale((0.5,%r)), 8W);' % (tex_escape(p.titles[1]), (lo + hi) / 2))
        else:
            L.append("ylimits(0.5,%g); xlimits(%r,%r);" % (n + 0.5, lo, hi * 1.05))
            L.append("xaxis(BottomTop, LeftTicks); yaxis(LeftRight, NoTicks);")
            L.append("for (int i=0;i<%d;++i) {ytick(i+1, W, 3); labely(nm[i], i+1, W);}" % n)
            L.append('label("%s", Scale((%r,0.5)), 5S);' % (tex_escape(p.titles[0]), (lo + hi) / 2))
    with open("drawn.asy", "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    run(["asy", "-f", "pdf", "-o", "drawn-asy", "drawn.asy"], "drawn-asy.pdf")
    os.replace("drawn-asy.pdf", out)


# ------------------------------------------------------- GNU plotutils
PU_SYMBOL = {("circle", "open"): 4, ("square", "open"): 6, ("triangle", "open"): 7, ("diamond", "open"): 8,
             ("circle", "filled"): 16, ("square", "filled"): 17, ("triangle", "filled"): 18,
             ("diamond", "filled"): 19}


def plotutils(p, out):
    st = p.st
    if p.kind not in ("sc", "ln", "lm"):
        unsupported("plotutils draws no " + p.kind)
    width_pt = 0.6 * 8.5 * 72                     # (graph's plot: 0.6 of the page width by default)
    cmd = ["graph", "-T", "ps" if p.how == "ps" else "svg", "-C", "--page-size", "a4",
           "--font-size", "%g" % (p.fs / width_pt), "--pen-colors",
           ":".join("%d=%s" % (i + 1, p.col(i)) for i in range(min(len(p.series), 5)))]
    if p.titles[0]:
        cmd += ["-X", p.titles[0], "-Y", p.titles[1]]
    if p.log:
        cmd += ["-l", "y"]
    if len(p.series) > 5:
        unsupported("plotutils has five pen colours")
    for i, s in enumerate(p.series):
        fn = "s%d.dat" % i
        with open(fn, "w") as f:
            f.write("\n\n".join("\n".join("%r %r" % (x, y) for x, y in run_) for run_ in p.pieces(s)) + "\n")
        mode = (i + 1) if p.lines() else 0
        cmd += ["-m", str(mode if p.lines() else -(i + 1))]
        if p.markers():
            cmd += ["-S", str(PU_SYMBOL[(st["shape"], st["fill"])]), "%g" % (float(st["msize"]) / width_pt)]
        else:
            cmd += ["-S", "0"]
        if p.lines():
            cmd += ["-W", "%g" % (float(st["lw"]) / width_pt)]
        cmd.append(fn)
    target = "drawn-pu." + ("ps" if p.how == "ps" else "svg")
    with open(target, "wb") as f:
        run(cmd, stdout=f)
    if p.how == "ps":
        ps_to_pdf(target, out)
    else:
        run(["rsvg-convert", "-f", "pdf", "-o", out, target], out)


# ------------------------------------------------------------------ Grace
GR_SYMBOL = {"circle": 1, "square": 2, "diamond": 3, "triangle": 4}


def grace(p, out):
    st = p.st
    L = []
    for i in range(len(p.series)):
        L.append('map color %d to (%d, %d, %d), "c%d"' % ((16 + i,) + p.rgb(i) + (i,)))
    L.append("page size %d, %d" % (W_IN * 72, H_IN * 72))
    L.append("view 0.15, 0.15, 1.3, 0.92")
    fsz = p.fs / 10.0
    if p.kind in ("sc", "ln", "lm"):
        for i, s in enumerate(p.series):
            L.append("s%d type xy" % i)
            for run_ in p.pieces(s):
                for x, y in run_:
                    L.append("s%d point %r, %r" % (i, x, y))
            L.append("s%d line type %d" % (i, 1 if p.lines() else 0))
            L.append("s%d line color %d" % (i, 16 + i))
            L.append("s%d line linewidth %g" % (i, float(st["lw"])))
            if p.markers():
                L.append("s%d symbol %d" % (i, GR_SYMBOL[st["shape"]]))
                L.append("s%d symbol size %g" % (i, float(st["msize"]) / 8.0))
                L.append("s%d symbol color %d" % (i, 16 + i))
                L.append("s%d symbol fill color %d" % (i, 16 + i))
                L.append("s%d symbol fill pattern %d" % (i, 1 if st["fill"] == "filled" else 0))
            else:
                L.append("s%d symbol 0" % i)
        x0, x1 = p.xrange()
        lo, hi = p.yrange()
    else:
        if p.log:
            unsupported("Grace bars on a log scale")
        vals = p.series[0]["y"]
        L.append("s0 type bar")
        for k, v in enumerate(vals):
            if v is not None:
                L.append("s0 point %d, %r" % (k + 1, v))
        L.append("s0 symbol color %d" % 16)
        L.append("s0 symbol fill color %d" % 16)
        L.append("s0 symbol fill pattern 1")
        L.append("s0 line type 0")
        if p.kind == "hbar":
            unsupported("Grace horizontal bars")
        x0, x1 = 0.5, len(vals) + 0.5
        lo, hi = p.yrange()
        L.append("xaxis tick major 1")
        L.append("xaxis tick minor ticks 0")
        L.append("xaxis ticklabel type spec")
        L.append("xaxis tick type spec")
        L.append("xaxis tick spec %d" % len(vals))
        for k, name in enumerate(p.cats):
            L.append("xaxis tick major %d, %d" % (k, k + 1))
            L.append('xaxis ticklabel %d, "%s"' % (k, name.replace('"', "'")))
    if p.log:
        L.append("yaxes scale Logarithmic")
    L.append("world %r, %r, %r, %r" % (x0, lo if not p.log else lo / 1.5, x1, hi * 1.05 if not p.log else hi * 1.5))
    if p.kind in ("sc", "ln", "lm"):
        L.append("autoticks")
        L.append("world %r, %r, %r, %r" % (x0 - (x1 - x0) * 0.05, lo if p.log else lo - (hi - lo) * 0.05,
                                           x1 + (x1 - x0) * 0.05, hi * 1.5 if p.log else hi + (hi - lo) * 0.05))
    for ax in ("xaxis", "yaxis"):
        L.append("%s ticklabel char size %g" % (ax, fsz))
        L.append("%s label char size %g" % (ax, fsz))
        L.append("%s tick out" % ax)
    L.append('xaxis label "%s"' % p.titles[0].replace('"', "'"))
    L.append('yaxis label "%s"' % p.titles[1].replace('"', "'"))
    L.append("legend off")
    with open("drawn.bat", "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    run(["gracebat", "-nosafe", "-hdevice", "EPS", "-printfile", "drawn-gr.eps", "-batch", "drawn.bat",
         "-hardcopy"], "drawn-gr.eps")
    ps_to_pdf("drawn-gr.eps", out)


# -------------------------------------------------------------------- PyX
def pyx_plot(p, out):
    from pyx import color, deco, graph, style, text, unit
    unit.set(xscale=p.fs / 10.0)
    text.set(text.LatexEngine)
    st = p.st
    sym = {"circle": graph.style.symbol.circle, "square": graph.style.symbol.square,
           "triangle": graph.style.symbol.triangle, "diamond": graph.style.symbol.diamond}
    size = float(st["msize"]) / 72 * 2.54 * 0.5 / (p.fs / 10.0)     # (cm, symbol's half width)
    t0, t1 = tex_escape(p.titles[0]), tex_escape(p.titles[1])
    if p.kind in ("sc", "ln", "lm"):
        ya = graph.axis.log(title=t1) if p.log else graph.axis.linear(title=t1)
        g = graph.graphxy(width=W_IN * 2.54 - 2, height=H_IN * 2.54 - 1.6,
                          x=graph.axis.linear(title=t0), y=ya)
        for i, s in enumerate(p.series):
            c = color.rgb(*(v / 255 for v in p.rgb(i)))
            styles = []
            if p.lines():
                styles.append(graph.style.line([c, style.linewidth(float(st["lw"]) / 72 * 2.54)]))
            if p.markers():
                attrs = [deco.filled([c]), deco.stroked([c])] if st["fill"] == "filled" else [deco.stroked([c])]
                styles.append(graph.style.symbol(sym[st["shape"]], size=size, symbolattrs=attrs))
            for run_ in p.pieces(s):
                g.plot(graph.data.points(run_, x=1, y=2), styles)
    else:
        if p.log:
            unsupported("PyX bars on a log scale")
        c = color.rgb(*(v / 255 for v in p.rgb(0)))
        names = [tex_escape(x) for x in p.cats]
        pts = [(nm, v) for nm, v in zip(names, p.series[0]["y"]) if v is not None]
        if p.kind == "bar":
            g = graph.graphxy(width=W_IN * 2.54 - 2, height=H_IN * 2.54 - 1.6,
                              x=graph.axis.bar(title=t0), y=graph.axis.linear(title=t1, min=min(0, p.yrange()[0])))
            g.plot(graph.data.points(pts, xname=1, y=2), [graph.style.bar([deco.filled([c])])])
        else:
            g = graph.graphxy(width=W_IN * 2.54 - 2, height=H_IN * 2.54 - 1.6,
                              y=graph.axis.bar(), x=graph.axis.linear(title=t0, min=min(0, p.yrange()[0])))
            g.plot(graph.data.points(pts, yname=1, x=2), [graph.style.bar([deco.filled([c])])])
    g.writePDFfile(out[:-4])


# --------------------------------------------------------------- PSTricks
PS_DOT = {("circle", "filled"): "*", ("circle", "open"): "o", ("square", "filled"): "square*",
          ("square", "open"): "square", ("triangle", "filled"): "triangle*", ("triangle", "open"): "triangle",
          ("diamond", "filled"): "diamond*", ("diamond", "open"): "diamond"}


def tick_text(v, step):
    """A tick label: as many decimals as the step needs."""
    if abs(v) < step * 1e-9:
        v = 0.0
    if step >= 1 and abs(v) < 1e7:
        return "%d" % round(v)
    if abs(v) >= 1e7 or abs(v) < 1e-4:
        return "%.1e" % v
    return "%.*f" % (max(0, -math.floor(math.log10(step))), v)


def pstricks(p, out):
    """Axes drawn here, data mapped to centimetres first: pst-plot's own
    axes take the data's units, and TeX's dimensions stop at 16383 pt."""
    st = p.st
    if p.kind not in ("sc", "ln", "lm"):
        unsupported("PSTricks route draws no " + p.kind)
    if p.log:
        unsupported("PSTricks route on a log scale")
    if st["fill"] == "open":
        # (dotstyle=o came out filled in the line's colour: seed 21's c691402c5bc9)
        unsupported("PSTricks route: open markers")
    x0, x1 = p.xrange()
    lo, hi = p.yrange()
    xa, xb, xs = nice_ticks(x0, x1)
    ya, yb, ys = nice_ticks(lo, hi)
    W, H = W_IN * 2.54 - 2.2, H_IN * 2.54 - 1.8

    def X(x):
        return (x - xa) / (xb - xa) * W

    def Y(y):
        return (y - ya) / (yb - ya) * H
    # (a page the picture's size: dvips -E would crop to the text alone)
    L = [r"\documentclass{article}", r"\usepackage{pst-plot}", r"\usepackage{xcolor}",
         r"\usepackage[dvips,paperwidth=%.3fcm,paperheight=%.3fcm,margin=0cm]{geometry}" % (W + 1.8, H + 1.4),
         r"\pagestyle{empty}", r"\begin{document}", r"\noindent\fontsize{%g}{%g}\selectfont" % (p.fs, p.fs * 1.2)]
    for i in range(len(p.series)):
        L.append(r"\definecolor{c%d}{RGB}{%d,%d,%d}" % ((i,) + p.rgb(i)))
    L.append(r"\begin{pspicture}(-1.6,-1.2)(%.4f,%.4f)" % (W + 0.2, H + 0.2))
    L.append(r"\psframe[linewidth=0.5pt](0,0)(%.4f,%.4f)" % (W, H))
    k = 0
    while xa + k * xs <= xb + xs * 1e-9:
        v = xa + k * xs
        L.append(r"\psline[linewidth=0.5pt](%.4f,0)(%.4f,-0.12)\rput[t](%.4f,-0.18){%s}" % (X(v), X(v), X(v), tick_text(v, xs)))
        k += 1
    k = 0
    while ya + k * ys <= yb + ys * 1e-9:
        v = ya + k * ys
        L.append(r"\psline[linewidth=0.5pt](0,%.4f)(-0.12,%.4f)\rput[r](-0.18,%.4f){%s}" % (Y(v), Y(v), Y(v), tick_text(v, ys)))
        k += 1
    for i, s in enumerate(p.series):
        for run_ in p.pieces(s):
            pts = " ".join("%.5f %.5f" % (X(x), Y(y)) for x, y in run_)
            if p.lines():
                L.append(r"\listplot[plotstyle=line,linecolor=c%d,linewidth=%gpt]{%s}" % (i, float(st["lw"]), pts))
            if p.markers():
                L.append(r"\listplot[plotstyle=dots,dotstyle=%s,linecolor=c%d,fillcolor=%s,dotsize=%gpt]{%s}"
                         # (dotstyle=o is filled with fillcolor: an open circle needs it white)
                         % (PS_DOT[(st["shape"], st["fill"])], i, "white" if st["fill"] == "open" else f"c{i}",
                            float(st["msize"]), pts))
    if p.titles[0]:
        L.append(r"\rput[t](%.4f,-0.6){%s}" % (W / 2, tex_escape(p.titles[0])))
        L.append(r"\rput[b]{90}(-1.3,%.4f){%s}" % (H / 2, tex_escape(p.titles[1])))
    L += [r"\end{pspicture}", r"\end{document}"]
    with open("drawn.tex", "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    run(["latex", "-interaction=nonstopmode", "-halt-on-error", "drawn.tex"], "drawn.dvi")
    run(["dvips", "-q", "-o", "drawn-ps.ps", "drawn.dvi"], "drawn-ps.ps")
    ps_to_pdf("drawn-ps.ps", out, eps=False)


# ------------------------------------------------------------------ Veusz
VZ_MARKER = {"circle": "circle", "square": "square", "triangle": "triangle", "diamond": "diamond"}


def veusz(p, out):
    st = p.st
    L = ["Add('page', name='page1', autoadd=False, width='%gin', height='%gin')" % (W_IN, H_IN),
         "To('page1')", "Add('graph', name='graph1', autoadd=False)", "To('graph1')",
         "Add('axis', name='x', autoadd=False)", "Add('axis', name='y', autoadd=False)",
         "To('y')", "Set('direction', 'vertical')", "To('..')"]
    fs = "%gpt" % p.fs
    for ax, t in (("x", p.titles[0]), ("y", p.titles[1])):
        L += ["To('%s')" % ax, "Set('label', %r)" % t, "Set('Label/size', %r)" % fs,
              "Set('TickLabels/size', %r)" % fs, "Set('MajorTicks/length', '4pt')", "To('..')"]
    if p.log:
        L += ["To('%s')" % ("x" if p.kind == "hbar" else "y"), "Set('log', True)", "To('..')"]
    pre = []
    if p.kind in ("sc", "ln", "lm"):
        for i, s in enumerate(p.series):
            xs = [x if x is not None and y is not None else float("nan") for x, y in zip(s["x"], s["y"])]
            ys = [y if x is not None and y is not None else float("nan") for x, y in zip(s["x"], s["y"])]
            pre += ["SetData('x%d', %r)" % (i, xs), "SetData('y%d', %r)" % (i, ys)]
            L += ["Add('xy', name='s%d', autoadd=False)" % i, "To('s%d')" % i,
                  "Set('xData', 'x%d')" % i, "Set('yData', 'y%d')" % i,
                  "Set('marker', %r)" % (VZ_MARKER[st["shape"]] if p.markers() else "none"),
                  "Set('markerSize', '%gpt')" % (float(st["msize"]) / 2),
                  "Set('MarkerFill/color', %r)" % p.col(i),
                  "Set('MarkerFill/hide', %r)" % (st["fill"] != "filled"),
                  "Set('MarkerLine/color', %r)" % p.col(i),
                  "Set('PlotLine/hide', %r)" % (not p.lines()),
                  "Set('PlotLine/color', %r)" % p.col(i),
                  "Set('PlotLine/width', '%gpt')" % float(st["lw"]), "To('..')"]
    else:
        vals = [v if v is not None else float("nan") for v in p.series[0]["y"]]
        pre += ["SetData('v0', %r)" % vals, "SetDataText('names', %r)" % p.cats]
        cat_ax = "x" if p.kind == "bar" else "y"
        L += ["To('%s')" % cat_ax, "Set('mode', 'labels')", "To('..')",
              "Add('bar', name='b0', autoadd=False)", "To('b0')", "Set('lengths', ('v0',))",
              "Set('labels', 'names')", "Set('direction', %r)" % ("vertical" if p.kind == "bar" else "horizontal"),
              "Set('BarFill/fills', [('solid', %r, False)])" % p.col(0), "To('..')",
              # (bars from zero: the value axis would start at the least value)
              "To('%s')" % ("y" if p.kind == "bar" else "x"), "Set('min', %r)" % min(0.0, p.yrange()[0]), "To('..')"]
        if p.log:
            unsupported("Veusz bars on a log scale")
    with open("drawn.vsz", "w", encoding="utf-8") as f:
        f.write("\n".join(pre + L) + "\n")
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    r = run(["veusz", "--export=drawn-vz.pdf", "drawn.vsz"], "drawn-vz.pdf", env=env)
    # (a command that fails stops the script, yet the page is exported:
    # a traceback is a failure)
    text = (r.stdout or b"").decode("utf-8", "replace") + (r.stderr or b"").decode("utf-8", "replace")
    if "Traceback" in text:
        sys.stderr.write("veusz: " + [x for x in text.splitlines() if x.strip()][-1][:300] + "\n")
        sys.exit(1)
    os.replace("drawn-vz.pdf", out)


# ------------------------------------------------------- grap and groff
def grap(p, out):
    st = p.st
    if p.kind not in ("sc", "ln", "lm"):
        unsupported("grap route draws no " + p.kind)
    if len(p.series) > 1:
        unsupported("grap route draws one series (no colours)")
    if st["shape"] != "circle":
        unsupported("grap route marks circles")
    x0, x1 = p.xrange()
    lo, hi = p.yrange()
    L = [".ps %d" % round(p.fs), ".G1", "frame ht %g wid %g" % (H_IN - 0.9, W_IN - 1.0)]
    if p.titles[0]:
        L += ['label bottom "%s"' % p.titles[0].replace('"', "'"),
              'label left "%s" left 0.3' % p.titles[1].replace('"', "'")]
    if p.log:
        if hi / lo < 100:       # (grap labels decades: two of them at least)
            mid = math.sqrt(lo * hi)
            lo, hi = mid / 10, mid * 10
        L.append("coord x %r, %r y %r, %r log y" % (x0, x1, lo, hi))
    L.append("ticks bottom out")
    L.append("ticks left out")
    s = p.series[0]
    for run_ in p.pieces(s):
        if p.lines():
            L.append("new solid")
            L += ["next at %r, %r" % (x, y) for x, y in run_]
        if p.markers():
            for x, y in run_:
                L.append(("bullet at %r, %r" if st["fill"] == "filled" else "circle at %r, %r") % (x, y))
    L.append(".G2")
    with open("drawn.grap", "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    with open("drawn.grap") as fin, open("drawn-gr.ps", "wb") as f:
        run(["groff", "-G", "-p", "-Tps", "-P-pa4"], stdin=fin, stdout=f)
    ps_to_pdf("drawn-gr.ps", out, eps=False)


# ------------------------------------------------------------------ pygal
def pygal_plot(p, out):
    import pygal
    from pygal.style import Style
    st = p.st
    if p.markers() and (st["shape"] != "circle" or st["fill"] != "filled"):
        unsupported("pygal marks filled circles")
    sty = Style(colors=tuple(p.col(i) for i in range(max(1, len(p.series)))), font_family="DejaVu Sans",
                label_font_size=p.fs, major_label_font_size=p.fs, title_font_size=p.fs,
                background="white", plot_background="white")
    kw = {"style": sty, "show_legend": False, "width": int(W_IN * 96), "height": int(H_IN * 96), "js": [],
          "x_title": p.titles[0] or None, "y_title": p.titles[1] or None, "logarithmic": p.log,
          "dots_size": float(st["msize"]) / 2 * 96 / 72, "stroke_style": {"width": float(st["lw"]) * 96 / 72}}
    if p.kind in ("sc", "ln", "lm"):
        ch = pygal.XY(stroke=p.lines(), show_dots=p.markers(), **kw)
        for i, s in enumerate(p.series):
            ch.add(s["name"], [(x, y) if x is not None and y is not None else None
                               for x, y in zip(s["x"], s["y"])])
    else:
        ch = (pygal.Bar if p.kind == "bar" else pygal.HorizontalBar)(**kw)
        ch.x_labels = p.cats
        ch.add(p.series[0]["name"], p.series[0]["y"])
    ch.render_to_file("drawn-pg.svg")
    run(["rsvg-convert", "-f", "pdf", "-o", out, "drawn-pg.svg"], out)


FAMILY = {"asymptote": asymptote, "plotutils": plotutils, "grace": grace, "pyx": pyx_plot,
          "pstricks": pstricks, "veusz": veusz, "grap": grap, "pygal": pygal_plot}
KINDS = {"asymptote": ("sc", "ln", "lm", "bar", "hbar"), "plotutils": ("sc", "ln", "lm"),
         "grace": ("sc", "ln", "lm", "bar"), "pyx": ("sc", "ln", "lm", "bar", "hbar"),
         "pstricks": ("sc", "ln", "lm"), "veusz": ("sc", "ln", "lm", "bar", "hbar"), "grap": ("sc", "ln", "lm"),
         "pygal": ("sc", "ln", "lm", "bar", "hbar")}


def main():
    case_file, out, route = sys.argv[1], sys.argv[2], sys.argv[3]
    with open(case_file, encoding="utf-8") as fh:
        case = json.load(fh)
    fam = route.split("/", 1)[0]
    if fam not in FAMILY:
        unsupported("no renderer for " + route)
    kind = case["data"]["kind"]
    if kind not in KINDS[fam]:
        unsupported(f"{fam} draws no {kind}")
    p = Plot(case, route)
    st = p.st
    for f, ok in (("legend", ("none",)), ("side", ("left",)), ("ticks", ("out",)), ("axline", ("frame",)),
                  ("angle", ("0",)), ("decimal", ("point",)), ("grid", ("none",)), ("panel", ("white",)),
                  ("overlay", ("none",)), ("dash", ("solid",))):
        if st[f] not in ok:
            unsupported(f"{fam} route: {f}={st[f]}")
    out = os.path.abspath(out)
    FAMILY[fam](p, out)
    if not os.path.exists(out):
        sys.stderr.write("no output written\n")
        sys.exit(1)


if __name__ == "__main__":
    main()
