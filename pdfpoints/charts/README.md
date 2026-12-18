# charts — reading charts that have no markers

Some graphs have no marker symbols: bar charts, histograms, line charts,
box plots, violins, stem plots and stacked area charts. Their data points
are read from the drawing itself. Each module reads one kind of chart and
returns symbol dicts (`model.Symbol`) shaped like markers. Each such
symbol has a shape (`bar`, `line`, `area`, `stem`, `box-median`, …), a
centre that becomes the reported position, a size and a colour. Those
symbols are then named, labelled and mapped like any marker.

The readers are called from `assemble.add_bars_and_lines`, graph by graph,
through the named steps of `assemble.CHART_STEPS` (`timeline_events`, `ridgelines`, `stacked_areas`,
`confidence_bands`, `baseline_areas`, `violins`, `box_plots`, `stem_dots`, `short_bars`, `marks_outside`,
`marker_chart`, `bar_chart`, `stem_chart`, `line_chart`), each graph until
one finishes it (`short_bars` and `marks_outside` only clear a graph's
marks; `confidence_bands` only adds the bands' edges); `--debug` reports how many graphs each step finished. In this
order:

```mermaid
flowchart TD
    G[a graph and the page's paths] --> AR{stacked areas?<br/>areas.py}
    AR -->|yes| OUT[symbols of the graph]
    AR -->|no| VI{violins?<br/>boxes.py}
    VI -->|yes| OUT
    VI -->|no| BX{box plots?<br/>boxes.py}
    BX -->|yes| OUT
    BX -->|no| MK{markers?}
    MK -->|markers on stems| ST[stems.py]
    MK -->|no markers| BA{bars?<br/>bars.py}
    BA -->|yes| GL[group labels, unnamed bars<br/>text/grouplabels.py]
    GL --> OUT
    BA -->|no| SM{stems?<br/>stems.py}
    SM -->|yes| OUT
    SM -->|no| LN[line vertices<br/>lines.py]
    LN --> OUT
    ST --> OUT
```

(`assemble.add_bars_and_lines` also handles graphs with two scales, where
bars and markers may share one plot.)

## The files

| File | What it does |
|---|---|
| `__init__.py` | The interface: `find_bars`, `find_line_series`, `find_stems`, `find_boxes`, `find_violins`, `BOX_SHAPES` and `find_stacked_areas`. |
| `bar_shapes.py` | The shapes a bar is drawn as: filled or outlined rectangles (rounded tops by curves or straight pieces, outlines left open), thick strokes; the sizes bars are told apart by. |
| `bar_ranges.py` | Bars that do not stand on the baseline: floating columns, waterfall steps, time and signed ranges, floating stacks, spans (timelines), stacked segments. |
| `bars.py` | Bars of bar charts and histograms, upright and horizontal (`find_bars`; the shapes and forms above). Covers filled, outlined, hanging (down from the lowest line), rounded and stacked bars, thick strokes drawn as bars, and floating stacks of horizontal bars that stand on nothing (diverging Likert charts). Each bar is a point at the middle of its far end; a floating stack's segments also record their near end (`base_x`), and their `x_coord` is written as the range `"min,max"`. Bands and inner frames are not bars. |
| `lines.py` | The vertices of data lines: stroked polylines, lines drawn as filled outlines or as chains of dashes, joined across gaps and put on a common grid; arrowheads and smoothing. Each vertex is a point; a staircase (step line, survival curve, outlined histogram) gives one point per level or bin (`step_points`); series take their names from line legends. |
| `boxes.py` | Box plots: boxes, medians and whiskers (each box gives five points: minimum, lower quartile, median, upper quartile and maximum), boxes of no length, and violins: with inner boxes, or drawn as a body, a bar and marks across it, standing or lying (`find_plain_violins`). Candidate boxes look up their strokes by sorted position. |
| `strokemarks.py` | Short straight strokes that are points of their own (`tick`): censor ticks across a step line in its colour, and the ticks of a rug or event plot. |
| `stems.py` | Stem (lollipop) plots: upright strokes from the baseline to a marker. |
| `ridges.py` | Ridgeline (joy) plots: a curve per category over its own baseline up a category axis; each corner's height over its baseline in units of the spacing (`ridge`). |
| `finance.py` | Candlestick and OHLC charts: a day's high-low stroke with a body (open to close) or with open and close ticks; `candle-*` and `ohlc-*` points. |
| `areas.py` | Stacked area charts: the bands' top edges sampled at their vertices, each band's bottom recorded as `base_y` (the `y_base` column). Confidence bands (a lone band round a line): both edges, `band-upper` and `band-lower`. Areas filled down to one baseline and drawn over one another (`find_baseline_areas`, step `baseline_areas`): each top, beside the graph's markers. |
| `valuecol.py` | A column of numbers right of a horizontal bar chart, one level with each category: a point per category whose x is the printed number, named by `--value-name` or the column's heading. |
| `reflines.py` | Dashed level or upright lines across a plot named by a legend sample of their colour, width and dash pattern, or (a line unlike any other) by the words written along it: reference levels, two points each. |
| `line_legend.py` | The legend of a line chart: each line sample named by the text beside it, each series matched to its sample (`legend_for_lines`). |
| `common.py` | Thresholds the chart readers share. |
| `assemble.py` | `add_bars_and_lines`, called once per page by the pipeline: for each graph, the steps of `CHART_STEPS` - the readers above in turn (only the paths near the graph), the squares that are short bars, bars under line series in a graph with two scales, line vertices and their legend names, and reference lines. |
| `assembly.py` | What the chart steps of a page share: `Assembly` (the graphs, symbols, paths and texts, each graph's markers and bars, the paths near each plot, the line series named so far; `add_line_points`, `share_line_names`) and `Chart` (one graph as the steps see it). |
| `line_naming.py` | Lines named or set apart before a chart is read: by line samples of a legend read first (`legend_named_lines`), by a word beside them (`text_tagged_lines`), legends of swatches (`swatch_keys`), lines joining markers (`mark_grid`, `joins`), lines inside a confidence band (`in_band`). |

## Related modules outside this directory

- `text/grouplabels.py`: a second row of labels naming groups of bars; categories standing for sets of groups; axes that name only every k-th bar, whose other bars get an empty x.
- `charts/colourbar.py`: colour bars found beside graphs and colours read off them (`colour_bars`, `bar_value`, `graph_bar`, `value_name`, markers valued by colour: `heatmap_values`).
- `charts/heat_tiles.py`: heat maps' tiles (rectangles, hexbin hexagons or picture cells) valued against a colour bar, framed and numbered cells (`add_heat_tiles`, `add_number_cells`).
- `charts/errbars.py`: error bars and capped bars drawn without a marker.
