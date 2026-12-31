#!/usr/bin/env python3
"""Draw the graphs that pdfgraph2csv read, from its output.

    pdfgraph2csv.py --redraw -o FILE.json FILE.pdf
    redraw.py FILE.json -o FILE-redrawn.pdf
    redraw.py FILE.json --original FILE.pdf -o FILE-both.pdf
    redraw.py [--dir DIR] FILE.pdf

The second puts each page of the original before the same page redrawn, both
shown at one size and place, so that going from page to page compares them.
The third does the same with the output it finds in DIR (default: the current
directory): FILE.json, or every FILE_PAGE_GRAPH.csv and their meta file
(FILE_meta.csv: --meta names another), whichever was written last.
Or, with less to go on, from its csv files (and its -meta file):

    redraw.py -o FILE-redrawn.pdf [--meta FILE.meta] FILE_1_1.csv FILE_1_2.csv ...

Every value is placed by the scale its axis' tick labels state, never by the
page position pdfgraph2csv found it at: a value or a scale misread shows as a
difference from the original.  Page positions (--internal) say only where the
plot stands on the page, how the bars and boxes of one category stand side by
side, and where the keys of a legend are.

With --internal a page is as large as the original's, each graph in its
place, turned upright where it lies on its side; without it, and from csv files given by name, a graph has a page of its own.

What the output does not hold is guessed: the frame round the plot, the place of a legend without marker keys.

Needs matplotlib (pdfgraph2csv itself does not), and pikepdf for --original.
"""
from __future__ import annotations

import argparse
import bisect
import csv
import functools
import json
import math
import os
import re
import sys
import tempfile
import textwrap
from collections import defaultdict
from dataclasses import dataclass, field
from statistics import NormalDist, StatisticsError
from typing import TYPE_CHECKING, Any, Callable

import matplotlib

matplotlib.use("pdf")
matplotlib.rcParams["lines.scale_dashes"] = False       # (dashes given in points)
from matplotlib import font_manager, ticker
from matplotlib.axes import Axes
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.patches import Circle, Polygon, Rectangle, Wedge

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator, Sequence

Record = dict[str, Any]
Box = tuple[float, float, float, float]

_PAGE = (432.0, 324.0)              # a graph's own page, where its place is not known (points)
_PLOT = (60.0, 48.0, 412.0, 296.0)  # and the plot's box in it
_GRID_FRAC = 0.5                    # "tick marks" longer than this share of the plot are grid lines
_LINE_EM = 0.13                     # a line's width, in sizes of the tick labels (matplotlib: 1.5 at 10)
_DARK_GROUND = 170                  # of 255
_ROOM_PT = 30.0
_PLACES = (("pdf_x", "pdf_y"), ("label_x", "label_y"))      # the columns that are places on the page
_TICKS_IN_BOX_PT = 9.0
_FRAME_PT = 0.6
_TITLE_MAX = 160                    # characters of an axis' description shown
_GREY = "#444444"

# pdfgraph2csv's names of shapes, as matplotlib's markers, and the marker's
# extent over its nominal size
_MARKERS: dict[str, tuple[Any, float]] = {
    "circle": ("o", 1.0), "square": ("s", 1.0), "triangle": ("^", 1.0), "triangle-down": ("v", 1.0),
    "triangle-left": ("<", 1.0), "triangle-right": (">", 1.0), "diamond": ("D", 0.71), "thin-diamond": ("d", 1.0),
    "polygon": ("p", 1.0), "pentagon": ("p", 1.0), "hexagon": ("h", 1.0), "star": ("*", 1.0), "cross": ("x", 1.0), "plus": ("+", 1.0),
    "asterisk": ((6, 2, 0), 1.0), "square-plus": ("s", 1.0), "tick": ("|", 1.0), "vline": ("|", 1.0), "rectangle": ("s", 1.0),
    "image": ("s", 1.0), "arrow": (">", 1.0), "hline": ("_", 1.0), "tripod-down": ("1", 1.0), "tripod-up": ("2", 1.0),
    "tripod-left": ("3", 1.0), "tripod-right": ("4", 1.0),
    # (a mark of no known shape: characters seldom used, of any font)
    "unknown": ("$\u00a4$", 1.0), "unknown-2": ("$\u00a7$", 1.0), "unknown-3": ("$\u00b6$", 1.0),
}
_POINTING = {"down": "v", "left": "<", "right": ">"}      # (a triangle's direction: "up" else)
_OPEN = {"cross", "plus", "asterisk", "tick", "vline", "hline", "tripod-down", "tripod-up", "tripod-left", "tripod-right"}
# the dashes of a line whose own are not given, in line widths: (dash, gap ...)
_DASHES: dict[str, tuple[float, ...]] = {
    "dot": (1, 1.65), "dash": (3.7, 1.6), "long-dash": (7, 3), "dash-dot": (6.4, 1.6, 1, 1.6), "dash-dot-dot": (6.4, 1.6, 1, 1.6, 1, 1.6)}
_BOX_PARTS = ("box-min", "box-q1", "box-median", "box-q3", "box-max")
_NOT_MARKERS = {"line", "bar", "tile", "area", "stem", "errorbar", "band-upper", "band-lower", "bean-line", "candle-body", *_BOX_PARTS}


# ------------------------------------------------------------------ scales

_NORMAL = NormalDist()


def _power(v: float, k: float) -> float:
    return (v ** k - 1) / k if k else math.log(v)


def _curves(axis: Record, values: Sequence[float]) -> Callable[[float], float] | None:
    """The function that makes an axis of a bent scale even; None for a
    straight one, and for one known only by its labels (piecewise, symlog)."""
    kind = axis.get("scale")
    k = float((axis.get("scale_parameters") or {}).get("lambda", 0.0))
    whole = 100.0 if max(values, default=0.0) > 1.0 else 1.0       # (shares, or per cent)
    curves: dict[str, Callable[[float], float]] = {
        "log": math.log10, "sqrt": math.sqrt, "reciprocal": lambda v: 1 / v, "log1p": math.log1p, "asinh": math.asinh, "atanh": math.atanh,
        "probit": lambda v: _NORMAL.inv_cdf(v / whole), "logit": lambda v: math.log(v / (whole - v)), "asn": lambda v: math.asin(math.sqrt(v / whole)),
        "boxcox": lambda v: _power(v, k), "modulus": lambda v: math.copysign(_power(abs(v) + 1, k), v),
        "yj": lambda v: _power(v + 1, k) if v >= 0 else -_power(1 - v, 2 - k),
    }
    return curves.get(str(kind))


class Scale:
    """Where a value of an axis is on the page.

    Built from the tick labels: their values and the places of their ticks.
    A linear or log scale is the straight line through them; any other (a
    symlog or probability scale, one with a break) runs from label to label."""

    def __init__(self, axis: Record, lo: float, hi: float) -> None:
        self.kind = str(axis.get("scale") or "linear")
        self.names: dict[str, float] = {}
        self._at: Callable[[float], float] = lambda v: v
        labels = axis.get("labels") or {}
        places = labels.get("positions_page") or []
        if self.kind == "category":
            names = axis.get("categories") or labels.get("texts") or []
            if len(places) != len(names):
                places = [lo + (hi - lo) * (k + 0.5) / len(names) for k in range(len(names))]
            for name, at in zip(names, places):
                self.names.setdefault(str(name), at)
            return
        values = labels.get("values") or []
        self.log = self.kind == "log"
        factor = 10.0 ** labels["multiplier"] if labels.get("multiplier") else 1.0
        known = [(v * factor + (labels.get("offset") or 0.0), p) for v, p in zip(values, places) if isinstance(v, (int, float))]
        self.curve = _curves(axis, [v for v, _p in known])
        if self.log:
            known = [(v, p) for v, p in known if v > 0]
        ends = [(axis.get("value_min"), 0), (axis.get("value_max"), 1)]
        if len({v for v, _p in known}) < 2:
            page = (hi, lo) if axis.get("reversed") else (lo, hi)
            extent = axis.get("extent_page")
            if extent:
                page = (extent[1], extent[0]) if axis.get("reversed") else (extent[0], extent[1])
            known = [(float(v), page[i]) for v, i in ends if isinstance(v, (int, float)) and (v > 0 or not self.log)]
        if len({v for v, _p in known}) < 2:
            raise ValueError("an axis without two values")
        known.sort()
        if self.curve is None and self.kind not in ("linear", "date", "duration") and len(known) > 2:
            self._at = lambda v: _along(known, v)
            return
        if self.curve is None and (at := self._fitted(axis, known)) is not None:
            self._at = at
            return
        self._at = _straight([(t, p) for v, p in known if (t := self._even(v)) is not None])

    def _fitted(self, axis: Record, known: list[tuple[float, float]]) -> Callable[[float], float] | None:
        """The straight scale as stated, which leaves out a misprinted label
        ("-03" for -0.3) and knows a rounded one (6.5k): where most of the
        labels are on it."""
        fit = axis.get("fit") or {}
        slope, start = fit.get("a"), fit.get("b")
        if self.kind not in ("linear", "log") or not slope or start is None:
            return None

        def at(v: float) -> float:
            return ((math.log10(v) if self.log else v) - start) / slope
        near = sum(abs(at(v) - p) <= 1.0 for v, p in known)
        return at if 2 * near > len(known) else None

    def _even(self, v: float) -> float | None:
        if self.curve is None:
            return v
        try:
            return self.curve(v)
        except (ValueError, ZeroDivisionError, StatisticsError):
            return None

    def __call__(self, v: Any) -> float | None:
        """The page position of a value or a category's name; None where it
        has none."""
        if v is None or v == "":
            return None
        if self.names or self.kind == "category":
            name = str(v)
            if name not in self.names and (span := _numbers(name)) and len(same := [k for k in self.names if _numbers(k) == span]) == 1:
                return self.names[same[0]]      # (a range of values: "0.4,0.5" for "0.40-0.50")
            if name not in self.names and isinstance(v, (int, float)):
                # (names that are numbers, and a value between two of them)
                known = sorted((n, at) for k, at in self.names.items() if (n := _number(k)) is not None)
                return _along(known, v) if len({n for n, _at in known}) == len(self.names) > 1 else None
            if name not in self.names and (height := re.fullmatch(r"(.*),(-?[\d.]+(?:e-?\d+)?)", name)):
                # (a ridgeline: the row, and the height over it in rows)
                at = self.names.get(height[1])
                return None if at is None else at + float(height[2]) * self.step()
            return self.names.get(name)
        if not isinstance(v, (int, float)) or not math.isfinite(v):
            return None
        even = self._even(v)
        return None if even is None else self._at(even)

    def step(self) -> float:
        """The least distance between two categories, points."""
        at = sorted(set(self.names.values()))
        return min((b - a for a, b in zip(at, at[1:]) if b - a > 0.01), default=0.0)


def _numbers(name: str) -> tuple[float, ...]:
    """The two numbers of a range's name; () where it has not just two."""
    got = re.findall(r"(?<![\d.])(?:\d+\.?\d*|\.\d+)", name)
    return tuple(float(v) for v in got) if len(got) == 2 else ()


def _straight(known: list[tuple[float, float]]) -> Callable[[float], float]:
    """The least squares line through (value, place) pairs."""
    n = len(known)
    mv, mp = sum(v for v, _p in known) / n, sum(p for _v, p in known) / n
    slope = sum((v - mv) * (p - mp) for v, p in known) / sum((v - mv) ** 2 for v, _p in known)
    return lambda v: mp + slope * (v - mv)


