"""
pdfgraph2csv.py - extract the data coordinates of marker symbols (circles,
squares, triangles, diamonds, crosses, ...) drawn as vector graphics in the
plots of a PDF file.

How it works
------------
1.  The PDF is opened with pikepdf (qpdf), which repairs damaged files,
    decrypts them and decodes their streams, and is then interpreted with
    pdfminer.six (with tokenizer.py reading the content streams): its
    content-stream interpreter (extended here to record paths, colours,
    clipping, opacity and glyph-by-glyph text) tracks the
    current transformation matrix, the graphics-state stack, the text state
    and Form XObjects (which is how LaTeX embeds plots made by R,
    matplotlib, etc.).  All geometry is therefore converted to page
    coordinates.  Glyph names are read with the Adobe Glyph List from
    fontTools, and dates and month names with python-dateutil.
2.  Axes are found from their tick marks: groups of short, parallel,
    identical-length line segments, one end of which touches a long axis
    line (which may also be an edge of a stroked rectangle).  Ticks of
    identical shape that touch different axis lines are split into separate
    axes, so any number of graphs may be drawn in one stream.
3.  Each tick is paired with the closest numeric text label beyond the
    tick or, for inward-pointing ticks (Excel), on the other side of the
    axis line.  Text is positioned glyph by glyph, so several labels
    written in one text instruction with wide character spacing are
    separated; a least-squares fit of label value against tick position
    gives the mapping from page coordinates to data values.  An
    axis is logarithmic when the labels fit log10(value) much better than
    value (e.g. 0.01 0.02 0.05 0.1 ...) or are successive powers of ten
    (labels such as "10^3" are understood, including a superscript
    exponent drawn as separate text).  When major and minor ticks on one
    axis line both match the labels, the major (longer) ticks are used.
    Plots without tick marks are handled too: grid lines that start on the
    axis line then stand in for the ticks.  Some PDF writers convert all
    strokes and text to filled outlines: thin filled shapes then act as
    lines, and tick labels drawn as glyph outlines are read by comparing
    each glyph with built-in digit templates (any of the four reading
    directions).  Standard-14 fonts used without
    width tables (e.g. Times-Roman) are measured with the Adobe metrics.
4.  An x axis and a y axis whose lines meet at a corner form a graph.
    A graph turned by 90 degrees (y axis across the top or bottom of the
    page, x axis down the side) is recognised from its tick labels, which
    then read vertically on both axes, and from its title in the turned
    frame; its data x values are then read from the axis running down the
    page and its y values from the axis running across (--rotation adds
    the detected angle as a column).
    Graphs with points are numbered 1, 2, 3 ... on each page (top to
    bottom, left to right); one with no points takes no
    number (its -meta record has none).  The title centred above a graph (or, failing that, a
    sub-caption below it such as "(a). ..." or "Fig. 2 ...") is found too: it
    helps to recognise turned graphs, and --debug shows it, but it is not
    part of the output.
5.  Marker symbols are recognised in two forms:
      * vector paths: small closed shapes - filled or outlined circles made
        of Bezier curves (4, 8 or more segments; also when the marker is a
        Form XObject such as matplotlib's /M0 drawn at each point with Do),
        squares, triangles, polygons, and diamonds drawn as four lines,
        with or without an explicit close-path - and short
        crossing strokes (+, x, asterisk).  Compact shapes only: dashes of
        a dashed line, letters and the outline rings of converted strokes
        are not markers;
      * font glyphs: the ZapfDingbats marker characters, e.g. the black
        circle "l" (a71) used by R's pdf() device and the cross ";" (a27).
        The text render mode (Tr) tells filled (0, 2) from open (1) markers.
    Strokes of plus/cross symbols are matched globally by their common
    midpoint, so they may be drawn in any order (e.g. all vertical bars
    first, then all horizontal bars).
    Legend keys (a marker with a label just to its right) give every point
    with the same marker and colour a series name; within one graph points
    may use any mix of symbols.
    A marker drawn as a fill immediately followed by a stroke of the same
    outline (Excel) counts once, and so does a marker outline that a
    converter wrote twice in a row (Acrobat Distiller): when nearly all runs
    of identical outlines on a page have even length, a run of L outlines
    is L/2 data points.  The centre of each symbol is mapped
    through the axes of the graph it is in.  Every symbol is reported,
    duplicates included, graph by graph in increasing order of x (a
    category axis: its categories in axis order).  Multi-page files are
    handled page by page; graphs are numbered from 1 on each page.

Background grids
----------------
  Plots without tick marks or axis lines (seaborn darkgrid, ggplot2):
  white grid lines across a light background, or the white gaps between
  light blocks tiling the plot area, give the tick positions, and the
  background's edges the axis lines.

Speed
-----
  Pages can hold hundreds of thousands of markers.  Every comparison of
  shapes with shapes goes through a spatial index (grids, size-class grids
  for shapes of very different sizes, sorted lists), stacks of identical
  shapes are compared once, and results that several steps need are worked
  out once per subpath, clipping box or page (docs/DESIGN.md, "Speed").

Two scales
----------
  A graph with a y scale on both sides (or an x scale at the bottom and the
  top) is one graph with a second scale; each series is read against the
  one its legend label ("right axis"), the axis titles or the colour of an
  axis's labels points to, and the rows get an `axis` column (left/right).

Error bars (--errbars)
----------------------
  Straight, nearly vertical or horizontal strokes on a marker's centre line
  that reach beyond it are its error bars: one segment (matplotlib) or two
  halves meeting at the marker (Excel, whose rounding tilts them slightly).
  Their ends, mapped through the axes, give x_low, x_high, y_low, y_high.
  Grid lines, axes, ticks outside the plot and the strokes of '+' markers
  are not bars; where points share an x, each bar goes to the marker its
  pieces meet at, else to the one nearest its middle.
  The vertices of lines without markers get vertical bars only when the
  bar is capped: a vertical stroke through the vertex with a short
  horizontal stroke centred on each end (a drop line or a step is not).

Special axes and graphs
-----------------------
  * Category (nominal) axes: words at the ticks, or midway between ticks as
    Excel draws them; a point gets the label of the nearest category (names
    drawn as unreadable outlines are numbered #1, #2, ...).  Month names
    count 0..11; with year numbers beneath them x = year + month/12.  '95
    style labels are years (century fixed per axis).  "x10^n" written at the
    end of an axis scales it.
  * Broken axes: when the labels form two linear runs with the same scale
    and a jump in value, and a wiggle line crosses the axis between them,
    the axis is mapped piecewise (cut at the wiggle), so points on both sides
    are reported.  A single label beyond the break continues the scale.
    Labels that were painted over (a white box with new text on top) are
    ignored in favour of the visible ones.
  * Shared axes: stacked graphs with the x labels under the lowest one only
    (side-by-side graphs: the y labels left of the first) use that axis
    when their own axis line has ticks at the same places (or, without
    ticks, spans the same stretch).
  * Lattice / small-multiple panels sharing long frame lines, inset graphs
    (assigned by drawing order), bar charts and histograms (one point per
    bar top), stem plots (one point per stem, at its free end), box plots
    (five points per box: whisker ends, quartiles, median; outliers as
    markers) and line charts without markers (one point per vertex).
  * All detected markers are reported, also those whose values lie beyond
    the axis ranges (often clipped out of view by the plot); a marker
    belongs to the graph it was clipped to.  Markers flattened into clipped
    fragments are rebuilt from their arcs.
  * Encrypted files (RC4, AES-128, AES-256) open with an empty or given
    (--password) user password; corrupt streams are skipped with a warning.

Usage
-----
    python3 pdfgraph2csv.py plot.pdf                # plot_PAGE_GRAPH.csv, a file per graph
    python3 pdfgraph2csv.py plot.pdf -o points.csv  # every graph's CSV in one file
    python3 pdfgraph2csv.py plot.pdf --inside-only  # drop legend keys etc.
    python3 pdfgraph2csv.py plot.pdf --internal     # add page x/y columns
    python3 pdfgraph2csv.py plot.pdf --debug        # axis info on stderr

Output columns: page,graph,symbol,series,legend_key,
                x_coord,y_coord,color,color_hex

Package layout (in pipeline order)
----------------------------------
    document                                opening the file (pikepdf -> pdfminer.six)
    fonts, interpreter                      executing a page's drawing operators
    parts                                   the catalogue of graph parts, built once per page:
                                            rectangles, heat map tiles, light blocks, frames
    normalise                               the normalisation stage: the drawing rewritten into
                                            one form (text as seen, discs, outlined text, words)
    occlusion, text, outlined_text          the page's text, as it is seen
    axes (package), labels, scales          tick marks, tick labels, labels into a map; axes/:
                                            __init__ (the interface: find_axes, the ways run
                                            in order), segments, ticks, labelled, categories,
                                            panels, logs, checks, build (shared)
    graphs (package), titles, nongraphs     plot boxes, panels, insets, titles; tables
                                            and text pages that are no graphs; graphs/:
                                            __init__ (the steps of building graphs, run in
                                            order), pairing, sharing, twins, panels, lookup
                                            (graphs once built), common
    symbols, fragments, image_marks         markers, rebuilt markers, markers drawn as images
    filters (package)                       shapes that are no markers: drawn (from the shapes
                                            alone), placed (by where they sit)
    charts (package)                        charts without markers: bars, lines, stems, boxes
                                            and violins, stacked areas
    datalabels                              text printed beside points
    errbars, twin                           error bars, graphs with two scales
    legend                                  legend keys and series names
    rows, meta, tools, styles               output rows, -meta records, drawing tool
    pipeline, cli                           putting it together; command line
    rules                                   the symbol filter chain as named rules, traced
    page, model                             the page model (facts shared by steps, passed
                                            as `page`); the keys of each kind of record
    geometry, spatial, colours, context     shared helpers: geometry, spatial indexes
                                            (page.index), colour names, settings
    thresholds                              the constants as data: catalogue, PDFPOINTS_SET,
                                            docs/THRESHOLDS.md
"""

