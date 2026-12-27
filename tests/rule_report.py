"""The parts of tests/rule_counts.sh that are not shell (see there):

  rule_report.py names VERSION <PATHS   a line "name<TAB>path" for each PDF (paths parted by NULs)
  rule_report.py done DIR               how many PDFs have been read
  rule_report.py report DIR N JOBS S    the results from DIR/counts; N > 0: up to N pages a rule
                                        matched on read without it, JOBS at a time, S seconds each
"""

from __future__ import annotations

import ast
import collections
import hashlib
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GROUPS = {"1": "overlapped", "2": "no test notices", "3": "guards and records", "4a": "one case, a PDF of the user's",
          "4b": "one case, another PDF", "4c": "one case, a generated graph"}
Pages = list[tuple[str, int, int]]             # (PDF, page, matches)


def rule_list() -> dict[str, str]:
    """{rule: group}, in the order of the list."""
    path = os.environ.get("PDFPOINTS_RULE_LIST") or os.path.join(ROOT, "pdfpoints", "devtools", "rules.tsv")
    with open(path, encoding="utf-8") as f:
        rows = [ln.rstrip("\n").split("\t") for ln in f if ln.strip() and not ln.startswith("#")]
    return {r[1]: r[0] for r in rows}


def names(version: str) -> None:
    rules = " ".join(rule_list())
    for path in sorted({os.path.realpath(os.fsdecode(p)) for p in sys.stdin.buffer.read().split(b"\0") if p}):
        if "\t" in path or "\n" in path:
            print(f"passed over (a tab or newline in its name): {path!r}", file=sys.stderr)
            continue
        st = os.stat(path)
        key = hashlib.sha256(f"{version}\0{rules}\0{path}\0{st.st_size}\0{st.st_mtime_ns}".encode("utf-8", "surrogateescape"))
        sys.stdout.buffer.write(f"{key.hexdigest()[:24]}\t{path}\n".encode("utf-8", "surrogateescape"))


def pdfs(out: str) -> dict[str, str]:
    with open(os.path.join(out, "pdfs.tsv"), encoding="utf-8", errors="surrogateescape") as f:
        return dict(ln.rstrip("\n").split("\t", 1) for ln in f)


def what(rule: str) -> str:
    """The first sentence of the rule's own description."""
    path, _, name = rule.partition(":")
    try:
        with open(os.path.join(ROOT, path), encoding="utf-8") as f:
            tree = ast.parse(f.read())
    except OSError:
        return "(no such file)"
    d = next((n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name), None)
    if d is None:
        return "(no such function)"
    text = " ".join((ast.get_docstring(d) or "").split())
    return text if len(text) <= 160 else text[:157] + "..."


def read(pdf: str, page: int, without: str, seconds: int) -> tuple[int, bytes]:
    """The exit status and output (CSV and meta) of one page (0: all),
    a rule off."""
    env = {k: v for k, v in os.environ.items() if k not in ("PDFPOINTS_RULE_MATCHES", "PDFPOINTS_STAGE_CACHE")}
    if without:
        env["PDFPOINTS_RULES_OFF"] = without
    with tempfile.TemporaryDirectory(prefix="rule-effect.") as d:
        files = [os.path.join(d, n) for n in ("o.csv", "m.csv")]
        cmd = [sys.executable, "-I", os.path.join(ROOT, "pdfgraph2csv.py"), pdf, "-o", files[0], "-meta", files[1]]
        try:
            status = subprocess.run(cmd + (["--pages", str(page)] if page else []), env=env, timeout=seconds,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False).returncode
        except subprocess.TimeoutExpired:
            return 124, b""
        got = b""
        for p in files:
            if os.path.exists(p):
                with open(p, "rb") as f:
                    got += f.read()
            got += b"\0"
        return status, got


