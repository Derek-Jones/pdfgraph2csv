#!/usr/bin/env python3
"""Check tests/cases.txt, the regression cases (a case of the suite,
run_tests.sh's t_cases; also by hand: python3 tests/check_cases.py).

  * each block starts with `case NAME`; its keys are known, each given
    once (stderr and no-stderr may repeat), `pdf` given, `args` last, a
    value after every key but `keep`;
  * the names are unique;
  * the files named are in tests/data: the PDF, the expected CSVs
    (NAME_PAGE_GRAPH.csv or .csv.gz, or NAME itself), the meta file;
  * the cases "from the user" are one run, at the end (a new one goes
    after the last), each PDF in tests/README.md's table and its stem in
    docs/CORPUS.md's.

Prints each problem, one a line; exit status 1 if there is one.
"""

from __future__ import annotations

import glob
import os
import sys
from typing import NamedTuple

HERE = os.path.dirname(os.path.abspath(__file__))
KEYS = {"pdf", "expect", "tol", "cols", "keep", "exit", "stderr", "no-stderr", "out", "counts",
        "meta", "max-time", "max-memory", "args"}
REPEATED = {"stderr", "no-stderr"}
FLAGS = {"keep"}


class Case(NamedTuple):
    name: str
    line: int                          # where its `case` line is
    keys: list[tuple[str, str]]        # (key, value) in order


def read_cases(path: str, problems: list[str]) -> list[Case]:
    """The cases of `path`; what is not well formed goes in `problems`."""
    cases: list[Case] = []
    with open(path, encoding="utf-8") as f:
        for n, raw in enumerate(f, 1):
            line = raw.rstrip("\n").lstrip()
            if not line or line.startswith("#"):
                continue
            key, _, value = line.partition(" ")
            if key == "case":
                if not value.strip():
                    problems.append(f"line {n}: a case with no name")
                cases.append(Case(value, n, []))
            elif not cases:
                problems.append(f"line {n}: '{key}' before the first case")
            elif key not in KEYS:
                problems.append(f"line {n}: unknown key '{key}' (case '{cases[-1].name}')")
            elif key not in FLAGS and not value.strip():
                problems.append(f"line {n}: '{key}' with no value (case '{cases[-1].name}')")
            else:
                cases[-1].keys.append((key, value))
    return cases


def check_case(c: Case, data: str, problems: list[str]) -> None:
    """The keys of one case and the files they name."""
    where = f"line {c.line} '{c.name}'"
    names = [k for k, _ in c.keys]
    for k in set(names) - REPEATED:
        if names.count(k) > 1:
            problems.append(f"{where}: '{k}' given {names.count(k)} times")
    if "args" in names and names[-1] != "args":
        problems.append(f"{where}: 'args' is not the last key")
    values = dict(c.keys)
    pdf = values.get("pdf")
    if pdf is None:
        problems.append(f"{where}: no pdf")
    elif not os.path.exists(os.path.join(data, pdf)):
        problems.append(f"{where}: no tests/data/{pdf}")
    expect = values.get("expect")
    if expect is not None:
        stem = expect.removesuffix(".csv")
        if not (os.path.exists(os.path.join(data, expect)) or
                glob.glob(os.path.join(data, glob.escape(stem) + "_*.csv*"))):
            problems.append(f"{where}: no expected CSV tests/data/{stem}_*.csv")
    meta = values.get("meta")
    if meta is not None and meta != "-" and not os.path.exists(os.path.join(data, meta)):
        problems.append(f"{where}: no tests/data/{meta}")


def check_from_user(cases: list[Case], readme: str, corpus: str, problems: list[str]) -> None:
    """The cases from the user: one run at the end, their PDFs in the docs."""
    at = [i for i, c in enumerate(cases) if "from the user" in c.name]
    if at and at != list(range(at[0], len(cases))):
        stray = [cases[i].name for i in range(at[0], len(cases)) if i not in at]
        problems.append(f"cases not from the user after the first one from the user: {stray[:3]}")
    for i in at:
        pdf = dict(cases[i].keys).get("pdf", "")
        if pdf and pdf not in readme:
            problems.append(f"line {cases[i].line}: {pdf} not in tests/README.md")
        if pdf and pdf[:-4] not in corpus:
            problems.append(f"line {cases[i].line}: {pdf[:-4]} not in docs/CORPUS.md")


def main(argv: list[str]) -> int:
    path = argv[1] if len(argv) > 1 else os.path.join(HERE, "cases.txt")
    data = os.path.join(os.path.dirname(os.path.abspath(path)), "data")
    root = os.path.dirname(HERE)
    problems: list[str] = []
    cases = read_cases(path, problems)
    seen: dict[str, int] = {}
    for c in cases:
        if c.name in seen:
            problems.append(f"line {c.line}: the name of line {seen[c.name]} again: '{c.name}'")
        seen.setdefault(c.name, c.line)
        check_case(c, data, problems)
    with open(os.path.join(HERE, "README.md"), encoding="utf-8") as f:
        readme = f.read()
    with open(os.path.join(root, "docs", "CORPUS.md"), encoding="utf-8") as f:
        corpus = f.read()
    check_from_user(cases, readme, corpus, problems)
    for p in problems:
        print(p)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
