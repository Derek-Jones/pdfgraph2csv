"""The case index: which functions of pdfpoints each test case runs, and
which of them decide something there (return something not None, False,
0 or empty), so that a change can be tested first on the cases it can
change (tests/run_tests.sh --index and --changed).

  case_index.py merge RESULTS NAMES INDEX
      gather the calls written by a run with --index (RESULTS/calls/N/*.json,
      devtools/calls.py; NAMES: lines "N<tab>case name") into INDEX
      (tests/.index.json), replacing the cases run
  case_index.py names INDEX
      the cases the index knows, one a line
  case_index.py select INDEX [REV]
      the functions changed since REV (default HEAD: the work not yet
      committed, as git diff shows it) and the cases they touch, as lines
      "TIER<tab>case name": 1, a changed function decided something in
      the case; 2, it ran there.  A line "ALL" when the changes cannot be
      told apart by function (no index, or the program's own script
      changed); the changed functions go to stderr.

  case_index.py rank INDEX REV TIMES FRAGILE SECONDS
      the cases REV's changes touch (as select gives them), the best for
      SECONDS of running, best first, one a line (tests/run_tests.sh
      --budget): see rank()
  case_index.py broke FAILED FRAGILE
      count the cases named in FAILED (tests/.failed) in FRAGILE
      (tests/fragile.txt: "times broken<tab>case name")

A changed function is the innermost def round a changed line, in the new
file or the old one; a changed line outside any function (a threshold
constant, an import, a class's field) changes every function of the
module that names what the line assigns, and of the others too for a
constant or a class.  A case whose block in cases.txt, PDF or expected
files changed is touched as well (tier 1).  INDEX missing: the one kept in
git, tests/case-index.json.gz, is read.
"""

from __future__ import annotations

import ast
import glob
import gzip
import json
import os
import re
import subprocess
import sys
from typing import Any

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def _load(index_file: str) -> tuple[list[str], dict[str, dict[str, set[str]]]]:
    """The index as (functions, {case: {"called": set, "fired": set}}).
    On disk each case's sets are bit masks over the function list, in hex
    (the index of 644 cases: 0.6 MB, not 58 as name lists)."""
    raw = _raw(index_file)
    funcs = raw.get("functions", [])
    out = {}
    for name, rec in raw.get("cases", {}).items():
        out[name] = {k: {funcs[i] for i in range(len(funcs)) if int(rec.get(k, "0") or "0", 16) >> i & 1}
                     for k in ("called", "fired")}
    return funcs, out


