#!/usr/bin/env python3
"""Units, read from names: a sum or comparison of unlike units is reported.

    python3 tests/check_units.py [CHECKOUT] [-v]

A constant's suffix gives its unit (docs/spec/overview.md): _PT is page
points; _EMS, _FRAC, _SIZES ... are plain numbers that multiply something.
Sizes, boxes and places of the records are points.  From these the unit of
an expression is worked out as a power of points, and

    gap <= _GAP_EMS                 (points against a plain number)
    w >= _STROKE_PT * h             (points against points squared)

are reported: "* size" forgotten, or a constant put to a second use.  What
is not known is let pass, so silence is no proof.  A parameter annotated
Pt or Ratio (see UNIT_TYPES) is known, and more is judged.

A line that is right as it stands ends in "# units: ok", with its reason.
Exit status 1 when anything is reported; -v tells how much was judged.
"""

from __future__ import annotations

import argparse
import ast
import collections
import os
import pathlib
import re
import sys

# unit = power of points
SUFFIXES = {"PT": 1, "EMS": 0, "FRAC": 0, "SHARE": 0, "SIZES": 0, "WIDTHS": 0, "HEIGHTS": 0, "SIDES": 0, "LENGTHS": 0,
            "ASPECT": 0}
UNIT_TYPES = {"Pt": 1, "Ratio": 0}      # Annotated aliases for parameters
FIELDS = {"size", "cx", "cy"}           # attributes in points
KEYS = {"lo", "hi", "pos", "tick_len", "size", "w", "h", "cx", "cy"}      # record keys in points
PLACES = {"bbox", "p0", "p1", "center"}  # attributes holding places in points
FUNCTIONS = {"width": 1, "height": 1, "box_area": 2, "overlap_area": 2, "rect_distance": 1, "overlap_share": 0,
             "covered_share": 0}
SAME = {"abs", "min", "max", "float", "round", "median", "sum"}           # their answer has their arguments' unit
# plain float parameters of these names are points, by the program's habit
PARAMETERS = {"x", "y", "lo", "hi", "size", "x0", "x1", "y0", "y1", "pos", "cx", "cy", "width", "gap", "apos", "xc", "yc",
              "foot", "tw", "th"}
NAMES = {0: "a plain number", 1: "points", 2: "points squared", -1: "1 / points"}


def suffix_unit(name: str) -> int | None:
    m = re.match(r"_?[A-Z][A-Z0-9_]*_([A-Z]+)$", name)
    return SUFFIXES.get(m[1]) if m else None


def number(n: ast.expr) -> bool:
    return isinstance(n.operand if isinstance(n, ast.UnaryOp) else n, ast.Constant)


