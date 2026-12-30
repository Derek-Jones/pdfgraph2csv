"""The record checks of PDFPOINTS_CHECK_MODEL (the package docstring):
the keys each kind of record may hold, read from the declarations of
the modules below it, and the tests of their values.
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterable, Mapping
from typing import (
    Any,
    Callable,
    get_args,
)

from .axes import AnyAxis, Axis, FuncMap, LinearMap, LogMap, NominalMap, PiecewiseMap
from .basic import CHECKING, QUARTERS, SHAPES, DrawStyle, Orient, Side
from .drawing import Drawn, Path, Poly, Segs, Subpath
from .graphs import GRAPH_RECORDS, GraphGeometry, GraphOut, LegendParts, RectPart
from .labels import Blob, LabelRecord, NameTicks, ScaleTicks, Text
from .marks import VARIANTS, Symbol

_DECLARED: dict[str, set[str]] = {"path": set(Path.__slots__), "subpath": set(Subpath.__slots__),
             "text": set(Text.__annotations__), "symbol": {k for v in VARIANTS for k in v.__annotations__},
             "axis": set(AnyAxis.__annotations__),
             **{k: set(t.__annotations__) for k, t in GRAPH_RECORDS.items()}}



def _required(record_type: type) -> set[str]:
    """The keys of a record type marked "Required[...]" (the annotations are
    strings, kept unevaluated, so this reads their text)."""
    return {k for k, a in record_type.__annotations__.items() if "Required[" in str(a)}


_REQUIRED: dict[str, set[str]] = {"path": {"idx", "subpaths", "fill", "stroke", "fill_rgb", "stroke_rgb", "draw"}, "subpath": {"start", "segs", "closed"}, "text": {"text", "idx", "p0", "p1", "size"},
             "symbol": {"shape", "cx", "cy", "size", "idx"}, "axis": _required(AnyAxis),
             **{k: _required(t) for k, t in GRAPH_RECORDS.items()}}


_KINDS = {"path": Path, "subpath": Subpath, "text": Text, "symbol": Symbol, "axis": AnyAxis, **GRAPH_RECORDS}
_SAMPLE = 32            # a long list: 32 of its items checked, spread through it


def _tokens(text: str) -> list[str]:
    return re.findall(r"[A-Za-z_][\w.]*|\.\.\.|[\[\],|]", text)


def _value_check(text: str) -> Callable[[Any], bool]:
    """A test of a value against a declared type, from its annotation text
    ("Required[Box]", "RGB | None", "list[Point]", "dict[str, Any]", ...).
    Numbers: an int is a float (as for type checkers); a bool is neither."""
    toks = _tokens(text)
    pos = 0

    def take(t: str | None = None) -> str:
        nonlocal pos
        tok = toks[pos]
        if t is not None and tok != t:
            raise ValueError(f"model/checks.py: cannot read the type {text!r}")
        pos += 1
        return tok

    def union() -> Callable[[Any], bool]:
        alts = [single()]
        while pos < len(toks) and toks[pos] == "|":
            take("|")
            alts.append(single())
        return alts[0] if len(alts) == 1 else (lambda v: any(a(v) for a in alts))

    def single() -> Callable[[Any], bool]:
        name = take()
        args: list[Callable[[Any], bool] | None] = []
        if pos < len(toks) and toks[pos] == "[":
            take("[")
            while True:
                if toks[pos] == "...":
                    take("...")
                    args.append(None)          # (tuple[X, ...]: any length)
                else:
                    args.append(union())
                if toks[pos] == ",":
                    take(",")
                    continue
                take("]")
                break
        return _named_check(name, args, text)

    check = union()
    if pos != len(toks):
        raise ValueError(f"model/checks.py: cannot read the type {text!r}")
    return check


def _items(seq: Any) -> Any:
    """The items of a list or set to check (a sample of a long one)."""
    if isinstance(seq, (set, frozenset)):
        seq = list(seq)
    n = len(seq)
    return seq if n <= _SAMPLE else [seq[k * (n - 1) // (_SAMPLE - 1)] for k in range(_SAMPLE)]


def _between(lo: float, hi: float = math.inf, *, above: bool = False, whole: bool = False) -> Callable[[Any], bool]:
    """A test for a number from `lo` (or over it, `above`) to `hi`, so not
    for one that is no number (NaN)."""
    kinds = int if whole else (int, float)
    return lambda v: isinstance(v, kinds) and not isinstance(v, bool) and (lo < v if above else lo <= v) and v <= hi


# The facts of basic.py told by name: ranges of numbers, sets of words
_NAMED_FACTS: dict[str, Callable[[Any], bool]] = {
    "Size": _between(0.0, above=True), "Extent": _between(0.0), "Share": _between(0.0, 1.0),
    "Count": _between(0, whole=True), "DrawStep": _between(-1, whole=True),
    "Orient": lambda v: v in get_args(Orient), "Turn": lambda v: v in QUARTERS, "Side": lambda v: v in get_args(Side), "Shape": lambda v: v in SHAPES}


# Names for types made of others (model/labels.py, model/graphs.py)
_ALIASES = {"NumberLabel": "tuple[tuple[float, float], Label]", "NameLabel": "tuple[tuple[float, str], Label]",
            "Labelled": "NumberLabel | NameLabel", "TimelineEvent": "tuple[float, float, float, str, int, RGB | None]"}

# The kinds of an axis's map that each name for its type allows
_MAPS = {"LinearMap": ("linear",), "LogMap": ("log",), "NominalMap": ("nominal",), "PiecewiseMap": ("piecewise",), "FuncMap": ("func",),
         "ScaleMap": ("linear", "log", "piecewise", "func"), "AxisMap": ("linear", "log", "nominal", "piecewise", "func")}
_MAP_TYPES: dict[str, type] = {"linear": LinearMap, "log": LogMap, "nominal": NominalMap, "piecewise": PiecewiseMap, "func": FuncMap}
_MAP_CHECKS: dict[str, dict[str, Callable[[Any], bool]]] = {}


def _is_map(v: Mapping[str, Any]) -> bool:
    """Has an axis's map the keys its kind must have (a piecewise one its
    pieces, a function's its parameters), each of its declared type?"""
    kind = v["kind"]
    got = _MAP_CHECKS.get(kind)
    if got is None:
        got = _MAP_CHECKS[kind] = {k: _value_check(getattr(a, "__forward_arg__", None) or str(a))
                                   for k, a in _MAP_TYPES[kind].__annotations__.items() if k != "kind"}
    return _required(_MAP_TYPES[kind]) <= set(v) and all(k == "kind" or k in got and got[k](x) for k, x in v.items())


