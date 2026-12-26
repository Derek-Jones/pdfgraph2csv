"""The thresholds of the program as data.

Every tolerance, limit and ratio is a named module constant next to the
code that uses it, with a comment saying what it measures, and its unit
in its name's suffix (_PT points, _EMS font sizes, _FRAC fractions, ...).
This module reads them all from the source and treats them as one table:

  catalogue()        every numeric constant: module, name, value, kind (by
                     its suffix: points, font sizes, marker sizes,
                     fractions, angles, counts and limits, ...), meaning
                     (its comment), and the test PDFs named where it is
                     set or in the docstrings of the functions that use it
                     (the files that made it what it is)
  markdown()         the table grouped by kind (docs/THRESHOLDS.md is it;
                     the regression tests check that it is current)
  apply_overrides()  thresholds changed for one run without editing code:
                     PDFPOINTS_SET="name=value,module.name=value" (a name
                     set in several modules needs its module); constants
                     fixed when the module is loaded (used to work out
                     other constants or as default arguments) refuse
  ORDERINGS          pairs bounding one measured value from below and above:
                     the constants keep them, and a threshold changed for a
                     run that would break one is clamped to its partner
                     (keep_orderings; the switch of devtools/scaled.py keeps them too)

tests/sensitivity.sh runs the regression tests with one threshold 10%
lower and 10% higher and lists the cases that fail: which numbers are
fragile, and which are free.  tests/margins.sh records, for every PDF,
how far each threshold can move before a decision it takes flips, and
how that room follows the file's properties (pdfpoints/devtools/margins.py,
PDFPOINTS_MARGINS).

    python3 -m pdfpoints.thresholds [--markdown] [name ...]
"""

from __future__ import annotations

import ast
import importlib
import math
import os
import re
import sys
from typing import Any, TypedDict

_PKG = os.path.dirname(os.path.abspath(__file__))
_NAME_RE = re.compile(r"_?[A-Z][A-Z0-9_]*$")

# a threshold changed for one run: (module, name, old value, new value);
# one clamped to keep an ordering adds why
Change = tuple[str, str, float, float]            # (a run-time alias: no X | Y on Python 3.9)
Clamp = tuple[str, str, float, float, str]

# kinds of threshold by the suffix of their names
_KINDS = [
    ("distances in points", ("PT",)),
    ("distances in pixels", ("PX",)),
    ("distances in font sizes", ("EMS", "EM")),
    ("multiples of a marker's, line's or tick's size", ("SIZES", "WIDTHS", "LENGTHS", "TICKS", "CORNERS")),
    ("angles in degrees", ("DEG",)),
    ("fractions and ratios", ("FRAC", "SHARE", "COVER", "OVERLAP", "FILL", "AREA", "R", "ASPECT", "SAME",
                              "SPREAD", "CENTRE", "EVEN", "AGREE", "TOUCH", "LO", "HI", "OFF", "OVER")),
    ("counts and limits", ("MIN", "MAX", "STEPS", "SEGS", "CHARS", "CELLS", "WORDS", "RUN", "HELD", "SUM",
                           "STEP", "GRID")),
]


def _kind(name: str) -> str:
    m = re.search(r"_([A-Z]+)$", name)
    suffix = m.group(1) if m else ""
    for kind, suffixes in _KINDS:
        if suffix in suffixes:
            return kind
    return "other"


def _modules() -> Any:
    """(dotted module name, path) of every module of the package."""
    out = []
    for root, _dirs, files in os.walk(_PKG):
        for f in sorted(files):
            if not f.endswith(".py") or f == "__main__.py":
                continue                      # (__main__ runs the program when loaded)
            if (f == "observe.py" and root == _PKG) or root == os.path.join(_PKG, "devtools"):
                continue                      # (developer tools' own constants: no thresholds)
            path = os.path.join(root, f)
            rel = os.path.relpath(path, os.path.dirname(_PKG))[:-3].replace(os.sep, ".")
            rel = rel.removesuffix(".__init__")
            out.append((rel, path))
    return sorted(out)


def _test_pdfs() -> list[str]:
    """The stems of the regression tests' PDFs, when the tests are here."""
    data = os.path.join(os.path.dirname(_PKG), "tests", "data")
    try:
        return sorted((f[:-4] for f in os.listdir(data) if f.endswith(".pdf")), key=len, reverse=True)
    except OSError:
        return []


