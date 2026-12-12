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
`__init__.py`. They run in order on one search (`AxisSearch`), and each
sees the axes found by those before it. It may add axes or rework them.
Then `checks.finish_axes` checks the axes found.

```mermaid
flowchart TD
    P[page paths and texts] --> S[AxisSearch<br/>segments.py: open strokes, all lines,<br/>dark lines, background grids]
    S --> T[ticks<br/>ticks.py]
    T --> PA[panels<br/>panels.py]
    PA --> BR[brackets<br/>brackets.py]
    BR --> TL[tickless<br/>labelled.py, categories.py]
    TL --> LC[legend_categories<br/>legend_categories.py]
    LC --> BF[bar_feet<br/>bar_feet.py]
    BF --> BB[bare_bars<br/>bare_bars.py]
    BB --> LG[logs<br/>logs.py]
    LG --> CH[finish_axes<br/>checks.py]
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
| `build.py` | Making an axis from a group of tick places and its labels (`axes_from_group`), and the helpers and tolerances the detectors share. It also gives the uncertainty of axes whose label centres stand in for ticks. |
| `ticks.py` | **Detector `ticks`.** Groups of short parallel strokes of one length (or grid lines standing in for them) that touch an axis line. Groups are split by the lines they touch, at runs of even spacing and at panel borders. Grid lines of the same width belonging to charts stacked one above another are split into one grid per chart. |
| `panels.py` | **Detector `panels`.** Axes across panels: long lines cut at panel borders, axes between facing panels, frame sides, and a long line's labels shared out among its panels. |
| `brackets.py` | **Detector `brackets`.** Category axes drawn as brackets: an upright stroke per category with a short tick at each end pointing into the plot, no axis line, the category's name in one or more lines beside it. A column of brackets through several plots is split at the x axes between them. |
| `labelled.py` | **Detector `tickless`.** Axis lines without tick marks: numbers beside the line (level or slanted) mark the places; failing that, category labels do (`categories.py`). |
| `categories.py` | Category axes: rows of words, unread outlined words or numbers that fit no scale, evenly spaced beside a line. Turned words join along their own line, and labels are kept on the side of the line where most of them stand. Also used by `labelled.py`, `panels.py` and `checks.py`. |
| `legend_categories.py` | **Detector `legend_categories`.** Bar charts with no x axis line and no x labels: each bar standing on the zero grid line is a category named by the legend entry of its colour under the chart. |
| `bar_feet.py` | **Detector `bar_feet`.** Upright bar charts with no x axis at the bars' zero level (no axis line, or labels the other detectors could not read): a line along the bars' feet from the y axis takes the labels under them - words, numbers (the names of groups of bars when the bars stand in groups), two names over two parts of the bars, or unread outlines one per group of bars. |
| `bare_bars.py` | **Detector `bare_bars`.** Horizontal bar charts drawn with nothing but bars and labels (no axis lines, ticks or grid): rows of bars of one thickness with their feet at one x, a row of numbers under them (one at the feet) making the x axis, and the feet a category y axis named by the labels to their left. |
| `logs.py` | **Detector `logs`.** Log axes labelled only once or twice, scaled by their minor ticks. |
| `numbered.py` | X axes with no tick labels at the foot of a labelled y axis: evenly spaced ticks numbered 1, 2, 3 ..., or a line whose description under it gives its two ends ("from 2015-06-04 to 2016-11-26"). Called after the detectors (`stages.graphs`). |
| `tick_reading.py` | Tick labels read top-down once the axes are found (`stages.graphs`, after `merge_tickless_labels`): text no axis took at a tick, or where a tick of an evenly stepped run of labels is hidden, read alone, by its words or as joined fragments, and kept when it agrees with the axis's map (not refitted); rows of bare ticks whose readings fit one linear scale become axes. A label read from words or fragments lists those texts under `pieces` (`build.labels_in_use`, `graphs.nongraphs.axis_label_ids`). |
| `checks.py` | Checks on the axes found: labels inside the plot, axes shadowed by others, labels nearer another line or past the plot, and duplicate and scattered axes. |

## Adding a way of finding axes

Write a function that takes the `AxisSearch` and adds to (or reworks)
`s.axes`, usually through `build.axes_from_group`. Give it a docstring
naming the PDF that needed it, and add a `Step` to `DETECTORS` at the
point in the order where it should see the axes found before it. The
record of why each graph exists (`PDFPOINTS_WHY`) then names it as the
maker of its axes.
