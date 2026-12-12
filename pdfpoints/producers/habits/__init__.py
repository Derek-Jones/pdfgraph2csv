"""The habits of single programs: rules written for one program's way of
drawing, kept apart from the analysis, which knows no program.

Each module holds one program's rules and an `install()` that plugs each
into a list of steps of the analysis (rules.plug: the normalisers, graph
steps, axis hooks, scale kinds, symbol rules, ...), just after a named
step, tagged with the program.  The pipeline installs them all once, on
import.  Every habit runs on every page, whatever program drew it, as
before they were moved here: gating a habit on the page's producer is for
when measurement has shown which programs need it
(claude/tool-specific-code-2026-12-08.md section 5b).

  spice.py       numbers with bare SI prefixes ("200m")
  r.py           lattice panels and facet strips
  matplotlib.py  the symlog scale
  gnuplot.py     ticks mirrored on the opposite side
  excel.py       category labels set low

A developer switch, PDFPOINTS_HABITS="-r,-excel.low_category_labels",
leaves habits out for one run (rules.habits_off).  rules.HABITS lists
those plugged in.
"""

from __future__ import annotations

from . import excel, gnuplot, matplotlib, r, spice

# (in the order installed: a habit plugged after another program's habit
# needs that one in first)
MODULES = (spice, r, matplotlib, gnuplot, excel)


def install_habits() -> None:
    """Plug every program's habits into the analysis (once: a habit already
    plugged in is not added again)."""
    for m in MODULES:
        m.install()
