"""Tick labels written in pieces or run together: pieces of one label joined
(digits split by the drawing, a label's lines), and one string of several
labels cut at the ticks.
"""

from __future__ import annotations

from ..model import (
    Orient,
    Point,
    Text,
    has_box,
)
from ..parse import parse_number

_JOIN_GAP_EMS = 0.5   # digit strings under half a font size apart may be one number
_JOIN_SIZE = 0.1      # in one size, within 10%
_JOIN_LEVEL = 0.2     # on one baseline, within 0.2 of the size
_JOIN_CLOSER = 0.5    # joined, centred on a tick twice as closely as each part


def join_digits_at_ticks(ticks: list[float], orient: Orient, numeric: list[Text]) -> list[Text]:
    """The digits of one label may be set as separate numbers: drawn one
    by one, or moved apart in a TJ, by more than a space (make-test-pdfs.sh's
    thr-read.interpreter._SPACE_EMS and _TJ_SPLIT_EMS above their
    thresholds: 2 and 0 for 20, which read alone make a scale ten times
    too small that fits as well).  Upright digit strings in one size on one
    baseline, under half a size apart, are joined when the joined number is
    centred on a tick (within 0.12 of the spacing), every part nearest
    that tick and the join at most half as far from it as each part."""
    if len(ticks) < 2 or orient != "x":
        return numeric
    spacing = min(b - a for a, b in zip(ticks, ticks[1:]))
    if spacing <= 0:
        return numeric

    def digits(tx: Text) -> bool:
        t = tx.text.strip()
        return bool(t) and not tx.rotated and t.lstrip("-\u2212").isdigit() and has_box(tx)

    def nearest(lo: float, hi: float) -> tuple[float, float]:
        c = (lo + hi) / 2
        t = min(ticks, key=lambda t: abs(c - t))
        return abs(c - t), t

    used: set[int] = set()
    out: list[Text] = []
    cand = sorted((tx for tx in numeric if digits(tx)), key=lambda tx: tx.bbox[0])
    joined: dict[int, Text] = {}
    for i, a in enumerate(cand):
        if id(a) in used:
            continue
        run = [a]
        for b in cand[i + 1:]:
            last = run[-1]
            sz = last.size
            gap = b.bbox[0] - last.bbox[2]
            if id(b) in used or abs(b.size - sz) > _JOIN_SIZE * sz or \
                    abs(b.p0[1] - last.p0[1]) > _JOIN_LEVEL * sz or b.text.strip()[:1] in "-\u2212":
                continue
            if gap < -_JOIN_LEVEL * sz or gap > _JOIN_GAP_EMS * sz:
                if gap > _JOIN_GAP_EMS * sz:
                    break
                continue
            run.append(b)
        if len(run) < 2:
            continue
        off, tick = nearest(run[0].bbox[0], run[-1].bbox[2])
        parts = [nearest(t.bbox[0], t.bbox[2]) for t in run]
        # (the joined number on a tick, nearer it than each part by half,
        # and every part nearest that tick: not neighbouring labels)
        if off > _SPLIT_OFF * spacing or any(t != tick or off > _JOIN_CLOSER * d for d, t in parts):
            continue
        txt = "".join(t.text.strip() for t in run)
        v = parse_number(txt)
        if v is None:
            continue
        b0 = run[0].bbox
        bb = (b0[0], min(t.bbox[1] for t in run), run[-1].bbox[2], max(t.bbox[3] for t in run))
        j: Text = run[0].replace(text=txt, value=v, p1=run[-1].p1, bbox=bb, center=((bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2), glyphs=[g for t in run for g in t.glyphs or ()])
        j.apart = None
        used.update(id(t) for t in run)
        joined[id(run[0])] = j
    if not used:
        return numeric
    for tx in numeric:
        if id(tx) in joined:
            out.append(joined[id(tx)])
        elif id(tx) not in used:
            out.append(tx)
    return out


_PIECE_GAP_EMS = 0.8    # a label's pieces under 0.8 of a font size apart
_PIECE_LEVEL_EMS = 0.2  # on one baseline within 0.2 of a size
_PIECE_SIZE = 0.4       # sizes within 40% (an outlined piece with superscripts is read taller)


def join_label_pieces(numeric: list[Text]) -> list[Text]:
    """Tick labels set in pieces that read as other numbers alone: a logit
    axis's "1−10^−2" as "1" and "−10^−2" (matplotlib's pgf backend sets
    the binary minus with space round it, rsvg's outlines too: the
    user's matplotlib-pgfpdflatex-kinds and -svg-rsvg-kinds page 2) - an
    upright "1" with a negative power of ten just after it on its
    baseline ("−10^−2", under 0.8 of a size apart, sizes within 40%) is 1
    minus that much.  (A stacked fraction, pgf's "1/2" set as \\frac12,
    stays two numbers: close y labels look the same.)"""
    ups = [t for t in numeric if not t.rotated and has_box(t) and t.value is not None]
    # (the few pieces picked out first: pg2c's ticks-ggplot2-tikz-e70b449c73bd,
    # every number tried beside every other for each row of ticks, 110 s)
    ones = [t for t in ups if t.text.strip() == "1"]
    powers = [t for t in ups if t.text.strip()[:1] in ("-", "\u2212") and "^" in t.text and -1 < float(t.value or 0.0) < 0] if ones else []
    used: set[int] = set()
    made: dict[int, Text] = {}
    for a in ones:
        for b in powers:
            if id(b) in used:
                continue
            sa, sb = a.size, b.size
            sz = min(sa, sb)
            if abs(sa - sb) > _PIECE_SIZE * max(sa, sb):
                continue
            if abs(a.bbox[1] - b.bbox[1]) > _PIECE_LEVEL_EMS * sz or not 0 <= b.bbox[0] - a.bbox[2] <= _PIECE_GAP_EMS * sz:
                continue
            txt, v = "1\u2212" + b.text.strip()[1:], 1 + float(b.value or 0.0)
            bb = (min(a.bbox[0], b.bbox[0]), min(a.bbox[1], b.bbox[1]),
                  max(a.bbox[2], b.bbox[2]), max(a.bbox[3], b.bbox[3]))
            j: Text = a.replace(text=txt, value=v, bbox=bb, center=((bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2))
            j.apart = None
            used.update((id(a), id(b)))
            made[id(a)] = j
            break
    if not used:
        return numeric
    return [made.get(id(t), t) for t in numeric if id(t) in made or id(t) not in used]


_OWN_LABELS_MIN = 4  # pdf-stress seed 20, 351eb6c9767e: a row of four labels or more (9)
_OWN_EVEN = 0.05     # a row that is a scale as it stands: places and values even within 5% of a step (0.001)
_SPLIT_REACH = 0.3  # labels within 0.3 of a spacing of the ticks
_SPLIT_OFF = 0.12   # a label over 0.12 of a spacing off its tick is between ticks


def _own_scale(tx: Text, numeric: list[Text]) -> bool:
    """Whether a label is one of a level row of four or more that is a
    scale as it stands: evenly spaced, each as much more than the last
    (pdf-stress's heat-matplotlib-ps-f984cf07894c: "2013" ... "2037" over
    five fine ticks each, cut into "20" and "13")."""
    row = sorted((o.center[0], float(o.value)) for o in numeric if not o.rotated and o.value is not None and
                 abs(o.p0[1] - tx.p0[1]) <= _PIECE_LEVEL_EMS * tx.size)
    if len(row) < _OWN_LABELS_MIN:
        return False
    dx, dv = ((row[-1][i] - row[0][i]) / (len(row) - 1) for i in (0, 1))
    return dx > 0 and dv != 0 and all(abs(x - row[0][0] - i * dx) <= _OWN_EVEN * dx and abs(v - row[0][1] - i * dv) <= _OWN_EVEN * abs(dv)
                                      for i, (x, v) in enumerate(row))


def split_labels_at_ticks(ticks: list[float], orient: Orient, numeric: list[Text]) -> list[Text]:
    """Labels of neighbouring ticks may be written as one string ('510 20'
    for 5, 10 and 20).  A numeric text covering two or more ticks is cut
    into digit groups, each centred on one tick; no group spans a word
    space.  Nor is one cut in a row of upright labels as many as the ticks,
    a label a tick, long ones lying over each other (pdf-stress seed 20's
    351eb6c9767e: "1990", "1990,5" ... 24 pt long at ticks 9 pt apart)."""
    if len(ticks) < 2:
        return numeric
    spacing = min(b - a for a, b in zip(ticks, ticks[1:]))
    k = 0 if orient == "x" else 1
    out = []
    whole: dict[float, bool] = {}       # (rows of labels, by their height)
    for tx in numeric:
        allg = list(tx.glyphs or ())
        gl = [g for g in allg if not g[0].isspace()]
        if tx.rotated or len(gl) < 2:
            out.append(tx)
            continue
        # (a group never spans a word space: 460-066's "1940 1960 1980
        # 2000" over a lattice's right column was cut at the panels' grid
        # lines into "1940196", "1", "9802000")
        spaced = set()                       # gl indexes with a space before them
        chars = [g[0] for g in allg]
        txt0 = tx.text
        if sum(1 for c in txt0 if not c.isspace()) == len(gl):
            chars = list(txt0)               # (the spaces kept in the text only)
        n_seen = 0
        for ch in chars:
            if ch.isspace():
                spaced.add(n_seen)
            else:
                n_seen += 1
        lo, hi = tx.bbox[k], tx.bbox[k + 2]
        inside = [t for t in ticks if lo - _SPLIT_REACH * spacing <= t <= hi + _SPLIT_REACH * spacing]
        if len(inside) < 2:
            out.append(tx)
            continue
        if orient == "x" and len(ticks) >= _OWN_LABELS_MIN and \
                sum(1 for o in numeric if not o.rotated and abs(o.p0[1] - tx.p0[1]) <= _PIECE_LEVEL_EMS * tx.size and
                    ticks[0] - spacing < o.center[0] < ticks[-1] + spacing) >= len(ticks):
            out.append(tx)
            continue
        if orient == "x":
            row = round(tx.p0[1], 1)
            if row not in whole:
                whole[row] = _own_scale(tx, numeric)
            if whole[row]:
                out.append(tx)
                continue
        n = len(gl)
        def centre(i: int, j: int, gl: list[tuple[str, Point, Point]] = gl) -> float:
            return (gl[i][1][k] + gl[j - 1][2][k]) / 2
        # dynamic programme: best[i][m] = (cost, number of groups, previous
        # state) for glyphs[:i] cut into groups, the last one centred on
        # tick m-1 (ticks may stay unlabelled)
        INF = float("inf")
        best: list = [[(INF, 0, None)] * (len(inside) + 1) for _ in range(n + 1)]
        best[0][0] = (0.0, 0, None)
        for i in range(n):
            for m in range(len(inside) + 1):
                c0, k0, _ = best[i][m]
                if c0 == INF:
                    continue
                for j in range(i + 1, n + 1):
                    if any(q in spaced for q in range(i + 1, j)):
                        break                            # (across a space)
                    cj = centre(i, j)
                    for m2 in range(m, len(inside)):
                        d = abs(cj - inside[m2])
                        if d > _SPLIT_OFF * spacing:      # labels are centred on ticks
                            continue
                        # every label found earns a bonus: prefer the cut
                        # into the most labels, then the best centred one
                        cost = c0 + d - spacing
                        if cost < best[j][m2 + 1][0]:
                            best[j][m2 + 1] = (cost, k0 + 1, (i, m))
        ends = [(best[n][m][0], m) for m in range(1, len(inside) + 1)
                if best[n][m][0] < INF and best[n][m][1] >= 2]
        if not ends:
            out.append(tx)
            continue
        _, m = min(ends)
        groups, j = [], n
        while m:
            i, pm = best[j][m][2]
            groups.append((i, j))
            j, m = i, pm
        groups.reverse()
        parts = []
        for i, j in groups:
            txt = "".join(g[0] for g in gl[i:j])
            v = parse_number(txt)
            if v is None:
                break
            p0, p1 = gl[i][1], gl[j - 1][2]
            part: Text = tx.replace(text=txt, value=v, p0=p0, p1=p1, glyphs=gl[i:j])
            b = tx.bbox
            nb = list(b)
            nb[k], nb[k + 2] = min(p0[k], p1[k]), max(p0[k], p1[k])
            part.bbox = (nb[0], nb[1], nb[2], nb[3])
            c = list(tx.center)
            c[k] = (nb[k] + nb[k + 2]) / 2
            part.center = (c[0], c[1])
            parts.append(part)
        out.extend(parts if len(parts) == len(groups) else [tx])
    return out
