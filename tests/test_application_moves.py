"""Application moves (Applied, Interview, Rejected) through POST /api/status/bulk, read back from GET /api/job.

The lock rules, as the Register page's Application group relies on them:
- Apply, Watch, New, Skip -> Applied: unlocked statuses, they move.
- Passed -> Applied: a forward move. Passed is protected, but "I passed on triage, then applied anyway"
  is the user's flow, so it moves without Unlock.
- Pending Review -> Applied: kept. Pending Review is locked for people; only Unlock moves it.
- Applied -> Interview / Rejected: forward moves.
- Rejected -> anything: kept without Unlock.
applied_at is stamped by the move to Applied and describes the current application: Undo out of
Applied clears it, so a later Applied stamps a fresh date and No Reply counts from it.
"""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import api
from job_db import JobDB

JOB = {"source": "seek", "link": "https://www.seek.com.au/job/81234567", "title": "Process Analyst",
       "company": "Co", "description": "duties " * 60}


@pytest.fixture
def env(tmp_path: Path, monkeypatch):
    path = tmp_path / "jobs.sqlite"
    with JobDB(path) as db:
        db.ingest(JOB)
        row = db.query_jobs()[0]
    monkeypatch.setenv("JOB_DB_PATH", str(path))
    monkeypatch.setattr(api, "resolve_db_path", lambda *a: path)
    return TestClient(api.app), {"base_url": row["base_url"], "ref_id": row["ref_id"]}, path


def _move(client, key, status, unlock="none", expected=None):
    item = {**key, **({"expected_status": expected} if expected else {})}
    res = client.post("/api/status/bulk", json={"items": [item], "status": status, "unlock": unlock})
    assert res.status_code == 200, res.text
    return res.json()


def _job(client, key) -> dict:
    return client.get("/api/job", params=key).json()


def _start(path: Path, key, status: str) -> None:
    with JobDB(path) as db:
        db.set_status(key["base_url"], key["ref_id"], status, force=True)


@pytest.mark.parametrize("start", ["Apply", "Watch", "New", "Skip", "Passed"])
def test_moves_to_applied_without_unlock(env, start):
    client, key, path = env
    _start(path, key, start)
    out = _move(client, key, "Applied")
    assert [u["from_status"] for u in out["updated"]] == [start], out
    job = _job(client, key)
    assert job["status"] == "Applied"
    assert job["applied_at"], "the move to Applied stamps applied_at"


def test_pending_review_to_applied_is_your_one_step_triage(env):
    """USER_FORWARD: you apply straight from Pending Review, no Unlock."""
    client, key, path = env
    _start(path, key, "Pending Review")
    out = _move(client, key, "Applied")
    assert [u["from_status"] for u in out["updated"]] == ["Pending Review"], out
    assert _job(client, key)["status"] == "Applied" and _job(client, key)["applied_at"]


@pytest.mark.parametrize("to", ["Interview", "Rejected"])
def test_applied_forward_moves_pass(env, to):
    client, key, path = env
    _start(path, key, "Apply")
    _move(client, key, "Applied")
    applied_at = _job(client, key)["applied_at"]
    out = _move(client, key, to)
    assert len(out["updated"]) == 1, out
    job = _job(client, key)
    assert job["status"] == to and job["applied_at"] == applied_at


def test_rejected_is_kept_without_unlock(env):
    client, key, path = env
    _start(path, key, "Rejected")
    assert _move(client, key, "Interview")["kept_locked"]
    assert _job(client, key)["status"] == "Rejected"


def test_meta_lists_passed_to_applied_as_forward(env):
    client, _, _ = env
    fwd = client.get("/api/meta").json()["allowed_forward"]
    assert fwd["Passed"] == ["Applied"]
    assert fwd["Applied"] == ["Interview", "Rejected"]


def test_undo_out_of_applied_restores_and_clears_the_stamp(env):
    client, key, path = env
    _start(path, key, "Apply")
    _move(client, key, "Applied")
    out = _move(client, key, "Apply", expected="Applied")
    assert len(out["updated"]) == 1, out
    job = _job(client, key)
    assert job["status"] == "Apply"
    assert job["applied_at"] is None, "an undone application is not an application"


def test_reapplying_after_undo_stamps_a_fresh_date(env):
    client, key, path = env
    _start(path, key, "Apply")
    _move(client, key, "Applied")
    with JobDB(path) as db:
        row = db.get(key["base_url"], key["ref_id"])
        meta = {**row["metadata"], "applied_at": "2026-01-01T00:00:00+00:00"}
        db.conn.execute("UPDATE jobs SET metadata_json = json(?) WHERE ref_id = ?", (api.json.dumps(meta), key["ref_id"]))
        db.conn.commit()
    _move(client, key, "Apply", expected="Applied")
    _move(client, key, "Applied")
    assert not _job(client, key)["applied_at"].startswith("2026-01-01")
    with JobDB(path) as db:
        assert db.promote_no_reply() == [], "No Reply counts from the fresh stamp, not the undone one"


def test_undo_interview_back_to_applied_keeps_applied_at(env):
    client, key, path = env
    _start(path, key, "Apply")
    _move(client, key, "Applied")
    applied_at = _job(client, key)["applied_at"]
    _move(client, key, "Interview")
    out = _move(client, key, "Applied", expected="Interview")
    assert len(out["updated"]) == 1
    job = _job(client, key)
    assert job["status"] == "Applied" and job["applied_at"] == applied_at
