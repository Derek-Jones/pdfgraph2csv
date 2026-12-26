"""Run pdfgraph2csv.py through the tests' fork server (tests/forkserver.py):
python3 -I -S tests/forkrun.py SOCKET PYTHON PROGRAM ARGS...

Started in the program's place by tests/run_tests.sh, with -I -S (no site
packages: 15 ms).  It hands its arguments, environment, working directory
and stdin, stdout and stderr to the server, passes on any signal it gets
(timeout's) to the run, and exits as the run did.  Without the server (no
socket, or it does not answer), it becomes `PYTHON PROGRAM ARGS` itself,
as the tests ran before.
"""

from __future__ import annotations

import array
import json
import os
import signal
import socket
import sys


def fallback(python: str, program: str, args: list[str]) -> None:
    os.execvp(python, [python, program] + args)


def main() -> None:
    path, python, program = sys.argv[1:4]
    args = sys.argv[4:]
    try:
        conn = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        conn.connect(path)
        req = json.dumps({"argv": args, "cwd": os.getcwd(), "env": dict(os.environ)}).encode("utf-8")
        conn.sendmsg([req], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array("i", [0, 1, 2]).tobytes())])
        f = conn.makefile("r")
        first = f.readline().split()
    except OSError:
        fallback(python, program, args)
        return
    if len(first) != 2 or first[0] != "pid":
        fallback(python, program, args)        # (the server failed before the run began)
        return
    pid = int(first[1])

    def forward(sig: int, _frame: object) -> None:
        try:
            os.kill(pid, sig)
        except OSError:
            pass
    for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(sig, forward)
    while True:
        try:
            end = f.readline().split()
            break
        except InterruptedError:
            continue
    if len(end) == 2 and end[0] == "exit":
        sys.exit(int(end[1]))
    if len(end) == 2 and end[0] == "signal":
        s = int(end[1])
        signal.signal(s, signal.SIG_DFL)
        os.kill(os.getpid(), s)
    sys.exit(1)


if __name__ == "__main__":
    main()
