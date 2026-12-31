"""check_layers.py ROOT: the package's imports go down its layers, never up.

Each module and subpackage of pdfpoints belongs to one layer (LAYERS,
lowest first).  A module may import, at run time, from its own layer and
the layers below; an import made only for annotations (under
`if TYPE_CHECKING:`) may name any layer.  Shared names are public: no
function, class or constant (a threshold) whose name starts with an
underscore is imported from another module.  Prints each import that breaks a rule and exits 1 if
there is one.  Also: what works on some Pythons only (old_pythons), and named
tuples whose field types typeguard cannot read (unread_tuples).  (claude/refactor-2026-12-07.md section 4:
the helpers that crossed upwards were moved down - shapes.py,
read/images.py, charts/line_legend.py and others.)
"""

from __future__ import annotations

import ast
import os
import sys

LAYERS: list[set[str]] = [
    # the records, geometry, indexes, settings and caches every layer uses
    {"model", "geometry", "spatial", "colours", "context", "options", "scope", "thresholds",
     "page", "parts", "outlined_strokes", "panel_grid", "shapes", "rules", "observe", "parse", "timing", "diskcache", "typing_compat", "untrusted", "letterforms"},
    {"funcscales", "scales"},   # axis mappings (no text, no drawing)
    {"producers"},              # the programs that write PDFs: names, styles, profiles
    {"read"},                   # opening the file, drawing a page
    # the drawing rewritten into one standard form: one module per way of
    # drawing that several programs use (normalise/__init__.py)
    {"normalise"},
    # the analysis, which knows no program: text, axes, graphs, marks,
    # charts, naming (the "core" layers)
    {"text"},
    {"axes"},
    {"graphs"},
    {"marks"},
    {"charts"},
    {"naming"},
    {"output"},
    {"stages"},
    {"pipeline", "parallel"},
    # the command line, and the developer tools that run the pipeline
    {"cli", "__init__", "__main__", "devtools", "release"},
]

# imports up the layers allowed for now: (from, to) - none since the role
# record became an observer (observe.py)
KNOWN: set[tuple[str, str]] = set()


def unit(module: str) -> str:
    """pdfpoints.charts.bars -> charts; pdfpoints.scales -> scales."""
    parts = module.split(".")
    return parts[1] if len(parts) > 1 else "__init__"


def upward_imports(root: str) -> list[str]:
    rank = {u: i for i, layer in enumerate(LAYERS) for u in layer}
    out = []
    for dirpath, _dirs, files in os.walk(os.path.join(root, "pdfpoints")):
        for f in sorted(files):
            if not f.endswith(".py"):
                continue
            path = os.path.join(dirpath, f)
            rel = os.path.relpath(path, root)[:-3].replace(os.sep, ".")
            module = rel.removesuffix(".__init__")
            with open(path, encoding="utf-8") as fh:
                tree = ast.parse(fh.read())
            typing_only = set()
            for node in ast.walk(tree):
                if isinstance(node, ast.If) and "TYPE_CHECKING" in ast.dump(node.test):
                    typing_only.update(id(n) for n in ast.walk(node))
            for node in ast.walk(tree):
                if not isinstance(node, ast.ImportFrom) or not node.level or id(node) in typing_only:
                    continue
                base = module.split(".") if f == "__init__.py" else module.split(".")[:-1]
                base = base[:len(base) - node.level + 1]
                target = ".".join(base + ([node.module] if node.module else []))
                targets = [target + "." + a.name for a in node.names] if not node.module else [target]
                # shared names are public: no function, class or constant
                # with a leading underscore is imported from another module
                for a in node.names:
                    if a.name.startswith("_") and not a.name.startswith("__"):
                        out.append(f"{os.path.relpath(path, root)}:{node.lineno}: imports the private {a.name} "
                                   f"from {target}: make it public")
                for t in targets:
                    a, b = unit(module), unit(t)
                    if a == b:
                        continue
                    if a not in rank or b not in rank:
                        out.append(f"{os.path.relpath(path, root)}:{node.lineno}: {a} or {b} is in no layer (tests/check_layers.py LAYERS)")
                    elif rank[b] > rank[a] and (a, b) not in KNOWN:
                        out.append(f'{os.path.relpath(path, root)}:{node.lineno}: {a} imports {b}, a layer above it ({", ".join(x.name for x in node.names)})')
    return out


