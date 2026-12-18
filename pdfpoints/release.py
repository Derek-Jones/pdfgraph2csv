"""The program's version: the release date of its output format
(output.jsonout.VERSION) and the commit it was made from.

`_commit.txt` holds a git placeholder that `git archive` fills in
(.gitattributes: export-subst), so an unpacked release knows its commit;
in a git checkout the commit is asked of git, marked "+changes" when files
differ from it."""
from __future__ import annotations

import os
import subprocess

_HERE = os.path.dirname(os.path.abspath(__file__))


def commit() -> str:
    """The commit (12 hex digits and its date) this copy was made from, or
    "unknown"."""
    try:
        with open(os.path.join(_HERE, "_commit.txt"), encoding="utf-8") as f:
            text = f.read().strip()
    except OSError:
        text = ""
    if text and not text.startswith("$Format"):
        return text
    top = os.path.dirname(_HERE)
    if not os.path.isdir(os.path.join(top, ".git")):
        return "unknown"
    try:
        head = subprocess.run(["git", "-C", top, "log", "-1", "--format=%h %cs", "--abbrev=12"],
                              capture_output=True, text=True, timeout=10, check=False).stdout.strip()
        dirty = subprocess.run(["git", "-C", top, "status", "--porcelain", "--untracked-files=no"],
                               capture_output=True, text=True, timeout=10, check=False).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    return (head or "unknown") + (" +changes" if dirty else "")


def version() -> str:
    """`pdfgraph2csv.py --version`: the output format's release and the commit."""
    from .output.jsonout import VERSION
    return f"pdfgraph2csv {VERSION} (commit {commit()})"
