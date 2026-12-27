"""transforms.py: changes to a PDF that leave its picture as it was
(SPEC.md section 7.8), and the corpus run that applies them to the test
PDFs of pdfgraph2csv (`--corpus-transforms`): each PDF read as it is and
after each transform, the readings compared (invariance.compare_docs).
The test PDFs have expected output already, so no new truth is needed:
the reading of the PDF as it is stands for it.

Transforms:
- post-processors (post.postprocess): qpdf, objstm, mutool keep the
  drawing (output the same); pdftocairo, gs draw it again;
- page changes made with pikepdf: `forms` (the page's content in a form
  inside a form), `clip` (a clip of the whole page first) keep every
  coordinate (output the same); `scale` (twice the size), `offset` (the
  content moved 100 pt right and 50 pt up on a larger page) and
  `rotate` (/Rotate 90) move it (kinds and rows compared, within a
  tolerance);
- producer habits (habits.py): `habit-NAME`, within a tolerance.
"""
from __future__ import annotations

import concurrent.futures
import csv
import json
import os
import shlex
import shutil
import subprocess
import sys
import time
from collections import Counter
from typing import Any, Callable

import habits
import invariance
import post

OFFSET = (100.0, 50.0)  # `offset`: the content moved this far (pt), the page grown by as much
SCALE = 2.0             # `scale`: the page and its content twice the size
ROTATE = 90             # `rotate`: /Rotate added
KEEP = ("forms", "clip")                 # transforms keeping every coordinate
MOVE = ("scale", "offset", "rotate")     # transforms moving the drawing on the page


def _pages(src: str, dst: str, change: Callable[[Any, Any], None]) -> None:
    """Each page of `src` changed by change(pdf, page), saved to `dst`."""
    import pikepdf
    with pikepdf.open(src) as pdf:
        for page in pdf.pages:
            change(pdf, page)
        pdf.save(dst)


def _box(page: Any) -> list[float]:
    return [float(v) for v in page.mediabox]


def _offset(pdf: Any, page: Any) -> None:
    import pikepdf
    dx, dy = OFFSET
    x0, y0, x1, y1 = _box(page)
    page.contents_add(pikepdf.Stream(pdf, b"q 1 0 0 1 %g %g cm\n" % (dx, dy)), prepend=True)
    page.contents_add(pikepdf.Stream(pdf, b"\nQ\n"))
    page.mediabox = pikepdf.Array([x0, y0, x1 + dx, y1 + dy])
    for k in ("/CropBox", "/TrimBox", "/BleedBox", "/ArtBox"):
        if k in page.obj:
            del page.obj[k]


def _clip(pdf: Any, page: Any) -> None:
    import pikepdf
    x0, y0, x1, y1 = _box(page)
    page.contents_add(pikepdf.Stream(pdf, b"q %g %g %g %g re W n\n" % (x0, y0, x1 - x0, y1 - y0)), prepend=True)
    page.contents_add(pikepdf.Stream(pdf, b"\nQ\n"))


def wrap_form(pdf: Any, page: Any, depth: int = 2) -> None:
    """The page's content drawn from a form XObject `depth` forms deep
    (each form's box the page's, its resources the page's)."""
    import pikepdf
    page.contents_coalesce()
    content = page.obj.Contents.read_bytes()
    res = page.obj.get("/Resources", pikepdf.Dictionary())
    bbox = pikepdf.Array(_box(page))
    for level in range(depth):
        form = pikepdf.Stream(pdf, content)
        form["/Type"] = pikepdf.Name.XObject
        form["/Subtype"] = pikepdf.Name.Form
        form["/BBox"] = bbox
        form["/Resources"] = res
        name = f"/PdfStressForm{level}"
        res = pikepdf.Dictionary({"/XObject": pikepdf.Dictionary({name: form})})
        content = f"q {name} Do Q\n".encode()
    page.obj.Resources = res
    page.obj.Contents = pdf.make_stream(content)


