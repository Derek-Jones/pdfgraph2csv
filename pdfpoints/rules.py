"""The symbol filter chain as a list of named rules, with a trace.

Most of what decides whether a shape is reported as a data point is a
chain of small steps - find the marker shapes, put broken markers back
together, drop what is painted over, drop highlight boxes, specks, letters,
dashes of patterns, crowds outside the plot ... - each written for the PDF
that needed it (named in its docstring).  Run as a list of `Rule`s, each
step has a name, and the chain can say which step dropped or added which
shape:

  --debug                   one line per step that changed the symbols:
                            how many it dropped, added and changed (a
                            symbol kept with another shape, fill, place,
                            size, colour or legend frame)
  PDFPOINTS_TRACE=x,y[,r]   every symbol within r pt (default 3) of the
  PDFPOINTS_TRACE=step:N    page point (x, y), or drawn by drawing step N,
                            that a rule, chart step or naming step drops,
                            adds or changes, with the step's name: "why is
                            this point missing?" (devtools/provenance.py, an
                            observer: told by run_rules through
                            observe.traced; page coordinates and drawing
                            steps are those written by --internal)
  --habits FILE             (cli) the rules and normalisers that changed
                            something on each page, with their counts, in
                            the habit record
  PDFPOINTS_RULE_STATS=FILE append "page<TAB>step<TAB>dropped<TAB>added<TAB>changed"
                            for every step of every page to FILE: summed
                            over the regression suite, the steps that never
                            change anything are those no test exercises
                            (a rule skipped for a need: 0 0 0 and a sixth
                            field, "skipped: <need>")

A rule may state what it needs (`needs=`): conditions on the symbols or
the context without which it would change nothing - triangles for the
arrowhead filter, pictures used as markers for add_image_symbols.  The
runner tests them in order before the rule and skips the rule at the
first that fails, so a rule that would only build an index to find
nothing is not run at all, and --debug says, once a page per chain,
which rules were skipped and for what ("rules skipped: drop_arrowheads
(triangles), ...").  A need may only say what is true whenever the rule
acts: skipping must change nothing (the regression suite checks this).
Needs on thresholds are left in the rules (the margin recorder follows
comparisons inside them).

A rule is a function (symbols, ctx) -> symbols, where ctx carries what the
steps read (the page model, the interpreter's drawing, the graphs, the
page's text, ...).  The order of a list is the order the steps run in.
Three chains: FIND_RULES and GRAPH_RULES (stages.symbols), before and
after the graphs are found, and CHART_RULES (stages.charts), once they
are described: every step that adds or drops symbols before naming.
The page's observers (observe.py) are told each rule's effect.
"""

from __future__ import annotations

import os
import re
import sys
import time
from collections.abc import Iterable, Sequence
from collections.abc import Set as AbstractSet
from typing import (
    TYPE_CHECKING,
    Any,
    Callable,
    Generic,
    Protocol,
    TypeVar,
    Union,
)

from .model import (
    CHECKING,
    Axis,
    Box,
    GraphGeometry,
    GraphOut,
    PartKey,
    Path,
    Symbol,
    Text,
    check_step,
)
from .observe import changed, signature, traced
from .timing import TIMING
from .timing import add as add_time

if TYPE_CHECKING:
    from .normalise.stage import Normaliser
    from .options import Options
    from .page import Page
    from .read.document import Document
    from .read.interpreter import Interpreter


class FindContext:
    """What the marker-finding rules read (stages.symbols.FIND_RULES): the
    page model, the drawing, its paths, the outline pieces read as text
    and the document."""

    __slots__ = ("it", "page", "paths", "pdf", "text_parts")

    def __init__(self, page: Page, it: Interpreter, paths: list[Path], text_parts: AbstractSet[PartKey],
                 pdf: Document) -> None:
        self.page, self.it, self.paths, self.text_parts, self.pdf = page, it, paths, text_parts, pdf


