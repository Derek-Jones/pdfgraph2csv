"""How often each rule matches, and what is read without it: a developer
tool, set on by environment variables.

  PDFPOINTS_RULE_MATCHES=FILE  as each page ends, a line is added to FILE
                               for each rule that ran on it: "page<TAB>rule
                               <TAB>calls<TAB>matches<TAB>lines reached<TAB>
                               lines", and one for the page itself, its rule
                               "-"; page 0 is what is done before any page.
                               The output is not changed
  PDFPOINTS_RULE_LINES=1       with it, how much of each rule was run (its
                               lines reached; else 0): how near a page came
                               to a match (slower; pdf-stress/match_rules.sh)
  PDFPOINTS_RULES_OFF=RULES    the rules named (commas; "path:function" as
                               in rules.tsv, or the function's name) find
                               nothing: does the output need them?

The rules are the functions listed in rules.tsv: group (the section of
claude/rule-candidates-2026-12-26.md), rule, and what it gives when it
finds nothing.  $PDFPOINTS_RULE_LIST names another file of that form.

A call matches when the rule returned something else than nothing, or, for
a rule that returns None or the list it was given (FIRST), changed that
list or the axes, graphs, symbols, names or paths of what it was given.  A match is not a need: another rule may give the same.

The modules are rewritten as they load, each rule given a wrapper; a run
without these variables loads none of this.  tests/rule_counts.sh runs it
over many PDFs.
"""

from __future__ import annotations

import ast
import dis
import functools
import importlib.abc
import importlib.machinery
import importlib.util
import os
import sys
from collections.abc import Iterator
from types import CodeType, FrameType
from typing import Any, Callable

MATCHES_ENV, LINES_ENV, OFF_ENV, LIST_ENV = \
    "PDFPOINTS_RULE_MATCHES", "PDFPOINTS_RULE_LINES", "PDFPOINTS_RULES_OFF", "PDFPOINTS_RULE_LIST"
_HERE = os.path.dirname(os.path.abspath(__file__))
_BASE = os.path.dirname(os.path.dirname(_HERE))
FIRST = "FIRST"
# what a rule that returns None works on: these fields of its arguments
_FIELDS = ("axes", "graphs", "symbols", "legend", "line_names", "words", "paths", "texts", "cmap",
           "_keys")       # (_keys: a Legend's)
_PAGE = [0]                                    # the page being read (0: none)
_COUNTS: dict[str, list[int]] = {}             # rule -> [calls, matches], on this page
_REACHED: dict[CodeType, set[int]] = {}        # a rule's code -> its lines run on this page
_CODES: dict[str, CodeType] = {}


def rules() -> dict[str, tuple[str, str]]:
    """{rule: (group, what it gives when it finds nothing)}."""
    with open(os.environ.get(LIST_ENV) or os.path.join(_HERE, "rules.tsv"), encoding="utf-8") as f:
        rows = [ln.rstrip("\n").split("\t") for ln in f if ln.strip() and not ln.startswith("#")]
    return {r[1]: (r[0], r[2]) for r in rows}


def _named_off(known: dict[str, tuple[str, str]]) -> set[str]:
    out = set()
    for name in filter(None, (n.strip() for n in os.environ.get(OFF_ENV, "").split(","))):
        got = {r for r in known if name in (r, r.partition(":")[2])}
        if not got:
            raise SystemExit(f"{OFF_ENV}: no rule {name} in the list of rules")
        out |= got
    return out


def _item(v: Any) -> Any:
    """What a rule may change in one item of a list, and the item."""
    if isinstance(v, dict):
        return v, dict(v)
    if isinstance(v, tuple) and hasattr(v, "_fields"):     # (a Decision: the graphs it holds)
        return v, [dict(x) if isinstance(x, dict) else x for x in v]
    if hasattr(v, "series_name"):              # (a Symbol: every field)
        return v, {k: getattr(v, k, None) for c in type(v).__mro__ for k in getattr(c, "__slots__", ())}
    return v, None


def state(v: Any, depth: int = 2) -> Any:
    """`v` as it is now, to be compared later (same): lists item by item;
    of an object of the package the _FIELDS it has, and those of its `it`
    (the interpreter: the paths and texts drawn)."""
    if isinstance(v, (list, tuple)):
        return [_item(x) for x in v]
    if isinstance(v, dict):
        return [(k, _item(x)) for k, x in v.items()]
    if not depth or type(v).__name__ == "Page" or isinstance(v, (str, int, float, set, frozenset, type(None))):
        return v
    got = [(f, state(x, depth - 1)) for f in _FIELDS if (x := getattr(v, f, None)) is not None and not callable(x)]
    if hasattr(v, "it"):
        got.append(("it", state(v.it, depth - 1)))
    return got or v


def same(a: Any, b: Any) -> bool:
    """Are two states alike: the same items (not equal ones), in order?"""
    if a is b:
        return True
    if type(a) is not type(b):
        return False
    if isinstance(a, (list, tuple)):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(same(x, b[k]) for k, x in a.items())
    return isinstance(a, (str, int, float)) and a == b


def _traced(frame: FrameType, event: str, arg: Any) -> Any:
    reached = _REACHED.get(frame.f_code)
    if reached is None:
        return None

    def line(frame: FrameType, event: str, arg: Any) -> Any:
        if event == "line":
            reached.add(frame.f_lineno)
        return line
    return line


