"""render_plotly.py: draw a pdf-stress case with plotly (write_image, kaleido).

Usage: python3 -I render_plotly.py CASE.json OUT.pdf pdf
Exit 3 (UNSUPPORTED) for a value it cannot draw.
"""
import json
import sys

SYMBOL = {"circle": "circle", "square": "square", "triangle": "triangle-up", "diamond": "diamond",
          "plus": "cross-thin", "cross": "x-thin", "star": "star"}
DASH = {"solid": "solid", "dashed": "dash", "dotted": "dot", "dashdot": "dashdot"}
LAYOUT = {"single": (1, 1, 4.6, 3.3), "side2": (1, 2, 7.5, 3.2), "stack2": (2, 1, 4.6, 5.2),
          "grid2x2": (2, 2, 7.0, 5.4), "grid3x3": (3, 3, 7.5, 7.0), "inset": (1, 1, 4.6, 3.3)}


def unsupported(why):
    sys.stderr.write(f"UNSUPPORTED: {why}\n")
    sys.exit(3)


def box_stats(xs):
    s = sorted(xs)

    def q(p):
        h = (len(s) - 1) * p
        lo = int(h)
        hi = min(lo + 1, len(s) - 1)
        return s[lo] + (h - lo) * (s[hi] - s[lo])
    q1, med, q3 = q(0.25), q(0.5), q(0.75)
    iqr = q3 - q1
    inside = [x for x in s if q1 - 1.5 * iqr <= x <= q3 + 1.5 * iqr]
    return q1, med, q3, min(inside), max(inside), [x for x in s if x < q1 - 1.5 * iqr or x > q3 + 1.5 * iqr]


