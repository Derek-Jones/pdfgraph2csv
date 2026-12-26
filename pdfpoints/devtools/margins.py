"""Threshold margins: how far each threshold could move before a decision
it takes on a page flips, and where the values it is compared with lie.

A developer tool (like PDFPOINTS_TYPEGUARD).  With PDFPOINTS_MARGINS=FILE
set, the modules of the package are rewritten as they are loaded: every
comparison (<, <=, >, >=) whose sides use a threshold (a module constant of
pdfpoints.thresholds' catalogue, used directly or through a local variable
worked out from one) reports, each time it runs, its outcome and the value
of the threshold at which it would come out the other way.  That value is
found by working the comparison out again with the threshold changed a
little (exact for a threshold that enters it linearly - "d <= _TOL_PT",
"d <= _GAP_EMS * size", "x0 - _TOL <= x" - an estimate otherwise) and is
kept as a factor of the threshold's value: 0.8 means that 20% lower, the
decision flips.  For "d <= _TOL_PT" the factor is d / _TOL_PT: the measured
value in units of the threshold, so the factors of all the evaluations are
the distribution of what the threshold is compared with.

A threshold passed to a function of the package as an argument - alone or
times other values ("inside_rect(r, x, y, _SLACK_PT)", "f(_GAP_EMS * size)")
- or given as a parameter's default is followed into that function: the
value passed carries the threshold's name (a float or int subclass, only
while recording), and the comparisons there that use the parameter record
it (via "argument").  A threshold that only feeds arithmetic or a built-in
(min(), bisect) is not seen.

A threshold that is a count (a whole number, not a distance, angle or
fraction by its name) moves in whole steps: its factors are those of the
nearest counts that flip the decision ((n + 1) / n above, (n - 1) / n
below; 0 when only no count at all flips it), not the tie at 1 a count
equal to it gives.

When the program ends FILE gets, per page, comparison site and threshold:

  kind=margin  page, threshold (module.NAME), value, site (module:line),
               function (the function holding the comparison), measure
               (function|the side not using the threshold, as written: two
               thresholds with the same measure are compared with the same
               value - candidates for an ordering), op, via (direct,
               derived: through a local variable, worked out again with the
               threshold changed - an estimate when the variables it uses
               have changed since - or argument), evaluations, true (how
               many came out true), below (the largest factor under 1 that
               flips a decision: the threshold may be lowered to just above
               it), above (the smallest factor over 1 that flips one), near
               (decisions flipped within 10%), free (decisions no small
               change flips: the threshold does not bind there - inside
               max() or min(), say), measured (evaluations measured), hist
               (the flip factors of the measured evaluations: "k:n;..."
               with n evaluations at factors 2^(k/8) rounded, k clipped to
               -81..81; sampled evaluations count _SAMPLE each)

and each page's properties, which thresholds may scale with:

  kind=feature page, threshold (the property), value:
               tool (the program that drew it), res (median coordinate
               resolution of its paths, page points), scale (median page
               points per unit of the drawing's own space), width (median
               line width of its strokes, points), text (median font size,
               points), marker (median marker size, points: bars, lines,
               ticks and tiles left out), tick (median tick length of its
               axes, points)

Page 0 holds what is decided outside the pages (opening the document).

The page cache (PDFPOINTS_PAGE_CACHE) is switched off, so that the reading
code runs.  A flip is a decision taken the other way, not necessarily a
different output: many decisions are taken on candidates the output never
shows.  "below" and "above" bound how far a threshold can move with no
decision on the page changing; tests/margins.sh runs PDFs so, can search
for the factors at which the output itself changes (--verify), and
summarises (pdfpoints/devtools/margins_report.py).
"""

from __future__ import annotations

import ast
import atexit
import csv
import importlib.abc
import importlib.machinery
import importlib.util
import math
import operator
import os
import sys
from collections.abc import Sequence
from typing import Any, Callable

from ..model import Shape

ENV = "PDFPOINTS_MARGINS"
_EPS = 1e-3            # the threshold changed by 0.1% to see how a comparison moves with it
_NEAR = 0.1            # a flip within 10% is near
_DERIVED_DEPTH = 3     # local variables worked out from others: three deep
_FULL = 1000           # a site's first 1000 evaluations measured,
_SAMPLE = 16           # then one in 16
_TIE = 1e-9            # a flip factor within 1e-9 of 1: on the boundary
_BINS = 8              # histogram bins per doubling of the factor
_BIN_MAX = 81          # bins clipped to -81..81 (factors 2^-10.1 .. 2^10.1)
_CARRY_ROUNDS = 4      # thresholds followed through four calls deep
# the outcome of a comparison from left - right
_SIGN = {"<": lambda d: d < 0, "<=": lambda d: d <= 0, ">": lambda d: d > 0, ">=": lambda d: d >= 0}
_CHEAP_CALLS = {"abs", "min", "max", "len", "float", "int", "round", "sqrt", "hypot", "log", "log10", "exp",
                "fabs", "dist", "isclose"}
