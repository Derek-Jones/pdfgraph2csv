# pdfgraph2csv

Output the x/y coordinates of data points, displayed as symbols within a graph drawn using vector graphics, within a pdf file.  Graphs represented using raster graphics (e.g., jpeg and png formats) are ignored.

The following command writes the x/y coordinates of any detected data points within any graphs contained in ``interesting.pdf`` to a csv file per graph, ``interesting_PAGE_GRAPH.csv`` (GRAPH counting the graphs on page PAGE from 1):

``python3 pdfgraph2csv.py interesting.pdf``

The page and graph columns of each row hold PAGE and GRAPH; graphs are numbered from 1 on each page.  The csv files of a page are written as soon as that page has been processed (with ``-j N``, once the pages before it have been processed too).

specifying one output file, holding every graph's csv one after another:

    python3 pdfgraph2csv.py interesting.pdf -o interesting.csv

By default the message ``No vector graphics found`` is output, when no data points are detected.

`python3 pdfgraph2csv.py --help` lists the options.

    usage: pdfgraph2csv.py [--add-axis AXIS LOWER,UPPER] [--decimal-comma] [--digits N] [--dir DIR] [--errbars] [--exclude-legend] [--glyph-centre {marker,bbox}]
                       [-h] [--inside-only] [--integer AXIS] [-j N] [--json] [--log AXIS] [--max-symbol-frac MAX_SYMBOL_FRAC]
                       [--max-words N] [-meta FILE] [--meta-only] [--namecol] [-o OUTPUT] [--pages PAGES] [--password PASSWORD]
                       [--progress] [--redraw] [--rotation] [--sizesymbol] [--value-name NAME] [--version]
                       [--debug] [--guess-weights] [--habits FILE] [--internal] [--producers FILE] pdf

    positional arguments:
       pdf                  input PDF file

    options:
      --add-axis AXIS LOWER,UPPER values at the two ends of an axis (x or y) drawn without tick labels, e.g. --add-axis x 0,100: read as a linear scale in every plot without that axis (may be given twice, once for x and once for y)
      --decimal-comma       comma treated as decimal point; default comma separates thousands
      --digits N            significant digits output (default: based on accuracy of graph drawing tool, if known (see --producers), else the precision of the pdf's coordinates, at least 6)
      -dir DIR, --dir DIR   write csv files to directory DIR
      --errbars             output location of ends of error bars
      --exclude-legend      do not report legend key marker symbols
      --glyph-centre {marker,bbox} data point of a ZapfDingbats marker glyph: plotting convention (0.396, 0.347) em (default), or centre of glyph's bounding box
      -h, --help            show this help message and exit
      --inside-only         only report data points inside the axis rectangle
      --integer AXIS        round axis values (x or y) to whole numbers
      -j N, --jobs N        read pages in N processes at once (default 1; 0: one per processor)
      --json                output json instead of csv, one document to OUTPUT, DIR/pdf-filename.json with --dir, else stdout
      --log AXIS            axis (x or y) has a logarithmic scale, where its tick labels do not show it: two labels fit both scales and are read as linear (may be given twice)
      --max-symbol-frac MAX_SYMBOL_FRAC maximum symbol size as fraction of plot area's smaller side (default 0.1)
      --max-words N         maximum words of running text (i.e., lines of three or more words; words of three letters or more; default 20)
      -meta FILE, --meta FILE  write graph meta data
      --meta-only           only write a -meta file (no csv output)
      --namecol             name columns after graph's x and y axis descriptions (x_coord, y_coord if none)
      -o OUTPUT, --output OUTPUT  write every graph's csv to OUTPUT, in succession (default: one file per graph, pdf-filename_pagenum_graphnum.csv)
      --pages PAGES         comma separated page numbers, e.g. 1,3
      --password PASSWORD   password of an encrypted pdf (user or owner password)
      --progress            output page number as processed and seconds since processing started
      --redraw              output everything redraw/redraw.py needs to draw the graphs again: sets --errbars, --internal, --rotation and --sizesymbol, and --json unless -meta is given (then csv files and meta data are written)
      --rotation            output rotation of each point's graph (0, 90, -90 or 180 degrees)
      --sizesymbol          output size of each point's marker in pdf points (1/72 inch) - circle diameter, average edge length of box (other shapes: the mean of their bounding box's width and height)
      --value-name NAME     series name of column of numbers appearing beside chart's categories, one per category (default: column's heading, if any)
      --version             print the program's version (its output format's release and the commit it was made from) and exit

    developer options:
      --debug               print axis detection details
      --guess-weights       weigh evidence of guess (tool_guess) as the producer configuration proposes
      --habits FILE         write habit record (json with the internal fields, unrounded page coordinates, program guess with scores and rules that acted) to FILE
      --internal            output symbol centres in pdf page coordinates
      --producers FILE      producer profiles measured by pdf-habits.sh (default: $PDFPOINTS_PRODUCERS, else the pdf-habits.json shipped in pdfpoints/producers); "none": use no profiles