class GraphContext:
    """What the rules run once the graphs are known read
    (stages.symbols.GRAPH_RULES): the page model, the drawing, its paths
    (heat-map tiles left out), the graphs, the page's text and the boxes
    that may hold notes."""

    __slots__ = ("boxes", "graphs", "it", "page", "paths", "texts")

    def __init__(self, page: Page, it: Interpreter, paths: list[Path], graphs: list[GraphGeometry], texts: list[Text],
                 boxes: list[Box]) -> None:
        self.page, self.it, self.paths, self.graphs, self.texts, self.boxes = page, it, paths, graphs, texts, boxes


class ChartContext:
    """What the chart rules read (stages.charts.CHART_RULES), once the
    graphs are described: the page model, the drawing, the graphs, the
    page's text and the options; and what they find besides symbols - the
    names of line series ({id(line vertex symbol): name}), set by the
    rule that adds the lines."""

    __slots__ = ("graphs", "it", "line_names", "opts", "page", "texts")

    def __init__(self, page: Page, it: Interpreter, graphs: list[GraphOut], texts: list[Text], opts: Options) -> None:
        self.page, self.it, self.graphs, self.texts, self.opts = page, it, graphs, texts, opts
        self.line_names: dict[int, str] = {}


# (a chain's context: each chain has its own, so that a rule cannot read
# what its chain does not yet know - the graphs, before they are found)
Context = Union[FindContext, GraphContext, ChartContext]
C = TypeVar("C", FindContext, GraphContext, ChartContext)


class PageContext(Protocol):
    """Any rule context: each has the page model."""

    @property
    def page(self) -> Page: ...


# what a need's test is given: the context of its chain (a need on the
# symbols alone takes any context, `object`)
CN_contra = TypeVar("CN_contra", contravariant=True)


class Need(Generic[CN_contra]):
    """A condition a rule needs to change anything: `name` says what it is
    (shown by --debug when the rule is skipped), `test(symbols, ctx)`
    whether it holds."""

    __slots__ = ("name", "test")

    def __init__(self, name: str, test: Callable[[list[Symbol], CN_contra], bool]) -> None:
        self.name = name
        self.test = test

    def __repr__(self) -> str:
        return f"Need({self.name!r})"


# (not a need: a rule skipped because the page's producers are known not to
# need it - producers.page_producers; reported as one, under this name)

# needs on the symbols alone, shared by the chains
SYMBOLS: Need[object] = Need("symbols", lambda ss, c: bool(ss))
TURNED: Need[object] = Need("turned symbols", lambda ss, c: any(s.get("turned") for s in ss))
REBUILT: Need[object] = Need("rebuilt symbols", lambda ss, c: any(s.get("rebuilt") for s in ss))
TRIANGLES: Need[object] = Need("triangles", lambda ss, c: any(s["shape"] == "triangle" for s in ss))
PLUSES: Need[object] = Need("plus signs", lambda ss, c: any(s["shape"] == "plus" for s in ss))
CIRCLES: Need[object] = Need("circles", lambda ss, c: any(s["shape"] == "circle" for s in ss))
FILLED_CIRCLES: Need[object] = Need("filled circles", lambda ss, c: any(s["shape"] == "circle" and s["filled"] for s in ss))
OPEN_CIRCLES: Need[object] = Need("open circles", lambda ss, c: any(s["shape"] == "circle" and not s["filled"] for s in ss))
OPEN_SQUARES_OR_CIRCLES: Need[object] = Need(
    "open squares or circles", lambda ss, c: any(not s.get("filled") and s["shape"] in ("square", "circle") for s in ss))
SQUARES: Need[object] = Need("squares or rectangles", lambda ss, c: any(s["shape"] in ("square", "rectangle") for s in ss))
FILLED_SQUARES: Need[object] = Need(
    "filled squares or rectangles", lambda ss, c: any(s["shape"] in ("square", "rectangle") and s.get("filled") for s in ss))


_F = TypeVar("_F", bound=Callable[..., object])   # a step's function