_NOT_MARKERS: tuple[Shape, ...] = ("bar", "line", "stem", "tick", "tile", "rectangle", "area")
_SKIP_MODULES = ("pdfpoints.devtools.margins", "pdfpoints.devtools.margins_report", "pdfpoints.thresholds")
# kinds of threshold (pdfpoints.thresholds) that hold no counts, whatever their values
_NOT_COUNTS = ("distances in points", "distances in pixels", "distances in font sizes", "angles in degrees",
               "fractions and ratios")

_ORDER = {"<": operator.lt, "<=": operator.le, ">": operator.gt, ">=": operator.ge}
_OPS: dict[str, Callable[[Any, Any], Any]] = dict(_ORDER, **{
    "==": operator.eq, "!=": operator.ne, "in": lambda a, b: a in b, "not in": lambda a, b: a not in b,
    "is": operator.is_, "is not": operator.is_not})
_OP_NAMES = {ast.Lt: "<", ast.LtE: "<=", ast.Gt: ">", ast.GtE: ">=", ast.Eq: "==", ast.NotEq: "!=",
             ast.In: "in", ast.NotIn: "not in", ast.Is: "is", ast.IsNot: "is not"}

# comparison sites: (module, line, ops, function)
SITES: list[tuple[str, int, tuple[str, ...], str]] = []
KEYS: list[tuple[str, str]] = []               # (threshold key, via)
_KEY_INDEX: dict[tuple[str, str], int] = {}
MEASURES: dict[tuple[int, int], str] = {}      # (site, key index or -1 for an argument) -> measure
# (page, site, key index) -> [evaluations, true, below, above, near, free, value, measured, hist]
STATS: dict[tuple[int, int, int], list] = {}
_REPLAY = [0]          # > 0 while a comparison is worked out again: nothing recorded
PAGE = [0]             # the page being read (0: none)
FEATURES: dict[int, dict[str, Any]] = {}
COUNTS: set[str] = set()                       # thresholds that are counts: moved in whole steps


def is_count(kind: str, value: Any) -> bool:
    """A threshold that counts things: a whole number not of a kind
    measured on a scale (an angle of 15 degrees is no count)."""
    return isinstance(value, int) and not isinstance(value, bool) and kind not in _NOT_COUNTS


class _TFloat(float):
    """A float carrying the threshold it was worked out from (only while
    recording: a threshold passed to another function)."""
    pm_key: int
    pm_value: float


class _TInt(int):
    """An int carrying the threshold it was worked out from."""
    pm_key: int
    pm_value: float


# -- at run time ------------------------------------------------------------

def _tag(v: Any, ki: int, t: Any) -> Any:
    """Value v (a threshold, or one times other values), tagged with the
    threshold's key index and value t."""
    if isinstance(v, bool) or not isinstance(v, (int, float)) or isinstance(t, bool) \
            or not isinstance(t, (int, float)):
        return v
    out: _TFloat | _TInt = _TInt(v) if isinstance(v, int) else _TFloat(v)
    out.pm_key = ki
    out.pm_value = t
    return out


def _cmp1(site: int, left: Any, right: Any, deps: Sequence[tuple]) -> Any:
    """One comparison (both sides worked out, as Python would), recording
    its threshold margins."""
    op = SITES[site][2][0]
    res = _ORDER[op](left, right)
    if not _REPLAY[0]:
        for _link, ki, cur, lf, rf in deps:
            _record(site, ki, op, res, left, right, cur, lf, rf)
    return res


def _cmp(site: int, vals: Sequence[Callable[[], Any]], deps: Sequence[tuple]) -> Any:
    """A comparison chain, worked out as Python would (each side once, left
    to right, stopping at the first false link), recording its threshold
    margins.  deps: (link, key index (-1: a parameter that may carry one),
    the threshold's value now, the left side with the threshold as a
    parameter or None, the right side so)."""
    ops = SITES[site][2]
    left = vals[0]()
    res: Any = True
    for i, op in enumerate(ops):
        right = vals[i + 1]()
        res = _OPS[op](left, right)
        if op in _ORDER and not _REPLAY[0]:
            for link, ki, cur, lf, rf in deps:
                if link == i:
                    _record(site, ki, op, res, left, right, cur, lf, rf)
        if len(ops) > 1 and not res:
            return res
        left = right
    return res


