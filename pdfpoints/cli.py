"""Command-line interface: argument parsing and CSV output.
"""

from __future__ import annotations

import argparse
import contextlib
import csv
import math
import os
import sys
import time

from .context import SETTINGS
from .read.memory import release, set_memory_limit
from .thresholds import apply_overrides
from .pipeline import extract
from .output.meta import RunInfo
from .output import jsonout
from typing import Any, Callable, Mapping, TYPE_CHECKING

if TYPE_CHECKING:
    from .output.rows import Row
    from .output.meta import MetaRecord


# The --help text, as README.md gives it (tests/run_tests.sh checks that the
# two agree): written out rather than laid out by argparse, whose layout
# depends on the Python version and the terminal's width.
HELP = """\
usage: pdfgraph2csv.py [--debug] [--decimal-comma] [--digits N] [--dir DIR] [--errbars] [--exclude-legend]
                   [--glyph-centre {marker,bbox}] [-h] [--heatmap] [--individual] [--inside-only] [--integer AXIS] [--internal] [--json]
                   [--max-symbol-frac MAX_SYMBOL_FRAC] [--max-words N] [-meta FILE] [--meta-only] [--namecol] [-o OUTPUT]
                   [--pages PAGES] [--password PASSWORD] [--progress] [--rotation] [--sizesymbol] [--value-name NAME]
                   pdf

positional arguments:
   pdf                  input PDF file

options:
  --debug               print axis detection details
  --decimal-comma       treat comma in numbers as a decimal point; default comma separates thousands
  --digits N            significant digits output (default: based on the accuracy of the program that drew the graph, if known, else the precision of the PDF's coordinates, at least 6)
  --dir DIR             write csv files to directory DIR
  --errbars             output location of ends of error bars
  --exclude-legend      do not report the marker symbols of legend keys
  --glyph-centre {marker,bbox} data point of a ZapfDingbats marker glyph: the plotting convention (0.396, 0.347) em (default) or the centre of the glyph's bounding box
  --heatmap             attempt to match symbol colors against a legend colour/grey scale
  -h, --help            show this help message and exit
  --individual          write each graph to it's own file, pdf-filename_pagenum_graphnum.csv
  --inside-only         only report symbols inside the axis rectangle
  --integer AXIS        round axis values (x or y) to whole numbers
  --internal            output the symbol centres in PDF page coordinates
  --json                write JSON (docs/json-output.txt) instead of csv, to the same place (.json in place of .csv)
  --max-symbol-frac MAX_SYMBOL_FRAC maximum symbol size as a fraction of the plot area's smaller side (default 0.1)
  --max-words N         maximum words of running text (i.e., lines of three or more words; words of three letters or more; default 20)
  -meta FILE, --meta FILE  write graph meta data
  --meta-only           only write a -meta file (no csv is output)
  --namecol             name columns after the graph's x and y axis descriptions (x_coord, y_coord if none)
  -o OUTPUT, --output OUTPUT  write to file OUTPUT (default: stdout)
  --pages PAGES         comma separated page numbers, e.g. 1,3
  --password PASSWORD   password of an encrypted PDF (user or owner password)
  --progress            output page number as it is processed and seconds since processing started
  --rotation            output the rotation of each point's graph (0, 90, -90 or 180 degrees)
  --sizesymbol          output the size of each point's marker in PDF points (1/72 inch) - circle diameter, average edge length of box (other shapes: the mean of their bounding box's width and height)
  --value-name NAME     series name of a column of numbers appearing beside a chart's categories, one per category (default: the column's heading, if any)
"""


class _Parser(argparse.ArgumentParser):
    """argparse with the --help text of README.md."""

    def format_help(self) -> str:
        return HELP

    def format_usage(self) -> str:
        return HELP[:HELP.index("\n\n") + 1]


def _progress(pno: int, seconds: float) -> None:
    """--progress: the page about to be processed and the seconds since the
    PDF's processing started (opening the file included), one decimal."""
    print("page %d: %.1f s" % (pno, seconds), flush=True)


