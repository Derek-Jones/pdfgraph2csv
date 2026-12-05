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
    s7 --> s8[panel_graphs<br/>panels.py]
    s8 --> s9[same_plot_graphs<br/>panels.py]
    s9 --> s9b[facet_graphs<br/>facets.py]
    s9b --> s10[row_scale_graphs<br/>sharing.py]
    s10 --> s11[no_table_graphs<br/>graphs/nongraphs.py]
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
| `__init__.py` | The interface: `GraphSearch`, `GraphStep`, the list `GRAPH_STEPS`, `build_page_graphs` (which tags pairs and graphs with the steps that made them) and the step `no_table_graphs`, which applies `nongraphs.drop_tables`. |
| `pairing.py` | Pairing x and y axes. Steps: `lined_axes` (axes with lines preferred), `corner_pairs` (axes meeting at a corner, an axis borrowed along a row or column when it shares the scale), `crossing_pairs` (axes crossing inside the plot) and `pair_graphs` (each pair a graph with its plot box). |
| `sharing.py` | Panels sharing another panel's axis. Steps: `stacked_panels` (panels stacked on the bottom one's x axis), `row_panels` (a row of panels on the first one's y axis) and `row_scale_graphs` (small multiples on one y scale). |
| `twins.py` | Step `twin_graphs`: graphs of one plot with two scales (a second y axis on the right, a second x axis on top) joined into one; graphs put in reading order. |
| `panels.py` | Small multiples. Steps: `panel_graphs` (panels framed, or drawn open, between a column's x axis and a row's y axis) and `same_plot_graphs` (one plot found twice kept once). |
| `facets.py` | Step `facet_graphs`: facet grids (ggplot2's `facet_grid`), their columns and rows named by strips; a graph for every cell, tagged with its grid and the strips' names (one graph in the CSV, categories written "category,column,row"). Also `unnamed_facet_grids` (run from the pipeline once titles are known): untitled facet panels side by side without strips, on the first one's y scale, one graph with the panels numbered ("category,2"). |
| `lookup.py` | Graphs once built: reading order, turned graphs (frames of text and symbols), plot backgrounds, which graph a symbol belongs to (`graph_for_symbol`), clipping to graphs, and forgetting a page's graphs. |
| `common.py` | Thresholds the steps share. |

## Related modules outside this directory

- `graphs/nongraphs.py` rejects "graphs" that are not graphs: running text, ruled tables, grids of numbers and boxes of filled-in forms.
- `text/titles.py` finds titles and figure captions.
- `graphs/twin_axes.py` decides which scale each series of a two-scale graph uses.
- `graphs/radial.py` finds and reads the charts with no x and y axes: polar plots, radar charts, ternary plots and parallel coordinates (called from the pipeline, not a graph step).

## Adding a step

Write a function that takes the `GraphSearch` and changes `s.pairs` or
`s.graphs`. Give it a docstring naming the PDF that needed it, and add it
to `GRAPH_STEPS` at its place in the order. The record of why each graph
exists (`PDFPOINTS_WHY`) then names it for the graphs it makes.