def _is_box(v: Any) -> bool:
    """A box: its left side left of its right, its foot under its top."""
    return isinstance(v, tuple) and len(v) == 4 and all(isinstance(x, (int, float)) for x in v) and v[0] <= v[2] and v[1] <= v[3]


def _is_rgb(v: Any) -> bool:
    """A colour: three channels, each from 0 to 1."""
    return isinstance(v, tuple) and len(v) == 3 and all(isinstance(x, (int, float)) and 0.0 <= x <= 1.0 for x in v)


def _named_check(name: str, args: list[Callable[[Any], bool] | None], text: str) -> Callable[[Any], bool]:
    def num(v: Any) -> bool:
        return isinstance(v, (int, float)) and not isinstance(v, bool)
    if name in ("Required", "Final"):
        a = args[0]
        assert a is not None
        return a
    if name in _NAMED_FACTS:
        return _NAMED_FACTS[name]
    if name in _ALIASES:
        return _value_check(_ALIASES[name])
    if name == "Box":
        return _is_box
    if name == "RGB":
        return _is_rgb
    if name in ("Point", "Clip", "Matrix"):
        n = {"Point": 2, "Clip": 4, "Matrix": 6}[name]
        return lambda v: isinstance(v, tuple) and len(v) == n and all(num(x) for x in v)
    simple: dict[str, Callable[[Any], bool]] = {
        "Any": lambda v: True, "None": lambda v: v is None, "float": num,
        "int": lambda v: isinstance(v, int) and not isinstance(v, bool), "bool": lambda v: isinstance(v, bool),
        "str": lambda v: isinstance(v, str), "bytes": lambda v: isinstance(v, bytes)}
    if name in simple and not args:
        return simple[name]
    if name == "tuple":
        if not args:
            return lambda v: isinstance(v, tuple)
        if len(args) == 2 and args[1] is None:
            first = args[0]
            assert first is not None
            item: Callable[[Any], bool] = first
            return lambda v: isinstance(v, tuple) and all(item(x) for x in v)
        parts: list[Callable[[Any], bool]] = [a for a in args if a is not None]
        return lambda v: isinstance(v, tuple) and len(v) == len(parts) and all(a(x) for a, x in zip(parts, v))
    if name in ("list", "set", "frozenset"):
        kinds: tuple[type, ...] = (list,) if name == "list" else (set, frozenset)
        if not args:
            return lambda v: isinstance(v, kinds)
        elem = args[0]
        assert elem is not None
        member: Callable[[Any], bool] = elem
        return lambda v: isinstance(v, kinds) and all(member(x) for x in _items(v))
    if name == "dict":
        if not args:
            return lambda v: isinstance(v, dict)
        kc, vc = args[0], args[1]
        assert kc is not None and vc is not None
        return lambda v: isinstance(v, dict) and all(kc(k) and vc(x) for k, x in _items(list(v.items())))
    if name == "DrawStyle":
        return lambda v: isinstance(v, DrawStyle)
    if name == "Ticks":
        return lambda v: (isinstance(v, ScaleTicks) and all(num(x) for _, x in _items(v))) or \
            (isinstance(v, NameTicks) and all(isinstance(x, str) for _, x in _items(v)))
    if name in ("Seg", "LineSeg", "CurveSeg"):
        pt = _named_check("Point", [], text)
        line = name != "CurveSeg"
        curve = name != "LineSeg"
        return lambda v: isinstance(v, tuple) and (
            (line and len(v) == 2 and v[0] == "l" and pt(v[1])) or
            (curve and len(v) == 4 and v[0] == "c" and all(pt(q) for q in v[1:])))
    if name in _MAPS:
        return lambda v: isinstance(v, dict) and v.get("kind") in _MAPS[name] and _is_map(v)
    if name == "Segs":
        return lambda v: isinstance(v, Segs)
    if name == "Poly":
        return lambda v: isinstance(v, Poly)
    if name == "Drawn":
        return lambda v: isinstance(v, Drawn)
    if name in ("Profile", "PDFStream"):
        # (classes of layers above, or of pdfminer: told by class name)
        return lambda v: type(v).__name__ == name
    if name == "Subpath":
        return lambda v: isinstance(v, Subpath)
    if name == "Path":
        return lambda v: isinstance(v, Path)
    if name == "Text":
        return lambda v: isinstance(v, Text)
    if name == "Blob":
        return lambda v: isinstance(v, Blob)
    if name == "Label":
        return lambda v: isinstance(v, (Text, Blob))
    if name == "Symbol":
        return lambda v: isinstance(v, Symbol)
    if name == "RectPart":
        return lambda v: isinstance(v, RectPart)
    if name == "LegendParts":
        return lambda v: isinstance(v, LegendParts)
    if name in ("Axis", "AnyAxis", "ScaleAxis", "CategoryAxis", "GraphGeometry", "GraphText", "GraphOut", "TickGroup", "TwinInfo", "FacetInfo",
                "LinePiece", "LineSeries", "ColourStrip", "ColourBar", "BareAxis", "ProducerNote"):
        return lambda v: isinstance(v, dict)   # (checked as records of their own)
    raise ValueError(f"model/checks.py: cannot check the type {name!r} in {text!r}")


