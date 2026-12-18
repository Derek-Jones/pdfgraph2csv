"""Numbers partly drawn as paths: a minus sign drawn as a bar before a
number (matplotlib's Type 3 fonts, R, Excel, cairo), a fraction's bar
between two numbers, the dashes of a date drawn between its numbers.
Each becomes part of the number's text.
"""

from __future__ import annotations

import math
import re
from typing import cast

from ..geometry import (
    height,
    mid_x,
    mid_y,
    path_bbox,
    straight_segments,
    subpath_bbox,
    union_box,
    width,
)
from ..model import Box, Path, Text, text_of
from ..parse import (
    parse_date,
    parse_number,
)
from .words import SUPER_RAISE_HI, SUPER_RAISE_LO, power_base

_FRAC_ALIGN_EMS = 0.25  # a fraction's numbers centred within 0.25 of their size
_FRAC_STEP_LO = 0.7     # baselines 0.7 to 1.4 sizes apart
_FRAC_STEP_HI = 1.4
_FRAC_BAR_EMS = 0.12    # its bar under 0.12 of their size thick,
_FRAC_GAP_EMS = 0.25    # in the gap between them (within 0.25 of their size)
_FRAC_RE = re.compile(r"\d{1,3}")


def stacked_fractions(words: list[Text], paths: list[Path]) -> list[Text]:
    """A whole number over another, centred one above the other with a
    level bar between them as wide as either (filled or stroked, thin),
    is a fraction, joined into one text "1\u20442" of value 1/2: mathtext's
    \\frac, the label 1/2 of matplotlib's logit axes (mpl-scale-logit).
    Returns the words."""
    nums = [t for t in words if not t.get("rotated") and _FRAC_RE.fullmatch(text_of(t).strip())]
    if len(nums) < 2:
        return words
    bars = []
    for p in paths:
        b = path_bbox(p)
        # (filled: mathtext and TeX fill their fraction bars; the strokes
        # of '+' markers between stacked legend numbers are no bars -
        # plus-symbols-log-axes)
        if p.fill and width(b) > 0 and height(b) < 2.0 and len(p.subpaths) == 1:
            bars.append(b)
    if not bars:
        return words
    gone: set[int] = set()
    new: list[Text] = []
    for top in nums:
        for bot in nums:
            if top is bot or id(top) in gone or id(bot) in gone:
                continue
            sz = top["size"]
            if abs(bot["size"] - sz) > 0.05 * sz:
                continue
            step = top["p0"][1] - bot["p0"][1]
            if not _FRAC_STEP_LO * sz <= step <= _FRAC_STEP_HI * sz or \
                    abs(top["center"][0] - bot["center"][0]) > _FRAC_ALIGN_EMS * sz:
                continue
            w = max(width(top["bbox"]), width(bot["bbox"]))
            cx = 0.5 * (top["center"][0] + bot["center"][0])
            if not any(b[1] >= bot["bbox"][3] - _FRAC_GAP_EMS * sz and b[3] <= top["bbox"][1] + _FRAC_GAP_EMS * sz and
                       b[3] - b[1] <= _FRAC_BAR_EMS * sz and width(b) >= 0.8 * w and
                       b[0] <= cx <= b[2] and width(b) <= 3 * w for b in bars):
                continue
            den = float(text_of(bot).strip())
            if den == 0:
                continue
            box = (min(top["bbox"][0], bot["bbox"][0]), bot["bbox"][1],
                   max(top["bbox"][2], bot["bbox"][2]), top["bbox"][3])
            mid = (mid_x(box), mid_y(box))
            text = text_of(top).strip() + "\u2044" + text_of(bot).strip()
            new.append({**bot, "text": text, "bbox": box, "center": mid,
                        "p0": (box[0], bot["p0"][1]), "p1": (box[2], bot["p0"][1]),
                        "value": float(text_of(top).strip()) / den, "date": False})
            gone.update((id(top), id(bot)))
    if not new:
        return words
    return [t for t in words if id(t) not in gone] + new


