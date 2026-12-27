"""match_rules.py: draw PDFs until rules of pdfgraph2csv that nothing
matched so far are matched (--match-rules; pdf-stress/match_rules.sh).

Every PDF is read with PDFPOINTS_RULE_MATCHES and PDFPOINTS_RULE_LINES set
(pdfgraph2csv's pdfpoints/devtools/rule_matches.py), which record for every
rule whether it matched and how many of its lines ran.  The PDFs drawn, in
turn, for the rule wanted that has had fewest tries:

  1. the drawings made for it (rule_drawings.py), a few of each;
  2. the case known to have matched it (rule_hints.KNOWN);
  3. cases of the settings its description suggests (rule_hints.HINTS),
     most other settings at their defaults;
  4. the cases that came nearest to a match - most of the rule's lines
     run - with one to three settings changed;
  5. cases with random settings, most at their defaults.

Each reading counts for every rule wanted, whichever it was drawn for.  A
PDF that matches is read again without the rule: only where the output
changes can it be a test of the rule.  A rule is done when WANTED such PDFs
are found, or ENOUGH that match without needing it.

OUT gets
  matched/RULE/   the PDFs (NAME.pdf, and NAME.json: how it was drawn)
  matches.tsv     a line for each of them
  unmatched.tsv   the rules still without a match, the nearest case, the tries
  tried.tsv       every PDF drawn
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import random
import shutil
import subprocess
import time
from typing import Any

import cases
import dims
import generate
import rule_drawings
import rule_hints

WANTED = 2           # PDFs that need the rule: then it is done
ENOUGH = 6           # or so many that match it, its result the same as another rule's
DRAWN_EACH = 6       # tries of a drawing made for a rule
KEPT_NEAR = 6        # the nearest cases kept for each rule
DEFAULT_SHARE = 0.75  # a setting not asked for stays at its default so often
BUDGET_MIN = 60.0    # minutes, unless --budget says

Assign = dict[str, str]


def short(rule: str) -> str:
    return rule.rpartition(":")[2]


def wanted_rules(spec: str, listed: list[str]) -> list[str]:
    """The rules named: a file of them (one a line), or names with commas."""
    if os.path.isfile(spec):
        with open(spec, encoding="utf-8") as f:
            names = [ln.split("\t")[0].strip() for ln in f if ln.strip() and not ln.startswith("#")]
    else:
        names = [n.strip() for n in spec.split(",") if n.strip()]
    out: list[str] = []
    for n in names:
        got = [r for r in listed if n in (r, short(r))]
        if not got:
            raise SystemExit(f"pdf-stress.sh: --match-rules: no file and no rule {n}")
        out += [r for r in got if r not in out]
    if not out:
        raise SystemExit("pdf-stress.sh: --match-rules: no rules to match")
    return out


def rule_list(p2c: str) -> list[str]:
    path = os.path.join(os.path.dirname(p2c), "pdfpoints", "devtools", "rules.tsv")
    try:
        with open(path, encoding="utf-8") as f:
            return [ln.split("\t")[1] for ln in f if ln.strip() and not ln.startswith("#")]
    except OSError:
        raise SystemExit(f"pdf-stress.sh: --match-rules needs pdfgraph2csv with its developer tools (no {path})") from None


class Target:
    """What is known of one rule."""

    def __init__(self, rule: str) -> None:
        self.rule = rule
        self.tries = self.calls = 0
        self.found: list[dict[str, Any]] = []
        self.near: list[tuple[int, int, str, Assign | None]] = []      # (lines reached, of, name, settings)
        name = short(rule)
        self.queue: list[tuple[str, Any]] = \
            [("drawing", (d, k)) for k in range(DRAWN_EACH) for d, (rules, _f) in rule_drawings.DRAWINGS.items() if name in rules]
        if name in rule_hints.KNOWN:
            self.queue.insert(0, ("known", rule_hints.KNOWN[name]))
        self.hints = rule_hints.HINTS.get(name, ())

    def done(self) -> bool:
        return sum(1 for f in self.found if f["needed"]) >= WANTED or len(self.found) >= ENOUGH


class Hunt:
    def __init__(self, args: argparse.Namespace, space: generate.Space) -> None:
        self.args, self.space = args, space
        self.rnd = random.Random(args.seed)
        self.listed = rule_list(args.pdfgraph2csv)
        self.targets = [Target(r) for r in wanted_rules(args.match_rules, self.listed)]
        self.by_rule = {t.rule: t for t in self.targets}
        self.seen: set[str] = set()
        self.n = 0
        self.work = os.path.join(args.out, "_build", "matching")
        shutil.rmtree(self.work, ignore_errors=True)
        os.makedirs(self.work)
        os.makedirs(os.path.join(args.out, "matched"), exist_ok=True)

    # ---- what to draw
    def fill(self, a: Assign, share: float = DEFAULT_SHARE) -> Assign | None:
        """The settings not in `a`: most at their defaults, the others
        random; None when no drawable case came of it."""
        for _ in range(60):
            b = dict(a)
            order = [f for f in self.space.factors if f not in b]
            self.rnd.shuffle(order)
            order.sort(key=lambda f: 0 if f == "kind" else 1 if f == "route" else 2)
            for f in order:
                vals = self.space.values[f]
                pick = f in ("kind", "route") or self.rnd.random() > share
                tries = [self.rnd.choice(vals)] if pick else []
                for v in tries + [self.space.default(f)] + self.rnd.sample(vals, len(vals)):
                    if dims.conflict(dict(b, **{f: v})) is None:
                        b[f] = v
                        break
                else:
                    break
            if len(b) == len(self.space.factors) and dims.conflict(b) is None:
                return b
        return None

    def hinted(self, expr: str) -> Assign | None:
        """A case of a hint: one of the values it gives for each factor."""
        import stress
        want = stress.parse_dims(expr)
        for _ in range(20):
            a: Assign = {}
            for f, vs in want.items():
                have = [v for v in self.space.values[f] if any(v == w or f == "route" and v.startswith(w + "/") for w in vs)]
                if not have:
                    return None                    # (no such tool here)
                a[f] = self.rnd.choice(have)
            if dims.conflict(a) is None and (b := self.fill(a)) is not None:
                return b
        return None

    def changed(self, a: Assign) -> Assign | None:
        """A near case with one to three settings changed."""
        for _ in range(40):
            b = dict(a)
            for f in self.rnd.sample(self.space.factors, self.rnd.choice([1, 1, 2, 3])):
                b[f] = self.rnd.choice(self.space.values[f])
            if b != a and all(b[f] in self.space.values[f] for f in b) and dims.conflict(b) is None:
                return b
        return None

    def propose(self, t: Target) -> tuple[str, Any]:
        """(how, what) to draw next for a rule: ("drawing", (name, seed))
        or (how, (settings, seed))."""
        while t.queue:
            how, what = t.queue.pop(0)
            if how == "drawing":
                return how, what
            seed, expr = what
            a = dict(dims.DEFAULT, **dict(p.split("=", 1) for p in expr.split(";") if p))
            if a["route"] in self.space.values["route"]:
                return how, (a, seed)
        r = self.rnd.random()
        a2: Assign | None = None
        how = "random"
        near = [n[3] for n in t.near if n[3] is not None]
        if t.hints and (r < 0.45 or not near and r < 0.8):
            how, a2 = "hint", self.hinted(self.rnd.choice(t.hints))
        elif near and r < 0.85:
            how, a2 = "near", self.changed(self.rnd.choice(near))
        if a2 is None:
            how, a2 = "random", self.fill({})
        if a2 is None:
            raise SystemExit("pdf-stress.sh: --match-rules: no case can be drawn with these routes and dims")
        return how, (a2, self.args.seed + self.rnd.randrange(1000))

    # ---- drawing and reading
    def read(self, pdf: str, d: str, off: str = "") -> bytes | None:
        """The CSV and meta output of a PDF, a rule off; without one its
        rule counts go to d/rules."""
        import stress
        env = dict(os.environ)
        if off:
            env["PDFPOINTS_RULES_OFF"] = off
        out, meta = os.path.join(d, "o.csv"), os.path.join(d, "m.csv")
        for p in (out, meta):
            if os.path.exists(p):
                os.remove(p)
        try:
            r = subprocess.run(stress.p2c_cmd(self.args.pdfgraph2csv) + [pdf, "-o", out, "-meta", meta], env=env,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=self.args.p2c_timeout, check=False)
        except subprocess.TimeoutExpired:
            return None
        got = [b"%d" % r.returncode]
        for p in (out, meta):
            if os.path.exists(p):
                with open(p, "rb") as f:
                    got.append(f.read())
        return b"\0".join(got)

    def one(self, how: str, what: Any, d: str) -> dict[str, Any]:
        """Draw and read one PDF: how it went, and each rule's counts."""
        import post
        import stress
        os.makedirs(d)
        res: dict[str, Any] = {"how": how, "dir": d, "status": "", "rules": {}, "settings": None}
        pdf = os.path.join(d, "case.pdf")
        counts = os.path.join(d, "rules")
        try:
            if how == "drawing":
                name, seed = what
                res["name"] = f"{name}-{seed}"
                rule_drawings.draw(name, seed, pdf)
                res["made"] = {"drawing": name, "seed": seed}
                env = dict(os.environ, PDFPOINTS_RULE_MATCHES=counts, PDFPOINTS_RULE_LINES="1")
                r = subprocess.run(stress.p2c_cmd(self.args.pdfgraph2csv) + [pdf, "-o", os.path.join(d, "o.csv")], env=env,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=self.args.p2c_timeout, check=False)
                res["status"] = "read" if r.returncode == 0 else f"exit status {r.returncode}"
            else:
                a, seed = what
                case = cases.build(a, seed, "match", self.args.tol_frac)
                res["name"], res["settings"], res["made"] = case["id"], a, case
                stress.jdump(case, os.path.join(d, "case.json"))
                args = argparse.Namespace(**dict(vars(self.args), keep="all", csv_every=0, invariance_every=0, rule_counts=counts))
                got = stress.run_case(args, d)
                res["status"] = got["status"] + (f": {got.get('reason', '')}"[:120] if got["status"] not in ("pass", "fail") else "")
        except rule_drawings.Skip as e:
            res["status"] = f"unsupported: {e}"
        except subprocess.TimeoutExpired:
            res["status"] = "time limit"
        except (post.StepFailed, OSError, ValueError, KeyError) as e:
            res["status"] = f"render_failed: {type(e).__name__}: {e}"[:140]
        if os.path.exists(counts):
            with open(counts, encoding="utf-8") as f:
                for ln in f:
                    _page, rule, calls, hits, reached, of = ln.split("\t")
                    if rule in self.by_rule:
                        o = res["rules"].setdefault(rule, [0, 0, 0, 0])
                        o[0] += int(calls)
                        o[1] += int(hits)
                        o[2], o[3] = max(o[2], int(reached)), int(of)
        # (does the output need the rule?)
        hit = [r for r, o in res["rules"].items() if o[1] and not self.by_rule[r].done()]
        if hit:
            plain = self.read(pdf, d)
            res["needed"] = {r: plain is not None and (b := self.read(pdf, d, r)) is not None and b != plain for r in hit}
        return res

    # ---- the run
    def take(self, t: Target, res: dict[str, Any], tried: Any) -> None:
        """What a reading tells of every rule wanted."""
        t.tries += 1
        off = [f"{f}={v}" for f, v in (res["settings"] or {}).items() if f == "route" or v != dims.DEFAULT.get(f)]
        settings = ";".join(sorted(off, key=lambda s: (not s.startswith("route"), not s.startswith("kind"), s)))
        for rule, (calls, hits, reached, of) in res["rules"].items():
            u = self.by_rule[rule]
            u.calls += calls
            if hits and not u.done() and rule in res.get("needed", {}):
                where = os.path.join(self.args.out, "matched", short(rule))
                os.makedirs(where, exist_ok=True)
                shutil.copy2(os.path.join(res["dir"], "case.pdf"), os.path.join(where, res["name"] + ".pdf"))
                with open(os.path.join(where, res["name"] + ".json"), "w", encoding="utf-8") as f:
                    json.dump(res["made"], f, indent=1, sort_keys=True)
                u.found.append({"name": res["name"], "needed": res["needed"][rule], "how": res["how"], "hits": hits,
                                "read": res["status"], "settings": settings})
                print("  {} matched by {} ({}){}".format(short(rule), res["name"], res["how"],
                                                         ": its output needs the rule" if res["needed"][rule] else
                                                         ", its output the same without the rule"), flush=True)
            elif not hits and calls:
                u.near.append((reached, of, res["name"], res["settings"]))
                u.near.sort(key=lambda n: -n[0])
                del u.near[KEPT_NEAR:]
        tried.write("\t".join((short(t.rule), res["how"], res.get("name", ""), res["status"].replace("\t", " ").replace("\n", " "),
                               settings)) + "\n")
        tried.flush()
        shutil.rmtree(res["dir"], ignore_errors=True)

    def run(self) -> int:
        minutes = self.args.budget or BUDGET_MIN
        end = time.time() + 60 * minutes
        print(f"matching {len(self.targets)} rules, {minutes:g} minutes at most, {self.args.jobs} PDFs at a time, "
              f"{len(self.space.values['route'])} routes", flush=True)
        said = time.time()
        with open(os.path.join(self.args.out, "tried.tsv"), "w", encoding="utf-8") as tried, \
                concurrent.futures.ThreadPoolExecutor(self.args.jobs) as ex:
            tried.write("drawn for\thow\tname\tstatus\tsettings\n")
            running: dict[concurrent.futures.Future[dict[str, Any]], Target] = {}
            asked = {t.rule: 0 for t in self.targets}
            while True:
                while len(running) < self.args.jobs and time.time() < end and \
                        not (self.args.max_cases and self.n >= self.args.max_cases):
                    left = [t for t in self.targets if not t.done()]
                    if not left:
                        break
                    t = min(left, key=lambda t: asked[t.rule])
                    asked[t.rule] += 1
                    how, what = self.propose(t)
                    key = json.dumps(what, sort_keys=True)
                    if key in self.seen:
                        continue
                    self.seen.add(key)
                    self.n += 1
                    running[ex.submit(self.one, how, what, os.path.join(self.work, str(self.n)))] = t
                if not running:
                    break
                fin, _ = concurrent.futures.wait(running, return_when=concurrent.futures.FIRST_COMPLETED)
                for fu in fin:
                    self.take(running.pop(fu), fu.result(), tried)
                if time.time() - said >= 60:
                    said = time.time()
                    print(f"  {self.n} PDFs drawn, {sum(1 for t in self.targets if t.found)} of {len(self.targets)} rules matched, {max(0.0, (end - said) / 60):.0f} minutes left", flush=True)
                self.report()
        shutil.rmtree(self.work, ignore_errors=True)
        self.report()
        got = [t for t in self.targets if t.found]
        need = sum(1 for t in got if any(f["needed"] for f in t.found))
        print(f"\n{self.n} PDFs drawn: {len(got)} of {len(self.targets)} rules matched, {need} of them by a PDF whose output needs the rule")
        print(f"PDFs: {self.args.out}/matched/RULE/; list: {self.args.out}/matches.tsv; without a match: {self.args.out}/unmatched.tsv")
        for t in self.targets:
            if not t.found:
                n = t.near[0] if t.near else None
                print("  {:<28} {}".format(short(t.rule), f"nearest {n[2]}: {n[0]} of its {n[1]} lines run" if n else "never called"))
        return 0

    def report(self) -> None:
        with open(os.path.join(self.args.out, "matches.tsv"), "w", encoding="utf-8") as f:
            f.write("rule\tPDF\tneeds the rule\tmatches\thow\treading\tsettings\n")
            for t in self.targets:
                f.writelines("\t".join((t.rule, f"matched/{short(t.rule)}/{m['name']}.pdf", "yes" if m["needed"] else "no",
                                       str(m["hits"]), m["how"], m["read"], m["settings"])) + "\n" for m in sorted(t.found, key=lambda m: not m["needed"]))
        with open(os.path.join(self.args.out, "unmatched.tsv"), "w", encoding="utf-8") as f:
            f.write("rule\ttries\tcalls\tlines run\tof\tnearest\tits settings\n")
            for t in self.targets:
                if not t.found:
                    n = t.near[0] if t.near else (0, 0, "", None)
                    a = ";".join(f"{k}={v}" for k, v in (n[3] or {}).items() if k == "route" or v != dims.DEFAULT.get(k))
                    f.write("\t".join((t.rule, str(t.tries), str(t.calls), str(n[0]), str(n[1]), n[2], a)) + "\n")


def run(args: argparse.Namespace, space: generate.Space) -> int:
    return Hunt(args, space).run()