class Step(Generic[_F]):
    """One step of a list of steps run in order (the axis detectors, graph
    steps, chart steps, naming steps): its name, its function and why it
    exists (its docstring).  Typed by its function: Step[Callable[[GraphSearch],
    None]] and so on."""

    __slots__ = ("name", "run", "tool", "why")

    def __init__(self, name: str, run: _F, why: str | None) -> None:
        self.name = name
        self.run = run
        self.why = why
        self.tool = ""      # the program whose habit it is (plug), or "" for every program

    def __repr__(self) -> str:
        return f"Step({self.name!r})"


class Pluggable(Protocol):
    """A step of a list a habit can be plugged into: Step, Rule, Normaliser."""

    name: str
    tool: str


_P = TypeVar("_P", bound=Pluggable)


class PlugPoint(list[_P], Generic[_P]):
    """A list of steps that habits can be plugged into (plug), named as
    the analysis names it (Habit.into) and recorded in PLUG_POINTS:
    NORMALISERS, GRAPH_STEPS, TICK_REREADS, CATEGORY_LABELS,
    FUNC_SCALES."""

    def __init__(self, name: str, steps: Iterable[_P] = ()) -> None:
        super().__init__(steps)
        self.name = name
        PLUG_POINTS[name] = self


# every list habits can be plugged into, by name (PlugPoint)
PLUG_POINTS: dict[str, PlugPoint[Any]] = {}
_R = TypeVar("_R")
_H = TypeVar("_H")


def run_steps(steps: Sequence[_P], call: Callable[[_P], _R], *, where: str,
              before: Callable[[_P], _H], after: Callable[[_P, _H, _R], bool],
              check: Callable[[str, _H], None] | None = None) -> _P | None:
    """Run a list of steps in order, the one runner of the normalisers,
    axis detectors, graph steps, chart steps and naming steps: for each
    step, `before` notes what it needs to compare (counts for --debug, the
    records already there for made_by), `call` runs it, `check` checks the
    records it leaves when PDFPOINTS_CHECK_MODEL is set (named "<where>
    <step>"), and `after` records what it did; a true answer from `after`
    stops the list there.  `check` and `after` are given what `before`
    noted.  Returns the step that stopped it, or None."""
    for step in steps:
        held = before(step)
        if TIMING:
            t = time.perf_counter()
            result = call(step)
            add_time(f"{where} {step.name}", time.perf_counter() - t)
        else:
            result = call(step)
        if CHECKING and check is not None:
            check(f"{where} {step.name}", held)
        if after(step, held, result):
            return step
    return None


def note_made_by(records: Sequence[Axis] | Sequence[GraphGeometry], seen: AbstractSet[int], name: str,
                 extend: bool = True) -> None:
    """Note on each record new since `seen` (ids) the step that made it:
    "made_by", the steps that made and reworked it, in order ("ticks >
    panels"), for the record of why each graph exists
    (stages.report.why_lines); `extend`: whether this step adds its name
    to an older record's (the graph step pair_graphs does not)."""
    for r in records:
        if id(r) in seen:
            continue
        old = r.get("made_by")
        if not old:
            r["made_by"] = name
        elif extend and not old.endswith(name):
            r["made_by"] = old + " > " + name


class Habit:
    """A rule written for one program's way of drawing, kept in
    producers/habits/<tool>.py and plugged into a list of steps of the
    analysis (which knows no program): `tool` (the program, lower case),
    `name` (the step's name), `into` (the list's name) and `why`."""

    __slots__ = ("into", "name", "tool", "why")

    def __init__(self, tool: str, name: str, into: str, why: str) -> None:
        self.tool, self.name, self.into, self.why = tool, name, into, why

    def __repr__(self) -> str:
        return f"Habit({self.tool}.{self.name})"


# every habit plugged in, in the order plugged (producers.habits)
HABITS: list[Habit] = []


def habits_off() -> frozenset[str]:
    """The habits PDFPOINTS_HABITS turns off for a run (a developer switch,
    read as the habits are plugged in): "-r" (every habit of R) or
    "-r.lattice_panels" (one), comma separated."""
    spec = os.environ.get("PDFPOINTS_HABITS", "")
    return frozenset(w.strip()[1:].lower() for w in spec.split(",") if w.strip().startswith("-"))


