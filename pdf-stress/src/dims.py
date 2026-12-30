"""dims.py: the dimension space of pdf-stress (SPEC.md section 3), the
routes that draw cases, and the constraints between them (section 4.2).

A case is one value for each factor.  Factors are grouped in the ten
families of the specification (kind, data, ax, mk, lg, bg, pn, tx, pg,
pp); the first value of each factor is its simplest value, which the
shrinker (section 9.3) resets factors to.
"""
from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess

# ----------------------------------------------------------------- kinds
# code: (description, layout, truth convention, corpus PDFs)
# layout: xy (numeric x and y), cat (categories along x), hcat (categories
# up y), grid (categories on both), none (no axes read)
KINDS: dict[str, tuple[str, str, str, str]] = {
    "sc": ("scatter, markers only", "xy", "one row per point", "many"),
    "ln": ("lines only", "xy", "one row per vertex", "ssrn-282172-031, HasanHassan-054"),
    "lm": ("lines with markers", "xy", "marker rows", "Teaching-009, C61-008"),
    "step": ("step line", "xy", "one row per level", "-"),
    "bar": ("vertical bars", "cat", "bar rows", "many"),
    "hbar": ("horizontal bars", "hcat", "bar rows", "-"),
    "sbar": ("stacked bars", "cat", "segment rows, y the segment top", "Google-consumer-004"),
    "gbar": ("grouped (dodged) bars", "cat", "bar rows with series", "logpaper5-008"),
    "fbar": ("floating bars", "cat", "y \"min,max\"", "discrate-023"),
    "hist": ("histogram", "xy", "bin rows at bin centres", "mpl-varwidth"),
    "area": ("stacked area", "xy", "band tops", "ssrn-1029383-026"),
    "band": ("confidence band around a line", "xy", "line rows; band-upper, band-lower", "-"),
    "eb": ("markers with error bars", "xy", "marker rows with y_low, y_high", "Teaching-009, logpaper5-007"),
    "box": ("box plot", "cat", "box-min, box-q1, box-median, box-q3, box-max, outliers",
            "LLMisBox-05, SamplingDesign-318"),
    "nbox": ("notched box plot", "cat", "as box", "diss_finalfinal-138"),
    "vio": ("violin with inner box", "cat", "as box", "fuzzing-004, 2355585-006"),
    "viob": ("violin with bar and marks", "cat", "box-min, box-median, box-max", "-"),
    "vioo": ("violin outline only", "cat", "box-min, box-max", "Krueger-066"),
    "boxen": ("letter-value plot", "cat", "box-q1/median/q3, lv-N-lower/upper", "vub-tr-soft-006"),
    "bean": ("two-sided bean plot", "cat", "\"Name,width\", bean-line", "Mohamed_Rakha-101"),
    "ridge": ("ridgeline", "hcat", "\"cat,height\"", "Maj-Petr-135"),
    "arrow": ("arrow chart", "hcat", "filled-arrow, x \"tail,head\"", "technology-031"),
    "heat": ("heat map of vector tiles + colour bar", "grid", "tile rows with value", "-"),
    "heatp": ("heat map as a picture + colour bar", "grid", "tile rows with value", "variability-ibm-002"),
    "rast": ("scatter rasterised", "xy", "no rows, picture warning", "va_Pietri-217, yang2010-003, rsif-006"),
    "radial": ("pie / radar / polar", "none", "radial output", "-"),
    "timeline": ("event timeline", "xy", "tick rows, decimal year", "CPP-11-06-004"),
    "dumbbell": ("dumbbell", "hcat", "two markers per category", "mpl-dumbbell"),
    # (R's plot(type = "h"): a thin upright line from 0 to each value at its
    # x - BehavioralNetworkScience-059, the user's PDFs of 2026-12-20)
    "spike": ("spikes (R's type h)", "xy", "bar rows at x", "BehavioralNetworkScience-059"),
    # (pages with no graph on them: the right answer is "No vector graphics
    # found", within the time and memory limits - the user's four PDFs of
    # 2026-12-28; n is the page's size, render_page.py)
    "pflow": ("page: a flow chart", "page", "nothing", "fmcad-2016-proceedings-023"),
    "pclip": ("page: clip art cut into slices", "page", "nothing", "-"),
    "pscan": ("page: a scanned table, its text outlined", "page", "nothing", "WorkFragDev-015"),
    "pfont": ("page: text in a font that names 65,536 codes", "page", "nothing", "-"),
}
PAGE_KINDS = ("pflow", "pclip", "pscan", "pfont")
MARKER_KINDS = ("sc", "lm", "eb", "dumbbell")
LINE_KINDS = ("ln", "lm", "step", "band", "area")
SERIES_KINDS = ("sc", "ln", "lm", "step", "gbar", "sbar", "area", "eb")
MULTI_SERIES_KINDS = ("gbar", "sbar", "area")
HATCH_KINDS = ("bar", "gbar", "sbar", "hbar")
ZERO_KINDS = ("sc", "ln", "lm", "bar", "hbar", "gbar")
BOX_KINDS = ("box", "nbox", "vio", "viob", "vioo", "boxen", "bean")
XY_NUMERIC_X = ("sc", "ln", "lm", "step", "eb", "area", "band", "rast")
NO_VALUE_SCALE = ("heat", "heatp", "rast", "radial", "ridge", "timeline")

