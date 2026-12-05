"""Ads saved with no description are fetched again: selection, the attempt cap, success, failure, per-board fetch, scoring, health.

No test touches the network: the board fetchers, requests.get and the Playwright page are fakes.
"""
from __future__ import annotations

import sys
import types
from pathlib import Path

import pytest
import requests

import jd_refetch
import job_scraper
import run_health as rh
from jd_refetch import Fetched
from job_db import MAX_JD_ATTEMPTS, MIN_JD_CHARS, JobDB

LONG = "Map current processes, run workshops and write procedures for the operations team. " * 5
NOW = "2026-10-27T10:00:00+00:00"


def _job(source: str, ref: str, desc: str | None, title: str = "Process Analyst") -> dict:
    link = {"LinkedIn": f"https://au.linkedin.com/jobs/view/process-analyst-at-bank-{ref}?position=1&pageNum=0",
            "Seek": f"https://www.seek.com.au/job/{ref}",
            "Indeed": f"https://au.indeed.com/viewjob?jk={ref}"}[source]
    return {"source": source, "link": link, "title": f"{title} {ref}", "company": f"Bank {ref}", "location": "Sydney",
            "description": desc if desc is not None else ""}


@pytest.fixture
def db(tmp_path: Path):
    with JobDB(tmp_path / "jobs.sqlite") as d:
        yield d


def _add(db: JobDB, source: str, ref: str, desc: str | None) -> tuple[str, str]:
    db.register(_job(source, ref, desc))
    [row] = db.find_by_ref_id(ref)
    if desc is None:
        db.conn.execute("UPDATE jobs SET description = NULL WHERE ref_id = ?", (ref,))
        db.conn.commit()
    return row["base_url"], row["ref_id"]


def _refs(rows: list[dict]) -> list[str]:
    return sorted(r["ref_id"] for r in rows)



def test_selection_takes_null_empty_blank_and_short_descriptions_only(db):
    _add(db, "LinkedIn", "4000001", None)
    _add(db, "LinkedIn", "4000002", "")
    _add(db, "Seek", "4000003", "   \n ")
    _add(db, "Seek", "4000004", "x" * (MIN_JD_CHARS - 1))
    _add(db, "Seek", "4000005", "x" * MIN_JD_CHARS)
    _add(db, "LinkedIn", "4000006", LONG)
    assert _refs(db.jd_missing_rows(now=NOW)) == ["4000001", "4000002", "4000003", "4000004"]
    assert _refs(db.jd_missing_rows(source="seek", now=NOW)) == ["4000003", "4000004"]
    assert db.jd_summary()["missing"] == 4
    assert db.jd_summary()["by_source"] == {"LinkedIn": 2, "Seek": 2}


def test_selection_skips_rows_that_are_ok_gave_up_capped_or_backing_off(db):
    ok, gone, capped, waiting, _fresh = (_add(db, "LinkedIn", r, "") for r in ("4000011", "4000012", "4000013", "4000014", "4000015"))
    db.jd_record_success(*ok, "short but real")
    db.jd_record_failure(*gone, "http_404", give_up=True)
    for _ in range(MAX_JD_ATTEMPTS):
        db.jd_record_failure(*capped, "timeout")
    db.jd_record_failure(*waiting, "http_429")
    got = _refs(db.jd_missing_rows(respect_backoff=False))
    assert got == ["4000014", "4000015"]
    assert _refs(db.jd_missing_rows(now=db.conn.execute("SELECT last_attempt_at FROM jd_fetch WHERE ref_id='4000014'").fetchone()[0])) == ["4000015"]
    assert _refs(db.jd_missing_rows(now="2099-01-01T00:00:00+00:00")) == ["4000014", "4000015"]
    assert _refs(db.jd_missing_rows(include_gave_up=True, respect_backoff=False)) == ["4000012", "4000013", "4000014", "4000015"]


