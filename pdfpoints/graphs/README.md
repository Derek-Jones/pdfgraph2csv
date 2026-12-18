# graphs — building graphs from axes

A graph is a dict (`model.Graph`). It holds:

- its plot box `rect`;
- its axes: `x`, `y` and, for a plot with two scales, `x2` or `y2`;
- once described, its title, figure, caption and drawing program;
- `made_by`, the steps that chose its pair of axes and made or remade it.

`build_page_graphs(axes, paths, texts, boxes, debug, page=page)` is the
package's interface, called from `pipeline.find_page_graphs`.

## How graphs are built

The steps of building graphs are kept in the list `GRAPH_STEPS` in
`__init__.py`. They run in order on one search (`GraphSearch`). Each step
changes the search's x and y axes, its pairs of axes or its graphs.

```mermaid
flowchart TD
    A[axes from axes/] --> G[GraphSearch<br/>x axes, y axes, pairs, graphs]
    G --> s1[lined_axes<br/>pairing.py]
    s1 --> s2[corner_pairs<br/>pairing.py]
    s2 --> s3[stacked_panels<br/>sharing.py]
    s3 --> s4[row_panels<br/>sharing.py]
    s4 --> s5[crossing_pairs<br/>pairing.py]
    s5 --> s6[pair_graphs<br/>pairing.py]
    s6 --> s7[twin_graphs<br/>twins.py]
    s7 --> s7a[stacked_band_graphs<br/>bands.py]
    s7a --> s8[panel_graphs<br/>producers/habits/r.py]
    s8 --> s9[same_plot_graphs<br/>panels.py]
    s9 --> s9a[broken_axis_graphs<br/>broken.py]
    s9a --> s9b[facet_graphs<br/>facets.py]
    s9b --> s10[row_scale_graphs<br/>sharing.py]
    s10 --> s10a[grid_cell_graphs<br/>sharing.py]
    s10a --> s10b[unread_scale_graphs<br/>unread.py]
    s10b --> s11[no_table_graphs<br/>graphs/nongraphs.py]
    s11 --> R[graphs]
    R -.questions answered by.-> L[lookup.py<br/>reading order, turned graphs,<br/>backgrounds, graph of a symbol]
```

The first steps choose pairs of axes (an x and a y axis). `pair_graphs`
turns each pair into a graph with its plot box. The later steps join,
split or drop graphs. `--debug` prints the axes, pairs and graphs after
each step that changes them, and the reason a graph was dropped.

## The files

| File | What it does |
|---|---|
| `__init__.py` | The interface: `GraphSearch`, the list `GRAPH_STEPS` (each a `rules.Step`), `build_page_graphs` (which tags pairs and graphs with the steps that made them) and the step `no_table_graphs`, which applies `nongraphs.drop_tables`. |
| `pairing.py` | Pairing x and y axes. Steps: `lined_axes` (axes with lines preferred), `corner_pairs` (axes meeting at a corner, an axis borrowed along a row or column when it shares the scale), `crossing_pairs` (axes crossing inside the plot) and `pair_graphs` (each pair a graph with its plot box). |
| `sharing.py` | Panels sharing another panel's axis. Steps: `stacked_panels` (panels stacked on the bottom one's x axis), `row_panels` (a row of panels on the first one's y axis) and `row_scale_graphs` (small multiples on one y scale). |
| `twins.py` | Step `twin_graphs`: graphs of one plot with two scales (a second y axis on the right, a second x axis on top) joined into one; graphs put in reading order. |
| `bands.py` | Step `stacked_band_graphs`: one frame divided by full-width rules into bands, each with a y scale of its own on the frame's left or right side (w11093-031): a graph per band on the shared x axis. |
| `unread.py` | Step `unread_scale_graphs`: a numeric axis meeting at a corner a row of ticks whose labels cannot be read makes a graph whose unread axis reads NA (output keeps it only for a scatter plot of more than four points). |
| `panels.py` | Small multiples. Steps: `panel_graphs` (panels framed, or drawn open, between a column's x axis and a row's y axis) and `same_plot_graphs` (one plot found twice kept once). |
| `broken.py` | Step `broken_axis_graphs`: a plot with a broken y axis drawn as two plots stacked on one x axis, with break marks across both ends of the gap, read as one graph on a piecewise scale. |
| `facets.py` | Step `facet_graphs`: facet grids of light strips (ggplot2's `facet_grid`), their columns and rows named by strips; a graph for every cell, tagged with its grid and the strips' names. Also, run from the pipeline once titles are known: `under_named_rows` (panels titled by the words under them) and `strip_named_panels` (panels named by strips outlined darker). |
| `lattice.py` | `find_lattices` (run from the pipeline after the titles): lattices judged top down - blocks of panels lined up in rows and columns, of one figure and plotting style, are one graph when strips, titles, numbers or descriptions name the panels apart and the panels share their scales as a facet grid's do (y along each row, x along each column); else each panel stays a graph of its own, named by its strips. |
| `lookup.py` | Graphs once built: reading order, turned graphs (frames of text and symbols), plot backgrounds, which graph a symbol belongs to (`graph_for_symbol`), clipping to graphs, and forgetting a page's graphs. |
| `common.py` | Thresholds the steps share. |

## Related modules outside this directory

- `graphs/nongraphs.py` rejects "graphs" that are not graphs: running text, ruled tables, grids of numbers and boxes of filled-in forms.
- `text/titles.py` finds titles and figure captions.
- `graphs/twin_axes.py` decides which scale each series of a two-scale graph uses.
- `graphs/timeline.py` finds event timelines (dated ticks on a line, no scale, no y axis), called from `stages/graphs.py` after the graph steps; a graph found along a timeline's line gives way, and the chart step `timeline_events` writes one point per tick.
- `graphs/radial.py` finds the charts with no x and y axes: polar plots, radar charts, ternary plots and parallel coordinates (called from the pipeline, not a graph step); `polar.py`, `ternary.py` and `parallel.py` find each kind, `radial_common.py` holds their records and `radial_rows.py` reads them into rows.

## Adding a step

Write a function that takes the `GraphSearch` and changes `s.pairs` or
`s.graphs`. Give it a docstring naming the PDF that needed it, and add it
to `GRAPH_STEPS` at its place in the order. The record of why each graph
exists (`PDFPOINTS_WHY`) then names it for the graphs it makes.