# ---------------------------------------------------------------- factors
# (factor, family, values); the first value is the simplest
FACTORS: list[tuple[str, str, list[str]]] = [
    ("kind", "kind", list(KINDS)),
    ("n", "data", ["7", "3", "25", "1", "200", "5000"]),
    ("series", "data", ["1", "2", "3", "5", "8"]),
    ("values", "data", ["dec2", "int", "dec4", "signed", "tiny", "huge", "const", "zeros"]),
    ("special", "data", ["none", "nan", "dup", "onlim", "clip"]),
    ("names", "data", ["short", "long", "multi", "numeric", "nonascii", "range"]),
    ("scale", "ax", ["lin", "log", "date", "pct", "mult", "sci", "symlog"]),
    ("ticks", "ax", ["out", "in", "none", "minor", "data", "two-labels"]),
    ("axline", "ax", ["frame", "open", "gridonly", "none"]),
    ("angle", "ax", ["0", "25", "45", "60", "90"]),
    # (where a turned label hangs from its tick - SPEC 3.3, "rotated about
    # the middle or the end": auto is the route's own choice)
    ("anchor", "ax", ["auto", "middle", "end"]),
    ("font", "ax", ["8", "12", "6", "3"]),
    ("decimal", "ax", ["point", "comma"]),
    ("side", "ax", ["left", "right", "twin", "top"]),
    ("titles", "ax", ["under", "none", "shared"]),
    ("shape", "mk", ["circle", "square", "triangle", "diamond", "plus", "cross", "star"]),
    ("fill", "mk", ["filled", "open"]),
    ("hatch", "mk", ["none", "hatched"]),
    ("msize", "mk", ["4", "2", "8", "1"]),
    ("dash", "mk", ["solid", "dashed", "dotted", "dashdot"]),
    ("lw", "mk", ["1", "0.3", "3"]),
    ("colour", "mk", ["tab10", "default", "grey", "black", "dupes"]),
    ("err", "mk", ["caps", "nocaps", "asym"]),
    ("legend", "lg", ["none", "in-tr", "in-bl", "out-right", "above", "inline", "inline-tag", "shared"]),
    ("lgframe", "lg", ["boxed", "plain"]),
    ("lglabels", "lg", ["words", "numbers", "long"]),
    ("panel", "bg", ["white", "grey"]),
    ("grid", "bg", ["none", "major", "minor", "dotted"]),
    ("overlay", "bg", ["none", "shade", "annot", "title-in", "values", "title-left", "fit", "highlight", "title-above", "title-same"]),
    ("layout", "pn", ["single", "side2", "stack2", "grid2x2", "grid3x3", "inset", "grid2x6", "row-headings",
                      "facet-free"]),
    # (panels on their own scales, or on scales they share: SPEC 3.7, facet
    # grids of free or fixed scales - FSE21-010, 2510.06844v1-028)
    ("scales", "pn", ["free", "fixed"]),
    ("tx", "tx", ["text", "type42", "outlined", "notounicode"]),
    ("ctx", "pg", ["alone", "caption", "body", "twocol", "table", "two"]),
    ("rot", "pg", ["0", "90", "180", "270", "turned90", "turned270"]),
    ("pscale", "pg", ["1", "0.5", "2"]),
    ("pp", "pp", ["none", "pdftocairo", "qpdf", "objstm", "gs", "mutool"]),
    ("habit", "pp", ["none", "split-paths", "split-dashes", "fill-stroke", "outline-strokes", "round-coords",
                     "repeat-text", "glyph-tj", "no-tounicode", "marker-forms", "polygonise", "split-at-vertex",
                     "split-runs", "split-words"]),
]
FACTOR_NAMES = [f for f, _, _ in FACTORS]
FAMILY = {f: fam for f, fam, _ in FACTORS}
VALUES = {f: v for f, _, v in FACTORS}
DEFAULT = {f: v[0] for f, _, v in FACTORS}
# factors added after case ids were first made (2026-12-16): at their
# default they leave a case's id and dims codes as before
LATER_FACTORS = ("anchor", "scales", "hatch")
FAMILIES = ["kind", "data", "ax", "mk", "lg", "bg", "pn", "tx", "pg", "pp"]

# ------------------------------------------------------------------ routes
# route: (family, programs needed, python modules needed, R packages, kinds)
_BASIC = ["sc", "ln", "lm", "step", "bar", "hbar", "sbar", "gbar", "fbar", "hist",
          "area", "band", "eb"]
_MPL_KINDS = _BASIC + ["box", "nbox", "vio", "viob", "vioo", "arrow", "heat",
                       "heatp", "rast", "dumbbell", "spike"]
_SNS_KINDS = ["box", "nbox", "vio", "boxen", "heat", "sc", "ln", "bar", "gbar", "hist", "eb"]
_GG_KINDS = _BASIC + ["box", "nbox", "vio", "vioo", "heat", "heatp", "arrow", "dumbbell"]
_R_KINDS = _BASIC + ["box", "nbox", "heat", "heatp", "arrow", "dumbbell", "spike"]
_GNUPLOT_KINDS = ["sc", "ln", "lm", "step", "bar", "hbar", "sbar", "gbar", "hist", "eb", "heat"]
_PGF_KINDS = ["sc", "ln", "lm", "step", "bar", "hbar", "sbar", "gbar", "hist", "area",
              "eb", "box"]
