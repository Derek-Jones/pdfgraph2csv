"""Command-line interface: argument parsing and CSV output.
"""

from __future__ import annotations

import argparse
import contextlib
import csv
import math
import operator
import os
import re
import sys
import time
from typing import IO, TYPE_CHECKING, Any, Callable

from .context import SETTINGS
from .output.meta import RunInfo, meta_cells

# Imported at run time, not only for type checking: `_cell_writer`'s
# Callable[[Row], ...] must resolve for typeguard (dyn7, dyn8).
from .output.row_record import Row
from .output.spill import ColumnUse, RowStore
from .pipeline import extract_pages
from .producers.profiles import ENV as PRODUCERS_ENV
from .producers.profiles import ProducersError
from .producers.profiles import configure as producers_configure
from .read.memory import collect_seldom, release, set_memory_limit
from .thresholds import apply_overrides

if TYPE_CHECKING:
    from .output.meta import MetaRecord


# The --help text, as README.md gives it (tests/run_tests.sh checks that the
# two agree): written out rather than laid out by argparse, whose layout
# depends on the Python version and the terminal's width.  The options for
# users first, then those for developers (what the program saw and why).
HELP = """\
usage: pdfgraph2csv.py [--add-axis AXIS LOWER,UPPER] [--decimal-comma] [--digits N] [--dir DIR] [--errbars] [--exclude-legend] [--glyph-centre {marker,bbox}]
                   [-h] [--inside-only] [--integer AXIS] [-j N] [--json] [--log AXIS] [--max-symbol-frac MAX_SYMBOL_FRAC]
                   [--max-words N] [-meta FILE] [--meta-only] [--namecol] [-o OUTPUT] [--pages PAGES] [--password PASSWORD]
                   [--progress] [--redraw] [--rotation] [--sizesymbol] [--value-name NAME] [--version]
                   [--debug] [--guess-weights] [--habits FILE] [--internal] [--producers FILE] pdf

positional arguments:
   pdf                  input PDF file

options:
  --add-axis AXIS LOWER,UPPER values at the two ends of an axis (x or y) drawn without tick labels, e.g. --add-axis x 0,100: read as a linear scale in every plot without that axis (may be given twice, once for x and once for y)
  --decimal-comma       comma treated as decimal point; default comma separates thousands
  --digits N            significant digits output (default: based on accuracy of graph drawing tool, if known (see --producers), else the precision of the pdf's coordinates, at least 6)
  -dir DIR, --dir DIR   write csv files to directory DIR
  --errbars             output location of ends of error bars
  --exclude-legend      do not report legend key marker symbols
  --glyph-centre {marker,bbox} data point of a ZapfDingbats marker glyph: plotting convention (0.396, 0.347) em (default), or centre of glyph's bounding box
  -h, --help            show this help message and exit
  --inside-only         only report data points inside the axis rectangle
  --integer AXIS        round axis values (x or y) to whole numbers
  -j N, --jobs N        read pages in N processes at once (default 1; 0: one per processor)
  --json                output json instead of csv, one document to OUTPUT, DIR/pdf-filename.json with --dir, else stdout
  --log AXIS            axis (x or y) has a logarithmic scale, where its tick labels do not show it: two labels fit both scales and are read as linear (may be given twice)
  --max-symbol-frac MAX_SYMBOL_FRAC maximum symbol size as fraction of plot area's smaller side (default 0.1)
  --max-words N         maximum words of running text (i.e., lines of three or more words; words of three letters or more; default 20)
  -meta FILE, --meta FILE  write graph meta data
  --meta-only           only write a -meta file (no csv output)
  --namecol             name columns after graph's x and y axis descriptions (x_coord, y_coord if none)
  -o OUTPUT, --output OUTPUT  write every graph's csv to OUTPUT, in succession (default: one file per graph, pdf-filename_pagenum_graphnum.csv)
  --pages PAGES         comma separated page numbers, e.g. 1,3
  --password PASSWORD   password of an encrypted pdf (user or owner password)
  --progress            output page number as processed and seconds since processing started
  --redraw              output everything redraw/redraw.py needs to draw the graphs again: sets --errbars, --internal, --rotation and --sizesymbol, and --json unless -meta is given (then csv files and meta data are written)
  --rotation            output rotation of each point's graph (0, 90, -90 or 180 degrees)
  --sizesymbol          output size of each point's marker in pdf points (1/72 inch) - circle diameter, average edge length of box (other shapes: the mean of their bounding box's width and height)
  --value-name NAME     series name of column of numbers appearing beside chart's categories, one per category (default: column's heading, if any)
  --version             print the program's version (its output format's release and the commit it was made from) and exit

developer options:
  --debug               print axis detection details
  --guess-weights       weigh evidence of guess (tool_guess) as the producer configuration proposes
  --habits FILE         write habit record (json with the internal fields, unrounded page coordinates, program guess with scores and rules that acted) to FILE
  --internal            output symbol centres in pdf page coordinates
  --producers FILE      producer profiles measured by pdf-habits.sh (default: $PDFPOINTS_PRODUCERS, else the pdf-habits.json shipped in pdfpoints/producers); "none": use no profiles
"""