def test_fewest_attempts_come_first_and_the_backoff_doubles(db):
    a, b = _add(db, "Seek", "4000021", ""), _add(db, "Seek", "4000022", "")
    db.jd_record_failure(*a, "timeout")
    db.jd_record_failure(*a, "timeout")
    assert [r["ref_id"] for r in db.jd_missing_rows(respect_backoff=False)] == ["4000022", "4000021"]
    last = db.conn.execute("SELECT last_attempt_at FROM jd_fetch WHERE ref_id='4000021'").fetchone()[0]
    assert db.jd_missing_rows(now="2099-01-01T00:00:00+00:00")
    from datetime import datetime, timedelta
    t0 = datetime.fromisoformat(last)
    due = lambda minutes: [r["ref_id"] for r in db.jd_missing_rows(now=(t0 + timedelta(minutes=minutes)).isoformat())]  # noqa: E731
    assert "4000021" not in due(59) and "4000021" in due(61)



def test_the_fifth_failed_attempt_gives_up_and_a_reset_brings_it_back(db):
    key = _add(db, "LinkedIn", "4000031", "")
    states = [db.jd_record_failure(*key, "http_429") for _ in range(MAX_JD_ATTEMPTS)]
    assert states == ["pending"] * (MAX_JD_ATTEMPTS - 1) + ["gave_up"]
    assert db.jd_missing_rows(respect_backoff=False) == []
    s = db.jd_summary()
    assert (s["missing"], s["pending"], s["gave_up"], s["by_error"]) == (1, 0, 1, {"http_429": 1})
    assert db.jd_reset_gave_up() == 1
    assert _refs(db.jd_missing_rows(respect_backoff=False)) == ["4000031"]


def test_an_ad_the_board_says_is_gone_gives_up_at_once(db):
    key = _add(db, "LinkedIn", "4000032", "")
    assert db.jd_record_failure(*key, "http_404", give_up=True) == "gave_up"
    assert db.jd_missing_rows(respect_backoff=False) == []



def test_success_stores_the_text_and_the_ad_is_not_selected_again(db):
    key = _add(db, "LinkedIn", "4000041", "")
    db.jd_record_failure(*key, "http_429")
    assert db.jd_record_success(*key, LONG) == "updated"
    row = db.get(*key)
    assert row["description"] == LONG.strip()
    assert db.conn.execute("SELECT attempts, state, last_error FROM jd_fetch WHERE ref_id='4000041'").fetchone()[:] == (2, "ok", None)
    assert db.jd_missing_rows(respect_backoff=False) == []
    assert db.jd_summary()["missing"] == 0


def test_a_shorter_text_never_replaces_a_longer_stored_one(db):
    key = _add(db, "Seek", "4000042", "y" * 150)
    assert db.jd_record_success(*key, "z" * 100) == "kept"
    assert db.get(*key)["description"] == "y" * 150
    assert db.jd_record_success(*key, "") == "kept"


def test_failure_records_the_error_the_time_and_counts_the_attempt(db):
    key = _add(db, "LinkedIn", "4000043", "")
    assert db.jd_record_failure(*key, "http_429") == "pending"
    err, at, n, state = db.conn.execute("SELECT last_error, last_attempt_at, attempts, state FROM jd_fetch WHERE ref_id='4000043'").fetchone()
    assert (err, n, state) == ("http_429", 1, "pending") and at
    db.jd_record_failure(*key, "timeout")
    assert db.conn.execute("SELECT last_error, attempts FROM jd_fetch WHERE ref_id='4000043'").fetchone()[:] == ("timeout", 2)



def _run(db, fetchers, **kw):
    logs: list[str] = []
    out = jd_refetch.refetch_missing(db, fetchers, now="2099-01-01T00:00:00+00:00", sleep=lambda s: None, pause=0,
                                     log=logs.append, **kw)
    return out, logs


def test_a_run_stores_what_it_gets_records_what_fails_and_summarises_why(db):
    good, bad, boom, indeed = (_add(db, s, r, "") for s, r in
                               (("LinkedIn", "4000051"), ("LinkedIn", "4000052"), ("Seek", "4000053"), ("Indeed", "4000054")))
    calls: list[str] = []

    def linkedin(row):
        calls.append(row["ref_id"])
        return Fetched(text=LONG) if row["ref_id"] == "4000051" else Fetched(error="http_500")

    def seek(row):
        raise RuntimeError("browser crashed")

    out, logs = _run(db, {"linkedin": linkedin, "seek": seek})
    assert (out["candidates"], out["tried"], out["succeeded"], out["failed"], out["unsupported"]) == (4, 3, 1, 2, 1)
    assert out["errors"] == {"http_500": 1, "RuntimeError: browser crashed": 1, "no_fetcher:indeed": 1}
    assert db.get(*good)["description"] == LONG.strip()
    assert db.conn.execute("SELECT last_error, state FROM jd_fetch WHERE ref_id='4000052'").fetchone()[:] == ("http_500", "pending")
    assert db.conn.execute("SELECT state FROM jd_fetch WHERE ref_id='4000054'").fetchone()[0] == "gave_up"
    assert out["still_missing"] == 3 and out["gave_up"] == 1
    summary = logs[-1]
    assert "tried 3" in summary and "got the text for 1" in summary and "http_500 x1" in summary and "Still missing: 3" in summary


