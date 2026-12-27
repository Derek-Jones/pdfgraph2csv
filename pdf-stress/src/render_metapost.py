"""render_metapost.py: draw a pdf-stress case with MetaPost's graph package
(markers are TeX glyphs, as MetaPost graphs set them), the figure placed in a
pdfLaTeX page.

Usage: python3 -I render_metapost.py CASE.json OUT.pdf mps  (run in the case's
directory).  Exit 3 (UNSUPPORTED) for a value it cannot draw.
"""
import json
import shutil
import subprocess
import sys

GLYPH = {("circle", "filled"): r"$\bullet$", ("circle", "open"): r"$\circ$",
         ("square", "filled"): r"$\blacksquare$", ("square", "open"): r"$\square$",
         ("triangle", "filled"): r"$\blacktriangle$", ("triangle", "open"): r"$\vartriangle$",
         ("diamond", "filled"): r"$\blacklozenge$", ("diamond", "open"): r"$\lozenge$",
         ("plus", "filled"): "$+$", ("plus", "open"): "$+$", ("cross", "filled"): r"$\times$",
         ("cross", "open"): r"$\times$", ("star", "filled"): r"$\star$", ("star", "open"): r"$\star$"}
DASH = {"solid": "", "dashed": " dashed evenly", "dotted": " dashed withdots", "dashdot": " dashed dashpattern(on 4 off 2 on 1 off 2)"}
DEFAULT = ["#000000", "#cc0000", "#0000cc", "#00aa00", "#aa00aa", "#00aaaa", "#aaaa00", "#555555"]


def unsupported(why):
    sys.stderr.write(f"UNSUPPORTED: {why}\n")
    sys.exit(3)


def tex(s):
    out = str(s)
    for a, b in (("\\", r"\textbackslash{}"), ("&", r"\&"), ("%", r"\%"), ("$", r"\$"), ("#", r"\#"),
                 ("_", r"\_"), ("{", r"\{"), ("}", r"\}")):
        out = out.replace(a, b)
    return out


def rgb(c):
    c = c.lstrip("#")
    return "({:.4f},{:.4f},{:.4f})".format(*tuple(int(c[i:i + 2], 16) / 255.0 for i in (0, 2, 4)))


def n(v):
    return f"{float(v):.10g}"


