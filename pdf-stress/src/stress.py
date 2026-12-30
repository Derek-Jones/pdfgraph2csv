"""stress.py: the work of pdf-stress.sh (SPEC.md): generate cases, draw them,
run pdfgraph2csv on them, compare its output with the truth, report.

Run by pdf-stress.py as python3 -I stress.py --src DIR ... from its copy
in OUT/_build/src; the modules beside it (dims, cases, generate, compare,
post, report, ...) are put on the path explicitly (no script directory on
sys.path under -I).
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import math
import os
import shutil
import subprocess
import sys
import threading
import time
from typing import Any, Callable

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import cases
import compare
import dims
import envinfo
import generate
import invariance
import lattice_rules
import outputs
import post
import report
import transforms

VERSION = "2026-12-16"
SRC = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable or "python3"


# --------------------------------------------------------------- helpers
def jload(path: str) -> Any:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def jdump(obj: Any, path: str) -> None:
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=1, sort_keys=True, ensure_ascii=False)
    os.replace(tmp, path)


def parse_dims(expr: str | None) -> dict[str, list[str]]:
    """'kind=box,vio;tx=outlined' -> {'kind': ['box', 'vio'], 'tx': ['outlined']}"""
    out: dict[str, list[str]] = {}
    if not expr:
        return out
    for part in expr.split(";"):
        if not part.strip():
            continue
        k, _, v = part.partition("=")
        k = k.strip()
        if k not in dims.VALUES and k != "route":
            raise SystemExit(f"pdf-stress.sh: unknown factor {k} (see --list dims)")
        vals = [x.strip() for x in v.split(",") if x.strip()]
        for x in vals:
            if k != "route" and x not in dims.VALUES[k]:
                raise SystemExit(f"pdf-stress.sh: {k} has no value {x} (see --list dims)")
        out[k] = vals
    return out


def to_r(obj: Any) -> str:
    """A JSON value as R source (no jsonlite needed)."""
    if obj is None:
        return "NULL"
    if isinstance(obj, bool):
        return "TRUE" if obj else "FALSE"
    if isinstance(obj, (int, float)):
        if isinstance(obj, float) and not math.isfinite(obj):
            return "NA"
        return repr(float(obj)) if isinstance(obj, float) else str(obj)
    if isinstance(obj, str):
        # (letters beyond ASCII as \\u escapes: R marks those UTF-8 in any
        # locale; source() read the plain letters in the native encoding, and
        # a non-UTF-8 session drew "na..ve" - bundle of 2026-12-17, seed 16)
        body = obj.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
        return '"{}"'.format("".join(c if ord(c) < 128 else
                                     ("\\u{%04x}" % ord(c)) if ord(c) <= 0xFFFF else
                                     ("\\U{%x}" % ord(c)) for c in body))
    if isinstance(obj, dict):
        return "list({})".format(", ".join(f"`{k}` = {to_r(v)}" for k, v in obj.items()))
    if isinstance(obj, list):
        if obj and all(isinstance(x, (int, float)) and not isinstance(x, bool) or x is None for x in obj) \
                and any(x is not None for x in obj):
            return "c({})".format(", ".join("NA" if x is None else to_r(float(x)) for x in obj))
        if obj and all(isinstance(x, str) or x is None for x in obj) and any(isinstance(x, str) for x in obj):
            return "c({})".format(", ".join("NA" if x is None else to_r(x) for x in obj))
        return "list({})".format(", ".join(to_r(x) for x in obj))
    raise TypeError(type(obj))


# ------------------------------------------------------------- rendering
TOOLS_FAMILIES = ("asymptote", "plotutils", "grace", "pyx", "pstricks", "veusz", "grap", "pygal")


class Unsupported(Exception):
    pass


def _call(cmd: list[str], log: Any, timeout: int, cwd: str | None = None) -> None:
    log.write("$ {}\n".format(" ".join(cmd)))
    log.flush()
    try:
        r = subprocess.run(cmd, stdout=log, stderr=subprocess.PIPE, timeout=timeout, cwd=cwd, check=False)
    except subprocess.TimeoutExpired:
        raise post.StepFailed("timeout")
    err = r.stderr.decode("utf-8", "replace")
    log.write(err)
    log.write("exit %d\n" % r.returncode)
    if r.returncode == 3 and "UNSUPPORTED" in err:
        raise Unsupported(err.split("UNSUPPORTED:", 1)[1].strip().splitlines()[0])
    if r.returncode != 0:
        tail = [x for x in err.strip().splitlines() if x.strip()][-1:]
        # (the script's name: python's is after -I, R's after --vanilla)
        script = next((c for c in cmd[1:] if not c.startswith("-")), cmd[0]) if cmd[0] in (PY, "Rscript") else cmd[0]
        raise post.StepFailed("%s exit %d%s" % (os.path.basename(script), r.returncode,
                                                 (": " + tail[0][:200]) if tail else ""))


def render(case: dict[str, Any], d: str, log: Any, timeout: int) -> str:
    """Draw the case; return the PDF as drawn (before section 3.8-3.10 steps)."""
    route = case["route"]
    fam, how = route.split("/", 1)
    cj = os.path.join(d, "case.json")
    pdf = os.path.join(d, "drawn.pdf")
    if fam in ("matplotlib", "seaborn"):
        if how.startswith("svg-"):
            svg = os.path.join(d, "drawn.svg")
            _call([PY, "-I", os.path.join(SRC, "render_mpl.py"), cj, svg, "svg"], log, timeout)
            post.svg_to_pdf(how[4:], svg, pdf, log, timeout)
        elif how == "ps":
            ps = os.path.join(d, "drawn.ps")
            _call([PY, "-I", os.path.join(SRC, "render_mpl.py"), cj, ps, "ps"], log, timeout)
            post.ps_to_pdf(ps, pdf, log, timeout)
        else:
            _call([PY, "-I", os.path.join(SRC, "render_mpl.py"), cj, pdf, how], log, timeout)
        return pdf
    if fam in ("ggplot2", "base-r", "lattice"):
        spec = os.path.join(d, "spec.R")
        with open(spec, "w", encoding="utf-8") as f:
            f.write("S <- {}\n".format(to_r(case["data"])))
        script = os.path.join(SRC, {"ggplot2": "render_ggplot.R", "base-r": "render_baser.R",
                                    "lattice": "render_lattice.R"}[fam])
        if how in ("svg", "svglite"):
            svg = os.path.join(d, "drawn.svg")
            _call(["Rscript", "--vanilla", script, spec, svg, how], log, timeout)
            post.svg_to_pdf("rsvg", svg, pdf, log, timeout)
        elif how == "tikz":
            # (tikzDevice writes a standalone LaTeX file: pdflatex sets it)
            tex = os.path.join(d, "drawn.tex")
            _call(["Rscript", "--vanilla", script, spec, tex, how], log, timeout)
            post.latex_to_pdf("pdflatex", tex, pdf, log, timeout)
        elif how == "postscript":
            ps = os.path.join(d, "drawn.ps")
            _call(["Rscript", "--vanilla", script, spec, ps, how], log, timeout)
            post.ps_to_pdf(ps, pdf, log, timeout)
        else:
            _call(["Rscript", "--vanilla", script, spec, pdf, how], log, timeout)
        return pdf
    if fam in TOOLS_FAMILIES:
        # (one renderer for the tools drawn from a small source file of
        # their own: Asymptote, GNU plotutils, Grace, PyX, PSTricks, Veusz,
        # grap and groff, pygal)
        _call([PY, "-I", os.path.join(SRC, "render_tools.py"), cj, pdf, route], log, timeout, cwd=d)
        return pdf
    module = {"excel": "office", "powerpoint": "office"}.get(fam, fam.replace("-", "_"))
    script = os.path.join(SRC, f"render_{module}.py")
    if not os.path.exists(script):
        raise Unsupported(f"no renderer for {fam} yet")
    _call([PY, "-I", script, cj, pdf, how], log, timeout, cwd=d)
    return pdf


PAINT_OPS = {"S", "s", "f", "F", "f*", "B", "B*", "b", "b*"}
TEXT_OPS = {"Tj", "TJ", "'", '"'}
BLANK_PT = 2.0       # a page whose painted paths all lie within 2 pt draws nothing


def drawn_nothing(pdf: str) -> str | None:
    """A reason when the PDF as drawn holds no vector drawing to read: an
    empty page, or paths all within 2 pt (LibreOffice printed an Excel
    chart sheet as a chart of no size), or one picture (R's svg device made
    a whole heat map one image) - bundle 2026-12-15, 3b6088e820fe and
    0ae640b6df5a.  None when it has text or painted paths, or cannot be
    read."""
    try:
        import pikepdf
    except ImportError:
        return None
    text = images = shading = 0
    painted: list[tuple[float, float]] = []

    def mul(a: tuple[float, ...], b: tuple[float, ...]) -> tuple[float, ...]:
        return (a[0] * b[0] + a[1] * b[2], a[0] * b[1] + a[1] * b[3], a[2] * b[0] + a[3] * b[2],
                a[2] * b[1] + a[3] * b[3], a[4] * b[0] + a[5] * b[2] + b[4], a[4] * b[1] + a[5] * b[3] + b[5])

    try:
        with pikepdf.open(pdf) as doc:
            seen: set[tuple[int, int]] = set()

            def walk(obj: Any, res: Any, ctm: tuple[float, ...], depth: int) -> None:
                nonlocal text, images, shading
                stack: list[tuple[float, ...]] = []
                pts: list[tuple[float, float]] = []
                for operands, op in pikepdf.parse_content_stream(obj):
                    o = str(op)
                    v = [float(x) for x in operands if isinstance(x, (int, float)) or type(x).__name__ == "Decimal"] \
                        if o in ("cm", "m", "l", "c", "v", "y", "re") else []
                    if o == "q":
                        stack.append(ctm)
                    elif o == "Q" and stack:
                        ctm = stack.pop()
                    elif o == "cm" and len(v) == 6:
                        ctm = mul(tuple(v), ctm)
                    elif o in ("m", "l", "c", "v", "y", "re"):
                        xy = [(v[0], v[1]), (v[0] + v[2], v[1] + v[3])] if o == "re" and len(v) == 4 else \
                            list(zip(v[0::2], v[1::2]))
                        pts += [(ctm[0] * x + ctm[2] * y + ctm[4], ctm[1] * x + ctm[3] * y + ctm[5]) for x, y in xy]
                    elif o in PAINT_OPS:
                        painted.extend(pts)
                        pts = []
                    elif o == "n":
                        pts = []
                    elif o == "sh":
                        shading += 1
                    elif o in TEXT_OPS:
                        text += 1
                    elif o == "Do" and operands and res is not None and "/XObject" in res:
                        xo = res.XObject.get(str(operands[0]))
                        if xo is None:
                            continue
                        if xo.get("/Subtype") == "/Image":
                            images += 1
                        elif xo.get("/Subtype") == "/Form" and depth < 8 and xo.objgen not in seen:
                            seen.add(xo.objgen)
                            m = [float(x) for x in xo.get("/Matrix", [1, 0, 0, 1, 0, 0])]
                            walk(xo, xo.get("/Resources", res), mul(tuple(m), ctm), depth + 1)
            for page in doc.pages:
                walk(page, page.obj.get("/Resources"), (1.0, 0.0, 0.0, 1.0, 0.0, 0.0), 0)
    except Exception:  # noqa: BLE001 - an unreadable PDF is pdfgraph2csv's to judge
        return None
    if text or shading:
        return None
    if painted:
        xs, ys = [p[0] for p in painted], [p[1] for p in painted]
        if max(xs) - min(xs) > BLANK_PT or max(ys) - min(ys) > BLANK_PT:
            return None
    return "drawn as a picture" if images else "drawn as an empty page"


# ----------------------------------------------------------- truth check
def truth_check(case: dict[str, Any], pdf: str, log: Any) -> str | None:
    """Section 10: measure a simple scatter plot independently (pdf-habits'
    extract.py, pikepdf) and fit the markers' page centres to the truth; a
    reason when they disagree."""
    f = case["factors"]
    if not (f["kind"] == "sc" and f["layout"] == "single" and f["series"] == "1" and f["scale"] == "lin"
            and f["special"] == "none" and f["ctx"] == "alone" and f["shape"] in ("circle", "square")
            and f["colour"] == "tab10" and f["values"] != "const" and int(f["n"]) <= 25):
        return None
    ex = os.path.join(SRC, "extract.py")
    if not os.path.exists(ex):
        return None
    out = pdf + ".measure.json"
    try:
        subprocess.run([PY, "-I", ex, pdf, out], stdout=log, stderr=log, timeout=120, check=True)
        m = jload(out)
    except (subprocess.SubprocessError, OSError, ValueError):
        return None
    finally:
        if os.path.exists(out):
            os.remove(out)
    want = (0x1F, 0x77, 0xB4)

    def near(c: str | None) -> bool:
        if not c or len(c) != 7:
            return False
        rgb = (int(c[1:3], 16), int(c[3:5], 16), int(c[5:7], 16))
        return max(abs(a - b) for a, b in zip(rgb, want)) <= 3

    size = float(f["msize"])
    cents = []
    for p in m["pages"][0]["paints"]:
        if not (near(p.get("fill")) or near(p.get("stroke"))) or p.get("clipped_away"):
            continue
        b = p["box"]
        w, h = b[2] - b[0], b[3] - b[1]
        # (a marker filled and then stroked in two paints is one: LibreOffice's
        # Excel markers - bundle 2026-12-15 redrawn, "measured 14 markers")
        if 0 < w <= size * 3 + 2 and 0 < h <= size * 3 + 2 and \
                not any(abs(c[0] - p["centre"][0]) <= 0.01 and abs(c[1] - p["centre"][1]) <= 0.01 for c in cents):
            cents.append(p["centre"])
    rows = case["expect"]["graphs"][0]["rows"]
    if len(cents) != len(rows):
        if len(cents) == 0:
            return None             # drawn some other way (glyphs, forms): not measured
        return "measured %d markers of the series colour, truth has %d" % (len(cents), len(rows))
    if len(rows) < 3:
        return None
    rows = sorted(rows, key=lambda r: r["x"])
    cents = sorted(cents, key=lambda c: c[0])
    for k, axis in ((0, "x"), (1, "y")):
        tv = [float(r[axis]) for r in rows]
        pv = [float(c[k]) for c in cents]
        mt, mp = sum(tv) / len(tv), sum(pv) / len(pv)
        var = sum((a - mt) ** 2 for a in tv)
        if var == 0:
            continue
        slope = sum((a - mt) * (b - mp) for a, b in zip(tv, pv)) / var
        resid = max(abs(b - (mp + slope * (a - mt))) for a, b in zip(tv, pv))
        span = max(pv) - min(pv) or 1.0
        if resid > 0.01 * span + 0.5:
            return f"marker centres off a line through the truth along {axis} by {resid:.2f} pt"
    return None


# --------------------------------------------------------- pdfgraph2csv
def p2c_cmd(p2c: str) -> list[str]:
    if p2c.endswith(".py"):
        return [PY, "-I", os.path.join(SRC, "run_p2c.py"), p2c]
    return p2c.split()


_VERSIONS: dict[str, str] = {}


def p2c_version(p2c: str) -> str:
    """What pdfgraph2csv says of itself (--version: its release and
    commit), asked once."""
    if p2c not in _VERSIONS:
        try:
            r = subprocess.run(p2c_cmd(p2c) + ["--version"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=60, check=False)
            _VERSIONS[p2c] = r.stdout.decode("utf-8", "replace").strip()
        except (OSError, subprocess.SubprocessError):
            _VERSIONS[p2c] = ""
    return _VERSIONS[p2c]


def run_p2c(args: argparse.Namespace, case: dict[str, Any], pdf: str, d: str,
            producers: str | None, tag: str = "", more_env: dict[str, str] | None = None) -> dict[str, Any]:
    out = os.path.join(d, f"case{tag}.p2c.json")
    meta = os.path.join(d, f"case{tag}.meta.csv")
    why = os.path.join(d, f"case{tag}.why")
    # (--internal, PDFPOINTS_PROVENANCE and PDFPOINTS_WHY: the steps that
    # made each graph, axis and row, so that the report can group the
    # failures by the step behind them - compare.add_cause)
    peak = os.path.join(d, f"case{tag}.peak")
    prog = p2c_cmd(args.pdfgraph2csv)
    if prog[:2] == [PY, "-I"]:
        prog = [PY, "-I", os.path.join(SRC, "measure.py"), peak] + prog[2:]
    cmd = prog + [pdf, "--json", "--internal", "-o", out, "-meta", meta] + list(case["options"])
    env = dict(os.environ, PDFPOINTS_PROVENANCE="1", PDFPOINTS_WHY=why, **(more_env or {}))
    if getattr(args, "rule_counts", ""):
        env.update(PDFPOINTS_RULE_MATCHES=args.rule_counts, PDFPOINTS_RULE_LINES="1")     # (match_rules.py)
    if producers:
        cmd += ["--producers", producers]
    t0 = time.time()
    timed_out = mem_out = False
    rc: int | None = None
    err = ""

    def limit() -> None:
        try:
            import resource
            lim = int(args.max_memory) * 1024 * 1024
            resource.setrlimit(resource.RLIMIT_AS, (lim, lim))
        except (ImportError, ValueError, OSError):
            pass

    for p in (out, meta, why, peak):
        if os.path.exists(p):
            os.remove(p)
    try:
        r = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=args.p2c_timeout, env=env,
                           preexec_fn=limit if args.max_memory and os.name == "posix" else None, check=False)
        rc = r.returncode
        err = r.stderr.decode("utf-8", "replace")
        if "MemoryError" in err or "out of memory" in err.lower():
            mem_out = True
    except subprocess.TimeoutExpired as e:
        timed_out = True
        err = (e.stderr or b"").decode("utf-8", "replace")
    wall = time.time() - t0
    with open(os.path.join(d, f"p2c{tag}.stderr"), "w", encoding="utf-8") as f:
        f.write(err)
    doc = None
    if os.path.exists(out):
        try:
            doc = jload(out)
        except ValueError:
            doc = None
    mem = None
    if os.path.exists(peak):
        with open(peak, encoding="utf-8") as f:
            mem = float(f.read())
        os.remove(peak)
    if doc:
        # (the reading says which version made it: readings kept in a
        # bundle are compared again later, when some have been made anew -
        # invariance.stale)
        doc.setdefault("extractor", {})["made_from"] = p2c_version(args.pdfgraph2csv)
        with open(out, "w", encoding="utf-8") as f:
            json.dump(doc, f, ensure_ascii=False)
        mem = mem or (doc.get("extractor") or {}).get("peak_memory_mb")
    why_text = None
    if os.path.exists(why):
        with open(why, encoding="utf-8") as f:
            why_text = f.read()
    return {"doc": doc, "stderr": err, "rc": rc, "timed_out": timed_out, "memory_out": mem_out,
            "wall": round(wall, 2), "memory_mb": mem, "command": cmd, "why": why_text}


def marks_of(case: dict[str, Any]) -> int:
    return sum(len(g["rows"]) for g in case["expect"]["graphs"])


def over_limit(case: dict[str, Any], cls: str, got: float, most: float, unit: str) -> list[dict[str, Any]]:
    """A reading that took more than it may: a warning, but an error on a
    page with no graph, where finding so within the limits is all there is
    to get right."""
    if got <= most:
        return []
    d = compare.diff(cls, None, None, f"{most:.0f} {unit}", f"{got:.0f} {unit}", note=f"{marks_of(case)} marks")
    if case["factors"]["kind"] in dims.PAGE_KINDS:
        d["severity"] = "error"
    return [d]


SLOW_BASE_S = 10.0        # a page read in 10 s is not slow, whatever it holds
SLOW_PER_1000_S = 5.0     # nor one read in 5 s a thousand marks


def slow_reading(case: dict[str, Any], seconds: float) -> list[dict[str, Any]]:
    """SLOW: over SLOW_BASE_S seconds and SLOW_PER_1000_S for each thousand
    marks drawn (pages of 117 to 280 s were found by hand)."""
    return over_limit(case, "SLOW", seconds, SLOW_BASE_S + SLOW_PER_1000_S * marks_of(case) / 1000, "s")


HIGH_BASE_MB = 250.0      # a page read in 250 MB takes no undue memory, whatever it holds
HIGH_PER_1000_MB = 50.0   # nor one read in 50 MB more a thousand marks


def high_memory(case: dict[str, Any], mb: float | None) -> list[dict[str, Any]]:
    """MEMORY_HIGH: pdfgraph2csv's own peak memory over HIGH_BASE_MB and
    HIGH_PER_1000_MB for each thousand marks drawn.  (measure.py's
    figure; pdfgraph2csv's own is right from 287f6e1 of 2026-12-28 on.)"""
    return over_limit(case, "MEMORY_HIGH", mb or 0.0, HIGH_BASE_MB + HIGH_PER_1000_MB * marks_of(case) / 1000, "MB")


def check_model(args: argparse.Namespace, case: dict[str, Any], pdf: str, d: str, producers: str | None) -> list[dict[str, Any]]:
    """MODEL_CHECK: the program's own checks of its records after every step
    (PDFPOINTS_CHECK_MODEL=1) stopped the reading."""
    r = run_p2c(args, case, pdf, d, producers, tag=".model", more_env={"PDFPOINTS_CHECK_MODEL": "1"})
    fault = next((ln for ln in r["stderr"].splitlines() if "could not be analysed" in ln or "Error" in ln), "")
    return [compare.diff("MODEL_CHECK", None, None, None, fault[:300])] if fault and not r["timed_out"] and not r["memory_out"] else []


def csv_sampled(cid: str, every: int) -> bool:
    """Is case `cid` one whose CSV output is checked: one in `every`, by
    its id (0: none)."""
    return every > 0 and int(cid, 16) % every == 0


def run_csv(args: argparse.Namespace, case: dict[str, Any], pdf: str, d: str, producers: str | None) -> list[dict[str, Any]]:
    """pdfgraph2csv run again for its CSV files (no -o: one per graph, in
    d/csv), checked against its JSON (outputs.check_csv)."""
    cdir = os.path.join(d, "csv")
    if os.path.isdir(cdir):
        shutil.rmtree(cdir)
    os.makedirs(cdir)
    cmd = p2c_cmd(args.pdfgraph2csv) + [pdf, "--dir", cdir] + list(case["options"])
    if producers:
        cmd += ["--producers", producers]
    try:
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=args.p2c_timeout, check=False)
    except subprocess.TimeoutExpired:
        return [compare.diff("CSV_FILE", None, "run", "finish", "timed out")]
    doc = jload(os.path.join(d, "case.p2c.json")) if os.path.exists(os.path.join(d, "case.p2c.json")) else {}
    return outputs.check_csv(doc, cdir, os.path.splitext(os.path.basename(pdf))[0])


