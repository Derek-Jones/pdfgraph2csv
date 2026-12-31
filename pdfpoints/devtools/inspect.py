"""What pdfgraph2csv made of one PDF, and why: a developer tool (speed
suggestion 9, the user's choice of 2026-12-18) that reads the PDF in this
process and prints, page by page,

  axes      every axis the axis detectors found, the detector that made it,
            and what became of it: the graph it serves, or the check that
            dropped it (axes.checks.finish_axes and the filters after it)
            or "no graph" (found but paired with nothing)
  graphs    each graph: its box, title, the steps that made it and the
            chart step that finished it, its two axes, its lattice (grid
            and how its panels are named) and strip names, its rows by
            series, its legend keys
  lattices  each block of panels the lattice step judged
            (graphs.lattice.find_lattices): its panels' titles and how
            they were named - strips, titles, numbers, a titled figure,
            or nothing (each panel its own graph)
  near      with --near X0,Y0,X1,Y1: the words and paths in that box (in
            PDF points, as the axes and boxes above are given)

    python3 -m pdfpoints.devtools.inspect PDF [--pages 1,3] [--near X0,Y0,X1,Y1]

Every stage is read afresh (no stage cache).  It changes nothing the program writes; the decisions are watched as the
watch of devtools/calls.py does (sys.monitoring on Python 3.12 or later,
sys.setprofile before), on the functions named in _HOOKS only.
"""

from __future__ import annotations

import argparse
import collections
import importlib
import os
import sys
from types import CodeType, FrameType
from typing import Any, Callable

# the decisions watched: "module:function" -> what a True result means
_AXIS_CHECKS = {
    "_shadowed": "shadowed by another axis",
    "_labels_out_of_row": "its labels are out of row",
    "_category_line_in_plot": "a category line inside a plot",
    "_labels_nearer_other": "its labels are nearer another axis",
    "_labels_past_plot": "its labels run past the plot",
    "_labels_in_frame": "its labels stand inside a plot frame",
    "_labels_in_other_plot": "its labels stand inside another plot",
    "_labels_inside": "its labels stand on the plot's side (a bare axis kept)",
}
# (filters of the axis list, after finish_axes: an axis they drop is named
# by the filter)
_AXIS_FILTERS = [
    "pdfpoints.axes.checks:_drop_mirror_misfits",
    "pdfpoints.axes.categories:drop_part_category_axes",
    "pdfpoints.axes.checks:drop_scattered_tick_axes",
    "pdfpoints.text.shared_labels:resolve_shared_labels",
    "pdfpoints.stages.graphs:_off_colour_bars",
    "pdfpoints.axes.checks:drop_duplicate_axes",
    "pdfpoints.axes.checks:merge_tickless_labels",
]
_LATTICE = ["pdfpoints.graphs.panel_names:names_of", "pdfpoints.graphs.lattice:_answers"]
_MATCH_PT = 0.5      # an axis matched to a graph's: its line and ends within 0.5 pt
_SERIES_SHOWN = 8    # a graph's series: the 8 with the most rows, then a count of the rest
_NEAR_PATHS = 40     # --near: the first 40 paths


class _Record:
    """What one page's reading decided."""

    def __init__(self) -> None:
        self.found: list[Any] = []                 # the axes finish_axes was given
        self.dropped: dict[int, str] = {}          # id(axis) -> why it was dropped
        self.lattice: list[tuple[str, list[str], Any]] = []   # (function, panel titles, result)
        self.run: Any = None


class _Hooks:
    """Calls of chosen functions: at their start the arguments, at their end
    the handler with (arguments, result)."""

    def __init__(self) -> None:
        self.handlers: dict[CodeType, Callable[[dict[str, Any], Any], None]] = {}
        self.stack: list[tuple[CodeType, dict[str, Any]]] = []

    def add(self, target: str, handler: Callable[[dict[str, Any], Any], None]) -> None:
        mod, name = target.split(":")
        fn = getattr(importlib.import_module(mod), name)
        self.handlers[fn.__code__] = handler

    def start(self, code: CodeType, frame: FrameType | None) -> None:
        if code in self.handlers and frame is not None:
            names = code.co_varnames[:code.co_argcount + code.co_kwonlyargcount]
            args = {n: frame.f_locals.get(n) for n in names}
            # (a list argument as it was when the call began)
            self.stack.append((code, {k: list(v) if isinstance(v, list) else v for k, v in args.items()}))

    def end(self, code: CodeType, value: Any) -> None:
        if code in self.handlers and self.stack and self.stack[-1][0] is code:
            _c, args = self.stack.pop()
            self.handlers[code](args, value)

    def install(self) -> Callable[[], None]:
        """Start watching; returns the function that stops it."""
        mon = getattr(sys, "monitoring", None)
        if mon is not None:
            tid = next((t for t in (mon.DEBUGGER_ID, 2, 3, 4, 5) if mon.get_tool(t) is None), None)
            if tid is not None:
                mon.use_tool_id(tid, "pdfpoints inspect")
                mon.register_callback(tid, mon.events.PY_START,
                                      lambda code, _off: self.start(code, sys._getframe(1)))
                mon.register_callback(tid, mon.events.PY_RETURN, lambda code, _off, value: self.end(code, value))
                for code in self.handlers:
                    mon.set_local_events(tid, code, mon.events.PY_START | mon.events.PY_RETURN)

                def stop() -> None:
                    for code in self.handlers:
                        mon.set_local_events(tid, code, 0)
                    mon.free_tool_id(tid)
                return stop

        def profile(frame: FrameType, event: str, arg: Any) -> None:
            if event == "call":
                self.start(frame.f_code, frame)
            elif event == "return":
                self.end(frame.f_code, arg)
        sys.setprofile(profile)
        return lambda: sys.setprofile(None)


