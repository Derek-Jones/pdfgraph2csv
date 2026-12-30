# charts — reading charts that have no markers

Some graphs have no marker symbols: bar charts, histograms, line charts,
box plots, violins, stem plots and stacked area charts. Their data points
are read from the drawing itself. Each module reads one kind of chart and
returns symbol dicts (`model.Symbol`) shaped like markers. Each such
symbol has a shape (`bar`, `line`, `area`, `stem`, `box-median`, …), a
centre that becomes the reported position, a size and a colour. Those
symbols are then named, labelled and mapped like any marker.

The readers are called from `assemble.add_bars_and_lines`, graph by graph,
through the named steps of `assemble.CHART_STEPS` (`timeline_events`, `arrows`, `beans`, `violins`, `ridgelines`, `density_medians`, `stacked_areas`, `confidence_bands`, `baseline_areas`, `letter_values`, `box_plots`, `price_days`, `stem_dots`, `short_bars`, `marks_outside`, `marker_chart`, `bar_chart`, `stem_chart`, `line_chart`), each graph until
one finishes it (`short_bars` and `marks_outside` only clear a graph's
marks; `confidence_bands` only adds the bands' edges); `--debug` reports how many graphs each step finished. In this
order:

```mermaid
flowchart TD
    G[a graph and the page's paths] --> TE{timeline events?}
    TE -->|no| ARW{arrows?<br/>arrows.py}
    ARW -->|no| BE{beans?<br/>beans.py}
    BE -->|no| VI{violins?<br/>boxes.py, violin_outlines.py}
    VI -->|no| RI{ridgelines?<br/>ridges.py}
    RI -->|no| DM{medians on rows<br/>of densities?<br/>assemble.py}
    DM -->|no| AR{stacked areas?<br/>areas.py}
    AR -->|no| CB[confidence bands added<br/>areas.py]
    CB --> BL{areas on one baseline?<br/>areas.py}
    BL -->|no| LV{letter values?<br/>letters.py}
    LV -->|no| BX{box plots?<br/>boxes.py}
    BX -->|no| PD{price days?<br/>finance.py}
    PD -->|no| SD{dots on stems?<br/>stems.py}
    SD -->|no| SB[short bars, marks outside cleared]
    SB --> MK{markers?<br/>marker_chart}
    MK -->|no| BA{bars?<br/>bars.py}
    BA -->|yes| GL[group labels, unnamed bars<br/>text/grouplabels.py]
    BA -->|no| SM{stems?<br/>stems.py}
    SM -->|no| LN[line vertices<br/>lines/]
    TE & ARW & BE & VI & RI & AR & BL & LV & BX & PD & SD & MK & SM -->|yes| OUT[symbols of the graph]
    GL --> OUT
    LN --> OUT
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
| `lines/` | The vertices of data lines: stroked polylines, lines drawn as filled outlines or as chains of dashes, joined across gaps and put on a common grid; arrowheads and smoothing. Each vertex is a point; a staircase (step line, survival curve, outlined histogram) gives one point per level or bin (`step_points`); series take their names from line legends. |
| `boxes.py` | Box plots: boxes, medians and whiskers (each box gives five points: minimum, lower quartile, median, upper quartile and maximum) and boxes of no length. Candidate boxes look up their strokes by sorted position. |
| `violins.py` | Violins with inner boxes (`find_violins`), or drawn as a body, a bar and marks across it, standing or lying (`find_plain_violins`). |
| `frame.py` | `Frame`: a plot as its upright charts see it. A lying chart is read with x and y exchanged and its points turned back, so each reader is written once. |
| `bar_rules.py`, `bar_ranges.py` | What the bar reader asks of a rectangle: grid lines, frames, backgrounds, legend boxes; bars of no length; time ranges. |
| `strokemarks.py` | Short straight strokes that are points of their own (`tick`): censor ticks across a step line in its colour, and the ticks of a rug or event plot. |
| `stems.py` | Stem (lollipop) plots: upright strokes from the baseline to a marker. |
| `ridges.py` | Ridgeline (joy) plots: a curve per category over its own baseline up a category axis; each corner's height over its baseline in units of the spacing (`ridge`). |
| `finance.py` | Candlestick and OHLC charts: a day's high-low stroke with a body (open to close) or with open and close ticks; `candle-*` and `ohlc-*` points. |
| `areas.py` | Stacked area charts: the bands' top edges sampled at their vertices, each band's bottom recorded as `base_y` (the `y_base` column). Confidence bands (a lone band round a line): both edges, `band-upper` and `band-lower`. Areas filled down to one baseline and drawn over one another (`find_baseline_areas`, step `baseline_areas`): each top, beside the graph's markers. |
| `valuecol.py` | A column of numbers right of a horizontal bar chart, one level with each category: a point per category whose x is the printed number, named by `--value-name` or the column's heading. |
| `reflines.py` | Dashed level lines across a plot, unlike any other there, named by the words written along them: reference levels, two points each. And curves drawn dashed over bars. |
| `line_legend.py` | The legend of a line chart: each line sample named by the text beside it, each series matched to its sample (`legend_for_lines`). |
| `legend_blocks.py` | Legends found as a whole: a column or row of symbols, a short name at the same place beside each. Used when lines are read (`expected_lines.py`) and when series are named (`naming/legend/blocks.py`). |
| `expected_lines.py` | The lines a legend names that no chart step has written, found by their sample's colour, width and dash pattern. |
| `arrows.py` | Arrow charts: each category's change drawn as a horizontal arrow, a stroked line from the old value to the new with a filled triangle heading it (technology-and-development-exploration-data-031's Herfindahl-Hirschman indices, each from a technology's first year to its last). |
| `beans.py` | Bean plots of two halves (R's beanplot, side="both"): two filled densities meeting on one upright middle line, one category's to each side, a level line in each half from the middle (its mean, by default), and a dotted line across the plot (Mohamed_Rakha_PhD-101's nine plots: "Classical" grey, "Realistic" yellow; axes.inside_names finds their categories). |
| `colour_key.py` | Heat maps drawn as pictures whose colour key names ranges: a colour bar drawn as a picture, a label beside each stretch of it ("3+", "2.50178 to 3", ... "0.5089 to 1.00712"), and a picture filling the plot whose pixels are read against it (variability-ibm-2006-002's tolerance map of I-V space). Each pixel block of the map becomes a tile whose value is the label of the stretch of the key its colour matches. |
| `colourbar.py` | Heat maps: colour bars found and read (their tiles: charts.heat_tiles). |
| `eligible.py` | Which symbols may be a graph's data points: near it (or drawn in it) and of a marker's size. Asked by chart recognition (stages/charts.py: whether a graph has markers of its own) and by naming and output alike, so the decision lives here, below them all (it was in output/rows.py, which recognition then had to import). |
| `errbars.py` | Error bars (option --errbars). |
| `heat_tiles.py` | Heat maps' tiles: rectangles (heat_tiles), hexbin hexagons (hex_tiles) and the cells of a picture (image_tiles) of a graph with a colour bar, each valued by its colour on the bar (charts.colourbar); framed cells and cells holding printed numbers (add_number_cells). add_heat_tiles runs them for a page. |
| `letters.py` | Letter-value plots (seaborn's boxenplot): each category a stack of filled boxes centred on it, each half as wide as the one under it - the fourths, eighths, sixteenths, ... of the data - with a line across the widest at the median (vub-tr-soft-20-08-006's Figures 3 and 4: the widest box 54 pt, then 27, 13.5, ... down to 0.1 pt). |
| `samples.py` | Legend line samples: the short level pieces drawn beside a legend's names - strokes, filled dashes and dots, thin bands, round-capped strokes converted to outlines - recognised once for the line legends (charts.line_legend) and the marker legends (naming.legend.keys). |
| `violin_outlines.py` | Violins drawn as outlines alone: no inner box, no bar (ggplot2's geom_violin, filled white, over a category x axis: Krueger_PhD-066's seven violins, a dot each for its median); dodged by a fill, lying on a category y axis (coord_flip), or standing on a number x axis (gg-tests geom-violin). |
| `common.py` | Thresholds the chart readers share. |
| `assemble.py` | `add_bars_and_lines`, called once per page by the pipeline: for each graph, the steps of `CHART_STEPS` - the readers above in turn (only the paths near the graph), the squares that are short bars, bars under line series in a graph with two scales, line vertices and their legend names, and reference lines. |
| `marker_charts.py` | The chart steps for graphs of markers, box plots, violins and short bars. |
| `assembly.py` | What the chart steps of a page share: `Assembly` (the graphs, symbols, paths and texts, each graph's markers and bars, the paths near each plot, the line series named so far; `add_line_points`, `share_line_names`) and `Chart` (one graph as the steps see it). |
| `line_naming.py` | Lines named or set apart before a chart is read: by line samples of a legend read first (`legend_named_lines`), by a word beside them (`text_tagged_lines`), legends of swatches (`swatch_keys`), lines joining markers (`mark_grid`, `joins`), lines inside a confidence band (`in_band`). |

## Related modules outside this directory

- `text/grouplabels.py`: a second row of labels naming groups of bars; categories standing for sets of groups; axes that name only every k-th bar, whose other bars get an empty x.
- `charts/colourbar.py`: colour bars found beside graphs and colours read off them (`colour_bars`, `bar_value`, `graph_bar`, `value_name`, markers valued by colour: `heatmap_values`).
- `charts/heat_tiles.py`: heat maps' tiles (rectangles, hexbin hexagons or picture cells) valued against a colour bar, framed and numbered cells (`add_heat_tiles`, `add_number_cells`).
- `charts/errbars.py`: error bars and capped bars drawn without a marker.
