"""Bounded scrape concurrency: per-board and per-machine limits, block cut-off, one DB thread."""
from __future__ import annotations

import threading
import time
from collections import Counter
from pathlib import Path

import pytest

import scrape_pool as sp
from scrape_pool import Blocked, DBWriter, Slots, Task, run_tasks


def _tasks(boards, queries):
    return [Task(index=i, board=b, item={"query": f"q{q}"}) for i, (q, b) in
            enumerate((q, b) for q in range(queries) for b in boards)]


def _tracker(seconds=0.03, blocked=()):
    lock = threading.Lock()
    now: Counter = Counter()
    peak: Counter = Counter()
    ran: list = []

    def run(task):
        with lock:
            now[task.board] += 1
            now["*"] += 1
            peak[task.board] = max(peak[task.board], now[task.board])
            peak["*"] = max(peak["*"], now["*"])
            ran.append((task.board, task.item["query"]))
        try:
            time.sleep(seconds)
            if task.board in blocked:
                raise Blocked(task.board, 403)
            return [task.index]
        finally:
            with lock:
                now[task.board] -= 1
                now["*"] -= 1
    return run, peak, ran


def test_boards_run_side_by_side_within_the_per_board_and_browser_limits(tmp_path: Path):
    boards = ["linkedin", "seek", "efinancialcareers", "indeed", "glassdoor"]
    run, peak, ran = _tracker()
    got = []
    report = run_tasks(_tasks(boards, 6), run, slot_dir=tmp_path, per_site=2, max_browsers=4, pause=0,
                       on_result=lambda t, r, e: got.extend(r or []))
    assert sorted(got) == list(range(30)) and len(ran) == 30, "every (query, board) runs exactly once"
    assert max(peak[b] for b in boards) <= 2
    assert peak["*"] == 4, "four browsers at once, never more"
    assert report.peak_total <= 4


def test_one_slow_board_does_not_hold_up_the_others(tmp_path: Path):
    seconds = {"linkedin": 0.2, "seek": 0.02}
    done_at: dict = {}
    t0 = time.monotonic()

    def run(task):
        time.sleep(seconds[task.board])
        done_at.setdefault(task.board, []).append(time.monotonic() - t0)
        return []
    run_tasks(_tasks(["linkedin", "seek"], 4), run, slot_dir=tmp_path, per_site=2, max_browsers=4, pause=0)
    assert max(done_at["seek"]) < 0.2, "seek finished its 4 queries while linkedin was still on its first two"
    assert max(done_at["linkedin"]) == pytest.approx(0.4, abs=0.15), "two linkedin slots: 4 x 0.2s in ~0.4s"


def test_a_board_that_keeps_refusing_is_backed_off_then_dropped_for_the_run(tmp_path: Path):
    run, _, ran = _tracker(seconds=0.001, blocked={"glassdoor"})
    logs: list[str] = []
    report = run_tasks(_tasks(["seek", "glassdoor"], 10), run, slot_dir=tmp_path, per_site=1, max_browsers=2,
                       pause=0, block_limit=3, backoff=0.01, log=logs.append)
    assert sum(1 for b, _ in ran if b == "glassdoor") == 3, "three refusals in a row, then no more requests"
    assert sum(1 for b, _ in ran if b == "seek") == 10
    assert len(report.dropped) == 7 and report.blocked["glassdoor"] == 3
    assert any("backing off" in line for line in logs) and any("skipping it for the rest" in line for line in logs)


def test_a_board_slot_rests_between_tasks(tmp_path: Path):
    rests: list[float] = []
    run, _, _ = _tracker(seconds=0)
    run_tasks(_tasks(["seek"], 3), run, slot_dir=tmp_path, per_site=1, max_browsers=1, pause=16.0,
              jitter=lambda s: s, sleep=rests.append)
    assert rests == [16.0, 16.0, 16.0], "the polite pause between queries on the same board is kept"


def test_slots_are_shared_by_separate_holders_like_card_processes(tmp_path: Path):
    a, b = Slots(tmp_path, "browser", 2), Slots(tmp_path, "browser", 2)
    one, two = a.try_acquire(), b.try_acquire()
    assert one and two and b.try_acquire() is None, "two slots in total, whoever holds them"
    Slots.release(one)
    three = b.try_acquire()
    assert three is not None
    Slots.release(two)
    Slots.release(three)


def test_every_database_call_runs_on_one_thread_and_errors_come_back(tmp_path: Path):
    class FakeDB:
        def __init__(self):
            self.threads, self.rows = set(), []

        def register(self, n):
            self.threads.add(threading.get_ident())
            if n < 0:
                raise ValueError("bad row")
            self.rows.append(n)

        def close(self):
            pass

    fake = FakeDB()
    db = DBWriter(lambda: fake)
    workers = [threading.Thread(target=lambda i=i: db.register(i)) for i in range(16)]
    for w in workers:
        w.start()
    for w in workers:
        w.join()
    with pytest.raises(ValueError):
        db.register(-1)
    db.close()
    assert sorted(fake.rows) == list(range(16)) and len(fake.threads) == 1


def test_run_all_scrapes_every_board_through_the_pool_into_one_database(tmp_path: Path, monkeypatch):
    import job_scraper as js
    from job_db import JobDB

    monkeypatch.setattr(js, "LOG_DIR", tmp_path / "logs")
    monkeypatch.setattr(js, "JSON_PATH", str(tmp_path / "snap" / "jobs_new.json"))
    monkeypatch.setattr(js, "PAUSE_BETWEEN_QUERIES_S", 0)
    monkeypatch.setattr(js, "COMMITS", Counter())
    monkeypatch.setattr(js, "COMMITS_BY_QUERY", {})

    class FakePW:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(js, "sync_playwright", FakePW)
    FakePW.chromium = type("C", (), {"launch": staticmethod(lambda **k: type("B", (), {
        "new_context": lambda self, **k: type("X", (), {"new_page": lambda self: None})(),
        "close": lambda self: None})())})

    def fake_runners(page, db, seen, limit, loc, search_mode):
        def board(name):
            def run(item):
                if name == "glassdoor":
                    raise Blocked("glassdoor", 403)
                out = []
                for n in range(3):
                    ref = abs(hash((name, item["query"], n))) % 10**8
                    job = {"source": name, "link": f"https://www.{name}.com/job/{ref}?x=1", "title": f"{name} {ref}",
                           "company": f"Co {ref}", "description": f"duties {ref} " * 40, "keyword": item["query"],
                           "lane": item["lane"]}
                    if js._skip_known(db, name, job["link"], job["title"], seen[name]):
                        continue
                    js._commit_new(db, job, seen[name])
                    out.append(job)
                return out
            return run
        return {b: board(b) for b in js.BOARDS}

    monkeypatch.setattr(js, "_runners", fake_runners)
    monkeypatch.setenv("SCRAPE_BLOCK_BACKOFF_S", "0")
    db_path = tmp_path / "jobs.sqlite"
    js.run_all(week="AI Enablement", boards=["seek", "indeed", "glassdoor"], max_queries=4, db_path=db_path)
    with JobDB(db_path) as db:
        n = db.conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]
    assert n == js.COMMITS["inserted"] == 2 * 4 * 3, "seek and indeed: 4 queries x 3 jobs each"