_RULE_AXIS_PT = 0.1       # an axis-aligned rule: ends within 0.1 pt across
_RULE_MIN_PT = 20         # rules 20 pt or more long
_CLIP_SLACK_PT = 0.5      # inside its clip within 0.5 pt
_MINUS_ASPECT = 2.5       # a minus is 2.5 times as long as thick
_MINUS_WORD_CURVES = 2    # not in a path of two curved contours or more, a word (s10664-023-10339-2-027)
_MINUS_CELL_PT = 8.0      # minus candidates filed in cells of 8 pt
_MINUS_BEFORE_EMS = 0.5   # a minus ends within 0.5 of a font size before the number
_MINUS_OVERLAP_EMS = 0.1  # or overlaps it by 0.1
_MINUS_MAX_W = 0.9        # a minus is under 0.9 of a font size long
_MINUS_MAX_H = 0.2        # and under 0.2 thick
_MINUS_LO_EMS = 0.1       # its middle 0.1 to 0.55 of a font size above the baseline
_MINUS_HI_EMS = 0.55      # (the highest minus)
_ON_RULE_PT = 0.3         # a dash on a rule's end within 0.3 pt is the rule's
_RULE_ROW_PT = 0.1        # rows of dashes level within 0.1 pt
_DASH_ROW_GAP_PT = 8.0    # dashes of a row 2 to 8 pt apart
_DASH_ALIKE_PT = 0.05     # dashes alike within 0.05 pt
_DASH_ROW_MIN = 3         # ticks in a sloped row: three or more (dm-book-640: five)
_DASH_LINE_PT = 0.5       # their middles on one line within 0.5 pt (dm-book-640)


