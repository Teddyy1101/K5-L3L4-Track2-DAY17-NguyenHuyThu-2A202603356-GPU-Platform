"""Section 2 · ways to run N tasks.  YOU EDIT THIS FILE.

Every runner takes the same arguments and returns the list of results in task order:
    run_xxx(fn, tasks, n) -> list
where `tasks` is a list of tuples of ints and `fn(*task)` does one unit of work.

The process runner uses spawn on every platform. The async runner is for
coroutine-based I/O work such as the async variant of W3.
"""
from __future__ import annotations

import asyncio
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from itertools import repeat
from multiprocessing import get_context


def run_sequential(fn, tasks, n=1):
    return [fn(*t) for t in tasks]


def run_threads(fn, tasks, n):
    with ThreadPoolExecutor(max_workers=n) as ex:
        return list(ex.map(lambda t: fn(*t), tasks))


def _run_task(fn, task):
    return fn(*task)


def run_processes(fn, tasks, n):
    with ProcessPoolExecutor(max_workers=n, mp_context=get_context("spawn")) as ex:
        return list(ex.map(_run_task, repeat(fn), tasks))


async def run_async(afn, tasks, n):
    """Run `afn(*task)` coroutines with at most n in flight. Return results in task order."""
    if n < 1:
        raise ValueError("n must be positive")
    slots = asyncio.Semaphore(n)

    async def run_one(task):
        async with slots:
            return await afn(*task)

    async with asyncio.TaskGroup() as group:
        jobs = [group.create_task(run_one(task)) for task in tasks]
    return [job.result() for job in jobs]


RUNNERS = {"sequential": run_sequential, "threads": run_threads, "processes": run_processes}
