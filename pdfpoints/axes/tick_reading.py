"""Tick labels read top-down, once the axes are found: text that no axis
took, standing at a tick (or where a tick should be), read as a number,
part of a number, a number with a unit or a date, and kept when it agrees
with what the axis says belongs there.

Two passes (stages.graphs.find_page_graphs, after merge_tickless_labels):

- `read_missing_labels`: a scale axis with labels at some of its ticks
  takes the labels it lacks at the others, and (linear axes) in the gaps
  of an evenly stepped run of labels, where a tick may be hidden under a
  fill.  Its map is not refitted: a reading must agree with it.
- `read_bare_rows`: a row of ticks no label was found for
  (page.axis_facts.bare_axes) becomes an axis when three readings or more
  beside it fit one linear scale.

A reading is a text alone, a word of a text (a row of labels run together
into one text: "0 20 40 60"), or neighbouring fragments of one label
joined ("1" "." "5"); a label made of a word or of fragments is a new text
that lists the texts it came from under "pieces" (build.labels_in_use and
the later stages' own-label checks count them as used).
"""

from __future__ import annotations

import bisect
import math
import re
import sys
from collections.abc import Iterator
from typing import TYPE_CHECKING, cast

from ..geometry import median
from ..model import (
    Axis,
    BareAxis,
    Box,
    Label,
    Labelled,
    Line,
    ScaleAxis,
    ScaleTicks,
    Text,
    as_category,
    as_scale,
    axis_copy,
    new_axis,
    text_of,
)
from ..parse import parse_number
from ..scales import fit_axis
from ..text.labels import snapped_angle
from .build import labels_in_use

if TYPE_CHECKING:
    from ..page import Page


_READ_POS_FRAC = 0.4     # a reading centred on its tick within 0.4 of the tick spacing
_READ_DIST_EMS = 1.0     # at the labels' distance from the axis line, within a font size
_READ_SIZE_FRAC = 0.25   # in the labels' size, within 25%
_READ_AGREE_FRAC = 0.01  # agreeing with the axis's map within 1% of its labels' range (log10 for log axes)
_READ_END_PT = 0.5       # places within the axis's extent, to 0.5 pt
_STEP_WHOLE_FRAC = 0.02  # a gap in a run of labels: a whole number of value steps, within 2%
_STEP_MAX_MISSING = 4    # at most 4 values missing in one gap
_JOIN_GAP_EMS = 0.5      # fragments joined: under half a font size apart
_JOIN_OVERLAP_EMS = 0.2  # (or overlapping by a fifth of one)
_JOIN_LEVEL_EMS = 0.3    # on one baseline, within 0.3 of a font size
_JOIN_SIZE_FRAC = 0.1    # in one size, within 10%
_JOIN_MAX = 3            # at most three fragments
_BARE_MIN = 3            # a bare row: three readings or more
_BARE_REACH_EMS = 3.0    # each beyond the ticks within 3 font sizes of their ends
_BARE_LEVEL_EMS = 1.0    # the readings level (their near edges) within a font size
_BARE_SAME_PT = 3.0      # no axis of that orientation standing there (within 3 pt)
_BARE_SHARE = 0.5        # readings at half its ticks or more
_FRAME_MEET_PT = 1.0     # a frame line meeting the row's end: within 1 pt
_FRAME_INTO_PT = 5.0     # and running into the plot by more than 5 pt


def _along(orient: str) -> int:
    """The coordinate along an axis: 0 (x) for an x axis, 1 for a y axis."""
    return 0 if orient == "x" else 1


def _gap(t: Label, c: int, pos: float, side: int) -> float:
    """How far text `t` stands from an axis line at `pos` (coordinate `c`
    across it) on side `side` (+1, -1): from the line to its near edge."""
    return (t["bbox"][c] - pos) if side > 0 else (pos - t["bbox"][c + 2])


def _agrees(m_kind: str, expected: float, v: float, rng: float) -> bool:
    """Whether value `v` is the value `expected` of the axis's map (in its
    own units: log10 for a log axis), within 1% of the range `rng`."""
    if m_kind == "log":
        if v <= 0:
            return False
        return abs(math.log10(v) - expected) <= _READ_AGREE_FRAC * rng
    return abs(v - expected) <= _READ_AGREE_FRAC * rng


