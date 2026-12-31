"""A guess at the creation route of a graph whose PDF names no producer
that was measured, from the fingerprints pdf-habits.sh trained.

pdf-habits.sh counts, per creation route, the values of features that
survive conversion - the fonts, the most frequent operator pairs, how the
markers are drawn (their curves, colours, line widths, caps and joins,
decimals, forms), the tick length, the page size and margins - and keeps
them as a naive Bayes record in the details file beside the configuration
(fingerprints, read by profiles.Producers).  `page_features` works the
same features out of pdfgraph2csv's own reading of a page, as the
extractor of pdf-habits.sh defines them (analyse.py: fingerprint,
candidates, tick_length); `guess` scores them.

The guess is a hint, written in the JSON output only (producer_guess): on
its own probes the classifier names the right route for 59% of pages left
out of its training, and pdfgraph2csv's reading of a feature can differ
from the extractor's.  Nothing pdfgraph2csv decides follows from it.
"""

from __future__ import annotations

import json
import math
from collections import Counter
from collections.abc import Sequence
from typing import Any

from ..geometry import exact_sum, height, path_bbox, width
from ..model import Box, Path

_MARKER_MAX_PT = 25.0     # marker candidates: paths up to 25 pt across
_MARKER_MIN_PT = 0.3      # and at least 0.3 pt
_THIN_PT = 0.05           # (a path thinner than this, of one subpath, is a line, not a marker)
_TICK_THIN_PT = 0.01      # ticks: single strokes under 0.01 pt thick
_TICK_MIN_PT = 1.0        # and at least 1 pt long
_TICK_MAX_PT = 12.0       # and at most 12 pt
_TOP_PAIRS = 4            # the four most frequent operator pairs
_GUESSES = 3              # routes written with their probabilities
_GUESS_MIN = 0.5          # a guess written when its route's probability is 0.5 or more


def _hex(rgb: Sequence[float] | None) -> str | None:
    if rgb is None:
        return None
    r, g, b = (round(min(1.0, max(0.0, float(x))) * 255) for x in rgb)
    return f"#{r:02x}{g:02x}{b:02x}"


def page_features(paths: list[Path], glyph_markers: int, fonts: list[tuple[str, str]], pairs: dict[str, int],
                  mediabox: Box | None) -> dict[str, Any]:
    """The page-wide features (all but the margins, which need the plot:
    graph_features)."""
    feat: dict[str, Any] = {}
    feat["fonts.names"] = ",".join(sorted({n for n, _ in fonts})) or "-"
    feat["fonts.types"] = ",".join(sorted({t for _, t in fonts})) or "-"
    top = sorted(pairs.items(), key=lambda kv: (-kv[1], kv[0]))[:_TOP_PAIRS]
    feat["operators.top_bigrams"] = ";".join(k for k, _ in top)
    cands: list[tuple[Path, Box]] = []
    ticks: list[float] = []
    for p in paths:
        b = path_bbox(p)
        w, h = width(b), height(b)
        if p.stroke and len(p.subpaths) == 1 and len(p.subpaths[0].segs) == 1 and \
                min(w, h) < _TICK_THIN_PT and _TICK_MIN_PT <= max(w, h) <= _TICK_MAX_PT:
            ticks.append(round(max(w, h), 1))
        if max(w, h) > _MARKER_MAX_PT or max(w, h) < _MARKER_MIN_PT:
            continue
        if min(w, h) < _THIN_PT and len(p.subpaths) < 2:
            continue
        cands.append((p, b))
    decs = Counter(p.style.decimals for p, _ in cands if p.style and p.style.decimals is not None)
    feat["numbers.marker_decimals"] = decs.most_common(1)[0][0] if decs else None
    cols: list[str] = []
    for p, _ in cands:
        c = _hex(p.fill_rgb) if p.fill else _hex(p.stroke_rgb) if p.stroke else None
        if c and c not in cols:
            cols.append(c)
    feat["palette.first_colours"] = ",".join(cols[:3]) or "-"
    widths = sorted({round(p.line_width, 2) for p, _ in cands if p.stroke and p.line_width})
    feat["widths.marker_stroke"] = ",".join(f"{w:g}" for w in widths[:3]) or "-"
    feat["caps_joins"] = ",".join(sorted({f"{p.style.cap}/{p.style.join}" for p, _ in cands
                                          if p.stroke and p.style})) or "-"
    curves = Counter(n for p, _ in cands if (n := sum(sp.segs.curves() for sp in p.subpaths)))   # whole numbers
    feat["marker.circle_curves"] = curves.most_common(1)[0][0] if curves else 0
    kinds = {"form" if p.style and p.style.form else "path" for p, _ in cands}
    if glyph_markers:
        kinds.add("glyph")
    feat["marker.drawn_as"] = ",".join(sorted(kinds)) or "-"
    tc = Counter(ticks).most_common(1)
    feat["ticks.length_pt"] = tc[0][0] if tc else None
    if mediabox is not None:
        feat["page.size"] = f"{round(width(mediabox)):g}x{round(height(mediabox)):g}"
    return feat


