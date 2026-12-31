"""--json: the JSON output (docs/json-output.txt).

One document per PDF: the source file, the extractor and its options, the
warnings, a record per page read, and a record per graph with points - its
description, axes, legend, a summary of its points, and its points as
column arrays.  The points are the CSV's rows, their numbers written with
the same digits (cli.cell), so the two outputs always agree.

graph_records runs in the pipeline, page by page, while the graphs are at
hand; build_document runs at the end, when the rows are final (--integer
rounding, renumbering, the heat-map value column).  Fields tagged
[internal] in the specification are written only with --internal.
"""

from __future__ import annotations

import collections
import hashlib
import json
import math
import re
import resource
import sys
from collections.abc import Iterable, Iterator, Mapping
from typing import TYPE_CHECKING, Any, Callable

from ..colours import color_name
from ..context import SETTINGS
from ..funcscales import func_parameters
from ..geometry import exact_sum
from ..model import Axis, GraphOut, Labelled, Orient, Text, split_labels, text_of
from ..producers.recorded import tool_accuracy
from ..scales import map_number
from .meta import tick_ends

# Imported at run time, not only for type checking: Callable[[Row, str], ...]
# in the signatures must resolve for typeguard (dyn7, dyn8).
from .row_record import PointExtras, Row, panel_key

if TYPE_CHECKING:
    from ..page import Page
    from .meta import RunInfo

FORMAT = "pdfgraph2csv-json"
VERSION = "2026-12-07"
SCHEMA_VERSION = 4        # the version of docs/output.schema.json the output follows

J = dict[str, Any]


# ---------------------------------------------------------------- graphs


def graph_records(pno: int, graphs: list[GraphOut], info: RunInfo,
                  *, page: Page, habit: bool = False) -> list[J]:
    """A record for each numbered graph of page `pno` (those with points):
    everything about it but its points, which build_document adds once the
    rows are final.  A graph that cannot be described is recorded with its
    number and the error, never stopping the run."""
    # (habit: the --habits record's, with the [internal] fields and the
    # habit block whatever --internal says)
    internal = info.json_internal or habit
    numbered = [g for g in graphs if g.get("no", 0)]
    out: list[J] = []
    panels = collections.Counter(g["no"] for g in numbered)
    for k, g in enumerate(numbered, 1):
        try:
            rec = _graph_record(pno, k, g, numbered, info, internal, page, habit)
            if panels[g["no"]] > 1:
                # (a lattice is named as its CSV file is: PAGE_GRAPH)
                rec["lattice"] = f"{pno}_{g['no']}"
            out.append(dict(rec, _panel=panel_key(g["rect"])))
        except Exception as e:  # noqa: BLE001 - (the JSON must not lose the points of a page)
            out.append({"page": pno, "graph": g["no"], "error": f"{type(e).__name__}: {e}"})
    return out


def _graph_record(pno: int, k: int, g: GraphOut, numbered: list[GraphOut], info: RunInfo,
                  internal: bool, page: Page, habit: bool = False) -> J:
    rec: J = {"page": pno, "graph": g["no"], "graph_on_page": k}
    for key in ("title", "figure", "caption"):
        if g.get(key):
            rec[key] = g[key]
    if internal and g.get("caption_box"):
        rec["caption_box"] = _box(g["caption_box"])
    if g.get("facet") and g["facet"].get("title"):
        rec["panel_label"] = g["facet"]["title"]
    if g.get("tool"):
        rec["tool"] = g["tool"]
    if g.get("tool_guess"):
        rec["tool_guess"] = g["tool_guess"]
    acc = tool_accuracy(g)
    if acc:
        rec["tool_accuracy"] = acc
    prof = g.get("producer")
    if internal and prof is not None:
        rec["producer_profile"] = prof.record()
    if g.get("producer_notes"):
        rec["producer_notes"] = g["producer_notes"]
    if g.get("producer_guess"):
        rec["producer_guess"] = g["producer_guess"]
    if habit:
        # --habits: how the program was guessed, and the rules that acted on
        # the page (cli._write_habits writes this record beside the output)
        rec["habit"] = {
            "tool_recorded": g.get("tool") or None,
            "tool_guess": g.get("tool_guess") or None,
            "tool_scores": {k: round(v, 3) for k, v in sorted((g.get("tool_scores") or {}).items())},
            "tool_evidence": list(g.get("tool_evidence") or []),
            "tool_accuracy": acc,
            "producer_profile": prof.record() if prof is not None else None,
            "rules_fired": [{"step": n, "dropped": d, "added": a, "changed": c}
                            for n, d, a, c in info.page_rules.get(pno, [])],
        }
    # layout
    rec["_plot_box"] = _box(g["rect"])
    if internal:
        if g.get("made_by"):
            rec["made_by"] = g["made_by"]
        if g.get("chart_by"):
            rec["chart_by"] = g["chart_by"]
        rec["plot_box"] = _box(g["rect"])
        if g.get("facet"):
            f = g["facet"]
            rec["facet"] = {"grid": f.get("grid"), "names": list(f.get("names") or [])}
    bg = g.get("bg", -1)
    if bg >= 0:
        for p in page.drawn.paths:
            if p.idx == bg and p.fill_rgb is not None:
                rec["background"] = color_name(p.fill_rgb)[1]
                break
    rec["rotation"] = g.get("rot", 0)
    # insets: graphs on the page lying inside this one, or holding it
    inside_of = [o["no"] for o in numbered if o is not g and _contains(o["rect"], g["rect"])]
    holds = [o["no"] for o in numbered if o is not g and _contains(g["rect"], o["rect"])]
    if inside_of:
        rec["inset_of"] = inside_of[-1]
    if holds:
        rec["insets"] = holds
    if g.get("radial"):
        rec["radial"] = {"kind": g["radial"]}
    # axes
    names = info.panel_names.get((pno, g["no"], panel_key(g["rect"]))) or info.axis_names.get((pno, g["no"]), ("", ""))
    axes: J = {}
    xk, yk = "x", "y"
    axes[xk] = axis_record(g["x"], g["rect"], "x", names[0], internal)
    axes[yk] = axis_record(g["y"], g["rect"], "y", names[1], internal)
    top, right, outer = info.twin_names.get((pno, g["no"]), ("", "", ""))
    if "x2" in g:
        axes["x_top"] = axis_record(g["x2"], g["rect"], "x", top, internal)
    if "y2" in g:
        axes["y_right"] = axis_record(g["y2"], g["rect"], "y", right, internal)
    if "y3" in g:
        axes["y_outer"] = axis_record(g["y3"], g["rect"], "y", outer, internal)
    if g.get("third"):
        axes["z"] = axis_record(g["third"], g["rect"], "x", "", internal)
    rec["axes"] = axes
    if (parts := g.get("legend_parts")) is not None:
        rec["legend_parts"] = list(parts.heads)
    if g.get("value_name"):
        rec["colour_bar"] = {"name": g["value_name"]}
    # what the caption says of the points
    text = " ".join(t for t in (g.get("caption", ""), g.get("title", "")) if t)
    n = _sample_size(text)
    if n is not None:
        rec["sample_size"] = n
    ek = _error_kind(text)
    if ek:
        rec["err_kind"] = ek
    # checks
    checks: J = {}
    resid = [_residual(a) for a in (g["x"], g["y"])]
    known = [r for r in resid if r is not None]
    if known:
        checks["scale_residual_max"] = max(known)
    if g.get("twin_unsure"):
        checks["twin_unsure"] = sorted(g["twin_unsure"])
    rec["checks"] = checks
    why = [w for w in info.page_why.get(pno, []) if w.startswith(f'page {pno} graph {g["no"]}:')]
    if why:
        rec["why"] = why
    return rec


