# redraw: a graph drawn again from what pdfgraph2csv read

`redraw.py` takes the output of pdfgraph2csv and writes a PDF of the graphs,
each at its place on a page of the original's size.  A graph that was read
well looks like the original; one that was not does not.

    pdfgraph2csv.py --redraw -o FILE.json FILE.pdf
    redraw/redraw.py FILE.json -o FILE-redrawn.pdf

## From a PDF, whose output is found by its name

    redraw/redraw.py [--dir DIR] [--meta FILE] [-o OUT.pdf] f.pdf

writes `f-both.pdf`: in page order, each page of `f.pdf` that has output,
followed by a page of the same size and orientation with its graphs redrawn.
Pages without output are left out.

The output is looked for in DIR (default: the current directory, where
pdfgraph2csv writes):

- `f.json`, from `pdfgraph2csv.py --redraw -o f.json f.pdf`; or
- every `f_PAGE_GRAPH.csv`, and their meta file, from
  `pdfgraph2csv.py --redraw -meta f_meta.csv f.pdf`.  The meta file is
  `f_meta.csv`, `f-meta.csv`, `f.meta.csv` or `f.meta`, or the FILE given with
  `--meta`.

Page and graph are read from the right of a csv file's name: `f_1_2_3.csv`
belongs to `f_1.pdf`, not to `f.pdf`.  Where both json and csv files are found
the latest written is used, and the script says which.

It stops with an error, writing nothing, when there is no output, the meta
file is missing, a csv file that the meta file lists is missing or has another
number of rows, the output is older than the PDF, or it names a page that the
PDF does not have.  A graph that cannot be drawn is said so in its place, and
the others are drawn.

The json file holds the most: tick labels, plot boxes, fonts and grid lines.
From csv files the scale and place of each plot are worked out from the points'
values and their places on the page (`pdf_x`, `pdf_y`), the ticks are chosen,
and the plot's box is as large as its points and outer ticks need.  Csv files
written without `--redraw` have no places: their graphs are drawn side by side
on one page.

## From files given by name

To compare the two by going from page to page, put each page of the original
before its redrawing, both at one size and place:

    redraw/redraw.py FILE.json --original FILE.pdf -o FILE-both.pdf

or, from csv files (one plain plot a page):

    redraw/redraw.py FILE_*.csv --meta FILE-meta.csv -o FILE-redrawn.pdf

Values are placed by the scale stated for the axis (that of its tick labels), not by where
pdfgraph2csv found them.  Its page positions are used for the plot's box, for
bars and boxes side by side in one category, and for legend keys.

`compare.py FILE.pdf FILE.json FILE-redrawn.pdf [--png DIR]` prints one line a
graph, tab separated: name, page, graph, graph on the page, **kept** (how much
of the original's ink inside the plot is in the redrawing), **true** (how much
of the redrawing's ink is in the original), **off** (the farthest any point
lands from where it was found, points), kind, symbols.  `--png` writes the two
side by side.

Needs Python 3.9, matplotlib, and pikepdf for a PDF and for `--original`; `compare.py` also numpy, Pillow and poppler-utils.
pdfgraph2csv itself needs none of these.

Not in the output, so not in the redrawing: opacity, the widths of
markers' strokes,
whether bars and boxes are filled, the outlines of violins, lines that run
through markers, the order in which a line doubles back, and text and arrows
inside the plot.  Set `REDRAW_DEBUG=1` to stop at the first error.

A mark that pdfgraph2csv reports as `unknown` is drawn as a character seldom
used: ¤, a second kind as §, a third as ¶.