def main() -> None:
    """Parse the command line, run the extraction and write the CSV."""
    ap = _Parser(prog="pdfgraph2csv.py")
    ap.add_argument("pdf", help="input PDF file")
    ap.add_argument("-o", "--output", help="write to file OUTPUT (default: stdout)")
    ap.add_argument("--dir", metavar="DIR", help="write every csv file generated to directory DIR")
    ap.add_argument("--individual", action="store_true", help="write each graph to it's own file, pdf-filename_pagenum_graphnum.csv")
    ap.add_argument("--decimal-comma", "--decimal_comma", action="store_true", dest="decimal_comma",
                    help="treat comma in numbers as a decimal point; default comma separates thousands")
    ap.add_argument("--namecol", action="store_true",
                    help="name the x_coord and y_coord columns after the axis descriptions")
    ap.add_argument("-meta", "--meta", metavar="FILE", help="write graph meta data")
    ap.add_argument("--meta-only", action="store_true",
                    help="only write the -meta file (no csv of data point values is generated)")
    ap.add_argument("--pages", help="comma separated page numbers, e.g. 1,3")
    ap.add_argument("--inside-only", action="store_true",
                    help="only report symbols inside the axis rectangle")
    ap.add_argument("--glyph-centre", choices=("marker", "bbox"), default="marker",
                    help="data point of a ZapfDingbats marker glyph: the plotting convention "
                         "(0.396, 0.347) em (default) or the centre of the glyph's bounding box")
    ap.add_argument("--exclude-legend", action="store_true",
                    help="do not report the marker symbols of legend keys")
    ap.add_argument("--max-symbol-frac", type=float, default=0.1,
                    help="maximum symbol size as a fraction of the plot area's smaller side "
                         "(default 0.1)")
    ap.add_argument("--errbars", action="store_true",
                    help="output the ends of each point's error bars")
    ap.add_argument("--rotation", action="store_true",
                    help="output the rotation of each point's graph (0, 90, -90 or 180 degrees)")
    ap.add_argument("--sizesymbol", action="store_true",
                    help="output the size of each point's marker in PDF points (1/72 inch) - the "
                         "diameter of a circle, the average edge length of a box (other shapes: "
                         "the mean of their bounding box's width and height)")
    ap.add_argument("--digits", type=int, default=None, metavar="N",
                    help="significant digits in numbers written (default: as many as the "
                         "accuracy of the program that drew the graph justifies when it is "
                         "known, else the precision of the PDF's coordinates, at least 6)")
    ap.add_argument("--max-words", type=int, default=20, metavar="N",
                    help="maximum words of running text (i.e., lines of three or more words; "
                         "words of three letters or more; default 20)")
    ap.add_argument("--integer", action="append", choices=("x", "y"), default=[],
                    metavar="AXIS",
                    help="round axis values (x or y; may be given twice) to whole numbers")
    ap.add_argument("--heatmap", action="store_true",
                    help="find a graded grey or colour scale beside a graph (a colour bar) and "
                         "put the value each point's colour stands for on it in a new column, "
                         "named after the scale (its title, or what the caption says colour shows)")
    ap.add_argument("--internal", action="store_true",
                    help="output the symbol centres in PDF page coordinates")
    ap.add_argument("--password", default="",
                    help="password of an encrypted PDF (user or owner password)")
    ap.add_argument("--progress", action="store_true",
                    help="print to standard output each page number as it is processed and the "
                         "seconds since processing of the PDF started")
    ap.add_argument("--value-name", metavar="NAME", default=None,
                    help="series name of a column of numbers printed beside a chart's categories, "
                         "one per category (default: the column's heading, if any)")
    ap.add_argument("--max-memory", type=int, default=None, metavar="MB",
                    help="use at most MB megabytes of memory (default: a little under what is free "
                         "at the start; 0: no limit); a page that runs out is reported and skipped")
    ap.add_argument("--json", action="store_true",
                    help="write the points and what is known of each graph, its axes and legend as "
                         "JSON (docs/json-output.txt) instead of CSV, to the same place the CSV would "
                         "go (-o, --dir, --individual; .json in place of .csv)")
    ap.add_argument("--debug", action="store_true", help="print axis detection details")
    start = time.monotonic()
    args = ap.parse_args()
    if args.json and args.meta_only:
        ap.error("--meta-only writes no data points: --json cannot be given with it")
    if args.digits is not None and not 1 <= args.digits <= 17:
        ap.error("--digits must be between 1 and 17")
    if args.max_words < 0:
        ap.error("--max-words must be 0 or more")
    if args.meta_only and not args.meta:
        ap.error("--meta-only needs -meta FILE")
    if args.meta_only and args.output:
        ap.error("--meta-only writes no data points: -o cannot be given with it")
    if args.meta_only and args.individual:
        ap.error("--meta-only writes no data points: --individual cannot be given with it")
    if args.individual and args.output:
        ap.error("--individual writes a file for each graph: -o cannot be given with it")
    if args.dir:
        try:
            os.makedirs(args.dir, exist_ok=True)
        except OSError as e:
            sys.exit("error: %s" % e)
        # (every csv file generated goes there: the user asked for this)
        if args.meta:
            args.meta = os.path.join(args.dir, args.meta)
        if args.output:
            args.output = os.path.join(args.dir, args.output)
        elif not args.individual and not args.meta_only:
            args.output = os.path.join(args.dir, _out_name(args.pdf, args.json))
    num = "%%.%dg" % args.digits if args.digits else "%g"
    pages = {int(p) for p in args.pages.split(",")} if args.pages else None
    SETTINGS.glyph_centre = args.glyph_centre
    SETTINGS.max_words = args.max_words
    SETTINGS.value_name = args.value_name
    SETTINGS.decimal_comma = args.decimal_comma
    # (thresholds changed for this run: PDFPOINTS_SET="name=value,...")
    if os.environ.get("PDFPOINTS_SET"):
        try:
            for mod, name, old, new, *clamped in apply_overrides():
                print("note: %s.%s = %r (was %r)%s" % (mod, name, new, old, " (%s)" % clamped[0] if clamped else ""),
                      file=sys.stderr)
        except ValueError as e:
            sys.exit("error: PDFPOINTS_SET: %s" % e)
    # (thresholds worked out page by page: PDFPOINTS_SCALED, a developer tool)
    if os.environ.get("PDFPOINTS_SCALED") or os.environ.get("PDFPOINTS_SCALED_LOG"):
        from . import scaled
        try:
            for note in scaled.install():
                print(note, file=sys.stderr)
        except ValueError as e:
            sys.exit("error: PDFPOINTS_SCALED: %s" % e)
    # (a limit makes running out of memory an error that can be caught -
    # the page is reported and skipped - instead of the kernel killing
    # the process: memory.py)
    if args.max_memory is not None and args.max_memory < 0:
        ap.error("--max-memory must be 0 or more")
    set_memory_limit(args.max_memory)
    info = RunInfo()
    info.json = SETTINGS.json = args.json
    info.json_internal = args.internal
    try:
        rows = extract(args.pdf, pages, args.inside_only, args.max_symbol_frac, args.debug,
                       args.exclude_legend, args.password.encode("utf-8"), info,
                       errbars=args.errbars, heatmap=args.heatmap,
                       progress=_progress if args.progress else None)
    except (OSError, ValueError) as e:
        sys.exit("error: %s" % e)
    except MemoryError:
        # (out of memory outside a page: reading the file itself)
        release()
        sys.exit("error: out of memory reading %s" % args.pdf)
    for wmsg in info.warnings:
        print("warning: %s" % wmsg, file=sys.stderr)
    # (the record of why each graph exists: stages.report.why_lines)
    why = os.environ.get("PDFPOINTS_WHY")
    if why:
        with open(why, "w", encoding="utf-8") as f:
            f.writelines(line + "\n" for line in info.why)
    for axis in set(args.integer):
        round_values(rows, axis + "_coord")
    if args.meta and info.meta:
        write_meta(args.meta, info.meta, num, args.heatmap)
    if args.meta_only:
        if not info.graphs:
            print("No vector graphics found", file=sys.stderr)
        return
    if not rows:
        # no points: no output at all - not even the header, and no -o file
        # (the user asked for no "warning:" before "No vector graphics found")
        # (the pages with graphs named: the user asked for the page number)
        found = info.graph_pages
        where = ("page %d: " % found[0] if len(found) == 1 else
                 "pages %s: " % ", ".join(str(p) for p in found) if found else "")
        print("No vector graphics found" if not info.graphs
              else "warning: %sgraphs found, but no data points in them" % where, file=sys.stderr)
        return
    if args.json:
        _write_json(args, info, rows, num, time.monotonic() - start)
        return
    names = info.axis_names if args.namecol else None
    if args.individual:
        # a file per graph: INPUT_PAGE_GRAPH.csv, GRAPH counting the graphs
        # with points on that page from 1 (the user asked for this)
        stem = _csv_name(args.pdf)[:-len(".csv")]
        count = {}
        for (pno, gno), part in _by_graph(rows):
            count[pno] = count.get(pno, 0) + 1
            path = "%s_%d_%d.csv" % (stem, pno, count[pno])
            if args.dir:
                path = os.path.join(args.dir, path)
            try:
                with open(path, "w", newline="") as out:
                    _write_rows(csv.writer(out, lineterminator="\n"), part,
                                _columns(part, args, info), names, num, args.digits)
            except OSError as e:
                sys.exit("error: %s" % e)
        return
    cols = _columns(rows, args, info)
    try:
        cm = open(args.output, "w", newline="") if args.output else contextlib.nullcontext(sys.stdout)
    except OSError as e:
        sys.exit("error: %s" % e)
    with cm as out:
        w = csv.writer(out, lineterminator="\n")
        try:
            _write_rows(w, rows, cols, names, num, args.digits)
            out.flush()
        except BrokenPipeError:          # e.g. output piped into "head"
            sys.stderr.close()
            sys.exit(0)


