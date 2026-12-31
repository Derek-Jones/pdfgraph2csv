"""A cache of the text and graph stages, for running the same PDFs again
while the later stages change (the tests).

The page cache (read/page_cache.py) keeps a page's drawing; this keeps
what the stages after it made of the page up to the graphs: the text read,
the axes and graphs found (and the radial charts), with the page's facts
(text, axis, graph and symbol facts) and the drawing as those stages left
it, pickled together so that every record still points at the same
paths, texts and axes.  A change to the marker, chart, naming or output
code then reads each page's graphs back instead of finding them again
(ThomasBockPhD-073: 12 of 47 s; BehavioralNetworkScience-305: 16 of 23 s).

When the environment variable PDFPOINTS_STAGE_CACHE names a directory
(tests/run_tests.sh sets tests/.stage-cache), each page's state is kept
there under two hashes:

  * the code: the source of every module those stages import, followed
    through the package's imports from the modules of the stage functions
    (stages.text, stages.graphs, graphs.nongraphs, graphs.radial), with the
    producers package, the
    context and thresholds modules and the page cache's own hash of the
    drawing code;
  * the page: the PDF's bytes, the page number, how it was turned, the
    settings and options, the threshold overrides (PDFPOINTS_SET) and the
    producer profiles file.

Nothing is kept or read with --debug or --habits (the steps print and
record as they go), nor while a developer instrument watches the page
(PDFPOINTS_ROLES, _TRACE, _PROVENANCE, _MARGINS, _CALLS, _WATCH, _BREAK,
_CHECK_MODEL, _TYPEGUARD).  What the stages print to standard error and
the warnings they give are kept and given again on a hit.  The cache is
kept under PDFPOINTS_STAGE_CACHE_MB megabytes (default 500), the files
used longest ago going first (diskcache.py writes and reads the files).  Pages the page cache does not keep
(pictures, image markers) are not kept either.

PDFPOINTS_STAGE_CACHE_CHECK=1 reads a page's stages afresh even on a hit
and fails when they differ from what was kept (a check of the cache
itself: a stage reading state the key misses).
"""

from __future__ import annotations

import ast
import hashlib
import io
import os
import sys
import zlib
from collections.abc import Sequence, Sized
from typing import TYPE_CHECKING, Any, TypedDict, cast

from ..context import SETTINGS
from ..diskcache import read_entry, write_entry
from ..read import page_cache

if TYPE_CHECKING:
    from ..model import GraphGeometry, Text
    from ..read.interpreter import Interpreter
    from .run import PageRun

ENV = "PDFPOINTS_STAGE_CACHE"
SIZE_ENV = "PDFPOINTS_STAGE_CACHE_MB"
CHECK_ENV = "PDFPOINTS_STAGE_CACHE_CHECK"
_DEFAULT_MB = 500
_MAGIC = b"pdfpoints-stage-cache zlib 1\n"
# (the instruments that watch a page, or check it, as it is read)
_WATCHERS = ("PDFPOINTS_ROLES", "PDFPOINTS_TRACE", "PDFPOINTS_PROVENANCE", "PDFPOINTS_MARGINS", "PDFPOINTS_CALLS",
             "PDFPOINTS_WATCH", "PDFPOINTS_BREAK", "PDFPOINTS_CHECK_MODEL", "PDFPOINTS_TYPEGUARD",
             "PDFPOINTS_SCALED", "PDFPOINTS_SCALED_LOG", "PDFPOINTS_RULE_STATS", "PDFPOINTS_RULE_MATCHES",
             "PDFPOINTS_RULES_OFF")
# the modules of the stage functions, whose imports the code hash follows
_ROOTS = ("stages/text.py", "stages/graphs.py", "graphs/nongraphs.py", "graphs/radial.py")
# and whole parts that set what they read
_ALSO = ("producers", "context.py", "thresholds.py", "page.py", "model", "stages/stage_cache.py")
# the page's facts the stages make
_FACTS = ("text_facts", "axis_facts", "graph_facts", "symbol_facts", "copies")
_RUN = ("texts", "text_parts", "blobs", "boxes", "geometry", "charts")

_fingerprint: str | None = None


def _imports(path: str, root: str) -> list[str]:
    """The package's modules a module imports (paths relative to the
    package)."""
    try:
        with open(os.path.join(root, path)) as f:
            tree = ast.parse(f.read())
    except (OSError, SyntaxError):
        return []
    here = os.path.dirname(path)
    out = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.ImportFrom) or not node.level:
            continue
        base = here
        for _ in range(node.level - 1):
            base = os.path.dirname(base)
        mod = os.path.join(base, *node.module.split(".")) if node.module else base
        names = [mod] + [os.path.join(mod, a.name) for a in node.names]
        for m in names:
            for cand in (m + ".py", os.path.join(m, "__init__.py")):
                if os.path.exists(os.path.join(root, cand)):
                    out.append(os.path.normpath(cand))
    return out


def fingerprint() -> str:
    """The code hash (see the module's notes; made once)."""
    global _fingerprint
    if _fingerprint is None:
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        seen: set[str] = set()
        todo = list(_ROOTS)
        for rel in _ALSO:
            p = os.path.join(root, rel)
            if os.path.isdir(p):
                for d, _dirs, files in os.walk(p):
                    todo += [os.path.relpath(os.path.join(d, f), root) for f in files if f.endswith(".py")]
            else:
                todo.append(rel)
        while todo:
            rel = os.path.normpath(todo.pop())
            if rel in seen:
                continue
            seen.add(rel)
            todo += _imports(rel, root)
        h = hashlib.sha256(page_cache.fingerprint().encode())
        for rel in sorted(seen):
            h.update(rel.encode())
            with open(os.path.join(root, rel), "rb") as fh:
                h.update(fh.read())
        _fingerprint = h.hexdigest()[:16]
    return _fingerprint