def _record(site: int, ki: int, op: str, res: Any, left: Any, right: Any, cur: Callable[[], Any],
            lf: Callable[[float], Any] | None, rf: Callable[[float], Any] | None) -> None:
    tval: Any = None
    if ki < 0:                         # (a parameter: recorded when it carries a threshold)
        try:
            c0 = cur()
        except Exception:  # noqa: BLE001 - a developer tool: an odd value is skipped
            return
        if not isinstance(c0, (_TFloat, _TInt)):
            return
        ki, tval = c0.pm_key, c0.pm_value
    key = (PAGE[0], site, ki)
    st = STATS.get(key)
    if st is None:
        st = STATS[key] = [0, 0, -math.inf, math.inf, 0, 0, None, 0, {}]
        if (site, ki) not in MEASURES and (site, -1) in MEASURES:
            MEASURES[(site, ki)] = MEASURES[(site, -1)]
    st[0] += 1
    try:
        st[1] += bool(res)
        if (lf is None and rf is None) or (st[0] > _FULL and st[0] % _SAMPLE):
            return                     # (sides too costly to work out again; or sampled)
        weight = 1 if st[0] <= _FULL else _SAMPLE
        st[7] += 1
        c = cur()
        if isinstance(c, bool) or not isinstance(c, (int, float)) or c == 0:
            return
        if tval is None:
            tval = c
        st[6] = tval

        def g(x: float) -> float:
            return float((lf(x) if lf else left) - (rf(x) if rf else right))
        h = abs(c) * _EPS
        # (comparisons inside the sides, worked out again with the threshold
        # changed, are not recorded: their sum < _FEET_BARS_MIN of r["h"] >
        # _FEET_MIN_PT recorded _FEET_MIN_PT at 0.1001)
        _REPLAY[0] += 1
        try:
            g0, g1 = g(c), g(c + h)
            gm = g(c - h)
        finally:
            _REPLAY[0] -= 1
        slope = (g1 - g0) / h
        if not (math.isfinite(g0) and math.isfinite(slope)):
            return
        if slope == 0:
            st[5] += 1
            return
        f = (c - g0 / slope) / c
        if f <= 0:                     # (flips only past zero: no scaling reaches it)
            st[5] += 1
            return
        hist = st[8]
        k = max(-_BIN_MAX, min(_BIN_MAX, round(math.log2(f) * _BINS)))
        hist[k] = hist.get(k, 0) + weight
        o = bool(res)
        if isinstance(tval, int) and tval > 0 and KEYS[ki][0] in COUNTS:
            # a count moves in whole steps: the nearest counts on either
            # side that flip the decision (the comparison taken as linear
            # in the threshold, as for the factor)
            def flips(n: int) -> bool:
                return bool(_SIGN[op](g0 + slope * c * (n / tval - 1))) != o
            n0 = math.ceil(f * tval)
            up = next((n for n in range(max(tval + 1, n0 - 1), max(tval + 1, n0 - 1) + 3) if flips(n)), None)
            down = next((n for n in range(min(tval - 1, n0 + 1), max(-1, min(tval - 1, n0 + 1) - 3), -1)
                         if n >= 0 and flips(n)), None)
            if up is not None:
                st[3] = min(st[3], up / tval)
            if down is not None:
                st[2] = max(st[2], down / tval)
            if (up is not None and up / tval - 1 <= _NEAR) or (down is not None and 1 - down / tval <= _NEAR):
                st[4] += 1
            return
        if abs(f - 1) < _TIE:
            # on the boundary (quantised coordinates tie exactly): the side
            # on which it flips, from the outcome just below and just above
            if _SIGN[op](gm) != o:
                st[2] = max(st[2], 1.0)
            if _SIGN[op](g1) != o:
                st[3] = min(st[3], 1.0)
        elif f < 1:
            st[2] = max(st[2], f)
        else:
            st[3] = min(st[3], f)
        if abs(f - 1) <= _NEAR:
            st[4] += 1
    except Exception:  # noqa: BLE001 - (sides that are no numbers: tuples, None ...)
        return