def _along(known: list[tuple[float, float]], v: float) -> float:
    """A place on the line from label to label, the end pieces going on."""
    k = min(max(bisect.bisect_right([a for a, _p in known], v), 1), len(known) - 1)
    (v0, p0), (v1, p1) = known[k - 1], known[k]
    if v0 * v1 > 0 and v * v0 > 0 and (v1 / v0 >= 2 or v0 / v1 >= 2):
        v0, v1, v = math.log(abs(v0)), math.log(abs(v1)), math.log(abs(v))      # (the log part of a symlog scale)
    return p0 + (p1 - p0) * (v - v0) / (v1 - v0) if v1 != v0 else p0


# ------------------------------------------------------------------ input

@dataclass
class Graph:
    record: Record
    page: int
    number: int
    size: tuple[float, float]           # the page's
    box: Box                            # the plot's
    in_place: bool                      # `box` is the original's
    turn: int = 0                       # degrees clockwise that make it upright, as `box` has it already
    axes: dict[str, Record] = field(default_factory=dict)
    scales: dict[str, Scale] = field(default_factory=dict)
    rows: list[Record] = field(default_factory=list)
    shares: bool = False                # a page with the others of its page, though not in its place


def rows_of(record: Record) -> list[Record]:
    """A graph's points as one dict each (a column of one value for every
    point is written once)."""
    data = record.get("data") or {}
    total = (record.get("points") or {}).get("total") or max((len(v) for v in data.values() if isinstance(v, list)), default=1)
    pairs = {"x_range", "y_range", "x_err", "y_err", "x_bounds", "y_bounds"}
    out: list[Record] = [{} for _ in range(total)]
    for col, v in data.items():
        single = not isinstance(v, list) or col in pairs and len(v) == 2 and not any(isinstance(e, list) or e is None for e in v)
        for i, row in enumerate(out):
            e = v if single else v[i] if i < len(v) else None
            if e is not None:
                row[col] = e
    return out


def read_json(path: str) -> list[Graph]:
    with open(path, encoding="utf-8") as f:
        doc = json.load(f)
    if doc.get("format") != "pdfgraph2csv-json":
        raise SystemExit(f"{path}: not the --json output of pdfgraph2csv")
    sizes = (doc.get("source") or {}).get("page_sizes") or {}
    out = []
    for record in doc.get("graphs", []):
        page, box = record["page"], record.get("plot_box")
        size = sizes.get(str(page))
        placed = bool(box and size)
        g = Graph(record, page, record.get("graph", 1), tuple(size) if placed else _PAGE, tuple(box) if placed else _PLOT, placed)
        g.axes, g.rows = dict(record.get("axes") or {}), rows_of(record)
        turn = next((int(r["rotation"]) for r in g.rows if r.get("rotation")), 0) if placed else 0
        if record.get("rotation") and placed:
            _from_page(g, int(record["rotation"]))
        elif turn:
            # (the plot's box and its ticks are given as in the upright
            # graph, the points' places as on the page)
            _turn(g, turn)
        _light_ground(g)
        if placed and box:
            g.box = _to_axis_lines(g)
        out.append(g)
    return out


def _turn(g: Graph, turn: int) -> None:
    w, h = g.size
    for r, at in ((r, at) for r in g.rows for at in _PLACES):
        if at[0] in r and at[1] in r:
            x, y = r[at[0]], r[at[1]]
            r[at[0]], r[at[1]] = (y, w - x) if turn == 90 else (h - y, x) if turn == -90 else (w - x, h - y)
    g.turn, g.size = turn, (h, w) if turn in (90, -90) else (w, h)


def _from_page(g: Graph, turn: int) -> None:
    """The same where the box and the ticks are given as on the page too:
    the x axis then runs up it."""
    w, h = g.size
    x0, y0, x1, y1 = g.box
    if turn == 180:
        # (seen only where upright panels were read with x and y exchanged:
        # the box is kept, and each axis laid along its own side)
        wide, high = x1 - x0, y1 - y0
        along: dict[str, Callable[[float], float]] = {"x": lambda p: x0 + (p - y0) * wide / high, "y": lambda p: y0 + (p - x0) * high / wide}
        for r, at in ((r, at) for r in g.rows for at in _PLACES):
            if at[0] in r and at[1] in r:
                r[at[0]], r[at[1]] = along["x"](r[at[1]]), along["y"](r[at[0]])
    else:
        along = {"x": lambda p: p, "y": lambda p: w - p} if turn == 90 else {"x": lambda p: h - p, "y": lambda p: p}
        g.box = (y0, w - x1, y1, w - x0) if turn == 90 else (h - y1, x0, h - y0, x1)
        _turn(g, turn)
    for name, axis in g.axes.items():
        to, across = (along["x"], along["y"]) if name.startswith("x") else (along["y"], along["x"])
        axis = g.axes[name] = dict(axis)
        for part in ("labels", "ticks"):
            if (axis.get(part) or {}).get("positions_page"):
                axis[part] = axis[part] | {"positions_page": [None if p is None else to(p) for p in axis[part]["positions_page"]]}
        axis.pop("fit", None)
        if axis.get("labels"):
            axis["labels"] = {k: v for k, v in axis["labels"].items() if k not in ("extents_page", "angle")}
        if axis.get("extent_page"):
            axis["extent_page"] = sorted(to(p) for p in axis["extent_page"])
        if axis.get("line_at") is not None:
            axis["line_at"] = across(axis["line_at"])
        if turn in (90, -90) and name.startswith("y") == (turn == 90):
            axis["reversed"] = not axis.get("reversed")


def _light_ground(g: Graph) -> None:
    """Drop a dark background: a bar, a marker or a panel's heading taken
    for it in every one seen."""
    ground = str(g.record.get("background") or "")
    if re.fullmatch(r"#[0-9a-fA-F]{6}", ground) and sum(int(ground[i:i + 2], 16) for i in (1, 3, 5)) < _DARK_GROUND * 3:
        g.record = {k: v for k, v in g.record.items() if k != "background"}


def _to_axis_lines(g: Graph) -> Box:
    """The plot's box without the tick marks it may take in: from the axis
    lines, where they are near its left and lower sides."""
    x0, y0, x1, y1 = g.box
    left, low = (g.axes.get(n) or {} for n in ("y", "x"))
    if left.get("line") and left.get("line_at") is not None and abs(left["line_at"] - x0) <= _TICKS_IN_BOX_PT:
        x0 = left["line_at"]
    if low.get("line") and low.get("line_at") is not None and abs(low["line_at"] - y0) <= _TICKS_IN_BOX_PT:
        y0 = low["line_at"]
    return x0, y0, x1, y1


_CSV_NAMES = {"x_coord": ("x", "x_coord", "x_cat"), "y_coord": ("y", "y_coord", "y_cat")}
_CSV_PLAIN = {"symbol", "series", "legend_key", "color", "color_hex", "x_base", "y_base", "z_coord", "symbol_size", "rotation", "label", "line_style", "direction", "axis"}


def _number(s: str) -> float | None:
    try:
        return float(s)
    except ValueError:
        return None


def _csv_rows(lines: Iterable[str]) -> Iterator[Record]:
    """The rows of a csv file, in which each graph can start with its own
    line of names."""
    names: list[str] = []
    for cells in csv.reader(lines):
        if not names or {"x_coord", "y_coord"} <= set(cells):
            names = cells
        elif cells:
            yield dict(zip(names, cells))


