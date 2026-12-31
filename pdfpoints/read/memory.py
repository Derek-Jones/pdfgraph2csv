"""Running out of memory without being killed.

On Linux a process that uses up the memory is usually killed by the
kernel (the out-of-memory killer) with no chance to report anything.  A
limit on the address space a little under the memory free at the start
(RAM and swap) makes an allocation past it fail instead, which Python
raises as MemoryError: pipeline.extract then reports the page that ran
out and goes on with the next one.

A small reserve of memory is held so that the report and the clean-up
can run when nothing else can be allocated: release() gives it up and
reserve() takes it again once the page's data has been freed.
"""

from __future__ import annotations

import gc
from typing import Any

# (a flag, not resource = None: mypy takes the module as always there)
try:
    import resource
    _HAVE_RESOURCE = True
except ImportError:              # (not on Windows: no limit, MemoryError still caught)
    _HAVE_RESOURCE = False

_FREE_SHARE = 0.9       # the limit: what is in use plus 90% of what is free
_RESERVE_BYTES = 16 << 20  # 16 MB held back for reporting and cleaning up

_reserve = None


def _meminfo() -> dict[str, Any]:
    """{field: bytes} from /proc/meminfo, or {} where there is none."""
    out = {}
    try:
        with open("/proc/meminfo") as f:
            for line in f:
                name, _, rest = line.partition(":")
                parts = rest.split()
                if parts and parts[0].isdigit():
                    out[name] = int(parts[0]) * (1024 if parts[1:2] == ["kB"] else 1)
    except OSError:
        pass
    return out


def _cgroup_free() -> Any:
    """The bytes the process's control group may still use (a container's
    limit, which /proc/meminfo does not show), or None if it has no limit."""
    for limit_file, used_file in (("/sys/fs/cgroup/memory.max", "/sys/fs/cgroup/memory.current"),
                                  ("/sys/fs/cgroup/memory/memory.limit_in_bytes",
                                   "/sys/fs/cgroup/memory/memory.usage_in_bytes")):
        try:
            with open(limit_file) as f:
                text = f.read().strip()
            if text == "max":
                return None
            limit = int(text)
            with open(used_file) as f:
                used = int(f.read().strip())
        except (OSError, ValueError):
            continue
        if limit >= 1 << 60:         # (v1 writes "no limit" as a huge number)
            return None
        return max(0, limit - used)
    return None


def _address_space() -> int:
    """The bytes of address space this process uses now (Linux), or 0."""
    if not _HAVE_RESOURCE:
        return 0
    try:
        with open("/proc/self/statm") as f:
            pages = int(f.read().split()[0])
        return pages * resource.getpagesize()
    except (OSError, ValueError, IndexError, AttributeError):
        return 0


def set_memory_limit(mb: float | None = None, share: float = 1.0) -> int | None:
    """Limit the address space: to `mb` megabytes if given (0: no limit
    of ours), else to what is in use plus 90% of the memory and swap free
    now - times `share`, the part of it this process may have (each of
    --jobs N processes reading pages has 1/N).  An existing lower limit is
    kept.  Returns the limit set in bytes, or None if none was set."""
    if not _HAVE_RESOURCE or mb == 0:
        return None
    if mb is None:
        info = _meminfo()
        free = info.get("MemAvailable", 0) + info.get("SwapFree", 0)
        group = _cgroup_free()
        if group is not None:
            free = min(free, group) if free else group
        if not free:
            return None
        limit = _address_space() + int(_FREE_SHARE * free * share)
    else:
        limit = int(mb) << 20
    try:
        soft, hard = resource.getrlimit(resource.RLIMIT_AS)
        if hard != resource.RLIM_INFINITY:
            limit = min(limit, hard)
        if soft != resource.RLIM_INFINITY and soft <= limit:
            return None              # (a lower limit is in force already)
        resource.setrlimit(resource.RLIMIT_AS, (limit, hard))
    except (ValueError, OSError):
        return None
    return limit


_YOUNG_OBJECTS = 200000   # objects made between two searches for unused cycles (Python's own: 2000; 16016-064: 23.6 s to 20.3)


def collect_seldom() -> None:
    """Look for objects that only refer to each other a hundred times less
    often than Python does, and never among those made while the program
    was loaded: a page makes millions of objects and few such cycles."""
    gc.enable()
    gc.set_threshold(_YOUNG_OBJECTS, 10, 10)
    gc.freeze()


def ran_out(e: BaseException) -> bool:
    """Whether an exception is running out of memory: a MemoryError, or
    the SystemError ("error return without exception set") that CPython
    raises when it cannot allocate a function's frame under the address
    space limit - out-of-memory-two-pages ran out so in the axis detectors
    once in three runs."""
    return isinstance(e, MemoryError) or (
        isinstance(e, SystemError) and "without exception set" in str(e))


def reserve() -> None:
    """Hold the reserve (again), if it can be had."""
    global _reserve
    if _reserve is None:
        try:
            _reserve = bytearray(_RESERVE_BYTES)
        except MemoryError:
            _reserve = None


def release() -> None:
    """Give up the reserve and collect what can be freed."""
    global _reserve
    _reserve = None
    gc.collect()