def main():
    import plotly.graph_objects as go
    import plotly.io as pio
    try:            # no MathJax fetched from the network for each picture
        pio.defaults.mathjax = None
    except AttributeError:
        try:
            pio.kaleido.scope.mathjax = None
        except AttributeError:
            pass
    from plotly.subplots import make_subplots
    case_file, out = sys.argv[1], sys.argv[2]
    with open(case_file, encoding="utf-8") as fh:
        case = json.load(fh)
    data = case["data"]
    st, kind = data["style"], data["kind"]
    if kind not in ("sc", "ln", "lm", "bar", "hbar", "sbar", "gbar", "hist", "eb", "box", "heat"):
        unsupported(f"plotly renderer draws no {kind}")
    if st["layout"] == "inset":
        unsupported("plotly renderer draws no insets")
    cols = st.get("colours")
    nr, nc, w, h = LAYOUT[st["layout"]]
    twin = st["side"] == "twin"
    fig = make_subplots(rows=nr, cols=nc, shared_xaxes=st["layout"] == "stack2",
                        specs=[[{"secondary_y": twin}] * nc for _ in range(nr)],
                        subplot_titles=[g.get("title", "") if st["overlay"] == "title-in" else ""
                                        for g in data["graphs"]] if st["overlay"] == "title-in" else None)
    fs = float(st["font"]) * 1.333
    sym = SYMBOL[st["shape"]] + ("-open" if st["fill"] == "open" and st["shape"] not in ("plus", "cross") else "")
    for gi, g in enumerate(data["graphs"]):
        row, col = gi // nc + 1, gi % nc + 1
        cats = [c.replace("\n", "<br>") for c in g["categories"]]
        for i, s in enumerate(g.get("series", [])):
            c = cols[i % len(cols)] if cols else None
            show = gi == 0 and st["legend"] != "none" and len(g["series"]) > 1
            kw = {"name": s.get("name", ""), "showlegend": show, "legendgroup": s.get("name", "")}
            if kind in ("sc", "ln", "lm", "eb"):
                mode = {"sc": "markers", "ln": "lines", "lm": "lines+markers", "eb": "markers"}[kind]
                tr = go.Scatter(x=s["x"], y=s["y"], mode=mode,
                                marker={"symbol": sym, "size": float(st["msize"]) * 1.333, "color": c},
                                line={"dash": DASH[st["dash"]], "width": float(st["lw"]) * 1.333, "color": c}, **kw)
                if kind == "eb":
                    tr.error_y = {"type": "data", "symmetric": False,
                                  "array": [None if y is None else hi - y for y, hi in zip(s["y"], s["hi"])],
                                  "arrayminus": [None if y is None else y - lo for y, lo in zip(s["y"], s["lo"])],
                                  "width": 0 if st["err"] == "nocaps" else 4, "color": c}
                fig.add_trace(tr, row=row, col=col, **({"secondary_y": bool(s.get("right"))} if twin else {}))
            elif kind in ("bar", "gbar", "sbar"):
                fig.add_trace(go.Bar(x=cats, y=s["y"], marker_color=c, **kw), row=row, col=col)
            elif kind == "hbar":
                fig.add_trace(go.Bar(y=cats, x=s["y"], orientation="h", marker_color=c, **kw), row=row, col=col)
            elif kind in ("box", "vio"):
                cat = cats[i]
                if kind == "box":
                    # drawn from the statistics (type 7 quantiles, 1.5 IQR whiskers): plotly's own
                    # quartile methods are not R's type 7
                    q1, med, q3, lo, hi, out_ = box_stats(s["samples"])
                    fig.add_trace(go.Box(x=[cat], q1=[q1], median=[med], q3=[q3], lowerfence=[lo], upperfence=[hi],
                                         name=cat, marker_color=c or "#1f77b4", showlegend=False), row=row, col=col)
                    if out_:
                        fig.add_trace(go.Scatter(x=[cat] * len(out_), y=out_, mode="markers", showlegend=False,
                                                 marker={"symbol": "circle-open", "color": c or "#1f77b4"}),
                                      row=row, col=col)
                else:
                    fig.add_trace(go.Violin(y=s["samples"], name=cat, box_visible=True, points=False,
                                            line_color=c or "#1f77b4", showlegend=False), row=row, col=col)
        if kind == "hist":
            e = g["edges"]
            fig.add_trace(go.Histogram(x=g["samples"], xbins={"start": e[0], "end": e[-1], "size": e[1] - e[0]},
                                       marker_color=cols[0] if cols else None, showlegend=False), row=row, col=col)
        if kind == "heat":
            fig.add_trace(go.Heatmap(z=g["matrix"], x=cats, y=g["rows"], zmin=0, zmax=10, colorscale="Viridis"),
                          row=row, col=col)
        vax = "xaxis" if kind == "hbar" else "yaxis"
        upd = {}
        if g["yscale"] == "log":
            upd["type"] = "log"
        if g["yscale"] == "pct":
            upd["ticksuffix"] = "%"
        if g["yscale"] == "sci":
            upd["exponentformat"] = "e"
            upd["tickformat"] = ".1e"
        if upd:
            (fig.update_xaxes if vax == "xaxis" else fig.update_yaxes)(row=row, col=col, **upd)
        if "ylim" in g and kind not in ("hbar",):
            fig.update_yaxes(range=g["ylim"] if g["yscale"] != "log" else None, row=row, col=col)
        if "xlim" in g:
            fig.update_xaxes(range=g["xlim"], row=row, col=col)
    if kind in ("sbar",):
        fig.update_layout(barmode="stack")
    elif kind in ("gbar",):
        fig.update_layout(barmode="group")
    ticks = {"out": "outside", "in": "inside", "none": "", "minor": "outside"}[st["ticks"]]
    ax = {"ticks": ticks, "tickfont": {"size": fs}, "showline": st["axline"] != "gridonly",
          "mirror": st["axline"] == "frame", "linecolor": "black",
          "showgrid": st["grid"] != "none" or st["axline"] == "gridonly" or st["panel"] == "grey",
          "griddash": "dot" if st["grid"] == "dotted" else "solid"}
    if st["ticks"] == "minor":
        ax["minor"] = {"ticks": "outside"}
    fig.update_xaxes(tickangle=-int(st["angle"]) if int(st["angle"]) else None, **ax)
    fig.update_yaxes(side="right" if st["side"] == "right" else None, **ax)
    if st["side"] == "top":
        fig.update_xaxes(side="top")
    titles = data.get("axis_titles")
    if titles and nr * nc == 1:
        fig.update_xaxes(title_text=titles[0], title_font={"size": fs})
        fig.update_yaxes(title_text=titles[1], title_font={"size": fs})
    leg = {"in-tr": {"x": 0.98, "y": 0.98, "xanchor": "right", "yanchor": "top"},
           "in-bl": {"x": 0.02, "y": 0.02, "xanchor": "left", "yanchor": "bottom"},
           "out-right": {}, "above": {"orientation": "h", "x": 0.5, "y": 1.02, "xanchor": "center", "yanchor": "bottom"},
           "none": {}}.get(st["legend"], {})
    leg["font"] = {"size": max(fs, 5)}
    if st["lgframe"] == "boxed":
        leg["bordercolor"] = "black"
        leg["borderwidth"] = 1
    fig.update_layout(width=w * 96, height=h * 96, font={"size": fs}, legend=leg,
                      showlegend=st["legend"] != "none",
                      plot_bgcolor="#ebebeb" if st["panel"] == "grey" else "white",
                      margin={"l": 60, "r": 20, "t": 30, "b": 60})
    if st["overlay"] == "annot":
        fig.add_annotation(x=0.5, y=0.5, xref="x domain", yref="y domain", ax=40, ay=-40, text="peak load",
                           showarrow=True, arrowhead=2)
    if st["overlay"] == "shade":
        fig.add_vrect(x0=0.3, x1=0.45, xref="x domain", fillcolor="#dddddd", line_width=0, layer="below")
    fig.write_image(out, format="pdf")


if __name__ == "__main__":
    main()