def test_a_run_asks_each_ad_once_and_a_second_run_stops_at_the_cap(db):
    key = _add(db, "LinkedIn", "4000061", "")
    asked: list[str] = []
    fetchers = {"linkedin": lambda row: (asked.append(row["ref_id"]), Fetched(error="timeout"))[1]}
    for _ in range(MAX_JD_ATTEMPTS + 2):
        _run(db, fetchers)
    assert asked == ["4000061"] * MAX_JD_ATTEMPTS
    assert db.conn.execute("SELECT attempts, state FROM jd_fetch").fetchone()[:] == (MAX_JD_ATTEMPTS, "gave_up")
    out, _ = _run(db, fetchers, retry_gave_up=True)
    assert out["tried"] == 1 and asked.count("4000061") == MAX_JD_ATTEMPTS + 1


def test_a_board_that_blocks_three_times_is_left_for_the_next_session(db):
    for i in range(6):
        _add(db, "LinkedIn", f"40000{70 + i}", "")
    asked: list[str] = []
    out, logs = _run(db, {"linkedin": lambda row: (asked.append(row["ref_id"]), Fetched(error="http_429", blocked=True))[1]})
    assert len(asked) == jd_refetch.JD_BLOCK_LIMIT
    assert out["skipped_blocked"] == 3 and out["tried"] == 3
    assert any("leaving it for the next session" in line for line in logs)
    assert db.jd_summary()["pending"] == 6


def test_a_gone_ad_gives_up_on_the_first_try(db):
    key = _add(db, "LinkedIn", "4000081", "")
    out, _ = _run(db, {"linkedin": lambda row: Fetched(error="http_404", gone=True)})
    assert out["gave_up"] == 1 and db.conn.execute("SELECT state FROM jd_fetch").fetchone()[0] == "gave_up"


def test_run_does_not_open_a_browser_or_load_a_board_when_nothing_is_missing(tmp_path, monkeypatch):
    path = tmp_path / "jobs.sqlite"
    with JobDB(path) as d:
        _add(d, "Seek", "4000091", LONG)
    monkeypatch.setattr(jd_refetch, "default_fetchers", lambda **kw: pytest.fail("fetchers must not load"))
    assert jd_refetch.run(path, log=lambda s: None)["candidates"] == 0



class _Resp:
    def __init__(self, code, text="", headers=None):
        self.status_code, self.text, self.headers = code, text, headers or {}


AD_HTML = '<div class="show-more-less-html__markup"><p>Run workshops.</p><p>Write procedures.</p></div>'


def _get(*answers):
    seq = list(answers)
    calls = []

    def get(url, headers=None, timeout=None):
        calls.append(url)
        a = seq.pop(0)
        if isinstance(a, Exception):
            raise a
        return a
    get.calls = calls
    return get


def test_linkedin_waits_and_asks_again_after_a_429_then_returns_the_ad():
    waits: list[float] = []
    got = job_scraper.linkedin_fetch("123", get=_get(_Resp(429), _Resp(200, AD_HTML)), sleep=waits.append, backoff=4)
    assert got.text == "Run workshops.\nWrite procedures." and got.error is None
    assert waits == [4]


def test_linkedin_honours_retry_after_and_reports_a_persistent_429_as_blocked():
    waits: list[float] = []
    get = _get(_Resp(429, headers={"Retry-After": "20"}), _Resp(429), _Resp(429))
    got = job_scraper.linkedin_fetch("123", get=get, sleep=waits.append, backoff=4)
    assert (got.text, got.error, got.blocked, got.gone) == ("", "http_429", True, False)
    assert waits == [20, 8] and len(get.calls) == 3