def _out_name(pdf: str, json_out: bool) -> str:
    """The output's file name: the input's with .pdf replaced by .csv, or
    by .json with --json."""
    name = _csv_name(pdf)
    return name[:-len(".csv")] + ".json" if json_out else name


# options that change what is written: recorded in the JSON's extractor section
_JSON_OPTIONS = ("errbars", "sizesymbol", "rotation", "internal", "inside_only", "exclude_legend",
                 "decimal_comma", "integer", "digits", "heatmap", "value_name", "max_symbol_frac",
                 "glyph_centre", "max_words", "pages", "namecol")


def _write_json(args: argparse.Namespace, info: RunInfo, rows: list[Row], num: str, seconds: float) -> None:
    """--json: the JSON document (output/jsonout.py) where the CSV would go:
    -o FILE, standard output, DIR/INPUT.json with --dir, or one document a
    graph, INPUT_PAGE_GRAPH.json, with --individual."""
    cols = _columns(rows, args, info)
    base = ["page", "graph", "symbol", "series", "legend_key", "x_coord", "y_coord", "color", "color_hex"]
    extra = [c for c in cols if c not in base]
    std = {"z_coord", "y_base", "x_group", "label", "axis", "confidence", "rotation", "symbol_size",
           "x_coord_low", "x_coord_high", "y_coord_low", "y_coord_high", "x_low", "x_high", "y_low", "y_high",
           "pdf_x", "pdf_y"}
    vnames = [c for c in extra if c not in std]
    value_name = vnames[0] if vnames else None
    options = {k: getattr(args, k) for k in _JSON_OPTIONS if hasattr(args, k)}
    thresholds: dict[str, Any] = {}
    for item in os.environ.get("PDFPOINTS_SET", "").split(","):
        if "=" in item:
            k, _, v = item.partition("=")
            try:
                thresholds[k.strip()] = float(v)
            except ValueError:
                thresholds[k.strip()] = v.strip()

    def fmt(r: Row, c: str) -> Any:
        return cell(r, c, num, args.digits)

    def document(only: tuple[int, int] | None = None) -> str:
        doc = jsonout.build_document(args.pdf, info, rows, cols, fmt, options, sys.argv[1:], thresholds,
                                     seconds, value_name, only)
        if value_name:
            for g in doc["graphs"]:
                if "z_coord" in g["data"]:
                    g["value_name"] = value_name
        return jsonout.dumps(doc) + "\n"

    if args.individual:
        stem = _csv_name(args.pdf)[:-len(".csv")]
        count: dict[int, int] = {}
        for key, _part in _by_graph(rows):
            count[key[0]] = count.get(key[0], 0) + 1
            path = "%s_%d_%d.json" % (stem, key[0], count[key[0]])
            if args.dir:
                path = os.path.join(args.dir, path)
            try:
                with open(path, "w", encoding="utf-8") as out:
                    out.write(document(key))
            except OSError as e:
                sys.exit("error: %s" % e)
        return
    text = document()
    try:
        if args.output:
            with open(args.output, "w", encoding="utf-8") as out:
                out.write(text)
        else:
            sys.stdout.write(text)
            sys.stdout.flush()
    except BrokenPipeError:
        sys.stderr.close()
        sys.exit(0)
    except OSError as e:
        sys.exit("error: %s" % e)