class _Parser(argparse.ArgumentParser):
    """argparse with the --help text of README.md."""

    def format_help(self) -> str:
        return HELP

    def format_usage(self) -> str:
        return HELP[:HELP.index("\n\n") + 1]


class _Version(argparse.Action):
    """--version: the release and commit (release.version), worked out
    only when asked for."""

    def __call__(self, parser: argparse.ArgumentParser, namespace: argparse.Namespace, values: object,
                 option_string: str | None = None) -> None:
        from .release import version
        print(version())
        parser.exit()


def _progress(pno: int, seconds: float) -> None:
    """--progress: the page about to be processed and the seconds since the
    PDF's processing started (opening the file included), one decimal."""
    print(f"page {pno}: {seconds:.1f} s", flush=True)


def _options() -> _Parser:
    """The command line's options."""
    ap = _Parser(prog="pdfgraph2csv.py")
    # (--add-axis y -5,5: a value, no option)
    ap._negative_number_matcher = re.compile(r"-[\d.][\d.,eE+-]*$")
    ap.add_argument("pdf", help="input PDF file")
    ap.add_argument("-o", "--output", help="write every graph's csv to file OUTPUT, one after another, each with "
                                           "its header (default: a file per graph, INPUT_PAGE_GRAPH.csv)")
    ap.add_argument("-dir", "--dir", metavar="DIR", dest="dir", help="write every csv file generated to directory DIR")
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
    ap.add_argument("--log", action="append", choices=("x", "y"), default=[], metavar="AXIS",
                    help="the axis (x or y; may be given twice) has a logarithmic scale, where its "
                         "tick labels do not show it: two labels fit both scales and are read as linear")
    ap.add_argument("--add-axis", action="append", nargs=2, default=[], metavar=("AXIS", "LOWER,UPPER"),
                    help="the values at the two ends of an axis (x or y) that is drawn without tick "
                         "labels, e.g. --add-axis x 0,100: read as a linear scale in every plot "
                         "that lacks that axis (may be given once for x and once for y)")
    ap.add_argument("--internal", action="store_true",
                    help="output the symbol centres in PDF page coordinates")
    ap.add_argument("--redraw", action="store_true",
                    help="output all that redraw/redraw.py needs to draw the graphs again: sets --errbars, --internal, "
                    "--rotation and --sizesymbol, and --json unless -meta is given (csv files and meta data)")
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
    ap.add_argument("-j", "--jobs", type=int, default=1, metavar="N",
                    help="read the pages in N processes at once (default 1; 0: one per processor)")
    ap.add_argument("--json", action="store_true",
                    help="write the points and what is known of each graph, its axes and legend as "
                         "JSON (docs/json-output.txt) instead of CSV: one document, to -o OUTPUT, "
                         "DIR/INPUT.json with --dir, else standard output")
    ap.add_argument("--version", action=_Version, nargs=0, help="print the program's version and exit")
    ap.add_argument("--debug", action="store_true", help="print axis detection details")
    ap.add_argument("--guess-weights", action="store_true",
                    help="weigh the evidence of the program guess as the producer configuration proposes")
    ap.add_argument("--producers", metavar="FILE", default=None,
                    help="producer profiles measured by pdf-habits.sh (pdfpoints/producers/profiles.py)")
    ap.add_argument("--habits", metavar="FILE",
                    help="also write the habit record (docs/json-output.txt, the JSON format with the "
                         "[internal] fields, page coordinates unrounded, and a habit block per graph: "
                         "the program guess with its scores and evidence, the rules that acted) to FILE; "
                         "the normal output is unchanged")
    return ap


