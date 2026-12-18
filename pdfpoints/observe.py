"""Developer instruments watching a page being read, kept out of the steps.

The steps tell what they did - the symbols they added or dropped, what
they found (the graphs, the titles, a legend ...), each point written -
to the page's observers (`page.observers`), and know nothing of who
listens.  A normal run has none, so telling costs a test of an empty
tuple and nothing is copied: developer options have no effect on the
output or on the speed of normal runs, by construction.

An instrument is an `Observer` and starts by adding a function to
`STARTERS` that gives each page an observer (or None for no interest in
it) once the page is drawn.  The role record (devtools/roles.py, PDFPOINTS_ROLES)
is one; it registers itself when imported, if enabled.

  symbols_changed(before, after, step, level)
      a step's effect on the list of symbols: `before` a copy of the list
      as the step found it, `after` the list it left;
  found(what, **facts)
      something a step settled, by name ("text read", "graphs found",
      "titles", "colour bars", "line series", "naming step", "axis title",
      "radial points"), with what it settled as keyword arguments;
  traced(before, signatures, after, step)
      every rule's and step's effect (symbols_changed hears only those
      that tell the role record): `signatures` the symbols' signatures
      before it, by id;
  emitted(symbol, legend_key)
      a point written to the output (rows.make_rows);
  page_end()
      the page is done (whether or not it gave rows).
"""

from __future__ import annotations

from collections.abc import Sequence
from types import TracebackType
from typing import TYPE_CHECKING, Any, Callable

from .model import Symbol

if TYPE_CHECKING:
    from typing_extensions import Self

    from .page import Page
    from .read.interpreter import Interpreter

LIKELY = 2      # (roles.LIKELY: how sure the step is of the symbols it adds, by default)


class Observer:
    """Watches one page (see the module's docstring); every call does
    nothing unless overridden."""

    __slots__ = ()

    def symbols_changed(self, before: Sequence[Symbol], after: Sequence[Symbol], step: str, level: int = LIKELY) -> None:
        pass

    def traced(self, before: Sequence[Symbol], signatures: dict[int, tuple[object, ...]], after: Sequence[Symbol],
               step: str) -> None:
        """Every rule's and step's effect, whether or not it tells the
        role record (symbols_changed): `signatures` (signature) of the
        symbols before it, by id (devtools/provenance.py)."""

    def found(self, what: str, **facts: Any) -> None:
        pass

    def emitted(self, s: Symbol, legend_key: bool) -> None:
        pass

    def page_end(self) -> None:
        pass


# functions giving each page drawn its observer (or None)
STARTERS: list[Callable[[Page, Interpreter], Observer | None]] = []


def start(page: Page, it: Interpreter) -> None:
    """The page's observers, once it is drawn (pipeline)."""
    if STARTERS:
        page.observers = tuple(o for f in STARTERS if (o := f(page, it)) is not None)


def end(page: Page) -> None:
    """The page is done: each observer told, then dropped."""
    for o in page.observers:
        o.page_end()
    page.observers = ()


def found(page: Page, what: str, **facts: Any) -> None:
    """Tell the page's observers what a step settled."""
    for o in page.observers:
        o.found(what, **facts)


def signature(s: Symbol) -> tuple[object, ...]:
    """What a step may change in a symbol it keeps."""
    return (s.get("shape"), s.get("filled"), s.get("cx"), s.get("cy"), s.get("size"), s.get("rgb"), "frame" in s)


def traced(page: Page, before: Sequence[Symbol], signatures: dict[int, tuple[object, ...]], after: Sequence[Symbol],
           step: str) -> None:
    """Tell the page's observers of any rule's or step's effect."""
    for o in page.observers:
        o.traced(before, signatures, after, step)


class changes:
    """`with changes(page, symbols, step):` around a step that changes the
    list `symbols` in place: its effect, told to the page's observers.
    The list is copied only when someone watches."""

    __slots__ = ("before", "level", "page", "signatures", "step", "symbols")

    def __init__(self, page: Page, symbols: list[Symbol], step: str, level: int = LIKELY) -> None:
        self.page, self.symbols, self.step, self.level = page, symbols, step, level
        self.before: list[Symbol] | None = None
        self.signatures: dict[int, tuple[object, ...]] = {}

    def __enter__(self) -> Self:
        if self.page.observers:
            self.before = list(self.symbols)
            self.signatures = {id(s): signature(s) for s in self.before}
        return self

    def __exit__(self, kind: type[BaseException] | None, exc: BaseException | None, tb: TracebackType | None) -> None:
        if self.before is not None and kind is None:
            for o in self.page.observers:
                o.symbols_changed(self.before, self.symbols, self.step, self.level)
                o.traced(self.before, self.signatures, self.symbols, self.step)


def changed(page: Page, before: Sequence[Symbol], after: Sequence[Symbol], step: str, level: int = LIKELY) -> None:
    """Tell the page's observers of a step's effect (`before`: a copy)."""
    for o in page.observers:
        o.symbols_changed(before, after, step, level)
