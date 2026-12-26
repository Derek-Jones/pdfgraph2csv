"""Tasks run in other processes (--jobs N: pipeline.extract_pages reads
pages so).

Each process is started afresh (the "spawn" way on every system, so that
nothing of the main process's state is copied by accident: what a process
needs is given to its `start` function) and does one task at a time; at
most N tasks are given out at once, so that when a process stops - killed
for using too much memory, or crashed - the tasks it may have been doing
are known: those given out and not finished.  Each of them is run again
alone, in a process of its own; one whose process stops again is reported
as STOPPED and the others go on.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from typing import Any, Callable


class Stopped:
    """The result of a task whose process stopped, even when run alone."""
    __slots__ = ()


STOPPED = Stopped()


def run_tasks(start: Callable[..., None], start_args: tuple[Any, ...], task: Callable[[int], Any],
              items: Sequence[int], jobs: int,
              began: Callable[[int], object]) -> Iterator[tuple[int, Any]]:
    """task(item) for each of `items` in `jobs` processes, each set up by
    start(*start_args) before its first task: (item, result) as each task
    ends, in the order they end, or (item, STOPPED) for an item whose
    process stopped twice (see the module's docstring).  `began`
    is called with each item as it is given out."""
    # (loaded here: a file read in this process needs none of them)
    import multiprocessing
    from concurrent.futures import FIRST_COMPLETED, Future, ProcessPoolExecutor, wait
    from concurrent.futures.process import BrokenProcessPool
    ctx = multiprocessing.get_context("spawn")
    todo = list(reversed(items))           # (taken from the end)
    suspects: list[int] = []
    while todo or suspects:
        if suspects:
            # (alone: a process that stops now stopped because of this item)
            item = suspects.pop(0)
            with ProcessPoolExecutor(1, mp_context=ctx, initializer=start, initargs=start_args) as alone:
                try:
                    result = alone.submit(task, item).result()
                except BrokenProcessPool:
                    result = STOPPED
            yield item, result
            continue
        pool = ProcessPoolExecutor(min(jobs, len(todo)), mp_context=ctx, initializer=start, initargs=start_args)
        running: dict[Future[Any], int] = {}
        try:
            while todo or running:
                broken = False
                while todo and len(running) < jobs:
                    item = todo[-1]
                    try:
                        running[pool.submit(task, item)] = item
                    except BrokenProcessPool:
                        broken = True
                        break
                    todo.pop()
                    began(item)
                if not broken:
                    done, _ = wait(running, return_when=FIRST_COMPLETED)
                    for f in done:
                        try:
                            result = f.result()
                        except BrokenProcessPool:
                            broken = True
                            continue
                        yield running.pop(f), result
                if broken:
                    # (every task given out fails with the pool: each is
                    # run again alone)
                    suspects += sorted(running.values())
                    running.clear()
                    break
        finally:
            pool.shutdown(wait=True, cancel_futures=True)