def _added_axes(given: list[list[str]]) -> tuple[tuple[str, float, float], ...]:
    """What --add-axis was given, [["x", "0,100"]]: (axis, lower, upper) of
    each; ValueError where it is not an axis and two different numbers, or
    names an axis twice."""
    out: list[tuple[str, float, float]] = []
    for way, bounds in given:
        ends = bounds.split(",")
        if way not in ("x", "y"):
            raise ValueError(f"the axis is x or y, not {way!r}")
        try:
            lower, upper = map(float, ends)
        except ValueError:
            raise ValueError(f"the bounds are two numbers, lower,upper, not {bounds!r}") from None
        if not (math.isfinite(lower) and math.isfinite(upper)) or lower >= upper:
            raise ValueError(f"the lower bound must be less than the upper one: {bounds!r}")
        if any(way == w for w, _lo, _hi in out):
            raise ValueError(f"given twice for {way}")
        out.append((way, lower, upper))
    return tuple(out)


def _check_options(args: argparse.Namespace, ap: _Parser) -> int:
    """Refuse options that do not go together; the files go to --dir."""
    if args.json and args.meta_only:
        ap.error("--meta-only writes no data points: --json cannot be given with it")
    if args.digits is not None and not 1 <= args.digits <= 17:
        ap.error("--digits must be between 1 and 17")
    if args.redraw:
        args.errbars = args.internal = args.rotation = args.sizesymbol = True
        args.json = args.json or not args.meta
    if args.max_words < 0:
        ap.error("--max-words must be 0 or more")
    if args.jobs < 0:
        ap.error("--jobs must be 0 or more")
    jobs: int = args.jobs or os.cpu_count() or 1
    if args.meta_only and not args.meta:
        ap.error("--meta-only needs -meta FILE")
    if args.meta_only and args.output:
        ap.error("--meta-only writes no data points: -o cannot be given with it")
    if args.dir:
        try:
            os.makedirs(args.dir, exist_ok=True)
        except OSError as e:
            sys.exit(f"error: {e}")
        # (every csv file generated goes there: the user asked for this)
        if args.meta:
            args.meta = os.path.join(args.dir, args.meta)
        if args.output:
            args.output = os.path.join(args.dir, args.output)
        elif args.json:
            args.output = os.path.join(args.dir, _json_name(args.pdf))
    return jobs


def _apply_options(args: argparse.Namespace, ap: _Parser) -> None:
    """Set the run's settings from the options and the environment."""
    SETTINGS.thaw()                    # (a run before this one in the process froze them)
    SETTINGS.glyph_centre = args.glyph_centre
    SETTINGS.guess_weights = args.guess_weights
    # (what pdf-habits.sh measured of the programs that write PDFs)
    try:
        producers_configure(args.producers)
    except ProducersError as e:
        sys.exit(f"error: --producers: {e}" if args.producers else f"error: {PRODUCERS_ENV}: {e}")
    SETTINGS.max_words = args.max_words
    SETTINGS.value_name = args.value_name
    SETTINGS.decimal_comma = args.decimal_comma
    SETTINGS.log_axes = tuple(sorted(set(args.log)))
    try:
        SETTINGS.added_axes = _added_axes(args.add_axis)
    except ValueError as e:
        ap.error(f"argument --add-axis: {e}")
    # (thresholds changed for this run: PDFPOINTS_SET="name=value,...")
    if os.environ.get("PDFPOINTS_SET"):
        try:
            for c in apply_overrides():
                print(f"note: {c.module}.{c.name} = {c.new!r} (was {c.old!r})" + (f" ({c.why})" if c.why else ""),
                      file=sys.stderr)
        except ValueError as e:
            sys.exit(f"error: PDFPOINTS_SET: {e}")
    # (thresholds worked out page by page: PDFPOINTS_SCALED, a developer tool)
    if os.environ.get("PDFPOINTS_SCALED") or os.environ.get("PDFPOINTS_SCALED_LOG"):
        from .devtools import scaled
        try:
            for note in scaled.install():
                print(note, file=sys.stderr)
        except ValueError as e:
            sys.exit(f"error: PDFPOINTS_SCALED: {e}")
    # (a limit makes running out of memory an error that can be caught -
    # the page is reported and skipped - instead of the kernel killing
    # the process: memory.py)
    if args.max_memory is not None and args.max_memory < 0:
        ap.error("--max-memory must be 0 or more")


