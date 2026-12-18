"""Why each point is there, or is not: a developer tool watching every
rule, chart step and naming step as an observer (observe.py), so that
the output is the same with it as without it.

  PDFPOINTS_TRACE=x,y[,r]   every symbol within r pt (default 3) of the
                            page point (x, y) that a rule or step adds,
                            drops or changes, with the step's name
  PDFPOINTS_TRACE=step:N    every symbol drawn by drawing step N (its
                            `idx`: what --internal writes as draw_order),
                            wherever the steps move it - a square rebuilt
                            as a bar, its point now at the bar's top
                            (both may be given, separated by a semicolon:
                            "step:26;140.46,538.97,0.5")
  PDFPOINTS_PROVENANCE=1    each symbol notes the first rule or step that
                            added it (made_by); with --json --internal
                            each point's is written (made_by)

Each line is printed to standard error as

  [trace] page P <step> added|dropped|changed <shape> at (x, y) size S,
          drawing step N

where <step> is "rule NAME", "chart step NAME" or "naming NAME".  The
rule chains tell every rule's effect to the page's observers
(rules.run_rules, observe.traced), the chart and naming steps theirs
(observe.changes).
"""

from __future__ import annotations

import os
import sys
from collections.abc import Sequence
from typing import TYPE_CHECKING

from ..model import Symbol
from ..observe import STARTERS, Observer, signature

if TYPE_CHECKING:
    from ..page import Page
    from ..read.interpreter import Interpreter

TRACE_ENV = "PDFPOINTS_TRACE"
PROVENANCE_ENV = "PDFPOINTS_PROVENANCE"
_TRACE_RADIUS_PT = 3.0  # PDFPOINTS_TRACE's default radius


def parse_trace(spec: str) -> tuple[list[tuple[float, float, float]], set[int]]:
    """The points (x, y, r) and drawing steps of a PDFPOINTS_TRACE value."""
    points: list[tuple[float, float, float]] = []
    steps: set[int] = set()
    for part in spec.split(";"):
        part = part.strip()
        if not part:
            continue
        try:
            if part.startswith("step:"):
                steps.update(int(v) for v in part[5:].split(","))
            else:
                v = [float(x) for x in part.split(",")]
                points.append((v[0], v[1], v[2] if len(v) > 2 else _TRACE_RADIUS_PT))
        except (ValueError, IndexError):
            print(f"warning: {TRACE_ENV}: {part!r} is neither x,y[,r] nor step:N", file=sys.stderr)
    return points, steps


class Provenance(Observer):
    """Traces the symbols asked for, and notes made_by (see the module's
    docstring)."""

    __slots__ = ("mark", "page", "points", "steps")

    def __init__(self, page: Page, points: list[tuple[float, float, float]], steps: set[int], mark: bool) -> None:
        self.page, self.points, self.steps, self.mark = page, points, steps, mark

    def _wanted(self, s: Symbol) -> bool:
        if s.get("idx") in self.steps:
            return True
        cx, cy = s["cx"], s["cy"]
        return any(abs(cx - x) <= r and abs(cy - y) <= r for x, y, r in self.points)

    def traced(self, before: Sequence[Symbol], signatures: dict[int, tuple[object, ...]], after: Sequence[Symbol],
               step: str) -> None:
        before_ids = {id(s) for s in before}
        added = [s for s in after if id(s) not in before_ids]
        if self.mark:
            for s in added:
                if "made_by" not in s:
                    s["made_by"] = step
        if not self.points and not self.steps:
            return
        after_ids = {id(s) for s in after}
        dropped = [s for s in before if id(s) not in after_ids]
        changed = [s for s in after if id(s) in signatures and signature(s) != signatures[id(s)]]
        for what, group in (("added", added), ("dropped", dropped), ("changed", changed)):
            for s in group:
                if self._wanted(s):
                    self._say(step, what, s)

    def _say(self, step: str, what: str, s: Symbol) -> None:
        print(f'[trace] page {self.page.number} {step} {what} {s.get("shape")} at '
              f'({s.get("cx", float("nan")):.3f}, {s.get("cy", float("nan")):.3f}) size {s.get("size", 0.0):.3g}, '
              f'drawing step {s.get("idx")}', file=sys.stderr)


def _start(page: Page, it: Interpreter) -> Provenance | None:
    points, steps = parse_trace(os.environ.get(TRACE_ENV, ""))
    mark = bool(os.environ.get(PROVENANCE_ENV))
    if not points and not steps and not mark:
        return None
    return Provenance(page, points, steps, mark)


if os.environ.get(TRACE_ENV) or os.environ.get(PROVENANCE_ENV):
    STARTERS.append(_start)
