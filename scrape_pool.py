"""Bounded, polite concurrency for job_scraper.

One scrape card is a list of (query, board) tasks. Workers take tasks so that:
- each board has at most SCRAPE_PER_SITE tasks running at once (default 2),
- the whole machine has at most SCRAPE_MAX_BROWSERS browsers open (default 4),
- a board slot rests PAUSE seconds after each task before the next task may use it,
- a board that answers "blocked" (403/429) backs off, and is dropped for the rest of
  the run after SCRAPE_BLOCK_LIMIT blocked tasks in a row (default 3),
- one thread owns the database connection and does every read and write (DBWriter).

The board and browser limits are slot files under <log dir>/scrape_slots, locked with an
OS file lock, so they hold across the parallel card processes and free themselves when a
process dies.
"""
from __future__ import annotations

import os
import queue
import random
import threading
import time
from collections import Counter
from concurrent.futures import Future
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

if os.name == "nt":
    import msvcrt

    def _try_lock(fh) -> bool:
        try:
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
            return True
        except OSError:
            return False

    def _unlock(fh) -> None:
        fh.seek(0)
        msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
else:
    import fcntl

    def _try_lock(fh) -> bool:
        try:
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except OSError:
            return False

    def _unlock(fh) -> None:
        fcntl.flock(fh.fileno(), fcntl.LOCK_UN)


def env_int(name: str, default: int, low: int = 1) -> int:
    try:
        return max(low, int(os.environ.get(name, default)))
    except ValueError:
        return default


class Slots:
    """A counting semaphore shared by every process that uses the same directory and name."""

    def __init__(self, directory: Path, name: str, size: int):
        directory.mkdir(parents=True, exist_ok=True)
        self.paths = [directory / f"{name}_{i}.lock" for i in range(max(1, size))]

    def try_acquire(self):
        for path in self.paths:
            fh = open(path, "a+b")
            if _try_lock(fh):
                return fh
            fh.close()
        return None

    def acquire(self, poll: float = 0.5, stop: threading.Event | None = None):
        while True:
            fh = self.try_acquire()
            if fh is not None or (stop is not None and stop.is_set()):
                return fh
            time.sleep(poll)

    @staticmethod
    def release(fh) -> None:
        if fh is None:
            return
        try:
            _unlock(fh)
        finally:
            fh.close()


class DBWriter:
    """Runs every call on one thread that owns the connection. db.method(...) blocks for the result."""

    def __init__(self, open_db: Callable[[], Any]):
        self._q: queue.Queue = queue.Queue()
        self._ready: Future = Future()
        self._thread = threading.Thread(target=self._loop, args=(open_db,), name="db-writer", daemon=True)
        self._thread.start()
        self._ready.result()

    def _loop(self, open_db) -> None:
        try:
            db = open_db()
        except BaseException as error:
            self._ready.set_exception(error)
            return
        self._ready.set_result(True)
        while True:
            item = self._q.get()
            if item is None:
                db.close()
                return
            fut, name, args, kwargs = item
            try:
                fut.set_result(getattr(db, name)(*args, **kwargs))
            except BaseException as error:
                fut.set_exception(error)

    def __getattr__(self, name: str):
        def call(*args, **kwargs):
            fut: Future = Future()
            self._q.put((fut, name, args, kwargs))
            return fut.result()
        return call

    def close(self) -> None:
        self._q.put(None)
        self._thread.join(timeout=30)


@dataclass
class Task:
    index: int
    board: str
    item: dict


@dataclass
class Report:
    done: list[Task] = field(default_factory=list)
    dropped: list[Task] = field(default_factory=list)
    blocked: Counter = field(default_factory=Counter)
    peak_per_board: Counter = field(default_factory=Counter)
    peak_total: int = 0


class Blocked(Exception):
    """A board refused the task (403/429, a block page). The task found nothing."""

    def __init__(self, board: str, status: Any = None):
        super().__init__(f"{board} blocked status={status}")
        self.board = board
        self.status = status


def run_tasks(
    tasks: list[Task],
    run_task: Callable[[Task], Any],
    *,
    slot_dir: Path,
    per_site: int,
    max_browsers: int,
    pause: float,
    block_limit: int = 3,
    backoff: float = 30.0,
    on_result: Callable[[Task, Any, BaseException | None], None] = lambda t, r, e: None,
    log: Callable[[str], None] = print,
    jitter: Callable[[float], float] = lambda s: s * random.uniform(0.75, 1.25),
    sleep: Callable[[float], None] = time.sleep,
    poll: float = 0.5,
) -> Report:
    """Run every task once (or drop it when its board is cut off). Results go to on_result."""
    report = Report()
    pending = list(tasks)
    cond = threading.Condition()
    running: Counter = Counter()
    in_a_row: Counter = Counter()
    not_before: dict[str, float] = {}
    tripped: set[str] = set()
    boards = sorted({t.board for t in tasks})
    site = {b: Slots(slot_dir, f"site_{b}", per_site) for b in boards}
    browsers = Slots(slot_dir, "browser", max_browsers)

    def take():
        """The next task whose board has a free slot, with that slot held; None when all are done."""
        while True:
            with cond:
                for t in [t for t in pending if t.board in tripped]:
                    pending.remove(t)
                    report.dropped.append(t)
                if not pending:
                    return None, None
                now = time.monotonic()
                for t in pending:
                    if running[t.board] >= per_site or not_before.get(t.board, 0) > now:
                        continue
                    fh = site[t.board].try_acquire()
                    if fh is None:
                        continue
                    pending.remove(t)
                    running[t.board] += 1
                    report.peak_per_board[t.board] = max(report.peak_per_board[t.board], running[t.board])
                    return t, fh
                cond.wait(timeout=poll)

    total = [0]

    def worker():
        while True:
            task, site_fh = take()
            if task is None:
                return
            browser_fh = browsers.acquire(poll=poll)
            with cond:
                total[0] += 1
                report.peak_total = max(report.peak_total, total[0])
            result, error = None, None
            try:
                result = run_task(task)
            except BaseException as e:
                error = e
            finally:
                Slots.release(browser_fh)
                with cond:
                    total[0] -= 1
            with cond:
                if isinstance(error, Blocked):
                    report.blocked[task.board] += 1
                    in_a_row[task.board] += 1
                    wait = backoff * 2 ** (in_a_row[task.board] - 1)
                    if in_a_row[task.board] >= block_limit:
                        tripped.add(task.board)
                        log(f"[pool] {task.board}: {in_a_row[task.board]} blocked tasks in a row; "
                            f"skipping it for the rest of this run")
                    else:
                        not_before[task.board] = time.monotonic() + wait
                        log(f"[pool] {task.board} blocked ({error.status}); backing off {wait:.0f}s")
                else:
                    in_a_row[task.board] = 0
                report.done.append(task)
            on_result(task, result, error)
            sleep(jitter(pause))
            with cond:
                running[task.board] -= 1
                Slots.release(site_fh)
                cond.notify_all()

    n = max(1, min(max_browsers, per_site * max(1, len(boards))))
    threads = [threading.Thread(target=worker, name=f"scrape-{i}", daemon=True) for i in range(n)]
    for th in threads:
        th.start()
    for th in threads:
        th.join()
    return report