def main() -> None:
    """Parse the command line, run the extraction and write the CSV."""
    ap = _options()
    start = time.monotonic()
    collect_seldom()
    args = ap.parse_args()
    jobs = _check_options(args, ap)
    num = f"%.{int(args.digits)}g" if args.digits else "%g"
    pages = {int(p) for p in args.pages.split(",")} if args.pages else None
    _apply_options(args, ap)
    set_memory_limit(args.max_memory)
    info = RunInfo()
    info.json = SETTINGS.json = args.json
    info.json_internal = args.internal
    if args.habits:
        # (the habit record is a JSON document: its graph records and point
        # extras are gathered as for --json; the CSV leaves them out)
        info.habits = True
        info.json = SETTINGS.json = True
    SETTINGS.freeze()                  # (set for the whole run: context.Settings)
    # (the rows page by page: each page's CSV files written as the page
    # ends - each graph's columns are its own rows' - the user asked for
    # this; and kept, in a spill file all but the last page's (output/
    # spill.py), for the JSON document, the habit record and the counts)
    store = RowStore(keep=bool(args.json or args.habits))
    files = None if args.json or args.meta_only else _PageFiles(args, info, num)
    try:
        for page_rows, last in extract_pages(args.pdf, pages, args.inside_only, args.max_symbol_frac, args.debug,
                                             args.exclude_legend, args.password.encode("utf-8"), info,
                                             errbars=args.errbars,
                                             progress=_progress if args.progress else None, jobs=jobs,
                                             max_memory=args.max_memory):
            for axis in set(args.integer):
                round_values(page_rows, axis)
            store.add(page_rows, last)
            if files is not None:
                files.page(page_rows)
    except (OSError, ValueError) as e:
        if files is not None:
            files.close()
        store.close()
        sys.exit(f"error: {e}")
    except MemoryError:
        # (out of memory outside a page: reading the file itself)
        release()
        if files is not None:
            files.close()
        store.close()
        sys.exit(f"error: out of memory reading {args.pdf}")
    try:
        try:
            if files is not None:
                files.close()
            _write_output(args, info, store, num, start)
        finally:
            if args.habits:
                _write_habits(args, info, store, num, start)
    finally:
        store.close()


class _PageFiles:
    """The CSV output written page by page, as each page ends: a file a
    graph, INPUT_PAGE_GRAPH.csv (in --dir DIR, if given), GRAPH counting
    the graphs with points on its page from 1 - or, with -o, every graph
    one after another in that one file, opened with the first rows (no
    points, no file).  Each graph's columns are those its own rows use."""

    __slots__ = ("_args", "_info", "_joined", "_names", "_num", "_stem")

    def __init__(self, args: argparse.Namespace, info: RunInfo, num: str) -> None:
        self._args = args
        self._info = info
        self._num = num
        self._stem = _csv_name(args.pdf)[:-len(".csv")]
        self._joined: IO[str] | None = None
        self._names = info.axis_names if args.namecol else None

    def page(self, rows: list[Row]) -> None:
        """One page's rows (in page order: extract_pages), its files written."""
        args = self._args
        if args.output and self._joined is None and rows:
            self._joined = open(args.output, "w", newline="")  # noqa: SIM115 - closed by close()
        count: dict[int, int] = {}
        for (pno, _gno), part in _by_graph(rows):
            count[pno] = count.get(pno, 0) + 1
            path = f"{self._stem}_{pno}_{count[pno]}.csv"
            path = os.path.join(args.dir, path) if args.dir else path
            with open(path, "w", newline="") if self._joined is None else contextlib.nullcontext(self._joined) as out:
                cols = _columns(part, args)
                _write_rows(csv.writer(out, lineterminator="\n"), part, cols, self._names, self._num,
                            args.digits, heads=column_heads(part, cols, self._info))

    def close(self) -> None:
        if self._joined is not None:
            self._joined.close()
            self._joined = None


def _write_output(args: argparse.Namespace, info: RunInfo, store: RowStore, num: str, start: float) -> None:
    """The warnings, the meta file and the CSV or JSON output of the rows
    gathered in `store`."""
    for wmsg in info.warnings:
        print(f"warning: {wmsg}", file=sys.stderr)
    # (the record of why each graph exists: stages.report.why_lines)
    why = os.environ.get("PDFPOINTS_WHY")
    if why:
        with open(why, "w", encoding="utf-8") as f:
            f.writelines(line + "\n" for line in info.why)
    if args.meta and info.meta:
        write_meta(args.meta, info.meta, num, _descriptions(info) if args.redraw else None)
    if args.meta_only:
        if not info.graphs and not info.misread_pages:
            print("No vector graphics found", file=sys.stderr)
        return
    if not store.use.count:
        # no points: no output at all - not even the header, and no -o file
        # (the user asked for no "warning:" before "No vector graphics found")
        # (the pages with graphs named: the user asked for the page number)
        # (nothing more after "numeric axis values read as all zeroes": the
        # warning the user asked for in its place)
        found = info.graph_pages
        if not found and info.misread_pages:
            return
        where = (f"page {found[0]}: " if len(found) == 1 else
                 "pages {}: ".format(", ".join(str(p) for p in found)) if found else "")
        print("No vector graphics found" if not info.graphs
              else f"warning: {where}graphs found, but no data points in them", file=sys.stderr)
        return
    if args.json:
        _write_json(args, info, store.all(), num, time.monotonic() - start)
    # (the CSV files were written page by page: _PageFiles)