import os as _os

if _os.environ.get("PDFPOINTS_TYPEGUARD"):
    # (a developer tool, requirements-dev.txt: every annotated function of
    # the package checks its arguments and what it returns as it runs - the
    # modules imported from here on are instrumented by typeguard)
    try:
        import typeguard as _typeguard
        from typeguard import install_import_hook as _install_import_hook
    except ImportError:
        raise SystemExit("PDFPOINTS_TYPEGUARD is set but typeguard is not installed "
                         "(pip install -r requirements-dev.txt)") from None
    # (every failure is also noted, and printed when the process ends: the
    # reader catches what a malformed operator raises and goes on, so a
    # failure there was seen only with --debug - typeguard found a colour
    # space annotated too narrowly that way, 2026-12-14)
    _tg_failures: dict[str, int] = {}

    def _tg_fail(exc: Exception, memo: object) -> None:
        msg = str(exc).splitlines()[0][:300]
        _tg_failures[msg] = _tg_failures.get(msg, 0) + 1
        raise exc

    def _tg_report() -> None:
        import sys as _sys
        for msg, n in _tg_failures.items():
            print(f"TypeCheckError ({n} time(s)): {msg}", file=_sys.stderr)

    import atexit as _atexit
    _atexit.register(_tg_report)
    _typeguard.config.typecheck_fail_callback = _tg_fail
    _install_import_hook("pdfpoints")

