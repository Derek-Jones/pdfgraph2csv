"""render_office.py: draw a pdf-stress case as an Excel chart (openpyxl) or a
PowerPoint chart (python-pptx), made into a PDF by LibreOffice.

Usage: python3 -I render_office.py CASE.json OUT.pdf libreoffice  (run in the
case's directory; the route's family, excel or powerpoint, is in CASE.json).
Exit 3 (UNSUPPORTED) for a value it cannot draw.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

KINDS = ("sc", "ln", "lm", "bar", "hbar", "sbar", "gbar", "area")


def unsupported(why):
    sys.stderr.write(f"UNSUPPORTED: {why}\n")
    sys.exit(3)


def numfmt(g, st):
    if g["yscale"] == "pct":
        return '0.0"%"'
    if g["yscale"] == "sci":
        return "0.00E+00"
    return "General"


def excel(case, path):
    from openpyxl import Workbook
    from openpyxl.chart import AreaChart, BarChart, Reference, ScatterChart, Series
    from openpyxl.chart.marker import Marker
    data = case["data"]
    st, kind = data["style"], data["kind"]
    g = data["graphs"][0]
    wb = Workbook()
    ws = wb.active
    ws.title = "data"
    cols = st.get("colours")
    if kind in ("sc", "ln", "lm"):
        ch = ScatterChart()
        ch.style = 13
        r = 1
        for i, s in enumerate(g["series"]):
            start = r
            ws.cell(r, 1, "x")
            ws.cell(r, 2, s["name"])
            for x, y in zip(s["x"], s["y"]):
                r += 1
                ws.cell(r, 1, x)
                ws.cell(r, 2, y)
            xs = Reference(ws, min_col=1, min_row=start + 1, max_row=r)
            ys = Reference(ws, min_col=2, min_row=start, max_row=r)
            ser = Series(ys, xs, title_from_data=True)
            sym = {"circle": "circle", "square": "square", "triangle": "triangle", "diamond": "diamond",
                   "plus": "plus", "cross": "x", "star": "star"}[st["shape"]]
            if kind in ("sc", "lm"):
                ser.marker = Marker(symbol=sym, size=max(2, int(float(st["msize"]) * 1.5)))
                if cols:
                    c = cols[i % len(cols)].lstrip("#")
                    ser.marker.graphicalProperties.line.solidFill = c
                    if st["fill"] == "filled":
                        ser.marker.graphicalProperties.solidFill = c
                if st["fill"] == "open":
                    # (LibreOffice 24.2 paints a marker's fill and outline in
                    # one colour, whatever the file says: open markers come
                    # out filled - bundle 2026-12-15 redrawn)
                    unsupported("LibreOffice draws no open Excel markers")
            else:
                ser.marker = Marker(symbol="none")
            # (straight segments: openpyxl's scatter series are smoothed
            # unless told, a curve through the points - bundle 2026-12-15
            # redrawn, every excel/libreoffice ln case)
            ser.smooth = False
            if kind == "sc":
                ser.graphicalProperties.line.noFill = True
            else:
                ser.graphicalProperties.line.width = int(float(st["lw"]) * 12700)
                ser.graphicalProperties.line.dashStyle = {"solid": "solid", "dashed": "dash", "dotted": "sysDot",
                                                          "dashdot": "dashDot"}[st["dash"]]
                if cols:
                    ser.graphicalProperties.line.solidFill = cols[i % len(cols)].lstrip("#")
            ch.series.append(ser)
            r += 2
    else:
        cats = [c.replace("\n", " ") for c in g["categories"]]
        ws.cell(1, 1, "category")
        for j, c in enumerate(cats):
            ws.cell(j + 2, 1, c)
        for i, s in enumerate(g["series"]):
            ws.cell(1, i + 2, s["name"])
            for j, v in enumerate(s["y"]):
                ws.cell(j + 2, i + 2, v)
        ch = AreaChart() if kind == "area" else BarChart()
        if kind != "area":
            ch.type = "bar" if kind == "hbar" else "col"
        if kind in ("sbar", "area"):
            ch.grouping = "stacked"
            if kind == "sbar":
                ch.overlap = 100
        # (an area chart's rows are its x values: it has no categories, and
        # a reference to the header row alone drew an empty chart - pdf-
        # stress bundle of 2026-12-18, seed 17, 269a4cdafdf5)
        rows = len(cats) if kind != "area" else len(g["series"][0]["x"])
        refs = Reference(ws, min_col=2, max_col=1 + len(g["series"]), min_row=1, max_row=rows + 1)
        ch.add_data(refs, titles_from_data=True)
        if kind == "area":
            xs = [*g["series"][0]["x"]]
            for j, x in enumerate(xs):
                ws.cell(j + 2, 1, x)
        ch.set_categories(Reference(ws, min_col=1, min_row=2, max_row=rows + 1))
        if cols:
            for i, ser in enumerate(ch.series):
                ser.graphicalProperties.solidFill = cols[i % len(cols)].lstrip("#")
                ser.graphicalProperties.line.noFill = True
    style_axes(ch, g, st, data)
    ch.width, ch.height = 15, 10
    # (on a worksheet of its own, the data sheet hidden: LibreOffice 24.2
    # prints a chart sheet's chart at no size, an empty page - bundle
    # 2026-12-15, every excel/libreoffice case)
    cs = wb.create_sheet("chart")
    cs.add_chart(ch, "A1")
    ws.sheet_state = "hidden"
    wb.active = 1
    wb.save(path)


def style_axes(ch, g, st, data):
    from openpyxl.chart.layout import Layout, ManualLayout  # noqa: F401
    # (the value axis is y_axis in a horizontal bar chart too, as openpyxl
    # names them: a log or percent hbar had its scale set on its names -
    # seed 20's 321d19383a28)
    vax = ch.y_axis
    if g["yscale"] == "log":
        vax.scaling.logBase = 10
    vax.number_format = numfmt(g, st)
    for ax in (ch.x_axis, ch.y_axis):
        ax.majorTickMark = {"out": "out", "in": "in", "none": "none", "minor": "out"}[st["ticks"]]
        if st["ticks"] == "minor":
            ax.minorTickMark = "out"
        ax.delete = False
    if st["grid"] == "none":
        ch.y_axis.majorGridlines = None
    titles = data.get("axis_titles")
    if titles:
        ch.x_axis.title, ch.y_axis.title = titles[0], titles[1]
    if st["legend"] == "none" or len(g["series"]) < 2:
        ch.legend = None
    else:
        ch.legend.position = {"in-tr": "tr", "in-bl": "b", "out-right": "r", "above": "t"}.get(st["legend"], "r")
    if "ylim" in g:
        ch.y_axis.scaling.min, ch.y_axis.scaling.max = g["ylim"]
    if "xlim" in g and hasattr(ch.x_axis, "scaling"):
        ch.x_axis.scaling.min, ch.x_axis.scaling.max = g["xlim"]


def powerpoint(case, path):
    from pptx import Presentation
    from pptx.chart.data import CategoryChartData, XyChartData
    from pptx.dml.color import RGBColor
    from pptx.enum.chart import (
        XL_CHART_TYPE,
        XL_LEGEND_POSITION,
        XL_MARKER_STYLE,
        XL_TICK_MARK,
    )
    from pptx.util import Inches, Pt
    data = case["data"]
    st, kind = data["style"], data["kind"]
    g = data["graphs"][0]
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    cols = st.get("colours")
    if kind in ("sc", "ln", "lm"):
        cd = XyChartData()
        for s in g["series"]:
            ser = cd.add_series(s["name"])
            for x, y in zip(s["x"], s["y"]):
                if y is not None:
                    ser.add_data_point(x, y)
        ct = {"sc": XL_CHART_TYPE.XY_SCATTER, "ln": XL_CHART_TYPE.XY_SCATTER_LINES_NO_MARKERS,
              "lm": XL_CHART_TYPE.XY_SCATTER_LINES}[kind]
    else:
        cd = CategoryChartData()
        cd.categories = [c.replace("\n", " ") for c in g["categories"]] if kind != "area" else \
            [str(x) for x in g["series"][0]["x"]]
        for s in g["series"]:
            cd.add_series(s["name"], [0 if v is None else v for v in s["y"]])
        ct = {"bar": XL_CHART_TYPE.COLUMN_CLUSTERED, "gbar": XL_CHART_TYPE.COLUMN_CLUSTERED,
              "sbar": XL_CHART_TYPE.COLUMN_STACKED, "hbar": XL_CHART_TYPE.BAR_CLUSTERED,
              "area": XL_CHART_TYPE.AREA_STACKED}[kind]
    gf = slide.shapes.add_chart(ct, Inches(0.5), Inches(0.8), Inches(9), Inches(6), cd)
    ch = gf.chart
    fs = Pt(float(st["font"]) * 1.5)
    ch.font.size = fs
    mk = {"circle": XL_MARKER_STYLE.CIRCLE, "square": XL_MARKER_STYLE.SQUARE, "triangle": XL_MARKER_STYLE.TRIANGLE,
          "diamond": XL_MARKER_STYLE.DIAMOND, "plus": XL_MARKER_STYLE.PLUS, "cross": XL_MARKER_STYLE.X,
          "star": XL_MARKER_STYLE.STAR}[st["shape"]]
    for i, ser in enumerate(ch.plots[0].series):
        c = RGBColor.from_string(cols[i % len(cols)].lstrip("#")) if cols else None
        if kind in ("sc", "lm"):
            ser.marker.style = mk
            ser.marker.size = max(2, int(float(st["msize"]) * 1.5))
            if c is not None:
                ser.marker.format.line.color.rgb = c
                if st["fill"] == "filled":
                    ser.marker.format.fill.solid()
                    ser.marker.format.fill.fore_color.rgb = c
            if st["fill"] == "open":
                ser.marker.format.fill.background()
        if kind == "sc":
            ser.format.line.fill.background()
        elif kind in ("ln", "lm"):
            ser.format.line.width = Pt(float(st["lw"]))
            if c is not None:
                ser.format.line.color.rgb = c
        elif c is not None:
            ser.format.fill.solid()
            ser.format.fill.fore_color.rgb = c
    va = ch.value_axis
    if g["yscale"] == "log":
        sc = va._element.find("{http://schemas.openxmlformats.org/drawingml/2006/chart}scaling")
        from lxml import etree
        lb = etree.SubElement(sc, "{http://schemas.openxmlformats.org/drawingml/2006/chart}logBase")
        lb.set("val", "10")
        sc.insert(0, lb)
    if g["yscale"] == "pct":
        va.tick_labels.number_format = '0.0"%"'
        va.tick_labels.number_format_is_linked = False
    if g["yscale"] == "sci":
        va.tick_labels.number_format = "0.00E+00"
        va.tick_labels.number_format_is_linked = False
    tm = {"out": XL_TICK_MARK.OUTSIDE, "in": XL_TICK_MARK.INSIDE, "none": XL_TICK_MARK.NONE,
          "minor": XL_TICK_MARK.OUTSIDE}[st["ticks"]]
    va.major_tick_mark = tm
    va.has_major_gridlines = st["grid"] != "none"
    if "ylim" in g:
        va.minimum_scale, va.maximum_scale = g["ylim"]
    if st["legend"] != "none" and len(g["series"]) > 1:
        ch.has_legend = True
        ch.legend.position = {"in-tr": XL_LEGEND_POSITION.CORNER, "in-bl": XL_LEGEND_POSITION.BOTTOM,
                              "out-right": XL_LEGEND_POSITION.RIGHT, "above": XL_LEGEND_POSITION.TOP}[st["legend"]]
        ch.legend.include_in_layout = st["legend"] in ("out-right", "above")
    else:
        ch.has_legend = False
    titles = data.get("axis_titles")
    if titles:
        ch.category_axis.has_title = True
        ch.category_axis.axis_title.text_frame.text = titles[0]
        va.has_title = True
        va.axis_title.text_frame.text = titles[1]
    prs.save(path)


def main():
    case_file, out = sys.argv[1], sys.argv[2]
    with open(case_file, encoding="utf-8") as fh:
        case = json.load(fh)
    data = case["data"]
    st, kind = data["style"], data["kind"]
    st["_kind"] = kind
    if kind not in KINDS:
        unsupported(f"office renderer draws no {kind}")
    fam = case["route"].split("/")[0]
    src = "drawn.xlsx" if fam == "excel" else "drawn.pptx"
    (excel if fam == "excel" else powerpoint)(case, src)
    prof = tempfile.mkdtemp(prefix="lo-profile-")
    try:
        r = subprocess.run(["soffice", "-env:UserInstallation=file://" + prof, "--headless", "--convert-to", "pdf",
                            "--outdir", ".", src], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=240, check=False)
    finally:
        shutil.rmtree(prof, ignore_errors=True)
    pdf = os.path.splitext(src)[0] + ".pdf"
    if r.returncode != 0 or not os.path.exists(pdf):
        sys.stderr.write(r.stdout.decode("utf-8", "replace")[-400:] + "\n")
        sys.exit(1)
    shutil.move(pdf, out)


if __name__ == "__main__":
    main()