def _csv_name(pdf: str) -> str:
    """The input's file name with .pdf (any case) replaced by .csv."""
    base = os.path.basename(pdf)
    return (base[:-4] if base.lower().endswith(".pdf") else base) + ".csv"


def _by_graph(rows: list[Row]) -> list[tuple[tuple[int, int], list[Row]]]:
    """The rows in runs of one graph: [((page, graph), rows)], in order."""
    out: list[tuple[tuple[int, int], list[Row]]] = []
    for r in rows:
        key = (r["page"], r["graph"])
        if not out or out[-1][0] != key:
            out.append((key, []))
        out[-1][1].append(r)
    return out


# small words left out of an axis description used as a column name
_NAME_STOP = frozenset("""a an the of and or in on at to for from by with per as vs versus into
over under than its their this that these those is are be""".split())
_NAME_WORDS = 4      # a column name: the first four words left (the user asked for this)


def short_name(text: str) -> str:
    """An axis description as a column name: its words less the small ones
    ("the", "of", "a", ...: _NAME_STOP, any case, punctuation round them
    ignored), the first four kept - "Number of developers" gives "Number
    developers", "New questions per month (thousands)" "New questions month
    (thousands)"."""
    words = [wd for wd in text.split() if wd.strip(".,;:()[]{}'\"").lower() not in _NAME_STOP]
    return " ".join(words[:_NAME_WORDS])


