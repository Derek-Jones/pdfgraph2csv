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
- the missing-value probes and the line and bar probes;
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

## Using the results

There are two ways to give pdfgraph2csv the new profiles:

- pass them on each run: `pdfgraph2csv.py --producers DIR/pdf-habits.json ...`;
- copy `pdf-habits.json` and `pdf-habits-details.json` into `pdfpoints/producers/`, where they replace the shipped profiles.

`--producers none` runs pdfgraph2csv without any profiles.