def _write_habits(args: argparse.Namespace, info: RunInfo, store: RowStore, num: str, start: float) -> None:
    """--habits FILE: the JSON document (output/jsonout.py) with the
    [internal] fields, written beside whatever else is written: pdf_x and
    pdf_y as read (repr: no rounding), each graph's "habit" block, and the
    rules that acted on each page.  pdf-habits.sh reads it."""
    from .output import jsonout
    rows = store.all() if store.use.count else []
    saved = info.json_internal
    info.json_internal = True
    try:
        cols = _columns(rows, args) if rows else []
        for c in ("pdf_x", "pdf_y"):
            if c not in cols:
                cols.append(c)

        def fmt(r: Row, c: str) -> Any:
            v = r.get(c, "")
            if c in ("pdf_x", "pdf_y") and isinstance(v, float):
                return v
            return cell(r, c, num, args.digits)

        options = {k: getattr(args, k) for k in _JSON_OPTIONS if hasattr(args, k)}
        doc = jsonout.build_document(args.pdf, info, rows, cols, fmt, options, sys.argv[1:], {},
                                     time.monotonic() - start, habit=True)
    finally:
        info.json_internal = saved
    doc["habits"] = {
        "pages": {str(p): [{"step": n, "dropped": d, "added": a, "changed": c} for n, d, a, c in fired]
                  for p, fired in sorted(info.page_rules.items())},
        "graph_pages": list(info.graph_pages),
    }
    try:
        with open(args.habits, "w", encoding="utf-8") as out:
            jsonout.write_json(doc, out)
    except OSError as e:
        print(f"warning: --habits: {e}", file=sys.stderr)


def _json_name(pdf: str) -> str:
    """The output's file name with --json: the input's with .pdf replaced
    by .json."""
    return _csv_name(pdf)[:-len(".csv")] + ".json"


# options that change what is written: recorded in the JSON's extractor section
_JSON_OPTIONS = ("errbars", "sizesymbol", "rotation", "internal", "inside_only", "exclude_legend",
                 "decimal_comma", "integer", "log", "digits", "value_name", "max_symbol_frac",
                 "glyph_centre", "max_words", "pages", "namecol")


def _write_json(args: argparse.Namespace, info: RunInfo, rows: list[Row], num: str, processing_time: float) -> None:
    """--json: the JSON document (output/jsonout.py) where the CSV would go:
    -o FILE, DIR/INPUT.json with --dir, else standard output."""
    from .output import jsonout  # (loaded when it is written only: 10 ms)
    cols = _columns(rows, args)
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

    # (the document built, then written piece by piece: never one string -
    # discrate.pdf's 1.5 million points ran out of memory in it)
    doc = jsonout.build_document(args.pdf, info, rows, cols, fmt, options, sys.argv[1:], thresholds, processing_time)
    try:
        if args.output:
            with open(args.output, "w", encoding="utf-8") as out:
                jsonout.write_json(doc, out)
        else:
            jsonout.write_json(doc, sys.stdout)
            sys.stdout.flush()
    except BrokenPipeError:
        sys.stderr.close()
        sys.exit(0)
    except OSError as e:
        sys.exit(f"error: {e}")


def _csv_name(pdf: str) -> str:
    """The input's file name with .pdf (any case) replaced by .csv."""
    base = os.path.basename(pdf)
    return (base[:-4] if base.lower().endswith(".pdf") else base) + ".csv"


def _by_graph(rows: list[Row]) -> list[tuple[tuple[int, int], list[Row]]]:
    """The rows in runs of one graph: [((page, graph), rows)], in order."""
    out: list[tuple[tuple[int, int], list[Row]]] = []
    for r in rows:
        key = (r.page, r.graph)
        if not out or out[-1][0] != key:
            out.append((key, []))
        out[-1][1].append(r)
    return out


