"""render_octave.py: draw a pdf-stress case with GNU Octave.

Usage: python3 -I render_octave.py CASE.json OUT.pdf TOOLKIT  (run in the
case's directory).  TOOLKIT: qt (under xvfb-run when there is no display) or
gnuplot.  Exit 3 (UNSUPPORTED) for a value it cannot draw.
"""
import json
import os
import shutil
import subprocess
import sys

MARK = {"circle": "o", "square": "s", "triangle": "^", "diamond": "d", "plus": "+", "cross": "x", "star": "*"}
DASH = {"solid": "-", "dashed": "--", "dotted": ":", "dashdot": "-."}
LAYOUT = {"single": (1, 1, 4.6, 3.3), "side2": (1, 2, 7.5, 3.2), "stack2": (2, 1, 4.6, 5.2),
          "grid2x2": (2, 2, 7.0, 5.4), "grid3x3": (3, 3, 7.5, 7.0), "inset": (1, 1, 4.6, 3.3)}


def unsupported(why):
    sys.stderr.write(f"UNSUPPORTED: {why}\n")
    sys.exit(3)


def vec(v):
    return "[{}]".format(" ".join("NaN" if x is None else f"{float(x):.10g}" for x in v))


def strs(v):
    return "{{{}}}".format(", ".join("'{}'".format(str(x).replace("'", "''").replace("\n", " ")) for x in v))


def rgb(c):
    c = c.lstrip("#")
    return "[{:.4f} {:.4f} {:.4f}]".format(*tuple(int(c[i:i + 2], 16) / 255.0 for i in (0, 2, 4)))