def _hooks(current: list[_Record]) -> _Hooks:
    """The decisions watched, each recorded in the page's record (the last
    of `current`)."""
    h = _Hooks()

    def finish(args: dict[str, Any], value: Any) -> None:
        r = current[-1]
        r.found += [a for a in args["s"].axes if a not in r.found]
        kept = {id(a) for a in value}
        for a in args["s"].axes:
            if id(a) not in kept and id(a) not in r.dropped:
                r.dropped[id(a)] = "dropped by finish_axes (a number-category scale on its line)"

    def check(name: str) -> Callable[[dict[str, Any], Any], None]:
        def handler(args: dict[str, Any], value: Any) -> None:
            a = args.get("a")
            if value and a is not None:
                current[-1].dropped.setdefault(id(a), _AXIS_CHECKS[name] + f" ({name})")
        return handler

    def filt(name: str) -> Callable[[dict[str, Any], Any], None]:
        def handler(args: dict[str, Any], value: Any) -> None:
            before = args.get("axes") or []
            kept = {id(a) for a in value or ()}
            for a in before:
                if id(a) not in kept:
                    current[-1].dropped.setdefault(id(a), f"dropped by {name}")
        return handler

    def lattice(name: str) -> Callable[[dict[str, Any], Any], None]:
        def handler(args: dict[str, Any], value: Any) -> None:
            titles = [g.get("title") or f"untitled at {_box(g['rect'])}" for g in args.get("block") or ()]
            current[-1].lattice.append((name, titles, value))
        return handler

    def page_rows(args: dict[str, Any], _v: Any) -> None:
        current[-1].run = args["run"]

    h.add("pdfpoints.axes.checks:finish_axes", finish)
    for name in _AXIS_CHECKS:
        h.add(f"pdfpoints.axes.checks:{name}", check(name))
    for target in _AXIS_FILTERS:
        h.add(target, filt(target.split(":")[1]))
    for target in _LATTICE:
        h.add(target, lattice(target.split(":")[1]))
    h.add("pdfpoints.pipeline:_page_rows", page_rows)
    return h


def _box(b: Any) -> str:
    return "(" + ", ".join(f"{v:.1f}" for v in b) + ")"


def _labels(a: Any) -> str:
    """An axis's labels, shortly: "11 labels 1 ... 11"."""
    labs = [v for (_c, v), _t in a.get("labels") or ()]
    if not labs:
        return "no labels"

    def show(v: Any) -> str:
        return f"{v:g}" if isinstance(v, float) else str(v)
    return f"{len(labs)} labels {show(labs[0])} ... {show(labs[-1])}" if len(labs) > 1 else f"1 label {show(labs[0])}"


def _axis_line(a: Any) -> str:
    m = a.get("map") or {}
    kind = m.get("kind") or "no scale"
    return f"{a['orient']} {kind:8} at {a['pos']:.1f}, {a['lo']:.1f} to {a['hi']:.1f}, {_labels(a)}"


def _same_axis(a: Any, b: Any) -> bool:
    return a is b or (a.get("orient") == b.get("orient") and abs(a["pos"] - b["pos"]) <= _MATCH_PT and
                      abs(a["lo"] - b["lo"]) <= _MATCH_PT and abs(a["hi"] - b["hi"]) <= _MATCH_PT)


