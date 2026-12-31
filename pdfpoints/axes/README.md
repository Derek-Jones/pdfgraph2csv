# axes — finding axes

An axis is a dict (`model.Axis`). It records:

- its orientation (`"x"`: ticks along x; `"y"`: ticks along y), the
  position of its line and its extent;
- its tick places and the labels paired with them;
- its `map` from page position to value: linear, log, piecewise (broken
  axes), dates, durations or nominal (categories);
- `made_by`, the detectors that made and reworked it.

`find_axes(paths, texts, debug, page=page)` is the package's interface.

## How axes are found

The ways of finding axes are detectors, kept in the list `DETECTORS` in
`__init__.py` (the chart below follows it). They run in order on one search (`AxisSearch`), and each
sees the axes found by those before it. It may add axes or rework them.
Then `checks.finish_axes` checks the axes found.

```mermaid
flowchart TD
    P[page paths and texts] --> S[AxisSearch<br/>segments.py: open strokes, all lines,<br/>dark lines, background grids]
    S --> FP[frame_panels<br/>frame_panels.py]
    FP --> T[ticks<br/>ticks.py]
    T --> OL[over_lines<br/>over_lines.py]
    OL --> IN[inside_names<br/>inside_names.py]
    IN --> PA[panels<br/>panels.py]
    PA --> BR[brackets<br/>brackets.py]
    BR --> NO[noted<br/>noted.py]
    NO --> TL[tickless<br/>labelled.py, categories.py]
    TL --> LCO[label_columns<br/>labelled.py]
    LCO --> LC[legend_categories<br/>legend_categories.py]
    LC --> BF[bar_feet<br/>bar_feet.py]
    BF --> HN[hung_names<br/>bar_feet.py]
    HN --> LRO[label_rows<br/>labelled.py]
    LRO --> BB[bare_bars<br/>bare_bars.py]
    BB --> BC[bare_columns<br/>bare_bars.py]
    BC --> DT[dot_ticks<br/>dot_ticks.py]
    DT --> NR[name_rows<br/>name_rows.py]
    NR --> LE[line_ends<br/>line_ends.py]
    LE --> LN[lone_names<br/>lone_names.py]
    LN --> LG[logs<br/>logs.py]
    LG --> JO[joined<br/>logs.py]
    JO --> DL[described_logs<br/>noted.py]
    DL --> AL[asked_logs<br/>logs.py]
    AL --> FO[frame_panels_own<br/>frame_panels.py]
    FO --> CH[finish_axes<br/>checks.py]
    CH --> A[axes]

    B[build.py: axes_from_group<br/>labels paired, scale fitted] -.used by.- T & PA & BR & TL & LC & BB & LG
```

Every detector turns a group of tick places into an axis through
`build.axes_from_group`. That function pairs the places with labels
(`text/labels.py`), fits the labels to a scale (`scales.py`) and makes the axis
record. When no scale fits, it tries category labels.

`--debug` prints the number of axes after each detector, every
candidate group of ticks, and the labels and map it got.

## The files

