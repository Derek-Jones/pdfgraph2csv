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
    G --> s0[strip_sides<br/>pairing.py]
    s0 --> s1[lined_axes<br/>pairing.py]
    s1 --> s2[corner_pairs<br/>pairing.py]
    s2 --> s3[stacked_panels<br/>sharing.py]
    s3 --> s4[row_panels<br/>sharing.py]
    s4 --> s5[crossing_pairs<br/>pairing.py]
    s5 --> s6[pair_graphs<br/>pairing.py]
    s6 --> s7[twin_graphs<br/>twins.py]
    s7 --> s8[panel_graphs<br/>shared_panels.py]
    s8 --> s9[stacked_band_graphs<br/>bands.py]
    s9 --> s10[same_plot_graphs<br/>panels.py]
    s10 --> s11[broken_axis_graphs<br/>broken.py]
    s11 --> s12[facet_graphs<br/>facets.py]
    s12 --> s13[row_scale_graphs<br/>sharing.py]
    s13 --> s14[frame_twin_graphs<br/>sharing.py]
    s14 --> s15[strip_cell_graphs<br/>sharing.py]
    s15 --> s16[grid_cell_graphs<br/>sharing.py]
    s16 --> s16b[twin_rows<br/>twins.py]
    s16b --> s17[unread_scale_graphs<br/>unread.py]
    s17 --> s18[no_table_graphs<br/>nongraphs.py]
    s18 --> s19[resolve_graphs<br/>resolve.py]
    s19 --> R[graphs]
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
| `pairing.py` | Pairing x and y axes. Steps: `strip_sides` (an axis set off from its plot by a facet strip moved to the plot's side), `lined_axes` (axes with lines preferred), `corner_pairs` (axes meeting at a corner, an axis borrowed along a row or column when it shares the scale), `crossing_pairs` (axes crossing inside the plot) and `pair_graphs` (each pair a graph with its plot box). |
| `sharing.py` | Panels sharing another panel's axis. Steps: `stacked_panels` (panels stacked on the bottom one's x axis), `row_panels` (a row of panels on the first one's y axis) and `row_scale_graphs` (small multiples on one y scale). |
| `twins.py` | Step `twin_graphs`: graphs of one plot with two scales (a second y axis on the right, a second x axis on top) joined into one; graphs put in reading order. Step `twin_rows`: every panel of a row given both scales when their numbers stand at the row's two ends. |
| `bands.py` | Step `stacked_band_graphs`: one frame divided by full-width rules into bands, each with a y scale of its own on the frame's left or right side (w11093-031): a graph per band on the shared x axis. |
| `unread.py` | Step `unread_scale_graphs`: a numeric axis meeting at a corner a row of ticks whose labels cannot be read makes a graph whose unread axis reads NA (output keeps it only for a scatter plot of more than four points). |
| `shared_panels.py` | Step `panel_graphs`: small multiples framed, or drawn open, between a column's x axis and a row's y axis; facet strips trimmed off. |
| `panels.py` | Step `same_plot_graphs` (one plot found twice kept once). |
| `broken.py` | Step `broken_axis_graphs`: a plot with a broken y axis drawn as two plots stacked on one x axis, with break marks across both ends of the gap, read as one graph on a piecewise scale. |
| `facets.py` | Step `facet_graphs`: facet grids of light strips (ggplot2's `facet_grid`), their columns and rows named by strips; a graph for every cell, tagged with its grid and the strips' names. Also, run from the pipeline once titles are known: `under_named_rows` (panels titled by the words under them) and `strip_named_panels` (panels named by strips outlined darker). |
| `lattice.py` | `find_lattices` (run from the pipeline after the titles): lattices judged top down - blocks of panels lined up in rows and columns, of one figure and plotting style, are one graph when strips, titles, numbers or descriptions name the panels apart and the panels share their scales as a facet grid's do (y along each row, x along each column); else each panel stays a graph of its own, named by its strips. |
| `lattice_pairs.py` | How two neighbouring panels of a lattice agree: labels, scales, descriptions and strips, graded along x and y. |
| `lattice_names.py` | What tells the panels of a lattice apart (`panels_identity`): strips, letters, headings, titles, descriptions, or their places alone. |
| `panel_headings.py` | Lines of words over a row of panels: a line over each and a heading over each group (`paired_headings`), the same headings for the panels under the groups (`headings_above`), a line centred over each (`row_lines`); read by `lattice.py`. |
| `lookup.py` | Graphs once built: reading order, turned graphs (frames of text and symbols), plot backgrounds, which graph a symbol belongs to (`graph_for_symbol`), clipping to graphs, and forgetting a page's graphs. |
| `figures.py` | The composite structures a page's graphs form, as records of their own: panel grids, broken axes, twin scales and insets (`page_figures`). |
| `invariants.py` | What must hold of a page's graphs once they are built, and what should. |
| `cell_tables.py` | Tables ruled cell by cell, their cells holding words: graphs found in them are dropped (`nongraphs.py`). |
| `nongraphs.py` | Rejecting 'graphs' that are not graphs. |
| `plotboxes.py` | Plot boxes: the regions of a page that look like plots, found from the drawing alone, before any axis is paired - the most reliable evidence a PDF holds of where its plots are. |
| `radial.py` | Charts with no x and y axes: polar plots (angles labelled in degrees round a ring, radii along a spoke), radar (spider) charts (categories at the ends of spokes, values out from the centre), ternary plots (three scales on the sides of a triangle, each point a composition) and parallel coordinates (upright axes side by side, each with a scale of its own and a name, records drawn as lines across them). |
| `resolve.py` | The last graph step: the graphs the steps propose, made one consistent set. |
| `timeline.py` | Event timelines: a line with dated ticks and a named event at each. |
| `twin_axes.py` | Graphs with a scale on both sides (no option needed). |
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
