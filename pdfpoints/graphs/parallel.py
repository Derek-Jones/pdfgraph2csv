"""Parallel coordinates: upright axes side by side, each with its own scale,
the data lines crossing them.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from ..geometry import median, union_box
from ..model import (
    Axis,
    ScaleAxis,
    Text,
)
from .radial_common import Chart

_PAR_MIN = 3             # parallel coordinates: 3 axes or more
_PAR_SAME = 0.03         # of one extent within 3% of their length
_PAR_EVEN = 0.1          # evenly spaced within 10%
_PAR_NAME_EMS = 2.5      # each named by a word centred within 2.5 font sizes past an end
_PAR_LABELS_MIN = 3      # each with a scale of 3 labels or more


def parallel_chart(axes: Sequence[Axis], used: set[int], texts: list[Text]) -> Chart | None:
    """Parallel coordinates: three or more upright axes that no graph
    pairs, each with a line, a numeric scale of 3 labels or more and a
    name (a text with letters centred on it within 2.5 font sizes past
    its foot or its top), of one extent (within 3% of their length) and
    evenly spaced (within 10%).  None otherwise.  mpl-parallel."""
    cands = [a for a in axes if a["orient"] == "y" and id(a) not in used and a.get("has_line") and
             a["map"]["kind"] in ("linear", "log", "func") and len(a.get("labels") or ()) >= _PAR_LABELS_MIN]
    best: list[tuple[float, str, ScaleAxis]] = []
    for a in cands:
        length = a["hi"] - a["lo"]
        row = [b for b in cands if abs(b["lo"] - a["lo"]) <= _PAR_SAME * length and
               abs(b["hi"] - a["hi"]) <= _PAR_SAME * length]
        row.sort(key=lambda b: b["pos"])
        named = []
        for b in row:
            name = None
            for t in texts:
                s = t.get("size") or 1.0
                if not re.search(r"[^\W\d_]", t.get("text") or "") or abs(t["center"][0] - b["pos"]) > _PAR_NAME_EMS * s:
                    continue
                if 0 < b["lo"] - t["center"][1] <= _PAR_NAME_EMS * s or 0 < t["center"][1] - b["hi"] <= _PAR_NAME_EMS * s:
                    name = (t.get("text") or "").strip()
                    break
            if name:
                named.append((b["pos"], name, b))
        if len(named) < _PAR_MIN or len(named) <= len(best):
            continue
        gaps = [q[0] - p[0] for p, q in zip(named, named[1:])]
        g = median(gaps)
        if g <= 0 or any(abs(d - g) > _PAR_EVEN * g for d in gaps) or len({n for _, n, _ in named}) < len(named):
            continue
        best = named
    if not best:
        return None
    xs = [x for x, _, _ in best]
    box = (min(xs), min(b["lo"] for _, _, b in best), max(xs), max(b["hi"] for _, _, b in best))
    c = Chart("parallel", box)
    c.parallel = best
    used_ids = {id(t) for _, _, b in best for _, t in b.get("labels") or ()}
    names = {n for _, n, _ in best}
    c.labels = used_ids | {id(t) for t in texts if (t.get("text") or "").strip() in names}
    c.label_box = union_box([box, *[t["bbox"] for _, _, b in best for _, t in b.get("labels") or ()],
                             *[t["bbox"] for t in texts if (t.get("text") or "").strip() in names]])
    c.grid = set()
    return c