COLUMNS = ["kind", "page", "threshold", "value", "site", "function", "measure", "op", "via", "evaluations", "true",
           "below", "above", "near", "free", "measured", "hist"]


def _dump(path: str) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, COLUMNS, restval="", lineterminator="\n")
        w.writeheader()
        for page, feats in sorted(FEATURES.items()):
            for k, v in feats.items():
                if v is not None and v != "":
                    w.writerow({"kind": "feature", "page": page, "threshold": k,
                                "value": f"{v:.6g}" if isinstance(v, float) else v})
        for (page, site, ki), st in sorted(STATS.items()):
            mod, line, ops, func = SITES[site]
            key, via = KEYS[ki]
            w.writerow({"kind": "margin", "page": page, "threshold": key, "value": "" if st[6] is None else st[6],
                        "site": f"{mod}:{line}", "function": func, "measure": MEASURES.get((site, ki), ""),
                        "op": " ".join(ops), "via": via, "evaluations": st[0], "true": st[1],
                        "below": "" if st[2] == -math.inf else f"{st[2]:.6g}",
                        "above": "" if st[3] == math.inf else f"{st[3]:.6g}", "near": st[4], "free": st[5],
                        "measured": st[7], "hist": ";".join(f"{k}:{n}" for k, n in sorted(st[8].items()))})


def _feature(name: str, value: Any) -> None:
    if value is not None and value != "":
        FEATURES.setdefault(PAGE[0], {})[name] = value


def attach() -> None:
    """Record each page's number and properties (after the pipeline is
    loaded)."""
    from .. import pipeline
    from ..read import interpreter
    from .scaled import drawn_values, positive_median, tick_value
    extract_page = getattr(pipeline, "extract_page")  # noqa: B009 - patched below, not exported

    def extract_page_recorded(pdf: Any, pno: int, *a: Any, **k: Any) -> Any:
        PAGE[0] = pno
        try:
            return extract_page(pdf, pno, *a, **k)
        finally:
            PAGE[0] = 0
    setattr(pipeline, "extract_page", extract_page_recorded)  # noqa: B010 - patching a name pipeline imports
    run_page = interpreter.Interpreter.run_page

    def run_page_recorded(self: Any, page: Any, ctm: Any = None) -> None:
        run_page(self, page, ctm)
        paths = self.paths[:20000]
        _feature("tool", next((p["draw"].tool for p in paths if p["draw"].tool), ""))
        for name, value in drawn_values(self.texts, paths).items():
            _feature(name, value)
    interpreter.Interpreter.run_page = run_page_recorded   # type: ignore[method-assign]
    graphs = getattr(pipeline, "find_page_graphs")  # noqa: B009 - patched below, not exported

    def graphs_recorded(*a: Any, **k: Any) -> Any:
        out = graphs(*a, **k)
        page = k.get("page")
        _feature("tick", tick_value(page))
        return out
    setattr(pipeline, "find_page_graphs", graphs_recorded)  # noqa: B010 - patching a name pipeline imports
    find = getattr(pipeline, "find_page_symbols")  # noqa: B009 - patched below, not exported

    def find_recorded(*a: Any, **k: Any) -> Any:
        symbols = find(*a, **k)
        _feature("marker", positive_median([s["size"] for s in symbols if s.get("size")
                                           and s.get("shape") not in _NOT_MARKERS]))
        return symbols
    setattr(pipeline, "find_page_symbols", find_recorded)  # noqa: B010 - patching a name pipeline imports


# -- which names the rewriting follows -----------------------------------------

def _linear(expr: ast.expr, names: Any) -> str | None:
    """The threshold an argument is proportional to: a threshold's name,
    or one times or divided by values using no threshold; None otherwise."""
    if isinstance(expr, ast.Name):
        return expr.id if expr.id in names else None
    if isinstance(expr, ast.BinOp) and isinstance(expr.op, (ast.Mult, ast.Div)):
        free_r = not any(isinstance(n, ast.Name) and n.id in names for n in ast.walk(expr.right))
        left = _linear(expr.left, names)
        if left and free_r:
            return left
        if isinstance(expr.op, ast.Mult):
            free_l = not any(isinstance(n, ast.Name) and n.id in names for n in ast.walk(expr.left))
            right = _linear(expr.right, names)
            if right and free_l:
                return right
    return None