def try_without(out: str, matched: dict[str, Pages], n: int, jobs: int, seconds: int) -> dict[str, tuple[int, int]]:
    """effect.tsv; {rule: (pages whose output changed, pages tried)}."""
    picks: list[tuple[str, str, int]] = []
    for rule, pages in matched.items():
        seen: collections.Counter[str] = collections.Counter()
        order = []
        for pdf, page, _k in pages:            # (a page of each PDF first, then the second pages ...)
            order.append((seen[pdf], pdf, page))
            seen[pdf] += 1
        picks += [(rule, pdf, page) for _k, pdf, page in sorted(order)[:n]]
    print(f"reading {len(picks)} pages without a rule", file=sys.stderr)
    changed: dict[str, list[int]] = {r: [0, 0] for r in matched}
    with ThreadPoolExecutor(jobs) as ex:
        plain = {q: ex.submit(read, *q, "", seconds) for q in sorted({(pdf, page) for _r, pdf, page in picks})}
        off = [(p, ex.submit(read, p[1], p[2], p[0], seconds)) for p in picks]
        with open(os.path.join(out, "effect.tsv"), "w", encoding="utf-8", errors="surrogateescape") as f:
            f.write("rule\tpage\tpdf\toutput without the rule\n")
            for (rule, pdf, page), fut in off:
                a, b = plain[pdf, page].result(), fut.result()
                if 124 in (a[0], b[0]):
                    say = "not known (time limit)"
                else:
                    say = "the same" if a == b else "changed"
                    changed[rule][1] += 1
                    changed[rule][0] += a != b
                f.write(f"{rule}\t{page or 'all'}\t{pdf}\t{say}\n")
    return {r: (c[0], c[1]) for r, c in changed.items()}


def report(out: str, n: int, jobs: int, seconds: int) -> None:
    rules = rule_list()
    calls: collections.Counter[str] = collections.Counter()
    matched: dict[str, Pages] = {r: [] for r in rules}
    failed: list[tuple[str, str]] = []
    pages = unread = 0
    for name, pdf in pdfs(out).items():
        try:
            with open(os.path.join(out, "counts", name), encoding="utf-8") as f:
                rows = [ln.split("\t") for ln in f]
        except OSError:
            unread += 1
            continue
        here: collections.Counter[tuple[str, int]] = collections.Counter()
        for page, rule, called, hits, *_ in rows:
            if rule == "-":
                pages += 1
            elif rule == "!":
                if called != "0":
                    failed.append((called, pdf))
            elif rule in rules:
                calls[rule] += int(called)
                here[rule, int(page)] += int(hits)
        for (rule, no), k in sorted(here.items()):
            if k:
                matched[rule].append((pdf, no, k))
    effect = try_without(out, matched, n, jobs, seconds) if n else {}

    def table(name: str, head: str, rows: list[tuple[object, ...]]) -> None:
        with open(os.path.join(out, name), "w", encoding="utf-8", errors="surrogateescape") as f:
            f.write(head.replace(" ", "\t").replace("_", " ") + "\n" if head else "")
            f.writelines("\t".join(map(str, r)) + "\n" for r in rows)

    def total(rule: str) -> int:
        return sum(k for _p, _n, k in matched[rule])
    order = sorted(rules, key=lambda r: (list(GROUPS).index(rules[r]) if rules[r] in GROUPS else 99, -total(r), r))
    lines: list[tuple[object, ...]] = []
    for r in order:
        m = matched[r]
        lines.append((rules[r], r, total(r), calls[r], len(m), len({p for p, _n, _k in m}),
                      "{} of {}".format(*effect[r]) if r in effect and effect[r][1] else "",
                      f"{os.path.basename(m[0][0])} page {m[0][1]}" if m else "", what(r)))
    table("rules.tsv", "group rule matches calls pages PDFs output_changed_without_it example what_it_does", lines)
    table("matches.tsv", "rule matches page PDF", [(r, k, no, p) for r in order for p, no, k in matched[r]])
    none = [r for r in order if not matched[r]]
    table("unmatched.txt", "", [(r,) for r in none])
    table("failed.tsv", "exit_status PDF", list(failed))
    print(f"{pages} pages of {len(pdfs(out)) - unread} PDFs read" +
          (f"; {unread} not read" if unread else "") + (f"; {len(failed)} not read to the end (failed.tsv)" if failed else ""))
    print("\n  matches  pages   PDFs" + ("  changed" if effect else "") + "  rule")
    group = None
    for r, row in zip(order, lines):
        if rules[r] != group:
            group = rules[r]
            print(f"group {group}" + (f": {GROUPS[group]}" if group in GROUPS else ""))
        print("{:9d}{:7d}{:7d}".format(*(row[k] for k in (2, 4, 5))) + (f"{row[6]:>9}" if effect else "") + f"  {r[len('pdfpoints/'):]}")
    print(f"\n{len(none)} of {len(rules)} rules matched nowhere ({out}/unmatched.txt); every match: {out}/matches.tsv")


def main(a: list[str]) -> int:
    if a[:1] == ["names"] and len(a) == 2:
        names(a[1])
    elif a[:1] == ["done"] and len(a) == 2:
        print(sum(os.path.exists(os.path.join(a[1], "counts", k)) for k in pdfs(a[1])))
    elif a[:1] == ["report"] and len(a) == 5:
        report(a[1], int(a[2]), int(a[3]), int(a[4]))
    else:
        print(__doc__, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