def available(names: list[str] | None = None) -> list[str]:
    """The transforms this machine can apply (of `names`, else all)."""
    out = []
    for t in invariance.EXACT_POSTS + invariance.REDRAW_POSTS:
        tool = invariance.NEEDS.get(t)
        if tool is None or shutil.which(tool):
            out.append(t)
    out += list(KEEP) + list(MOVE) + ["habit-" + h for h in habits.HABITS]
    return [t for t in out if names is None or t in names]


def redrawn(name: str) -> bool:
    """Is the output compared within a tolerance after transform `name`
    (kinds and rows only), rather than as the same?"""
    return name in invariance.REDRAW_POSTS or name in MOVE or name.startswith("habit-")


def apply(name: str, src: str, dst: str, log: Any, timeout: int) -> None:
    """Transform `src` into `dst`."""
    if name in invariance.EXACT_POSTS + invariance.REDRAW_POSTS:
        post.postprocess(name, src, dst, log, timeout)
    elif name == "forms":
        _pages(src, dst, wrap_form)
    elif name == "clip":
        _pages(src, dst, _clip)
    elif name == "offset":
        _pages(src, dst, _offset)
    elif name == "scale":
        post.rotate_scale(src, dst, 0, SCALE)
    elif name == "rotate":
        post.rotate_scale(src, dst, ROTATE, 1.0)
    elif name.startswith("habit-"):
        habits.rewrite(src, dst, [name[len("habit-"):]])
    else:
        raise post.StepFailed("no transform " + name)


# ------------------------------------------------------------------ corpus
def _cases_file_entries(path: str) -> list[tuple[str, list[str]]]:
    """(PDF, options) of each case of a tests/cases.txt (`case NAME`, then
    `pdf FILE` ... `args OPTIONS`; pdfgraph2csv's cases since 2026-12-20)."""
    out: list[tuple[str, list[str]]] = []
    pdf: str | None = None
    opts: list[str] = []
    with open(path, encoding="utf-8") as f:
        for raw in f:
            line = raw.strip()
            key, _, value = line.partition(" ")
            if key == "case":
                if pdf:
                    out.append((pdf, opts))
                pdf, opts = None, []
            elif key == "pdf":
                pdf = value
            elif key == "args":
                opts = value.split()
    if pdf:
        out.append((pdf, opts))
    return out


def corpus_entries(tests_sh: str, data: str) -> list[tuple[str, list[str]]]:
    """The (PDF, options) pairs of pdfgraph2csv's test list, each pair
    once, the PDFs found in `data`: tests/cases.txt beside run_tests.sh
    (or `tests_sh` itself, a cases.txt), else the `t 'name: ...' --pdf FILE
    ... [-- OPTIONS]` calls of run_tests.sh (before 2026-12-20)."""
    out: list[tuple[str, list[str]]] = []
    seen = set()
    beside = os.path.join(os.path.dirname(tests_sh), "cases.txt")
    listed = tests_sh if tests_sh.endswith("cases.txt") else beside
    if os.path.exists(listed):
        for pdf, opts in _cases_file_entries(listed):
            key = (pdf, tuple(opts))
            if key not in seen and os.path.exists(os.path.join(data, pdf)):
                seen.add(key)
                out.append((pdf, opts))
        return out
    with open(tests_sh, encoding="utf-8") as f:
        lines = f.read().split("\n")
    i = 0
    while i < len(lines):
        if not lines[i].startswith("t '"):
            i += 1
            continue
        text = lines[i]
        while text.endswith("\\") and i + 1 < len(lines):
            i += 1
            text = text[:-1] + " " + lines[i]
        i += 1
        try:
            words = shlex.split(text)
        except ValueError:
            continue
        if "--pdf" not in words:
            continue
        pdf = words[words.index("--pdf") + 1]
        opts = words[words.index("--") + 1:] if "--" in words else []
        key = (pdf, tuple(opts))
        if key in seen or not os.path.exists(os.path.join(data, pdf)):
            continue
        seen.add(key)
        out.append((pdf, opts))
    return out


