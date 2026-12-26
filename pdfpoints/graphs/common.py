"""Thresholds and tests the steps of building graphs share."""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..model import Axis

if TYPE_CHECKING:
    from ..page import Page

BARE_MIN_TICKS = 3      # a bare axis has 3 ticks or more
TICK_TOL_PT = 0.5       # ticks agree within 0.5 pt
TICK_TOL_FRAC = 0.005   # or 0.5% of the span
END_TOL_FRAC = 0.01     # ends agree within 1% of the span


_OWN_SIZE = 0.05         # of the labels' size within 5%
_OWN_GAP_EMS = 1.5       # a number under a plot's foot: its top within one and a half of its size (0.3)


def own_number(shared: Axis, foot: float, page: Page) -> bool:
    """Does a number of the shared labels' size stand under this plot's own
    foot, middle on a tick of the shared axis or not, within its span?"""
    own = {id(t) for _, t in shared.get("labels") or ()}
    size = next((t.size for _, t in shared.get("labels") or ()), None)
    return size is not None and any(
        t.value is not None and id(t) not in own and not t.rotated and abs(t.size - size) <= _OWN_SIZE * size and
        shared["lo"] - 1.0 <= t.center[0] <= shared["hi"] + 1.0 and 0 <= foot - t.bbox[3] <= _OWN_GAP_EMS * size
        for t in page.text_facts.nominal_texts)