# small words left out of an axis description used as a column name
_NAME_STOP = frozenset(["a", "an", "the", "of", "and", "or", "in", "on", "at", "to", "for", "from", "by", "with", "per", "as", "vs", "versus", "into", "over", "under", "than", "its", "their", "this", "that", "these", "those", "is", "are", "be"])
_NAME_WORDS = 4      # a column name: the first four words left (the user asked for this)


def short_name(text: str) -> str:
    """An axis description as a column name: its words less the small ones
    ("the", "of", "a", ...: _NAME_STOP, any case, punctuation round them
    ignored), the first four kept - "Number of developers" gives "Number
    developers", "New questions per month (thousands)" "New questions month
    (thousands)"."""
    # (a word broken after a slash is one word: diss_finalfinal-067's "N/ A"
    # gave "N/", its "A" taken for the article)
    text = re.sub(r"(?<=\w)/\s+(?=\w)", "/", text)
    words = [wd for wd in text.split() if wd.strip(".,;:()[]{}'\"").lower() not in _NAME_STOP]
    return " ".join(words[:_NAME_WORDS])


def _write_rows(w: Any, rows: list[Row], cols: list[str], names: dict[tuple[int, int], tuple[str, str]] | None, num: str,
                digits: int | None, heads: dict[str, str]) -> None:
    """The header and rows; with --namecol
    (`names`: (page, graph) -> (x name, y name)) a header before each
    graph's rows, x_coord and y_coord named after its axes' descriptions
    (short_name; or left as they are).  `heads`: the names written for
    columns named otherwise than their field (column_heads)."""
    if names is None:
        w.writerow([heads.get(c, c) for c in cols])
    # (without --namecol one run of every row, its key unused)
    for key, part in _by_graph(rows) if names is not None else [((0, 0), rows)]:
        if names is not None:
            xn, yn = (short_name(n) for n in names.get(key, ("", "")))
            w.writerow([xn or c if c == "x_coord" else yn or c if c == "y_coord" else heads.get(c, c) for c in cols])
        # (the column tests once, not per cell: 4 million cells on
        # S1383762124002030's page 9)
        cells = [_cell_writer(c, num, digits) for c in cols]
        w.writerows([f(r) for f in cells] for r in part)


def _cell_writer(col: str, num: str, digits: int | None) -> Callable[[Row], str]:
    """The function writing column `col`'s cell of a row.  A series read on
    a graph's right y scale has its y in the right axis's column, y_coord
    empty, and one read on the top x scale its x in the top axis's column
    (the user's rule, 2026-12-12: each axis's values in its own column)."""
    if col == "x_coord":
        return lambda r: "" if r.side == "top" else x_cell(r, num, digits)
    if col == "y_coord":
        return lambda r: "" if r.side in ("right", "outer right") else y_cell(r, num, digits)
    if col == "x_top":
        return lambda r: x_cell(r, num, digits) if r.side == "top" else cell(r, col, num, digits)
    if col == "y_right":
        return lambda r: y_cell(r, num, digits) if r.side == "right" else cell(r, col, num, digits)
    if col == "y_outer":
        return lambda r: y_cell(r, num, digits) if r.side == "outer right" else ""
    if col in _WORD_COLUMNS:
        word: Callable[[Row], str] = operator.attrgetter(col)
        return word
    if col in _COUNT_COLUMNS:
        count = operator.attrgetter(col)
        return lambda r: str(count(r))
    return lambda r: cell(r, col, num, digits)


# the columns every row has as a word, and as a whole number
_WORD_COLUMNS = frozenset(("symbol", "series", "color", "color_hex"))
_COUNT_COLUMNS = frozenset(("page", "graph", "legend_key"))


def column_heads(rows: list[Row], cols: list[str], info: RunInfo) -> dict[str, str]:
    """The names written for the columns of one graph's rows that are named
    by what the graph says, no two columns alike: the colour bar's values
    by its title, or by what the caption says colour shows (else "value");
    the top and right axes' by their descriptions (else x_top_coord and
    y_right_coord, the user's names); a legend's two parts by their
    headings."""
    if not rows:
        return {}
    key = (rows[0].page, rows[0].graph)
    title = next((m.get("value_name", "") for m in info.meta if (m.get("page"), m.get("graph")) == key), "") if "value" in cols else ""
    top, right, outer = info.twin_names.get(key, ("", "", ""))
    shapes, colours = info.part_names.get(key, ("", ""))
    heads: dict[str, str] = {}
    plain = {"value": "value", "x_top": "x_top_coord", "y_right": "y_right_coord", "y_outer": "y_outer_coord",
             "part_1": f"legend_{shapes}", "part_2": f"legend_{colours}"}
    for col, name in (("value", title), ("x_top", top), ("y_right", right), ("y_outer", outer), ("part_1", shapes), ("part_2", colours)):
        if col not in cols:
            continue
        name = name.strip()
        taken = name in cols or name in heads.values() or any(name == plain[c] for c in plain if c in cols and c != col)
        heads[col] = name if name and not taken else plain[col]
    return heads