_RL_KINDS = ["sc", "ln", "lm", "bar", "hbar", "sbar", "gbar"]
_OFFICE_KINDS = ["sc", "ln", "lm", "bar", "hbar", "sbar", "gbar", "area"]
_SVG_KINDS = ["sc", "ln", "lm", "bar", "hbar"]
_MP_KINDS = ["sc", "ln", "lm", "bar"]
_PLOTLY_KINDS = ["sc", "ln", "lm", "bar", "hbar", "sbar", "gbar", "hist", "eb", "box", "heat"]
_BOKEH_KINDS = ["sc", "ln", "lm", "step", "bar", "hbar", "sbar", "gbar", "eb"]
_OCTAVE_KINDS = ["sc", "ln", "lm", "step", "bar", "hbar", "sbar", "gbar", "hist", "area", "eb"]

ROUTES: dict[str, tuple[str, list[str], list[str], list[str], list[str]]] = {
    "matplotlib/pdf": ("matplotlib", [], ["matplotlib"], [], _MPL_KINDS),
    "matplotlib/pgf-pdflatex": ("matplotlib", ["pdflatex"], ["matplotlib"], [], _BASIC + ["box"]),
    "matplotlib/pgf-lualatex": ("matplotlib", ["lualatex"], ["matplotlib"], [], _BASIC + ["box"]),
    "matplotlib/pgf-xelatex": ("matplotlib", ["xelatex"], ["matplotlib"], [], _BASIC + ["box"]),
    "matplotlib/cairo": ("matplotlib", [], ["matplotlib", "cairocffi|cairo"], [], _MPL_KINDS),
    "matplotlib/svg-rsvg": ("matplotlib", ["rsvg-convert"], ["matplotlib"], [], _BASIC + ["box", "heat"]),
    "matplotlib/svg-inkscape": ("matplotlib", ["inkscape"], ["matplotlib"], [], _BASIC + ["box"]),
    "matplotlib/svg-wkhtmltopdf": ("matplotlib", ["wkhtmltopdf"], ["matplotlib"], [], _BASIC),
    "seaborn/pdf": ("seaborn", [], ["seaborn"], [], _SNS_KINDS),
    "ggplot2/cairo_pdf": ("ggplot2", ["Rscript"], [], ["ggplot2"], _GG_KINDS),
    "ggplot2/pdf": ("ggplot2", ["Rscript"], [], ["ggplot2"], _GG_KINDS),
    "ggplot2/svg": ("ggplot2", ["Rscript", "rsvg-convert"], [], ["ggplot2"], _BASIC + ["box", "heat"]),
    "base-r/pdf": ("base-r", ["Rscript"], [], [], _R_KINDS),
    "base-r/pdf-dingbats": ("base-r", ["Rscript"], [], [], ["sc", "lm", "eb", "dumbbell"]),
    "base-r/cairo_pdf": ("base-r", ["Rscript"], [], [], _R_KINDS),
    "base-r/postscript": ("base-r", ["Rscript", "gs"], [], [], _BASIC + ["box"]),
    "base-r/svg": ("base-r", ["Rscript", "rsvg-convert"], [], [], _BASIC + ["box"]),
    "gnuplot/pdfcairo": ("gnuplot", ["gnuplot"], [], [], _GNUPLOT_KINDS),
    "gnuplot/postscript": ("gnuplot", ["gnuplot", "gs"], [], [], _GNUPLOT_KINDS),
    "gnuplot/svg": ("gnuplot", ["gnuplot", "rsvg-convert"], [], [], _GNUPLOT_KINDS),
    "pgfplots/pdflatex": ("pgfplots", ["pdflatex"], [], [], _PGF_KINDS),
    "pgfplots/lualatex": ("pgfplots", ["lualatex"], [], [], _PGF_KINDS),
    "pgfplots/xelatex": ("pgfplots", ["xelatex"], [], [], _PGF_KINDS),
    "metapost/mps": ("metapost", ["mpost", "pdflatex"], [], [], _MP_KINDS),
    "reportlab/pdf": ("reportlab", [], ["reportlab"], [], _RL_KINDS),
    "excel/libreoffice": ("excel", ["soffice"], ["openpyxl"], [], _OFFICE_KINDS),
    "powerpoint/libreoffice": ("powerpoint", ["soffice"], ["pptx"], [], _OFFICE_KINDS),
    "raw-svg/rsvg": ("raw-svg", ["rsvg-convert"], [], [], _SVG_KINDS),
    "raw-svg/inkscape": ("raw-svg", ["inkscape"], [], [], _SVG_KINDS),
    "raw-svg/wkhtmltopdf": ("raw-svg", ["wkhtmltopdf"], [], [], _SVG_KINDS),
    "plotly/pdf": ("plotly", [], ["plotly", "kaleido"], [], _PLOTLY_KINDS),
    "bokeh/svg": ("bokeh", ["rsvg-convert"], ["bokeh", "selenium"], [], _BOKEH_KINDS),
    "octave/qt": ("octave", ["octave"], [], [], _OCTAVE_KINDS),
    "octave/gnuplot": ("octave", ["octave", "gnuplot"], [], [], _OCTAVE_KINDS),
    # (more of the tools Linux Mint 22 / Ubuntu 24.04 packages, 2026-12-15)
    "matplotlib/ps": ("matplotlib", ["gs"], ["matplotlib"], [], _MPL_KINDS),
    "ggplot2/svglite": ("ggplot2", ["Rscript", "rsvg-convert"], [], ["ggplot2", "svglite"], _BASIC + ["box", "heat"]),
    "ggplot2/tikz": ("ggplot2", ["Rscript", "pdflatex"], [], ["ggplot2", "tikzDevice"], _BASIC + ["box"]),
    "base-r/svglite": ("base-r", ["Rscript", "rsvg-convert"], [], ["svglite"], _BASIC + ["box"]),
    "base-r/tikz": ("base-r", ["Rscript", "pdflatex"], [], ["tikzDevice"], _BASIC + ["box"]),
    "lattice/pdf": ("lattice", ["Rscript"], [], ["lattice"], ["sc", "ln", "lm", "bar", "hbar", "box"]),
    "gnuplot/cairolatex": ("gnuplot", ["gnuplot", "pdflatex"], [], [], _GNUPLOT_KINDS),
    "octave/fltk": ("octave", ["octave", "xvfb-run"], [], [], _OCTAVE_KINDS),
    "asymptote/pdf": ("asymptote", ["asy"], [], [], ["sc", "ln", "lm", "bar", "hbar"]),
    "plotutils/ps": ("plotutils", ["graph", "gs"], [], [], ["sc", "ln", "lm"]),
    "plotutils/svg": ("plotutils", ["graph", "rsvg-convert"], [], [], ["sc", "ln", "lm"]),
    "grace/eps": ("grace", ["gracebat", "gs"], [], [], ["sc", "ln", "lm", "bar"]),
    "pyx/pdf": ("pyx", ["latex"], ["pyx"], [], ["sc", "ln", "lm", "bar", "hbar"]),
    "pstricks/dvips": ("pstricks", ["latex", "dvips", "gs"], [], [], ["sc", "ln", "lm"]),
    "veusz/pdf": ("veusz", ["veusz"], [], [], ["sc", "ln", "lm", "bar", "hbar"]),
    "grap/groff": ("grap", ["grap", "groff", "gs"], [], [], ["sc", "ln", "lm"]),
    "page/pdf": ("page", [], ["pikepdf"], [], list(PAGE_KINDS)),
    "pygal/svg": ("pygal", ["rsvg-convert"], ["pygal"], [], ["sc", "ln", "lm", "bar", "hbar"]),
}

