"""Reading untrusted data: what a PDF holds (its objects, fonts, images,
streams) and the disk caches' files may be malformed in any way, and a
reader that fails on it gives way to a default (no font program, no tool
name, a miss) rather than lose the page.  Each such place catches
`Exception` and calls `tolerate(e, WHAT)` first:

    try:
        widths = read_widths(font)
    except Exception as e:  # noqa: BLE001 - malformed PDF data can raise anything
        tolerate(e, "font widths")
        widths = {}

tolerate re-raises what must not be taken for bad data - running out of
memory (pipeline.read_page reports it), and a failed check of the
program's own types (typeguard's TypeCheckError, PDFPOINTS_TYPEGUARD: a
broad catch hid AD1200437-035's, the tool name of a form then "") - and
counts the rest by what was read and the error's type, for the page:
`tolerated()` (pipeline.read_page prints them with --debug, then
`forget_tolerated()`).  (The `except MemoryError: raise` before each
`except Exception` of 35 places, 2026-12-20.)
"""

from __future__ import annotations

from collections import Counter

# (what was read, the error's type) -> how many times this page
_COUNTS: Counter[tuple[str, str]] = Counter()

# the errors that are no bad data, by name (typeguard is a developer tool,
# not imported here)
_CHECKS = ("TypeCheckError",)


def tolerate(e: Exception, what: str) -> None:
    """Called first in the handler of a broad catch around reading
    untrusted data: re-raises `e` if it is no fault of the data (out of
    memory, a failed type check), else counts it under `what`."""
    if isinstance(e, MemoryError) or type(e).__name__ in _CHECKS:
        raise e
    _COUNTS[(what, type(e).__name__)] += 1


def tolerated() -> list[tuple[str, str, int]]:
    """(what, error type, times) of the faults tolerated since last
    forgotten, most first."""
    return [(w, t, n) for (w, t), n in _COUNTS.most_common()]


def forget_tolerated() -> None:
    _COUNTS.clear()