class _Def:
    """A function of the package, for following thresholds passed to it."""
    __slots__ = ("compared", "method", "module", "name", "params")

    def __init__(self, module: str, name: str, params: list[str], method: bool, compared: set[str]) -> None:
        self.module, self.name, self.params, self.method, self.compared = module, name, params, method, compared

    def param(self, i: int | None, kw: str | None, attribute_call: bool) -> str | None:
        if kw is not None:
            return kw if kw in self.params else None
        assert i is not None
        params = self.params[1:] if self.method and (attribute_call or self.name == "__init__") else self.params
        return params[i] if i < len(params) else None


def _defs(tree: ast.Module, module: str) -> list[_Def]:
    """The module's functions and methods (a class: its __init__, under the
    class's name), with the parameters used in comparisons or assignments
    (a superset of those compared, directly or through a local)."""
    out = []

    def add(fn: Any, name: str, method: bool) -> None:
        a = fn.args
        params = [x.arg for x in a.posonlyargs + a.args + a.kwonlyargs]
        used = set()
        for n in ast.walk(fn):
            if isinstance(n, (ast.Compare, ast.Assign, ast.AugAssign, ast.AnnAssign, ast.Return)):
                for m in ast.walk(n):
                    if isinstance(m, ast.Name) and m.id in params:
                        used.add(m.id)
        static = any(isinstance(d, ast.Name) and d.id == "staticmethod" for d in fn.decorator_list)
        out.append(_Def(module, name, params, method and not static, used))

    def walk(body: list, in_class: bool) -> None:
        for n in body:
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                add(n, n.name, in_class)
                walk(n.body, False)
            elif isinstance(n, ast.ClassDef):
                for m in n.body:
                    if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)) and m.name == "__init__":
                        add(m, n.name, True)
                walk(n.body, True)
    walk(tree.body, False)
    return out


def _callee(call: ast.Call) -> tuple[str, bool]:
    f = call.func
    if isinstance(f, ast.Name):
        return f.id, False
    if isinstance(f, ast.Attribute):
        return f.attr, True
    return "", False


def _scan() -> tuple[dict[str, dict[str, str]], dict[str, dict[str, set[str]]]]:
    """({module: {name used there: threshold key}}: each module's own numeric
    constants, and those it imports by name from another module;
    {module: {function: parameters that may receive a threshold}})."""
    from .. import thresholds as th
    own: dict[str, set[str]] = {}
    for t in th.catalogue():
        own.setdefault(t["module"], set()).add(t["name"])
        if is_count(t["kind"], t["value"]):
            COUNTS.add("{}.{}".format(t["module"], t["name"]))
    thr: dict[str, dict[str, str]] = {}
    trees: dict[str, ast.Module] = {}
    for mod, path in th._modules():
        if mod in _SKIP_MODULES:
            continue
        m = {n: f"{mod}.{n}" for n in own.get(mod, ())}
        with open(path, encoding="utf-8") as fh:
            tree = trees[mod] = ast.parse(fh.read())
        pkg = mod if path.endswith("__init__.py") else mod.rpartition(".")[0]
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                if node.level:
                    base = pkg.split(".")
                    base = base[:len(base) - (node.level - 1)]
                    target = ".".join(base + ([node.module] if node.module else []))
                else:
                    target = node.module or ""
                for a in node.names:
                    if a.name in own.get(target, ()):
                        m[a.asname or a.name] = f"{target}.{a.name}"
        thr[mod] = m
    by_name: dict[str, list[_Def]] = {}
    for mod, tree in trees.items():
        for d in _defs(tree, mod):
            by_name.setdefault(d.name, []).append(d)
    carriers: dict[str, dict[str, set[str]]] = {}

    def mark(d: _Def, p: str | None) -> bool:
        if p is None or p not in d.compared:
            return False
        s = carriers.setdefault(d.module, {}).setdefault(d.name, set())
        if p in s:
            return False
        s.add(p)
        return True
    for _round in range(_CARRY_ROUNDS):
        changed = False
        for mod, tree in trees.items():
            names = thr[mod]
            for fn in ast.walk(tree):
                if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Module)):
                    continue
                here = set()             # (parameters of this function already carrying one)
                if not isinstance(fn, ast.Module):
                    for d in by_name.get(fn.name, ()):
                        if d.module == mod:
                            here |= carriers.get(mod, {}).get(d.name, set())
                    # (defaults: a parameter defaulting to a threshold)
                    fa = fn.args
                    pos = fa.posonlyargs + fa.args
                    for arg, dflt in list(zip(pos[len(pos) - len(fa.defaults):], fa.defaults)) + \
                            [(x, y) for x, y in zip(fa.kwonlyargs, fa.kw_defaults) if y is not None]:
                        if _linear(dflt, names):
                            for d in by_name.get(fn.name, ()):
                                if d.module == mod:
                                    changed |= mark(d, arg.arg)
                for call in ast.walk(fn):
                    if not isinstance(call, ast.Call):
                        continue
                    name, attr = _callee(call)
                    if name not in by_name:
                        continue
                    for i, x in enumerate(call.args):
                        if _linear(x, names) or (isinstance(x, ast.Name) and x.id in here):
                            for d in by_name[name]:
                                changed |= mark(d, d.param(i, None, attr))
                    for kw in call.keywords:
                        if kw.arg and (_linear(kw.value, names) or
                                       (isinstance(kw.value, ast.Name) and kw.value.id in here)):
                            for d in by_name[name]:
                                changed |= mark(d, d.param(None, kw.arg, attr))
        if not changed:
            break
    _CARRIER_NAMES.clear()
    for funcs in carriers.values():
        _CARRIER_NAMES.update(funcs)
    return thr, carriers


