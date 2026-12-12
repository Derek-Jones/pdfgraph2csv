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
    found = []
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
        docs_of = {}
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
    if MOVED:
        out += ["", f"## Moved ({len(MOVED)})", "",
                "Thresholds whose code moved to another module: the old names still work (PDFPOINTS_SET ...).", "",
                "| old name | new name |", "|---|---|"]
        for old_name, new_name in sorted(MOVED.items()):
            out.append(f"| {old_name} | {new_name} |")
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
    ("marks.symbols._OUTLINED_MIN_CORNERS", "marks.symbols._OUTLINED_MAX_CORNERS", "outlined strokes: a corner band"),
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


# Thresholds whose code moved to another module (2026-12-08, the package
# layering: claude/refactor-2026-12-07.md section 4): "old.module._NAME" ->
# "new.module._NAME".  The old names still work wherever a threshold is
# named (PDFPOINTS_SET, PDFPOINTS_SCALED, margins_report -k), so test pages
# and notes that name them keep working; the catalogue lists the new ones.
MOVED: dict[str, str] = {
    # (2026-12-10: the large modules split by job, claude/refactor-2026-12-10.md)
    "charts.bars._ABUT_PT": "charts.bar_shapes._ABUT_PT",
    "charts.bars._BAR_MIN_PT": "charts.bar_shapes._BAR_MIN_PT",
    "charts.bars._BAR_WIDTH_SAME": "charts.bar_shapes._BAR_WIDTH_SAME",
    "charts.bars._CATEGORY_CENTRED_FRAC": "charts.bar_shapes._CATEGORY_CENTRED_FRAC",
    "charts.bars._COLUMNS_LONG": "charts.bar_ranges._COLUMNS_LONG",
    "charts.bars._COLUMNS_MIN": "charts.bar_ranges._COLUMNS_MIN",
    "charts.bars._COLUMNS_UNEVEN": "charts.bar_ranges._COLUMNS_UNEVEN",
    "charts.bars._FLOAT_ROWS_MIN": "charts.bar_ranges._FLOAT_ROWS_MIN",
    "charts.bars._FLOAT_SEGS_MIN": "charts.bar_ranges._FLOAT_SEGS_MIN",
    "charts.bars._RANGES_MIN": "charts.bar_ranges._RANGES_MIN",
    "charts.bars._ROUNDED_EPS_PT": "charts.bar_shapes._ROUNDED_EPS_PT",
    "charts.bars._ROUNDED_MAX_CURVES": "charts.bar_shapes._ROUNDED_MAX_CURVES",
    "charts.bars._ROUNDED_MAX_SEGS": "charts.bar_shapes._ROUNDED_MAX_SEGS",
    "charts.bars._ROUNDED_POLY_MAX_SEGS": "charts.bar_shapes._ROUNDED_POLY_MAX_SEGS",
    "charts.bars._ROUNDED_POLY_MIN_SEGS": "charts.bar_shapes._ROUNDED_POLY_MIN_SEGS",
    "charts.bars._ROUNDED_SHARP_MIN": "charts.bar_shapes._ROUNDED_SHARP_MIN",
    "charts.bars._ROUNDED_STRAIGHT": "charts.bar_shapes._ROUNDED_STRAIGHT",
    "charts.bars._SPANS_MIN": "charts.bar_ranges._SPANS_MIN",
    "charts.bars._SPANS_SAME": "charts.bar_ranges._SPANS_SAME",
    "charts.bars._SPAN_FRAME_PT": "charts.bar_ranges._SPAN_FRAME_PT",
    "charts.bars._SPAN_LONG": "charts.bar_ranges._SPAN_LONG",
    "charts.bars._SPAN_WHITE": "charts.bar_ranges._SPAN_WHITE",
    "charts.bars._SPAN_WIDTHS": "charts.bar_ranges._SPAN_WIDTHS",
    "charts.bars._STACK_CELL_PT": "charts.bar_ranges._STACK_CELL_PT",
    "charts.bars._STACK_END_PT": "charts.bar_ranges._STACK_END_PT",
    "charts.bars._STACK_LIGHT_SUM": "charts.bar_ranges._STACK_LIGHT_SUM",
    "charts.bars._STEPS_MIN": "charts.bar_ranges._STEPS_MIN",
    "charts.bars._THICK_STROKE_PT": "charts.bar_shapes._THICK_STROKE_PT",
    "charts.bars._UPRIGHT_MIN_PT": "charts.bar_shapes._UPRIGHT_MIN_PT",
    "charts.bars._UPRIGHT_PT": "charts.bar_shapes._UPRIGHT_PT",
    "graphs.radial._ANGLE_FIT_DEG": "graphs.polar._ANGLE_FIT_DEG",
    "graphs.radial._ANGLE_MIN": "graphs.polar._ANGLE_MIN",
    "graphs.radial._ANGLE_ZERO": "graphs.radial_common._ANGLE_ZERO",
    "graphs.radial._ANGLE_ZERO_PT": "graphs.radial_common._ANGLE_ZERO_PT",
    "graphs.radial._CATEGORY_MIN": "graphs.polar._CATEGORY_MIN",
    "graphs.radial._CENTRE_FRAC": "graphs.polar._CENTRE_FRAC",
    "graphs.radial._CENTRE_PT": "graphs.polar._CENTRE_PT",
    "graphs.radial._CIRCLE_LINES": "graphs.polar._CIRCLE_LINES",
    "graphs.radial._DEGREE_RE": "graphs.polar._DEGREE_RE",
    "graphs.radial._EDGE_SLACK": "graphs.radial_rows._EDGE_SLACK",
    "graphs.radial._LINE_MIN_FRAC": "graphs.radial_rows._LINE_MIN_FRAC",
    "graphs.radial._MERGE_PT": "graphs.radial_common._MERGE_PT",
    "graphs.radial._ON_AXIS_PT": "graphs.radial_common._ON_AXIS_PT",
    "graphs.radial._ON_MARK_PT": "graphs.radial_rows._ON_MARK_PT",
    "graphs.radial._ON_MARK_SHARE": "graphs.radial_rows._ON_MARK_SHARE",
    "graphs.radial._OUTER_EMS": "graphs.polar._OUTER_EMS",
    "graphs.radial._OUTER_IN": "graphs.polar._OUTER_IN",
    "graphs.radial._OUTLINE_SIZE": "graphs.radial_rows._OUTLINE_SIZE",
    "graphs.radial._PAR_EVEN": "graphs.parallel._PAR_EVEN",
    "graphs.radial._PAR_LABELS_MIN": "graphs.parallel._PAR_LABELS_MIN",
    "graphs.radial._PAR_MIN": "graphs.parallel._PAR_MIN",
    "graphs.radial._PAR_NAME_EMS": "graphs.parallel._PAR_NAME_EMS",
    "graphs.radial._PAR_SAME": "graphs.parallel._PAR_SAME",
    "graphs.radial._POLY_MAX": "graphs.polar._POLY_MAX",
    "graphs.radial._RADIAL_FIT": "graphs.polar._RADIAL_FIT",
    "graphs.radial._RADIAL_PAIR_EMS": "graphs.polar._RADIAL_PAIR_EMS",
    "graphs.radial._RADIAL_PAIR_FRAC": "graphs.polar._RADIAL_PAIR_FRAC",
    "graphs.radial._RADIAL_SHIFT_EMS": "graphs.polar._RADIAL_SHIFT_EMS",
    "graphs.radial._RING_CLOSE": "graphs.polar._RING_CLOSE",
    "graphs.radial._RING_EVEN_DEG": "graphs.polar._RING_EVEN_DEG",
    "graphs.radial._RING_MIN_PT": "graphs.polar._RING_MIN_PT",
    "graphs.radial._RING_ROUND": "graphs.polar._RING_ROUND",
    "graphs.radial._SAMPLE_LEVEL_EMS": "graphs.radial_rows._SAMPLE_LEVEL_EMS",
    "graphs.radial._SAMPLE_MAX_PT": "graphs.radial_rows._SAMPLE_MAX_PT",
    "graphs.radial._SAMPLE_TEXT_EMS": "graphs.radial_rows._SAMPLE_TEXT_EMS",
    "graphs.radial._SPOKE_END": "graphs.polar._SPOKE_END",
    "graphs.radial._SPOKE_REACH": "graphs.polar._SPOKE_REACH",
    "graphs.radial._SPOKE_SNAP_DEG": "graphs.polar._SPOKE_SNAP_DEG",
    "graphs.radial._TICK_LABEL_EMS": "graphs.ternary._TICK_LABEL_EMS",
    "graphs.radial._TICK_MAX_FRAC": "graphs.ternary._TICK_MAX_FRAC",
    "graphs.radial._TICK_ON_PT": "graphs.ternary._TICK_ON_PT",
    "graphs.radial._TRI_ALONG": "graphs.ternary._TRI_ALONG",
    "graphs.radial._TRI_LABELS_MIN": "graphs.ternary._TRI_LABELS_MIN",
    "graphs.radial._TRI_LABEL_EMS": "graphs.ternary._TRI_LABEL_EMS",
    "graphs.radial._TRI_LABEL_FRAC": "graphs.ternary._TRI_LABEL_FRAC",
    "graphs.radial._TRI_MIN_PT": "graphs.ternary._TRI_MIN_PT",
    "graphs.radial._TRI_SEG_MAX": "graphs.ternary._TRI_SEG_MAX",
    "graphs.radial._TRI_SIDES": "graphs.ternary._TRI_SIDES",
    "graphs.radial._WEDGE_CENTRE_PT": "graphs.radial_rows._WEDGE_CENTRE_PT",
    "graphs.radial._WEDGE_DEPTH": "graphs.radial_rows._WEDGE_DEPTH",
    "graphs.radial._WEDGE_MAX_DEG": "graphs.radial_rows._WEDGE_MAX_DEG",
    "graphs.radial._WEDGE_ROUND": "graphs.radial_rows._WEDGE_ROUND",
    "output.rows._EXP_SHARE": "output.row_values._EXP_SHARE",
    "output.rows._EXP_TEXT": "output.row_values._EXP_TEXT",
    "output.rows._MARKER_SHAPES": "output.row_values._MARKER_SHAPES",
    "output.rows._NUMERIC_CATEGORIES_MIN": "output.row_values._NUMERIC_CATEGORIES_MIN",
    "output.rows._NUMERIC_NOMINAL": "output.row_values._NUMERIC_NOMINAL",
    "output.rows._PLAIN_NUMBER": "output.row_values._PLAIN_NUMBER",
    "output.rows._RANGE_CACHE": "output.row_values._RANGE_CACHE",
    "output.rows._RANK_ORDERS": "output.row_values._RANK_ORDERS",
    "output.rows._RIDGE_DECIMALS": "output.row_values._RIDGE_DECIMALS",
    "output.rows._SLOTS_FILLED": "output.box_slots._SLOTS_FILLED",
    "output.rows._SLOTS_MIN": "output.box_slots._SLOTS_MIN",
    "output.rows._SLOT_CENTRE": "output.box_slots._SLOT_CENTRE",
    "output.rows._SLOT_TOL": "output.box_slots._SLOT_TOL",
    "output.rows._UNC_DIGITS": "output.row_values._UNC_DIGITS",
    "text.items._AM_PM_RE": "parse._AM_PM_RE",
    "text.items._BARE_PREFIX_RE": "parse._BARE_PREFIX_RE",
    "text.items._CENTURY_PIVOT": "parse._CENTURY_PIVOT",
    "text.items._CLOCK_RE": "parse._CLOCK_RE",
    "text.items._CURRENCY": "parse._CURRENCY",
    "text.items._DATES": "parse._DATES",
    "text.items._DATE_RES": "parse._DATE_RES",
    "text.items._DAY": "parse._DAY",
    "text.items._DAY_MONTH_RE": "parse._DAY_MONTH_RE",
    "text.items._DB_RE": "parse._DB_RE",
    "text.items._DEGREE_RE": "parse._DEGREE_RE",
    "text.items._DURATION": "parse._DURATION",
    "text.items._DURATION_RE": "parse._DURATION_RE",
    "text.items._FRACTION_RE": "parse._FRACTION_RE",
    "text.items._FULL_MONTHS": "parse._FULL_MONTHS",
    "text.items._MONTH_DAY_RE": "parse._MONTH_DAY_RE",
    "text.items._MONTH_MIN_LETTERS": "parse._MONTH_MIN_LETTERS",
    "text.items._MONTH_WORD": "parse._MONTH_WORD",
    "text.items._MONTH_YY_RE": "parse._MONTH_YY_RE",
    "text.items._NUMTXT_RE": "parse._NUMTXT_RE",
    "text.items._NUM_DAY_MONTH_RE": "parse._NUM_DAY_MONTH_RE",
    "text.items._ONE_MINUS_RE": "parse._ONE_MINUS_RE",
    "text.items._OTHER_POWER_RE": "parse._OTHER_POWER_RE",
    "text.items._PAIR_RE": "parse._PAIR_RE",
    "text.items._PI_RE": "parse._PI_RE",
    "text.items._RANGE_DASH_RE": "parse._RANGE_DASH_RE",
    "text.items._RANGE_ENDS_RE": "parse._RANGE_ENDS_RE",
    "text.items._RANGE_NUM": "parse._RANGE_NUM",
    "text.items._RANGE_OPEN_RE": "parse._RANGE_OPEN_RE",
    "text.items._RANGE_PLUS_RE": "parse._RANGE_PLUS_RE",
    "text.items._RANGE_UNIT": "parse._RANGE_UNIT",
    "text.items._SI_PREFIX": "parse._SI_PREFIX",
    "text.items._SI_RE": "parse._SI_RE",
    "text.items._SUFFIX": "parse._SUFFIX",
    "text.items._SUFFIX_RE": "parse._SUFFIX_RE",
    "text.items._TIME_AT_END_RE": "parse._TIME_AT_END_RE",
    "text.items._TIME_AT_START_RE": "parse._TIME_AT_START_RE",
    "text.items._VULGAR": "parse._VULGAR",
    "text.items._WORK": "parse._WORK",
    "text.items._WORK_UNIT": "parse._WORK_UNIT",
    "text.labels._BETWEEN_MIN": "text.tick_labels._BETWEEN_MIN",
    "text.labels._BETWEEN_NEARER": "text.tick_labels._BETWEEN_NEARER",
    "text.labels._ENDS_TURN_DEG": "text.tick_labels._ENDS_TURN_DEG",
    "text.labels._JOIN_CLOSER": "text.label_pieces._JOIN_CLOSER",
    "text.labels._JOIN_GAP_EMS": "text.label_pieces._JOIN_GAP_EMS",
    "text.labels._JOIN_LEVEL": "text.label_pieces._JOIN_LEVEL",
    "text.labels._JOIN_SIZE": "text.label_pieces._JOIN_SIZE",
    "text.labels._MONTH_ROW_FAR": "text.label_values._MONTH_ROW_FAR",
    "text.labels._MONTH_RUN_STEPS": "text.label_values._MONTH_RUN_STEPS",
    "text.labels._MULT_BELOW_EMS": "text.axis_notes._MULT_BELOW_EMS",
    "text.labels._MULT_LEVEL_EMS": "text.axis_notes._MULT_LEVEL_EMS",
    "text.labels._MULT_RE": "text.axis_notes._MULT_RE",
    "text.labels._MULT_REACH_EMS": "text.axis_notes._MULT_REACH_EMS",
    "text.labels._MULT_SIDE_EMS": "text.axis_notes._MULT_SIDE_EMS",
    "text.labels._OFFSET_RE": "text.axis_notes._OFFSET_RE",
    "text.labels._PAIR_AFTER_EMS": "text.tick_labels._PAIR_AFTER_EMS",
    "text.labels._PAIR_BEFORE_EMS": "text.tick_labels._PAIR_BEFORE_EMS",
    "text.labels._PAIR_ENDS_EMS": "text.tick_labels._PAIR_ENDS_EMS",
    "text.labels._PAIR_FAR_EMS": "text.tick_labels._PAIR_FAR_EMS",
    "text.labels._PAIR_GAP_COST": "text.tick_labels._PAIR_GAP_COST",
    "text.labels._PAIR_LIMIT": "text.tick_labels._PAIR_LIMIT",
    "text.labels._PAIR_LOOSE_EMS": "text.tick_labels._PAIR_LOOSE_EMS",
    "text.labels._PAIR_REACH_EMS": "text.tick_labels._PAIR_REACH_EMS",
    "text.labels._PIECE_GAP_EMS": "text.label_pieces._PIECE_GAP_EMS",
    "text.labels._PIECE_LEVEL_EMS": "text.label_pieces._PIECE_LEVEL_EMS",
    "text.labels._PIECE_SIZE": "text.label_pieces._PIECE_SIZE",
    "text.labels._SIDEWAYS_DEG": "text.tick_labels._SIDEWAYS_DEG",
    "text.labels._SLANT_DEG": "text.tick_labels._SLANT_DEG",
    "text.labels._SPLIT_OFF": "text.label_pieces._SPLIT_OFF",
    "text.labels._SPLIT_REACH": "text.label_pieces._SPLIT_REACH",
    "text.labels._YEAR_MAX": "text.label_values._YEAR_MAX",
    "text.labels._YEAR_MIN": "text.label_values._YEAR_MIN",
    "read.styles._DIAMONDS_MIN": "producers.styles._DIAMONDS_MIN",
    "read.styles._LEAST_SCORE": "producers.styles._LEAST_SCORE",
    "read.styles._MARGIN_X": "producers.styles._MARGIN_X",
    "read.styles._MARGIN_Y": "producers.styles._MARGIN_Y",
    "read.styles._MATLAB_WEIGHT": "producers.styles._MATLAB_WEIGHT",
    "read.styles._SHARE": "producers.styles._SHARE",
    "read.styles._SPECIAL_SHARE": "producers.styles._SPECIAL_SHARE",
    "read.styles._STRONG": "producers.styles._STRONG",
    "read.styles._WEAK": "producers.styles._WEAK",
    "read.tools._GRAPH_MARGIN": "producers.recorded._GRAPH_MARGIN",
    "read.tools._UNIT_FRAC": "producers.recorded._UNIT_FRAC",
    "charts.colourbar._PNG_PREDICTORS": "read.images._PNG_PREDICTORS",
    "charts.colourbar._STRIP_EVEN": "read.images._STRIP_EVEN",
    "graphs.lookup._UPRIGHT_DEG": "geometry._UPRIGHT_DEG",
    "marks.fragments._DISC_AREA_MAX": "normalise.discs._DISC_AREA_MAX",
    "marks.fragments._DISC_AREA_MIN": "normalise.discs._DISC_AREA_MIN",
    "marks.fragments._DISC_POLYGON": "shapes._DISC_POLYGON",
    "marks.fragments._DISC_ROUND": "normalise.discs._DISC_ROUND",
    "marks.fragments._STRIP_PIECES_MIN": "normalise.discs._STRIP_PIECES_MIN",
    "marks.fragments._STRIP_PIECE_MAX_CORNERS": "normalise.discs._STRIP_PIECE_MAX_CORNERS",
    "marks.fragments._STRIP_PIECE_MAX_PT": "normalise.discs._STRIP_PIECE_MAX_PT",
    "marks.fragments._STRIP_PIECE_MIN_CORNERS": "normalise.discs._STRIP_PIECE_MIN_CORNERS",
    "marks.image_marks._ROW_SAMPLES": "read.images._ROW_SAMPLES",
    "marks.image_marks._ROW_UNEVEN": "read.images._ROW_UNEVEN",
    "marks.image_marks._WHITE": "read.images._WHITE",
    "marks.symbols._CIRCLE_ARCS": "shapes._CIRCLE_ARCS",
    "marks.symbols._CIRCLE_FIT": "shapes._CIRCLE_FIT",
    "marks.symbols._CLOSED_FRAC": "shapes._CLOSED_FRAC",
    "marks.symbols._DIAMOND_TIP_FRAC": "shapes._DIAMOND_TIP_FRAC",
    "marks.symbols._DOT_CORNERS": "shapes._DOT_CORNERS",
    "marks.symbols._DOT_MAX_PT": "shapes._DOT_MAX_PT",
    "marks.symbols._DOT_ROUGH_HI": "shapes._DOT_ROUGH_HI",
    "marks.symbols._DOT_ROUGH_LO": "shapes._DOT_ROUGH_LO",
    "marks.symbols._ELONGATED": "shapes._ELONGATED",
    "marks.symbols._EQUILATERAL_HI": "shapes._EQUILATERAL_HI",
    "marks.symbols._EQUILATERAL_LO": "shapes._EQUILATERAL_LO",
    "marks.symbols._FLAT_STEPS": "shapes._FLAT_STEPS",
    "marks.symbols._OCTAGON": "shapes._OCTAGON",
    "marks.symbols._RAYS_EVEN": "shapes._RAYS_EVEN",
    "marks.symbols._RAYS_MIN": "shapes._RAYS_MIN",
    "marks.symbols._RECT_ASPECT": "shapes._RECT_ASPECT",
    "marks.symbols._RING_EVEN": "shapes._RING_EVEN",
    "marks.symbols._RING_INNER_FRAC": "shapes._RING_INNER_FRAC",
    "marks.symbols._RING_MIN_INNER": "shapes._RING_MIN_INNER",
    "marks.symbols._RING_OUTER": "shapes._RING_OUTER",
    "marks.symbols._ROUND_POLYGON": "shapes._ROUND_POLYGON",
    "marks.symbols._ROUND_RECT_ARCS": "shapes._ROUND_RECT_ARCS",
    "marks.symbols._ROUND_RECT_LINES": "shapes._ROUND_RECT_LINES",
    "marks.symbols._SQUARE_ASPECT": "shapes._SQUARE_ASPECT",
    "marks.symbols._SQUASHED_ASPECT": "shapes._SQUASHED_ASPECT",
    "marks.symbols._SYMMETRIC_MAX": "shapes._SYMMETRIC_MAX",
    "marks.symbols._SYMMETRIC_MIN": "shapes._SYMMETRIC_MIN",
    "marks.symbols._SYMMETRY_TOL": "shapes._SYMMETRY_TOL",
    "marks.symbols._THIN_ELONGATED": "shapes._THIN_ELONGATED",
    "marks.symbols._TIE_CORNER_FRAC": "shapes._TIE_CORNER_FRAC",
    "marks.symbols._TURNED_EQUAL": "shapes._TURNED_EQUAL",
    "marks.symbols._VERTEX_SAME_FRAC": "shapes._VERTEX_SAME_FRAC",
    "marks.symbols._VERTEX_TIDY_FILL": "shapes._VERTEX_TIDY_FILL",
    "marks.symbols._VERTEX_TIDY_FRAC": "shapes._VERTEX_TIDY_FRAC",
    "marks.symbols._VERTEX_TIDY_MAX": "shapes._VERTEX_TIDY_MAX",
    "naming.legend.common._SAMPLE_LEVEL_PT": "charts.line_legend._SAMPLE_LEVEL_PT",
    "naming.legend.common._SAMPLE_MAX_PT": "charts.line_legend._SAMPLE_MAX_PT",
    "naming.legend.lines._BAND_ASPECT": "charts.line_legend._BAND_ASPECT",
    "naming.legend.lines._BAND_MAX_PT": "charts.line_legend._BAND_MAX_PT",
    "naming.legend.lines._BAND_MIN_PT": "charts.line_legend._BAND_MIN_PT",
    "naming.legend.lines._DASH_FILL_PT": "charts.line_legend._DASH_FILL_PT",
    "naming.legend.lines._DASH_MAX_PT": "charts.line_legend._DASH_MAX_PT",
    "naming.legend.lines._GRAPH_REACH_FRAC": "charts.line_legend._GRAPH_REACH_FRAC",
    "naming.legend.lines._LINE_LABEL_AFTER_EMS": "charts.line_legend._LINE_LABEL_AFTER_EMS",
    "naming.legend.lines._LINE_LABEL_LEVEL_EMS": "charts.line_legend._LINE_LABEL_LEVEL_EMS",
    "naming.legend.lines._ROW_GAP_PT": "charts.line_legend._ROW_GAP_PT",
    "naming.legend.lines._ROW_LEVEL_PT": "charts.line_legend._ROW_LEVEL_PT",
    "naming.legend.lines._SAMPLE_SEGS": "charts.line_legend._SAMPLE_SEGS",
    "naming.legend.lines._SHORT_DASH_PT": "charts.line_legend._SHORT_DASH_PT",
    "naming.legend.lines._SOLID_MIN_PT": "charts.line_legend._SOLID_MIN_PT",
    "naming.legend.lines._STROKED_DASH_PT": "charts.line_legend._STROKED_DASH_PT",
    "naming.legend.lines._STROKED_GAP_PT": "charts.line_legend._STROKED_GAP_PT",
    "naming.legend.lines._TEXT_SAMPLE_MIN": "charts.line_legend._TEXT_SAMPLE_MIN",
    # (2026-12-11: the normalisation layer, normalise/, and parse moved out of
    # text/ and shapes; claude/restructure-2026-12-11.md)
    "shapes._DISC_AREA_MAX": "normalise.discs._DISC_AREA_MAX",
    "shapes._DISC_AREA_MIN": "normalise.discs._DISC_AREA_MIN",
    "shapes._DISC_ROUND": "normalise.discs._DISC_ROUND",
    "shapes._HALF_HI": "normalise.discs._HALF_HI",
    "shapes._HALF_LO": "normalise.discs._HALF_LO",
    "shapes._HALF_SAME": "normalise.discs._HALF_SAME",
    "shapes._ROW_PIECE_MAX_PT": "normalise.discs._ROW_PIECE_MAX_PT",
    "shapes._ROW_ROWS_MIN": "normalise.discs._ROW_ROWS_MIN",
    "shapes._ROW_STEP_HI": "normalise.discs._ROW_STEP_HI",
    "shapes._ROW_STEP_LO": "normalise.discs._ROW_STEP_LO",
    "shapes._ROW_WIDTH_PT": "normalise.discs._ROW_WIDTH_PT",
    "shapes._STRIP_PIECES_MIN": "normalise.discs._STRIP_PIECES_MIN",
    "shapes._STRIP_PIECE_MAX_CORNERS": "normalise.discs._STRIP_PIECE_MAX_CORNERS",
    "shapes._STRIP_PIECE_MAX_PT": "normalise.discs._STRIP_PIECE_MAX_PT",
    "shapes._STRIP_PIECE_MIN_CORNERS": "normalise.discs._STRIP_PIECE_MIN_CORNERS",
    "text.items._ACROSS_EMS": "normalise.words._ACROSS_EMS",
    "text.items._CLIP_SLACK_PT": "normalise.drawn_numbers._CLIP_SLACK_PT",
    "text.items._DASH_ALIKE_PT": "normalise.drawn_numbers._DASH_ALIKE_PT",
    "text.items._DASH_ROW_GAP_PT": "normalise.drawn_numbers._DASH_ROW_GAP_PT",
    "text.items._DATE_DASH_EMS": "normalise.drawn_numbers._DATE_DASH_EMS",
    "text.items._DATE_GAP_EMS": "normalise.drawn_numbers._DATE_GAP_EMS",
    "text.items._DATE_LEVEL_FRAC": "normalise.drawn_numbers._DATE_LEVEL_FRAC",
    "text.items._DATE_MID_FRAC": "normalise.drawn_numbers._DATE_MID_FRAC",
    "text.items._EXP_AFTER_EMS": "normalise.drawn_numbers._EXP_AFTER_EMS",
    "text.items._EXP_BASE_MAX": "normalise.drawn_numbers._EXP_BASE_MAX",
    "text.items._EXP_BEFORE_EMS": "normalise.drawn_numbers._EXP_BEFORE_EMS",
    "text.items._MILLI_LINE_EMS": "producers.habits.spice._MILLI_LINE_EMS",
    "text.items._MILLI_MIN": "producers.habits.spice._MILLI_MIN",
    "text.items._MINUS_ASPECT": "normalise.drawn_numbers._MINUS_ASPECT",
    "text.items._MINUS_BEFORE_EMS": "normalise.drawn_numbers._MINUS_BEFORE_EMS",
    "text.items._MINUS_CELL_PT": "normalise.drawn_numbers._MINUS_CELL_PT",
    "text.items._MINUS_HI_EMS": "normalise.drawn_numbers._MINUS_HI_EMS",
    "text.items._MINUS_LO_EMS": "normalise.drawn_numbers._MINUS_LO_EMS",
    "text.items._MINUS_MAX_H": "normalise.drawn_numbers._MINUS_MAX_H",
    "text.items._MINUS_MAX_W": "normalise.drawn_numbers._MINUS_MAX_W",
    "text.items._MINUS_OVERLAP_EMS": "normalise.drawn_numbers._MINUS_OVERLAP_EMS",
    "text.items._ON_RULE_PT": "normalise.drawn_numbers._ON_RULE_PT",
    "text.items._REPEAT_EMS": "normalise.occlusion._REPEAT_EMS",
    "text.items._RULE_AXIS_PT": "normalise.drawn_numbers._RULE_AXIS_PT",
    "text.items._RULE_MIN_PT": "normalise.drawn_numbers._RULE_MIN_PT",
    "text.items._RULE_ROW_PT": "normalise.drawn_numbers._RULE_ROW_PT",
    "text.items._SAME_DIRECTION": "normalise.words._SAME_DIRECTION",
    "text.items._SAME_SIZE_FRAC": "normalise.words._SAME_SIZE_FRAC",
    "text.items._SIGN_GAP_EMS": "normalise.words._SIGN_GAP_EMS",
    "text.items._SMALLCAP_HI": "normalise.words._SMALLCAP_HI",
    "text.items._SMALLCAP_LO": "normalise.words._SMALLCAP_LO",
    "text.items._SPACED_GAP_EMS": "normalise.words._SPACED_GAP_EMS",
    "text.items._SUB_DROP_HI": "normalise.words._SUB_DROP_HI",
    "text.items._SUB_DROP_LO": "normalise.words._SUB_DROP_LO",
    "text.items._SUB_GAP_EMS": "normalise.words._SUB_GAP_EMS",
    "text.items._SUB_MAX": "normalise.words._SUB_MAX",
    "text.items._SUPER_GAP_EMS": "normalise.words._SUPER_GAP_EMS",
    "text.items._SUPER_MAX": "normalise.words._SUPER_MAX",
    "text.items._SUPER_RAISE_HI": "normalise.words._SUPER_RAISE_HI",
    "text.items._SUPER_RAISE_LO": "normalise.words._SUPER_RAISE_LO",
    "text.items._UPRIGHT_DEG": "normalise.words._UPRIGHT_DEG",
    "text.items._UP_SAME_EMS": "normalise.words._UP_SAME_EMS",
    "text.items._WIDE_GAP_EMS": "normalise.words._WIDE_GAP_EMS",
    "text.items._WORD_GAP_EMS": "normalise.words._WORD_GAP_EMS",
    "text.normalise._FRAC_ALIGN_EMS": "normalise.drawn_numbers._FRAC_ALIGN_EMS",
    "text.normalise._FRAC_BAR_EMS": "normalise.drawn_numbers._FRAC_BAR_EMS",
    "text.normalise._FRAC_GAP_EMS": "normalise.drawn_numbers._FRAC_GAP_EMS",
    "text.normalise._FRAC_STEP_HI": "normalise.drawn_numbers._FRAC_STEP_HI",
    "text.normalise._FRAC_STEP_LO": "normalise.drawn_numbers._FRAC_STEP_LO",
    "text.normalise._HALO_COVER_H": "normalise.occlusion._HALO_COVER_H",
    "text.normalise._HALO_COVER_W": "normalise.occlusion._HALO_COVER_W",
    "text.normalise._HALO_REACH_EMS": "normalise.occlusion._HALO_REACH_EMS",
    "text.normalise._MARKER_MAX_PT": "normalise.fill_stroke._MARKER_MAX_PT",
    "text.normalise._SAME_OUTLINE_PT": "normalise.fill_stroke._SAME_OUTLINE_PT",
    "text.occlusion._CLIP_SLACK_PT": "normalise.occlusion._CLIP_SLACK_PT",
    "text.occlusion._COVER_CELL_PT": "normalise.occlusion._COVER_CELL_PT",
    "text.occlusion._COVER_MIN_PT": "normalise.occlusion._COVER_MIN_PT",
    "text.occlusion._GLYPH_GAP_EMS": "normalise.occlusion._GLYPH_GAP_EMS",
    "text.occlusion._WINDOW_SLACK_PT": "normalise.occlusion._WINDOW_SLACK_PT",
    "text.outlined_text._PAGE_ROT_MARGIN": "normalise.outlined_text._PAGE_ROT_MARGIN",
    "text.outlined_text._VOTE_MARGIN": "normalise.outlined_text._VOTE_MARGIN",
    "text.outlined_text._VOTE_MIN": "normalise.outlined_text._VOTE_MIN",
    "text.outlined_text.blobs._BLOB_COLUMN": "normalise.outlined_text.blobs._BLOB_COLUMN",
    "text.outlined_text.blobs._BLOB_GLYPH_FRAC": "normalise.outlined_text.blobs._BLOB_GLYPH_FRAC",
    "text.outlined_text.blobs._BLOB_LINE": "normalise.outlined_text.blobs._BLOB_LINE",
    "text.outlined_text.blobs._BLOB_MAX": "normalise.outlined_text.blobs._BLOB_MAX",
    "text.outlined_text.blobs._BLOB_MIN_PT": "normalise.outlined_text.blobs._BLOB_MIN_PT",
    "text.outlined_text.blobs._BLOB_ROW_ALIGN": "normalise.outlined_text.blobs._BLOB_ROW_ALIGN",
    "text.outlined_text.blobs._BLOB_ROW_GAP": "normalise.outlined_text.blobs._BLOB_ROW_GAP",
    "text.outlined_text.common._CAP_HEIGHT": "normalise.outlined_text.common._CAP_HEIGHT",
    "text.outlined_text.common._READ_QUALITY": "normalise.outlined_text.common._READ_QUALITY",
    "text.outlined_text.common._WORD_MAX": "normalise.outlined_text.common._WORD_MAX",
    "text.outlined_text.digits._ASPECT_PENALTY": "normalise.outlined_text.digits._ASPECT_PENALTY",
    "text.outlined_text.digits._BASE_FRAC": "normalise.outlined_text.digits._BASE_FRAC",
    "text.outlined_text.digits._COMMA_ASPECT": "normalise.outlined_text.digits._COMMA_ASPECT",
    "text.outlined_text.digits._DASH_ASPECT": "normalise.outlined_text.digits._DASH_ASPECT",
    "text.outlined_text.digits._DASH_MID_FRAC": "normalise.outlined_text.digits._DASH_MID_FRAC",
    "text.outlined_text.digits._DEGREE_ASPECT_HI": "normalise.outlined_text.digits._DEGREE_ASPECT_HI",
    "text.outlined_text.digits._DEGREE_ASPECT_LO": "normalise.outlined_text.digits._DEGREE_ASPECT_LO",
    "text.outlined_text.digits._DOT_MID_FRAC": "normalise.outlined_text.digits._DOT_MID_FRAC",
    "text.outlined_text.digits._ENOT_DASH_HI": "normalise.outlined_text.digits._ENOT_DASH_HI",
    "text.outlined_text.digits._ENOT_DASH_LO": "normalise.outlined_text.digits._ENOT_DASH_LO",
    "text.outlined_text.digits._ENOT_GAP_FRAC": "normalise.outlined_text.digits._ENOT_GAP_FRAC",
    "text.outlined_text.digits._ENOT_LEVEL_FRAC": "normalise.outlined_text.digits._ENOT_LEVEL_FRAC",
    "text.outlined_text.digits._EXP_DASH_FRAC": "normalise.outlined_text.digits._EXP_DASH_FRAC",
    "text.outlined_text.digits._EXP_DASH_LOW_FRAC": "normalise.outlined_text.digits._EXP_DASH_LOW_FRAC",
    "text.outlined_text.digits._EXP_GAP_FRAC": "normalise.outlined_text.digits._EXP_GAP_FRAC",
    "text.outlined_text.digits._EXP_HIGH_FRAC": "normalise.outlined_text.digits._EXP_HIGH_FRAC",
    "text.outlined_text.digits._EXP_MAX_FRAC": "normalise.outlined_text.digits._EXP_MAX_FRAC",
    "text.outlined_text.digits._EXP_MINUS_MAX_FRAC": "normalise.outlined_text.digits._EXP_MINUS_MAX_FRAC",
    "text.outlined_text.digits._EXP_MINUS_MID_FRAC": "normalise.outlined_text.digits._EXP_MINUS_MID_FRAC",
    "text.outlined_text.digits._EXP_MIN_FRAC": "normalise.outlined_text.digits._EXP_MIN_FRAC",
    "text.outlined_text.digits._EXP_RAISE_FRAC": "normalise.outlined_text.digits._EXP_RAISE_FRAC",
    "text.outlined_text.digits._EXP_TOP_FRAC": "normalise.outlined_text.digits._EXP_TOP_FRAC",
    "text.outlined_text.digits._E_BOTTOM_FRAC": "normalise.outlined_text.digits._E_BOTTOM_FRAC",
    "text.outlined_text.digits._E_MIN_FRAC": "normalise.outlined_text.digits._E_MIN_FRAC",
    "text.outlined_text.digits._GLYPH_OVERLAP": "normalise.outlined_text.digits._GLYPH_OVERLAP",
    "text.outlined_text.digits._LEAD_GAP_FRAC": "normalise.outlined_text.digits._LEAD_GAP_FRAC",
    "text.outlined_text.digits._LEAD_HI_FRAC": "normalise.outlined_text.digits._LEAD_HI_FRAC",
    "text.outlined_text.digits._LEAD_LO_FRAC": "normalise.outlined_text.digits._LEAD_LO_FRAC",
    "text.outlined_text.digits._LEAD_MAX_H_FRAC": "normalise.outlined_text.digits._LEAD_MAX_H_FRAC",
    "text.outlined_text.digits._LEAD_MAX_W_FRAC": "normalise.outlined_text.digits._LEAD_MAX_W_FRAC",
    "text.outlined_text.digits._LEAD_MIN_W_FRAC": "normalise.outlined_text.digits._LEAD_MIN_W_FRAC",
    "text.outlined_text.digits._LINE_PLAIN": "normalise.outlined_text.digits._LINE_PLAIN",
    "text.outlined_text.digits._LINE_SPLIT": "normalise.outlined_text.digits._LINE_SPLIT",
    "text.outlined_text.digits._MIN_WORD": "normalise.outlined_text.digits._MIN_WORD",
    "text.outlined_text.digits._ONE_ASPECT": "normalise.outlined_text.digits._ONE_ASPECT",
    "text.outlined_text.digits._ONE_QUALITY": "normalise.outlined_text.digits._ONE_QUALITY",
    "text.outlined_text.digits._PERCENT_MIN": "normalise.outlined_text.digits._PERCENT_MIN",
    "text.outlined_text.digits._PLUS_ARM_FRAC": "normalise.outlined_text.digits._PLUS_ARM_FRAC",
    "text.outlined_text.digits._PLUS_BOTTOM_FRAC": "normalise.outlined_text.digits._PLUS_BOTTOM_FRAC",
    "text.outlined_text.digits._PLUS_END_FRAC": "normalise.outlined_text.digits._PLUS_END_FRAC",
    "text.outlined_text.digits._PLUS_MID_HI": "normalise.outlined_text.digits._PLUS_MID_HI",
    "text.outlined_text.digits._PLUS_MID_LO": "normalise.outlined_text.digits._PLUS_MID_LO",
    "text.outlined_text.digits._PLUS_MIN_CORNERS": "normalise.outlined_text.digits._PLUS_MIN_CORNERS",
    "text.outlined_text.digits._PLUS_MIN_FRAC": "normalise.outlined_text.digits._PLUS_MIN_FRAC",
    "text.outlined_text.digits._PLUS_QUALITY": "normalise.outlined_text.digits._PLUS_QUALITY",
    "text.outlined_text.digits._RAISED_MAX_FRAC": "normalise.outlined_text.digits._RAISED_MAX_FRAC",
    "text.outlined_text.digits._RAISED_MID_FRAC": "normalise.outlined_text.digits._RAISED_MID_FRAC",
    "text.outlined_text.digits._RING_HI": "normalise.outlined_text.digits._RING_HI",
    "text.outlined_text.digits._RING_LO": "normalise.outlined_text.digits._RING_LO",
    "text.outlined_text.digits._SHORT_GLYPH_FRAC": "normalise.outlined_text.digits._SHORT_GLYPH_FRAC",
    "text.outlined_text.digits._SLASH_FRAC": "normalise.outlined_text.digits._SLASH_FRAC",
    "text.outlined_text.digits._SMALL_GLYPH_FRAC": "normalise.outlined_text.digits._SMALL_GLYPH_FRAC",
    "text.outlined_text.digits._SOLID_BAR_FRAC": "normalise.outlined_text.digits._SOLID_BAR_FRAC",
    "text.outlined_text.digits._SPLIT_EXP_FRAC": "normalise.outlined_text.digits._SPLIT_EXP_FRAC",
    "text.outlined_text.digits._SQUARE_HI": "normalise.outlined_text.digits._SQUARE_HI",
    "text.outlined_text.digits._SQUARE_LO": "normalise.outlined_text.digits._SQUARE_LO",
    "text.outlined_text.digits._SUPERSAMPLE": "normalise.outlined_text.digits._SUPERSAMPLE",
    "text.outlined_text.glyphs._BAR_LETTER_HI": "normalise.outlined_text.glyphs._BAR_LETTER_HI",
    "text.outlined_text.glyphs._BAR_LETTER_MAX_PT": "normalise.outlined_text.glyphs._BAR_LETTER_MAX_PT",
    "text.outlined_text.glyphs._BAR_LEVEL_FRAC": "normalise.outlined_text.glyphs._BAR_LEVEL_FRAC",
    "text.outlined_text.glyphs._BAR_REACH_FRAC": "normalise.outlined_text.glyphs._BAR_REACH_FRAC",
    "text.outlined_text.glyphs._BAR_TALL": "normalise.outlined_text.glyphs._BAR_TALL",
    "text.outlined_text.glyphs._BOXY_MIN_PT": "normalise.outlined_text.glyphs._BOXY_MIN_PT",
    "text.outlined_text.glyphs._BOXY_RATIO": "normalise.outlined_text.glyphs._BOXY_RATIO",
    "text.outlined_text.glyphs._DOT_CELL_STEMS": "normalise.outlined_text.glyphs._DOT_CELL_STEMS",
    "text.outlined_text.glyphs._DOT_CENTRE_SIZES": "normalise.outlined_text.glyphs._DOT_CENTRE_SIZES",
    "text.outlined_text.glyphs._DOT_GAP_SIZES": "normalise.outlined_text.glyphs._DOT_GAP_SIZES",
    "text.outlined_text.glyphs._DOT_REACH_SIZES": "normalise.outlined_text.glyphs._DOT_REACH_SIZES",
    "text.outlined_text.glyphs._EMPTY_MIN_PT": "normalise.outlined_text.glyphs._EMPTY_MIN_PT",
    "text.outlined_text.glyphs._GLYPH_MAX_PT": "normalise.outlined_text.glyphs._GLYPH_MAX_PT",
    "text.outlined_text.glyphs._OVERLAP_FRAC": "normalise.outlined_text.glyphs._OVERLAP_FRAC",
    "text.outlined_text.glyphs._OVERLAP_MAX_WORD": "normalise.outlined_text.glyphs._OVERLAP_MAX_WORD",
    "text.outlined_text.glyphs._OVERLAP_REACH_PT": "normalise.outlined_text.glyphs._OVERLAP_REACH_PT",
    "text.outlined_text.glyphs._RECT_FILL": "normalise.outlined_text.glyphs._RECT_FILL",
    "text.outlined_text.glyphs._ROUND_ASPECT": "normalise.outlined_text.glyphs._ROUND_ASPECT",
    "text.outlined_text.glyphs._ROUND_CURVES": "normalise.outlined_text.glyphs._ROUND_CURVES",
    "text.outlined_text.glyphs._STEM_TALL": "normalise.outlined_text.glyphs._STEM_TALL",
    "text.outlined_text.glyphs._STEM_THIN": "normalise.outlined_text.glyphs._STEM_THIN",
    "text.outlined_text.slanted._ALIKE_PT": "normalise.outlined_text.slanted._ALIKE_PT",
    "text.outlined_text.slanted._RUN_MIN": "normalise.outlined_text.slanted._RUN_MIN",
    "text.outlined_text.slanted._SLANT_HI": "normalise.outlined_text.slanted._SLANT_HI",
    "text.outlined_text.slanted._SLANT_LO": "normalise.outlined_text.slanted._SLANT_LO",
    "text.outlined_text.slanted._SNAP_DEG": "normalise.outlined_text.slanted._SNAP_DEG",
    "text.outlined_text.slanted._SNAP_STEP": "normalise.outlined_text.slanted._SNAP_STEP",
    "text.outlined_text.slanted._STEP_PATHS": "normalise.outlined_text.slanted._STEP_PATHS",
    "text.outlined_text.slanted._STEP_SIZES": "normalise.outlined_text.slanted._STEP_SIZES",
    "text.outlined_text.words._CAPITAL_SLACK": "normalise.outlined_text.words._CAPITAL_SLACK",
    "text.outlined_text.words._COLUMN_ALIGN": "normalise.outlined_text.words._COLUMN_ALIGN",
    "text.outlined_text.words._COLUMN_EVEN": "normalise.outlined_text.words._COLUMN_EVEN",
    "text.outlined_text.words._COLUMN_MIN": "normalise.outlined_text.words._COLUMN_MIN",
    "text.outlined_text.words._CROWDED": "normalise.outlined_text.words._CROWDED",
    "text.outlined_text.words._LINES_GAP_FRAC": "normalise.outlined_text.words._LINES_GAP_FRAC",
    "text.outlined_text.words._LINES_HEIGHT_FRAC": "normalise.outlined_text.words._LINES_HEIGHT_FRAC",
    "text.outlined_text.words._LINES_MIN": "normalise.outlined_text.words._LINES_MIN",
    "text.outlined_text.words._LINES_MIN_PT": "normalise.outlined_text.words._LINES_MIN_PT",
    "text.outlined_text.words._LINES_OVERLAP": "normalise.outlined_text.words._LINES_OVERLAP",
    "text.outlined_text.words._LONE_CELL_PT": "normalise.outlined_text.words._LONE_CELL_PT",
    "text.outlined_text.words._LONE_CROWD": "normalise.outlined_text.words._LONE_CROWD",
    "text.outlined_text.words._LONE_LEVEL": "normalise.outlined_text.words._LONE_LEVEL",
    "text.outlined_text.words._LONE_NEXT_MIN": "normalise.outlined_text.words._LONE_NEXT_MIN",
    "text.outlined_text.words._MARKERLIKE_MAX": "normalise.outlined_text.words._MARKERLIKE_MAX",
    "text.outlined_text.words._SINGLE_SPAN": "normalise.outlined_text.words._SINGLE_SPAN",
    "text.outlined_text.words._SPLIT_MAX": "normalise.outlined_text.words._SPLIT_MAX",
    "text.outlined_text.words._SPLIT_REACH": "normalise.outlined_text.words._SPLIT_REACH",
    "text.parse._CENTURY_PIVOT": "parse._CENTURY_PIVOT",
    "text.parse._DAY": "parse._DAY",
    "text.parse._MONTH_MIN_LETTERS": "parse._MONTH_MIN_LETTERS",
    # (2026-12-11, claude/restructure-2026-12-11.md: the habits of single programs moved to producers/habits/)
    "normalise.words._MILLI_RE": "producers.habits.spice._MILLI_RE",
    "normalise.words._MILLI_MIN": "producers.habits.spice._MILLI_MIN",
    "normalise.words._MILLI_LINE_EMS": "producers.habits.spice._MILLI_LINE_EMS",
    "graphs.panels._PANELS_MIN": "producers.habits.r._PANELS_MIN",
    "graphs.panels._PANEL_COVER_PT": "producers.habits.r._PANEL_COVER_PT",
    "graphs.panels._PANEL_OVERLAP": "producers.habits.r._PANEL_OVERLAP",
    "graphs.panels._PANEL_BOX_PT": "producers.habits.r._PANEL_BOX_PT",
    "graphs.panels._STRIP_LIGHT_SUM": "producers.habits.r._STRIP_LIGHT_SUM",
    "graphs.panels._STRIP_MAX_FRAC": "producers.habits.r._STRIP_MAX_FRAC",
    "graphs.panels._OPEN_END_PT": "producers.habits.r._OPEN_END_PT",
    "graphs.panels._SET_APART_PT": "producers.habits.r._SET_APART_PT",
    "scales._SYMLOG_MIN": "producers.habits.matplotlib._SYMLOG_MIN",
    "scales._SYMLOG_MIN_PLAIN": "producers.habits.matplotlib._SYMLOG_MIN_PLAIN",
    "scales._SYMLOG_REFINE": "producers.habits.matplotlib._SYMLOG_REFINE",
    "scales._SYMLOG_EXACT": "producers.habits.matplotlib._SYMLOG_EXACT",
    "scales._SYMLOG_GAIN": "producers.habits.matplotlib._SYMLOG_GAIN",
    "scales._SYMLOG_GRID": "producers.habits.matplotlib._SYMLOG_GRID",
    "scales._SYMLOG_ZERO": "producers.habits.matplotlib._SYMLOG_ZERO",
    "axes.ticks._MIRROR_PT": "producers.habits.gnuplot._MIRROR_PT",
    "axes.build._LOW_LABEL_LINE_PT": "producers.habits.excel._LOW_LABEL_LINE_PT",
    "axes.build._LOW_LABEL_DROP_PT": "producers.habits.excel._LOW_LABEL_DROP_PT",
}


def resolve(key: Any, cat: Any) -> Any:
    """The catalogue entry for "name" or "module.name" (None when unknown;
    ValueError when a bare name is set in several modules).  A module name
    from before a move (MOVED) is read as the new one."""
    key = MOVED.get(key.removeprefix("pdfpoints."), key)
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