def watch(rule: str, nothing: str, in_place: bool, off: bool) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """The wrapper of a rule's function."""
    empty = None if nothing == FIRST else eval(nothing, {"__builtins__": {"set": set, "iter": iter}})
    lines = bool(os.environ.get(LINES_ENV))

    def wrap(f: Callable[..., Any]) -> Callable[..., Any]:
        _CODES[rule] = f.__code__
        if lines:
            _REACHED[f.__code__] = set()

        def items(count: list[int], it: Iterator[Any]) -> Iterator[Any]:
            any_yet = False
            for x in it:
                count[1] += not any_yet
                any_yet = True
                yield x

        def call(*a: Any, **k: Any) -> Any:
            if off:
                if nothing == FIRST:
                    return a[0] if a else next(iter(k.values()))
                return eval(nothing, {"__builtins__": {"set": set, "iter": iter}})
            count = _COUNTS.setdefault(rule, [0, 0])
            count[0] += 1
            given = [*a, *k.values()]
            looked_at = given if in_place or nothing == FIRST else []
            before = [state(v) for v in looked_at]
            old = sys.gettrace()
            if lines:
                sys.settrace(_traced)
            try:
                got = f(*a, **k)
            finally:
                if lines:
                    sys.settrace(old)
            if nothing.startswith("iter"):
                return items(count, got)
            if in_place:
                count[1] += not same(before, [state(v) for v in looked_at])
            elif nothing == FIRST:
                count[1] += not (same(before[0], state(got)) and same(before[1:], [state(v) for v in looked_at[1:]]))
            elif empty is None:
                count[1] += got is not None
            else:
                count[1] += bool(got) and got != empty
            return got
        return functools.update_wrapper(call, f)
    return wrap


class _Loader(importlib.abc.SourceLoader):
    def __init__(self, path: str, mine: dict[str, tuple[str, str, bool]]) -> None:
        self.path, self.mine = path, mine      # function -> (rule, nothing, off)

    def get_filename(self, fullname: str) -> str:
        return self.path

    def get_data(self, path: str) -> bytes:
        with open(path, "rb") as f:
            return f.read()

    def get_code(self, fullname: str) -> Any:        # (no .pyc: always rewritten)
        tree = ast.parse(self.get_data(self.path), filename=self.path)
        for n in tree.body:
            if isinstance(n, ast.FunctionDef) and n.name in self.mine:
                rule, nothing, off = self.mine[n.name]
                in_place = nothing != FIRST and isinstance(n.returns, ast.Constant) and n.returns.value is None
                call = f"__import__('sys').modules[{__name__!r}].watch({rule!r}, {nothing!r}, {in_place}, {off})"
                deco = ast.parse(call, mode="eval").body
                for d in ast.walk(deco):
                    ast.copy_location(d, n)
                n.decorator_list.insert(0, deco)
        return compile(tree, self.path, "exec", dont_inherit=True)


class _Finder(importlib.abc.MetaPathFinder):
    def __init__(self, by_file: dict[str, dict[str, tuple[str, str, bool]]]) -> None:
        self.by_file = by_file

    def find_spec(self, fullname: str, path: Any, target: Any = None) -> Any:
        if not fullname.startswith("pdfpoints."):
            return None
        spec = importlib.machinery.PathFinder.find_spec(fullname, path)
        mine = self.by_file.get(os.path.relpath(spec.origin, _BASE).replace(os.sep, "/")) if spec and spec.origin else None
        if spec is None or spec.origin is None or mine is None:
            return None
        return importlib.util.spec_from_file_location(fullname, spec.origin, loader=_Loader(spec.origin, mine),
                                                      submodule_search_locations=spec.submodule_search_locations)


def install() -> None:
    """Rewrite the modules loaded from now on that hold a rule."""
    os.environ.pop("PDFPOINTS_PAGE_CACHE", None)     # (the reading code is to run)
    known = rules()
    off = _named_off(known)
    by_file: dict[str, dict[str, tuple[str, str, bool]]] = {}
    for rule, (_group, nothing) in known.items():
        if os.environ.get(MATCHES_ENV) or rule in off:
            path, _, name = rule.partition(":")
            by_file.setdefault(path, {})[name] = (rule, nothing, rule in off)
    sys.meta_path.insert(0, _Finder(by_file))


def _write(path: str) -> None:
    """This page's counts, added to FILE in one write (pages are read in
    several processes with --jobs)."""
    page = _PAGE[0]
    rows = [f"{page}\t-\t1\t0\t0\t0\n"] if page else []
    for rule, (calls, matches) in sorted(_COUNTS.items()):
        code = _CODES[rule]
        total = len({ln for _, ln in dis.findlinestarts(code) if ln and ln != code.co_firstlineno})
        rows.append(f"{page}\t{rule}\t{calls}\t{matches}\t{len(_REACHED.get(code, ()))}\t{total}\n")
    _COUNTS.clear()
    for reached in _REACHED.values():
        reached.clear()
    if rows:
        with open(path, "a", encoding="utf-8") as f:
            f.write("".join(rows))


def attach() -> None:
    """Write the counts as each page ends (once the pipeline is loaded)."""
    path = os.environ.get(MATCHES_ENV)
    if not path:
        return
    from .. import pipeline
    read_page = getattr(pipeline, "read_page")  # noqa: B009 - patched below

    def read_page_counted(pdf: Any, pno: int, *a: Any, **k: Any) -> Any:
        _write(path)
        _PAGE[0] = pno
        try:
            return read_page(pdf, pno, *a, **k)
        finally:
            _write(path)
            _PAGE[0] = 0
    setattr(pipeline, "read_page", read_page_counted)  # noqa: B010 - patching a name pipeline holds