def _write_rows(w: Any, rows: list[Row], cols: list[str], names: dict[tuple[int, int], tuple[str, str]] | None, num: str, digits: int | None) -> None:
    """The header and rows; with --namecol (`names`: (page, graph) -> (x
    name, y name)) a header before each graph's rows, x_coord and y_coord
    named after its axes' descriptions (short_name; or left as they are)."""
    if names is None:
        w.writerow(cols)
    # (without --namecol one run of every row, its key unused)
    for key, part in _by_graph(rows) if names is not None else [((0, 0), rows)]:
        if names is not None:
            xn, yn = (short_name(n) for n in names.get(key, ("", "")))
            w.writerow([xn or c if c == "x_coord" else yn or c if c == "y_coord" else c for c in cols])
        # (the column tests once, not per cell: 4 million cells on
        # S1383762124002030's page 9)
        cells = [_cell_writer(c, num, digits) for c in cols]
        w.writerows([f(r) for f in cells] for r in part)


def _cell_writer(col: str, num: str, digits: int | None) -> Callable[[Row], int | str]:
    """The function writing column `col`'s cell of a row."""
    if col == "x_coord":
        return lambda r: x_cell(r, num, digits)
    if col == "y_coord":
        return lambda r: y_cell(r, num, digits)
    return lambda r: cell(r, col, num, digits)