# the columns written only when some row has a value in them
_AFTER_X = (
    "x_group",         # a second row of x labels: the name of each bar's group of bars
    "x_coord_2",       # a second number printed with x, in brackets: "50% (71)", "5032 (166)"
    "x_printed",       # the number printed at a bar's end, where it is not the measured one
    "x_top",           # the top axis's values, or the name in a facet strip on top
    "x_top_group",     # the group named over such strips (DM, MU ... over three each: s10664-022-10192-9-032)
)
_AFTER_Y = (
    "y_right",         # the right axis's values (a series read on both scales), or a side strip's name
    "y_outer",         # the values of a third y scale, further right
    "y_base",          # stacked areas: each band's bottom (its own share is y_coord - y_base)
    "z_coord",         # ternary plots: the third component (bottom, right, left sides)
    "value",           # heat maps: what each tile's (or point's) colour stands for on the colour bar
)
_AT_END = (
    "line_style",      # a line's: solid, dash, dot, dash-dot ..., in a graph where some are not solid
    "label",           # text printed beside points (values, names)
    "axis",            # a graph with a scale on both sides: which one each value is read against
    "confidence",      # points reconstructed (flattened markers rebuilt): how sure each is
)


def _columns(rows: list[Row], args: argparse.Namespace) -> list[str]:
    """The columns written for these rows, each by its field: for the CSV,
    the JSON document and the habits alike (column_heads names them)."""
    use = ColumnUse.of(rows)
    base = ["page", "graph", "symbol", "series", "legend_key", "x_coord", "y_coord", "color", "color_hex"]
    cols = [*base[:4], *(c for c in ("part_1", "part_2") if c in use), "legend_key", "x_coord", *(c for c in _AFTER_X if c in use), "y_coord", *(c for c in _AFTER_Y if c in use)]
    cols += ["color", "color_hex", *(c for c in _AT_END if c in use)]
    if args.rotation:
        cols.append("rotation")
    if args.sizesymbol:
        cols.append("symbol_size")
    if "x_coord_low" in use or "y_coord_low" in use:
        # an axis without tick marks, its label centres taken as ticks: the
        # range each value may really lie in
        cols += ["x_coord_low", "x_coord_high", "y_coord_low", "y_coord_high"]
    if args.errbars:
        cols += ["x_low", "x_high", "y_low", "y_high"]
    if args.internal:
        cols += ["pdf_x", "pdf_y"]
    if args.redraw and "direction" in use:
        cols.append("direction")
    return cols


def round_values(rows: list[Row], axis: str) -> None:
    """--integer: an axis's values rounded to whole numbers (category
    labels are left alone)."""
    for r in rows:
        if axis == "x" and r.x_num is not None and math.isfinite(r.x_num):
            r.x_num = round(r.x_num)
        elif axis == "y" and r.y_num is not None and math.isfinite(r.y_num):
            r.y_num = round(r.y_num)


# columns holding data values: written with the digits the PDF's precision
# justifies for that axis (x_digits / y_digits, see scales.value_digits)
VALUE_COLUMNS = {"x_coord", "x_coord_2", "x_top", "x_base", "y_coord", "y_right", "y_floor", "z_coord", "y_base", "x_low", "x_high", "y_low", "y_high",
                 "x_coord_low", "x_coord_high", "y_coord_low", "y_coord_high"}


def x_cell(row: Row, num: str, digits: int | None) -> str:
    """The x_coord cell: a point's x, or for a segment of a floating stack
    of horizontal bars its range "min,max" - its near and far ends, each
    with the digits of x (the user asked for the range so: discrate-023's
    model cells, 3368089.3417046-009's Likert shares), or for an arrow
    "tail,head" (charts.arrows: its direction kept).  When one end is
    zero only the other is written (the user asked for this)."""
    if row.x_base is not None and row.x_num is not None:
        return _range_cell(row, "x_base", "x_coord", num, digits)
    return cell(row, "x_coord", num, digits)


