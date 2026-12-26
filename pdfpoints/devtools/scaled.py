"""Thresholds worked out page by page (a developer tool):

    PDFPOINTS_SCALED="module._NAME=EXPR,module._A<module._B,..."
    PDFPOINTS_SCALED_LOG=FILE      (also: each page's values and the thresholds set)

The constants of the package stay as they are; for a run with
PDFPOINTS_SCALED set, the thresholds named are set again on every page
from what that page measures, so that a form such as "a tolerance in
points that grows with the page's line width" can be tried without
editing code (tests/margins.sh and margins_report --verify-form compare
the output with and without).  Two kinds of item:

  module._NAME=EXPR   the threshold is EXPR, an arithmetic expression (+ - *
                      / **, min(), max(), sqrt()) of numbers, of other
                      thresholds (module._NAME, or a bare _NAME set in one
                      module only; their values at that moment, PDFPOINTS_SET
                      and earlier items included), of `base` (this
                      threshold's own value for the run: its constant, or
                      what PDFPOINTS_SET made it) and of the page's values:
                        text    median font size of its texts (pt)
                        width   median line width of its strokes (pt)
                        res     median coordinate resolution of its paths (pt)
                        scale   median page points per unit of the drawing
                        tick    median tick length of its axes (pt)
                        plot    median plot side of its graphs, sqrt(w x h) (pt)
                        marker  median size of its marker symbols (pt; bars,
                                lines, ticks, tiles and the like left out)
                        mindot  the smallest filled circle (pt)
                      e.g. charts.bar_shapes._THICK_STROKE_PT=base*(width/1.0)**1
                      or charts.lines.stroked._DASH_GAPS_MIN=charts.lines.stroked._DASHES_MIN-1.
  module._A<module._B an ordering kept on every page: when A comes out above
                      B, the one further from its constant (the one changed)
                      is clamped to the other's value, never its partner
                      moved.  The package's own orderings
                      (thresholds.ORDERINGS) are always kept the same way.

When the values are measured: items naming no page value, and the
orderings, are applied as each page starts (before it is drawn, so they
also reach the interpreter's own thresholds); text, width, res and scale
once the page is drawn (the interpreter); tick and plot after the graph stage; marker and
mindot when the symbol rules reach drop_hidden_dots.  An item is applied
from the moment every page value it names is known, and the items are
applied again, in their order, each time more become known; until then,
and on every new page, its threshold has its value for the run.  A value
that is not finite, or not positive for a threshold that is, leaves the
threshold as it was.  Counts (thresholds whose constant is a whole number)
are rounded.  Thresholds worked out when their module is loaded (fixed)
refuse, as with PDFPOINTS_SET.

Nothing of this is loaded in a normal run (cli.py imports it only when
one of the variables is set); the page cache is switched off while it is,
so that the interpreter runs and its values are measured.
"""

from __future__ import annotations

import ast
import atexit
import csv
import math
import os
import statistics
from typing import Any, Callable

from .. import thresholds
from ..model import Shape

ENV = "PDFPOINTS_SCALED"
LOG_ENV = "PDFPOINTS_SCALED_LOG"
PAGE_VALUES = ("text", "width", "res", "scale", "tick", "plot", "marker", "mindot")
_NOT_MARKERS: tuple[Shape, ...] = ("bar", "line", "stem", "tick", "tile", "rectangle", "area", "errorbar")
_FUNCS: dict[str, Callable[..., float]] = {"min": min, "max": max, "sqrt": math.sqrt}