_CARRIER_NAMES: set[str] = set()     # functions with a parameter that may receive a threshold


def _key(key: str, via: str) -> int:
    k = (key, via)
    if k not in _KEY_INDEX:
        _KEY_INDEX[k] = len(KEYS)
        KEYS.append(k)
    return _KEY_INDEX[k]


# -- rewriting the modules ----------------------------------------------------

def _lambda(body: ast.expr, *params: str) -> ast.Lambda:
    return ast.Lambda(args=ast.arguments(posonlyargs=[], args=[ast.arg(arg=p) for p in params], kwonlyargs=[],
                                         kw_defaults=[], defaults=[]), body=body)


class _Rewriter(ast.NodeTransformer):
    def __init__(self, module: str, thr: dict[str, str], carriers: dict[str, set[str]]) -> None:
        self.module = module
        self.thr = thr
        self.carriers = carriers
        self.derived: list[dict[str, ast.expr]] = [{}]
        self.dyn: list[set[str]] = [set()]       # parameters that may carry a threshold, per function
        self.funcs: list[str] = []

    def _named(self, n: str) -> bool:
        return n in self.thr or n in self.dyn[-1]

    # local variables worked out from thresholds, per function
    def _uses(self, node: ast.AST, derived: dict[str, ast.expr], depth: int = 0) -> set[str]:
        out: set[str] = set()
        for n in ast.walk(node):
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load):
                if self._named(n.id):
                    out.add(n.id)
                elif n.id in derived and depth < _DERIVED_DEPTH:
                    out |= self._uses(derived[n.id], derived, depth + 1)
        return out

    def _tagged(self, expr: ast.expr) -> ast.expr:
        """A call's argument (or a default) proportional to a threshold,
        wrapped so that the value carries the threshold's name."""
        name = _linear(expr, self.thr)
        if name is None or name in self.dyn[-1]:
            return expr
        ki = _key(self.thr[name], "argument")
        return ast.copy_location(ast.Call(func=ast.Name(id="_pm_tag", ctx=ast.Load()),
                                          args=[expr, ast.Constant(value=ki), ast.Name(id=name, ctx=ast.Load())],
                                          keywords=[]), expr)

    def visit_FunctionDef(self, node: Any) -> Any:
        outer = self.derived[-1]
        stores: dict[str, int] = {}
        params: set[str] = set()
        for n in ast.walk(node):
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
                stores[n.id] = stores.get(n.id, 0) + 1
            elif isinstance(n, ast.arg):
                stores[n.arg] = stores.get(n.arg, 0) + 2      # (a parameter: never derived)
        a = node.args
        for x in a.posonlyargs + a.args + a.kwonlyargs:
            params.add(x.arg)
        # (parameters of this function that may receive a threshold; inner
        # functions keep those they do not bind again)
        dyn = {p for p in self.dyn[-1] if p not in stores} | (self.carriers.get(node.name, set()) & params)
        if node.name in self.carriers:
            pos = a.posonlyargs + a.args
            a.defaults = [self._tagged(d) if x.arg in dyn else d
                          for x, d in zip(pos[len(pos) - len(a.defaults):], a.defaults)]
            a.kw_defaults = [self._tagged(d) if d is not None and x.arg in dyn else d
                             for x, d in zip(a.kwonlyargs, a.kw_defaults)]
        d = {k: v for k, v in outer.items() if k not in stores}
        self.dyn.append(dyn)
        changed = True
        while changed:
            changed = False
            for n in ast.walk(node):
                if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
                    name = n.targets[0].id
                    if name not in d and not self._named(name) and stores.get(name) == 1 and \
                            not any(isinstance(x, (ast.Yield, ast.YieldFrom, ast.Await, ast.NamedExpr, ast.Lambda))
                                    for x in ast.walk(n.value)) and self._uses(n.value, d):
                        d[name] = n.value
                        changed = True
        self.derived.append(d)
        self.funcs.append(node.name)
        self.generic_visit(node)
        self.funcs.pop()
        self.derived.pop()
        self.dyn.pop()
        return node

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_ClassDef(self, node: ast.ClassDef) -> Any:
        self.funcs.append(node.name)
        self.generic_visit(node)
        self.funcs.pop()
        return node

    def visit_Call(self, node: ast.Call) -> Any:
        self.generic_visit(node)
        name, _attr = _callee(node)
        if name in _CARRIER_NAMES:
            node.args = [x if isinstance(x, ast.Starred) else self._tagged(x) for x in node.args]
            for kw in node.keywords:
                if kw.arg:
                    kw.value = self._tagged(kw.value)
        return node

    def _subst(self, expr: ast.expr, name: str, derived: dict[str, ast.expr], depth: int = 0) -> ast.expr:
        """A copy of expr with threshold `name` replaced by the parameter
        _pm_c, and the local variables worked out from it by their
        expressions (so changed)."""
        rw = self

        class Sub(ast.NodeTransformer):
            def visit_Name(self, n: ast.Name) -> Any:
                if not isinstance(n.ctx, ast.Load):
                    return n
                if n.id == name:
                    return ast.copy_location(ast.Name(id="_pm_c", ctx=ast.Load()), n)
                if n.id in derived and depth < _DERIVED_DEPTH and name in rw._uses(derived[n.id], derived):
                    return rw._subst(derived[n.id], name, derived, depth + 1)
                return n
        import copy
        out: ast.expr = Sub().visit(copy.deepcopy(expr))
        return out

    def _cheap(self, expr: ast.expr, derived: dict[str, ast.expr], depth: int = 0) -> bool:
        """Can expr be worked out again at little cost: arithmetic, names,
        subscripts, attributes and calls of a few built-ins - no other calls,
        no comprehensions (a local variable worked out by one, recomputed
        three times a comparison, made RAPL_in_Action_Experiences-023 take
        over 600 s, not 8)."""
        for n in ast.walk(expr):
            if isinstance(n, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp, ast.Lambda)):
                return False
            if isinstance(n, ast.Call):
                f = n.func
                fname = f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else ""
                if fname not in _CHEAP_CALLS:
                    return False
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id in derived and \
                    depth < _DERIVED_DEPTH and not self._cheap(derived[n.id], derived, depth + 1):
                return False
        return True

    def visit_Compare(self, node: ast.Compare) -> Any:
        self.generic_visit(node)
        ops = [_OP_NAMES.get(type(o)) for o in node.ops]
        if None in ops or not any(o in _ORDER for o in ops):
            return node
        operands = [node.left] + list(node.comparators)
        if any(isinstance(x, (ast.Yield, ast.YieldFrom, ast.Await, ast.NamedExpr, ast.Starred))
               for o in operands for x in ast.walk(o)):
            return node
        derived = self.derived[-1]
        uses = [self._uses(o, derived) for o in operands]
        direct = [{n.id for n in ast.walk(o) if isinstance(n, ast.Name) and self._named(n.id)} for o in operands]
        deps: list[ast.expr] = []
        site = len(SITES)
        func = ".".join(self.funcs)
        for i, op in enumerate(ops):
            if op not in _ORDER:
                continue
            for name in sorted(uses[i] | uses[i + 1]):
                dynamic = name in self.dyn[-1]
                if dynamic:
                    ki = -1
                else:
                    via = "direct" if name in direct[i] | direct[i + 1] else "derived"
                    ki = _key(self.thr[name], via)
                # (what the threshold is compared with: the other side, when only one uses it)
                if (name in uses[i]) != (name in uses[i + 1]):
                    other = operands[i + 1] if name in uses[i] else operands[i]
                    try:
                        MEASURES[(site, ki)] = f"{func}|{ast.unparse(other)}"
                    except Exception:  # noqa: BLE001, S110 - a developer tool: an odd value is skipped
                        pass
                side: list[ast.expr] = []
                measurable = all(self._cheap(operands[j], derived) for j in (i, i + 1) if name in uses[j])
                for j in (i, i + 1):
                    if name in uses[j] and measurable:
                        side.append(_lambda(self._subst(operands[j], name, derived), "_pm_c"))
                    else:
                        side.append(ast.Constant(value=None))
                cur = _lambda(ast.Name(id=name, ctx=ast.Load()))
                head: list[ast.expr] = [ast.Constant(value=i), ast.Constant(value=ki), cur]
                deps.append(ast.Tuple(elts=head + side, ctx=ast.Load()))
        if not deps:
            return node
        SITES.append((self.module, node.lineno, tuple(ops), func))   # type: ignore[arg-type]
        if len(ops) == 1:
            call1 = ast.Call(func=ast.Name(id="_pm_cmp1", ctx=ast.Load()),
                             args=[ast.Constant(value=site), operands[0], operands[1],
                                   ast.Tuple(elts=deps, ctx=ast.Load())], keywords=[])
            return ast.copy_location(call1, node)
        vals = ast.Tuple(elts=[_lambda(o) for o in operands], ctx=ast.Load())
        call = ast.Call(func=ast.Name(id="_pm_cmp", ctx=ast.Load()),
                        args=[ast.Constant(value=site), vals, ast.Tuple(elts=deps, ctx=ast.Load())], keywords=[])
        return ast.copy_location(call, node)


