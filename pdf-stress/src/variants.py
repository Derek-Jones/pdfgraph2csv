"""variants.py: cases drawn beside a failure signature's example, to tell
from them alone which settings it needs (--variants N), and smaller
redraws of examples whose PDFs are too large for the bundle.

One-setting variants: the signature's smallest case (its shrunk case, or
the failing case with the fewest settings off their defaults, or its
first example) drawn again with each setting that is off its default put
back alone, the data size put back to its default, and the route swapped
for matplotlib/pdf (a route that can be drawn almost anywhere).  A variant
that still fails with the signature's class at its step keeps the cause; one
that passes, or fails otherwise, has lost it: that setting is needed.  The
bundle holds every variant's result and the PDFs of those that pass, so
that the cause can be found on a machine without the drawing tools (the
analysis of seeds 2 to 14 rebuilt such cases from results.tsv by hand, and
could draw only the matplotlib, seaborn, pgfplots, reportlab and SVG
routes).
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import shutil
from typing import Any

import cases
import dims

SWAP_ROUTE = "matplotlib/pdf"
SMALLER_N = ("200", "25")      # a large example drawn again with this many points (the first smaller than its own)


def _load(path: str) -> Any:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def base_case(out: str, fd: dict[str, Any]) -> dict[str, Any] | None:
    """The case a signature's variants are made from: its shrunk case,
    else its simplest failing case, else its first example."""
    for cid in (fd.get("minimal_case"), fd.get("simplest_case"), (fd.get("examples") or [None])[0]):
        if cid and os.path.exists(os.path.join(out, "cases", cid, "case.json")):
            return _load(os.path.join(out, "cases", cid, "case.json"))
    return None


def variant_assignments(case: dict[str, Any], routes: list[str]) -> list[tuple[str, dict[str, str]]]:
    """(what changed, the assignment) for each one-setting variant of a
    case: each setting off its default put back alone, the data size put
    back, the route swapped for matplotlib/pdf - those that can be drawn."""
    a = dict(case["factors"], route=case["route"])
    out: list[tuple[str, dict[str, str]]] = []
    for f in dims.FACTOR_NAMES:
        if f == "kind" or a[f] == dims.DEFAULT[f]:
            continue
        b = dict(a, **{f: dims.DEFAULT[f]})
        if dims.conflict(b) is None:
            out.append((f"{f}={a[f]} reset", b))
    if a["route"] != SWAP_ROUTE and SWAP_ROUTE in routes:
        b = dict(a, route=SWAP_ROUTE)
        if dims.conflict(b) is None:
            out.append((f"route {a['route']} -> {SWAP_ROUTE}", b))
    return out


def _same_cause(res: dict[str, Any], fd: dict[str, Any]) -> bool:
    step = fd.get("step") or ""
    return any(x["class"] == fd["class"] and x["severity"] == "error" and (not step or x.get("step") == step)
               for x in res.get("diffs", []))


def _draw(args: argparse.Namespace, case: dict[str, Any], where: str) -> dict[str, Any]:
    import stress
    d = os.path.join(args.out, where, case["id"])
    rp = os.path.join(d, "result.json")
    if os.path.exists(rp):
        return _load(rp)                    # (drawn already: by another signature, or --resume)
    os.makedirs(d, exist_ok=True)
    stress.jdump(case, os.path.join(d, "case.json"))
    return stress.run_case(args, d)


def _args_for(args: argparse.Namespace, cls: str) -> argparse.Namespace:
    """The run's options for drawing variants: every file kept (the bundle
    takes the PDFs of those that pass), and the sampled checks run on
    every case when the signature is one of theirs."""
    a = argparse.Namespace(**vars(args))
    a.keep = "all"
    if cls in ("PP_CHANGED", "JOBS_CHANGED"):
        a.invariance_every = 1
    elif cls.startswith(("CSV_", "COLUMN_")):
        a.csv_every = 1
    return a


def cmd_variants(args: argparse.Namespace, routes: list[str]) -> int:
    """--variants N: the one-setting variants of the N largest error
    signatures, drawn `--jobs` at a time; each signature records them
    (`variants`), the settings its failure needs (`needed`: put back, the
    case passed), those that move it (`moved`: put back, it fails
    otherwise) and those it does not need (`not_needed`)."""
    fpath = os.path.join(args.out, "findings.jsonl")
    if not os.path.exists(fpath):
        return 0
    with open(fpath, encoding="utf-8") as f:
        findings = [json.loads(x) for x in f if x.strip()]
    errs = sorted((fd for fd in findings if fd.get("severity") == "error" and "variants" not in fd),
                  key=lambda fd: -fd.get("count", 0))[: args.variants]
    jobs: list[tuple[dict[str, Any], str, dict[str, Any], argparse.Namespace]] = []
    for fd in errs:
        base = base_case(args.out, fd)
        if base is None:
            continue
        fd["variants_of"] = base["id"]
        fd["variants"] = []
        va = _args_for(args, fd["class"])
        for what, b in variant_assignments(base, routes):
            c = cases.build(b, base["seed"], "variant", args.tol_frac)
            jobs.append((fd, what, c, va))
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.jobs)) as ex:
        futs = {ex.submit(_draw, va, c, "variants"): (fd, what, c) for fd, what, c, va in jobs}
        for fu in concurrent.futures.as_completed(futs):
            fd, what, c = futs[fu]
            try:
                res = fu.result()
            except Exception as e:  # noqa: BLE001 - one variant's failure is recorded, the rest go on
                res = {"status": "render_failed", "reason": repr(e)}
            st = res.get("status", "?")
            drawn = st in ("pass", "fail")
            fd["variants"].append({"change": what, "id": c["id"], "status": st,
                                   "same": drawn and _same_cause(res, fd),
                                   "classes": res.get("classes", []) if drawn else [res.get("reason", "")[:80]]})
    for fd in errs:
        vs = fd.get("variants") or []
        vs.sort(key=lambda v: v["change"])
        fd["needed"] = [v["change"].split(" reset")[0] for v in vs
                        if v["change"].endswith(" reset") and v["status"] == "pass"]
        # (put back, the case fails otherwise: the setting moves the
        # failure, or the data drawn changed with it)
        fd["moved"] = [v["change"].split(" reset")[0] for v in vs
                       if v["change"].endswith(" reset") and v["status"] == "fail" and not v["same"]]
        fd["not_needed"] = [v["change"].split(" reset")[0] for v in vs
                            if v["change"].endswith(" reset") and v["same"]]
        swap = [v for v in vs if v["change"].startswith("route ")]
        if swap:
            fd["route_swap"] = {"route": SWAP_ROUTE, "status": swap[0]["status"], "same": swap[0]["same"]}
        print("variants {}: needs {}; moved by {}; not {}{}".format(
            fd["signature"], ", ".join(fd["needed"]) or "-", ", ".join(fd["moved"]) or "-", ", ".join(fd["not_needed"]) or "-",
            "; on {}: {}".format(SWAP_ROUTE, "fails the same" if swap[0]["same"] else swap[0]["status"]) if swap else ""),
            flush=True)
    with open(fpath, "w", encoding="utf-8") as f:
        for fd in findings:
            f.write(json.dumps(fd, sort_keys=True, ensure_ascii=False) + "\n")
    return 0


def smaller_redraws(args: argparse.Namespace, large: list[str]) -> int:
    """Each case `large` names (its PDF over the bundle's 0.5 MB) drawn
    again with fewer points (200, else 25), every other setting kept: a
    PDF the bundle can carry, and whether the failure stays at that size.
    The findings record it (`smaller`: {case: {id, n, status}})."""
    fpath = os.path.join(args.out, "findings.jsonl")
    if not large or not os.path.exists(fpath):
        return 0
    with open(fpath, encoding="utf-8") as f:
        findings = [json.loads(x) for x in f if x.strip()]
    made: dict[str, dict[str, Any]] = {}
    a = argparse.Namespace(**vars(args))
    a.keep = "all"
    for cid in large:
        cp = os.path.join(args.out, "cases", cid, "case.json")
        if not os.path.exists(cp):
            continue
        case = _load(cp)
        n = case["factors"]["n"]
        to = next((m for m in SMALLER_N if int(m) < int(n)), None)
        if to is None:
            continue
        b = dict(case["factors"], route=case["route"], n=to)
        c = cases.build(b, case["seed"], "smaller", args.tol_frac)
        try:
            res = _draw(a, c, "smaller")
        except Exception as e:  # noqa: BLE001 - recorded, the rest go on
            res = {"status": "render_failed", "reason": repr(e)}
        made[cid] = {"id": c["id"], "n": to, "status": res.get("status"), "classes": res.get("classes", [])}
        print(f"smaller {cid}: n={n} -> {to}: {c['id']} {res.get('status')} {','.join(res.get('classes', []))}", flush=True)
    for fd in findings:
        mine = {cid: m for cid, m in made.items() if cid in (fd.get("cases") or [])}
        if mine:
            fd["smaller"] = mine
    with open(fpath, "w", encoding="utf-8") as f:
        for fd in findings:
            f.write(json.dumps(fd, sort_keys=True, ensure_ascii=False) + "\n")
    return 0


def remove_unwanted(out: str) -> None:
    """(the variants and smaller redraws of an earlier run, before a new
    one: --resume keeps them)"""
    for where in ("variants", "smaller"):
        shutil.rmtree(os.path.join(out, where), ignore_errors=True)