class _Threshold:
    """A threshold of the catalogue, and the modules holding it."""
    __slots__ = ("base", "const", "count", "key", "mods", "name", "positive")

    def __init__(self, c: Any) -> None:
        self.key = "{}.{}".format(c["module"][len("pdfpoints."):], c["name"])
        self.name = c["name"]
        self.mods = thresholds.holders(c)
        self.base = getattr(self.mods[0], self.name)          # (after PDFPOINTS_SET)
        self.const = c["value"]                               # (the constant in the code)
        self.count = isinstance(c["value"], int)
        self.positive = c["value"] > 0

    def moved(self) -> float:
        """How far the value is from the constant (log ratio; 0 when it cannot be told)."""
        v = self.get()
        return abs(math.log(v / self.const)) if self.const and v and v / self.const > 0 else 0.0

    def get(self) -> Any:
        return getattr(self.mods[0], self.name)

    def set(self, v: float) -> None:
        if self.count:
            v = round(v)
        for m in self.mods:
            setattr(m, self.name, v)


class _Form:
    """module._NAME=EXPR"""
    __slots__ = ("expr", "page_names", "refs", "target", "text")

    def __init__(self, target: _Threshold, text: str, find: Callable[[str], _Threshold]) -> None:
        self.target, self.text = target, text
        try:
            self.expr = ast.parse(text, mode="eval").body
        except SyntaxError:
            raise ValueError(f"{target.key}: cannot read {text!r}") from None
        self.page_names: set[str] = set()
        self.refs: dict[str, _Threshold] = {}
        self._check(self.expr, find)

    def _check(self, node: ast.AST, find: Callable[[str], _Threshold]) -> None:
        if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow)):
            self._check(node.left, find)
            self._check(node.right, find)
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
            self._check(node.operand, find)
        elif isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) \
                and not isinstance(node.value, bool):
            pass
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _FUNCS \
                and not node.keywords and node.args:
            for a in node.args:
                self._check(a, find)
        elif isinstance(node, (ast.Name, ast.Attribute)):
            name = _dotted(node)
            if name is None:
                raise ValueError(f"{self.target.key}: {ast.unparse(node)!r} is no name")
            if name in PAGE_VALUES:
                self.page_names.add(name)
            elif name != "base":
                self.refs[name] = find(name)
        else:
            raise ValueError(f"{self.target.key}: {ast.unparse(node)!r} is not allowed (numbers, names, + - * / **, min, max, sqrt)")

    def value(self, page: dict[str, float]) -> float:
        return float(self._eval(self.expr, page))

    def _eval(self, node: ast.AST, page: dict[str, float]) -> float:
        if isinstance(node, ast.BinOp):
            a, b = self._eval(node.left, page), self._eval(node.right, page)
            if isinstance(node.op, ast.Add):
                return a + b
            if isinstance(node.op, ast.Sub):
                return a - b
            if isinstance(node.op, ast.Mult):
                return a * b
            if isinstance(node.op, ast.Div):
                return a / b
            return float(a ** b)
        if isinstance(node, ast.UnaryOp):
            v = self._eval(node.operand, page)
            return -v if isinstance(node.op, ast.USub) else v
        if isinstance(node, ast.Constant):
            assert isinstance(node.value, (int, float))
            return float(node.value)
        if isinstance(node, ast.Call):
            assert isinstance(node.func, ast.Name)
            return float(_FUNCS[node.func.id](*(self._eval(a, page) for a in node.args)))
        name = _dotted(node)
        assert name is not None
        if name in PAGE_VALUES:
            return page[name]
        if name == "base":
            return float(self.target.base)
        return float(self.refs[name].get())


class _Order:
    """module._A<module._B: A kept at or below B.  When A comes out above B,
    the one further from its constant (by ratio) - the one changed - is
    clamped to the other's value; its partner is never moved
    (thresholds.ORDERINGS)."""
    __slots__ = ("a", "b")

    def __init__(self, a: _Threshold, b: _Threshold) -> None:
        self.a, self.b = a, b

    def keep(self) -> None:
        va, vb = self.a.get(), self.b.get()
        if va <= vb:
            return
        if self.a.moved() >= self.b.moved():
            self.a.set(vb)
        else:
            self.b.set(va)


def _dotted(node: ast.AST) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        head = _dotted(node.value)
        return None if head is None else head + "." + node.attr
    return None


