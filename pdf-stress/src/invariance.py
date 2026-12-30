"""invariance.py: checks that need no truth (SPEC.md section 7.7) - a
case's PDF changed in a way that leaves the picture as it was, read
again, must give the output it gave before:

- post-processing: qpdf, object streams (pikepdf) and mutool rewrite the
  file without touching the drawing, so the output must be the same;
  pdftocairo and Ghostscript redraw it, so the values must agree within
  a tolerance (PP_CHANGED, step "pp NAME");
- parallel reading: the case's page three times over, read with -j 1 and
  -j 2, must give the same output (JOBS_CHANGED, step "jobs").

A difference is a finding even when both runs differ from the truth: it
is the reading that changed.  Run for one case in `--invariance-every`
(by its id), on the cases pdfgraph2csv read without failing.
"""
from __future__ import annotations

import math
import re
import shutil
from typing import Any, Callable

from compare import LONG_NAME, Diff, as_num, diff, output_rows

# the post-processors tried: those that keep the drawing as it is (the
# output must be the same) and those that redraw it (within a tolerance)
EXACT_POSTS = ("qpdf", "objstm", "mutool")
REDRAW_POSTS = ("pdftocairo", "gs")
NEEDS = {"qpdf": "qpdf", "mutool": "mutool", "pdftocairo": "pdftocairo", "gs": "gs"}
PAGES = 3               # the -j check's PDF: the case's page three times
REDRAW_FRAC = 0.002     # a redrawn value within 0.2% of its column's span (pdftocairo's rounding to 0.01 pt)
SAME_REL = 1e-7         # an unchanged value: equal within this share (mutool writes single-precision numbers: 180.070313 for 180.070312748)
SAMPLE = 5              # differences named a check, the rest counted
VOLATILE = ("made_by",)
# a PDF object's number, as the internal JSON names a label's font
# ("<PDFObjRef:22>"): qpdf and object streams number the objects anew
OBJ_REF = re.compile(r"<PDFObjRef:\d+>")  # row fields that name the reading, not the result

Runner = Callable[[str, list[str], str], "dict[str, Any] | None"]


def sampled(cid: str, every: int) -> bool:
    """Is case `cid` one whose invariance is checked: one in `every`, by
    its id (0: none); not the same cases as --csv-every's (its id
    shifted by a digit)."""
    return every > 0 and (int(cid, 16) >> 4) % every == 0


def posts_available(own: str) -> list[str]:
    """The post-processors this machine has, less the case's own."""
    out = []
    for p in EXACT_POSTS + REDRAW_POSTS:
        if p == own:
            continue
        tool = NEEDS.get(p)
        if tool and shutil.which(tool) is None:
            continue
        out.append(p)
    return out


def repeat_pages(src: str, dst: str, times: int = PAGES) -> None:
    """The PDF's pages `times` times over, in one file."""
    import pikepdf
    with pikepdf.open(src) as pdf:
        n = len(pdf.pages)
        for _ in range(times - 1):
            for i in range(n):
                pdf.pages.append(pdf.pages[i])
        pdf.save(dst)


def _rows(g: dict[str, Any]) -> list[dict[str, Any]]:
    return [{k: v for k, v in r.items() if k not in VOLATILE} for r in output_rows(g)]


def _graph_view(g: dict[str, Any]) -> dict[str, Any]:
    """What a graph's reading gave: its kind, axes, legend, columns and
    rows (not the steps that gave them)."""
    return {"page": g.get("page"), "graph": g.get("graph"), "kind": g.get("kind"),
            "axes": g.get("axes"), "legend": g.get("legend"), "columns": g.get("columns"),
            "rows": _rows(g)}


def _same(a: Any, b: Any, tol: float) -> bool:
    """Two values alike: numbers within `tol` (or SAME_REL of their size
    when tol is 0), lists and dicts item by item, the rest equal."""
    na, nb = as_num(a), as_num(b)
    if na is not None and nb is not None and not isinstance(a, bool) and not isinstance(b, bool):
        if math.isnan(na) or math.isnan(nb):
            return math.isnan(na) and math.isnan(nb)
        return abs(na - nb) <= max(tol, SAME_REL * max(abs(na), abs(nb)))
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_same(x, y, tol) for x, y in zip(a, b))
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_same(a[k], b[k], tol) for k in a)
    if isinstance(a, str) and isinstance(b, str):
        return OBJ_REF.sub("<ref>", a) == OBJ_REF.sub("<ref>", b)
    return bool(a == b)


CUT_NAME = 3            # what is left of a name cut off at the page's edge: three letters or more
NUMBERED = re.compile(r"#\d+")


