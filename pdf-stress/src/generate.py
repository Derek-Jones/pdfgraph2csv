"""generate.py: the case sets of SPEC.md section 4 - corpus scenarios,
pairwise coverage (a greedy covering array over the factors, honouring
dims.conflict and dims.relevant), random cases and the smoke set.
"""
from __future__ import annotations

import itertools
import random

import dims
import scenarios

Assign = dict[str, str]
Pair = tuple[str, str, str, str]          # factor1, value1, factor2, value2 (factor1 < factor2)

POSTS = ["pdftocairo", "qpdf", "objstm", "gs", "mutool"]


class Space:
    """The factors and values usable here: routes found, values whose
    programs are found, minus --only-dims / --skip-dims."""

    def __init__(self, routes: list[str], disc: dict[str, object],
                 only: dict[str, list[str]] | None = None,
                 skip: dict[str, list[str]] | None = None) -> None:
        self.values: dict[str, list[str]] = {"route": list(routes)}
        for f in dims.FACTOR_NAMES:
            vals = [v for v in dims.VALUES[f] if dims.value_available(disc, f, v)]
            self.values[f] = vals
        for f, vs in (only or {}).items():
            self.values[f] = [v for v in self.values[f] if v in vs]
        for f, vs in (skip or {}).items():
            self.values[f] = [v for v in self.values[f] if v not in vs]
        self.factors = ["kind", "route"] + [f for f in dims.FACTOR_NAMES if f != "kind"]

    def allowed(self, f: str, v: str) -> bool:
        return v in self.values.get(f, [])

    def default(self, f: str) -> str:
        if f == "route":
            return self.values["route"][0]
        d = dims.DEFAULT[f]
        return d if d in self.values[f] else self.values[f][0]


def _ok(a: Assign) -> bool:
    return dims.conflict(a) is None


def complete(space: Space, a: Assign) -> Assign:
    """Fill the unassigned factors with their simplest usable values."""
    out = dict(a)
    for f in space.factors:
        if f in out:
            continue
        for v in [space.default(f)] + space.values[f]:
            out[f] = v
            if _ok(out):
                break
        else:
            out[f] = space.default(f)
    return out


# --------------------------------------------------------------- corpus
def corpus(space: Space) -> list[tuple[Assign, dict[str, str]]]:
    """Each scenario drawn by every route that can (pp=none), and once more
    through a post-processor, the routes and post-processors taken in turn."""
    out = []
    pi = 0
    posts = [p for p in POSTS if space.allowed("pp", p)]
    for name, ref, over in scenarios.scenario_assignments():
        if any(not space.allowed(f, v) for f, v in over.items()):
            continue
        made = []
        for route in space.values["route"]:
            a = dict(over, route=route)
            if not _ok(a):
                continue
            base = complete(space, dict(a, pp=over.get("pp", "none")))
            if not _ok(base):
                continue
            made.append(base)
            out.append((base, {"name": name, "ref": ref}))
        if made and posts and "pp" not in over:
            base = made[pi % len(made)]
            p = posts[pi % len(posts)]
            pi += 1
            out.append((dict(base, pp=p), {"name": name, "ref": ref}))
    return out


# --------------------------------------------------------------- pairwise
def _relevant(a: Assign, f: str) -> bool:
    if f in ("kind", "route"):
        return True
    return dims.relevant(a["kind"], f)


def required_pairs(space: Space) -> set[Pair]:
    """Every pair of values of two factors that some valid case can hold
    with both factors relevant."""
    fs = space.factors
    pairs: set[Pair] = set()
    kinds = space.values["kind"]
    for f1, f2 in itertools.combinations(fs, 2):
        if f1 > f2:
            f1, f2 = f2, f1
        for v1 in space.values[f1]:
            for v2 in space.values[f2]:
                a = {f1: v1, f2: v2}
                ks = [a["kind"]] if "kind" in a else kinds
                for k in ks:
                    b = dict(a, kind=k)
                    if _relevant(b, f1) and _relevant(b, f2) and _ok(b):
                        pairs.add((f1, v1, f2, v2))
                        break
    return pairs


