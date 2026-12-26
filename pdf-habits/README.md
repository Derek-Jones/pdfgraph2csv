# pdf-habits

`pdf-habits.sh` measures the habits of the PDF creation tools installed on a computer, and writes the producer profiles that pdfgraph2csv reads. Habits include:

- how accurately a tool writes the data points of a graph;
- which points it drops, or draws twice;
- what in a PDF identifies it.

Each tool found draws probe graphs of known data. The PDFs are then measured by an independent extractor (pikepdf) and read by pdfgraph2csv in its habit mode (`--habits`). The known data, the measurements and pdfgraph2csv's reading are compared.

## Requirements

- bash 3.2 or later, on Linux or macOS.
- Python 3 with pikepdf.
- pdfgraph2csv. By default the script uses the `pdfgraph2csv.py` beside it or in its parent directory, so it runs as unpacked from the pdfgraph2csv package. Otherwise it uses the one on PATH, or the one given with `--pdfgraph2csv`.
- The drawing tools to be probed: matplotlib, R, gnuplot, LaTeX, LibreOffice and others. A tool that is missing is recorded as skipped and never stops the run. `pdf-habits.sh --list` shows every step, what it needs and whether it is found.

The helper scripts are embedded in `pdf-habits.sh` and written to `DIR/_build/src` when it runs:

- probes.py, extract.py, analyse.py, variants.py and run_p2c.py;
- a copy of make-test-pdfs.sh, which does the drawing (`--maker FILE` uses another copy).

## Use

    pdf-habits.sh                      # probe every tool found; results in ./pdf-habits-out
    pdf-habits.sh matplotlib ggplot2   # only these steps
    pdf-habits.sh -o run1 --keep       # keep the probe PDFs, for a later --analyse run1
    pdf-habits.sh --format human       # also print the human report on standard output
    pdf-habits.sh --merge pdf-habits.json   # merge this machine's results into an existing configuration

`pdf-habits.sh --help` describes every option. By default the run includes:

- post-processing every probe PDF (`--no-post` turns it off);
- the missing-value probes, the line and bar probes and the tick probes (`--no-ticks` leaves the last out);
- a loop check: pdfgraph2csv reads the probes again with the configuration just written.

## Output

Everything goes in the working directory (`-o DIR`, default `./pdf-habits-out`). Nothing is printed on standard output unless `--format` is given.

- `report.txt` and `report.json`: the human and the JSON report. They give accuracy per route, habits, fingerprints, what could not be measured, and the loop check.
- `pdf-habits.json`: the producer configuration that pdfgraph2csv reads. `--config-out FILE` writes it elsewhere.
- `pdf-habits-details.json`: everything else measured. pdfgraph2csv reads only its post-processor and fingerprint entries.
- `pdf-habits.schema.json` and `pdf-habits-details.schema.json`: the JSON schemas of the two files.
- `env.json`: the machine, the OS, the tool versions and the pdfgraph2csv version.
- `catalog.tsv`: one line per probe PDF.
- `measure/`, `p2c/`, `p2c-loop/`, `probes/` and `logs/`: the measurements, pdfgraph2csv's readings, the probe data and the logs.

## Drawing forms

Besides what a tool does to the points, the extractor counts drawing forms that some tools write and pdfgraph2csv has to read in a way of their own. Each found in a route's PDFs is a habit of that route, with its counts in the details file (`habit_details`) and a section of report.txt:

- `glyph_forms`: Type 3 glyphs beyond a font's 256 codes drawn as forms named `F1-Font-glyph` (matplotlib up to 3.6).
- `glyph_per_tm`: runs of single glyphs, each placed by a text matrix of its own (LibreOffice's turned text).
- `tj_single_glyphs`: TJ arrays of three single glyphs or more, moved apart (cairo's hinting, kerned labels).
- `plus_outlines`: plus and cross markers drawn as one filled outline of 12 corners (LibreOffice; Chrome and LibreOffice Draw from SVG).
- `zero_length_strokes`: stroked paths of no length, drawn as dots by their caps (R's ticks with `tcl = 0`).
- `page_background`: a filled rectangle covering the page.
- `control_codes`: text in a simple TrueType font shown with codes below 32, a subset renumbered from 1 (LibreOffice); `without_tounicode` counts the text that has no ToUnicode map to read it by.

A form is reported only where the probes draw it. The tick probes hold turned labels and, for base R, ticks of no length; no probe holds letters beyond ASCII, so `glyph_forms` shows only where a tool writes them anyway. pdf-stress bundles find the rest.

## The true scale

Every accuracy is measured against the scale the known points give, fitted to their markers. A marker's box centre is not always its data point: a triangle or a star is drawn about its own middle, up to 0.6 pt away. So the fit takes the markers whose centre is not in doubt as its reference (the circles at the axis limits, and any shape that looks the same turned half round), and gives every other shape an offset of its own. A shape of doubtful centre that is drawn only once is not judged (`lone_shape` in report.json).

A converter may move one of these shapes: plotly's circles stand 0.42 pt off after Inkscape 1.2, where its squares, diamonds, crosses and tick marks all agree. So where the reference shapes differ by more than 0.05 pt, the largest group that agrees is the reference, if it is three shapes or more and most of them. The other shapes get an offset like any other. The marker offsets in the configuration are judged the same way, over all the probe graphs of a route: one graph holds too few symbols to tell.

Until 2026-12-24 the commonest shape was the reference. Where that was a star or a triangle, the y scale was up to 0.24 pt off; `max_error_pt`, `tolerance_pt` and `digits_kept_unit_axis` of earlier configurations carry that error, and need a new run.

## Ticks and scale

pdfgraph2csv reads its scale from the tick marks and their labels, so a tick off its place puts every value off. For each route the "Ticks and scale" section of report.txt, and `ticks` in the details file, give:

- the tick error: each tick mark's place, less the true place of its value;
- the scale error: how far off a value is when read through the ticks, in points at the page and as a share of the axis;
- the same for the scale pdfgraph2csv fitted, and the labelled ticks it missed;
- how well the markers fix the true scale (`reference_pt`). An axis whose tick error is under four times that is not judged.

The tick marks are found in the page's strokes, not in pdfgraph2csv's reading. Their values are the numbers of the labels, as pdfgraph2csv's parser reads them, and must step evenly; an axis whose labels do not is counted as not measured. An axis drawn without tick marks, as in Excel's charts through LibreOffice, is measured by the centres of its labels, which pdfgraph2csv takes for ticks. Those are kept apart (`label_centre_error_pt`).

Three habits come from these, for errors of 0.01 pt or more:

- `ticks_off_data`: the tick marks are off by over half the marker accuracy.
- `ticks_snapped`: the ticks lie on a device step coarser than the markers'.
- `scale_from_ticks_worse`: the scale, not the markers, limits the values read.

### The tick probes

Seven small graphs whose ticks and labels are given to the tool, so their places are known without reading them:

| Graph | Axes |
|---|---|
| `labels` | no tick marks; x labels of one to four digits, y labels with a minus |
| `turned45`, `turned90` | the same, the x labels turned as the tool turns them |
| `years` | no tick marks; 2001 to 2010 on an axis from 2000.5 to 2010.5 |
| `inward` | tick marks into the plot |
| `crossing` | tick marks 2 pt wide across the axis line, or the nearest the tool has |
| `grid` | no tick marks, grid lines at the labels |

The "Tick probes" section of report.txt gives, per route and graph, how far off the scale pdfgraph2csv reads is, and how the x labels are set: `centred` on their places, held by an end (`ends_at`, `starts_at`), or `offset`. "not read" means that pdfgraph2csv found no graph there. A `*` marks an axis where the tool drew ticks of its own: Excel, PowerPoint and Calc cannot be given a list of ticks. The habit `labels_not_centred` is given to a route whose level x labels are not centred.

Swift Charts draws these graphs with its own ticks.

pdfgraph2csv uses two of these figures, written to pdf-habits.json for each route:

- `tick_accuracy_pt`, how far off the tick marks are: the digits it writes and the uncertainties in its JSON output allow for it, and it warns where the ticks are the limit;
- `label_shifts`, how far off the labels are where there are no tick marks, as a share of the text's size, for level x and y labels and x labels turned 45 and 90 degrees: it takes this off the scale. The shift depends on the font, so the font is written with it (`font`; empty where the text is drawn as shapes) and the figure is used for that font only.

The direct PDF writer checks all this on every run: it draws one series as triangles, and one axis with its ticks 0.25 pt off, and the report says PASS only when both are found exactly.

## Using the results

There are two ways to give pdfgraph2csv the new profiles:

- pass them on each run: `pdfgraph2csv.py --producers DIR/pdf-habits.json ...`;
- copy `pdf-habits.json` and `pdf-habits-details.json` into `pdfpoints/producers/`, where they replace the shipped profiles.

`--producers none` runs pdfgraph2csv without any profiles.
