"""render_reportlab.py: draw a pdf-stress case with reportlab's chart widgets.

Usage: python3 -I render_reportlab.py CASE.json OUT.pdf pdf
Exit 3 (UNSUPPORTED) for a value it cannot draw.
"""
import json
import sys

from reportlab.graphics import renderPDF
from reportlab.graphics.charts.barcharts import HorizontalBarChart, VerticalBarChart
from reportlab.graphics.charts.legends import Legend
from reportlab.graphics.charts.lineplots import LinePlot
from reportlab.graphics.shapes import Drawing, Line, Rect, String
from reportlab.graphics.widgets.markers import makeMarker
from reportlab.lib import colors
from reportlab.pdfbase.pdfmetrics import stringWidth

MARKER = {("circle", "filled"): "FilledCircle", ("circle", "open"): "Circle", ("square", "filled"): "FilledSquare",
          ("square", "open"): "Square", ("triangle", "filled"): "FilledTriangle", ("triangle", "open"): "Triangle",
          ("diamond", "filled"): "FilledDiamond", ("diamond", "open"): "Diamond", ("star", "filled"): "FilledStarFive",
          ("star", "open"): "StarFive"}
DASH = {"solid": None, "dashed": [4, 2], "dotted": [1, 2], "dashdot": [4, 2, 1, 2]}
DEFAULT = [colors.red, colors.green, colors.blue, colors.pink, colors.yellow, colors.cyan, colors.purple,
           colors.orange]


def unsupported(why):
    sys.stderr.write(f"UNSUPPORTED: {why}\n")
    sys.exit(3)


def fmt_of(g, st):
    if g["yscale"] == "pct":
        return lambda v: (f"{v:g}%").replace(".", "," if st["decimal"] == "comma" else ".")
    if g["yscale"] == "sci":
        return lambda v: f"{v:.1e}"
    if st["decimal"] == "comma":
        return lambda v: (f"{v:g}").replace(".", ",")
    return None


def chart(g, st, kind, x0, y0, w, h, cols):
    fs = float(st["font"])
    cats = g["categories"]
    tick = {"out": (5, 0), "in": (0, 5), "none": (0, 0), "minor": (5, 0)}[st["ticks"]]
    if kind in ("sc", "ln", "lm"):
        c = LinePlot()
        c.data = [[(x, y) for x, y in zip(s["x"], s["y"]) if y is not None] for s in g["series"]]
        if g["yscale"] == "log":
            from reportlab.graphics.charts.axes import LogYValueAxis
            c.yValueAxis = LogYValueAxis()
        for i, s in enumerate(g["series"]):
            ln = c.lines[i]
            ln.strokeColor = cols[i % len(cols)]
            ln.strokeWidth = float(st["lw"]) if kind != "sc" else 0
            if kind == "sc":
                ln.strokeColor = None
            if DASH[st["dash"]] and kind != "sc":
                ln.strokeDashArray = DASH[st["dash"]]
            if kind in ("sc", "lm"):
                if (st["shape"], st["fill"]) not in MARKER:
                    unsupported("reportlab marker {}".format(st["shape"]))
                m = makeMarker(MARKER[(st["shape"], st["fill"])], size=float(st["msize"]))
                m.fillColor = cols[i % len(cols)] if st["fill"] == "filled" else None
                m.strokeColor = cols[i % len(cols)]
                ln.symbol = m
        c.joinedLines = 0 if kind == "sc" else 1
        xa, ya = c.xValueAxis, c.yValueAxis
        xa.tickDown, xa.tickUp = tick
        ya.tickLeft, ya.tickRight = tick
        xa.labels.fontSize = ya.labels.fontSize = fs
        f = fmt_of(g, st)
        if f:
            ya.labelTextFormat = f
        if st["decimal"] == "comma":
            xa.labelTextFormat = lambda v: (f"{v:g}").replace(".", ",")
    else:
        c = HorizontalBarChart() if kind == "hbar" else VerticalBarChart()
        c.data = [[0 if v is None else v for v in s["y"]] for s in g["series"]]
        c.categoryAxis.categoryNames = [x.replace("\n", " ") for x in cats]
        if kind == "sbar":
            c.categoryAxis.style = "stacked"
        for i in range(len(g["series"])):
            c.bars[i].fillColor = cols[i % len(cols)]
            c.bars[i].strokeColor = None
        ca, va = c.categoryAxis, c.valueAxis
        ca.labels.fontSize = va.labels.fontSize = fs
        if kind == "hbar":
            va.tickDown, va.tickUp = tick
            ca.tickLeft, ca.tickRight = tick
        else:
            va.tickLeft, va.tickRight = tick
            ca.tickDown, ca.tickUp = tick
            ang = int(st["angle"])
            if ang:
                ca.labels.angle = ang
                ca.labels.boxAnchor = "ne" if ang != 90 else "e"
        if g["yscale"] == "log":
            unsupported("reportlab bar charts on a log scale")
        f = fmt_of(g, st)
        if f:
            va.labelTextFormat = f
        va.valueMin = min(0, min(min(d) for d in c.data))
        ya = va
        xa = ca
    c.x, c.y, c.width, c.height = x0, y0, w, h
    if st["axline"] == "gridonly":
        xa.visibleAxis = 0
        ya.visibleAxis = 0
        ya.visibleGrid = 1
        ya.gridStrokeColor = colors.HexColor("#cccccc")
    if st["grid"] in ("major", "minor", "dotted"):
        ya.visibleGrid = 1
        if hasattr(xa, "visibleGrid") and kind in ("sc", "ln", "lm"):
            xa.visibleGrid = 1
        if st["grid"] == "dotted":
            ya.gridStrokeDashArray = [1, 2]
    return c