# ---------------------------------------------------------------- axes


_POSITION_FRAC = 0.02     # an axis line within 2% of the plot's side is at that side


def axis_record(a: Axis, rect: tuple[float, float, float, float], orient: Orient, title: str, internal: bool) -> J:
    """One axis: where it is, its scale and the fit through its labels, its
    ticks and labels, its range, and its title split into a quantity and a
    unit."""
    x0, y0, x1, y1 = rect
    rec: J = {}
    pos = a.get("pos")
    if pos is not None:
        if orient == "x":
            span = y1 - y0
            rec["position"] = "bottom" if abs(pos - y0) <= _POSITION_FRAC * span else \
                "top" if abs(pos - y1) <= _POSITION_FRAC * span else "inside"
        else:
            span = x1 - x0
            rec["position"] = "left" if abs(pos - x0) <= _POSITION_FRAC * span else \
                "right" if abs(pos - x1) <= _POSITION_FRAC * span else "inside"
    if internal:
        rec["line"] = bool(a["has_line"])
        if pos is not None:
            rec["line_at"] = pos
        rec["extent_page"] = [a.get("lo"), a.get("hi")]
    m = a["map"]
    labels: list[Labelled] = [*(a["labels"])]
    texts = [text_of(t) for _, t in labels]
    lkind = label_kind(texts, labels)
    if m:
        kind = m["kind"]
        scale = {"nominal": "category", "func": m.get("fn", "func"), "piecewise": "piecewise"}.get(kind, kind)
        if lkind in ("date", "month") and kind == "linear":
            scale = "date"
        elif lkind == "duration" and kind in ("linear", "log"):
            scale = "duration" if kind == "linear" else "log"
        rec["scale"] = scale
        if kind == "log":
            rec["base"] = log_base(texts, [v for (_c, v), _ in split_labels(labels)[0]])
        if kind in ("linear", "log", "func"):
            rec["reversed"] = m["a"] < 0
        if m["kind"] == "func" and (params := func_parameters(m)):
            rec["scale_parameters"] = params
        fit: J = {}
        if internal and kind != "nominal":
            fit["a"] = m["a"]
            fit["b"] = m["b"]
        fit["labels_used"] = m.get("n", 0)
        r = _residual(a)
        if r is not None:
            fit["residual"] = r
        fit["method"] = fit_method(a)
        rec["fit"] = fit
    ticks: J = {}
    tpos = sorted(_positions(a.get("ticks") or ()))
    ticks["count"] = len(tpos)
    ticks["labelled"] = len(labels)
    if internal:
        ticks["positions_page"] = tpos
        ticks["length"] = a["tick_len"]
        ticks["direction"] = "none" if a.get("label_ticks") else ("in" if a.get("inside") else "out")
    if a.get("tick_unc") is not None:
        ticks["uncertainty_page"] = a.get("tick_unc")
    if (unc := a.get("scale_unc")) is not None:
        ticks["scale_uncertainty_page"] = float(f"{unc:.2g}")
    if (shift := a.get("label_shift")) is not None:
        ticks["label_shift_page"] = float(f"{shift:.4g}")
    implicit = bool(a.get("label_ticks") or a.get("from_labels"))
    ticks["implicit"] = implicit
    if implicit:
        ticks["implicit_method"] = "label_centres"
    rec["ticks"] = ticks
    lab: J = {"kind": lkind, "texts": texts,
              "values": [v if isinstance(v, (int, float)) else None for (_, v), _ in labels]}
    if internal:
        lab["positions_page"] = [c for (c, _), _ in labels]
        # (positions_page is a label's tick, where it has one: where the
        # label itself lies along the axis is its box)
        k = 0 if a["orient"] == "x" else 1
        lab["extents_page"] = [[t.bbox[k], t.bbox[k + 2]] for _, t in labels]
    # (no unit in dates: "03/01" ... read as months has no unit "/01")
    unit = unit_text(texts) if lkind not in ("date", "month") else ""
    if unit:
        lab["unit_text"] = unit
    if a.get("multiplier"):
        lab["multiplier"] = a.get("multiplier")
    if a.get("offset"):
        lab["offset"] = a.get("offset")
    lab["exponent_form"] = bool(a.get("exp_labels"))
    if a.get("label_angle") is not None:
        lab["angle"] = a.get("label_angle")
    if internal and labels:
        t0 = labels[0][1]
        if t0.font:
            lab["font"] = t0.font
        lab["size"] = t0.size
        lab["outlined"] = any(t.outlined for _, t in labels)
    if told := [{"text": t.text, "first_read": t.first_read} for _, t in labels if isinstance(t, Text) and t.first_read]:
        lab["corrected"] = told
    lab["decimal_comma"] = bool(SETTINGS.decimal_comma)
    rec["labels"] = lab
    ends = tick_ends(a)
    if ends.numbers is not None:
        rec["tick_min"], rec["tick_max"] = (float(f"{v:.12g}") for v in ends.numbers)
    elif ends.names is not None:
        rec["tick_min"], rec["tick_max"] = ends.names
    if m["kind"] != "nominal" and a.get("lo") is not None:
        try:
            v0, v1 = map_number(m, a["lo"]), map_number(m, a["hi"])
            if math.isfinite(v0) and math.isfinite(v1):
                rec["value_min"], rec["value_max"] = (float(f"{min(v0, v1):.6g}"), float(f"{max(v0, v1):.6g}"))
        except (ValueError, OverflowError, ZeroDivisionError):
            pass
    if m["kind"] == "nominal":
        rec["categories"] = [str(n) for _, n in sorted(m["ticks"], key=lambda p: p[0])]
    if title:
        rec["title"] = title
        quantity, unit_in_title = split_title(title)
        if quantity:
            rec["quantity"] = quantity
        if unit_in_title:
            rec["unit"], rec["unit_source"] = unit_in_title, "title"
    if "unit" not in rec:
        chosen = chosen_unit(lkind, unit)
        if chosen:
            rec["unit"], rec["unit_source"] = chosen
    return rec