def self_check_diffs(checks: list[str], diffs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """SELF_CHECK_MISSED: the case fails but pdfgraph2csv noted no check;
    SELF_CHECK_FALSE: it noted checks but the case passes (info: they
    rate the checks, report.self_checks)."""
    fails = not compare.passed(diffs)
    if fails and not checks:
        return [compare.diff("SELF_CHECK_MISSED", None, None, "a check", None)]
    if not fails and checks:
        return [compare.diff("SELF_CHECK_FALSE", None, None, None, checks[:5], count=len(checks))]
    return []


# --------------------------------------------------------------- a case
def run_case(args: argparse.Namespace, d: str) -> dict[str, Any]:
    case = jload(os.path.join(d, "case.json"))
    res: dict[str, Any] = {"id": case["id"], "route": case["route"], "set": case["set"],
                           "factors": case["factors"], "status": None,
                           "scenario": (case.get("scenario") or {}).get("name", "")}
    log_path = os.path.join(d, "render.log")
    t0 = time.time()
    final = os.path.join(d, "case.pdf")
    suspect = None
    with open(log_path, "w", encoding="utf-8") as log:
        try:
            drawn = render(case, d, log, args.timeout)
            blank = drawn_nothing(drawn)
            if blank:
                raise post.StepFailed(blank)
            suspect = truth_check(case, drawn, log)      # the PDF as drawn, before page and post steps
            res["steps"] = post.finish(drawn, final, case["factors"], case["data"]["caption"], log, args.timeout)
        except Unsupported as e:
            res.update(status="unsupported", reason=str(e))
        except post.StepFailed as e:
            res.update(status="render_timeout" if "timeout" in str(e) else "render_failed", reason=str(e))
        except Exception as e:  # noqa: BLE001 - a renderer's own error: recorded, never fatal
            res.update(status="render_failed", reason=f"{type(e).__name__}: {e}")
    res["render_s"] = round(time.time() - t0, 2)
    for name in ("drawn.pdf", "drawn.svg", "drawn.ps", "drawn.html"):
        p = os.path.join(d, name)
        if os.path.exists(p):
            os.remove(p)
    if res["status"]:
        res["diffs"] = [compare.diff(res["status"].upper(), None, None, None, res.get("reason"))]
        jdump(res["diffs"], os.path.join(d, "diff.json"))
        jdump(res, os.path.join(d, "result.json"))
        return res
    if suspect:
        res.update(status="truth_suspect", reason=suspect)
        res["diffs"] = [compare.diff("TRUTH_SUSPECT", None, None, None, suspect)]
        jdump(res["diffs"], os.path.join(d, "diff.json"))
        jdump(res, os.path.join(d, "result.json"))
        return res
    prod = None if args.producers in ("shipped", "both") else args.producers
    r = run_p2c(args, case, final, d, prod)
    diffs = compare.compare(case, r["doc"], r["stderr"], r["rc"], r["timed_out"], r["memory_out"], why=r["why"])
    if r["rc"] == 0:
        diffs += slow_reading(case, r["wall"])
    if r["doc"] is not None and r["rc"] == 0:
        # (the other outputs: the meta file and the graphs' numbers always,
        # the CSV files for one case in --csv-every - outputs.py)
        diffs += outputs.check_meta(case, r["doc"], os.path.join(d, "case.meta.csv"))
        diffs += outputs.check_numbering(r["doc"], case["factors"].get("rot", "0") != "0")
        if csv_sampled(case["id"], getattr(args, "csv_every", 0)):
            res["csv_checked"] = True
            diffs += run_csv(args, case, final, d, prod)
        diffs += high_memory(case, r["memory_mb"])
        if csv_sampled(case["id"][::-1], getattr(args, "model_every", 0)) and int(case["factors"]["n"]) < 5000:
            res["model_checked"] = True
            diffs += check_model(args, case, final, d, prod)
        # (the same picture changed in form: after the post-processors this
        # machine has, and read with -j 1 and -j 2 - invariance.py)
        if invariance.sampled(case["id"], getattr(args, "invariance_every", 0)):
            def read(pdf: str, extra: list[str], tag: str) -> dict[str, Any] | None:
                rr = run_p2c(args, dict(case, options=list(case["options"]) + extra), pdf, d, prod, tag=tag)
                return rr["doc"] if rr["rc"] == 0 else None

            def make(name: str, src: str, dst: str) -> None:
                with open(log_path, "a", encoding="utf-8") as lg:
                    post.postprocess(name, src, dst, lg, args.timeout)

            inv, done = invariance.check(case["id"], case["factors"].get("pp", "none"), final, d, make, read, r["doc"])
            res["invariance"] = done
            diffs += inv
    # (pdfgraph2csv's own checks that fired on its graphs - the why lines'
    # "checks:", not the JSON's "checks", which holds the measures of every
    # graph - kept for every case, passed or not: report.self_checks)
    whys = compare.parse_why(r["why"] or "")
    res["self_checks"] = sorted({c for w in whys.values() for c in (w.get("checks") or [])} |
                                ({"axes left unpaired"} if whys.get("none") or whys.get("unpaired") else set()))
    diffs += self_check_diffs(res["self_checks"], diffs)
    res.update(p2c_version=p2c_version(args.pdfgraph2csv), p2c_s=r["wall"], memory_mb=r["memory_mb"], diffs=diffs, p2c_rc=r["rc"], p2c_timed_out=r["timed_out"],
               p2c_memory_out=r["memory_out"],
               status="pass" if compare.passed(diffs) else "fail")
    res["errors"] = sum(1 for x in diffs if x["severity"] == "error")
    res["warnings"] = sum(1 for x in diffs if x["severity"] == "warning")
    res["classes"] = sorted({x["class"] for x in diffs if x["severity"] in ("error", "warning")})
    res["p2c_command"] = " ".join(os.path.basename(c) if i < 6 else c for i, c in enumerate(r["command"]))
    if args.producers == "both":
        r2 = run_p2c(args, case, final, d, "none", tag=".noprofiles")
        d2 = compare.compare(case, r2["doc"], r2["stderr"], r2["rc"], r2["timed_out"], r2["memory_out"], why=r2["why"])
        res["status_no_profiles"] = "pass" if compare.passed(d2) else "fail"
        res["classes_no_profiles"] = sorted({x["class"] for x in d2 if x["severity"] == "error"})
    jdump(diffs, os.path.join(d, "diff.json"))
    jdump(res, os.path.join(d, "result.json"))
    if res["status"] == "pass" and args.keep != "all":
        prune_passed(d)
    elif args.keep == "none":
        p = os.path.join(d, "case.pdf")
        if os.path.exists(p):
            os.remove(p)
    return res


def prune_passed(d: str) -> None:
    """A passed case needs only its result.json (which holds its factors,
    route and set for the reports, --resume and --baseline): every other
    file - the PDFs, the drawing tool's sources and intermediate files,
    pdfgraph2csv's output, the logs, case.json (made again from the seed
    when needed) - is deleted to save disk space."""
    for name in os.listdir(d):
        if name == "result.json":
            continue
        p = os.path.join(d, name)
        if os.path.isdir(p) and not os.path.islink(p):
            shutil.rmtree(p, ignore_errors=True)
        else:
            try:
                os.remove(p)
            except OSError:
                pass


# ------------------------------------------------------------- generate
def space_for(args: argparse.Namespace) -> tuple[generate.Space, dict[str, object]]:
    disc = dims.discover(os.path.join(args.out, "_build", "routes.json"))
    routes = dims.available_routes(disc)
    want = [r for r in (args.routes or "").split(",") if r]
    if args.route_args:
        want += args.route_args
    if want:
        bad = [r for r in want if r not in dims.ROUTES and not any(x.startswith(r + "/") for x in dims.ROUTES)]
        if bad:
            raise SystemExit("pdf-stress.sh: unknown route {} (see --list routes)".format(", ".join(bad)))
        routes = [r for r in routes if r in want or r.split("/")[0] in want]
    if not routes:
        raise SystemExit(3)
    only, skip = parse_dims(args.only_dims), parse_dims(args.skip_dims)
    if "route" in only:
        # (popped once: inside the comprehension it was popped for every
        # route, a KeyError from the second on)
        wanted = only.pop("route")
        routes = [r for r in routes if r in wanted]
    if "route" in skip:
        routes = [r for r in routes if r not in skip.pop("route")]
    if args.post and args.post != "cycle":
        only["pp"] = ["none"] if args.post == "none" else args.post.split(",")
    sp = generate.Space(routes, disc, only, skip)
    return sp, disc


def make_cases(args: argparse.Namespace) -> list[dict[str, Any]]:
    sp, _disc = space_for(args)
    sets = args.set.split(",")
    if "all" in sets:
        sets = ["corpus", "pairwise", "random"]
    out: list[dict[str, Any]] = []
    seen = set()

    def add(a: dict[str, str], set_name: str, scen: dict[str, str] | None = None) -> None:
        c = cases.build(a, args.seed, set_name, args.tol_frac, scen)
        if c["id"] not in seen:
            seen.add(c["id"])
            out.append(c)

    for s in sets:
        if s == "corpus":
            names = tuple(x for x in args.scenarios.split(",") if x)
            for a, scen in generate.corpus(sp):
                if not names or scen["name"].startswith(names):
                    add(a, "corpus", scen)
        elif s == "pairwise":
            for a in generate.pairwise(sp, args.seed, most=args.max_changed):
                add(a, "pairwise")
        elif s == "random":
            for a in generate.random_cases(sp, args.seed, args.n, args.max_changed):
                add(a, "random")
        elif s == "ordinary":
            for a in generate.ordinary(sp, args.seed, args.n):
                add(a, "ordinary")
        elif s == "smoke":
            for a in generate.smoke(sp):
                add(a, "smoke")
        elif s == "onefactor":
            for a in generate.onefactor(sp):
                add(a, "onefactor")
        else:
            raise SystemExit(f"pdf-stress.sh: --set: corpus, pairwise, random, ordinary, smoke, onefactor or all, not {s}")
    if args.max_cases:
        out = out[: args.max_cases]
    return out


# ------------------------------------------------------------------ run
def cmd_run(args: argparse.Namespace) -> int:
    os.makedirs(os.path.join(args.out, "cases"), exist_ok=True)
    if args.only_case:
        ids = []
        for i in args.only_case.split(","):
            # (a case.json, or a bundle's case directory holding one: that
            # case drawn again as it is - a shrunk case, which no seed makes;
            # scratch redraw.py did this before, handoff 2026-12-15c)
            path = os.path.join(i, "case.json") if os.path.isdir(i) else i
            if path.endswith(".json") and os.path.isfile(path):
                c = jload(path)
                if not isinstance(c, dict) or "id" not in c or "factors" not in c:
                    raise SystemExit(f"pdf-stress.sh: --only-case: {path} is not a case.json")
                dd = os.path.join(args.out, "cases", c["id"])
                os.makedirs(dd, exist_ok=True)
                jdump(c, os.path.join(dd, "case.json"))
                i = c["id"]
            ids.append(i)
        dirs = [os.path.join(args.out, "cases", i) for i in ids]
        missing = [i for i, dd in zip(ids, dirs) if not os.path.exists(os.path.join(dd, "case.json"))]
        if missing:
            made = {c["id"]: c for c in make_cases(args)}
            for i in missing:
                if i not in made:
                    raise SystemExit(f"pdf-stress.sh: no case {i} with this seed, these routes and dims")
                os.makedirs(os.path.join(args.out, "cases", i), exist_ok=True)
                jdump(made[i], os.path.join(args.out, "cases", i, "case.json"))
        todo = dirs
        order_file = os.path.join(args.out, "cases.txt")
        listed = []
        if os.path.exists(order_file):
            with open(order_file) as f:
                listed = [x.strip() for x in f if x.strip()]
        with open(order_file, "w") as f:
            f.write("\n".join(listed + [i for i in ids if i not in listed]) + "\n")
    elif args.rerun_failed:
        todo = []
        for i in sorted(os.listdir(os.path.join(args.out, "cases"))):
            rp = os.path.join(args.out, "cases", i, "result.json")
            if os.path.exists(rp) and jload(rp).get("status") == "fail":
                todo.append(os.path.join(args.out, "cases", i))
    else:
        cs = make_cases(args)
        todo = []
        order = []
        for c in cs:
            dd = os.path.join(args.out, "cases", c["id"])
            order.append(c["id"])
            # (a case done already keeps only what it left: a passed one
            # its result.json alone, prune_passed)
            if args.resume and os.path.exists(os.path.join(dd, "result.json")):
                continue
            os.makedirs(dd, exist_ok=True)
            cp = os.path.join(dd, "case.json")
            if not os.path.exists(cp) or jload(cp) != c:
                jdump(c, cp)
            todo.append(dd)
        with open(os.path.join(args.out, "cases.txt"), "w") as f:
            f.write("\n".join(order) + "\n")
        print("pdf-stress: %d cases (%d to run)" % (len(cs), len(todo)), flush=True)
        if args.dry_run:
            return dry_run(cs)
    deadline = time.time() + args.budget * 60 if args.budget else None
    done = 0
    t0 = time.time()
    stopped = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.jobs)) as ex:
        futs = {}
        it = iter(todo)
        for dd in it:
            futs[ex.submit(run_case, args, dd)] = dd
            if len(futs) >= args.jobs * 2:
                break
        while futs:
            fin, _ = concurrent.futures.wait(list(futs), return_when=concurrent.futures.FIRST_COMPLETED)
            for fu in fin:
                dd = futs.pop(fu)
                try:
                    res = fu.result()
                except Exception as e:  # noqa: BLE001 - pdf-stress's own failure: reported, the run goes on
                    res = {"id": os.path.basename(dd), "status": "render_failed", "reason": repr(e)}
                    jdump(res, os.path.join(dd, "result.json"))
                done += 1
                if args.progress:
                    print("[%d/%d %4.0fs] %s %-24s %s%s" % (done, len(todo), time.time() - t0, res["id"],
                                                            res.get("route", ""), res["status"],
                                                            (" " + ",".join(res.get("classes", []))
                                                             if res.get("classes") else "")), flush=True)
                if deadline and time.time() > deadline:
                    stopped = sum(1 for _ in it)
                    continue
                nxt = next(it, None)
                if nxt is not None:
                    futs[ex.submit(run_case, args, nxt)] = nxt
    if stopped:
        print("pdf-stress: --budget reached: %d cases not started" % stopped, flush=True)
    return 0