| File | What it does |
|---|---|
| `__init__.py` | The interface: `AxisSearch` (the strokes, lines and numbers the detectors share), the list `DETECTORS` (each a `rules.Step`: name, function, why) and `find_axes`, which tags each axis with the detectors that made it (`made_by`). |
| `segments.py` | The page's horizontal and vertical pieces, made once per page. Open strokes are the tick candidates, all lines can be axis lines, and dark lines can be panel borders. Background blocks and tiled backgrounds add grid and axis lines. Heat-map tiles are left out. |
| `frame_panels.py` | **Detectors `frame_panels` and `frame_panels_own`.** Panels drawn as plain light frames in a grid, with grid lines and no axis lines or ticks, the numbers under the bottom frame of each column only (seaborn's and matplotlib's styles without spines); afterwards such a grid keeps only its own axes. |
| `framed_grid.py` | **Detector `framed_grid`.** A full grid of outlined panels with no ticks and no grid lines, the numbers under the bottom row and left of the first column only (ggplot2 facets with blank ticks). |
| `alternating.py` | Names set in two rows by turns under their ticks, groups' names over them (`tick_names.py` asks for them first). |
| `interval_names.py` | **Detector `interval_names`.** JMP's oneway plots: ticks part the categories, each as wide as its share of the data, a name at the middle of each uneven interval. |
| `paired_rows.py` | **Detector `paired_rows`.** Lying bars named in two columns with no y axis line: a name for each group of rows and, beside the bars, the same few names over again; a plot beside them reads the same rows. |
| `build.py` | Making an axis from a group of tick places and its labels (`axes_from_group`). It also gives the uncertainty of axes whose label centres stand in for ticks. |
| `group_tools.py` | The helpers and tolerances the detectors share: the inner side of a line, even steps, a grid fitted to labels, labels in use. |
| `tick_labels.py` | Which numbers belong to a group of ticks. |
| `tick_names.py` | The names at a group of ticks that no numbers name, drawn as outlines at times; a heat map's rows. |
| `date_scales.py` | Scales of dates and clock times read from the labels. |
| `log_patterns.py` | Log scales told by their ticks' spacing. |
| `ticks.py` | **Detector `ticks`.** Groups of short parallel strokes of one length (or grid lines standing in for them) that touch an axis line. Groups are split by the lines they touch, at runs of even spacing and at panel borders. Grid lines of the same width belonging to charts stacked one above another are split into one grid per chart. |
| `over_lines.py` | **Detector `over_lines`.** Y axes whose numbers stand just over the ends of the plot's grid lines, inside the plot or across its side, all as far over (technology-and-development-exploration-data-035's thirty ggplot2 panels, each on a log scale of its own). |
| `inside_names.py` | **Detector `inside_names`.** Categories named inside the plot: a framed plot with a numeric y axis and no x scale, holding two names, each over a filled area of its own colour on its side of a shared middle line (R's beanplot, side="both"). |
| `panels.py` | **Detector `panels`.** Axes across panels: long lines cut at panel borders, axes between facing panels, frame sides, and a long line's labels shared out among its panels. |
| `brackets.py` | **Detector `brackets`.** Category axes drawn as brackets: an upright stroke per category with a short tick at each end pointing into the plot, no axis line, the category's name in one or more lines beside it. A column of brackets through several plots is split at the x axes between them. |
| `noted.py` | **Detectors `noted` and `described_logs`.** A y scale labelled at one tick only, its second value a number written over a level line inside the panel; and scales fitted to two labels made logarithmic where their descriptions say so. |
| `labelled.py` | **Detectors `tickless`, `label_columns` and `label_rows`.** Axis lines without tick marks: numbers beside the line (level or slanted) mark the places; failing that, category labels do (`categories.py`). A y scale written as a bare column of numbers, with no line or ticks (`label_columns`). |
| `category_labels.py` | Which texts beside a line without ticks are its category names (`categories.py`). |
| `categories.py` | Category axes: rows of words, unread outlined words or numbers that fit no scale, evenly spaced beside a line. Turned words join along their own line, and labels are kept on the side of the line where most of them stand. Also used by `labelled.py`, `panels.py` and `checks.py`. |
| `legend_categories.py` | **Detector `legend_categories`.** Bar charts with no x axis line and no x labels: each bar standing on the zero grid line is a category named by the legend entry of its colour under the chart. |
| `bar_feet.py` | **Detectors `bar_feet` and `hung_names`.** Upright bar charts with no x axis at the bars' zero level (no axis line, or labels the other detectors could not read): a line along the bars' feet from the y axis takes the labels under them - words, numbers (the names of groups of bars when the bars stand in groups), two names over two parts of the bars, or unread outlines one per group of bars. Bars standing on no common level, each named by a slanted label hung from its own foot (`hung_names`). |
| `bare_bars.py` | **Detectors `bare_bars`, `bare_boxes` and `bare_columns`.** Horizontal bar charts drawn with nothing but bars and labels (no axis lines, ticks or grid): rows of bars of one thickness with their feet at one x, a row of numbers under them (one at the feet) making the x axis, and the feet a category y axis named by the labels to their left. The same turned upright: columns of bars with no lines, ticks or grid (`bare_columns`). Box plots beside a scale with nothing under them are categories #1, #2. |
| `dot_ticks.py` | **Detector `dot_ticks`.** Axes whose tick marks have no length (base R's axis(tcl = 0, lwd = 0)): three or more dots of round cap in a row with labels beyond them, no line. |
| `line_ends.py` | **Detector `line_ends`.** An axis line with no ticks drawn from the middle of its first label to the middle of its last, the labels up to 50 pt off (base R's axis() in small type). |
| `lone_names.py` | **Detector `lone_names`.** Grids of panels drawn with grid lines only, one category each: a single upright grid line up the middle of every panel, its name under the column. Each panel gets its axes; the names and the labelled y scale are shared. |
| `name_rows.py` | **Detector `name_rows`.** A category x axis drawn as a row of names alone under the foot of a y axis: no line, no tick marks, each name under a drawing of its own. |
| `second_scales.py` | **Detector `second_scales`.** A second y scale with no line and no ticks: numbers at the right ends of the grid lines whose left ends carry the first scale (ggplot2's theme_minimal with a second axis); in a row of three panels or more, the second scale moved to the last panel's side. |
| `logs.py` | **Detectors `logs`, `joined` and `asked_logs`.** Log axes labelled only once or twice, scaled by their minor ticks; two linear axes end to end on one line, read on one scale, joined into one; the axes `--log` names. |
| `added.py` | `--add-axis`: the lines without numbers that the user gives the ends of. Called after the detectors (`stages.graphs`). |
| `numbered.py` | X axes with no tick labels at the foot of a labelled y axis: evenly spaced ticks numbered 1, 2, 3 ..., or a line whose description under it gives its two ends ("from 2015-06-04 to 2016-11-26"). Called after the detectors (`stages.graphs`). |
| `tick_reading.py` | Tick labels read top-down once the axes are found (`stages.graphs`, after `merge_tickless_labels`): text no axis took at a tick, or where a tick of an evenly stepped run of labels is hidden, read alone, by its words or as joined fragments, and kept when it agrees with the axis's map (not refitted); rows of bare ticks whose readings fit one linear scale become axes. A label read from words or fragments lists those texts under `pieces` (`group_tools.labels_in_use`, `graphs.nongraphs.axis_label_ids`). |
| `checks.py` | Checks on the axes found: labels inside the plot, axes shadowed by others, labels nearer another line or past the plot, and duplicate and scattered axes. |

## Adding a way of finding axes

Write a function that takes the `AxisSearch` and adds to (or reworks)
`s.axes`, usually through `build.axes_from_group`. Give it a docstring
naming the PDF that needed it, and add a `Step` to `DETECTORS` at the
point in the order where it should see the axes found before it. The
record of why each graph exists (`PDFPOINTS_WHY`) then names it as the
maker of its axes.