def _positions(ticks: Iterable[Any]) -> list[float]:
    out = []
    for t in ticks:
        out.append(float(t[0]) if isinstance(t, tuple) else float(t))
    return out


def _residual(a: Axis) -> float | None:
    """An axis fit's largest residual in data units (linear), or in log10
    units (log); None for categories."""
    m = a["map"]
    if m["kind"] == "nominal":
        return None
    return float("%.2g" % (m["resid"] * m["range"]))


def fit_method(a: Axis) -> str:
    """How an axis's scale was found: from its labels, a log scale by the
    pattern of its ticks, copied from a panel beside it, from one label and
    the minor ticks, or with no tick marks (label centres taken as
    ticks)."""
    m = a["map"]
    if a.get("shared"):
        return "shared"
    if m.get("one_label"):
        return "one_label"
    if a.get("label_ticks") or a.get("from_labels"):
        return "implicit"
    if m["kind"] == "log" and m.get("n", 0) > len(a["labels"]):
        return "tick_pattern"
    return "labels"


_TIME_RE = re.compile(r"^\d{1,2}:\d\d|^\d{1,2}\s*[ap]\.?m\.?$", re.IGNORECASE)
_CURRENCY_RE = re.compile("[$€£¥₹₩₽₺₪]")
_DURATION_RE = re.compile(r"^\d+(\.\d+)?\s*(ns|µs|us|ms|s|sec|min|h|hr|d|day|days|w|wk|week|weeks|mo|y|yr|year|years)$")


def label_kind(texts: list[str], labels: list[Any]) -> str:
    """What an axis's labels are: numeric, nominal (names), date, month,
    time, angle, currency, fraction, pi, duration or mixed."""
    if not texts:
        return "none"
    kinds = set()
    for t, (_, label) in zip(texts, labels):
        s = t.strip()
        if label.get("date"):
            kinds.add("date")
        elif label.get("month"):
            kinds.add("month")
        elif _TIME_RE.match(s):
            kinds.add("time")
        elif "°" in s or "º" in s:
            kinds.add("angle")
        elif _CURRENCY_RE.search(s):
            kinds.add("currency")
        elif "π" in s:
            kinds.add("pi")
        elif re.fullmatch(r"[+-]?\d{1,3}/\d{1,3}", s):
            kinds.add("fraction")
        elif _DURATION_RE.match(s):
            kinds.add("duration")
        elif label.get("value") is not None:
            kinds.add("numeric")
        else:
            kinds.add("nominal")
    if len(kinds) == 1:
        return kinds.pop()
    kinds.discard("numeric")
    return kinds.pop() if len(kinds) == 1 else "mixed"


_POWER_EXACT = 1e-9    # a label a power of two within 1e-9 (in log2)


def log_base(texts: list[str], values: list[float]) -> float:
    """The base of a log axis's labels: 2 (2^n, or labels 3 or more
    powers of two in succession: 1, 2, 4, 8, ...), e (e^n, or e written
    2.71828...) or 10."""
    joined = " ".join(texts)
    if re.search(r"(^|\s)2\^", joined):
        return 2
    exps = sorted(math.log2(v) for v in values if v > 0)
    if len(exps) >= 3 and len(exps) == len(values) and \
            all(abs(e - round(e)) < _POWER_EXACT for e in exps) and \
            all(round(b - a) == 1 for a, b in zip(exps, exps[1:])):
        return 2
    if re.search(r"(^|\s)(e|2\.71828\d*)\^", joined):
        return math.e
    return 10