def dry_run(cs: list[dict[str, Any]]) -> int:
    from collections import Counter
    for title in ("set", "kind", "route"):
        cnt = Counter(c["factors"]["kind"] if title == "kind" else c[title] for c in cs)
        print(f"{title}:")
        for k, v in sorted(cnt.items(), key=lambda kv: (-kv[1], kv[0])):
            print("  %-28s %5d" % (k, v))
    return 0


# ---------------------------------------------------------------- shrink
# Settings that make a case slow to draw, slowest first: reset before the
# others, so that later steps render faster (post-processors, LaTeX page
# contexts, outlined text, turned and scaled pages, several panels).
SLOW_FIRST = ["pp", "habit", "ctx", "tx", "rot", "pscale", "layout", "overlay"]
# The data sizes n may shrink to, smallest first (section 9.3: data size
# halved; "1" is a special size, not a smaller case of the others).
N_SIZES = ["3", "7", "25", "200", "5000"]


class Shrinker:
    """One signature's example made smaller (section 9.3).  Each test draws
    the case again and runs pdfgraph2csv on it; a test keeps the failure
    when a difference of the same class, severity error, comes back.
    Results are remembered by assignment, so no case is drawn twice, and
    at most `budget` cases are drawn (checked before each one)."""

    def __init__(self, args: argparse.Namespace, case: dict[str, Any], cls: str, budget: int,
                 method: str = "ddmin", hint: dict[str, str] | None = None, step: str = "") -> None:
        self.args, self.case, self.cls, self.budget, self.method = args, case, cls, budget, method
        # (the pdfgraph2csv step the signature names: a smaller case must
        # fail at the same step, not only with the same class - another
        # step is another cause)
        self.cause = step
        # (the settings the signature names, {factor: value}: tried kept
        # alone first - see run)
        self.hint = hint or {}
        self.steps = 0
        # (a time limit for the signature, --shrink-seconds: seed 14's
        # JOBS_CHANGED took 786 s, the run 67 minutes on a 40-minute budget)
        self.deadline = time.time() + args.shrink_seconds if getattr(args, "shrink_seconds", 0) else None
        # (the checks that run on a sample of cases - invariance, the CSV
        # files - run on every case drawn here: a smaller case of a
        # PP_CHANGED was never checked, so never failed - "0 steps")
        if cls in ("PP_CHANGED", "JOBS_CHANGED") or cls.startswith(("CSV_", "COLUMN_")):
            self.args = argparse.Namespace(**vars(args))
            if cls in ("PP_CHANGED", "JOBS_CHANGED"):
                self.args.invariance_every = 1
            else:
                self.args.csv_every = 1
        self.memo: dict[tuple[tuple[str, str], ...], bool] = {}
        self.built: dict[tuple[tuple[str, str], ...], dict[str, Any]] = {}

    def fails(self, b: dict[str, str]) -> bool:
        key = tuple(sorted(b.items()))
        if key in self.memo:
            return self.memo[key]
        if dims.conflict(b):
            self.memo[key] = False             # (not a case that can be drawn: no step)
            return False
        if self.out_of_steps():
            return False                       # (out of steps or time: not tried, not remembered)
        c = cases.build(b, self.case["seed"], "shrink", self.args.tol_frac)
        d = os.path.join(self.args.out, "shrink", c["id"])
        with _SHRINK_LOCK:
            fresh = c["id"] not in _SHRINK_RESULTS
            if fresh:
                _SHRINK_RESULTS[c["id"]] = concurrent.futures.Future()
            fut = _SHRINK_RESULTS[c["id"]]
        if fresh:
            # (signatures shrunk in parallel may reach the same case: it is
            # drawn once, the others wait for its result)
            try:
                os.makedirs(d, exist_ok=True)
                jdump(c, os.path.join(d, "case.json"))
                fut.set_result(run_case(self.args, d))
            except BaseException as e:  # noqa: BLE001 - handed to every waiter
                fut.set_exception(e)
        self.steps += 1
        res = fut.result()
        ok = any(x["class"] == self.cls and x["severity"] == "error" and (not self.cause or x.get("step") == self.cause)
                 for x in res.get("diffs", []))
        self.memo[key] = ok
        if ok:
            self.built[key] = c
        return ok

    def out_of_steps(self) -> bool:
        return self.steps >= self.budget or (self.deadline is not None and time.time() > self.deadline)

    def run(self) -> dict[str, Any] | None:
        """The settings that differ from their defaults reset, and the data
        size made smaller, keeping each change after which the failure
        remains; the smallest failing case, or None if nothing could be
        changed.  First every setting reset at once (one step, when the
        failure needs none of them); then the data size, by a binary chop
        to the smallest size that still fails (smaller data draws faster
        in every later step); then the settings left, by `method`:
        "ddmin" is delta debugging over them (halves, quarters, ... each
        part tried kept alone and reset alone, the slow-to-draw ones reset
        first); "linear" resets them one at a time, slow ones first (one
        step each).  Before the data size, one step keeps only the
        settings the signature names (`hint`).  A TIMEOUT shrinks by the
        data size alone (binary chop), its settings all kept.  On 40 pairwise signatures (claude/shrink-2026-12-15.md)
        both took about as many steps as the old one-at-a-time shrinker
        (616 to 646); ddmin drew 40% less (738 s of drawing and reading
        against 1231 s) and left 3.6 settings on average against 5.1."""
        a = dict(self.case["factors"], route=self.case["route"])
        diff = [f for f in dims.FACTOR_NAMES if f not in ("kind", "n") and a[f] != dims.DEFAULT[f]]
        slow = [f for f in SLOW_FIRST if f in diff]
        # (linear: the slow ones tried first; ddmin: put last, so that a
        # first part tried kept alone leaves them reset)
        diff = slow + [f for f in diff if f not in slow] if self.method == "linear" else \
            [f for f in diff if f not in slow] + slow[::-1]

        def with_kept(kept: list[str], n: str) -> dict[str, str]:
            return {**a, **{f: dims.DEFAULT[f] for f in diff if f not in kept}, "n": n}
        n = a["n"]
        kept = list(diff)
        # a timeout: the data size alone, by its binary chop, every setting
        # kept - each step that still times out costs the whole limit, and
        # slowness grows with the points, not the styling (the user's rule:
        # seed 4's TIMEOUT took 905 s, 30 steps, over the settings)
        timeout = self.cls == "TIMEOUT"
        if diff and not timeout and self.fails(with_kept([], n)):
            kept = []
        # then only the settings the signature names (those of this case
        # that it shares with the signature): one step, which often leaves
        # two or three of a dozen - the 37 signatures of the seed 3 Mint
        # run that reached the step limit still had 8 settings (median),
        # each step 5 to 8 s on a LaTeX route (claude/bundle-mint-seed3-2026-12-15.md)
        named = [f for f in kept if self.hint.get(f) == a[f]]
        if not timeout and kept and named and len(named) < len(kept) and not self.out_of_steps() and \
                self.fails(with_kept(named, n)):
            kept = named
        if n in N_SIZES:
            sizes = N_SIZES[:N_SIZES.index(n)]
            lo, hi = 0, len(sizes)               # sizes[hi] fails (hi == len: the present size)
            while lo < hi and not self.out_of_steps():
                mid = (lo + hi) // 2
                if self.fails(with_kept(kept, sizes[mid])):
                    hi = mid
                else:
                    lo = mid + 1
            if hi < len(sizes):
                n = sizes[hi]
        if timeout:
            pass
        elif self.method == "ddmin":
            kept = self._ddmin(kept, lambda k: self.fails(with_kept(k, n)))
        else:
            for f in list(kept):
                if self.out_of_steps():
                    break
                trial = [g for g in kept if g != f]
                if self.fails(with_kept(trial, n)):
                    kept = trial
        return self.built.get(tuple(sorted(with_kept(kept, n).items())))

    def _ddmin(self, kept: list[str], fails: Callable[[list[str]], bool]) -> list[str]:
        """Delta debugging: the settings of `kept` that must stay for the
        failure, halves first (each part kept alone, then reset alone)."""
        gran = 2
        while len(kept) >= 2 and not self.out_of_steps():
            size = math.ceil(len(kept) / gran)
            parts = [kept[k:k + size] for k in range(0, len(kept), size)]
            for part in parts:
                if fails(part):
                    kept, gran = part, 2
                    break
            else:
                for part in parts:
                    rest = [f for f in kept if f not in part]
                    if len(parts) > 2 and fails(rest):
                        kept, gran = rest, max(gran - 1, 2)
                        break
                else:
                    if gran >= len(kept):
                        break
                    gran = min(len(kept), 2 * gran)
        return kept


