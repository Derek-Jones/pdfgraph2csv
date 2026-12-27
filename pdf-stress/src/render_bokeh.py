"""render_bokeh.py: draw a pdf-stress case with bokeh, exported as SVG
(export_svg, selenium) and made into a PDF by rsvg-convert.

Usage: python3 -I render_bokeh.py CASE.json OUT.pdf svg  (run in the case's
directory).  Exit 3 (UNSUPPORTED) for a value it cannot draw.
"""
import json
import subprocess
import sys

MARKER = {"circle": "circle", "square": "square", "triangle": "triangle", "diamond": "diamond", "plus": "cross",
          "cross": "x", "star": "star"}
DASH = {"solid": "solid", "dashed": "dashed", "dotted": "dotted", "dashdot": "dashdot"}
DEFAULT = ["#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd", "#8c564b", "#e377c2", "#7f7f7f"]


def unsupported(why):
    sys.stderr.write(f"UNSUPPORTED: {why}\n")
    sys.exit(3)


def main():
    case_file, out = sys.argv[1], sys.argv[2]
    with open(case_file, encoding="utf-8") as fh:
        case = json.load(fh)
    data = case["data"]
    st, kind = data["style"], data["kind"]
    if kind not in ("sc", "ln", "lm", "step", "bar", "hbar", "sbar", "gbar", "eb"):
        unsupported(f"bokeh renderer draws no {kind}")
    from bokeh.io import export_svg
    from bokeh.models import (
        ColumnDataSource,
        Legend,
        NumeralTickFormatter,
        PrintfTickFormatter,
        Whisker,
    )
    from bokeh.plotting import figure
    g = data["graphs"][0]
    cols = st.get("colours") or DEFAULT
    cats = [c.replace("\n", " ") for c in g["categories"]]
    log = g["yscale"] == "log"
    kw = {"width": 460, "height": 330, "output_backend": "svg", "toolbar_location": None}
    if kind in ("bar", "gbar", "sbar"):
        p = figure(x_range=cats, y_axis_type="log" if log else "linear", **kw)
    elif kind == "hbar":
        p = figure(y_range=list(reversed(cats)), x_axis_type="log" if log else "linear", **kw)
    else:
        p = figure(y_axis_type="log" if log else "linear",
                   x_axis_type="datetime" if g["xscale"] == "date" else "linear", **kw)
    items = []
    n = len(g["series"])
    for i, s in enumerate(g["series"]):
        c = cols[i % len(cols)]
        if kind in ("sc", "ln", "lm", "step", "eb"):
            xs = s["x"]
            if g["xscale"] == "date":
                import datetime
                xs = [datetime.datetime.fromisoformat(x) for x in xs]
            pts = [(x, y) for x, y in zip(xs, s["y"]) if y is not None]
            src = ColumnDataSource({"x": [a for a, _ in pts], "y": [b for _, b in pts]})
            rs = []
            if kind in ("ln", "lm"):
                rs.append(p.line("x", "y", source=src, line_color=c, line_width=float(st["lw"]) * 1.33,
                                 line_dash=DASH[st["dash"]]))
            if kind == "step":
                rs.append(p.step("x", "y", source=src, mode="after", line_color=c, line_dash=DASH[st["dash"]],
                                 line_width=float(st["lw"]) * 1.33))
            if kind in ("sc", "lm", "eb"):
                rs.append(p.scatter("x", "y", source=src, marker=MARKER[st["shape"]], size=float(st["msize"]) * 1.33,
                                    line_color=c, fill_color=c if st["fill"] == "filled" else None))
            if kind == "eb":
                es = ColumnDataSource({"x": s["x"], "lo": s["lo"], "hi": s["hi"]})
                wh = Whisker(base="x", lower="lo", upper="hi", source=es, line_color=c)
                if st["err"] == "nocaps":
                    wh.upper_head = None
                    wh.lower_head = None
                p.add_layout(wh)
            items.append((s["name"], rs))
        elif kind in ("bar", "gbar", "sbar", "hbar"):
            vals = [0 if v is None else v for v in s["y"]]
            if kind == "hbar":
                r = p.hbar(y=cats, right=vals, height=0.8, fill_color=c, line_color=None)
            elif kind == "gbar":
                from bokeh.transform import dodge
                src = ColumnDataSource({"cat": cats, "v": vals})
                r = p.vbar(x=dodge("cat", -0.4 + 0.8 / n * (i + 0.5), range=p.x_range), top="v", width=0.8 / n,
                           source=src, fill_color=c, line_color=None)
            elif kind == "sbar":
                base = [sum((0 if v is None else v) for v in t["y"][j:j + 1]) for t in g["series"][:i]
                        for j in range(0)]
                bottoms = [sum(0 if t["y"][j] is None else t["y"][j] for t in g["series"][:i]) for j in range(len(cats))]
                r = p.vbar(x=cats, top=[b + v for b, v in zip(bottoms, vals)], bottom=bottoms, width=0.8,
                           fill_color=c, line_color=None)
                _ = base
            else:
                r = p.vbar(x=cats, top=vals, width=0.8, fill_color=c, line_color=None)
            items.append((s["name"], [r]))
    vaxis = p.xaxis if kind == "hbar" else p.yaxis
    if g["yscale"] == "pct":
        vaxis.formatter = PrintfTickFormatter(format="%g%%")
    elif g["yscale"] == "sci":
        vaxis.formatter = PrintfTickFormatter(format="%.1e")
    elif st["decimal"] == "comma":
        vaxis.formatter = NumeralTickFormatter(format="0,0.[00]", language="de-de") if False else vaxis.formatter
    fs = "{:g}pt".format(float(st["font"]))
    for ax in (p.xaxis, p.yaxis):
        ax.major_label_text_font_size = fs
        ax.axis_label_text_font_size = fs
        if st["ticks"] == "in":
            ax.major_tick_in, ax.major_tick_out = 4, 0
        elif st["ticks"] == "none":
            ax.major_tick_in = ax.major_tick_out = 0
            ax.minor_tick_in = ax.minor_tick_out = 0
        if st["ticks"] != "minor":
            ax.minor_tick_out = 0
        if st["axline"] == "gridonly":
            ax.axis_line_color = None
    if int(st["angle"]):
        p.xaxis.major_label_orientation = int(st["angle"]) * 3.14159265 / 180
    if st["axline"] == "frame":
        p.outline_line_color = "black"
    elif st["axline"] == "open":
        p.outline_line_color = None
    if st["grid"] == "none" and st["axline"] != "gridonly" and st["panel"] != "grey":
        p.xgrid.grid_line_color = None
        p.ygrid.grid_line_color = None
    if st["grid"] == "dotted":
        p.xgrid.grid_line_dash = p.ygrid.grid_line_dash = "dotted"
    if st["grid"] == "minor":
        p.ygrid.minor_grid_line_color = "#eeeeee"
    if st["panel"] == "grey":
        p.background_fill_color = "#ebebeb"
        p.xgrid.grid_line_color = p.ygrid.grid_line_color = "white"
    if st["side"] == "right":
        p.yaxis.visible = False
        from bokeh.models import LinearAxis, LogAxis
        p.add_layout((LogAxis if log else LinearAxis)(), "right")
    titles = data.get("axis_titles")
    if titles:
        p.xaxis.axis_label, p.yaxis.axis_label = titles[0], titles[1]
    if st["legend"] != "none" and n > 1:
        lg = Legend(items=items, label_text_font_size="{:g}pt".format(max(float(st["font"]), 5)))
        if st["lgframe"] == "plain":
            lg.border_line_color = None
        if st["legend"] in ("in-tr", "in-bl"):
            lg.location = "top_right" if st["legend"] == "in-tr" else "bottom_left"
            p.add_layout(lg)
        elif st["legend"] == "out-right":
            p.add_layout(lg, "right")
        else:
            lg.orientation = "horizontal"
            p.add_layout(lg, "above")
    if st["overlay"] == "title-in" and g.get("title"):
        from bokeh.models import Label
        p.add_layout(Label(x=440, y=300, x_units="screen", y_units="screen", text=g["title"], text_align="right"))
    export_svg(p, filename="drawn.svg")
    subprocess.run(["rsvg-convert", "-f", "pdf", "-o", out, "drawn.svg"], check=True)


if __name__ == "__main__":
    main()
