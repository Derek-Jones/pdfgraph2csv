"""Labels that are ranges written with a comma: "1,3", "4,6", "7,9"."""

from __future__ import annotations

import re
from itertools import groupby

from ..model import Text

_RANGE_RE = re.compile(r"(\d+),(\d+)")
_RANGES_MIN = 3          # three ranges in a line or more (2003.04755v1-021: 8)
_LEVEL_EMS = 0.2         # their middles level within 0.2 of a size (0.0)


def comma_ranges(texts: list[Text]) -> None:
    """Numbers "a,b" in a row or a column, a below b, each beginning where
    the one before it ends or one after (2003.04755v1-021's quarters of two
    years, "1,3", "4,6" ... "22,24", read as 13, 46 ... 2224), are names of
    ranges, no numbers: their values are cleared in place.  Neither
    thousands ("1,000", "2,000") nor decimal commas ("1,3", "1,6") run on
    so."""
    found = [(t, int(m.group(1)), int(m.group(2))) for t in texts if t.value is not None and (m := _RANGE_RE.fullmatch(t.text.strip()))]
    for k in (0, 1):                     # (along x, then along y)
        def line(f: tuple[Text, int, int], k: int = k) -> tuple[int, int]:
            t = f[0]
            return round(t.center[1 - k] / (_LEVEL_EMS * t.size)), round(10 * t.size)

        def place(f: tuple[Text, int, int], k: int = k) -> tuple[int, int, float]:
            return *line(f), f[0].center[k]
        for _key, group in groupby(sorted(found, key=place), key=line):
            run: list[tuple[Text, int, int]] = []
            for f in [*group, None]:
                if f is not None and f[1] < f[2] and (not run or f[1] - run[-1][2] in (0, 1)):
                    run.append(f)
                    continue
                if len(run) >= _RANGES_MIN:
                    for t, _a, _b in run:
                        t.value = None
                run = [f] if f is not None and f[1] < f[2] else []