_FORMS: list[_Form] = []
_ORDERS: list[_Order] = []
_PAGE: dict[str, float] = {}
_LOG: list[Any] = []                   # [csv writer, file] when logging


def split_items(spec: str) -> list[str]:
    """The items of a spec: split at commas outside parentheses (max(a, b))."""
    cur: list[str]
    items, depth, cur = [], 0, []
    for ch in spec:
        if ch == "," and depth == 0:
            items.append("".join(cur).strip())
            cur = []
            continue
        depth += (ch == "(") - (ch == ")")
        cur.append(ch)
    items.append("".join(cur).strip())
    return [i for i in items if i]


def parse(spec: str) -> tuple[list[_Form], list[_Order]]:
    """The items of `spec` (ValueError for an unknown, ambiguous or fixed
    threshold, or an expression that is not allowed)."""
    cat = thresholds.catalogue()
    known: dict[str, _Threshold] = {}

    def find(key: str) -> _Threshold:
        c = thresholds.resolve(key.strip(), cat)
        if c is None:
            raise ValueError(f"no threshold {key}")
        if c["fixed"]:
            raise ValueError("{}.{} is worked out when its module is loaded".format(c["module"], c["name"]))
        k = "{}.{}".format(c["module"], c["name"])
        if k not in known:
            known[k] = _Threshold(c)
        return known[k]

    forms, orders = [], []
    for item in split_items(spec):
        if "=" in item:
            key, _, text = item.partition("=")
            forms.append(_Form(find(key), text.strip(), find))
        elif "<" in item:
            a, _, b = item.partition("<")
            orders.append(_Order(find(a.lstrip("=").strip()), find(b.lstrip("=").strip())))
        else:
            raise ValueError(f"{item!r}: neither NAME=EXPR nor NAME<NAME")
    # (the package's own orderings hold too, after the items: thresholds.ORDERINGS)
    for lo, hi, _why in thresholds.ORDERINGS:
        orders.append(_Order(find(lo), find(hi)))
    return forms, orders


def install(spec: str | None = None) -> list[str]:
    """Read PDFPOINTS_SCALED (or `spec`) and hook the pipeline; the notes to
    print.  Call after PDFPOINTS_SET is applied (its values are the bases)."""
    spec = os.environ.get(ENV, "") if spec is None else spec
    forms, orders = parse(spec)
    _FORMS[:] = forms
    _ORDERS[:] = orders
    os.environ.pop("PDFPOINTS_PAGE_CACHE", None)
    log = os.environ.get(LOG_ENV)
    if log:
        f = open(log, "w", newline="", encoding="utf-8")  # noqa: SIM115 - kept for the run, closed by close()
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["page", "stage", "name", "value"])
        _LOG[:] = [w, f]
        atexit.register(close)
    _attach()
    n_own = len(orders) - len(thresholds.ORDERINGS)
    return [f"note: {fm.target.key} = {fm.text} (per page)" for fm in forms] + \
        [f"note: {o.a.key} <= {o.b.key} (per page)" for o in orders[:n_own]]


def _reset() -> None:
    _PAGE.clear()
    for fm in _FORMS:
        fm.target.set(fm.target.base)
        for t in fm.refs.values():
            t.set(t.base)
    for o in _ORDERS:
        o.a.set(o.a.base)
        o.b.set(o.b.base)


def _apply(stage: str, page_no: int) -> None:
    if _LOG:
        for k in PAGE_VALUES:
            if k in _PAGE:
                _LOG[0].writerow([page_no, stage, k, f"{_PAGE[k]:.6g}"])
    for fm in _FORMS:
        if not fm.page_names <= _PAGE.keys():
            continue
        try:
            v = fm.value(_PAGE)
        except (ZeroDivisionError, ValueError, OverflowError):
            continue
        if not math.isfinite(v) or (fm.target.positive and v <= 0):
            continue
        fm.target.set(v)
    for o in _ORDERS:
        o.keep()
    if _LOG:
        for fm in _FORMS:
            _LOG[0].writerow([page_no, stage, fm.target.key, repr(fm.target.get())])
        for o in _ORDERS:
            _LOG[0].writerow([page_no, stage, o.a.key, repr(o.a.get())])
            _LOG[0].writerow([page_no, stage, o.b.key, repr(o.b.get())])


