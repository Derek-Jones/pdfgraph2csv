"""render_raw_svg.py: draw a pdf-stress case as hand-written SVG (axes,
ticks, labels and marks drawn one by one), made into a PDF by an SVG
converter.

Usage: python3 -I render_raw_svg.py CASE.json OUT.pdf CONVERTER
CONVERTER: rsvg, inkscape, wkhtmltopdf.  Exit 3 (UNSUPPORTED) for a value it
cannot draw.
"""
import json
import math
import subprocess
import sys

DEFAULT = ["#3366cc", "#dc3912", "#ff9900", "#109618", "#990099", "#0099c6", "#dd4477", "#66aa00"]
# text centred on a level by its baseline 0.35 of a size under it: rsvg-convert
# 2.58 sets dominant-baseline="middle" on the baseline, which put the names of
# raw-svg's horizontal bars between their ticks (bundle 2026-12-15, a323cb9a0809)
MID_DROP = 0.35
DASH = {"solid": "", "dashed": "6,3", "dotted": "1.5,2.5", "dashdot": "6,3,1.5,3"}


def unsupported(why):
    sys.stderr.write(f"UNSUPPORTED: {why}\n")
    sys.exit(3)


def esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def nice_ticks(lo, hi, n=5):
    if hi <= lo:
        hi = lo + 1
    raw = (hi - lo) / n
    mag = 10 ** math.floor(math.log10(raw))
    step = min((m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw), default=10 * mag)
    first = math.ceil(lo / step - 1e-9) * step
    out = []
    v = first
    while v <= hi + step * 1e-9:
        out.append(round(v, 12))
        v += step
    return out


def label(v, scale, comma):
    if scale == "sci":
        s = f"{v:.1e}"
    else:
        s = (f"{v:.10g}")
        if scale == "pct":
            s += "%"
    return s.replace(".", ",") if comma else s


def marker(shape, fill, cx, cy, size, col):
    r = size / 2
    f = col if fill == "filled" else "none"
    sw = 0.8
    if shape == "circle":
        return f'<circle cx="{cx:.3f}" cy="{cy:.3f}" r="{r:.3f}" fill="{f}" stroke="{col}" stroke-width="{sw:g}"/>'
    if shape == "square":
        return f'<rect x="{cx - r:.3f}" y="{cy - r:.3f}" width="{size:.3f}" height="{size:.3f}" fill="{f}" stroke="{col}" stroke-width="{sw:g}"/>'
    if shape == "triangle":
        return f'<path d="M{cx:.3f} {cy - r:.3f}L{cx + r:.3f} {cy + r:.3f}L{cx - r:.3f} {cy + r:.3f}Z" fill="{f}" stroke="{col}" stroke-width="{sw:g}"/>'
    if shape == "diamond":
        return f'<path d="M{cx:.3f} {cy - r:.3f}L{cx + r:.3f} {cy:.3f}L{cx:.3f} {cy + r:.3f}L{cx - r:.3f} {cy:.3f}Z" fill="{f}" stroke="{col}" stroke-width="{sw:g}"/>'
    if shape == "plus":
        return f'<path d="M{cx - r:.3f} {cy:.3f}H{cx + r:.3f}M{cx:.3f} {cy - r:.3f}V{cy + r:.3f}" stroke="{col}" stroke-width="{sw:g}"/>'
    if shape == "cross":
        return f'<path d="M{cx - r:.3f} {cy - r:.3f}L{cx + r:.3f} {cy + r:.3f}M{cx - r:.3f} {cy + r:.3f}L{cx + r:.3f} {cy - r:.3f}" stroke="{col}" stroke-width="{sw:g}"/>'
    pts = []
    for k in range(10):
        a = -math.pi / 2 + k * math.pi / 5
        rr = r if k % 2 == 0 else r * 0.45
        pts.append(f"{cx + rr * math.cos(a):.3f} {cy + rr * math.sin(a):.3f}")
    return '<path d="M{}Z" fill="{}" stroke="{}" stroke-width="{:g}"/>'.format("L".join(pts), f, col, sw)


