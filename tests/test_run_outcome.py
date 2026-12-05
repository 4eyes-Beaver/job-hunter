"""A run that failed, or has no checks, never reads as passed. The run's own failure comes first."""
from __future__ import annotations

import sys
import types
from types import SimpleNamespace

try:
    import typesafe_sdk  # noqa: F401
except ImportError:
    stub = types.ModuleType("typesafe_sdk")
    stub.Choice = stub.Noul = stub.Score = lambda *a, **k: (a, k)
    sys.modules["typesafe_sdk"] = stub

import pytest
from fastapi.testclient import TestClient

import api
import jev_key
import orchestrator
import run_health as rh

FAILED = "20261024_155641_ac45"
DONE_UNCHECKED = "20261024_160000_bbbb"
SCORER_ERROR = "scorer cannot start: the JEV key is not set"


def test_rollup_puts_the_run_state_first():
    assert rh.rollup(["ok", "ok"], "failed") == "fail"
    assert rh.rollup([], "failed") == "fail"
    assert rh.rollup([], "done") is None
    assert rh.rollup(["ok", "warn"], "done") == "warn"
    assert rh.rollup(["ok"], "done") == "ok"


def test_evaluate_writes_the_outcome_of_a_failed_run(tmp_path):
    db = tmp_path / "jobs.sqlite"
    run = SimpleNamespace(run_id=FAILED, state="failed", error=SCORER_ERROR,
                          detail={"failed_step": "scoring", "streams": {}, "packs": []})
    assert rh.evaluate(run, db, canary_on=False) == "fail"
    [row] = [c for c in rh.read_checks(rh.connect(db), FAILED) if c["check"] == "run_outcome"]
    assert row["severity"] == "fail" and "failed at the scoring step" in row["detail"] and SCORER_ERROR in row["detail"]


@pytest.fixture
def client(tmp_path, monkeypatch):
    """A failed run checked before run_outcome existed: every stored check is ok, as in the demo database."""
    path = tmp_path / "jobs.sqlite"
    monkeypatch.setenv("JOB_DB_PATH", str(path))
    monkeypatch.setattr(api, "resolve_db_path", lambda *a: path)
    monkeypatch.setattr(jev_key, "load", lambda *a: False)
    store = orchestrator.RunStore(path)
    for run_id, state, started in ((FAILED, "failed", "2026-10-24T15:56:41+00:00"),
                                   (DONE_UNCHECKED, "done", "2026-10-24T16:00:00+00:00")):
        run = orchestrator.Run(run_id=run_id, options={"categories": []}, state=state, started_at=started,
                               finished_at=started, error=SCORER_ERROR if state == "failed" else "",
                               detail={"failed_step": "scoring"} if state == "failed" else {})
        store.save(run)
    store.close()
    conn = rh.connect(path)
    rh.save(conn, FAILED, [rh.Check("input_boards", "ok", "0 board searches gave cards.", 0),
                                 rh.Check("trace_scored", "ok", "0 of 0 packed rows were scored.", 0)], [], set())
    conn.close()
    return TestClient(api.app)


def test_an_old_failed_run_with_only_ok_checks_reads_as_failed(client):
    run = client.get(f"/api/runs/{FAILED}").json()
    assert (run["state"], run["health"], run["checks_fail"]) == ("failed", "fail", 1)
    h = client.get(f"/api/runs/{FAILED}/checks").json()
    assert h["health"] == "fail"
    assert h["checks"][0]["check"] == "run_outcome" and h["checks"][0]["severity"] == "fail"
    listed = {r["run_id"]: r["health"] for r in client.get("/api/runs").json()}
    assert listed == {FAILED: "fail", DONE_UNCHECKED: None}


def test_a_finished_run_without_checks_is_not_checked(client):
    assert client.get(f"/api/runs/{DONE_UNCHECKED}").json()["health"] is None
    h = client.get("/api/health/checks").json()
    assert (h["run_id"], h["health"], h["checks"]) == (DONE_UNCHECKED, None, [])
