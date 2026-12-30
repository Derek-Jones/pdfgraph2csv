"""Scatter plot matrices (R's pairs() and plot() of a data frame): n
variables, a square of n x n panels, every pair plotted against each
other, the variables' names down the diagonal.  A name is the y axis of
its row and the x axis of its column; the scales stand on the outer panels
alone, one row's at the left, the next one's at the right, the columns'
at the top and at the foot by turns (the user's ESEUR-227, three of them).
"""

from __future__ import annotations

import sys
from collections.abc import Sequence
from typing import TYPE_CHECKING

from ..axes.group_tools import unlabelled_copy
from ..colours import is_grey
from ..geometry import (
    distinct_places,
    inside_rect,
    mid_x,
    mid_y,
    path_bbox,
    subpath_bbox,
)
from ..model import (
    Axis,
    Box,
    GraphGeometry,
    NameLabel,
    NameTicks,
    Orient,
    Path,
    Text,
    is_nominal,
    new_axis,
)
from ..scales import nominal_map

if TYPE_CHECKING:
    from . import GraphSearch

_PANEL_MIN_PT = 12.0     # a panel 12 pt across or more (23.8)
_SAME_PT = 0.1           # panels of one size, in line, within 0.1 pt (0.01)
_LEAST = 3               # three variables or more (4 and 6)
_GAP_MOST = 0.5          # panels under half a panel apart (0.12 and 0.19)
_AXIS_PT = 1.5           # a scale on the outer panels' sides within 1.5 pt (0.9)
_NAME_CENTRED = 0.1      # a name on the middle of its panel, within a tenth of its width (0.01)
_CATEGORY_EMS = 1.5      # names of a panel's own categories under its foot, within 1.5 sizes (0.4)
_LEVEL_EMS = 0.3         # in one row: level within 0.3 of a size (0.0)
_DARK = 0.5              # frames in black or dark grey


def _frames(paths: Sequence[Path]) -> list[Box]:
    """The boxes of the outlines of panels: whole, or their left side and
    foot alone (bty = "l")."""
    out: dict[tuple[float, ...], Box] = {}
    for p in paths:
        if not p.stroke or p.fill or p.stroke_rgb is None or not is_grey(p.stroke_rgb) or max(p.stroke_rgb) > _DARK or len(p.subpaths) != 1:
            continue
        sp = p.subpaths[0]
        ends = [sp.start, *sp.segs.ends()]
        if not 2 <= len(sp.segs) <= 4 or sp.segs.has_curves() or any(a[0] != b[0] and a[1] != b[1] for a, b in zip(ends, ends[1:])):
            continue
        b = subpath_bbox(sp)
        if min(b[2] - b[0], b[3] - b[1]) >= _PANEL_MIN_PT:
            out[tuple(round(v, 1) for v in b)] = b
    return list(out.values())


def _squares(frames: list[Box]) -> list[list[list[Box]]]:
    """The squares of n x n frames of one size: their rows, from the top."""
    out: list[list[list[Box]]] = []
    left = list(frames)
    while left:
        w, h = left[0][2] - left[0][0], left[0][3] - left[0][1]
        same = [b for b in left if abs(b[2] - b[0] - w) <= _SAME_PT and abs(b[3] - b[1] - h) <= _SAME_PT]
        left = [b for b in left if b not in same]
        xs = distinct_places([b[0] for b in same], _SAME_PT)
        ys = distinct_places([b[1] for b in same], _SAME_PT)[::-1]
        # (two matrices of one size on a page: parted by the gap between them)
        for k, n in ((k, len(xs)) for k in range(0, len(ys), max(len(xs), 1))):
            rows = [[next((b for b in same if abs(b[0] - x) <= _SAME_PT and abs(b[1] - y) <= _SAME_PT), None) for x in xs] for y in ys[k:k + n]]
            full = [[b for b in row if b is not None] for row in rows]
            if n >= _LEAST and len(full) == n and all(len(row) == n for row in full) and \
                    all(0 <= b - a - w <= _GAP_MOST * w for a, b in zip(xs, xs[1:])) and \
                    all(0 <= a - b - h <= _GAP_MOST * h for a, b in zip(ys[k:k + n], ys[k + 1:k + n])):
                out.append(full)
    return out


def _name(panel: Box, texts: Sequence[Text]) -> str:
    """The words on the middle of a panel of the diagonal, or ""."""
    mid, w = mid_x(panel), panel[2] - panel[0]
    on = [t for t in texts if t.value is None and not t.rotated and t.text.strip() and panel[1] <= mid_y(t.bbox) <= panel[3] and
          abs(mid_x(t.bbox) - mid) <= _NAME_CENTRED * w]
    return on[0].text.strip() if len(on) == 1 else ""