if _os.environ.get("PDFPOINTS_MARGINS"):
    # (a developer tool: every comparison with a threshold records how far
    # the threshold could move before it comes out the other way - the
    # modules imported from here on are rewritten: devtools/margins.py)
    from .devtools.margins import install as _margins_install
    _margins_install(_os.environ["PDFPOINTS_MARGINS"])

if _os.environ.get("PDFPOINTS_CALLS") or _os.environ.get("PDFPOINTS_WATCH") or _os.environ.get("PDFPOINTS_BREAK"):
    # (a developer tool: which functions ran and what they returned -
    # devtools/calls.py; the case index of tests/run_tests.sh --index, and
    # calls watched or stopped at by name)
    from .devtools.calls import install as _calls_install
    _calls_install()

if _os.environ.get("PDFPOINTS_RULE_MATCHES") or _os.environ.get("PDFPOINTS_RULES_OFF"):
    # (a developer tool: how often each rule matches, or what is read
    # without it - devtools/rule_matches.py, tests/rule_counts.sh)
    from .devtools.rule_matches import install as _rules_install
    _rules_install()

from .pipeline import extract

if _os.environ.get("PDFPOINTS_ROLES"):
    # (a developer tool: the role each step gives each drawn item, written
    # as each page ends - devtools/roles.py watches the pages as an observer,
    # observe.py, and the steps know nothing of it)
    from .devtools import roles as _roles  # noqa: F401

if _os.environ.get("PDFPOINTS_TRACE") or _os.environ.get("PDFPOINTS_PROVENANCE"):
    # (a developer tool: why each point is there or not - devtools/
    # provenance.py watches every rule and step as an observer)
    from .devtools import provenance as _provenance  # noqa: F401

if _os.environ.get("PDFPOINTS_MARGINS"):
    from .devtools.margins import attach as _margins_attach
    _margins_attach()

if _os.environ.get("PDFPOINTS_RULE_MATCHES"):
    from .devtools.rule_matches import attach as _rules_attach
    _rules_attach()

__all__ = ["extract"]
