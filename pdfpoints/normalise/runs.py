"""Lines drawn piece by piece: runs of small shapes drawn one after another,
each following from those before it, and the one line each run stands for.
(A brush's circles, a pen's polygons, the dots of a dotted line: brush.py,
pen.py and dotted_rules.py say what a piece is and what follows it.)
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from typing import Callable, Generic, NamedTuple, TypeVar

from ..model import RGB, Path, Point, Seg, Segs, Subpath
from ..model.basic import DrawStyle, resolve_named_tuple

_P = TypeVar("_P")


class Dot(NamedTuple):
    """A small shape: its path, its middle and its size."""
    path: Path
    at: Point
    size: float


resolve_named_tuple(Dot, globals())


class Run(Generic[_P]):
    """Pieces drawn one after another from paths[start] on."""

    __slots__ = ("pieces", "start")

    def __init__(self, start: int, pieces: list[_P]) -> None:
        self.start, self.pieces = start, pieces

    @property
    def stop(self) -> int:
        return self.start + len(self.pieces)


def runs(paths: Sequence[Path], piece: Callable[[Path], _P | None], follows: Callable[[list[_P], _P], bool], least: int = 1) -> Iterator[Run[_P]]:
    """The runs of `least` pieces or more: `piece(path)` a path as a piece,
    or None; `follows(run, next)` whether a piece goes on with a run.  (The
    last piece of a run too short may begin the next.)"""
    run: list[_P] = []
    for i, p in enumerate(paths):
        m = piece(p)
        if m is not None and run and follows(run, m):
            run.append(m)
            continue
        if len(run) >= least:
            yield Run(i - len(run), run)
            run = []
        run = [] if m is None else [run[-1], m] if len(run) > 1 and follows(run[-1:], m) else [m]
    if len(run) >= least:
        yield Run(len(paths) - len(run), run)


def as_line(first: Path, pts: Sequence[Point], width: float, colour: RGB | None, dash: tuple[float, float] | None = None) -> Path:
    """The stroke through `pts` that pieces beginning with `first` stand for."""
    segs: list[Seg] = [("l", q) for q in pts[1:]]
    return first.replace(subpaths=[Subpath(pts[0], Segs(segs), False)], fill=False, stroke=True,
                         stroke_rgb=colour, style=DrawStyle(width, 0, 0), dash=dash)


def with_lines(paths: list[Path], lines: Mapping[int, tuple[int, Path]]) -> list[Path]:
    """The paths, those from each start to its stop replaced by one:
    {start: (stop, line)}."""
    if not lines:
        return paths
    out: list[Path] = []
    at = 0
    for start in sorted(lines):
        stop, line = lines[start]
        out += [*paths[at:start], line]
        at = stop
    return out + paths[at:]
