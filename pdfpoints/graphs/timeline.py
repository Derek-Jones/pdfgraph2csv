"""Event timelines: a line with dated ticks and a named event at each.

A timeline (CPP-11-06-004's Figure 1, Scientific-Atlanta's ERP adoption)
is a level line, often ending in an arrowhead, with three or more short
upright ticks standing on it or across it; under (or over) each tick a
date - a year, or a month and a year - and on the other side the name of
the event, in a line or several.  The ticks are set in order of date but
not in proportion to it (1992 to December 1994 takes twice the room of
December 1994 to July 1995), so the line is no scale: each tick is one
point, its x the date as a decimal year (parse_date: December 1994 is
1994.9167), its series the event's name.  The graph has no y axis: one
of a single unnamed category stands in for it, and y is written empty.

A graph found on the same line (the dates read as a scale, the event
names as a category axis) gives way to the timeline.
"""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING

from ..model import (
    Box,
    GraphGeometry,
    LabelPairs,
    NameLabel,
    NameTicks,
    Path,
    Text,
    new_axis,
    text_of,
)
from ..parse import parse_date, parse_number

if TYPE_CHECKING:
    from ..page import Page

_LINE_MIN_PT = 100     # a timeline is 100 pt long or more
_LINE_THICK_PT = 1.5   # drawn as a stroke, or as a filled band up to 1.5 pt thick
_LEVEL_PT = 0.1        # level within 0.1 pt
_TICK_MIN_PT = 2.0     # its ticks are 2 to 20 pt long,
_TICK_MAX_PT = 20.0
_TICK_ON_PT = 1.0      # upright within 0.1 pt, an end on the line (or crossing it) within 1 pt
_TICKS_MIN = 3         # three or more
_YEAR_LO, _YEAR_HI = 1000, 2999  # a lone number as a year: 1000 to 2999
_DATE_GAP_EMS = 4.0    # dates within 4 font sizes of the line, on one side,
_DATE_ROW_EMS = 0.6    # level within 0.6 of a size, each across its tick (within a size)
_EVENT_GAP_EMS = 8.0   # event names within 8 sizes of the line, on the other side,
_EVENT_LINE_EMS = 0.8  # their lines under 0.8 of a size apart, overlapping across


def _segments(paths: list[Path]) -> tuple[list[tuple[float, float, float, Path]], list[tuple[float, float, float, Path]]]:
    """(level lines (x0, x1, y, path), upright strokes (x, y0, y1, path)):
    straight stroked segments, and thin filled bands taken as lines."""
    level, upright = [], []
    for p in paths:
        for sp in p.subpaths:
            pts = [sp.start] + [g[-1] for g in sp.segs]
            if p.fill and not p.stroke and sp.closed:
                xs, ys = [q[0] for q in pts], [q[1] for q in pts]
                w, h = max(xs) - min(xs), max(ys) - min(ys)
                if h <= _LINE_THICK_PT and w >= _LINE_MIN_PT:
                    level.append((min(xs), max(xs), (min(ys) + max(ys)) / 2, p))
                elif w <= _LINE_THICK_PT and _TICK_MIN_PT <= h <= _TICK_MAX_PT:
                    upright.append(((min(xs) + max(xs)) / 2, min(ys), max(ys), p))
                continue
            if not p.stroke or sp.segs.has_curves():
                continue
            for a, b in zip(pts, pts[1:]):
                if abs(a[1] - b[1]) <= _LEVEL_PT and abs(a[0] - b[0]) >= _LINE_MIN_PT:
                    level.append((min(a[0], b[0]), max(a[0], b[0]), (a[1] + b[1]) / 2, p))
                elif abs(a[0] - b[0]) <= _LEVEL_PT and _TICK_MIN_PT <= abs(a[1] - b[1]) <= _TICK_MAX_PT:
                    upright.append(((a[0] + b[0]) / 2, min(a[1], b[1]), max(a[1], b[1]), p))
    return level, upright


def _date(t: Text) -> float | None:
    """A date label's decimal year: a month and year, or a lone year."""
    s = text_of(t).strip()
    d = parse_date(s)
    if d is not None:
        return d
    v = parse_number(s)
    if v is not None and s.isdigit() and _YEAR_LO <= v <= _YEAR_HI:
        return v
    return None


def _blocks(texts: list[Text]) -> list[list[Text]]:
    """Lines of text stacked into blocks: each line under the one before
    within 0.8 of a font size, overlapping it across.  Top line first."""
    blocks: list[list[Text]] = []
    for t in sorted(texts, key=lambda t: -t["bbox"][3]):
        size = t.get("size") or 1.0
        for bl in blocks:
            u = bl[-1]
            if 0 <= u["bbox"][1] - t["bbox"][3] <= _EVENT_LINE_EMS * size and \
                    min(u["bbox"][2], t["bbox"][2]) > max(u["bbox"][0], t["bbox"][0]):
                bl.append(t)
                break
        else:
            blocks.append([t])
    return blocks


def _name(block: list[Text]) -> str:
    """An event's name: its lines joined, a word broken at a hyphen joined."""
    out = ""
    for t in block:
        s = text_of(t).strip()
        if out.endswith("-") and len(out) > 1 and out[-2].isalpha() and s[:1].islower():
            out = out[:-1] + s
        else:
            out = f"{out} {s}" if out else s
    return out