def main():
    case_file, out = sys.argv[1], sys.argv[2]
    with open(case_file, encoding="utf-8") as fh:
        case = json.load(fh)
    data = case["data"]
    st, kind = data["style"], data["kind"]
    if kind not in ("sc", "ln", "lm", "bar", "hbar", "sbar", "gbar"):
        unsupported(f"reportlab renderer draws no {kind}")
    cols = [colors.HexColor(c) for c in st["colours"]] if st.get("colours") else DEFAULT
    graphs = data["graphs"]
    W = 330 if st["layout"] == "single" else 560
    H = 240
    extra = 110 if st["legend"] == "out-right" else 0
    fs = float(st["font"])
    # (names of horizontal bars take room left of the plot: long names ran
    # off the page's left edge - hbar names=long, 2026-12-16; the chart's
    # labels are set in Times-Roman)
    namew = max((stringWidth(n, "Times-Roman", fs) for g in graphs for n in g["categories"]),
                default=0.0) if kind == "hbar" else 0.0
    off = int(max(0.0, namew - 30))
    d = Drawing(W + extra + off, H)
    for gi, g in enumerate(graphs):
        x0 = 50 + off + gi * 280
        pw = 260 if st["layout"] == "single" else 210
        c = chart(g, st, kind, x0, 55, pw, 160, cols)
        if st["panel"] == "grey":
            d.add(Rect(x0, 55, pw, 160, fillColor=colors.HexColor("#ebebeb"), strokeColor=None))
        if st["overlay"] == "shade":
            d.add(Rect(x0 + pw * 0.3, 55, pw * 0.15, 160, fillColor=colors.HexColor("#dddddd"), strokeColor=None))
        d.add(c)
        if st["axline"] == "frame":
            d.add(Rect(x0, 55, pw, 160, fillColor=None, strokeColor=colors.black, strokeWidth=0.5))
        titles = data.get("axis_titles")
        if titles:
            d.add(String(x0 + pw / 2, 12, titles[0], fontSize=fs, textAnchor="middle"))
            s = String(0, 0, titles[1], fontSize=fs, textAnchor="middle")
            from reportlab.graphics.shapes import Group
            grp = Group(s)
            grp.translate(x0 - 38 - off, 55 + 80)
            grp.rotate(90)
            d.add(grp)
        if st["overlay"] == "title-in" and g.get("title"):
            d.add(String(x0 + pw - 6, 55 + 160 - 12, g["title"], fontSize=fs + 1, textAnchor="end"))
        if st["overlay"] == "annot":
            d.add(Line(x0 + pw * 0.62, 55 + 160 * 0.82, x0 + pw * 0.5, 55 + 80, strokeColor=colors.black))
            d.add(String(x0 + pw * 0.62, 55 + 160 * 0.86, "peak load", fontSize=fs, textAnchor="middle"))
        if st["legend"] in ("in-tr", "in-bl", "out-right") and len(g["series"]) > 1 and kind in ("sc", "ln", "lm", "gbar", "sbar"):
            lg = Legend()
            lg.fontSize = max(fs, 4)
            lg.colorNamePairs = [(cols[i % len(cols)], s["name"]) for i, s in enumerate(g["series"])]
            lg.alignment = "right"
            if st["legend"] == "in-tr":
                lg.x, lg.y = x0 + pw - 70, 55 + 155
            elif st["legend"] == "in-bl":
                lg.x, lg.y = x0 + 8, 55 + 15 + 12 * len(g["series"])
            else:
                lg.x, lg.y = x0 + pw + 12, 55 + 155
            if st["lgframe"] == "boxed":
                lg.boxAnchor = "nw"
                lg.strokeColor = colors.black
                lg.strokeWidth = 0.5
            d.add(lg)
    renderPDF.drawToFile(d, out)


if __name__ == "__main__":
    main()