def attach_vector_minus(texts: list[Text], paths: list[Path]) -> None:
    """Some generators (e.g. matplotlib with Type3 fonts) draw the minus sign
    of a tick label as a filled path instead of text.  Find a thin horizontal
    bar just left of a numeric label and make the label negative."""
    bars, uprights, axis_lines = [], set(), []
    for p in paths:
        clip = p.clip
        for a, e in straight_segments(p.subpaths):
            if abs(a[0] - e[0]) < _RULE_AXIS_PT and abs(a[1] - e[1]) >= _RULE_MIN_PT:
                ly0, ly1 = min(a[1], e[1]), max(a[1], e[1])
                if clip is not None:
                    # only the part in view: the error bars of 2401.16279-023's
                    # log bar chart run off the page (to y = -49419), clipped,
                    # past the minus sign of a "10^-1" in another graph
                    if not clip[0] - _CLIP_SLACK_PT <= a[0] <= clip[2] + _CLIP_SLACK_PT:
                        continue
                    ly0, ly1 = max(ly0, clip[1]), min(ly1, clip[3])
                    if ly1 - ly0 < _RULE_MIN_PT:
                        continue
                axis_lines.append((a[0], ly0, ly1))
        # (a path of curved contours is an outlined word: its bars are
        # letters' strokes, no minus - s10664-023-10339-2-027's turned
        # "Characteristic-1", whose hyphen made "0.75" negative)
        word = sum(1 for sp in p.subpaths if sp.segs.has_curves()) >= _MINUS_WORD_CURVES
        for sp in p.subpaths:
            x0, y0, x1, y1 = subpath_bbox(sp)
            w, h = x1 - x0, y1 - y0
            if w > 0 and w > _MINUS_ASPECT * h and not word:
                bars.append((x0, y0, x1, y1))
            elif h > 0 and h > _MINUS_ASPECT * w:
                uprights.add((round((x0 + x1) / 2, 1), round((y0 + y1) / 2, 1)))
    # only dashes that could be a number's minus sign are looked at
    # further (2305.15675v1-015: 34 000 dashes, each compared with every
    # other and every axis line, took four minutes)
    nums = [t for t in texts
            if t["value"] is not None and not t["rotated"] and not text_of(t).strip().startswith("-")]
    cell = _MINUS_CELL_PT
    near = {}
    for t in nums:
        s = t["size"] or 1.0
        for gx in range(int((t["bbox"][0] - _MINUS_BEFORE_EMS * s) // cell), int((t["bbox"][0] + _MINUS_OVERLAP_EMS * s) // cell) + 1):
            near.setdefault((gx, int(t["p0"][1] // cell)), []).append(t)
            near.setdefault((gx, int(t["p0"][1] // cell) + 1), []).append(t)

    def may_be_minus(b: Box) -> bool:
        x0, y0, x1, y1 = b
        for t in near.get((int(x1 // cell), int(((y0 + y1) / 2) // cell)), ()):
            s = t["size"] or 1.0
            if (x1 - x0) < _MINUS_MAX_W * s and (y1 - y0) < _MINUS_MAX_H * s and \
                    t["bbox"][0] - _MINUS_BEFORE_EMS * s <= x1 <= t["bbox"][0] + _MINUS_OVERLAP_EMS * s and \
                    t["p0"][1] + _MINUS_LO_EMS * s <= (y0 + y1) / 2 <= t["p0"][1] + _MINUS_HI_EMS * s:
                return True
        return False
    by_height = {}
    for b in bars:
        by_height.setdefault(round(b[1], 1), []).append(b)
    all_bars = bars
    bars = [b for b in bars if may_be_minus(b)]
    # the cross bar of a '+' marker is no minus sign
    bars = [b for b in bars
            if (round(mid_x(b), 1), round(mid_y(b), 1)) not in uprights]
    # nor is a tick mark touching a vertical axis or frame line, or crossed
    # by one (Memory_systems_cacheDRAMdisk-062's right axis: ticks across
    # the line, 50 ... 250 read as -50 ... -250)
    bars = [b for b in bars
            if not any((min(abs(b[0] - lx), abs(b[2] - lx)) <= _ON_RULE_PT or b[0] < lx < b[2]) and
                       ly0 - _CLIP_SLACK_PT <= b[1] <= ly1 + _CLIP_SLACK_PT
                       for lx, ly0, ly1 in axis_lines)]
    # nor a tick of a colour bar: ggplot marks each value on both edges of
    # the bar, two dashes of one length at one height (Maj-Petr_PhD-077's
    # "1e+06" read as "-1e+06")
    def twinned(b: Box) -> bool:
        return any(o is not b and abs(o[1] - b[1]) <= _DASH_ALIKE_PT and abs(o[3] - b[3]) <= _DASH_ALIKE_PT and
                   abs((width(o)) - (width(b))) <= _DASH_ALIKE_PT and
                   2.0 <= abs(o[0] - b[0]) <= _DASH_ROW_GAP_PT
                   for k in (round(b[1] - _RULE_ROW_PT, 1), round(b[1], 1), round(b[1] + _RULE_ROW_PT, 1))
                   for o in by_height.get(k, ()))
    bars = [b for b in bars if not twinned(b)]
    del all_bars
    found = []                              # (label, its bar)
    for t in texts:
        if t["value"] is None or t["rotated"] or text_of(t).strip().startswith("-"):
            continue
        s = t["size"] or 1.0
        bx0 = t["bbox"][0]
        base = t["p0"][1]
        for b in bars:
            x0, y0, x1, y1 = b
            if (x1 - x0) < _MINUS_MAX_W * s and (y1 - y0) < _MINUS_MAX_H * s and \
                    bx0 - _MINUS_BEFORE_EMS * s <= x1 <= bx0 + _MINUS_OVERLAP_EMS * s and \
                    base + _MINUS_LO_EMS * s <= (y0 + y1) / 2 <= base + _MINUS_HI_EMS * s:
                found.append((t, b))
                break
    # nor are the dashes of a column (one left and right edge) one of
    # which stands before a 0: no axis labels a value -0, so they are the
    # ticks of a colour bar with no outline (2602.04824v1-010: seaborn's
    # 0 ... 7 read as -0 ... -7)
    cols = {}
    for t, b in found:
        cols.setdefault((round(b[0], 1), round(b[2], 1)), []).append(t)
    ticks = {k for k, ts in cols.items() if len(ts) >= 2 and any(t["value"] == 0 for t in ts)}
    # (and dashes of one length in a straight row along a slanted side, one
    # before a 0: dm-book-640's ternary plot, its right side's ticks before
    # 0 ... 0.8 read as -0 ... -0.8)
    rows: dict[float, list[tuple[Text, Box]]] = {}
    for t, b in found:
        rows.setdefault(round(width(b), 1), []).append((t, b))
    sloped = set()
    for grp in rows.values():
        if len(grp) >= _DASH_ROW_MIN and any(t["value"] == 0 for t, _ in grp):
            ms = [(mid_x(b), mid_y(b)) for _, b in grp]
            (ax, ay), (bx, by) = ms[0], max(ms, key=lambda q: math.dist(q, ms[0]))
            ln = math.dist((ax, ay), (bx, by))
            if ln > 0 and all(abs((q[0] - ax) * (by - ay) - (q[1] - ay) * (bx - ax)) / ln <= _DASH_LINE_PT for q in ms):
                sloped |= {id(b) for _, b in grp}
    for t, b in found:
        if (round(b[0], 1), round(b[2], 1)) in ticks or id(b) in sloped:
            continue
        x0 = b[0]
        t["value"] = -cast(float, t["value"])
        t["text"] = "-" + text_of(t)
        t["bbox"] = (x0, t["bbox"][1], t["bbox"][2], t["bbox"][3])
        t["center"] = ((x0 + t["bbox"][2]) / 2, t["center"][1])
        t["_minus_x0"] = x0
    _join_vector_minus_exponents(texts)


_EXP_BASE_MAX = 0.9    # an exponent is under 0.9 of the base's size
_EXP_BEFORE_EMS = 0.1  # its minus starts from 0.1 of a font size before the base's end
_EXP_AFTER_EMS = 0.4   # to 0.4 after it


def _join_vector_minus_exponents(texts: list[Text]) -> None:
    """'10' and a smaller raised exponent whose minus sign is a drawn bar
    between them (attach_vector_minus made the exponent '-2') are one label,
    10^-2: matplotlib's mathtext draws the minus of 2401.16279-023's
    "10^{-2}" and "10^{-1}" as filled bars, and the gap the bar takes kept
    merge_texts from joining the exponent (both labels read 10).  The bar
    must start within 0.4 of the base's size after the base's end, the
    exponent be smaller than 0.9 of it and raised 0.15 to 0.8 of it above
    its baseline."""
    drop = set()
    for t in texts:
        x0 = t.pop("_minus_x0", None)
        if x0 is None or t["rotated"]:
            continue
        for o in texts:
            if o is t or id(o) in drop or o["rotated"] or o["value"] is None:
                continue
            s = o["size"] or 1.0
            if not power_base(text_of(o)) or t["size"] >= _EXP_BASE_MAX * s:
                continue
            raise_ = t["p0"][1] - o["p0"][1]
            if (o["bbox"][2] - _EXP_BEFORE_EMS * s <= x0 <= o["bbox"][2] + _EXP_AFTER_EMS * s
                    and SUPER_RAISE_LO * s < raise_ < SUPER_RAISE_HI * s):
                o["text"] = text_of(o).strip() + "^" + text_of(t).strip()
                o["value"] = parse_number(text_of(o))
                o["p1"] = (t["p1"][0], o["p1"][1])
                o["bbox"] = (o["bbox"][0], o["bbox"][1], max(o["bbox"][2], t["bbox"][2]), o["bbox"][3])
                o["center"] = (mid_x(o["bbox"]), o["center"][1])
                drop.add(id(t))
                break
    if drop:
        texts[:] = [t for t in texts if id(t) not in drop]


_DATE_DASH_EMS = 0.8     # a date's dash: a drawn bar at most 0.8 of the size long,
_DATE_GAP_EMS = 0.8      # in a gap of at most 0.8 of the size between two numbers,
_DATE_MID_FRAC = 0.35    # at their mid-height (within 35% of their height)
_DATE_LEVEL_FRAC = 0.2   # the numbers level within 20% of their height


def join_dashed_dates(texts: list[Text], paths: list[Path]) -> list[Text]:
    """Numbers set in a row with a drawn dash in each gap between them, read
    as one date when the joined text is one ("2019" "05" "13" ->
    "2019-05-13"): 2101.10789-008's date labels, their digits outlined
    (read by shape) and their hyphens separate filled bars, which the
    digit reader does not take.  The pieces are replaced by the date.
    Returns the texts."""
    nums = sorted((t for t in texts if t["value"] is not None and not t.get("rotated") and
                   re.fullmatch(r"\d{1,4}", (t.get("text") or "").strip())),
                  key=lambda t: t["bbox"][0])
    if len(nums) < 2:
        return texts
    bars = []
    for p in paths:
        if not p.fill:
            continue
        for sp in p.subpaths:
            x0, y0, x1, y1 = subpath_bbox(sp)
            if x1 - x0 > _MINUS_ASPECT * (y1 - y0) > 0:
                bars.append((x0, y0, x1, y1))
    if not bars:
        return texts

    def dash_between(a: Text, b: Text) -> bool:
        ab, bb = a["bbox"], b["bbox"]
        s = max(a["size"] or 1.0, b["size"] or 1.0)
        h = max(height(ab), height(bb))
        if not 0 <= bb[0] - ab[2] <= _DATE_GAP_EMS * s or \
                abs(ab[1] - bb[1]) > _DATE_LEVEL_FRAC * h or abs(ab[3] - bb[3]) > _DATE_LEVEL_FRAC * h:
            return False
        mid = 0.25 * (ab[1] + ab[3] + bb[1] + bb[3])
        return any(ab[2] - 0.5 <= q[0] and q[2] <= bb[0] + 0.5 and width(q) <= _DATE_DASH_EMS * s and
                   abs(mid_y(q) - mid) <= _DATE_MID_FRAC * h for q in bars)
    gone: set[int] = set()
    joined: list[Text] = []
    for i, a in enumerate(nums):
        if id(a) in gone:
            continue
        run = [a]
        for b in nums[i + 1:]:
            if id(b) in gone:
                continue
            if b["bbox"][0] - run[-1]["bbox"][2] > _DATE_GAP_EMS * max(run[-1]["size"] or 1.0, 1.0):
                if b["bbox"][0] > run[-1]["bbox"][2]:
                    break
                continue
            if dash_between(run[-1], b):
                run.append(b)
        if len(run) < 2:
            continue
        text = "-".join(text_of(t).strip() for t in run)
        if parse_date(text) is None:
            continue
        box = union_box([t["bbox"] for t in run])
        u: Text = {**a, "text": text, "bbox": box, "value": parse_number(text), "date": True,
                   "center": (0.5 * (box[0] + box[2]), 0.5 * (box[1] + box[3]))}
        if "p1" in run[-1]:
            u["p1"] = run[-1]["p1"]
        joined.append(u)
        gone.update(id(t) for t in run)
    if not joined:
        return texts
    return [t for t in texts if id(t) not in gone] + joined