_NUMBER_RE = re.compile(r"[+\-−]?\d[\d,.\s]*")


def unit_text(texts: list[str]) -> str:
    """The unit written in every label of an axis after (or before) its
    number - "ms" for 10 ms, 20 ms; "%" for 25%; "" if they share none."""
    units = set()
    for t in texts:
        s = t.strip()
        if not s:
            continue
        rest = _NUMBER_RE.sub("", s, count=1).strip()
        if not rest or rest == s:
            return ""
        units.add(rest)
    return units.pop() if len(units) == 1 else ""


_TITLE_UNIT_RE = re.compile(r"^(.*?)[\s,]*[(\[]([^()\[\]]{1,30})[)\]]\s*$")
_TITLE_IN_RE = re.compile(r"^(.*?)\s+in\s+([A-Za-z%°µ/·^0-9\-]{1,20})\s*$")


def split_title(title: str) -> tuple[str, str]:
    """An axis title as (quantity, unit): "Project duration (days)" ->
    ("Project duration", "days"), "Time [ms]" -> ("Time", "ms"), "Price in
    USD" -> ("Price", "USD"); (title, "") when it names no unit."""
    t = title.strip()
    m = _TITLE_UNIT_RE.match(t) or _TITLE_IN_RE.match(t)
    if m and m.group(1).strip():
        return m.group(1).strip(), m.group(2).strip()
    return t, ""


def chosen_unit(lkind: str, unit: str) -> tuple[str, str] | None:
    """The unit of values pdfgraph2csv chose itself (clock times in hours,
    dates in decimal years, angles in degrees, multiples of pi in radians,
    durations in seconds), or the unit written in the labels."""
    chosen = {"time": "hour", "date": "year", "month": "year", "angle": "degree", "pi": "radian"}.get(lkind)
    if chosen:
        return chosen, "chosen"
    if unit:
        return unit, "labels"
    return None


# ---------------------------------------------------------------- captions


_N_RE = re.compile(r"\b[nN]\s*=\s*(\d[\d,]*)")


def _sample_size(text: str) -> int | None:
    """The sample size a caption states ("n = 42"); several: the largest."""
    found = [int(m.group(1).replace(",", "")) for m in _N_RE.finditer(text)]
    return max(found) if found else None


_ERR_KINDS = (
    ("ci95", re.compile(r"95\s*%\s*(confidence|CI)|\bCI\s*95|confidence interval", re.IGNORECASE)),
    ("se", re.compile(r"\bstandard errors?\b|\bS\.?E\.?M?\b|\bs\.e\.m?\.?", re.IGNORECASE)),
    ("sd", re.compile(r"\bstandard deviations?\b|\bS\.?D\.?\b|\bs\.d\.", re.IGNORECASE)),
    ("range", re.compile(r"\b(min(imum)?\s*(and|to|-)\s*max(imum)?|full range)\b", re.IGNORECASE)),
)


def _error_kind(text: str) -> str:
    """What the error bars show, when the caption says: sd, se, ci95 or
    range; "" if it does not say (or says more than one)."""
    if not re.search(r"(?i)error|bar|whisker|±|\+/-|interval", text):
        return ""
    found = [k for k, rx in _ERR_KINDS if rx.search(text)]
    return found[0] if len(found) == 1 else ""


# ---------------------------------------------------------------- geometry


def _box(b: Any) -> list[float]:
    return [round(float(v), 3) for v in b]


def _contains(outer: Any, inner: Any) -> bool:
    """Box outer holds box inner (and is not the same box)."""
    return outer[0] <= inner[0] and outer[1] <= inner[1] and outer[2] >= inner[2] and outer[3] >= inner[3] \
        and tuple(outer) != tuple(inner)


# ---------------------------------------------------------------- points


def _number(text: Any) -> Any:
    """A CSV cell as a JSON value: a number where it is one ("nan" and ""
    as null), else the text."""
    if isinstance(text, (int, float)) and not isinstance(text, bool):
        return text if not (isinstance(text, float) and not math.isfinite(text)) else None
    if text is None:
        return None
    s = str(text)
    if s == "" or s.lower() in ("nan", "-nan"):
        return None
    try:
        return int(s) if re.fullmatch(r"[+-]?\d+", s) else float(s)
    except ValueError:
        return s


def _strip_none(cols: dict[str, list[Any]]) -> dict[str, list[Any]]:
    """Columns holding no value for any point are left out."""
    return {k: v for k, v in cols.items() if any(x is not None for x in v)}


def collapse_columns(cols: dict[str, list[Any]]) -> dict[str, Any]:
    """Each column whose values are all the same (the same type and value)
    as that one value: "color": "black" for five black points.  A reader
    takes a value that is no array as every point's (the count is the
    graph's points.total).  (The user's request: a smaller file.)"""
    out: dict[str, Any] = {}
    for k, arr in cols.items():
        if arr:
            a0 = arr[0]
            t0 = type(a0)
            if all(type(v) is t0 and v == a0 for v in arr):
                out[k] = a0
                continue
        out[k] = arr
    return out