def plug(steps: PlugPoint[_P], step: _P, tool: str, *, after: str | None = None) -> None:
    """Plug `step`, a habit of program `tool`, into the plug point `steps`:
    just after the step named `after`, or at the end.  Tagged with its
    tool and recorded in HABITS; left out when PDFPOINTS_HABITS turns it
    off.  A habit plugged in twice (the module imported again) is not
    added again."""
    off = habits_off()
    if tool in off or f"{tool}.{step.name}" in off:
        return
    if any(s.name == step.name for s in steps):
        return
    step.tool = tool
    at = len(steps)
    if after is not None:
        names = [s.name for s in steps]
        if after not in names:
            raise ValueError(f"plug {tool}.{step.name}: no step {after} in {steps.name}")
        at = names.index(after) + 1
    steps.insert(at, step)
    HABITS.append(Habit(tool, step.name, steps.name, getattr(step, "why", "") or ""))


class Rule(Generic[C]):
    """One step of a filter chain: `run(symbols, ctx)` returns the symbols
    it keeps (and any it adds); `why` says what it does: the first sentence
    of `why` (given, or the function's docstring).  The page's observers
    are told its effect as step `told` ("rule <name>" unless given; None:
    the rule tells its own steps) at `level` (how sure the rule is of the
    symbols it adds: 1, a guess, unless given).  `needs`: the conditions
    without which it would change nothing (see the module's docstring)."""

    __slots__ = ("level", "name", "needs", "run", "told", "tool", "why")

    def __init__(self, name: str, run: Callable[[list[Symbol], C], list[Symbol]], why: str | None = None,
                 told: str | None = "", level: int = 1, needs: Sequence[Need[C]] = ()) -> None:
        self.name = name
        self.run = run
        self.needs: tuple[Need[C], ...] = tuple(needs)
        self.told = "rule " + name if told == "" else told
        self.level = level
        self.tool = ""      # the program whose habit it is (plug), or "" for every program
        text = " ".join((why if why is not None else getattr(run, "__doc__", None) or "").split())
        # (the first sentence)
        m = re.search(r"(?<!\.)\.(?!\.)\s", text)
        self.why = text[:m.start() + 1] if m else text

    def __repr__(self) -> str:
        return f"Rule({self.name!r})"

    def lacking(self, symbols: list[Symbol], ctx: C) -> Need[C] | None:
        """The first of its needs that does not hold, or None."""
        for n in self.needs:
            if not n.test(symbols, ctx):
                return n
        return None