def test_linkedin_404_is_gone_and_other_failures_say_why():
    assert job_scraper.linkedin_fetch("1", get=_get(_Resp(404)), sleep=lambda s: None).gone
    assert job_scraper.linkedin_fetch("1", get=_get(_Resp(200, "<html></html>")), sleep=lambda s: None).error == "no_description_div"
    assert job_scraper.linkedin_fetch("1", get=_get(*[requests.Timeout()] * 3), sleep=lambda s: None).error == "timeout"
    assert job_scraper.linkedin_fetch("1", get=_get(*[requests.ConnectionError()] * 3), sleep=lambda s: None).error == "network:ConnectionError"
    assert job_scraper.linkedin_fetch("1", get=_get(_Resp(400)), sleep=lambda s: None).error == "http_400"


def test_the_old_description_helper_still_returns_text_or_empty(monkeypatch):
    monkeypatch.setattr(job_scraper, "linkedin_fetch", lambda job_id: Fetched(error="http_429", blocked=True))
    assert job_scraper.linkedin_description("1") == ""



class _Loc:
    def __init__(self, text, count=1, late=True):
        self.text, self._count, self.late = text, count, late
        self.first = self

    def count(self):
        return self._count

    def wait_for(self, timeout=None):
        if not self.late:
            raise TimeoutError("Timeout 6000ms exceeded")

    def inner_text(self):
        return self.text


class _Page:
    def __init__(self, status=200, loc=None, error=None):
        self.status, self.loc, self.error = status, loc, error

    def goto(self, url, **kw):
        if self.error:
            raise self.error
        return types.SimpleNamespace(status=self.status)

    def locator(self, css):
        assert css == 'div[data-automation="jobAdDetails"]'
        return self.loc


@pytest.fixture(autouse=True)
def _no_sleep(monkeypatch):
    monkeypatch.setattr(job_scraper.time, "sleep", lambda s: None)


def test_seek_returns_the_ad_text_and_names_each_failure():
    assert job_scraper.seek_fetch(_Page(loc=_Loc(f"  {LONG} ")), "u").text == LONG.strip()
    assert job_scraper.seek_fetch(_Page(status=429), "u") == Fetched(error="http_429", blocked=True)
    assert job_scraper.seek_fetch(_Page(status=410), "u").gone
    assert job_scraper.seek_fetch(_Page(loc=_Loc("", count=0, late=False)), "u").error == "no_description_div"
    assert job_scraper.seek_fetch(_Page(loc=_Loc("  ")), "u").error == "empty_description_div"
    assert job_scraper.seek_fetch(_Page(error=type("TimeoutError", (Exception,), {})("goto")), "u").error == "timeout"



def test_a_new_ad_saved_with_no_description_starts_its_retry_record(db):
    seen: set = set()
    job_scraper._commit_new(db, _job("LinkedIn", "4000101", ""), seen, jd_error="http_429")
    job_scraper._commit_new(db, _job("LinkedIn", "4000102", LONG), seen)
    [row] = db.jd_missing_rows(respect_backoff=False)
    assert (row["ref_id"], row["jd_attempts"], row["jd_last_error"]) == ("4000101", 1, "http_429")
    assert db.conn.execute("SELECT COUNT(*) FROM jd_fetch").fetchone()[0] == 1



def test_refetch_flag_runs_only_the_refetch(monkeypatch, tmp_path):
    seen_args = {}
    monkeypatch.setattr(jd_refetch, "run", lambda path, **kw: seen_args.update(path=str(path), **kw) or {})
    monkeypatch.setattr(job_scraper, "run_all", lambda **kw: pytest.fail("a search must not start"))
    monkeypatch.setattr(sys, "argv", ["job_scraper.py", "--refetch-missing-jd", "--retry-gave-up", "--refetch-limit", "7",
                                      "--headless", "--db", str(tmp_path / "x.sqlite")])
    job_scraper.main()
    assert seen_args == {"path": str(tmp_path / "x.sqlite"), "headless": True, "limit": 7, "retry_gave_up": True}