def _named_alike(a: Any, b: Any) -> bool:
    """A name and its number: a redrawing may turn a name's text into
    outlines, which pdfgraph2csv numbers (#1, #2, ...: the truth's
    names_numbered; pdftocairo's Type 3 copies of matplotlib's fonts,
    seed 14's f53a29eb9b63)."""
    if isinstance(a, str) and isinstance(b, str) and len(a) >= LONG_NAME and len(b) >= CUT_NAME and a.endswith(b):
        return True         # (a long name that runs off the page, the words past its edge left out)
    return isinstance(a, str) and isinstance(b, str) and bool(a.strip()) and bool(b.strip()) and \
        (bool(NUMBERED.fullmatch(a)) or bool(NUMBERED.fullmatch(b)))


def first_difference(a: Any, b: Any, path: str) -> tuple[str, Any, Any]:
    """Where two readings first differ: (key path, value before, value
    after) - "axes.x.scale", "log", "linear"; a list's item by its index,
    a list of another length or a value of another type as a whole."""
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b), key=str):
            if k not in a or k not in b:
                return f"{path}.{k}", a.get(k, "(none)"), b.get(k, "(none)")
            if not _same(a[k], b[k], 0.0):
                return first_difference(a[k], b[k], f"{path}.{k}")
    elif isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        for i, (x, y) in enumerate(zip(a, b)):
            if not _same(x, y, 0.0):
                return first_difference(x, y, f"{path}[{i}]")
    return path, a, b


def _nums(v: Any) -> list[float]:
    """The numbers in a value, a list's items included (an error bar's
    low and high)."""
    items = v if isinstance(v, list) else [v]
    return [x for i in items if not isinstance(i, bool) and (x := as_num(i)) is not None and not math.isnan(x)]


def _spans(rows: list[dict[str, Any]]) -> dict[str, float]:
    """Each numeric column's span over a graph's rows; an error column
    (x_err, y_err, ...) takes its axis column's span, a bar being as
    exact as its point."""
    out: dict[str, float] = {}
    for k in {k for r in rows for k in r}:
        vs = [x for r in rows for x in _nums(r.get(k))]
        if vs:
            # (a column of one value, or of equal ones, is judged on the
            # values' size: seed 14's one bar at 71, moved 0.0002 by gs)
            out[k] = max(vs) - min(vs) or max(abs(v) for v in vs)
    for k in list(out):
        axis = k.split("_")[0]
        if axis != k and axis in out:
            out[k] = max(out[k], out[axis])
    return out


# a tile's value is read from its colour, which a redrawing may round to 1
# in 255: within this of the span (seed 21's 8092cbecd2cc, gs: 0.005)
COLOUR_FRAC = 0.01
WINDOW = 8              # a redrawn row looked for this many rows either side (rows at one x may swap)


def _common(a: Any, b: Any) -> tuple[Any, Any]:
    """Two records with only the fields both have, at every depth."""
    if isinstance(a, dict) and isinstance(b, dict):
        both = {k: _common(a[k], b[k]) for k in a if k in b}
        return {k: v[0] for k, v in both.items()}, {k: v[1] for k, v in both.items()}
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        pairs = [_common(x, y) for x, y in zip(a, b)]
        return [p[0] for p in pairs], [p[1] for p in pairs]
    return a, b


def made_from(doc: dict[str, Any]) -> Any:
    """Which pdfgraph2csv made a stored reading: the version pdf-stress
    wrote into it, or, in one kept from before it did (2026-12-28), the
    release and the options that version had."""
    ex = doc.get("extractor") or {}
    return ex.get("made_from") or (ex.get("version"), sorted(ex.get("options") or {}))


def stale(before: dict[str, Any] | None, after: dict[str, Any] | None, found: list[Diff]) -> list[Diff]:
    """The differences `found` between two stored readings, or, when they
    were made by two versions of pdfgraph2csv, one STALE_READING in their
    place: it is the program that changed between them, not its reading of
    the changed file."""
    if not found or before is None or after is None or made_from(before) == made_from(after):
        return found
    was, now = (str((d.get("extractor") or {}).get("made_from") or "a version not noted") for d in (after, before))
    out = diff("STALE_READING", None, found[0].get("step"), now, was, note="made by another version; read the changed file again", count=len(found))
    out["step"] = found[0].get("step")
    return [out]