def _limit(max_mb: int) -> Callable[[], None] | None:
    """A child process's memory limit (none at 0 or off POSIX)."""
    if not max_mb or os.name != "posix":
        return None

    def set_limit() -> None:
        try:
            import resource
            lim = max_mb * 1024 * 1024
            resource.setrlimit(resource.RLIMIT_AS, (lim, lim))
        except (ImportError, ValueError, OSError):
            pass
    return set_limit


def apply_child(name: str, src: str, dst: str, timeout: int, max_mb: int) -> None:
    """apply() in a child process under the memory limit: a rewrite of a
    large page holds its operators in memory, and the corpus run must
    outlive it (the first trial, 40 corpus PDFs, was killed whole)."""
    try:
        r = subprocess.run([sys.executable, os.path.abspath(__file__), "apply", name, src, dst, str(timeout)],
                           stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=timeout,
                           preexec_fn=_limit(max_mb), check=False)
    except subprocess.TimeoutExpired as e:
        raise post.StepFailed(f"{name}: timeout") from e
    if r.returncode != 0 or not os.path.exists(dst):
        err = r.stderr.decode("utf-8", "replace").strip().splitlines()
        raise post.StepFailed(f"{name}: " + (err[-1] if err else f"exit {r.returncode}"))


def read_pdf(cmd: list[str], pdf: str, opts: list[str], out: str, timeout: int,
             max_mb: int = 0) -> tuple[dict[str, Any] | None, str]:
    """pdfgraph2csv's JSON reading of `pdf` (None and the reason when it
    gave none)."""
    if os.path.exists(out):
        os.remove(out)
    try:
        r = subprocess.run(cmd + [pdf, "--json", "-o", out] + opts, stdout=subprocess.DEVNULL,
                           stderr=subprocess.PIPE, timeout=timeout, preexec_fn=_limit(max_mb), check=False)
    except subprocess.TimeoutExpired:
        return None, "timed out"
    if r.returncode != 0 or not os.path.exists(out):
        err = r.stderr.decode("utf-8", "replace").strip().splitlines()
        return None, (err[-1] if err else f"exit {r.returncode}")
    with open(out, encoding="utf-8") as f:
        return json.load(f), ""


def run_corpus(cmd: list[str], tests_sh: str, data: str, out: str, names: list[str], jobs: int,
               timeout: int, max_cases: int = 0, progress: bool = False, max_mb: int = 0) -> dict[str, Any]:
    """Every corpus entry read as it is and after each transform in
    `names`; transforms.tsv (a line per entry and transform), diffs.jsonl
    (the differences), transforms.txt (counts by transform) in `out`."""
    os.makedirs(out, exist_ok=True)
    entries = corpus_entries(tests_sh, data)
    if max_cases:
        entries = entries[:max_cases]
    work = os.path.join(out, "_work")
    os.makedirs(work, exist_ok=True)

    def one(k: int, pdf: str, opts: list[str]) -> list[dict[str, Any]]:
        d = os.path.join(work, str(k))
        os.makedirs(d, exist_ok=True)
        src = os.path.join(data, pdf)
        before, why = read_pdf(cmd, src, opts, os.path.join(d, "orig.json"), timeout, max_mb)
        rows = []
        for t in names:
            row: dict[str, Any] = {"pdf": pdf, "options": " ".join(opts), "transform": t}
            dst = os.path.join(d, f"{t}.pdf")
            try:
                apply_child(t, src, dst, timeout, max_mb)
            except Exception as e:  # noqa: BLE001 - the transform's own failure, not the reader's
                row.update(status="not_made", note=f"{type(e).__name__}: {e}"[:200])
                rows.append(row)
                continue
            after, why2 = read_pdf(cmd, dst, opts, os.path.join(d, f"{t}.json"), timeout, max_mb)
            if before is None and after is None:
                row.update(status="no_output", note=why)
            else:
                diffs = invariance.compare_docs(before, after, "TRANSFORM_CHANGED", t, redrawn=redrawn(t))
                row.update(status="same" if not diffs else "changed", diffs=diffs,
                           note=why2 if after is None else "")
            rows.append(row)
            os.remove(dst)
        shutil.rmtree(d, ignore_errors=True)
        return rows

    t0 = time.time()
    results: list[dict[str, Any]] = []
    with concurrent.futures.ThreadPoolExecutor(max(1, jobs)) as ex:
        futs = [ex.submit(one, k, pdf, opts) for k, (pdf, opts) in enumerate(entries)]
        for done, fu in enumerate(concurrent.futures.as_completed(futs), 1):
            rows = fu.result()
            results += rows
            if progress and rows:
                changed = [r["transform"] for r in rows if r["status"] == "changed"]
                print(f"[{done}/{len(entries)}] {rows[0]['pdf']} {rows[0]['options']}".rstrip()
                      + (": changed by " + ", ".join(changed) if changed else ""), file=sys.stderr, flush=True)
    shutil.rmtree(work, ignore_errors=True)
    results.sort(key=lambda r: (r["pdf"], r["options"], r["transform"]))
    return write_corpus_report(out, results, len(entries), time.time() - t0)