# what the plain routes (one renderer each in render_tools.py, and lattice)
# cannot draw: no legend, ticks out, a frame, no grid or overlays
_PLAIN_CANNOT: dict[str, list[str]] = {
    "legend": ["in-tr", "in-bl", "out-right", "above", "inline"], "side": ["right", "twin", "top"],
    "scale": ["date", "pct", "mult", "sci"], "ticks": ["in", "none", "minor"], "axline": ["open", "gridonly"],
    "angle": ["25", "45", "60", "90"], "decimal": ["comma"], "grid": ["major", "minor", "dotted"], "panel": ["grey"],
    "overlay": ["shade", "annot", "title-in"], "dash": ["dashed", "dotted", "dashdot"],
    "special": ["onlim", "clip"], "names": ["multi", "nonascii"],
}
_NO_CROSSES = {"shape": ["plus", "cross", "star"]}

# values a route family, or one route, cannot draw (the renderer would only fake them)
ROUTE_CANNOT: dict[str, dict[str, list[str]]] = {
    "matplotlib": {},
    "seaborn": {"legend": ["inline"]},
    "ggplot2": {"legend": ["inline"], "ticks": ["minor"], "side": ["top"], "layout": ["inset"]},
    "base-r": {"panel": ["grey"]},
    "gnuplot": {"legend": ["inline", "out-right", "above"], "overlay": ["title-in"]},
    "pgfplots": {"legend": ["inline"], "side": ["twin"]},
    "metapost": {"legend": ["inline", "out-right", "above", "in-bl"], "side": ["twin", "top", "right"],
                 "scale": ["date", "pct", "sci"], "grid": ["minor"], "panel": ["grey"], "axline": ["open", "gridonly"],
                 "ticks": ["none", "minor"], "decimal": ["comma"], "overlay": ["shade", "annot", "title-in"],
                 "values": ["signed"]},
    "reportlab": {"legend": ["inline", "above"], "side": ["twin", "top", "right"], "shape": ["plus", "cross"],
                  "scale": ["date"], "ticks": ["minor"]},
    "excel": {"legend": ["inline"], "side": ["top", "twin", "right"], "decimal": ["comma"], "panel": ["grey"],
              "angle": ["25", "45", "60", "90"], "font": ["3", "6", "12"], "grid": ["minor", "dotted"],
              "overlay": ["shade", "annot", "title-in"], "axline": ["open", "gridonly"], "scale": ["date"],
              "lgframe": ["plain"]},
    "powerpoint": {"legend": ["inline"], "side": ["top", "twin", "right"], "decimal": ["comma"], "panel": ["grey"],
                   "angle": ["25", "45", "60", "90"], "grid": ["minor", "dotted"], "overlay": ["shade", "annot", "title-in"],
                   "axline": ["open", "gridonly"], "scale": ["date"], "lgframe": ["plain"]},
    "raw-svg": {"legend": ["inline"], "side": ["twin", "top", "right"], "scale": ["date", "mult"],
                "grid": ["minor"]},
    "plotly": {"legend": ["inline"], "ticks": ["minor"]},
    "bokeh": {"legend": ["inline"], "side": ["top"]},
    "octave": {"legend": ["inline"], "side": ["twin", "top"], "scale": ["date"]},
    "lattice": _PLAIN_CANNOT,
    "asymptote": {**_PLAIN_CANNOT, **_NO_CROSSES},
    "plotutils": {**_PLAIN_CANNOT, **_NO_CROSSES, "series": ["8"]},
    "grace": {**_PLAIN_CANNOT, **_NO_CROSSES},
    "pyx": {**_PLAIN_CANNOT, **_NO_CROSSES},
    "pstricks": {**_PLAIN_CANNOT, **_NO_CROSSES, "scale": _PLAIN_CANNOT["scale"] + ["log"]},
    "veusz": {**_PLAIN_CANNOT, **_NO_CROSSES},
    "grap": {**_PLAIN_CANNOT, "shape": ["square", "triangle", "diamond", "plus", "cross", "star"],
             "series": ["2", "3", "5", "8"]},
    "pygal": {**_PLAIN_CANNOT, "shape": ["square", "triangle", "diamond", "plus", "cross", "star"],
              "fill": ["open"]},
    # (by route: LaTeX sets these routes' text - no "%" scale, no letters
    # outside its fonts)
    "gnuplot/cairolatex": {"scale": ["pct"], "names": ["nonascii"], "font": ["3"]},   # (no size3.clo)
    # (matplotlib's cairo backend draws rasterized artists as shapes: no
    # picture, the points readable - bundle of 2026-12-15, seed 3, 145c23edbe5d)
    "matplotlib/cairo": {"kind": ["rast"]},
    "ggplot2/tikz": {"names": ["nonascii"]},
    "base-r/tikz": {"names": ["nonascii"]},
    # (R's pdf() and postscript() devices set their fonts in Latin-1: Greek
    # letters and ligatures drawn as dots, "..-shift", "...eld" - bundle of
    # 2026-12-17, seed 16, 8a0d83b6cc36; cairo_pdf draws them)
    "base-r/pdf": {"names": ["nonascii"]},
    "base-r/pdf-dingbats": {"names": ["nonascii"]},
    "base-r/postscript": {"names": ["nonascii"]},
    "ggplot2/pdf": {"names": ["nonascii"]},
}
# route families whose renderers set where a turned label hangs (anchor):
# matplotlib centres a turned label's box under its tick or hangs it by its
# end.  pgfplots was left out: anchor=north turns a label about the middle
# of its top, so half of a long name runs up into the plot, a drawing no
# PDF of the corpus has; its own (auto) is the end.
ANCHOR_FAMILIES = ("matplotlib", "seaborn")

