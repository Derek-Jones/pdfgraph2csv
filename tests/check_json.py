#!/usr/bin/env python3
"""Check pdfgraph2csv's --json output for one PDF (run by run_tests.sh).

    check_json.py PROGRAM PDF SNAPSHOT [--update] [-- OPTIONS...]

1. Runs the program with --json and OPTIONS, and again without --json
   (with -o: every graph's CSV in one file).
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
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCHEMA = os.path.join(HERE, "..", "docs", "output.schema.json")


def run(program, pdf, opts):
    p = subprocess.run([sys.executable, "-I", program, pdf] + opts, capture_output=True, text=True, check=False)
    return p.stdout, p.stderr


def csv_rows(program, pdf, opts):
    """The CSV rows of every graph: the program run with -o FILE, which
    holds each graph's CSV one after another, each with its own header
    (a line starting "page,")."""
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, "all.csv")
        run(program, pdf, opts + ["-o", out])
        if not os.path.exists(out):
            return []
        with open(out, newline="") as f:
            text = f.read()
    rows, part = [], []
    for line in text.splitlines(keepends=True) + ["page,"]:
        if line.startswith("page,") and part:
            got = list(csv.DictReader(io.StringIO("".join(part))))
            heads = got[0].keys() if got else []
            # (a series on the right or top scale: its value in that
            # axis's own column, the one after y_coord or before it -
            # copied back here)
            hs = list(heads)
            if "y_coord" in hs:
                at = hs.index("y_coord")
                for k, side, col in (("x", "top", hs[at - 1]), ("y", "right", hs[at + 1] if at + 1 < len(hs) else "")):
                    for r in got:
                        if r.get("axis") == side and col:
                            r[k + "_coord"] = r[col]
            rows += got
            part = []
        part.append(line)
    return rows


def validate(doc, schema):
    try:
        import jsonschema
    except ImportError:
        problems = []
        for k in schema["required"]:
            if k not in doc:
                problems.append(f"missing {k}")
        for g in doc.get("graphs", []):
            for k in ("page", "graph", "axes", "columns", "data"):
                if k not in g and "error" not in g:
                    problems.append("graph {}: missing {}".format(g.get("graph"), k))
        return problems
    v = jsonschema.Draft202012Validator(schema)
    return ["{}: {}".format("/".join(str(p) for p in e.absolute_path), e.message) for e in v.iter_errors(doc)][:10]


def same_number(a, b):
    try:
        return float(a) == float(b)
    except (TypeError, ValueError):
        return False


# columns whose value for each point is a [low, high] array
PAIR_COLUMNS = {"x_range", "y_range", "x_bounds", "y_bounds", "x_err", "y_err"}


def expand(data, n):
    """The data columns as arrays of n values: a column written as one
    value (every point the same) repeated.  A [low, high] column is per
    point when it holds an array; its one value is a [low, high] array."""
    out = {}
    for k, v in data.items():
        if isinstance(v, list) and (k not in PAIR_COLUMNS or any(isinstance(e, list) for e in v)):
            out[k] = v
        else:
            out[k] = [v] * n
    return out


def cell_matches(text, data, i, axis):
    """The CSV's x_coord or y_coord cell against the JSON's columns."""
    num, cat = data.get(axis + "_coord", []), data.get(axis + "_cat", [])
    rng = data.get(axis + "_range", [])
    n = num[i] if i < len(num) else None
    c = cat[i] if i < len(cat) else None
    r = rng[i] if i < len(rng) else None
    if c is not None:
        return text == c
    if n is None:
        return text in ("", "nan")
    if "," in text:
        lo, _, hi = text.partition(",")
        return r is not None and same_number(lo, r[0]) and same_number(hi, r[1])
    if r is not None:     # (one end zero: the CSV writes only the other)
        return same_number(text, r[1]) or same_number(text, r[0])
    return same_number(text, n)


def normalise(doc):
    d = json.loads(json.dumps(doc))
    ex = d.get("extractor", {})
    for k in ("processing_time", "peak_memory_mb", "command_line", "version"):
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
        print(f"not JSON: {e} {err.strip()[-200:]}")
        return 1
    with open(SCHEMA) as f:
        schema = json.load(f)
    problems += ["schema: " + p for p in validate(doc, schema)]
    rows = csv_rows(program, pdf, opts)
    total = sum(g["points"]["total"] for g in doc["graphs"] if "data" in g)
    for g in doc["graphs"]:
        if "data" in g:
            n = g["points"]["total"]
            for c, v in expand(g["data"], n).items():
                if len(v) != n:
                    problems.append(f'graph {g["page"]}/{g["graph"]}: column {c} has {len(v)} values, {int(n)} points')
    if total != len(rows):
        problems.append(f"{int(total)} JSON points, {len(rows)} CSV rows")
    else:
        left = {}
        for n, r in enumerate(rows):
            left.setdefault((r["page"], r["graph"]), []).append(n)
        for g in doc["graphs"]:
            if "data" not in g:
                continue
            data = expand(g["data"], g["points"]["total"])
            mine = left.get((str(g["page"]), str(g["graph"])), [])
            for i in range(g["points"]["total"]):
                # (the graph's rows in order; the panels of a lattice each
                # hold a part of them)
                k = next((n for n in mine if "lattice" not in g or all(cell_matches(rows[n][c + "_coord"], data, i, c) for c in ("x", "y"))), None)
                if k is None:
                    problems.append(f'graph {g["page"]}/{g["graph"]}, record {g["graph_on_page"]}: point {i} is no row of the CSV')
                    break
                mine.remove(k)
                r = rows[k]
                k += 1
                for axis in ("x", "y"):
                    if not cell_matches(r[axis + "_coord"], data, i, axis):
                        problems.append(f'row {k}: {axis}_coord {r[axis + "_coord"]!r} differs')
                # (the second readings, each in its column: the JSON's alike)
                for col, key in (("x_coord_2", "x_pair"), ("x_printed", "x_printed")):
                    want = data.get(key, [None] * (i + 1))[i]
                    if r.get(col, "") != "" and not same_number(r[col], want) and r[col] != str(want):
                        problems.append(f'row {k}: {col} {r[col]!r} differs')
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
                        walk(x, y, path + f"/{j}")
                elif a != b:
                    diffs.append(f"{path}: {json.dumps(a)[:80]}, expected {json.dumps(b)[:80]}")
            walk(got, want, "")
            problems.append("differs from {}: {}".format(os.path.basename(snapshot), "; ".join(diffs)))
    else:
        problems.append(f"no snapshot {os.path.basename(snapshot)}")
    if problems:
        print("; ".join(problems))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
