"""A cache of drawn pages, for running the same PDFs again (the tests).

Drawing a page - parsing its content stream and executing it - is the
slowest step on pages of many megabytes of drawing instructions
(2305.15675v1-015: 18 s of 33), and its result depends only on the page,
the drawing code and one command-line setting.  When the environment
variable PDFPOINTS_PAGE_CACHE names a directory, the result of drawing
each page (the Interpreter's record: paths, texts, glyph markers, images,
colour strips, ...) is kept there, pickled, and read back the next time
the same page is drawn by the same code: tests/run_tests.sh sets it to
tests/.cache, so a case run again, or another case of the same PDF, skips
the drawing.  Without the variable nothing is cached.

A file's name holds two hashes:
  * the code: the source of the modules that drawing uses (read/, model,
    context, geometry, and the image and colour strip readers), and the
    versions of pdfminer and pikepdf: any change to them is a miss, and
    the files of other code are deleted when the first new one is written;
  * the page: the PDF's bytes, the page number, the matrix it is drawn
    with (a turned page is drawn turned) and --glyph-centre.
A file that cannot be read is a miss; one that cannot be written is
skipped.  Files are pickles compressed with zlib at its fastest level (a
fifth of the size: tests/.cache went from 775 MB to about 140 MB; reading
the largest, 111 MB unpacked, takes 0.26 s longer).  The cache is kept
under PDFPOINTS_PAGE_CACHE_MB megabytes (default 300; 0: no limit): when
a file written takes it over, the files read or written longest ago go
(a hit marks its file as used).  Files left by an interrupted write
(*.tmp an hour old: a younger one may be another process's write) go
when the other code's files are pruned.  Messages printed while drawing
(the size note) are kept and printed again on a hit.  Pages with pictures or image markers are not
kept: those records hold the PDF's image objects, read later from the
open document (2014_JPL-State_of_SW_Jun-29-031's image markers, read back
from a copy, lost their labels).
"""

from __future__ import annotations

import hashlib
import os
import pickle
import sys
import tempfile
import time
import zlib
from typing import TYPE_CHECKING, Any

from ..context import SETTINGS

if TYPE_CHECKING:
    from ..model import Matrix
    from .interpreter import Interpreter

ENV = "PDFPOINTS_PAGE_CACHE"
SIZE_ENV = "PDFPOINTS_PAGE_CACHE_MB"
_DEFAULT_MB = 300
_MAGIC = b"pdfpoints-page-cache zlib 1\n"
# (a younger *.tmp file may be another process's write in progress:
# --jobs, or the tests' cases run side by side)
_TMP_AGE_S = 3600  # a *.tmp file an hour old was left by an interrupted write
# the Interpreter's record of a drawn page: everything the later steps read
STATE = ("paths", "texts", "glyph_symbols", "image_marks", "colour_strips", "pictures", "images",
         "text_shown", "op_errors", "skipped_forms", "order", "notes", "invisible")
# the modules whose code decides what a page's drawing gives (relative to
# the package)
_CODE = ("read", "producers/recorded.py", "model.py", "context.py", "geometry.py", "charts/colourbar.py", "marks/image_marks.py")

_fingerprint: str | None = None
_pruned = False


def cache_dir() -> str | None:
    """The cache's directory, or None when pages are not cached."""
    d = os.environ.get(ENV)
    return d or None


def fingerprint() -> str:
    """A hash of the drawing code and the libraries it uses (made once)."""
    global _fingerprint
    if _fingerprint is None:
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        h = hashlib.sha256()
        files = []
        for rel in _CODE:
            p = os.path.join(root, rel)
            if os.path.isdir(p):
                files += sorted(os.path.join(p, f) for f in os.listdir(p) if f.endswith(".py"))
            else:
                files.append(p)
        for f in files:
            h.update(os.path.relpath(f, root).encode())
            with open(f, "rb") as fh:
                h.update(fh.read())
        for mod in ("pdfminer", "pikepdf"):
            try:
                h.update(("{} {}".format(mod, getattr(__import__(mod), "__version__", "?"))).encode())
            except ImportError:
                pass
        _fingerprint = h.hexdigest()[:16]
    return _fingerprint


