"""Which functions ran and what they decided: a developer tool, set on by
environment variables, that changes nothing the program writes.

  PDFPOINTS_CALLS=DIR     each process (the main one, and each that reads
                          pages with --jobs) writes DIR/<pid>.json when it
                          ends: {"called": [...], "fired": [...]}, the
                          functions of the package that ran and those that
                          returned something (not None, False, 0 or empty)
                          at least once, each named "path:qualname"
                          ("pdfpoints/graphs/lattice.py:_titled_one_scale").
                          tests/run_tests.sh --index gathers them into
                          tests/.index.json, and --changed runs the cases
                          where a changed function ran (tests/case_index.py)
  PDFPOINTS_WATCH=SPEC    every call of the functions named printed to
                          standard error as it ends, its arguments and
                          what it returned, shortly ("[watch] lattice.
                          _titled_one_scale(block=[3 graphs], ...) -> False");
                          calls inside a watched call are indented
  PDFPOINTS_BREAK=SPEC    the debugger (pdb) at the start of each function
                          named: pages read in this process (--jobs 1, the
                          default), from a terminal

SPEC is a comma-separated list of modules (all their functions) and
functions, each by its dotted name or any end of it: "graphs.lattice" or
"lattice", "graphs.lattice_names._titled_one_scale", "lattice_names._titled_one_scale" or
"_titled_one_scale", "Assembly.add_line_points".

Python 3.12 or later watches through sys.monitoring, which turns each
event off where it is no longer wanted, so PDFPOINTS_CALLS costs little;
older Pythons use sys.setprofile, which sees every call (slower).
"""

from __future__ import annotations

import atexit
import json
import os
import sys
from types import CodeType, FrameType
from typing import Any, Callable

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))     # .../pdfpoints
_BASE = os.path.dirname(ROOT)
CALLS_ENV, WATCH_ENV, BREAK_ENV = "PDFPOINTS_CALLS", "PDFPOINTS_WATCH", "PDFPOINTS_BREAK"
_SHORT_CHARS = 300     # a watched call's line: at most 300 characters
_SHORT_ITEMS = 3       # a short list or dict: its first 3 items
_EMPTY_BUDGET = 2000   # a function's ends watched until it has returned nothing 2000 times
_GENERATORS = 0x20 | 0x200 | 0x100 | 0x80   # CO_GENERATOR, CO_ASYNC_GENERATOR, CO_ITERABLE_COROUTINE, CO_COROUTINE


def key_of(code: CodeType) -> str | None:
    """"pdfpoints/graphs/lattice.py:_titled_one_scale" for a function of the
    package; None for any other code."""
    path = code.co_filename
    if not path.startswith(ROOT) or os.path.basename(path) == "calls.py":
        return None
    return os.path.relpath(path, _BASE).replace(os.sep, "/") + ":" + getattr(code, "co_qualname", code.co_name)


def dotted(key: str) -> tuple[str, str]:
    """("graphs.lattice", "_titled_one_scale") for "pdfpoints/graphs/lattice.py:_titled_one_scale"."""
    path, _, qual = key.partition(":")
    mod = path[len("pdfpoints/"):-len(".py")].replace("/", ".")
    return mod.removesuffix(".__init__"), qual


def matcher(spec: str) -> Callable[[str], bool]:
    """A test of keys ("path:qualname") for a SPEC (see the module's
    notes): each item names a module, or a function, by its dotted name or
    any end of it ("lattice", "graphs.lattice", "lattice_names._titled_one_scale",
    "_titled_one_scale")."""
    parts = [p.strip() for p in spec.split(",") if p.strip()]

    def ends(full: str, p: str) -> bool:
        return full == p or full.endswith("." + p)

    def test(k: str) -> bool:
        mod, qual = dotted(k)
        return any(ends(mod, p) or ends(mod + "." + qual, p) for p in parts)
    return test


def short(v: Any, depth: int = 0) -> str:
    """A value in a few words: graphs by title, symbols by shape and place,
    texts by their words, long lists by their length."""
    if isinstance(v, dict):
        if "rect" in v and ("x" in v or "title" in v):
            return f"graph({v.get('title') or ''!r} at {tuple(round(c) for c in v['rect'])})"
        if "orient" in v and "map" in v and "pos" in v:
            m = v.get("map") or {}
            return f"{v['orient']}-axis({m.get('kind')} at {v['pos']:.1f}, {len(v.get('labels') or ())} labels)"
        if "shape" in v and "cx" in v:
            return f"{v['shape']}@({v['cx']:.1f},{v['cy']:.1f})"
        if "bbox" in v and ("text" in v or "chars" in v):
            return f"text({(v.get('text') or '')!r})"
        if depth:
            return f"{{{len(v)} keys}}"
        items = list(v.items())[:_SHORT_ITEMS]
        more = ", ..." if len(v) > _SHORT_ITEMS else ""
        return "{" + ", ".join(f"{k!r}: {short(x, 1)}" for k, x in items) + more + "}"
    if isinstance(v, (list, tuple, set, frozenset)):
        seq = list(v)
        if len(seq) > _SHORT_ITEMS or depth:
            kinds = {short(x, 2).split("(")[0].split("@")[0] for x in seq[:20]}
            kind = kinds.pop() if len(kinds) == 1 else "items"
            return f"[{len(seq)} {kind}]"
        inner = ", ".join(short(x, depth + 1) for x in seq)
        return f"({inner})" if isinstance(v, tuple) else f"[{inner}]"
    if isinstance(v, float):
        return f"{v:.4g}"
    if isinstance(v, str):
        return repr(v if len(v) <= 40 else v[:37] + "...")
    if v is None or isinstance(v, (bool, int)):
        return repr(v)
    return type(v).__name__