_SHRINK_LOCK = threading.Lock()
_SHRINK_RESULTS: dict[str, concurrent.futures.Future[dict[str, Any]]] = {}


def shrink_one(args: argparse.Namespace, case: dict[str, Any], cls: str, budget_steps: int,
               hint: dict[str, str] | None = None, step: str = "") -> tuple[dict[str, Any] | None, int]:
    """Section 9.3 for one signature: (the smallest failing case or None,
    the cases drawn); `hint`, the settings the signature names; `step`,
    the pdfgraph2csv step it names (compare.add_cause), "" for none."""
    sh = Shrinker(args, case, cls, budget_steps, args.shrink_method, hint, step)
    best = sh.run()
    return best, sh.steps


def large_wanted(out: str) -> list[str]:
    """The cases the bundle wants (each error signature's shrunk, simplest
    and first examples) whose PDFs are over its 0.5 MB."""
    fpath = os.path.join(out, "findings.jsonl")
    if not os.path.exists(fpath):
        return []
    got: list[str] = []
    with open(fpath, encoding="utf-8") as f:
        for line in f:
            fd = json.loads(line) if line.strip() else {}
            if fd.get("severity") != "error":
                continue
            for cid in (fd.get("minimal_case"), fd.get("simplest_case"), *(fd.get("examples") or [])[:1 + report.BUNDLE_MORE_EXAMPLES]):
                pdf = os.path.join(out, "cases", cid or "-", "case.pdf")
                if cid and cid not in got and os.path.exists(pdf) and os.path.getsize(pdf) > report.LARGE_PDF:
                    got.append(cid)
    return got