def main():
    case_file, out, conv = sys.argv[1], sys.argv[2], sys.argv[3]
    with open(case_file, encoding="utf-8") as fh:
        case = json.load(fh)
    data = case["data"]
    st, kind = data["style"], data["kind"]
    if kind not in ("sc", "ln", "lm", "bar", "hbar"):
        unsupported(f"raw SVG renderer draws no {kind}")
    g = data["graphs"][0]
    cols = st.get("colours") or DEFAULT
    fs = float(st["font"]) * 1.333
    W, H = 460, 330
    if st["legend"] == "out-right":
        W += 120
    L, T, R, B = 70, 25, 20 + (120 if st["legend"] == "out-right" else 0), 60 + (40 if int(st["angle"]) else 0)
    ang = int(st["angle"])
    if ang and data["kind"] != "hbar":
        # (room for long slanted names, hung by their ends: at 60 degrees
        # they ran off the page's foot and left side - angle=60, 2026-12-16;
        # a character about 0.55 font sizes wide)
        reach = 0.55 * fs * max((len(c) for c in data["graphs"][0]["categories"]), default=0)
        drop = int(reach * math.sin(math.radians(ang))) + 30
        H += max(0, drop - (B - 20))
        B = max(B, drop + 20)
        L = max(L, int(reach * math.cos(math.radians(ang))) + 10)
        W += L - 70
    if data["kind"] == "hbar":
        # (room for long level names beside the bars: 41 characters ran off
        # the page's left side - pdf-stress bundle of 2026-12-17, seed 14,
        # 2e83f4fc69a2, "on Ant with a rather long name")
        reach = 0.55 * fs * max((len(c) for c in data["graphs"][0]["categories"]), default=0)
        if ang:
            reach *= math.cos(math.radians(ang))
        if reach + 15 > L:
            W += int(reach + 15) - L
            L = int(reach + 15)
    pw, ph = W - L - R, H - T - B
    logy = g["yscale"] == "log"
    cats = g["categories"]
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" width="%dpx" height="%dpx" viewBox="0 0 %d %d" '
             'font-family="DejaVu Sans, Arial, sans-serif">' % (W, H, W, H),
             '<rect width="%d" height="%d" fill="white"/>' % (W, H)]
    if st["panel"] == "grey":
        parts.append('<rect x="%d" y="%d" width="%d" height="%d" fill="#ebebeb"/>' % (L, T, pw, ph))
    if kind in ("sc", "ln", "lm"):
        xs = [x for s in g["series"] for x in s["x"]]
        ys = [y for s in g["series"] for y in s["y"] if y is not None]
        xlo, xhi = (g["xlim"] if "xlim" in g else (min(xs), max(xs)))
        ylo, yhi = (g["ylim"] if "ylim" in g else (min(ys), max(ys)))
    else:
        vals = [v for s in g["series"] for v in s["y"] if v is not None]
        xlo, xhi = -0.5, len(cats) - 0.5
        ylo, yhi = min(0.0, min(vals)), max(0.0, max(vals))      # (0 is every bar's foot)
        if logy:
            ylo = min(vals) / 2
    if logy:
        ylo, yhi = math.log10(ylo), math.log10(yhi)
    if xhi <= xlo:          # one point (or one x): a span round it
        xlo, xhi = xlo - 1, xhi + 1
    if yhi <= ylo:
        ylo, yhi = ylo - (abs(ylo) * 0.1 or 1), yhi + (abs(yhi) * 0.1 or 1)
    padx = (xhi - xlo) * 0.05 if kind in ("sc", "ln", "lm") else 0
    pady = (yhi - ylo) * 0.05 or 1
    xlo, xhi, ylo, yhi = xlo - padx, xhi + padx, ylo - (pady if kind in ("sc", "ln", "lm") else 0), yhi + pady
    if "ylim" in g:
        ylo, yhi = (math.log10(v) for v in g["ylim"]) if logy else g["ylim"]
    if "xlim" in g:
        xlo, xhi = g["xlim"]
    if kind == "hbar":
        (xlo, xhi), (ylo, yhi) = (ylo, yhi), (xlo, xhi)

    def px(x):
        return L + (x - xlo) / (xhi - xlo) * pw

    def py(y):
        return T + ph - (y - ylo) / (yhi - ylo) * ph
    tick = {"out": 5, "in": -5, "none": 0, "minor": 5}[st["ticks"]]
    comma = st["decimal"] == "comma"
    gridcol = "white" if st["panel"] == "grey" else "#c8c8c8"
    gdash = ' stroke-dasharray="1,2"' if st["grid"] == "dotted" else ""
    show_grid = st["grid"] != "none" or st["axline"] == "gridonly"
    # value axis
    vaxis_vertical = kind != "hbar"
    vlo, vhi = (ylo, yhi) if vaxis_vertical else (xlo, xhi)
    if logy:
        vt = [float(k) for k in range(math.ceil(vlo), math.floor(vhi) + 1)]
        if len(vt) < 2:         # (under two decades: 2 and 5 of each too, or no scale can be read)
            vt = [k + math.log10(m) for k in range(math.floor(vlo), math.floor(vhi) + 1) for m in (1, 2, 5)
                  if vlo <= k + math.log10(m) <= vhi]
        vlabels = [("10^%d" % int(k)) if g["yscale"] == "log" else "" for k in vt]
        vlabels = [label(float("%.6g" % 10 ** k), "lin", comma) for k in vt]
    else:
        vt = nice_ticks(vlo, vhi)
        vlabels = [label(v, g["yscale"], comma) for v in vt]
    for v, lab in zip(vt, vlabels):
        if vaxis_vertical:
            y = py(v)
            if show_grid:
                parts.append('<line x1="%d" y1="%.3f" x2="%d" y2="%.3f" stroke="%s"%s/>' % (L, y, L + pw, y, gridcol, gdash))
            if tick:
                parts.append('<line x1="%d" y1="%.3f" x2="%d" y2="%.3f" stroke="black"/>' % (L, y, L - tick, y))
            parts.append('<text x="%d" y="%.3f" font-size="%g" text-anchor="end">%s</text>'
                         % (L - max(tick, 0) - 3, y + MID_DROP * fs, fs, esc(lab)))
        else:
            x = px(v)
            if show_grid:
                parts.append('<line x1="%.3f" y1="%d" x2="%.3f" y2="%d" stroke="%s"%s/>' % (x, T, x, T + ph, gridcol, gdash))
            if tick:
                parts.append('<line x1="%.3f" y1="%d" x2="%.3f" y2="%d" stroke="black"/>' % (x, T + ph, x, T + ph + tick))
            parts.append('<text x="%.3f" y="%d" font-size="%g" text-anchor="middle">%s</text>'
                         % (x, T + ph + max(tick, 0) + fs + 1, fs, esc(lab)))
    # other axis
    ang = int(st["angle"])
    if kind in ("sc", "ln", "lm"):
        for v in nice_ticks(xlo, xhi):
            x = px(v)
            if show_grid:
                parts.append('<line x1="%.3f" y1="%d" x2="%.3f" y2="%d" stroke="%s"%s/>' % (x, T, x, T + ph, gridcol, gdash))
            if tick:
                parts.append('<line x1="%.3f" y1="%d" x2="%.3f" y2="%d" stroke="black"/>' % (x, T + ph, x, T + ph + tick))
            ty = T + ph + max(tick, 0) + fs + 1
            tr = ' transform="rotate(-%d %.3f %.3f)"' % (ang, x, ty - fs / 2) if ang else ""
            parts.append('<text x="{:.3f}" y="{:.3f}" font-size="{:g}" text-anchor="{}"{}>{}</text>'.format(x, ty, fs, "end" if ang else "middle", tr, esc(label(v, "lin", comma))))
    else:
        for j, c in enumerate(cats):
            lines = c.split("\n")
            if kind == "bar":
                x = px(j)
                if tick:
                    parts.append('<line x1="%.3f" y1="%d" x2="%.3f" y2="%d" stroke="black"/>' % (x, T + ph, x, T + ph + tick))
                ty = T + ph + max(tick, 0) + fs + 1
                tr = ' transform="rotate(-%d %.3f %.3f)"' % (ang, x, ty - fs / 2) if ang else ""
                tspans = "".join(f'<tspan x="{x:.3f}" dy="{0 if k == 0 else fs * 1.15:g}">{esc(t)}</tspan>'
                                 for k, t in enumerate(lines))
                parts.append('<text x="{:.3f}" y="{:.3f}" font-size="{:g}" text-anchor="{}"{}>{}</text>'.format(x, ty, fs, "end" if ang else "middle", tr, tspans))
            else:
                y = py(j)
                if tick:
                    parts.append('<line x1="%d" y1="%.3f" x2="%d" y2="%.3f" stroke="black"/>' % (L, y, L - tick, y))
                parts.append('<text x="%d" y="%.3f" font-size="%g" text-anchor="end">%s</text>'
                             % (L - max(tick, 0) - 3, y + MID_DROP * fs, fs, esc(" ".join(lines))))
    if st["overlay"] == "shade":
        parts.append('<rect x="%.3f" y="%d" width="%.3f" height="%d" fill="#dddddd"/>' % (L + pw * 0.3, T, pw * 0.15, ph))
    # data
    for i, s in enumerate(g["series"]):
        col = cols[i % len(cols)]
        if kind in ("sc", "ln", "lm"):
            pts = [(px(x), py(math.log10(y) if logy else y)) for x, y in zip(s["x"], s["y"]) if y is not None]
            if kind in ("ln", "lm"):
                d = DASH[st["dash"]]
                parts.append('<polyline points="{}" fill="none" stroke="{}" stroke-width="{}"{}/>'.format(
                    " ".join("{:.3f},{:.3f}".format(*p) for p in pts), col, st["lw"], f' stroke-dasharray="{d}"' if d else ""))
            if kind in ("sc", "lm"):
                for p in pts:
                    parts.append(marker(st["shape"], st["fill"], p[0], p[1], float(st["msize"]) * 1.333, col))
        else:
            base = math.log10(min(v for v in s["y"] if v) / 2) if logy else 0.0
            for j, v in enumerate(s["y"]):
                if v is None:
                    continue
                vv = math.log10(v) if logy else v
                if kind == "bar":
                    x0, x1 = px(j - 0.4), px(j + 0.4)
                    y0, y1 = py(max(vv, base)), py(min(vv, base))
                    parts.append(f'<rect x="{x0:.3f}" y="{y0:.3f}" width="{x1 - x0:.3f}" height="{y1 - y0:.3f}" fill="{col}"/>')
                else:
                    y0, y1 = py(j + 0.4), py(j - 0.4)
                    x0, x1 = px(min(vv, base)), px(max(vv, base))
                    parts.append(f'<rect x="{x0:.3f}" y="{y0:.3f}" width="{x1 - x0:.3f}" height="{y1 - y0:.3f}" fill="{col}"/>')
    # axis lines
    if st["axline"] == "frame":
        parts.append('<rect x="%d" y="%d" width="%d" height="%d" fill="none" stroke="black"/>' % (L, T, pw, ph))
    elif st["axline"] == "open":
        parts.append('<path d="M%d %dV%dH%d" fill="none" stroke="black"/>' % (L, T, T + ph, L + pw))
    titles = data.get("axis_titles")
    if titles:
        parts.append('<text x="%.3f" y="%d" font-size="%g" text-anchor="middle">%s</text>' % (
            L + pw / 2, H - 8, fs, esc(titles[0] if kind != "hbar" else titles[1])))
        parts.append('<text x="14" y="{:.3f}" font-size="{:g}" text-anchor="middle" transform="rotate(-90 14 {:.3f})">{}</text>'.format(
            T + ph / 2, fs, T + ph / 2, esc(titles[1] if kind != "hbar" else titles[0])))
    if st["overlay"] == "title-in" and g.get("title"):
        parts.append('<text x="{:.3f}" y="{:.3f}" font-size="{:g}" text-anchor="end">{}</text>'.format(L + pw - 6, T + fs + 4, fs + 1, esc(g["title"])))
    if st["overlay"] == "annot":
        parts.append(f'<path d="M{L + pw * .62:.3f} {T + ph * .18:.3f}L{L + pw * .5:.3f} {T + ph * .5:.3f}" stroke="black"/>')
        parts.append(f'<text x="{L + pw * .62:.3f}" y="{T + ph * .14:.3f}" font-size="{fs:g}" text-anchor="middle">peak load</text>')
    if st["legend"] in ("in-tr", "in-bl", "out-right", "above") and len(g["series"]) > 1:
        n = len(g["series"])
        lw_, lh = 110, n * (fs + 4) + 6
        lx = {"in-tr": L + pw - lw_ - 6, "in-bl": L + 6, "out-right": L + pw + 10, "above": L + pw / 2 - lw_ / 2}[st["legend"]]
        ly = {"in-tr": T + 6, "in-bl": T + ph - lh - 6, "out-right": T, "above": 2}[st["legend"]]
        if st["lgframe"] == "boxed":
            parts.append('<rect x="%.3f" y="%.3f" width="%d" height="%.3f" fill="white" stroke="black" stroke-width="0.5"/>' % (lx, ly, lw_, lh))
        for i, s in enumerate(g["series"]):
            yy = ly + 6 + i * (fs + 4) + fs / 2
            col = cols[i % len(cols)]
            if kind in ("ln", "lm"):
                parts.append(f'<line x1="{lx + 4:.3f}" y1="{yy:.3f}" x2="{lx + 22:.3f}" y2="{yy:.3f}" stroke="{col}"/>')
            if kind in ("sc", "lm"):
                parts.append(marker(st["shape"], st["fill"], lx + 13, yy, float(st["msize"]) * 1.333, col))
            parts.append('<text x="{:.3f}" y="{:.3f}" font-size="{:g}">{}</text>'.format(lx + 28, yy + MID_DROP * fs, fs, esc(s["name"])))
    parts.append("</svg>")
    with open("drawn.svg", "w", encoding="utf-8") as f:
        f.write("\n".join(parts) + "\n")
    if conv == "rsvg":
        cmd = ["rsvg-convert", "-f", "pdf", "-o", out, "drawn.svg"]
    elif conv == "inkscape":
        cmd = ["inkscape", "--export-type=pdf", "--export-filename=" + out, "drawn.svg"]
    elif conv == "wkhtmltopdf":
        with open("drawn.svg", encoding="utf-8") as f:
            svg = f.read()
        with open("drawn.html", "w", encoding="utf-8") as f:
            f.write("<!DOCTYPE html><html><head><meta charset='utf-8'><style>body{margin:0}</style></head>"
                    "<body>%s</body></html>" % svg)
        cmd = ["wkhtmltopdf", "--quiet", "--enable-local-file-access", "drawn.html", out]
    else:
        unsupported("converter " + conv)
    subprocess.run(cmd, check=True)


if __name__ == "__main__":
    main()
