"""Two scraper processes can insert the same job. The second must not crash the board or change the row."""
from __future__ import annotations

import job_scraper
from job_db import JobDB

JOB = {"source": "seek", "link": "https://www.seek.com.au/job/81234567", "title": "Data Analyst",
       "company": "Bank A", "description": "SQL", "keyword": "x", "lane": "x"}


def _rows(db: JobDB):
    return [tuple(r) for r in db.conn.execute("SELECT title, company, description FROM jobs")]


def test_second_card_finding_the_job_already_stored_refetches_and_keeps_it(tmp_path, capsys):
    path = tmp_path / "jobs.sqlite"
    first, second = JobDB(str(path)), JobDB(str(path))
    second_seen: set = set()

    job_scraper._commit_new(first, dict(JOB), set())
    job_scraper._commit_new(second, dict(JOB, title="Senior Data Analyst", company="Bank A Group"), second_seen)

    assert "81234567" in second_seen
    assert "REFETCH kept ref_id=81234567" in capsys.readouterr().out
    assert _rows(first) == [("Data Analyst", "Bank A", "SQL")]


def test_insert_racing_past_the_exists_check_is_skipped(tmp_path, capsys, monkeypatch):
    path = tmp_path / "jobs.sqlite"
    first, second = JobDB(str(path)), JobDB(str(path))
    job_scraper._commit_new(first, dict(JOB), set())
    monkeypatch.setattr(second, "exists", lambda *_: False)
    second_seen: set = set()

    job_scraper._commit_new(second, dict(JOB, title="Senior Data Analyst"), second_seen)

    assert "81234567" in second_seen
    assert "SKIP inserted by a parallel card" in capsys.readouterr().out
    assert _rows(first) == [("Data Analyst", "Bank A", "SQL")]