def _value(t: Text) -> float | None:
    """A text's number: the one read with it, else read now."""
    v = t.get("value")
    return v if v is not None else parse_number(text_of(t).strip())


def _words(t: Text) -> Iterator[tuple[int, Text]]:
    """The words of a text of two words or more, each a text of its own
    placed by its glyphs (or, without glyphs that spell the text, by its
    share of the characters along the baseline), its value read, the text
    it came from under "pieces": (where the word starts in the text, the
    word)."""
    s = text_of(t)
    if len(s.split()) < 2 or "bbox" not in t:
        return
    glyphs = t.get("glyphs") or []
    if glyphs and "".join(g[0] for g in glyphs) == s:
        ends = [(g[1], g[2]) for g in glyphs]
    else:
        (x0, y0), (x1, y1) = t["p0"], t["p1"]
        n = len(s)
        ends = [((x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n),
                 (x0 + (x1 - x0) * (i + 1) / n, y0 + (y1 - y0) * (i + 1) / n)) for i in range(n)]
        glyphs = []
    bx0, by0, bx1, by1 = t["bbox"]
    i = 0
    while i < len(s):
        if s[i].isspace():
            i += 1
            continue
        j = i
        while j < len(s) and not s[j].isspace():
            j += 1
        w = s[i:j]
        v = parse_number(w)
        if v is not None:
            p0, p1 = ends[i][0], ends[j - 1][1]
            if t.get("rotated"):
                # (a turned text: the word's extent along its baseline,
                # the text's across it)
                if abs(p1[0] - p0[0]) >= abs(p1[1] - p0[1]):
                    bb: Box = (min(p0[0], p1[0]), by0, max(p0[0], p1[0]), by1)
                else:
                    bb = (bx0, min(p0[1], p1[1]), bx1, max(p0[1], p1[1]))
            else:
                bb = (min(p0[0], p1[0]), by0, max(p0[0], p1[0]), by1)
            u: Text = {**t, "text": w, "value": v, "p0": p0, "p1": p1, "bbox": bb,
                       "center": ((bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2), "pieces": [t]}
            if glyphs:
                u["glyphs"] = glyphs[i:j]
            else:
                u.pop("glyphs", None)
            u.pop("apart", None)
            yield i, u
        i = j


def _joins(pool: list[Text]) -> Iterator[Text]:
    """Fragments of one label set one after another on a baseline (upright
    texts in one size within 10%, level within 0.3 of a size, under half a
    size apart): each run of two or three read joined as they stand and
    with a space between, as a new text listing its fragments under
    "pieces"."""
    ups = sorted((t for t in pool if not t.get("rotated") and "bbox" in t), key=lambda t: t["bbox"][0])
    for i, a in enumerate(ups):
        run = [a]
        for b in ups[i + 1:]:
            last = run[-1]
            sz = min(last["size"], b["size"])
            if abs(last["size"] - b["size"]) > _JOIN_SIZE_FRAC * max(last["size"], b["size"]) or \
                    abs(last["bbox"][1] - b["bbox"][1]) > _JOIN_LEVEL_EMS * sz:
                continue
            gap = b["bbox"][0] - last["bbox"][2]
            if gap > _JOIN_GAP_EMS * sz:
                break
            if gap < -_JOIN_OVERLAP_EMS * sz:
                continue
            run.append(b)
            for sep in ("", " "):
                txt = sep.join(text_of(r).strip() for r in run)
                v = parse_number(txt)
                if v is None:
                    continue
                bb: Box = (min(r["bbox"][0] for r in run), min(r["bbox"][1] for r in run),
                           max(r["bbox"][2] for r in run), max(r["bbox"][3] for r in run))
                j: Text = {**a, "text": txt, "value": v, "p1": run[-1]["p1"], "bbox": bb,
                           "center": ((bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2), "pieces": list(run)}
                if all(r.get("glyphs") for r in run):
                    j["glyphs"] = [g for r in run for g in r.get("glyphs") or []]
                else:
                    j.pop("glyphs", None)
                j.pop("apart", None)
                yield j
                break
            if len(run) >= _JOIN_MAX:
                break


# a reading's claim on the page texts: its kind ("text", "word" or
# "join"), the ids of the texts it reads, and where a word starts in its text
Claim = tuple[str, tuple[int, ...], int]


def _readings(near: list[Text], k: int, p: float, reach: float) -> Iterator[tuple[float, Text, Claim]]:
    """The readings centred along the axis (coordinate `k`) within `reach`
    of place `p`, from the texts `near`: (value, label, its claim) - texts
    alone first, then their words, then fragments joined."""
    for t in near:
        if abs(t["center"][k] - p) <= reach:
            v = _value(t)
            if v is not None:
                yield v, t, ("text", (id(t),), 0)
    for t in near:
        for i, w in _words(t):
            if abs(w["center"][k] - p) <= reach:
                yield float(w["value"] or 0.0), w, ("word", (id(t),), i)
    for j in _joins(near):
        if abs(j["center"][k] - p) <= reach:
            yield float(j["value"] or 0.0), j, ("join", tuple(id(r) for r in j.get("pieces") or ()), 0)


class _Taken:
    """The page texts readings have taken: whole texts (read alone or as
    fragments of a join), and single words of a text, which leave its
    other words free."""

    def __init__(self) -> None:
        self.whole: set[int] = set()
        self.partly: set[int] = set()
        self.words: set[tuple[int, int]] = set()

    def free(self, t: Text) -> bool:
        """Whether some of text `t` is still free."""
        return id(t) not in self.whole

    def allows(self, c: Claim) -> bool:
        """Whether a reading's claim is free."""
        kind, ids, at = c
        if kind == "word":
            return ids[0] not in self.whole and (ids[0], at) not in self.words
        return not any(i in self.whole or i in self.partly for i in ids)

    def take(self, c: Claim) -> None:
        """Mark a reading's texts (or word) taken."""
        kind, ids, at = c
        if kind == "word":
            self.partly.add(ids[0])
            self.words.add((ids[0], at))
        else:
            self.whole.update(ids)


def _free_texts(axes: list[Axis], texts: list[Text], *, page: Page) -> list[Text]:
    """The page's texts that no axis took, with a box and a size (not the
    subscripts joined to words)."""
    taken = labels_in_use(axes)
    return [t for t in texts if "bbox" in t and t.get("size") and id(t) not in taken
            and id(t) not in page.text_facts.subscripts and text_of(t).strip()]


def _missing_places(a: ScaleAxis, labelled: list[tuple[float, float]], sp: float) -> list[tuple[float, bool]]:
    """Where axis `a` lacks a label: its ticks with none (farther than 0.4
    of the spacing `sp` from every label's tick) and, on a linear axis,
    the places of the values missing from an evenly stepped run of its
    labels (each gap a whole number of the smallest step, within 2%, at
    most four missing): [(place, hidden)], hidden for a place with no
    tick."""
    ts = [t for t, _ in labelled]
    out = [(p, False) for p in sorted(a.get("tick_pos") or ())
           if a["lo"] - _READ_END_PT <= p <= a["hi"] + _READ_END_PT
           and all(abs(p - q) > _READ_POS_FRAC * sp for q in ts)]
    m = a["map"]
    if m["kind"] != "linear" or not m["a"] or len(labelled) < 2:
        return out
    steps = [abs(v1 - v0) for (_, v0), (_, v1) in zip(labelled, labelled[1:]) if abs(v1 - v0) > 0]
    if not steps:
        return out
    step = min(steps)
    for (_, v0), (_, v1) in zip(labelled, labelled[1:]):
        n = abs(v1 - v0) / step
        k = round(n)
        if k < 2 or k > _STEP_MAX_MISSING + 1 or abs(n - k) > _STEP_WHOLE_FRAC * k:
            continue
        d = (v1 - v0) / k
        for j in range(1, k):
            p = (v0 + j * d - m["b"]) / m["a"]
            if not a["lo"] - _READ_END_PT <= p <= a["hi"] + _READ_END_PT:
                continue
            if all(abs(p - q) > _READ_POS_FRAC * sp for q, _ in out):
                out.append((p, True))
    return sorted(out)


def read_missing_labels(axes: list[Axis], texts: list[Text], debug: bool = False, *, page: Page) -> list[Axis]:
    """Each scale axis (linear or log, two numeric labels or more) takes
    the labels it lacks: at each tick with no label, and (linear axes) at
    each value missing from an evenly stepped run of its labels - a tick
    hidden under a fill (Bach-PhD-132's right axis, no tick at 1.1) - a
    text no axis took, on the labels' side at their distance from the
    line (within a font size), in their size (within 25%), centred on the
    place within 0.4 of the tick spacing, read alone, by its words or
    joined with its neighbours (_readings), whose value agrees with the
    axis's map there (within 1% of the labels' range; log10 for a log
    axis).  The map is not refitted.  Changes the axes in place; returns
    `axes`."""
    free = _free_texts(axes, texts, page=page)
    if not free:
        return axes
    used = _Taken()
    for a0 in axes:
        a = as_scale(a0)
        if a is None or a["map"]["kind"] not in ("linear", "log"):
            continue
        labs = [(t, float(v), tx) for (t, v), tx in a.get("labels") or () if isinstance(v, (int, float))]
        if len(labs) < 2 or any("bbox" not in tx for _, _, tx in labs):
            continue
        k = _along(a["orient"])
        c = 1 - k
        labs.sort(key=lambda r: r[0])
        size = median(tx["size"] for _, _, tx in labs)
        sides = [1 if tx["center"][c] > a["pos"] else -1 for _, _, tx in labs]
        side = 1 if sum(sides) > 0 else -1 if sum(sides) < 0 else 0
        if not side or not size:
            continue
        dist = median(_gap(tx, c, a["pos"], side) for _, _, tx in labs)
        rotated = sum(1 for _, _, tx in labs if tx.get("rotated")) * 2 > len(labs)
        ticks = sorted(set(list(a.get("tick_pos") or ()) + [t for t, _, _ in labs]))
        gaps = [q - p for p, q in zip(ticks, ticks[1:]) if q - p > _READ_END_PT]
        if not gaps:
            continue
        sp = median(gaps)
        m = a["map"]
        lo_t, hi_t = labs[0][0], labs[-1][0]
        rng = abs(m["a"]) * (hi_t - lo_t)
        if rng <= 0:
            continue
        places = _missing_places(a, [(t, v) for t, v, _ in labs], sp)
        if not places:
            continue
        reach = _READ_POS_FRAC * sp
        near_all = [t for t in free if used.free(t)
                    and bool(t.get("rotated")) == rotated
                    and abs(t["size"] - size) <= _READ_SIZE_FRAC * size
                    and abs(_gap(t, c, a["pos"], side) - dist) <= _READ_DIST_EMS * size
                    and t["bbox"][k + 2] >= a["lo"] - sp and t["bbox"][k] <= a["hi"] + sp]
        if not near_all:
            continue
        new: list[Labelled] = []
        hidden: list[float] = []
        for p, hid in places:
            near = [t for t in near_all if used.free(t) and
                    t["bbox"][k + 2] >= p - sp and t["bbox"][k] <= p + sp]
            if not near:
                continue
            expected = m["a"] * p + m["b"]
            for v, lab, claim in _readings(near, k, p, reach):
                if not used.allows(claim) or not _agrees(m["kind"], expected, v, rng):
                    continue
                new.append(((p, v), lab))
                used.take(claim)
                if hid:
                    hidden.append(p)
                if debug:
                    print(f"[debug] {a['orient']}-axis at {a['pos']:.1f}: label {text_of(lab)!r} read at {p:.2f}"
                          f"{' (hidden tick)' if hid else ''}", file=sys.stderr)
                break
        if not new:
            continue
        all_labs = sorted(list(a.get("labels") or ()) + new, key=lambda lab: lab[0][0])
        old = a["ticks"]
        nt = ScaleTicks([(t, float(v)) for (t, v), _tx in all_labs if isinstance(v, (int, float))],
                        [tx.get("angle", 0.0) for _, tx in all_labs], [tx for _, tx in all_labs])
        nt.between = old.between
        a["labels"] = all_labs
        a["ticks"] = nt
        if hidden:
            a["tick_pos"] = sorted(list(a.get("tick_pos") or ()) + hidden)
        mb = a.get("made_by")
        a["made_by"] = mb + " > read_labels" if mb else "read_labels"
    return axes


def _plot_side(b: BareAxis, *, page: Page) -> int:
    """The side (+1, -1) of a bare row's line on which its plot lies, from
    the page lines across it that meet its ends (within 1 pt) and run on
    from it (by over 5 pt); 0 when unknown.  (The lines by position, the
    ends looked up: ESEUR page 308's 9000 bare rows against every line
    took 58 s.)"""
    key = "x" if b["orient"] == "y" else "y"
    lines = page.axis_facts.all_lines[0 if key == "x" else 1]

    def build() -> tuple[list[Line], list[float]]:
        ordered = sorted(lines, key=lambda ln: ln[2])
        return ordered, [ln[2] for ln in ordered]
    perp_all, keys = page.index.get("lines by position " + key, lines, build)
    side = 0
    for end in (b["lo"], b["hi"]):
        for lo, hi, pos in perp_all[bisect.bisect_left(keys, end - _FRAME_MEET_PT):
                                    bisect.bisect_right(keys, end + _FRAME_MEET_PT)]:
            if abs(pos - end) > _FRAME_MEET_PT:
                continue
            if abs(lo - b["pos"]) <= _FRAME_MEET_PT and hi - b["pos"] > _FRAME_INTO_PT:
                side += 1
            elif abs(hi - b["pos"]) <= _FRAME_MEET_PT and b["pos"] - lo > _FRAME_INTO_PT:
                side -= 1
    return (side > 0) - (side < 0)


def read_bare_rows(axes: list[Axis], texts: list[Text], debug: bool = False, *, page: Page) -> list[Axis]:
    """A row of ticks on an axis line that no labels were found for
    (page.axis_facts.bare_axes; three ticks or more), where no axis of its
    orientation stands (within 3 pt, overlapping), with texts no axis took
    beyond its ticks on one side (within 3 font sizes of their ends, their
    near edges level within a font size), read at three ticks or more
    (alone, by words or joined; centred within 0.4 of the spacing) at half
    its ticks or more, on the side away from its plot (the frame lines
    meeting its ends tell), whose values fit one linear scale, every one
    of them: an axis of those labels.  Its row leaves the bare axes.  Returns `axes` with the new
    ones added."""
    bare = page.axis_facts.bare_axes
    if not bare:
        return axes
    free = _free_texts(axes, texts, page=page)
    if not free:
        return axes
    out = list(axes)
    gone: list[int] = []
    used = _Taken()
    for bi, b in enumerate(bare):
        pos = sorted(b["tick_pos"])
        if len(pos) < _BARE_MIN:
            continue
        orient = b["orient"]
        k = _along(orient)
        c = 1 - k
        if any(x["orient"] == orient and abs(x["pos"] - b["pos"]) <= _BARE_SAME_PT and
               x["lo"] < b["hi"] and b["lo"] < x["hi"] for x in out):
            continue
        gaps = [q - p for p, q in zip(pos, pos[1:]) if q - p > _READ_END_PT]
        if not gaps:
            continue
        sp = median(gaps)
        reach = _READ_POS_FRAC * sp
        tlen = b["tick_len"] or 0.0
        best: list[tuple[tuple[float, float], Text, float, Claim]] = []
        inner = _plot_side(b, page=page)
        for side in (1, -1):
            if side == inner:
                # (labels stand outside the plot: inside, numbers beside a
                # frame's mirrored ticks are a legend's, 10.5445IR1000121285-
                # 038's V_DS values 0.01 ... 1 by its right side)
                continue
            near_all = [t for t in free if used.free(t)
                        and -0.5 * t["size"] <= _gap(t, c, b["pos"], side) <= tlen + _BARE_REACH_EMS * t["size"]
                        and t["bbox"][k + 2] >= b["lo"] - sp and t["bbox"][k] <= b["hi"] + sp]
            if len(near_all) < 1:
                continue
            got: list[tuple[tuple[float, float], Text, float, Claim]] = []
            taken = _Taken()
            for p in pos:
                near = [t for t in near_all if taken.free(t) and
                        t["bbox"][k + 2] >= p - sp and t["bbox"][k] <= p + sp]
                for v, lab, claim in _readings(near, k, p, reach):
                    if not taken.allows(claim) or not used.allows(claim):
                        continue
                    got.append(((p, v), lab, _gap(lab, c, b["pos"], side), claim))
                    taken.take(claim)
                    break
            if len(got) < _BARE_MIN:
                continue
            g0 = median(r[2] for r in got)
            size = median(r[1]["size"] for r in got)
            got = [r for r in got if abs(r[2] - g0) <= _BARE_LEVEL_EMS * size]
            if len(got) > len(best):
                best = got
        if len(best) < max(_BARE_MIN, _BARE_SHARE * len(pos)):
            continue
        pairs = ScaleTicks([r[0] for r in best], [r[1].get("angle", 0.0) for r in best],
                           [r[1] for r in best])
        m = fit_axis(pairs)
        if m is None or m["kind"] != "linear" or m["n"] != len(pairs):
            continue
        labels: list[Labelled] = [(r[0], r[1]) for r in best]
        ax = new_axis({"orient": orient, "pos": b["pos"], "lo": b["lo"], "hi": b["hi"],
                       "ticks": pairs, "tick_pos": pos, "tick_len": tlen, "labels": labels, "map": m,
                       "has_line": True, "label_angle": snapped_angle(pairs.angles), "made_by": "read_labels"})
        out.append(ax)
        gone.append(bi)
        for r in best:
            used.take(r[3])
        if debug:
            print(f"[debug] {orient}-axis at {b['pos']:.1f} read from a bare row: "
                  f"{[text_of(r[1]) for r in best]} map={m}", file=sys.stderr)
    if gone:
        page.axis_facts.bare_axes = [b for i, b in enumerate(bare) if i not in set(gone)]
    return out


_RELATIVE_RE = re.compile(r"\s*([A-Za-z][A-Za-z_]{0,7})\s*(?:([+\-\u2212\u2013])\s*(\d+(?:\.\d+)?))?\s*")
_RELATIVE_MIN = 3        # a relative axis: three names or more


def read_relative_axes(axes: list[Axis], debug: bool = False) -> list[Axis]:
    """A category axis whose names are one symbol, alone or plus or minus a
    number ("Ts-5", "Ts", "Ts+5" ... "Ts+25": BassModelWithExplanatory-
    Parameters-003's times from a product's launch Ts), three names or
    more and some with a number, that fit one linear scale, every one of
    them: a scale axis of the offsets (Ts 0, Ts+5 5, Ts-5 -5).  Returns
    `axes` with such axes replaced."""
    out: list[Axis] = []
    for a in axes:
        c = as_category(a)
        labs = c.get("labels") or [] if c is not None else []
        if c is None or len(labs) < _RELATIVE_MIN:
            out.append(a)
            continue
        base = None
        pairs: list[tuple[float, float]] = []
        items: list[Text] = []
        for (t, _name), tx in labs:
            m = _RELATIVE_RE.fullmatch(text_of(tx))
            if m is None or "bbox" not in tx or (base is not None and m.group(1) != base):
                break
            base = m.group(1)
            v = float(m.group(3)) * (-1.0 if m.group(2) and m.group(2) != "+" else 1.0) if m.group(3) else 0.0
            pairs.append((t, v))
            items.append(cast(Text, {**tx, "value": v}))
        if len(pairs) < len(labs) or all(v == 0.0 for _, v in pairs) or len({v for _, v in pairs}) < len(pairs):
            out.append(a)
            continue
        ticks = ScaleTicks(pairs, [it.get("angle", 0.0) for it in items], items)
        fit = fit_axis(ticks)
        if fit is None or fit["kind"] != "linear" or fit["n"] != len(pairs):
            out.append(a)
            continue
        mb = c.get("made_by")
        ax = axis_copy(c, ticks=ticks, map=fit, labels=list(zip(ticks, items)),
                       made_by=mb + " > read_labels" if mb else "read_labels")
        out.append(ax)
        if debug:
            print(f"[debug] {a['orient']}-axis at {a['pos']:.1f}: names relative to {base} read as {[v for _, v in pairs]}",
                  file=sys.stderr)
    return out


def read_tick_labels(axes: list[Axis], texts: list[Text], debug: bool = False, *, page: Page) -> list[Axis]:
    """Tick labels read top-down once the axes are found: category names
    that are offsets from one symbol (read_relative_axes), the labels the
    scale axes lack (read_missing_labels), then axes made of bare tick
    rows whose labels read now (read_bare_rows)."""
    axes = read_relative_axes(axes, debug)
    return read_bare_rows(read_missing_labels(axes, texts, debug, page=page), texts, debug, page=page)