def _named(text: str, stems: Any) -> Any:
    """The test PDFs named in `text` (the longest names first, each once)."""
    found: list[str] = []
    for s in stems:
        if s in text and not any(s in f for f in found):
            found.append(s)
    return found


class Threshold(TypedDict):
    """One numeric module constant (catalogue)."""
    module: str
    name: str
    value: float
    kind: str
    meaning: str
    tests: list[str]
    fixed: bool


def catalogue() -> list[Threshold]:
    """Every numeric module constant of the package, in module order:
    [{module, name, value, kind, meaning, tests, fixed}].  `fixed`: the
    value is used when the module is loaded (to work out other constants,
    as a default argument or in a class body), so changing it later has no
    effect."""
    stems = _test_pdfs()
    out: list[Threshold] = []
    for mod, path in _modules():
        with open(path, encoding="utf-8") as fh:
            src = fh.read()
        lines = src.split("\n")
        tree = ast.parse(src)
        consts = {}
        for node in tree.body:
            if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name) \
                    and _NAME_RE.match(node.targets[0].id):
                try:
                    v = ast.literal_eval(node.value)
                except ValueError:
                    continue
                if isinstance(v, bool) or not isinstance(v, (int, float)):
                    continue
                consts[node.targets[0].id] = (v, node)
        if not consts:
            continue
        # used when the module is loaded: in other module-level statements,
        # default arguments, class bodies
        fixed = set()
        docs_of: dict[str, list[str]] = {}
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for d in node.args.defaults + node.args.kw_defaults:
                    if d is not None:
                        fixed |= {n.id for n in ast.walk(d) if isinstance(n, ast.Name)}
                doc = ast.get_docstring(node) or ""
                for n in ast.walk(node):
                    if isinstance(n, ast.Name) and n.id in consts:
                        docs_of.setdefault(n.id, []).append(doc)
            elif isinstance(node, ast.ClassDef):
                for n in ast.walk(node):
                    if isinstance(n, ast.Name) and n.id in consts:
                        docs_of.setdefault(n.id, []).append(ast.get_docstring(node) or "")
                for b in node.body:
                    if not isinstance(b, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        fixed |= {n.id for n in ast.walk(b) if isinstance(n, ast.Name)}
            elif not (isinstance(node, ast.Assign) and len(node.targets) == 1 and
                      isinstance(node.targets[0], ast.Name) and node.targets[0].id in consts):
                fixed |= {n.id for n in ast.walk(node) if isinstance(n, ast.Name)}
        for name, (v, node) in consts.items():
            line = lines[node.lineno - 1]
            k = line.find("#", line.find("=") + 1)
            meaning = line[k + 1:].strip() if k >= 0 else ""
            tests = _named(meaning, stems)
            for doc in docs_of.get(name, ()):
                for s in _named(doc, stems):
                    if s not in tests:
                        tests.append(s)
            out.append({"module": mod, "name": name, "value": v, "kind": _kind(name), "meaning": meaning,
                        "tests": tests, "fixed": name in fixed})
    return out


def markdown() -> str:
    """The catalogue as a Markdown document grouped by kind (the content
    of docs/THRESHOLDS.md)."""
    cat = catalogue()
    kinds = [k for k, _ in _KINDS] + ["other"]
    out = ["# Thresholds", "",
           "Generated by `python3 -m pdfpoints.thresholds --markdown` from the module constants",
           "(the regression tests check that it is current).  Each threshold: its module,",
           "value, what it measures (the comment where it is set) and the test PDFs named",
           "where it is set or in the docstrings of the functions that use it.  Change one",
           "for a run with PDFPOINTS_SET=\"name=value\"; tests/sensitivity.sh NAME lists the",
           "tests that fail when it is 10% lower or higher; tests/margins.sh, how far each",
           "can move before a decision it takes on a file flips (pdfpoints/devtools/margins.py).",
           "*fixed*: worked out when the module is loaded, so not changed by PDFPOINTS_SET.", ""]
    out.append(f'{len(cat)} thresholds in {len({c["module"] for c in cat})} modules.')
    out += ["", f"## Orderings ({len(ORDERINGS)})", "",
            "Pairs bounding one measured value from below and above: the first must not exceed the second.",
            "A threshold changed for a run that would break one is clamped to its partner's value.", "",
            "| lower | upper | why |", "|---|---|---|"]
    for lo, hi, why in ORDERINGS:
        out.append(f"| {lo} | {hi} | {why} |")
    for kind in kinds:
        rows = [c for c in cat if c["kind"] == kind]
        if not rows:
            continue
        out += ["", f"## {kind[0].upper() + kind[1:]} ({len(rows)})", "",
                "| name | module | value | meaning | tests |", "|---|---|---|---|---|"]
        for c in sorted(rows, key=lambda c: (c["module"], c["name"])):
            name = c["name"] + (" *fixed*" if c["fixed"] else "")
            meaning = c["meaning"].replace("|", "\\|")
            out.append("| {} | {} | {!r} | {} | {} |".format(name, c["module"].replace("pdfpoints.", ""), c["value"],
                                                       meaning, ", ".join(c["tests"])))
    return "\n".join(out) + "\n"


# Orderings: (lower, upper, why).  Each pair bounds one measured value from
# below and above, so the lower must not exceed the upper (the band between
# them would be empty).  The constants keep them (the regression tests check
# it); a threshold changed for a run (PDFPOINTS_SET, PDFPOINTS_SCALED) that
# would break one is clamped to its partner's value - the threshold changed
# moves, never its partner (moving the partner changed the output sooner:
# claude/scaled-forms.md).
ORDERINGS: tuple[tuple[str, str, str], ...] = (
    ("read.interpreter._TJ_SPLIT_EMS", "read.interpreter._SPACE_EMS",
     "a TJ move from _TJ_SPLIT_EMS up to a space (_SPACE_EMS) splits digit strings"),
    ("text.tick_labels._PAIR_BEFORE_EMS", "text.tick_labels._PAIR_LOOSE_EMS",
     "the loose pass allows a label further inside than the strict one"),
    ("normalise.words._SMALLCAP_LO", "normalise.words._SMALLCAP_HI", "small capitals: a size band"),
    ("normalise.words._SUB_DROP_LO", "normalise.words._SUB_DROP_HI", "subscripts: a drop band"),
    ("text.titles._TITLE_ABOVE_EMS", "text.titles._TITLE_INSIDE_EMS",
     "a title inside the plot's top lies between the two below its edge"),
    ("shapes._RECT_ASPECT", "shapes._SQUARE_ASPECT",
     "rectangles have aspects from _RECT_ASPECT up to square ones"),
    ("outlined_strokes._OUTLINED_MIN_CORNERS", "outlined_strokes._OUTLINED_MAX_CORNERS", "outlined strokes: a corner band"),
    ("charts.reflines._REF_SAMPLE_MIN", "charts.reflines._REF_SAMPLE_MAX", "legend samples: a length band"),
    ("charts.assemble._TICK_LEN_LO", "charts.assemble._TICK_LEN_HI", "row ticks: a length band"),
)


def broken_orderings() -> list[tuple[str, str, Any, Any]]:
    """The orderings the current values break: [(lower, upper, its value,
    the upper's value)] (empty with the constants)."""
    out = []
    for lo, hi, _why in ORDERINGS:
        a, b = _value(lo), _value(hi)
        if a > b:
            out.append((lo, hi, a, b))
    return out


def _value(key: str) -> Any:
    mod, name = key.rsplit(".", 1)
    return getattr(importlib.import_module("pdfpoints." + mod), name)


def keep_orderings(changed: set[str]) -> list[Clamp]:
    """Clamp thresholds changed for this run (`changed`: module.NAME without
    the package prefix, their constants known) that break an ordering to
    their partner's value: the lower one down to the upper, or the upper up
    to the lower.  When both of a pair were changed, the one moved further
    from its constant (by ratio) is clamped.  Returns [(module, name, old,
    new, why)] for the clamps."""
    cat = catalogue()
    const = {"{}.{}".format(c["module"][len("pdfpoints."):], c["name"]): c["value"] for c in cat}
    done: list[Clamp] = []
    for lo, hi, _why in ORDERINGS:
        a, b = _value(lo), _value(hi)
        if a <= b:
            continue

        def moved(k: str, v: Any) -> float:
            c0 = const.get(k)
            return abs(math.log(v / c0)) if c0 and v and (v / c0) > 0 else 0.0
        if lo in changed and (hi not in changed or moved(lo, a) >= moved(hi, b)):
            key, new, partner = lo, b, hi
        else:
            key, new, partner = hi, a, lo
        c = resolve(key, cat)
        mods = holders(c)
        old = getattr(mods[0], c["name"])
        if isinstance(c["value"], int) and float(new).is_integer():
            new = int(new)
        for m in mods:
            setattr(m, c["name"], new)
        done.append((c["module"], c["name"], old, new, "kept {} {}".format("at or below" if key == lo else "at or above",
                                                                          partner)))
    return done


def resolve(key: Any, cat: Any) -> Any:
    """The catalogue entry for "name" or "module.name" (None when unknown;
    ValueError when a bare name is set in several modules)."""
    if "." in key:
        mod, name = key.rsplit(".", 1)
        mod = mod if mod.startswith("pdfpoints") else "pdfpoints." + mod
        hits = [c for c in cat if c["module"] == mod and c["name"] == name]
    else:
        hits = [c for c in cat if c["name"] == key]
        if len(hits) > 1:
            raise ValueError("{} is set in {}: give the module".format(key, ", ".join(c["module"] for c in hits)))
    return hits[0] if hits else None


def apply_overrides(spec: str | None = None) -> list[Change | Clamp]:
    """Change thresholds for this run: `spec` (or PDFPOINTS_SET) is
    "name=value,module.name=value".  The value is set in its module and in
    every module of the package that imports it from there.  Returns the
    [(module, name, old, new)] changed, then (module, name, old, new, why)
    for each threshold set that broke an ordering and was clamped
    (keep_orderings); raises ValueError for an unknown, ambiguous or fixed
    name or a value that is no number."""
    spec = os.environ.get("PDFPOINTS_SET", "") if spec is None else spec
    items = [s.strip() for s in spec.split(",") if s.strip()]
    if not items:
        return []
    cat = catalogue()
    done: list[Change] = []
    for item in items:
        key, _, val = item.partition("=")
        c = resolve(key.strip(), cat)
        if c is None:
            raise ValueError(f"no threshold {key}")
        if c["fixed"]:
            raise ValueError("{}.{} is worked out when its module is loaded: edit it there".format(c["module"], c["name"]))
        try:
            new = type(c["value"])(float(val)) if isinstance(c["value"], int) and float(val).is_integer() \
                else float(val)
        except ValueError:
            raise ValueError(f"{key}: {val!r} is no number") from None
        mods = holders(c)
        old = getattr(mods[0], c["name"])
        for m in mods:
            setattr(m, c["name"], new)
        done.append((c["module"], c["name"], old, new))
    clamps = keep_orderings({"{}.{}".format(m[len("pdfpoints."):], n) for m, n, _o, _n in done})
    return [*done, *clamps]


def holders(c: Any) -> list[Any]:
    """The modules holding the catalogue entry `c`'s constant: its own
    module first, then every module of the package that imports it from
    there (setting a threshold sets it in all of them)."""
    home = importlib.import_module(c["module"])
    value = getattr(home, c["name"])
    out = [home]
    for mod, path in _modules():
        if mod == c["module"]:
            continue
        m = sys.modules.get(mod) or importlib.import_module(mod)
        if getattr(m, c["name"], None) is value and _imports(path, c["module"], c["name"]):
            out.append(m)
    return out


def _imports(path: Any, home: Any, name: Any) -> Any:
    """Does the module at `path` import `name` from module `home`?"""
    with open(path, encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    pkg = os.path.relpath(os.path.dirname(path), os.path.dirname(_PKG)).replace(os.sep, ".")
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and any(a.name == name for a in node.names):
            base = pkg.split(".")
            if node.level:
                base = base[:len(base) - (node.level - 1)]
            target = ".".join(base + ([node.module] if node.module else [])) if node.level else node.module
            if target == home:
                return True
    return False


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if "--markdown" in argv:
        sys.stdout.write(markdown())
        return 0
    cat = catalogue()
    names = [a for a in argv if not a.startswith("-")]
    for c in cat:
        if names and c["name"] not in names and "{}.{}".format(c["module"], c["name"]) not in names:
            continue
        print("{}.{} = {!r}  [{}]{}  {}{}".format(c["module"], c["name"], c["value"], c["kind"],
                                            " fixed" if c["fixed"] else "", c["meaning"],
                                            ("  (" + ", ".join(c["tests"]) + ")") if c["tests"] else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