class Tracer:
    """Watches a chain run (see the module's docstring)."""

    def __init__(self, page_no: int, debug: bool = False, habits: bool = False) -> None:
        self.page_no = page_no
        self.debug = debug
        self.stats = os.environ.get("PDFPOINTS_RULE_STATS")
        self.habits = habits
        self.fired: list[tuple[str, int, int, int]] = []   # --habits: (step, dropped, added, changed)
        self.active = bool(debug or self.stats or habits)
        self.skipped: list[str] = []          # this chain's rules skipped, with their need

    def skip(self, rule: Rule, need: Need) -> None:
        """A rule not run: `need` did not hold."""
        if self.stats:
            with open(self.stats, "a") as f:
                f.write(f"{self.page_no}\t{rule.name}\t0\t0\t0\tskipped: {need.name}\n")
        if self.debug:
            self.skipped.append(f"{rule.name} ({need.name})")

    def chain_done(self) -> None:
        """--debug: the rules a chain skipped, in one line."""
        if self.skipped:
            print(f'[debug] page {self.page_no} rules skipped: {", ".join(self.skipped)}', file=sys.stderr)
            self.skipped = []

    def note(self, rule: Rule, before: list[Symbol], signatures: dict[int, tuple], after: list[Symbol]) -> None:
        before_ids = {id(s): s for s in before}
        after_ids = {id(s): s for s in after}
        dropped = [s for k, s in before_ids.items() if k not in after_ids]
        added = [s for k, s in after_ids.items() if k not in before_ids]
        changed = [s for k, s in after_ids.items() if k in signatures and signature(s) != signatures[k]]
        if self.habits and (dropped or added or changed):
            self.fired.append((rule.name, len(dropped), len(added), len(changed)))
        if self.stats:
            with open(self.stats, "a") as f:
                f.write(f"{self.page_no}\t{rule.name}\t{len(dropped)}\t{len(added)}\t{len(changed)}\n")
        if self.debug and (dropped or added or changed):
            print(f"[debug] page {self.page_no} rule {rule.name}: dropped {len(dropped)}, added {len(added)}, changed {len(changed)} ({len(after)} symbols)",
                  file=sys.stderr)

    def note_drawing(self, step: Normaliser, before: tuple, after: tuple) -> None:
        """note() for a normaliser (normalise.py): the paths, raw texts and
        words it removed and added."""
        counts = []
        for b, a in zip(before, after):
            bi, ai = {id(x) for x in b}, {id(x) for x in a}
            counts.append((len(bi - ai), len(ai - bi)))
        (pd, pa), (td, ta), (wd, wa) = counts
        if self.habits and (pd or pa or td or ta or wd or wa):
            self.fired.append(("normalise:" + step.name, pd + td + wd, pa + ta + wa, 0))
        if self.stats:
            with open(self.stats, "a") as f:
                f.write(f"{self.page_no}\tnormalise:{step.name}\t{pd + td + wd}\t{pa + ta + wa}\t0\n")
        if self.debug and any(n for c in counts for n in c):
            print(f"[debug] page {self.page_no} normaliser {step.name}: paths -{pd} +{pa}, texts -{td} +{ta}, words -{wd} +{wa}", file=sys.stderr)


def run_rules(rules: Sequence[Rule[C]], symbols: list[Symbol], ctx: C, tracer: Tracer | None = None) -> list[Symbol]:
    """Run the rules in order on `symbols`; returns the symbols kept.  The
    page's observers (observe.py) are told each rule's effect, as a guess
    (level 1: the role record takes the symbols a rule adds as data at
    its lowest level and those it drops as excluded)."""
    page = ctx.page
    if (tracer is None or not tracer.active) and not page.observers:
        for rule in rules:
            if rule.needs and rule.lacking(symbols, ctx) is not None:
                continue
            if TIMING:
                t = time.perf_counter()
                symbols = rule.run(symbols, ctx)
                add_time(f"rule {rule.name}", time.perf_counter() - t)
            else:
                symbols = rule.run(symbols, ctx)
            if CHECKING:
                check_step("rule " + rule.name, symbols=symbols)
        return symbols
    for rule in rules:
        need = rule.lacking(symbols, ctx) if rule.needs else None
        if need is not None:
            if tracer is not None and tracer.active:
                tracer.skip(rule, need)
            continue
        before = list(symbols)
        signatures = {id(s): signature(s) for s in before} \
            if page.observers or (tracer is not None and tracer.active) else {}
        symbols = rule.run(symbols, ctx)
        if page.observers:
            if rule.told is not None:
                changed(page, before, symbols, rule.told, rule.level)
            traced(page, before, signatures, symbols, "rule " + rule.name)
        if tracer is not None and tracer.active:
            tracer.note(rule, before, signatures, symbols)
        if CHECKING:
            check_step("rule " + rule.name, symbols=symbols)
    if tracer is not None and tracer.active:
        tracer.chain_done()
    return symbols


def describe(rules: Sequence[Rule[FindContext]] | Sequence[Rule[GraphContext]] | Sequence[Rule[ChartContext]]) -> str:
    """The rules of a chain, one line each: name and what it does (and
    what it needs)."""
    return "\n".join(f'{r.name!s:<28} {r.why}{(" Needs: {}.".format(", ".join(n.name for n in r.needs)) if r.needs else "")}'
                     for r in rules)
