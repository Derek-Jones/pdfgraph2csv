#!/usr/bin/env python3
"""sync.py: keep pdf-stress's copies current (in place of assemble.sh,
2026-12-16).

- from-pdf-habits/run_p2c.py and extract.py: taken unchanged from the
  here-documents of ../pdf-habits/pdf-habits.sh;
- README.md's Options: the option lines of `pdf-stress.sh --help` (made
  from stress.py's argparse), in the indented block that starts with the
  Usage line.

    python3 pdf-stress/sync.py           # write them
    python3 pdf-stress/sync.py --check   # say what is out of date (exit 1)
"""
from __future__ import annotations

import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
HABITS = os.path.join(HERE, "..", "pdf-habits", "pdf-habits.sh")
COPIES = {"run_p2c.py": "__END_OF_RUN_P2C_PY__", "extract.py": "__END_OF_EXTRACT_PY__"}
README = os.path.join(HERE, "README.md")
USAGE = "    Usage: pdf-stress.sh [options] [ROUTE ...]"
INDENT = "    "


def from_habits(name: str, marker: str) -> str:
    """One program of pdf-habits.sh: the lines of its here-document."""
    with open(HABITS, encoding="utf-8") as f:
        lines = f.read().split("\n")
    start = f"cat > \"$SRC/{name}\" <<'{marker}'"
    try:
        i = lines.index(start)
        j = lines.index(marker, i + 1)
    except ValueError:
        raise SystemExit(f"sync.py: {name} not found in {HABITS}") from None
    return "\n".join(lines[i + 1:j]) + "\n"


def help_lines() -> list[str]:
    """The option lines of --help (between the Usage line and the first
    blank line after it)."""
    text = subprocess.run([sys.executable, "-I", os.path.join(HERE, "src", "stress.py"), "--help"],
                          stdout=subprocess.PIPE, check=True).stdout.decode()
    lines = text.split("\n")
    i = lines.index(USAGE.strip()) + 1
    j = lines.index("", i)
    return lines[i:j]


def readme_with_options() -> tuple[str, str]:
    """README.md as it is, and with its Options block made from --help."""
    with open(README, encoding="utf-8") as f:
        old = f.read()
    lines = old.split("\n")
    try:
        i = lines.index(USAGE) + 1
    except ValueError:
        raise SystemExit("sync.py: README.md has no line '" + USAGE + "'") from None
    j = i
    while j < len(lines) and lines[j].startswith(INDENT):
        j += 1
    new = lines[:i] + [INDENT + ln if ln else ln for ln in help_lines()] + lines[j:]
    return old, "\n".join(new)


def main(argv: list[str]) -> int:
    check = argv == ["--check"]
    if argv and not check:
        print(__doc__.strip())
        return 2
    stale = []
    for name, marker in COPIES.items():
        path = os.path.join(HERE, "from-pdf-habits", name)
        body = from_habits(name, marker)
        have = None
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                have = f.read()
        if have != body:
            stale.append(f"from-pdf-habits/{name}")
            if not check:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "w", encoding="utf-8") as f:
                    f.write(body)
    old, new = readme_with_options()
    if old != new:
        stale.append("README.md Options")
        if not check:
            with open(README, "w", encoding="utf-8") as f:
                f.write(new)
    if check:
        print("pdf-stress copies are current" if not stale else "out of date: " + ", ".join(stale)
              + " (python3 pdf-stress/sync.py)")
        return 1 if stale else 0
    print("written: " + ", ".join(stale) if stale else "nothing to write")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