_TYPES = {"int", "float", "str", "bytes", "bool", "list", "dict", "set", "tuple", "type", "object", "frozenset"}


def _is_type(node: ast.expr) -> bool:
    """Does an operand of "|" look like a type (Box, list[int], None)?"""
    if isinstance(node, ast.Subscript):
        node = node.value
    if isinstance(node, ast.Constant):
        return node.value is None
    return isinstance(node, ast.Name) and (node.id in _TYPES or node.id[:1].isupper() and not node.id.isupper())


def _whole(node: ast.expr) -> bool:
    """Is what is added surely a whole number: a count, a length, a test?"""
    if isinstance(node, (ast.GeneratorExp, ast.ListComp)):
        node = node.elt
    if isinstance(node, ast.Constant):
        return isinstance(node.value, int)
    if isinstance(node, ast.IfExp):
        return _whole(node.body) and _whole(node.orelse)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr.startswith("is"):
        return True                           # (ch.isalpha())
    return isinstance(node, ast.Compare) or \
        isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in ("len", "int", "bool", "any", "all")


def old_pythons(root: str) -> list[str]:
    """What gives another result, or none, on the older Pythons the program
    runs on (3.9 and later): sum() of decimals (rounded otherwise before
    3.12: geometry.exact_sum, or "whole numbers" said beside it), and
    types joined by "|" where the program evaluates them (3.10;
    annotations are strings, never evaluated)."""
    out = []
    for dirpath, _dirs, files in os.walk(os.path.join(root, "pdfpoints")):
        for f in sorted(files):
            if not f.endswith(".py"):
                continue
            path = os.path.join(dirpath, f)
            with open(path, encoding="utf-8") as fh:
                source = fh.read()
            lines, tree = source.split("\n"), ast.parse(source)
            quiet = set()          # (annotations, and code for the type checker only)
            for node in ast.walk(tree):
                parts = [getattr(node, "annotation", None), getattr(node, "returns", None)]
                if isinstance(node, ast.If) and "TYPE_CHECKING" in ast.dump(node.test):
                    parts += node.body
                for part in parts:
                    if isinstance(part, ast.AST):
                        quiet.update(id(n) for n in ast.walk(part))
            for node in ast.walk(tree):
                where = f"{os.path.relpath(path, root)}:{getattr(node, 'lineno', 0)}: "
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "sum" and node.args:
                    if not _whole(node.args[0]) and not any("whole numbers" in ln for ln in lines[node.lineno - 1:node.end_lineno]):
                        out.append(where + "sum() of decimals differs between Pythons: geometry.exact_sum (or say # whole numbers)")
                elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr) and id(node) not in quiet and \
                        _is_type(node.right) and (_is_type(node.left) or isinstance(node.left, ast.BinOp)):
                    out.append(where + 'types joined by "|" need Python 3.10: Union[...]')
    return out


_BUILTIN_TYPES = {"bool", "bytes", "dict", "float", "frozenset", "int", "list", "None", "object", "set", "str", "tuple", "type"}


_LITERAL = {"Literal"}


def unread_aliases(root: str) -> list[str]:
    """Type aliases that hold a type as a string, _Look = tuple["RGB | None",
    object]: typeguard cannot tell which module to read it in ("Skipping type
    check against 'RGB | None'": the user's run on 12-BA715)."""
    out: list[str] = []
    for dirpath, _dirs, files in os.walk(os.path.join(root, "pdfpoints")):
        for f in sorted(files):
            if not f.endswith(".py"):
                continue
            path = os.path.join(dirpath, f)
            with open(path, encoding="utf-8") as fh:
                tree = ast.parse(fh.read())
            for n in tree.body:
                v = n.value if isinstance(n, (ast.Assign, ast.AnnAssign)) else None
                if not isinstance(v, ast.Subscript) or ast.unparse(v.value) not in _GENERICS:
                    continue
                literal = {id(c) for s in ast.walk(v) if isinstance(s, ast.Subscript) and ast.unparse(s.value) in _LITERAL for c in ast.walk(s)}
                out += [f"{os.path.relpath(path, root)}:{n.lineno}: the alias holds {c.value!r} as a string: write Optional[...] or Union[...]"
                        for c in ast.walk(v.slice) if isinstance(c, ast.Constant) and isinstance(c.value, str) and id(c) not in literal]
    return out


_GENERICS = {"tuple", "list", "dict", "set", "frozenset", "Callable", "Union", "Optional", "Sequence", "Mapping", "Iterable"}


