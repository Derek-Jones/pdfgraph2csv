"""report.py: the run files of SPEC.md section 9 - results.tsv,
coverage.tsv, findings.jsonl (failures grouped by signature), report.txt,
report.json and the bundle to send for analysis.
"""
from __future__ import annotations

import io
import json
import os
import platform
import re
import statistics
import subprocess
import sys
import tarfile
import time
from collections import Counter, defaultdict
from typing import Any

import dims

LARGE_PDF = 0.5 * 1024 * 1024        # PDFs over this are listed, not bundled (the user's limit)
DEBUG_LINES = 2000
BUNDLE_MORE_SIGNATURES = 10    # the largest error signatures get more examples in the bundle
BUNDLE_MORE_EXAMPLES = 2       # this many more each (handoff 2026-12-15c: triage needs to see what they share)


def _load(path: str) -> Any:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def results(out: str) -> list[dict[str, Any]]:
    rs = []
    order_file = os.path.join(out, "cases.txt")
    cdir = os.path.join(out, "cases")
    ids = sorted(os.listdir(cdir)) if os.path.isdir(cdir) else []
    if os.path.exists(order_file):        # this run's cases (an earlier run's may be in cases/ too)
        with open(order_file, encoding="utf-8") as f:
            ids = [x.strip() for x in f if x.strip()]
    for i in ids:
        rp = os.path.join(cdir, i, "result.json")
        if os.path.exists(rp):
            try:
                r = _load(rp)
            except ValueError:
                continue
            if "factors" not in r:
                try:
                    c = _load(os.path.join(cdir, i, "case.json"))
                    r["factors"], r["route"], r["set"] = c["factors"], c["route"], c["set"]
                except (OSError, ValueError, KeyError):
                    continue
            rs.append(r)
    return rs


def _size_key(r: dict[str, Any]) -> tuple[int, ...]:
    f = r["factors"]
    return (int(f["n"]), int(f["series"]), 0 if f["layout"] == "single" else 1, 0 if f["ctx"] == "alone" else 1,
            sum(1 for k, v in f.items() if v != dims.DEFAULT.get(k)))


def _off_defaults(r: dict[str, Any]) -> int:
    """How many settings the drawing has off their defaults (its kind and
    route aside)."""
    return sum(1 for k, v in r["factors"].items() if k != "kind" and v != dims.DEFAULT.get(k))


CHANGED_BANDS = ((0, 0), (1, 3), (4, 6), (7, 12), (13, 99))
SIMPLEST_LISTED = 30     # failures listed by number of settings changed


def by_changed(ran: list[dict[str, Any]]) -> dict[str, Any]:
    """The failures by how many settings the drawing changes from the
    defaults: a failure of one to three is one of a drawing people make
    (seed 24: 3 % of those with one to three failed, 77 % of those with 13
    or more)."""
    bands = []
    for lo, hi in CHANGED_BANDS:
        rs = [r for r in ran if lo <= _off_defaults(r) <= hi]
        if rs:
            failed = sum(1 for r in rs if r["status"] == "fail")
            bands.append({"from": lo, "to": hi, "cases": len(rs), "failed": failed, "fail_rate": round(failed / len(rs), 3)})
    failing = sorted((r for r in ran if r["status"] == "fail"), key=lambda r: (_off_defaults(r), _size_key(r), r["id"]))
    return {"bands": bands, "failures": [
        {"id": r["id"], "changed": _off_defaults(r), "route": r["route"], "kind": r["factors"]["kind"],
         "settings": {k: v for k, v in r["factors"].items() if k != "kind" and v != dims.DEFAULT.get(k)},
         "classes": sorted({d["class"] for d in r.get("diffs", []) if d["severity"] == "error"})} for r in failing]}


def _value(r: dict[str, Any], f: str) -> Any:
    return r["route"] if f == "route" else r["factors"].get(f)


# a graph's row differences that follow from its being read as another
# kind, or from an axis read as another kind (a date axis read as names:
# no row can match, every point is missing and extra - seed 6 bundle,
# 56774b533a70)
CAUSE_CLASSES = ("KIND_MISREAD", "AXIS_KIND")
ROW_CLASSES = ("ROW_MISSING", "ROW_EXTRA", "VALUE_OFF", "SYMBOL")