def _pairs_of(a: Assign, fs: list[str]) -> set[Pair]:
    out: set[Pair] = set()
    rel = [f for f in fs if f in a and _relevant(a, f)]
    for f1, f2 in itertools.combinations(rel, 2):
        if f1 > f2:
            f1, f2 = f2, f1
        out.add((f1, a[f1], f2, a[f2]))
    return out


MAX_CHANGED = 6         # settings off their defaults in a pairwise or random case (--max-changed)


def changed(a: Assign) -> int:
    """How many settings of a drawing are off their defaults (its kind and
    route aside)."""
    return sum(1 for f, v in a.items() if f not in ("kind", "route") and v != dims.DEFAULT.get(f) and dims.relevant(a["kind"], f))


def pairwise(space: Space, seed: int, limit: int | None = None, most: int = MAX_CHANGED) -> list[Assign]:
    """Greedy covering array (AETG style): each new case starts from an
    uncovered pair and fills the other factors with the value covering the
    most uncovered pairs that keeps the case drawable, up to `most` of them
    off their defaults (0: any number).  In seed 24, cases of 7 to 12
    changes failed 53 %, of 4 to 6 2 %: drawings nobody publishes."""
    rnd = random.Random(seed)
    fs = space.factors
    todo = required_pairs(space)
    order = sorted(todo)
    out: list[Assign] = []
    stall = 0
    while todo and (limit is None or len(out) < limit):
        seed_pair = next(p for p in order if p in todo)
        best: Assign | None = None
        best_gain = -1
        for _try in range(4):
            a: Assign = {seed_pair[0]: seed_pair[1], seed_pair[2]: seed_pair[3]}
            if "kind" not in a:
                ks = [k for k in space.values["kind"]
                      if _ok(dict(a, kind=k)) and _relevant(dict(a, kind=k), seed_pair[0])
                      and _relevant(dict(a, kind=k), seed_pair[2])]
                if not ks:
                    break
                a["kind"] = rnd.choice(ks)
            rest = [f for f in fs if f not in a]
            rnd.shuffle(rest)
            rest.sort(key=lambda f: 0 if f == "route" else 1)
            for f in rest:
                full = most and f != "route" and changed(a) >= most
                cand = [space.default(f)] if full else list(space.values[f])
                rnd.shuffle(cand)
                bv, bg = None, -1
                for v in cand:
                    b = dict(a, **{f: v})
                    if not _ok(b):
                        continue
                    gain = 0
                    if _relevant(b, f):
                        for g in a:
                            if not _relevant(b, g):
                                continue
                            p = (f, v, g, a[g]) if f < g else (g, a[g], f, v)
                            if p in todo:
                                gain += 1
                    if gain > bg:
                        bv, bg = v, gain
                if bv is None:
                    bv = space.default(f)
                a[f] = bv
            if not _ok(a):
                continue
            gain = len(_pairs_of(a, fs) & todo)
            if gain > best_gain:
                best, best_gain = a, gain
        if best is None or best_gain <= 0:
            todo.discard(seed_pair)       # no drawable case holds it
            stall += 1
            if stall > 10000:
                break
            continue
        todo -= _pairs_of(best, fs)
        out.append(best)
    return out


# ----------------------------------------------------------------- random
def random_cases(space: Space, seed: int, n: int, most: int = MAX_CHANGED) -> list[Assign]:
    """Drawings of a kind, a route and one to `most` settings off their
    defaults, all drawn at random (0: every setting at random)."""
    rnd = random.Random(seed * 7919 + 1)
    out: list[Assign] = []
    tries = 0
    while len(out) < n and tries < n * 200:
        tries += 1
        a = {f: rnd.choice(space.values[f]) for f in (space.factors if not most else ("kind", "route"))}
        if not _ok(a):
            continue
        if most:
            usable = [f for f in space.factors if f not in a and dims.relevant(a["kind"], f) and len(space.values[f]) > 1]
            for f in rnd.sample(usable, min(rnd.randint(1, most), len(usable))):
                a[f] = rnd.choice([v for v in space.values[f] if v != space.default(f)])
            if not _ok(a):
                continue
            a = complete(space, a)
            if not _ok(a) or changed(a) > most:
                continue
        out.append(a)
    return out