def fired(v: Any) -> bool:
    """Did a function's result decide something: not None, False, 0 or
    empty?"""
    try:
        return bool(v)
    except Exception:  # noqa: BLE001 - an array or such: something
        return True


class _Watcher:
    def __init__(self) -> None:
        self.calls_dir = os.environ.get(CALLS_ENV) or ""
        watch, brk = os.environ.get(WATCH_ENV) or "", os.environ.get(BREAK_ENV) or ""
        self.watch = matcher(watch) if watch else None
        self.brk = matcher(brk) if brk else None
        self.called: set[str] = set()
        self.fired: set[str] = set()
        self.empty: dict[str, int] = {}
        self.keys: dict[CodeType, str | None] = {}
        self.depth = 0
        self.args: list[str] = []

    def key(self, code: CodeType) -> str | None:
        k = self.keys.get(code, "")
        if k == "":
            k = self.keys[code] = key_of(code)
        return k

    def watched(self, k: str) -> bool:
        return self.watch is not None and self.watch(k)

    def start(self, code: CodeType, frame: FrameType | None) -> bool:
        """A call begins; True while this function's starts are still wanted."""
        k = self.key(code)
        if k is None:
            return False
        self.called.add(k)
        want = False
        if self.watch is not None and self.watch(k) and code.co_flags & _GENERATORS:
            # (a generator: its calls printed as they begin - its ends are
            # yields)
            want = True
            print(f"[watch] {'  ' * self.depth}{k} (a generator) begins", file=sys.stderr)
        elif self.watch is not None and self.watch(k):
            want = True
            args = ""
            if frame is not None:
                names = code.co_varnames[:code.co_argcount + code.co_kwonlyargcount]
                args = ", ".join(f"{n}={short(frame.f_locals.get(n))}" for n in names if n != "self")
            mod, qual = dotted(k)
            self.args.append(f"{mod}.{qual}({args})")
            self.depth += 1
        if self.brk is not None and self.brk(k):
            want = True
            if frame is not None:
                import pdb  # noqa: T100 - PDFPOINTS_BREAK asks for the debugger
                print(f"[break] {k}", file=sys.stderr)
                pdb.Pdb().set_trace(frame)
        return want

    def end(self, code: CodeType, value: Any) -> bool:
        """A call ends; True while this function's ends are still wanted."""
        k = self.key(code)
        if k is None:
            return False
        # (lambdas, comprehensions and inner functions: whether they ran is
        # enough - their ends, the hottest calls, cost the most to watch)
        if "<" in k:
            return self.watched(k) or self.brk is not None
        if k not in self.fired and fired(value):
            self.fired.add(k)
        # (a function that has returned nothing 2000 times: no longer
        # watched - a test asked of every symbol; it ran, which is in
        # "called")
        n = self.empty[k] = self.empty.get(k, 0) + 1
        want = self.watched(k) or (k not in self.fired and n < _EMPTY_BUDGET)
        if self.watched(k) and self.args and not code.co_flags & _GENERATORS:
            self.depth -= 1
            line = f"[watch] {'  ' * self.depth}{self.args.pop()} -> {short(value)}"
            print(line if len(line) <= _SHORT_CHARS else line[:_SHORT_CHARS - 3] + "...", file=sys.stderr)
        return want or self.brk is not None

    def write(self) -> None:
        if not self.calls_dir:
            return
        os.makedirs(self.calls_dir, exist_ok=True)
        path = os.path.join(self.calls_dir, f"{os.getpid()}.json")
        with open(path, "w") as f:
            json.dump({"called": sorted(self.called), "fired": sorted(self.fired)}, f)


def install() -> None:
    """Watch the package's functions as the environment asks."""
    w = _Watcher()
    atexit.register(w.write)
    try:
        # (a process reading pages for --jobs ends without atexit: its
        # finalizers run)
        from multiprocessing import util
        util.Finalize(None, w.write, exitpriority=10)
    except Exception:  # noqa: BLE001, S110 - the main process's atexit writes it then
        pass
    mon = getattr(sys, "monitoring", None)
    if mon is not None:
        tid = next((t for t in (mon.PROFILER_ID, 3, 4, 5) if mon.get_tool(t) is None), None)
        if tid is not None:
            mon.use_tool_id(tid, "pdfpoints calls")

            def on_start(code: CodeType, offset: int) -> Any:
                return None if w.start(code, sys._getframe(1)) else mon.DISABLE

            def on_end(code: CodeType, offset: int, value: Any) -> Any:
                return None if w.end(code, value) else mon.DISABLE

            def on_unwind(code: CodeType, offset: int, exc: BaseException) -> Any:
                # (a watched call ended by an exception: printed so)
                k = w.key(code)
                if k is not None and w.watched(k) and not code.co_flags & _GENERATORS:
                    w.end(code, f"raised {type(exc).__name__}")

            mon.register_callback(tid, mon.events.PY_START, on_start)
            mon.register_callback(tid, mon.events.PY_RETURN, on_end)
            events = mon.events.PY_START | mon.events.PY_RETURN
            if w.watch is not None:
                mon.register_callback(tid, mon.events.PY_UNWIND, on_unwind)
                events |= mon.events.PY_UNWIND
            mon.set_events(tid, events)
            return

    def profile(frame: FrameType, event: str, arg: Any) -> None:
        if event == "call":
            w.start(frame.f_code, frame)
        elif event == "return":
            w.end(frame.f_code, arg)
    sys.setprofile(profile)