def counted(diffs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The differences of a case that make its signatures: errors and
    warnings, less the row differences of a graph read as another kind
    (KIND_MISREAD) or with an axis of another kind (AXIS_KIND): its rows
    are wrong because of that; and the extra half of rows moved (missing
    and extra in one family), which their missing half names.  A
    KIND_MISREAD graph's other differences all follow from it."""
    misread = {d["graph"] for d in diffs if d["class"] == "KIND_MISREAD"}
    axis = {d["graph"] for d in diffs if d["class"] == "AXIS_KIND"}

    # (rows moved: the extra half of rows both missing and extra, named
    # by their missing half - compare.moved_axis)
    moved = {(d["graph"], d["group"]) for d in diffs if d["class"] == "ROW_MISSING"
             and str(d.get("step", "")).startswith("rows moved")}

    def follows(d: dict[str, Any]) -> bool:
        g = d.get("graph")
        if g is None or d["class"] in CAUSE_CLASSES:
            return False
        if d["class"] == "ROW_EXTRA" and (g, d["group"]) in moved:
            return True
        return g in misread or (g in axis and d["class"] in ROW_CLASSES)
    return [d for d in diffs if d["severity"] in ("error", "warning") and not follows(d)]


def signatures(rs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Section 9.3, grouped by cause: the failures of one class at one
    pdfgraph2csv step (compare.add_cause: "ROW_EXTRA | rows find_symbols"),
    whatever their kind, or of one class and kind where pdfgraph2csv names
    no step (a crash, a timeout, an old version); then the factor values
    at least three times as common among them as among all the cases they
    are drawn from (all cases for a step, the kind's for a kind)."""
    ran = [r for r in rs if r["status"] in ("pass", "fail")]
    by_kind: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in ran:
        by_kind[r["factors"]["kind"]].append(r)
    # (class, "step ..." or "kind K", severity) -> the failing cases
    failing: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    checks: dict[tuple[str, str, str], Counter] = defaultdict(Counter)
    for r in ran:
        seen = set()
        for d in counted(r.get("diffs", [])):
            k = (d["class"], ("step " + d["step"]) if d.get("step") else "kind " + r["factors"]["kind"],
                 d["severity"])
            if k not in seen:
                seen.add(k)
                failing[k].append(r)
                checks[k].update({re.sub(r"\d+(\.\d+)?", "N", c) for c in d.get("checks") or ()})
    sigs: dict[str, dict[str, Any]] = {}
    for (cls, where, sev), fl in failing.items():
        by_step = where.startswith("step ")
        kind = "" if by_step else where[5:]
        allk = ran if by_step else by_kind[kind]
        base = len(fl) / max(1, len(allk))
        cand = []
        for f in dims.FACTOR_NAMES + ["route"]:
            if f == "kind" and not by_step:
                continue
            vals = Counter(_value(r, f) for r in fl)
            for v, c in vals.items():
                tot = sum(1 for r in allk if _value(r, f) == v)
                rate = c / max(1, tot)
                if c >= 2 and rate >= 3 * base and rate > 0:
                    cand.append((rate / base if base else 0, c, f, v))
        cand.sort(key=lambda t: (-t[0], -t[1], t[2], t[3]))
        # (one value a factor, the most telling: a signature across kinds
        # would otherwise name three routes, and its values - the shrinker's
        # hint - keep only one of them)
        chosen: list[tuple[str, Any]] = []
        for _r, _c, f, v in cand:
            if len(chosen) < 3 and all(f != g for g, _v in chosen):
                chosen.append((f, v))
        key = "{} | {} | {}".format(cls, where[5:], ", ".join("{}={}".format(*fv) for fv in chosen) or "-")
        sigs[key] = {"signature": key, "class": cls, "severity": sev, "values": dict(chosen),
                     "base_rate": round(base, 3), "cases": list(fl)}
        if by_step:
            sigs[key]["step"] = where[5:]
            sigs[key]["kinds"] = dict(Counter(r["factors"]["kind"] for r in fl).most_common())
        else:
            sigs[key]["kind"] = kind
        if checks[(cls, where, sev)]:
            # (pdfgraph2csv's own checks on these graphs, and how often)
            sigs[key]["checks"] = dict(checks[(cls, where, sev)].most_common(5))
        # the cases holding the most of the chosen values first: the clearest examples
        sigs[key]["cases"].sort(key=lambda r: -sum(1 for f, v in chosen if _value(r, f) == v))
    out = []
    for s in sigs.values():
        cs = s.pop("cases")
        if s["values"]:
            best = [r for r in cs if all(_value(r, f) == v for f, v in s["values"].items())]
            cs = sorted(best, key=_size_key) + sorted([r for r in cs if r not in best], key=_size_key)
        else:
            cs = sorted(cs, key=_size_key)
        s["count"] = len(cs)
        s["routes"] = dict(Counter(r["route"] for r in cs).most_common())
        s["examples"] = [r["id"] for r in cs[:3]]
        s["all_cases"] = [r["id"] for r in cs]
        # (the failing case with fewest settings off their defaults: the
        # first to look at when the signature is not shrunk)
        simplest = min(cs, key=lambda r: (_off_defaults(r), _size_key(r)))
        s["simplest_case"], s["changed"] = simplest["id"], _off_defaults(simplest)
        ex = [d for d in cs[0].get("diffs", []) if d["class"] == s["class"]
              and ("step" not in s or d.get("step") == s["step"])]
        s["example_diffs"] = ex[:3]
        if s["class"] == "VALUE_OFF":
            exc = [d.get("excess") for r in cs for d in r.get("diffs", [])
                   if d["class"] == "VALUE_OFF" and d.get("excess") is not None]
            if exc:
                s["median_excess"] = statistics.median(exc)
        s["scenarios"] = sorted({r.get("scenario", "") for r in cs if r.get("scenario")})
        out.append(s)
    # (errors before warnings; those met in the plainest drawings first)
    out.sort(key=lambda s: (0 if s["severity"] == "error" else 1, s["changed"], -s["count"], s["signature"]))
    return out


# ROUTE_OUTLIER (a route failing a setting that the other routes pass:
# a fault of the drawing tool or one of its habits, not of the chart):
# (seed 5, 5,142 cases, a third failing: a route meets a setting in a
# median 8 cases, so the test is relative - 9 outliers, pgfplots box plots
# first, 7 of 8 failing on both LaTeX engines against 44% elsewhere)
ROUTE_MIN_CASES = 3          # cases of the route with the setting
ROUTE_FAIL_MORE = 0.3        # its failure rate there over its own overall rate by this
ROUTE_FAIL_OTHERS = 0.4      # and over the other routes' rate on the setting by this
ROUTE_OTHERS_MIN = 10        # the other routes' cases with the setting, at least


def route_outliers(rs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Section 9.3's route outliers: (route, factor value) where the route
    fails much more often than it does overall and than the other routes do
    with the value; the most failures first."""
    ran = [r for r in rs if r["status"] in ("pass", "fail")]
    overall: dict[str, list[int]] = defaultdict(lambda: [0, 0])     # route -> [cases, failed]
    cell: dict[tuple[str, Any, str], list[int]] = defaultdict(lambda: [0, 0])
    for r in ran:
        bad = int(r["status"] == "fail")
        overall[r["route"]][0] += 1
        overall[r["route"]][1] += bad
        for f in dims.FACTOR_NAMES:
            c = cell[(f, r["factors"][f], r["route"])]
            c[0] += 1
            c[1] += bad
    tot: dict[tuple[str, Any], list[int]] = defaultdict(lambda: [0, 0])
    for (f, v, _route), (n, bad) in cell.items():
        tot[(f, v)][0] += n
        tot[(f, v)][1] += bad
    out = []
    for (f, v, route), (n, bad) in cell.items():
        if n < ROUTE_MIN_CASES or not bad:
            continue
        on, ob = tot[(f, v)][0] - n, tot[(f, v)][1] - bad
        if on < ROUTE_OTHERS_MIN or bad / n - ob / on < ROUTE_FAIL_OTHERS:
            continue
        own = overall[route][1] / max(1, overall[route][0])
        if bad / n - own < ROUTE_FAIL_MORE:
            continue
        out.append({"route": route, "factor": f, "value": v, "cases": n, "failed": bad,
                    "route_fail_rate": round(own, 3), "others_fail_rate": round(ob / on, 3)})
    out.sort(key=lambda o: (-o["failed"], o["route"], o["factor"], str(o["value"])))
    return out


def onefactor_rates(ran: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The pass rate of each setting's value tried alone (the cases of
    --set onefactor, each one setting off its default): worst first, with
    the routes it fails on.  A route's all-defaults case is listed as
    "defaults"."""
    one = [r for r in ran if r.get("set") == "onefactor"]
    cells: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for r in one:
        off = [(f, r["factors"][f]) for f in dims.FACTOR_NAMES
               if f != "kind" and r["factors"][f] != dims.DEFAULT[f]]
        if not off and r["factors"]["kind"] != dims.DEFAULT["kind"]:
            off = [("kind", r["factors"]["kind"])]
        for f, v in off or [("defaults", r["route"])]:
            cells[(f, v)].append(r)
    out = []
    for (f, v), rs in cells.items():
        passed = sum(1 for r in rs if r["status"] == "pass")
        out.append({"factor": f, "value": v, "cases": len(rs), "pass_rate": round(passed / len(rs), 3),
                    "failing_routes": sorted({r["route"] for r in rs if r["status"] != "pass"})})
    out.sort(key=lambda o: (o["pass_rate"], -o["cases"], o["factor"], str(o["value"])))
    return out


def self_checks(rs: list[dict[str, Any]]) -> dict[str, Any]:
    """How well pdfgraph2csv's own checks (the `checks:` of its graphs)
    foretell a failure: the failing cases none fired on (SELF_CHECK_MISSED),
    and for each check (numbers written N) the cases it fired on and how
    many of them pass anyway (SELF_CHECK_FALSE) - so that its threshold
    can be set from data."""
    ran = [r for r in rs if r["status"] in ("pass", "fail") and "self_checks" in r]
    failing = [r for r in ran if r["status"] == "fail"]
    missed = sum(1 for r in failing if not r["self_checks"])
    per: dict[str, list[int]] = defaultdict(lambda: [0, 0])      # check -> [cases, passed]
    for r in ran:
        for c in {re.sub(r"\d+(\.\d+)?", "N", c) for c in r["self_checks"]}:
            per[c][0] += 1
            per[c][1] += r["status"] == "pass"
    counts = sorted(per.items(), key=lambda kv: (-kv[1][0], kv[0]))
    rows: list[dict[str, Any]] = [{"check": c, "cases": n, "passed": p, "false_rate": round(p / n, 3)}
                                  for c, (n, p) in counts]
    return {"cases": len(ran), "failing": len(failing), "missed": missed,
            "missed_rate": round(missed / len(failing), 3) if failing else 0.0, "checks": rows}


def limits_used(rs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The known limits the comparer relied on (EXPECTED_LIMIT, by its
    `limit` id): in how many cases, and how many rows or names."""
    per: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for r in rs:
        seen = set()
        for d in r.get("diffs", []):
            if d["class"] == "EXPECTED_LIMIT":
                lim = d.get("limit") or "?"
                per[lim][1] += int(d.get("count") or 0)
                if lim not in seen:
                    seen.add(lim)
                    per[lim][0] += 1
    return [{"limit": k, "cases": v[0], "count": v[1]} for k, v in sorted(per.items(), key=lambda kv: -kv[1][0])]


def coverage(rs: list[dict[str, Any]], routes_here: list[str]) -> list[list[Any]]:
    cnt: dict[tuple[str, str, str], Counter] = defaultdict(Counter)
    for r in rs:
        st = r["status"]
        st = {"pass": "passed", "fail": "failed"}.get(st, "unsupported" if st == "unsupported" else "not_drawn")
        for f in dims.FACTOR_NAMES:
            cnt[(f, r["factors"][f], r["route"])][st] += 1
            cnt[(f, r["factors"][f], r["route"])]["run"] += 1
    rows = []
    for f in dims.FACTOR_NAMES:
        for v in dims.VALUES[f]:
            for route in routes_here:
                c = cnt.get((f, v, route), Counter())
                if f == "kind" and v not in dims.ROUTES[route][4] and not c:
                    continue
                rows.append([f, v, route, c["run"], c["passed"], c["failed"], c["unsupported"], c["not_drawn"]])
    return rows


def _rel(text: str, out: str) -> str:
    out_abs = os.path.abspath(out)
    text = text.replace(out_abs, "OUT")
    home = os.path.expanduser("~")
    if home and home != "/":
        text = text.replace(home, "~")
    return text


def _p2c_debug(args: Any, d: str) -> str | None:
    pdf = os.path.join(d, "case.pdf")
    if not os.path.exists(pdf) or not getattr(args, "pdfgraph2csv", ""):
        return None
    import stress  # the runner's command line
    cmd = stress.p2c_cmd(args.pdfgraph2csv) + [pdf, "--debug", "-o", os.devnull]
    try:
        r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=args.p2c_timeout, check=False)
    except (subprocess.SubprocessError, OSError):
        return None
    lines = r.stdout.decode("utf-8", "replace").splitlines()
    return "\n".join(lines[:DEBUG_LINES]) + ("\n... (%d lines more)\n" % (len(lines) - DEBUG_LINES)
                                              if len(lines) > DEBUG_LINES else "\n")


def bundle(out: str, args: Any, sigs: list[dict[str, Any]], texts: dict[str, str]) -> tuple[str, int, list[str]]:
    """Section 9.4: the tar.gz to send."""
    host = "machine"
    env_path = os.path.join(out, "env.json")
    if os.path.exists(env_path):
        try:
            host = re.sub(r"[^A-Za-z0-9._-]", "_", _load(env_path).get("machine_id", "machine").split("/")[-1])
        except ValueError:
            pass
    name = "pdf-stress-{}-{}.tar.gz".format(time.strftime("%Y-%m-%d"), host)
    bdir = os.path.join(out, "bundle")
    os.makedirs(bdir, exist_ok=True)
    path = os.path.join(bdir, name)
    limit = float(getattr(args, "bundle_max", 25)) * 1024 * 1024
    left_out = 0
    large: list[str] = []
    buf_total = 0
    members: list[tuple[str, bytes]] = []
    for k, v in texts.items():
        members.append((k, v.encode("utf-8")))
    for fn in ("env.json", "coverage.tsv", "results.tsv", "findings.jsonl"):
        p = os.path.join(out, fn)
        if os.path.exists(p):
            with open(p, "rb") as f:
                members.append((fn, _rel(f.read().decode("utf-8", "replace"), out).encode("utf-8")))
    buf_total = sum(len(b) for _n, b in members)
    large_ok = bool(getattr(args, "bundle_pdfs_large", False))

    def case_files(cid: str, where: str = "cases", with_pdf: bool = True) -> list[tuple[str, bytes]]:
        d = os.path.join(out, where, cid)
        part: list[tuple[str, bytes]] = []
        for fn in ("case.json", "diff.json", "result.json", "case.p2c.json", "p2c.stderr", "case.meta.csv",
                   "case.why", "render.log"):
            p = os.path.join(d, fn)
            if os.path.exists(p):
                with open(p, "rb") as f:
                    part.append((f"{where}/{cid}/{fn}", _rel(f.read().decode("utf-8", "replace"), out).encode()))
        cdir = os.path.join(d, "csv")         # (the CSV files of a case whose CSV is checked)
        if os.path.isdir(cdir):
            for fn in sorted(os.listdir(cdir))[:20]:
                with open(os.path.join(cdir, fn), "rb") as f:
                    part.append((f"{where}/{cid}/csv/{fn}", f.read()))
        # (the readings of the invariance checks, and the post-processed
        # PDFs whose reading differed: seed 13's PP_CHANGED could not be
        # told from the bundle)
        for fn in sorted(os.listdir(d)):
            p = os.path.join(d, fn)
            if fn.startswith(("case.inv-", "p2c.inv-")) and not fn.endswith(".pdf"):
                with open(p, "rb") as f:
                    part.append((f"{where}/{cid}/{fn}", _rel(f.read().decode("utf-8", "replace"), out).encode()))
            elif fn.startswith("inv-") and fn.endswith(".pdf") and (os.path.getsize(p) <= LARGE_PDF or large_ok):
                with open(p, "rb") as f:
                    part.append((f"{where}/{cid}/{fn}", f.read()))
        pdf = os.path.join(d, "case.pdf")
        if os.path.exists(pdf) and (with_pdf or os.path.getsize(pdf) <= LARGE_PDF):
            sz = os.path.getsize(pdf)
            if sz > LARGE_PDF and not large_ok:
                large.append(f"{cid} ({sz / 1048576:.1f} MB)")
            else:
                with open(pdf, "rb") as f:
                    part.append((f"{where}/{cid}/case.pdf", f.read()))
            dbg = _p2c_debug(args, d)
            if dbg:
                part.append((f"cases/{cid}/p2c.debug.txt", _rel(dbg, out).encode("utf-8")))
        return part

    # each signature's smallest (or shrunk) case; then, for the largest
    # error signatures, more examples, to tell what their cases share
    wanted: list[str] = []
    for s in sigs:
        if s["severity"] != "error" and s["count"] < 2:
            continue
        wanted.append(s.get("minimal_case") or s["examples"][0])
        if s["severity"] == "error" and s.get("simplest_case"):
            wanted.append(s["simplest_case"])
    errs = sorted((s for s in sigs if s["severity"] == "error"), key=lambda s: -s["count"])
    for s in errs[:BUNDLE_MORE_SIGNATURES]:
        wanted += [c for c in s["examples"][1:1 + BUNDLE_MORE_EXAMPLES]]
    done: set[str] = set()
    done_extra: set[tuple[str, str]] = set()
    for cid in wanted:
        # (a passed case, the example of a warning, keeps only its
        # result.json: nothing to send - seed 6 bundle)
        if cid in done or not os.path.exists(os.path.join(out, "cases", cid, "case.json")):
            continue
        done.add(cid)
        part = case_files(cid)
        sz = sum(len(b) for _n, b in part)
        if buf_total + sz > limit:
            left_out += 1
            continue
        buf_total += sz
        members += part
    # the variants (--variants), with the PDFs of those that pass, and the
    # smaller redraws of cases whose PDFs were too large
    extra: list[tuple[str, str, bool]] = []
    for s in errs:
        for v in s.get("variants") or []:
            extra.append(("variants", v["id"], v["status"] == "pass" or not v["same"]))
        for m in (s.get("smaller") or {}).values():
            extra.append(("smaller", m["id"], True))
    for where, cid, with_pdf in extra:
        if (where, cid) in done_extra or not os.path.exists(os.path.join(out, where, cid, "case.json")):
            continue
        done_extra.add((where, cid))
        part = case_files(cid, where, with_pdf)
        sz = sum(len(b) for _n, b in part)
        if buf_total + sz > limit:
            left_out += 1
            continue
        buf_total += sz
        members += part
    readme = texts.get("README.txt", "")
    if large:
        readme += "\nPDFs over 0.5 MB left out (--bundle-pdfs-large to include):\n  " + "\n  ".join(large) + "\n"
    if left_out:
        readme += "\n%d cases left out to keep under --bundle-max\n" % left_out
    members = [(n, readme.encode("utf-8") if n == "README.txt" else b) for n, b in members]
    with tarfile.open(path, "w:gz") as tf:
        for n, b in members:
            ti = tarfile.TarInfo("pdf-stress/" + n)
            ti.size = len(b)
            ti.mtime = int(time.time())
            tf.addfile(ti, io.BytesIO(b))
    return path, left_out, large


SHRINK_KEYS = ("minimal_case", "minimal_factors", "shrink_steps", "shrink_s")
# (what --variants and the smaller redraws add to a signature's record)
VARIANT_KEYS = ("variants_of", "variants", "needed", "moved", "not_needed", "route_swap", "smaller")


def keep_shrink(sig: dict[str, Any], old: dict[str, Any]) -> None:
    """The shrinker's results of a signature's earlier record kept in its
    new one: its smallest case, the factors that case keeps from the
    defaults, and the steps and seconds taken, also when no smaller case
    was found.  (Before 2026-12-16 the factors and times were dropped when
    the report was made again after shrinking, and were only in the shrink
    log - lost for seed 10.)"""
    if "shrink_steps" in old or old.get("minimal_case"):
        for k in SHRINK_KEYS:
            if k in old:
                sig[k] = old[k]
    for k in VARIANT_KEYS:
        if k in old:
            sig[k] = old[k]


def build(out: str, args: Any) -> dict[str, Any]:
    rs = results(out)
    routes_json = os.path.join(out, "_build", "routes.json")
    here = dims.available_routes(_load(routes_json)) if os.path.exists(routes_json) else sorted({r["route"] for r in rs})
    # results.tsv
    with open(os.path.join(out, "results.tsv"), "w", encoding="utf-8") as f:
        f.write("\t".join(["id", "set", "route"] + dims.FACTOR_NAMES +
                          ["changed", "status", "errors", "warnings", "classes", "render_s", "p2c_s", "memory_mb", "reason"]) + "\n")
        f.writelines("\t".join(str(x) for x in [r["id"], r.get("set", ""), r["route"]] +
                              [r["factors"][k] for k in dims.FACTOR_NAMES] +
                              [_off_defaults(r), r["status"], r.get("errors", ""), r.get("warnings", ""), ",".join(r.get("classes", [])),
                               r.get("render_s", ""), r.get("p2c_s", ""), r.get("memory_mb", "") or "",
                               (r.get("reason") or "").replace("\t", " ")[:200]]) + "\n" for r in rs)
    cov = coverage(rs, here)
    with open(os.path.join(out, "coverage.tsv"), "w", encoding="utf-8") as f:
        f.write("factor\tvalue\troute\trun\tpassed\tfailed\tunsupported\tnot_drawn\n")
        f.writelines("\t".join(str(x) for x in row) + "\n" for row in cov)
    sigs = signatures(rs)
    old: dict[str, dict[str, Any]] = {}
    fpath = os.path.join(out, "findings.jsonl")
    if os.path.exists(fpath):
        with open(fpath, encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    o = json.loads(line)
                    old[o["signature"]] = o
    with open(fpath, "w", encoding="utf-8") as f:
        for s in sigs:
            o = old.get(s["signature"], {})
            keep_shrink(s, o)
            # (every case of the signature: a large one may hold several
            # causes, told apart from results.tsv - seed 6 triage)
            rec = {k: v for k, v in s.items() if k != "all_cases"}
            rec["cases"] = s["all_cases"]
            f.write(json.dumps(rec, sort_keys=True, ensure_ascii=False) + "\n")
    # report
    st = Counter(r["status"] for r in rs)
    ran = [r for r in rs if r["status"] in ("pass", "fail")]
    lines = ["pdf-stress report ({})".format(time.strftime("%Y-%m-%d %H:%M")), ""]
    lines.append("cases: %d; drawn and read: %d; passed %d, failed %d; unsupported %d; not drawn %d%s"
                 % (len(rs), len(ran), st["pass"], st["fail"], st["unsupported"],
                    st["render_failed"] + st["render_timeout"],
                    "; truth suspect %d" % st["truth_suspect"] if st["truth_suspect"] else ""))
    errors = sum(1 for s in sigs if s["severity"] == "error")
    lines.append("signatures: %d errors, %d warnings" % (errors, len(sigs) - errors))
    lines.append("")
    changed = by_changed(ran)
    if changed["bands"]:
        lines.append("failures by settings changed from the defaults:")
        for b in changed["bands"]:
            span = f"{b['from']}" if b["from"] == b["to"] else f"{b['from']} or more" if b["to"] == CHANGED_BANDS[-1][1] else f"{b['from']}-{b['to']}"
            lines.append("  %-11s %5d of %5d failed, %5.1f%%" % (span, b["failed"], b["cases"], 100 * b["fail_rate"]))
        lines += [("  %s  %d  %s %s: %s  [%s]" % (f["id"], f["changed"], f["route"], f["kind"], ";".join(f"{k}={v}" for k, v in f["settings"].items()) or "-",
                                                 ",".join(f["classes"]))) for f in changed["failures"][:SIMPLEST_LISTED]]
        if len(changed["failures"]) > SIMPLEST_LISTED:
            lines.append("  ... %d more (results.tsv, column changed)" % (len(changed["failures"]) - SIMPLEST_LISTED))
        lines.append("")
    lines.append("pass rate by factor value (worst first; values with 3 cases or more):")
    rates = []
    for fac in dims.FACTOR_NAMES + ["route"]:
        vals = Counter((r["factors"][fac] if fac != "route" else r["route"]) for r in ran)
        for v, n in vals.items():
            if n < 3:
                continue
            p = sum(1 for r in ran if (r["factors"][fac] if fac != "route" else r["route"]) == v
                    and r["status"] == "pass")
            rates.append((p / n, n, fac, v))
    rates.sort()
    for rate, n, fac, v in rates[:40]:
        lines.append("  %5.1f%%  %4d  %s=%s" % (100 * rate, n, fac, v))
    one = onefactor_rates(ran)
    if one:
        lines.append("")
        lines.append("one setting at a time (--set onefactor; every other setting at its default; worst first):")
        for o in one[:40]:
            lines.append("  %5.1f%%  %3d  %s=%s%s" % (100 * o["pass_rate"], o["cases"], o["factor"], o["value"],
                                                    ("  failing on " + ", ".join(o["failing_routes"][:4])) if o["failing_routes"] else ""))
    lines.append("")
    lines.append("top signatures:")
    for s in sigs[:30]:
        ex = s["examples"][0]
        lines.append("  [%s] %d  %s  (from %d changed)" % (s["severity"], s["count"], s["signature"], s["changed"]))
        lines.append("        routes: {}".format(", ".join("%s %d" % kv for kv in list(s["routes"].items())[:4])))
        if s.get("kinds"):
            lines.append("        kinds: {}".format(", ".join("%s %d" % kv for kv in list(s["kinds"].items())[:6])))
        if s.get("checks"):
            lines.append("        pdfgraph2csv checks: {}".format(", ".join("%s %d" % kv for kv in s["checks"].items())))
        lines.append("        example {}{}{}".format(
            ex, (", simplest {}".format(s["simplest_case"])) if s.get("simplest_case", ex) != ex else "",
            (", minimal {}".format(s["minimal_case"])) if s.get("minimal_case") else ""))
        if s.get("variants"):
            sw = s.get("route_swap")
            lines.append("        variants of {}: needs {}; moved by {}; not {}{}".format(
                s.get("variants_of"), ", ".join(s.get("needed") or []) or "-", ", ".join(s.get("moved") or []) or "-",
                ", ".join(s.get("not_needed") or []) or "-",
                "; on {}: {}".format(sw["route"], "fails the same" if sw["same"] else sw["status"]) if sw else ""))
        if "shrink_steps" in s:
            keeps = ", ".join(f"{k}={v}" for k, v in sorted((s.get("minimal_factors") or {}).items()))
            lines.append("        shrunk in {} steps, {:.0f} s: {}".format(
                s["shrink_steps"], s.get("shrink_s", 0),
                ("keeps " + keeps if keeps else "all defaults") if s.get("minimal_factors") is not None
                else "no smaller case"))
        for d in s["example_diffs"][:1]:
            lines.append("        {}".format(_rel(json.dumps({k: d[k] for k in ("graph", "group", "expected", "got", "note")
                                                        if k in d}, ensure_ascii=False)[:200], out)))
    sc = self_checks(rs)
    if sc["cases"]:
        lines.append("")
        lines.append("pdfgraph2csv's self-checks: %d of %d failing cases had none (SELF_CHECK_MISSED, %.0f%%)"
                     % (sc["missed"], sc["failing"], 100 * sc["missed_rate"]))
        for o in sc["checks"][:15]:
            lines.append("  %5d cases, %3.0f%% passing anyway (SELF_CHECK_FALSE)  %s"
                         % (o["cases"], 100 * o["false_rate"], o["check"]))
    lu = limits_used(rs)
    if lu:
        lines.append("")
        lines.append("known limits relied on (EXPECTED_LIMIT):")
        for o in lu:
            lines.append("  %-24s %4d cases, %5d rows or names" % (o["limit"], o["cases"], o["count"]))
    outliers = route_outliers(rs)
    if outliers:
        lines.append("")
        lines.append("route outliers (a route failing a setting far more than it fails overall and than other routes do):")
        for o in outliers[:20]:
            lines.append("  %-26s %s=%s: %d of %d failed (the route fails %.0f%% overall; other routes %.0f%% with it)"
                         % (o["route"], o["factor"], o["value"], o["failed"], o["cases"],
                            100 * o["route_fail_rate"], 100 * o["others_fail_rate"]))
    crashed = Counter(r["route"] for r in ran if any(d["class"] in ("CRASH", "TIMEOUT", "MEMORY")
                                                    for d in r.get("diffs", [])))
    if crashed:
        lines.append("")
        lines.append("routes whose PDFs crashed pdfgraph2csv or timed out:")
        for k, v in crashed.most_common():
            lines.append("  %-28s %d" % (k, v))
    nd = [r for r in rs if r["status"] in ("render_failed", "render_timeout")]
    if nd:
        lines.append("")
        lines.append("not drawn (renderer failures, not findings):")
        for (route, reason), c in Counter((r["route"], (r.get("reason") or "")[:90]) for r in nd).most_common(15):
            lines.append("  %-26s %3d  %s" % (route, c, reason))
    base = getattr(args, "baseline", None)
    if base and os.path.isdir(base):
        prev = {r["id"]: r["status"] for r in results(base)}
        newf = [r["id"] for r in ran if r["status"] == "fail" and prev.get(r["id"]) == "pass"]
        fixed = [r["id"] for r in ran if r["status"] == "pass" and prev.get(r["id"]) == "fail"]
        lines.append("")
        lines.append("against %s: %d new failures, %d fixed" % (base, len(newf), len(fixed)))
        for i in newf[:20]:
            lines.append(f"  new failure {i}")
        for i in fixed[:20]:
            lines.append(f"  fixed {i}")
    untested = [(f, v) for f in dims.FACTOR_NAMES for v in dims.VALUES[f]
                if not any(r["factors"][f] == v for r in ran)]
    if untested:
        lines.append("")
        lines.append("values not tested here (coverage.tsv has the detail): {}".format(", ".join("{}={}".format(*fv) for fv in untested)))
    text = "\n".join(lines) + "\n"
    with open(os.path.join(out, "report.txt"), "w", encoding="utf-8") as f:
        f.write(text)
    rep = {"totals": dict(st), "signatures": [{k: v for k, v in s.items() if k != "all_cases"} for s in sigs],
           "pass_rates": [{"factor": f, "value": v, "cases": n, "pass_rate": round(rate, 4)} for rate, n, f, v in rates],
           "by_changed": changed, "untested": ["{}={}".format(*fv) for fv in untested], "route_outliers": outliers,
           "self_checks": sc, "known_limits_used": lu, "onefactor": onefactor_rates(ran)}
    with open(os.path.join(out, "report.json"), "w", encoding="utf-8") as f:
        json.dump(rep, f, indent=1, sort_keys=True, ensure_ascii=False)
    cmdline = os.environ.get("PDF_STRESS_CMDLINE", "pdf-stress.sh")
    readme = ("pdf-stress bundle\n\nmade by: {}\npython {} on {}\n\n"
              "Files: env.json, report.txt, report.json, findings.jsonl (one line a signature),\n"
              "coverage.tsv, results.tsv, and under cases/ the smallest (or shrunk) case of each\n"
              "signature, and two more examples of each of the ten largest: case.json (factors,\n"
              "data, truth), case.pdf, case.p2c.json (pdfgraph2csv --json --internal), case.why\n"
              "(PDFPOINTS_WHY), p2c.stderr, diff.json, result.json, render.log, p2c.debug.txt.\n\n"
              "Reproduce one case:\n  pdf-stress.sh --only-case ID --seed {}\n"
              "or, a shrunk case too, from its files here:\n  pdf-stress.sh --only-case cases/ID\n"
              "variants/ID: one-setting variants of a signature's case (--variants; findings.jsonl\n"
              "  names them: needed, moved, not_needed); smaller/ID: a large example drawn\n"
              "  with fewer points (--smaller); cases/ID/case.inv-*: the readings of its\n"
              "  invariance checks, inv-*.pdf the post-processed PDFs whose reading differed;\n"
              "  compare them again with this pdf-stress: pdf-stress.sh --recompare THIS.tar.gz\n".format(_rel(cmdline, out), platform.python_version(), sys.platform, getattr(args, "seed", 1)))
    bpath, _left_out, large = bundle(out, args, sigs, {"README.txt": readme, "report.txt": _rel(text, out),
                                                       "report.json": _rel(json.dumps(rep, indent=1, sort_keys=True,
                                                                                      ensure_ascii=False), out)})
    head = text.split("\nfailures by settings")[0].split("\npass rate")[0]
    head += "\nreport: {}\nbundle: {} ({:.1f} MB){}\n".format(os.path.join(out, "report.txt"), bpath,
                                                          os.path.getsize(bpath) / 1048576,
                                                          "; PDFs over 0.5 MB listed in its README" if large else "")
    return {"text_head": head, "errors": errors, "bundle": bpath}