# values added 2026-12-20 (the user's PDFs of that day: pdf-stress
# suggestions, section 3 item 2), drawn by these route families only:
# axline=none, labels with no axis line and no ticks (2305.04309v2-013,
# -015); ticks=data, a tick at every data x and labels at three of them
# rounded, as R's axis(at = ...) (BehavioralNetworkScience-059);
# overlay=values, each value printed in or on its bar, segment or cell
# (2310.10887-017, 2401.16228v1-005, 3650212.3652114-010, 2607.04614v1-022)
VALUE_FAMILIES: dict[tuple[str, str], tuple[str, ...]] = {
    ("axline", "none"): ("matplotlib", "seaborn", "ggplot2", "base-r"),
    ("ticks", "data"): ("matplotlib", "seaborn", "ggplot2", "base-r"),
    ("overlay", "values"): ("matplotlib", "seaborn", "ggplot2", "base-r"),
    # (item 4: panel layouts - grid2x6, two rows of six small multiples
    # (cellBiologyByTheNumbersJuly2015-255); row-headings, two rows of
    # three titled panels under a heading each (interaction-structure-
    # constrains-emergence-conventions-004); facet-free, ggplot2's
    # facet_grid(space = "free") of panels of different widths
    # (phd-thesis-053); overlay title-left, each panel titled flush left
    # over it, matplotlib's loc = "left" (2304.10304v3-007))
    ("layout", "grid2x6"): ("matplotlib", "seaborn", "ggplot2", "base-r"),
    ("layout", "row-headings"): ("matplotlib", "seaborn"),
    ("layout", "facet-free"): ("ggplot2",),
    ("overlay", "title-left"): ("matplotlib", "seaborn", "ggplot2", "base-r"),
    # (item 5: legend inline-tag, a word beside each line partway along
    # (roache_fundamentals_2009-266); legend shared, one legend for a grid
    # of panels (cellBiologyByTheNumbersJuly2015-255); colour dupes, the
    # first colour again for the third series of stacked bars, told apart
    # by stack order (WRL-98-9-098); overlay fit, a fitted curve in the
    # bars' colour over a histogram, and highlight, two bars in another
    # colour (diss_finalfinal-101))
    ("legend", "inline-tag"): ("matplotlib", "base-r"),
    ("legend", "shared"): ("matplotlib", "seaborn"),
    ("colour", "dupes"): ("matplotlib", "seaborn", "ggplot2", "base-r"),
    ("overlay", "fit"): ("matplotlib", "ggplot2", "base-r"),
    ("overlay", "highlight"): ("matplotlib", "base-r"),
    # (the PDFs of 24-26 December 2026: a title centred over each panel;
    # one x and one y description for the whole grid, matplotlib's supxlabel
    # and supylabel (opeq-012, 770400a167-006); bars filled with a pattern
    # (Teaching-disciplined-softdev-012))
    ("overlay", "title-above"): ("matplotlib", "seaborn", "base-r"),
    ("titles", "shared"): ("matplotlib", "seaborn"),
    ("hatch", "hatched"): ("matplotlib",),
    # (pdf-stress's own findings, seed 24: a scale from 0 up, linear to 1
    # and in powers of ten beyond; a log axis that labels two powers of ten
    # and shows by its minor ticks alone that it is one; one title on every
    # panel, naming none)
    ("scale", "symlog"): ("matplotlib",),
    ("ticks", "two-labels"): ("matplotlib", "seaborn", "base-r"),
    ("overlay", "title-same"): ("matplotlib", "seaborn", "base-r"),
}
DATA_TICK_KINDS = ("sc", "ln", "lm", "step", "eb", "spike")
SYMLOG_KINDS = ("sc", "ln", "lm", "bar")
VALUE_KINDS = ("bar", "hbar", "gbar", "sbar", "heat", "heatp")

