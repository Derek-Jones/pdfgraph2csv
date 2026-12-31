#!/usr/bin/env python3
"""Rules that small functions keep whatever they are given, tried on
random input (Hypothesis): the functions that read a PDF's text never
fail, the box and point helpers of geometry.py keep to their meaning, each
scale undoes itself, and the lists of fields a copy may change are those
of the record.

    python3 tests/check_rules.py [CHECKOUT] [-n EXAMPLES] [-k TEXT] [--random]

Needs hypothesis (requirements-dev.txt).  The input is the same each time
(1 when a rule is broken, the smallest input that breaks it shown);
--random tries other input, to look further.

A rule should say what the answer means, not only its range: "a box
within another is wholly covered" finds a wrong divisor that "the share is
0 to 1" lets pass.
"""

from __future__ import annotations

import argparse
import inspect
import math
import os
import re
import sys
import traceback
from fractions import Fraction
from typing import Any, Callable, get_args

from hypothesis import HealthCheck, assume, example, given, settings
from hypothesis import strategies as st

RULES: list[tuple[str, Callable[[], None]]] = []
EXAMPLES = 300
LAST: list[Any] = []


def rule(what: str, *inputs: Any, examples: tuple[tuple[Any, ...], ...] = ()) -> Callable[[Callable[..., None]], Callable[..., None]]:
    """A rule: a function that asserts it of its arguments, drawn from
    `inputs`; `examples` are always tried (inputs that once broke it)."""
    def add(f: Callable[..., None]) -> Callable[..., None]:
        def run(args: tuple[Any, ...]) -> None:
            LAST[:] = args                  # (the last one tried when a rule breaks is the smallest)
            f(*args)
        for e in examples:
            run = example(e)(run)
        RULES.append((what, given(st.tuples(*inputs))(run)))
        return f
    return add