By default x/y values are written with as many significant digits as used by the program that drew the graph (as recorded in the pdf), when the accuracy of the coordinates it writes is known (e.g., R's pdf() device: 0.01 pt; matplotlib: 10^-6 pt).  Otherwise the default of 6 digits is used. The option `--digits N` overrides any internal significant digit selection process.

Where the numbers at an x axis's ticks fit no scale (1, 2 and 5, evenly spaced) and every point stands at one of them, the numbers are treated as names, not values.  Where points stand between the ticks, each stretch between two adjacent ticks is divided evenly: a point midway between the ticks 20 and 50 is given the value 35.  Tick labels that are ranges (`1,3`, `4,6`) or releases (`2.4 0-5`, `2.4 5-10`) are names.

A value printed on a bar, or in a heat-map cell, is used as that bar's or cell's value when the measured value agrees with it (within a few percent); otherwise the measured value is written.

Numbers under a bar chart that are evenly spaced, as they would be on no linear or log scale (100, 300, 1000), are the names of categories.

A category whose name is not printed, or cannot be read, is written as its place along the axis: "#2" for the second.  (Programs leave out some of the names when there is no room for them all.)

In a scatter plot of more than four points whose one axis has numeric labels and whose other axis cannot be read, the values along the unread axis are written NA.

In a graph where some line is not solid, the `line_style` column gives each line's style: `solid`, `dot`, `dash`, `long-dash`, `dash-dot` or `dash-dot-dot`.  Markers of three arms are `tripod-up`, `tripod-down`, `tripod-left` or `tripod-right`, by the way the lone arm points; a level stroke used as a marker is `hline`; a mark of no known shape that a legend names is `unknown` (`unknown-2`, `unknown-3`: a second and third kind).

Each value has its own column.  In a graph with a second scale, values read on the right y axis are written in a column named after that axis's description, and values read on the top x axis in a column named after its description; where an axis has no description the columns are `y_right_coord` and `x_top_coord`.  This holds both for series drawn against the right (or top) axis, whose `y_coord` (or `x_coord`) is then empty, and for points read on both scales.  The left and bottom axes' values stay in `y_coord` and `x_coord`, and the `axis` column names the scale each point belongs to.  A third y scale, on an axis of its own further right, has a column of its own likewise (`y_outer_coord` where it has no description; the `axis` column then says `outer right`).  A graph with one y scale drawn on the right, or one x scale along the top, writes its values in `y_coord` or `x_coord`.

A grid of panels lined up in rows and columns (a lattice, or facet grid), drawn in one style, is one graph when something tells its panels apart and they show one thing.  Five questions are asked of every group of plots: are they lined up, are they the same kind of drawing, do they show the same measure (what their axes of values are described as; words in brackets aside: "Best Fitness (Log Scale)" and "Best Fitness"), do their scales agree, and what tells them apart?  Panels named by strips, whether framed or not, are one graph whatever their scales.  Titled panels are one graph when their scales are the same both ways, or labelled on the outer panels only (on either side, as an R lattice alternates them), or when they are described alike or not at all: the range of a scale is no reason to part them; in a grid each row may measure a thing of its own.  Two titled panels on different scales are one graph only when both are described, and alike, or stand over the same names.  Panels with a letter only ("(a)", "(b)") need the same scales, or, three or more, one description.  Panels each with a y description of its own are one graph, named by them, when they are as tall as each other and on one x scale: three or more, or two that repeat the same legend, or that share their x labels.  Panels each with an x description of its own, in rows and columns with one y description, are one graph (dpqv-049's 36 density plots).  Panels that nothing names are numbered, when only the outer ones have labels, or four or more are on the same scales.  The panels of a numbered figure that stand in no line are asked the same questions together.  Panels each under a numbered figure caption of its own, the captions differing only in their last word (four panels or more, named by that word), are one graph, and so are two figures side by side with the same legend and y scale whose captions differ in one word ("Speed", "Rate").  Rows of a grid that are not one graph together may be one each, and so may its columns.  With `--json` each panel is a record of its own, holding that panel's axes and points, and its `lattice` field names the lattice it belongs to ("1_2", as the CSV file INPUT_1_2.csv is named).  A name may be anywhere, so long as it is in the same place beside every panel: over it, in its upper left corner ("A. Large, infrequent"), on its middle, under it (past what its x axis is described as), or, for the panels of a row or a column, once for them all: over the top row, over or under the middle of each row, or at its left.  Panels with a letter each ("(a)", "(b)") have the description of their x axis after it where those are not all the same: "(c) Number of key strokes".  Titles of which some are the same are numbered, "Binomial distribution (1)".  The quarters of a map whose two scales run out from the middle ("12 ... 1 1 ... 12") are panels, named by the letter of their map and their descriptions ("a Weight 4; Weight 1").  The panels of ggplot2 facets of free space, each as high (or wide) as it has categories, are one graph, named by their strips.  A plot frame beside a graph, of the same size and holding marks but with no axis of its own, is read on that graph's scales.  A figure caption between two grids keeps them apart.  A titled panel up to a tenth wider or narrower may stand centred under another.  A name flush with the left side of each plot, just over it, names the panel before a note inside the plot does.  A last row of fewer titled panels, or of one, may be set in the middle under the full rows, and any number of panels may be missing from a grid's last row.  Plots set inside the panels, one in each, are a graph of their own, named by the panels they stand in.  One panel of another kind among the others (a box plot before five bar charts) is a graph of its own, and the others are one.  A row of panels with no names under a row of as many named ones takes their names.  In a grid of panels (a facet grid), the name in the strip above a panel is written in the `x_top_coord` column, and the name in a strip at a panel's side in the `y_right_coord` column; panels without strips, named by a title or numbered, have that name in `x_top_coord`, never joined to the series name.  When the rows of a lattice have names, or are described differently, each point's row is in the `y_right_coord` column: a heading over the middle of each row ("Accuracy", "Words from describer"), else the y axis description of the row, where these are not the same for every row ("Average Program Length", "Best Fitness"), else the words at its left.  This holds whether the grid is one graph or each panel is a graph of its own: a strip over the top panel of a column names every panel of that column, and a strip at the end of a row every panel of that row.  Where the rows are named by strips and the columns are not, each column is named by its y axis title, written in `x_top_coord` ("Relative bias").  Where the strips on top are in groups, each group named over its first strip (DM, MU, TI, XD over three strips each), the panels are one graph and the group's name is written in the `x_top_group` column, after `x_top_coord`; so too where a line of words stands over each panel of a row and a heading over each group of them ("PO" and "DO" under "A. Core"), or one under each group ("(a) Age 22-25" under four titled panels).  A row of panels under such groups, one to a group, is named by the same headings.  Titled panels parted into groups by coloured headings ("Expired", "Weakened"), each panel drawn in the colour of its heading, have it in `x_top_group` too.  Names set over groups of a plot's columns with no strips (a table's scenario names, each over its columns) are written in `x_top_coord` for the points under them.  A scatter plot matrix (R's `pairs`: every variable of a data set against every other, the variables' names down the diagonal) is one graph: the variable a point's x value is of is written in `x_top_coord` and the one its y value is of in `y_right_coord`.  Box plots on its diagonal are written with the variable's name in both; numbers printed in its panels in place of points (correlations) are not written.

Numbers with a currency sign and a multiplier are read as amounts: `70 b€` is 7e10.

A bar with several round markers up its middle is written with them: the bars and the markers.

Where the keys of a legend have one colour at several opacities, each a series, the colours written are those seen on white paper.

A legend entry whose symbol is drawn twice with a line between, or several times in a row, is one legend key.

Where a legend has two parts under a heading each, one naming the shapes of the markers and one their colours (`Model` over eight grey shapes, `Token` over five coloured circles), each part has a column of its own, after `series` and named by its heading; `series` holds both names, `DOT, Falcon-7b`.  A legend key fills the column of its own part.

A second number printed in brackets with an x value (an axis label "50% (71)", a value printed at a bar's end "5032 (166)", or a number in brackets set over a category's name, "(17.1)" over "=") is written in the `x_coord_2` column.  A number printed at a bar's end that disagrees with the measured value is written in the `x_printed` column, the measured value in `x_coord`.

A heat map with no colour bar whose cells hold printed numbers is written with the printed number as each cell's value (a share printed "45%" as 45).  Where a heat map has a colour bar and its cells hold printed numbers, a printed number close to the value its cell's colour gives is written as the value; where some are not close, the colours' values are written and a warning names those cells.  A cell cut into several parts, each with its own number (four triangles: top, right, bottom, left), is written with all of them, clockwise from the top: "0.38,-0.14,-0.1,0.11".

Box plots dodged side by side (one box per series at each place) with no space between them are written at the position of the sides that touch (x for upright boxes, y for horizontal ones): two related boxes do not share one x, so the place they stand for is where they meet.  Boxes with space between them keep their own positions.

A ridgeline plot (a density for each category, each drawn over its own baseline) is written with each corner's category and its height over the baseline, in units of the spacing between baselines, in one cell: "Mon,0.0054" in `y_coord` when the categories run up the y axis, and in `x_coord` when the plot is turned on its side and the categories run along x ("2013,0.0003"), with the value read on the other axis in the other column.

An arrow chart (each category an arrow from one value to another) is written with each arrow's tail and head in `x_coord`, "tail,head" (so "1054,597.6" for an arrow pointing left from 1054 to 597.6), with symbol `filled-arrow`.

A letter-value (boxen) plot is written as box-q1, box-median and box-q3 for its widest box and, for each narrower box, its lower and upper ends as lv-8-lower and lv-8-upper (the eighths: 12.5% and 87.5%), lv-16-lower and lv-16-upper (the sixteenths), and so on.

A bean plot of two halves (R's beanplot, side="both"), its two categories named inside the plot over the halves, is written with each half's outline as a ridgeline turned on its side: `x_coord` "Classical,0.73", the category and the corner's distance from the middle line in units of the widest corner of the two halves; the line in each half as symbol `bean-line` at its category; and a line across the plot as symbol `line` at both categories.

A heat map drawn as a picture whose colour key labels each stretch of its colours with a range ("2.50178 to 3") is written with each cell's range in the `value` column, "min,max" ("2.50178,3"); a label that is no range is written as it is ("3+").

Violins drawn as outlines alone (no box inside) are written as box-min and box-max at their ends.

Categories parted into groups by dotted lines across the plot, each group named under the category names, are written with the group's name in the `x_group` column.

Categories named in two rows of labels (a name for each category, repeated in every group, and a name for each group; or, in Excel's charts, names parted into groups by longer tick marks) are written with the category's name in `x_coord` and its group's name in the `x_group` column: M in `x_coord` and P in `x_group` for M above the axis line over P below it.

The program needs python 3.9+ (the same results on each, with the newest libraries each can have: pdfminer.six 20251107 and pikepdf 9.11 on 3.9)

    pip install -r requirements.txt     # pikepdf, pdfminer.six, fonttools, python-dateutil

meta-data about each graph found can output:

    python3 pdfgraph2csv.py interesting.pdf -o interesting.csv -meta interesting-meta.csv

or the meta file alone, without the data point values:

    python3 pdfgraph2csv.py interesting.pdf -meta interesting-meta.csv --meta-only

with the columns page, graph, title, figure (number), caption, tool (the program that drew the graph, when the pdf records it: e.g. `R 4.0.2`, `Matplotlib v3.7.2`, `MATLAB ... (R2017b)`, `Adobe Illustrator CS5`; taken from the information an embedded graphic keeps about its own file, or from the document information when the pdf is itself a plot; programs that only convert to pdf, such as Ghostscript, Acrobat Distiller or a printer driver, are not reported), tool_guess (a best guess from the drawing style, independent of the recorded tool: `R`, `R (ggplot2)`, `R (lattice)`, `matplotlib`, `MATLAB`, `Excel`, `gnuplot`, `Mathematica` or `Stata`, from default colours, fonts, line caps and joins, the decimals of the coordinates and the names given to marker drawings and graphics states; empty when no program stands out; see `pdfpoints/producers/styles.py`), points (the number of data points output for the graph), x_tick_min, x_tick_max, y_tick_min, y_tick_max (the values of the lowest and highest labelled ticks of each axis; for a category axis, the first and last category); and, when some graph has a scale on both sides, axis2, axis2_tick_min, axis2_tick_max (which second scale, e.g. `y right`, and its lowest and highest labelled ticks).  Title, figure and caption are empty when none is found; a caption is the paragraph starting "Fig. N" or "Figure N" below the graph, shared by all the graphs of that figure.  The file is only created when graphs are found.

With `--redraw` the meta file also has the columns x_description and y_description: the descriptions of the axes (those of a grid of panels that has several are joined by ` | `).

A myriad of different ways are used to display symbols denoting data values, e.g., instruction to output a circle, or four instructions that output the four (sometimes eight) bezier curves forming the quadrants of a circle.

| Package | Used for |
|---|---|
| pikepdf (qpdf) | opening the file: repairing damaged files, decryption (RC4, AES-128/256), decoding streams |
| pdfminer.six | the content-stream interpreter, resources, fonts and CMaps, standard-14 font metrics |
| fontTools | glyph names → Unicode (Adobe Glyph List) for fonts with /Differences |
| python-dateutil | month names and date tick labels ("Mar 2010", "2010-03-15", "Jan-10") |

![Example of mapping pdf coordinates to graph axis values](point-mapping.png "")

To find out which graphs are in raster format, use the [pdfcpu tool](https://github.com/pdfcpu/pdfcpu).  The following command extracts most rasther images contained in `interesting.pdf`, and writes them in their image format to the directory `im_dir`:

    pdfcpu extract -m image interesting.pdf im_dir

If a graph is not extracted as an image, and you suspect it has a vector form that is not being detected, then the checking process is somewhat involved.  First extract the page containing the graph, then [uncompressing the pdf, and looking at the sequences of internal pdf instructions](https://shape-of-code.com/2025/07/27/a-process-to-find-and-extract-data-points-from-graphs-in-pdf-files/).

## Warnings and notes

Messages are written to standard error; the csv output is not affected by them.  Those starting `warning:` say that something could not be read, or was read with less certainty than usual; a `note:` is for information only.

**The data, or some of them, are not read**

* `page 3 graph 1: an image covers 71% of the plot, most likely multiple data points merged as an image (rasterised); they are not read.  The other data points, using vector graphics, are read`: the plot contains a raster image, usually because the plotting program drew a large number of points as a picture (e.g., matplotlib's `rasterized=True`, or a scatter plot exported as an image).  Only vector graphics are read, so the points in the picture are missing from the output.  Everything else in the plot, that is points, lines, bars and error bars drawn as vector graphics, is read as in any other graph, and its values are as reliable: the warning is about what is missing, not about what is written.  The percentage is the share of the plot under the picture, not the share of the points lost.  When the legend is all that is drawn as vector graphics nothing is output for the graph, and the warning says `a graph with no points`, with the graph's title, if it has one, and the position of its lower left corner on the page in place of its number.
* `a corrupt ASCII85Decode stream was skipped (...)`, `a corrupt FlateDecode stream was skipped (...)`: a compressed stream in the file cannot be decoded (the file is damaged, or was written by a faulty program).  What it draws is ignored, and the rest of the page is still read; any graph drawn in that stream is lost.
* `pages 19, 20, 21, 22: graphs found, but no data points in them`: axes were found, but nothing inside them was recognised as a data point, e.g., a line chart with no markers, a picture with axes drawn around it, or a chart kind that is not supported.
* `page 108 ran out of memory and was skipped`: the page needed more memory than is available; the other pages are processed.
* `page 13 could not be analysed (...)`: an unexpected error occurred while processing the page; the page is skipped and processing continues with the next page.
* `page 1, graph 1: its translucent lines were flattened into 2802 pieces; 26 of them are read, the others cross lines of their own colour and can't be told apart`: the program that wrote the file replaced see-through lines by pieces of solid colour, cut wherever two lines cross.  A line is followed by its colour; where two lines of one colour meet, neither is followed further, and stretches less than a fifth of the plot wide are left out.
* `page 5, a graph with no points: its plot is a drawing whose transparency was flattened into 2310 pieces of shapes (and pictures); its data are not read`: as above, but the pieces could not be put together into points or lines, so no data points are output.
* `page 10: 144 marker positions are stacked so deep that the blended colour saturates (8+ layers): their counts are lower bounds`: semi-transparent markers drawn on top of each other are counted from how dark their blended colour is; beyond about eight layers the colour stops changing, so the number of points output for those positions may be too low.  The program that wrote the pdf replaced see-through markers by pieces of solid colour ("flattened" transparency): the markers are no longer in the file, only the shapes left where they overlap, each in its blended colour.  In all other files every marker is a drawing of its own, and each one drawn is counted, however many lie on the same spot.
* `graphs written by R 3.4.2 (Creator R): pdf-habits.sh found points at the same position drawn once (each is reported once) (base-r pdf, ggplot2 pdf); points may be missing`: the program that wrote the file is known, from tests of its output, to draw points that lie on the same spot only once.  A point in the output may then stand for several in the data; the file does not say how many.  All the points drawn are output.

**Read, but worth checking**

* `page 1 graph 1: x labels off their scale by 27%: it may be misread`: the numbers read beside the axis do not lie on one linear or log scale; the worst is out by 27% of the range of the labels.  One label has probably been misread (where two or more do not fit, the labels are treated as names, or the values between two ticks spread evenly, and there is no warning), so the x values of this graph should not be used without checking them against the page.
* `page 1 graph 2: 40 of 60 points outside the plot: it may be misread`: over half the points lie outside the box of the axes they are read against; they may belong to another graph, or the axes may be wrong.
* `page 1 graph 1: y labels all read 6.5: its values are good to their rounding only: it may be misread`: the labels were rounded so much that they are all the same number.  The step from one to the next has to be guessed, so differences between the values are uncertain.
* `page 2 graph 1: 1 of 40 values printed within heatmap cell differs from the values inferred from their colour on colour bar legend (C, Trivy: 17.3 printed, 99.6138 by colour); the colours' values are written`: a heat map gives each cell's value twice, by its colour, looked up on the colour bar, and by the number printed in it.  In the cells named (their x and y are given, for the first three) the two do not agree.  The `value` column holds the value of the colour, and the `label` column the number printed.  Either the heat map itself is inconsistent, or one of the two was misread: something else drawn in the cell, for instance, taken for a number.
* `page 7 graph 2 has a scale on both sides; not known which one series '', 'FIGURE 9.7' use: read against the left one`: the graph has a y axis on its left and another on its right, and nothing (e.g., a legend, or axis titles in the series' colours) says which series belong to which axis.  The values of those series are read against the left axis; when the right axis applies, use the right axis's values in the -meta file to rescale them.
* `page 1 graph 1: --log y: its labels fit no log scale; read as linear`: the option `--log` was given for an axis whose labels do not lie on a log scale.  The option is ignored for that graph.

**Accuracy**

* `graphs written by R 3.4.2 (Creator R): its producer profile was measured with version 4.3.3; this PDF has 3.4.2; its accuracy and habits may differ`: what is known of how accurately a program places its points, and which it leaves out, was measured with another version of that program.  The points are found in the same way; the number of digits written, and warnings such as the one about points drawn once, rest on those measurements.
* `graphs written by ...: tick marks on whole pixels, up to 0.5 pt from the places of their values: the values read through them are no better than that`: the program rounded the positions of the tick marks.  As the scale is worked out from them, every value of the graph may be off by the distance given (in points, 1/72 of an inch, on the page).
* `note: page 107 has 93 MB of drawing instructions; this may take a minute or two`: the page is very large (often a scatter plot of hundreds of thousands of points); processing it will take a while.

Some messages are written by the packages used to read the pdf, not by pdfgraph2csv, and can be ignored:

* `'created' timestamp seems very low; regarding as unix timestamp` and `'modified' timestamp seems very low; regarding as unix timestamp`: written by fontTools when an embedded font records its creation or modification date in the wrong form (as a Unix timestamp rather than seconds since 1904); see [WeasyPrint issue 1585](https://github.com/Kozea/WeasyPrint/issues/1585).  The font is read correctly.
* `extra bytes in post.stringData array`: written by fontTools; it appears to be caused by an embedded font file that contains extra data after its list of glyph names.  The extra data is ignored.
* `too much 'glyf' table data: expected 10712, received 10724 bytes`: written by fontTools when an embedded TrueType font has padding (4 bytes or more) after its last glyph, which is common in subset fonts.  The font is read correctly.  It appears when a composite font's ToUnicode map gives a character a private-use code: pdfgraph2csv then reads the glyph's outline to find the character (e.g., the "+" of matplotlib's offset label in XeTeX output), which loads the whole embedded font.  The cover page that the ACM Digital Library adds to downloaded papers uses such fonts (its "tt" ligature has a private-use code, so "https" is extracted as "hps"), so the message appears for most ACM papers, once per font.

## Testing

See [tests/README.md](tests/README.md) for details on how to run the regression test suite.
