#!/usr/bin/env python3
"""Labels off the scale of the others (axes/expected_values.py): which are
read as the number expected, which are dropped, which stay as they are.

    python3 tests/check_expected.py [CHECKOUT]
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pdfpoints.axes.expected_values import (
    expected_readings,
    without_strays,
)
from pdfpoints.model import ScaleTicks, Text
from pdfpoints.parse import parse_number
from pdfpoints.scales import fit_axis

_CLOSE = {"6": ("6", "9"), "9": ("9", "6"), "8": ("8", "3")}


def axis(labels: str, close: dict[str, tuple[str, ...]] | None = None, aside: int = -1) -> ScaleTicks:
    """An x axis with these labels 50 pt apart (`aside`: one turned)."""
    texts = [Text(text=s, idx=k, p0=(50.0 * k, 0.0), p1=(50.0 * k + 5, 0.0), size=10.0, value=parse_number(s),
                  bbox=(50.0 * k - 3, 0.0, 50.0 * k + 3, 7.0), center=(50.0 * k, 3.5), rotated=k == aside,
                  close=(_CLOSE if close is None else close).get(s)) for k, s in enumerate(labels.split())]
    return ScaleTicks([(50.0 * k, float(t.value or 0.0)) for k, t in enumerate(texts)], [0.0] * len(texts), texts)


def read(labels: str, close: dict[str, tuple[str, ...]] | None = None) -> str:
    pairs = axis(labels, close)
    got = expected_readings(pairs, fit_axis(pairs, rescue=True)) or pairs
    return " ".join(str(getattr(t, "text", "")) for t in got.items)


CASES = (
    # labels as read -> as they should be told, and why
    ("2 4 9 8 10", None, "2 4 6 8 10", "four others on the scale"),
    ("4 9 8", None, "4 6 8", "one on either side"),
    ("4 8 9", None, "4 8 9", "beyond two labels: nothing tells 12, nor 6"),
    ("0 3 9 9 12", None, "0 3 6 9 12", "the 9 on the scale stays"),
    ("1 2 3 4 5 9 7", None, "1 2 3 4 5 6 7", "near the end"),
    ("2 4 9 8 10", {}, "2 4 9 8 10", "a misprint: the shape is no 6"),
    ("2 4 7 8 10", {"7": ("7", "1")}, "2 4 7 8 10", "a close reading, but not the number expected"),
    ("0 2 5 8 10", None, "0 2 5 8 10", "rounded labels: 8 for 7.5"),
    ("9 9 9", None, "9 9 9", "all doubtful: none told by the others"),
    ("−4 −9 −8", {"−9": ("9", "6")}, "−4 −6 −8", "a minus put before the digits since"),
    ("1 10 700 1000", {"700": ("700", "100")}, "1 10 100 1000", "a log scale"),
)


def main() -> int:
    bad = 0
    for labels, close, want, why in CASES:
        if (got := read(labels, close)) != want:
            bad += 1
            print(f"{labels}: read as {got}, not {want} ({why})")
    pairs = axis("0.00 0.25 2 0.75 1.00 1.25", {}, aside=2)
    m = fit_axis(pairs, rescue=True)
    left = without_strays(pairs, m, "x") if m is not None else None
    if left is None or len(left) != len(pairs) - 1:
        bad += 1
        print("a turned label among upright ones, off their scale, is not dropped")
    pairs = axis("0.00 0.25 2 0.75 1.00 1.25", {})
    m = fit_axis(pairs, rescue=True)
    if m is None or without_strays(pairs, m, "x") is not None:
        bad += 1
        print("a misprint in the row of the others is dropped")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
