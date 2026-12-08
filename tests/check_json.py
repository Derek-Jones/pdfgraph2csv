#!/usr/bin/env python3
"""Check pdfgraph2csv's --json output for one PDF (run by run_tests.sh).

    check_json.py PROGRAM PDF SNAPSHOT [--update] [-- OPTIONS...]

1. Runs the program with --json and OPTIONS, and again without --json.
2. Validates the document against docs/output.schema.json (with the
   jsonschema module when installed, else a check of the required keys).
3. Checks that the JSON's points are the CSV's rows: the same count, graph
   by graph, and the same x and y (numbers equal as written, category
   names equal, ranges "min,max" as [min, max]).
4. Compares the document with SNAPSHOT, less the fields that change from
   run to run (run time, memory, the command line and file path);
   --update writes SNAPSHOT instead.

Prints nothing and exits 0 when all is well; else prints what differs and
exits 1.
"""
import csv
import io
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCHEMA = os.path.join(HERE, "..", "docs", "output.schema.json")


def run(program, pdf, opts):
    p = subprocess.run([sys.executable, "-I", program, pdf] + opts, capture_output=True, text=True)
    return p.stdout, p.stderr


def validate(doc, schema):
    try:
        import jsonschema
    except ImportError:
        problems = []
        for k in schema["required"]:
            if k not in doc:
                problems.append("missing %s" % k)
        for g in doc.get("graphs", []):
            for k in ("page", "graph", "axes", "columns", "data"):
                if k not in g and "error" not in g:
                    problems.append("graph %s: missing %s" % (g.get("graph"), k))
        return problems
    v = jsonschema.Draft202012Validator(schema)
    return ["%s: %s" % ("/".join(str(p) for p in e.absolute_path), e.message) for e in v.iter_errors(doc)][:10]


def same_number(a, b):
    try:
        return float(a) == float(b)
    except (TypeError, ValueError):
        return False


def cell_matches(text, data, i, axis):
    """The CSV's x_coord or y_coord cell against the JSON's columns."""
    num, cat = data.get(axis + "_coord", []), data.get(axis + "_cat", [])
    rng = data.get(axis + "_range", [])
    pair = data.get(axis + "_pair" if axis == "x" else "y_right", [])
    n = num[i] if i < len(num) else None
    c = cat[i] if i < len(cat) else None
    r = rng[i] if i < len(rng) else None
    p = pair[i] if i < len(pair) else None
    if c is not None:
        return text == c
    if n is None:
        return text in ("", "nan")
    if "," in text:
        lo, _, hi = text.partition(",")
        if p is not None:
            return same_number(lo, n) and same_number(hi, p)
        return r is not None and same_number(lo, r[0]) and same_number(hi, r[1])
    if r is not None:     # (one end zero: the CSV writes only the other)
        return same_number(text, r[1]) or same_number(text, r[0])
    return same_number(text, n)


def normalise(doc):
    d = json.loads(json.dumps(doc))
    ex = d.get("extractor", {})
    for k in ("seconds", "peak_memory_mb", "command_line", "version"):
        ex.pop(k, None)
    # (run_tests.sh --generate rebuilds the generated PDFs: their bytes and
    # creation dates change, their drawing does not)
    for k in ("file", "sha256", "created", "modified"):
        d.get("source", {}).pop(k, None)
    return d


def main():
    args = sys.argv[1:]
    opts = []
    if "--" in args:
        k = args.index("--")
        args, opts = args[:k], args[k + 1:]
    update = "--update" in args
    args = [a for a in args if a != "--update"]
    program, pdf, snapshot = args
    out, err = run(program, pdf, ["--json"] + opts)
    problems = []
    try:
        doc = json.loads(out)
    except ValueError as e:
        print("not JSON: %s %s" % (e, err.strip()[-200:]))
        return 1
    with open(SCHEMA) as f:
        schema = json.load(f)
    problems += ["schema: " + p for p in validate(doc, schema)]
    csv_out, _ = run(program, pdf, opts)
    rows = list(csv.DictReader(io.StringIO(csv_out)))
    total = sum(len(g["data"]["symbol"]) for g in doc["graphs"] if "data" in g)
    if total != len(rows):
        problems.append("%d JSON points, %d CSV rows" % (total, len(rows)))
    else:
        k = 0
        for g in doc["graphs"]:
            data = g["data"]
            for i in range(len(data["symbol"])):
                r = rows[k]
                k += 1
                if str(g["page"]) != r["page"] or str(g["graph"]) != r["graph"]:
                    problems.append("row %d: graph %s/%s, CSV %s/%s" % (k, g["page"], g["graph"], r["page"], r["graph"]))
                    break
                for axis in ("x", "y"):
                    if not cell_matches(r[axis + "_coord"], data, i, axis):
                        problems.append("row %d: %s_coord %r differs" % (k, axis, r[axis + "_coord"]))
                if len(problems) > 10:
                    break
    if update:
        with open(snapshot, "w") as f:
            json.dump(normalise(doc), f, indent=1, sort_keys=True)
            f.write("\n")
    elif os.path.exists(snapshot):
        with open(snapshot) as f:
            want = json.load(f)
        got = normalise(doc)
        if got != want:
            diffs = []

            def walk(a, b, path):
                if len(diffs) > 5:
                    return
                if isinstance(a, dict) and isinstance(b, dict):
                    for key in sorted(set(a) | set(b)):
                        walk(a.get(key), b.get(key), path + "/" + str(key))
                elif isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
                    for j, (x, y) in enumerate(zip(a, b)):
                        walk(x, y, path + "/%d" % j)
                elif a != b:
                    diffs.append("%s: %s, expected %s" % (path, json.dumps(a)[:80], json.dumps(b)[:80]))
            walk(got, want, "")
            problems.append("differs from %s: %s" % (os.path.basename(snapshot), "; ".join(diffs)))
    else:
        problems.append("no snapshot %s" % os.path.basename(snapshot))
    if problems:
        print("; ".join(problems))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
