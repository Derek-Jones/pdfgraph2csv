"""envinfo.py: what a run was made with (SPEC.md section 9): env.json, the
operating system, Python, pdfgraph2csv's version and each drawing tool's
version.  Written before cases run (not for --list, --selftest, --dry-run
or --report-only).  Was bash in pdf-stress.sh before 2026-12-16.
"""
from __future__ import annotations

import datetime
import hashlib
import importlib
import json
import os
import platform
import re
import shlex
import shutil
import subprocess
import sys
from typing import Any

PROBE_TIMEOUT = 30      # seconds a tool may take to print its version (R starts slowly)
SKIP_DIRS = ("tests", "__pycache__", ".git")   # not hashed into pdfgraph2csv's version


def have(cmd: str) -> bool:
    return shutil.which(cmd) is not None


def first_line(cmd: list[str], env: dict[str, str] | None = None, stdin_null: bool = False) -> str:
    """The first non-blank line a command prints (stdout and stderr), or ""."""
    try:
        r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=PROBE_TIMEOUT,
                           stdin=subprocess.DEVNULL if stdin_null else None, check=False,
                           env=dict(os.environ, **env) if env else None)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    for line in r.stdout.decode("utf-8", "replace").splitlines():
        if line.strip():
            return line.rstrip()
    return ""


def pyver(module: str) -> str:
    """'MODULE VERSION' of an importable module, or ""."""
    try:
        m = importlib.import_module(module)
    except Exception:  # noqa: BLE001 - any failure to import: not installed here
        return ""
    return f"{module} {getattr(m, '__version__', '?')}"


def pymod(module: str) -> bool:
    try:
        importlib.import_module(module)
    except Exception:  # noqa: BLE001 - any failure to import: not installed here
        return False
    return True


def _rscript(expr: str) -> str:
    return first_line(["Rscript", "-e", expr])


def _pgfplots() -> str:
    """pgfplots' version, from pgfplots.revision.tex."""
    path = first_line(["kpsewhich", "pgfplots.revision.tex"])
    if not path or not os.path.isfile(path):
        return ""
    with open(path, encoding="utf-8", errors="replace") as f:
        m = re.search(r"\\def\\pgfplotsversion\{([^}]*)\}", f.read())
    return m.group(1) if m else ""


def tool_versions() -> dict[str, str]:
    """Each drawing step's tools and their versions, for the steps found."""
    tv: dict[str, str] = {}

    def put(k: str, v: str) -> None:
        tv[k] = v.strip().rstrip(";").strip()

    put("matplotlib", pyver("matplotlib"))
    put("seaborn", f"{pyver('seaborn')}; {pyver('matplotlib')}")
    put("reportlab", pyver("reportlab"))
    if have("pdflatex"):
        put("pgfplots", f"{first_line(['pdflatex', '--version'])}; pgfplots {_pgfplots()}")
    so = first_line(["soffice", "--version"]) if have("soffice") else ""
    if so:
        put("excel", f"openpyxl {pyver('openpyxl').partition(' ')[2]}; {so}")
        put("powerpoint", f"python-pptx {pyver('pptx').partition(' ')[2]}; {so}")
        put("libreoffice", so)
    svg = ""
    for c in ("rsvg-convert", "wkhtmltopdf"):
        if have(c):
            svg += first_line([c, "--version"]) + "; "
    for c in ("google-chrome", "chromium", "chromium-browser"):
        if have(c):
            svg += first_line([c, "--version"]) + "; "
            break
    if have("inkscape"):
        svg += first_line(["inkscape", "--version"]) + "; "
    put("raw-svg", svg)
    put("svg", svg)
    if have("Rscript"):
        put("ggplot2", _rscript('cat(R.version.string, "ggplot2", as.character(packageVersion("ggplot2")))'))
        put("base-r", _rscript("cat(R.version.string)"))
    if have("gnuplot"):
        put("gnuplot", first_line(["gnuplot", "--version"]))
    if have("mpost"):
        put("metapost", first_line(["mpost", "--version"]))
    if have("octave"):
        put("octave", first_line(["octave", "--version"]))
    if have("ngspice"):
        put("spice", first_line(["ngspice", "--version"]))
    for m in ("plotly", "bokeh"):
        if pymod(m):
            put(m, pyver(m))
    if have("Rscript"):
        put("lattice", _rscript('cat(R.version.string, "lattice", as.character(packageVersion("lattice")))'))
        sv = _rscript('cat(tryCatch(as.character(packageVersion("svglite")), error = function(e) "-"))')
        tk = _rscript('cat(tryCatch(as.character(packageVersion("tikzDevice")), error = function(e) "-"))')
        put("R devices", f"svglite {sv}; tikzDevice {tk}")
    if have("asy"):
        put("asymptote", first_line(["asy", "--version"]))
    if have("graph"):
        put("plotutils", first_line(["graph", "--version"]))
    if have("gracebat"):
        out = first_line(["sh", "-c", "gracebat -version 2>/dev/null | grep '^Grace-'"])
        put("grace", out)
    if pymod("pyx"):
        put("pyx", pyver("pyx"))
    if have("latex") and have("dvips"):
        put("pstricks", f"{first_line(['latex', '--version'])}; {first_line(['dvips', '--version'])}")
    if have("veusz"):
        out = first_line(["sh", "-c", "veusz --version 2>&1 | grep '^Veusz'"], env={"QT_QPA_PLATFORM": "offscreen"})
        put("veusz", out)
    if have("grap") and have("groff"):
        put("grap", f"{first_line(['grap', '-v'], stdin_null=True)}; {first_line(['groff', '--version'])}")
    if pymod("pygal"):
        put("pygal", pyver("pygal"))
    if have("pdftocairo"):
        put("post:pdftocairo", first_line(["pdftocairo", "-v"]))
    if have("qpdf"):
        put("post:qpdf", first_line(["qpdf", "--version"]))
    if have("gs"):
        put("post:ghostscript", "ghostscript " + first_line(["gs", "--version"]))
    if have("mutool"):
        put("post:mutool", first_line(["mutool", "-v"]))
    put("post:pikepdf", pyver("pikepdf"))
    return tv