def main():
    case_file, out = sys.argv[1], sys.argv[2]
    with open(case_file, encoding="utf-8") as fh:
        case = json.load(fh)
    data = case["data"]
    st, kind = data["style"], data["kind"]
    if kind not in ("sc", "ln", "lm", "bar"):
        unsupported(f"MetaPost renderer draws no {kind}")
    if st["axline"] != "frame":
        unsupported("MetaPost graphs are framed")
    if st["ticks"] in ("none", "minor"):
        unsupported("MetaPost renderer ticks: out or in")
    g = data["graphs"][0]
    texts = "".join(g["categories"]) + "".join(s.get("name", "") for s in g["series"])
    if any(ord(ch) > 127 for ch in texts):
        unsupported("non-ASCII names in TeX labels of MetaPost")
    vals = [abs(v) for s in g["series"] for v in s.get("y", []) if v is not None] + \
        [abs(v) for s in g["series"] for v in s.get("x", []) if isinstance(v, (int, float))]
    if vals and max(vals) > 1e5:
        unsupported("MetaPost's graph package: values beyond 1e5")
    if kind == "bar" and len(g["categories"]) < 2:
        unsupported("MetaPost renderer: one bar")
    cols = st.get("colours") or DEFAULT
    fs = float(st["font"])
    tick = "itick" if st["ticks"] == "in" else "otick"
    log = g["yscale"] == "log"
    L = [r"verbatimtex \documentclass{article}\usepackage{amssymb}\begin{document} etex",
         "input graph;", f"defaultscale := {fs:g}/10;", "beginfig(1);",
         "draw begingraph(3.6in,2.4in);"]
    if log:
        L.append("setcoords(linear, log);")
    if kind in ("sc", "ln", "lm"):
        xs = [x for s in g["series"] for x in s["x"]]
        ys = [y for s in g["series"] for y in s["y"] if y is not None]
        xlo, xhi = g.get("xlim", (min(xs), max(xs)))
        ylo, yhi = g.get("ylim", (min(ys), max(ys)))
        dx, dy = (xhi - xlo) or 1, (yhi - ylo) or abs(yhi) or 1
        if "xlim" not in g:
            xlo, xhi = xlo - dx * 0.05, xhi + dx * 0.05
        if "ylim" not in g:
            if log:
                ylo, yhi = ylo / 1.3, yhi * 1.3
            else:
                ylo, yhi = ylo - dy * 0.05, yhi + dy * 0.12 * (1 + len(g["series"]) * (st["legend"] == "in-tr"))
        L.append(f"setrange({n(xlo)}, {n(ylo)}, {n(xhi)}, {n(yhi)});")
        glyph = GLYPH[(st["shape"], st["fill"])]
        scale = float(st["msize"]) / 4.0
        for i, s in enumerate(g["series"]):
            fn = "s%d.d" % i
            with open(fn, "w") as f:
                for x, y in zip(s["x"], s["y"]):
                    if y is not None:
                        f.write(f"{n(x)} {n(y)}\n")
            c = rgb(cols[i % len(cols)])
            if kind in ("ln", "lm"):
                L.append('gdraw "{}"{} withpen pencircle scaled {:g}bp withcolor {};'.format(fn, DASH[st["dash"]], float(st["lw"]), c))
            if kind in ("sc", "lm"):
                # (centred on the point: graph.mp's plot sets the picture's
                # origin, the glyph's baseline start, at each point - every
                # metapost/mps case read 2.5 pt right and 3 pt up)
                L.append(f'gdraw "{fn}" plot ((btex {glyph} etex scaled {scale:g}) shifted '
                         f'-center (btex {glyph} etex scaled {scale:g})) withcolor {c};')
        if st["legend"] == "in-tr" and len(g["series"]) > 1:
            for i, s in enumerate(g["series"]):
                yy = (yhi / (1.25 ** (i + 1))) if log else yhi - (yhi - ylo) * 0.07 * (i + 1)
                L.append("glabel.lft(btex {} etex, {}, {});".format(tex(s["name"]), n(xhi - (xhi - xlo) * 0.08), n(yy)))
                if kind in ("sc", "lm"):
                    L.append(f"glabel(btex {glyph} etex scaled {scale:g}, {n(xhi - (xhi - xlo) * 0.05)}, {n(yy)}) withcolor {rgb(cols[i % len(cols)])};")
        fmt = ""
        if g["yscale"] == "pct":
            fmt = '"%g\\%"'
        grid = st["grid"] in ("major", "dotted")
        if grid:
            L.append("autogrid(grid.bot, grid.lft) withcolor .8white;")
        L.append(f"autogrid({tick}.bot, {tick}.lft);")
        _ = fmt
    else:
        cats = g["categories"]
        vals = g["series"][0]["y"]
        vmax = max(v for v in vals if v is not None)
        vmin = min(0, min(v for v in vals if v is not None))
        L.append(f"setrange(-0.6, {n(vmin)}, {n(len(cats) - 0.4)}, {n(vmax * 1.08)});")
        c = rgb(cols[0])
        for j, v in enumerate(vals):
            if v is None:
                continue
            L.append(f"gfill ({j - 0.4:g},0)--({j + 0.4:g},0)--({j + 0.4:g},{n(v)})--({j - 0.4:g},{n(v)})--cycle withcolor {c};")
        for j, name in enumerate(cats):
            lab = tex(name.replace("\n", " "))
            if int(st["angle"]):
                L.append("%s.bot(btex %s etex rotated %d, %d);" % (tick, lab, int(st["angle"]), j))
            else:
                L.append("%s.bot(btex %s etex, %d);" % (tick, lab, j))
        L.append(f"autogrid(, {tick}.lft);")
    titles = data.get("axis_titles")
    if titles:
        L.append(f"glabel.bot(btex {tex(titles[0])} etex, OUT);")
        L.append(f"glabel.lft(btex {tex(titles[1])} etex rotated 90, OUT);")
    L += ["endgraph;", "endfig;", "end"]
    with open("drawn.mp", "w") as f:
        f.write("\n".join(L) + "\n")
    r = subprocess.run(["mpost", "-interaction=nonstopmode", "-numbersystem=double", "-tex=latex", "drawn.mp"],
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False)
    if r.returncode != 0:
        out = r.stdout.decode("utf-8", "replace").splitlines()
        sys.stderr.write("mpost: " + ("; ".join(x for x in out if x.startswith("!")) or (out[-1] if out else "no output"))[:400] + "\n")
        sys.exit(1)
    shutil.move("drawn.1", "drawn-fig.mps")
    with open("drawn-page.tex", "w") as f:
        f.write("\\documentclass[border=4pt]{standalone}\\usepackage{graphicx}\\begin{document}"
                "\\includegraphics{drawn-fig.mps}\\end{document}\n")
    r = subprocess.run(["pdflatex", "-interaction=nonstopmode", "drawn-page.tex"], stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, check=False)
    if r.returncode != 0:
        # (the reason, for the report: LaTeX's error lines, else its last
        # line - bundles of 2026-12-15 said only "exit 1")
        lines = r.stdout.decode("utf-8", "replace").splitlines()
        sys.stderr.write("pdflatex: " + ("; ".join(x for x in lines if x.startswith("!"))
                                         or (lines[-1] if lines else "no output"))[:300] + "\n")
        sys.exit(1)
    shutil.move("drawn-page.pdf", out)


if __name__ == "__main__":
    main()