# --------------------------------------------------------------- ordinary
ORDINARY_CHANGED = (1, 2, 3)      # settings off their defaults in one drawing
# settings the corpus PDFs have often, and how many times as often as the
# rest they are changed
ORDINARY_OFTEN = {"layout": 6, "legend": 4, "series": 4, "n": 4, "overlay": 3, "angle": 2, "names": 2, "grid": 2,
                  "ctx": 2, "titles": 2, "scale": 2, "dash": 2, "shape": 2}
ORDINARY_RARE = ("habit", "pp", "pscale", "special", "tx")      # and a quarter as often


def ordinary(space: Space, seed: int, n: int) -> list[Assign]:
    """Drawings as people publish them: every setting at its default but
    one to three, the settings of the corpus PDFs changed most often.
    (Random cases change about 17 at once; fixing what only they show adds
    rules for drawings nobody makes.)"""
    rnd = random.Random(seed * 6007 + 3)
    out: list[Assign] = []
    tries = 0
    fs = [f for f in space.factors if f not in ("kind", "route")]
    while len(out) < n and tries < n * 200:
        tries += 1
        a: Assign = {"kind": rnd.choice(space.values["kind"]), "route": rnd.choice(space.values["route"])}
        if not _ok(a):
            continue
        usable = [f for f in fs if dims.relevant(a["kind"], f) and len(space.values[f]) > 1]
        weights = [ORDINARY_OFTEN.get(f, 0.25 if f in ORDINARY_RARE else 1) for f in usable]
        for f in dict.fromkeys(rnd.choices(usable, weights, k=rnd.choice(ORDINARY_CHANGED))):
            a[f] = rnd.choice([v for v in space.values[f] if v != space.default(f)] or space.values[f])
        a.setdefault("pp", "none")
        if _ok(a) and _ok(c := complete(space, a)):
            out.append(c)
    return out


# ------------------------------------------------------------------ smoke
def smoke(space: Space) -> list[Assign]:
    """One case per kind on the first route that draws it."""
    out = []
    for k in space.values["kind"]:
        for route in space.values["route"]:
            a = complete(space, {"kind": k, "route": route, "pp": "none"})
            if _ok(a):
                out.append(a)
                break
    return out


# -------------------------------------------------------------- onefactor
# Routes for the one-setting set: one of each common family, those found
# (the first found if none is).
ONEFACTOR_ROUTES = ["matplotlib/pdf", "ggplot2/cairo_pdf", "base-r/pdf", "gnuplot/pdfcairo",
                    "pgfplots/pdflatex", "excel/libreoffice", "page/pdf"]


def onefactor(space: Space) -> list[Assign]:
    """Each setting's values one at a time, every other setting at its
    default, on a few representative routes; and each route's all-defaults
    case.  Pass rates of pairwise runs are confounded - each case holds a
    dozen settings: rot=270 passed 12% in seed 14 while rotation alone
    passed 61 of 66 (seed 13) - so this set measures each value alone.
    A setting irrelevant to the default kind is tried on the first kind it
    matters to."""
    routes = [r for r in ONEFACTOR_ROUTES if space.allowed("route", r)] or space.values["route"][:1]
    out: list[Assign] = []
    for route in routes:
        kinds = [k for k in space.values["kind"] if _ok({"kind": k, "route": route})]
        if not kinds:
            continue
        base_kind = space.default("kind") if space.default("kind") in kinds else kinds[0]
        out.append(complete(space, {"kind": base_kind, "route": route, "pp": "none"}))
        for f in space.factors:
            if f in ("route",):
                continue
            for v in space.values[f]:
                if f != "kind" and v == space.default(f):
                    continue
                if f == "kind":
                    a: Assign = {"kind": v, "route": route}
                else:
                    k = next((k for k in [base_kind] + kinds if dims.relevant(k, f) and _ok({"kind": k, "route": route, f: v})),
                             None)
                    if k is None:
                        continue
                    a = {"kind": k, "route": route, f: v}
                if f != "pp":
                    a.setdefault("pp", "none")
                if not _ok(a):
                    continue
                c = complete(space, a)
                if _ok(c) and c[f] == v:
                    out.append(c)
    return out