def points_columns(part: list[Row], csv_cols: list[str], cell: Callable[[Row, str], Any],
                   internal: bool) -> tuple[list[str], dict[str, list[Any]], J]:
    """A graph's rows as column arrays named as in the specification, the
    numbers those of the CSV (`cell`: cli.cell with the run's digits).
    Returns (column order, arrays, per-column significant digits)."""
    cols: dict[str, list[Any]] = {}

    def put(name: str, i: int, v: Any) -> None:
        # (the column made at its first value only: setdefault's default was
        # built at every call, a list as long as the graph for each value
        # written - quadratic: hours for discrate's 1.5 million bars)
        arr = cols.get(name)
        if arr is None:
            arr = cols[name] = [None] * len(part)
        arr[i] = v

    for i, r in enumerate(part):
        sym = r.symbol
        filled: bool | None = None
        for pre, f in (("filled-", True), ("open-", False)):
            if sym.startswith(pre):
                sym, filled = sym[len(pre):], f
        put("symbol", i, sym)
        j: PointExtras = r.json or {}
        by_name: Mapping[str, object] = j
        if filled is None and "filled" in j:
            filled = j["filled"]
        put("filled", i, filled)
        put("series", i, r.series)
        put("legend_key", i, r.legend_key)
        if r.get("x_group"):
            put("group", i, r["x_group"])
        # x: a number or a category name; a floating bar's range; a second reading
        xv = r.x_num
        if xv is not None and not math.isnan(xv):
            put("x_coord", i, _number(cell(r, "x_coord")))
            if r.x_base is not None:
                put("x_range", i, [_number(cell(r, "x_base")), _number(cell(r, "x_coord"))])
            if r.has("x_coord_2"):
                put("x_pair", i, _number(cell(r, "x_coord_2")))
            if r.has("x_printed"):
                put("x_printed", i, _number(cell(r, "x_printed")))
        else:
            xc = r.x_cat
            put("x_cat", i, xc)
        yv = r.get("y_coord")
        if isinstance(yv, float):
            put("y_coord", i, _number(cell(r, "y_coord")))
            if r.has("y_floor"):
                put("y_range", i, [_number(cell(r, "y_floor")), _number(cell(r, "y_coord"))])
        else:
            put("y_cat", i, yv if yv != "" else None)
        # the top and right axes' values (a second scale; a facet strip's name)
        if r.has("x_top"):
            put("x_top", i, _number(cell(r, "x_top")))
        if r.get("x_top_group"):
            put("top_group", i, r["x_top_group"])
        if r.has("y_right"):
            put("y_right", i, _number(cell(r, "y_right")))
        if r.has("y_base"):
            put("y_base", i, _number(cell(r, "y_base")))
        if r.has("z_coord"):
            put("z_coord", i, _number(cell(r, "z_coord")))
        if r.has("value"):
            put("z_coord", i, _number(r["value"]))
        for col in ("label", "axis", "part_1", "part_2", "line_style"):
            if r.get(col):
                put(col, i, r[col])
        if r.has("confidence"):
            put("confidence", i, _number(r["confidence"]))
        if "rotation" in csv_cols:
            put("rotation", i, r.rotation)
        if "symbol_size" in csv_cols:
            put("symbol_size", i, _number(cell(r, "symbol_size")))
        if r.has("x_coord_low"):
            put("x_bounds", i, [_number(cell(r, "x_coord_low")), _number(cell(r, "x_coord_high"))])
        if r.has("y_coord_low"):
            put("y_bounds", i, [_number(cell(r, "y_coord_low")), _number(cell(r, "y_coord_high"))])
        if "x_low" in csv_cols:
            if r.has("x_low"):
                put("x_err", i, [_number(cell(r, "x_low")), _number(cell(r, "x_high"))])
            if r.has("y_low"):
                put("y_err", i, [_number(cell(r, "y_low")), _number(cell(r, "y_high"))])
        put("color", i, r.color)
        put("color_hex", i, r.color_hex)
        for col in ("x_unc", "y_unc", "width", "height", "fill_hex", "outline_hex", "hatched", "picture",
                    "x_text", "clipped", "direction"):
            if (extra := by_name.get(col)) is not None:
                put(col, i, extra)
        if internal:
            for col in ("dash", "line_width", "label_x", "label_y"):
                if (extra := by_name.get(col)) is not None:
                    put(col, i, round(extra, 3) if isinstance(extra, float) else extra)
            put("pdf_x", i, _number(cell(r, "pdf_x")))
            put("pdf_y", i, _number(cell(r, "pdf_y")))
            put("x_digits", i, r.x_digits)
            put("y_digits", i, r.y_digits)
            if j.get("idx") is not None:
                put("draw_order", i, j["idx"])
            if j.get("rank") is not None:
                put("category_rank", i, j["rank"])
            if j.get("made_by"):
                put("made_by", i, j["made_by"])
    cols = _strip_none(cols)
    digits: J = {}
    for axis in ("x", "y"):
        ds = [r.get(axis + "_digits") for r in part if isinstance(r.get(axis + "_digits"), int)]
        if ds and (axis + "_coord") in cols:
            digits[axis + "_coord"] = max(ds)
    return list(cols), cols, digits