def positive_median(xs: list[Any]) -> float | None:
    """The median of the positive numbers among xs (None for none): a page
    value (also margins.py's page features)."""
    xs = [x for x in xs if isinstance(x, (int, float)) and not isinstance(x, bool) and x > 0]
    return float(statistics.median(xs)) if xs else None


def drawn_values(texts: list[Any], paths: list[Any]) -> dict[str, float | None]:
    """The page values known once the page is drawn: text, width, res and
    scale (also margins.py's page features)."""
    return {"res": positive_median([p["draw"].res for p in paths]),
            "scale": positive_median([p["draw"].scale for p in paths]),
            "width": positive_median([p["style"].width for p in paths if p["stroke"] and p.get("style")]),
            "text": positive_median([t.get("size") for t in texts])}


def tick_value(page: Any) -> float | None:
    """The page value tick: the median tick length of the page's axes."""
    return positive_median([ax.get("tick_len") for ax in (page.graph_facts.axes if page is not None else [])])


def _measure(**values: float | None) -> None:
    for k, v in values.items():
        if v is not None and math.isfinite(v) and v > 0:
            _PAGE[k] = v


_PNO = [0]


def _attach() -> None:
    from .. import pipeline
    from ..read import interpreter
    from ..stages import symbols as stage_symbols
    extract_page = getattr(pipeline, "extract_page")  # noqa: B009 - patched below, not exported

    def extract_page_scaled(pdf: Any, pno: int, *a: Any, **k: Any) -> Any:
        _PNO[0] = pno
        _reset()
        _apply("start", pno)          # (items naming no page value, and the orderings: before drawing)
        try:
            return extract_page(pdf, pno, *a, **k)
        finally:
            _reset()
            _PNO[0] = 0
    setattr(pipeline, "extract_page", extract_page_scaled)  # noqa: B010 - patching a name pipeline imports
    run_page = interpreter.Interpreter.run_page

    def run_page_scaled(self: Any, page: Any, ctm: Any = None) -> None:
        run_page(self, page, ctm)
        paths = self.paths
        _measure(**drawn_values(self.texts, paths))
        _apply("read", _PNO[0])
    interpreter.Interpreter.run_page = run_page_scaled   # type: ignore[method-assign]
    graphs = getattr(pipeline, "find_page_graphs")  # noqa: B009 - patched below, not exported

    def graphs_scaled(*a: Any, **k: Any) -> Any:
        out = graphs(*a, **k)
        page = k.get("page")
        _measure(tick=tick_value(page),
                 plot=positive_median([math.sqrt(max(0.0, (g["rect"][2] - g["rect"][0]) * (g["rect"][3] - g["rect"][1])))
                               for g in out or []]))
        _apply("graphs", _PNO[0])
        return out
    setattr(pipeline, "find_page_graphs", graphs_scaled)  # noqa: B010 - patching a name pipeline imports
    for rule in stage_symbols.FIND_RULES:
        if rule.name == "drop_hidden_dots":
            run = rule.run

            def run_scaled(symbols: list[Any], ctx: Any, run: Callable[..., Any] = run) -> Any:
                _measure(marker=positive_median([s.get("size") for s in symbols if s.get("shape") not in _NOT_MARKERS]),
                         mindot=min((s["size"] for s in symbols if s.get("filled") and s.get("shape") == "circle"
                                     and s.get("size", 0) > 0), default=None))
                _apply("symbols", _PNO[0])
                return run(symbols, ctx)
            rule.run = run_scaled


def close() -> None:
    if _LOG:
        _LOG[1].close()
        _LOG.clear()