def strict_records(root: str) -> list[str]:
    """Functions whose types are written with one stage's graph record
    (_GraphGeometry, not GraphGeometry): typeguard refuses a graph of a
    later stage, "has unexpected extra key(s)" (axes_of given a GraphText:
    the user's run on 2000_005_001_13754, 2026-12-30)."""
    out: list[str] = []
    for dirpath, _dirs, files in os.walk(os.path.join(root, "pdfpoints")):
        for f in sorted(files):
            if not f.endswith(".py"):
                continue
            path = os.path.join(dirpath, f)
            with open(path, encoding="utf-8") as fh:
                tree = ast.parse(fh.read())
            for n in ast.walk(tree):
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    a = n.args
                    said = [x.annotation for x in (*a.posonlyargs, *a.args, *a.kwonlyargs, a.vararg, a.kwarg) if x is not None] + [n.returns]
                    out += [f"{os.path.relpath(path, root)}:{n.lineno}: {n.name} is annotated with {x}: write {x[1:]}"
                            for t in said if t is not None for x in _STRICT if x in ast.unparse(t)]
    return out


def named_twice(root: str) -> list[str]:
    """Module constants given a value twice: the second takes the place of
    the first in every function (panel_names' _WORD_RE, 2026-12-30)."""
    out: list[str] = []
    for dirpath, _dirs, files in os.walk(os.path.join(root, "pdfpoints")):
        for f in sorted(files):
            if f.endswith(".py"):
                path = os.path.join(dirpath, f)
                with open(path, encoding="utf-8") as fh:
                    names = [(t.id, n.lineno) for n in ast.parse(fh.read()).body if isinstance(n, ast.Assign) for t in n.targets if isinstance(t, ast.Name)]
                first: dict[str, int] = {}
                out += [f"{os.path.relpath(path, root)}:{ln}: {name} has a value already, line {first[name]}" for name, ln in names if first.setdefault(name, ln) != ln]
    return out


_STRICT = ("_GraphGeometry", "_GraphText", "_GraphOut")


def unread_tuples(root: str) -> list[str]:
    """Named tuples another module imports whose fields are written with
    names of their own module (Point, RGB) and are not read in it by
    model.basic.resolve_named_tuple: typeguard reads the fields in the
    module of the function it checks, and says "Cannot resolve forward
    reference 'Point'" (marks.stroke_markers.Stroke in
    charts.strokemarks, the user's run on The Calculus of Selfishness)."""
    declared: dict[str, tuple[str, str]] = {}      # name -> (where, the names its fields use)
    imported: set[str] = set()
    for dirpath, _dirs, files in os.walk(os.path.join(root, "pdfpoints")):
        for f in sorted(files):
            if not f.endswith(".py"):
                continue
            path = os.path.join(dirpath, f)
            with open(path, encoding="utf-8") as fh:
                tree = ast.parse(fh.read())
            nodes = list(ast.walk(tree))
            read = {ast.unparse(n.args[0]) for n in nodes
                    if isinstance(n, ast.Call) and n.args and ast.unparse(n.func) == "resolve_named_tuple"}
            for n in nodes:
                if isinstance(n, ast.ImportFrom):
                    imported.update(a.name for a in n.names)
                if not (isinstance(n, ast.ClassDef) and any(ast.unparse(b) == "NamedTuple" for b in n.bases)):
                    continue
                own = {x.id for a in n.body if isinstance(a, ast.AnnAssign) for x in ast.walk(a.annotation)
                       if isinstance(x, ast.Name)} - _BUILTIN_TYPES
                if own and n.name not in read:
                    declared[n.name] = (f"{os.path.relpath(path, root)}:{n.lineno}", ", ".join(sorted(own)))
    return [f"{where}: {name} is used by other modules, its fields written with {own}: "
            f"add resolve_named_tuple({name}, globals()) after it"
            for name, (where, own) in sorted(declared.items()) if name in imported]


def main() -> int:
    """Upward imports, private helpers imported across modules, what old
    Pythons do otherwise and tuples typeguard cannot read; exit status 1 if there are any."""
    root = sys.argv[1] if len(sys.argv) > 1 else "."
    found = upward_imports(root) + old_pythons(root) + strict_records(root) + named_twice(root) + unread_tuples(root) + unread_aliases(root)
    for line in found:
        print(line)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