def cmd_shrink(args: argparse.Namespace) -> int:
    """Each error signature's example shrunk, `--jobs` signatures at once."""
    fpath = os.path.join(args.out, "findings.jsonl")
    if not os.path.exists(fpath):
        report.build(args.out, args)
    with open(fpath, encoding="utf-8") as f:
        findings = [json.loads(x) for x in f if x.strip()]
    todo = [fd for fd in findings if fd.get("severity") == "error" and not fd.get("minimal_case")]

    def one(fd: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any] | None, int, float]:
        t0 = time.time()
        case = jload(os.path.join(args.out, "cases", fd["examples"][0], "case.json"))
        best, steps = shrink_one(args, case, fd["class"], args.shrink_steps, fd.get("values") or {},
                                 fd.get("step") or "")
        return fd, best, steps, time.time() - t0
    changed = False
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.jobs)) as ex:
        for fut in concurrent.futures.as_completed([ex.submit(one, fd) for fd in todo]):
            fd, best, steps, secs = fut.result()
            fd["shrink_steps"], fd["shrink_s"] = steps, round(secs, 1)
            if not best and not steps:
                # (nothing to try: the example has every setting at its
                # default and the smallest size it can - it is minimal)
                ex = jload(os.path.join(args.out, "cases", fd["examples"][0], "case.json"))
                if all(v == dims.DEFAULT[k] for k, v in ex["factors"].items() if k not in ("kind", "n")):
                    fd["minimal_case"] = ex["id"]
                    fd["minimal_factors"] = {k: v for k, v in ex["factors"].items() if v != dims.DEFAULT[k]}
            if best:
                fd["minimal_case"] = best["id"]
                fd["minimal_factors"] = {k: v for k, v in best["factors"].items() if v != dims.DEFAULT[k]}
                src = os.path.join(args.out, "shrink", best["id"])
                dst = os.path.join(args.out, "cases", best["id"])
                if not os.path.exists(dst):
                    shutil.copytree(src, dst)
            changed = True
            print("shrink {}: {} ({} steps, {:.0f} s)".format(
                fd["signature"], fd.get("minimal_case", "no smaller case"), steps, secs), flush=True)
    if changed:
        with open(fpath, "w", encoding="utf-8") as f:
            for fd in findings:
                f.write(json.dumps(fd, sort_keys=True, ensure_ascii=False) + "\n")
    return 0


def cmd_corpus_transforms(args: argparse.Namespace) -> int:
    """--corpus-transforms TESTS: pdfgraph2csv's test PDFs (the list in
    TESTS, run_tests.sh; the PDFs in data/ beside it) read as they are and
    after each transform (transforms.py), in OUT/transforms/."""
    tests = args.corpus_transforms
    if not os.path.isfile(tests):
        print(f"pdf-stress.sh: --corpus-transforms: no file {tests}", file=sys.stderr)
        return 4
    if not args.pdfgraph2csv:
        print("pdf-stress.sh: pdfgraph2csv not found (see --pdfgraph2csv)", file=sys.stderr)
        return 4
    names = transforms.available(args.transforms.split(",") if args.transforms else None)
    if args.transforms:
        missing = sorted(set(args.transforms.split(",")) - set(names))
        if missing:
            print("pdf-stress.sh: transforms not available here: " + ", ".join(missing), file=sys.stderr)
    out = os.path.join(args.out, "transforms")
    data = os.path.join(os.path.dirname(os.path.abspath(tests)), "data")
    summary = transforms.run_corpus(p2c_cmd(args.pdfgraph2csv), tests, data, out, names, args.jobs,
                                    args.p2c_timeout, args.max_cases, args.progress, args.max_memory)
    print(summary["text"], end="", flush=True)
    print(f"report: {os.path.join(out, 'transforms.txt')}")
    return 1 if summary["changed"] else 0