def test_the_pack_holds_back_ads_with_no_description_until_they_give_up(db, tmp_path, monkeypatch):
    import orchestrator
    monkeypatch.setattr(orchestrator, "_waiting_packs", lambda: [])
    ok = _add(db, "Seek", "4000111", LONG)
    pending = _add(db, "LinkedIn", "4000112", "")
    gave_up = _add(db, "LinkedIn", "4000113", "")
    db.jd_record_failure(*gave_up, "http_404", give_up=True)
    held: list[dict] = []
    rows, total, skipped = orchestrator.pack_candidates(db.path, ["New"], held_back=held)
    assert _refs(rows) == ["4000111", "4000113"]
    assert [r["ref_id"] for r in held] == ["4000112"] and (total, skipped) == (2, 0)


def test_the_scorer_marks_an_ad_with_no_description_unknown():
    import jev_scorer
    assert not jev_scorer.has_description({"description": "x" * (MIN_JD_CHARS - 1)})
    assert MIN_JD_CHARS == jev_scorer.MIN_DESCRIPTION_CHARS
    assert jev_scorer.requests({"description": ""}) == {}


def test_health_warns_with_the_count_and_a_database_without_the_table_still_reads(db, tmp_path):
    assert rh.jd_missing(db.conn).severity == "ok"
    _add(db, "LinkedIn", "4000121", "")
    gone = _add(db, "LinkedIn", "4000122", "")
    db.jd_record_failure(*gone, "http_404", give_up=True)
    c = rh.jd_missing(db.conn)
    assert c.severity == "warn" and c.value == 2 and "pending 1, gave up 1" in (c.observed or "") and "--refetch-missing-jd" in c.detail
    db.conn.execute("DROP TABLE jd_fetch")
    assert db.jd_summary()["pending"] == 2


def test_the_integrity_endpoint_and_jd_missing_route_report_the_count(tmp_path, monkeypatch):
    pytest.importorskip("fastapi")
    try:
        import typesafe_sdk  # noqa: F401
    except ImportError:
        stub = types.ModuleType("typesafe_sdk")
        stub.Choice = stub.Noul = stub.Score = lambda *a, **k: (a, k)
        sys.modules["typesafe_sdk"] = stub
    from fastapi.testclient import TestClient

    import api
    path = tmp_path / "jobs.sqlite"
    monkeypatch.setattr(api, "resolve_db_path", lambda *a: path)
    with JobDB(path) as d:
        _add(d, "LinkedIn", "4000131", "")
        _add(d, "Seek", "4000132", LONG)
    c = TestClient(api.app)
    assert c.get("/api/jd-missing").json() == {"missing": 1, "pending": 1, "gave_up": 0, "by_source": {"LinkedIn": 1}, "by_error": {}}
    checks = {x["check"]: x for x in c.get("/api/integrity").json()["checks"]}
    assert checks["jd_missing"]["severity"] == "warn"



def test_run_all_step_refetches_logs_the_summary_and_never_fails_the_run(tmp_path, monkeypatch):
    import orchestrator
    path = tmp_path / "jobs.sqlite"
    monkeypatch.setattr(orchestrator, "LOG_DIR", tmp_path)
    monkeypatch.setenv("JOB_RUN_LOG_DIR", str(tmp_path / "run_logs"))
    with JobDB(path) as d:
        _add(d, "LinkedIn", "4000141", "")
        _add(d, "LinkedIn", "4000142", "")
    monkeypatch.setattr(jd_refetch, "default_fetchers", lambda **kw: (
        {"linkedin": lambda row: Fetched(text=LONG) if row["ref_id"] == "4000141" else Fetched(error="http_429", blocked=True)},
        lambda: None))
    monkeypatch.setattr(jd_refetch.time, "sleep", lambda s: None)
    monkeypatch.setenv("JD_FETCH_PAUSE_S", "0")
    run = orchestrator.Run(run_id="r1", options={"db": str(path)})
    summary = orchestrator.step_refetch_missing_jd(run)
    assert (summary["succeeded"], summary["failed"], summary["still_missing"]) == (1, 1, 1)
    assert run.detail["jd_refetch"]["succeeded"] == 1
    log = (tmp_path / "run_logs" / "run_r1.log").read_text()
    assert "got the text for 1" in log and "WARN" in log
    monkeypatch.setattr(jd_refetch, "run", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    assert orchestrator.step_refetch_missing_jd(run) is None
    assert "re-fetch of ads without a description failed: boom" in (tmp_path / "run_logs" / "run_r1.log").read_text()
