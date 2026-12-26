"""Category x axes drawn as a row of names alone under a y axis: no line, no
tick marks.
"""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING

from ..geometry import even_step, median, path_bbox
from ..model import Box, Line, Text, is_nominal
from .build import axes_from_group
from .group_tools import label_tick_group, labels_in_use

if TYPE_CHECKING:
    from . import AxisSearch

_ROW_NAMES_MIN = 3      # three names or more
_ROW_BELOW_EMS = 4.0    # their tops within 4 sizes under the y axis's foot
_ROW_LEVEL_EMS = 0.3    # on one baseline within 0.3 of a size
_ROW_EVEN_FRAC = 0.15   # evenly spaced within 15% of their step
_ROW_REACH_STEPS = 1.5  # the first within a step and a half of the y axis
_ROW_CENTRED = 0.2      # each under a drawing centred on it within a fifth of the step
_ROW_OVER_PANEL_EMS = 6.0  # no y axis starting within 6 sizes under them
_STRIP_EMS = 3.0        # a strip: a filled box at most 3 sizes high round a name (not the page's background)


def detect_name_row_axes(s: AxisSearch) -> None:
    """A category x axis drawn as names alone (the user's pdf-stress seed
    18, edefa0f6b165: base R's notched box plots, the names Ant ... Gnu
    under them with no axis line or tick marks, the y axis drawn): under
    the foot of a y axis (their tops within 4 sizes), right of it, three
    or more upright words on one baseline, none in a filled box (a strip), evenly spaced (within 15% of
    their step), the first within a step and a half of the y axis, read
    by no axis yet, each under a drawing of its own centred on it (within
    a fifth of the step, narrower than the step, standing up from the
    foot), no y axis starting under them (within 6 sizes: the next row of
    a lattice), make an x axis along the y axis's foot, a category at each
    name's middle.  Not where an x axis already starts at that foot, nor
    where one reads that stretch anywhere up the y axis."""
    taken = labels_in_use(s.axes)
    numeric = {id(t) for t in s.numeric}
    words = [t for t in s.texts if t.text.strip() and not t.rotated and id(t) not in taken and
             id(t) not in numeric]
    boxes: list[Box] = []
    filled: list[Box] = []
    # (no name set in a filled box: a lattice's strip - fuzzing-
    # effectiveness-004, FSE20.EmpiricalLaw-004, more-is-easier-testing-
    # role-of-fluency-024)
    def in_strip(t: Text) -> bool:
        return any(b[0] <= t.bbox[0] and t.bbox[2] <= b[2] and b[1] <= t.bbox[1] and
                   t.bbox[3] <= b[3] and b[3] - b[1] <= _STRIP_EMS * t.size for b in filled)
    for ya in [a for a in s.axes if a["orient"] == "y"]:
        foot, x0 = ya["lo"], ya["pos"]
        if any(a["orient"] == "x" and abs(a["pos"] - foot) <= 3.0 and a["lo"] - 3.0 <= x0 <= a["hi"]
               for a in s.axes):
            continue
        below = [t for t in words if t.bbox[0] > x0 and 0 <= foot - t.bbox[3] <= _ROW_BELOW_EMS * t.size]
        if len(below) < _ROW_NAMES_MIN:
            continue
        if not boxes:
            boxes = [path_bbox(p) for p in s.paths]
            filled = [b for p, b in zip(s.paths, boxes) if p.fill]
        below = [t for t in below if not in_strip(t)]
        if len(below) < _ROW_NAMES_MIN:
            continue
        top = max(t.bbox[3] for t in below)              # (the row nearest the axis)
        size = median(t.size for t in below)
        row = sorted((t for t in below if abs(t.bbox[1] - min(u.bbox[1] for u in below if abs(u.bbox[3] - top) <= size))
                      <= _ROW_LEVEL_EMS * size), key=lambda t: t.center[0])
        if len(row) < _ROW_NAMES_MIN:
            continue
        xs = [t.center[0] for t in row]
        step = even_step(xs, _ROW_EVEN_FRAC)
        if step is None or xs[0] - x0 > _ROW_REACH_STEPS * step:
            continue
        # (nothing reads that stretch already, anywhere up the y axis: a
        # panel's captions "(a)" ... under a lattice with its x axes found
        # are no names - C61-008)
        if any(a["orient"] == "x" and a["lo"] < xs[-1] and a["hi"] > xs[0] and
               foot - _ROW_BELOW_EMS * size <= a["pos"] <= ya["hi"] for a in s.axes):
            continue
        # (nor names standing over another panel: a y axis starting under
        # them, the strips or titles of a lattice's next row - fuzzing-
        # effectiveness-004, FSE20.EmpiricalLaw-004, 2612.13254v1-029; or
        # inside it, titles set in the panels: pdf-stress seed 20's
        # b40ceda174b6 and 8d73333f296c)
        bottom = min(t.bbox[1] for t in row)
        if any(a["orient"] == "y" and a is not ya and a["lo"] < bottom and
               bottom - a["hi"] <= _ROW_OVER_PANEL_EMS * size and x0 - step <= a["pos"] <= xs[-1] + step
               for a in s.axes):
            continue
        # (each name under a drawing of its own, centred on it within a
        # fifth of the step, standing up from the foot: the boxes the names
        # name - not the words of a caption)
        if not all(any(abs(0.5 * (b[0] + b[2]) - x) <= _ROW_CENTRED * step and b[1] >= foot - 1.0 and
                       b[3] > foot + 1.0 and b[2] - b[0] < step for b in boxes) for x in xs):
            continue
        line = Line(x0, xs[-1] + 0.5 * step, foot)
        n0 = len(s.axes)
        g = label_tick_group(line, xs, size, extended=True)
        g["label_pairs"] = list(zip(xs, row))         # (the names are known: one at each place)
        if not axes_from_group(g, "x", line, [], s.axes, s.debug, page=s.page) or \
                not any(a["orient"] == "x" and is_nominal(a) for a in s.axes[n0:]):
            del s.axes[n0:]
            continue
        for a in s.axes[n0:]:
            a["has_line"] = False
        if s.debug:
            print(f"[debug] name-row x axis under the y axis at {x0:.2f}: {[t.text for t in row]}", file=sys.stderr)
