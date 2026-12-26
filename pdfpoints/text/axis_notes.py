"""Notes a scale writes once at its end: powers of ten and offsets
("x 10^3", "1e6", matplotlib's "+1e6") applied to an axis's values, and
found for colour bars too.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import NamedTuple, cast

from ..geometry import exact_sum, frame_rect, frame_texts
from ..model import (
    Axis,
    Label,
    Labelled,
    Text,
    Turn,
    is_nominal,
    text_of,
)
from ..model.basic import resolve_named_tuple
from ..typing_compat import assert_never

_MULT_RE = re.compile(r"^(?:[x\u00d7*\u00b7\u22c5]\s*)?(?:10\^|1e)([+-]?\d+)$")


# matplotlib's offset at an axis's end, added to every value: "+1e6",
# "-2.5e3", "+1000000" (unicode minus read as "-")
# (a "+" or an exponent: a plain negative number beside an axis's end is a
# value - 2028-36058-001-007's mean valence "-1.55" printed beside its last bar)
_OFFSET_RE = re.compile(r"^(?:(\+)\s*(\d+(?:\.\d*)?)(?:e([+-]?\d+))?|([+-])\s*(\d+(?:\.\d*)?)e([+-]?\d+))$")
# matplotlib's power and offset in one text, "1e-11+1" or "1e-12+10e-1":
# value = label x 10^-11 + 1 (test_autoscale_tiny_range of matplotlib's tests)
_MULT_OFFSET_RE = re.compile(r"^1e([+-]?\d+)([+-]\s*\d+(?:\.\d*)?(?:e[+-]?\d+)?)$")
_QUARTER_DEG = 1.0     # turned by quarters within a degree
_MULT_BELOW_EMS = 0.5  # a multiplier from half a font size below the axis's end
_MULT_REACH_EMS = 3    # to 3 font sizes past it
_MULT_SIDE_EMS = 6     # beside the axis within 6 font sizes
_MULT_LEVEL_EMS = 2.5  # level with its labels within 2.5 font sizes


class ScaleNote(NamedTuple):
    """A note written once at a scale's end (scale_notes): a power of ten
    ("x10^-9", "1e7": `power`), an offset added to every value ("+1e6":
    `offset`), or both ("1e-11+1": value = label x 10^power + offset)."""
    text: Text
    power: int | None
    offset: float | None


resolve_named_tuple(ScaleNote, globals())


def scale_notes(texts: Sequence[Text], turned: bool = False) -> list[ScaleNote]:
    """The detector of scale-end notes, for axes (apply_axis_multipliers)
    and colour bars (charts.colourbar): every unturned text (or `turned`, any) that reads as a
    power of ten or as an offset, in text order.  Where a scale takes one
    is each scale's own decision (_axis_note_distance, colourbar's
    _bar_note_distance): the nearest in place."""
    out: list[ScaleNote] = []
    for t in texts:
        if t.rotated and not turned:
            continue
        s = _plain(t)
        both = _MULT_OFFSET_RE.match(s)
        if both:
            off = _offset_value(both.group(2).replace(" ", ""))
            if off is not None:
                out.append(ScaleNote(t, int(both.group(1)), off))
                continue
        m = _MULT_RE.match(s)
        if m:
            out.append(ScaleNote(t, int(m.group(1)), None))
            continue
        v = _offset_value(s)
        if v is not None:
            out.append(ScaleNote(t, None, v))
    return out


def _offset_value(s: str) -> float | None:
    """An offset text's value ("+1e6", "-2.5e3", "+1000000"), else None."""
    o = _OFFSET_RE.match(s)
    if not o:
        return None
    sign, mant, ex = (o.group(1), o.group(2), o.group(3)) if o.group(1) else \
        (o.group(4), o.group(5), o.group(6))
    v = float(mant) * 10.0 ** int(ex or 0)
    return -v if sign == "-" else v


def _axis_note_distance(a: Axis, labels: Sequence[Labelled], t: Text) -> float | None:
    """How far a note is from axis a's end, or None when it is not where
    an axis's note is written: above a y axis's top (from half a font size
    below it to 3 above, beside the axis within 6 sizes), or past an x
    axis's end within 3 sizes, level with its labels within 2.5."""
    s = t.size
    b = t.bbox
    if a["orient"] == "y":
        # (beside its labels, when they stand across the plot from the line
        # taken: pdf-stress seed 21's 5ad12701ddcb, labels right of grid
        # lines alone)
        at = [tx.bbox for _, tx in labels]
        left, right = min(q[0] for q in at), max(q[2] for q in at)
        far = left > a["pos"] + _MULT_SIDE_EMS * s
        ok = a["hi"] - _MULT_BELOW_EMS * s <= b[1] <= a["hi"] + _MULT_REACH_EMS * s and (
            a["pos"] - _MULT_SIDE_EMS * s <= b[0] <= a["pos"] + 2 * s or
            far and left - _MULT_SIDE_EMS * s <= b[0] <= right + 2 * s)
        d = abs(b[1] - a["hi"])
    else:
        lab_c = exact_sum(tx.center[1] for _, tx in labels) / len(labels)
        # (its span reaching the axis's end: pgfplots sets "·10^-6"
        # under the end, ending there, 2.3 font sizes long)
        d = max(b[0] - a["hi"], a["hi"] - b[2], 0.0)
        ok = d <= _MULT_REACH_EMS * s and abs(t.center[1] - lab_c) <= _MULT_LEVEL_EMS * s
    return d if ok else None