def read_csv(paths: Sequence[str], meta: str | None) -> list[Graph]:
    told: dict[tuple[str, str], Record] = {}
    if meta:
        with open(meta, encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                told[r.get("page", ""), r.get("graph", "")] = r
    tables: dict[tuple[str, str, str], list[Record]] = {}
    for path in paths:
        with open(path, encoding="utf-8", newline="") as f:
            for r in _csv_rows(f):
                # (the panels of a lattice are one file: told apart by the
                # names in the strips over and beside them)
                panel = " | ".join(v for k, v in r.items() if k in ("x_top_coord", "y_right_coord") and v and _number(v) is None)
                tables.setdefault((r.get("page") or "1", r.get("graph") or "1", panel), []).append(r)
    out = [_csv_graph(key, rows, told.get(key[:2], {})) for key, rows in tables.items()]
    for g in out:
        # (the meta file gives a lattice's ticks, not each panel's)
        g.record["alone"] = sum((o.page, o.number) == (g.page, g.number) for o in out) == 1
    return out


# ------------------------------------------------------------------ the output of a pdf, by its name

_META_NAMES = ("{}_meta.csv", "{}-meta.csv", "{}.meta.csv", "{}.meta")


def csv_parts(name: str) -> tuple[str, int, int] | None:
    """A csv file's pdf, page and graph, read from the right: "f_1_2_3.csv"
    is graph 3 of page 2 of f_1.pdf."""
    parts = name[:-len(".csv")].rsplit("_", 2) if name.endswith(".csv") else []
    if len(parts) != 3 or not all(re.fullmatch(r"[1-9][0-9]*", p) for p in parts[1:]):
        return None
    return parts[0], int(parts[1]), int(parts[2])


def find_output(pdf: str, where: str, meta: str | None) -> tuple[str | None, list[str], str | None]:
    """The output of pdfgraph2csv for a pdf in a directory: its json file,
    or its csv files in page and graph order and their meta file; the last
    written where there are both.  SystemExit where something is missing."""
    base = os.path.basename(pdf)
    stem = base[:-4] if base.lower().endswith(".pdf") else base
    tables = sorted(((page, graph, name) for name in os.listdir(where) if (parts := csv_parts(name)) and parts[0] == stem
                     for page, graph in [parts[1:]]))
    found = [os.path.join(where, name) for _p, _g, name in tables]
    doc: str | None = os.path.join(where, stem + ".json")
    if not os.path.isfile(str(doc)):
        doc = None
    if not doc and not found:
        raise SystemExit(f"error: no output of pdfgraph2csv for {base} in {os.path.abspath(where)}: neither {stem}.json nor {stem}_PAGE_GRAPH.csv")
    if doc and found:
        last = max(found, key=os.path.getmtime)
        newer = os.path.getmtime(str(doc)) >= os.path.getmtime(last)
        used, other = (doc, "csv files") if newer else (f"{stem}_PAGE_GRAPH.csv", f"{stem}.json")
        print(f"both json and csv output found: the latest is used, {os.path.basename(used)} (later than the {other})" if newer else
              f"both json and csv output found: the latest is used, {used} (later than {other})", file=sys.stderr)
        if newer:
            found = []
        else:
            doc = None
    if doc:
        return doc, [], None
    if meta:
        places = [os.path.join(where, meta), meta]
    else:
        places = [os.path.join(where, name.format(stem)) for name in _META_NAMES]
    metas = [p for p in places if os.path.isfile(p)]
    if not metas:
        raise SystemExit(f"error: no meta file for {base} in {os.path.abspath(where)}: {meta or ' or '.join(n.format(stem) for n in _META_NAMES[:2])} "
                         "(pdfgraph2csv.py --redraw -meta writes it; --meta names another)")
    return None, found, metas[0] if meta else max(metas, key=os.path.getmtime)


def check_csv(paths: Sequence[str], meta: str) -> None:
    """SystemExit unless the csv files are all those the meta file tells of,
    each with as many rows as it says."""
    rows: dict[tuple[str, str], int] = defaultdict(int)
    faults = []
    for path in paths:
        name = os.path.basename(path)
        with open(path, encoding="utf-8", newline="") as f:
            table = list(csv.reader(f))
        if not table or not {"page", "graph", "x_coord", "y_coord"} <= set(table[0]):
            faults.append(f"{name}: not a csv file of pdfgraph2csv, or one written with --namecol")
            continue
        page, graph = table[0].index("page"), table[0].index("graph")
        for r in table[1:]:
            rows[r[page], r[graph]] += 1
        parts = csv_parts(name)
        if parts and any(r[page] != str(parts[1]) for r in table[1:]):
            faults.append(f"{name}: holds points of another page")
    if faults:
        raise SystemExit("\n".join(f"error: {f}" for f in faults))
    with open(meta, encoding="utf-8", newline="") as f:
        told = list(csv.DictReader(f))
    if told and not {"page", "graph", "points"} <= set(told[0]):
        raise SystemExit(f"error: {os.path.basename(meta)}: not a meta file of pdfgraph2csv")
    listed = {(r["page"], r["graph"]): int(r["points"] or 0) for r in told if int(r["points"] or 0)}
    for (p, g), n in listed.items():
        if (p, g) not in rows:
            faults.append(f"missing: the csv file of page {p} graph {g}, which {os.path.basename(meta)} lists")
        elif rows[p, g] != n:
            faults.append(f"page {p} graph {g}: {rows[p, g]} rows in the csv file, {n} in {os.path.basename(meta)}: not of one run")
    faults += [f"page {p} graph {g}: a csv file, but not in {os.path.basename(meta)}: not of one run" for p, g in rows if (p, g) not in listed]
    if faults:
        raise SystemExit("\n".join(f"error: {f}" for f in faults))


def graphs_of_pdf(pdf: str, where: str, meta: str | None) -> list[Graph]:
    """The graphs of the output found for a pdf, each on its page of it."""
    import pikepdf  # (needed for the original alone)

    if not os.path.isfile(pdf):
        raise SystemExit(f"error: no file {pdf}")
    if not os.path.isdir(where):
        raise SystemExit(f"error: no directory {where}")
    doc, tables, meta = find_output(pdf, where, meta)
    files = [doc] if doc else [*tables, str(meta)]
    old = [os.path.basename(p) for p in files if os.path.getmtime(p) < os.path.getmtime(pdf)]
    if old:
        raise SystemExit(f"error: written before {os.path.basename(pdf)} was last changed: {', '.join(old[:5])}{' ...' if len(old) > 5 else ''}: run pdfgraph2csv again")
    with pikepdf.open(pdf) as d:
        sizes = [(abs(float(b[2]) - float(b[0])), abs(float(b[3]) - float(b[1]))) for b in (p.mediabox for p in d.pages)]
    if tables:
        check_csv(tables, str(meta))
    graphs = read_json(doc) if doc else read_csv(tables, meta)
    beyond = sorted({g.page for g in graphs if not 1 <= g.page <= len(sizes)})
    if beyond:
        raise SystemExit(f"error: {os.path.basename(pdf)} has {len(sizes)} pages, and the output is of page {', '.join(map(str, beyond))}: not of this pdf")
    if tables:
        by_page: dict[int, list[Graph]] = defaultdict(list)
        for g in graphs:
            by_page[g.page].append(g)
        for page, gs in by_page.items():
            _lend_scales(gs)
            placed = [_place(g, sizes[page - 1]) for g in gs]
            if not all(placed):
                print(f"page {page}: its csv files do not tell all places on the page, so its graphs are drawn side by side "
                      "(pdfgraph2csv.py --redraw -meta writes them)", file=sys.stderr)
                _side_by_side(gs, sizes[page - 1])
            else:
                _in_line(gs)
                _apart(gs)
    elif any(not g.in_place for g in graphs):
        raise SystemExit(f"error: {os.path.basename(str(doc))} has no places on the page: written without --redraw")
    return graphs


_SCALE_OFF_PT = 0.75        # points of a straight (or log) scale lie this near it
_ALONE_PT = 40.0            # an axis whose points have one value reaches this far to either side
_BOX_PAD = 0.03             # a plot reaches this share of its length beyond its points and ticks
_LABELS_MAX = 6             # ticks chosen for a scale whose own are not known


def _place(g: Graph, size: tuple[float, float]) -> bool:
    """Give a csv file's graph its place on the page: its points' places
    (pdf_x, pdf_y) and values tell each axis's scale, and with the ticks'
    ends the plot's box.  False where they do not."""
    if not g.rows or any(r.get(k) is None for r in g.rows for k in ("pdf_x", "pdf_y")):
        return False
    g.size = size
    if turn := next((int(float(r["rotation"])) for r in g.rows if _number(str(r.get("rotation") or "0"))), 0):
        _turn(g, turn)
    ends = {}
    for name in ("x", "y"):
        got = _place_axis(g, name)
        if got is None:
            return False
        ends[name] = got
    for name in [n for n in g.axes if n not in ("x", "y")]:
        if (more := _place_axis(g, name)) is not None:
            ends[name[0]] = (min(ends[name[0]][0], more[0]), max(ends[name[0]][1], more[1]))
    g.box = (ends["x"][0], ends["y"][0], ends["x"][1], ends["y"][1])
    g.in_place = True
    text = min(8.0, max(3.5, min(g.box[2] - g.box[0], g.box[3] - g.box[1]) / 14))
    # (numbers on narrow bars are set to fit them)
    text = max(3.0, min([text, *(float(r["symbol_size"]) / (0.5 * len(str(r["label"]))) for r in g.rows
                                 if r.get("symbol") == "bar" and r.get("label") and r.get("symbol_size") and g.axes["x"]["scale"] == "category")]))
    for a in g.axes.values():
        a.setdefault("labels", {})["size"] = text
    return True


def _rows_on(g: Graph, name: str) -> list[Record]:
    """The rows read against an axis (y or y_right ...)."""
    if name in ("x", "y"):
        other = {"x": "top", "y": "right"}[name]
        return [r for r in g.rows if other not in str(r.get("axis") or "")] or g.rows
    return [r for r in g.rows if name.split("_")[1] in str(r.get("axis") or "")]


def _place_axis(g: Graph, name: str) -> tuple[float, float] | None:
    """An axis's scale from the points read against it; from where to where
    it runs."""
    side = name[0]
    axis, page = g.axes[name], f"pdf_{side}"
    points = [r for r in _rows_on(g, name) if not r.get("legend_key")]
    if axis["scale"] == "category":
        at: dict[str, list[float]] = defaultdict(list)
        for r in points:
            if r.get(f"{side}_cat"):
                at[str(r[f"{side}_cat"])].append(r[page])
        if not at:
            return None
        mids = {n: (min(v) + max(v)) / 2 for n, v in at.items()}
        names = sorted(mids, key=lambda n: mids[n])
        axis |= {"categories": names, "labels": {"texts": names, "positions_page": [mids[n] for n in names]}}
        places = [mids[n] for n in names]
        step = min((b - a for a, b in zip(places, places[1:]) if b - a > 0.5), default=0.0)
        every = [p for v in at.values() for p in v]
        half = step / 2 or max((float(r.get("symbol_size") or 0) for r in points), default=0.0) or 20.0
        return min(min(every) - 1, places[0] - half), max(max(every) + 1, places[-1] + half)
    known = sorted({(r[f"{side}_coord"], r[page]) for r in points if r.get(f"{side}_coord") is not None and math.isfinite(r[f"{side}_coord"])})
    if len({v for v, _p in known}) < 2:
        known = sorted({(r[f"{side}_coord"], r[page]) for r in _rows_on(g, name) if r.get(f"{side}_coord") is not None})
    if not known:
        # (values that could not be read, but places: shown there, no ticks)
        if name not in ("x", "y") or not points:
            return None
        for row in points:
            row[f"{side}_coord"] = row[page]
        ends = min(row[page] for row in points), max(row[page] for row in points)
        lo, hi = (ends[0] - _ALONE_PT, ends[1] + _ALONE_PT) if ends[1] - ends[0] < 1 else ends
        axis |= {"scale": "linear", "labels": {"values": [lo, hi], "texts": ["", ""], "positions_page": [lo, hi]}}
        pad = _BOX_PAD * (hi - lo)
        return lo - pad, hi + pad
    if len({v for v, _p in known}) < 2:
        # (one value: at its place, on the scale of another panel of the
        # lattice, else on one that puts it in the middle)
        v, at = known[0]
        slope = float(g.record.get(f"slope_{side}") or 0.0) or _ALONE_PT / (abs(v) or 1.0)
        known = sorted({(v, at), (v - _ALONE_PT / slope, at - _ALONE_PT), (v + _ALONE_PT / slope, at + _ALONE_PT)})
        axis["alone"] = v
    fits: list[tuple[float, str, Callable[[float], float]]] = []
    for kind in ("linear", "log"):
        if kind == "log" and known[0][0] <= 0:
            continue
        even: Callable[[float], float] = math.log10 if kind == "log" else float
        try:
            line = _straight([(even(v), p) for v, p in known])
        except OverflowError:
            continue
        off = sorted(abs(line(even(v)) - p) for v, p in known)
        fits.append((off[int(0.9 * (len(off) - 1))], kind, lambda v, line=line, even=even: line(even(v))))     # type: ignore[misc]
    if "alone" in axis or not fits:
        fits = fits[:1]
    off_by, kind, place = min(fits, key=lambda f: f[0]) if fits else (math.inf, "piecewise", float)
    ticks = [v for v in (() if not g.record.get("alone", True) else (axis.get("tick_min"), axis.get("tick_max"))) if v is not None and (v > 0 or kind == "linear")]
    if off_by > _SCALE_OFF_PT:
        # (neither: a broken or otherwise bent scale, from point to point)
        level: dict[float, list[float]] = defaultdict(list)
        for v, p in known:
            level[v].append(p)
        kind = "piecewise"
        place = functools.partial(_along, [(v, sum(ps) / len(ps)) for v, ps in sorted(level.items())])
    values = [v for v, _p in known]
    base = [b for r in points if (b := r.get(f"{side}_base")) is not None]
    whole = [v for v in [*values, *ticks, *base] if v > 0 or kind != "log"]
    lo, hi = (min(ticks), max(ticks)) if len(set(ticks)) == 2 else (min(whole), max(whole))
    chosen = [float(t) for t in (ticker.LogLocator() if kind == "log" else ticker.MaxNLocator(_LABELS_MAX, steps=[1, 2, 5, 10])).tick_values(lo, hi) if lo * (1 - 1e-9) <= t <= hi * (1 + 1e-9) or lo <= t <= hi]
    chosen = sorted({*chosen, *(ticks if len(chosen) < 2 else ())}) or [lo, hi]
    if "alone" in axis:
        chosen, ticks = [axis["alone"]], []
    axis |= {"scale": kind, "labels": {"values": chosen, "texts": [f"{t:g}" for t in chosen], "positions_page": [place(t) for t in chosen]}}
    if len(chosen) < 2:
        # (one label does not make a scale: two values without theirs)
        axis["labels"] |= {"values": [min(whole), *chosen, max(whole)], "texts": ["", *(f"{t:g}" for t in chosen), ""],
                           "positions_page": [place(t) for t in (min(whole), *chosen, max(whole))]}
    if kind == "piecewise":
        axis["labels"] |= {"values": values, "positions_page": [p for _v, p in known], "texts": [f"{v:g}" for v in values]}
    if axis["labels"]["positions_page"][0] > axis["labels"]["positions_page"][-1]:
        axis["reversed"] = True
    told = [place(t) for t in ticks]
    reach = [r[page] for r in points] + ([known[0][1], known[-1][1]] if "alone" in axis else []) + told + ([place(b) for b in base if b > 0 or kind != "log"])
    start, end = min(reach), max(reach)
    pad = _BOX_PAD * (end - start) or 5.0
    foot = place(0.0) if kind == "linear" and any(r.get("symbol") in ("bar", "stem", "area") for r in points) else None
    if foot is not None and side == ("x" if g.axes["y"]["scale"] == "category" else "y"):
        start, end = min(start, foot), max(end, foot)
        return (start if abs(start - foot) < 0.1 else start - pad), (end if abs(end - foot) < 0.1 else end + pad)
    return start - pad, end + pad


def _lend_scales(graphs: Sequence[Graph]) -> None:
    """Points a unit, of an axis of each lattice, for its panels whose points
    have one value."""
    for side in ("x", "y"):
        known: dict[int, float] = {}
        for g in graphs:
            at = sorted({(r[f"{side}_coord"], r[f"pdf_{side}"]) for r in g.rows if r.get(f"{side}_coord") is not None and r.get(f"pdf_{side}") is not None})
            if g.axes[side]["scale"] != "category" and at and at[-1][0] > at[0][0] and at[-1][1] != at[0][1]:
                known.setdefault(g.number, (at[-1][1] - at[0][1]) / (at[-1][0] - at[0][0]))
        for g in graphs:
            g.record[f"slope_{side}"] = known.get(g.number)


def _in_line(graphs: Sequence[Graph]) -> None:
    """Panels of one lattice in a row are as high as each other, those in a
    column as wide."""
    for i in (0, 1):
        sides = [(g.box[i], g.box[i + 2]) for g in graphs]
        for g in graphs:
            a, b = g.box[i], g.box[i + 2]
            same = [(c, d) for o, (c, d) in zip(graphs, sides) if o is g or o.number == g.number and o.turn == g.turn and min(b, d) - max(a, c) > 0.5 * min(b - a, d - c)]
            lo, hi = min(c for c, _d in same), max(d for _c, d in same)
            g.box = (lo, g.box[1], hi, g.box[3]) if i == 0 else (g.box[0], lo, g.box[2], hi)


def _apart(graphs: Sequence[Graph]) -> None:
    """Draw in the sides of plots that would lie over each other, the panels
    of a lattice: to half way between them."""
    for k, a in enumerate(graphs):
        for b in graphs[k + 1:]:
            (ax0, ay0, ax1, ay1), (bx0, by0, bx1, by1) = a.box, b.box
            wide, high = min(ax1, bx1) - max(ax0, bx0), min(ay1, by1) - max(ay0, by0)
            if wide <= 0 or high <= 0 or a.turn != b.turn:
                continue
            i = 0 if wide / min(ax1 - ax0, bx1 - bx0) < high / min(ay1 - ay0, by1 - by0) else 1
            low, up = (a, b) if a.box[i] + a.box[i + 2] <= b.box[i] + b.box[i + 2] else (b, a)
            if (wide if i == 0 else high) > 0.25 * min(low.box[i + 2] - low.box[i], up.box[i + 2] - up.box[i]):
                continue        # (one inside the other: an inset)
            mid = (low.box[i + 2] + up.box[i]) / 2
            low.box = tuple(mid - 0.5 if n == i + 2 else v for n, v in enumerate(low.box))      # type: ignore[assignment]
            up.box = tuple(mid + 0.5 if n == i else v for n, v in enumerate(up.box))            # type: ignore[assignment]


def _side_by_side(graphs: Sequence[Graph], size: tuple[float, float]) -> None:
    """Graphs whose places are not known, in rows on one page."""
    w, h = size
    across = max(1, min(len(graphs), round(math.sqrt(len(graphs) * w / h * 0.75))))
    down = -(-len(graphs) // across)
    cw, ch = w / across, min(h / down, 0.75 * w / across)
    text = min(8.0, max(3.0, cw / 40))
    for k, g in enumerate(graphs):
        x, top = (k % across) * cw, h - (k // across) * ch
        g.size, g.in_place, g.shares, g.turn = size, False, True, 0
        longest = max((len(str(n)) for n in g.axes["y"].get("categories") or ()), default=0)
        g.box = (x + min(max(6.0, 0.55 * longest + 3) * text, 0.45 * cw), top - ch + 4 * text, x + cw - 1.5 * text, top - 2.5 * text)
        for a in g.axes.values():
            (a.setdefault("labels", {}))["size"] = text


_CSV_SECOND = {"y_right_coord", "x_top_coord", "y_outer_coord"}
_CSV_KNOWN = {"page", "graph", "part_1", "part_2", "x_group", "x_coord_2", "x_printed", "x_top_group", "value", "confidence", "x_low", "x_high", "y_low", "y_high",
              "x_coord_low", "x_coord_high", "y_coord_low", "y_coord_high", "pdf_x", "pdf_y", *_CSV_PLAIN, *_CSV_NAMES}


def _second_scale(table: list[Record]) -> tuple[str, str] | None:
    """The axis (y_right or x_top) and the column of the points read on a
    second scale: named after its description, where it has one."""
    for r in table:
        for side, name in (("right", "y_right"), ("top", "x_top")):
            if side in (r.get("axis") or "") and not r.get(f"{name[0]}_coord"):
                for col, v in r.items():
                    if col not in _CSV_KNOWN and v and _number(v) is not None:
                        return name, col
    return None


def _csv_graph(key: tuple[str, str, str], table: list[Record], told: Record) -> Graph:
    kinds = {}
    # (NA: a value that could not be read, no name)
    table = [r | {c: "" for c in _CSV_NAMES if r.get(c) == "NA"} for r in table]
    for col, (axis, _num, _cat) in _CSV_NAMES.items():
        cells = [r.get(col) or "" for r in table]
        spans = bool(table) and all("," in (r.get(col) or "") for r in table if not int(r.get("legend_key") or 0)) and not any("bar" in r.get("symbol", "") for r in table)
        kinds[axis] = "category" if spans or any(c and _number(c) is None and not re.fullmatch(r"[^,]+,[^,]+", c) for c in cells) else "linear"
    rows = []
    second = _second_scale(table)
    for r in table:
        row: Record = {k: _number(v) if k in ("x_base", "y_base", "z_coord", "symbol_size") else v for k, v in r.items() if k in _CSV_PLAIN and v}
        row["legend_key"] = int(r.get("legend_key") or 0)
        row |= {k: _number(r[k]) for k in ("pdf_x", "pdf_y") if r.get(k)}
        for col, (axis, num, cat) in _CSV_NAMES.items():
            cell = r.get(col) or ""
            pair = [_number(c) for c in cell.split(",")] if "," in cell else []
            if kinds[axis] == "category":
                row[cat] = cell
            elif len(pair) == 2 and None not in pair:
                row[f"{axis}_range"], row[num] = pair, pair[1]
            elif cell:
                row[num] = _number(cell)
        if second and second[0].split("_")[1] in (r.get("axis") or "") and (v := _number(r.get(second[1]) or "")) is not None:
            row[f"{second[0][0]}_coord"] = v
        for name in ("filled", "open"):
            if str(row.get("symbol", "")).startswith(name + "-"):
                row["symbol"], row["filled"] = row["symbol"][len(name) + 1:], name == "filled"
        for axis in "xy":
            ends = [_number(r.get(f"{axis}_err_{e}") or r.get(f"{axis}_{e}") or "") for e in ("low", "high")]
            if None not in ends:
                row[f"{axis}_err"] = ends
        rows.append(row)
    g = Graph({"title": key[2] or told.get("title", ""), "kind": ""}, int(key[0]), int(key[1]), _PAGE, _PLOT, False)
    g.rows = rows
    for name in ("x_description", "y_description"):
        # (panels described each for itself, and named so)
        if " | " in str(told.get(name) or "") and (own := [d for d in told[name].split(" | ") if d in key[2].split(" | ")]):
            told = told | {name: own[0]}
            g.record["title"] = " | ".join(t for t in key[2].split(" | ") if t != own[0])
    for axis, num, cat in _CSV_NAMES.values():
        g.axes[axis] = {**{e: _number(told.get(f"{axis}_{e}") or "") for e in ("tick_min", "tick_max")}, "title": next((told[k] for k in told if k.startswith(axis) and ("title" in k or "desc" in k or "label" in k) and told[k]), "")}
        if kinds[axis] == "category":
            g.axes[axis] |= {"scale": "category", "categories": list(dict.fromkeys(str(r[cat]) for r in rows if r.get(cat)))}
            continue
        low = [v for r in rows for v in (r.get(num), r.get(f"{axis}_base"), *(r.get(f"{axis}_err") or ()), *(r.get(f"{axis}_range") or ())) if v is not None and math.isfinite(v)]
        if any(r.get("symbol") in ("bar", "stem", "area") for r in rows) and (axis == "y") == (kinds["y"] != "category"):
            low.append(0.0)
        a, b = min(low, default=0.0), max(low, default=1.0)
        log = a > 0 and b / a > 1e3
        pad = 0.04 * (b - a) or 0.5
        lo, hi = (a / 1.3, b * 1.3) if log else (a - pad if a != 0 else a, b + pad)
        ticks = (ticker.LogLocator() if log else ticker.MaxNLocator(6)).tick_values(lo, hi)
        ticks = [float(t) for t in ticks if lo <= t <= hi]
        if second and second[0][0] == axis:
            g.axes[second[0]] = {"scale": "linear", "tick_min": _number(told.get("axis2_tick_min") or ""), "tick_max": _number(told.get("axis2_tick_max") or ""),
                                 "title": "" if second[1] in _CSV_SECOND else second[1]}
        g.axes[axis] |= {"scale": "log" if log else "linear", "value_min": lo, "value_max": hi,
                         "labels": {"values": ticks, "texts": [f"{t:g}" for t in ticks]}}
    return g


# ------------------------------------------------------------------ drawing

def _shown(text: str) -> str:
    """A text as matplotlib takes it, powers of ten raised."""
    text = str(text).replace("\\", "\\\\").replace("$", r"\$")
    return re.sub(r"(\d)\^([−-]?[\d.]+)", lambda m: f"{m[1]}$^{{{m[2].replace('−', '-')}}}$", text)


_FAMILIES = (
    (re.compile(r"times|roman|serif(?<!sans)|cmr|sfrm|libertine|georgia|cambria|minion|garamond", re.IGNORECASE), ("Liberation Serif", "Nimbus Roman", "DejaVu Serif")),
    (re.compile(r"helvet|arial|liberation|nimbus|calibri|cmss|lmsans|roboto|open", re.IGNORECASE), ("Liberation Sans", "Arial", "Helvetica", "Nimbus Sans", "DejaVu Sans")),
)


def _family(font: str) -> str:
    """An installed family near the original's font."""
    have = {f.name for f in font_manager.fontManager.ttflist}
    for pattern, names in _FAMILIES:
        if pattern.search(font or ""):
            return next((n for n in names if n in have), "DejaVu Sans")
    return "DejaVu Sans"


class Drawing:
    """One graph on its page, everything placed in points."""

    def __init__(self, ax: Axes, g: Graph, beside: Sequence[Graph] = ()) -> None:
        self.ax, self.g = ax, g
        self.beside = [o for o in beside if o is not g]      # the other graphs of the page
        x0, y0, x1, y1 = self.box = g.box
        sizes = [a["labels"]["size"] for a in g.axes.values() if (a.get("labels") or {}).get("size")]
        self.size = sorted(sizes)[len(sizes) // 2] if sizes else 8.0
        fonts = [a["labels"].get("font") or "" for a in g.axes.values() if a.get("labels")]
        self.family = _family(fonts[0] if fonts else "")
        self.lw = _LINE_EM * self.size
        self.last = max((r["draw_order"] for r in g.rows if r.get("draw_order") is not None), default=0)
        for name, a in g.axes.items():
            if name == "z":
                continue
            try:
                g.scales[name] = Scale(a, *((x0, x1) if name.startswith("x") else (y0, y1)))
            except ValueError:
                pass
        # (not cut exactly at the frame: a marker on it is drawn whole)
        self.clip = Rectangle((x0, y0), x1 - x0, y1 - y0, transform=ax.transData)

    # -- places

    def scale(self, row: Record, axis: str) -> Scale | None:
        """The scale a point is read against: its `axis` column names one of
        two."""
        side = str(row.get("axis") or "")
        name = "x_top" if side == "top" else "y_outer" if "outer" in side else "y_right" if side == "right" else ""
        return self.g.scales.get(name if name.startswith(axis) else axis) or self.g.scales.get(axis)

    def at(self, row: Record, axis: str, value: Any = None) -> float | None:
        s = self.scale(row, axis)
        if s is None:
            return None
        if value is None:
            value = row.get(f"{axis}_cat") if s.kind == "category" else row.get(f"{axis}_coord")
            if value is None and s.kind == "category":
                value = row.get(f"{axis}_coord")
        return s(value)

    def across(self, row: Record, axis: str) -> float | None:
        """Where a bar or box stands among the others of its category: at its
        own place on the page, where that is known."""
        own = row.get(f"pdf_{axis}")
        return own if own is not None and self.g.in_place else self.at(row, axis)

    def turned(self, rows: Iterable[Record]) -> bool:
        """Do the bars run along x?"""
        if self.g.record.get("kind") == "bar_h":
            return True
        x, y = self.g.scales.get("x"), self.g.scales.get("y")
        if x is not None and y is not None and (x.kind == "category") != (y.kind == "category"):
            return y.kind == "category"
        rows = list(rows)
        if any(r.get("x_base") is not None for r in rows):
            return True
        # (two axes of numbers: the way the bars do not lie over each other)
        thick = max((float(r.get("symbol_size") or 0.0) for r in rows if r.get("symbol") == "bar"), default=0.0)

        def least(axis: str) -> float:
            at = sorted({round(p, 1) for r in rows if (p := self.at(r, axis)) is not None})
            return min((b - a for a, b in zip(at, at[1:])), default=math.inf)
        return thick > 0 and least("x") < 0.9 * thick <= least("y") < math.inf

    # -- parts

    def text(self, x: float, y: float, s: str, **kw: Any) -> None:
        self.ax.text(x, y, _shown(s), **{"fontsize": self.size, "family": self.family, "color": "black", **kw})

    def line(self, xs: Sequence[float], ys: Sequence[float], color: str, width: float | None = None, clip: bool = True, **kw: Any) -> None:
        ln = Line2D(xs, ys, color=color, linewidth=self.lw if width is None else width, solid_capstyle="butt", solid_joinstyle="round", **kw)
        self.ax.add_line(ln)
        if clip:
            ln.set_clip_path(self.clip)

    def patch(self, p: Any, clip: bool = True) -> None:
        self.ax.add_patch(p)
        if clip:
            p.set_clip_path(self.clip)

    def draw(self) -> None:
        rec, rows = self.g.record, self.g.rows
        x0, y0, x1, y1 = self.box
        ground = rec.get("background")
        if ground and ground.lower() != "#ffffff":
            self.patch(Rectangle((x0, y0), x1 - x0, y1 - y0, facecolor=ground, edgecolor="none", zorder=0), clip=False)
        around = {"polar": self.polar, "radar": self.radar, "ternary": self.ternary, "parallel": self.parallel}.get(str(rec.get("kind")))
        if around is not None and self.g.in_place:
            around([r for r in rows if not r.get("legend_key")])
            self.legend([r for r in rows if r.get("legend_key")], [])
            return
        for name in list(self.g.axes):
            if name in self.g.scales:
                self.axis(name)
        self.frame()
        self.headings()
        keys = [r for r in rows if r.get("legend_key")]
        points = [r for r in rows if not r.get("legend_key")]
        for part in (self.areas, self.bands, self.tiles, self.bars, self.stems, self.boxes, self.lines, self.errors, self.markers, self.labels):
            part(points)
        self.legend(keys, points)

    # -- plots without two straight axes

    def hub(self) -> tuple[float, float, float, float]:
        """A round plot's centre, its radius and what a point of it is
        worth."""
        x, y = self.g.axes["x"]["extent_page"], self.g.axes["y"]["extent_page"]
        return (x[0] + x[1]) / 2, (y[0] + y[1]) / 2, (x[1] - x[0]) / 2, float(self.g.axes["y"]["fit"]["a"])

    def rings(self) -> None:
        cx, cy, radius, unit = self.hub()
        for k in ticker.MaxNLocator(5).tick_values(0, radius * unit):
            if 0 < k <= radius * unit * 1.001:
                self.patch(Circle((cx, cy), k / unit, facecolor="none", edgecolor="#b0b0b0", linewidth=0.5), clip=False)
                self.text(cx + k / unit * 0.92, cy + k / unit * 0.38, f"{k:g}")
        self.patch(Circle((cx, cy), radius, facecolor="none", edgecolor="black", linewidth=_FRAME_PT), clip=False)

    def spoke(self, name: str, degrees: float) -> None:
        cx, cy, radius, _unit = self.hub()
        c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
        self.line([cx, cx + radius * c], [cy, cy + radius * s], "#b0b0b0", 0.5, clip=False)
        self.text(cx + (radius + self.size) * c, cy + (radius + self.size) * s, name, ha="left" if c > 0.1 else "right" if c < -0.1 else "center", va="center")

    def polar(self, points: list[Record]) -> None:
        cx, cy, _radius, unit = self.hub()
        self.rings()
        for k in range(0, 360, 45):
            self.spoke(f"{k}°", k)
        spots = []
        for r in points:
            a, v = r.get("x_coord"), r.get("y_coord")
            if a is not None and v is not None:
                spots.append((r, cx + v / unit * math.cos(math.radians(a)), cy + v / unit * math.sin(math.radians(a))))
        bars = [r for r, _x, _y in spots if r["symbol"] == "bar"]
        for r in bars:
            half = 0.4 * 360 / len(bars)
            self.patch(Wedge((cx, cy), r["y_coord"] / unit, r["x_coord"] - half, r["x_coord"] + half, facecolor=_colour(r), edgecolor="none"), clip=False)
        self.around([s for s in spots if s[0]["symbol"] != "bar"], closed=False)

    def around(self, spots: list[tuple[Record, float, float]], closed: bool) -> None:
        paths: dict[Any, list[tuple[Record, float, float]]] = defaultdict(list)
        for s in spots:
            if s[0]["symbol"] in ("line", "area") or closed:
                paths[s[0].get("series"), _colour(s[0])].append(s)
            if s[0]["symbol"] not in _NOT_MARKERS:
                self.marker(s[0], s[1], s[2])
        for path in paths.values():
            xy = [(x, y) for _r, x, y in path]
            if closed:
                self.patch(Polygon(xy, closed=True, facecolor=_colour(path[0][0]), alpha=0.2, edgecolor="none"), clip=False)
                xy.append(xy[0])
            self.line([p[0] for p in xy], [p[1] for p in xy], _colour(path[0][0]), clip=False)

    def radar(self, points: list[Record]) -> None:
        cx, cy, _radius, unit = self.hub()
        self.rings()
        # (a name is a direction: where its points are)
        ways: dict[str, float] = {}
        for r in points:
            if r.get("pdf_x") is not None and (r["pdf_x"], r["pdf_y"]) != (cx, cy):
                ways.setdefault(str(r.get("x_cat")), math.degrees(math.atan2(r["pdf_y"] - cy, r["pdf_x"] - cx)) % 360)
        for name, d in ways.items():
            self.spoke(name, d)
        spots = [(r, cx + r["y_coord"] / unit * math.cos(math.radians(d)), cy + r["y_coord"] / unit * math.sin(math.radians(d)))
                 for r in sorted(points, key=lambda r: ways.get(str(r.get("x_cat")), 0.0))
                 if (d := ways.get(str(r.get("x_cat")))) is not None and r.get("y_coord") is not None]
        self.around(spots, closed=True)

    def ternary(self, points: list[Record]) -> None:
        known = [r for r in points if r.get("pdf_y") is not None and None not in (r.get("x_coord"), r.get("y_coord"))]
        if not known:
            return
        x0, x1 = self.g.axes["x"]["extent_page"]
        side, tall = x1 - x0, (x1 - x0) * math.sqrt(0.75)
        foot = known[0]["pdf_y"] - known[0]["y_coord"] / 100 * tall
        self.patch(Polygon([(x0, foot), (x1, foot), ((x0 + x1) / 2, foot + tall)], closed=True, facecolor="none", edgecolor="black", linewidth=_FRAME_PT), clip=False)
        for k in range(20, 100, 20):
            f = k / 100
            for a, b in (((x0 + f * side, foot), (x0 + (f + 1) / 2 * side, foot + (1 - f) * tall)),
                         ((x0 + f * side, foot), (x0 + f / 2 * side, foot + f * tall)),
                         ((x0 + f / 2 * side, foot + f * tall), (x1 - f / 2 * side, foot + f * tall))):
                self.line([a[0], b[0]], [a[1], b[1]], "#d0d0d0", 0.4, clip=False)
        for r in known:
            self.marker(r, x0 + (r["x_coord"] + r["y_coord"] / 2) / 100 * side, foot + r["y_coord"] / 100 * tall)
        self.text((x0 + x1) / 2, foot - 2 * self.size, (self.g.axes["x"].get("title") or ""), ha="center", va="top")

    def parallel(self, points: list[Record]) -> None:
        """One upright axis a name, each with a scale of its own: the output
        gives that of the first, the others are taken from their points."""
        _x0, y0, _x1, y1 = self.box
        ways = self.g.scales["x"]
        spots: dict[Any, list[tuple[float, float]]] = defaultdict(list)
        for name, at in ways.names.items():
            here = [r for r in points if r.get("x_cat") == name and r.get("y_coord") is not None and r.get("pdf_y") is not None]
            foot, top = self.g.axes["y"].get("extent_page") or (y0, y1)
            self.line([at, at], [foot, top], "black", _FRAME_PT, clip=False)
            self.text(at, foot - self.size, name, ha="center", va="top")
            if len({r["y_coord"] for r in here}) > 1:
                place = _straight([(r["y_coord"], r["pdf_y"]) for r in here])
                for r in here:
                    spots[r.get("series"), _colour(r)].append((at, place(r["y_coord"])))
        for (_name, colour), path in spots.items():
            self.line([p[0] for p in path], [p[1] for p in path], colour)

    def axis(self, name: str) -> None:
        a, s = self.g.axes[name], self.g.scales[name]
        x0, y0, x1, y1 = self.box
        flat = name.startswith("x")
        if not flat and not (a.get("labels") or {}).get("angle") and self.on_end(a.get("labels") or {}):
            a.setdefault("labels", {})["angle"] = 90
        labels, ticks = a.get("labels") or {}, a.get("ticks") or {}
        far = a.get("position") in ("top", "right") or name in ("x_top", "y_right")
        roomy = self.room(flat, far)
        if not roomy and far and name in ("x", "y") and self.room(flat, False):
            far, roomy = False, True
        across = (x1 - x0) if not flat else (y1 - y0)
        length = ticks.get("length") or 0.3 * self.size
        grid = length > _GRID_FRAC * across
        white = str(self.g.record.get("background") or "#ffffff").lower() == "#ffffff"
        foot = (y1 if far else y0) if flat else (x1 if far else x0)
        if name == "y_outer":
            foot = a.get("line_at") or foot
        out = 1.0 if far else -1.0
        # (its tick marks where the labels' values belong)
        texts = labels.get("texts") or a.get("categories") or []
        values = texts if s.kind == "category" else labels.get("values") or []
        places = [s(v) if s.kind == "category" else s(_scaled(v, labels)) for v in values]
        angle = labels.get("angle") or (90 if flat and self.upright(labels, places, texts) else 0)
        mark = 0.0 if ticks.get("implicit") or grid else min(length, self.size)
        for p, t in zip(places, texts):
            if p is None:
                continue
            if grid:
                self.line([p, p] if flat else [x0, x1], [y0, y1] if flat else [p, p], "#d0d0d0" if white else "white", 0.5, zorder=0.5)
            elif mark:
                ends = [foot, foot + out * mark]
                self.line([p, p] if flat else ends, ends if flat else [p, p], "black", 0.5, clip=False)
            if not roomy:
                continue
            gap = foot + out * (mark + 0.35 * self.size)
            if flat:
                self.text(p, gap, t, ha="center" if angle in (0, 90, -90) else "right" if angle > 0 else "left", va="bottom" if far else "top",
                          rotation=angle, rotation_mode="anchor" if angle not in (0, 90, -90) else "default")
            else:
                self.text(gap, p, t, ha="left" if far else "right", va="center", rotation=angle)
        if a.get("title") and roomy:
            wide = max((len(str(t)) for t in texts), default=1) * 0.55 * self.size
            if not flat and angle in (90, -90):
                wide = self.size
            tall = wide if flat and angle in (90, -90) else 0.7 * wide if flat and angle else self.size
            away = foot + out * (mark + 0.9 * self.size + (tall if flat else wide))
            room = (x1 - x0) if flat else (y1 - y0)
            title = "\n".join(textwrap.wrap(textwrap.shorten(str(a["title"]), _TITLE_MAX, placeholder=" ..."), max(int(1.4 * room / (0.52 * self.size)), 12)))
            if flat:
                self.text((x0 + x1) / 2, away, title, ha="center", va="bottom" if far else "top", fontsize=1.05 * self.size)
            else:
                self.text(away, (y0 + y1) / 2, title, ha="left" if far else "right", va="center", rotation=90, fontsize=1.05 * self.size)

    def room(self, flat: bool, far: bool) -> bool:
        """Is there room for labels on that side of the plot?  Not between
        the panels of a grid that share them."""
        x0, y0, x1, y1 = self.box
        need = 1.3 * self.size if flat else 2.0 * self.size
        for o in self.beside:
            a0, b0, a1, b1 = o.box
            level = min(x1, a1) - max(x0, a0) if flat else min(y1, b1) - max(y0, b0)
            if level <= 0.3 * ((x1 - x0) if flat else (y1 - y0)):
                continue
            gap = ((b0 - y1) if far else (y0 - b1)) if flat else (a0 - x1) if far else (x0 - a1)
            if -1.0 <= gap < need:
                return False
        return True

    def on_end(self, labels: Record) -> bool:
        """Do the numbers beside a y axis run up the page (base R's)?"""
        return any(len(str(t)) >= 3 and e[1] - e[0] > 1.35 * self.size for t, e in zip(labels.get("texts") or [], labels.get("extents_page") or []))

    def upright(self, labels: Record, places: Sequence[float | None], texts: Sequence[str]) -> bool:
        """Are the labels under an x axis turned upright?  Their boxes say so
        (--internal): a name longer than two sizes in less than its length;
        else they are where they would not fit side by side."""
        long = max((len(str(t)) for t in texts), default=0)
        if long < 4:
            return False
        extents = labels.get("extents_page") or []
        if len(extents) == len(texts):
            return any(len(str(t)) == long and e[1] - e[0] < 0.25 * long * self.size for t, e in zip(texts, extents))
        at = sorted(p for p in places if p is not None)
        return min((b - a for a, b in zip(at, at[1:])), default=math.inf) < 0.5 * long * self.size

    def frame(self) -> None:
        """The plot's frame: whole for matplotlib and base R, none for
        ggplot2's grey ground, else the axis lines."""
        rec = self.g.record
        x0, y0, x1, y1 = self.box
        tool = f"{rec.get('tool') or ''} {rec.get('tool_guess') or ''}".lower()
        white = str(rec.get("background") or "#ffffff").lower() == "#ffffff"
        if not white:
            return
        if "matplotlib" in tool or re.search(r"\br\b", tool) or not tool.strip():
            self.patch(Rectangle((x0, y0), x1 - x0, y1 - y0, facecolor="none", edgecolor="black", linewidth=_FRAME_PT, zorder=3), clip=False)
            return
        self.line([x0, x1], [y0, y0], "black", _FRAME_PT, clip=False)
        self.line([x0, x0], [y0, y1], "black", _FRAME_PT, clip=False)
        if "y_right" in self.g.scales:
            self.line([x1, x1], [y0, y1], "black", _FRAME_PT, clip=False)

    def headings(self) -> None:
        """The plot's title, the names in the strips over and beside it."""
        x0, y0, x1, y1 = self.box
        over = y1 + 0.5 * self.size
        rec = self.g.record
        names = [n for n in dict.fromkeys(str(r["x_top"]) for r in self.g.rows if r.get("x_top") is not None and "x_top" not in self.g.scales)]
        title = str(rec.get("title") or "")
        beside = str((self.g.axes.get("y") or {}).get("title") or "")
        names, title = [n for n in names if n != beside], "" if title == beside else title      # (named by its y description)
        if not self.room(True, True):
            over, names, title = y1 - 1.3 * self.size, names[:1], ""
        if "x_top" in self.g.axes:
            over += 2.2 * self.size
        for t in dict.fromkeys([*names[:1], title]):
            if t:
                self.text((x0 + x1) / 2, over, t, ha="center", va="bottom", fontsize=1.1 * self.size)
                over += 1.5 * self.size
        side = [] if not self.room(False, True) else [n for n in dict.fromkeys(str(r["y_right"]) for r in self.g.rows if isinstance(r.get("y_right"), str))]
        if side and "y_right" not in self.g.scales:
            self.text(x1 + 0.5 * self.size, (y0 + y1) / 2, side[0], ha="left", va="center", rotation=-90)

    def base(self, row: Record, axis: str) -> float:
        """The page position of a bar's foot."""
        s = self.scale(row, axis)
        lo, hi = (self.box[0], self.box[2]) if axis == "x" else (self.box[1], self.box[3])
        known = row.get(f"{axis}_base")
        p = s(known if known is not None else 0.0) if s is not None and s.kind != "category" else None
        return min(max(p, lo), hi) if p is not None else lo

    def bars(self, points: list[Record]) -> None:
        bars = [r for r in points if r.get("symbol") in ("bar", "candle-body")]
        if not bars:
            return
        along = "x" if self.turned(bars) else "y"
        side = "y" if along == "x" else "x"
        put = self.side_by_side(bars, side) if not self.g.in_place else {}
        drawn = []
        for r in bars:
            if r.get("symbol_size") == 0 and (r.get("x_text") or r.get("y_text")):
                continue                   # (a number printed beside the plot)
            span = r.get(f"{along}_range")
            ends = [self.at(r, along, v) for v in span] if span else [self.base(r, along), self.at(r, along)]
            if None not in ends:
                drawn.append((*sorted(ends), r))
        # (the parts of a stack are given by their tops: the longest first)
        for lo, hi, r in sorted(drawn, key=lambda b: b[0] - b[1]):
            mid, wide = put.get(id(r)) or (self.across(r, side), self.width(r, side))
            if mid is None:
                continue
            box = (lo, mid - wide / 2, hi - lo, wide) if along == "x" else (mid - wide / 2, lo, wide, hi - lo)
            self.patch(Rectangle(box[:2], box[2], box[3], facecolor=_colour(r), edgecolor=r.get("outline_hex") or "none", linewidth=0.4,
                                 hatch="///" if r.get("hatched") else None, zorder=1.5))

    def width(self, r: Record, side: str) -> float:
        """A bar's width on the page: its width in the axis's units, else its
        symbol size, else most of the space it has."""
        s = self.scale(r, side)
        span, unit = r.get(f"{side}_range") or r.get(f"{side}_span"), r.get("width" if side == "x" else "height")
        at = r.get(f"{side}_coord")
        if s is not None and s.kind != "category" and at is not None:
            pair = span if span else [at - unit / 2, at + unit / 2] if unit and not s.log else None
            ends = [s(v) for v in pair] if pair else [None]
            if None not in ends:
                return abs(ends[1] - ends[0])
        if r.get("symbol_size"):
            return float(r["symbol_size"])
        return 0.7 * (s.step() if s is not None and s.names else 0.0) or 6.0

    def side_by_side(self, bars: list[Record], side: str) -> dict[int, tuple[float, float]]:
        """The bars of one place next to each other, those with a foot of
        their own on top of one another."""
        by_place = defaultdict(list)
        for r in bars:
            p = self.at(r, side)
            if p is not None:
                by_place[round(p, 3)].append(r)
        gaps = sorted(by_place)
        room = 0.8 * min((b - a for a, b in zip(gaps, gaps[1:])), default=60.0)
        out = {}
        for p, rs in by_place.items():
            flat = any(r.get("x_base") is not None or r.get("y_base") is not None for r in rs)
            w = room if flat else room / len(rs)
            for k, r in enumerate(rs):
                out[id(r)] = (p if flat else p - room / 2 + w * (k + 0.5), w)
        return out

    def tiles(self, points: list[Record]) -> None:
        tiles = [r for r in points if r.get("symbol") == "tile"]
        if not tiles:
            return
        steps = {}
        for axis in "xy":
            at = sorted({round(p, 2) for r in tiles if (p := self.at(r, axis)) is not None})
            gaps = sorted(b - a for a, b in zip(at, at[1:]) if b - a > 0.05)
            size = next((float(r["symbol_size"]) for r in tiles if r.get("symbol_size")), 10.0)
            steps[axis] = gaps[len(gaps) // 10] if gaps else size
        for r in tiles:
            x, y = self.at(r, "x"), self.at(r, "y")
            if x is None or y is None:
                continue
            w = self.width(r, "x") if r.get("width") else steps["x"]
            h = self.width(r, "y") if r.get("height") else steps["y"]
            self.patch(Rectangle((x - w / 2, y - h / 2), w, h, facecolor=_colour(r), edgecolor="none", zorder=1))

    def boxes(self, points: list[Record]) -> None:
        parts = [r for r in points if r.get("symbol") in _BOX_PARTS]
        if not parts:
            return
        flat = self.turned(parts)
        along, side = ("x", "y") if flat else ("y", "x")
        boxes: list[dict[str, Record]] = []
        last: dict[Any, dict[str, Record]] = {}
        for r in parts:
            at = self.across(r, side)
            key = (r.get("series"), None if at is None else round(at, 1), r.get("axis"))
            if key not in last or r["symbol"] in last[key]:
                last[key] = {}
                boxes.append(last[key])
            last[key][r["symbol"]] = r
        side_of = self.boxes_apart(boxes, side) if not self.g.in_place else {}
        fills = {str(e.get("label")): e.get("color") for e in (self.g.record.get("legend") or {}).get("entries", [])}
        for b in boxes:
            r = b.get("box-median") or next(iter(b.values()))
            mid = self.across(r, side)
            v = {k: self.at(e, along) for k, e in b.items()}
            for k, place in v.items():
                if place is None:                # (0 on a log scale: the plot's edge)
                    v[k] = self.box[0 if flat else 1]
            if mid is None:
                continue
            w = float(r.get("symbol_size") or 0.6 * (self.g.scales[side].step() or 12.0))
            mid, w = side_of.get(id(b), (mid, w))
            q1, med, q3 = v.get("box-q1"), v.get("box-median"), v.get("box-q3")
            edge = _colour(r)
            fill = r.get("fill_hex") or fills.get(str(r.get("series"))) or (edge if edge not in ("#000000", "black") else "none")
            line = "black"
            if q1 is not None and q3 is not None:
                lo, h = min(q1, q3), abs(q3 - q1)
                self.patch(Rectangle((lo, mid - w / 2) if flat else (mid - w / 2, lo), h if flat else w, w if flat else h,
                                     facecolor=fill, edgecolor=line, linewidth=0.5, zorder=2))
            else:
                # (a violin: its ends)
                q1 = q3 = v.get("box-max") if v.get("box-max") is not None else med
            for end, foot in (("box-min", q1), ("box-max", q3)):
                e = v.get(end)
                if e is not None and foot is not None and abs(e - foot) > 0.01:
                    self.segment(flat, mid, foot, e, line)
            if med is not None:
                self.line([med, med] if flat else [mid - w / 2, mid + w / 2], [mid - w / 2, mid + w / 2] if flat else [med, med],
                          line if fill not in ("#000000",) else "white", 1.0, zorder=2.2)

    def boxes_apart(self, boxes: list[dict[str, Record]], side: str) -> dict[int, tuple[float, float]]:
        """The boxes of one place next to each other: where each stands and
        how wide."""
        by_place: dict[float, list[dict[str, Record]]] = defaultdict(list)
        for b in boxes:
            p = self.at(next(iter(b.values())), side)
            if p is not None:
                by_place[round(p, 3)].append(b)
        at = sorted(by_place)
        room = 0.8 * min((b - a for a, b in zip(at, at[1:])), default=60.0)
        return {id(b): (p - room / 2 + room / len(bs) * (k + 0.5), 0.85 * room / len(bs)) for p, bs in by_place.items() for k, b in enumerate(bs)}

    def segment(self, flat: bool, mid: float, a: float, b: float, color: str) -> None:
        self.line([a, b] if flat else [mid, mid], [mid, mid] if flat else [a, b], color, 0.5, zorder=2)

    def lines(self, points: list[Record]) -> None:
        for r, path in self.paths([r for r in points if r.get("symbol") in ("line", "bean-line")]):
            self.line([p[0] for p in path], [p[1] for p in path], _colour(r), r.get("line_width"), zorder=self.level(r, 2.0), linestyle=self.dashes(r))
        # (a line chart's markers: its lines are not reported)
        if self.g.record.get("kind") in ("line", "step") and not any(r.get("symbol") == "line" for r in points):
            marks = [r for r in points if r.get("symbol") not in _NOT_MARKERS]
            named: dict[Any, list[Record]] = defaultdict(list)
            for r in marks:
                named[r.get("series") or "", _colour(r), r.get("symbol")].append(r)
            for rs in named.values():
                path = [(x, y) for r in rs if (x := self.at(r, "x")) is not None and (y := self.at(r, "y")) is not None]
                if len(path) > 1:
                    self.line([p[0] for p in path], [p[1] for p in path], _colour(rs[0]), zorder=2)

    def dashes(self, r: Record) -> Any:
        """A line's style as matplotlib takes it."""
        style = str(r.get("line_style") or "solid")
        if r.get("dash"):
            own = [float(v) for v in str(r["dash"]).split()]
            own[::2] = [v or float(r.get("line_width") or self.lw) for v in own[::2]]      # (0: the round ends alone, a dot as long as the line is wide)
            return (0, own * (1 + len(own) % 2))
        if style == "solid":
            return "-"
        width = float(r.get("line_width") or self.lw)
        return (0, tuple(max(v * width, 0.3) for v in _DASHES.get(style, _DASHES["dash"])))

    def paths(self, rows: list[Record]) -> Iterator[tuple[Record, list[tuple[float, float]]]]:
        """The points of each drawn line: those of one step of the drawing,
        where that is known, else of one series and colour."""
        strokes: dict[Any, list[Record]] = defaultdict(list)
        for r in rows:
            key = (r.get("series") or "", _colour(r), r.get("axis"), r.get("symbol"))
            strokes[(r["draw_order"], *key) if "draw_order" in r else key].append(r)
        lone: dict[Any, list[Record]] = defaultdict(list)
        for key, rs in list(strokes.items()):
            if len(rs) == 1 and len(key) == 5:
                lone[key[1:]] += strokes.pop(key)
        for rs in [*strokes.values(), *lone.values()]:
            path = [(x, y) for r in rs if (x := self.at(r, "x")) is not None and (y := self.at(r, "y")) is not None]
            if path:
                yield rs[0], path

    def areas(self, points: list[Record]) -> None:
        for r, path in self.paths([r for r in points if r.get("symbol") == "area"]):
            same = [q for q in points if q.get("symbol") == "area" and _colour(q) == _colour(r) and q.get("draw_order") == r.get("draw_order")]
            feet = [(x, self.base(q, "y")) for q in same if (x := self.at(q, "x")) is not None]
            self.patch(Polygon([*path, *reversed(feet)], closed=True, facecolor=_colour(r), edgecolor="none", zorder=1))

    def bands(self, points: list[Record]) -> None:
        both: dict[Any, dict[str, list[tuple[float, float]]]] = defaultdict(lambda: {"band-upper": [], "band-lower": []})
        for r in points:
            if r.get("symbol") in ("band-upper", "band-lower"):
                x, y = self.at(r, "x"), self.at(r, "y")
                if x is not None and y is not None:
                    both[_colour(r), r.get("draw_order"), r.get("series")][r["symbol"]].append((x, y))
        for (colour, _order, _name), ends in both.items():
            self.patch(Polygon([*ends["band-upper"], *reversed(ends["band-lower"])], closed=True, facecolor=colour, alpha=0.3, edgecolor="none", zorder=1.2))

    def stems(self, points: list[Record]) -> None:
        for r in points:
            if r.get("symbol") == "stem":
                x, y = self.at(r, "x"), self.at(r, "y")
                if x is not None and y is not None:
                    self.line([x, x], [self.base(r, "y"), y], _colour(r), zorder=1.8)

    def errors(self, points: list[Record]) -> None:
        cap = 0.25 * self.size
        for r in points:
            for axis in "xy":
                span = r.get(f"{axis}_err")
                ends = [self.at(r, axis, v) for v in span] if span else [None]
                other = "y" if axis == "x" else "x"
                mid = self.across(r, other) if r.get("symbol") in ("bar", "errorbar") else self.at(r, other)
                if None in ends or mid is None:
                    continue
                colour = "black" if r.get("symbol") == "bar" else _colour(r)
                for a, b, m in ((ends[0], ends[1], mid),):
                    self.line([a, b] if axis == "x" else [m, m], [m, m] if axis == "x" else [a, b], colour, 0.6, zorder=2.5)
                for e in ends:
                    self.line([e, e] if axis == "x" else [mid - cap, mid + cap], [mid - cap, mid + cap] if axis == "x" else [e, e], colour, 0.6, zorder=2.5)

    def markers(self, points: list[Record]) -> None:
        """The markers, those alike and drawn together in one go."""
        run: list[tuple[float, float]] = []
        first: Record = {}
        look: Any = None
        for r in sorted((r for r in points if r.get("symbol") not in _NOT_MARKERS), key=lambda r: r.get("draw_order") or 0):
            x, y = self.at(r, "x"), self.at(r, "y")
            if x is None or y is None:
                continue
            new = tuple(r.get(k) for k in ("symbol", "filled", "color_hex", "color", "fill_hex", "outline_hex", "symbol_size"))
            if new != look and run:
                self.dots(first, run)
                run = []
            if not run:
                first, look = r, new
            run.append((x, y))
        if run:
            self.dots(first, run)

    def level(self, r: Record, usual: float) -> float:
        """What lies over what: as drawn, where the output says."""
        return 2.0 + 0.9 * r["draw_order"] / self.last if self.last and r.get("draw_order") is not None else usual

    def marker(self, r: Record, x: float | None, y: float | None) -> None:
        if x is not None and y is not None:
            self.dots(r, [(x, y)])

    def dots(self, r: Record, at: list[tuple[float, float]]) -> None:
        shape = str(r.get("symbol"))
        mark, extent = _MARKERS.get(shape, ("o", 1.0))
        if shape == "triangle":
            mark = _POINTING.get(str(r.get("direction")), mark)
        size = float(r.get("symbol_size") or 0.6 * self.size)
        colour = _colour(r)
        filled = r.get("filled", True) is not False and shape not in _OPEN
        # (white ones show by an outline: the csv files give none)
        outline = r.get("outline_hex") or (_GREY if filled and colour.lower() == "#ffffff" and str(self.g.record.get("background") or "#ffffff").lower() == "#ffffff" else None)
        self.line([p[0] for p in at], [p[1] for p in at], colour, clip=False, marker=mark, markersize=size * extent, markeredgewidth=0.0 if filled and not outline else 0.7,
                  markerfacecolor=(r.get("fill_hex") or colour) if filled else "none", markeredgecolor=outline or colour, linestyle="none",
                  zorder=self.level(r, 2.6))

    def on_bar(self, r: Record, flat: bool) -> bool:
        """Is a bar's number printed on it?"""
        along = "x" if flat else "y"
        end, foot = self.at(r, along), self.base(r, along)
        return end is not None and min(end, foot) <= r[f"label_{along}"] <= max(end, foot)

    def in_stacks(self, points: list[Record], along: str) -> dict[int, float]:
        """The middles of the parts of stacked bars, by the bars' ids: where
        their numbers are printed, as far as the csv files tell."""
        side = "y" if along == "x" else "x"
        stacks: dict[Any, list[tuple[float, Record]]] = defaultdict(list)
        for r in points:
            if r.get("symbol") == "bar" and (end := self.at(r, along)) is not None and (mid := self.across(r, side)) is not None:
                stacks[round(mid, 1)].append((end, r))
        out: dict[int, float] = {}
        for stack in stacks.values():
            if len(stack) > 1 and (len({r.get("series") for _e, r in stack}) == len(stack)):
                foot = self.base(stack[0][1], along)
                for end, r in sorted(stack, key=lambda b: abs(b[0] - self.base(b[1], along))):
                    out[id(r)] = (foot + end) / 2
                    foot = end
        return out

    def labels(self, points: list[Record]) -> None:
        """The values printed at the points."""
        flat = self.turned(points)
        inside = self.in_stacks(points, "x" if flat else "y")
        for r in points:
            t = r.get("label")
            if t not in (None, "") and r.get("label_x") is not None and self.g.in_place and r.get("symbol") != "tile":
                self.text(r["label_x"], r["label_y"], t, ha="center", va="center", fontsize=0.85 * self.size, zorder=3,
                          color="white" if r.get("symbol") == "bar" and _dark(_colour(r)) and self.on_bar(r, flat) else "black")
                continue
            x, y = (self.across(r, a) if r.get("symbol") == "bar" else self.at(r, a) for a in "xy")
            if t in (None, "") or x is None or y is None:
                continue
            small = {"fontsize": 0.85 * self.size, "zorder": 3}
            if r.get("symbol") == "tile":
                room = float(r.get("symbol_size") or 10.0)
                small["fontsize"] = min(0.85 * self.size, room / (0.6 * max(len(str(t)), 1)))
                self.text(x, y, t, ha="center", va="center", color="white" if _dark(_colour(r)) else "black", **small)
            elif id(r) in inside:
                x, y = (inside[id(r)], y) if flat else (x, inside[id(r)])
                self.text(x, y, t, ha="center", va="center", color="white" if _dark(_colour(r)) else "black", **small)
            elif flat:
                self.text(x + 0.3 * self.size, y, t, ha="left", va="center", **small)
            else:
                self.text(x, y + 0.4 * self.size, t, ha="center", va="bottom", **small)

    def legend(self, keys: list[Record], points: list[Record]) -> None:
        levels = sorted({round(r["pdf_y"], 1) for r in keys if r.get("pdf_y") is not None})
        gaps = [b - a for a, b in zip(levels, levels[1:]) if b - a > 2]
        text = min(self.size, 0.75 * min(gaps)) if gaps and self.g.in_place else self.size      # (its lines' distance tells a legend's size)
        for r in keys:
            here = [r.get("pdf_x"), r.get("pdf_y")] if self.g.in_place else [self.at(r, "x"), self.at(r, "y")]
            x, y = (h if h is not None else self.at(r, a) for h, a in zip(here, "xy"))
            if x is None or y is None:
                continue
            size = float(r.get("symbol_size") or 0.6 * self.size)
            if r.get("symbol") in ("bar", "tile", "area", "rectangle"):
                self.patch(Rectangle((x - 0.8 * self.size, y - size / 2), 1.6 * self.size, size, facecolor=_colour(r), edgecolor="none", zorder=3), clip=False)
            elif r.get("symbol") in ("line", "stem"):
                self.line([x - self.size, x + self.size], [y, y], _colour(r), r.get("line_width"), clip=False, zorder=3, linestyle=self.dashes(r))
            else:
                self.marker(r, x, y)
            self.text(x + 1.5 * text, y, str(r.get("series") or ""), ha="left", va="center", zorder=3, fontsize=text)
        if keys or self.g.record.get("legend_shown"):
            return
        # (names, but no keys that say where: in the emptiest corner)
        shown = {}
        for r in points:
            if r.get("series"):
                shown.setdefault(str(r["series"]), r)
        given = (self.g.record.get("legend") or {}).get("entries")
        if len(shown) < 2 and not given or not shown or not given and all(r.get("x_cat") == n or r.get("y_cat") == n for n, r in shown.items()):
            return
        x0, y0, x1, y1 = self.box
        wide, tall = (3 + 0.55 * max(len(n) for n in shown)) * self.size, 1.3 * self.size * len(shown)
        spots = [(x, y) for y in (y1 - tall - 2, y0 + 2) for x in (x1 - wide - 2, x0 + 2)]
        at = [(self.at(r, "x"), self.at(r, "y")) for r in points]

        def crowd(spot: tuple[float, float]) -> int:
            return sum(1 for x, y in at if x is not None and y is not None and spot[0] <= x <= spot[0] + wide and spot[1] <= y <= spot[1] + tall)
        x, y = min(spots, key=crowd)
        for k, (name, r) in enumerate(shown.items()):
            level = y + tall - 1.3 * self.size * (k + 0.5)
            lined = r.get("symbol") == "line"
            self.line([x, x + 1.8 * self.size], [level, level], _colour(r), r.get("line_width") if lined else 0.6 * self.size, clip=False, zorder=3,
                      linestyle=self.dashes(r) if lined else "-")
            self.text(x + 2.4 * self.size, level, name, ha="left", va="center", zorder=3)


def _scaled(v: Any, labels: Record) -> Any:
    if not isinstance(v, (int, float)):
        return None
    return v * (10.0 ** labels["multiplier"] if labels.get("multiplier") else 1.0) + (labels.get("offset") or 0.0)


def _colour(r: Record) -> str:
    c = r.get("color_hex") or r.get("color") or _GREY
    return c if re.fullmatch(r"#[0-9a-fA-F]{6}", str(c)) or matplotlib.colors.is_color_like(c) else _GREY


def _dark(colour: str) -> bool:
    r, g, b = matplotlib.colors.to_rgb(colour)
    return 0.3 * r + 0.59 * g + 0.11 * b < 0.45


def page_key(g: Graph) -> tuple[int, int]:
    """What the graphs drawn on one page share: their page and turn."""
    return g.page, -abs(g.turn) - (g.turn < 0)


def _pages_of(graphs: Sequence[Graph]) -> list[tuple[Any, list[Graph]]]:
    """The pages to draw, in order, each with its graphs; a legend that
    several share is drawn once, by the graph that has its keys."""
    def names(g: Graph) -> tuple[Any, ...]:
        return (g.page, *sorted(str(e.get("label")) for e in (g.record.get("legend") or {}).get("entries", [])))
    keyed = {names(g) for g in graphs if g.in_place and any(r.get("legend_key") for r in g.rows)}
    for g in graphs:
        if len(names(g)) > 1 and names(g) in keyed:
            g.record["legend_shown"] = True
    pages: dict[Any, list[Graph]] = defaultdict(list)
    for k, g in enumerate(graphs):
        pages[page_key(g) if g.in_place or g.shares else (g.page, k + 1)].append(g)
    return sorted(pages.items(), key=lambda kv: kv[0])


def _shown_box(box: Sequence[float], g: Graph) -> Box:
    """What is shown of the original's page, as a box of the redrawn page
    (turned with it: _turn)."""
    x0, y0, x1, y1 = (float(v) for v in box)
    w, h = g.size if g.turn in (0, 180) else (g.size[1], g.size[0])
    if g.turn == 90:
        return y0, w - x1, y1, w - x0
    if g.turn == -90:
        return h - y1, x0, h - y0, x1
    if g.turn == 180:
        return w - x1, h - y1, w - x0, h - y0
    return x0, y0, x1, y1


def with_original(redrawn: str, firsts: Sequence[Graph], original: str, out: str) -> None:
    """Each page redrawn (`firsts`: a graph of each) after its page of the
    original, turned as it is and showing the same part of the page."""
    import pikepdf  # (needed here alone)

    with pikepdf.open(original) as old, pikepdf.open(redrawn) as new, pikepdf.new() as both:
        marks = []
        before = None
        for page, g in zip(new.pages, firsts):
            if not 1 <= g.page <= len(old.pages):
                raise SystemExit(f"{original}: no page {g.page}: not the pdf of this output")
            if g.in_place or g.shares or before != g.page:
                both.pages.append(old.pages[g.page - 1])
                put = both.pages[-1]
                put.obj["/MediaBox"] = pikepdf.Array(put.cropbox)       # (as a viewer shows it)
                put.obj["/CropBox"] = put.obj["/MediaBox"]
                put.obj["/Rotate"] = g.turn % 360
                # (links would bring the pages they lead to)
                if "/Annots" in put.obj:
                    put.obj["/Annots"] = pikepdf.Array([a for a in put.obj["/Annots"] if a.get("/Subtype") != "/Link"])
                marks.append((f"page {g.page}: original", len(both.pages) - 1))
                shown = _shown_box([float(v) for v in put.obj["/MediaBox"]], g)
                before = g.page
            both.pages.append(page)
            if g.in_place or g.shares:
                both.pages[-1].obj["/MediaBox"] = pikepdf.Array([round(v, 3) for v in shown])
            marks.append((f"page {g.page}: redrawn", len(both.pages) - 1))
        with both.open_outline() as outline:
            outline.root.extend(pikepdf.OutlineItem(name, k) for name, k in marks)
        both.docinfo["/Title"] = "graphs and their redrawing from the output of pdfgraph2csv"
        both.save(out)


def redraw(graphs: list[Graph], out: str, original: str | None = None) -> int:
    """Draw the graphs, those of a page on one page, after the original's
    page where that pdf is given; how many were drawn."""
    if original is not None:
        with tempfile.TemporaryDirectory() as d:
            alone = os.path.join(d, "redrawn.pdf")
            drawn = redraw(graphs, alone)
            firsts = [gs[0] for _key, gs in _pages_of(graphs)]
            with_original(alone, firsts, original, out)
        return drawn
    drawn = 0
    with PdfPages(out, metadata={"Title": "graphs redrawn from the output of pdfgraph2csv", "CreationDate": None}) as pdf:
        for _key, gs in _pages_of(graphs):
            # (larger where the page's own zero lies outside it)
            w, h = (max(gs[0].size[i], *(g.box[i + 2] + _ROOM_PT for g in gs if g.box[i + 2] > gs[0].size[i] - _ROOM_PT), 0.0) for i in (0, 1))
            fig = Figure(figsize=(w / 72, h / 72))
            ax = fig.add_axes((0.0, 0.0, 1.0, 1.0))
            ax.set_axis_off()
            ax.set_xlim(0, w)
            ax.set_ylim(0, h)
            for g in gs:
                try:
                    Drawing(ax, g, gs).draw()
                    drawn += 1
                except (KeyError, TypeError, ValueError, IndexError) as e:
                    if os.environ.get("REDRAW_DEBUG"):
                        raise
                    print(f"page {g.page} graph {g.number}: not drawn ({type(e).__name__}: {e})", file=sys.stderr)
                    ax.text((g.box[0] + g.box[2]) / 2, (g.box[1] + g.box[3]) / 2, f"graph {g.number}: not drawn", ha="center", va="center", color="red")
            pdf.savefig(fig)
    return drawn


def _pairs(pdf: str, where: str, meta: str | None, out: str | None) -> int:
    """The pages of a pdf that have output, each before its redrawing."""
    out = out or os.path.splitext(os.path.basename(pdf))[0] + "-both.pdf"
    if os.path.exists(out) and os.path.samefile(out, pdf):
        raise SystemExit(f"error: {out} is the pdf itself")
    graphs = graphs_of_pdf(pdf, where, meta)
    if not graphs:
        raise SystemExit("error: the output has no graphs")
    n = redraw(graphs, out, pdf)
    pages = sorted({g.page for g in graphs})
    print(f"{out}: {len(pages)} page{'s' * (len(pages) > 1)} ({', '.join(map(str, pages))}), {n} of {len(graphs)} graphs drawn", file=sys.stderr)
    return 0 if n == len(graphs) else 1


def main() -> int:
    ap = argparse.ArgumentParser(description="Draw the graphs pdfgraph2csv read, from its output.",
                                 epilog="Best from: pdfgraph2csv.py --redraw -o FILE.json FILE.pdf")
    ap.add_argument("files", nargs="+", metavar="FILE", help="a pdf, whose pdfgraph2csv output is looked for by name; or one --json file; or the csv files of a pdf")
    ap.add_argument("--dir", "-dir", metavar="DIR", help="with a pdf: the directory of its pdfgraph2csv output (default: the current directory)")
    ap.add_argument("-o", "--output", metavar="PDF", help="the pdf to write (default: the first FILE's name with -redrawn.pdf, or -both.pdf with --original)")
    ap.add_argument("--meta", "-meta", metavar="FILE", help="with csv files: the -meta file of the same run (titles)")
    ap.add_argument("--original", metavar="PDF", help="the pdf the output was read from: each of its pages put before its redrawing")
    args = ap.parse_args()
    if args.files[0].lower().endswith(".pdf"):
        if len(args.files) > 1 or args.original:
            ap.error("one pdf at a time" if len(args.files) > 1 else "--original is for a json file or csv files: the pdf given is the original")
        return _pairs(args.files[0], args.dir or ".", args.meta, args.output)
    if args.dir:
        ap.error("--dir is for a pdf: the directory of its output")
    out = args.output or os.path.splitext(args.files[0])[0] + ("-both.pdf" if args.original else "-redrawn.pdf")
    if args.files[0].endswith(".json"):
        graphs = [g for f in args.files for g in read_json(f)]
    else:
        graphs = read_csv(args.files, args.meta)
    if not graphs:
        print("no graphs to draw", file=sys.stderr)
        return 1
    n = redraw(graphs, out, args.original)
    print(f"{out}: {n} of {len(graphs)} graphs drawn", file=sys.stderr)
    return 0 if n == len(graphs) else 1


if __name__ == "__main__":
    sys.exit(main())