def load(root: str) -> None:
    """The rules, of the checkout at `root`."""
    sys.path.insert(0, root)
    from pdfpoints import geometry as g
    from pdfpoints import parse
    from pdfpoints.funcscales import FUNC_SCALES, ParamScale, ScaleFits, func_fit
    from pdfpoints.model import AnyAxis, Bar, Blob, Path, Segs, Subpath, Symbol, Text
    from pdfpoints.model.axes import CategoryChanges, ScaleChanges
    from pdfpoints.model.basic import QUARTERS, TURN_BACK, Side
    from pdfpoints.model.checks import _value_check
    from pdfpoints.model.drawing import PathChanges
    from pdfpoints.model.labels import BlobChanges, TextChanges
    from pdfpoints.model.marks import BarChanges, MarkChanges
    from pdfpoints.normalise.dotted_rules import _rectangle
    from pdfpoints.normalise.runs import runs, with_lines
    from pdfpoints.read.code_map import CodeMap
    from pdfpoints.scales import day_to_year, year_to_day

    # --- text: whatever a PDF holds is read or is None, never an error

    numbers = st.text(alphabet="0123456789.,-+\u2212\u00d7x*/%eE^() \u00b2\u00b3\u00b9\u2070\u00bd\u00bc\u2044\u0663\u2460$\u20ac\u03c0", max_size=14)
    dates = st.text(alphabet="JanFebMarchDecQ0123456789/-:.' ", max_size=16)
    words = st.one_of(numbers, dates, st.text(max_size=14))
    for name in ("parse_quantity", "duration_parts", "parse_duration", "plain_number", "parse_number", "month_index",
                 "year_month", "parse_date_time", "parse_date", "parse_pair", "range_unit", "parse_range"):
        read = getattr(parse, name)

        def reads(s: str, read: Callable[[str], object] = read) -> None:
            read(s)
        rule(f"parse.{name} takes any text", words, examples=(("\u00b2\u00bc",), ("\u00b3\u00bd",), ("",)))(reads)

    @rule("parse.parse_number gives a finite number or None", words)
    def finite(s: str) -> None:
        v = parse.parse_number(s)
        assert v is None or math.isfinite(v)

    @rule("parse.parse_number reads back a number written out", st.floats(-1e12, 1e12).map(lambda v: f"{v:.6f}"))
    def read_back(s: str) -> None:
        assert parse.parse_number(s) == float(s)

    # --- geometry

    c = st.floats(-1e4, 1e4)
    point = st.tuples(c, c)
    box = st.tuples(c, c, c, c).map(lambda b: (min(b[0], b[2]), min(b[1], b[3]), max(b[0], b[2]), max(b[1], b[3])))
    turn = st.sampled_from(QUARTERS)
    Box = tuple[float, float, float, float]
    Point = tuple[float, float]

    @rule("union_box holds each box", box, box)
    def union(a: Box, b: Box) -> None:
        u = g.union_box([a, b])
        assert g.encloses(u, a, 0.0) and g.encloses(u, b, 0.0)

    @rule("overlap_area is the same either way, and no larger than either box", box, box)
    def overlap(a: Box, b: Box) -> None:
        got = g.overlap_area(a, b)
        assert got == g.overlap_area(b, a) and 0 <= got <= min(g.box_area(a), g.box_area(b))

    @rule("covered_share: a box within the cover is wholly covered", box, st.tuples(*[st.floats(0, 1)] * 4))
    def covered(cover: Box, f: Box) -> None:
        x0, x1 = sorted(cover[0] + g.width(cover) * t for t in f[:2])
        y0, y1 = sorted(cover[1] + g.height(cover) * t for t in f[2:])
        b = (x0, y0, min(x1, cover[2]), min(y1, cover[3]))
        assume(g.box_area(b) > 1e-6)
        assert math.isclose(g.covered_share(cover, b), 1.0)

    @rule("overlap_share: a box and itself share all, and any two 0 to 1", box, box)
    def shares(a: Box, b: Box) -> None:
        assert 0 <= g.overlap_share(a, b) <= 1 + 1e-9
        assert g.box_area(a) < 1e-6 or math.isclose(g.overlap_share(a, a), 1.0)

    @rule("rect_distance is 0 inside a box and only there", box, c, c)
    def distance(b: Box, x: float, y: float) -> None:
        assert (g.rect_distance(b, x, y) == 0) == g.inside_rect(b, x, y)

    @rule("to_frame: a turn and the turn back give the point", point, turn)
    def there_and_back(p: Point, rot: Any) -> None:
        assert g.to_frame(g.to_frame(p, rot), TURN_BACK[rot]) == p

    @rule("frame_rect: a turned box keeps its two lengths and holds its corners", box, turn)
    def turned(b: Box, rot: Any) -> None:
        r = g.frame_rect(b, rot)
        assert sorted((g.width(r), g.height(r))) == sorted((g.width(b), g.height(b)))
        assert all(g.inside_rect(r, *g.to_frame(p, rot)) for p in ((b[0], b[1]), (b[2], b[3])))

    whole = st.tuples(st.integers(-99, 99), st.integers(-99, 99))

    @rule("line_intersection: the point lies on both lines; none when they are parallel", whole, whole, whole, whole)
    def crossing(p: Point, d: Point, q: Point, e: Point) -> None:
        got = g.line_intersection(p, d, q, e)
        assert (got is None) == (d[0] * e[1] == d[1] * e[0])
        if got is not None:
            for at, along in ((p, d), (q, e)):
                assert abs((got[0] - at[0]) * along[1] - (got[1] - at[1]) * along[0]) < 1e-4

    @rule("distinct_places: apart from each other, and each value near one", st.lists(c, max_size=6), st.floats(0, 10))
    def places(vals: list[float], near: float) -> None:
        out = g.distinct_places(vals, near)
        assert all(b - a > near for a, b in zip(out, out[1:]))
        assert all(any(0 <= v - o <= near for o in out) for v in vals)

    piece = st.tuples(c, c, st.sampled_from([0.0, 0.01, 7.0])).map(lambda s: (min(s[:2]), max(s[:2]), s[2]))

    @rule("merge_collinear: every piece lies on one of the lines", st.lists(piece, max_size=5),
          examples=(([(0.0, 10.0, 0.0), (1.0, 2.0, 0.0)],),))
    def merged(segs: list[tuple[float, float, float]]) -> None:
        out = g.merge_collinear(segs)
        assert len(out) <= len(segs)
        assert all(any(o.lo <= lo and hi <= o.hi and abs(o.pos - pos) <= 0.05 for o in out) for lo, hi, pos in segs)

    # --- scales

    shift = st.floats(0.05, 3) | st.floats(-3, -0.05)
    for fs in FUNC_SCALES:
        if not isinstance(fs, ParamScale):
            continue                        # (fitted by functions of its own)
        param = shift if fs.name in ("boxcox", "modulus", "yj") else st.floats(0.01, 100)

        def undone(p: float, q: float, fs: ParamScale = fs) -> None:
            try:
                t = fs.forward(p, q)
            except OverflowError:           # (beyond a float: read as no number, ParamScale._t)
                t = None
            assume(t is not None)
            assert t is not None and math.isclose(fs.inverse(t, q), p, rel_tol=1e-4, abs_tol=1e-4)
        rule(f"scale {fs.name} undoes itself", st.floats(-50, 50) | st.floats(0.001, 0.999), param)(undone)

    labels = st.sampled_from([(0, 1, 10), (0, 10, 100), (-10, -1, 0, 1, 10), (-100, -10, 0, 10, 100)])

    @rule("a symlog scale's labels with their signs turned round give the scale turned round", labels, st.sampled_from([0.5, 2.0, 5.0, 20.0]),
          examples=(((0, 1, 10), 2.0),))
    def mirrored(vals: tuple[int, ...], lt: float) -> None:
        # (not 0 and four decades: a log scale with its 0 set apart, which has no turned form)
        # (matplotlib's own formula: linear up to lt, one decade 0.9 of it)
        def at(v: float) -> float:
            u = abs(v)
            return 100 + math.copysign(30 * (u / lt / 0.9 if u <= lt else 1 / 0.9 + math.log10(u / lt)), v)
        up, down = (func_fit(sorted((at(k * v), float(k * v)) for v in vals)) for k in (1, -1))
        assert (up is None) == (down is None)
        assert up is None or down is None or up["fn"] == down["fn"] and \
            all(math.isclose(p, q, rel_tol=1e-3) for p, q in zip(up["params"], down["params"]))

    @rule("day_to_year undoes year_to_day", st.floats(1, 3000))
    def days(v: float) -> None:
        assert math.isclose(day_to_year(year_to_day(v)), v, abs_tol=1e-6)

    codes = st.dictionaries(st.integers(-2, 70000), st.text(max_size=2) | st.sampled_from(["\uffff", " ", "\U0001d6fc"]), max_size=8)

    @rule("a packed code map answers as the dict it was made of", codes, st.integers(-3, 70001))
    def packed(m: dict[int, str], c: int) -> None:
        q = CodeMap(m)
        assert dict(q.items()) == m and len(q) == len(m) and q.get(c) == m.get(c) and (c in q) == (c in m)

    # --- runs of small pieces, lines fitted

    @rule("the runs of a list are its stretches in order, none over another, each as long as asked",
          st.lists(st.integers(0, 3), max_size=30), st.integers(1, 4))
    def stretches(vals: list[int], least: int) -> None:
        # (0 is no piece; a piece follows its like)
        paths: Any = vals
        found = list(runs(paths, lambda v: v or None, lambda run, v: v == run[0], least))
        at = 0
        for r in found:
            assert at <= r.start and r.stop - r.start >= least and vals[r.start:r.stop] == r.pieces
            at = r.stop
        assert at <= len(vals)
        want: list[int] = []
        k = 0
        spans = {r.start: r.stop for r in found}
        while k < len(vals):
            want.append(-1 if k in spans else vals[k])
            k = spans.get(k, k + 1)
        line: Any = -1
        assert with_lines(paths, {r.start: (r.stop, line) for r in found}) == want

    whole = st.integers(-1000, 1000)

    @rule("LineFits gives the least-squares line worked out in fractions", st.lists(st.tuples(whole, whole), min_size=2, max_size=8),
          examples=(([(3, 1), (1, 2), (3, 4)],), ([(5, 1), (5, 2)],)))
    def fitted(pts: list[tuple[int, int]]) -> None:
        got = g.LineFits([float(x) for x, _y in pts]).line([float(y) for _x, y in pts])
        n = len(pts)
        sx, sy = sum(x for x, _ in pts), sum(y for _, y in pts)
        under = n * sum(x * x for x, _ in pts) - sx * sx
        if not under:
            assert got is None
            return
        a = Fraction(n * sum(x * y for x, y in pts) - sx * sy, under)
        b = (sy - a * sx) / n
        assert got is not None
        assert math.isclose(got[0], a, rel_tol=1e-9, abs_tol=1e-9) and math.isclose(got[1], b, rel_tol=1e-9, abs_tol=1e-6)

    @rule("as many values as places, or an error", st.integers(1, 5), st.integers(1, 5))
    def as_many(n: int, m: int) -> None:
        for fit in (g.LineFits([float(k) for k in range(n)]).line, ScaleFits([float(k) for k in range(n)]).fit):
            try:
                fit([float(k) for k in range(m)])
            except ValueError:
                assert n != m
            else:
                assert n == m

    side = st.floats(0.1, 1.5)

    @rule("a square dot is an upright rectangle: no triangle, diamond or path that turns back", point, side, side)
    def dot(at: Point, w: float, h: float) -> None:
        def outline(*pts: Point) -> Any:
            q = [(at[0] + u * w, at[1] + v * h) for u, v in pts]
            return Subpath(q[0], Segs([("l", p) for p in [*q[1:], q[0]]]), True)
        assert _rectangle(outline((0, 0), (1, 0), (1, 1), (0, 1))) is not None
        for pts in (((0, 0), (1, 0), (.5, 1)), ((.5, 0), (1, .5), (.5, 1), (0, .5)), ((0, 0), (1, 0), (1, 1), (1, 0))):
            assert _rectangle(outline(*pts)) is None

    # --- records

    @rule("a value of the wrong type inside a record's value is caught", st.sampled_from([
        ("Count", True), ("AxisMap", {"kind": "piecewise", "a": 1.0, "b": 0.0, "n": 3, "resid": 0.0, "range": 1.0}),
        ("TimelineEvent", (1.0, 2.0, 3.0, "x", 1, "red")), ("NumberLabel", (("1", 1.0), Text(text="1", idx=0, p0=(0.0, 0.0), p1=(1.0, 0.0), size=1.0)))]))
    def caught(v: tuple[str, Any]) -> None:
        assert not _value_check(v[0])(v[1])

    @rule("the fields a copy may change are the record's, with their types", st.just(0))
    def fields(_: int) -> None:
        kinds = {"ticks", "map", "labels"}          # (an axis's own to its kind)
        assert kinds <= set(ScaleChanges.__annotations__) & set(CategoryChanges.__annotations__)

        def plain(a: Any) -> str:
            return re.sub(r"^(?:Required|Final)\[(.*)\]$", r"\1", str(getattr(a, "__forward_arg__", a)))
        for record, changes in ((Text, TextChanges), (Blob, BlobChanges), (Path, PathChanges), (Symbol, MarkChanges),
                                (Bar, BarChanges), (AnyAxis, ScaleChanges), (AnyAxis, CategoryChanges)):
            # (a mark's slots: the fields of other kinds are defaults it cannot be given)
            slots = {k for c in record.__mro__ for k in getattr(c, "__slots__", ())}
            own = {k: plain(a) for c in reversed(record.__mro__) for k, a in inspect.get_annotations(c).items()
                   if not str(a).startswith("ClassVar") and k not in kinds and (k in slots or not slots)}
            given_ = {k: plain(a) for k, a in changes.__annotations__.items() if k not in kinds}
            assert own == given_, f"{changes.__name__} and {record.__name__} differ: {set(own.items()) ^ set(given_.items())}"

    assert set(get_args(Side)) == {-1, 0, 1}


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("root", nargs="?", default=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    ap.add_argument("-n", type=int, default=EXAMPLES, help="inputs tried for each rule")
    ap.add_argument("-k", default="", help="only the rules whose name has this text")
    ap.add_argument("--random", action="store_true", help="other input each time")
    args = ap.parse_args()
    load(args.root)
    broken = 0
    chosen = [(w, f) for w, f in RULES if args.k in w]
    for what, run in chosen:
        try:
            settings(max_examples=args.n, deadline=None, database=None, derandomize=not args.random,
                     suppress_health_check=list(HealthCheck))(run)()
        except Exception as fault:  # noqa: BLE001 - whatever breaks a rule is told, and the rest tried
            broken += 1
            print(f"BROKEN {what}\n       given {', '.join(map(repr, LAST))}"[:400])
            print("       " + traceback.format_exception_only(type(fault), fault)[0].strip()[:300])
    print(f"{len(chosen)} rules, {broken} broken")
    return 1 if broken else 0


if __name__ == "__main__":
    sys.exit(main())