_QUARTER_AT: dict[int, Turn] = {0: 0, 90: 90, -90: -90, 180: 180, -180: 180, 270: -90}


def _quarter(t: Text) -> Turn | None:
    """The quarter turn a text is set at (0, 90, -90 or 180), else None."""
    ang = t.angle
    q = round(ang / 90.0) * 90
    return None if abs(ang - q) > _QUARTER_DEG else _QUARTER_AT.get(q)


def _turned_back(a: Axis, labels: Sequence[Labelled], t: Text, rot: Turn) -> tuple[Axis, list[Labelled], Text]:
    """Axis, labels and note as they stand with the page turned so that
    the note is upright."""
    box = (a["pos"], a["lo"], a["pos"], a["hi"]) if a["orient"] == "y" else (a["lo"], a["pos"], a["hi"], a["pos"])
    x0, y0, x1, y1 = frame_rect(box, rot)
    b = a.copy()
    if abs(x1 - x0) <= abs(y1 - y0):
        b["orient"], b["pos"], b["lo"], b["hi"] = "y", x0, min(y0, y1), max(y0, y1)
    else:
        b["orient"], b["pos"], b["lo"], b["hi"] = "x", y0, min(x0, x1), max(x0, x1)
    turned = frame_texts([tx for _, tx in labels if isinstance(tx, Text)], rot)
    moved = [cast("Labelled", (lab[0], tx)) for lab, tx in zip(labels, turned)]
    return b, moved, frame_texts([t], rot)[0]


def apply_axis_multipliers(axes: list[Axis], texts: list[Text]) -> list[Axis]:
    """Scale factors written once at the end of an axis, e.g. 'x10^-9' above
    the top of a y axis or at the right end of an x axis.  (The 'x' itself
    is often a symbol glyph or a drawing, so only '10^n' may remain.)
    matplotlib writes them "1e-6", and an offset added to every value
    "+1e6" (the user's matplotlib-pdf-sigdigits pages 3 and 4).  The
    texts used so are taken out of `texts`: notes of their axes.
    (scale_notes finds the notes; _axis_note_distance decides which an
    axis takes.)"""
    used = {id(tx) for a in axes for _, tx in a.get("labels", ())}
    notes: set[int] = set()          # the multipliers and offsets used
    found = scale_notes(texts, turned=True)
    for a in axes:
        labels = a.get("labels") or []
        if is_nominal(a) or not labels:
            continue
        if any(_MULT_RE.match(_plain(tx)) for _, tx in labels):
            continue                 # labels are powers of ten themselves
        best: tuple[float, int, Text] | None = None
        offset: tuple[float, float, Text] | None = None
        linear = a["map"]["kind"] == "linear"
        for n in found:
            t = n.text
            if id(t) in used or (n.power is None and not linear):
                continue
            if n.power is not None and n.offset is not None and not linear:
                continue
            # (labels and note turned alike: a chart turned on its page,
            # read upright - pdf-stress seed 21's 35518fdf18e6, 5ad12701ddcb)
            rot = _quarter(t)
            if rot is None or rot and any(not isinstance(tx, Text) or _quarter(tx) != rot for _, tx in labels):
                continue
            d = _axis_note_distance(*_turned_back(a, labels, t, rot)) if rot else _axis_note_distance(a, labels, t)
            if d is None:
                continue
            if n.power is not None and n.offset is not None:
                if (best is None or d < best[0]) and (offset is None or d < offset[0]):
                    best, offset = (d, n.power, t), (d, n.offset, t)
            elif n.power is not None and (best is None or d < best[0]):
                best = (d, n.power, t)
            elif n.offset is not None and (offset is None or d < offset[0]):
                # (matplotlib's offset text: the user's matplotlib-pdf-
                # sigdigits page 3, x 1000000 .. 1000001 labelled 0 ... 1
                # and "+1e6")
                offset = (d, n.offset, t)
        if offset:
            mp = a["map"].copy()
            if mp["kind"] == "linear":
                mp["b"] += offset[1]
                a["map"] = mp
                a["offset"] = offset[1]
                used.add(id(offset[2]))
                notes.add(id(offset[2]))
        if best:
            e = best[1]
            mp = a["map"].copy()
            if mp["kind"] == "log":
                mp["b"] += e
            elif mp["kind"] == "func":
                mp["mult"] *= 10.0 ** e
                mp["range"] = mp.get("range", 1.0) * 10.0 ** e
            elif mp["kind"] != "linear" and mp["kind"] != "piecewise":
                assert_never(mp)
            else:
                mp["a"] *= 10.0 ** e
                mp["b"] *= 10.0 ** e
                if mp["kind"] == "piecewise":
                    mp["pieces"] = [(c, pa * 10.0 ** e, pb * 10.0 ** e) for c, pa, pb in mp["pieces"]]
                mp["range"] = mp.get("range", 1.0) * 10.0 ** e
            a["map"] = mp
            a["multiplier"] = e
            if "offset" in a and mp["kind"] == "linear":
                # (an offset is in the axis's own units, not multiplied:
                # "1e-6" and "+1e6" together read value * 1e-6 + 1e6)
                mp["b"] += a["offset"] - a["offset"] * 10.0 ** e
            used.add(id(best[2]))
            notes.add(id(best[2]))
    # (the multipliers and offsets are notes of their axes: no data labels,
    # titles or legend names)
    if notes:
        texts[:] = [t for t in texts if id(t) not in notes]
    return axes


def _plain(t: Label) -> str:
    """A text stripped, with a unicode minus as "-" (matplotlib's "1e\u22126")."""
    return text_of(t).strip().replace("\u2212", "-")