_VALUE_CHECKS: dict[str, dict[str, tuple[Callable[[Any], bool], str]]] = {}


def _annotations(kind: str) -> dict[str, Any]:
    """field -> declared type of a kind of record (a mark's variants' too)."""
    if kind == "symbol":
        return {k: a for v in VARIANTS for k, a in v.__annotations__.items()}
    return dict(_KINDS[kind].__annotations__)


def value_checks(kind: str) -> dict[str, tuple[Callable[[Any], bool], str]]:
    """key -> (test, declared type) for a kind of record, made once."""
    got = _VALUE_CHECKS.get(kind)
    if got is None:
        got = {}
        for key, ann in _annotations(kind).items():
            text = ann if isinstance(ann, str) else getattr(ann, "__forward_arg__", str(ann))
            if text.startswith(("ClassVar[", "typing.ClassVar[")):
                continue                # (a class's own constant, not a field of the record)
            got[key] = (_value_check(text), text)
        _VALUE_CHECKS[kind] = got
    return got


def _short(v: Any) -> str:
    r = repr(v)
    return "{} {}".format(type(v).__name__, r if len(r) <= 60 else r[:57] + "...")


def _finite(*vs: float) -> bool:
    return all(math.isfinite(v) for v in vs)


def _sloped(r: Mapping[str, Any]) -> bool:
    """An axis's scale is no level line (a category axis's is: a = 0)."""
    m = r["map"]
    return m is None or m["kind"] == "nominal" or m["a"] != 0