def compare_docs(before: dict[str, Any] | None, after: dict[str, Any] | None, cls: str, step: str,
                 redrawn: bool = False, stored: bool = False) -> list[Diff]:
    """The differences between two readings of the same picture: graphs,
    then each graph's kind, axes, legend and columns (unless `redrawn`:
    a redrawing may change how text is set, so only the rows), then its
    rows in order, values within REDRAW_FRAC of their column's span when
    `redrawn`, else equal.  `stored`: readings kept from an earlier run,
    perhaps made by two versions of pdfgraph2csv - a field only one of them
    has is passed over (seed 20's afd3beb5288e, a field added between)."""
    out: list[Diff] = []
    if stored and before is not None and after is not None:
        before, after = _common(before, after)

    def add(g: int | None, what: str, expected: Any, got: Any) -> None:
        d = diff(cls, g, what, expected, got)
        d["step"] = step
        out.append(d)

    if before is None and after is None:
        # (no reading either way - a time limit, the page three times over:
        # nothing to compare; seed 14's 5e8b57521b61, 5000 points)
        return out
    if before is None or after is None:
        add(None, "run", "output" if before else "no output", "output" if after else "no output")
        return out
    ga, gb = before.get("graphs") or [], after.get("graphs") or []
    if len(ga) != len(gb):
        add(None, "graphs", len(ga), len(gb))
        return out
    for a, b in zip(ga, gb):
        va, vb = _graph_view(a), _graph_view(b)
        gno = va["graph"]
        keys = ("page", "graph", "kind") if redrawn else ("page", "graph", "kind", "axes", "legend", "columns")
        for k in keys:
            if not _same(va[k], vb[k], 0.0):
                # (the first place they differ, by its key path: the whole
                # record cut at 120 characters hid it - seed 14's mutool
                # case, 2f1e039e7009)
                path, ea, eb = first_difference(va[k], vb[k], k)
                add(gno, k, _short(ea), _short(eb))
                out[-1]["note"] = path
        ra, rb = va["rows"], vb["rows"]
        if redrawn and len(ra) > len(rb):
            # (Poppler leaves out a bar of no height)
            ra = [r for r in ra if not (r["symbol"] == "bar" and 0 in (as_num(r.get("x")), as_num(r.get("y"))))]
        if len(ra) != len(rb):
            add(gno, "rows", len(ra), len(rb))
            continue
        spans = _spans(ra) if redrawn else {}

        def row_bad(x: dict[str, Any], y: dict[str, Any], spans: dict[str, float] = spans) -> list[str]:
            return [k for k in sorted(set(x) | set(y))
                    if not _same(x.get(k), y.get(k), (COLOUR_FRAC if k == "value" else REDRAW_FRAC) * spans.get(k, 0.0)
                                 if redrawn else 0.0)
                    and not (redrawn and _named_alike(x.get(k), y.get(k)))]

        bad = []
        used: set[int] = set()
        for i, x in enumerate(ra):
            # (in order; a redrawn row may have swapped with a neighbour)
            near = [i] + ([j for j in range(max(0, i - WINDOW), min(len(rb), i + WINDOW + 1)) if j != i]
                          if redrawn else [])
            j = next((j for j in near if j not in used and not row_bad(x, rb[j])), None)
            if j is not None:
                used.add(j)
                continue
            y = rb[i]
            bad += [(i, k, x.get(k), y.get(k)) for k in row_bad(x, y)]
        if bad:
            i, k, e, g = bad[0]
            d = diff(cls, gno, "values", _short(e), _short(g), count=len(bad))
            d["step"] = step
            d["note"] = "row {} {}; {}".format(i + 1, k, ", ".join(sorted({b[1] for b in bad})[:SAMPLE]))
            out.append(d)
    return out


def _short(v: Any) -> Any:
    """A value small enough for a difference's record."""
    s = repr(v)
    return v if len(s) <= 120 else s[:117] + "..."


def check(cid: str, own_pp: str, pdf: str, d: str, make: Callable[[str, str, str], None],
          read: Runner, before: dict[str, Any] | None) -> tuple[list[Diff], list[str]]:
    """The invariance differences of one case: its PDF through each
    post-processor this machine has (made by `make(name, src, dst)`), and
    three times over read with -j 1 and -j 2 (`read(pdf, extra options,
    tag)` gives a reading's JSON).  Returns the differences and the
    checks run."""
    import os
    out: list[Diff] = []
    done: list[str] = []
    for p in posts_available(own_pp):
        dst = os.path.join(d, f"inv-{p}.pdf")
        try:
            make(p, pdf, dst)
        except Exception as e:  # noqa: BLE001 - a post-processor's own failure is not the reader's
            done.append(f"pp {p} failed: {type(e).__name__}")
            continue
        after = read(dst, [], f".inv-{p}")
        found = compare_docs(before, after, "PP_CHANGED", "pp " + p, redrawn=p in REDRAW_POSTS)
        out += found
        done.append("pp " + p)
        if not found:
            # (kept, with its reading, when the reading changed: the bundle
            # carries them, and --recompare compares them again - a gs or
            # mutool difference could not be looked at elsewhere)
            os.remove(dst)
    many = os.path.join(d, "inv-pages.pdf")
    try:
        repeat_pages(pdf, many)
    except Exception:  # noqa: BLE001 - pikepdf could not copy the page: no check
        return out, done
    one = read(many, ["-j", "1"], ".inv-j1")
    two = read(many, ["-j", "2"], ".inv-j2")
    found = compare_docs(one, two, "JOBS_CHANGED", "jobs")
    out += found
    done.append("jobs")
    if not found:
        os.remove(many)
    return out, done