def _columns(rows: list[Row], args: argparse.Namespace, info: RunInfo) -> list[str]:
    """The columns written for these rows."""
    cols = ["page", "graph", "symbol", "series", "legend_key",
            "x_coord", "y_coord", "color", "color_hex"]
    if args.heatmap and any(r.get("value", "") != "" for r in rows):
        # heat maps: the value of each tile's (or, with --heatmap, each
        # point's) colour on the colour bar, the column named after it
        name = value_column(rows, info.meta, cols)
        for r in rows:
            r[name] = r.get("value", "")
        cols.insert(cols.index("y_coord") + 1, name)
    if any(r.get("z_coord", "") != "" for r in rows):
        # ternary plots: the third component (bottom, right, left sides)
        cols.insert(cols.index("y_coord") + 1, "z_coord")
    if any(r.get("y_base", "") != "" for r in rows):
        # stacked areas: each band's bottom (its own share is y_coord - y_base)
        cols.insert(cols.index("y_coord") + 1, "y_base")
    if any(r.get("x_group") for r in rows):
        # a second row of x labels: the name of each bar's group of bars
        cols.insert(cols.index("x_coord") + 1, "x_group")
    if any(r.get("label") for r in rows):
        # text printed beside points (values, names): the data labels
        cols.append("label")
    if any(r.get("axis") for r in rows):
        # a graph with a scale on both sides: which one each value is read against
        cols.append("axis")
    if any(r.get("confidence", "") != "" for r in rows):
        # some points reconstructed (flattened markers rebuilt): how sure each is
        cols.append("confidence")
    if args.rotation:
        cols.append("rotation")
    if args.sizesymbol:
        cols.append("symbol_size")
    if any(r.get("x_coord_low", "") != "" or r.get("y_coord_low", "") != "" for r in rows):
        # an axis without tick marks, its label centres taken as ticks: the
        # range each value may really lie in
        cols += ["x_coord_low", "x_coord_high", "y_coord_low", "y_coord_high"]
    if args.errbars:
        cols += ["x_low", "x_high", "y_low", "y_high"]
    if args.internal:
        cols += ["pdf_x", "pdf_y"]
    return cols


def value_column(rows: list[Row], records: list[MetaRecord], cols: list[str]) -> str:
    """The name of the colour-bar value column: the value name (meta.py's
    value_name: the bar's title, or what the caption says colour shows) of
    the graphs with values, if they share one and it is no other column's
    name; else "value"."""
    valued = {(r["page"], r["graph"]) for r in rows if r.get("value", "") != ""}
    names = {m.get("value_name", "") for m in records if (m.get("page"), m.get("graph")) in valued}
    if len(names) == 1:
        name = str(names.pop()).strip()
        if name and name not in cols and name not in rows[0]:
            return name
    return "value"


def round_values(rows: list[Row], col: str) -> None:
    """--integer: a column's numeric values rounded to whole numbers (category
    labels are left alone)."""
    for r in rows:
        v = r.get(col)
        if isinstance(v, float) and math.isfinite(v):
            r[col] = round(v)


# columns holding data values: written with the digits the PDF's precision
# justifies for that axis (x_digits / y_digits, see rows.value_digits)
VALUE_COLUMNS = {"x_coord", "x_pair", "x_base", "y_coord", "y_pair", "y_floor", "z_coord", "y_base", "x_low", "x_high", "y_low", "y_high",
                 "x_coord_low", "x_coord_high", "y_coord_low", "y_coord_high"}


def x_cell(row: Row, num: str, digits: int | None) -> int | str:
    """The x_coord cell: a point's x, or for a segment of a floating stack
    of horizontal bars its range "min,max" - its near and far ends, each
    with the digits of x (the user asked for the range so: discrate-023's
    model cells, 3368089.3417046-009's Likert shares).  When one end is
    zero only the other is written (the user asked for this)."""
    if row.get("x_pair", "") != "" and row.x_value() is not None:
        # an axis labelled with a second number in brackets, "50% (71)":
        # both, "percentage,total_amount" (the user asked for this:
        # 2604.19400v1-015)
        return "%s,%s" % (cell(row, "x_coord", num, digits), cell(row, "x_pair", num, digits))
    if row.get("x_base", "") != "" and row.x_value() is not None:
        lo, hi = cell(row, "x_base", num, digits), cell(row, "x_coord", num, digits)
        if _is_zero(lo):
            return hi
        if _is_zero(hi):
            return lo
        return "%s,%s" % (lo, hi)
    return cell(row, "x_coord", num, digits)