def _cuts_in_order(r: Mapping[str, Any]) -> bool:
    m = r["map"]
    return m is None or m["kind"] != "piecewise" or all(p[0] < q[0] for p, q in zip(m["pieces"], m["pieces"][1:]))


# What the fields of a record say together: (the fact, its test)
_FACTS: dict[str, list[tuple[str, Callable[[Mapping[str, Any]], bool]]]] = {
    "axis": [("lo is at most hi", lambda r: r["lo"] <= r["hi"]),
             ("its places are finite numbers", lambda r:
              _finite(r["lo"], r["hi"], r["pos"], *r.get("tick_pos", ()))),
             ("its ticks are in order", lambda r:
              all(p <= q for p, q in zip(r.get("tick_pos", ()), r.get("tick_pos", ())[1:]))),
             ("its scale is not level", _sloped),
             ("a broken axis's cuts are in order", _cuts_in_order),
             ("its ticks' values and its map agree in kind", lambda r:
              not r["ticks"] or isinstance(r["ticks"], NameTicks) == (r["map"]["kind"] == "nominal"))]}


def check_records(kind: str, records: Iterable[Mapping[str, Any]], where: str) -> None:
    """With PDFPOINTS_CHECK_MODEL set: raise on a key of a `kind` record
    ("path", "text", "symbol", ...) that is not declared in its module, on a
    Required one that is missing (KeyError), on a value that is not of the
    type declared for its key or out of its range (TypeError), or on a
    record whose fields contradict each other (ValueError: _FACTS)."""
    if not CHECKING:
        return
    known, core = _DECLARED[kind], _REQUIRED[kind]
    checks = value_checks(kind)
    for r in records:
        extra = set(r) - known
        if extra:
            raise KeyError(f"{where}: {kind} record with undeclared keys {sorted(extra)}")
        missing = core - set(r)
        if missing:
            raise KeyError(f"{where}: {kind} record without its keys {sorted(missing)}")
        for key, v in r.items():
            test, declared = checks[key]
            if not test(v):
                raise TypeError(f"{where}: {kind} record key {key!r} holds {_short(v)}; declared {declared}")
        for fact, holds in _FACTS.get(kind, ()):
            if not holds(r):
                raise ValueError(f"{where}: {kind} record breaks a fact ({fact}): {_short(dict(r))}")


def check_step(where: str, *, paths: Iterable[Path] | None = None, texts: Iterable[Text | Mapping[str, Any]] | None = None,
               symbols: Iterable[Symbol] | None = None, axes: Iterable[Axis] | None = None,
               graphs: Iterable[GraphGeometry] | None = None, described: Iterable[GraphOut] | None = None) -> None:
    """With PDFPOINTS_CHECK_MODEL set: check the records a step leaves
    (check_records), naming the step in the message: "chart step
    bar_chart: symbol record ...".  The subpaths of the paths and the axes
    of the graphs are checked with them."""
    if not CHECKING:
        return
    if paths is not None:
        paths = list(paths)
        check_records("path", [p.record() for p in paths], where)
        check_records("subpath", (sp.record() for p in paths for sp in p.subpaths), where)
    if texts is not None:
        check_records("text", [t.record() if isinstance(t, LabelRecord) else t for t in texts], where)
    if symbols is not None:
        check_records("symbol", (s.record() for s in symbols), where)
    if axes is not None:
        check_records("axis", axes, where)
    if graphs is not None:
        graphs = list(graphs)
        check_records("graph", graphs, where)
        check_records("axis", (g[k] for g in graphs for k in ("x", "y", "x2", "y2", "y3") if k in g), where)
    if described is not None:
        out = list(described)
        check_records("graph out", out, where)
        check_records("axis", (g[k] for g in out for k in ("x", "y", "x2", "y2", "y3") if k in g), where)
