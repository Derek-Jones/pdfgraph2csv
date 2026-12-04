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
skipped.  Messages printed while drawing (the size note) are kept and
printed again on a hit.  Pages with pictures or image markers are not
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
from typing import TYPE_CHECKING, Any

from ..context import SETTINGS

if TYPE_CHECKING:
    from .interpreter import Interpreter
    from ..model import Matrix

ENV = "PDFPOINTS_PAGE_CACHE"
# the Interpreter's record of a drawn page: everything the later steps read
STATE = ("paths", "texts", "glyph_symbols", "image_marks", "colour_strips", "pictures", "images",
         "text_shown", "op_errors", "skipped_forms", "order", "notes")
# the modules whose code decides what a page's drawing gives (relative to
# the package)
_CODE = ("read", "model.py", "context.py", "geometry.py", "charts/colourbar.py", "marks/image_marks.py")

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
                h.update(("%s %s" % (mod, getattr(__import__(mod), "__version__", "?"))).encode())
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
    return os.path.join(d, "%s-%s.pkl" % (fingerprint(), key))


def load(it: Interpreter, ctm: Matrix | None) -> bool:
    """Fill `it` with the cached drawing of its page, if there is one."""
    path = _path(it, ctm)
    if path is None or not os.path.exists(path):
        return False
    try:
        with open(path, "rb") as f:
            state: dict[str, Any] = pickle.load(f)
    except MemoryError:
        raise
    except Exception:
        return False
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
            for name in os.listdir(d):
                if name.endswith(".pkl") and not name.startswith(mine):
                    try:
                        os.remove(os.path.join(d, name))
                    except OSError:
                        pass
        fd, tmp = tempfile.mkstemp(dir=d, suffix=".tmp")
        try:
            with os.fdopen(fd, "wb") as f:
                pickle.dump({k: getattr(it, k) for k in STATE}, f, protocol=pickle.HIGHEST_PROTOCOL)
            os.replace(tmp, path)
        except BaseException:
            try:
                os.remove(tmp)
            except OSError:
                pass
            raise
    except MemoryError:
        raise
    except Exception:
        pass