# route families that draw panels on shared scales (scales=fixed):
# ggplot2's facet_wrap(scales = "fixed"), matplotlib's sharex and sharey
SCALES_FAMILIES = ("ggplot2", "matplotlib", "seaborn")

# layouts a route family cannot draw
ROUTE_LAYOUTS: dict[str, list[str]] = {
    "metapost": ["single"], "reportlab": ["single", "side2"], "excel": ["single"],
    "powerpoint": ["single"], "raw-svg": ["single"], "bokeh": ["single"],
    "lattice": ["single"], "asymptote": ["single"], "plotutils": ["single"], "grace": ["single"],
    "page": ["single"], "pyx": ["single"], "pstricks": ["single"], "veusz": ["single"], "grap": ["single"], "pygal": ["single"],
}

# factor values needing a program (any one of the alternatives)
VALUE_NEEDS: dict[tuple[str, str], list[str]] = {
    ("tx", "outlined"): ["gs", "pdftocairo+rsvg-convert"],
    ("ctx", "caption"): ["pdflatex"], ("ctx", "body"): ["pdflatex"],
    ("ctx", "twocol"): ["pdflatex"], ("ctx", "table"): ["pdflatex"], ("ctx", "two"): ["pdflatex"],
    ("pp", "pdftocairo"): ["pdftocairo"], ("pp", "qpdf"): ["qpdf"], ("pp", "gs"): ["gs"],
    ("pp", "mutool"): ["mutool"],
}


def relevant(kind: str, factor: str, series: str = "1") -> bool:
    """Does FACTOR change what a case of KIND draws?  Irrelevant factors are
    kept at their default value and their pairs are not counted covered."""
    lay = KINDS[kind][1]
    if lay == "page":
        return factor in ("kind", "n", "rot", "pscale", "pp")
    if factor in ("kind", "n", "values", "ticks", "axline", "font", "titles", "colour",
                  "panel", "grid", "overlay", "layout", "tx", "ctx", "rot", "pscale", "pp", "habit"):
        return True
    if factor == "series":
        return kind in SERIES_KINDS
    if factor == "special":
        return kind in ("sc", "ln", "lm", "eb", "bar", "box", "nbox")
    if factor == "names":
        return lay in ("cat", "hcat", "grid")
    if factor == "scale":
        return kind not in NO_VALUE_SCALE
    if factor == "angle":
        return True
    if factor == "decimal":
        return kind not in ("heat", "heatp", "rast")
    if factor == "side":
        return lay in ("xy", "cat") and kind not in ("rast", "hist", "spike")
    if factor in ("shape", "fill", "msize"):
        return kind in MARKER_KINDS
    if factor == "hatch":
        return kind in HATCH_KINDS
    if factor in ("dash", "lw"):
        return kind in LINE_KINDS
    if factor == "err":
        return kind == "eb"
    if factor == "legend":
        return kind in SERIES_KINDS
    if factor in ("lgframe", "lglabels"):
        return kind in SERIES_KINDS
    return True


