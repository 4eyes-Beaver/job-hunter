"""One meaning per status: Skip = skipped by JEV (or your Skip action), Passed = your own pass,
Rejected = the employer rejected you. Each status_history entry says who wrote it ("by")."""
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
from job_db import SCORER_REJECT_STATUS, JobDB  # noqa: E402

JOB = {"source": "seek", "link": "https://www.seek.com.au/job/81234567", "title": "Process Improvement Manager",
       "company": "Co", "description": "duties " * 60}


def _answers(fit: int) -> dict:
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


def _csv(tmp: Path, key, fit: int) -> Path:
    row = js.to_row({**JOB, "ref_id": key["ref_id"]}, {"answers": _answers(fit), "model": "jev-test", "input_tokens": 1})
    path = tmp / f"pack_{fit}.csv"
    js.write_csv(path, [row])
    return path


def _detail(client, key) -> dict:
    res = client.get("/api/job", params=key)
    assert res.status_code == 200, res.text
    return res.json()


def _moves(client, key) -> list[tuple]:
    return [(h["from_status"], h["to_status"], h["by"]) for h in _detail(client, key)["history"] if h["event"] == "status"]


def _move(client, key, status: str, unlock: str = "none") -> dict:
    res = client.post("/api/status/bulk", json={"items": [key], "status": status, "unlock": unlock})
    assert res.status_code == 200, res.text
    return res.json()


def test_the_scorer_reject_status_is_skip():
    assert SCORER_REJECT_STATUS == "Skip"


def test_a_jev_reject_sets_skip_written_by_jev(env):
    client, key, tmp = env
    js.import_fit_csvs([_csv(tmp, key, fit=0)])
    assert _detail(client, key)["status"] == "Skip"
    assert _moves(client, key) == [("New", "Skip", "jev")]
    assert _detail(client, key)["metadata"]["jev_decision"] == "reject", "the JEV decision label stays reject"


def test_a_jev_keep_sets_pending_review_written_by_jev(env):
    client, key, tmp = env
    js.import_fit_csvs([_csv(tmp, key, fit=3)])
    assert _moves(client, key) == [("New", "Pending Review", "jev")]


def test_a_score_csv_upload_with_score_0_sets_skip_written_by_import(env):
    client, key, tmp = env
    path = _csv(tmp, key, fit=0)
    with path.open("rb") as fh:
        res = client.post("/api/import/fit-csv", files={"files": (path.name, fh, "text/csv")},
                          data={"unlock_live": "false", "dry_run": "false"})
    assert res.status_code == 200, res.text
    assert _moves(client, key) == [("New", "Skip", "import")]


def test_a_manual_pass_sets_passed_written_by_you(env):
    client, key, _ = env
    assert _move(client, key, "Passed")["updated"]
    assert _detail(client, key)["status"] == "Passed"
    assert _moves(client, key) == [("New", "Passed", "user")]


def test_a_manual_pass_is_kept_by_a_later_jev_reject(env):
    client, key, tmp = env
    _move(client, key, "Passed")
    summary = js.import_fit_csvs([_csv(tmp, key, fit=0)])
    assert _detail(client, key)["status"] == "Passed" and summary["counts"]["locked"] == 1


def test_your_skip_action_is_skip_too(env):
    client, key, _ = env
    _move(client, key, "Skip")
    assert _moves(client, key) == [("New", "Skip", "user")]


def test_rejected_comes_only_from_your_employer_rejection_move(env):
    client, key, tmp = env
    _move(client, key, "Applied")
    _move(client, key, "Rejected")
    js.import_fit_csvs([_csv(tmp, key, fit=0)])
    assert _detail(client, key)["status"] == "Rejected"
    assert _moves(client, key)[-1] == ("Applied", "Rejected", "user")


def test_set_status_refuses_an_unknown_writer(tmp_path):
    with JobDB(tmp_path / "jobs.sqlite") as db:
        db.ingest(JOB)
        row = db.query_jobs()[0]
        with pytest.raises(ValueError):
            db.set_status(row["base_url"], row["ref_id"], "Skip", by="robot")


def test_generate_cv_is_not_routed(env):
    client, _, _ = env
    res = client.post("/api/generate-cv", json={"title": "t", "company": "c"})
    assert res.status_code in (404, 405)
    assert "/api/generate-cv" not in client.get("/openapi.json").json()["paths"]