def points_summary(part: list[Row]) -> J:
    """Counts of a graph's points: inside, on the edge and outside the
    plot; legend samples; coincident; by symbol, colour and series."""
    total = len(part)
    keys = sum(1 for r in part if r.legend_key)
    outside = sum(1 for r in part if (r.json or {}).get("d", 0.0) > 1e-6)
    edge = sum(1 for r in part if (r.json or {}).get("clipped"))
    seen: dict[tuple[float, float], int] = {}
    for r in part:
        if not r.legend_key:
            at = (round(r.pdf_x, 2), round(r.pdf_y, 2))
            seen[at] = seen.get(at, 0) + 1
    coincident = sum(n for n in seen.values() if n > 1)  # whole numbers
    by_sym: dict[tuple[str, str, str], int] = {}
    by_col: dict[str, int] = {}
    sym_counts: dict[str, int] = {}
    by_series: dict[str, int] = {}
    for r in part:
        sym = r.symbol
        filled = "filled" if sym.startswith("filled-") else "open" if sym.startswith("open-") else ""
        base = sym.split("-", 1)[1] if filled else sym
        k = (base, filled, r.color_hex)
        by_sym[k] = by_sym.get(k, 0) + 1
        by_col[k[2]] = by_col.get(k[2], 0) + 1
        sym_counts[base] = sym_counts.get(base, 0) + 1
        if not r.legend_key:
            s = r.series
            by_series[s] = by_series.get(s, 0) + 1
    out: J = {"total": total, "inside_plot": total - outside, "on_edge": edge, "outside_plot": outside,
              "legend_keys": keys, "coincident": coincident}
    out["symbols"] = [dict({"symbol": s, "color": c, "color_name": color_name_of(c), "count": n},
                           **({"filled": f == "filled"} if f else {}))
                      for (s, f, c), n in sorted(by_sym.items(), key=lambda kv: -kv[1])]
    out["colors"] = [{"color": c, "count": n} for c, n in sorted(by_col.items(), key=lambda kv: -kv[1])]
    out["symbol_counts"] = dict(sorted(sym_counts.items(), key=lambda kv: -kv[1]))
    out["series"] = [{"name": s, "count": n} for s, n in by_series.items()]
    return out


def color_name_of(hexs: str) -> str:
    """The colour name the CSV gives a colour (cli: color column)."""
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", hexs):
        return ""
    rgb = tuple(int(hexs[i:i + 2], 16) / 255.0 for i in (1, 3, 5))
    return color_name((rgb[0], rgb[1], rgb[2]))[0]


def legend_record(part: list[Row], plot_box: Any) -> J:
    """The legend, from the points that are its samples: its entries (the
    series each sample names, its symbol and colour), their extent and
    where that lies against the plot."""
    keys = [r for r in part if r.legend_key]
    if not keys:
        # (series named by a legend of line samples, or by words at the
        # lines' ends, leave no sample points: the named series)
        named: dict[str, J] = {}
        for r in part:
            name = r.series
            if name and name not in named:
                sym = r.symbol
                named[name] = {"label": name, "symbol": sym.split("-", 1)[1] if sym.startswith(("filled-", "open-"))
                               else sym, "color": r.color_hex, "points": 0}
            if name:
                named[name]["points"] += 1
        if not named:
            return {"found": False}
        return {"found": True, "count": len(named), "entries": list(named.values()), "kind": "series_names"}
    entries = []
    counts: dict[str, int] = {}
    for r in part:
        if not r.legend_key:
            s = r.series
            counts[s] = counts.get(s, 0) + 1
    xs, ys = [], []
    for r in keys:
        sym = r.symbol
        filled = sym.startswith("filled-")
        base = sym.split("-", 1)[1] if sym.startswith(("filled-", "open-")) else sym
        e: J = {"label": r.series, "symbol": base, "color": r.color_hex}
        if sym.startswith(("filled-", "open-")):
            e["filled"] = filled
        e["points"] = counts.get(r.series, 0)
        entries.append(e)
        xs.append(r.pdf_x)
        ys.append(r.pdf_y)
    rec: J = {"found": True, "count": len(entries), "entries": entries}
    kinds = {e["symbol"] for e in entries}
    rec["kind"] = "line_samples" if kinds <= {"line"} else "swatches" if kinds <= {"bar", "tile", "area"} else "keys"
    cols = len({round(x, 0) for x in xs})
    rows_ = len({round(y, 0) for y in ys})
    rec["columns"] = cols if rows_ > 1 or cols > 1 else 1
    x0, y0, x1, y1 = plot_box
    cx, cy = exact_sum(xs) / len(xs), exact_sum(ys) / len(ys)
    if x0 <= cx <= x1 and y0 <= cy <= y1:
        v = "upper" if cy > (y0 + y1) / 2 else "lower"
        h = "right" if cx > (x0 + x1) / 2 else "left"
        rec["position"] = f"inside {v} {h}"
    elif cx > x1:
        rec["position"] = "outside right"
    elif cx < x0:
        rec["position"] = "outside left"
    elif cy < y0:
        rec["position"] = "below"
    else:
        rec["position"] = "above"
    return rec


def graph_kind(part: list[Row], radial: str | None) -> tuple[str, list[str]]:
    """A graph's kind, and every kind its points show: scatter, line, bar,
    box, band, area, heatmap, stem, rug, candlestick ... (or the polar,
    radar or ternary chart's kind)."""
    if radial:
        return radial, [radial]
    kinds: list[str] = []
    for r in part:
        if r.legend_key:
            continue
        sym = r.symbol
        k = ("line" if sym == "line" else "bar" if sym == "bar" else
             "box" if sym.startswith("box-") else "band" if sym.startswith("band-") else
             "heatmap" if sym == "tile" else "area" if sym == "area" else "stem" if sym == "stem" else
             "rug" if sym == "tick" else "errorbar" if sym == "errorbar" else
             "candlestick" if sym.startswith("candle-") else "ohlc" if sym.startswith("ohlc-") else "scatter")
        if k not in kinds:
            kinds.append(k)
    if not kinds:
        return "none", []
    if "tick" in [r.symbol for r in part] and "line" in kinds:
        kinds = [k for k in kinds if k != "rug"]
    main = kinds[0] if len(kinds) == 1 else next((k for k in ("box", "heatmap", "candlestick", "ohlc", "bar", "line",
                                                               "scatter") if k in kinds), kinds[0])
    return main, kinds