def _report(pno: int, r: _Record, rows: list[Any], near: tuple[float, ...] | None, out: Any) -> None:
    run = r.run
    graphs = list(run.graphs) if run is not None and getattr(run, "graphs", None) else []

    def p(s: str = "") -> None:
        print(s, file=out)
    p(f"=== page {pno}: {len(graphs)} graph(s), {len(r.found)} axes found")
    p("axes (made by, then what became of it):")
    for a in r.found:
        used = [g["no"] for g in graphs for k in ("x", "y") if _same_axis(a, g[k])]
        fate = (f"graph {', '.join(map(str, sorted(set(used))))}" if used else
                r.dropped.get(id(a), "kept, but in no graph"))
        p(f"  {_axis_line(a):70} {a.get('made_by') or '?':12} -> {fate}")
    # (axes added after finish_axes: numbered, described, borrowed)
    extra = [g[k] for g in graphs for k in ("x", "y") if not any(_same_axis(g[k], a) for a in r.found)]
    for a in extra:
        p(f"  {_axis_line(a):70} {a.get('made_by') or 'later':12} -> graph(s) made after the axis checks")
    p("graphs:")
    by_graph: dict[int, collections.Counter[str]] = collections.defaultdict(collections.Counter)
    keys: collections.Counter[int] = collections.Counter()
    for row in rows:
        if row["page"] != pno:
            continue
        if row["legend_key"]:
            keys[row["graph"]] += 1
        else:
            by_graph[row["graph"]][row["series"] or "(no series)"] += 1
    for g in graphs:
        facet = g.get("facet") or {}
        strips = g.get("strip_names") or {}
        p(f"  {g['no']}. {g.get('title')!r} {_box(g['rect'])}")
        p(f"     made by {g.get('made_by') or '?'}; {g.get('chart_by') or 'no chart step'}")
        for k in ("x", "y"):
            p(f"     {_axis_line(g[k])} (made by {g[k].get('made_by') or '?'})")
        if facet:
            p(f"     lattice {facet.get('grid')}: names {facet.get('names') or facet.get('x_names') or []}"
              f"{', title ' + repr(facet['title']) if facet.get('title') else ''}")
        if strips:
            p(f"     strip names {strips}")
        series = by_graph.get(g["no"], collections.Counter())
        top = series.most_common(_SERIES_SHOWN)
        rest = len(series) - len(top)
        p(f"     rows {sum(series.values())}: " + ", ".join(f"{n} {c}" for n, c in top) +  # whole numbers
          (f", and {rest} more series" if rest > 0 else "") + (f"; legend keys {keys[g['no']]}" if keys[g["no"]] else ""))
    if r.lattice:
        p("lattice decisions (graphs.lattice: names_of, what tells the panels apart; _answers, to the five questions of the table):")
        for name, titles, value in r.lattice:
            # (the names by panel: their object numbers mean nothing here)
            said = f"{value.way} {[' / '.join(filter(None, n)) for n in value.names.values()]}" if name == "names_of" else repr(value)
            p(f"  {name}({len(titles)} panels: {', '.join(repr(t) for t in titles[:6])}"
              f"{', ...' if len(titles) > 6 else ''}) -> {said}")
    if near is not None and run is not None:
        x0, y0, x1, y1 = near
        p(f"near {_box(near)}:")
        for t in run.texts:
            b = t["bbox"]
            if b[2] >= x0 and b[0] <= x1 and b[3] >= y0 and b[1] <= y1:
                p(f"  text {t.get('text', '')!r} {_box(b)} size {t.get('size') or 0:.1f}")
        shown = 0
        for path in run.it.paths:
            for sp in path.subpaths:
                pts = [sp.start] + sp.segs.ends()
                if any(x0 <= x <= x1 and y0 <= y <= y1 for x, y in pts):
                    xs, ys = [q[0] for q in pts], [q[1] for q in pts]
                    paint = ("fill " + str(path.fill_rgb) if path.fill else "") + (" stroke " + str(path.stroke_rgb) if path.stroke else "")
                    p(f"  path {path.idx}: {len(sp.segs)} segments {_box((min(xs), min(ys), max(xs), max(ys)))}{paint}" +
                      (f" dash {path.dash}" if path.dash else "") + (f" {[(round(x, 1), round(y, 1)) for x, y in pts]}" if len(pts) <= 6 else ""))
                    shown += 1
                    break
            if shown >= _NEAR_PATHS:
                p(f"  (the first {_NEAR_PATHS} paths)")
                break
    p()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python3 -m pdfpoints.devtools.inspect",
                                 description="What pdfgraph2csv made of a PDF, and why (axes, graphs, lattices).")
    ap.add_argument("pdf")
    ap.add_argument("--pages", help="comma-separated page numbers (default: all)")
    ap.add_argument("--near", help="X0,Y0,X1,Y1: also list the words and paths in this box (PDF points)")
    args = ap.parse_args(argv)
    # (every stage read afresh: a page's text and graphs taken from the stage
    # cache - tests/run_tests.sh sets it - would decide nothing to watch)
    os.environ["PDFPOINTS_STAGE_CACHE"] = ""
    from ..output.meta import RunInfo
    from ..pipeline import extract
    pages = {int(n) for n in args.pages.split(",")} if args.pages else None
    near = tuple(float(v) for v in args.near.split(",")) if args.near else None
    if near is not None and len(near) != 4:
        ap.error("--near needs four numbers: X0,Y0,X1,Y1")
    recs: dict[int, _Record] = {}
    current: list[_Record] = []
    import pdfpoints.pipeline as pl
    orig = pl.extract_page

    def page(pdf: Any, pno: int, pdf_page: Any, opts: Any, info: Any) -> Any:
        recs[pno] = rec = _Record()
        current.append(rec)
        try:
            return orig(pdf, pno, pdf_page, opts, info)
        finally:
            current.pop()
    pl.extract_page = page
    hooks = _hooks(current)
    stop = hooks.install()
    try:
        rows = extract(args.pdf, pages, info=RunInfo())
    finally:
        stop()
        pl.extract_page = orig
    for pno in sorted(recs):
        _report(pno, recs[pno], rows, near, sys.stdout)
    return 0


if __name__ == "__main__":
    sys.exit(main())
