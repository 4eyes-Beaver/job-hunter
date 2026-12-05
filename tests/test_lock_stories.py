"""The two LockNeedsUnlock stories from docs/statechart/system, replayed through the real entry points.

Story 1: you decide a packed row while the run scores it; the score import must not overwrite you.
Story 2: Undo must restore only a row that still holds the status your move gave it.
Entry points: POST /api/status/bulk (Register page and Undo), jev_scorer.import_fit_csvs (the run's
scoring step) and POST /api/import/fit-csv (the Scoring page upload). Status is read from GET /api/jobs.
"""
from __future__ import annotations

import sys
import types
from pathlib import Path

import pytest

try:
    import typesafe_sdk  # noqa: F401
except ImportError:
    stub = types.ModuleType("typesafe_sdk")
    stub.Choice = stub.Noul = stub.Score = lambda *a, **k: (a, k)
    sys.modules["typesafe_sdk"] = stub

from fastapi.testclient import TestClient  # noqa: E402

import api  # noqa: E402
import jev_scorer as js  # noqa: E402
from job_db import JobDB  # noqa: E402

JOB = {"source": "seek", "link": "https://www.seek.com.au/job/81234567", "title": "Process Improvement Manager",
       "company": "Co", "description": "duties " * 60}


def _answers(fit: int) -> dict:
    """Shaped like typesafe_sdk answers: fit=3 scores > 0 (Pending Review), fit=0 trips a disqualifier (Skip)."""
    a = {f"anzsco_{k}": {"type": "noul", "noul": 0.9} for k in js.ANZSCO_CORE}
    a.update({f"anzsco_{k}": {"type": "noul", "noul": 0.1} for k in js.ANZSCO_CONTEXT})
    a.update({k: {"type": "noul", "noul": 0.05 if fit else 0.9} for k in js.DISQUALIFIERS})
    a["family"] = {"type": "choice", "choice": "methods_process_improvement"}
    a["fs"] = {"type": "noul", "noul": 0.1}
    a["fit"] = {"type": "score", "score": float(fit)}
    return a


@pytest.fixture
def env(tmp_path: Path, monkeypatch):
    path = tmp_path / "database" / "jobs.sqlite"
    path.parent.mkdir()
    with JobDB(path) as db:
        db.ingest(JOB)
        row = db.query_jobs()[0]
    monkeypatch.setenv("JOB_DB_PATH", str(path))
    monkeypatch.setattr(api, "resolve_db_path", lambda *a: path)
    monkeypatch.setattr(js, "ROOT", tmp_path)
    return TestClient(api.app), {"base_url": row["base_url"], "ref_id": row["ref_id"]}, tmp_path


def _status(client, key) -> str:
    body = client.get("/api/jobs", params={"q": key["ref_id"]}).json()
    items = body["items"] if isinstance(body, dict) else body
    return next(r["status"] for r in items if r["ref_id"] == key["ref_id"])


def _csv(tmp: Path, key, fit: int) -> Path:
    """The CSV the scorer writes for the packed row (exported while the row was New)."""
    row = js.to_row({**JOB, "ref_id": key["ref_id"]}, {"answers": _answers(fit), "model": "jev-test", "input_tokens": 1})
    path = tmp / f"pack_fit_anzsco_{fit}.csv"
    js.write_csv(path, [row])
    return path


def _move(client, key, status: str, **extra) -> dict:
    res = client.post("/api/status/bulk", json={"items": [{**key, **extra.pop("item", {})}], "status": status,
                                                 "unlock": extra.pop("unlock", "none")})
    assert res.status_code == 200, res.text
    return res.json()


@pytest.mark.parametrize("verdict", ["Passed", "Skip"])
def test_story_1_the_scorer_import_keeps_your_decision(env, verdict):
    client, key, tmp = env
    csv_path = _csv(tmp, key, fit=3)
    unlock = "all" if verdict == "Passed" else "none"
    assert _move(client, key, verdict, unlock=unlock)["updated"]
    summary = js.import_fit_csvs([csv_path])
    assert _status(client, key) == verdict
    assert summary["counts"]["locked"] == 1 and summary["counts"]["updated"] == 0


def test_story_1_the_scoring_page_upload_keeps_your_decision(env):
    client, key, tmp = env
    csv_path = _csv(tmp, key, fit=3)
    _move(client, key, "Passed")
    with csv_path.open("rb") as fh:
        res = client.post("/api/import/fit-csv", files={"files": (csv_path.name, fh, "text/csv")},
                          data={"unlock_live": "false", "dry_run": "false"})
    assert res.status_code == 200, res.text
    assert _status(client, key) == "Passed"
    assert res.json()["counts"]["locked"] == 1


def test_story_1_unlock_live_still_lets_the_import_move_a_decided_row(env):
    client, key, tmp = env
    csv_path = _csv(tmp, key, fit=3)
    _move(client, key, "Passed")
    js.import_fit_csvs([csv_path], unlock_live=True)
    assert _status(client, key) == "Pending Review"


def test_story_1_the_import_still_moves_a_row_nobody_touched(env):
    client, key, tmp = env
    js.import_fit_csvs([_csv(tmp, key, fit=0)])
    assert _status(client, key) == "Skip", "a JEV reject is Skip; Passed is only your own pass"


def test_story_2_undo_does_not_overwrite_a_lock_set_after_your_move(env):
    client, key, tmp = env
    csv_path = _csv(tmp, key, fit=0)
    moved = _move(client, key, "Apply")["updated"][0]
    js.import_fit_csvs([csv_path])
    assert _status(client, key) == "Skip"
    res = _move(client, key, moved["from_status"], item={"expected_status": moved["to_status"]})
    assert _status(client, key) == "Skip"
    assert res["conflicts"] == [{**key, "status": "Skip", "expected_status": "Apply"}]
    assert res["updated"] == []


def test_story_2_undo_restores_your_own_locked_move_without_unlock(env):
    client, key, _ = env
    moved = _move(client, key, "Passed")["updated"][0]
    res = _move(client, key, moved["from_status"], item={"expected_status": moved["to_status"]})
    assert [u["to_status"] for u in res["updated"]] == ["New"]
    assert res["conflicts"] == []
    assert _status(client, key) == "New"


def test_a_compare_and_set_write_fails_if_another_writer_moved_the_row_after_the_read(tmp_path):
    with JobDB(tmp_path / "jobs.sqlite") as db:
        db.ingest(JOB)
        row = db.query_jobs()[0]
        real_get, reads = db.get, []

        def get_then_scorer_writes(base_url, ref_id):
            got = real_get(base_url, ref_id)
            reads.append(1)
            if len(reads) == 2:
                db.conn.execute("UPDATE jobs SET status = 'Passed' WHERE ref_id = ?", (ref_id,))
            return got

        db.get = get_then_scorer_writes
        out = db.set_status_bulk([(row["base_url"], row["ref_id"])], "Skip")
        assert out["conflicts"] and out["updated"] == []
        db.get = real_get
        assert db.get(row["base_url"], row["ref_id"])["status"] == "Passed"
