"""check_layers.py ROOT: the package's imports go down its layers, never up.

Each module and subpackage of pdfpoints belongs to one layer (LAYERS,
lowest first).  A module may import, at run time, from its own layer and
the layers below; an import made only for annotations (under
`if TYPE_CHECKING:`) may name any layer.  Shared helpers are public: no
function or class whose name starts with an underscore is imported from
another module.  Prints each import that breaks a rule and exits 1 if
there is one.  (claude/refactor-2026-12-07.md section 4:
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
     "page", "parts", "shapes", "rules", "observe", "parse"},
    {"scales"},                 # axis mappings (no text, no drawing)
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
    # the habits of single programs, plugged into the analysis's step
    # lists (producers/habits/__init__.py)
    {"producers.habits"},
    {"pipeline", "parallel"},
    # the command line, and the developer tools that run the pipeline
    {"cli", "__init__", "__main__", "devtools"},
]

# imports up the layers allowed for now: (from, to) - none since the role
# record became an observer (observe.py)
KNOWN: set[tuple[str, str]] = set()


def unit(module: str) -> str:
    """pdfpoints.charts.bars -> charts; pdfpoints.scales -> scales;
    pdfpoints.producers.habits.r -> producers.habits."""
    parts = module.split(".")
    if parts[1:3] == ["producers", "habits"]:
        return "producers.habits"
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
                # shared helpers are public: no function or class with a
                # leading underscore is imported from another module
                # (thresholds, _UPPER_CASE, may be)
                for a in node.names:
                    if a.name.startswith("_") and not a.name.startswith("__") and not a.name[1:2].isupper():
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


def main() -> int:
    """Upward imports and private helpers imported across modules; exit
    status 1 if there are any."""
    found = upward_imports(sys.argv[1] if len(sys.argv) > 1 else ".")
    for line in found:
        print(line)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