def main():
    case_file, out, tk = sys.argv[1], sys.argv[2], sys.argv[3]
    with open(case_file, encoding="utf-8") as fh:
        case = json.load(fh)
    data = case["data"]
    st, kind = data["style"], data["kind"]
    if kind not in ("sc", "ln", "lm", "step", "bar", "hbar", "sbar", "gbar", "hist", "area", "eb"):
        unsupported(f"Octave renderer draws no {kind}")
    if st["side"] in ("twin", "top"):
        unsupported("Octave renderer: no twin or top scales")
    nr, nc, w, h = LAYOUT[st["layout"]]
    cols = st.get("colours")
    fs = float(st["font"])
    # (fltk prints a visible figure only, on xvfb's display)
    L = [f"graphics_toolkit('{tk}');", "f = figure('visible', '%s');" % ("on" if tk == "fltk" else "off"),
         f"set(f, 'paperunits', 'inches', 'papersize', [{w:g} {h:g}], 'paperposition', [0 0 {w:g} {h:g}]);"]
    mk = MARK[st["shape"]]
    face = "'markerfacecolor', c" if st["fill"] == "filled" else "'markerfacecolor', 'none'"
    for gi, g in enumerate(data["graphs"]):
        if st["layout"] == "inset" and gi == 1:
            L.append("ax = axes('position', [0.58 0.55 0.33 0.33]);")
        else:
            L.append("ax = subplot(%d, %d, %d);" % (nr, nc, gi + 1))
        L.append("hold on;")
        cats = g["categories"]
        names = []
        for i, s in enumerate(g.get("series", [])):
            L.append("c = %s;" % (rgb(cols[i % len(cols)]) if cols else "get(ax, 'colororder')(mod(%d, 7) + 1, :)" % i))
            if kind in ("sc", "ln", "lm", "step", "eb"):
                if g["xscale"] == "date":
                    unsupported("Octave renderer: no date axes")
                x, y = vec(s["x"]), vec(s["y"])
                if kind == "sc":
                    L.append("plot({}, {}, '{}', 'color', c, {}, 'markersize', {:g}, 'linestyle', 'none');".format(x, y, mk, face, float(st["msize"])))
                elif kind == "ln":
                    L.append("plot({}, {}, '{}', 'color', c, 'linewidth', {:g});".format(x, y, DASH[st["dash"]], float(st["lw"])))
                elif kind == "lm":
                    L.append("plot({}, {}, '{}{}', 'color', c, {}, 'markersize', {:g}, 'linewidth', {:g});".format(
                        x, y, DASH[st["dash"]], mk, face, float(st["msize"]), float(st["lw"])))
                elif kind == "step":
                    L.append("stairs({}, {}, 'color', c, 'linestyle', '{}', 'linewidth', {:g});".format(x, y, DASH[st["dash"]], float(st["lw"])))
                else:
                    lo = vec([None if yv is None else yv - v for yv, v in zip(s["y"], s["lo"])])
                    hi = vec([None if yv is None else v - yv for yv, v in zip(s["y"], s["hi"])])
                    L.append("e = errorbar({}, {}, {}, {}, '{}'); set(e, 'color', c, {}, 'markersize', {:g});".format(
                        x, y, lo, hi, mk, face, float(st["msize"])))
                names.append(s["name"])
        if kind in ("bar", "gbar", "sbar", "hbar"):
            m = "[{}]".format("; ".join(vec(s["y"]) for s in g["series"]))
            fn = "barh" if kind == "hbar" else "bar"
            style = {"sbar": ", 'stacked'", "gbar": ", 'grouped'"}.get(kind, "")
            L.append("b = %s(1:%d, %s'%s);" % (fn, len(cats), m, style))
            if cols:
                L.append("cs = {};".format("[{}]".format("; ".join(rgb(cols[i % len(cols)]) for i in range(len(g["series"]))))))
                L.append("for k = 1:numel(b) set(b(k), 'facecolor', cs(k, :), 'edgecolor', 'none'); end")
            tick = "ytick" if kind == "hbar" else "xtick"
            L.append("set(ax, '%s', 1:%d, '%slabel', %s);" % (tick, len(cats), tick, strs(cats)))
            names = [s["name"] for s in g["series"]]
        elif kind == "hist":
            e = g["edges"]
            L.append("b = bar({}, {}, 1); set(b, 'edgecolor', 'w');".format(
                vec([(e[j] + e[j + 1]) / 2 for j in range(len(g["counts"]))]), vec(g["counts"])))
        elif kind == "area":
            L.append("area({}', [{}]');".format(vec(g["series"][0]["x"]), "; ".join(vec(s["y"]) for s in g["series"])))
            names = [s["name"] for s in g["series"]]
        elif kind == "heatp":
            L.append("imagesc([{}]); colormap(viridis); caxis([0 10]); colorbar;".format("; ".join(vec(r) for r in g["matrix"])))
            L.append("set(ax, 'xtick', 1:%d, 'xticklabel', %s, 'ytick', 1:%d, 'yticklabel', %s, 'ydir', 'normal');" % (
                len(cats), strs(cats), len(g["rows"]), strs(g["rows"])))
        if g["yscale"] == "log":
            L.append("set(ax, '%sscale', 'log');" % ("x" if kind == "hbar" else "y"))
        if "xlim" in g:
            L.append("xlim({});".format(vec(g["xlim"])))
        if "ylim" in g:
            L.append("ylim({});".format(vec(g["ylim"])))
        # (the limits first, and the ticks fixed with their labels: labels set
        # alone stayed when Octave chose other ticks for the page - seed
        # 21's 9b1ec656fe6f, 20 to 120 printed at 20 to 70)
        if g["yscale"] in ("pct", "sci") or st["decimal"] == "comma":
            fmt = {"pct": "%g%%", "sci": "%.1e"}.get(g["yscale"], "%g")
            v = "x" if kind == "hbar" else "y"
            conv = f"strrep(sprintf('{fmt}', t), '.', ',')" if st["decimal"] == "comma" else f"sprintf('{fmt}', t)"
            L.append(f"t0 = get(ax, '{v}tick'); lab = arrayfun(@(t) {conv}, t0, 'uniformoutput', false); "
                     f"set(ax, '{v}tick', t0, '{v}ticklabel', lab);")
        L.append("set(ax, 'fontsize', {:g}, 'tickdir', '{}', 'box', '{}');".format(
            fs, "in" if st["ticks"] == "in" else "out", "off" if st["axline"] != "frame" else "on"))
        if st["ticks"] == "none":
            L.append("set(ax, 'ticklength', [0 0]);")
        if st["ticks"] == "minor":
            L.append("set(ax, 'xminortick', 'on', 'yminortick', 'on');")
        if st["grid"] != "none" or st["axline"] == "gridonly":
            L.append("grid on;")
            if st["grid"] == "minor":
                L.append("grid minor on;")
            if st["grid"] == "dotted":
                L.append("set(ax, 'gridlinestyle', ':');")
        if st["axline"] == "gridonly":
            L.append("set(ax, 'xcolor', [0.6 0.6 0.6], 'ycolor', [0.6 0.6 0.6]);")
        if st["panel"] == "grey":
            L.append("set(ax, 'color', [0.92 0.92 0.92]);")
        if int(st["angle"]):
            L.append("set(ax, 'xticklabelrotation', %d);" % int(st["angle"]))
        if st["side"] == "right":
            L.append("set(ax, 'yaxislocation', 'right');")
        titles = data.get("axis_titles")
        if titles:
            L.append(f"xlabel({strs([titles[0]])[1:-1]}); ylabel({strs([titles[1]])[1:-1]});")
        if st["overlay"] == "title-in" and g.get("title"):
            L.append("text(0.97, 0.93, '{}', 'units', 'normalized', 'horizontalalignment', 'right');".format(g["title"]))
        if st["overlay"] == "annot":
            L.append("annotation('arrow', [0.62 0.5], [0.82 0.5]); text(0.62, 0.87, 'peak load', 'units', 'normalized');")
        if st["legend"] not in ("none", "inline") and len(names) > 1:
            loc = {"in-tr": "northeast", "in-bl": "southwest", "out-right": "northeastoutside",
                   "above": "northoutside"}[st["legend"]]
            L.append("lg = legend({}, 'location', '{}'); {}".format(strs(names), loc,
                                                             "legend boxoff;" if st["lgframe"] == "plain" else ""))
            if st["legend"] == "above":
                L.append("set(lg, 'orientation', 'horizontal');")
    L.append("print(f, '-dpdf', '-painters', 'drawn-oct.pdf');")
    with open("drawn.m", "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    cmd = ["octave", "--no-gui", "--no-window-system" if tk == "gnuplot" else "--no-gui", "--quiet", "drawn.m"]
    if tk in ("qt", "fltk") and not os.environ.get("DISPLAY"):
        if not shutil.which("xvfb-run"):
            unsupported(f"Octave's {tk} toolkit needs a display (or xvfb-run)")
        cmd = ["xvfb-run", "-a"] + cmd
    r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=240, check=False)
    text = r.stdout.decode("utf-8", "replace")
    if r.returncode != 0 or not os.path.exists("drawn-oct.pdf"):
        sys.stderr.write("\n".join(x for x in text.splitlines() if "error" in x)[:400] + "\n")
        sys.exit(1)
    shutil.move("drawn-oct.pdf", out)


if __name__ == "__main__":
    main()