# ---------------------------------------------------------------- document


def pdf_source(path: str, info: RunInfo, internal: bool) -> J:
    """The source section: the file, its pages, its hash and its document
    information (producer, creator, title, author, creation date, a DOI
    found there or in the text read)."""
    src: J = {"file": path}
    try:
        with open(path, "rb") as f:
            data = f.read()
        src["sha256"] = hashlib.sha256(data).hexdigest()
    except OSError:
        data = b""
    src["pages_read"] = list(info.pages_read)
    try:
        import io

        from pdfminer.pdfdocument import PDFDocument
        from pdfminer.pdfpage import PDFPage
        from pdfminer.pdfparser import PDFParser
        from pdfminer.pdftypes import resolve1
        parser = PDFParser(io.BytesIO(data))
        doc = PDFDocument(parser)
        src["pages"] = sum(1 for _ in PDFPage.create_pages(doc))
        src["encrypted"] = bool(getattr(doc, "encryption", None))
        meta = resolve1(doc.info[0]) if doc.info else {}
        for key, name in (("Producer", "producer"), ("Creator", "creator"), ("Title", "title"),
                          ("Author", "author"), ("CreationDate", "created")):
            v = resolve1(meta.get(key)) if isinstance(meta, dict) else None
            if v:
                s = _pdf_text(v)
                if s:
                    src[name] = _pdf_date(s) if name == "created" else s
        doi = _find_doi(" ".join(str(v) for v in src.values() if isinstance(v, str)))
        if not doi:
            doi = _find_doi(data[:2000000].decode("latin-1", "ignore"))
        if doi:
            src["doi"] = doi
        if internal:
            sizes: J = {}
            for n, pg in enumerate(PDFPage.create_pages(doc), 1):
                if n in info.pages_read:
                    mb = pg.mediabox
                    sizes[str(n)] = [round(float(mb[2]) - float(mb[0]), 3), round(float(mb[3]) - float(mb[1]), 3)]
            src["page_sizes"] = sizes
    except Exception:  # noqa: BLE001, S110 - (an unusual document must not lose the points)
        pass
    return src


def _pdf_text(v: Any) -> str:
    if isinstance(v, bytes):
        if v.startswith(b"\xfe\xff"):
            return v[2:].decode("utf-16-be", "ignore").strip()
        return v.decode("latin-1", "ignore").strip()
    return str(v).strip()


def _pdf_date(s: str) -> str:
    """A PDF date "D:20240301100000+01'00'" in ISO form."""
    m = re.match(r"D:(\d{4})(\d\d)?(\d\d)?(\d\d)?(\d\d)?(\d\d)?([Zz+\-])?(\d\d)?'?(\d\d)?", s)
    if not m:
        return s
    y, mo, d, h, mi, sec = (m.group(i) or dflt for i, dflt in zip(range(1, 7), ("", "01", "01", "00", "00", "00")))
    tz = m.group(7)
    zone = "Z" if tz in ("Z", "z") or not tz else "{}{}:{}".format(tz, m.group(8) or "00", m.group(9) or "00")
    return f"{y}-{mo}-{d}T{h}:{mi}:{sec}{zone}"


_DOI_RE = re.compile(r"\b(10\.\d{4,9}/[^\s\"'<>()\[\]]+[^\s\"'<>()\[\].,;])")


def _find_doi(text: str) -> str:
    m = _DOI_RE.search(text)
    return m.group(1) if m else ""


def peak_memory_mb() -> float:
    """The process's peak resident memory, megabytes: with --jobs, the
    largest of its own and its page-reading processes' peaks."""
    own, pages = (resource.getrusage(w).ru_maxrss for w in (resource.RUSAGE_SELF, resource.RUSAGE_CHILDREN))
    try:
        # (Linux's ru_maxrss keeps the peak of the program that started this
        # one: 8.4 GB for a page of 7 points under pdf-stress)
        with open("/proc/self/status", encoding="ascii") as f:
            own = next((int(line.split()[1]) for line in f if line.startswith("VmHWM:")), own)
    except OSError:
        pass
    r = max(own, pages)
    return round(r / (1024 * 1024) if sys.platform == "darwin" else r / 1024, 1)


def _rows_of_panels(records: list[J], by_graph: dict[tuple[int, int], list[Row]]) -> dict[int, list[Row]]:
    """The rows each record holds, by its place in `records`: a graph's, or
    in a lattice those of its panel alone (one record a panel: the user,
    2026-12-30); a row of no panel known is the first one's."""
    places: dict[tuple[int, int], list[int]] = {}
    for k, rec in enumerate(records):
        places.setdefault((rec["page"], rec["graph"]), []).append(k)
    out: dict[int, list[Row]] = {}
    for key, ks in places.items():
        if key not in by_graph:
            continue
        if len(ks) == 1:
            out[ks[0]] = by_graph[key]
            continue
        of = {records[k].get("_panel"): k for k in reversed(ks)}
        for r in by_graph[key]:
            out.setdefault(of.get((r.json or {}).get("panel"), ks[0]), []).append(r)
    return out


