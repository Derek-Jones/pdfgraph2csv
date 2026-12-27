"""outputs.py: pdfgraph2csv's other outputs checked against its JSON and
the truth (SPEC.md section 7.6) - what a case's JSON comparison cannot
see:

- the CSV files, for a sample of cases (`--csv-every`): one file per graph,
  named NAME_PAGE_GRAPH.csv; the fixed columns; the right and top axes'
  columns, named after their axes' titles; right-axis values out of
  y_coord; every cell as the JSON has it (CSV_FILE, COLUMN_NAME,
  COLUMN_MISPLACED, CSV_VALUE);
- the meta file: a line per graph, the caption and figure number where
  one is drawn, the panel titles (META);
- the graphs' numbers: from 1 on each page, in reading order
  (GRAPH_NUMBERING).
"""
from __future__ import annotations

import csv
import math
import os
import re
from typing import Any

from compare import RANGE_COLS, Diff, as_num, diff, output_rows

BASE_COLS = ["page", "graph", "symbol", "series", "legend_key", "x_coord", "y_coord", "color", "color_hex"]
ROW_OVERLAP = 0.5       # graphs on one row of the page: overlapping over half the lower one's height
SAME_REL = 1e-9         # numbers in the CSV and the JSON: equal within this share


def _rows(g: dict[str, Any]) -> int:
    """The number of rows of a JSON graph (compare.output_rows' count)."""
    return len(output_rows(g))


def _at(data: dict[str, Any], col: str, i: int, n: int) -> Any:
    """Column `col` of row i: a list holds a value a row, else the one
    value stands for every row (a range column's list is per row only when
    it holds lists, as in compare.output_rows)."""
    v = data.get(col)
    if col in RANGE_COLS:
        per = isinstance(v, list) and len(v) == n and bool(v) and (isinstance(v[0], list) or v[0] is None)
    else:
        per = isinstance(v, list) and len(v) == n
    return v[i] if per and isinstance(v, list) else v


def _same(j: Any, c: str) -> bool:
    """Does CSV cell `c` say what JSON value `j` does?  Empty, "NA" and
    null alike; numbers to SAME_REL; a list as "a,b"."""
    c = (c or "").strip()
    if j is None or j == "":
        return c in ("", "NA")
    if isinstance(j, bool):
        return c in (("1", "true", "True") if j else ("0", "false", "False", ""))
    if isinstance(j, list):
        parts = c.split(",")
        return len(parts) == len(j) and all(_same(a, b) for a, b in zip(j, parts))
    if isinstance(j, (int, float)):
        cn = as_num(c.replace(",", ".")) if c.count(",") == 1 and "." not in c else as_num(c)
        if cn is None:
            return False
        return math.isclose(float(j), cn, rel_tol=SAME_REL, abs_tol=SAME_REL)
    return str(j).strip() == c


def _symbol(data: dict[str, Any], i: int, n: int) -> str:
    """The CSV's symbol of row i: filled- or open- before its shape where
    the JSON says filled or not (any shape: "filled-arrow",
    "open-rectangle" - seed 9 bundle, 2dabe847b992, 6debec7d3638)."""
    sym = str(_at(data, "symbol", i, n) or "")
    f = _at(data, "filled", i, n)
    if isinstance(f, bool) and not sym.startswith(("filled-", "open-")):
        return ("filled-" if f else "open-") + sym
    return sym


def _named(out: list[Diff]) -> list[Diff]:
    """Each difference of the other outputs names what went wrong as its
    step, so that the report groups them by that whatever the chart kind
    (seed 9 bundle: 12 GRAPH_NUMBERING and 10 META signatures, one a kind):
    "csv symbol", "meta caption", "numbers not 1..n", ..."""
    for d in out:
        if d["class"] == "GRAPH_NUMBERING":
            d["step"] = "numbers not in reading order" if "order" in d.get("note", "") else "numbers not 1..n"
        elif d["class"] == "META":
            d["step"] = "meta " + str(d.get("group"))
        else:
            d["step"] = "csv " + str(d.get("group"))
    return out