def os_name() -> str:
    """The operating system, as people name it, with kernel and machine."""
    if platform.system() == "Darwin":
        return f"macOS {first_line(['sw_vers', '-productVersion'])} ({platform.machine()})"
    try:
        with open("/etc/os-release", encoding="utf-8", errors="replace") as f:
            fields = dict(line.rstrip("\n").partition("=")[::2] for line in f if "=" in line)
        name = fields.get("PRETTY_NAME", "").strip().strip('"') or "Linux"
        return f"{name} ({platform.release()}, {platform.machine()})"
    except OSError:
        return f"{platform.system()} {platform.release()} ({platform.machine()})"


def host_hash() -> str:
    """The host's name, hashed: which machine, without naming it."""
    return hashlib.sha256(platform.node().strip().encode()).hexdigest()[:10]


def p2c_version(p2c: str) -> str:
    """pdfgraph2csv's version: for pdfgraph2csv.py, its VERSION and a hash
    of its sources; for a command, the first line of `--version`."""
    if not p2c:
        return "none"
    if p2c.endswith(".py"):
        d = os.path.dirname(p2c)
        v = ""
        try:
            with open(os.path.join(d, "pdfpoints", "output", "jsonout.py"), encoding="utf-8") as f:
                m = re.search(r'VERSION = "([^"]+)"', f.read())
            v = m.group(1) if m else ""
        except OSError:
            pass
        h = hashlib.sha256()
        for root, dirs, files in sorted(os.walk(d)):
            dirs[:] = sorted(x for x in dirs if x not in SKIP_DIRS)
            for fn in sorted(files):
                if fn.endswith(".py"):
                    with open(os.path.join(root, fn), "rb") as f:
                        h.update(f.read())
        # (and the commit it was made from: pdfgraph2csv.py --version,
        # filled in by git archive or asked of git - pdfpoints/release.py)
        c = re.search(r"\(commit ([^)]*)\)", first_line([sys.executable, "-I", p2c, "--version"]))
        return "%s (sources %s%s)" % (v or "?", h.hexdigest()[:12], ", commit " + c.group(1) if c else "")
    return first_line(shlex.split(p2c) + ["--version"]) or "unknown"


def write(out: str, p2c: str, seed: Any, sets: str, version: str) -> dict[str, Any]:
    """env.json in OUT, and _build/versions.tsv (the tool versions)."""
    tv = tool_versions()
    os.makedirs(os.path.join(out, "_build"), exist_ok=True)
    with open(os.path.join(out, "_build", "versions.tsv"), "w", encoding="utf-8") as f:
        f.writelines(f"{k}\t{v}\n" for k, v in tv.items())
    osn = os_name()
    env = {"os": osn, "machine": platform.machine(), "machine_id": "%s/%s" % (osn.split(" (")[0], host_hash()),
           "python": platform.python_version(),
           "date": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d"),
           "pdfgraph2csv": "pdfgraph2csv.py" if p2c.endswith(".py") else (p2c or "none"),
           "pdfgraph2csv_version": p2c_version(p2c),
           "tool_versions": tv, "pdf_stress_version": version, "seed": seed,
           "sets": sets.split(",")}
    with open(os.path.join(out, "env.json"), "w", encoding="utf-8") as f:
        json.dump(env, f, indent=1, sort_keys=True)
    return env


if __name__ == "__main__":
    print(json.dumps(tool_versions(), indent=1))
    sys.exit(0)
