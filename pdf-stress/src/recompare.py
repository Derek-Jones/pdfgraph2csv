"""recompare.py: --recompare DIR - the current comparer run again on the
readings a bundle (or an OUT) already holds, nothing drawn or read again.

A comparer fault looks like a reading fault: seed 14's bundle held three
(no output on both sides of an invariance check, a column of one value
judged with no tolerance, a name come back numbered after a redrawing).
With this, a fix to the comparer is checked against a whole bundle in
seconds, on a machine without the drawing tools.

For each case directory under DIR (or DIR/cases, DIR/pdf-stress/cases; a
.tar.gz is unpacked first) holding case.json: its truth compared with
case.p2c.json, p2c.stderr and case.why as the run compares them, its meta
file and graph numbers checked, and the invariance readings kept beside
it (case.inv-NAME.p2c.json, case.inv-j1/-j2.p2c.json) compared again.
Differences the stored files cannot give again (the CSV files' classes,
or invariance checks whose readings were not kept) are carried over.
Writes DIR/recompare.tsv: each case's status and error classes before and
after; prints the cases whose result changed.
"""
from __future__ import annotations

import json
import os
import shutil
import tarfile
import tempfile
from typing import Any

import compare
import invariance
import lattice_rules
import outputs

CARRIED = ("CSV_FILE", "COLUMN_NAME", "COLUMN_MISPLACED", "CSV_VALUE")


def _load(path: str) -> Any:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _text(path: str) -> str | None:
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def case_dirs(root: str) -> list[str]:
    """The case directories under a bundle or an OUT."""
    for sub in ("pdf-stress/cases", "cases", ""):
        d = os.path.join(root, sub) if sub else root
        if os.path.isdir(d) and any(os.path.exists(os.path.join(d, x, "case.json")) for x in os.listdir(d)):
            return sorted(os.path.join(d, x) for x in os.listdir(d)
                          if os.path.exists(os.path.join(d, x, "case.json")))
    return []


def recompare_case(d: str) -> tuple[dict[str, Any], list[dict[str, Any]]] | None:
    """(its old result, its differences now) for one case directory, or
    None when it holds no reading to compare (a case not drawn)."""
    case = _load(os.path.join(d, "case.json"))
    lattice_rules.retell(case)        # (the user's rules as they are now)
    old = _load(os.path.join(d, "result.json")) if os.path.exists(os.path.join(d, "result.json")) else {}
    if old.get("status") in ("unsupported", "render_failed", "render_timeout", "truth_suspect"):
        return None
    doc = _load(os.path.join(d, "case.p2c.json")) if os.path.exists(os.path.join(d, "case.p2c.json")) else None
    old_diffs = old.get("diffs") or (_load(os.path.join(d, "diff.json")) if os.path.exists(os.path.join(d, "diff.json")) else [])
    olds = {x["class"] for x in old_diffs}
    rc = old.get("p2c_rc", 1 if "CRASH" in olds else 0)
    timed_out = bool(old.get("p2c_timed_out", "TIMEOUT" in olds))
    memory_out = bool(old.get("p2c_memory_out", "MEMORY" in olds))
    why = _text(os.path.join(d, "case.why"))
    diffs = compare.compare(case, doc, _text(os.path.join(d, "p2c.stderr")) or "", rc, timed_out, memory_out, why=why)
    if doc is not None and rc == 0:
        meta = os.path.join(d, "case.meta.csv")
        if os.path.exists(meta):
            diffs += outputs.check_meta(case, doc, meta)
        diffs += outputs.check_numbering(doc, case["factors"].get("rot", "0") != "0")
    diffs += [x for x in old_diffs if x["class"] in CARRIED]
    # the invariance checks, from the readings kept beside the case
    redone: set[str] = set()
    for fn in sorted(os.listdir(d)):
        if fn.startswith("case.inv-") and fn.endswith(".p2c.json") and doc is not None:
            name = fn[len("case.inv-"):-len(".p2c.json")]
            if name in ("j1", "j2", "pages"):
                continue
            other = _load(os.path.join(d, fn))
            diffs += invariance.stale(doc, other, invariance.compare_docs(doc, other, "PP_CHANGED", "pp " + name,
                                                                          redrawn=name in invariance.REDRAW_POSTS, stored=True))
            redone.add("pp " + name)
    j1, j2 = os.path.join(d, "case.inv-j1.p2c.json"), os.path.join(d, "case.inv-j2.p2c.json")
    if os.path.exists(j1) or os.path.exists(j2):
        one, two = (_load(j) if os.path.exists(j) else None for j in (j1, j2))
        diffs += invariance.stale(one, two, invariance.compare_docs(one, two, "JOBS_CHANGED", "jobs", stored=True))
        redone.add("jobs")
    # (those whose changed file's reading was not kept stand as they were,
    # unless the case has been read again since by another version)
    left = [x for x in old_diffs if x["class"] in ("PP_CHANGED", "JOBS_CHANGED") and x.get("step") not in redone]
    if doc is not None and (doc.get("extractor") or {}).get("made_from") != old.get("p2c_version"):
        for step in dict.fromkeys(x.get("step") for x in left):
            diffs += invariance.stale(doc, {"extractor": {"made_from": old.get("p2c_version")}}, [x for x in left if x.get("step") == step])
    else:
        diffs += left
    import stress  # (the self-check classes, as the run makes them)
    whys = compare.parse_why(why or "")
    checks = sorted({c for w in whys.values() for c in (w.get("checks") or [])} |
                    ({"axes left unpaired"} if whys.get("none") or whys.get("unpaired") else set()))
    diffs += stress.self_check_diffs(checks, diffs)
    return old, diffs


def run(src: str) -> int:
    """--recompare SRC: every case under SRC compared again; the cases
    whose status or error classes changed printed, all in recompare.tsv."""
    tmp = None
    root = src
    if os.path.isfile(src) and src.endswith((".tar.gz", ".tgz")):
        tmp = tempfile.mkdtemp(prefix="recompare-")
        with tarfile.open(src) as tf:
            tf.extractall(tmp, filter="data") if hasattr(tarfile, "data_filter") else tf.extractall(tmp)
        root = tmp
    dirs = case_dirs(root)
    if not dirs:
        print(f"pdf-stress.sh: --recompare: no case directories in {src}")
        return 2
    rows = []
    changed = 0
    for d in dirs:
        got = recompare_case(d)
        if got is None:
            continue
        old, diffs = got
        was = old.get("status", "?")
        now = "pass" if compare.passed(diffs) else "fail"
        before = sorted({x["class"] for x in old.get("diffs") or [] if x.get("severity") == "error"})
        after = sorted({x["class"] for x in diffs if x["severity"] == "error"})
        rows.append((os.path.basename(d), was, now, ",".join(before), ",".join(after)))
        if was != now or before != after:
            changed += 1
            print("%s  %s -> %s  %s -> %s" % (os.path.basename(d), was, now, ",".join(before) or "-", ",".join(after) or "-"))
    out = os.path.join(src if tmp is None else os.path.dirname(os.path.abspath(src)), "recompare.tsv")
    with open(out, "w", encoding="utf-8") as f:
        f.write("id\tstatus_before\tstatus_now\terrors_before\terrors_now\n")
        f.writelines("\t".join(r) + "\n" for r in rows)
    print("pdf-stress: --recompare: %d cases compared again, %d changed; %s" % (len(rows), changed, out))
    if tmp:
        shutil.rmtree(tmp, ignore_errors=True)
    return 0