def build_document(pdf: str, info: RunInfo, rows: list[Row], csv_cols: list[str], cell: Callable[[Row, str], Any],
                   options: J, command_line: list[str], thresholds: J, processing_time: float,
                   habit: bool = False) -> J:
    """The JSON document of a run: `rows` the final rows, `csv_cols` the
    CSV's columns for them (cli._columns: which optional columns the
    options ask for), `cell` the CSV's number formatting."""
    internal = info.json_internal
    doc: J = {"format": FORMAT, "schema_version": SCHEMA_VERSION}
    doc["source"] = pdf_source(pdf, info, internal)
    doc["extractor"] = {"name": "pdfgraph2csv", "version": VERSION, "command_line": command_line,
                        "options": options}
    if thresholds:
        doc["extractor"]["thresholds_changed"] = thresholds
    doc["extractor"]["processing_time"] = round(processing_time, 2)   # seconds
    doc["extractor"]["peak_memory_mb"] = peak_memory_mb()
    warnings: list[J] = []
    for p in info.out_of_memory:
        warnings.append({"page": p, "kind": "out_of_memory", "message": f"page {p} ran out of memory and was skipped"})
    for w in info.warnings:
        m = re.match(r"page (\d+)", w)
        warnings.append(dict(({"page": int(m.group(1))} if m else {}), kind=_warning_kind(w), message=w))
    records = info.habit_graphs if habit else info.json_graphs
    by_graph: dict[tuple[int, int], list[Row]] = {}
    for r in rows:
        by_graph.setdefault((r.page, r.graph), []).append(r)
    by_record = _rows_of_panels(records, by_graph)
    pages_with_points = {k[0] for k in by_graph}
    # (a page without a graph, or whose graphs gave no points, is no
    # warning and is not listed: the user's request)
    doc["warnings"] = warnings
    failed = {w["page"] for w in warnings if w["kind"] == "page_failed" and "page" in w}
    pages: list[J] = []
    for p in info.pages_read:
        if p in info.out_of_memory:
            status = "out_of_memory"
        elif p in pages_with_points:
            status = "read"
        elif p in failed:
            status = "failed"
        else:
            continue
        n = sum(1 for w in info.page_why.get(p, []))
        pe: J = {"page": p, "graphs": n, "status": status}
        if info.page_why.get(p):
            pe["why"] = info.page_why[p]
        pages.append(pe)
    doc["pages"] = pages
    graphs: list[J] = []
    for k, rec in enumerate(records):
        if not (part := by_record.get(k, [])):
            continue
        g = dict(rec)
        g.pop("_panel", None)
        kind, kinds = graph_kind(part, (rec.get("radial") or {}).get("kind"))
        g["kind"] = kind
        if len(kinds) > 1:
            g["kinds"] = kinds
        box = rec.get("plot_box") or rec.get("_plot_box")
        g.pop("_plot_box", None)
        res = [(r.json or {}).get("res") for r in part]
        known = [x for x in res if x]
        if known:
            g["coordinate_resolution"] = min(known)
        drawn = ["paths"]
        if any((r.json or {}).get("picture") for r in part):
            drawn.append("pictures")
        g["drawn_as"] = drawn
        g["legend"] = legend_record(part, box) if box else legend_record(part, (0, 0, 0, 0))
        g["points"] = points_summary(part)
        cols, data, digits = points_columns(part, csv_cols, cell, internal)
        if any(r.has("value") for r in part):
            g["value_name"] = (rec.get("colour_bar") or {}).get("name") or "value"
        g["columns"] = cols
        g["digits"] = digits
        g["order"] = ["x_coord"]
        g["data"] = collapse_columns(data)
        g["checks"] = dict(g.get("checks") or {}, points_outside=g["points"]["outside_plot"])
        g["status"] = "read"
        graphs.append(g)
    doc["graphs"] = graphs
    return doc


def _warning_kind(w: str) -> str:
    """A short name for a reader's warning."""
    low = w.lower()
    for word, kind in (("memory", "out_of_memory"), ("could not be analysed", "page_failed"),
                       ("picture", "picture_points"), ("scale", "twin_scale_unknown"),
                       ("password", "encrypted"), ("font", "font")):
        if word in low:
            return kind
    return "reader"


def dumps(doc: Any, indent: int = 0) -> str:
    """JSON text with objects indented one key a line and arrays of plain
    values (the column arrays, boxes, ranges) on one line."""
    return "".join(iter_dumps(doc, indent))


def write_json(doc: Any, out: Any) -> None:
    """The text of dumps(doc) and a newline written to `out` piece by
    piece: the whole document is never one string (a column array of a
    million values is one piece at the most)."""
    for piece in iter_dumps(doc):
        out.write(piece)
    out.write("\n")


def iter_dumps(doc: Any, indent: int = 0) -> Iterator[str]:
    """dumps' text in pieces, in order."""
    pad = "  " * indent
    if isinstance(doc, dict):
        if not doc:
            yield "{}"
            return
        yield "{\n"
        first = True
        for k, v in doc.items():
            yield ('%s  %s: ' if first else ',\n%s  %s: ') % (pad, json.dumps(str(k), ensure_ascii=False))
            first = False
            yield from iter_dumps(v, indent + 1)
        yield "\n" + pad + "}"
        return
    if isinstance(doc, (list, tuple)):
        if all(not isinstance(v, (dict, list, tuple)) or
               (isinstance(v, (list, tuple)) and all(not isinstance(u, (dict, list, tuple)) for u in v))
               for v in doc):
            yield "[" + ", ".join(_plain(v) for v in doc) + "]"
            return
        yield "[\n"
        for i, v in enumerate(doc):
            yield (pad + "  ") if i == 0 else (",\n" + pad + "  ")
            yield from iter_dumps(v, indent + 1)
        yield "\n" + pad + "]"
        return
    yield _plain(doc)


def _plain(v: Any) -> str:
    """A value with no dicts in it (a number, string, or array of such) as
    JSON, as dumps writes it."""
    if isinstance(v, (list, tuple)):
        return "[" + ", ".join(_plain(u) for u in v) + "]"
    if isinstance(v, float) and not math.isfinite(v):
        return "null"
    return json.dumps(v, ensure_ascii=False)