def _store(index_file: str, cases: dict[str, dict[str, set[str]]]) -> None:
    funcs = sorted({f for rec in cases.values() for k in ("called", "fired") for f in rec[k]})
    at = {f: i for i, f in enumerate(funcs)}

    def mask(names: set[str]) -> str:
        m = 0
        for f in names:
            m |= 1 << at[f]
        return format(m, "x")
    head = subprocess.run(["git", "-C", ROOT, "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=False)
    raw = {"commit": head.stdout.strip(), "functions": funcs,
           "cases": {n: {"called": mask(r["called"]), "fired": mask(r["fired"])} for n, r in cases.items()}}
    tmp = index_file + ".tmp"
    with open(tmp, "w") as f:
        json.dump(raw, f, separators=(",", ":"))
    os.replace(tmp, index_file)
    # (and the copy kept in git: no name or time in it)
    with open(_kept(index_file), "wb") as g, gzip.GzipFile("", "wb", 9, g, 0) as z:
        z.write(json.dumps(raw, separators=(",", ":")).encode())


def _kept(index_file: str) -> str:
    """The index kept in git, beside `index_file`."""
    return os.path.join(os.path.dirname(index_file) or ".", "case-index.json.gz")


def merge(results: str, names_file: str, index_file: str) -> None:
    _funcs, cases = _load(index_file)
    with open(names_file) as f:
        names = dict(line.rstrip("\n").split("\t", 1) for line in f if "\t" in line)
    n = 0
    for no, name in names.items():
        files = glob.glob(os.path.join(results, "calls", no, "*.json"))
        if not files:
            continue
        called: set[str] = set()
        fired: set[str] = set()
        for path in files:
            try:
                with open(path) as f:
                    d = json.load(f)
            except (OSError, ValueError):
                continue
            called.update(d.get("called", ()))
            fired.update(d.get("fired", ()))
        cases[name] = {"called": called, "fired": fired}
        n += 1
    _store(index_file, cases)
    print(f"case index: {n} cases recorded ({len(cases)} in {os.path.relpath(index_file, ROOT)})")


class _Defs(ast.NodeVisitor):
    """Every def of a module: (first line, last line, qualname), and the
    names each one reads."""

    def __init__(self) -> None:
        self.defs: list[tuple[int, int, str]] = []
        self.reads: dict[str, set[str]] = {}
        self.stack: list[str] = []

    def _scope(self, node: ast.AST, name: str, is_def: bool) -> None:
        self.stack.append(name)
        if is_def:
            q = ".".join(self.stack)
            start = min([node.lineno] + [d.lineno for d in getattr(node, "decorator_list", [])])
            self.defs.append((start, node.end_lineno or node.lineno, q))
            self.reads[q] = {n.id for n in ast.walk(node) if isinstance(n, ast.Name)} | \
                {n.attr for n in ast.walk(node) if isinstance(n, ast.Attribute)}
        self.generic_visit(node)
        self.stack.pop()

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._scope(node, node.name, True)

    visit_AsyncFunctionDef = visit_FunctionDef  # type: ignore[assignment]

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self._scope(node, node.name, False)


def _defs(source: str) -> tuple[_Defs, ast.Module] | None:
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return None
    d = _Defs()
    d.visit(tree)
    return d, tree


def _changed_in(source: str, lines: set[int], path: str, shared: set[str] | None = None) -> set[str]:
    """The functions of one version of a file touched by `lines`; the
    constants and classes changed are added to `shared`."""
    parsed = _defs(source)
    if parsed is None:
        return set()
    d, tree = parsed
    out: set[str] = set()
    outside: set[int] = set()
    for ln in lines:
        inner = [q for a, b, q in d.defs if a <= ln <= b]
        if inner:
            # (the innermost; its qualname as Python gives it: f.<locals>.g)
            q = max(inner, key=len)
            out.add(path + ":" + _qualname(q, d))
        else:
            outside.add(ln)
    if outside:
        # (module-level lines: what they assign, read by which functions)
        assigned: set[str] = set()
        for node in tree.body:
            a, b = node.lineno, node.end_lineno or node.lineno
            if not any(a <= ln <= b for ln in outside):
                continue
            for t in ast.walk(node):
                if isinstance(t, ast.Name) and isinstance(t.ctx, ast.Store):
                    assigned.add(t.id)
                elif isinstance(t, (ast.Import, ast.ImportFrom)):
                    assigned.update((al.asname or al.name).split(".")[0] for al in t.names)
            if isinstance(node, ast.ClassDef):
                assigned.add(node.name)
            if shared is not None and not isinstance(node, (ast.Import, ast.ImportFrom)):
                shared.update(_defined(node))
        for q, reads in d.reads.items():
            if reads & assigned:
                out.add(path + ":" + _qualname(q, d))
    return out


def _defined(node: ast.stmt) -> set[str]:
    """The names a module-level statement defines."""
    if isinstance(node, (ast.ClassDef, ast.FunctionDef)):
        return {node.name}
    return {t.id for t in ast.walk(node) if isinstance(t, ast.Name) and isinstance(t.ctx, ast.Store)}


def _readers(shared: set[str]) -> set[str]:
    """The functions of the whole package that read one of `shared`,
    constants and classes changed in the modules that define them - or a
    constant made from one (a list of steps)."""
    out: set[str] = set()
    trees = []
    for path in glob.glob(os.path.join(ROOT, "pdfpoints", "**", "*.py"), recursive=True):
        with open(path, encoding="utf-8") as f:
            parsed = _defs(f.read())
        if parsed is not None:
            trees.append((os.path.relpath(path, ROOT).replace(os.sep, "/"), *parsed))
    names = set(shared)
    more = True
    while more:
        more = False
        for _path, _d, tree in trees:
            for node in tree.body:
                if not isinstance(node, (ast.Assign, ast.AnnAssign)) or node.value is None:
                    continue
                reads = {n.id for n in ast.walk(node.value) if isinstance(n, ast.Name)} | \
                    {n.attr for n in ast.walk(node.value) if isinstance(n, ast.Attribute)}
                new = _defined(node) - names if reads & names else set()
                if new:
                    names |= new
                    more = True
    for path, d, _tree in trees:
        out.update(path + ":" + _qualname(q, d) for q, reads in d.reads.items() if reads & names)
    return out


def _qualname(q: str, d: _Defs) -> str:
    """A dotted def path as Python's co_qualname: a def inside a def is
    "outer.<locals>.inner" (methods stay Class.method)."""
    parts = q.split(".")
    fn_paths = {qq for _a, _b, qq in d.defs}
    out = [parts[0]]
    for i in range(1, len(parts)):
        if ".".join(parts[:i]) in fn_paths:
            out.append("<locals>")
        out.append(parts[i])
    return ".".join(out)


def _hunks(diff: str) -> dict[str, tuple[set[int], set[int]]]:
    """{path: (old lines, new lines)} from git diff -U0."""
    out: dict[str, tuple[set[int], set[int]]] = {}
    path = None
    for line in diff.splitlines():
        if line.startswith("diff --git"):
            path = None
        elif line.startswith("--- "):
            old_path = line[6:] if line.startswith("--- a/") else None
            path = old_path
        elif line.startswith("+++ "):
            if line.startswith("+++ b/"):
                path = line[6:]
            if path:
                out.setdefault(path, (set(), set()))
        elif line.startswith("@@") and path:
            m = re.match(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", line)
            if not m:
                continue
            a, an, b, bn = int(m[1]), int(m[2] or 1), int(m[3]), int(m[4] or 1)
            # (lines added only: none of the old file's; removed only: the
            # new line before the gap, inside the def they were removed from)
            out[path][0].update(range(a, a + an))
            out[path][1].update(range(b, b + bn) if bn else {b})
    return out


# files of numbers the program reads, and the function every use of one goes through
_DATA = {"pdfpoints/letter_shapes.txt": "pdfpoints/letterforms.py:forms_like"}


def changed_functions(rev: str) -> set[str] | None:
    """The functions changed since `rev` ("path:qualname"); None when a
    change is not to be told apart by function."""
    diff = subprocess.run(["git", "-C", ROOT, "diff", "-U0", rev, "--", "pdfpoints", "pdfgraph2csv.py"],
                          capture_output=True, text=True, check=False)
    if diff.returncode:
        print(diff.stderr.strip(), file=sys.stderr)
        return None
    out: set[str] = set()
    shared: set[str] = set()
    for path, (old, new) in _hunks(diff.stdout).items():
        if path in _DATA:
            out.add(_DATA[path])
        if not path.endswith(".py"):
            continue
        if not path.startswith("pdfpoints/"):
            return None                       # (the program's own script)
        try:
            with open(os.path.join(ROOT, path)) as f:
                now = f.read()
        except OSError:
            now = ""
        before = subprocess.run(["git", "-C", ROOT, "show", f"{rev}:{path}"], capture_output=True, text=True, check=False)
        out |= _changed_in(now, new, path, shared)
        if before.returncode == 0:
            out |= _changed_in(before.stdout, old, path, shared)
    return out | _readers(shared) if shared else out


def _raw(index_file: str) -> dict[str, Any]:
    try:
        with open(index_file) as f:
            raw: dict[str, Any] = json.load(f)
            return raw
    except (OSError, ValueError):
        pass
    try:
        with gzip.open(_kept(index_file), "rt") as z:
            kept: dict[str, Any] = json.load(z)
            return kept
    except (OSError, ValueError, EOFError):
        return {}


def _changed_cases(rev: str) -> set[str]:
    """The cases whose block in cases.txt, PDF or expected files changed
    since `rev`."""
    listed = subprocess.run(["git", "-C", ROOT, "diff", "--name-only", rev, "--", "tests/data"], capture_output=True, text=True, check=False)
    files = {os.path.basename(p) for p in listed.stdout.splitlines()}
    before = subprocess.run(["git", "-C", ROOT, "show", f"{rev}:tests/cases.txt"], capture_output=True, text=True, check=False)
    with open(os.path.join(HERE, "cases.txt"), encoding="utf-8") as f:
        now = _blocks(f.read())
    old = _blocks(before.stdout)
    out = set()
    for name, block in now.items():
        stems = [v[:-len(".csv")] for k, v in block if k in ("expect", "meta") and v.endswith(".csv")]
        pdfs = {v for k, v in block if k == "pdf"}
        if block != old.get(name) or files & pdfs or any(
                f == st + ".csv" or re.fullmatch(re.escape(st) + r"(_\d+_\d+\.csv(\.gz)?|(\..*)?\.why)", f) for f in files for st in stems):
            out.add(name)
    return out


def _blocks(text: str) -> dict[str, list[tuple[str, str]]]:
    """cases.txt as {case name: [(key, value)]}."""
    out: dict[str, list[tuple[str, str]]] = {}
    block: list[tuple[str, str]] = []
    for line in text.splitlines():
        key, _, val = line.strip().partition(" ")
        if key == "case":
            block = out[val] = []
        elif key and not key.startswith("#"):
            block.append((key, val))
    return out


def _touched(raw: dict[str, Any], rev: str) -> tuple[dict[str, int], int] | None:
    """({case: tier}, bit mask of the changed functions) for the changes
    since `rev`; None when they cannot be told apart by function."""
    changed = changed_functions(rev)
    if changed is None:
        return None
    print(f"changed functions ({len(changed)}): " + ", ".join(sorted(changed)), file=sys.stderr)
    want = 0
    for i, f in enumerate(raw.get("functions", ())):
        if f in changed:
            want |= 1 << i
    tiers = dict.fromkeys(_changed_cases(rev), 1)
    for name, rec in raw["cases"].items():
        if int(rec.get("fired") or "0", 16) & want:
            tiers[name] = 1
        elif int(rec.get("called") or "0", 16) & want:
            tiers.setdefault(name, 2)
    return tiers, want


def select(index_file: str, rev: str) -> None:
    raw = _raw(index_file)
    if not raw.get("cases"):
        print("ALL")
        print("case index: none yet (tests/run_tests.sh --index)", file=sys.stderr)
        return
    got = _touched(raw, rev)
    if got is None:
        print("ALL")
        return
    for name, tier in got[0].items():
        print(f"{tier}\t{name}")


def _table(path: str) -> dict[str, float]:
    """{name: number} of a file of "number<tab>name" lines."""
    out = {}
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                n, _, name = line.rstrip("\n").partition("\t")
                if name:
                    out[name] = float(n)
    except (OSError, ValueError):
        pass
    return out


def rank(index_file: str, rev: str, times_file: str, fragile_file: str, seconds: float) -> None:
    """The cases to run in `seconds`, best first.  Each time the case that
    adds most for its time is taken: a changed function that decided
    something there counts 1, one that only ran 0.2, over the functions'
    number of cases (a rule that fires in few cases is tested by those
    only) and halved each time a case taken before shows it; a case that
    has broken before counts for more."""
    raw = _raw(index_file)
    got = _touched(raw, rev) if raw.get("cases") else None
    if got is None:
        print("ALL")
        return
    tiers, want = got
    times, fragile = _table(times_file), _table(fragile_file)
    cases = {n: raw["cases"].get(n, {}) for n in tiers}
    shows = {}
    for n, rec in cases.items():
        fired = int(rec.get("fired") or "0", 16) & want
        ran = int(rec.get("called") or "0", 16) & want & ~fired
        shows[n] = [(i, 1.0) for i in _bits(fired)] + [(i, 0.2) for i in _bits(ran)]
    left: dict[int, float] = {}
    for sh in shows.values():
        for i, w in sh:
            left[i] = left.get(i, 0.0) + w
    left = {i: 1 / v ** 0.5 for i, v in left.items()}
    new = {n for n in tiers if not cases[n]}          # (changed itself, not in the index)
    spent = 0.0
    todo = set(tiers)

    def worth(n: str) -> float:
        base = sum(w * left[i] for i, w in shows[n]) * (1 + 2 * min(fragile.get(n, 0.0), 3))
        return (base + (1e6 if n in new else 0)) / (times.get(n, 2.0) + 1)
    while todo:
        best = max(sorted(todo), key=worth)
        todo.discard(best)
        cost = times.get(best, 2.0) + 0.5
        if spent + cost > seconds:
            continue
        spent += cost
        print(best)
        for i, w in shows[best]:
            left[i] *= 1 - w / 2
    print(f"budget: {seconds:.0f} s of cases, of {len(tiers)} touched", file=sys.stderr)


def _bits(mask: int) -> list[int]:
    return [i for i, c in enumerate(bin(mask)[:1:-1]) if c == "1"]


def broke(failed_file: str, fragile_file: str) -> None:
    """Count the cases of `failed_file` in `fragile_file`."""
    counts = _table(fragile_file)
    with open(failed_file, encoding="utf-8") as f:
        for name in f.read().splitlines():
            if name:
                counts[name] = counts.get(name, 0.0) + 1
    with open(fragile_file, "w", encoding="utf-8") as out:
        for name, n in sorted(counts.items(), key=lambda x: (-x[1], x[0])):
            out.write(f"{n:.0f}\t{name}\n")


def names(index_file: str) -> None:
    """The cases the index knows, one a line."""
    for name in _raw(index_file).get("cases", {}):
        print(name)


def main(argv: list[str]) -> int:
    if len(argv) >= 4 and argv[0] == "merge":
        merge(argv[1], argv[2], argv[3])
        return 0
    if len(argv) >= 2 and argv[0] == "names":
        names(argv[1])
        return 0
    if len(argv) >= 2 and argv[0] == "select":
        select(argv[1], argv[2] if len(argv) > 2 else "HEAD")
        return 0
    if len(argv) == 6 and argv[0] == "rank":
        rank(argv[1], argv[2], argv[3], argv[4], float(argv[5]))
        return 0
    if len(argv) == 3 and argv[0] == "broke":
        broke(argv[1], argv[2])
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