def _scale(axes: Sequence[Axis], k: Orient, line: list[Box]) -> Axis | None:
    """The scale of a row of panels (k "y") or a column ("x"), at one end
    of it or the other."""
    j = 0 if k == "x" else 1
    first, last = line[0], line[-1]
    ends = (first[0], last[2]) if k == "y" else (first[3], last[1])
    return next((a for a in axes if not is_nominal(a) and first[j] - _AXIS_PT <= a["lo"] and a["hi"] <= first[j + 2] + _AXIS_PT and
                 any(abs(a["pos"] - e) <= _AXIS_PT for e in ends)), None)


def _categories(panel: Box, texts: Sequence[Text]) -> Axis | None:
    """The names under a panel's own foot: the box plots' of a diagonal."""
    under = sorted((t for t in texts if t.value is None and not t.rotated and t.text.strip() and panel[0] <= mid_x(t.bbox) <= panel[2] and
                    0 <= panel[1] - t.bbox[3] <= _CATEGORY_EMS * t.size), key=lambda t: mid_x(t.bbox))
    # (the nearest row of them: "e= 0.91", the panel below's, is under it)
    top = max((t.bbox[3] for t in under), default=0.0)
    under = [t for t in under if top - t.bbox[3] <= _LEVEL_EMS * t.size]
    if len(under) < 2:
        return None
    labels: list[NameLabel] = [((mid_x(t.bbox), t.text.strip()), t) for t in under]
    return new_axis({"orient": "x", "pos": panel[1], "lo": panel[0], "hi": panel[2], "has_line": True, "tick_len": 0.0,
                     "label_ticks": True, "label_angle": 0, "ticks": NameTicks([v for v, _t in labels], [0.0] * len(labels), [t for _v, t in labels]),
                     "labels": labels, "tick_pos": [c for (c, _n), _t in labels], "map": nominal_map(labels), "made_by": "scatter_matrix"})


def matrix_graphs(s: GraphSearch) -> None:
    """The panels of a scatter plot matrix, each on the scales of its row
    and its column, one lattice: the column's variable as the name over a
    panel, the row's as the name at its side."""
    for number, rows in enumerate(_squares(_frames(s.paths)), 1):
        n = len(rows)
        names = [_name(rows[i][i], s.texts) for i in range(n)]
        columns = [[row[i] for row in rows] for i in range(n)]
        xs, ys = [_scale(s.xs, "x", c) for c in columns], [_scale(s.ys, "y", r) for r in rows]
        if not all(names) or len(set(names)) < n or None in xs or None in ys:
            continue
        whole = (rows[-1][0][0], rows[-1][0][1], rows[0][-1][2], rows[0][-1][3])
        s.graphs = [g for g in s.graphs if not inside_rect(whole, mid_x(g["rect"]), mid_y(g["rect"]))]
        drawn = [path_bbox(p) for p in s.paths if not (p.stroke and p.stroke_rgb is not None and is_grey(p.stroke_rgb) and max(p.stroke_rgb) <= _DARK)]
        # (or markers set as letters of a font: 460-196's 10 000 ZapfDingbats discs)
        drawn += [(m.cx, m.cy, m.cx, m.cy) for m in s.page.drawn.glyph_symbols]
        given: set[int] = set()
        for i, row in enumerate(rows):
            for j, panel in enumerate(row):
                # (a panel of words alone, the correlations printed in one
                # half of ESEUR-227's figure 8.7, plots nothing)
                if not any(inside_rect(panel, mid_x(b), mid_y(b)) for b in drawn):
                    continue
                xa, ya = xs[j], ys[i]
                if i == j:
                    xa = _categories(panel, s.texts)
                if xa is None or ya is None:
                    continue
                pair = []
                for a, pos in ((xa, panel[1]), (ya, panel[0])):
                    pair.append(unlabelled_copy(a, pos) if id(a) in given else a)
                    given.add(id(a))
                g: GraphGeometry = {"x": pair[0], "y": pair[1], "rect": panel, "made_by": "matrix_graphs"}
                g["facet"] = {"grid": f"{s.page.number}.m{number}", "names": [names[j], names[i]], "title": "", "x_names": [names[j]],
                              "y_names": [names[i]], "x_group": "", "matrix": True}
                s.graphs.append(g)
        if s.debug:
            print(f"[debug] page {s.page.number} a scatter plot matrix of {n}: {', '.join(names)}", file=sys.stderr)