def check_csv(doc: dict[str, Any], csv_dir: str, stem: str = "case") -> list[Diff]:
    """The CSV files pdfgraph2csv wrote to `csv_dir` (without -o: one per
    graph) against its JSON document `doc` of the same PDF."""
    out: list[Diff] = []
    graphs = {(g.get("page"), g.get("graph")): g for g in doc.get("graphs", []) if g.get("data")}
    files = {}
    if os.path.isdir(csv_dir):
        for fn in os.listdir(csv_dir):
            m = re.fullmatch(re.escape(stem) + r"_(\d+)_(\d+)\.csv", fn)
            if m:
                files[(int(m.group(1)), int(m.group(2)))] = os.path.join(csv_dir, fn)
    missing = sorted(k for k in graphs if k not in files)
    extra = sorted(k for k in files if k not in graphs)
    if missing or extra:
        out.append(diff("CSV_FILE", None, "files", ["%s_%d_%d.csv" % (stem, *k) for k in sorted(graphs)][:9],
                        ["%s_%d_%d.csv" % (stem, *k) for k in sorted(files)][:9], count=len(missing) + len(extra),
                        note="missing %s; extra %s" % (missing[:5], extra[:5])))
    for key in sorted(k for k in graphs if k in files):
        g = graphs[key]
        gi = key[1]
        with open(files[key], encoding="utf-8", newline="") as f:
            table = list(csv.reader(f))
        if not table:
            out.append(diff("CSV_FILE", gi, "empty", "rows", "no header"))
            continue
        head, body = table[0], table[1:]
        lost = [c for c in BASE_COLS if c not in head]
        axes = g.get("axes") or {}
        data = g["data"]
        n = _rows(g)
        rows_axis = [_at(data, "axis", i, n) for i in range(n)]
        # the right and top axes' columns: named after the axis's title
        # where the JSON gives one, else y_right_coord / x_top_coord - and
        # where the JSON names none, the column the CSV puts after y_coord
        # (x_coord) is taken as it stands
        twins: dict[str, str] = {}
        for side, ax, std, after in (("right", "y_right", "y_right_coord", "y_coord"),
                                     ("top", "x_top", "x_top_coord", "x_coord")):
            if side not in rows_axis and ax not in data:
                continue
            title = str((axes.get(ax) or {}).get("title") or "").strip()
            if title and title not in BASE_COLS and title in head:
                twins[side] = title
            elif std in head:
                twins[side] = std
                if title and title not in BASE_COLS:
                    # (the axis has a title the column should bear)
                    out.append(diff("COLUMN_NAME", gi, side, title, std, note="named after its axis's title"))
            elif not title and after in head and head.index(after) + 1 < len(head) and \
                    head[head.index(after) + 1] not in BASE_COLS:
                twins[side] = head[head.index(after) + 1]
            else:
                lost.append(title or std)
        if lost:
            out.append(diff("COLUMN_NAME", gi, "header", BASE_COLS, head[:12], count=len(lost),
                            note="missing: " + ", ".join(lost[:5])))
        if len(body) != n:
            out.append(diff("CSV_VALUE", gi, "rows", n, len(body), count=abs(n - len(body))))
        idx = {c: head.index(c) for c in head}
        bad: dict[str, int] = {}
        misplaced = 0
        for i, row in enumerate(body[:n]):
            def cell(c: str, row: list[str] = row, idx: dict[str, int] = idx) -> str:
                return row[idx[c]] if c in idx and idx[c] < len(row) else ""
            x = next((v for v in (_at(data, c, i, n) for c in ("x_range", "x_coord", "x_cat")) if v is not None), None)
            y = next((v for v in (_at(data, c, i, n) for c in ("y_range", "y_coord", "y_cat")) if v is not None), None)
            side = rows_axis[i]
            checks: list[tuple[str, Any]] = [("symbol", _symbol(data, i, n)), ("series", _at(data, "series", i, n) or ""),
                                             ("legend_key", bool(_at(data, "legend_key", i, n)))]
            # (a right-axis row's value, y_coord in the JSON with axis
            # "right", goes in the right axis's column, y_coord left empty;
            # a top-axis row's x likewise)
            for ax_col, val, twin_side in (("x_coord", x, "top"), ("y_coord", y, "right")):
                if side == twin_side and twin_side in twins:
                    if _same(val, cell(ax_col)) and val not in (None, ""):
                        misplaced += 1
                    elif not _same(None, cell(ax_col)) or not _same(val, cell(twins[twin_side])):
                        bad[ax_col] = bad.get(ax_col, 0) + 1
                else:
                    checks.append((ax_col, val))
            for twin_side, col in (("right", "y_right"), ("top", "x_top")):
                if twin_side in twins and col in data and side != twin_side:
                    checks.append((twins[twin_side], _at(data, col, i, n)))
            for c, j in checks:
                if c in idx and not _same(j, cell(c)):
                    bad[c] = bad.get(c, 0) + 1
        if misplaced:
            out.append(diff("COLUMN_MISPLACED", gi, "twin axis", "y_right/x_top", "y_coord/x_coord", count=misplaced,
                            note="a right or top axis's values in the bottom or left axis's column"))
        for c, k in sorted(bad.items()):
            out.append(diff("CSV_VALUE", gi, c, "as the JSON", "%d cells differ" % k, count=k))
    return _named(out)