def write_corpus_report(out: str, results: list[dict[str, Any]], n: int, seconds: float) -> dict[str, Any]:
    """transforms.tsv, diffs.jsonl and transforms.txt."""
    with open(os.path.join(out, "transforms.tsv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t")
        w.writerow(["pdf", "options", "transform", "status", "differences", "first", "note"])
        for r in results:
            ds = r.get("diffs") or []
            first = "{} {}: {} -> {}".format(ds[0].get("graph"), ds[0]["group"], ds[0]["expected"], ds[0]["got"]) if ds else ""
            w.writerow([r["pdf"], r["options"], r["transform"], r["status"], len(ds), first[:200], r.get("note", "")])
    with open(os.path.join(out, "diffs.jsonl"), "w", encoding="utf-8") as f:
        for r in results:
            if r.get("diffs"):
                f.write(json.dumps({k: r[k] for k in ("pdf", "options", "transform", "diffs")}) + "\n")
    by: dict[str, Counter[str]] = {}
    for r in results:
        by.setdefault(r["transform"], Counter())[r["status"]] += 1
    groups: Counter[tuple[str, str]] = Counter()
    for r in results:
        for d in r.get("diffs") or []:
            groups[(r["transform"], d["group"])] += 1
    lines = [f"pdf-stress corpus transforms: {n} corpus entries, {len(by)} transforms, {seconds / 60:.0f} min", "",
             "transform               same  changed  no_output  not_made"]
    for t in sorted(by):
        c = by[t]
        lines.append(f"{t:22s} {c['same']:5d} {c['changed']:8d} {c['no_output']:10d} {c['not_made']:9d}")
    lines += ["", "what changed (transform, part: differences):"]
    lines += [f"  {t} {g}: {k}" for (t, g), k in groups.most_common(40)]
    text = "\n".join(lines) + "\n"
    with open(os.path.join(out, "transforms.txt"), "w", encoding="utf-8") as f:
        f.write(text)
    # (the three files in one archive, to send back: transforms-bundle.tar.gz)
    import tarfile
    with tarfile.open(os.path.join(out, "transforms-bundle.tar.gz"), "w:gz") as tar:
        for name in ("transforms.txt", "transforms.tsv", "diffs.jsonl"):
            tar.add(os.path.join(out, name), arcname="pdf-stress-transforms/" + name)
    return {"text": text, "changed": sum(c["changed"] for c in by.values())}


if __name__ == "__main__":
    # (apply_child: `transforms.py apply NAME SRC DST TIMEOUT`)
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    if len(sys.argv) == 6 and sys.argv[1] == "apply":
        with open(os.devnull, "w", encoding="utf-8") as devnull:
            apply(sys.argv[2], sys.argv[3], sys.argv[4], devnull, int(sys.argv[5]))
        sys.exit(0)
    sys.exit("usage: transforms.py apply NAME SRC DST TIMEOUT")