def conflict(a: dict[str, str]) -> str | None:
    """The reason the (partial) assignment A cannot be drawn, else None."""
    def g(f: str) -> str | None:
        return a.get(f)
    kind, route = g("kind"), g("route")
    if route and kind and kind not in ROUTES[route][4]:
        return f"route {route} does not draw {kind}"
    if route:
        fam = ROUTES[route][0]
        for who in (fam, route):
            for f, bad in ROUTE_CANNOT.get(who, {}).items():
                if g(f) in bad:
                    return f"{who} cannot draw {f}={g(f)}"
        for (f, v), fams in VALUE_FAMILIES.items():
            if g(f) == v and fam not in fams:
                return f"{fam} cannot draw {f}={v}"
        lays = ROUTE_LAYOUTS.get(fam)
        if lays and g("layout") and g("layout") not in lays:
            return f"{fam} draws one plot a page"
        # (what comes out on the page is something else: seed 25)
        if g("names") == "nonascii" and route in ("gnuplot/postscript", "reportlab/pdf"):
            return f"{route}'s fonts lack letters of these names"           # 159dc3734a3f, 4c9512e8e5a2
        if g("special") == "nan" and fam == "pstricks" and kind in ("ln", "lm"):
            return "pstricks draws a missing value as a point at the origin"  # 51d9253090ed
        if g("scale") == "log" and fam == "octave" and kind == "hbar":
            return "Octave draws no lying bars on a log scale"              # 9286f24d1e4c
        if g("tx") == "type42" and fam not in ("matplotlib", "seaborn"):
            return "Type 42 fonts are a matplotlib setting"
        if g("tx") == "type42" and route and "/pgf" in route:
            return "pgf sets its own fonts"
    if g("scales") == "fixed":
        if g("layout") == "facet-free":
            return "free-width facets have free scales"
        if g("layout") in ("single", "inset"):
            return "shared scales for panels side by side only"
        if route and ROUTES[route][0] not in SCALES_FAMILIES:
            return f"{ROUTES[route][0]} draws no panels on shared scales"
        if g("names") == "numeric":
            return "shared category scales need one set of names (numeric names start anywhere)"
        if kind and KINDS[kind][1] in ("grid", "none"):
            return "shared scales for panels of x and y axes"
    n, series = g("n"), g("series")
    if kind and n:
        cats = KINDS[kind][1] in ("cat", "hcat", "grid")
        if n == "5000" and kind not in ("sc", "ln", "rast", *PAGE_KINDS):
            return "5000 points only for scatter and line plots"
        # (one black mass: seed 21's 752f73689521, eight dashed lines)
        if n == "5000" and kind == "ln" and series in ("5", "8"):
            return "5000 points a line for few lines only"
        if n == "200" and (cats or kind in ("area",)):
            return "200 categories is no test"
        if n == "25" and kind in BOX_KINDS + ("ridge",):
            return "25 boxes is no test"
        if n == "1" and kind in PAGE_KINDS:
            return "a page of one thing is no test"
        if n == "1" and kind not in ("sc", "bar", "hbar", "box", "nbox", "vio", "vioo", "boxen",
                                      "gbar", "sbar"):
            return "one point only for scatter, bars and boxes"
    if kind and series and kind in MULTI_SERIES_KINDS and series == "1":
        return f"{kind} needs two series or more"
    if g("side") == "twin" and series == "1":
        return "twin scales need two series"
    if g("side") in ("twin", "top") and kind and kind not in ("sc", "ln", "lm"):
        return "twin and top scales for scatter and line plots"
    if g("lglabels") == "numbers" and series in ("1", "2"):
        return "number legend names need three series"
    if g("legend") in ("inline", "inline-tag") and kind and kind not in ("ln", "lm"):
        return "end labels name lines"
    if g("legend") == "shared" and g("layout") in ("single", "inset", "row-headings"):
        return "one legend shared by panels"
    if g("colour") == "dupes" and (kind and kind != "sbar" or series in ("1", "2")):
        return "a colour drawn twice: stacked bars of three series or more"
    if g("overlay") in ("fit", "highlight") and kind and kind not in ("hist",) + (("bar",) if g("overlay") == "highlight" else ()):
        return "a fitted curve or highlighted bars over a histogram"
    scale, values = g("scale"), g("values")
    if values == "zeros" and (scale in ("log", "pct") or kind and kind not in ZERO_KINDS):
        return "values of 0 on a linear scale, for points, lines and bars"
    if g("titles") == "shared" and g("layout") in ("single", "inset", "row-headings"):
        return "one description shared by panels"
    if scale == "symlog":
        if kind and kind not in SYMLOG_KINDS:
            return "a symlog scale for points, lines and bars"
        if values not in (None, "dec2") or g("decimal") == "comma" or g("side") == "twin" or g("special") in ("onlim", "clip"):
            return "a symlog scale has its own values and labels"
    if g("ticks") == "two-labels" and (scale not in (None, "log") or values == "const" or g("special") in ("onlim", "clip") or
                                       g("side") == "twin" or g("scales") == "fixed" or g("axline") in ("gridonly", "none")):
        return "two labels and minor ticks along a log axis of its own"
    if scale == "date" and kind and kind not in ("sc", "ln", "lm", "step", "eb"):
        return "dates along x need a numeric x"
    if scale == "log" and kind in ("sbar", "fbar", "area", "hist", "band", "spike"):
        return f"{kind} on a log scale"
    if scale == "log" and values in ("signed",):
        return "log scale of signed values"
    if scale == "pct" and values in ("signed", "tiny", "huge"):
        return f"percent of {values} values"
    if scale == "date" and values in ("tiny", "huge"):
        return "dates are x; values are y"
    if g("decimal") == "comma" and scale == "date":
        return "decimal comma on a date axis"
    lay = g("layout")
    if lay == "inset" and kind and KINDS[kind][1] != "xy":
        return "insets in xy plots"
    if lay in ("grid3x3", "grid2x2") and n in ("200", "5000"):
        return "many points in many panels"
    # (onlim for box plots: the y scale ending at the lowest whisker -
    # 2305.04309v2-015's whiskers reaching the axis)
    if g("special") in ("nan", "dup", "clip") and kind in ("box", "nbox"):
        return "special values for markers, lines and bars"
    if g("special") == "onlim" and kind in ("box", "nbox"):
        pass
    elif g("special") in ("dup", "onlim", "clip") and kind and kind not in ("sc", "lm", "eb", "ln"):
        return "special values for markers and lines"
    if g("special") == "nan" and kind == "bar" and n == "1":
        return "a missing value of one bar"
    if g("overlay") == "shade" and kind and KINDS[kind][1] != "xy":
        return "shaded periods along a numeric x"
    if g("angle") in ("25", "45", "60", "90") and kind and KINDS[kind][1] == "hcat":
        return "turned labels on a value axis only (the names are along y)"
    if g("ticks") == "data":
        if kind and kind not in DATA_TICK_KINDS:
            return "ticks at the data values along a numeric x"
        if g("scale") == "date" or g("side") in ("top", "twin") or n in ("200", "5000"):
            return "ticks at the data values: a plain x axis of few points"
    if g("overlay") == "values" and kind and kind not in VALUE_KINDS:
        return "values printed on bars and cells"
    # (nobody can read them: seed 21's a4614f1292a6, 75 values a panel over
    # each other and the names)
    if g("overlay") == "values" and n == "25" and kind in ("sbar", "gbar"):
        return "values printed over each other"
    # (matplotlib's layout leaves the panels 8 pt wide: seed 21's 6156aa5e7782)
    if g("lglabels") == "long" and (g("legend") or "").startswith("in-") and lay in ("grid3x3", "grid2x6"):
        return "a legend wider than its panels"
    if lay == "facet-free" and kind and KINDS[kind][1] != "cat":
        return "free-width facets of categories along x"
    if lay in ("grid2x6", "row-headings", "facet-free") and n in ("200", "5000", "25"):
        return "many points in many panels"
    if g("overlay") == "title-left" and route and ROUTES[route][0] == "ggplot2" and lay not in (None, "single"):
        return "ggplot2 titles a plot, not each panel"
    if g("anchor") not in (None, "auto"):
        if g("angle") in (None, "0"):
            return "an anchor for turned labels only"
        if route and ROUTES[route][0] not in ANCHOR_FAMILIES:
            return f"{ROUTES[route][0]} sets no anchor for its turned labels"
    return None


