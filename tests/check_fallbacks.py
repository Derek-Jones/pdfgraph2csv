#!/usr/bin/env python3
"""Fallbacks that do nothing: `x or ""` where x is always a string,
`x or 0.0` where it is always a number, `d.get(k) or ""` where the record
always holds k as a string.  mypy does not report them, so this asks mypy
for the type of each left-hand side.

    python3 tests/check_fallbacks.py [CHECKOUT]     (needs mypy; 1 if any)

The only false string is "" itself, so the fallback gives back what it was
given; it reads as if x might be None, and hides a missing key.  The one
number it changes is -0.0, to 0.0: where that is meant, write `x + 0.0`.
"""

from __future__ import annotations

import os
import sys
from typing import Any

from mypy import build, nodes, options, types
from mypy.config_parser import parse_config_file
from mypy.find_sources import create_source_list
from mypy.fscache import FileSystemCache


def _members(t: types.Type) -> list[types.ProperType]:
    """The members of a union, or the one type itself."""
    p = types.get_proper_type(t)
    return [types.get_proper_type(m) for m in p.items] if isinstance(p, types.UnionType) else [p]


def _names(t: types.Type) -> set[str]:
    """The classes a value may be of ("?": not one plain class)."""
    out = set()
    for m in _members(t):
        if isinstance(m, types.LiteralType):
            m = m.fallback
        out.add(m.type.fullname if isinstance(m, types.Instance) else "?")
    return out


_EMPTY = {nodes.StrExpr: {"builtins.str"}, nodes.BytesExpr: {"builtins.bytes"},
          nodes.FloatExpr: {"builtins.float"}, nodes.IntExpr: {"builtins.int", "builtins.float"}}


# (attributes that lead from an expression to what it names, not to its parts)
_NOT_PARTS = {"node", "info", "type", "unanalyzed_type", "analyzed", "fullname", "names", "imports", "alias_deps", "expanded", "original_def"}


def _operations(root: nodes.Node) -> list[nodes.OpExpr]:
    """Every operation in a module's tree.  (mypy's own visitors are
    compiled and cannot be inherited from, so the parts of each node are
    read from its attributes.)"""
    out: list[nodes.OpExpr] = []
    seen: set[int] = set()
    todo: list[Any] = [root]
    while todo:
        n = todo.pop()
        if isinstance(n, (list, tuple)):
            todo.extend(n)
            continue
        if not isinstance(n, nodes.Node) or id(n) in seen:
            continue
        seen.add(id(n))
        if isinstance(n, nodes.OpExpr):
            out.append(n)
        for a in dir(type(n)):
            if a not in _NOT_PARTS and not a.startswith("__"):
                try:
                    todo.append(getattr(n, a, None))
                except AssertionError:
                    continue            # (a property that is not set on this node)
    return out


class _Finder:
    def __init__(self, known: dict[nodes.Expression, types.Type]) -> None:
        self.known = known

    def _always(self, e: nodes.Expression) -> set[str]:
        """The classes of an expression's value; for `d.get("k")` on a
        record that always holds "k" (Required), the key's own."""
        if isinstance(e, nodes.CallExpr) and isinstance(e.callee, nodes.MemberExpr) and e.callee.name == "get" and \
                len(e.args) == 1 and isinstance(e.args[0], nodes.StrExpr) and e.callee.expr in self.known:
            key = e.args[0].value
            got = set()
            for d in _members(self.known[e.callee.expr]):
                if not isinstance(d, types.TypedDictType) or key not in d.required_keys:
                    return {"?"}
                got |= _names(d.items[key])
            return got
        t = self.known.get(e)
        return _names(t) if t is not None else {"?"}

    def idle(self, o: nodes.OpExpr) -> str:
        """The type that makes the fallback of `x or ""` do nothing, or ""."""
        kinds = _EMPTY.get(type(o.right))
        if o.op != "or" or kinds is None or getattr(o.right, "value", None):
            return ""
        left = self._always(o.left)
        return " | ".join(sorted(left)).replace("builtins.", "") if left and left <= kinds else ""


def main() -> int:
    root = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), ".."))
    os.chdir(root)
    opts: Any = options.Options()
    parse_config_file(opts, lambda: None, "mypy.ini", sys.stdout, sys.stderr)
    opts.export_types = opts.preserve_asts = True
    opts.incremental = False
    res = build.build(create_source_list(["pdfpoints"], opts, FileSystemCache()), options=opts)
    finder = _Finder(res.types)
    n = 0
    for name, state in sorted(res.files.items()):
        if not name.startswith("pdfpoints"):
            continue
        for o in sorted(_operations(state), key=lambda o: (o.line, o.column)):
            kind = finder.idle(o)
            if kind:
                print(f"{os.path.relpath(state.path, root)}:{o.line}:{o.column + 1}: a fallback that does nothing: always {kind}")
                n += 1
    return 1 if n else 0


if __name__ == "__main__":
    sys.exit(main())