def _path(it: Interpreter, ctm: Matrix | None) -> str | None:
    d = cache_dir()
    digest = getattr(it.doc, "digest", None)
    if d is None or digest is None:
        return None
    key = hashlib.sha256(repr((digest, it.number, ctm, SETTINGS.glyph_centre)).encode()).hexdigest()[:24]
    return os.path.join(d, f"{fingerprint()}-{key}.pkl")


def load(it: Interpreter, ctm: Matrix | None) -> bool:
    """Fill `it` with the cached drawing of its page, if there is one."""
    path = _path(it, ctm)
    if path is None or not os.path.exists(path):
        return False
    try:
        with open(path, "rb") as f:
            data = f.read()
        if not data.startswith(_MAGIC):
            return False
        state: dict[str, Any] = pickle.loads(zlib.decompress(data[len(_MAGIC):]))
    except MemoryError:
        raise
    except Exception:  # noqa: BLE001 - a bad cache entry is a miss
        return False
    try:
        os.utime(path)          # (used now: the size limit removes the least recently used)
    except OSError:
        pass
    if set(state) != set(STATE):
        return False
    for k, v in state.items():
        setattr(it, k, v)
    for note in it.notes:
        print(note, file=sys.stderr, flush=True)
    return True


def save(it: Interpreter, ctm: Matrix | None) -> None:
    """Keep the drawing of `it`'s page (written whole or not at all)."""
    global _pruned
    path = _path(it, ctm)
    # (pictures and image markers hold the PDF's image objects, read from
    # the open document later: a pickled copy cannot be read - such pages
    # are drawn each time; they are small)
    if path is None or it.pictures or it.image_marks:
        return
    d = os.path.dirname(path)
    try:
        os.makedirs(d, exist_ok=True)
        if not _pruned:
            # (the files of other code are no use any more)
            _pruned = True
            mine = fingerprint() + "-"
            now = time.time()
            for name in os.listdir(d):
                p = os.path.join(d, name)
                try:
                    if (name.endswith(".pkl") and not name.startswith(mine)) or (
                            name.endswith(".tmp") and now - os.path.getmtime(p) > _TMP_AGE_S):
                        os.remove(p)
                except OSError:
                    pass
        fd, tmp = tempfile.mkstemp(dir=d, suffix=".tmp")
        try:
            data = zlib.compress(pickle.dumps({k: getattr(it, k) for k in STATE},
                                              protocol=pickle.HIGHEST_PROTOCOL), 1)
            with os.fdopen(fd, "wb") as f:
                f.write(_MAGIC)
                f.write(data)
            os.replace(tmp, path)
        except BaseException:
            try:
                os.remove(tmp)
            except OSError:
                pass
            raise
        _limit(d, path)
    except MemoryError:
        raise
    except Exception:  # noqa: BLE001, S110 - a bad cache entry is a miss
        pass


def _limit(d: str, keep: str) -> None:
    """The cache under its size limit: the files used longest ago removed
    (not `keep`, the file just written)."""
    try:
        mb = float(os.environ.get(SIZE_ENV, _DEFAULT_MB))
    except ValueError:
        mb = _DEFAULT_MB
    if mb <= 0:
        return
    files = []
    total = 0
    for name in os.listdir(d):
        if not name.endswith(".pkl"):
            continue
        p = os.path.join(d, name)
        try:
            st = os.stat(p)
        except OSError:
            continue
        files.append((st.st_mtime, st.st_size, p))
        total += st.st_size
    limit = mb * 1e6
    for _t, size, p in sorted(files):
        if total <= limit:
            break
        if p == keep:
            continue
        try:
            os.remove(p)
            total -= size
        except OSError:
            pass