# --------------------------------------------------------------- discovery
def _have_prog(p: str) -> bool:
    return all(shutil.which(x) is not None for x in p.split("+"))


def _have_mod(m: str) -> bool:
    for alt in m.split("|"):
        try:
            if importlib.util.find_spec(alt) is not None:
                return True
        except (ImportError, ValueError):
            pass
    return False


def _have_rpkgs(pkgs: list[str], cache: dict[str, bool]) -> bool:
    if not pkgs:
        return True
    if not shutil.which("Rscript"):
        return False
    for p in pkgs:
        if p not in cache:
            try:
                r = subprocess.run(["Rscript", "-e", f"quit(status=!requireNamespace('{p}', quietly=TRUE))"],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60, check=False)
                cache[p] = r.returncode == 0
            except (OSError, subprocess.TimeoutExpired):
                cache[p] = False
        if not cache[p]:
            return False
    return True


def discover(cache_file: str | None = None) -> dict[str, object]:
    """Which routes and which factor values this machine can draw."""
    if cache_file and os.path.exists(cache_file):
        with open(cache_file) as fh:
            cached: dict[str, object] = json.load(fh)
        return cached
    rcache: dict[str, bool] = {}
    routes: dict[str, str] = {}
    for r, (_fam, progs, mods, rpk, _k) in ROUTES.items():
        miss = [p for p in progs if not _have_prog(p)] + [m for m in mods if not _have_mod(m)]
        if not miss and not _have_rpkgs(rpk, rcache):
            miss = ["R package " + ",".join(rpk)]
        routes[r] = "" if not miss else "missing " + ", ".join(miss)
    values: dict[str, str] = {}
    for (f, v), alts in VALUE_NEEDS.items():
        values[f"{f}={v}"] = "" if any(_have_prog(a) for a in alts) else "missing " + " or ".join(alts)
    out: dict[str, object] = {"routes": routes, "values": values}
    if cache_file:
        with open(cache_file, "w") as fh:
            json.dump(out, fh, indent=1, sort_keys=True)
    return out


def available_routes(disc: dict[str, object]) -> list[str]:
    routes = disc["routes"]
    assert isinstance(routes, dict)
    return [r for r in ROUTES if routes.get(r) == ""]


def value_available(disc: dict[str, object], f: str, v: str) -> bool:
    vals = disc["values"]
    assert isinstance(vals, dict)
    return bool(vals.get(f"{f}={v}", "") == "")


def family_codes(a: dict[str, str]) -> dict[str, str]:
    """The dims of case.json: one code a family, e.g. ax 'lin-out-frame-0-8pt'."""
    out: dict[str, str] = {}
    for fam in FAMILIES:
        parts = [a[f] for f, ff, _ in FACTORS if ff == fam
                 and not (f in LATER_FACTORS and a.get(f, DEFAULT[f]) == DEFAULT[f])]
        if fam == "kind":
            out[fam] = a["kind"]
        else:
            out[fam] = "-".join(parts)
    return out