class Function:
    """One function: the units of its names, then its sums and comparisons."""

    def __init__(self, node: ast.FunctionDef, counts: collections.Counter[str]) -> None:
        self.node, self.counts = node, counts
        self.units: dict[str, int] = {}
        self.boxes: set[str] = set()
        self.found: dict[tuple[int, str], tuple[int, int]] = {}
        # (only a name given a value once has one unit for certain)
        self.stored = collections.Counter(n.id for n in ast.walk(node) if isinstance(n, ast.Name) and
                                          isinstance(n.ctx, ast.Store))
        a = node.args
        for p in a.posonlyargs + a.args + a.kwonlyargs:
            kind = ast.unparse(p.annotation) if p.annotation else ""
            if kind in ("Box", "Point"):
                self.boxes.add(p.arg)
            elif kind in UNIT_TYPES:
                self.units[p.arg] = UNIT_TYPES[kind]
            elif kind == "float" and p.arg in PARAMETERS:
                self.units[p.arg] = 1

    def unlike(self, n: ast.expr, a: int, b: int) -> None:
        self.found[n.lineno, ast.unparse(n)] = (a, b)

    def unit(self, n: ast.expr) -> int | None:
        if isinstance(n, ast.Name):
            known = suffix_unit(n.id)
            return self.units.get(n.id) if known is None else known
        if isinstance(n, ast.Attribute):
            return 1 if n.attr in FIELDS else suffix_unit(n.attr)
        if isinstance(n, ast.Subscript) and isinstance(n.slice, ast.Constant):
            at = n.slice.value
            if at in KEYS or isinstance(at, int) and (isinstance(n.value, ast.Attribute) and n.value.attr in PLACES or
                                                      isinstance(n.value, ast.Name) and n.value.id in self.boxes):
                return 1
            return None
        if isinstance(n, ast.UnaryOp):
            return self.unit(n.operand)
        if isinstance(n, ast.BinOp):
            return self.binary(n)
        if isinstance(n, ast.IfExp):
            a, b = self.unit(n.body), self.unit(n.orelse)
            return a if a == b else None
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name):
            if n.func.id in FUNCTIONS:
                return FUNCTIONS[n.func.id]
            if n.func.id in SAME and not n.keywords:
                units = [self.unit(x) for x in n.args if not number(x)]
                different = sorted({u for u in units if u is not None})
                if len(different) > 1:
                    self.unlike(n, different[0], different[1])
                return different[0] if len(different) == 1 and None not in units else None
        return None

    def binary(self, n: ast.BinOp) -> int | None:
        a, b = self.unit(n.left), self.unit(n.right)
        if isinstance(n.op, (ast.Add, ast.Sub)):
            if a is not None and b is not None and a != b:
                self.unlike(n, a, b)
                return None
            return a if a is not None else None if number(n.left) else b
        if isinstance(n.op, ast.Mult):
            return b if number(n.left) else a if number(n.right) else None if a is None or b is None else a + b
        if isinstance(n.op, ast.Div):
            return a if number(n.right) else None if a is None or b is None else a - b
        return None

    def learn(self) -> None:
        """The units of names from what they are given."""
        for n in ast.walk(self.node):
            if not isinstance(n, ast.Assign) or len(n.targets) != 1:
                continue
            to, value = n.targets[0], n.value
            pairs: list[tuple[ast.expr, int | None]] = []
            if isinstance(to, ast.Name):
                pairs = [(to, self.unit(value))]
            elif isinstance(to, ast.Tuple) and isinstance(value, ast.Tuple) and len(to.elts) == len(value.elts):
                pairs = [(t, self.unit(v)) for t, v in zip(to.elts, value.elts)]
            elif isinstance(to, ast.Tuple) and isinstance(value, ast.Attribute) and value.attr in PLACES:
                pairs = [(t, 1) for t in to.elts]
            for t, u in pairs:
                if isinstance(t, ast.Name) and self.stored[t.id] == 1 and u is not None:
                    self.units[t.id] = u

    def check(self) -> dict[tuple[int, str], tuple[int, int]]:
        for _ in range(3):                  # (a name may take its unit from one given later in the walk)
            self.learn()
        self.found.clear()
        for n in ast.walk(self.node):
            if isinstance(n, ast.Compare):
                sides = [n.left, *n.comparators]
                for op, x, y in zip(n.ops, sides, sides[1:]):
                    a, b = self.unit(x), self.unit(y)
                    if any(isinstance(q, ast.Name) and suffix_unit(q.id) is not None for s in (x, y) for q in ast.walk(s)):
                        self.counts["comparisons with a unit constant"] += 1
                        self.counts["of these judged"] += a is not None and b is not None
                    if a is not None and b is not None and a != b:
                        self.unlike(ast.copy_location(ast.Compare(x, [op], [y]), n), a, b)
            elif isinstance(n, (ast.BinOp, ast.Call)):
                self.unit(n)
        return self.found


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("root", nargs="?", default=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    ap.add_argument("-v", action="store_true", help="tell how much was judged")
    args = ap.parse_args()
    counts: collections.Counter[str] = collections.Counter()
    reported = 0
    for path in sorted(pathlib.Path(args.root, "pdfpoints").rglob("*.py")):
        if "devtools" in path.parts:
            continue
        text = path.read_text(encoding="utf-8")
        lines = text.split("\n")
        found: dict[tuple[int, str], tuple[int, int]] = {}
        for node in ast.walk(ast.parse(text)):
            if isinstance(node, ast.FunctionDef):
                found.update(Function(node, counts).check())
        for (line, what), (a, b) in sorted(found.items()):
            if "# units: ok" in lines[line - 1]:
                continue
            reported += 1
            print(f"{path.relative_to(args.root)}:{line}: {NAMES.get(a, a)} against {NAMES.get(b, b)}: {what}")
    if args.v:
        print(", ".join(f"{k}: {v}" for k, v in counts.items()))
    return 1 if reported else 0


if __name__ == "__main__":
    sys.exit(main())