class _Loader(importlib.abc.SourceLoader):
    def __init__(self, fullname: str, path: str, thr: dict[str, str], carriers: dict[str, set[str]]) -> None:
        self.fullname, self.path, self.thr, self.carriers = fullname, path, thr, carriers

    def get_filename(self, fullname: str) -> str:
        return self.path

    def get_data(self, path: str) -> bytes:
        with open(path, "rb") as f:
            return f.read()

    def source_to_code(self, data: Any, path: Any, *, _optimize: int = -1) -> Any:  # type: ignore[override]
        tree = ast.parse(data, filename=path)
        tree = _Rewriter(self.fullname, self.thr, self.carriers).visit(tree)
        # (the recorder imported after any "from __future__" line)
        k = 0
        while k < len(tree.body) and (isinstance(tree.body[k], ast.ImportFrom) and tree.body[k].module == "__future__"
                                      or k == 0 and isinstance(tree.body[0], ast.Expr)
                                      and isinstance(getattr(tree.body[0], "value", None), ast.Constant)):
            k += 1
        tree.body.insert(k, ast.ImportFrom(module="pdfpoints.devtools.margins", names=[
            ast.alias(name="_cmp", asname="_pm_cmp"), ast.alias(name="_cmp1", asname="_pm_cmp1"),
            ast.alias(name="_tag", asname="_pm_tag")], level=0))
        ast.fix_missing_locations(tree)
        return compile(tree, path, "exec", dont_inherit=True)

    def get_code(self, fullname: str) -> Any:        # (no .pyc: always rewritten)
        return self.source_to_code(self.get_data(self.path), self.path)


