"""The files of the two disk caches, for running the same PDFs again (the
tests): drawn pages (read/page_cache.py) and the text and graph stages
(stages/stage_cache.py).  Each cache decides its own keys and what it
keeps; this module keeps the files:

  * an entry is one file, NAME.pkl: a line naming the cache and its
    format (`magic`), then the object pickled and compressed with zlib at
    its fastest level (a fifth of the size: tests/.cache went from 775 MB
    to about 140 MB);
  * it is written whole or not at all (a temporary *.tmp file renamed
    over it), so a run that stops, or another process reading, never sees
    half of one;
  * a file that cannot be read is a miss, one that cannot be written is
    skipped: the cache only ever saves time;
  * file names start with the hash of the code that made them; the first
    time a process writes to a directory, the files of other code go, and
    *.tmp files left by an interrupted write (an hour old: a younger one
    may be another process's write in progress, --jobs or the tests' cases
    run side by side);
  * the directory is kept under a size limit, the files read or written
    longest ago going first (a hit marks its file as used).

(Moved here from the two caches, which each had a copy of the reading,
writing and pruning, 2026-12-20; the stage cache did not remove stale
*.tmp files.)
"""

from __future__ import annotations

import math
import os
import pickle
import tempfile
import time
import zlib

from .untrusted import tolerate

_TMP_AGE_S = 3600  # a *.tmp file an hour old was left by an interrupted write

# the directories this process has pruned of other code's files
_pruned: set[str] = set()


def read_entry(path: str, magic: bytes) -> object | None:
    """The object kept in `path` by write_entry with `magic`, or None: a
    missing, foreign or unreadable file is a miss.  A hit marks the file
    used (for limit_size)."""
    if not os.path.exists(path):
        return None
    try:
        with open(path, "rb") as f:
            data = f.read()
        if not data.startswith(magic):
            return None
        kept: object = pickle.loads(zlib.decompress(data[len(magic):]))
    except Exception as fault:  # noqa: BLE001 - a bad entry is a miss
        tolerate(fault, "diskcache.read_entry")
        return None
    try:
        os.utime(path)
    except OSError:
        pass
    return kept


def write_entry(path: str, magic: bytes, obj: object, code: str, size_env: str, default_mb: float) -> None:
    """Keep `obj` in `path` (written whole or not at all), after pruning
    the directory of files of code other than `code` (once a process),
    and keep the directory under its size limit (`size_env`, in megabytes;
    else `default_mb`).  What cannot be written is skipped."""
    d = os.path.dirname(path)
    try:
        os.makedirs(d, exist_ok=True)
        if d not in _pruned:
            _pruned.add(d)
            _prune(d, code + "-")
        data = zlib.compress(pickle.dumps(obj, protocol=pickle.HIGHEST_PROTOCOL), 1)
        fd, tmp = tempfile.mkstemp(dir=d, suffix=".tmp")
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(magic)
                f.write(data)
            os.replace(tmp, path)
        except BaseException:
            try:
                os.remove(tmp)
            except OSError:
                pass
            raise
        limit_size(d, path, size_env, default_mb)
    except Exception as fault:  # noqa: BLE001 - what cannot be kept is made afresh next time
        tolerate(fault, "diskcache.write_entry")


def _prune(d: str, mine: str) -> None:
    """Remove the entries of other code (names not starting with `mine`)
    and the *.tmp files of interrupted writes."""
    now = time.time()
    for name in os.listdir(d):
        p = os.path.join(d, name)
        try:
            if (name.endswith(".pkl") and not name.startswith(mine)) or (
                    name.endswith(".tmp") and now - os.path.getmtime(p) > _TMP_AGE_S):
                os.remove(p)
        except OSError:
            pass


def limit_size(d: str, keep: str, env: str, default_mb: float) -> None:
    """A cache directory under its size limit (environment variable `env`,
    in megabytes; else `default_mb`, as when it is no number; 0 or less:
    no limit): the files used longest
    ago removed (not `keep`, the file just written)."""
    try:
        mb = float(os.environ.get(env, default_mb))
    except ValueError:
        mb = default_mb
    if math.isnan(mb):              # ("nan" is a float, and compares with nothing: every file but one went)
        mb = default_mb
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
