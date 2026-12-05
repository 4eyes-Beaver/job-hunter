"""The run picker: GET /api/runs?q= finds any run, not only the newest page (run_search.py)."""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import api
import orchestrator
import run_search

SCRAPE = {"categories": ["Bank-only"], "limit": 40}
SCORE_ONLY = {"categories": [], "limit": 40}


def test_run_type_comes_from_the_cards():
    assert run_search.run_type(SCRAPE) == "scrape + score"
    assert run_search.run_type(SCORE_ONLY) == "score only"
    assert run_search.run_type({}) == "score only"


@pytest.mark.parametrize("query", ["d3m0", "DONE", "scrape score", "2026-10-26", "26/10/2026", "26/10", "26 oct", "mon", "03:11"])
def test_every_word_must_match_the_id_state_type_or_start_time(query):
    assert run_search.matches(query, "20261026_031100_d3m0", "done", SCRAPE, "2026-10-26T03:11:00+00:00")


def test_a_word_that_is_in_no_field_does_not_match():
    assert not run_search.matches("failed", "20261026_031100_d3m0", "done", SCRAPE, "2026-10-26T03:11:00+00:00")
    assert not run_search.matches("d3m0 only", "20261026_031100_d3m0", "done", SCRAPE, "2026-10-26T03:11:00+00:00")
    assert run_search.matches("   ", "x", "done", SCRAPE, "bad date"), "an empty query matches every run"


@pytest.mark.skipif(run_search.SYDNEY is None, reason="no tz database")
def test_sydney_time_matches_too():
    assert run_search.matches("26/10 00:30", "r", "done", SCRAPE, "2026-10-25T13:30:00+00:00")
    assert run_search.matches("25/10 13:30", "r", "done", SCRAPE, "2026-10-25T13:30:00+00:00"), "UTC still matches"


@pytest.fixture
def client(tmp_path: Path, monkeypatch):
    db = tmp_path / "jobs.sqlite"
    store = orchestrator.RunStore(db)
    for i in range(30):
        opts = SCORE_ONLY if i % 5 == 0 else SCRAPE
        store.save(orchestrator.Run(run_id=f"202610{i + 1:02d}_031100_r{i:02d}", options=opts,
                                    state="failed" if i == 3 else "done", pid=0,
                                    started_at=f"2026-10-{i + 1:02d}T03:11:00+00:00",
                                    updated_at=f"2026-10-{i + 1:02d}T04:00:00+00:00",
                                    finished_at=f"2026-10-{i + 1:02d}T04:00:00+00:00"))
    store.close()
    monkeypatch.setattr(api, "resolve_db_path", lambda *a: db)
    return TestClient(api.app)


def test_the_list_is_newest_first_with_limit_and_offset(client):
    ids = [r["run_id"] for r in client.get("/api/runs?limit=10").json()]
    assert len(ids) == 10 and ids[0].endswith("_r29") and ids[-1].endswith("_r20")
    page2 = [r["run_id"] for r in client.get("/api/runs?limit=10&offset=10").json()]
    assert page2[0].endswith("_r19") and not set(ids) & set(page2)


def test_q_searches_runs_past_the_newest_page(client):
    found = client.get("/api/runs", params={"q": "failed", "limit": 10}).json()
    assert [r["run_id"] for r in found] == ["20261004_031100_r03"], "the only failed run is the 27th newest"
    only = client.get("/api/runs", params={"q": "score only", "limit": 50}).json()
    assert len(only) == 6 and all(not r["options"]["categories"] for r in only)
    assert [r["run_id"] for r in client.get("/api/runs", params={"q": "2026-10-02"}).json()] == ["20261002_031100_r01"]
    assert client.get("/api/runs", params={"q": "nothing-like-this"}).json() == []