def graph_features(page_feat: dict[str, Any], rect: Box, mediabox: Box | None) -> dict[str, Any]:
    """The page's features with one graph's margins (its plot's lower left
    corner from the page's)."""
    feat = dict(page_feat)
    if mediabox is not None:
        feat["margins.left_bottom_pt"] = f"{round(rect[0] - mediabox[0])},{round(rect[1] - mediabox[1])}"
    return feat


def _key(value: Any, string_valued: bool) -> str:
    return str(value) if string_valued and isinstance(value, str) else json.dumps(value)


def _scores(feat: dict[str, Any], c: dict[str, Any]) -> dict[str, float]:
    """Each route's log score under one machine's record (the score of
    pdf-habits.sh: its "score" field), for the features it was trained on
    that were worked out here."""
    labels: dict[str, int] = c.get("labels") or {}
    total = sum(labels.values())  # whole numbers
    counts: dict[str, dict[str, dict[str, int]]] = c.get("counts") or {}
    packed = "values" not in c                       # (revision 3: defaults, string keys)
    strv = set(c.get("string_valued") or ())
    smooth = float(c.get("smoothing") or 0.5)
    out = {lab: math.log(n / total) for lab, n in labels.items() if n > 0} if total else {}
    for f in c.get("features") or ():
        if f not in feat or f not in counts:
            continue
        by = counts[f]
        key = _key(feat[f], packed and f in strv)
        default = by.get("default") if packed else None
        nvals = len({k for d in by.values() for k in d})
        for lab in out:
            d = by.get(lab, default) or {}
            out[lab] += math.log((d.get(key, 0) + smooth) / (labels[lab] + smooth * (nvals + 1)))
    return out


def guess(feat: dict[str, Any], records: dict[str, dict[str, Any]]) -> dict[str, Any] | None:
    """The likeliest routes for these features: the best route of the
    machine whose record gives it the highest probability, with the next
    ones, the routes its record cannot tell from the best one, and the
    features used; None without a record, or when the best route's
    probability is under _GUESS_MIN (features that tell little give a
    spread of routes, the first of them no better than the next)."""
    best: tuple[float, str, list[tuple[str, float]], dict[str, Any]] | None = None
    for machine, c in sorted(records.items()):
        sc = _scores(feat, c)
        if not sc:
            continue
        top = max(sc.values())
        z = exact_sum(math.exp(v - top) for v in sc.values())
        ranked = sorted(((lab, math.exp(v - top) / z) for lab, v in sc.items()), key=lambda kv: -kv[1])
        if best is None or ranked[0][1] > best[0]:
            best = (ranked[0][1], machine, ranked, c)
    if best is None or best[0] < _GUESS_MIN:
        return None
    p, machine, ranked, c = best
    route = ranked[0][0]
    alike = sorted({q for pair in c.get("routes_not_told_apart") or () for q in pair.get("pair") or ()
                    if route in (pair.get("pair") or ()) and q != route})
    return {"route": route, "probability": round(p, 3),
            "next": [{"route": lab, "probability": round(q, 3)} for lab, q in ranked[1:_GUESSES]],
            "not_told_apart": alike, "machine": machine,
            "held_out_accuracy": c.get("held_out_accuracy"),
            "features": {f: feat[f] for f in (c.get("features") or ()) if f in feat}}
