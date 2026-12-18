"""Time spent per stage, step and rule, for developers: with the
environment variable PDFPOINTS_TIMES set, each named piece of work timed
here is added up (seconds and calls), and the totals are printed to
standard error when the process ends, the slowest first (with -j N each
worker prints its own pages' totals).  Unset, nothing is timed and the
output is the same either way."""

from __future__ import annotations

import atexit
import os
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager

TIMING = bool(os.environ.get("PDFPOINTS_TIMES"))

_spent: dict[str, float] = {}
_calls: dict[str, int] = {}


def add(name: str, seconds: float) -> None:
    """Add `seconds` and one call to `name`."""
    _spent[name] = _spent.get(name, 0.0) + seconds
    _calls[name] = _calls.get(name, 0) + 1


@contextmanager
def timed(name: str) -> Iterator[None]:
    """Time the work in the with block as `name` (when TIMING)."""
    if not TIMING:
        yield
        return
    t = time.perf_counter()
    try:
        yield
    finally:
        add(name, time.perf_counter() - t)


def report() -> str:
    """The totals, slowest first: seconds, calls, name."""
    rows = sorted(_spent.items(), key=lambda kv: -kv[1])
    return "\n".join(f"{s:9.3f} s {_calls[n]:8d}  {n}" for n, s in rows)


def _print_report() -> None:
    if _spent:
        print(f"[times] process {os.getpid()}\n{report()}", file=sys.stderr)


if TIMING:
    atexit.register(_print_report)