def wanted(run: PageRun) -> bool:
    """Is this page's run to use the cache?"""
    if not os.environ.get(ENV) or run.opts.debug or run.tracer.active:
        return False
    return not any(os.environ.get(v) for v in _WATCHERS)


def _path(run: PageRun, it: Interpreter) -> str | None:
    digest = getattr(it.doc, "digest", None)
    if digest is None:
        return None
    o = run.opts
    key = repr((digest, run.pno, run.page.turn, run.part, SETTINGS.glyph_centre, SETTINGS.max_words, SETTINGS.value_name,
                SETTINGS.decimal_comma, SETTINGS.log_axes, SETTINGS.added_axes, SETTINGS.json, o.inside_only, o.max_frac, o.exclude_legend, o.errbars,
                os.environ.get("PDFPOINTS_SET", ""), _producers_config()))
    name = hashlib.sha256(key.encode()).hexdigest()[:24]
    return os.path.join(os.environ[ENV], f"{fingerprint()}-{name}.pkl")


def _producers_config() -> str:
    """Which producer profiles are in force (--producers)."""
    try:
        from ..producers.profiles import current
        c = current()
        return f"{getattr(c, 'path', '')}:{len(getattr(c, 'routes', ()))}"
    except Exception:  # noqa: BLE001 - no profiles: a key of its own
        return "?"


class Capture:
    """What the stages print to standard error and warn of, kept for a
    hit."""

    def __init__(self, run: PageRun) -> None:
        self.run = run
        self.warned = len(run.pdf.warnings)
        self.err = io.StringIO()
        self._stderr = sys.stderr
        sys.stderr = _Tee(self._stderr, self.err)

    def done(self) -> tuple[str, list[str]]:
        sys.stderr = self._stderr
        return self.err.getvalue(), list(self.run.pdf.warnings[self.warned:])


class _Tee(io.TextIOBase):
    def __init__(self, a: Any, b: io.StringIO) -> None:
        self.a, self.b = a, b

    def write(self, s: str) -> int:
        self.b.write(s)
        return int(self.a.write(s))

    def flush(self) -> None:
        self.a.flush()


def _state(run: PageRun, it: Interpreter) -> dict[str, Any]:
    return {"it": {k: getattr(it, k) for k in page_cache.STATE},
            "page": {k: getattr(run.page, k) for k in _FACTS},
            "run": {k: getattr(run, k) for k in _RUN}}


class _Kept(TypedDict):
    """What is kept of a page: the state of the drawing, the page's facts
    and the run (_state), and what the stages printed and warned of."""
    state: dict[str, dict[str, Any]]
    stderr: str
    warnings: list[str]


def _read(run: PageRun, it: Interpreter) -> _Kept | None:
    """The page's kept stages, or None (none kept, or not readable)."""
    path = _path(run, it)
    if path is None:
        return None
    kept = read_entry(path, _MAGIC)
    if not isinstance(kept, dict) or set(kept) != set(_Kept.__annotations__) or \
            not isinstance(kept["state"], dict) or set(kept["state"]) != {"it", "page", "run"}:
        return None
    return cast(_Kept, kept)


def load(run: PageRun, it: Interpreter) -> bool:
    """Fill the page's run with the kept stages, if they were kept: the
    drawing's records, the page's facts and the stage results replaced
    by the kept ones (one pickle, so all still point at one another)."""
    kept = _read(run, it)
    if kept is None:
        return False
    for k, v in kept["state"]["it"].items():
        setattr(it, k, v)
    for k, v in kept["state"]["page"].items():
        setattr(run.page, k, v)
    for k, v in kept["state"]["run"].items():
        setattr(run, k, v)
    # (the page's index of derived structures was built over the drawing
    # replaced: built again as asked for)
    from ..spatial import PageIndex
    run.page.index = PageIndex(run.page)
    if kept["stderr"]:
        sys.stderr.write(kept["stderr"])
    for w in kept["warnings"]:
        run.pdf.warn(w)
    return True


def save(run: PageRun, it: Interpreter, printed: str, warnings: list[str]) -> None:
    """Keep the page's stages (written whole or not at all)."""
    path = _path(run, it)
    if path is None or it.pictures or it.image_marks:
        return
    kept: _Kept = {"state": _state(run, it), "stderr": printed, "warnings": warnings}
    write_entry(path, _MAGIC, kept, fingerprint(), SIZE_ENV, _DEFAULT_MB)


def checking() -> bool:
    """PDFPOINTS_STAGE_CACHE_CHECK: read afresh on a hit and compare."""
    return bool(os.environ.get(CHECK_ENV))


def summary(run: PageRun) -> str:
    """What the stages found, in a few words for the check: the texts, and
    each graph's box and axis maps."""
    return _summary(run.texts, run.blobs, run.boxes, run.geometry, run.charts)


def _summary(texts: Sequence[Text], blobs: Sized, boxes: Sized, geometry: list[GraphGeometry], charts: Sized) -> str:
    graphs = [(tuple(round(v, 3) for v in g["rect"]), repr(g["x"]["map"]), repr(g["y"]["map"]))
              for g in geometry]
    # (the words too, by a checksum: "1" kept as "2" passed)
    words = zlib.crc32(repr([(t.text, t.value, t.bbox) for t in texts]).encode())
    return repr((len(texts), words, len(blobs), len(boxes), graphs, len(charts)))


def kept_summary(run: PageRun, it: Interpreter) -> str | None:
    """The summary of the kept stages, or None (none kept)."""
    kept = _read(run, it)
    if kept is None:
        return None
    r = kept["state"]["run"]
    return _summary(r["texts"], r["blobs"], r["boxes"], r["geometry"], r["charts"])