def y_cell(row: Row, num: str, digits: int | None) -> int | str:
    """The y_coord cell: a point's y, or for a series whose scale is not
    known in a graph with a scale on each side both readings, "left,right"
    (the user asked for "value,percentage": 2605.01575v1-024)."""
    if row.get("y_pair", "") != "" and isinstance(row.get("y_coord"), float):
        return "%s,%s" % (cell(row, "y_coord", num, digits), cell(row, "y_pair", num, digits))
    if row.get("y_floor", "") != "" and isinstance(row.get("y_coord"), float):
        # an upright bar standing on nothing: "min,max", as a floating
        # horizontal bar's x (x_cell); one end zero, only the other
        lo, hi = cell(row, "y_floor", num, digits), cell(row, "y_coord", num, digits)
        if _is_zero(lo):
            return hi
        if _is_zero(hi):
            return lo
        return "%s,%s" % (lo, hi)
    return cell(row, "y_coord", num, digits)


def _is_zero(text: int | str) -> bool:
    """Whether a written number is zero ("0", "-0", "0.000")."""
    try:
        return float(text) == 0.0
    except ValueError:
        return False


def cell(row: Row, col: str, num: str, digits: int | None) -> int | str:
    """One CSV cell: a data value with the digits its precision justifies
    (unless --digits fixes them), other numbers with `num`."""
    v = row.get(col, "")
    if not isinstance(v, float):
        other: int | str = v
        return other
    # (a value of an axis labelled in exponent form: written so too)
    exp = col in VALUE_COLUMNS and row.get(col[0] + "_exp", False)
    if digits is None and col in VALUE_COLUMNS:
        n = row.get(col + "_digits", row.get(col[0] + "_digits", 6))   # (x_pair: its own)
        if exp:
            return exp_text(v, n)
        if math.isfinite(v) and abs(v) >= 10 ** n:
            # (a whole number longer than its digits: rounded, not written
            # with an exponent - 39876 to 4 digits is 39880, not 3.988e+04)
            return "%.0f" % round(v, n - 1 - math.floor(math.log10(abs(v))))
        return "%%.%dg" % n % v
    if exp:
        return exp_text(v, digits or 6)
    return num % v


def exp_text(v: float, n: int) -> str:
    """v in exponent form with n significant digits, trailing zeros of the
    mantissa dropped: 8.99243e+307, 2e+00."""
    if not math.isfinite(v):
        return "%g" % v
    mant, _, e = ("%.*e" % (max(n, 1) - 1, v)).partition("e")
    if "." in mant:
        mant = mant.rstrip("0").rstrip(".")
    return mant + "e" + e


META_COLUMNS = ["page", "graph", "title", "figure", "caption", "tool", "tool_guess", "points",
                "x_tick_min", "x_tick_max", "y_tick_min", "y_tick_max"]
# graphs with a second scale (right y axis, top x axis): which, and its range
META_TWIN = ["axis2", "axis2_tick_min", "axis2_tick_max"]


def write_meta(path: str, records: list[MetaRecord], num: str = "%g", heatmap: bool = False) -> None:
    """The --meta file: one row per graph (value_name with --heatmap)."""
    try:
        with open(path, "w", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            cols = META_COLUMNS + (META_TWIN if any(r.get("axis2") for r in records) else []) + \
                (["value_name"] if heatmap and any(r.get("value_name") for r in records) else [])
            w.writerow(cols)
            for record in records:
                r: Mapping[str, object] = record
                w.writerow([num % r[c] if isinstance(r[c], float) else r[c]
                            for c in cols])
    except OSError as e:
        sys.exit("error: %s" % e)
