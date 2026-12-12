"""Series names for box plots dodged by series (one box per series side
by side at each category, in the same order): a box with no name takes
the name of its slot, and an outlier on a box's centre line the box's.
"""

from __future__ import annotations

from ..charts import BOX_SHAPES
from .row_record import Row


def _x_num(r: Row) -> float:
    """A row's x as the number it is (name_box_slots: rows of a numeric x)."""
    v = r.x_value()
    assert v is not None, "a box's x is a number"
    return v


_SLOTS_MIN = 4       # box slots named with 4 boxes or more
_SLOT_TOL = 0.03     # slots match within 0.03
_SLOTS_FILLED = 3    # a blank slot among 3 or more
_SLOT_CENTRE = 0.02  # centres on a slot within 0.02


def name_box_slots(rows: list[Row]) -> None:
    """Box plots dodged by series (ggplot: one box per series side by side
    at each category, always in the same order) give each series a slot,
    the same offset from the category's position.  Seongmin-PhD-044's ORBS
    boxes of no height are drawn without their fill, only the dark outline,
    and name no series by colour: a box with no name takes the one name of
    the named boxes in its slot (offsets within 0.03 of the category
    spacing's unit); when one slot of three or more (two boxes or more in
    each) has no named box and one series name of the page's box plots is
    used by no other slot, the slot is that series.  Then an unnamed point standing on a
    box's centre line (within 0.02; an outlier) takes the box's name, when
    one box only is there."""
    page_names = {}
    for r in rows:
        if r["symbol"] in BOX_SHAPES and r["series"] and not r["legend_key"]:
            page_names.setdefault(r["page"], set()).add(r["series"])
    by_graph = {}
    for r in rows:
        if r["legend_key"] or r.x_value() is None:
            continue
        by_graph.setdefault((r["page"], r["graph"]), []).append(r)
    for rs in by_graph.values():
        boxes = [r for r in rs if r["symbol"] == "box-median"]
        if len(boxes) < _SLOTS_MIN:
            continue
        # slots: offsets from the nearest whole category position
        # (each slot's offset, and its rows, side by side)
        offsets: list[float] = []
        members_of: list[list[Row]] = []
        for r in boxes:
            o = _x_num(r) - round(_x_num(r))
            for n, so in enumerate(offsets):
                if abs(so - o) <= _SLOT_TOL:
                    members_of[n].append(r)
                    break
            else:
                offsets.append(o)
                members_of.append([r])
        rename: dict[float, str] = {}
        slot_name: list[str | None] = []
        for members in members_of:
            names = {r["series"] for r in members if r["series"]}
            slot_name.append(names.pop() if len(names) == 1 else None)
        # one slot with no name, one of the page's box names unused here:
        # the slot is that series (Seongmin-PhD-044's ORBS slot, all its
        # boxes flat in the deleted-lines panels)
        blank = [k for k, nm in enumerate(slot_name) if nm is None]
        if len(blank) == 1 and len(members_of) >= _SLOTS_FILLED and \
                all(len(ms) >= 2 for ms in members_of):
            left = page_names.get(rs[0]["page"], set()) - set(slot_name)
            if len(left) == 1 and not any(r["series"] for r in members_of[blank[0]]):
                slot_name[blank[0]] = left.pop()
        for members, nm in zip(members_of, slot_name):
            if nm:
                for r in members:
                    if not r["series"]:
                        rename[round(_x_num(r), 9)] = nm
        if rename:
            for r in rs:
                if r["symbol"] in BOX_SHAPES and not r["series"]:
                    r["series"] = rename.get(round(_x_num(r), 9), "")
        centres = [(_x_num(r), r["series"]) for r in boxes
                   if r["series"] or round(_x_num(r), 9) in rename]
        centres = [(x, s or rename[round(x, 9)]) for x, s in centres]
        for r in rs:
            if r["symbol"] in BOX_SHAPES or r["series"]:
                continue
            on = {s for x, s in centres if abs(x - _x_num(r)) <= _SLOT_CENTRE}
            if len(on) == 1:
                r["series"] = on.pop()