def _meta(path: str) -> list[dict[str, str]]:
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def check_meta(case: dict[str, Any], doc: dict[str, Any], meta_path: str) -> list[Diff]:
    """The meta file (-meta) against the JSON and the truth: one line per
    graph with points; the caption ("Stress case KIND.") and figure number
    1 where the page context draws one (ctx caption, twocol); the panel
    titles where drawn (overlay title-in: "Panel A", ...)."""
    out: list[Diff] = []
    # (lines with no graph number are graphs found without points: not
    # the JSON's)
    rows = [r for r in _meta(meta_path) if (r.get("graph") or "").strip()]
    graphs = [g for g in doc.get("graphs", []) if g.get("data")]
    if not graphs:
        return out
    keys = {(str(g.get("page")), str(g.get("graph"))) for g in graphs}
    mkeys = {(r.get("page", ""), r.get("graph", "")) for r in rows}
    if keys != mkeys:
        out.append(diff("META", None, "graphs", len(keys), len(mkeys), count=len(keys ^ mkeys),
                        note="graphs in the JSON and lines of the meta file differ"))
    f = case["factors"]
    if f.get("ctx") in ("caption", "twocol"):
        want = case["data"]["caption"][len("Figure 1: "):]
        bad = [r for r in rows if want.rstrip(".").lower() not in (r.get("caption") or "").lower()
               or (r.get("figure") or "").strip() != "1"]
        if bad:
            out.append(diff("META", None, "caption", ("1", want), [(r.get("figure"), r.get("caption")) for r in bad[:3]],
                            count=len(bad)))
    titles = [t.get("title") for t in (case["data"].get("graphs") or []) if t.get("title")]
    if titles and f.get("layout") == "single":
        got = [r.get("title", "") for r in rows]
        lost = [t for t in titles if not any(t.lower() in (g or "").lower() for g in got)]
        if lost:
            out.append(diff("META", None, "title", titles, got[:5], count=len(lost)))
    return _named(out)


def check_numbering(doc: dict[str, Any], rotated: bool = False) -> list[Diff]:
    """Each page's graphs numbered 1, 2, ... in reading order: top to
    bottom by rows (overlapping over half their height), left to right in
    a row - by their plot boxes (--internal).  On a rotated page only the
    numbers are checked, not their order."""
    out: list[Diff] = []
    pages: dict[Any, list[dict[str, Any]]] = {}
    for g in doc.get("graphs", []):
        if g.get("data"):
            pages.setdefault(g.get("page"), []).append(g)
    for page, gs in pages.items():
        # (a graph's number may stand on several records: the panels of a
        # facet row, read as one graph - seed 9 bundle, 2038161da11b's
        # ggplot2 3x3 grid, 1 1 1 2 2 2 3 3 3)
        nums = sorted({int(g.get("graph") or 0) for g in gs})
        if nums != list(range(1, len(nums) + 1)):
            out.append(diff("GRAPH_NUMBERING", None, "page %s" % page, list(range(1, len(nums) + 1)), nums,
                            note="numbers not 1..n"))
            continue
        boxed = [(g, g.get("plot_box") or g.get("_plot_box")) for g in gs]
        if rotated or any(not isinstance(b, (list, tuple)) or len(b) != 4 for _g, b in boxed):
            continue
        # rows of graphs: each graph joins the row it overlaps over half
        # its (or the row's first graph's) height - plots of one row of a
        # grid need not share their tops (titles, label widths); rows top
        # first (PDF y grows upwards), left to right within a row
        def span(b: Any) -> tuple[float, float]:
            return min(b[1], b[3]), max(b[1], b[3])
        rows_: list[list[tuple[dict[str, Any], Any]]] = []
        for gb in sorted(boxed, key=lambda gb: -span(gb[1])[1]):
            lo, hi = span(gb[1])
            for row in rows_:
                rlo, rhi = span(row[0][1])
                if min(hi, rhi) - max(lo, rlo) > ROW_OVERLAP * min(hi - lo, rhi - rlo):
                    row.append(gb)
                    break
            else:
                rows_.append([gb])
        order = [g for row in rows_ for g, _b in sorted(row, key=lambda r: min(r[1][0], r[1][2]))]
        got = list(dict.fromkeys(int(g.get("graph") or 0) for g in order))     # (each number at its first place)
        # (an inset - a graph inside another - may come before or after it)
        if got != sorted(got) and not any(g.get("inset_of") or g.get("insets") for g in gs):
            out.append(diff("GRAPH_NUMBERING", None, "page %s" % page, sorted(got), got,
                            note="numbers not in reading order"))
    return _named(out)