class _Finder(importlib.abc.MetaPathFinder):
    def __init__(self, thr: dict[str, dict[str, str]], carriers: dict[str, dict[str, set[str]]]) -> None:
        self.thr = thr
        self.carriers = carriers

    def find_spec(self, fullname: str, path: Any, target: Any = None) -> Any:
        if not fullname.startswith("pdfpoints.") or fullname in _SKIP_MODULES or fullname not in self.thr:
            return None
        spec = importlib.machinery.PathFinder.find_spec(fullname, path)
        if spec is None or not spec.origin or not spec.origin.endswith(".py"):
            return None
        loader = _Loader(fullname, spec.origin, self.thr[fullname], self.carriers.get(fullname, {}))
        return importlib.util.spec_from_file_location(fullname, spec.origin, loader=loader,
                                                      submodule_search_locations=spec.submodule_search_locations)


def install(path: str) -> None:
    """Rewrite the package's modules loaded from now on, and write FILE at exit."""
    os.environ.pop("PDFPOINTS_PAGE_CACHE", None)
    thr, carriers = _scan()
    sys.meta_path.insert(0, _Finder(thr, carriers))
    atexit.register(_dump, path)


def main(argv: list[str] | None = None) -> int:
    """python3 -m pdfpoints.devtools.margins: the summary (margins_report.py)."""
    from . import margins_report
    return margins_report.main(argv)


if __name__ == "__main__":
    sys.exit(main())
