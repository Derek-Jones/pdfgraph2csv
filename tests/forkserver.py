#!/usr/bin/env python3
"""A fork server for the regression tests: python3 tests/forkserver.py SOCKET.

Each case of tests/run_tests.sh used to start Python and import pdfminer,
pikepdf and fontTools afresh: about 0.2 s of the 0.27 s before the program
does anything, for each of the suite's ~650 runs.  This server imports
those once and waits on a Unix socket; tests/forkrun.py, started in the
program's place, hands over its arguments, environment, working
directory and its stdin, stdout and stderr, and the server forks a child
that runs pdfgraph2csv.py as `python3 pdfgraph2csv.py ARGS` would.

Only third-party modules are imported here: pdfpoints itself is imported
in each child, so whatever it reads from the environment at import
(PDFPOINTS_TYPEGUARD, PDFPOINTS_CALLS, PDFPOINTS_SET ...) is read for that
run, and no state of one run reaches another.  The child's exit status
(or the signal that ended it) goes back to forkrun.py, which exits with
it; a signal sent to forkrun.py (timeout's) is passed on to the child.

Protocol, one connection a run: the client sends one message, a JSON
object {"argv", "cwd", "env"} with its fds 0, 1, 2 attached (SCM_RIGHTS);
the server answers "pid N\\n" when the child is running, then "exit N\\n"
or "signal N\\n" when it has ended.
(Added 2026-12-20: the suggestion "test cases as data", its last part.)
"""

from __future__ import annotations

import array
import atexit
import json
import os
import runpy
import signal
import socket
import sys

_PRELOAD = ("pdfminer.pdfparser", "pdfminer.pdfdocument", "pdfminer.pdfpage", "pdfminer.pdfinterp",
            "pdfminer.converter", "pdfminer.layout", "pdfminer.pdftypes", "pdfminer.psparser",
            "pikepdf", "fontTools.ttLib", "fontTools.cffLib", "dateutil.parser", "zlib", "json",
            "csv", "argparse", "decimal", "fractions", "statistics", "unicodedata", "difflib")
_MAX_MSG = 1 << 20          # a request: arguments and environment, well under a megabyte


def _preload() -> None:
    import importlib
    for name in _PRELOAD:
        try:
            importlib.import_module(name)
        except ImportError:
            pass


def _receive(conn: socket.socket) -> tuple[dict[str, object], list[int]]:
    """The request and the three fds sent with it."""
    fds = array.array("i")
    msg, anc, _flags, _addr = conn.recvmsg(_MAX_MSG, socket.CMSG_LEN(3 * fds.itemsize))
    for level, kind, data in anc:
        if level == socket.SOL_SOCKET and kind == socket.SCM_RIGHTS:
            fds.frombytes(data[:len(data) - (len(data) % fds.itemsize)])
    req = json.loads(msg.decode("utf-8"))
    if not isinstance(req, dict) or len(fds) != 3:
        raise ValueError("a request with its three fds was expected")
    return req, list(fds)


def _run(req: dict[str, object], fds: list[int], program: str) -> None:
    """In the child: become `python3 PROGRAM ARGS` and run (never returns)."""
    code = 0
    try:
        for target, fd in enumerate(fds):
            os.dup2(fd, target)
            os.close(fd)
        os.chdir(str(req["cwd"]))
        env = req["env"]
        argv = req["argv"]
        if not isinstance(env, dict) or not isinstance(argv, list):
            raise TypeError("bad request")
        os.environ.clear()
        os.environ.update({str(k): str(v) for k, v in env.items()})
        sys.argv = [program] + [str(a) for a in argv]
        sys.path[0] = os.path.dirname(program)
        # (fresh streams on the new fds, as a new process would have)
        sys.stdin = open(0, closefd=False)                              # noqa: SIM115
        sys.stdout = open(1, "w", closefd=False)                        # noqa: SIM115
        sys.stderr = open(2, "w", closefd=False)                        # noqa: SIM115
        try:
            runpy.run_path(program, run_name="__main__")
        except SystemExit as e:
            code = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
            if e.code is not None and not isinstance(e.code, int):
                print(e.code, file=sys.stderr)
        atexit._run_exitfuncs()
    except BaseException:  # noqa: BLE001 - reported as Python would, status 1
        import traceback
        traceback.print_exc()
        code = 1
    try:
        sys.stdout.flush()
        sys.stderr.flush()
    finally:
        os._exit(code)


def _handle(conn: socket.socket, program: str) -> None:
    """In a handler process: start the run, report its pid and its end."""
    signal.signal(signal.SIGCHLD, signal.SIG_DFL)
    req, fds = _receive(conn)
    pid = os.fork()
    if pid == 0:
        conn.close()
        signal.signal(signal.SIGTERM, signal.SIG_DFL)
        signal.signal(signal.SIGINT, signal.SIG_DFL)
        atexit._clear()
        _run(req, fds, program)
    for fd in fds:
        os.close(fd)
    conn.sendall(f"pid {pid}\n".encode())
    _, status = os.waitpid(pid, 0)
    if os.WIFSIGNALED(status):
        conn.sendall(f"signal {os.WTERMSIG(status)}\n".encode())
    else:
        conn.sendall(f"exit {os.WEXITSTATUS(status)}\n".encode())


def serve(path: str, program: str) -> None:
    _preload()
    if os.path.exists(path):
        os.remove(path)
    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    srv.bind(path)
    srv.listen(64)
    signal.signal(signal.SIGCHLD, signal.SIG_IGN)      # handlers reaped by the system
    signal.signal(signal.SIGTERM, lambda *_: os._exit(0))
    while True:
        try:
            conn, _ = srv.accept()
        except InterruptedError:
            continue
        if os.fork() == 0:
            srv.close()
            try:
                _handle(conn, program)
            except BaseException:  # noqa: BLE001, S110 - the client sees the connection close
                pass
            os._exit(0)
        conn.close()


def main() -> None:
    if len(sys.argv) != 3:
        sys.exit("usage: forkserver.py SOCKET PROGRAM")
    serve(sys.argv[1], os.path.abspath(sys.argv[2]))


if __name__ == "__main__":
    main()