def _timeline(line: tuple[float, float, float, Path], upright: list[tuple[float, float, float, Path]],
              texts: list[Text]) -> GraphGeometry | None:
    """The graph of one timeline on a level line, or None."""
    x0, x1, y, _p = line
    ticks = sorted(((x, lo, hi, p) for x, lo, hi, p in upright
                    if x0 - _TICK_ON_PT <= x <= x1 + _TICK_ON_PT and lo - _TICK_ON_PT <= y <= hi + _TICK_ON_PT),
                   key=lambda r: r[0])
    # (one tick per place: a tick drawn twice counts once)
    ticks = [r for k, r in enumerate(ticks) if k == 0 or r[0] - ticks[k - 1][0] > _TICK_ON_PT]
    if len(ticks) < _TICKS_MIN:
        return None
    up = sum(1 for _x, lo, hi, _q in ticks if (lo + hi) / 2 > y) > len(ticks) / 2
    for side in ((-1, 1) if up else (1, -1)):
        dates = []
        for t in texts:
            if "bbox" not in t or t.get("rotated"):
                continue
            b, size = t["bbox"], t.get("size") or 1.0
            gap = (y - b[3]) if side < 0 else (b[1] - y)
            if 0 <= gap <= _DATE_GAP_EMS * size and (d := _date(t)) is not None:
                dates.append((t, d))
        if len(dates) != len(ticks):
            continue
        dates.sort(key=lambda r: r[0]["bbox"][0])
        size = max(t.get("size") or 1.0 for t, _d in dates)
        mids = [(t["bbox"][1] + t["bbox"][3]) / 2 for t, _d in dates]
        if max(mids) - min(mids) > _DATE_ROW_EMS * size:
            continue
        if not all(t["bbox"][0] - size <= x <= t["bbox"][2] + size for (t, _d), (x, _lo, _hi, _q) in zip(dates, ticks)):
            continue
        if any(b[1] <= a[1] for a, b in zip(dates, dates[1:])):
            continue                    # (dates in order along the line)
        # the events: blocks of lines on the other side, each across its tick
        other = [t for t in texts if "bbox" in t and not t.get("rotated") and text_of(t).strip() and
                 0 <= ((t["bbox"][1] - y) if side < 0 else (y - t["bbox"][3])) <= _EVENT_GAP_EMS * (t.get("size") or 1.0)
                 and x0 - size <= t["bbox"][0] and t["bbox"][2] <= x1 + _EVENT_GAP_EMS * size]
        blocks = _blocks(other)
        events: list[str] = []
        used: set[int] = set()
        for x, _lo, _hi, _q in ticks:
            near = [(abs((bl[0]["bbox"][0] + bl[0]["bbox"][2]) / 2 - x), k) for k, bl in enumerate(blocks)
                    if k not in used and min(t["bbox"][0] for t in bl) - size <= x <= max(t["bbox"][2] for t in bl) + size]
            if not near:
                break
            k = min(near)[1]
            used.add(k)
            events.append(_name(blocks[k]))
        if len(events) != len(ticks):
            continue
        top = max(t["bbox"][3] for k in used for t in blocks[k]) if side < 0 else max(hi for _x, _lo, hi, _q in ticks)
        foot = min(lo for _x, lo, _hi, _q in ticks) if side < 0 else min(t["bbox"][1] for k in used for t in blocks[k])
        foot = min(foot, y)
        labelled: list[NameLabel] = [((x, text_of(t).strip()), t) for (x, _lo, _hi, _q), (t, _d) in zip(ticks, dates)]
        xa = new_axis({"orient": "x", "pos": y, "lo": x0, "hi": x1, "has_line": True, "made_by": "event_timeline",
                       "ticks": LabelPairs.of(labelled), "labels": labelled, "tick_pos": [r[0] for r in ticks],
                       "map": {"kind": "nominal", "ticks": [(x, str(v)) for (x, v), _t in labelled],
                               "a": 0.0, "b": 0.0, "n": len(ticks), "resid": 0.0, "range": 1.0}})
        ya = new_axis({"orient": "y", "pos": x0, "lo": foot, "hi": top, "made_by": "event_timeline",
                       "ticks": NameTicks([(y, "")], [0.0]), "labels": [],
                       "map": {"kind": "nominal", "ticks": [(y, "")], "a": 0.0, "b": 0.0, "n": 1, "resid": 0.0,
                               "range": 1.0}})
        rect: Box = (x0, foot, x1, top)
        g: GraphGeometry = {"x": xa, "y": ya, "rect": rect, "made_by": "event_timeline",
                            "timeline": [(x, y, d, name, q.idx, q.stroke_rgb if q.stroke else q.fill_rgb)
                                         for (x, _lo, _hi, q), (_t, d), name in zip(ticks, dates, events)]}
        return g
    return None


def event_timelines(graphs: list[GraphGeometry], paths: list[Path], texts: list[Text], debug: bool, *,
                    page: Page) -> list[GraphGeometry]:
    """The page's graphs with each event timeline added (see the module's
    docstring), and any graph whose x axis lies along a timeline's line
    left out."""
    level, upright = _segments(paths)
    if not level or len(upright) < _TICKS_MIN:
        return graphs
    found = []
    for line in sorted(level, key=lambda r: r[0] - r[1]):
        if any(abs(g["x"]["pos"] - line[2]) <= _LINE_THICK_PT and g["rect"][0] <= line[0] + 1 and line[1] <= g["rect"][2] + 1
               for g in found):
            continue
        g = _timeline(line, upright, texts)
        if g is not None:
            found.append(g)
    if not found:
        return graphs
    kept = [g for g in graphs if not any(
        abs(g["x"]["pos"] - t["x"]["pos"]) <= _LINE_THICK_PT and
        min(g["x"]["hi"], t["x"]["hi"]) - max(g["x"]["lo"], t["x"]["lo"]) >= 0.5 * (g["x"]["hi"] - g["x"]["lo"])
        for t in found)]
    if debug:
        for g in found:
            print(f"[debug] page {page.number} event timeline: {[(round(e[2], 4), e[3]) for e in g['timeline']]}",
                  file=sys.stderr)
    return kept + found
