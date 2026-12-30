"""Categories without a name: where names are too long for their places a
drawing tool leaves some out, each second one (LibreOffice) or those that
would touch the last (base R)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..geometry import even_step, median
from ..model import NameTicks, axis_of_names, is_nominal

if TYPE_CHECKING:
    from ..model import Axis, BareAxis, CategoryAxis

_NAMED_MIN = 3        # three names or more on the axis (pdf-stress seed 25, 28036b114b73: 13 of 25)
_NAMED_FRAC = 0.4     # and on two places in five or more (0.52)
_AT_FRAC = 0.05       # each at its place within 5% of the step (0.0)
_OFF_FRAC = 0.45      # slanted names off their places by less than half a step (0.18)
_END_FRAC = 0.35       # at an end of the line within 35% of the step (0.3; a category's own tick: half)
_LINE_PT = 1.0        # on one line within 1 pt (0.0)
_EVEN_FRAC = 0.05     # the ticks at one step within 5% (0.0)


def name_unnamed(axes: list[Axis], bare: list[BareAxis]) -> list[Axis]:
    """The axes, a category without a name on one of names numbered by its
    place, "#2" (as names that cannot be read are): at each tick of an even
    row, or midway between ticks that part the categories, where the names
    stand at the others.  Its bar is not its neighbour's (28036b114b73:
    two bars of "Cat"), nor are its tiles left out (4a33854c69bf).  Where
    another axis of the page has the same names and that one too, the name
    is its (fdb2c4773d73: "Zebu", in three panels of four)."""
    out: list[Axis] = []
    for a in axes:
        if is_nominal(a) and (every := _numbered(a, bare)) is not None:
            for b in axes:
                theirs = [nm for _t, nm in b["map"]["ticks"]] if is_nominal(b) and b["orient"] == a["orient"] else []
                if len(theirs) == len(every) and all(nm in (o, f"#{i}") for i, ((_t, nm), o) in enumerate(zip(every, theirs), 1)):
                    every = [(t, o) for (t, _nm), o in zip(every, theirs)]
                    break
            else:
                # (none left out but at an end: an empty place there, no
                # category - EarlyComputerIndustry-067, nothing right of "GE")
                if all(nm != f"#{i}" for i, (_t, nm) in enumerate(every[1:-1], 2)):
                    out.append(a)
                    continue
            a = axis_of_names(a, NameTicks(every, a["ticks"].angles, a["ticks"].items), {**a["map"], "ticks": every}, a["labels"])
        out.append(a)
    return out


def _numbered(a: CategoryAxis, bare: list[BareAxis]) -> list[tuple[float, str]] | None:
    """The categories of axis a with those that have no name; None where
    none is without.  Names placed by themselves, no tick known for theirs,
    may have a row of ticks on their line: slanted, they begin, end or have
    their middles as far off their places each (28036b114b73: they end
    2.5 pt past, their steps 14 pt)."""
    named = a["map"]["ticks"]
    if len(named) < _NAMED_MIN:
        return None
    if not a.get("label_ticks"):
        return _with_places(named, _places(a["tick_pos"], a["lo"], a["hi"]), 0.0)
    k = 0 if a["orient"] == "x" else 1
    for b in bare:
        if b["orient"] == a["orient"] and abs(b["pos"] - a["pos"]) <= _LINE_PT and (places := _places(b["tick_pos"], b["lo"], b["hi"])):
            for part in (0.5, 0.0, 1.0):
                at = [(t.bbox[k] + part * (t.bbox[k + 2] - t.bbox[k]), nm) for (_p, nm), t in a["labels"]]
                off = median(t - min(places, key=lambda q: abs(q - t)) for t, _nm in at)
                if (every := _with_places(at, places, off)) is not None:
                    return every
    return None


def _places(tick_pos: list[float], lo: float, hi: float) -> list[float]:
    """The places of the categories a row of ticks marks, on a line from lo
    to hi: each tick, or midway between ticks that part them, one at both
    ends of the line (it may run on by the other axis's tick: 28036b114b73,
    4 pt).  Nothing for an uneven row."""
    ticks = sorted(tick_pos)
    if len(ticks) <= _NAMED_MIN or (step := even_step(ticks, _EVEN_FRAC)) is None:
        return []
    parting = max(abs(ticks[0] - lo), abs(ticks[-1] - hi)) <= _END_FRAC * step
    # (one at an end of the line only is the frame's corner: EarlyComputerIndustry-067)
    return [(p + q) / 2 for p, q in zip(ticks, ticks[1:])] if parting else [t for t in ticks if min(abs(t - lo), abs(t - hi)) > _END_FRAC * step]


def _with_places(named: list[tuple[float, str]], places: list[float], off: float) -> list[tuple[float, str]] | None:
    """The names at their places, each `off` from it, and the places left
    numbered; None where the names stand otherwise or at all of them."""
    if not places:
        return None
    step = (places[-1] - places[0]) / (len(places) - 1)
    at = {min(range(len(places)), key=lambda i: abs(places[i] + off - t)): (t, nm) for t, nm in named}
    # (both ends without: ticks between the names and round them, boxer-15)
    if 0 not in at and len(places) - 1 not in at:
        return None
    if len(named) == len(at) < len(places) and len(named) >= _NAMED_FRAC * len(places) and abs(off) < _OFF_FRAC * step and \
            all(abs(places[i] + off - t) <= _AT_FRAC * step for i, (t, _nm) in at.items()):
        return [(p, at[i][1] if i in at else f"#{i + 1}") for i, p in enumerate(places)]
    return None