def y_cell(row: Row, num: str, digits: int | None) -> str:
    """The y_coord cell: a point's y, or for an upright bar standing on
    nothing its range "min,max", as a floating horizontal bar's x (x_cell);
    one end zero, only the other."""
    if row.has("y_floor") and row.y_num is not None:
        return _range_cell(row, "y_floor", "y_coord", num, digits)
    return cell(row, "y_coord", num, digits)


def _range_cell(row: Row, lo_col: str, hi_col: str, num: str, digits: int | None) -> str:
    """A range "min,max" from two columns, each with the axis's digits;
    when one end is zero only the other (x_cell, y_cell)."""
    lo, hi = cell(row, lo_col, num, digits), cell(row, hi_col, num, digits)
    if _is_zero(lo):
        return hi
    if _is_zero(hi):
        return lo
    return f"{lo},{hi}"


def _is_zero(text: str) -> bool:
    """Whether a written number is zero ("0", "-0", "0.000")."""
    try:
        return float(text) == 0.0
    except ValueError:
        return False


def cell(row: Row, col: str, num: str, digits: int | None) -> str:
    """One CSV cell: a data value with the digits its precision justifies
    (unless --digits fixes them), other numbers with `num`."""
    v = row.get(col, "")
    if not isinstance(v, float):
        return "" if v is None else str(v)
    if math.isnan(v) and col in VALUE_COLUMNS:
        return "NA"                     # (an axis that could not be read: graphs.unread)
    # (a value of an axis labelled in exponent form: written so too)
    exp = col in VALUE_COLUMNS and row.get(col[0] + "_exp", False)
    if digits is None and col in VALUE_COLUMNS:
        n = row.get(col + "_digits", row.get(col[0] + "_digits", 6))   # (x_top, x_coord_2: their own)
        if exp:
            return exp_text(v, n)
        if math.isfinite(v) and abs(v) >= 10 ** n:
            # (a whole number longer than its digits: rounded, not written
            # with an exponent - 39876 to 4 digits is 39880, not 3.988e+04)
            return f"{round(v, n - 1 - math.floor(math.log10(abs(v)))):.0f}"
        return f"%.{int(n)}g" % v
    if exp:
        return exp_text(v, digits or 6)
    return num % v


def exp_text(v: float, n: int) -> str:
    """v in exponent form with n significant digits, trailing zeros of the
    mantissa dropped: 8.99243e+307, 2e+00."""
    if not math.isfinite(v):
        return f"{v:g}"
    mant, _, e = (f"{v:.{max(n, 1) - 1}e}").partition("e")
    if "." in mant:
        mant = mant.rstrip("0").rstrip(".")
    return mant + "e" + e


META_COLUMNS = ["page", "graph", "title", "figure", "caption", "tool", "tool_guess", "points",
                "x_tick_min", "x_tick_max", "y_tick_min", "y_tick_max"]
# graphs with a second scale (right y axis, top x axis): which, and its range
META_TWIN = ["axis2", "axis2_tick_min", "axis2_tick_max"]


# the x and y axes' descriptions (--redraw)
META_NAMES = ["x_description", "y_description"]


def _descriptions(info: RunInfo) -> dict[tuple[int, int], tuple[str, str]]:
    """Each graph's x and y descriptions; those of a lattice whose panels
    have their own one after another: "mu | sigma"."""
    out = dict(info.axis_names)
    panels: dict[tuple[int, int], list[tuple[str, str]]] = {}
    for (page, graph, _rect), names in info.panel_names.items():
        panels.setdefault((page, graph), []).append(names)
    for key, named in panels.items():
        x, y = (" | ".join(dict.fromkeys(n[i] for n in named)) for i in range(2))
        out[key] = (x, y)
    return out


def write_meta(path: str, records: list[MetaRecord], num: str = "%g", names: dict[tuple[int, int], tuple[str, str]] | None = None) -> None:
    """The --meta file: one row per graph (value_name when a graph has one;
    with `names`, its axes' descriptions)."""
    try:
        with open(path, "w", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            cols = META_COLUMNS + (META_TWIN if any(r.get("axis2") for r in records) else []) + \
                (["value_name"] if any(r.get("value_name") for r in records) else [])
            if names is not None:
                cols = cols + META_NAMES
            w.writerow(cols)
            for record in records:
                r = meta_cells(record)
                r["x_description"], r["y_description"] = (names or {}).get((record["page"], record["graph"] or 0), ("", ""))
                w.writerow([num % r[c] if isinstance(r[c], float) else r[c]
                            for c in cols])
    except OSError as e:
        sys.exit(f"error: {e}")