def cmd_export(args: argparse.Namespace) -> int:
    """--export-case: each case's PDF, pdfgraph2csv's CSV and meta file and
    its entry for tests/cases.txt, in OUT/export.  The output is as the
    program gives it now: right only where the case passes (said)."""
    out = os.path.join(args.out, "export")
    os.makedirs(out, exist_ok=True)
    entries = []
    for cid in args.export_case.split(","):
        d = os.path.join(args.out, "cases", cid)
        pdf = os.path.join(d, "case.pdf")
        if not os.path.exists(pdf):
            print(f"pdf-stress.sh: --export-case: no {pdf} (draw it: --only-case {cid} --keep all)")
            return 2
        case, res = jload(os.path.join(d, "case.json")), jload(os.path.join(d, "result.json"))
        name = "stress-{}-{}".format(case["route"].split("/")[0], cid)
        shutil.copy(pdf, os.path.join(out, name + ".pdf"))
        subprocess.run(p2c_cmd(args.pdfgraph2csv) + [os.path.join(out, name + ".pdf"), "-o", os.path.join(out, name + ".csv"),
                                                     "-meta", os.path.join(out, name + ".meta.csv")] + list(case["options"]), check=False,
                       stderr=subprocess.DEVNULL)
        off = "; ".join(f"{k}={v}" for k, v in case["factors"].items() if k != "kind" and v != dims.DEFAULT.get(k))
        say = "read as drawn" if res["status"] == "pass" else "MISREAD NOW (" + ", ".join(res.get("classes") or [res["status"]]) + "): correct the CSV first"
        entries.append(f"case {name}, with meta file: pdf-stress seed {case['seed']}, {case['factors']['kind']} by {case['route']}: {off or 'all settings at their defaults'}\n"
                       f"  pdf {name}.pdf\n  expect {name}.csv\n  meta {name}.meta.csv\n")
        print(f"{name}: {say}")
    with open(os.path.join(out, "cases.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(entries))
    print(f"{len(entries)} cases in {out}")
    return 0


def cmd_list(args: argparse.Namespace, what: str) -> int:
    disc = dims.discover(os.path.join(args.out, "_build", "routes.json") if os.path.isdir(
        os.path.join(args.out, "_build")) else None)
    if what in ("", "routes"):
        print("routes (tool/output path) and whether they can run here:")
        for r, (fam, progs, mods, rp, kinds) in dims.ROUTES.items():
            st = disc["routes"][r] or "found"  # type: ignore[index]
            print("  %-28s %-44s %d kinds" % (r, st, len(kinds)))
        print()
    if what in ("", "dims"):
        print("factors (family: values; the first is the simplest):")
        for f, fam, vals in dims.FACTORS:
            print("  %-9s %-5s %s" % (f, fam, " ".join(vals)))
        print()
    if what in ("", "kinds"):
        print("chart kinds, the routes that draw them here:")
        here = dims.available_routes(disc)
        for k, (desc, _lay, conv, ref) in dims.KINDS.items():
            rs = [r for r in here if k in dims.ROUTES[r][4]]
            print("  %-9s %-40s %s" % (k, desc, ", ".join(rs) if rs else "(no route here)"))
        print()
    if what in ("", "constraints"):
        print("constraints (dims.conflict):")
        for fam, cant in dims.ROUTE_CANNOT.items():
            for f, vals in cant.items():
                print("  %-12s cannot draw %s=%s" % (fam, f, ",".join(vals)))
        for fam, lays in dims.ROUTE_LAYOUTS.items():
            print("  %-12s layouts %s only" % (fam, ",".join(lays)))
        for (f, v), fams in dims.VALUE_FAMILIES.items():
            print("  {}={} drawn by {} only".format(f, v, ", ".join(fams)))
        print("  see dims.conflict for the rules between factors (series, scales, n, layouts)")
        for (f, v), progs in dims.VALUE_NEEDS.items():
            print("  {}={} needs {}".format(f, v, " or ".join(progs)))
    return 0


# -------------------------------------------------------------- selftest
def cmd_selftest(args: argparse.Namespace) -> int:
    """The comparer and reporter without any plotting tool: a fake route
    writes pdfgraph2csv's JSON from the truth, with faults injected, and each
    fault must come back as its difference class."""
    sp = generate.Space(["matplotlib/pdf"], {"routes": {}, "values": {}})
    probes = [{"kind": "sc", "series": "2", "legend": "in-tr"}, {"kind": "bar", "n": "7"},
              {"kind": "box"}, {"kind": "eb"}, {"kind": "hbar"}, {"kind": "heat"}, {"kind": "rast"}]
    faults = ["none", "drop", "extra", "shift", "scale", "rename", "symbol", "crash", "graph", "series", "misread"]
    bad = 0
    for pr in probes:
        a = generate.complete(sp, dict(pr, route="matplotlib/pdf"))
        case = cases.build(a, args.seed, "selftest", args.tol_frac)
        for fault in faults:
            doc = fake_output(case, fault)
            diffs = compare.compare(case, doc, "image covers" if case["expect"]["no_rows"] else "",
                                    1 if fault == "crash" else 0, False, why=fake_why(doc))
            got = {x["class"] for x in diffs if x["severity"] == "error"}
            want = {"none": set(), "drop": {"ROW_MISSING"}, "extra": {"ROW_EXTRA"}, "shift": {"VALUE_OFF"},
                    "scale": {"AXIS_SCALE"}, "rename": {"CATEGORY_NAME"}, "symbol": {"SYMBOL"},
                    "crash": {"CRASH"}, "graph": {"GRAPH_MISSING"}, "series": set(),
                    "misread": {"KIND_MISREAD"} if a["kind"] in compare.KIND_FINISH else set()}[fault]
            if case["expect"]["no_rows"]:
                want = {"crash": {"CRASH"}, "extra": {"ROW_EXTRA"}}.get(fault, set())
            if fault == "rename" and not case["expect"]["graphs"][0]["categories"]:
                want = set()
            if fault == "symbol" and a["kind"] not in ("sc", "eb"):
                want = set()
            if fault == "scale" and a["kind"] in ("heat",):
                want = set()
            if fault == "series":
                ok = any(x["class"] == "SERIES_NAME" for x in diffs) or not case["expect"]["graphs"][0].get("series")
            else:
                ok = want <= got and (fault != "none" or not got)
            # (each difference names the step behind it: compare.add_cause)
            steps = {x["class"]: x.get("step") for x in diffs if x["severity"] == "error"}
            fin = fake_finish(a["kind"])
            left = len(doc["graphs"]) if doc else 0
            want_step = {"drop": "chart " + fin, "extra": "rows fake_extra", "scale": "axis ticks",
                         "rename": "axis ticks", "graph": "graph fewer found" if left else "graph none found"}.get(fault)
            cls = next(iter(want)) if want and not case["expect"]["no_rows"] else None
            if ok and cls and want_step and cls in steps and steps[cls] != want_step:
                ok = False
                want, got = {f"{cls} at {want_step}"}, {f"{cls} at {steps[cls]}"}
            print("selftest %-5s %-7s %s %s" % (a["kind"], fault, "ok" if ok else "FAILED",
                                               "" if ok else f"want {sorted(want)} got {sorted(got)}"))
            bad += 0 if ok else 1
    bad += selftest_outputs(args, sp)
    bad += selftest_invariance(args, sp)
    bad += selftest_lattice(args, sp)
    sig: dict[str, Any] = {"signature": "X"}
    report.keep_shrink(sig, {"signature": "X", "minimal_case": "abc", "minimal_factors": {"n": "3"},
                             "shrink_steps": 7, "shrink_s": 12.5})
    kept = all(k in sig for k in report.SHRINK_KEYS)
    print("selftest shrink results kept %s" % ("ok" if kept else "FAILED %r" % sig))
    bad += 0 if kept else 1
    # two kinds failing at one step make one signature (report.signatures)
    rs = []
    for i, kind in enumerate(("sc", "lm")):
        a = generate.complete(sp, {"kind": kind, "route": "matplotlib/pdf"})
        case = cases.build(a, args.seed, "selftest", args.tol_frac)
        doc = fake_output(case, "extra")
        rs.append({"id": f"t{i}", "route": "matplotlib/pdf", "factors": a, "status": "fail",
                   "diffs": compare.compare(case, doc, "", 0, False, why=fake_why(doc))})
    sigs = [x["signature"] for x in report.signatures(rs) if x["class"] == "ROW_EXTRA"]
    ok = len(sigs) == 1 and "rows fake_extra" in sigs[0]
    print("selftest sc+lm  cause   %s %s" % ("ok" if ok else "FAILED", "" if ok else f"signatures {sigs}"))
    bad += 0 if ok else 1
    print("selftest: %s" % ("passed" if bad == 0 else "%d failed" % bad))
    return 1 if bad else 0


def selftest_lattice(args: argparse.Namespace, sp: Any) -> int:
    """Each of the user's lattice rules gives the truth it should
    (lattice_rules.RULES)."""
    bad = 0
    for expr, want in lattice_rules.RULES:
        over = {k: v[0] for k, v in parse_dims(expr).items()}
        case = cases.build(generate.complete(sp, over), args.seed, "selftest", args.tol_frac)
        got = (case["expect"]["graphs"][0].get("lattice") or {"joined": None})["joined"]
        print("selftest lattice {} {}".format("ok" if got is want else f"FAILED want {want} got {got}", expr))
        bad += got is not want
    return bad


def selftest_invariance(args: argparse.Namespace, sp: Any) -> int:
    """The truth-free checks (invariance.py, transforms.py, habits.py):
    readings compared, the corpus list read, each habit and page
    transform applied to a small PDF."""
    import copy
    import tempfile
    bad = 0

    def say(what: str, ok: bool, got: Any = "") -> int:
        print("selftest invariance %-22s %s %s" % (what, "ok" if ok else "FAILED", "" if ok else got))
        return 0 if ok else 1

    a = generate.complete(sp, {"kind": "sc", "route": "matplotlib/pdf", "series": "2"})
    case = cases.build(a, args.seed, "selftest", args.tol_frac)
    doc = fake_output(case, "none")
    assert doc is not None
    bad += say("same reading", not invariance.compare_docs(doc, copy.deepcopy(doc), "PP_CHANGED", "pp qpdf"))
    moved = copy.deepcopy(doc)
    xs = moved["graphs"][0]["data"]["x_coord"]
    xs[0] = xs[0] + 1e-3 * (max(xs) - min(xs) or 1)
    got = invariance.compare_docs(doc, moved, "PP_CHANGED", "pp qpdf")
    bad += say("value changed", [d["class"] for d in got] == ["PP_CHANGED"] and got[0]["step"] == "pp qpdf", got)
    bad += say("redrawn within tol", not invariance.compare_docs(doc, moved, "PP_CHANGED", "pp gs", redrawn=True))
    gone = copy.deepcopy(doc)
    gone["graphs"] = gone["graphs"][1:]
    got = invariance.compare_docs(doc, gone, "JOBS_CHANGED", "jobs")
    bad += say("graph lost", [d["group"] for d in got] == ["graphs"], got)
    bad += say("no output", [d["group"] for d in invariance.compare_docs(doc, None, "PP_CHANGED", "pp x")] == ["run"])
    with tempfile.TemporaryDirectory() as tmp:
        tests = os.path.join(tmp, "run_tests.sh")
        os.makedirs(os.path.join(tmp, "data"))
        for name in ("a.pdf", "b.pdf"):
            make_selftest_pdf(os.path.join(tmp, "data", name))
        with open(tests, "w", encoding="utf-8") as f:
            f.write("t 'a: one' \\\n  --pdf a.pdf \\\n  --expect a.csv\n\n"
                    "t 'a: two' --pdf a.pdf --expect a2.csv -- --errbars\n"
                    "t 'b: gone' --pdf c.pdf --expect c.csv\n")
        got_e = transforms.corpus_entries(tests, os.path.join(tmp, "data"))
        bad += say("corpus list", got_e == [("a.pdf", []), ("a.pdf", ["--errbars"])], got_e)
        with open(os.path.join(tmp, "cases.txt"), "w", encoding="utf-8") as f:
            f.write("# cases\ncase a: one\n  pdf a.pdf\n  expect a.csv\n\n"
                    "case a: two\n  pdf a.pdf\n  expect a2.csv\n  args --errbars\n\n"
                    "case b: gone\n  pdf c.pdf\n  expect c.csv\n")
        got_e = transforms.corpus_entries(tests, os.path.join(tmp, "data"))
        bad += say("corpus list (cases.txt)", got_e == [("a.pdf", []), ("a.pdf", ["--errbars"])], got_e)
        src = os.path.join(tmp, "data", "a.pdf")
        for t in [t for t in transforms.available() if t not in invariance.EXACT_POSTS + invariance.REDRAW_POSTS]:
            dst = os.path.join(tmp, t + ".pdf")
            try:
                transforms.apply(t, src, dst, None, 60)
                ops = selftest_ops(dst)
            except Exception as e:  # noqa: BLE001 - reported as the self-test's failure
                bad += say(t, False, f"{type(e).__name__}: {e}")
                continue
            checks: dict[str, Callable[[list[str]], bool]] = {
                "habit-split-dashes": lambda o: o.count("S") >= 3 and "d" in o,
                "habit-outline-strokes": lambda o: "f" in o and o.count("S") < 2,
                "habit-fill-stroke": lambda o: "B" not in o,
                "habit-repeat-text": lambda o: o.count("BT") == 2,
                "habit-glyph-tj": lambda o: o.count("Tj") >= 3,
                "habit-marker-forms": lambda o: "Do" in o,
                "habit-polygonise": lambda o: "S" not in o and o.count("f") >= 5,
                "habit-split-at-vertex": lambda o: o.count("S") == 3,
                "habit-split-runs": lambda o: o.count("Tj") == 2 and "TJ" in o,
                "forms": lambda o: "Do" in o}
            bad += say(t, checks.get(t, bool)(ops), ops[:30])
    return bad


def make_selftest_pdf(path: str) -> None:
    """A small page: a dashed line, a filled and stroked square, a marker,
    a line of three points, a word and a number in Helvetica ("A-12")."""
    import pikepdf
    pdf = pikepdf.new()
    font = pdf.make_indirect(pikepdf.Dictionary({"/Type": pikepdf.Name.Font, "/Subtype": pikepdf.Name.Type1,
                                                 "/BaseFont": pikepdf.Name.Helvetica}))
    content = (b"1 w [3 2] 0 d 10 10 m 100 10 l S [] 0 d "
               b"0 0 1 rg 1 0 0 RG 20 20 30 30 re B "
               b"60 60 m 64 60 l 62 64 l h f "
               b"70 40 m 85 55 l 100 40 l S "
               b"BT /F1 10 Tf 20 80 Td (A-12) Tj ET")
    page = pikepdf.Page(pikepdf.Dictionary({
        "/Type": pikepdf.Name.Page, "/MediaBox": pikepdf.Array([0, 0, 120, 100]),
        "/Resources": pikepdf.Dictionary({"/Font": pikepdf.Dictionary({"/F1": font})}),
        "/Contents": pdf.make_stream(content)}))
    pdf.pages.append(page)
    pdf.save(path)


def selftest_ops(path: str) -> list[str]:
    """The operator names of a PDF's first page."""
    import pikepdf
    with pikepdf.open(path) as pdf:
        return [str(i.operator) for i in pikepdf.parse_content_stream(pdf.pages[0])
                if not isinstance(i, pikepdf.ContentStreamInlineImage)]


def _fake_csv(doc: dict[str, Any], cdir: str, fault: str) -> None:
    """The CSV files pdfgraph2csv would write for fake document `doc`
    (one per graph), with a fault: "file" (one left out), "name" (the
    right column named y_right_coord although its axis has a title),
    "move" (right-axis values under y_coord), "cell" (a value changed)."""
    import csv as csv_mod
    os.makedirs(cdir, exist_ok=True)
    for g in doc["graphs"]:
        if fault == "file" and g["graph"] == 2:
            continue
        D = g["data"]
        right = (g["axes"].get("y_right") or {}).get("title") or "y_right_coord"
        if fault == "name":
            right = "y_right_coord"
        with open(os.path.join(cdir, "case_%d_%d.csv" % (g["page"], g["graph"])), "w", newline="") as f:
            w = csv_mod.writer(f)
            w.writerow(outputs.BASE_COLS[:7] + [right] + outputs.BASE_COLS[7:] + ["axis"])
            for i, y in enumerate(D["y_coord"]):
                on_right = D["axis"][i] == "right"
                yc, yr = ("", y) if on_right else (y, "")
                if fault == "move" and on_right:
                    yc, yr = y, ""
                if fault == "cell" and i == 0:
                    yc = y + 1
                w.writerow([g["page"], g["graph"], "filled-circle", "a", 0, D["x_coord"][i], yc, yr, "black",
                            "#000000", D["axis"][i]])


def selftest_outputs(args: argparse.Namespace, sp: Any) -> int:
    """The checks of the other outputs (outputs.py), legend keys and exact
    duplicates, each fault injected coming back as its class."""
    import tempfile
    bad = 0

    def say(what: str, ok: bool, got: Any = "") -> int:
        print("selftest %-14s %s %s" % (what, "ok" if ok else "FAILED", "" if ok else got))
        return 0 if ok else 1
    doc = {"graphs": [{"page": 1, "graph": k, "axes": {"y_right": {"title": "Rate"}},
                       "plot_box": [0.0, 300.0 - 150.0 * k, 100.0, 400.0 - 150.0 * k],
                       "data": {"symbol": "circle", "filled": True, "series": "a", "legend_key": 0,
                                "x_coord": [1.0, 2.0, 3.0], "y_coord": [3.0, 4.0, 5.0],
                                "axis": ["left", "right", "left"]}} for k in (1, 2)]}
    want = {"none": set(), "file": {"CSV_FILE"}, "name": {"COLUMN_NAME"}, "move": {"COLUMN_MISPLACED"},
            "cell": {"CSV_VALUE"}}
    for fault, classes in want.items():
        with tempfile.TemporaryDirectory() as tmp:
            _fake_csv(doc, tmp, fault)
            got = {x["class"] for x in outputs.check_csv(doc, tmp, "case")}
        bad += say("csv " + fault, got == classes, got)
    # graph numbers: 1..n, in reading order (graph 1 above graph 2)
    bad += say("numbering", not outputs.check_numbering(doc))
    swapped = json.loads(json.dumps(doc))
    swapped["graphs"][0]["graph"], swapped["graphs"][1]["graph"] = 2, 1
    bad += say("numbering swap", {x["class"] for x in outputs.check_numbering(swapped)} == {"GRAPH_NUMBERING"})
    # legend keys and exact duplicates, on cases built here
    a = generate.complete(sp, {"kind": "sc", "series": "2", "legend": "in-tr", "special": "dup", "n": "7",
                               "route": "matplotlib/pdf"})
    case = cases.build(a, args.seed, "selftest", args.tol_frac)
    full = fake_output(case, "none")
    assert full is not None
    got = {x["class"] for x in compare.compare(case, full, "", 0, False)}
    bad += say("legend missing", "LEGEND_KEY" in got, got)
    keyed = json.loads(json.dumps(full))
    D = keyed["graphs"][0]["data"]
    for name in case["expect"]["graphs"][0]["legend_keys"]:
        for c in ("symbol", "series", "x_coord", "y_coord", "z_coord", "y_err", "made_by"):
            D[c].append({"symbol": "filled-circle", "series": name}.get(c))
        D["legend_key"].append(1)
    got = {x["class"] for x in compare.compare(case, keyed, "", 0, False) if x["severity"] in ("error", "warning")}
    bad += say("legend keys", "LEGEND_KEY" not in got and not got, got)
    # the words: axis titles dropped (a single graph's), and a panel's
    # title drawn in it dropped
    words = generate.complete(sp, {"kind": "sc", "series": "1", "overlay": "title-in", "titles": "under",
                                   "layout": "single", "route": "matplotlib/pdf"})
    wcase = cases.build(words, args.seed, "selftest", args.tol_frac)
    for fault, want in (("none", set()), ("titles", {"TITLE", "AXIS_TITLE"})):
        out = fake_output(wcase, fault)
        assert out is not None
        got = {x["class"] for x in compare.compare(wcase, out, "", 0, False) if x["severity"] in ("error", "warning")}
        bad += say("words " + fault, got == want, got)
    rows = case["expect"]["graphs"][0]["rows"]
    if any(r.get("dup") for r in rows):
        once = json.loads(json.dumps(keyed))
        D = once["graphs"][0]["data"]
        seen, keep = set(), []
        for i in range(len(D["x_coord"])):
            k = (D["x_coord"][i], D["y_coord"][i], D["series"][i], D["legend_key"][i])
            keep.append(k not in seen)
            seen.add(k)
        for c in list(D):
            if isinstance(D[c], list):
                D[c] = [v for v, kp in zip(D[c], keep) if kp]
        got = {x["class"] for x in compare.compare(case, once, "", 0, False) if x["severity"] == "error"}
        bad += say("dup exact", got == {"ROW_MISSING"}, got)
        lim = compare.compare(case, once, compare.DRAWN_ONCE, 0, False)
        bad += say("dup drawn once", compare.passed(lim) and any(x.get("limit") == "drawn_once" for x in lim),
                   {x["class"] for x in lim})
    else:
        bad += say("dup exact", False, "no duplicate made")
    # self-checks: a failing case with no check; a passing case with one
    bad += say("self-checks", [x["class"] for x in self_check_diffs([], [compare.diff("ROW_MISSING", 1, "x", 1, 0)])]
               == ["SELF_CHECK_MISSED"] and [x["class"] for x in self_check_diffs(["points_outside"], [])]
               == ["SELF_CHECK_FALSE"])
    return bad


def fake_finish(kind: str) -> str:
    """The chart step a fake output says finished a graph of `kind`."""
    return compare.KIND_FINISH.get(kind, ("line_chart",))[0]


def fake_why(doc: dict[str, Any] | None) -> str | None:
    """PDFPOINTS_WHY lines for a fake output: every axis made by "ticks"."""
    if doc is None:
        return None
    return "".join(f'page 1 graph {g["graph"]}: corner_pairs; x: ticks, linear, 3 labels; '
                   f'y: ticks, linear, 3 labels\n' for g in doc["graphs"])


def fake_output(case: dict[str, Any], fault: str) -> dict[str, Any] | None:
    if fault == "crash":
        return None
    graphs = []
    for gi, t in enumerate(case["expect"]["graphs"]):
        if fault == "graph" and gi == 0:
            continue
        rows = [dict(r) for r in t["rows"] if not r.get("optional")]
        tol = t["tolerance"]
        fin = fake_finish(case["factors"]["kind"])
        if fault == "misread":      # finished by a step of another kind, rows lost
            fin = "marker_chart" if fin != "marker_chart" else "bar_chart"
        if fault in ("drop", "misread"):
            rows = rows[: max(0, len(rows) - max(3, len(rows) // 5))]
        if fault == "extra" and not rows:
            rows = [{"symbol": "filled-circle", "x": 1.0, "y": 2.0}]
        if fault == "extra":
            rows += [dict(r) for r in rows[:3]] if rows else []
            for r in rows[-3:]:
                if isinstance(r["y"], (int, float)):
                    r["y"] = r["y"] + 40 * tol.get("y", 1) / 0.005 * 0.005 * 10
        cols: dict[str, list[Any]] = {k: [] for k in ("symbol", "series", "legend_key", "x_coord", "y_coord",
                                                       "z_coord", "y_err", "made_by")}
        for i, r in enumerate(rows):
            cols["made_by"].append("rule fake_extra" if fault == "extra" and i >= len(rows) - 3
                                   else "rule find_symbols")
            x, y = r["x"], r["y"]
            if fault == "shift" and isinstance(y, (int, float)) and i == 0:
                y = y + 5 * tol["y"]
            if fault == "shift" and isinstance(x, (int, float)) and i == 0 and not isinstance(y, (int, float)):
                x = x + 5 * tol["x"]
            if fault == "scale":
                if isinstance(y, (int, float)) and t["axes"]["y"] != "log":
                    y = y * 2 + 1
                elif isinstance(x, (int, float)) and t["axes"]["x"] != "log":
                    x = x * 2 + 1
            if fault == "rename" and isinstance(x, str):
                x = x + " (renamed)"
            elif fault == "rename" and isinstance(y, str):
                y = y + " (renamed)"
            sym = r["symbol"]
            if sym == "marker":
                sym = "open-circle"
            if fault == "symbol" and sym.startswith("filled-"):
                sym = "open-" + sym[7:]
            cols["symbol"].append(sym)
            ser = r.get("series") or ""
            if fault == "series":
                ser = ""
            cols["series"].append(ser)
            cols["legend_key"].append(0)
            cols["x_coord"].append(x)
            cols["y_coord"].append(y)
            v = r.get("value")
            if fault == "shift" and i == 0 and v is not None:
                v = v + 5 * tol["value"]
            cols["z_coord"].append(v)
            cols["y_err"].append([r["y_low"], r["y_high"]] if "y_low" in r else None)
        ax: dict[str, dict[str, Any]] = {a: {"scale": {"category": "category", "log": "log"}.get(t["axes"][a], "linear")}
                                         for a in ("x", "y")}
        # (the words: axis titles, the panel's title and strip name - as
        # read, unless the fault drops them: compare.names)
        for a, title in zip(("x", "y"), t.get("axis_titles") or ()):
            if fault != "titles":
                ax[a]["title"] = title
        g: dict[str, Any] = {"page": 1, "graph": gi + 1, "axes": ax, "columns": list(cols), "data": cols,
                             "legend": {"entries": []}, "made_by": "corner_pairs", "chart_by": "finished by " + fin}
        title = " ".join(w for w in (t.get("title"), t.get("strip") if t.get("strip_drawn") else None) if w)
        if title and fault != "titles":
            g["title"] = title
        graphs.append(g)
    return {"pages": [{"page": 1, "status": "read"}], "graphs": graphs, "warnings": []}


# ------------------------------------------------------------------ main
HELP_HEAD = """\
pdf-stress.sh: draw graphs of known data in many combinations of chart
kind, styling, layout, drawing tool and PDF post-processing; run
pdfgraph2csv on every PDF; compare its output with the known data; write the
significant differences as a compact bundle to send for analysis.
(Specification: pdf-stress/SPEC.md.)

Usage: pdf-stress.sh [options] [ROUTE ...]"""

HELP_FOOT = """\
Exit status: 0 no errors found; 1 errors found; 2 usage error; 3 no route
available; 4 pdfgraph2csv not found or not runnable.

Output in OUT: env.json, results.tsv, coverage.tsv, findings.jsonl,
report.txt, report.json, cases/<id>/ (case.json, case.pdf, render.log,
case.p2c.json, case.meta.csv, p2c.stderr, diff.json, result.json; a passed
case keeps only result.json unless --keep all) and
bundle/pdf-stress-<date>-<machine>.tar.gz, the file to send for analysis.

Needs python3 (3.9+) with pikepdf; each drawing tool is optional (a missing
tool skips its routes).  pdf-stress.sh runs pdf-stress.py, which copies the
programs in src/ to OUT/_build/src and runs stress.py there."""

HELP_COL = 27           # --help: where an option's text starts (as in pdf-habits.sh)


def parser() -> argparse.ArgumentParser:
    """The command line: every option, its value's name and its help text
    (the one place they are defined: --help and README's Options are made
    from it)."""
    # (no abbreviations: the bash wrapper took only whole option names)
    ap = argparse.ArgumentParser(prog="pdf-stress.sh", add_help=False, allow_abbrev=False)
    a = ap.add_argument
    ap.add_argument("route_args", nargs="*")
    a("-h", "--help", action="store_true", help="show this help")
    a("-o", "--out", default="./pdf-stress-out", metavar="DIR", help="working directory (default ./pdf-stress-out)")
    a("--set", default="corpus,pairwise", metavar="LIST", help="corpus,pairwise,random,ordinary,smoke,onefactor,all (default\n"
      "corpus,pairwise; ordinary: one to three settings changed, as\n"
      "published graphs have them, --n of them;\n"
      "onefactor: each setting's values alone on a few routes; all: the first three)")
    a("--n", type=int, default=500, metavar="N", help="random (and ordinary) cases (default 500)")
    a("--scenarios", default="", metavar="NAMES",
      help="of the corpus set, the scenarios whose names begin so (scenarios.py)")
    a("--max-changed", type=int, default=generate.MAX_CHANGED, metavar="N",
      help="settings off their defaults in a random or pairwise case, at most\n"
      f"(default {generate.MAX_CHANGED}; 0: any number, as before 2026-12-28)")
    a("--seed", type=int, default=1, metavar="N", help="generator seed (default 1)")
    a("--only-dims", metavar="EXPR", help="restrict factors, e.g. 'kind=box,vio;tx=outlined'\n"
      "(route=... too; --list dims shows the factors)")
    a("--skip-dims", metavar="EXPR", help="exclude values, in the form of --only-dims")
    a("--routes", metavar="LIST", help="routes or tool families to use (default: every route found);\n"
      "the ROUTE arguments add to it")
    a("--post", default="cycle", metavar="LIST|none|cycle", help="post-processors applied: pdftocairo, qpdf, objstm, gs, mutool\n"
      "(default cycle: the cases choose)")
    a("--pdfgraph2csv", default="", metavar="CMD", help="pdfgraph2csv.py (default: found beside this script, as\n"
      "pdf-habits.sh finds it)")
    a("--producers", default="shipped", metavar="none|shipped|both|FILE",
      help="producer profiles pdfgraph2csv uses (default shipped; both:\n"
      "also run with none, to separate reading from profile effects)")
    a("-j", "--jobs", type=int, default=0, metavar="N", help="cases at once (default: half the processors)")
    a("--timeout", type=int, default=300, metavar="S", help="limit of each drawing step (default 300)")
    a("--p2c-timeout", type=int, default=120, metavar="S", help="limit of pdfgraph2csv on one PDF (default 120)")
    a("--max-memory", type=int, default=2000, metavar="MB", help="address-space limit of pdfgraph2csv (default 2000)")
    a("--tol-frac", type=float, default=0.005, metavar="F", help="axis tolerance, a fraction of each axis's span (default 0.005)")
    a("--budget", type=float, default=0, metavar="MINUTES", help="start no new case after this; report what ran")
    a("--max-cases", type=int, default=0, metavar="N", help="the first N cases only")
    a("--resume", action="store_true", help="skip cases whose result is already in OUT")
    a("--rerun-failed", action="store_true", help="run only the cases that failed in OUT")
    a("--only-case", metavar="ID[,ID]", help="run these cases (made again from the seed if not in OUT); an ID\n"
      "may be a case.json, or a bundle's case directory, drawn as it is")
    a("--shrink", action="store_true", help="make each failure signature's smallest example smaller")
    a("--shrink-steps", type=int, default=30, metavar="N", help="cases drawn per signature when shrinking (default 30)")
    a("--variants", type=int, default=0, metavar="N",
      help="after the run (and --shrink), draw the N largest error signatures'\n"
      "one-setting variants: each setting off its default put back alone, and\n"
      "the route swapped for matplotlib/pdf; records which settings each\n"
      "failure needs, and bundles the variants (0: none)")
    a("--smaller", action="store_true",
      help="draw again with fewer points the bundled examples whose PDFs are\n"
      "over 0.5 MB, and bundle those")
    a("--shrink-seconds", type=float, default=300, metavar="S",
      help="time limit of shrinking each signature (default 300; 0: none)")
    a("--shrink-method", default="ddmin", choices=["ddmin", "linear"], metavar="M",
      help="ddmin (default: delta debugging) or linear (one setting at a time)")
    a("--keep", default="failed", choices=["all", "failed", "none"], metavar="all|failed|none",
      help="files kept: all; failed (default: a passed case keeps only\n"
      "its result.json, a failed one everything); none (as failed,\n"
      "and no case keeps its PDF)")
    a("--bundle-max", type=float, default=25, metavar="MB", help="bundle size limit (default 25)")
    a("--csv-every", type=int, default=10, metavar="N", help="check the CSV files of one case in N, by its id (default 10; 0: none)")
    a("--invariance-every", type=int, default=10, metavar="N",
      help="read one case in N again after each post-processor this machine has,\n"
      "and three times over with -j 1 and -j 2 (default 10; 0: none)")
    a("--model-every", type=int, default=20, metavar="N",
      help="read one case in N again with pdfgraph2csv's own checks of its\n"
      "records on (default 20; 0: none)")
    a("--export-case", metavar="ID[,ID]", help="write these cases of OUT as regression cases of pdfgraph2csv, in\n"
      "OUT/export: the PDF, the output now and its lines of cases.txt")
    a("--corpus-transforms", metavar="FILE", help="read pdfgraph2csv's test PDFs (FILE: tests/run_tests.sh) as they are\n"
      "and after each transform, and report what changed (OUT/transforms)")
    a("--transforms", metavar="LIST", help="with --corpus-transforms: the transforms (default: all this\n"
      "machine has; --list transforms)")
    a("--bundle-pdfs-large", action="store_true", help="put PDFs over 0.5 MB in the bundle too")
    a("--baseline", metavar="DIR", help="compare with an earlier run's OUT (new failures, fixed)")
    a("--match-rules", metavar="RULES", help="draw PDFs until each of these rules of pdfgraph2csv is matched\n"
      "(a file, one a line, or names with commas), for --budget minutes\n"
      "(default 60): see match_rules.sh")
    a("--list", nargs="?", const="", default=None, metavar="[routes|dims|kinds|constraints|transforms]", help="")
    a("--dry-run", action="store_true", help="generate the cases and print their counts; draw nothing")
    a("--progress", action="store_true", help="a line per case as it finishes")
    a("--recompare", metavar="DIR", help="compare again, with this comparer, the readings a bundle (or its\n"
      ".tar.gz, or an OUT) holds; nothing drawn or read (DIR/recompare.tsv)")
    a("--report-only", action="store_true", help="only remake the reports and bundle from OUT")
    a("--selftest", action="store_true", help="check the comparer with faults injected (no plotting tools)")
    a("--src", help=argparse.SUPPRESS)
    return ap


def help_options(ap: argparse.ArgumentParser) -> list[str]:
    """The options' lines of --help, in alphabetical order of the long
    option names: flags and value name, then the text from column
    HELP_COL (on the next line when the flags reach it)."""
    rows = []
    for act in ap._actions:   # (argparse gives no other way to list its options)
        if not act.option_strings or act.help == argparse.SUPPRESS:
            continue
        longest = max(act.option_strings, key=len)
        flags = ", ".join(sorted(act.option_strings, key=len))
        if act.metavar:
            flags += " " + str(act.metavar)
        rows.append((longest.lstrip("-"), flags, str(act.help or "")))
    out = []
    for _, flags, text in sorted(rows):
        lines = text.split("\n")
        head = "  " + flags
        if len(head) >= HELP_COL:
            out.append(head)
            out += [" " * HELP_COL + ln for ln in lines if ln]
            continue
        out.append((head.ljust(HELP_COL) + lines[0]).rstrip())
        out += [" " * HELP_COL + ln for ln in lines[1:]]
    return out


def help_text() -> str:
    """--help."""
    return "\n".join([HELP_HEAD] + help_options(parser()) + ["", HELP_FOOT]) + "\n"


def main(argv: list[str]) -> int:
    ap = parser()
    args = ap.parse_args(argv)
    if args.help:
        print(help_text(), end="")
        return 0
    if args.list is not None:
        if args.list not in ("", "routes", "dims", "kinds", "constraints", "transforms"):
            raise SystemExit("pdf-stress.sh: --list routes, dims, kinds, constraints or transforms")
        if args.list == "transforms":
            for t in transforms.available():
                print(t, "(output within a tolerance)" if transforms.redrawn(t) else "(output the same)")
            return 0
        return cmd_list(args, args.list)
    if args.selftest:
        return cmd_selftest(args)
    if args.export_case:
        return cmd_export(args)
    if args.recompare:
        import recompare
        return recompare.run(args.recompare)
    if args.jobs <= 0:
        args.jobs = max(1, ((os.cpu_count() or 2) + 1) // 2)
    if not (args.dry_run or args.report_only):
        envinfo.write(args.out, args.pdfgraph2csv, args.seed, args.set, VERSION)
    if args.corpus_transforms:
        return cmd_corpus_transforms(args)
    if args.match_rules:
        import match_rules
        return match_rules.run(args, space_for(args)[0])
    os.makedirs(os.path.join(args.out, "_build"), exist_ok=True)
    if not args.report_only:
        found = bool(args.pdfgraph2csv) and (os.path.exists(args.pdfgraph2csv)
                                             or shutil.which(args.pdfgraph2csv.split()[0]) is not None)
        if not found and not args.dry_run:
            print("pdf-stress.sh: pdfgraph2csv not found (see --pdfgraph2csv)", file=sys.stderr)
            return 4
        rc = cmd_run(args)
        if args.dry_run or rc:
            return rc
    if args.shrink:
        report.build(args.out, args)
        cmd_shrink(args)
    if args.variants or args.smaller:
        import variants
        report.build(args.out, args)
        here = dims.available_routes(dims.discover(os.path.join(args.out, "_build", "routes.json")))
        if args.variants:
            variants.cmd_variants(args, here)
            report.build(args.out, args)
        if args.smaller:
            variants.smaller_redraws(args, large_wanted(args.out))
    summary = report.build(args.out, args)
    print(summary["text_head"], flush=True)
    return 1 if summary["errors"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
